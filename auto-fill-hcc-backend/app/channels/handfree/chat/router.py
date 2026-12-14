"""API "1 cửa" của trợ lý (docs/03 §2) — extension chỉ nói chuyện với BE qua đây.

POST /api/v1/assistant/chat            — MỌI tương tác (gõ/nói/chip/sự kiện hệ thống)
GET  /api/v1/assistant/conversations/{id} — khôi phục phiên (đổi trang/F5)

Yêu cầu JWT (mọi role): máy quầy/kiosk đăng nhập tài khoản do admin cấp; acc có
tỉnh/xã → conversation mới auto-chọn nơi làm thủ tục. Rate-limit theo IP giữ nguyên.
"""
import logging
import re
import time
import unicodedata
from collections import defaultdict
from copy import deepcopy

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.channels.handfree.chat import access, field_review, flow, hkd_tro_ly, intents, owner_review, resume, step_back, store
from app.channels.handfree.chat import hmong_translate, turn_log
from app.channels.handfree.chat.hkd_tro_ly import to_khai as hkd_to_khai
from app.channels.handfree.procedure_registry import get_procedure
from app.procedures.registry import get_procedure as get_core_procedure
from app.account_settings import service as account_settings
from app.citizen_survey import form as survey_form
from app.archive.config import archive_settings
from app.config import settings
from app.core.deps import require_auth
from app.dossiers import repo as dossiers_repo
from app.locations.lookup import location_for

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])

# Rate-limit theo IP (mirror pattern public-autofill của chatbot TS): 60 lượt/phút là quá đủ
# cho hội thoại người thật; chống script spam.
# Key theo TÀI KHOẢN (không phải IP) → mỗi quầy có hạn mức riêng, miễn nhiễm proxy/NAT gộp IP.
_RATE: dict[str, list[float]] = defaultdict(list)


def _rate_ok(key: str) -> bool:
    if settings.chat_rate_max <= 0:
        return True  # 0 = tắt rate-limit (cấu hình qua .env, không cần build lại)
    now = time.monotonic()
    bucket = [t for t in _RATE[key] if now - t < settings.chat_rate_window]
    bucket.append(now)
    _RATE[key] = bucket
    return len(bucket) <= settings.chat_rate_max


class ClientContext(BaseModel):
    url: str = ""
    detected_procedure: str | None = None
    form_filled: list[str] = Field(default_factory=list)
    # Tín hiệu bước đang mở tại đúng thời điểm công dân gõ/bấm. Không thể chỉ dựa vào
    # page_status nền vì watcher có thể vừa reload hoặc chưa kịp báo sau khi SPA đổi bước.
    page_context: dict[str, object] = Field(default_factory=dict)
    # Cùng shape options.formContext của Auto-fill; extension đọc từ chính form đang mở.
    form_context: dict[str, object] = Field(default_factory=dict)
    # Cấu trúc các dòng thành phần hồ sơ trên trang hiện tại.
    attachment_context: dict[str, object] = Field(default_factory=dict)
    # Tùy chọn người dùng cho planner; tách giấy tờ trong file KHÔNG phải splitMode
    # (splitMode của chứng thực là tách thành nhiều hồ sơ/tab).
    attachment_preferences: dict[str, object] = Field(default_factory=dict)
    # Extension tự khai khả năng để backend không trả contract mới cho bản cũ.
    capabilities: dict[str, object] = Field(default_factory=dict)


def _clean_attachment_context(raw: dict[str, object]) -> dict[str, object]:
    """Chỉ giữ dữ liệu DOM ngắn mà planner cần; không lưu nguyên payload tùy ý từ client."""
    components = raw.get("components") if isinstance(raw, dict) else None
    if not isinstance(components, list):
        return {}
    cleaned: list[dict[str, object]] = []
    for position, component in enumerate(components[:100], start=1):
        if not isinstance(component, dict):
            continue
        try:
            index = int(component.get("index") or position)
        except (TypeError, ValueError):
            index = position
        if index <= 0:
            index = position
        name = re.sub(r"\s+", " ", str(component.get("componentName") or "")).strip()
        # Một số bảng render nhãn của dòng rồi lặp lại input modal dưới dạng
        # "Tên Hồ Sơ: <cùng nhãn>" trong chính cell. Giữ phần nhãn trước marker để
        # planner không nhận một componentName dài gấp đôi; nếu marker đứng đầu thì
        # lấy giá trị sau marker (dòng thành phần do người dùng tự thêm).
        marker = re.search(r"\bTên Hồ Sơ\s*:\s*", name, flags=re.IGNORECASE)
        if marker:
            before = name[:marker.start()].strip()
            after = name[marker.end():].strip()
            name = before or after
        name = name[:1000]
        if not name:
            continue
        cleaned.append({
            "index": index,
            "componentName": name,
            "required": bool(component.get("required")),
            "hasFile": bool(component.get("hasFile")),
        })
    if not cleaned:
        return {}
    result: dict[str, object] = {"components": cleaned}
    # Chỉ giữ bằng chứng dương tính. Client cũ không gửi hai cờ này vẫn giữ nguyên shape
    # attachmentContext trước đây và không được dùng làm fallback khi stepper mất.
    if raw.get("hasAttachmentTableHeader") is True:
        result["hasAttachmentTableHeader"] = True
    if raw.get("hasFileControl") is True:
        result["hasFileControl"] = True
    return result


# Ô Phần I (người nộp) extension đọc làm mốc chủ tài khoản — xem collectFormContext ở fill-core.js.
_APPLICANT_FILL_FIELDS = {
    "data[fullname]", "data[identityNumber]", "HoVaTenC", "NYC_HoVaTen",
    "SoDinhDanhC", "SoGiayToDinhDanhC", "NYC_SoGiayToTuyThan",
}


def _applicant_key(value: object) -> str:
    text = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(value or ""))).strip().casefold()
    compact = text.replace(" ", "")
    return compact if compact.isdigit() else text


def _remember_filled_applicant(conv: dict) -> set[str]:
    """Họ tên/số định danh Phần I do CHÍNH pipeline đã điền trong phiên. "Điền lại thông tin" xoá
    conv["fields"] nên ghi dồn sang khoá riêng, sống theo phiên."""
    filled = [str(v) for v in conv.get("filled_applicant") or []]
    for field in conv.get("fields") or []:
        if isinstance(field, dict) and field.get("name") in _APPLICANT_FILL_FIELDS:
            key = _applicant_key(field.get("value"))
            if key and key not in filled:
                filled.append(key)
    conv["filled_applicant"] = filled[-20:]
    return set(filled)


def _keeps_account_anchor(conv: dict, incoming: dict) -> bool:
    """Phần I trên DOM chỉ là giá trị lượt điền trước ghi vào (vd chủ văn bằng), không phải chủ tài khoản
    VNeID → giữ mốc cũ. Không giữ thì lượt "Điền lại" tưởng chủ tài khoản là chủ hồ sơ, tick "Người nộp là
    chủ hồ sơ" và cổng đổ đè nhân thân tài khoản xuống ô "Sinh ngày" của Phiếu."""
    filled = _remember_filled_applicant(conv)
    prev = conv.get("form_context") or {}

    def echoed(ctx: dict) -> bool:
        key = _applicant_key(ctx.get("applicantIdentityNumber")) or _applicant_key(ctx.get("applicantFullname"))
        return bool(key) and key in filled

    has_prev = bool(prev.get("applicantIdentityNumber") or prev.get("applicantFullname"))
    return has_prev and echoed(incoming) and not echoed(prev)


def _bounded_int(value: object, default: int = 0) -> int:
    try:
        return max(0, min(10, int(value or default)))
    except (TypeError, ValueError):
        return default


def _clean_attachment_preferences(raw: dict[str, object]) -> dict[str, object]:
    """Whitelist tường minh: splitDocuments phải là boolean thật (chuỗi "true" không được
    tự bật tách tài liệu); attachMode chỉ nhận đúng "merge"/"split" (cài đặt máy quầy —
    gộp/tách hồ sơ chứng thực, thay cho câu hỏi giữa luồng)."""
    if not isinstance(raw, dict):
        return {}
    result: dict[str, object] = {}
    if isinstance(raw.get("splitDocuments"), bool):
        result["splitDocuments"] = raw["splitDocuments"]
    if raw.get("attachMode") in ("merge", "split"):
        result["attachMode"] = raw["attachMode"]
    return result


