"""Bổ sung ô còn trống ngay trên tờ khai eForm sau khi điền.

Điền xong, extension tô từng ô: có giá trị → xanh, trống không bắt buộc → cam, trống bắt buộc → đỏ, rồi
báo số ô kèm báo cáo điền. Còn ô trống thì có nút "Bổ sung các thông tin còn thiếu": trợ lý đi lần lượt
từng ô trống từ trên xuống (con trỏ tới ô, hỏi), công dân nói/gõ, LLM hiểu câu trả lời, extension điền
đúng ô đó rồi tìm ô kế tiếp.

    fill_report(review) → [Bổ sung…] → field_review_next → __event:field_review_focus{field}
        → hỏi → câu trả lời → field_review_next{apply} → __event:field_review_focus{applied, field} → …

Bật khi thủ tục có app/pipelines/<tên>/handfree/field_review.py (xem registry.py) VÀ extension khai cờ
supportsFieldReview. Trang nộp một trang của Cổng DVC quốc gia (luồng "tu-phap-moi", form SurveyJS) cần thêm cờ
supportsFieldReviewSurvey (content/field-review-surveyjs.js): ở đó điền xong là tự đính kèm, nên nút "Bổ sung…"
chỉ mời sau khi đính xong và bước kế tiếp là chọn hình thức nhận kết quả (không có Xem trước / Xác nhận).
Extension khai thêm supportsFlowV2 (luồng bản 2 của trang một trang): kết luận sau điền + đính chỉ cho nút đi
tiếp khi tờ khai đủ ô bắt buộc; công dân tự gõ trên cổng thì extension đếm lại (__event:field_review_status) và
trợ lý hiện nút khi ô bắt buộc về 0.
Cổng liên thông (form Angular, chat/lien_thong.py) cần thêm cờ supportsLienThongFlow
(content/field-review-angular.js): đủ ô bắt buộc thì bước kế tiếp là "Xem lại các tờ khai chi tiết". Cổng Bộ Xây dựng
(tờ khai Form.io, chat/bxd) cần cờ supportsBxdFlow (content/bxd/field-review-formio.js): bước kế tiếp là "Thành phần
hồ sơ". Cổng Bắc Ninh (4 tab cùng trang, chat/bac_ninh.py) cần cờ supportsBacNinhTabFlow
(content/bacninh/field-review.js): bước kế tiếp là tab sau (khối ủy quyền → Nhập đơn đăng ký → Thành phần hồ sơ).
Cổng Bộ VHTTDL (form liz, registry lizFlow) cũng là trang một trang (chat/tu_phap_moi.py) nhưng đọc ô bằng
content/liz/field-review.js → cần cờ supportsLizFlow thay cho supportsFieldReviewSurvey; đủ ô thì bước kế tiếp là
[Tiếp tục] (tích cam kết, hỏi bưu điện). Extension khai thêm supportsLizCommitSelf: điền + đính xong là dặn cần tích ô cam
kết + nút cam "Tích ô cam kết" (trợ lý tích; extension theo dõi ô, báo lại khi ô được tích) rồi mới hiện nút Lưu và nộp hồ
sơ (chat/tu_phap_moi.py).
Cổng DVC Bộ Công an (registry bcaPortal, trang jQuery + select2, form + đính kèm + nộp cùng một trang) đọc ô bằng
content/bca/field-review.js → cần cờ supportsBcaFlow; không cần file field_review.py riêng (ô bắt buộc = dấu * trên
nhãn của cổng). Đủ ô bắt buộc thì nút đi tiếp là "Đính kèm giấy tờ" (trang có mục đính kèm) hoặc tích ô cam kết +
"Nộp hồ sơ" (flow.py, nhánh _bca_*).
eForm Nth cổng DVC Bộ Công an (dichvucong.bocongan.gov.vn: hộ chiếu, mẫu con dấu, thị thực, thẻ tạm trú — form + bảng Thành
phần hồ sơ thường cùng trang) dùng chung bộ đọc content/bca/field-review.js → cần cờ supportsBcaNthReview. Không có Xem
trước; nút đi tiếp là "Đồng ý và tiếp tục" (lệnh lc_next, chat/lai_chau.py), chỉ hiện khi đủ ô bắt buộc (user 19/11/2026).
Chế độ tiếng Mông chỉ bật cho thủ tục khai HMONG + HMONG_LABELS (nhãn ô / tên phần tiếng Mông theo tên ô, registry.py):
câu có bản Mông cùng tên trong script_mong, câu trả lời dịch sang tiếng Việt (hmong_translate) trước khi hiểu.
"""
import json
import re
import unicodedata
from contextvars import ContextVar

from app.channels.handfree.chat import script_vi as vi
from app.channels.handfree.chat.field_review import agent, registry, v2
from app.channels.handfree.chat import intents
from app.channels.handfree.chat.intents import Intent, fold

CAPABILITY = "supportsFieldReview"
SURVEY_CAPABILITY = "supportsFieldReviewSurvey"
FLOW_V2_CAPABILITY = "supportsFlowV2"
LIEN_THONG_CAPABILITY = "supportsLienThongFlow"
BXD_CAPABILITY = "supportsBxdFlow"
BAC_NINH_CAPABILITY = "supportsBacNinhTabFlow"
LIZ_CAPABILITY = "supportsLizFlow"
LIZ_COMMIT_CAPABILITY = "supportsLizCommitSelf"
OTHER_TEXT_CAPABILITY = "supportsFieldReviewOtherText"
NESTED_CAPABILITY = "supportsFieldReviewNested"
BCA_CAPABILITY = "supportsBcaFlow"
BCA_NTH_CAPABILITY = "supportsBcaNthReview"
# Sửa tự do (FREE_EDIT): bộ đọc SurveyJS nhận noAutoFocus — điền / đọc tờ khai mà không tự đưa con trỏ tới ô trống kế tiếp.
FREE_EDIT_CAPABILITY = "supportsFieldFreeEdit"
# Sửa tự do trên tờ khai eForm cũ (tư pháp "tu-phap": khai sinh / kết hôn / khai tử…): bộ đọc content/field-review.js
# nhận noAutoFocus. Bản extension chỉ có supportsFieldFreeEdit thì bộ đọc eForm còn tự đưa con trỏ tới ô trống kế tiếp.
FREE_EDIT_EFORM_CAPABILITY = "supportsFieldFreeEditEform"
# Sửa tự do trên tờ khai Form.io cổng iGate các Bộ (luồng bxdFlow: Bộ Y tế…): bộ đọc content/bxd/field-review-formio.js
# nhận noAutoFocus và gửi ô cổng khoá (locked) trong catalog. Bản cũ còn tự đưa con trỏ tới ô trống kế tiếp.
FREE_EDIT_FORMIO_CAPABILITY = "supportsFieldFreeEditFormio"
_BCA_NTH_HOST = "dichvucong.bocongan.gov.vn"
# Cổng Bộ Công an: bộ đọc tự nhận ô bắt buộc theo dấu * của cổng → thủ tục không cần khai REQUIRED riêng.
_BCA_CONFIG = {"required": (), "noSection": (), "noAsk": (), "zeroIsEmpty": (), "textDates": (), "lookup": ()}
_COMMANDS = {"field_review_start", "field_review_skip", "field_review_stop", "field_review_back",
             "field_review_answer", "field_review_pick", "field_review_reload", "field_review_owner_next",
             "field_review_preview", "field_review_preview_report", "field_review_preview_close",
             "field_review_confirm", "field_review_confirm_report", "field_review_edit", *v2.COMMANDS}
# Đang ở Kê khai mà công dân nói "xong rồi / xem trước / đính kèm đi" → bước kế tiếp là Xem trước → Xác nhận
# trên cổng (không có lệnh nào khác đưa được sang Thành phần hồ sơ).
_NEXT_STEP_INTENTS = {("action", "confirm_review"), ("action", "request_attach")}
# Lệnh của chính vòng hỏi từng ô: nói / bấm ra lúc đang hỏi thì xử lý trong vòng; tới khi vòng đã dừng thì mời bổ sung lại.
_IN_LOOP = {"field_review_skip", "field_review_back", "field_review_stop", "field_review_pick", "field_review_reload",
            "field_review_v2_yes", "field_review_v2_no"}
# Pha riêng cho cú bấm "Bước tiếp theo" ở bước chủ hồ sơ (dùng lại engine guided_click_next của extension)
# để báo cáo quay về đây, không lẫn với luồng dẫn từng bước (guided_steps) của thủ tục khác.
OWNER_PHASE = "field_review_owner"
_FEW_CHOICES = 6  # ô có tới chừng này lựa chọn thì đọc hết lựa chọn trong câu hỏi + hiện nút chọn
# Có lựa chọn dài hơn chừng này ký tự (vd sáu trường hợp tình trạng hôn nhân) thì không liệt kê, không đọc, không
# hiện nút chọn — hỏi như ô gõ tự do; LLM vẫn khớp câu trả lời vào đúng một dòng của danh sách.
_LONG_CHOICE = 40


def _few_short_choices(options: list[str]) -> bool:
    return 0 < len(options) <= _FEW_CHOICES and all(len(o) <= _LONG_CHOICE for o in options)
_MAX_OPTIONS = 400
_MAX_TEXT = 160


def config(proc: dict | None) -> dict | None:
    found = registry.get((proc or {}).get("key"))
    return found if found is not None or not (bca(proc) or bca_nth(proc)) else _BCA_CONFIG


def single_page(proc: dict | None) -> bool:
    return (proc or {}).get("flowProfile") == "tu-phap-moi" or liz(proc)


def bca(proc: dict | None) -> bool:
    """Cổng DVC Bộ Công an (dancuquocgia): form, đính kèm, ô cam kết và nút nộp cùng một trang."""
    return bool((proc or {}).get("bcaPortal"))


def bca_nth(proc: dict | None) -> bool:
    """eForm Nth cổng DVC Bộ Công an (dichvucong.bocongan.gov.vn) có điền form + đính kèm: hộ chiếu 1.001456, mẫu con
    dấu 2.001428, thị thực 1.001194, thẻ tạm trú 1.003460 (cùng điều kiện flow._bca_nth)."""
    proc = proc or {}
    return (proc.get("mode") != "attach" and bool(proc.get("hasAttachmentStep"))
            and _BCA_NTH_HOST in ((proc.get("detect") or {}).get("urlScope") or []))


def _one_page(proc: dict | None) -> bool:
    """Trang không có Xem trước / chuyển bước: trang nộp một trang (tư pháp mới, liz) và cổng Bộ Công an."""
    return single_page(proc) or bca(proc) or bca_nth(proc)


def liz(proc: dict | None) -> bool:
    """Cổng Bộ VHTTDL (form liz, một trang): đủ ô bắt buộc → Tiếp tục (tích cam kết, hỏi bưu điện) → nộp."""
    return bool((proc or {}).get("lizFlow"))


def liz_commit_self(conv: dict | None, proc: dict | None) -> bool:
    """Cổng liz, chặng ô cam kết riêng: nút cam "Tích ô cam kết" (trợ lý tích khi công dân bấm), extension báo khi ô được
    tích; nút nộp không tích hộ. Câu chỉ có bản tiếng Việt → chế độ Mông giữ luồng cũ."""
    conv = conv or {}
    caps = conv.get("client_capabilities") or {}
    return (liz(proc) and caps.get(LIZ_CAPABILITY) is True and caps.get(LIZ_COMMIT_CAPABILITY) is True
            and (conv.get("lang") or "vi") != "hmong")


def liz_commit_label(proc: dict | None) -> str:
    return str(((proc or {}).get("lizFlow") or {}).get("commitLabel") or "")


def liz_commit_watch_action(proc: dict | None) -> dict:
    """Extension theo dõi ô cam kết (không cuộn, không chỉ): công dân tự tích / bỏ tích trên trang thì báo lại
    __action:liz_commit_report; ô đã tích sẵn thì báo ngay."""
    return {"type": "liz_commit_watch", "commitLabel": liz_commit_label(proc)}


def lien_thong(proc: dict | None) -> bool:
    """Cổng liên thông (form Angular, 6 bước): đủ ô bắt buộc → "Xem lại các tờ khai chi tiết"."""
    return bool((proc or {}).get("lienThongFlow"))


def bxd(proc: dict | None) -> bool:
    """Cổng Bộ Xây dựng (tờ khai Form.io, wizard 4 bước): đủ ô bắt buộc → "Thành phần hồ sơ"."""
    return bool((proc or {}).get("bxdFlow"))


def lien_thong_supported(caps: dict, proc: dict | None) -> bool:
    """Extension chạy được luồng 6 bước cho thủ tục liên thông này. Thủ tục thêm sau khai cờ riêng ở
    lienThongFlow.capability: bản cũ đã khai supportsLienThongFlow nhưng chưa xử lý được trang của thủ tục đó."""
    extra = ((proc or {}).get("lienThongFlow") or {}).get("capability")
    return caps.get(LIEN_THONG_CAPABILITY) is True and (not extra or caps.get(extra) is True)


def bxd_supported(caps: dict, proc: dict | None) -> bool:
    """Extension chạy được luồng 4 bước trên cổng của thủ tục. Cổng thêm sau khai cờ riêng ở bxdFlow.capability: bản cũ
    trên chợ đã khai supportsBxdFlow nhưng content/bxd/*.js của nó không chạy trên host đó."""
    extra = ((proc or {}).get("bxdFlow") or {}).get("capability")
    return caps.get(BXD_CAPABILITY) is True and (not extra or caps.get(extra) is True)


def bac_ninh(proc: dict | None) -> bool:
    """Cổng Bắc Ninh (Liferay, 4 tab cùng trang): đi tiếp là sang tab sau."""
    return bool((proc or {}).get("bacNinhTabFlow"))