def _clean_client_capabilities(raw: dict[str, object]) -> dict[str, object]:
    """Whitelist contract FE-BE; khóa lạ từ client không được lưu vào conversation."""
    return {
        "attachmentEngineVersion": _bounded_int(raw.get("attachmentEngineVersion")),
        "supportsSourceSegments": raw.get("supportsSourceSegments") is True,
        "supportsAttachmentContext": raw.get("supportsAttachmentContext") is True,
        "supportsPageBoundDocsComplete": raw.get("supportsPageBoundDocsComplete") is True,
        "supportsAttachActionLease": raw.get("supportsAttachActionLease") is True,
        "supportsScanAutoRun": raw.get("supportsScanAutoRun") is True,
        # Biết tải lại trang cổng theo lệnh reload_page (VNeID không hiện mã QR).
        "supportsPageReload": raw.get("supportsPageReload") is True,
        # Bản extension mới hiểu card "rating" (đánh giá trước đăng xuất). Client cũ không khai
        # → BE giữ nguyên luồng cũ (hiện thẳng 2 nút đăng xuất/nộp thêm), không vỡ.
        "supportsRating": raw.get("supportsRating") is True,
        # Trợ lý đang chạy qua proxy kiosk của agent (app kiosk VNPT nhúng WebView, chrome.runtime.id giả "tlnd-kiosk"):
        # thủ tục chọn trên app kiosk, trợ lý không đưa danh sách / tìm thủ tục. Client cũ không khai → luồng thường.
        "kioskRuntime": raw.get("kioskRuntime") is True,
        # Bản extension dựng được card phiếu đánh giá Mẫu 01 (Ninh Bình). Client cũ không khai → vẫn phiếu nhanh 5 mức.
        "supportsSurveyMau01": raw.get("supportsSurveyMau01") is True,
        # Biết quét / bấm đánh giá trên trang "Dịch vụ công của tôi" của Cổng DVC quốc gia (chat/dvc_rating.py). Client cũ
        # không khai → không có nút "Đánh giá hồ sơ trên dịch vụ công".
        flow.dvc_rating.CAPABILITY: raw.get(flow.dvc_rating.CAPABILITY) is True,
        # Cú bấm nộp mang mã tab (tab gốc + tab tách) và báo tab tách bị đóng → đính tách nhiều
        # hồ sơ chỉ mời đánh giá khi mọi tab đã nộp. Client cũ không khai → mời ngay như cũ.
        "supportsSplitSubmitTabs": raw.get("supportsSplitSubmitTabs") is True,
        # Biết đa tab cho thủ tục registry khai supportsSplitTabs (lệnh attach_plan mang splitTabs).
        # Client cũ chỉ đa tab với danh sách thủ tục chép cứng → BE không cho chọn tách ở thủ tục khác.
        "supportsRegistrySplitTabs": raw.get("supportsRegistrySplitTabs") is True,
        # Bản extension mới hiểu nút chuyển bước/gửi hồ sơ do BE điều phối (guided_steps).
        # Extension cũ không khai → BE giữ nguyên câu thoại và luồng "công dân tự bấm nút
        # của trang" như cũ.
        "supportsGuidedSteps": raw.get("supportsGuidedSteps") is True,
        # Biết quét giấy tờ ngay ở bước chủ hồ sơ và phân biệt bảng đính kèm văn bản ủy quyền
        # với bảng thành phần hồ sơ. Extension cũ không khai → BE giữ nguyên thứ tự bước cũ
        # (xin giấy tờ ở bước Thành phần hồ sơ).
        "supportsOwnerScan": raw.get("supportsOwnerScan") is True,
        # Biết tick "Lưu thông tin mới sửa đổi vào Thông tin định danh" ở bước chủ hồ sơ rồi bấm Xác nhận hộp thoại
        # ghi đè. Thiếu cờ → không hiện nút lưu, công dân tự tick như cũ.
        "supportsSaveOwnerProfile": raw.get("supportsSaveOwnerProfile") is True,
        # Biết tích ô cam kết cuối trang theo id (lệnh tick_commit, cổng DVC Bộ Công an). Thiếu cờ → không hiện nút
        # cam, công dân tự tích như cũ.
        "supportsTickCommit": raw.get("supportsTickCommit") is True,
        # Biết thêm người lưu trú qua modal "Thêm mới người lưu trú" (comp bca-guest-list, cổng DVC Bộ Công an).
        # Thiếu cờ → thủ tục Thông báo lưu trú báo cần cập nhật Trợ lý, không dẫn vào trang.
        "supportsBcaGuestList": raw.get("supportsBcaGuestList") is True,
        # Có engine trang Đăng ký thường trú (ô cơ quan theo cặp id cboRECEIVE_ADDR_*_ID, bảng thành viên cùng thay đổi
        # comp bca-rows). Thiếu cờ → thủ tục báo cần cập nhật Trợ lý.
        "supportsBcaThuongTru": raw.get("supportsBcaThuongTru") is True,
        # Biết chụp trang cổng gửi về app/page_snapshots/ (chỉ chụp khi /voice/config bật). Client cũ không chụp.
        "supportsPageSnapshot": raw.get("supportsPageSnapshot") is True,
        # Có lệnh bca_select_case (chọn ô "Trường hợp" sau bước cơ quan, registry bcaCase). Thiếu cờ → công dân chọn tay.
        "supportsBcaCase": raw.get("supportsBcaCase") is True,
        # Có engine trang Cấp đổi thẻ căn cước (cơ quan Công an tỉnh → xã → địa chỉ trạm, option "Công an …").
        # Thiếu cờ → thủ tục báo cần cập nhật Trợ lý.
        "supportsBcaCanCuoc": raw.get("supportsBcaCanCuoc") is True,
        # Cổng dichvucong.bocongan.gov.vn (đăng ký xe lần đầu): trang chọn trường hợp không tính là form kê khai, ô
        # Tỉnh/Xã nhận kết quả điền theo cascade. Thiếu cờ → thủ tục báo cần cập nhật Trợ lý.
        "supportsBcaDangKyXe": raw.get("supportsBcaDangKyXe") is True,
        # Cổng dichvucong.bocongan.gov.vn (đăng ký mẫu con dấu): ô Tỉnh → Phường/xã của địa chỉ cơ quan
        # (CongDan__fs_BCAQueQuanMaTinh / _BCAQueQuanMaPX) điền theo cascade. Thiếu cờ → thủ tục báo cần cập nhật Trợ lý.
        "supportsBcaConDau": raw.get("supportsBcaConDau") is True,
        # Cổng dichvucong.bocongan.gov.vn (cấp hộ chiếu phổ thông 1.001456): ô Tỉnh → Phường/xã thường trú / tạm trú
        # (_BCAQueQuanMaQH, _BCANoiOHienTaiMaQH) điền theo cascade, ô ngày sinh cha/mẹ chọn định dạng "Năm" theo
        # field.dateFormat. Thiếu cờ → thủ tục báo cần cập nhật Trợ lý.
        "supportsBcaHoChieu": raw.get("supportsBcaHoChieu") is True,
        # Cổng dichvucong.bocongan.gov.vn (cấp thị thực cho người nước ngoài 1.001194): ô Tỉnh → Phường/xã của ba nhóm
        # địa chỉ (_BCATinhTamTru / _BCATinhThuongTru / _BCATinhTamTruBaoLanh → _BCAXa…) điền theo cascade. Thiếu cờ →
        # thủ tục báo cần cập nhật Trợ lý.
        "supportsBcaThiThuc": raw.get("supportsBcaThiThuc") is True,
        # eForm Nth cổng dichvucong.bocongan.gov.vn: trang xác nhận thông tin nộp (Mã xác nhận + ô chịu trách nhiệm) — lệnh
        # bca_nth_submit soát mã + ô tích rồi bấm "Nộp hồ sơ" (content/portal-dvc.js). Thiếu cờ → dặn công dân tự bấm.
        "supportsBcaNthSubmit": raw.get("supportsBcaNthSubmit") is True,
        # Cổng DVC Bộ Công an (dancuquocgia): đọc / tô xanh-cam-đỏ ô sau khi điền, vòng "Bổ sung các thông tin còn
        # thiếu", nút Nộp hồ sơ (content/bca/field-review.js). Thiếu cờ → luồng cũ (công dân tự soát, tự bấm nộp).
        "supportsBcaFlow": raw.get("supportsBcaFlow") is True,
        # eForm Nth cổng dichvucong.bocongan.gov.vn: content/bca/field-review.js tô ô + vòng "Bổ sung các thông tin còn
        # thiếu" trên host này; nút "Đồng ý và tiếp tục" chỉ hiện khi đủ ô bắt buộc. Thiếu cờ → luồng cũ.
        "supportsBcaNthReview": raw.get("supportsBcaNthReview") is True,
        # eForm Nth Bộ Công an: bước đính kèm gắn ô tải ảnh đầu trang kê khai (mục kế hoạch target "bca-photo", ảnh tải
        # từ phiên theo fid — đăng ký xe nhập khẩu 1.013066). Thiếu cờ → thủ tục khai requiresCapability này không dẫn vào.
        "supportsBcaPagePhotos": raw.get("supportsBcaPagePhotos") is True,
        # Cổng DVC Bộ Công an dichvucong.bocongan.gov.vn: trang "Chọn trường hợp hồ sơ" (Loại xe…) dẫn bằng luồng trang 1
        # của Lai Châu (content/laichau/portal.js chạy thêm host bocongan, tự dò ô). Thiếu cờ → công dân tự chọn như cũ.
        "supportsBcaCaseStep": raw.get("supportsBcaCaseStep") is True,
        # Biết tự bấm "Khai tờ khai" ở đúng dòng Thành phần hồ sơ (lệnh open_eform) rồi tự gửi fill_eform khi tờ khai
        # mở ra. Thiếu cờ → bảo công dân tự bấm như cũ.
        "supportsOpenEform": raw.get("supportsOpenEform") is True,
        # Màn chào thứ tự mới: chọn thủ tục trước, card chọn nơi xuống lượt xác nhận.
        # Extension cũ không khai → giữ nguyên màn chào cũ (nơi ở trên, thủ tục ở dưới).
        "supportsProcedureFirst": raw.get("supportsProcedureFirst") is True,
        # Gửi tên thủ tục + bước theo nút đi tiếp của wizard tư pháp → đi tiếp từ hồ sơ mở sẵn (chat/page_resume.py).
        "supportsPageResume": raw.get("supportsPageResume") is True,
        # Đi tiếp hồ sơ mở sẵn trên cổng iGate (Bộ Y tế): extension đọc tên thủ tục ở h2 trang kê khai.
        "supportsPageResumeIgate": raw.get("supportsPageResumeIgate") is True,
        # Hộp thoại chọn trường hợp: ô Trường hợp hiện sau khi chọn đơn vị → engine dừng trước Đồng ý, gửi lại lựa chọn.
        "supportsMaeProcessReread": raw.get("supportsMaeProcessReread") is True,
        # Có engine gạt công tắc "cách nhận kết quả" trên cổng. Cờ RIÊNG chứ không dựa
        # supportsGuidedSteps: bản khai guided steps mà chưa có engine sẽ nhận action lạ rồi
        # im lặng, công dân ngồi chờ một cú bấm không bao giờ xảy ra.
        "supportsResultMethod": raw.get("supportsResultMethod") is True,
        # Sau khi điền biết hỏi kết quả điền đợt 2 rồi ghi lại các ô lớp soát sửa (khoá secondPass của lệnh
        # fill_fields). Thiếu cờ → BE không chạy lớp soát, lệnh điền y như cũ.
        "supportsSecondPass": raw.get("supportsSecondPass") is True,
        # Bản biết ghi lại ô đợt 2 trên form cũ (eForm x-*): thủ tục form cũ chỉ chạy lớp soát khi có cờ này.
        "supportsSecondPassLegacy": raw.get("supportsSecondPassLegacy") is True,
        # Bản biết ghi lại ô đợt 2 trên form Angular (cổng liên thông): thủ tục form Angular chỉ chạy lớp soát khi có cờ này.
        "supportsSecondPassAngular": raw.get("supportsSecondPassAngular") is True,
        # Bản biết ghi lại ô đợt 2 trên form Form.io (data[...]): thủ tục form Form.io chỉ chạy lớp soát khi có cờ này.
        "supportsSecondPassFormio": raw.get("supportsSecondPassFormio") is True,
        # Ghi lại được ô đợt 2 trên form Liferay cổng Bắc Ninh (content/fill-bacninh.js::patchFormBacNinh). Thủ tục cổng
        # Bắc Ninh (registry khai secondPass "bacninh") chỉ chạy lớp soát khi có cờ này.
        "supportsSecondPassBacNinh": raw.get("supportsSecondPassBacNinh") is True,
        # Bản biết ghi lại ô địa chỉ gộp (SurveyJS, dò theo nhãn) ở đợt 2. Thiếu cờ → bản vá bỏ ô địa chỉ.
        "supportsSecondPassArea": raw.get("supportsSecondPassArea") is True,
        # Watcher báo trạng thái khối người yêu cầu trên tờ khai (page_context.taiKhoan): "cho" = tờ khai đã hiện mà
        # cổng chưa đổ dữ liệu tài khoản. Thủ tục tư pháp form cũ chờ có mốc tài khoản rồi mới chạy lượt trích ở bước
        # Kê khai. Thiếu cờ → chạy ngay như cũ.
        "supportsAccountAnchorWait": raw.get("supportsAccountAnchorWait") is True,
        # Báo lại lời cổng nháy ở toast cảnh báo / lỗi (sự kiện portal_alert). Thiếu cờ → BE bỏ qua như cũ.
        "supportsPortalAlert": raw.get("supportsPortalAlert") is True,
        # Cổng iGate Bộ Y tế: bấm "Tiếp tục" sang bước Hình thức nhận kết quả + chọn ô receivingKind
        # (guidedSteps.capability). Extension cũ không khai → giữ câu "tự bấm Nộp hồ sơ".
        "supportsIgateResultStep": raw.get("supportsIgateResultStep") is True,
        # Biết chọn cơ quan CẤP XÃ trong hộp thoại cổng bộ (radio "Phường/Xã"). Extension cũ chỉ
        # biết gạt radio "Sở/Ban ngành" → không khai cờ thì BE dặn công dân chọn tay, chứ không
        # bắn lệnh để nó gạt nhầm sang cấp Sở.
        "supportsMaeWardAgency": raw.get("supportsMaeWardAgency") is True,
        # Biết bấm "Nộp trực tuyến" ở ĐÚNG thẻ theo chữ (agencyCardIncludes) trên trang kết quả
        # DVCQG. Extension cũ luôn bấm thẻ đầu (cấp Sở) → không khai cờ thì BE dặn chọn tay.
        "supportsAgencyCard": raw.get("supportsAgencyCard") is True,
        # Biết gạt "Sở" rồi chọn đúng cơ quan theo TÊN ở ô thứ hai (soAgency, vd Chi cục ATTP Đà Nẵng). Extension cũ
        # chỉ gạt rồi giữ Sở cổng điền sẵn → không khai cờ thì BE dặn chọn tay.
        "supportsSoAgency": raw.get("supportsSoAgency") is True,
        # Thẻ "Nơi làm thủ tục" biết vẽ nút gạt "Phường/Xã | Sở" (card.agencySoToggle, vd đất đai Quảng Trị). Client cũ
        # không khai → không có nút, luồng chọn cơ quan như cũ.
        "supportsAgencySoToggle": raw.get("supportsAgencySoToggle") is True,
        # Biết đi chặng CỔNG TỈNH của thủ tục đặc thù (provincePortalFlow, vd Quảng Ninh): bấm "Nộp hồ sơ" đúng dòng
        # bảng thủ tục (pick_province_row) và chọn Cơ quan thực hiện trong modal "Thông tin chung" theo TÊN ở mọi ô.
        # Client cũ không khai → BE dặn công dân bấm/chọn tay, không bấm Xác nhận hộ (dễ nộp nhầm cơ quan).
        "supportsProvincePortal": raw.get("supportsProvincePortal") is True,
        # Biết sửa TẠI CHỖ bong bóng bot gần nhất (Reply.replace_last) — vd chỉnh nơi làm trên
        # card xác nhận thủ tục. Client cũ không khai → BE vẽ thêm bong bóng như trước.
        "supportsReplaceLast": raw.get("supportsReplaceLast") is True,
        # Biết mở tab "Tạo giấy ủy quyền" từ mục Giấy tờ soạn tại quầy. Client cũ không khai →
        # card chọn thủ tục không có mục này (bấm vào cũng không có gì để mở).
        "supportsAuthorizationLetter": raw.get("supportsAuthorizationLetter") is True,
        # Trang chủ theo Figma: 5 thủ tục hay dùng thay vì 8 (vừa một màn). Client cũ không khai → giữ 8 ô.
        "supportsHomeFigma": raw.get("supportsHomeFigma") is True,
        # Có engine SurveyJS cho trang nộp một trang của Cổng DVC quốc gia (điền, đính kèm,
        # chọn hình thức nhận kết quả, bấm nộp). Extension cũ không khai → BE báo cần cập nhật
        # thay vì dẫn vào trang mà engine cũ không điền được.
        "supportsTuPhapMoi": raw.get("supportsTuPhapMoi") is True,
        "supportsTpmAutoFlow": raw.get("supportsTpmAutoFlow") is True,
        # Biết "bấm hộ" một nút khi công dân chọn nút đó bằng lời (action press_chip / chip_used).
        # Client cũ không khai → BE chạy thẳng lệnh của nút như trước.
        "supportsVoiceChips": raw.get("supportsVoiceChips") is True,
        # Biết ĐỌC danh sách lựa chọn của hộp thoại "Chọn trường hợp giải quyết" (cổng Bộ Xây
        # dựng), vẽ thẻ mae_dialog_choice và chọn đúng nhãn (agencyExact/processExact). Client cũ
        # không khai → BE giữ đường variants khai sẵn trong registry.
        "supportsMaeDialogChoice": raw.get("supportsMaeDialogChoice") is True,
        # Biết tô ô theo 3 màu và dẫn công dân bổ sung từng ô trống trên tờ khai eForm (action
        # field_review_*). Client cũ không khai → BE giữ nguyên báo cáo điền như trước.
        "supportsFieldReview": raw.get("supportsFieldReview") is True,
        # Cùng vòng bổ sung ô trên form SurveyJS của trang nộp một trang (content/field-review-surveyjs.js).
        # Bản chỉ có supportsFieldReview không đọc được form này → BE giữ báo cáo điền như trước.
        "supportsFieldReviewSurvey": raw.get("supportsFieldReviewSurvey") is True,
        # Vòng bổ sung ô eForm điền được ô ghi chữ đi kèm lựa chọn "Khác" (apply.extra). Thiếu cờ → hỏi như ô chọn thường.
        "supportsFieldReviewOtherText": raw.get("supportsFieldReviewOtherText") is True,
        # Vòng bổ sung ô eForm tách được khối chứa thông tin một người (khối mẹ / cha nuôi). Thiếu cờ → thủ tục có khối
        # này không bật vòng bổ sung.
        "supportsFieldReviewNested": raw.get("supportsFieldReviewNested") is True,
        # Luồng bản 2 của trang một trang (thẻ tiến trình 3 bước, chỉ hiện nút đi tiếp khi đủ ô bắt buộc).
        "supportsFlowV2": raw.get("supportsFlowV2") is True,
        # Sửa tự do ô bất kỳ trên form SurveyJS bằng lời / gõ (field_review FREE_EDIT): bộ đọc nhận noAutoFocus.
        "supportsFieldFreeEdit": raw.get("supportsFieldFreeEdit") is True,
        # Cùng việc đó trên tờ khai eForm cũ (tư pháp form cũ): bộ đọc content/field-review.js nhận noAutoFocus.
        "supportsFieldFreeEditEform": raw.get("supportsFieldFreeEditEform") is True,
        # Cùng việc đó trên tờ khai Form.io cổng iGate các Bộ (bxdFlow): content/bxd/field-review-formio.js nhận noAutoFocus.
        "supportsFieldFreeEditFormio": raw.get("supportsFieldFreeEditFormio") is True,
        # Dẫn đủ 6 bước cổng liên thông (chat/lien_thong.py): báo bước đang mở (lienThongStep), bổ sung ô
        # trên form Angular, bấm chuyển bước / quay lại, chọn cách nhận kết quả từng giấy tờ, bấm Hoàn thành.
        "supportsLienThongFlow": raw.get("supportsLienThongFlow") is True,
        # Liên thông khai tử (thủ tục khai lienThongFlow.capability): điền bước chọn cơ quan + ô cam đoan của khai tử.
        "supportsLienThongKhaiTu": raw.get("supportsLienThongKhaiTu") is True,
        # Cổng Bắc Ninh: biết tick ô bổ sung + chọn loại đối tượng rồi điền khối "Thông tin trong trường
        # hợp được ủy quyền" (doiTuongKhac*). Client cũ không khai → BE không chạy lượt người ủy quyền.
        "supportsBacNinhAuthorizedPerson": raw.get("supportsBacNinhAuthorizedPerson") is True,
        # Cổng Bộ Xây dựng (chat/bxd): nút / lệnh nói chuyển bước của wizard 4 bước, bổ sung ô trên tờ khai Form.io,
        # chọn hình thức nhận kết quả, bấm Nộp hồ sơ sau khi soát cam đoan + mã xác nhận.
        "supportsBxdFlow": raw.get("supportsBxdFlow") is True,
        # Luồng 4 bước trên cổng NN&MT (dichvucongnnmt.mae.gov.vn) — thủ tục khai bxdFlow.capability.
        "supportsBxdFlowMae": raw.get("supportsBxdFlowMae") is True,
        # Thành lập hộ kinh doanh bằng hỏi đáp (chat/hkd_tro_ly): thẻ đồng ý có nút "không có tờ khai", extension biết
        # sao chép tài khoản vào trang chủ hộ, điền thành viên hộ gia đình, lưu khối Thông tin Ủy quyền.
        "supportsHkdTroLy": raw.get("supportsHkdTroLy") is True,
        "supportsHkdCheckName": raw.get("supportsHkdCheckName") is True,
        "supportsHkdPrepare": raw.get("supportsHkdPrepare") is True,
        "supportsHkdSubmit": raw.get("supportsHkdSubmit") is True,
        "supportsHkdDeclarationDocx": raw.get("supportsHkdDeclarationDocx") is True,
        # Luồng thay đổi nội dung hộ kinh doanh: lệnh attach_business_documents chỉ chạy máy đính kèm HkdOnline trên hồ sơ
        # đang mở (nút "Đính kèm bổ sung" sau khi xong).
        "supportsBusinessAttachMore": raw.get("supportsBusinessAttachMore") is True,
        # Thành lập công ty trên Cổng đăng ký doanh nghiệp qua mạng: extension có máy điền enterprise-registration.js. Thiếu
        # cờ → 3 thủ tục khai requiresCapability này báo cần cập nhật Trợ lý.
        "supportsEnterpriseFlow": raw.get("supportsEnterpriseFlow") is True,
        # Bản Cổng DVC quốc gia (dang-ky-thanh-lap-ho-kinh-doanh, trang SurveyJS): extension điền / trỏ ô SurveyJS theo
        # hkd_fill / hkd_focus → bật lối "không có tờ khai" cho thủ tục này.
        "supportsHkdTroLyDvcqg": raw.get("supportsHkdTroLyDvcqg") is True,
        # Bản DVCQG: hkd_fill có report thì extension báo lại __event:hkd_filled (mã ngành cổng không có trong danh mục).
        "supportsHkdNganhCheck": raw.get("supportsHkdNganhCheck") is True,
        # Khôi phục hồ sơ đang làm dở khi phiên bị gián đoạn (chat/resume/).
        resume.CAPABILITY: raw.get(resume.CAPABILITY) is True,
        # Luồng 4 bước trên cổng Bộ Công Thương (dichvucong-tthc.moit.gov.vn) — thủ tục khai bxdFlow.capability.
        "supportsBxdFlowMoit": raw.get("supportsBxdFlowMoit") is True,
        # Luồng 4 bước trên cổng tỉnh iGate Tuyên Quang / Khánh Hòa (trang "Chọn trường hợp giải quyết" + stepper, content/
        # bxd chạy trên host đó) — thủ tục khai bxdFlow.capability. Thiếu ở whitelist thì cờ bị lọc, luồng không bao giờ bật.
        "supportsBxdFlowTuyenQuang": raw.get("supportsBxdFlowTuyenQuang") is True,
        "supportsBxdFlowKhanhHoa": raw.get("supportsBxdFlowKhanhHoa") is True,
        # Cổng tỉnh iGate Lâm Đồng (dichvucong.lamdong.gov.vn) — cùng luồng 4 bước như Khánh Hòa.
        "supportsBxdFlowLamDong": raw.get("supportsBxdFlowLamDong") is True,
        # Cổng tỉnh iGate Ninh Bình (dichvucong.ninhbinh.gov.vn) — cùng luồng 4 bước như Lâm Đồng.
        "supportsBxdFlowNinhBinh": raw.get("supportsBxdFlowNinhBinh") is True,
        # Cổng tỉnh iGate Quảng Trị (dichvucong.quangtri.gov.vn) — cùng luồng 4 bước như Ninh Bình.
        "supportsBxdFlowQuangTri": raw.get("supportsBxdFlowQuangTri") is True,
        # Cổng Bắc Ninh (chat/bac_ninh.py): báo tab đang mở (bnTab), chuyển tab bằng hàm của cổng, bổ sung ô trên
        # tab Chọn cơ quan tiếp nhận / Nhập đơn đăng ký, chọn nơi nhận kết quả, bấm Nộp hồ sơ.
        "supportsBacNinhTabFlow": raw.get("supportsBacNinhTabFlow") is True,
        # Cổng Lai Châu (chat/lai_chau.py): báo bước trang (lcStep), bấm "Đồng ý và tiếp tục", chọn hình thức nhận kết quả
        # + mức lệ phí ở bước Lệ phí hồ sơ.
        flow.lai_chau.CAPABILITY: raw.get(flow.lai_chau.CAPABILITY) is True,
        # Trang nộp một trang của cổng Bộ VHTTDL (form liz, chat/tu_phap_moi.py): bổ sung ô, tích ô cam kết, gạt VNPost,
        # bấm Lưu và nộp hồ sơ.
        "supportsLizFlow": raw.get("supportsLizFlow") is True,
        # Cổng Bộ VHTTDL: chặng ô cam kết riêng — nút cam "Tích ô cam kết" (extension tích theo lệnh liz_commit_tick), báo
        # khi ô được tích, nút nộp không tích hộ.
        "supportsLizCommitSelf": raw.get("supportsLizCommitSelf") is True,
        # Báo kết quả đính kèm theo từng tệp + vẽ thẻ attach_files (chat/attach_files.py).
        "supportsAttachFileReport": raw.get("supportsAttachFileReport") is True,
        # Dùng lại giấy tờ trong Ví cá nhân của cổng ở bước Thành phần hồ sơ (chat/wallet_reuse.py).
        flow.wallet_reuse.CAPABILITY: raw.get(flow.wallet_reuse.CAPABILITY) is True,
        # Ví cá nhân: đọc thêm tab "Tài liệu được cấp" + đính giấy lấy từ ví bằng nút "Chọn" của ví.
        flow.wallet_reuse.PICK_CAPABILITY: raw.get(flow.wallet_reuse.PICK_CAPABILITY) is True,
        # Thẻ ví vẽ được danh sách giấy chưa ký số bị ẩn ở cuối mỗi mục.
        flow.wallet_reuse.HIDDEN_CAPABILITY: raw.get(flow.wallet_reuse.HIDDEN_CAPABILITY) is True,
        # Wizard tư pháp: bấm nút Quay lại của cổng (guided_click_back), kiểm tờ khai khi lùi về Kê khai
        # (step_back_scan) — chat/step_back.py.
        step_back.CAPABILITY: raw.get(step_back.CAPABILITY) is True,
    }


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str = ""
    source: str = "text"          # text | voice | chip | system
    # Nhãn hiển thị của chip/card () — history lưu nhãn này
    # thay vì lệnh máy "__action:..." để khôi phục phiên không lộ lệnh máy ra khung chat.
    display_message: str | None = None
    client_context: ClientContext | None = None
    # Ngôn ngữ máy quầy đang chọn (chrome.storage). CHỈ áp cho conversation MỚI để câu chào
    # đầu tiên đã đúng tiếng Mông; phiên đang có thì conv.lang (đổi qua set_lang) là nguồn sự thật.
    preferred_lang: str | None = None