def active(conv: dict, proc: dict | None) -> bool:
    caps = conv.get("client_capabilities") or {}
    return (
        config(proc) is not None
        and caps.get(CAPABILITY) is True
        and (not single_page(proc) or liz(proc) or caps.get(SURVEY_CAPABILITY) is True)
        # Ô liz chỉ content/liz/field-review.js đọc được.
        and (not liz(proc) or caps.get(LIZ_CAPABILITY) is True)
        # Ô trang Bộ Công an (input/select2 theo id) chỉ content/bca/field-review.js đọc được.
        and (not bca(proc) or caps.get(BCA_CAPABILITY) is True)
        # Ô eForm Nth cổng bocongan (bootstrap-select) — bộ đọc content/bca/field-review.js bản chạy thêm host này.
        and (not bca_nth(proc) or caps.get(BCA_NTH_CAPABILITY) is True)
        # Extension chỉ có bộ đọc eForm / SurveyJS không đọc được form Angular của cổng liên thông.
        and (not lien_thong(proc) or lien_thong_supported(caps, proc))
        # Tờ khai Form.io của cổng Bộ Xây dựng chỉ bộ đọc content/bxd/field-review-formio.js đọc được.
        and (not bxd(proc) or bxd_supported(caps, proc))
        # Ô eForm / khối ủy quyền của cổng Bắc Ninh chỉ bộ đọc content/bacninh/field-review.js đọc được.
        and (not bac_ninh(proc) or caps.get(BAC_NINH_CAPABILITY) is True)
        # Tờ khai có khối lồng (khối mẹ / cha nuôi): bản đọc eForm cũ tách khối như khối địa chỉ → hỏi sai ô.
        and (not (config(proc) or {}).get("nested") or caps.get(NESTED_CAPABILITY) is True
             or (config(proc) or {}).get("nestedOptional") is True)
        # Chế độ Mông chỉ bật cho thủ tục đã có nhãn ô tiếng Mông (HMONG trong cấu hình thủ tục).
        and ((conv.get("lang") or "vi") != "hmong" or (config(proc) or {}).get("hmong") is True)
    )


def legacy_wizard(proc: dict | None) -> bool:
    """Tư pháp form cũ: tờ khai eForm → Xem trước → Xác nhận → Thành phần hồ sơ (profile "tu-phap")."""
    return (proc or {}).get("flowProfile") == "tu-phap"


def flow_v2(conv: dict, proc: dict | None) -> bool:
    caps = conv.get("client_capabilities") or {}
    if lien_thong(proc) or bxd(proc) or bac_ninh(proc) or bca(proc) or bca_nth(proc):
        return active(conv, proc)
    return ((single_page(proc) or legacy_wizard(proc)) and active(conv, proc)
            and caps.get(FLOW_V2_CAPABILITY) is True)


def _wizard_form(proc: dict | None) -> bool:
    """Bước kế tiếp sau tờ khai là một nút trên cổng (form cũ: Xem trước; liên thông: Xem lại tờ khai; Bộ Xây dựng:
    Tiếp tục sang Thành phần hồ sơ)."""
    return legacy_wizard(proc) or lien_thong(proc) or bxd(proc) or bac_ninh(proc)


def asking(conv: dict) -> bool:
    return bool((conv.get("field_review") or {}).get("current"))


# ── Sửa tự do (FREE_EDIT) ──
# Điền xong, trước khi nộp, công dân nói / gõ "tôi muốn sửa ô ngày sinh của người chồng là ngày 11 tháng 12 năm 1999"
# lúc nào cũng được (không cần đang trong vòng hỏi ô trống, gõ được khi mic hỏng):
#     router: route_edit → __action field_review_edit{text}
#       → field_review_next{catalog, noAutoFocus}: extension đọc cả tờ khai (nhãn, phần, giá trị), không đưa con trỏ đi
#       → v2.on_focus: agent điều phối chọn ô theo nhãn + phần → agent chuyên môn đọc giá trị → extension điền đúng ô
#       → hết hàng đợi: "Đã sửa …" + nút đi tiếp như trước khi sửa (_edit_finish).
# Agent hỏi lại / đọc lại chờ xác nhận thì câu sau của công dân vẫn vào lượt sửa (route_edit); câu khác hẳn thì lượt sửa
# đóng và câu đi đường thường. Form SurveyJS trang một trang, tờ khai eForm cũ khi còn ở Kê khai và tờ khai Form.io cổng
# iGate các Bộ khi còn ở bước 1 Thông tin hồ sơ (bộ đọc biết noAutoFocus — eForm cần thêm cờ supportsFieldFreeEditEform,
# Form.io cờ supportsFieldFreeEditFormio), chỉ tiếng Việt. Vòng hỏi ô
# trống của thủ tục giữ nguyên bản đang khai (bản 1 nếu không có FIELD_REVIEW_V2) — chỉ lượt sửa dùng agent bản 2.
# Động từ sửa khớp trên chữ CÓ dấu (giọng nói luôn ra chữ có dấu): bỏ dấu thì "thấy" = "thay", "đợi" = "doi", "Sài Gòn"
# = "sai". Công dân gõ không dấu cả câu mới khớp bản bỏ dấu.
_EDIT_VERB = re.compile(r"(?<!\w)(sửa|đổi|chỉnh|thay đổi|điền lại|ghi lại|nhập lại|gõ lại|cập nhật|sai|nhầm)(?!\w)")
_EDIT_VERB_PLAIN = re.compile(r"\b(sua|doi|chinh|thay doi|dien lai|ghi lai|nhap lai|go lai|cap nhat|sai|nham)\b")
# Lệnh có sẵn của bước dùng cùng động từ (điều chỉnh giấy tờ, đổi cách nhận kết quả, chụp lại…) → không phải sửa ô.
_EDIT_NOT = re.compile(r"\b(giay to|tep|file|hinh anh|buc anh|tam anh|chup|scan|quet|dinh kem|thu tuc|ket qua|ngon ngu|"
                       r"tieng mong|tai khoan|dang xuat|danh gia|nut)\b")
# Tên ô trên tờ khai có chữ "giấy tờ" (Loại / Số giấy tờ tùy thân, Tên giấy tờ hộ tịch…): bỏ trước khi xét _EDIT_NOT, không
# thì "sửa số giấy tờ tùy thân của mẹ" bị coi là lệnh điều chỉnh giấy tờ đã gửi (09/12: rơi sang vòng Bổ sung, hỏi Số điện
# thoại).
_FIELD_WITH_DOCS_WORD = re.compile(r"\b(so |loai |ten |ngay cap |noi cap |co quan cap )?giay to "
                                   r"(tuy than|ho tich|chung minh|dinh danh)\b")
# Một mình động từ (nút "Điền lại", "sai rồi") không nêu ô nào → không mở lượt sửa.
_EDIT_BARE = re.compile(r"(toi muon |em muon |cho |hay )?(sua|sua lai|doi|doi lai|dien lai|dien lai di|dien lai to khai|"
                        r"dien lai tu dau|sai|sai roi|nham|nham roi)( di| a| nhe)?")


# Lời điền một ô cụ thể ("bổ sung cho tôi ngày tháng năm sinh của mẹ là 11/11/1911", "điền số điện thoại 0912…") cũng
# là lượt sửa tự do — 10/12: không có chữ "sửa" nên rơi xuống bộ phân loại chung, LLM hiểu chữ "bổ sung" là nút "Bổ
# sung các thông tin còn thiếu" và mở vòng hỏi từ ô trống đầu tiên (Số điện thoại người nộp). Phân biệt với lời mở vòng
# hỏi: phải nêu TÊN Ô (cụm tên ô quen dùng / nguyên tên một ô trên tờ khai) hoặc GIÁ TRỊ có chữ số sau "là / thành /
# bằng". "Bổ sung các thông tin còn thiếu", "bổ sung thông tin", "điền tiếp các ô trống" vẫn là vòng hỏi.
_FILL_VERB = re.compile(r"(?<!\w)(bổ sung|điền|thêm|nhập|ghi)(?!\w)")
_FILL_VERB_PLAIN = re.compile(r"\b(bo sung|dien|them|nhap|ghi)\b")
_FIELD_NOUN = re.compile(r"\b(ngay sinh|ngay thang nam sinh|nam sinh|ho ten|ho va ten|ho chu dem ten|ten|so dien thoai|"
                         r"dien thoai|sdt|email|thu dien tu|dia chi|que quan|noi sinh|noi cu tru|noi o|thuong tru|tam tru|"
                         r"dan toc|quoc tich|gioi tinh|ton giao|nghe nghiep|so dinh danh|dinh danh|can cuoc|cccd|cmnd|"
                         r"ho chieu|ngay cap|noi cap|quan he|so dang ky|ngay dang ky|noi dang ky)\b")
_FILL_VALUE = re.compile(r"\b(la|thanh|bang)\b\D{0,12}\d")
# Lời mở vòng hỏi ô trống: "thông tin còn thiếu", "các ô còn trống"… (kể cả có nhắc tên ô: "điền các ô trống như địa
# chỉ") — trừ khi đã nói kèm giá trị.
_FILL_GAP = re.compile(r"\b(thong tin|o|truong|muc|cho)( con)? (thieu|trong)\b|\bcon (thieu|trong)\b")


def _fill_nouns(folded: str) -> list[str]:
    return [m.group(1) for m in _FIELD_NOUN.finditer(folded)]


def _catalog_named(st: dict, folded: str) -> list[str]:
    said = f" {_label_words(folded)} "
    return [name for field in st.get("catalog") or []
            if len(name := _label_words(field.get("label"))) >= 8 and f" {name} " in said]


def _fill_words(text: str, st: dict | None = None) -> bool:
    """Lời ĐIỀN một ô cụ thể (bổ sung / điền / thêm / nhập / ghi + tên ô hoặc giá trị) — không phải lời mở vòng hỏi."""
    folded = fold(text)
    lower = unicodedata.normalize("NFC", re.sub(r"\s+", " ", str(text or ""))).strip().lower()
    verb = _FILL_VERB_PLAIN.search(folded) if lower == folded else _FILL_VERB.search(lower)
    if not verb or _EDIT_NOT.search(_FIELD_WITH_DOCS_WORD.sub(" ", folded)):
        return False
    if _FILL_VALUE.search(folded):
        return True
    if _FILL_GAP.search(folded):
        return False
    return bool(_fill_nouns(folded) or _catalog_named(st or {}, folded))


def free_edit(conv: dict, proc: dict | None) -> bool:
    caps = (conv or {}).get("client_capabilities") or {}
    # Trang một trang SurveyJS (bộ đọc field-review-surveyjs.js), tờ khai eForm cũ (field-review.js, cờ riêng) hoặc tờ khai
    # Form.io cổng iGate các Bộ (bxd/field-review-formio.js, cờ riêng).
    page = ((single_page(proc) and not liz(proc))
            or (legacy_wizard(proc) and caps.get(FREE_EDIT_EFORM_CAPABILITY) is True)
            or (bxd(proc) and caps.get(FREE_EDIT_FORMIO_CAPABILITY) is True))
    return (bool((config(proc) or {}).get("freeEdit")) and page
            and caps.get(FREE_EDIT_CAPABILITY) is True and active(conv, proc) and ((conv or {}).get("lang") or "vi") == "vi")


def _edit_page(conv: dict, proc: dict | None, st: dict) -> bool:
    """Tờ khai đang mở trên trang để sửa: trang một trang sau điền (rà / đính xong); eForm cũ chỉ khi còn ở Kê khai —
    đã mở Xem trước hay sang Thành phần hồ sơ thì tờ khai không còn trên trang. Điền xong mà bật tự đính kèm thì trạng
    thái là "attaching" dù vẫn ở Kê khai (chờ Xem trước / Xác nhận) — như _waiting_ready. Form.io cổng iGate các Bộ: chỉ
    khi trang đang ở bước 1 Thông tin hồ sơ (sang Thành phần hồ sơ là tờ khai rời trang; quay lại bước 1 thì sửa được
    tiếp, kể cả đã đính xong)."""
    if bxd(proc):
        return (conv.get("state") in {"reviewing", "attaching", "done"}
                and int((conv.get("bxd") or {}).get("at") or 0) == 1)
    if legacy_wizard(proc):
        return (conv.get("state") in {"reviewing", "attaching"} and conv.get("docs_target") == "declaration"
                and not st.get("preview_open") and not conv.get("attachment_plan_started"))
    return conv.get("state") in {"reviewing", "done"}


def _edit_words(text: str) -> bool:
    folded = fold(text)
    lower = unicodedata.normalize("NFC", re.sub(r"\s+", " ", str(text or ""))).strip().lower()
    verb = _EDIT_VERB_PLAIN.search(folded) if lower == folded else _EDIT_VERB.search(lower)
    return bool(verb) and not _EDIT_NOT.search(_FIELD_WITH_DOCS_WORD.sub(" ", folded))


# Lời nhờ quay lại ô vừa điền của vòng hỏi ô trống ("sửa lại ô vừa rồi") — vòng hỏi tự lo, không mở lượt sửa.
_LOOP_BACK = re.compile(r"\b(vua dien|vua roi|vua nay|o truoc|lui lai|quay lai)\b")


def _label_words(label) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", fold(label))).strip()


def _names_other_field(st: dict, text: str) -> bool:
    """Câu trả lời trong vòng hỏi ô trống nêu nguyên tên MỘT Ô KHÁC trên tờ khai (bản đồ tờ khai extension gửi) mà không
    nêu tên ô đang hỏi — vd đang hỏi "Số điện thoại" mà nói "số giấy tờ tùy thân của mẹ là …": không được hiểu là số
    điện thoại. So nguyên cụm tên ô (tất định), tên quá ngắn ("Số", "Tên") không tính."""
    said = f" {_label_words(text)} "
    current = st.get("current") or {}
    own = _label_words(current.get("label"))
    if own and f" {own} " in said:
        return False
    for field in st.get("catalog") or []:
        name = _label_words(field.get("label"))
        if field.get("key") != current.get("key") and len(name) >= 8 and name != own and f" {name} " in said:
            return True
    return False