def _default_location() -> dict:
    # Mặc định nơi pilot: Bắc Ninh — Song Liễu. Đổi nơi triển khai = đổi env sau (docs/03a §1).
    return {"province": "Thành phố Bắc Ninh", "province_slug": "bacninh", "ward": "Phường Song Liễu"}


def _serialize(conv: dict, reply: flow.Reply) -> dict:
    return {
        "conversation_id": conv["_id"],
        "state": conv.get("state", "greet"),
        "lang": conv.get("lang", "vi"),
        "display_md": reply.display_md,
        "tts_text": reply.tts_text,
        "tts_lang": reply.tts_lang,
        "chips": reply.chips,
        "cards": reply.cards,
        "actions": reply.actions,
        "awaiting_events": reply.awaiting_events or conv.get("awaiting_events", []),
        "progress": flow.build_progress(conv),
        "procedure_key": conv.get("procedure_key"),
        # Tên thủ tục đúng như trong câu (tên đầy đủ với tỉnh khai _TEN_DAY_DU_THEO_TINH): sidebar tìm chữ đậm trùng tên
        # này trong bong bóng để gọn 2 dòng + "Xem thêm"; lời đọc vẫn đủ tên.
        "procedure_title": flow._proc_label(conv),  # noqa: SLF001
        "location": conv.get("location", {}),
        "execution_subject": conv.get("execution_subject", "self"),
        "replace_last": bool(reply.replace_last),
        # Luồng tự động trang hộ tịch mới: sidebar được báo "đã nộp" (toast) ở MỌI bước. Cổng khác
        # vẫn chỉ báo ở bước cuối — BE các bước khác không hiểu tín hiệu này.
        "submit_anywhere": bool(
            flow.tpm.is_active(get_procedure(conv.get("procedure_key") or ""), conv)
            and flow.tpm.auto_flow(conv)
        ),
        # Cổng liên thông: sidebar báo bước đang mở (lienThongStep) ở mọi state để trợ lý dẫn tiếp cả khi
        # công dân tự bấm chuyển bước trên trang.
        "lien_thong": flow.lien_thong.enabled(conv, get_procedure(conv.get("procedure_key") or "")),
        # Luồng đính kèm → bước nhận kết quả: sidebar báo page_status cả ở state done khi công dân TỰ đổi bước
        # trên cổng, để trợ lý vẫn dẫn bước nhận kết quả.
        "result_step_watch": flow.guided.result_flow_enabled(conv, get_procedure(conv.get("procedure_key") or "")),
        # Cổng Bộ Xây dựng: sidebar báo bước wizard (wizardStep) ở mọi state, kể cả sau đính kèm.
        "bxd": flow.bxd.enabled(conv, get_procedure(conv.get("procedure_key") or "")),
        # Cổng Bắc Ninh: sidebar báo tab đang mở (bnTab) ở mọi state, kể cả sau đính kèm.
        "bac_ninh": flow.bac_ninh.enabled(conv, get_procedure(conv.get("procedure_key") or "")),
        # Cổng Lai Châu (mỗi bước một trang): sidebar báo bước đọc từ tiêu đề trang (lcStep) ở mọi state đang theo dõi,
        # để trợ lý dẫn bước Lệ phí hồ sơ cả khi công dân tự bấm "Đồng ý và tiếp tục".
        "lai_chau": flow.lai_chau.enabled(conv, get_procedure(conv.get("procedure_key") or "")),
    }