def _edit_in_loop(conv: dict, proc: dict | None, st: dict, text: str) -> bool:
    """Đang hỏi một ô của vòng Bổ sung (bản 1) mà công dân nói sửa / nêu một ô khác → chuyển sang lượt sửa tự do (agent
    tìm ô theo tên + phần trên cả tờ khai) thay vì hiểu câu đó là giá trị của ô đang hỏi."""
    if st.get("edit") or not free_edit(conv, proc):
        return False
    folded = fold(text)
    if _names_other_field(st, text) or _fill_other_field(st, text):
        return True
    return _edit_words(text) and not _EDIT_BARE.fullmatch(folded) and not _LOOP_BACK.search(folded)


def _fill_other_field(st: dict, text: str) -> bool:
    """Đang hỏi một ô mà công dân nói điền / bổ sung một Ô KHÁC ("bổ sung ngày sinh của mẹ là …" lúc đang hỏi Số điện
    thoại). Nêu đúng ô đang hỏi ("điền số điện thoại là …") hay chỉ đọc giá trị thì vẫn là câu trả lời của ô đó."""
    if not _fill_words(text, st):
        return False
    folded = fold(text)
    own = _label_words((st.get("current") or {}).get("label"))
    if own and f" {own} " in f" {_label_words(text)} ":
        return False
    return any(name not in own for name in _fill_nouns(folded) + _catalog_named(st, folded))


def _submitted(conv: dict) -> bool:
    return bool(conv.get("submit_clicked_at") or conv.get("submitted_completed"))


def _edit_open(st: dict) -> bool:
    return bool(st.get("running") and st.get("edit"))


def _close_edit(st: dict) -> None:
    """Đóng lượt sửa tự do (giữ nhật ký sửa để lượt sau "để như cũ" còn biết giá trị cũ)."""
    st.update(running=False, current=None)
    for key in ("edit", "v2", "confirm", "thread", "ask_override", "queue", "inflight", "matching", "held", "return_key",
                "specialist_thread", "focus_sent"):
        st.pop(key, None)


def route_edit(conv: dict, proc: dict | None, text: str) -> bool:
    """Router hỏi câu tự do này có phải lời sửa ô trên tờ khai không (True → __action field_review_edit). Đang mở lượt
    sửa: câu trả lời cho câu hỏi lại / lời xác nhận vẫn vào lượt sửa; câu khác hẳn thì đóng lượt sửa (False)."""
    st = (conv or {}).get("field_review") or {}
    if _edit_open(st):
        if (st.get("confirm") or st.get("thread") or st.get("ask_override") or _edit_words(text)
                or _fill_words(text, st)):
            return True
        _close_edit(st)
        return False
    if not text or not (_edit_words(text) or _fill_words(text, st)) or _EDIT_BARE.fullmatch(fold(text)):
        return False
    return (free_edit(conv, proc) and bool(st.get("stats")) and not st.get("running")
            and _edit_page(conv, proc, st) and not _submitted(conv))


def _edit_start(proc: dict | None, st: dict, text: str):
    """Mở lượt sửa: xin extension đọc cả tờ khai trước (catalog), câu nói chờ ở st["edit"] tới khi tờ khai về."""
    from app.channels.handfree.chat.flow import Reply

    st.update(running=True, current=None, skip=[], intro=False, visited=[], single_page=_one_page(proc),
              asked_where="", required_first=True, phase_chips=[], told_how=True)
    for key in ("pending", "skipped_label", "back_label", "last", "optional_said", *v2.STATE_KEYS):
        if key != "log":
            st.pop(key, None)
    st.update(v2=True, optional_go=True, edit={"open": True, "text": text})
    r = Reply()
    r.actions = [_next_action(proc, st)]
    return r


def _edit_finish(conv: dict, proc: dict | None, st: dict, lead: tuple[str, str]):
    """Hết việc của lượt sửa: kết quả sửa + nút đi tiếp của trang như trước khi sửa. Sửa xong mà tờ khai vừa đủ ô bắt
    buộc (chưa báo đủ lần nào) thì báo đủ luôn."""
    from app.channels.handfree.chat.flow import Reply

    _close_edit(st)
    stats = st.get("stats") or {}
    if flow_v2(conv, proc) and not stats.get("required") and not st.get("ready_said") and _waiting_ready(conv, proc, st):
        md, tts = _ready(proc, st, conv)
        r = Reply(md, tts.strip())
    else:
        r = Reply(*_say(vi.FR_EDIT_MORE))
    r.actions = [{"type": "field_review_stop"}]
    r.chips = next_chips(conv, proc, [dict(c) for c in st.get("chips") or []])
    return _with_lead(r, lead)


def _edit_hint(conv: dict, proc: dict | None, st: dict) -> tuple[str, str]:
    """Một lần mỗi lượt điền, ở khung kết luận: nhắc công dân sửa được ô bất kỳ bằng lời / gõ."""
    if not free_edit(conv, proc) or st.get("edit_hint_said"):
        return "", ""
    st["edit_hint_said"] = True
    return _say(vi.FR_EDIT_HINT)


def _required(proc: dict | None) -> list[str]:
    return [str(name) for name in (config(proc) or {}).get("required") or [] if str(name).strip()]


def _no_section(proc: dict | None) -> set[str]:
    return {str(name) for name in (config(proc) or {}).get("noSection") or []}


def _copy_pair(proc: dict | None) -> tuple[str, ...]:
    """(ô Đề nghị cấp bản sao, ô số lượng) — rỗng nếu thủ tục không khai."""
    return tuple(str(name) for name in (config(proc) or {}).get("copyQuantity") or [])


def _other_text(conv: dict, proc: dict | None) -> dict:
    """{ô tích: (lựa chọn "Khác", ô ghi chữ đi kèm)} — chỉ khi extension điền được ô đi kèm (apply.extra)."""
    if (conv.get("client_capabilities") or {}).get(OTHER_TEXT_CAPABILITY) is not True:
        return {}
    return dict((config(proc) or {}).get("otherText") or {})


def _no_ask(proc: dict | None) -> list[str]:
    return [str(name) for name in (config(proc) or {}).get("noAsk") or []]


def _form_rules(proc: dict | None) -> dict:
    """Danh sách ô theo thủ tục mà extension cần khi tô / tìm ô (chỉ gửi khoá có giá trị)."""
    cfg = config(proc) or {}
    rules = {"noAsk": _no_ask(proc),
             **{key: [str(name) for name in cfg.get(key) or []]
                for key in ("zeroIsEmpty", "textDates", "lookup", "nested", "mirror")}}
    return {key: names for key, names in rules.items() if names}


def fill_action_extra(conv: dict, proc: dict | None) -> dict | None:
    """Kèm vào action fill_fields: extension tô 3 màu và đếm ô sau khi điền."""
    if not active(conv, proc):
        return None
    return {"required": _required(proc), **_form_rules(proc), **_bca_commit_rule(proc)}


def _bca_commit_rule(proc: dict | None) -> dict:
    """Cổng Bộ Công an: ô cam kết cuối trang để extension theo dõi — công dân tự tích / bỏ tích thì báo lại
    (__event:commit_result source "page") cho trợ lý hiện / rút nút Nộp hồ sơ."""
    if not bca(proc):
        return {}
    cfg = (proc or {}).get("bcaSubmit") if isinstance((proc or {}).get("bcaSubmit"), dict) else {}
    commit_id = str((proc or {}).get("submitCommitCheckbox") or cfg.get("commitId") or "")
    label = str((proc or {}).get("submitCommitLabel") or cfg.get("commitLabel") or "")
    return {"commitId": commit_id, "commitLabel": label} if commit_id or label else {}


class _Bi(tuple):
    """Giá trị chèn vào câu có hai bản (tiếng Việt, tiếng Mông): câu ghép (đầu câu hỏi, nhãn ô, câu phụ) chèn bản Việt vào
    khối Việt và bản Mông vào khối Mông — chèn một bản cho cả hai là giọng Mông đọc chữ Việt."""

    def __new__(cls, vi_text, hmong_text=None):
        return super().__new__(cls, (vi_text, vi_text if hmong_text is None else hmong_text))


def _hmong_turn() -> bool:
    from app.channels.handfree.chat import flow

    return flow._TURN_LANG.get() == "hmong"


def _twin(tpl: dict) -> dict | None:
    from app.channels.handfree.chat import flow

    return flow._hmong_twin(tpl)


def _side(kw: dict, index: int) -> dict:
    return {k: (v[index] if isinstance(v, _Bi) else v) for k, v in kw.items()}


def _say(tpl: dict, **kw) -> tuple[str, str]:
    """(markdown, lời đọc) của một câu. Lượt tiếng Mông + câu có bản Mông: khối Việt rồi dòng Mông in nghiêng, lời đọc
    tiếng Mông (như flow._fmt)."""
    md, tts = tpl["md"].format(**_side(kw, 0)), tpl["tts"].format(**_side(kw, 0))
    twin = _twin(tpl) if _hmong_turn() else None
    if not twin:
        return md, tts
    from app.channels.handfree.chat import flow

    hmong_kw = _side(kw, 1)
    hmong_md = str(twin.get("md") or "").format(**hmong_kw).strip()
    flow._TURN_HMONG_TTS.set(True)
    return (f"{md}\n\n*{hmong_md}*" if md else f"*{hmong_md}*") if hmong_md else md, twin["tts"].format(**hmong_kw)


def _part(tpl: dict, **kw) -> tuple[_Bi, _Bi]:
    """Câu con chèn vào câu khác → (md, tts) mỗi thứ hai bản; câu cha dựng khối Mông bằng bản Mông."""
    vi_kw = _side(kw, 0)
    md, tts = tpl["md"].format(**vi_kw), tpl["tts"].format(**vi_kw)
    twin = _twin(tpl) if _hmong_turn() else None
    if not twin:
        return _Bi(md), _Bi(tts)
    hmong_kw = _side(kw, 1)
    return _Bi(md, str(twin.get("md") or "").format(**hmong_kw)), _Bi(tts, twin["tts"].format(**hmong_kw))


def _word(name: str, **kw) -> _Bi:
    """Chuỗi ngắn (không phải câu md/tts) của script_vi kèm bản cùng tên trong script_mong."""
    from app.channels.handfree.chat import script_mong as mong

    text = getattr(vi, name).format(**kw)
    hmong = getattr(mong, name, None) if _hmong_turn() else None
    return _Bi(text, hmong.format(**kw) if isinstance(hmong, str) else text)


def _hmong_names(proc: dict | None, field: dict) -> None:
    """Nhãn ô / tên phần tiếng Mông theo tên ô (cấu hình thủ tục HMONG_LABELS). Ô không có trong bảng: lời đọc Mông gọi
    chung "ô này" (khối hiển thị vẫn có nhãn Việt nguyên văn trên tờ khai)."""
    from app.channels.handfree.chat import script_mong as mong

    label, part = ((config(proc) or {}).get("hmongLabels") or {}).get(field.get("name") or "") or ("", "")
    field["label_hm"] = label or mong.FR_FIELD_GENERIC
    field["where_hm"] = part


def _label_bi(field: dict) -> _Bi:
    from app.channels.handfree.chat import script_mong as mong

    return _Bi(_tts(field.get("label") or ""), field.get("label_hm") or mong.FR_FIELD_GENERIC)


def _option_bi(option: str) -> _Bi:
    from app.channels.handfree.chat import script_mong as mong

    return _Bi(_tts(option), mong.FR_OPTION_HMONG.get(option, ""))


def _count(value) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _stats(raw, procedure_key: str = "") -> dict:
    raw = raw if isinstance(raw, dict) else {}
    stats = {key: _count(raw.get(key)) for key in ("filled", "optional", "required")}
    if (registry.get(procedure_key) or {}).get("requiredOnly"):
        # Thủ tục chỉ bổ sung ô bắt buộc: ô không bắt buộc còn trống không mời, không nhắc (extension vẫn đếm).
        stats["optional"] = 0
    stats["empty"] = stats["optional"] + stats["required"]
    return stats


def _start_chip() -> dict:
    return {"label": vi.FR_CHIP, "send": "__action:field_review_start", "solid": True, "desc": vi.FR_CHIP_DESC}


def _preview_chip() -> dict:
    return {"label": vi.FR_PREVIEW_CHIP, "send": "__action:field_review_preview", "solid": True}


def _go_chip(proc: dict | None, conv: dict | None = None) -> dict:
    """Nút sang bước sau tờ khai: form cũ mở Xem trước; liên thông sang "Xem lại các tờ khai chi tiết"."""
    if bac_ninh(proc) and conv is not None:
        from app.channels.handfree.chat import bac_ninh as bn_flow

        return {k: v for k, v in bn_flow.go_chip(conv, proc).items() if k != "cta"}
    if lien_thong(proc):
        return {"label": vi.LT_REVIEW_CHIP, "send": "__action:lt_next", "solid": True}
    if bxd(proc):
        return {"label": vi.BXD_ATTACH_CHIP, "send": "__action:bxd_next", "solid": True}
    return _preview_chip()


def begin(conv: dict, review) -> dict:
    """Lượt điền mới = vòng bổ sung mới (luồng bản 2): ghi số ô extension vừa đếm sau khi điền."""
    stats = _stats(review, conv.get("procedure_key") or "")
    conv["field_review"] = {"stats": stats}
    return stats