def _last_reply_for_restore(conv: dict) -> dict | None:
    """Refresh mutable picker state without changing the stored chat transcript."""
    last_reply = conv.get("last_reply")
    if not isinstance(last_reply, dict):
        return None
    restored = deepcopy(last_reply)
    restored["cards"] = [
        flow._location_card(conv) if card.get("kind") == "location_picker" else card  # noqa: SLF001
        for card in restored.get("cards", [])
        if isinstance(card, dict)
    ]
    # Nhãn nút chốt giấy tờ phụ thuộc trang hiện tại. last_reply có thể được tạo ở
    # bước trước, nên khi sidebar tải lại phải dựng nhãn từ docs_target mới nhất.
    for chip in restored.get("chips", []):
        if isinstance(chip, dict) and chip.get("send") == "__action:docs_done":
            chip["label"] = flow._docs_done_label_for_conv(conv)  # noqa: SLF001
    # Cổng Lai Châu tải hẳn trang mới ở MỖI bước → sidebar dựng lại từ last_reply (không mang cờ luồng của _serialize).
    # Thiếu cờ thì watcher không báo bước mới (lcStep) ở state done → trợ lý đứng im ở trang Lệ phí (09/11).
    restored["lai_chau"] = flow.lai_chau.enabled(conv, get_procedure(conv.get("procedure_key") or ""))
    # Dựng lại phiên cũng gọn tên thủ tục dài trong các bong bóng cũ (xem _serialize).
    restored["procedure_title"] = flow._proc_label(conv)  # noqa: SLF001
    return restored