def update_stats(conv: dict, raw) -> dict:
    """Số ô vừa đếm lại trên trang (cổng chặn chuyển bước, ô bắt buộc trống hiện ra) — giữ nút đã lưu của lượt điền."""
    st = conv.setdefault("field_review", {})
    st["stats"] = _stats(raw, conv.get("procedure_key") or "")
    st["ready_said"] = not st["stats"]["required"] and bool(st.get("ready_said"))
    return st["stats"]


def _small_chips(chips: list[dict]) -> list[dict]:
    return [dict(c) for c in chips if not c.get("cta")]


_ATTACH_SEND = "__action:confirm_review"


def _bca_next(st: dict, proc: dict | None = None) -> tuple[str, str]:
    """Cổng Bộ Công an: câu "bấm …" theo đúng các nút đi tiếp (cta) đã lưu của lượt — Đính kèm giấy tờ, hoặc ô cam kết
    rồi Nộp hồ sơ; eForm Nth: "Đồng ý và tiếp tục"."""
    cta = [c for c in st.get("chips") or [] if c.get("cta")]
    labels = [re.sub(r"^\W+", "", str(c.get("label") or "")).strip() for c in cta]
    if bca_nth(proc):
        labels = [re.sub(r"[\s▶►>›»]+$", "", label) for label in labels]  # "Đồng ý và tiếp tục ▶" → bỏ mũi tên
    labels = [label for label in labels if label]
    if not labels:
        # eForm Nth mà chưa có nút trợ lý bấm hộ (trang đính kèm ở bước sau): công dân bấm nút cùng tên trên trang.
        none = vi.BCA_NTH_NEXT_NONE if bca_nth(proc) else vi.BCA_NEXT_NONE
        return none["md"], none["tts"]
    if cta[-1].get("send") == "__action:tick_commit":
        # Nút cuối là nút tích ô cam kết: Nộp hồ sơ chỉ hiện sau khi ô đã tích.
        return _say(vi.BCA_NEXT_COMMIT, label=labels[-1])
    return ("bấm " + " rồi ".join(f"**{label}**" for label in labels),
            "bấm " + " rồi ".join(_tts(label) for label in labels))


def next_chips(conv: dict, proc: dict | None, keep: list[dict]) -> list[dict]:
    """Luồng bản 2: còn ô bắt buộc trống thì chưa có nút đi tiếp (chọn hình thức nhận kết quả, nộp), chỉ nút bổ sung
    + các nút sửa nhỏ. Form cũ: nút đi tiếp là Xem trước tờ khai — nhỏ khi còn ô bắt buộc (cổng chặn Xem trước),
    to khi đủ."""
    stats = (conv.get("field_review") or {}).get("stats") or {}
    if not flow_v2(conv, proc):
        return [dict(c) for c in keep]
    if _wizard_form(proc):
        if stats.get("required") and bac_ninh(proc):
            from app.channels.handfree.chat import bac_ninh as bn_flow

            if bn_flow.hide_go_while_required(conv, proc):
                return [_start_chip(), *_small_chips(keep)]
        if stats.get("required"):
            return [_start_chip(), {**_go_chip(proc, conv), "solid": False}, *_small_chips(keep)]
        optional = [{**_start_chip(), "solid": False}] if stats.get("optional") else []
        return [{**_go_chip(proc, conv), "cta": True}, *optional, *_small_chips(keep)]
    if stats.get("required") and liz_commit_self(conv, proc):
        # Cổng liz, chặng ô cam kết: nút cam Tích ô cam kết / Lưu và nộp hồ sơ hiện luôn cả khi còn ô bắt buộc (user yêu
        # cầu 10/11/2026) — cổng tự chặn nộp nếu thiếu, extension soát ô bắt buộc trước khi bấm.
        return [_start_chip(), *(dict(c) for c in keep if c.get("cta")), *_small_chips(keep)]
    if stats.get("required") and bca(proc):
        # Cổng Bộ Công an: còn ô bắt buộc trống thì chưa có nút cam kết / nộp (cổng chặn); nút đính kèm giấy tờ vẫn còn,
        # cỡ thường — đính kèm cùng trang không phụ thuộc tờ khai đủ ô.
        attach = [{**c, "solid": False, "cta": False} for c in keep if c.get("cta") and c.get("send") == _ATTACH_SEND]
        return [_start_chip(), *attach, *_small_chips(keep)]
    if stats.get("required"):
        return [_start_chip(), *_small_chips(keep)]
    return [dict(c) for c in keep]


def _ready(proc: dict | None, st: dict, conv: dict | None = None) -> tuple[str, str]:
    from app.channels.handfree.chat import guided_steps

    st["ready_said"] = True
    if _wizard_form(proc):
        optional = (st.get("stats") or {}).get("optional") or 0
        template = (vi.LT_FILL_READY if lien_thong(proc) else vi.BXD_FILL_READY if bxd(proc)
                    else vi.BN_FILL_READY if bac_ninh(proc)
                    else vi.FLOW2_PREVIEW_READY)
        return _say(template,
                    optional_md=vi.FLOW2_OPTIONAL_LEFT.format(optional=optional) if optional else "",
                    optional_tts=vi.FLOW2_OPTIONAL_LEFT_TTS.format(optional=optional) if optional else "",
                    optional_hint_md=vi.FLOW2_OPTIONAL_HINT["md"] if optional else "",
                    optional_hint_tts=vi.FLOW2_OPTIONAL_HINT["tts"] if optional else "")
    if bca(proc) or bca_nth(proc):
        optional = (st.get("stats") or {}).get("optional") or 0
        next_md, next_tts = _bca_next(st, proc)
        return _say(vi.BCA_FILL_READY, next_md=next_md, next_tts=next_tts,
                    optional_md=vi.FLOW2_OPTIONAL_LEFT.format(optional=optional) if optional else "",
                    optional_tts=vi.FLOW2_OPTIONAL_LEFT_TTS.format(optional=optional) if optional else "")
    label = str((guided_steps.preferred_result_method(conv, proc) or {}).get("label") or "")
    done = _word("FLOW2_DONE_FILLED" if st.get("attach_failed") else "FLOW2_DONE_ATTACHED")
    if liz(proc) and liz_commit_self(conv, proc):
        if st.get("liz_commit_ok"):
            if st.get("liz_result_step"):
                return _say(vi.LIZ_READY_SUBMIT, done=done)
            if st.get("liz_postal") == "yes":
                return _say(vi.LIZ_POSTAL_READY_SUBMIT, done=done)
            if st.get("liz_postal") == "no":
                return _say(vi.LIZ_COMMIT_READY_SUBMIT, done=done)
            # Đã tích ô cam kết mà chưa trả lời ô VNPost (user 13/11): hỏi luôn, nút Có / Không nằm trong bộ nút đã lưu.
            st["liz_postal"] = "asked"
            return _say(vi.LIZ_POSTAL_READY_ASK, done=done)
        _ask_commit(st)
        return _say(vi.LIZ_COMMIT_ASK, done=done, commit=liz_commit_label(proc))
    if liz(proc):
        # Đã qua câu hỏi bưu điện (ô người nhận vừa hỏi xong) → nút còn lại là nộp; chưa thì Tiếp tục.
        return _say(vi.LIZ_READY_SUBMIT if st.get("liz_result_step") else vi.LIZ_READY, done=done)
    return _say(vi.FLOW2_READY if label else vi.FLOW2_READY_NO_DEFAULT, done=done, label=label)


def conclusion_trail(conv: dict, proc: dict | None, reply, keep: list[dict], *, keep_actions: bool = False) -> None:
    """Khung kết luận thành bong bóng phụ ngay sau khung kết quả điền (Cổng DVC Bộ Công an): thay nút của reply bằng
    nút kết luận. Nối lời đọc ở đây (không ở flow.py) như các decorate_* — cả hai khung đều chỉ có tiếng Việt.
    `keep_actions`: giữ action sẵn có của reply (vd lượt đính xong eForm Nth), bong bóng kết luận nối vào cuối."""
    md, tts, chips = conclusion(conv, proc, keep)
    reply.actions = [*(reply.actions if keep_actions else []), {"type": "trail_message", "md": md}]
    reply.tts_text += tts if tts.startswith(" ") else f" {tts}"
    reply.chips = chips


def conclusion(conv: dict, proc: dict | None, keep: list[dict]) -> tuple[str, str, list[dict]]:
    """Khung kết luận sau điền + đính (luồng bản 2) → (md, tts, nút). `keep`: bộ nút của trang — nút sửa nhỏ + nút đi
    tiếp (cờ `cta`), lưu lại để hỏi xong / công dân tự điền đủ thì hiện lại."""
    st = conv.setdefault("field_review", {})
    st["chips"] = [dict(c) for c in keep]
    md, tts, chips = _conclusion(conv, proc, st, keep)
    hint_md, hint_tts = _edit_hint(conv, proc, st)
    return (f"{md}\n\n{hint_md}" if hint_md else md), (f"{tts} {hint_tts}" if hint_tts else tts), chips


def _conclusion(conv: dict, proc: dict | None, st: dict, keep: list[dict]) -> tuple[str, str, list[dict]]:
    stats = st.get("stats") or _stats({})
    if stats["required"]:
        st["ready_said"] = False
        md, tts = _say(vi.FLOW2_NEED_REQUIRED_ONLY if (config(proc) or {}).get("requiredOnly")
                       else vi.FLOW2_NEED_REQUIRED, **stats)
        if liz_commit_self(conv, proc) and not st.get("liz_commit_ok"):
            # Cổng liz: điền + đính xong là dặn tích ô cam kết luôn, không đợi đủ ô bắt buộc.
            _ask_commit(st)
            more_md, more_tts = _say(vi.LIZ_COMMIT_ALSO, commit=liz_commit_label(proc))
            md, tts = md + more_md, tts + more_tts
        return md, tts, next_chips(conv, proc, keep)
    if stats["optional"] and not _wizard_form(proc) and not st.get("liz_commit_ok"):
        st["ready_said"] = True
        if liz_commit_self(conv, proc):
            _ask_commit(st)
            md, tts = _say(vi.LIZ_COMMIT_OPTIONAL_ONLY, commit=liz_commit_label(proc), **stats)
        elif bca(proc) or bca_nth(proc):
            next_md, next_tts = _bca_next(st, proc)
            md, tts = _say(vi.BCA_OPTIONAL_ONLY, next_md=next_md, next_tts=next_tts, **stats)
        else:
            md, tts = _say(vi.LIZ_OPTIONAL_ONLY if liz(proc) else vi.FLOW2_OPTIONAL_ONLY, **stats)
        return md, tts, [{**_start_chip(), "solid": False}, *keep]
    md, tts = _ready(proc, st, conv)
    return md, tts, next_chips(conv, proc, keep)


def _ask_commit(st: dict) -> None:
    """Vừa dặn cần tích ô cam kết (cổng liz): đang chờ ô được tích; finalize gắn lệnh theo dõi ô cho đúng lượt này."""
    st["liz_commit_asked"] = True
    st["liz_commit_point"] = True


def _waiting_ready(conv: dict, proc: dict | None, st: dict) -> bool:
    """Đang ở đúng chỗ để báo "đủ ô" khi công dân tự gõ: trang một trang đã đính xong; form cũ còn ở Kê khai (chưa
    mở Xem trước)."""
    if "chips" not in st:
        return False
    if lien_thong(proc):
        return (conv.get("state") in {"reviewing", "attaching"}
                and int((conv.get("lien_thong") or {}).get("at") or 2) == 2)
    if bxd(proc):
        return conv.get("state") in {"reviewing", "attaching"} and int((conv.get("bxd") or {}).get("at") or 1) == 1
    if bac_ninh(proc):
        bn = conv.get("bac_ninh") or {}
        return conv.get("state") == "reviewing" and (bn.get("phase") == "account" or int(bn.get("at") or 0) in (1, 2))
    if legacy_wizard(proc):
        return (conv.get("state") in {"reviewing", "attaching"} and conv.get("docs_target") == "declaration"
                and not st.get("preview_open"))
    if bca(proc):
        # Cổng Bộ Công an: rà sau điền (chờ đính kèm / nộp) hoặc đã đính xong — cùng một trang.
        return conv.get("state") in {"reviewing", "done"}
    if bca_nth(proc):
        # eForm Nth: đính xong (cùng trang), hoặc điền xong đang chờ công dân sang trang đính kèm — không báo lúc trợ lý
        # đang đính cùng trang (kết luận đi cùng câu đính xong).
        return conv.get("state") == "done" or (conv.get("state") in {"reviewing", "attaching"}
                                               and not conv.get("attachment_plan_started"))
    return conv.get("state") == "done"


def _status_reply(conv: dict, proc: dict | None, st: dict, payload: dict):
    """Công dân tự gõ trên cổng: extension đếm lại ô sau mỗi lần sửa. Ô bắt buộc vừa về 0 sau khi đã đính xong →
    khung "Đã đủ" + nút đi tiếp, một lần mỗi lượt điền; còn lại im lặng (không rút nút đã hiện)."""
    from app.channels.handfree.chat.flow import Reply

    if not flow_v2(conv, proc) or st.get("running") or not isinstance(payload.get("stats"), dict):
        return Reply()
    st["stats"] = _stats(payload["stats"], (proc or {}).get("key") or "")
    if st["stats"]["required"] or st.get("ready_said") or not _waiting_ready(conv, proc, st):
        return Reply()
    md, tts = _ready(proc, st, conv)
    r = Reply(md, tts.strip())
    r.chips = next_chips(conv, proc, st["chips"])
    return r


def reviewing_fill(conv: dict, proc: dict | None, review) -> bool:
    """Báo cáo điền này đi theo vòng bổ sung (extension mới đã tô 3 màu và đếm ô)."""
    return active(conv, proc) and isinstance(review, dict)


def fill_ready_reply(count: int):
    """Câu khi dữ liệu điền về: màu ô là xanh / cam / đỏ nên không đọc "ô vàng" như FILL_READY."""
    from app.channels.handfree.chat.flow import Reply

    return Reply(*_say(vi.FR_FILL_READY, count=count))


def decorate_fill_report(conv: dict, proc: dict | None, reply, review, tail: dict | None = None) -> None:
    """Báo cáo điền tách bong bóng: kết quả điền (câu của flow) → số ô xanh/cam/đỏ + nút "Bổ sung…" → bước tiếp
    theo. Lượt điền mới = vòng bổ sung mới."""
    if not reviewing_fill(conv, proc, review):
        return
    stats = _stats(review, (proc or {}).get("key") or "")
    conv["field_review"] = {"chips": [dict(c) for c in reply.chips], "stats": stats}
    trails = [_say(vi.FR_FILL_STATS, **stats)] if stats["empty"] else []
    if tail:
        trails.append((tail["md"].strip(), tail["tts"]))
    reply.actions = [*reply.actions, *({"type": "trail_message", "md": md} for md, _ in trails)]
    reply.tts_text += "".join(tts for _, tts in trails)
    reply.chips = [*([_start_chip()] if stats["empty"] else []), _preview_chip(), *reply.chips]


def decorate_single_page_fill(conv: dict, proc: dict | None, reply, review, *, offer: bool) -> None:
    """Trang nộp một trang: báo số ô xanh/cam/đỏ ngay khi điền xong. Đang tự đính kèm (offer=False) thì chưa mời
    bổ sung — con trỏ hỏi ô và lượt tải tệp cùng cuộn một trang — offer_after_attach mời khi đính xong."""
    if not reviewing_fill(conv, proc, review):
        return
    stats = _stats(review, (proc or {}).get("key") or "")
    conv["field_review"] = {"chips": [dict(c) for c in reply.chips], "stats": stats}
    if not stats["empty"]:
        return
    if (config(proc) or {}).get("requiredOnly"):
        template = vi.FR_FILL_STATS_REQUIRED_ONLY if offer else vi.FR_FILL_STATS_WAIT_REQUIRED_ONLY
    else:
        template = vi.FR_FILL_STATS if offer else vi.FR_FILL_STATS_WAIT
    md, tts = _say(template, **stats)
    # Đứng TRƯỚC lệnh đính kèm: sidebar vẽ bong bóng phụ khi nhận reply, không chờ lệnh đính chạy xong.
    reply.actions = [{"type": "trail_message", "md": md}, *reply.actions]
    reply.tts_text += tts
    if offer:
        reply.chips = [_start_chip(), *reply.chips]


def offer_after_attach(conv: dict, proc: dict | None, reply) -> None:
    """Đính kèm xong trên trang một trang: còn ô trống thì mời bổ sung, nút đi tiếp giữ nguyên phía sau."""
    st = conv.get("field_review") or {}
    if not active(conv, proc) or st.get("running"):
        return
    st["chips"] = [dict(c) for c in reply.chips]
    stats = st.get("stats") or {}
    if not stats.get("empty"):
        return
    md, tts = _say(vi.FR_OFFER_AFTER_ATTACH, **stats)
    reply.actions = [*reply.actions, {"type": "trail_message", "md": md}]
    reply.tts_text += tts
    reply.chips = [_start_chip(), *reply.chips]


def start_chips(conv: dict, proc: dict | None, keep: list[dict]) -> list[dict]:
    """Nút "Bổ sung…" khi cổng chặn nộp vì còn ô bắt buộc trống (danh sách ô do extension đọc lại trên trang).
    `keep`: nút đi tiếp hiện lại khi hỏi xong, nếu lượt điền chưa lưu nút nào."""
    if not active(conv, proc) or (conv.get("field_review") or {}).get("running"):
        return []
    st = conv.setdefault("field_review", {})
    if not st.get("chips"):
        st["chips"] = [dict(c) for c in keep]
    return [_start_chip()]


def _clean(text, limit: int = _MAX_TEXT) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _tts(text: str) -> str:
    """Nhãn đọc lên: bỏ dấu phẩy (TTS ngắt vụn "Ngày, tháng, năm sinh") và đọc "/" là "hoặc"."""
    text = str(text or "").replace("/", " hoặc ").replace(",", " ")
    return re.sub(r"\s+", " ", text).strip()


_PROVINCE_OPTION = re.compile(r"^(tinh|thanh pho)\s")
_WARD_OPTION = re.compile(r"^(phuong|xa|dac khu|thi tran)\s")


def _unit_suffix(label: str, options: list[str]) -> str:
    """Hai ô chọn liền nhau chung một nhãn (vd "Cơ quan đăng ký hộ tịch trước đây": ô tỉnh rồi ô xã) → nêu cấp
    theo chính danh sách lựa chọn để công dân không tưởng máy hỏi lặp."""
    folded = fold(label)
    if not options or any(w in folded for w in ("tinh", "thanh pho", "xa", "phuong")):
        return ""
    for pattern, suffix in ((_PROVINCE_OPTION, " (tỉnh hoặc thành phố)"), (_WARD_OPTION, " (xã hoặc phường)")):
        if sum(bool(pattern.match(fold(o))) for o in options) >= 0.8 * len(options):
            return suffix
    return ""


# Gợi ý định dạng trong nhãn ("Ngày, tháng, năm chết (dd/mm/yyyy)") — đọc lên thành "đê đê mờ mờ".
_FORMAT_HINT = re.compile(r"\s*\(\s*(?:dd|mm|yyyy|yy|hh)\b[^)]*\)", re.IGNORECASE)


def _label(text) -> str:
    # Nhãn tờ khai có số thứ tự "(14)", dấu sao ô bắt buộc ("Giấy tờ tùy thân * – Số") và dấu ":" cuối — đọc lên chỉ
    # gây rối, dấu sao còn làm vỡ chữ đậm markdown.
    text = _FORMAT_HINT.sub("", re.sub(r"^\(\s*\d+\s*\)\s*", "", _clean(text)))
    text = re.sub(r"\s*\*(?=\s*(?:[:–-]|$))", "", text)
    return text.rstrip(" :").strip()


# Số mục đầu nhãn / tên phần ("3.", "3.1.", "(ii)") của đơn cổng Bắc Ninh — đọc lên chỉ gây rối.
_OUTLINE_NUMBER = re.compile(r"^\s*(?:\d+(?:\.\d+)*\.?|\(?[ivx]+\))\s+", re.IGNORECASE)


def _bac_ninh_portal(proc: dict | None) -> bool:
    return "bacninh" in ((proc or {}).get("provinceOnly") or [])


def _section(text) -> str:
    text = re.sub(r"^[IVXLC]+\s*[.)]\s*", "", _label(text))
    text = re.sub(r"^Thông tin (về )?", "", text, flags=re.IGNORECASE)
    return text[:1].upper() + text[1:] if text else ""


_HTML_NAME = re.compile(r"[A-Za-z0-9_.\-\[\]#:]+")


def _html_name(text: str) -> bool:
    """Tên thuộc tính HTML (txtNAME_T, accomStay_cboX, data[x]) chứ không phải nhãn tiếng Việt trên tờ khai."""
    return bool(_HTML_NAME.fullmatch(text or "")) and bool(re.search(r"[_\[\]]|[a-z][A-Z]", text))


def _field(raw, no_section: set[str] = frozenset(), copy_pair: tuple[str, ...] = (),
           strip_numbers: bool = False) -> dict | None:
    if not isinstance(raw, dict) or not _clean(raw.get("key")):
        return None
    if strip_numbers:
        raw = {**raw, **{k: _OUTLINE_NUMBER.sub("", _clean(raw.get(k))) for k in ("label", "section")}}
    options = [_clean(o, 120) for o in (raw.get("options") or []) if _clean(o, 120)][:_MAX_OPTIONS]
    label = _label(raw.get("label")) or _clean(raw.get("name"))
    # Extension không đọc được nhãn mà gửi tên HTML (accomStay_cboACCOMMODATION_TYPE) → hỏi theo tên phần, không đọc
    # tên HTML cho công dân (user 18/11/2026).
    html_label = _html_name(label)
    if html_label:
        label = _section(raw.get("section")) or "Ô còn trống"
    label += _unit_suffix(label, options)
    # Ô Tỉnh/Xã/Địa chỉ trong khối địa chỉ: nhãn chung chung, phải nêu khối (Nơi sinh, Quê quán…).
    # Tên khối lấy từ nhãn ô Quốc gia đầu khối ("Quốc gia nơi sinh của …") → bỏ chữ "Quốc gia".
    where = ""
    if raw.get("name") in no_section or html_label or (raw.get("section") and _section(raw.get("section")) == label):
        where = None  # ô không thuộc phần nào trên tờ khai: hỏi không kèm tên phần
    elif raw.get("role") in {"tinh", "xa", "diaChi"}:
        where = re.sub(r"^Quốc gia\s+", "", _label(raw.get("group")), flags=re.IGNORECASE)
        where = where[:1].upper() + where[1:]
    return {
        "key": _clean(raw.get("key"), 200),
        "name": _clean(raw.get("name"), 200),
        # Vai của ô trong khối địa chỉ (quocGia / tinh / xa / diaChi): bản 2 gom cả khối thành một cụm hỏi.
        "role": raw.get("role") if raw.get("role") in {"quocGia", "tinh", "xa", "diaChi"} else "",
        # Ô Đề nghị cấp bản sao: câu trả lời có thể kèm số bản cho ô số lượng hiện ra sau khi chọn Có.
        "copy_choice": bool(copy_pair) and raw.get("name") == copy_pair[0],
        "label": label,
        "where": "" if where is None else (where or _section(raw.get("section")) or "Tờ khai"),
        "kind": raw.get("kind") if raw.get("kind") in {"text", "number", "date", "select", "radio"} else "text",
        "required": raw.get("required") is True,
        "year_only": raw.get("kind") == "date" and (raw.get("yearOnly") is True or raw.get("partialDate") is True),
        # Ô ngày dạng chữ của cổng: nhận đủ ngày, tháng-năm hoặc chỉ năm.
        "partial_date": raw.get("kind") == "date" and raw.get("partialDate") is True,
        "value": _clean(raw.get("value"), 200),
        "options": options,
        # Tỉnh đã có mà cổng không nạp danh sách xã → không hỏi gõ tự do (gõ cũng không chọn được).
        "province": _clean(raw.get("province"), 120) if raw.get("optionsFailed") is True and not options else "",
        # Ô cổng khoá (thông tin người nộp theo tài khoản, ô cổng tự tra CSDL): chỉ có trong bản đồ tờ khai để agent
        # biết công dân đang nói ô nào — không hỏi, không điền; sửa tự do nêu ô này thì trợ lý báo không sửa được.
        **({"locked": True} if raw.get("locked") is True else {}),
    }


def _next_action(proc: dict | None, st: dict, apply: dict | None = None, focus: str = "") -> dict:
    action = {"type": "field_review_next", "required": _required(proc), "skip": list(st.get("skip") or []),
              **_form_rules(proc)}
    if st.get("required_first") or (config(proc) or {}).get("requiredOnly"):
        action["requiredFirst"] = True  # luồng bản 2: hỏi hết ô bắt buộc trống trước rồi mới tới ô không bắt buộc
    if apply:
        action["apply"] = apply
    planned = ""
    if st.get("edit"):
        # Lượt sửa tự do: điền xong không tự đưa con trỏ tới ô trống kế tiếp (chỉ tới ô BE nêu trong focus).
        action["noAutoFocus"] = True
    elif not focus and st.get("v2"):
        # Bản 2 tự chọn ô kế tiếp theo cụm (hỏi liền các ô cùng cụm) thay cho thứ tự từng ô của extension.
        focus = planned = v2.planned_focus(proc, st, (apply or {}).get("key"))
    if focus:
        action["focus"] = focus  # quay lại đúng ô này dù ô đã có giá trị (sửa ô vừa điền)
    if st.get("v2"):
        st["focus_sent"] = {"key": focus, "planned": bool(planned)}
    if st.get("v2") or (config(proc) or {}).get("freeEdit"):
        # bản 2: xin cả danh sách ô trên tờ khai (extension cũ bỏ qua khoá này). Thủ tục sửa tự do: vòng Bổ sung bản 1
        # cũng xin, để biết câu trả lời nêu tên ô khác (_names_other_field).
        action["catalog"] = True
    return action


# Nút lựa chọn = câu trả lời cho ô → nút đặc (màu chính). Nút điều hướng tô theo nghĩa (tone, sidebar tô màu;
# extension cũ không biết khoá này thì bỏ qua): bỏ qua cam như ô trống không bắt buộc, sửa ô trước xanh dương,
# dừng đỏ nhạt, tải lại danh sách xã xanh dương đặc vì là việc chính khi cổng chưa nạp danh sách.
def _choice_chip(option: str) -> dict:
    chip = {"label": option, "send": "__action:field_review_pick:" + json.dumps({"value": option}, ensure_ascii=False),
            "solid": True}
    hmong = _option_bi(option)[1] if _hmong_turn() else ""
    if hmong:
        chip["labelHmong"] = hmong  # công dân đọc nhãn Mông trên nút → lớp dịch khớp về đúng lựa chọn
    return chip


def _country_field(field: dict) -> bool:
    label = fold(field.get("label") or "")
    return ("quoc gia" in label or "quoc tich" in label) and any(fold(o) == "viet nam" for o in field["options"])