@router.post("/chat")
async def assistant_chat(req: ChatRequest, request: Request, user: dict = Depends(require_auth)):
    # Giới hạn theo TÀI KHOẢN quầy (đã đăng nhập) — không theo IP để tránh proxy gộp mọi người dùng.
    rate_key = str(user.get("id") or (request.client.host if request.client else "?"))
    if not _rate_ok(rate_key):
        raise HTTPException(status_code=429, detail="Quá nhiều yêu cầu, công dân chờ chút rồi thử lại nhé.")

    conv = await store.get(req.conversation_id or "")
    if conv is None:
        # Acc gắn tỉnh/xã → phiên mới auto-chọn nơi làm thủ tục (vẫn đổi được trên card).
        conv = store.new_conversation(location=location_for(user.get("tinh"), user.get("xa")) or _default_location())
        if str(req.preferred_lang or "").strip().lower() == "hmong":
            conv["lang"] = "hmong"
    else:
        access.ensure_conversation_owner(conv, user)
    turn_started = time.monotonic()
    state_before = str(conv.get("state") or "")
    # Đồng bộ lại theo tài khoản hiện tại ở mọi lượt. Nhờ vậy trace Handfree dùng cùng
    # tên tài khoản với Auto Fill kể cả khi admin vừa đổi tên hiển thị của tài khoản.
    # province_slug = tỉnh CỦA TÀI KHOẢN (độc lập location picker) → khóa thủ tục đặc thù tỉnh
    # (provinceOnly ở registry). Lấy riêng qua location_for(tinh) để không dính _default_location
    # khi acc thiếu tỉnh; đồng bộ mỗi lượt như các field auth_user khác.
    account_slug = (location_for(user.get("tinh"), None) or {}).get("province_slug") or ""
    conv["auth_user"] = {
        "id": user["id"],
        "username": user["username"],
        "name": user.get("name") or "",
        "province_slug": account_slug,
        # Tỉnh/xã nguyên văn của tài khoản quầy — luồng tư pháp mới điền "Kính gửi"/"Tại"
        # theo tài khoản, giống Auto Fill.
        "tinh": str(user.get("tinh") or ""),
        "xa": str(user.get("xa") or ""),
        # Cấp tài khoản (HCC tỉnh/xã…) — chọn nộp Sở hay UBND xã cho thủ tục khai agencyLevelByAccount.
        "role": str(user.get("role") or ""),
        # Cài đặt "Dùng lại giấy tờ trong Ví cá nhân" của tài khoản — flow cần ở cả chỗ dựng nút (đồng bộ).
        flow.wallet_reuse.SETTING: account_settings.resolve(user).get(flow.wallet_reuse.SETTING) is True,
        # Giá trị tài khoản đã tự lưu (không tính mặc định) — bản extension cũ chỉ hỏi ví khi tài khoản tự bật.
        flow.wallet_reuse.SETTING_SAVED: isinstance(user.get(account_settings.FIELD), dict)
        and user[account_settings.FIELD].get(flow.wallet_reuse.SETTING) is True,
        # Phiếu đánh giá Mẫu 01 sau khi nộp: tài khoản Ninh Bình + cài đặt đang bật (app/citizen_survey).
        survey_form.SETTING: account_settings.survey_available(user)
        and account_settings.resolve(user).get(survey_form.SETTING) is True,
        # Đánh giá hồ sơ trên Cổng DVC quốc gia: tài khoản Bắc Ninh + cài đặt đang bật (mặc định theo đơn vị).
        account_settings.DVC_RATING_SETTING: account_settings.dvc_rating_available(user)
        and account_settings.resolve(user).get(account_settings.DVC_RATING_SETTING) is True,
    }

    # Giữ mỏ neo người yêu cầu trong conversation để lượt "Đã đưa đủ" chạy nền vẫn nhận được
    # đúng formContext như API /process của Auto-fill. Chỉ lưu các khóa ngắn mà pipeline sử dụng.
    raw_form_context = (req.client_context.form_context if req.client_context else {}) or {}
    if raw_form_context:
        applicant = {
            "applicantFullname": str(raw_form_context.get("applicantFullname") or "")[:200],
            "applicantIdentityNumber": str(raw_form_context.get("applicantIdentityNumber") or "")[:30],
            "applicantBirthday": str(raw_form_context.get("applicantBirthday") or "")[:20],
            "applicantGender": str(raw_form_context.get("applicantGender") or "")[:10],
            "applicantEthnicity": str(raw_form_context.get("applicantEthnicity") or "")[:50],
            "applicantIdDate": str(raw_form_context.get("applicantIdDate") or "")[:20],
            "applicantIdIssuer": str(raw_form_context.get("applicantIdIssuer") or "")[:200],
        }
        address = raw_form_context.get("applicantAddress")
        if isinstance(address, dict):
            applicant["applicantAddress"] = {
                key: str(address.get(key) or "")[:200] for key in ("tinh", "xa", "diaChi")
            }
        if _keeps_account_anchor(conv, applicant):
            applicant = {k: v for k, v in conv["form_context"].items() if k.startswith("applicant")}
        conv["form_context"] = applicant
    else:
        _remember_filled_applicant(conv)
    # Mẫu điện tử ĐANG MỞ (khai sinh / nhận cha, mẹ, con) chỉ đúng cho chính lượt này: tờ khai đóng
    # thì không frame nào trả formContext → phải xoá, không được giữ mẫu cũ như mỏ neo người yêu cầu.
    form_variant = str(raw_form_context.get("formVariant") or "")[:40]
    form_signature = raw_form_context.get("formSignature")
    stored_form_context = conv.get("form_context")
    if isinstance(stored_form_context, dict):
        if form_variant and isinstance(form_signature, list):
            stored_form_context["formVariant"] = form_variant
            stored_form_context["formSignature"] = [str(name)[:40] for name in form_signature[:10]]
        else:
            stored_form_context.pop("formVariant", None)
            stored_form_context.pop("formSignature", None)

    if req.client_context:
        capabilities = req.client_context.capabilities or {}
        if capabilities:
            conv["client_capabilities"] = _clean_client_capabilities(capabilities)
        attachment_context = _clean_attachment_context(req.client_context.attachment_context or {})
        # Không lấy object rỗng ở bước kê khai đè context vừa thu trên trang Thành phần hồ sơ.
        if attachment_context:
            conv["attachment_context"] = attachment_context
            conv["attachment_context_url"] = str(req.client_context.url or "")[:2000]
        attachment_preferences = _clean_attachment_preferences(
            req.client_context.attachment_preferences or {}
        )
        # Dict chứa False vẫn truthy: lựa chọn tắt phải được lưu rõ để ghi đè lần bật trước.
        if attachment_preferences:
            conv["attachment_preferences"] = attachment_preferences

    message = (req.message or "").strip()
    # History chỉ lưu thứ NGƯỜI thấy: nhãn chip nếu có; lệnh máy trần (__action/__event)
    # không có nhãn thì KHÔNG lưu (khôi phục phiên không được lộ lệnh máy).
    display = (req.display_message or "").strip()
    user_pushed = False
    if message and not message.startswith("__"):
        store.push_history(conv, "user", message, req.source)
        user_pushed = True
    elif message and display:
        store.push_history(conv, "user", display, req.source)
        user_pushed = True

    intent = None
    understood = ""
    # Lượt đầu (message rỗng, phiên mới) → màn chào; còn lại đi qua intent → flow.
    if not message and not conv["history"]:
        # Lối vào chào chuẩn — đi qua bọc ngôn ngữ (tiếng Mông). Kèm trang của lượt: hồ sơ mở sẵn thì đi tiếp từ đó.
        reply = flow.first_greet(
            conv, req.client_context.page_context if req.client_context else None,
            str(req.client_context.url or "")[:2000] if req.client_context else "",
        )
    else:
        intent = None
        # Đang chờ công dân chọn ĐĂNG XUẤT / NỘP THÊM (2 nút sau đánh giá): bắt câu nói/gõ tương
        # đương NGAY, không qua LLM. Chế độ rảnh tay gửi giọng nói dạng text tự do → LLM hay trả
        # unknown → trợ lý báo "chưa nhận rõ yêu cầu" dù công dân đã nói "đăng xuất".
        if conv.get("submitted_logout_decision") == "pending" and message and not message.startswith("__"):
            decided = intents.resolve_logout_choice(message)
            if decided:
                intent = intents.Intent("action", decided)
        # Cổng Bộ VHTTDL, chặng ô VNPost: câu trả lời / đổi ý ("tôi muốn đổi, nhận qua bưu điện") bắt tất định TRƯỚC vòng
        # hỏi ô và bộ phân loại LLM — LLM từng hiểu chữ "đổi" là Điều chỉnh giấy tờ (13/11).
        if intent is None and message and not message.startswith("__"):
            intent = flow.tpm.liz_postal_by_text(conv, get_procedure(conv.get("procedure_key") or ""), message,
                                                 typed=req.source == "text")
        # Đang hỏi một ô trên tờ khai: câu gõ/nói là câu trả lời cho ô đó — vòng bổ sung tự hiểu bằng
        # LLM riêng (biết nhãn ô, danh sách lựa chọn), không qua bộ phân loại ý định chung.
        if intent is None and field_review.asking(conv) and message and not message.startswith("__"):
            intent = intents.Intent("action", "field_review_answer", {"text": message})
        # Điền xong (thủ tục khai FREE_EDIT): "sửa ô ngày sinh của người chồng là …" lúc nào cũng sửa được, không cần đang
        # trong vòng hỏi ô trống — bắt TRƯỚC bộ phân loại chung (LLM hay hiểu chữ "sửa" là điều chỉnh giấy tờ).
        if (intent is None and message and not message.startswith("__")
                and field_review.route_edit(conv, get_procedure(conv.get("procedure_key") or ""), message)):
            intent = intents.Intent("action", "field_review_edit", {"text": message})
        # Đang hỏi đáp thành lập hộ kinh doanh: câu gõ/nói là câu trả lời, LLM riêng của vòng hỏi tự hiểu.
        if intent is None and hkd_tro_ly.asking(conv) and message and not message.startswith("__"):
            intent = intents.Intent("action", "hkd_answer", {"text": message})
        # Cùng lối với vòng bổ sung tờ khai, cho các ô còn trống ở bước Thông tin chủ hồ sơ.
        if intent is None and owner_review.asking(conv) and message and not message.startswith("__"):
            intent = intents.Intent("action", "owner_review_answer", {"text": message})
        # Đang chọn giấy tờ trong Ví cá nhân: câu nói số thứ tự ("chọn số 2 và 4", "bỏ số 3", "xong").
        if intent is None and flow.wallet_reuse.choosing(conv) and message and not message.startswith("__"):
            intent = intents.Intent("action", "wallet_answer", {"text": message})
        # Cổng Bắc Ninh đang hỏi cơ quan tiếp nhận: câu gõ/nói dò trên cả danh sách cơ quan đọc từ trang (thẻ chỉ gợi
        # ý vài dòng); không khớp rõ thì đi bộ phân loại chung như thường.
        if intent is None and flow.bac_ninh.agency_asking(conv) and message and not message.startswith("__"):
            picked = await flow.bac_ninh.match_agency(conv, message)
            if picked:
                intent = intents.Intent("action", "bn_agency_pick", {"value": picked})
        if message.startswith("__"):
            flow.clear_voice_options_if_pressed(conv, message)
        # Chế độ tiếng Mông: dịch câu tự do sang tiếng Việt trước khi hiểu câu (chat/hmong_translate.py). Đặt SAU các
        # nhánh trả lời ô tờ khai / cơ quan ở trên — họ tên, địa chỉ phải giữ nguyên chữ công dân nói.
        understood = message
        if (intent is None and message and not message.startswith("__")
                and (conv.get("lang") or "vi") == "hmong"):
            understood = await hmong_translate.understood_text(conv, message)
        # Câu nói về chuyển bước trên wizard ("bước tiếp theo" ở Thành phần hồ sơ, "gửi hồ sơ" ở bước nhận
        # kết quả) → lệnh tất định TRƯỚC bộ phân loại LLM (LLM từng hiểu là đổi thủ tục → reset hồ sơ).
        if intent is None and message and not message.startswith("__"):
            intent = flow.next_step_by_voice(
                conv, understood, req.client_context.page_context if req.client_context else None,
            )
        if intent is None:
            intent = await intents.resolve(understood, conv.get("state", "greet"), conv)
            if (intent.payload or {}).get("cach_noi"):
                logger.info("[cach_noi] %s state=%s nhan=%s chac=%s llm=%s ms=%s → %s:%s", conv["_id"], conv.get("state"),
                            intent.payload.get("cach_noi"), intent.payload.get("do_chac"), intent.payload.get("llm_calls"),
                            intent.payload.get("ms"), intent.kind, intent.value)
        reply = await flow.handle_turn(
            conv,
            intent,
            client_page_context=(req.client_context.page_context if req.client_context else None),
            free_text=bool(message) and not message.startswith("__"),
            client_url=str(req.client_context.url or "")[:2000] if req.client_context else "",
        )
    flow.update_voice_options(conv, reply)

    payload = _serialize(conv, reply)
    # Reply RỖNG (bot im lặng chờ trang) → không lưu history, không đè last_reply —
    # khôi phục phiên phải render lại được câu có nội dung gần nhất.
    if reply.replace_last:
        # Sửa tại chỗ: history phải khớp màn hình — bỏ dòng thao tác vừa rồi của người dùng (chỉ
        # là chỉnh dropdown) và THAY câu bot cuối cùng trạng thái, không thêm câu mới. Không thì
        # khôi phục phiên dựng lại đủ các câu hỏi cũ mà công dân chưa từng thấy nằm chồng lên nhau.
        if user_pushed and conv["history"] and conv["history"][-1].get("role") == "user":
            conv["history"].pop()
        store.drop_last_bot_history(conv, conv.get("state", ""))
    if reply.display_md or reply.cards or reply.chips:
        # Bong bóng phụ đứng trước câu chính (lead_message) cũng vào history — khôi phục phiên (mỗi lần trang tải
        # lại) mới dựng lại đủ, không mất cảnh báo đã hiện.
        for action in reply.actions or []:
            if isinstance(action, dict) and action.get("type") == "lead_message" and action.get("md"):
                store.push_history(conv, "bot", str(action["md"]), "bot")
        store.push_history(conv, "bot", reply.display_md, "bot")
        conv["last_reply"] = {
            k: payload[k] for k in ("display_md", "tts_text", "tts_lang", "chips", "cards", "state")
        }
    await store.save(conv)
    await _sync_dossier(conv)
    await resume.checkpoint(conv)
    await turn_log.record_turn(
        conv, source=req.source, message=message, display=display, understood=understood, intent=intent,
        state_before=state_before, payload=payload, replace_last=reply.replace_last,
        ms=int((time.monotonic() - turn_started) * 1000),
        url=str(req.client_context.url or "") if req.client_context else "",
        page_context=req.client_context.page_context if req.client_context else None,
    )

    if (settings.llm_debug and not archive_settings.enabled):
        logger.info("[assistant] %s src=%s state=%s msg=%r", conv["_id"], req.source, conv["state"], message[:120])
    return payload


def core_procedure_label(procedure_key: str) -> str | None:
    """Tên HÀNH CHÍNH thật của thủ tục (registry lõi).

    Registry Handfree có `shortLabel` riêng để hiển thị card chọn thủ tục ("Chứng thực chữ ký");
    báo cáo phải dùng tên đầy đủ ("Chứng thực chữ ký trong các giấy tờ, văn bản (áp dụng cho
    cả trường hợp...)"). Hai registry dùng CHUNG khóa nên tra thẳng bằng key.
    """
    return (get_core_procedure(procedure_key or "") or {}).get("label")


async def _sync_dossier(conv: dict, *, persist: bool = True) -> None:
    """Đổ mốc vòng đời hồ sơ sang collection `dossiers` (không TTL).

    `conversations` tự xoá sau 24h nên mọi mốc thời gian phải được sao ra ngoài ngay trong
    lượt chat, chứ không đợi lúc kết thúc. Chỉ chạy khi hồ sơ đã thực sự bắt đầu
    (_start_guide_login đã chấm mốc); phiên mới chào hỏi chưa chọn thủ tục thì bỏ qua.
    """
    if not conv.get("dossier_started_at"):
        return
    # Thời gian làm hồ sơ tính TỪ LÚC ĐĂNG NHẬP XONG (flow._login_ok_prefix). Nhánh nào chưa chấm
    # mốc đó thì lùi về mốc xác nhận thủ tục như trước.
    started_at = conv.get("logged_in_at") or conv["dossier_started_at"]
    # Chỉ vào sổ khi hồ sơ đã CÓ VIỆC THẬT: một lượt ĐIỀN hoặc ĐÍNH KÈM (flow.dossier_has_real_work).
    # Mốc bắt đầu của Handfree chấm ngay lúc xác nhận thủ tục (_start_guide_login), nên chọn thủ
    # tục rồi bỏ giữa chừng cũng đẻ ra một dòng rỗng — Auto Fill không có chuyện đó vì nó chỉ
    # upsert ở lượt /process và /attachments/plan.
    #
    # Bấm nộp KHÔNG phải việc thật: cán bộ mở sidebar Handfree, chọn thủ tục rồi làm bằng Auto
    # Fill thì Handfree vẫn bắt được cú bấm — trước đây thành một hồ sơ "đã nộp" rỗng, cùng lần
    # nộp bị đếm ở cả hai kênh. Cú bấm lúc chưa có việc thật bị BỎ HẲN (xoá khỏi phiên) để về sau
    # có điền/đính cũng không ghi bù mốc cũ; lần nộp thật sau đó là một cú bấm mới.
    #
    # `started_at` KHÔNG đổi sau lần ghi đầu: upsert_started dùng $setOnInsert.
    if not flow.dossier_has_real_work(conv):
        if conv.get("submit_clicked_at"):
            conv.update({"submit_clicked_at": None, "submit_clicked_source": "", "submit_click_id": "",
                         "submit_clicked_synced_at": None})
            if persist:
                await store.save(conv)
        return
    # Dính luôn: bước "bổ sung giấy tờ" reset trace_request_id về None, mất cờ thì các
    # lượt sau ngừng cập nhật tên công dân/nhãn thủ tục cho hồ sơ đã có trong sổ.
    conv["dossier_has_activity"] = True
    auth_user = conv.get("auth_user") or {}
    loc = conv.get("location") or {}
    procedure_key = conv.get("procedure_key") or ""
    proc = get_procedure(procedure_key) or {}
    await dossiers_repo.upsert_started(
        dossier_id=str(conv["_id"]),
        user_id=str(auth_user.get("id") or ""),
        username=auth_user.get("username"),
        name=auth_user.get("name") or None,
        procedure=procedure_key or None,
        # Tên HÀNH CHÍNH thật cho báo cáo, không phải shortLabel dùng ở card chọn thủ tục.
        procedure_label=core_procedure_label(procedure_key),
        province=loc.get("province"),
        ward=loc.get("ward"),
        started_at=started_at,
        # Tên công dân cho danh sách hồ sơ. Ưu tiên chủ hồ sơ đọc từ cổng; chưa có thì lấy
        # người yêu cầu trong form context. Rỗng thì repo bỏ qua, không xoá tên đã lưu.
        applicant_name=(
            (conv.get("owner_context") or {}).get("fullName")
            or (conv.get("form_context") or {}).get("applicantFullname")
        ),
    )
    clicked_at = conv.get("submit_clicked_at")
    if clicked_at and conv.get("submit_clicked_synced_at") != clicked_at:
        await dossiers_repo.add_submit_event(
            dossier_id=str(conv["_id"]),
            clicked_at=clicked_at,
            portal_host=conv.get("submit_portal_host"),
            portal_dossier_ref=conv.get("submit_dossier_ref"),
            click_id=conv.get("submit_click_id") or None,
            source=conv.get("submit_clicked_source") or None,
        )
        # Chống ghi lặp CHO CÙNG MỘT cú bấm: watcher/reload có thể phát lại. Mỗi cú bấm MỚI
        # có mốc thời gian mới nên vẫn vào nhật ký thành một sự kiện riêng — số hồ sơ đếm
        # theo số sự kiện, không được nuốt.
        conv["submit_clicked_synced_at"] = clicked_at
        if persist:
            await store.save(conv)