def _chips(st: dict) -> list[dict]:
    if st.get("edit"):
        # Lượt sửa tự do: không có "Bỏ qua" / "Sửa ô vừa điền" của vòng hỏi ô trống — chỉ lựa chọn của ô (nếu có) + thôi sửa.
        field = st.get("current") or {}
        options = field.get("options") or []
        chips = ([_choice_chip(o) for o in options if o != (field.get("other") or {}).get("option")]
                 if _few_short_choices(options) else [])
        return [*chips, {"label": vi.FR_EDIT_STOP_CHIP, "send": "__action:field_review_stop", "tone": "stop"}]
    field = st.get("current") or {}
    options = field.get("options") or []
    chips = ([{"label": vi.FR_RELOAD_CHIP, "send": "__action:field_review_reload", "tone": "reload"}]
             if field.get("province") else [])
    if _few_short_choices(options):
        # Bấm thẳng "Khác" thì ô ghi chữ đi kèm bị bỏ trống → lựa chọn đó chỉ nhận bằng lời / gõ kèm phần cụ thể.
        other = (field.get("other") or {}).get("option")
        chips = [_choice_chip(o) for o in options if o != other]
    elif options and _country_field(field):
        chips = [_choice_chip(next(o for o in options if fold(o) == "viet nam"))]
    chips.append({"label": vi.FR_SKIP_CHIP, "send": "__action:field_review_skip", "tone": "skip"})
    if st.get("last"):
        chips.append({"label": vi.FR_BACK_CHIP, "send": "__action:field_review_back", "tone": "back"})
    chips.append({"label": vi.FR_STOP_CHIP, "send": "__action:field_review_stop", "tone": "stop"})
    # Đã hết ô bắt buộc, đang hỏi ô không bắt buộc (luồng bản 2): nút đi tiếp luôn bên cạnh.
    return [*chips, *(dict(c) for c in st.get("phase_chips") or [])]


def _with_lead(r, *leads: tuple[str, str]):
    """Kết quả ô trước (đã điền / bỏ qua / quay lại), lời mở đầu… mỗi thứ MỘT bong bóng riêng phía trên câu chính;
    lời đọc nối liền theo đúng thứ tự."""
    leads = [lead for lead in leads if lead and (lead[0] or lead[1])]
    r.actions = [*({"type": "lead_message", "md": md} for md, _ in leads if md), *r.actions]
    r.tts_text = "".join(tts for _, tts in leads) + r.tts_text
    return r


def _ask_reply(st: dict, lead: tuple[str, str] = ("", ""), back: bool = False):
    from app.channels.handfree.chat.flow import Reply

    field = st["current"]
    first = st.pop("intro", False)
    word = _word("FR_LEAD_FIRST" if first else "FR_LEAD_NEXT")
    current = vi.FR_CURRENT_MD.format(value=field["value"]) if field.get("value") else ""
    options = field.get("options") or []
    # "Tiếp theo đến phần …" chỉ ở ô đầu của mỗi phần; các ô sau cùng phần chỉ "Tiếp theo đến ô …".
    same_part = bool(field["where"]) and st.get("asked_where") == field["where"]
    st["asked_where"] = field["where"]
    if back:
        head = vi.FR_HEAD_BACK
    elif _hmong_turn() and not field.get("where_hm"):
        head = vi.FR_HEAD_NO_PART  # chưa có tên Mông của phần: lời đọc Mông chỉ nêu ô
    else:
        head = vi.FR_HEAD if field["where"] and not same_part else vi.FR_HEAD_NO_PART
    label_tts = _label_bi(field)
    head_md, head_tts = _part(head, lead=word, where=field["where"],
                              where_tts=_Bi(_tts(field["where"]), field.get("where_hm") or ""), label_tts=label_tts)
    where_md = vi.FR_WHERE_MD.format(where=field["where"]) if field["where"] else ""
    kw = dict(where_md=_Bi(where_md, ""), label=field["label"], current_md=_Bi(current, ""),
              head_md=head_md, head_tts=head_tts, label_tts=label_tts)
    if field.get("province"):
        r = Reply(*_say(vi.FR_ASK_WARDS_FAILED, province=field["province"], province_tts=_tts(field["province"]),
                        **kw))
        _with_lead(r, lead, _say(vi.FR_START) if first else ("", ""))
        r.chips = _chips(st)
        return r
    if _few_short_choices(options):
        named = [_option_bi(o) for o in options]
        # Lựa chọn chưa có tên Mông: lời đọc Mông không liệt kê tên Việt, chỉ mời chọn một nút (FR_CHOICES_ANY).
        from app.channels.handfree.chat import script_mong as mong

        choices_hm = " los yog ".join(n[1] for n in named) if all(n[1] for n in named) else mong.FR_CHOICES_ANY
        extra_md, extra_tts = [_Bi(""), _Bi("")], [_Bi(""), _Bi("")]
        if field.get("copy_choice"):
            extra_md[0], extra_tts[0] = _part(vi.FR_COPY_COUNT_HINT)
        if field.get("other"):
            option = field["other"]["option"]
            extra_md[1], extra_tts[1] = _part(vi.FR_OTHER_TEXT_HINT, option=option, option_tts=_option_bi(option))
        ask_md, ask_tts = _say(vi.FR_ASK_CHOICES, choices_md=" · ".join(f"**{o}**" for o in options),
                               choices_tts=_Bi(" hoặc ".join(n[0] for n in named), choices_hm),
                               extra_md=_Bi(extra_md[0][0] + extra_md[1][0], extra_md[0][1] + extra_md[1][1]),
                               extra_tts=_Bi(extra_tts[0][0] + extra_tts[1][0], extra_tts[0][1] + extra_tts[1][1]),
                               **kw)
    elif options and _country_field(field):
        ask_md, ask_tts = _say(vi.FR_ASK_COUNTRY, **kw)
    else:
        how_md, how_tts = (_Bi(""), _Bi("")) if st.get("told_how") else _part(vi.FR_ASK_HOW)
        st["told_how"] = True
        ask_md, ask_tts = _say(vi.FR_ASK, how_md=how_md, how_tts=how_tts, **kw)
    r = Reply(ask_md, ask_tts)
    r.actions = [{"type": "listen_after_tts"}]
    _with_lead(r, lead, _say(vi.FR_START) if first else ("", ""))
    r.chips = _chips(st)
    return r


def _finish_reply(conv: dict, proc: dict | None, *, stopped: bool, lead: tuple[str, str] = ("", "")):
    from app.channels.handfree.chat.flow import Reply

    st = conv.setdefault("field_review", {})
    if st.get("edit"):
        return _edit_finish(conv, proc, st, lead)
    st.update(running=False, current=None)
    stats = st.get("stats") or _stats({})
    if flow_v2(conv, proc):
        keep = [dict(c) for c in st.get("chips") or []]
        if stats["required"]:
            from app.channels.handfree.chat import script_mong as mong

            name = ("FLOW2_REVIEW_STOP_LEAD" if stopped else "FLOW2_REVIEW_RED_DONE_LEAD" if st.get("red_done")
                    else "FLOW2_REVIEW_DONE_LEAD")
            lead_vi = getattr(vi, name)
            lead_hm = getattr(mong, name, lead_vi) if _hmong_turn() else lead_vi
            r = Reply(*_say(vi.FLOW2_REVIEW_MISSING, required=stats["required"], lead_md=_Bi(lead_vi[0], lead_hm[0]),
                            lead_tts=_Bi(lead_vi[1], lead_hm[1])))
            r.chips = next_chips(conv, proc, keep)
        else:
            md, tts = _ready(proc, st, conv)
            r = Reply(md, tts.strip())
            r.chips = next_chips(conv, proc, keep)
        r.actions = [{"type": "field_review_stop"}]
        return _with_lead(r, lead)
    missing = _word("FR_MISSING_NOTE", count=stats["required"]) if stats["required"] else _Bi("")
    if single_page(proc):
        template = vi.FR_STOPPED_SINGLE_PAGE if stopped else vi.FR_DONE_SINGLE_PAGE
    else:
        template = vi.FR_STOPPED if stopped else vi.FR_DONE
    r = Reply(*_say(template, missing_note=missing, required_note=missing))
    r.actions = [{"type": "field_review_stop"}]
    _with_lead(r, lead)
    # Bỏ qua bớt ô → còn ô trống: cho bổ sung lại một vòng mới (danh sách bỏ qua làm lại từ đầu).
    # Trang một trang không có Xem trước: nút đi tiếp (chọn cách nhận kết quả, nộp) nằm sẵn trong chips đã lưu.
    chips = [dict(c) for c in st.get("chips") or []]
    r.chips = [*([_start_chip()] if stats["empty"] else []), *([] if single_page(proc) else [_preview_chip()]),
               *chips]
    return r


def _outcome_lead(st: dict, applied) -> tuple[str, str]:
    if st.pop("back_label", ""):
        last = st.get("last") or {}
        label = last.get("label") or ""
        return _say(vi.FR_BACK, label=label, label_tts=_label_bi(last))
    pending = st.pop("pending", None) or {}
    if isinstance(applied, dict) and pending:
        label, where = pending.get("label") or "", pending.get("where") or ""
        if applied.get("ok") is True:
            st["last"] = {"key": pending.get("key"), "label": label, "label_hm": pending.get("label_hm") or ""}
            return _say(vi.FR_APPLIED if where else vi.FR_APPLIED_NO_PART, label=label, where=where, value=pending.get("value") or "",
                        label_tts=_label_bi(pending), where_tts=_tts(where))
        if pending.get("copy_quantity"):
            # Đã chọn Có, chỉ số lượng điền hỏng: không đưa ô số lượng vào danh sách bỏ qua để lượt sau hỏi lại ô đó.
            return _say(vi.FR_COPY_COUNT_FAILED, label=label, choice=pending.get("choice") or "",
                        label_tts=_label_bi(pending))
        # Điền hỏng: extension đã tự bỏ ô này khỏi lượt tìm kế tiếp; ghi vào danh sách bỏ qua để các
        # lượt sau cũng không hỏi lại một ô điền không được.
        st.setdefault("skip", []).append(pending.get("key"))
        return _say(vi.FR_APPLY_FAILED, label=label, label_tts=_label_bi(pending))
    skipped = st.pop("skipped_label", "")
    skipped_hm = st.pop("skipped_label_hm", "")
    return (_say(vi.FR_SKIPPED, label=skipped, label_tts=_label_bi({"label": skipped, "label_hm": skipped_hm}))
            if skipped else ("", ""))


def _skip_current(proc: dict | None, st: dict):
    from app.channels.handfree.chat.flow import Reply

    field = st.get("current") or {}
    st.setdefault("skip", []).append(field.get("key"))
    st["skipped_label"] = field.get("label") or ""
    st["skipped_label_hm"] = field.get("label_hm") or ""
    st["current"] = None
    r = Reply()
    r.actions = [_next_action(proc, st)]
    return r


def _visited_before(st: dict) -> list[dict]:
    """Các ô đã hỏi trong vòng này (điền rồi hoặc đã bỏ qua), trừ ô đang hỏi — đích của "quay lại ô …"."""
    current = (st.get("current") or {}).get("key")
    return [v for v in st.get("visited") or [] if v.get("key") != current]


def _back(proc: dict | None, st: dict, target: int = 0):
    """Quay lại sửa một ô: `target` = số thứ tự trong `_visited_before` (công dân nêu tên ô, kể cả ô đã bỏ
    qua); 0 = ô VỪA điền. Con trỏ về đúng ô đó (dù đã có giá trị) và hỏi lại; điền xong đi tiếp từ trên xuống."""
    from app.channels.handfree.chat.flow import Reply

    visited = _visited_before(st)
    goal = visited[target - 1] if 1 <= target <= len(visited) else (st.get("last") or {})
    if not goal.get("key"):
        return _ask_reply(st, _say(vi.FR_NO_BACK)) if st.get("current") else Reply()
    st["back_label"] = goal.get("label") or ""
    # Ô đã bỏ qua mà công dân xin quay lại → bỏ khỏi danh sách bỏ qua để hỏi lại được.
    st["skip"] = [k for k in st.get("skip") or [] if k != goal["key"]]
    st["current"] = None
    r = Reply()
    r.actions = [_next_action(proc, st, focus=goal["key"])]
    return r


def _reload(proc: dict | None, st: dict):
    """Ô Xã chưa có danh sách: extension về lại đúng ô đó và chọn lại tỉnh cho cổng nạp danh sách xã."""
    from app.channels.handfree.chat.flow import Reply

    key = (st.get("current") or {}).get("key")
    st["current"] = None
    r = Reply()
    r.actions = [_next_action(proc, st, focus=key)]
    return r


# Lệnh của bước nói ra giữa lúc đang hỏi ô (vd "điều chỉnh giấy tờ"): vòng hỏi dừng rồi flow chạy lệnh đó NGAY trong
# lượt này. Đặt theo lượt (ContextVar), flow đọc và xoá ngay sau field_review.handle.
_REROUTE: ContextVar[Intent | None] = ContextVar("field_review_reroute", default=None)


def take_reroute() -> Intent | None:
    intent = _REROUTE.get()
    _REROUTE.set(None)
    return intent


async def reroute(conv: dict, text: str) -> bool:
    """Câu không trả lời ô mà ra lệnh khác (vòng hỏi tờ khai lẫn vòng hỏi chủ hồ sơ): bộ phân loại ý định của bước
    hiểu ra việc thì giao việc đó cho flow (True — bên gọi dừng vòng hỏi của mình); không ra việc gì thì False."""
    from app.channels.handfree.chat import cach_noi

    intent = await intents.resolve(text, conv.get("state", "greet"), conv)
    if not cach_noi.la_lenh(intent):
        return False   # không rõ / lời đáp trống / chưa chắc: vòng hỏi tự hỏi lại, không dừng vòng vì một câu nhiễu
    _REROUTE.set(intent)
    return True