class SubmitClickBody(BaseModel):
    click_id: str = Field(min_length=1, max_length=64)
    clicked_at: int | None = None  # epoch ms — lần gửi lại có thể muộn so với cú bấm
    sent_at: int | None = None  # epoch ms giờ máy lúc gửi — bù đồng hồ máy quầy lệch; bản cũ không gửi
    host: str = Field(default="", max_length=200)
    ref: str = Field(default="", max_length=100)


# Chỉ các khoá mốc nộp — endpoint dưới đây ghi bằng $set từng khoá, không replace cả document.
_SUBMIT_FIELDS = (
    "submit_clicked_at", "submit_clicked_source", "submit_portal_host", "submit_dossier_ref",
    "submit_click_id", "submit_clicked_synced_at", "dossier_has_activity",
)


@router.post("/conversations/{conv_id}/submit-click")
async def record_submit_click(conv_id: str, body: SubmitClickBody, user: dict = Depends(require_auth)):
    """Cú bấm "Gửi hồ sơ" do BACKGROUND extension báo — không đi qua sidebar.

    Sidebar là iframe nằm trong trang cổng: cổng chuyển trang ngay khi bấm nộp thì iframe
    chết trước khi kịp gửi `__event:submit_clicked`, mốc nộp mất lặng lẽ. Background không
    chết theo trang. Sidebar còn sống vẫn gửi event của nó (để hiện phiếu đánh giá) — cùng
    `click_id` nên sổ hồ sơ chỉ ghi một lần.

    Không dựng lượt hội thoại, không đụng history/state/capabilities: lượt chat đang chạy dở
    `replace_one` cả document lúc kết thúc, ghi đè nguyên conversation ở đây là đè mất lượt đó
    (và ngược lại) → chỉ `$set` đúng các khoá mốc nộp.
    """
    from app.db.mongo import get_db

    conv = await access.get_owned_conversation(conv_id, user)
    if flow.submit_click_before_dossier(conv, body.clicked_at, body.sent_at) \
            or await dossiers_repo.click_recorded_elsewhere(body.click_id, conv_id):
        # Cú bấm của hồ sơ trước trên cùng tab tới trễ — không ghi thành lần nộp của hồ sơ này.
        return {"ok": True}
    if (conv.get("submit_clicked_source") == "text" and conv.get("submit_clicked_at")
            and not conv.get("submit_click_id")
            and not flow.submit_click_is_after_text(conv, body.clicked_at, body.sent_at)):
        # Mốc dò chữ đã ghi CHÍNH lần nộp này (xem flow._record_submit_click) — chỉ nâng nhãn.
        # Bấm SAU mốc đó là lần nộp khác (tab tách) → đi tiếp, ghi sự kiện mới.
        await get_db().conversations.update_one(
            {"_id": conv_id}, {"$set": {"submit_clicked_source": "click", "submit_click_id": body.click_id}})
        return {"ok": True}
    clicked_at = dossiers_repo.client_clicked_at(body.clicked_at, body.sent_at)
    if body.clicked_at is not None and body.sent_at is None:
        clicked_at = await dossiers_repo.settle_clicked_at(conv_id, clicked_at)
    conv.update({
        "submit_clicked_at": clicked_at,
        "submit_clicked_source": "click",
        "submit_portal_host": body.host,
        "submit_dossier_ref": body.ref,
        "submit_click_id": body.click_id,
    })
    await _sync_dossier(conv, persist=False)
    await get_db().conversations.update_one(
        {"_id": conv_id}, {"$set": {k: conv[k] for k in _SUBMIT_FIELDS if k in conv}})
    await resume.discard(conv)
    return {"ok": True}


@router.delete("/conversations/{conv_id}")
async def delete_conversation(conv_id: str, reason: str = "", user: dict = Depends(require_auth)):
    """Người dân bấm 'Cuộc trò chuyện mới' / 'Xóa dữ liệu' — phiên rời `conversations` NGAY, không chờ TTL.

    Có kho Spark: chuyển sang `conversations_ended` để archiver gửi kho (kèm nhật ký lượt) trong vài giây rồi
    xoá. Không có kho: xoá hẳn như trước.
    """
    from app.db.mongo import get_db

    conv = await access.get_owned_conversation(conv_id, user)
    # Đóng sổ hồ sơ TRƯỚC khi xoá phiên: hồ sơ không có submit_clicked_at = làm dở, và
    # closed_at cho biết bỏ dở lúc nào. `reason` do FE bản mới gửi (manual/idle/dvc-home/
    # continue); bản cũ không gửi thì để rỗng.
    await dossiers_repo.mark_closed(conv_id, reason)
    # Hết giờ chờ / cổng văng về trang chủ: giữ hồ sơ dở 30 phút để lượt sau khôi phục; lý do khác thì bỏ.
    await resume.on_close(conv_id, reason)
    if archive_settings.enabled:
        await turn_log.end_conversation(conv, reason)
    else:
        await turn_log.discard(conv_id)
    await get_db().conversations.delete_one({
        "_id": conv_id,
        "auth_user.id": str(user.get("id") or ""),
    })
    return {"ok": True}


class ClientLogBody(BaseModel):
    events: list[dict] = Field(default_factory=list, max_length=turn_log.MAX_CLIENT_EVENTS)


@router.post("/conversations/{conv_id}/client-log")
async def record_client_log(conv_id: str, body: ClientLogBody, user: dict = Depends(require_auth)):
    """Sự kiện chỉ phía sidebar thấy (giọng nói, đọc TTS, lỗi mạng, tải lại…) — vào nhật ký lượt của phiên.

    Nhận cả phiên vừa kết thúc mà archiver chưa gửi kho: sidebar xả hàng đợi ngay trước khi xoá phiên, lô có
    thể tới sau lệnh xoá.
    """
    from app.db.mongo import get_db

    conv = await store.get(conv_id)
    if conv is None:
        conv = await get_db()[turn_log.ENDED_COLL].find_one({"_id": conv_id}, {"auth_user": 1})
    if conv is None:
        return {"ok": True, "saved": 0}
    access.ensure_conversation_owner(conv, user)
    return {"ok": True, "saved": await turn_log.record_client_events(conv_id, body.events)}


@router.get("/conversations/{conv_id}/hkd-to-khai.docx")
async def hkd_to_khai_docx(conv_id: str, user: dict = Depends(require_auth)):
    """Tờ khai bản giấy (Mẫu số 1) của luồng hỏi đáp thành lập hộ kinh doanh không giấy tờ — dựng mỗi lần tải, không
    lưu file."""
    conv = await access.get_owned_conversation(conv_id, user)
    if (conv.get("hkd") or {}).get("mode") != "khong_giay":
        raise HTTPException(status_code=404, detail="Hội thoại này không có tờ khai hộ kinh doanh để tải.")
    content = hkd_to_khai.to_docx(hkd_tro_ly.to_khai_data(conv))
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": 'attachment; filename="giay-de-nghi-dang-ky-ho-kinh-doanh.docx"'})


@router.get("/conversations/{conv_id}")
async def get_conversation(conv_id: str, user: dict = Depends(require_auth)):
    conv = await access.get_owned_conversation(conv_id, user)
    return {
        "conversation_id": conv["_id"],
        "state": conv.get("state", "greet"),
        "lang": conv.get("lang", "vi"),
        "procedure_key": conv.get("procedure_key"),
        "location": conv.get("location", {}),
        "execution_subject": conv.get("execution_subject", "self"),
        "progress": flow.build_progress(conv),
        "awaiting_events": conv.get("awaiting_events", []),
        # Sidebar có thể bị dựng lại sau full navigation. Trả id phiên để nó nối lại WS;
        # attach_plan đã lưu trong conversation sẽ được page_status lấy lại nếu lỡ mất event.
        "upload_session_id": conv.get("upload_session_id"),
        "last_reply": _last_reply_for_restore(conv),
        # Đuôi hội thoại để render lại khung chat (bỏ system event + mọi lệnh máy còn sót).
        "history": [
            {"role": h["role"], "text": h["text"]}
            for h in conv.get("history", [])[-30:]
            if h.get("source") != "system" and not str(h.get("text", "")).startswith("__")
        ],
    }