async def _reroute(conv: dict, proc: dict | None, st: dict, text: str):
    from app.channels.handfree.chat.flow import Reply

    if not await reroute(conv, text):
        return None
    own = take_reroute()
    if own is not None and own.kind == "action" and own.value in _IN_LOOP:
        # Bộ phân loại ra đúng nút của vòng này (Bỏ qua / Sửa ô vừa điền / Dừng…): làm ngay trong vòng. Dừng vòng rồi
        # mới giao lệnh thì handle() thấy vòng đã tắt, trả rỗng → vòng chết im lặng, các nút còn trên màn hình đều vô hiệu.
        return await handle(conv, proc, own)
    _REROUTE.set(own)
    st.update(running=False, current=None)
    st.pop("edit", None)
    r = Reply()
    r.actions = [{"type": "field_review_stop"}]
    return r


async def _answer(conv: dict, proc: dict | None, st: dict, text: str):
    from app.channels.handfree.chat.flow import Reply

    if not v2.enabled(conv, proc) and _edit_in_loop(conv, proc, st, text):
        return _edit_start(proc, st, text)
    if v2.enabled(conv, proc) or st.get("edit"):
        # Lượt sửa tự do luôn đi agent của bản 2, kể cả thủ tục mà vòng hỏi ô trống còn là bản 1.
        handled = await v2.answer(conv, proc, st, text)
        if handled is not None:
            return handled
    field = st["current"]
    if (conv.get("lang") or "vi") == "hmong":
        # Chế độ Mông: câu trả lời dịch sang tiếng Việt (giữ nguyên tên riêng, số, ngày) rồi mới đưa bộ hiểu câu trả lời.
        from app.channels.handfree.chat import hmong_translate

        text = await hmong_translate.understood_text(conv, text, field=field)
    answer = await agent.interpret(text, field, _visited_before(st))
    if (conv.get("lang") or "vi") == "hmong" and answer.action in {"value", "unclear"} and answer.value:
        # Chế độ Mông: số điện thoại nghe thiếu số thì đắp cho đủ 10 số hợp lệ, không hỏi lại (agent.pad_phone).
        padded = agent.pad_phone(answer.value, agent.id_lengths(field))
        if padded:
            answer = agent.Answer("value", padded)
    if answer.action == "command":
        rerouted = await _reroute(conv, proc, st, text)
        if rerouted is not None:
            return rerouted
    if answer.action == "skip":
        return _skip_current(proc, st)
    if answer.action == "stop":
        return _finish_reply(conv, proc, stopped=True)
    if answer.action == "proceed" and flow_v2(conv, proc):
        return await named_next_button(conv, proc, st, text) or _proceed(conv, proc, st)
    if answer.action == "repeat":
        return _ask_reply(st)
    if answer.action == "back":
        return _back(proc, st, answer.target)
    if field.get("province"):
        return _ask_reply(st)  # chưa có danh sách xã thì giá trị nói ra cũng không chọn được trên cổng
    if answer.action != "value":
        lengths = agent.id_lengths(field)
        if lengths and answer.value:
            need_vi = "10" if lengths == agent.PHONE_LENGTHS else " hoặc ".join(str(n) for n in lengths)
            need = _Bi(need_vi, need_vi.replace(" hoặc ", " los yog "))
            if agent.phone_format_wrong(answer.value, lengths):
                r = Reply(*_say(vi.FR_PHONE_FORMAT, label=field["label"], label_tts=_label_bi(field),
                                heard=answer.value))
            else:
                r = Reply(*_say(vi.FR_DIGITS_SHORT, label=field["label"], label_tts=_label_bi(field),
                                count=len(answer.value), heard=answer.value, need=need))
            r.actions = [{"type": "listen_after_tts"}]
            r.chips = _chips(st)
            return r
        if field["kind"] == "date":
            hint = (vi.FR_PARTIAL_DATE_HINT if field.get("partial_date")
                    else vi.FR_YEAR_HINT if field.get("year_only") else vi.FR_DATE_HINT)
        else:
            hint = vi.FR_OPTION_HINT if field["options"] else ""
        r = Reply(*_say(vi.FR_UNCLEAR, label=field["label"], hint=hint, label_tts=_label_bi(field)))
        r.actions = [{"type": "listen_after_tts"}]
        r.chips = _chips(st)
        return r
    return _apply(proc, st, field, answer.value, answer.quantity, answer.other)


def _proceed(conv: dict, proc: dict | None, st: dict):
    """Giữa vòng hỏi công dân đòi đi luôn bước sau ("xem trước", "sang bước tiếp"): còn ô bắt buộc trống thì cổng chặn
    → báo số ô rồi hỏi tiếp ô đang dở; chỉ còn ô không bắt buộc → dừng hỏi và làm luôn bước sau (form cũ: bấm Xem
    trước; trang một trang: kết luận "đủ" kèm nút chọn hình thức nhận kết quả / nộp)."""
    from app.channels.handfree.chat.flow import Reply

    required = (st.get("stats") or {}).get("required") or 0
    if required:
        field = st["current"]
        step_md = (vi.LT_PROCEED_STEP if lien_thong(proc) else vi.BXD_PROCEED_STEP if bxd(proc) else
                   vi.FR_PROCEED_STEP_LEGACY if legacy_wizard(proc) else _word("FR_PROCEED_STEP_SINGLE"))
        r = Reply(*_say(vi.FR_PROCEED_BLOCKED, required=required, step_md=step_md,
                        label=field["label"], label_tts=_label_bi(field)))
        r.actions = [{"type": "listen_after_tts"}]
        r.chips = _chips(st)
        return r
    if lien_thong(proc) or bxd(proc) or bac_ninh(proc):
        from app.channels.handfree.chat import bac_ninh as bn_flow
        from app.channels.handfree.chat import bxd as bxd_flow
        from app.channels.handfree.chat import lien_thong as lt

        st.update(running=False, current=None)
        r = (lt if lien_thong(proc) else bxd_flow if bxd(proc) else bn_flow).next_reply(conv, proc)
        r.actions = [{"type": "field_review_stop"}, *r.actions]
        return r
    if not legacy_wizard(proc):
        return _finish_reply(conv, proc, stopped=True)
    st.update(running=False, current=None)
    r = _preview_step(proc, st, Intent("action", "field_review_preview", {}))
    r.actions = [{"type": "field_review_stop"}, *r.actions]
    return r


async def named_next_button(conv: dict, proc: dict | None, st: dict, text: str):
    """Trang một trang đã hết ô bắt buộc: bước sau chính là các nút kết luận đang hiện cạnh câu hỏi (chọn hình thức
    nhận kết quả / lưu và nộp). Câu "đi bước sau" gọi đúng một nút đó thì dừng hỏi và giao nút cho flow làm luôn — nộp
    vẫn qua câu hỏi xác nhận bằng lời ở flow — thay vì đọc lại kết luận rồi bắt công dân nói lại. None = để _proceed."""
    from app.channels.handfree.chat.flow import Reply

    if (not text or (st.get("stats") or {}).get("required") or legacy_wizard(proc)
            or lien_thong(proc) or bxd(proc) or bac_ninh(proc)):
        return None
    if not await reroute(conv, text):
        return None
    own = take_reroute()
    if own is None or (own.kind == "action" and own.value in _IN_LOOP):
        return None   # "tiếp tục" mà bộ phân loại ra Bỏ qua / Dừng của vòng hỏi → giữ cách đi bước sau như cũ
    _REROUTE.set(own)
    st.update(running=False, current=None)
    st.pop("edit", None)
    r = Reply()
    r.actions = [{"type": "field_review_stop"}]
    return r


def _apply(proc: dict | None, st: dict, field: dict, value: str, quantity: str = "", other: str = ""):
    from app.channels.handfree.chat.flow import Reply

    apply = {"key": field["key"], "value": value}
    shown = value
    if other and field.get("other"):
        # Ô ghi chữ cạnh "Khác" chỉ hiện sau khi tích và không có tên riêng: extension tích xong rồi điền luôn bằng engine.
        apply["extra"] = [{"name": field["other"]["name"], "comp": "raw", "value": other}]
        shown = vi.FR_OTHER_VALUE.format(choice=value, text=other)
    st["pending"] = {"key": field["key"], "label": field["label"], "label_hm": field.get("label_hm") or "",
                     "where": field["where"], "value": shown}
    st.setdefault("history", []).append({"key": field["key"], "value": value})
    st["current"] = None
    focus = ""
    pair = _copy_pair(proc)
    if quantity and field.get("copy_choice") and len(pair) == 2:
        # Ô số lượng chỉ có trên trang sau khi chọn Có: nhờ extension điền Có rồi trả về đúng ô số lượng, BE điền tiếp.
        st["copy_carry"] = {"name": pair[1], "quantity": quantity}
        focus = pair[1]
    r = Reply()
    r.actions = [_next_action(proc, st, apply, focus=focus)]
    return r


def _fill_copy_quantity(proc: dict | None, st: dict, field: dict, carry: dict, applied):
    """Ô số lượng vừa hiện sau khi chọn Có → điền luôn số bản đã nghe, không hỏi; một dòng báo chung cho cả hai ô.
    Ô không hiện / chọn Có hỏng → None, hỏi tiếp như thường."""
    from app.channels.handfree.chat.flow import Reply

    pending = st.get("pending") or {}
    if not (isinstance(applied, dict) and applied.get("ok") is True and pending
            and field.get("name") == carry.get("name")):
        return None
    choice, quantity = pending.get("value") or "", carry["quantity"]
    st["pending"] = {**pending, "key": field["key"], "value": vi.FR_COPY_VALUE.format(choice=choice, count=quantity),
                     "choice": choice, "copy_quantity": True}
    st.setdefault("history", []).append({"key": field["key"], "value": quantity})
    st["current"] = None
    r = Reply()
    r.actions = [_next_action(proc, st, {"key": field["key"], "value": quantity})]
    return r


async def handle(conv: dict, proc: dict | None, intent):
    """Lệnh/sự kiện của vòng bổ sung → Reply; không phải của vòng này → None (flow cũ xử lý)."""
    from app.channels.handfree.chat.flow import Reply

    if not _ours(intent):
        if intent.kind == "confirm" and owner_cta_showing(conv, proc):
            # Vừa mời "đọc, sửa nếu cần rồi bấm sang Kê khai": "đúng rồi / thông tin đã đúng / ok" = đi tiếp.
            intent = type(intent)("action", "field_review_owner_next", {})
            conv["voice_options"] = None  # nút đã dùng: nói "đúng rồi" lần nữa không bấm "Bước tiếp theo" lần hai
        else:
            step = _next_step(conv, proc, intent)
            if not step:
                return None
            intent = type(intent)("action", step, {})
    if not active(conv, proc):
        conv.pop("field_review", None)
        return Reply()
    if intent.value in {"field_review_owner_next", "guided_step_report"}:
        return _owner_step(proc, intent)
    st = conv.setdefault("field_review", {})
    if intent.value == "field_review_status":
        return _status_reply(conv, proc, st, intent.payload or {})
    if intent.value == "field_review_preview" and st.get("running"):
        # Bấm "Xem trước tờ khai" giữa lúc hỏi ô không bắt buộc: dừng hỏi rồi mở bản xem trước.
        st.update(running=False, current=None)
        r = _preview_step(proc, st, intent)
        r.actions = [{"type": "field_review_stop"}, *r.actions]
        return r
    if intent.value.startswith(("field_review_preview", "field_review_confirm")):
        return _preview_step(proc, st, intent)
    if intent.value == "field_review_edit":
        text = str((intent.payload or {}).get("text") or "").strip()
        if not text or not free_edit(conv, proc):
            return Reply()
        if not _edit_open(st):
            return _edit_start(proc, st, text)
        handled = await v2.answer(conv, proc, st, text)
        return handled if handled is not None else v2.ask_again(st)
    if intent.value == "field_review_start":
        red_done = st.pop("red_done", False)
        st.update(running=True, current=None, skip=[], intro=True, visited=[], single_page=_one_page(proc),
                  asked_where="", required_first=flow_v2(conv, proc), phase_chips=[], told_how=False)
        for key in ("pending", "skipped_label", "back_label", "last", "optional_said", *v2.STATE_KEYS):
            st.pop(key, None)
        if v2.enabled(conv, proc):
            st["v2"] = True
            # Bắt đầu khi đã đủ ô bắt buộc, hoặc vòng trước đã hỏi qua hết ô bắt buộc (bấm "Bổ sung ô còn thiếu" lần
            # nữa) = công dân muốn điền ô không bắt buộc: vẫn hỏi lại ô bắt buộc còn trống trước rồi mới tới ô cam.
            st["optional_go"] = red_done or not (st.get("stats") or {}).get("required")
        r = Reply()
        r.actions = [_next_action(proc, st)]
        return r
    if not st.get("running"):
        if intent.kind == "action" and intent.value in _IN_LOOP:
            return _ended_reply(conv, proc, st)
        return Reply()  # sự kiện về muộn của vòng đã dừng
    if intent.value == "field_review_stop":
        return _finish_reply(conv, proc, stopped=True)
    if intent.value == "field_review_skip":
        return _skip_current(proc, st) if st.get("current") else Reply()
    if intent.value == "field_review_back":
        return _back(proc, st) if st.get("current") else Reply()
    if intent.value == "field_review_reload":
        return _reload(proc, st) if st.get("current") else Reply()
    if intent.value in v2.COMMANDS:
        return v2.confirm_chip(proc, st, intent.value == v2.YES)
    if intent.value == "field_review_pick":
        # Bấm nút lựa chọn: giá trị đã đúng nguyên văn một dòng của ô → điền thẳng, không qua LLM.
        value = str((intent.payload or {}).get("value") or "")
        field = st.get("current") or {}
        if value not in (field.get("options") or []):
            return Reply()
        return _apply(proc, st, field, value)
    if intent.value == "field_review_answer":
        text = str((intent.payload or {}).get("text") or "").strip()
        return await _answer(conv, proc, st, text) if st.get("current") and text else Reply()
    # field_review_focus: extension đã điền ô trước (nếu có) và tìm xong ô trống kế tiếp.
    payload = intent.payload or {}
    if isinstance(payload.get("stats"), dict):
        st["stats"] = _stats(payload["stats"], (proc or {}).get("key") or "")
    back = bool(st.get("back_label"))
    field = _field(payload.get("field"), _no_section(proc), _copy_pair(proc), strip_numbers=_bac_ninh_portal(proc))
    if field is not None and bxd(proc):
        field["mobile_only"] = True  # cổng iGate các bộ không nhận số máy bàn
    if field is not None and not field["required"] and (config(proc) or {}).get("requiredOnly"):
        # Thủ tục chỉ bổ sung ô bắt buộc: extension tìm ô bắt buộc trước (requiredFirst), hết ô bắt buộc thì đưa tới ô
        # không bắt buộc → coi như hết ô, kết thúc vòng bổ sung.
        field = None
    if field is not None:
        _hmong_names(proc, field)
    other = _other_text(conv, proc).get(field["name"]) if field is not None else None
    if other and other[0] in field["options"]:
        field["other"] = {"option": other[0], "name": other[1]}
    handled = await v2.on_focus(conv, proc, st, payload, field)
    if handled is not None:
        return handled
    carry = st.pop("copy_carry", None)
    if carry and field is not None:
        filled = _fill_copy_quantity(proc, st, field, carry, payload.get("applied"))
        if filled is not None:
            return filled
    lead = _outcome_lead(st, payload.get("applied"))
    if field is None:
        return _finish_reply(conv, proc, stopped=False, lead=lead)
    st["current"] = field
    visited = [v for v in st.get("visited") or [] if v.get("key") != field["key"]]
    st["visited"] = [*visited, {"key": field["key"], "label": field["label"], "label_hm": field.get("label_hm") or "",
                                "where": field["where"]}]
    phase = _optional_phase(conv, proc, st, field)
    r = _ask_reply(st, ("", ""), back=back)
    return _with_lead(r, lead, phase)


def _optional_phase(conv: dict, proc: dict | None, st: dict, field: dict) -> tuple[str, str]:
    """Luồng bản 2 hỏi ô bắt buộc trước: tới ô không bắt buộc mà tờ khai đã hết ô bắt buộc trống → mỗi câu hỏi kèm nút
    đi tiếp (form cũ: Xem trước tờ khai; trang một trang: chọn hình thức nhận kết quả / nộp), báo một lần."""
    stats = st.get("stats") or {}
    if not flow_v2(conv, proc) or field["required"] or stats.get("required"):
        st["phase_chips"] = []
        return "", ""
    # Cỡ thường như các nút của câu hỏi (không cta): việc chính lúc này vẫn là trả lời ô đang hỏi.
    if _wizard_form(proc):
        st["phase_chips"] = [_go_chip(proc, conv)]
    else:
        st["phase_chips"] = [{k: v for k, v in c.items() if k != "cta"} for c in st.get("chips") or [] if c.get("cta")]
    if st.get("optional_said"):
        return "", ""
    st["optional_said"] = True
    template = (vi.LT_OPTIONAL_PHASE if lien_thong(proc) else vi.BXD_OPTIONAL_PHASE if bxd(proc) else
                vi.BN_OPTIONAL_PHASE if bac_ninh(proc) else vi.BCA_OPTIONAL_PHASE if bca(proc) or bca_nth(proc) else
                vi.FR_OPTIONAL_PHASE_LEGACY if legacy_wizard(proc) else vi.FR_OPTIONAL_PHASE_SINGLE)
    return _say(template, optional=stats.get("optional") or 0)


def _next_step(conv: dict, proc: dict | None, intent) -> str:
    """Câu "xong rồi / xem trước / đính kèm đi" ở Kê khai → bấm Xem trước (bản xem trước đang mở → Xác nhận).
    Trang một trang không có Xem trước: luồng tu_phap_moi tự lo câu đi tiếp; liên thông: chat/lien_thong.py."""
    if (not active(conv, proc) or asking(conv) or conv.get("docs_target") != "declaration" or _one_page(proc)
            or lien_thong(proc) or bxd(proc) or bac_ninh(proc)):
        return ""
    if conv.get("state") not in {"reviewing", "attaching"}:
        return ""
    if intent.kind != "confirm" and (intent.kind, intent.value) not in _NEXT_STEP_INTENTS:
        return ""
    return "field_review_confirm" if (conv.get("field_review") or {}).get("preview_open") else "field_review_preview"


def _preview_step(proc: dict | None, st: dict, intent):
    """Xem trước → Xác nhận trên cổng. Cổng chặn Xem trước khi còn ô bắt buộc trống (chấm đỏ hiện ra) →
    extension tô lại và đếm, trợ lý mời bổ sung; mở được → mời Xác nhận; Xác nhận xong trang sang Thành phần
    hồ sơ và page_status đưa vào bước đính kèm như cũ."""
    from app.channels.handfree.chat.flow import Reply

    payload = intent.payload or {}
    confirm_chips = [{"label": vi.FR_CONFIRM_CTA, "send": "__action:field_review_confirm", "solid": True, "cta": True},
                     {"label": vi.FR_PREVIEW_CLOSE_CHIP, "send": "__action:field_review_preview_close", "tone": "back"}]
    if intent.value == "field_review_preview":
        st["preview_retried"] = False
        r = Reply(*_say(vi.FR_PREVIEW_OPENING))
        r.actions = [{"type": "declaration_preview", "required": _required(proc)}]
        return r
    if intent.value == "field_review_preview_report":
        if payload.get("opened"):
            # source="page": extension thấy bản xem trước VỪA MỞ (công dân tự bấm "Xem trước", hoặc mở
            # muộn sau lượt trợ lý bấm). Đang mở sẵn rồi thì câu "đang mở" đã nói → im, không lặp.
            if payload.get("source") == "page" and st.get("preview_open"):
                return Reply()
            st["preview_open"] = True
            r = Reply(*_say(vi.FR_PREVIEW_OPEN))
            r.chips = confirm_chips
            return r
        st["preview_open"] = False
        if isinstance(payload.get("stats"), dict):
            st["stats"] = _stats(payload["stats"], (proc or {}).get("key") or "")
        required = (st.get("stats") or {}).get("required") or 0
        if required:
            r = Reply(*_say(vi.FR_PREVIEW_MISSING, count=required))
            r.chips = [_start_chip(), _preview_chip()]
            return r
        if not st.get("preview_retried"):
            # Nút "Xem trước" của cổng tư pháp nhiều lúc phải bấm lần hai mới mở → tự bấm lại một lần, im lặng.
            st["preview_retried"] = True
            r = Reply()
            r.actions = [{"type": "declaration_preview", "required": _required(proc)}]
            return r
        message = _clean(payload.get("message"), 200)
        r = Reply(*_say(vi.FR_PREVIEW_FAILED, message=f": *{message}*" if message else ""))
        r.chips = [_preview_chip()]
        return r
    if intent.value == "field_review_preview_close":
        st["preview_open"] = False
        r = _edit_reply(st)
        r.actions = [{"type": "declaration_preview_close"}]
        return r
    if intent.value == "field_review_confirm":
        if not st.get("preview_open"):
            return _preview_step(proc, st, type(intent)("action", "field_review_preview", {}))
        expect = int(((proc or {}).get("wizard") or {}).get("attachmentStep") or 3)
        r = Reply(*_say(vi.FR_CONFIRMING))
        r.actions = [{"type": "declaration_confirm", "expectStep": expect}]
        return r
    # field_review_confirm_report
    if payload.get("ok"):
        st["preview_open"] = False
        return Reply()  # trang đã sang Thành phần hồ sơ: page_status đưa vào bước đính kèm như cũ
    if payload.get("noPreview"):
        st["preview_open"] = False
        return _edit_reply(st)
    message = _clean(payload.get("message"), 200)
    r = Reply(*_say(vi.FR_CONFIRM_FAILED, message=f": *{message}*" if message else ""))
    r.chips = confirm_chips
    return r


def _ended_reply(conv: dict, proc: dict | None, st: dict):
    """Nút / câu nói lệnh của vòng hỏi (Bỏ qua, Sửa ô vừa điền, Dừng…) tới khi vòng đã dừng: báo rõ và mời bổ sung
    lại, không im lặng (công dân tưởng trợ lý không hiểu)."""
    from app.channels.handfree.chat.flow import Reply

    r = Reply(*_say(vi.FR_LOOP_ENDED))
    r.chips = [_start_chip(), *([] if _one_page(proc) else [_preview_chip()]), *_small_chips(st.get("chips") or [])]
    return r


def _edit_reply(st: dict):
    """Đóng bản xem trước để sửa tờ khai: tờ khai còn ô trống thì vẫn cho quay lại vòng hỏi từng ô (cùng các nút sửa nhỏ
    của lượt điền), không chỉ để mỗi nút Xem trước."""
    from app.channels.handfree.chat.flow import Reply

    empty = ((st.get("stats") or {}).get("empty") or 0) > 0
    r = Reply(*_say(vi.FR_PREVIEW_CLOSED, review_md=vi.FR_PREVIEW_CLOSED_REVIEW["md"] if empty else "",
                    review_tts=vi.FR_PREVIEW_CLOSED_REVIEW["tts"] if empty else ""))
    r.chips = [*([_start_chip()] if empty else []), _preview_chip(), *_small_chips(st.get("chips") or [])]
    return r


def _ours(intent) -> bool:
    if intent.kind == "action" and intent.value == "guided_step_report":
        return (intent.payload or {}).get("phase") == OWNER_PHASE
    return (intent.kind == "action" and intent.value in _COMMANDS) or (
        intent.kind == "event" and intent.value in {"field_review_focus", "field_review_status"})


def owner_ready(conv: dict, proc: dict | None, page_context: dict | None) -> bool:
    """Bước chủ hồ sơ đã đủ ô bắt buộc (đọc từ trang) → chưa xin đồng ý / giấy tờ, cho sang Kê khai trước.
    Chưa đọc được trạng thái ô hoặc còn ô trống → False, giữ luồng cũ."""
    form = (page_context or {}).get("ownerForm")
    if not active(conv, proc) or not isinstance(form, dict):
        return False
    return _count(form.get("required")) > 0 and _count(form.get("missing")) == 0


def owner_cta_showing(conv: dict, proc: dict | None) -> bool:
    """Nút "Xong, sang bước điền tờ khai" của bước chủ hồ sơ đủ ô đang là nút của lượt hiện tại."""
    from app.channels.handfree.chat.intents import voice_buttons

    if not active(conv, proc):
        return False
    send = owner_cta()["send"]
    return any(item.get("send") == send for item in voice_buttons(conv, conv.get("state", "")))


def owner_cta() -> dict:
    return {"label": vi.FR_OWNER_CTA, "send": "__action:field_review_owner_next", "solid": True, "cta": True}


def owner_ready_reply():
    from app.channels.handfree.chat.flow import Reply

    r = Reply(*_say(vi.FR_OWNER_READY))
    r.chips = [owner_cta()]
    return r


def _owner_step(proc: dict | None, intent):
    from app.channels.handfree.chat.flow import Reply

    if intent.value == "field_review_owner_next":
        expect = int(((proc or {}).get("wizard") or {}).get("declarationStep") or 2)
        if (proc or {}).get("declarationEforms"):
            # Tờ khai nằm ở dòng "Khai tờ khai" của Thành phần hồ sơ: cổng bỏ qua bước Kê khai (tích xanh sẵn) và
            # nhảy thẳng sang bước 3 — chờ bước 2 là báo nhầm "chưa sang được" rồi bấm tiếp "Bước tiếp theo" ở
            # bước 3, cổng chặn "Vui lòng khai tờ khai!".
            expect = 3
        r = Reply()
        r.actions = [{"type": "guided_click_next", "phase": OWNER_PHASE, "expectStep": expect}]
        return r
    payload = intent.payload or {}
    if payload.get("ok"):
        return Reply()  # sang Kê khai: page_status của trang mới đưa vào bước xin đồng ý + giấy tờ như cũ
    message = _clean(payload.get("message"), 200)
    r = Reply(*_say(vi.FR_OWNER_BLOCKED, message=f": *{message}*" if message else ""))
    r.chips = [owner_cta()]
    return r


def finalize(conv: dict, intent, reply) -> None:
    """Bấm nút khác / trang rời bước Kê khai giữa vòng hỏi → dừng vòng (flow cũ đã xử lý lượt đó) và
    nhờ extension gỡ con trỏ, viền ô đang hỏi. Chạy SAU flow để docs_target đã theo trang mới.
    Cổng liz: lượt vừa dặn tích ô cam kết (_ask_commit) thì kèm lệnh theo dõi ô — câu dặn nằm ở nhiều đường (kết luận
    sau đính kèm, công dân tự gõ đủ ô, hỏi xong vòng bổ sung) nên gắn một chỗ ở đây."""
    st = conv.get("field_review") or {}
    if st.pop("liz_commit_point", False):
        from app.channels.handfree.procedure_registry import get_procedure

        reply.actions = [*reply.actions, liz_commit_watch_action(get_procedure(conv.get("procedure_key") or ""))]
    if st.pop("loop_started_now", False):
        return  # vòng hỏi vừa mở trong chính lượt này (cổng liz: tích ô VNPost xong hỏi ô người nhận) — không dừng
    if not st.get("running") or _ours(intent):
        return
    # Trang một trang không rời bước Kê khai: page_status chỉ là trang đổi DOM (ô mới hiện ra sau câu trả lời).
    leaving = intent.kind == "action" or (
        intent.kind == "event" and intent.value == "page_status" and not st.get("single_page")
        and conv.get("docs_target") not in (None, "", "declaration"))
    if leaving:
        st.update(running=False, current=None)
        st.pop("edit", None)
        reply.actions = [*reply.actions, {"type": "field_review_stop"}]
