"""State machine toàn trình (docs/03a §3) — TẤT ĐỊNH 100%, LLM chỉ nằm ở intents.py.

Mỗi state 1 handler thuần: nhận (conv, intent) → cập nhật conv + trả Reply.
Bước 3 làm THẬT: greet → confirm_procedure → guide_login → ask_doc_method (+ đổi nơi,
đổi thủ tục, hỏi tự do). Các state sau (qr/collecting/filling...) là stub lịch sự,
được thay ruột ở Bước 5-6 mà KHÔNG đổi khung máy trạng thái.
"""
import asyncio
import json
import logging
from copy import deepcopy
import re
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit

from app.channels.handfree.chat import attach_files
from app.channels.handfree.chat import consent as consent_log
from app.channels.handfree.chat import dvc_rating
from app.channels.handfree.chat import field_review
from app.channels.handfree.chat import bac_ninh
from app.channels.handfree.chat import bxd
from app.channels.handfree.chat import guided_steps as guided
from app.channels.handfree.chat import hkd_tro_ly
from app.channels.handfree.chat import lai_chau
from app.channels.handfree.chat import lien_thong
from app.channels.handfree.chat import owner_review
from app.channels.handfree.chat import page_resume
from app.channels.handfree.chat import resume
from app.channels.handfree.chat import portal_alert
from app.channels.handfree.chat import step_back
from app.channels.handfree.chat.cach_noi import policy as cn_policy
from app.channels.handfree.chat import script_mong as mong
from app.channels.handfree.chat import script_vi as vi
from app.channels.handfree.chat import split_submit
from app.channels.handfree.chat import store as conv_store
from app.channels.handfree.chat import tu_phap_moi as tpm
from app.channels.handfree.chat import tu_phap_v2
from app.channels.handfree.chat import wallet_reuse
from app.channels.handfree.chat.intents import Intent, fold
from app.locations.catalog import (
    PROVINCES,
    find_province,
    handfree_agency_ward,
    portal_agency_province,
    portal_agency_ward,
    province_by_slug,
)
from app.channels.handfree.notify import service as notify_service
from app.channels.handfree.flow_profiles import FLOW_PROFILES
from app.channels.handfree.procedure_registry import (
    attach_off, display_label, for_account, frequent_order, get_attach_pipeline, get_procedure, icon_vx, is_allowed_in_province,
    is_ready_in_province, is_tam_an, is_visible_in_province, portal_submit_rules, procedure_code, procedure_codes, public_list, public_list_for,
)
from app.channels.handfree.profiles import service as profile_service
from app.dashboard.categories import CATEGORIES as COUNTER_CATEGORIES
from app.dashboard.procedures import procedure_category
from app.procedures.agency_level import with_agency_level
from app.procedures.bca import allowed_for_role, for_role
from app.procedures.portal_submit import needs_submit_click
from app.form_snapshots.step_rules import form_snapshot_config
from app.channels.handfree.documents import service as upload_service
from app.channels.handfree.documents.router import _qr_png_base64
from app.dossiers import rating_card
from app.citizen_survey import form as survey_form
from app.citizen_survey import store as survey_store
from app.dossiers import repo as dossiers_repo
from app.channels.handfree.authorization_letter.card import COUNTER_TOOLS_SECTION, counter_tool_items
from app.upload_session import store as up_store

logger = logging.getLogger(__name__)


# Các thủ tục chứng thực đều cho phép chọn gộp một hồ sơ hoặc tách nhiều hồ sơ.
# Riêng chữ ký, giấy tờ tùy thân STT2 chỉ đi cùng hồ sơ đầu tiên.
# Chữ ký người dịch (CTV): mỗi bản dịch có thể là một hồ sơ riêng nên cũng cho chọn.
_ATTACH_MODE_PROCEDURES = {
    "chung-thuc-ban-sao", "chung-thuc-chu-ky", "chung-thuc-chu-ky-nguoi-dich-ctv",
}


def _has_attach_mode(conv: dict) -> bool:
    """Thủ tục cho chọn gộp/tách hồ sơ. Thủ tục registry khai supportsSplitTabs chỉ tính khi extension
    biết đa tab cho nó (supportsRegistrySplitTabs) — bản cũ nhận mode split sẽ đính như gộp."""
    key = conv.get("procedure_key") or ""
    if key in _ATTACH_MODE_PROCEDURES:
        return True
    return ((get_procedure(key) or {}).get("supportsSplitTabs") is True
            and (conv.get("client_capabilities") or {}).get("supportsRegistrySplitTabs") is True)
_ATTACH_ACTION_LEASE_SECONDS = 30
# Khoảng không gửi lại lệnh chọn cơ quan (xem _guide_login_on_page) — đủ cho chọn tỉnh, xã, Đồng ý, Nộp trực tuyến.
_AGENCY_DISPATCH_GAP_SECONDS = 20
# Chữ sidebar tự điền khi lệnh chọn cơ quan không nhận được trả lời nào (sidebar.js select_agency).
_AGENCY_NO_RESPONSE = "trang chưa sẵn sàng"
# Khoảng không bấm lại "Nộp hồ sơ" trên bảng thủ tục cổng tỉnh: bấm xong cổng cần vài giây để dựng modal / đẩy sang
# đăng nhập; watcher báo trạng thái giữa chừng mà bấm lần hai là mở hai hồ sơ (cùng lý do CLICK_COOLDOWN_MS Auto Fill).
_PROVINCE_ROW_GAP_SECONDS = 10
# Số lần tự mở lại link kê khai khi cổng liên thông đưa về trang chủ (sau đăng nhập).
_LIEN_THONG_HOME_REOPEN_MAX = 3


def _is_business_create(proc: dict | None) -> bool:
    """Capability registry, không hardcode key vào flow hội thoại dùng chung."""
    return bool(proc and proc.get("businessWorkflow") == "create")


def _is_business_flow(proc: dict | None) -> bool:
    """Mọi thủ tục chạy trên HkdOnline (thành lập mới / thay đổi nội dung...)."""
    return bool(proc and proc.get("businessWorkflow"))


def _is_enterprise(proc: dict | None) -> bool:
    """Thành lập công ty trên Cổng đăng ký doanh nghiệp qua mạng (registry `enterpriseFlow`): cùng luồng business_* với
    HkdOnline (mở hồ sơ → nhận giấy → business_ready → máy điền), extension chạy máy điền riêng enterprise-registration.js."""
    return bool(proc and isinstance(proc.get("enterpriseFlow"), dict))


def _business_prepare_action(proc: dict) -> dict:
    """Action bootstrap wizard HkdOnline. Luồng THAY ĐỔI chỉ đi tới màn "Tìm kiếm hộ kinh
    doanh" rồi DỪNG (stop_at) — mã số để tra cứu nằm trong Thông báo/GCN, phải nhận giấy tờ
    và chạy pipeline xong FE mới điền tiếp được. Cổng doanh nghiệp: kèm loại hình để máy điền tự đi wizard."""
    workflow = str(proc.get("businessWorkflow") or "create")
    action = {"type": "prepare_business_registration", "workflow": workflow}
    if workflow != "create":
        action["stop_at"] = "search-business"
    if _is_enterprise(proc):
        action["enterpriseFlow"] = dict(proc["enterpriseFlow"])
    return action


def _business_defaults(conv: dict) -> dict | None:
    """Giữ đúng hai mặc định địa phương đang có trong lõi Auto-fill.

    Chúng chỉ là cấu hình UI tất định; dữ liệu nhân thân và nội dung hồ sơ vẫn do pipeline
    trích từ giấy tờ, không suy diễn theo địa bàn.
    """
    loc = conv.get("location") or {}
    province = fold(loc.get("province") or "")
    ward = fold(loc.get("ward") or "")
    defaults: dict = {}
    if "da nang" in province:
        defaults["forceSelfSubmitter"] = True
    if "xuan huong" in ward:
        defaults["businessActText"] = (
            "(Hộ kinh doanh phải thực hiện đúng các quy định của pháp luật về đất đai, "
            "xây dựng, phòng cháy chữa cháy, bảo vệ môi trường, các quy định khác của pháp "
            "luật hiện hành và các điều kiện kinh doanh đối với ngành nghề có điều kiện)"
        )
    return defaults or None


def _business_attachments(conv: dict) -> list:
    """Kế hoạch đính kèm gửi cho máy điền HkdOnline, bỏ tệp đã đính ở lượt trước (theo fid của phiên).

    Đính lại sau "Điều chỉnh giấy tờ": trang tải tệp của cổng không tự bỏ tệp trùng, gửi lại cả phiên là đính hai
    lần. Ghi các fid gửi đi lượt này; chỉ chốt là "đã đính" khi cổng báo xong (_business_attach_commit)."""
    plan = conv.get("attach_plan") or []
    fids = conv.get("attach_plan_fids") or []
    done = set(conv.get("business_attached_fids") or [])

    def fid(item):
        index = item.get("fileIndex")
        return fids[index] if isinstance(index, int) and 0 <= index < len(fids) else ""

    items = [item for item in plan if not (fid(item) and fid(item) in done)]
    conv["business_sent_fids"] = list(dict.fromkeys(f for f in map(fid, items) if f))
    return items


def _business_attach_commit(conv: dict) -> None:
    sent = conv.pop("business_sent_fids", None) or []
    conv["business_attached_fids"] = list(dict.fromkeys([*(conv.get("business_attached_fids") or []), *sent]))


def _business_redo_ok(proc: dict | None) -> bool:
    """Điều chỉnh giấy tờ / điền lại sau khi xong: chỉ thành lập mới — máy điền chạy lại ngay trên hồ sơ nháp đang mở.
    Luồng thay đổi / tạm ngừng / chấm dứt phải tra cứu lại hộ kinh doanh từ đầu, chạy lại dễ mở thêm hồ sơ khác.
    Cổng doanh nghiệp cũng không: trang thành viên / người đại diện là danh sách, chạy lại là thêm bản ghi trùng."""
    return str((proc or {}).get("businessWorkflow") or "") == "create" and not _is_enterprise(proc)


def _business_done_chips(proc: dict | None, conv: dict | None = None) -> list:
    """Điền + đính xong (luồng tờ khai): như thủ tục khác — điều chỉnh giấy tờ (đọc lại, điền lại, đính tệp mới) hoặc
    điền lại các khối từ dữ liệu đã có. Luồng thay đổi nội dung không điền lại được, chỉ có nút đính kèm bổ sung.
    Extension có lệnh Chuẩn bị / Nộp → thêm nút đó (nút Nộp của cổng chỉ hiện sau bước Chuẩn bị)."""
    nop = hkd_tro_ly.nop_chips(conv, proc) if conv is not None else []
    if not _business_redo_ok(proc):
        return [*nop, *([_business_attach_more_chip()] if conv is not None and _business_attach_more_on(conv, proc)
                        else [])]
    return [*nop, _supplement_documents_chip(), {"label": "🔁 Điền lại", "send": "__action:business_refill"}]


# Đính kèm bổ sung (người dùng yêu cầu 30/11/2026: thay đổi nội dung HKD 2.000720, rồi cả chấm dứt / tạm ngừng / cấp lại
# GCN HKD — thủ tục khai businessAttachMore ở registry trợ lý): điền + đính xong, công dân gửi thêm
# giấy tờ → chỉ lập kế hoạch đính kèm (không đọc giấy để điền), extension chỉ chạy máy đính kèm trên hồ sơ đang mở với
# các tệp CHƯA đính (_business_attachments). Không tra cứu lại hộ kinh doanh, không điền lại khối nào.
BUSINESS_ATTACH_MORE_CAPABILITY = "supportsBusinessAttachMore"


def _business_attach_more_on(conv: dict, proc: dict | None) -> bool:
    return bool((proc or {}).get("businessAttachMore")
                and (conv.get("client_capabilities") or {}).get(BUSINESS_ATTACH_MORE_CAPABILITY)
                and not conv.get("submitted_completed"))


def _business_attach_more_chip() -> dict:
    return {"label": "📎 Đính kèm bổ sung", "send": "__action:business_attach_more"}


def _business_attach_more_reply(conv: dict) -> "Reply":
    """Kế hoạch đính kèm của lượt bổ sung đã sẵn sàng → phát lệnh chỉ đính các tệp mới."""
    if conv.get("pipeline_status") not in {"hkd_attach_ready", "business_ready"} or conv.get("business_action_started"):
        return Reply()
    items = _business_attachments(conv)
    if not items:
        # Phiên không có tệp mới (công dân chỉ xem / xoá) → về lại bước xong, không chạy máy đính kèm.
        conv.pop("business_sent_fids", None)
        conv.pop("business_attach_only", None)
        _clear_documents_adjustment(conv)
        conv.update(state="done", pipeline_status="", attach_done=True)
        r = Reply(*_fmt(vi.BUSINESS_ATTACH_MORE_NOTHING))
        r.chips = _business_done_chips(get_procedure(conv.get("procedure_key") or ""), conv)
        return r
    conv["business_action_started"] = True
    r = Reply(*_fmt(vi.BUSINESS_ATTACH_MORE_READY, count=len(items)))
    r.actions = [{
        "type": "attach_business_documents",
        "attachments": items,
        "session_id": conv.get("upload_session_id") or "",
    }]
    return r


# Câu lỗi nguyên văn background.js (prepareSplitAttachQueue) trả khi hàng đợi tách khác còn "running"; sidebar
# (failAll) gửi nguyên câu này trong attach_report.errors.
_SPLIT_QUEUE_BUSY_ERROR = "Đang có một lượt tách hồ sơ khác chưa hoàn tất."


def _is_signature_identity_plan_item(item: dict) -> bool:
    """Nhận đúng item STT2 kể cả khi bảng thật đổi chỉ số dòng."""
    values = {
        fold(item.get("detectedType") or ""),
        fold(item.get("documentName") or ""),
    }
    exact = {
        "can cuoc", "can cuoc cong dan", "the can cuoc", "cccd", "chung minh nhan dan", "cmnd",
        "ho chieu", "passport", "giay chung nhan can cuoc", "giay to tuy than",
    }
    if values & exact or any(value.startswith(("ho chieu ", "passport ")) for value in values):
        return True
    component = fold(item.get("componentName") or "")
    if any(marker in component for marker in (
        "giay to tuy than", "can cuoc dien tu", "the can cuoc", "ho chieu",
    )):
        return True
    # Contract legacy luôn dùng STT2 và chưa có detectedType ổn định.
    return int(item.get("componentIndex") or 0) == 2 and item.get("target") == "existing"


@dataclass
class Reply:
    display_md: str = ""
    tts_text: str = ""
    chips: list = field(default_factory=list)      # [{label, send, solid?}]
    cards: list = field(default_factory=list)      # [{kind, ...}]
    actions: list = field(default_factory=list)    # [{type, ...}] — FE thi hành tuần tự
    awaiting_events: list = field(default_factory=list)
    # Giọng đọc cho tts_text: "vi" | "hmong". handle_turn tự gắn "hmong" khi lượt này
    # có đoạn TTS tiếng Mông (conv lang=hmong + có bản dịch) — FE truyền thẳng cho /ws/tts.
    tts_lang: str = "vi"
    # Cập nhật TẠI CHỖ bong bóng bot gần nhất thay vì thêm bong bóng mới (FE sửa chữ trong bong
    # bóng đang có, router thay câu bot cuối trong history). Chỉ đặt khi client khai
    # supportsReplaceLast — client cũ không biết cờ này sẽ vẽ thêm như trước.
    replace_last: bool = False


# ── Helpers dựng card/chip ──

def _account_province_slug(conv: dict | None) -> str:
    """Tỉnh của TÀI KHOẢN đăng nhập (độc lập location picker) — nguồn khóa thủ tục theo tỉnh."""
    return str(((conv or {}).get("auth_user") or {}).get("province_slug") or "")


def _account_role(conv: dict | None) -> str:
    return str(((conv or {}).get("auth_user") or {}).get("role") or "")


def _proc_title(conv: dict | None, proc: dict) -> str:
    """Tên thủ tục hiện cho tài khoản: tên ngắn, riêng tỉnh khai tên đầy đủ (vd Quảng Trị, thủ tục đất đai)."""
    return display_label(proc, _account_province_slug(conv))


def _account_procedures(conv: dict | None) -> list[dict]:
    """Thủ tục tài khoản được thấy: theo tỉnh tài khoản, rồi theo role (Bộ Công an chỉ thủ tục Bộ Công an)."""
    return for_role(public_list_for(_account_province_slug(conv)), _account_role(conv))


def _kiosk(conv: dict | None) -> bool:
    """Trợ lý chạy trên kiosk tự phục vụ (proxy của agent). App kiosk tự có màn chọn thủ tục và chỉ tính hồ sơ đi qua
    màn đó, nên trợ lý không đưa danh sách / tìm thủ tục: công dân chọn trên kiosk, trợ lý đi tiếp khi hồ sơ mở ra
    (page_resume)."""
    return ((conv or {}).get("client_capabilities") or {}).get("kioskRuntime") is True


def _service_list_card(conv: dict | None = None) -> dict:
    # hiddenFromList: thủ tục ẩn khỏi card nhưng VẪN chạy khi người dân gọi tên
    # hoặc extension detect đúng trang.
    # provinceOnly (registry): thủ tục đặc thù tỉnh → chỉ account đúng tỉnh mới thấy (lọc ở
    # public_list_for). frequent/frequentOrder: FE tách 8 ô "hay dùng" vs sheet "Xem tất cả".
    # Chế độ tiếng Mông: thẻ thêm titleHmong (FE hiện dòng nghiêng dưới tên Việt như mockup).
    hmong = _TURN_LANG.get() == "hmong"
    if _kiosk(conv):
        # Chỉ lời chào cạnh robot, không thẻ thủ tục / danh sách / giấy tờ quầy / đánh giá. kioskHint: dòng nhắc
        # extension hiện sau khi cán bộ bấm "Trò chuyện mới" (trang cổng giữ nguyên, không về trang chủ DVC).
        card = {"kind": "service_list", "items": [], "kiosk": True, "kioskHint": _fmt(vi.KIOSK_HOME_HINT)[0]}
        if hmong:
            card["greetingHmong"] = mong.GREET_HELLO
        return card
    caps = (conv or {}).get("client_capabilities") or {}
    figma_home = caps.get("supportsHomeFigma") is True
    items = []
    for p in _account_procedures(conv):
        if p.get("hiddenFromList"):
            continue
        order = frequent_order(p["key"], figma_home=figma_home)
        item = {
            "key": p["key"],
            "title": _proc_title(conv, p),
            "subtitle": p.get("subtitle", ""),
            "icon": p.get("icon", "📄"),
            "frequent": order is not None,
        }
        codes = procedure_codes(p, (conv or {}).get("auth_user"))
        code = " / ".join(codes)
        if code:
            item["code"] = code  # mã TTHC — ô tìm kiếm của sheet "Tất cả thủ tục" lọc theo mã
        # Tên đầy đủ để tìm theo tên chính thức (title chỉ là tên ngắn).
        if p.get("label") and p["label"] != item["title"]:
            item["label"] = p["label"]
        if order is not None:
            item["frequentOrder"] = order
        category = procedure_category(p)
        if category:
            item["category"] = category  # loại quầy — bảng ghim dịch vụ theo máy lọc theo lĩnh vực quầy
        if figma_home and icon_vx(p["key"]):
            item["iconVx"] = icon_vx(p["key"])
        if hmong:
            title_hmong = mong.PROCEDURE_HMONG.get(p["key"], "")
            if title_hmong:
                item["titleHmong"] = title_hmong
        items.append(item)
    card = {"kind": "service_list", "items": items, "categories": COUNTER_CATEGORIES}
    if hmong:
        card["greetingHmong"] = mong.GREET_HELLO
    # Giấy tờ soạn tại quầy (không phải thủ tục DVC): chỉ extension biết mở tab công cụ mới thấy;
    # bản cũ trên chợ không khai cờ → card y như cũ. Chế độ tiếng Mông ẩn (công cụ chỉ có tiếng Việt).
    # Danh sách công cụ theo tỉnh tài khoản (Bắc Ninh thêm "Uỷ quyền lĩnh lương"); extension chỉ vẽ
    # công cụ nó biết mở, nên bản extension chưa có trang lĩnh lương vẫn chỉ thấy giấy ủy quyền.
    if caps.get("supportsAuthorizationLetter") is True and not hmong:
        card["counterTools"] = {**COUNTER_TOOLS_SECTION,
                                "items": counter_tool_items(_account_province_slug(conv))}
    # Lối vào đánh giá hồ sơ trên Cổng DVC (tài khoản Bắc Ninh bật cài đặt, extension khai supportsDvcRating);
    # bản extension cũ không khai cờ → không có khoá này.
    if conv and dvc_rating.enabled(conv):
        card["dvcRating"] = {**vi.DVC_RATING_LIST_ENTRY, "send": f"__action:{dvc_rating.START}"}
    return card


def _execution_subject_config(proc: dict | None = None) -> dict:
    """Return the resolved justice subject contract, falling back to profile defaults."""
    config = (proc or {}).get("executionSubject")
    if not isinstance(config, dict):
        config = (FLOW_PROFILES.get("tu-phap") or {}).get("executionSubject")
    if not isinstance(config, dict):
        return {}
    # Thủ tục khai executionSubjectKeys: chỉ hiện các đối tượng hợp với thủ tục (kết hôn không có doanh nghiệp / tổ chức).
    keys = (proc or {}).get("executionSubjectKeys")
    if isinstance(keys, list):
        config = {**config, "options": [o for o in config.get("options", [])
                                        if isinstance(o, dict) and o.get("key") in keys]}
    return config


def execution_subject_options(proc: dict | None = None) -> list[dict]:
    """Các đối tượng thực hiện hợp lệ của thủ tục (agent nơi làm dùng làm danh sách đóng)."""
    config = _execution_subject_config(proc)
    if not config.get("enabled"):
        return []
    return [dict(option) for option in config.get("options", []) if isinstance(option, dict)]


def _execution_subject_selection(conv: dict, proc: dict | None = None) -> dict | None:
    config = _execution_subject_config(proc)
    if not config.get("enabled"):
        return None
    options = [option for option in config.get("options", []) if isinstance(option, dict)]
    default = str(config.get("default") or "self")
    selected_key = str(conv.get("execution_subject") or default)
    selected = next((option for option in options if option.get("key") == selected_key), None)
    if selected is None:
        selected = next((option for option in options if option.get("key") == default), None)
    return dict(selected) if selected else None


def _card_subject_config(conv: dict) -> dict:
    """Thẻ nơi làm hiện danh sách đối tượng của hồ sơ tư pháp như trước, chỉ lọc theo executionSubjectKeys nếu thủ
    tục có khai."""
    keys = (get_procedure(conv.get("procedure_key") or "") or {}).get("executionSubjectKeys")
    return _execution_subject_config({"executionSubjectKeys": keys} if keys else None)


def _location_card(conv: dict) -> dict:
    loc = conv.get("location") or {}
    subject_config = _card_subject_config(conv)
    selected = _execution_subject_selection(conv)
    card = {
        "kind": "location_picker",
        "current": {"province": loc.get("province", ""), "ward": loc.get("ward", "")},
        "provinces": PROVINCES,
        "executionSubject": {
            "current": (selected or {}).get("key", ""),
            "options": [dict(option) for option in subject_config.get("options", [])],
        },
    }
    # Thủ tục có nút gạt "Phường/Xã | Sở" (đất đai Quảng Trị): chỉ ở màn xác nhận thủ tục, khi đã biết thủ tục.
    proc = get_procedure(conv.get("procedure_key") or "") if conv.get("state") == "confirm_procedure" else None
    level = _agency_so_level(conv, proc)
    if level:
        toggle = proc["agencySoToggle"]
        card["agencySoToggle"] = {"current": level, "soLabel": toggle["soLabel"], "soText": toggle.get("soText") or "Sở"}
        if toggle.get("soOptions"):
            # Ô chọn văn phòng (người dùng chốt 03/12/2026: chọn trong list, không khoá): mặc định chi nhánh của xã đang
            # chọn (wardOffice), công dân chọn văn phòng khác thì `office` là văn phòng đó.
            ward_office = _agency_card({**proc, **(toggle.get("so") or {})}, loc)
            card["agencySoToggle"].update({
                "options": [dict(option) for option in toggle["soOptions"]],
                "office": _agency_so_office(conv, proc) or ward_office,
                "wardOffice": ward_office,
            })
    # Đọc conv.lang (không ContextVar): router khôi phục phiên rebuild card này NGOÀI handle_turn.
    if (conv.get("lang") or "vi") == "hmong":
        card["hmong"] = dict(mong.LOCATION_CARD_HMONG)
    return card


_GUIDE_INTRO = (
    "Để xem video hướng dẫn làm thủ tục, công dân bấm nút “Mở hướng dẫn”. Công dân cũng có thể dùng camera "
    "điện thoại quét mã QR bên dưới, rồi bấm vào đường link hiện trên điện thoại để xem."
)
_GUIDE_QR_CACHE: dict[str, str] = {}


def _procedure_guide_action(proc: dict) -> dict | None:
    """Video hướng dẫn của thủ tục (guideUrl ở registry handfree) → action vẽ thẻ QR + nút mở link.

    FE vẽ thẻ ngay TRƯỚC câu xác nhận, chỉ hiển thị (lời giới thiệu không đọc). Ảnh QR sinh một lần mỗi link.
    """
    url = str(proc.get("guideUrl") or "")
    if not url:
        return None
    if url not in _GUIDE_QR_CACHE:
        _GUIDE_QR_CACHE[url] = _qr_png_base64(url)
    return {"type": "procedure_guide", "url": url, "qr_png_base64": _GUIDE_QR_CACHE[url], "intro": _GUIDE_INTRO}


def _doc_options_card() -> dict:
    # "profile" (Lấy dữ liệu đã lưu) tạm ẨN — cùng với nút "Lưu hồ sơ" ở bước done. Giữ nhánh
    # xử lý profile bên dưới để bật lại chỉ bằng cách thêm "profile" vào list này.
    card = {"kind": "doc_options", "options": ["qr", "scan"]}
    if _TURN_LANG.get() == "hmong":
        # FE hiện title tiếng Mông nghiêng dưới title Việt của từng lựa chọn.
        card["hmong"] = {k: dict(v) for k, v in mong.DOC_OPTION_HMONG.items()}
    return card


def _proc_label(conv: dict) -> str:
    proc = get_procedure(conv.get("procedure_key") or "")
    return _proc_title(conv, proc) if proc else ""


# ── Tiếng Mông (Hmong) — conv["lang"] == "hmong" (docs mockup: song ngữ + TTS Mông) ──
# handle_turn set _TURN_LANG đầu mỗi lượt; _fmt tra bản Mông theo TÊN KEY của template
# tiếng Việt (reverse map id(dict) → tên) nên 80+ callsite _fmt(vi.X) KHÔNG phải sửa.
# _TURN_HMONG_TTS ghi nhận lượt này có ít nhất 1 đoạn TTS tiếng Mông → Reply.tts_lang.
_TURN_LANG: ContextVar[str] = ContextVar("turn_lang", default="vi")
_TURN_HMONG_TTS: ContextVar[bool] = ContextVar("turn_hmong_tts", default=False)
_VI_KEY_BY_ID = {
    id(value): name
    for name, value in vars(vi).items()
    if isinstance(value, dict) and "md" in value and "tts" in value
}


def _hmong_twin(tpl: dict) -> dict | None:
    """Bản Mông cùng tên key với template tiếng Việt; thiếu bản dịch → None (fallback VI)."""
    key = _VI_KEY_BY_ID.get(id(tpl))
    twin = getattr(mong, key, None) if key else None
    return twin if isinstance(twin, dict) and twin.get("tts") else None


def _hmong_procedure_name(label) -> str:
    """Tên thủ tục tiếng Việt (shortLabel / label) → tên Mông trong PROCEDURE_HMONG; không có thì giữ nguyên."""
    text = str(label or "")
    for proc in public_list():
        if text in (proc.get("shortLabel"), proc.get("label")):
            return mong.PROCEDURE_HMONG.get(proc["key"]) or text
    return text


_VI_LETTERS = re.compile(r"[à-ỹđÀ-ỸĐ]")


def _short_error(error) -> str:
    """Lỗi chèn vào câu cho công dân: exception/thông điệp kỹ thuật (không có chữ Việt) đổi thành câu chung, câu tiếng
    Việt của trang/cổng giữ nhưng cắt gọn. Bản đầy đủ đã nằm ở trace + log."""
    text = " ".join(str(error or "").split())
    low = text.lower()
    if not _VI_LETTERS.search(text):
        if "timeout" in low or "timed out" in low:
            return "máy chủ xử lý quá lâu"
        if any(k in low for k in ("network", "connect", "fetch")):
            return "mất kết nối mạng"
        return "lỗi kỹ thuật"
    return text if len(text) <= 80 else text[:80].rsplit(" ", 1)[0] + "…"


def _fmt(tpl: dict, *, note: dict | None = None, **kw) -> tuple[str, str]:
    """Dựng (markdown, lời đọc) cho MỘT lượt, kèm câu phụ tuỳ chọn.

    `note` phải đi qua ĐÂY chứ không được nối sau bằng `r.display_md += ...`:
      - ở chế độ Mông, _fmt trả về CẢ khối Việt lẫn khối Mông, nối thẳng ra Việt–Mông–Việt–Mông;
      - và nối vào tts là bắt GIỌNG MÔNG ĐỌC CHỮ VIỆT — nghe không ra tiếng gì.
        Đã gặp thật: câu "Xong hết, công dân bấm Đã đưa đủ giấy tờ…" lọt vào cuối lời đọc Mông.
    """
    if "error" in kw:
        kw["error"] = _short_error(kw["error"])
    md, tts = tpl["md"].format(**kw), tpl["tts"].format(**kw)
    note_md = note["md"].format(**kw) if note else ""
    note_tts = note["tts"].format(**kw) if note else ""
    if _TURN_LANG.get() != "hmong":
        return md + note_md, tts + note_tts
    twin = _hmong_twin(tpl)
    if not twin:
        return md + note_md, tts + note_tts  # chưa có bản dịch → hiển thị + đọc tiếng Việt
    # Song ngữ như mockup: giữ nguyên đoạn Việt, thêm dòng Mông in nghiêng bên dưới. Tên thủ tục trong dòng Mông theo
    # tên Mông (PROCEDURE_HMONG) — tên Việt chèn giữa câu là giọng Mông đọc xen tiếng Việt.
    hmong_kw = {**kw, "procedure": _hmong_procedure_name(kw["procedure"])} if "procedure" in kw else kw
    hmong_md = str(twin.get("md") or "").format(**hmong_kw).strip()
    hmong_tts = twin["tts"].format(**hmong_kw)
    note_twin = _hmong_twin(note) if note else None
    if note_twin:
        hmong_md = (hmong_md + str(note_twin.get("md") or "").format(**hmong_kw)).strip()
        hmong_tts += note_twin["tts"].format(**hmong_kw)
    # Câu phụ CHƯA có bản Mông: vẫn hiện ở khối Việt để không mất thông tin, nhưng TUYỆT ĐỐI
    # không nối vào lời đọc — thà nói ít hơn là nói thứ công dân không nghe ra.
    md = (md + note_md).strip()
    if hmong_md:
        md = f"{md}\n\n*{hmong_md}*" if md else f"*{hmong_md}*"
    _TURN_HMONG_TTS.set(True)
    return md, hmong_tts


def _attachment_plan_line(item: dict) -> str:
    """Tên đầy đủ phục vụ engine; hội thoại chỉ nói vị trí đích ngắn, dễ rà."""
    source = str(item.get("fileName") or item.get("documentName") or "?").strip()
    component_index = item.get("componentIndex")
    # Số dòng đếm từ 1; planner nào để 0 là chỉ khớp dòng theo tên (FE coi 0 như không có số) → nói tên dòng.
    if component_index not in (None, "", 0, "0"):
        try:
            target = f"STT {int(component_index)}"
        except (TypeError, ValueError):
            target = "thành phần có sẵn"
    elif item.get("needsAddComponent") or item.get("target") == "new":
        name = str(item.get("documentName") or item.get("componentName") or "tài liệu").strip()
        target = f"thành phần mới “{name}”"
    else:
        target = str(item.get("slotName") or item.get("componentName") or "thành phần phù hợp").strip()
        marker = target.lower().find("tên hồ sơ:")
        if marker >= 0:
            target = target[:marker].strip() or target[marker + len("tên hồ sơ:"):].strip()
        if len(target) > 90:
            target = target[:87].rstrip() + "…"
    return f"- **{source}** → {target}"


def _doc_list(proc: dict, docs: list[dict] | None = None) -> tuple[str, str]:
    """Danh sách giấy tờ → (markdown, câu tts). ƯU TIÊN requiredDocs (cấu trúc, khớp checklist
    phiên QR, gồm cả slot tuỳ chọn); fallback uploadHint text cũ.

    `docs` cho phép truyền checklist THEO BƯỚC — lời bot phải đọc đúng danh sách mà phiên
    giấy tờ đang dùng, không thì công dân nghe một đằng nhìn checklist một nẻo.
    """
    docs = docs if docs is not None else proc.get("requiredDocs")
    if docs:
        show_repeatable_hint = not proc.get("hideRepeatableHint", False)
        lines, tts_req, tts_opt = [], [], []
        for d in docs:
            name = str(d.get("name", ""))
            if d.get("optional"):
                lines.append(f"- {name}" + ("" if "nếu có" in name.lower() else " *(không bắt buộc)*"))
                tts_opt.append(name.split("(")[0].strip())
            else:
                announce_repeatable = bool(d.get("repeatable")) and show_repeatable_hint
                extra = " — không giới hạn số lượng" if announce_repeatable else (
                    " — chụp cả 2 mặt" if d.get("sides") == 2 else ""
                )
                # Nói rõ từng loại dùng làm gì CHỈ khi checklist có từ hai loại trở lên (bước
                # chủ hồ sơ: căn cước để điền form, còn lại để đính kèm) — không thì công dân
                # tưởng phải chứng thực cả căn cước. Còn một loại duy nhất thì không có gì để
                # phân biệt, mà câu "để đính kèm ở bước sau" đọc lúc đang Ở bước đó là sai.
                purpose = str(d.get("purpose") or "").strip() if len(docs) > 1 else ""
                lines.append(f"- **{name}**{extra}" + (f" — *{purpose}*" if purpose else ""))
                # Bản đọc cần chữ "và": trên màn hình có dấu "—" tách hai ý, đọc lên mà dính
                # liền thành "…bản sao không giới hạn…" thì nghe như một cụm danh từ.
                tts_req.append(name + (" và không giới hạn số lượng" if announce_repeatable else (
                    " chụp cả hai mặt" if d.get("sides") == 2 else ""
                )) + (f", {purpose}" if purpose else ""))
        tts = "; ".join(tts_req)
        if tts_opt:
            tts += ". Nếu có, công dân bổ sung thêm: " + "; ".join(tts_opt)
        return "\n".join(lines), tts

    hint = str(proc.get("uploadHint", "")).strip()
    lines = [ln.strip() for ln in hint.splitlines() if ln.strip()]
    # Lấy các dòng đánh số (1. 2. ...) làm danh sách chính; bỏ dòng mô tả bước 3 (đính kèm).
    items = [ln for ln in lines if ln[:2].rstrip(".").isdigit()]
    md = "\n".join(f"- {ln}" for ln in (items or lines[:4]))
    tts = "; ".join(ln.lstrip("0123456789. ") for ln in items[:4]) or "các giấy tờ trong danh sách trên màn hình"
    return md, tts


# ── Máy trạng thái ──


def _wizard_step(proc: dict, name: str, default: int) -> int:
    """Read a resolved profile step while preserving legacy wizard defaults."""
    value = (proc.get("wizard") or {}).get(name, default)
    return value if isinstance(value, int) and value > 0 else default


_DOCS_TARGET_LABELS = {
    "owner": "✅ Đã đưa đủ giấy tờ, điền chủ hồ sơ đi",
    "declaration": "✅ Đã đưa đủ giấy tờ, điền tờ khai đi",
    "attachment": "✅ Đã đưa đủ giấy tờ, đính kèm đi",
    "business": "✅ Đã đưa đủ giấy tờ, xử lý đi",
}

_DOCUMENT_ADJUSTMENT_LABELS = {
    "declaration": "✅ Hoàn tất điều chỉnh, điền lại tờ khai",
    "attachment": "✅ Hoàn tất điều chỉnh, đính kèm lại",
    "owner": "✅ Hoàn tất điều chỉnh, điền lại thông tin chủ hồ sơ",
    "business": "✅ Hoàn tất điều chỉnh, điền và đính kèm lại",
    "business_attach": "✅ Hoàn tất, đính kèm bổ sung",
}


def _docs_page_context(raw: dict | None) -> dict:
    """Chỉ giữ tín hiệu bước cần cho dispatch; không lưu nguyên object DOM do client gửi."""
    raw = raw or {}
    try:
        wizard_step = int(raw.get("wizardStep") or 0)
    except (TypeError, ValueError):
        wizard_step = 0
    try:
        attachment_component_count = int(raw.get("attachmentComponentCount") or 0)
    except (TypeError, ValueError):
        attachment_component_count = 0
    return {
        "wizardStep": wizard_step if wizard_step > 0 else 0,
        "formKind": str(raw.get("formKind") or "")[:80],
        "declarationTarget": raw.get("declarationTarget") is True,
        "attachmentTarget": raw.get("attachmentTarget") is True,
        "attachmentComponentCount": min(100, max(0, attachment_component_count)),
        # Cổng DVC Bộ Công an: có khối "Cơ quan thực hiện" = đang ở trang kê khai (form + cơ quan cùng trang).
        "bcaAgencyBlock": raw.get("bcaAgencyBlock") is True,
        # eForm Nth dichvucong.bocongan.gov.vn: form kê khai đang hiện (True/False); None = extension cũ chưa báo cờ.
        "bcaKeKhaiForm": raw["bcaKeKhaiForm"] if isinstance(raw.get("bcaKeKhaiForm"), bool) else None,
    }


_BCA_NTH_HOST = "dichvucong.bocongan.gov.vn"


def _bca_nth(proc: dict | None) -> bool:
    """Thủ tục điền form + đính kèm trên eForm Nth cổng DVC Bộ Công an (dichvucong.bocongan.gov.vn: thị thực 1.001194,
    hộ chiếu 1.001456, mẫu con dấu 2.001428…)."""
    proc = proc or {}
    return (proc.get("mode") != "attach" and bool(proc.get("hasAttachmentStep"))
            and _BCA_NTH_HOST in ((proc.get("detect") or {}).get("urlScope") or []))


def _bca_form_before_attach(conv: dict | None, proc: dict, page_context: dict | None) -> bool:
    """eForm Nth cổng Bộ Công an: trang kê khai có thể mang LUÔN bảng Thành phần hồ sơ (ô GiayToCuaHoSoOnline_*) — thị
    thực 1.001194 đặt bảng ngay dưới form, cùng một trang (ảnh chạy thật 18/11) → page_status báo attachmentTarget lúc
    form còn trống và trợ lý đính kèm TRƯỚC khi điền. True = form kê khai đang hiện → phải ĐIỀN trước; đính kèm chạy
    sau khi điền (cùng trang: ngay lập tức — _same_page_attach; khác trang: khi sang trang Thành phần hồ sơ).

    Extension mới báo thẳng bcaKeKhaiForm (ô CongDan_* nhìn thấy). Extension cũ không báo → coi trang có form (formKind)
    mà lượt điền chưa chạy là trang kê khai."""
    if proc.get("samePageAttach") or not _bca_nth(proc):
        return False
    ctx = _docs_page_context(page_context)
    if ctx["bcaKeKhaiForm"] is not None:
        return ctx["bcaKeKhaiForm"]
    return bool(ctx["formKind"]) and not (conv or {}).get("main_processing_started")


def _bca_same_page(proc: dict, page_context: dict | None) -> bool:
    """eForm Nth Bộ Công an mà trang vừa báo form kê khai VÀ bảng Thành phần hồ sơ cùng HIỆN (thị thực 1.001194).
    ``bcaPagePhotos`` (đăng ký xe nhập khẩu 1.013066, user 24/11): chỗ đính kèm là các ô tải ảnh đầu trang kê khai, không
    có bảng (extension không báo attachmentTarget) → cứ còn form kê khai là đính cùng trang."""
    ctx = _docs_page_context(page_context)
    return (_bca_nth(proc) and ctx["bcaKeKhaiForm"] is True
            and bool(ctx["attachmentTarget"] or proc.get("bcaPagePhotos")))


def _bca_nth_next_to_attach(conv: dict, proc: dict) -> bool:
    """eForm Nth Bộ Công an có bảng Thành phần hồ sơ ở TRANG SAU (mẫu con dấu, hộ chiếu…): công dân bấm "Đính kèm giấy
    tờ" ở trang kê khai thì trợ lý tự bấm "Đồng ý và tiếp tục" (lệnh lc_next, content/laichau/portal.js nhận mọi trang
    host bocongan) rồi chờ trang đính kèm như cũ — user 20/11/2026 "giống các thủ tục tư pháp". Cần extension có engine
    trang chọn trường hợp Bộ Công an (lai_chau.enabled); bản cũ giữ câu bảo công dân tự sang trang."""
    return _bca_nth(proc) and not _same_page_attach(conv, proc) and lai_chau.enabled(conv, proc)


def _declaration_next_chip(conv: dict, proc: dict | None) -> dict:
    """Nút đi tiếp ở bước Kê khai. eForm Nth Bộ Công an có bảng đính kèm ở trang sau (_bca_nth_next_to_attach): nút
    "Sang Thành phần hồ sơ" (cta — câu kết luận gọi đúng tên nút, còn ô bắt buộc trống thì ẩn như nút đi tiếp khác), không
    phải "Đính kèm giấy tờ" — user 24/11/2026 (2.001428) "giống tư pháp". Còn lại giữ nút Đính kèm giấy tờ."""
    if _bca_nth_next_to_attach(conv, proc or {}):
        return {"label": vi.BCA_NTH_TO_ATTACH_CHIP, "send": "__action:confirm_review", "solid": True, "cta": True}
    return {"label": "📎 Đính kèm giấy tờ ▶", "send": "__action:confirm_review", "solid": True}


def _bca_nth_next_reply(conv: dict, proc: dict) -> Reply | None:
    """Bấm "Đồng ý và tiếp tục" hộ để sang trang đính kèm (xem _bca_nth_next_to_attach); None = không áp dụng. Cổng chặn
    (ô bắt buộc trống, chưa chọn Hình thức nhận kết quả) → extension báo lc_step_report, lai_chau nói lời cổng + nút thử
    lại; trạng thái vẫn chờ trang đính kèm nên công dân tự bấm trên trang cũng được."""
    if not _bca_nth_next_to_attach(conv, proc):
        return None
    conv["state"] = "attaching"
    conv["pipeline_status"] = "waiting_attachment_page"
    conv["attachment_plan_started"] = False
    r = Reply(*_fmt(vi.BCA_NTH_NEXT_TO_ATTACH))
    r.actions = [{"type": "lc_next"}]
    return r


def _same_page_attach(conv: dict, proc: dict) -> bool:
    """Đính kèm CÙNG TRANG kê khai: không có trang "Thành phần hồ sơ" riêng để chờ — điền xong là lập kế hoạch và đính
    ngay trên trang này. Khai tĩnh samePageAttach (cổng 2 tab Bắc Ninh) hoặc eForm Nth Bộ Công an mà trang gần nhất báo
    form + bảng cùng hiện (đọc từ docs_page_context — mỗi lượt chat cập nhật theo trang thật)."""
    return bool(proc.get("samePageAttach")) or _bca_same_page(proc, conv.get("docs_page_context"))


def _account_anchor_pending(conv: dict, proc: dict, page_context: dict | None) -> bool:
    """Tờ khai tư pháp form cũ đã hiện nhưng cổng chưa đổ dữ liệu tài khoản vào khối người yêu cầu (watcher báo
    taiKhoan="cho"): chưa chạy lượt trích ở bước Kê khai. Lượt trích lấy mốc tài khoản từ form_context của lượt chat;
    chạy lúc khối này còn trống thì phân vai không biết ai đang đăng nhập (người yêu cầu là bản thân / cha / mẹ / người
    khác). Watcher tự báo lại khi khối có dữ liệu ("co") hoặc chờ quá lâu ("khong" — tờ khai không có mục này)."""
    if (conv.get("client_capabilities") or {}).get("supportsAccountAnchorWait") is not True:
        return False
    if proc.get("flowProfile") != "tu-phap":
        return False
    return str((page_context or {}).get("taiKhoan") or "") == "cho"


def _resolve_docs_target(proc: dict, page_context: dict | None, conv: dict | None = None) -> str:
    """Suy ra đúng nghiệp vụ từ trang hiện tại theo flow profile của thủ tục.

    Marker bước sau được ưu tiên vì SPA có thể còn giữ DOM/iframe của bước trước.
    """
    target = _resolve_page_docs_target(proc, page_context)
    if target == "attachment" and _bca_form_before_attach(conv, proc, page_context):
        # Trang kê khai eForm Nth Bộ Công an có bảng đính kèm ẩn sẵn: điền trước, điền xong mới chờ trang đính kèm.
        return "declaration"
    if target == "attachment" and conv is not None and _eform_pending(conv, proc):
        # Tờ khai điện tử mở từ chính bảng Thành phần hồ sơ: giấy tờ nhận ở bước này trước hết để
        # điền tờ khai, công dân đi tiếp sang đính kèm thì mới là target attachment.
        return "declaration"
    if target == "attachment" and conv is not None and tpm.liz(proc) and tpm.is_active(proc, conv):
        # Cổng Bộ VHTTDL (liz): form và bảng Thành phần hồ sơ CHUNG một trang nên trang luôn báo attachmentTarget.
        # Giấy tờ chốt ở đây phải điền trước — luồng trang một trang tự đính kèm ngay sau khi điền xong.
        return "declaration"
    if target == "attachment" and conv is not None and attach_off(conv):
        # Tài khoản phường tắt đính kèm thủ tục này: trang Thành phần hồ sơ không phải chỗ nhận giấy tờ để đính. Xét SAU
        # các nhánh trang chung form + bảng đính kèm ở trên (vẫn là kê khai), không thì phường tắt mọi thủ tục
        # (ASSISTANT_ATTACH_OFF_WARDS) mất luôn chỗ nhận giấy để điền tờ khai ở những trang đó.
        return ""
    if not target and conv is not None and proc.get("bcaPortal") and conv.get("agency_done"):
        # Cổng Bộ Công an: chỉ sang bước giấy tờ khi đã thấy khối cơ quan trên trang kê khai (_bca_portal_on_page), form
        # + cơ quan + đính kèm cùng một trang → trang không báo được bước (extension cũ) thì vẫn là kê khai.
        return "declaration"
    return target


def _no_attachment(proc: dict) -> bool:
    """Thủ tục khai KHÔNG có bước đính kèm (hasAttachmentStep False, không phải thủ tục chỉ đính kèm). Trang thường trú
    Bộ Công an (tách hộ 1.010038, xác nhận cư trú 1.010041) luôn có bảng #tblGiayToDinhKem trong DOM nên extension báo
    attachmentTarget — ảnh chạy thật 20/11/2026: trợ lý nhận giấy rồi "đính kèm đi" thay vì điền tờ khai."""
    return proc.get("hasAttachmentStep") is False and proc.get("mode") != "attach"


def _attach_off_reply(conv: dict, proc: dict) -> Reply:
    """Công dân bấm / nói "đính kèm" ở thủ tục tài khoản phường tắt đính kèm (registry.ATTACH_OFF_BY_WARD): không đính,
    nhắc cán bộ tự đính trên trang; luồng Bộ Xây dựng / iGate giữ nút đi tiếp của bước đang đứng."""
    conv["state"] = "reviewing"
    r = Reply(*_fmt(vi.ATTACH_OFF_ACCOUNT))
    if bxd.enabled(conv, proc):
        step = bxd._current(conv)
        if step in (bxd.DECLARATION, bxd.ATTACHMENT):
            r.chips = [bxd._next_chip(step)]
    return r


def _resolve_page_docs_target(proc: dict, page_context: dict | None) -> str:
    if _is_business_flow(proc):
        return "business"
    ctx = _docs_page_context(page_context)
    step = ctx["wizardStep"]
    # Cổng 2-tab cùng trang (Bắc Ninh): DOM chứa ĐỒNG THỜI form kê khai + ô đính kèm nên
    # attachmentTarget luôn dương — phải vào kê khai trước, đính kèm chạy tự động sau khi điền.
    same_page = bool(proc.get("samePageAttach")) and proc.get("mode") != "attach"
    if not same_page and not _no_attachment(proc) and (
            step == _wizard_step(proc, "attachmentStep", 3) or ctx["attachmentTarget"]):
        return "attachment"
    if (step == _wizard_step(proc, "declarationStep", 2)
            or ctx["declarationTarget"] or ctx["formKind"]):
        return "declaration"
    if proc.get("bcaPortal") and ctx["bcaAgencyBlock"]:
        # Trang căn cước "từ đủ 14 tuổi" (18/11/2026): extension không nhận ra form (formKind rỗng) dù đang ở trang kê
        # khai — khối cơ quan chỉ có trên trang kê khai của cổng này.
        return "declaration"
    if step == _wizard_step(proc, "ownerStep", 1):
        return "owner"
    return ""


def _remember_docs_target(conv: dict, proc: dict, page_context: dict | None) -> tuple[str, bool]:
    """Lưu target mới nếu page context nhận diện chắc chắn; trả (target, changed)."""
    # Cổng Bắc Ninh 2 tab cùng DOM luôn có bảng đính kèm: thủ tục chỉ đính kèm có chọn điền khối ủy quyền vẫn phải điền
    # trước, không để dấu vết trang đè thành đính kèm.
    target = bac_ninh.docs_target(conv, proc, _resolve_docs_target(proc, page_context, conv))
    adjustment_target = _documents_adjustment_target(conv)
    if adjustment_target and conv.get("state") in {
        "ask_doc_method", "qr_waiting", "collecting_docs",
    }:
        # Mục đích của lượt này đã được người dùng chọn tường minh từ bước Kê khai hoặc
        # Thành phần hồ sơ. DOM có thể còn giữ dấu vết bước cũ nhưng không được đổi pipeline.
        # Vẫn để _docs_complete kiểm tra trang thật trước khi chạy, nhưng nhãn/nút nhận
        # giấy tờ phải bền theo đúng lựa chọn ban đầu.
        target = adjustment_target
    if not target:
        return str(conv.get("docs_target") or ""), False
    changed = target != conv.get("docs_target")
    conv["docs_target"] = target
    conv["docs_page_context"] = _docs_page_context(page_context)
    # owner_phase chỉ còn phục vụ câu giới thiệu; tuyệt đối không quyết định pipeline.
    conv["owner_phase"] = bool(
        target == "owner" and (proc.get("ownerInfo") or {}).get("enabled")
    )
    return target, changed


def _docs_done_label(target: str) -> str:
    return _DOCS_TARGET_LABELS.get(target, "✅ Đã đưa đủ giấy tờ, xử lý đi")


def _docs_done_label_for_conv(conv: dict) -> str:
    if hkd_tro_ly.attaching_docs(conv):
        return vi.HKD_ATTACH_DOCS_DONE_LABEL
    adjustment_target = _documents_adjustment_target(conv)
    if adjustment_target:
        if (tpm.is_active(get_procedure(conv.get("procedure_key") or ""), conv)
                and tpm.auto_flow(conv)):
            return tpm.adjust_both_label(conv)
        return _DOCUMENT_ADJUSTMENT_LABELS[adjustment_target]
    # Nhánh ủy quyền: xong lượt này trợ lý điền HAI khối rồi đính luôn giấy ủy quyền, nên
    # nhãn "điền chủ hồ sơ đi" vừa sai vai vừa thiếu việc.
    if conv.get("authorization_page") and str(conv.get("docs_target") or "") == "owner":
        return "✅ Đã đưa đủ giấy tờ, điền thông tin và đính kèm đi"
    # Thủ tục chỉ đính kèm Bắc Ninh có chọn điền khối ủy quyền: điền khối đó rồi đính kèm, không phải "điền tờ khai".
    if bac_ninh.fills_authorized_first(conv, get_procedure(conv.get("procedure_key") or "")):
        return "✅ Đã đưa đủ giấy tờ, điền thông tin và đính kèm đi"
    return _docs_done_label(str(conv.get("docs_target") or ""))


def _documents_adjustment_target(conv: dict) -> str:
    """Target bền của lượt điều chỉnh; phiên cũ chưa có field mặc định là attachment."""
    if not conv.get("supplementing_documents"):
        return ""
    target = str(conv.get("documents_adjustment_target") or "")
    return target if target in _DOCUMENT_ADJUSTMENT_LABELS else "attachment"


def _clear_documents_adjustment(conv: dict) -> None:
    conv["supplementing_documents"] = False
    conv["supplement_reuse_session"] = False
    conv["documents_adjustment_target"] = ""
    conv.pop("documents_adjustment_return", None)


# Những gì _start_documents_adjustment ghi đè — chụp lại để "giữ nguyên tờ khai" trả về đúng bước đang dở.
_ADJUSTMENT_KEYS = ("state", "doc_method", "docs_target", "documents_adjustment_target", "docs_dispatch_key", "owner_phase",
                    "auto_attach_after_fill", "main_processing_started", "attachment_plan_started", "attach_plan",
                    "attach_errors", "attach_fail_streak", "attach_trace_request_id", "attach_done", "pipeline_status",
                    "pipeline_error", "awaiting_events", "supplementing_documents", "supplement_reuse_session",
                    "owner_info_done", "owner_fields", "owner_review", "hkd", "hkd_checked", "business_action_started",
                    "business_result", "business_refill_only", "business_attach_only", "fields", "fill_report",
                    "trace_request_id",
                    "second_pass", "refill_keeps_attach",
                    "attach_action_in_progress", "attach_action_dispatch_id", "attach_action_lease_until")


def _upload_fid(item) -> str:
    return str(item.get("fid") or "") if isinstance(item, dict) else str(item)


async def _adjustment_files_unchanged(conv: dict) -> bool:
    """Lượt điều chỉnh mở sau khi ĐÃ đính kèm xong mà chốt lại không thêm cũng không xoá tệp nào (chỉ xem)."""
    back = conv.get("documents_adjustment_return") or {}
    if not (back.get("conv") or {}).get("attach_done") or "fids" not in back:
        return False
    sid = str(conv.get("upload_session_id") or "")
    sess = await up_store.get(sid) if sid else None
    if not sess:
        return False
    # Danh sách y nguyên: có xoá tệp thì có thể công dân muốn đính lại bộ khác → giữ luồng chờ trang đính kèm.
    return {_upload_fid(f) for f in sess.get("files") or []} == set(back.get("fids") or [])


async def _cancel_documents_adjustment(conv: dict, msg: dict | None = None) -> Reply:
    """Bỏ lượt điều chỉnh giấy tờ, không đọc lại / điền lại: trả conv về đúng như trước khi bấm Điều chỉnh giấy tờ
    (bước, kết quả điền, kế hoạch đính), chốt lại phiên giấy tờ đã mở ra, và hiện lại nút của bước đó."""
    sid = str(conv.get("upload_session_id") or "")
    if sid and conv.get("supplement_reuse_session"):
        await upload_service.complete_session(sid)   # phiên được mở lại để thêm / bớt tệp → đóng lại như trước
    back = conv.get("documents_adjustment_return") or {}
    for key, value in (back.get("conv") or {}).items():
        conv[key] = value
    chips = back.get("chips") or []
    _clear_documents_adjustment(conv)
    r = Reply(*_fmt(msg or vi.CN_DIEU_CHINH_HUY))
    r.chips = [dict(c) for c in chips]
    return r


def _update_docs_done_action(target: str, *, adjustment_target: str = "") -> dict:
    label = (_DOCUMENT_ADJUSTMENT_LABELS.get(adjustment_target)
             or _docs_done_label(target))
    return {"type": "update_docs_done_chip", "label": label}


def _attachment_options(conv: dict, extra: dict | None = None) -> dict:
    """Dựng contract planner theo đúng khả năng extension của phiên hiện tại."""
    capabilities = conv.get("client_capabilities") or {}
    options = dict(extra or {})
    # Phiên từ extension cũ phải giữ nguyên options trước đây, kể cả shape, để không làm thay đổi
    # planner/trace đang chạy trên máy cán bộ chưa kịp cập nhật.
    if not capabilities:
        return options
    options.update({
        "attachmentContext": conv.get("attachment_context") or {},
        "supportsSourceSegments": capabilities.get("supportsSourceSegments") is True,
        "supportsAttachmentContext": capabilities.get("supportsAttachmentContext") is True,
        "attachmentEngineVersion": int(capabilities.get("attachmentEngineVersion") or 0),
    })
    procedure = get_procedure(str(conv.get("procedure_key") or "")) or {}
    preferences = conv.get("attachment_preferences") or {}
    split_documents = preferences.get("splitDocuments")
    # Chỉ planner đã công bố capability mới nhận option. Đồng thời bắt buộc engine FE hỗ trợ
    # sourceSegments để extension cũ không thể nhận kế hoạch tách trang ngoài khả năng.
    if (procedure.get("supportsSplitDocuments") is True
            and capabilities.get("supportsSourceSegments") is True
            and isinstance(split_documents, bool)):
        options["splitDocuments"] = split_documents
    # Thẻ căn cước được quét để ĐIỀN FORM; công dân trả lời không chứng thực thì đừng đính nó
    # vào hồ sơ. Chỉ đặt khi đã hỏi và nhận câu trả lời "không" — phiên cũ không có khóa này.
    if conv.get("certify_identity") is False:
        options["excludeIdentityDocuments"] = True
    return options


def _preset_attach_mode(conv: dict) -> str:
    """Cách đính kèm chứng thực đã chọn sẵn trong màn Cài đặt của máy quầy (gộp/tách hồ sơ).

    Chỉ có nghĩa với hai thủ tục chứng thực có lựa chọn gộp/tách. Đổi cài đặt giữa chừng thì áp
    ở lượt đính kèm KẾ TIẾP (giống auto-fill đọc ô tick mỗi lần bấm), nhưng không bao giờ đổi
    lượt đang chạy — queue split đa-tab phải ổn định (xem _attach_plan_settings_changed)."""
    if not _has_attach_mode(conv):
        return ""
    mode = (conv.get("attachment_preferences") or {}).get("attachMode")
    if mode == "split" and _kiosk(conv):
        return ""  # kiosk không mở được nhiều tab: cài đặt tách chỉ dẫn tới câu cảnh báo (_kiosk_split_warning)
    return mode if mode in ("merge", "split") else ""


def _kiosk_split_preset(conv: dict) -> bool:
    return (_kiosk(conv) and _has_attach_mode(conv)
            and (conv.get("attachment_preferences") or {}).get("attachMode") == "split")


def _kiosk_split_warning(conv: dict, tpl: dict | None = None) -> Reply:
    """Kiosk chỉ một khung web, app kiosk xoá đăng nhập ngay khi một hồ sơ nộp xong → không tách nhiều hồ sơ trên
    nhiều tab được. Hỏi đính trên 1 tab (gộp) hay tạm chưa đính; đứng ở choosing_attach_mode tới khi chọn."""
    conv["state"] = "choosing_attach_mode"
    conv["pipeline_status"] = "waiting_attach_mode"
    r = Reply(*_fmt(tpl or vi.KIOSK_SPLIT_WARN))
    one_tab = {"label": "Trên 1 tab", "send": '__action:attach_mode:{"value":"merge"}', "solid": True}
    r.chips = [one_tab] if tpl is vi.KIOSK_ATTACH_LATER else [
        one_tab, {"label": "Tạm thời chưa đính kèm", "send": "__action:kiosk_attach_later"}]
    return r


def _attach_mode_options(conv: dict) -> dict:
    """splitMode cho planner theo attach_mode đã chốt; chưa chốt thì không gửi khóa."""
    mode = conv.get("attach_mode")
    return {"splitMode": mode == "split"} if mode in ("merge", "split") else {}


def _attach_plan_settings_changed(conv: dict) -> bool:
    """Cài đặt đính kèm đã đổi so với lúc lập kế hoạch đang lưu: tách giấy tờ trong file, hoặc
    gộp/tách hồ sơ của chứng thực. Planner tự chạy ngay khi dữ liệu điền về, cán bộ hay đổi cài
    đặt sau đó rồi mới bấm Đính kèm lại — phát lại kế hoạch cũ là phải làm lại cả luồng."""
    wanted = _attachment_options(conv).get("splitDocuments") is True
    if wanted != (conv.get("attach_plan_split_documents") is True):
        return True
    preset = _preset_attach_mode(conv)
    planned_mode = conv.get("attach_plan_attach_mode") or conv.get("attach_mode")
    return bool(preset) and preset != planned_mode


def _replan_attach_if_settings_changed(conv: dict) -> "Reply | None":
    """Cài đặt đổi → bỏ kế hoạch cũ, lập lại theo cài đặt mới ngay trên phiên giấy tờ hiện tại.

    Không đụng lượt đang đính (lease còn) — đổi giữa chừng sẽ làm vỡ queue tách đa-tab."""
    if (not conv.get("attach_plan") or conv.get("attach_action_in_progress")
            or not _attach_plan_settings_changed(conv)):
        return None
    from app.channels.handfree.chat import pipeline_runner

    preset = _preset_attach_mode(conv)
    if preset:
        conv["attach_mode"] = preset
    conv["attach_plan"] = []
    conv["attach_errors"] = []
    conv["attach_fail_streak"] = 0
    conv["attach_done"] = False
    conv["attachment_plan_started"] = True
    conv["pipeline_status"] = "running"
    pipeline_runner.spawn(pipeline_runner.run_attach(
        conv["_id"], conv.get("upload_session_id") or "", conv.get("procedure_key") or "",
        _attachment_options(conv, _attach_mode_options(conv)),
    ))
    return tu_phap_v2.attach_planning_reply(conv, get_procedure(conv.get("procedure_key") or ""))


def _attach_mode_chips() -> list:
    return [
        {"label": "📎 Đính kèm trong 1 hồ sơ",
         "send": '__action:attach_mode:{"value":"merge"}', "solid": True},
        {"label": "🗂️ Đính kèm nhiều hồ sơ",
         "send": '__action:attach_mode:{"value":"split"}'},
    ]


def _attach_mode_gate(conv: dict, proc: dict, files_count: int = 0):
    """Chốt gộp/tách TRƯỚC khi chạy planner → (câu hỏi | None, vừa áp cài đặt sẵn?).

    Phải đi qua đây ở MỌI đường tới bước đính kèm. Luồng quét sớm nhận giấy tờ ngay ở bước chủ
    hồ sơ rồi sang thẳng đính kèm, nếu không gọi thì hai thủ tục chứng thực mất hẳn lựa chọn
    "mỗi tài liệu một hồ sơ riêng" và âm thầm gộp tất cả vào một hồ sơ.
    """
    if (proc.get("mode") != "attach"
            or not _has_attach_mode(conv)):
        return None, False
    preset = _preset_attach_mode(conv)
    if not conv.get("attach_mode") and _kiosk_split_preset(conv):
        return _kiosk_split_warning(conv), False
    # Cài đặt máy quầy luôn thắng lựa chọn cũ của hội thoại: lượt "Điều chỉnh giấy tờ" sau khi
    # cán bộ đổi gộp ↔ tách phải đính theo cài đặt mới, không bắt mở luồng mới từ đầu.
    if conv.get("attach_mode"):
        conv["attach_mode"] = preset or conv["attach_mode"]
        return None, False
    if preset:
        conv["attach_mode"] = preset
        # Tách nhiều hồ sơ là hành vi lớn (mở nhiều tab) — báo 1 câu cho công dân biết.
        return None, preset == "split"
    conv["state"] = "choosing_attach_mode"
    conv["pipeline_status"] = "waiting_attach_mode"
    r = Reply(*_fmt(vi.ATTACH_MODE_ASK, files_count=files_count))
    r.chips = _attach_mode_chips()
    return r, False


def _wait_for_attachment_context(conv: dict) -> bool:
    """Client v2 nên lập plan sau khi DOM bảng đính kèm đã xuất hiện; client cũ chạy như trước."""
    capabilities = conv.get("client_capabilities") or {}
    components = (conv.get("attachment_context") or {}).get("components") or []
    return capabilities.get("supportsAttachmentContext") is True and not components


def _supports_attach_action_lease(conv: dict) -> bool:
    return (conv.get("client_capabilities") or {}).get("supportsAttachActionLease") is True


def _supports_scan_auto_run(conv: dict) -> bool:
    return (conv.get("client_capabilities") or {}).get("supportsScanAutoRun") is True


def _clear_attach_action(conv: dict) -> None:
    conv["attach_action_in_progress"] = False
    conv["attach_action_dispatch_id"] = ""
    conv["attach_action_lease_until"] = None


def _expire_attach_action(conv: dict, *, now: datetime | None = None) -> bool:
    """Mở khóa action bị mất; extension cũ không có lease vẫn giữ contract cũ."""
    if not conv.get("attach_action_in_progress") or not _supports_attach_action_lease(conv):
        return False
    lease_until = conv.get("attach_action_lease_until")
    current = now or datetime.now(timezone.utc)
    if isinstance(lease_until, datetime):
        if lease_until.tzinfo is None:
            lease_until = lease_until.replace(tzinfo=timezone.utc)
        if lease_until > current:
            return False
    # Session cũ có cờ true nhưng chưa có timestamp cũng được phục hồi ngay sau khi nâng cấp.
    _clear_attach_action(conv)
    return True


def _begin_attach_action(conv: dict) -> str:
    conv["attach_action_in_progress"] = True
    if not _supports_attach_action_lease(conv):
        return ""
    dispatch_id = uuid.uuid4().hex
    conv["attach_action_dispatch_id"] = dispatch_id
    conv["attach_action_lease_until"] = (
        datetime.now(timezone.utc) + timedelta(seconds=_ATTACH_ACTION_LEASE_SECONDS)
    )
    return dispatch_id


def _renew_attach_action(conv: dict, dispatch_id: str) -> bool:
    """ACK/heartbeat chỉ được gia hạn đúng action đang chạy, không hồi sinh action cũ."""
    if (
        not dispatch_id
        or not conv.get("attach_action_in_progress")
        or dispatch_id != conv.get("attach_action_dispatch_id")
        or conv.get("attach_done")
    ):
        return False
    conv["attach_action_lease_until"] = (
        datetime.now(timezone.utc) + timedelta(seconds=_ATTACH_ACTION_LEASE_SECONDS)
    )
    return True


def _attach_plan_action(conv: dict, plan: list) -> dict:
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    action = {
        "type": "attach_plan",
        "attachments": plan,
        "session_id": conv.get("upload_session_id") or "",
        "procedure": conv.get("procedure_key") or "",
        "mode": conv.get("attach_mode") or "merge",
        # Bước "Thành phần hồ sơ" theo wizard của thủ tục (MAE = 2, tu-phap = 3) — FE dùng để
        # gate "đúng trang mới chạy engine"; extension cũ không đọc key này vẫn mặc định 3.
        "attach_step": _wizard_step(proc, "attachmentStep", 3),
    }
    # Extension mới chỉ chạy đa tab cho thủ tục ngoài danh sách chép cứng khi lệnh mang cờ này.
    if action["mode"] == "split" and proc.get("supportsSplitTabs") is True:
        action["splitTabs"] = True
    # account khác = None → sidebar bỏ qua). Giữ nguyên hành vi cũ cho mọi trường hợp khác.
    stt1_virtual = conv.get("attach_plan_stt1_virtual")
    if stt1_virtual:
        action["stt1VirtualCopy"] = stt1_virtual
    # Bản nén thay tệp gốc vượt dung lượng cổng: {fid gốc: {fid, name, type}}, extension tải theo fid trong phiên.
    replace_files = conv.get("attach_plan_replace_files")
    if replace_files:
        action["replaceFiles"] = replace_files
    # Tách nhiều hồ sơ: các tab tách chạy khung hồ sơ phụ CHỈ ĐỌC — không nói chuyện với BE nên
    # không bao giờ nhận lệnh select_result_method của hồ sơ chính. Gửi sẵn lệnh gạt mặc định
    # theo đây để khung phụ tự gạt trên chính trang của nó khi tới bước nhận kết quả.
    if action["mode"] == "split" and guided.result_methods_enabled(conv, proc):
        default = guided.preferred_result_method(conv, proc) or {}
        result_action = guided.select_result_method_action(proc, str(default.get("key") or ""))
        if result_action:
            # Kèm cả danh sách để khung phụ vẽ card 3 lựa chọn như hồ sơ chính — công dân ở tab
            # tách cũng đổi được cách nhận mà khung phụ không phải hỏi BE.
            result_action["options"] = [
                {
                    "key": str(method.get("key") or ""),
                    "label": str(method.get("label") or ""),
                    "icon": str(method.get("icon") or ""),
                    "desc": str(method.get("desc") or ""),
                    "needsInput": bool(method.get("needsInput")),
                }
                for method in guided.result_methods(proc)
            ]
            action["resultMethod"] = result_action
    # Hồ sơ này đã có tệp do lượt đính kèm trước đính vào (đổi gộp/tách, điều chỉnh giấy tờ, Đính kèm lại):
    # extension gỡ tệp lượt trước rồi mới đính, không để bảng lẫn tệp cũ với kế hoạch mới.
    # Đính lại riêng tệp lỗi: KHÔNG gỡ tệp đã lên — engine tự bỏ qua tệp đã có trên trang, chỉ đính tệp còn thiếu.
    keep_existing = conv.pop("attach_keep_existing", False)
    if conv.get("attach_has_files") and not keep_existing:
        action["clearExisting"] = True
    if _bca_nth_review(conv, proc) and _bca_same_page(proc, conv.get("docs_page_context")):
        # eForm Nth Bộ Công an, form + bảng cùng trang: đính xong extension đếm lại ô của form (kèm vào attach_report) để
        # kết luận "Bổ sung…" / "Đồng ý và tiếp tục" theo số ô hiện tại.
        review = field_review.fill_action_extra(conv, proc)
        if review:
            action["fieldReview"] = review
    dispatch_id = _begin_attach_action(conv)
    if dispatch_id:
        action["dispatch_id"] = dispatch_id
    return action


def _declaration_page_reached(proc: dict, page_context: dict | None) -> bool:
    """Tin stepper, hoặc tín hiệu mạnh từ chính frame chứa mẫu điện tử tương tác."""
    current = _docs_page_context(page_context)
    return bool(
        current["wizardStep"] == _wizard_step(proc, "declarationStep", 2)
        or current["declarationTarget"]
    )


# Cổng liên thông (Angular) đã đổi tên cột header: "Tên thành phần hồ sơ"→"Tên giấy tờ",
# "Đính kèm tệp tin"→"Tệp tin" → FE bản đang phát hành trả hasAttachmentTableHeader=false. Với ĐÚNG
# các thủ tục liên thông này, bỏ điều kiện header (components có tên giấy tờ + nút "Chọn tệp tin" +
# attachmentTarget + hasFileControl đã đủ chắc). Thủ tục khác GIỮ NGUYÊN guard header.
# TODO: sau khi FE mới (nhận cả header "Tên giấy tờ/Tệp tin") đã lên chợ, có thể khôi phục điều kiện.
_ATTACH_HEADER_OPTIONAL_PROCEDURES = {"khai-sinh-dang-ky", "khai-tu-lien-thong"}


def _attachment_page_reached(conv: dict, proc: dict, page_context: dict | None) -> bool:
    """Tin stepper, hoặc fallback bằng bảng hồ sơ thật thay vì nút chọn tệp đơn lẻ."""
    if _no_attachment(proc) or attach_off(conv):
        # attach_off: tài khoản phường tắt đính kèm thủ tục này (registry.ATTACH_OFF_BY_WARD) — trang có tới bước Thành
        # phần hồ sơ cũng không tự đính.
        return False
    current = _docs_page_context(page_context)
    if _bca_nth(proc) and current["bcaKeKhaiForm"] is True:
        # Form kê khai eForm Nth Bộ Công an còn hiện: đã tới chỗ đính kèm chỉ khi bảng Thành phần hồ sơ HIỆN cùng trang
        # (thị thực 1.001194); bảng ẩn / chưa có thì chờ công dân bấm "Đồng ý và tiếp tục" sang trang đính kèm. Chỗ đính
        # kèm là ô ảnh đầu trang (bcaPagePhotos) thì form còn hiện là đã tới.
        return bool(current["attachmentTarget"] or proc.get("bcaPagePhotos"))
    if proc.get("samePageAttach"):
        # Cổng 2-tab cùng trang (Bắc Ninh): ô đính kèm nằm ngay trên trang kê khai, engine FE
        # tự bấm tab "Tải thành phần hồ sơ" — chỉ cần trang còn báo có ô đính kèm là đủ.
        remembered_same_page = _docs_page_context(conv.get("docs_page_context") or {})
        return bool(current["attachmentTarget"] or remembered_same_page["attachmentTarget"])
    if current["wizardStep"] == _wizard_step(proc, "attachmentStep", 3):
        return True

    remembered = _docs_page_context(conv.get("docs_page_context") or {})
    attachment_target = current["attachmentTarget"] or remembered["attachmentTarget"]
    component_count = max(
        current["attachmentComponentCount"],
        remembered["attachmentComponentCount"],
    )
    attachment_context = conv.get("attachment_context") or {}
    components = attachment_context.get("components") or []
    header_ok = (
        attachment_context.get("hasAttachmentTableHeader") is True
        or str(proc.get("key") or "") in _ATTACH_HEADER_OPTIONAL_PROCEDURES
    )
    return bool(
        attachment_target
        and component_count > 0
        and components
        and header_ok
        and attachment_context.get("hasFileControl") is True
    )


async def _continue_adjustment_on_attachment_page(
    conv: dict,
    proc: dict,
    page_context: dict | None,
) -> Reply | None:
    """Công dân bỏ qua nút điền lại và tự sang bước hồ sơ thì tiếp tục bằng attach.

    Lượt điều chỉnh ở Kê khai cố ý khóa target ``declaration`` để DOM SPA cũ không đổi
    nhầm pipeline. Tuy nhiên, khi stepper/bảng hồ sơ thật xác nhận đã sang bước 3 thì hành
    động chuyển trang của công dân là quyết định mới hơn: chốt chính phiên đang mở và dùng
    toàn bộ danh sách tệp hiện tại để lập lại kế hoạch đính kèm.
    """
    if conv.get("state") not in {"ask_doc_method", "qr_waiting", "collecting_docs"}:
        return None
    if _documents_adjustment_target(conv) != "declaration":
        return None
    if not conv.get("upload_session_id"):
        return None
    if _eform_pending(conv, proc):
        # Tờ khai điện tử nằm ngay trong bảng Thành phần hồ sơ: đứng ở bước 3 vẫn là điền lại tờ khai.
        return None
    if proc.get("samePageAttach"):
        # Form kê khai + bảng đính kèm cùng một trang (thường trú / tạm trú / điều chỉnh cư trú dancuquocgia, cổng 2 tab
        # Bắc Ninh): trang LUÔN báo có bảng đính kèm nên không phải dấu hiệu công dân đã sang bước sau. Ảnh chạy thật
        # 20/11 (1.010039): vừa mở "Điều chỉnh giấy tờ" thì page_status tự chốt phiên và đính lại khi công dân chưa kịp
        # thêm / xoá tệp. Chỉ nút "Hoàn tất điều chỉnh…" mới chốt.
        return None
    if _bca_nth(proc) and _docs_page_context(page_context)["bcaKeKhaiForm"] is True:
        # Form kê khai Bộ Công an còn hiện (bảng đính kèm cùng trang): công dân chưa rời bước kê khai → vẫn điền lại.
        return None
    if not _attachment_page_reached(conv, proc, page_context):
        return None

    current = dict(page_context or {})
    current["pageContextCaptured"] = True
    await upload_service.complete_session(str(conv.get("upload_session_id") or ""))

    conv["documents_adjustment_target"] = "attachment"
    conv["docs_target"] = "attachment"
    conv["docs_page_context"] = _docs_page_context(current)
    conv["docs_dispatch_key"] = ""
    conv["owner_phase"] = False
    conv["auto_attach_after_fill"] = False
    conv["attachment_plan_started"] = False
    conv["pipeline_status"] = ""
    _clear_attach_action(conv)
    return await _docs_complete(conv, current)


def first_greet(conv: dict, page_context: dict | None = None, url: str = "") -> Reply:
    """Câu chào LƯỢT ĐẦU của conversation (router gọi thay vì _handle_greet trần).

    Trước đây router gọi thẳng _handle_greet → bỏ qua bọc ngôn ngữ của handle_turn
    (_TURN_LANG không set, không tts_lang, không labelHmong) → phiên đã bật tiếng Mông
    (reload / phiên mới với preferred_lang) vẫn chào bằng tiếng Việt.

    Tab đang mở sẵn hồ sơ của một thủ tục (page_resume) → vào thẳng lượt xác nhận thủ tục đó thay cho câu chào."""
    _TURN_LANG.set(conv.get("lang") or "vi")
    _TURN_HMONG_TTS.set(False)
    conv["page_seen"] = page_resume.read(page_context, url)
    # skipResume: kiosk vừa bấm "Trò chuyện mới" — hồ sơ trên trang là hồ sơ vừa bỏ, chào thường (tải lại trang mới mời).
    hit = None if (page_context or {}).get("skipResume") else page_resume.target(conv, conv["page_seen"])
    reply = _to_confirm_procedure(conv, hit["key"]) if hit else _handle_greet(conv, Intent("unknown"))
    if _TURN_HMONG_TTS.get() and reply.tts_text:
        reply.tts_lang = "hmong"
    if (conv.get("lang") or "vi") == "hmong":
        _localize_reply_labels(reply)
    return reply


def _with_turn_lang(conv: dict, reply: Reply) -> Reply:
    """Lượt trả về sớm (câu hỏi xác nhận bằng lời) vẫn phải gắn giọng đọc + nhãn Mông như cuối handle_turn: thiếu thì
    lời Mông bị đọc bằng giọng Việt."""
    if _TURN_HMONG_TTS.get() and reply.tts_text:
        reply.tts_lang = "hmong"
    if (conv.get("lang") or "vi") == "hmong":
        _localize_reply_labels(reply)
    return reply


async def handle_turn(
    conv: dict,
    intent: Intent,
    client_page_context: dict | None = None,
    free_text: bool = False,
    client_url: str = "",
) -> Reply:
    # Ngôn ngữ của lượt: _fmt đọc qua ContextVar nên mọi handler tự song ngữ hoá,
    # không phải truyền conv xuống từng chỗ dựng câu.
    _TURN_LANG.set(conv.get("lang") or "vi")
    _TURN_HMONG_TTS.set(False)
    resume_reply = await resume.before_turn(conv, intent)
    if resume_reply is not None:
        return resume_reply
    voice_send = ""
    if isinstance(intent.payload, dict) and "_voice_button" in intent.payload:
        voice_send = str(intent.payload.pop("_voice_button") or "")
    pending_submit = conv.get("voice_submit_confirm")
    if intent.kind != "event":
        conv.pop("voice_submit_confirm", None)  # lượt nói/bấm khác = bỏ câu hỏi xác nhận (sự kiện nền thì giữ)
    if voice_send.endswith(_VOICE_CONFIRMED):
        # Nút nộp ĐÃ xác nhận chỉ chạy bằng cú bấm thật hoặc lượt "có" (nhánh confirm dưới). Lời nói mà bộ phân loại
        # gán vào nút này (từng gặp: "không" → chọn nút nộp duy nhất trên màn hình → nộp luôn) → hỏi xác nhận lại.
        voice_send = voice_send.removesuffix(_VOICE_CONFIRMED)
    if voice_send in _VOICE_CONFIRM_SENDS:
        return _with_turn_lang(conv, _voice_submit_confirm(conv, voice_send))
    # Nút làm lại / xoá việc đã làm chọn bằng lời (bảng chính sách): hỏi xác nhận như nút nộp.
    if voice_send and cn_policy.confirm_needed(conv, voice_send):
        return _with_turn_lang(conv, cn_policy.voice_confirm(conv, voice_send))
    if isinstance(pending_submit, dict) and intent.kind in {"confirm", "deny"}:
        chip = dict(pending_submit.get("chip") or {})
        if intent.kind == "deny":
            if pending_submit.get("kind") == "lam_lai":
                return _with_turn_lang(conv, cn_policy.keep_reply(conv, pending_submit))
            r = Reply(*_fmt(vi.VOICE_SUBMIT_CANCELLED, label=_chip_name(chip)))
            r.chips = [chip]
            return _with_turn_lang(conv, r)
        send = str(pending_submit.get("send") or "")
        voice_send = send + _VOICE_CONFIRMED
        intent = Intent("action", send.removeprefix("__action:"), {"voiceConfirmed": True})
    elif (intent.kind == "action" and (intent.payload or {}).get("_voice") and not intent.payload.get("voiceConfirmed")
            and cn_policy.confirm_needed(conv, f"__action:{intent.value}")):
        # Lệnh của bước (không qua nút) ra từ lời nói, vd "điền lại đi" → refill.
        return _with_turn_lang(conv, cn_policy.voice_confirm(conv, f"__action:{intent.value}"))
    if intent.kind == "action" and intent.value == "cn_giu_nguyen":
        return cn_policy.keep_reply(conv, pending_submit if isinstance(pending_submit, dict) else None)
    if intent.kind == "event" and intent.value == "pipeline_resync":
        resync = await _resync_intent(conv)
        if resync is None:
            return Reply()
        intent = resync
    if voice_send and voice_send in _VOICE_PRESS_SENDS and _supports_voice_chips(conv):
        # Lời nói chọn nút cần extension gom dữ liệu trên trang → nhờ extension bấm đúng nút đó;
        # cú bấm đó quay lại đây như một lượt bấm tay bình thường.
        r = Reply()
        r.actions = [{"type": "press_chip", "send": voice_send}]
        return r
    # Bảng chính sách theo (bước × cách nói): câu không hiểu / ngoài luồng / đi tiếp / quay lại / làm lại / xác nhận trống.
    # Riêng lúc trợ lý đang hỏi ô VNPost của cổng Bộ VHTTDL: "có" / "không đồng ý" là câu trả lời, để chặng đó xử lý.
    # Đánh giá hồ sơ trên Cổng DVC quốc gia (tài khoản Bắc Ninh): lượt của luồng này xử lý trước bảng chính sách — trang
    # "Dịch vụ công của tôi" do trợ lý mở không được coi là đổi bước / nộp xong của thủ tục.
    reply = await dvc_rating.handle(conv, intent)
    if reply is None and not (intent.kind in {"confirm", "deny", "unknown"}
            and tpm.liz_postal_waiting(conv, get_procedure(conv.get("procedure_key") or ""))):
        reply = await cn_policy.intercept(conv, intent, client_page_context)
    if reply is None:
        reply = await _handle_turn_inner(conv, intent, client_page_context, client_url)
    reply = await resume.after_turn(conv, intent, reply, client_page_context)
    field_review.finalize(conv, intent, reply)
    owner_review.finalize(conv, intent)
    _lock_docs_chips(conv, intent, reply)
    cn_policy.finalize(conv, intent, reply)
    if free_text and not (reply.display_md or reply.chips or reply.cards or reply.actions):
        # Công dân đã gõ/nói mà bước hiện tại không có phản hồi → nói rõ là chưa hiểu.
        reply = not_understood_reply(conv)
    if voice_send and _supports_voice_chips(conv):
        # Nhóm nút vừa được chọn bằng lời: extension khoá lại như khi bấm.
        reply.actions = [*reply.actions, {"type": "chip_used", "send": voice_send}]
    if _TURN_HMONG_TTS.get() and reply.tts_text:
        reply.tts_lang = "hmong"
    if (conv.get("lang") or "vi") == "hmong":
        _localize_reply_labels(reply)
    return reply


# ── Giọng nói: nút nào đang hiện thì nói được nút đó ─────────────────────────────────────────
# Lệnh KHÔNG được chạy bằng lời: xoá dữ liệu (chỉ bấm tay); mở hộp chọn tệp (trình duyệt chỉ cho mở
# trong cú bấm thật); nút FE đã ẩn.
_VOICE_BLOCKED_SENDS = {
    "__action:delete_data", "__action:pick_files_again", "__event:sso_success", "__action:finish_procedure",
}
# Nộp hồ sơ không rút lại được: chọn bằng lời thì hỏi xác nhận một lần (tạp âm / nói nhầm không nộp luôn). Nút xác
# nhận mang payload riêng nên lượt xác nhận (nói "có" hoặc bấm) chạy thẳng. Chế độ Mông cũng vậy (câu xác nhận có bản
# Mông — VOICE_SUBMIT_CONFIRM / VOICE_SUBMIT_CANCELLED).
_VOICE_CONFIRM_SENDS = {"__action:guided_submit", "__action:tpm_submit", lien_thong.SUBMIT_SEND, bxd.SUBMIT_SEND,
                        bac_ninh.SUBMIT_SEND, hkd_tro_ly.SUBMIT_SEND, "__action:bca_submit"}
_VOICE_CONFIRMED = ':{"voiceConfirmed":true}'
# Nút mà extension phải gom dữ liệu trên trang rồi mới gửi (giá trị ô chủ hồ sơ, ngữ cảnh trang):
# extension mới bấm hộ đúng nút đó; extension cũ thì chạy thẳng lệnh như trước.
def _lock_docs_chips(conv: dict, intent: Intent, reply) -> None:
    """Chốt giấy tờ xong và pipeline đã chạy → khoá nút "Đã đưa đủ" + nhóm nút chọn tệp/đổi cách gửi như khi
    bấm tay. Lượt chốt TỰ ĐỘNG (chọn tệp từ máy với auto_run, điện thoại báo xong qua WS) không đi qua cú bấm
    nên extension không tự khoá → nút còn sống, bấm lại là chạy trùng."""
    if (intent.kind, intent.value) not in {("action", "docs_done"), ("event", "docs_complete")}:
        return
    if conv.get("pipeline_status") != "running":
        return
    if any(c.get("send") == "__action:docs_done" for c in reply.chips or []):
        return  # chưa chốt được (sai trang…) → nút chốt mới trong chính lượt này phải bấm được
    reply.actions = [*reply.actions, *({"type": "chip_used", "send": send} for send in (
        "__action:docs_done", "__action:pick_files_again", "__action:reshow_qr"))]


_VOICE_PRESS_SENDS = {"__action:guided_next", "__action:docs_done", "__event:docs_complete"}


def _supports_voice_chips(conv: dict) -> bool:
    return (conv.get("client_capabilities") or {}).get("supportsVoiceChips") is True


def _card_voice_items(card: dict) -> list[dict]:
    """Nút trên card cũng nói được — map về lệnh đã có cho đường nói."""
    kind = card.get("kind")
    # Thẻ xin phép thật có kind "consent_form" (_consent_card); thiếu nó thì sau khi từ chối, nút cũ
    # "Xem lại và đồng ý" còn nằm trong danh sách và lời "đồng ý" bị gán vào nút đó → hiện lại thẻ mãi.
    if kind in ("consent", "consent_form"):
        return [
            {"label": vi.VOICE_CONSENT_AGREE, "send": "__action:consent_agree"},
            {"label": vi.VOICE_CONSENT_DECLINE, "send": "__action:consent_decline"},
        ]
    if kind == "doc_options":
        hmong_titles = card.get("hmong") or {}
        return [{"label": vi.VOICE_DOC_OPTION[o], "send": f'__action:doc_method:{{"value":"{o}"}}',
                 **({"labelHmong": hmong_titles[o]["title"]} if (hmong_titles.get(o) or {}).get("title") else {})}
                for o in card.get("options") or [] if o in vi.VOICE_DOC_OPTION]
    if kind == "result_methods":
        return [{"label": str(o.get("label") or ""), "desc": str(o.get("desc") or ""),
                 "send": str(o.get("send") or "")}
                for o in card.get("options") or [] if isinstance(o, dict) and o.get("send")]
    if kind == "mae_dialog_choice":
        # Hộp thoại "Chọn trường hợp giải quyết": đang hỏi đúng MỘT ô thì nói TÊN lựa chọn ("nhà ở riêng lẻ") là chọn
        # luôn như bấm thẻ + Xác nhận. Hỏi hai ô cùng lúc thì vẫn chọn trên thẻ.
        groups = [g for g in card.get("groups") or [] if isinstance(g, dict) and g.get("options")]
        if len(groups) != 1:
            return []
        labels = [str(o.get("label") or "") for o in groups[0]["options"] if isinstance(o, dict)]
        return [{"label": short, "desc": full,
                 "send": "__action:set_mae_dialog:" + json.dumps({groups[0]["key"]: index})}
                for index, (short, full) in enumerate(zip(_mae_dialog_short_labels(labels), labels))]
    if kind == "lt_result_groups":
        # Thẻ cách nhận kết quả liên thông: mỗi lựa chọn nói được kèm tên giấy ("thẻ BHYT qua bưu điện").
        return [{"label": f"{row.get('label') or ''}: {o.get('label') or ''}", "send": str(o.get("send") or "")}
                for row in card.get("rows") or [] if isinstance(row, dict)
                for o in row.get("options") or [] if isinstance(o, dict) and o.get("send")]
    if kind == "dvc_rating":
        return dvc_rating.voice_items(card)
    if kind == "rating":
        return [{"label": str(item.get("label") or ""),
                 "send": "__action:rate:" + json.dumps({"level": item.get("value")})}
                for item in card.get("scale") or [] if isinstance(item, dict)]
    return []


def update_voice_options(conv: dict, reply: Reply) -> None:
    """Ghi các nút của lượt này để câu nói sau chọn được (bộ phân loại nhận đúng danh sách này).

    Lượt có nút/card → thay danh sách. Lượt chỉ có chữ hoặc im lặng mà vẫn ở bước cũ → giữ (nút cũ
    còn trên màn hình); sang bước khác → bỏ, nút cũ không còn đúng bước nữa.
    """
    items = []
    asking_confirm = False
    for chip in reply.chips:
        send = str((chip or {}).get("send") or "")
        if not send or send in _VOICE_BLOCKED_SENDS:
            continue
        # Nút nộp của câu hỏi xác nhận: trả lời bằng lời là "có" / "không" (confirm / deny ở handle_turn), không phải
        # chọn nút — để nó trong danh sách thì "không" bị gán thành chọn nút nộp duy nhất trên màn hình.
        if send.endswith(_VOICE_CONFIRMED):
            asking_confirm = True
            continue
        item = {"label": str(chip.get("label") or ""), "send": send, "chip": dict(chip)}
        if chip.get("labelHmong"):
            # Chế độ Mông: công dân đọc nhãn Mông in trên nút — lớp dịch (hmong_translate) cần cặp nhãn Việt – Mông.
            item["labelHmong"] = str(chip["labelHmong"])
        if chip.get("desc"):
            item["desc"] = str(chip["desc"])  # mô tả cho bộ phân loại câu nói, không hiện trên nút
        if chip.get("phase"):
            item["phase"] = chip["phase"]
        items.append(item)
    for card in reply.cards:
        if isinstance(card, dict):
            items += [i for i in _card_voice_items(card) if i["send"] not in _VOICE_BLOCKED_SENDS]
    state = conv.get("state", "greet")
    if items or asking_confirm:
        # Câu hỏi xác nhận: xoá cả nút cũ của bước (nút nộp chưa xác nhận) — lời đáp chỉ còn có / không.
        conv["voice_options"] = {"state": state, "items": items}
    elif (conv.get("voice_options") or {}).get("state") != state:
        conv["voice_options"] = None


async def _resync_intent(conv: dict) -> Intent | None:
    """Sidebar vừa nối lại kênh tiến trình (thường do BE khởi động lại): bù sự kiện đã lỡ.

    - Kết quả đã xong mà chưa giao (sự kiện WS phát đúng lúc mất kết nối) → chạy lại đúng sự kiện đó.
    - Hồ sơ ghi "đang chạy" mà tác vụ nền không còn nhịp tim (chết theo lần khởi động lại) → chạy lại tác vụ đó;
      OCR đã vào cache nên lượt chạy lại nhanh. Còn lại → None (im lặng)."""
    from app.channels.handfree.chat import pipeline_runner

    status, state = conv.get("pipeline_status"), conv.get("state")
    if status == "fields_ready" and state == "filling" and not conv.get("fields_dispatched"):
        return Intent("event", "fields_ready")
    if status == "owner_fields_ready" and state == "owner_filling" and not conv.get("owner_fields_dispatched"):
        return Intent("event", "owner_fields_ready")
    if status == "attach_ready" and state == "attaching" and not conv.get("attach_action_in_progress"):
        return Intent("event", "attach_ready")
    if status != "running":
        return None
    kind, alive = await pipeline_runner.last_heartbeat(conv["_id"])
    if alive:
        return None
    sid, key = str(conv.get("upload_session_id") or ""), str(conv.get("procedure_key") or "")
    if not sid or not key:
        return None
    if not kind:
        kind = ("owner" if state == "owner_filling" else "attach" if conv.get("attachment_plan_started")
                else "process" if state == "filling" else "")
    logger.warning("[resync] tác vụ %s của %s không còn chạy → chạy lại", kind or "?", conv["_id"])
    if kind == "process":
        pipeline_runner.spawn(pipeline_runner.run_process(conv["_id"], sid, key))
    elif kind == "owner":
        pipeline_runner.spawn(pipeline_runner.run_owner_info(conv["_id"], sid, key))
    elif kind == "attach":
        pipeline_runner.spawn(pipeline_runner.run_attach(
            conv["_id"], sid, key, _attachment_options(conv, _attach_mode_options(conv))))
    elif kind == "business":
        pipeline_runner.spawn(pipeline_runner.run_business_registration(
            conv["_id"], sid, key, _attachment_options(conv)))
    return None


def _chip_name(chip: dict) -> str:
    return re.sub(r"^\W+", "", str(chip.get("label") or "")).strip()


def _voice_submit_confirm(conv: dict, send: str) -> Reply:
    """Lời nói chọn nút nộp hồ sơ → hỏi xác nhận; nút xác nhận chạy đúng lệnh nộp như bấm tay."""
    item = next((i for i in (conv.get("voice_options") or {}).get("items") or [] if i.get("send") == send), {})
    chip = dict(item.get("chip") or {"label": vi.TPM_SUBMIT_CTA, "send": send, "solid": True, "cta": True})
    conv["voice_submit_confirm"] = {"send": send, "chip": chip}
    r = Reply(*_fmt(vi.VOICE_SUBMIT_CONFIRM, label=_chip_name(chip)))
    r.chips = [{**chip, "send": send + _VOICE_CONFIRMED}]
    return r


def clear_voice_options_if_pressed(conv: dict, message: str) -> None:
    """Công dân vừa BẤM một nút trong danh sách → nhóm nút đó đã dùng (FE khoá cả nhóm)."""
    items = (conv.get("voice_options") or {}).get("items") or []
    if any(message == i.get("send") or message.startswith(f"{i.get('send')}:") for i in items):
        conv["voice_options"] = None


def not_understood_reply(conv: dict) -> Reply:
    """Câu gõ/nói không ra việc gì ở bước này → nói rõ là chưa hiểu + những gì nói được, kèm lại
    các nút. Không bao giờ im lặng, không đọc lại nguyên câu hỏi cũ."""
    from app.channels.handfree.chat.intents import voice_buttons

    items = voice_buttons(conv, conv.get("state", "greet"))
    if not items:
        return Reply(*_fmt(vi.VOICE_NOT_UNDERSTOOD))
    labels = [i["label"] for i in items if i.get("label")]
    r = Reply(*_fmt(vi.VOICE_NOT_UNDERSTOOD_OPTIONS,
                    options_md=" · ".join(f"**{x}**" for x in labels),
                    options_tts=", ".join(labels)))
    # Chỉ dựng lại nút gốc (chip); nút trên card thì card vẫn còn trên màn hình.
    r.chips = [dict(i["chip"]) for i in items if isinstance(i.get("chip"), dict)]
    return r


def _localize_reply_labels(reply: Reply) -> None:
    """Gắn labelHmong cho chips + action đổi nhãn nút — tra theo nhãn Việt NGUYÊN VĂN.

    Một điểm chặn cho mọi handler (nhãn build rải rác 30+ chỗ); nhãn không có trong
    CHIP_HMONG thì giữ nguyên tiếng Việt. FE bản cũ không đọc labelHmong → không vỡ."""
    for chip in reply.chips:
        if isinstance(chip, dict):
            hmong = mong.CHIP_HMONG.get(str(chip.get("label") or ""))
            if hmong:
                chip["labelHmong"] = hmong
    for action in reply.actions:
        if isinstance(action, dict) and action.get("type") == "update_docs_done_chip":
            hmong = mong.CHIP_HMONG.get(str(action.get("label") or ""))
            if hmong:
                action["labelHmong"] = hmong


async def _handle_turn_inner(
    conv: dict,
    intent: Intent,
    client_page_context: dict | None = None,
    client_url: str = "",
) -> Reply:
    state = conv.get("state", "greet")
    current_proc = get_procedure(conv.get("procedure_key") or "") or {}
    if intent.kind == cn_policy.KIND:
        # Bảng chính sách không nhận (chế độ Mông, bước có thẻ hỏi) → xử lý như câu gõ/nói không hiểu.
        intent = Intent("unknown", payload={"free_text": True, **(intent.payload or {})})

    # (A) Ý định TOÀN CỤC — xử trước mọi state (docs/03a: nói tên thủ tục là nhảy, không bắt tuần tự).
    # Chủ thể dữ liệu VNeID (CCCD/tên content đọc từ cổng) đến theo page_status BẤT KỂ state →
    # lưu ngay để consent ghi biên bản (ưu tiên định danh VNeID, không có mới rơi về mã phiên).
    docs_target_changed = False
    # Bước đang nhận giấy tờ TRƯỚC khi trang báo đổi bước — cần để biết công dân vừa rời khỏi
    # bước chủ hồ sơ, chứ không phải vừa mở thẳng vào bước đính kèm.
    docs_target_before = str(conv.get("docs_target") or "")
    if client_page_context:
        # Mọi câu gõ/bấm mang snapshot trang hiện tại. Cập nhật trước khi xử lý request_attach
        # để không trả lời theo docs_target cũ khi công dân vừa chuyển từ Kê khai sang Đính kèm.
        _, docs_target_changed = _remember_docs_target(
            conv, current_proc, client_page_context,
        )
        # Lượt chọn / xác nhận thủ tục đọc trang của CHÍNH lượt đó để biết hồ sơ có đang mở sẵn không.
        conv["page_seen"] = page_resume.read(client_page_context, client_url)
    if intent.kind == "event" and intent.value == page_resume.PROBE_EVENT:
        return _page_resume_probe(conv, state)
    if state == "attaching":
        # Mọi request mới là một cơ hội thu hồi action mà sidebar đã làm mất. Action đang chạy
        # thật được extension gia hạn mỗi 10 giây nên không bị phát trùng dù xử lý lâu.
        _expire_attach_action(conv)
    if intent.kind == "event" and intent.value == "page_status":
        # Thủ tục đi vòng đang đứng ở eform của thủ tục CẦU: đổi mã TRƯỚC mọi nhánh khác, không thì
        # trợ lý điền/đính kèm lên form của thủ tục khác.
        doi_ma = _doi_ma_thu_tuc_reply(conv, current_proc, client_url)
        if doi_ma is not None:
            return doi_ma
        bn_left = bac_ninh.account_left_reply(conv, current_proc, intent.payload, client_url)
        if bn_left is not None:
            return bn_left
        bn_home = bac_ninh.account_home_reply(conv, current_proc, client_url)
        if bn_home is not None:
            return bn_home
    kiosk_switch = _kiosk_page_switch(conv, current_proc, state)
    if kiosk_switch is not None:
        return kiosk_switch
    # Lời cổng nháy ở toast khi công dân tự bấm trên cổng: nói lại, không đổi bước.
    alert_reply = portal_alert.handle(conv, intent)
    if alert_reply is not None:
        return alert_reply
    if (intent.kind == "action" and intent.value == "wallet_only"
            and conv.get("state") in ("ask_doc_method", "collecting_docs", "qr_waiting")
            and wallet_reuse.only_offer(conv, current_proc)):
        return await _wallet_only_start(conv)
    # Quay lại bước trước của wizard tư pháp: lệnh bấm Quay lại + kết quả kiểm tờ khai sau khi lùi về Kê khai.
    back_reply = step_back.handle(conv, current_proc, intent)
    if back_reply is not None:
        return back_reply
    # Vòng bổ sung ô còn trống trên tờ khai: lệnh/sự kiện riêng, không phụ thuộc state.
    review_reply = await field_review.handle(conv, current_proc, intent)
    if review_reply is not None:
        rerouted = field_review.take_reroute()
        if rerouted is None:
            return review_reply
        # Đang hỏi ô mà công dân ra lệnh khác của bước ("điều chỉnh giấy tờ"…): vòng hỏi đã dừng → chạy lệnh đó
        # luôn trong lượt này, kèm lệnh tắt tô ô của vòng hỏi.
        # Lệnh chuyển từ vòng hỏi luôn ra từ câu nói, không phải cú bấm → nộp hồ sơ phải qua câu hỏi xác nhận như nút
        # nộp chọn bằng lời ở đầu handle_turn (nhánh này đi thẳng _handle_turn_inner, không qua chỗ kiểm đó).
        reroute_send = str((rerouted.payload or {}).get("_voice_button") or f"__action:{rerouted.value}")
        reroute_send = reroute_send.removesuffix(_VOICE_CONFIRMED)
        if rerouted.kind == "action" and reroute_send in _VOICE_CONFIRM_SENDS:
            r = _voice_submit_confirm(conv, reroute_send)
        elif rerouted.kind == "action" and cn_policy.confirm_needed(conv, f"__action:{rerouted.value}"):
            r = cn_policy.voice_confirm(conv, f"__action:{rerouted.value}")
        else:
            r = await cn_policy.intercept(conv, rerouted, client_page_context)
            if r is None:
                r = await _handle_turn_inner(conv, rerouted, client_page_context)
        r.actions = [*review_reply.actions, *r.actions]
        return r
    # Thành lập hộ kinh doanh bằng hỏi đáp (không tờ khai / bổ sung mục thiếu): lệnh + câu trả lời của vòng hỏi.
    hkd_reply = await hkd_tro_ly.handle(conv, current_proc, intent)
    if hkd_reply is not None:
        rerouted = field_review.take_reroute()
        if rerouted is None:
            return hkd_reply
        # Đang hỏi một mục mà công dân ra lệnh khác của bước (điều chỉnh giấy tờ, điền lại…) → chạy lệnh đó luôn.
        return await _handle_turn_inner(conv, rerouted, client_page_context)
    hkd_nop_reply = hkd_tro_ly.handle_nop(conv, current_proc, intent)
    if hkd_nop_reply is not None:
        return hkd_nop_reply
    lien_thong_reply = lien_thong.handle(conv, current_proc, intent)
    if lien_thong_reply is not None:
        return lien_thong_reply
    bxd_reply = bxd.handle(conv, current_proc, intent)
    if bxd_reply is not None:
        return bxd_reply
    bca_reply = _bca_flow_handle(conv, current_proc, intent)
    if bca_reply is not None:
        return bca_reply
    # eForm Nth Bộ Công an: trang xác nhận (Mã xác nhận + ô chịu trách nhiệm) + nút Nộp hồ sơ của trợ lý — mọi bước.
    bca_nth_reply = _bca_nth_confirm_handle(conv, current_proc, intent)
    if bca_nth_reply is not None:
        return bca_nth_reply
    bac_ninh_reply = bac_ninh.handle(conv, current_proc, intent)
    if bac_ninh_reply is not None:
        return bac_ninh_reply
    lai_chau_reply = lai_chau.handle(conv, current_proc, intent)
    if lai_chau_reply is not None:
        return lai_chau_reply
    # Vòng hỏi bổ sung ô còn trống ở bước Thông tin chủ hồ sơ (quét sớm).
    owner_review_reply = await owner_review.handle(conv, current_proc, intent)
    if owner_review_reply is not None:
        rerouted = field_review.take_reroute()
        if rerouted is None:
            return owner_review_reply
        # Đang hỏi ô chủ hồ sơ mà công dân ra lệnh khác của bước ("điều chỉnh giấy tờ"…) → chạy lệnh đó luôn.
        return await _handle_turn_inner(conv, rerouted, client_page_context)
    if intent.kind == "event" and intent.value == "page_status":
        principal = intent.payload.get("principal") or {}
        if principal:
            conv["portal_principal"] = principal
        # Nhánh ủy quyền do CHÍNH TRANG quyết (trang mọc khối "Thông tin ủy quyền cá nhân"),
        # không tin lựa chọn "Đối tượng thực hiện" của cán bộ: chọn thiếu là bốn ô ủy quyền
        # không bao giờ được điền dù trang đang hiện rành rành.
        if intent.payload.get("authorizationBlock"):
            conv["authorization_page"] = True
        if intent.payload.get("ownerContext"):
            conv["owner_context"] = dict(intent.payload["ownerContext"])
        elif (
            intent.payload.get("wizardStep") == _wizard_step(current_proc, "ownerStep", 1)
            and (principal.get("name") or principal.get("cccd"))
        ):
            # Cổng ngành tư pháp có lúc render khối định danh theo cách content script không
            # đọc được, nhưng principal VNeID vẫn có đúng tên/CCCD. Chỉ fallback ở CHÍNH bước
            # Thông tin chủ hồ sơ; pipeline vẫn hậu kiểm người trong tài liệu theo 1 trong 2 neo.
            conv["owner_context"] = {
                "fullName": principal.get("name") or "",
                "identityNumber": principal.get("cccd") or "",
                "source": "portal_principal",
            }
        # page_status nằm trong message, còn bằng chứng số dòng hồ sơ đi cùng client_context
        # của chính request. Ghép lại trước khi lưu để tín hiệu mạnh không bị payload cũ
        # (chỉ có attachmentTarget) ghi đè thành 0.
        event_page_context = dict(intent.payload)
        if client_page_context and "attachmentComponentCount" not in event_page_context:
            event_page_context["attachmentComponentCount"] = client_page_context.get(
                "attachmentComponentCount", 0,
            )
        if client_page_context and "declarationTarget" not in event_page_context:
            event_page_context["declarationTarget"] = client_page_context.get(
                "declarationTarget", False,
            )
        intent.payload = event_page_context
        # Hộp thoại "Chọn trường hợp giải quyết" mở lại sau khi đã qua — xét TRƯỚC nhánh đổi bước
        # giấy tờ bên dưới (nhánh đó trả lời sớm và nuốt mất page_status này).
        if (current_proc or {}).get("maePortal"):
            dialog_reply = _mae_dialog_reappeared(conv, _agency_level_proc(conv, current_proc),
                                                  event_page_context)
            if dialog_reply is not None:
                return dialog_reply
        continued = await _continue_adjustment_on_attachment_page(
            conv, current_proc, event_page_context,
        )
        if continued is not None:
            return continued
        _, event_target_changed = _remember_docs_target(
            conv, current_proc, event_page_context,
        )
        docs_target_changed = docs_target_changed or event_target_changed
        # Trang lùi bước wizard sau khi đã điền (công dân bấm Quay lại trên web / trợ lý bấm hộ) → state lùi theo.
        back_reply = step_back.on_page(conv, current_proc, event_page_context)
        if back_reply is not None:
            return back_reply
        # Trong lúc nhận giấy tờ, SPA có thể đổi bước mà không reload. Chỉ cập nhật nhãn nút,
        # không chạy pipeline và không sinh thêm bubble; lúc chốt FE vẫn gửi context mới nhất.
        if docs_target_changed and state in ("ask_doc_method", "qr_waiting", "collecting_docs"):
            switched = await _guided_docs_target_switch(
                conv, current_proc, docs_target_before,
            )
            if switched is not None:
                return switched
            r = Reply()
            r.actions = [{"type": "update_docs_done_chip", "label": _docs_done_label_for_conv(conv)}]
            return r
    # page_status chỉ có nghĩa ở chặng guide_login (dẫn đường) và attaching (chờ sang bước
    # Thành phần hồ sơ); đến muộn ở chỗ khác → im lặng, không đẻ bubble.
    business_page_status = (
        state == "filling" and _is_business_flow(current_proc)
    )
    guided_on = guided.result_flow_enabled(conv, current_proc)
    # Luồng dẫn từng bước cần nghe page_status CẢ Ở state "done": đính kèm xong là state đã về
    # done, nhưng công dân còn hai bước nữa trên cổng (nhận kết quả → gửi hồ sơ). Không mở thì
    # công dân tự bấm sang bước 4 sẽ không được hướng dẫn gì.
    guided_page_status = guided_on and state == "done"
    if intent.kind == "event" and intent.value == "page_status" and state not in (
        "guide_login", "choose_mae_dialog", "owner_waiting_next", "attaching"
    ) and not business_page_status and not guided_page_status:
        return Reply()
    voice_step = _voice_step_reply(conv, current_proc, intent)
    if voice_step is not None:
        return voice_step
    if guided_on:
        # Đổi bước mà KHÔNG bấm nút của trợ lý (công dân tự bấm nút cuối trang cổng) vẫn phải
        # được hướng dẫn tiếp. Watcher trang gửi page_status khi chữ ký trang đổi.
        if (
            intent.kind == "event" and intent.value == "page_status"
            and guided.is_result_step(current_proc, intent.payload)
            and conv.get("attach_done") and _say_once(conv, "guided_result")
        ):
            return _guided_result_step_reply(conv, current_proc)
        guided_reply = await _handle_guided_action(conv, current_proc, intent)
        if guided_reply is not None:
            return guided_reply
        # Sidebar báo page_status ở state done mỗi lần công dân tự đổi bước trên cổng; chỉ bước nhận kết quả
        # (ở trên) mới có lời, bước khác im — không để rơi xuống state machine của done.
        if guided_page_status and intent.kind == "event" and intent.value == "page_status":
            return Reply()
    if intent.kind == "action" and intent.value == "set_lang":
        return _apply_lang(conv, intent.payload)
    if intent.kind == "action" and intent.value == "set_location":
        return _apply_location(conv, intent.payload)
    if intent.kind == "action" and intent.value == "set_execution_subject":
        return _apply_execution_subject(conv, intent.payload)
    if intent.kind == "action" and intent.value == "set_agency_level":
        return _apply_agency_level(conv, intent.payload)
    if _kiosk(conv) and (intent.kind in ("pick_procedure", "procedure_unclear")
                         or (intent.kind == "action" and intent.value == "pick_procedure")):
        return _kiosk_choose_on_app(conv)
    if intent.kind == "action" and intent.value == "pick_procedure":
        # Bấm thẻ trong card service_list — key tường minh, không qua khớp text.
        return _to_confirm_procedure(conv, str(intent.payload.get("key") or intent.payload.get("value", "")))
    if intent.kind == "pick_procedure":
        # Nhắc lại ĐÚNG thủ tục đang làm dở giữa chừng → không reset, chỉ trấn an.
        mid_flow = state not in ("greet", "confirm_procedure")
        if mid_flow and intent.value == conv.get("procedure_key"):
            return Reply(*_fmt(vi.PROCEDURE_IN_PROGRESS,
                               procedure=_proc_label(conv),
                               step=vi.STEP_LABELS.get(state, state)))
        if mid_flow:
            return _switch_procedure_mid_flow(conv, intent.value)
        return _to_confirm_procedure(conv, intent.value)
    if intent.kind == "procedure_unclear":
        return _procedure_unclear(conv, intent.payload.get("candidates") or [])
    if intent.kind == "event" and intent.value == "submit_clicked":
        if submit_click_before_dossier(conv, intent.payload.get("clicked_at"), intent.payload.get("sent_at")) \
                or await dossiers_repo.click_recorded_elsewhere(intent.payload.get("click_id"), str(conv.get("_id") or "")):
            return Reply()  # cú bấm của hồ sơ trước tới trễ: không chấm mốc, không đổi bước
        r = _record_submit_click(conv, intent.payload)
        if tpm.is_active(current_proc, conv) and tpm.auto_flow(conv):
            conv["state"] = "done"  # bấm nộp = đã nộp, ở bước nào cũng vậy
        if split_submit.note_click(conv, intent.payload):
            return await _split_submit_released(conv, current_proc)
        return r
    if intent.kind == "event" and intent.value == "split_tab_closed":
        if split_submit.note_closed(conv, intent.payload):
            return await _split_submit_released(conv, current_proc)
        return Reply()
    if intent.kind == "action" and intent.value == split_submit.DONE_ACTION:
        if split_submit.release(conv):
            return await _split_submit_released(conv, current_proc)
        return Reply()
    if tpm.is_active(current_proc, conv) and tpm.auto_flow(conv):
        if intent.kind == "event" and intent.value == "submitted" and not dossier_has_real_work(conv):
            # Toast "Gửi hồ sơ thành công" khi hồ sơ này chưa điền/đính gì = dấu còn sót của hồ sơ TRƯỚC trên cùng
            # trang (cổng hộ tịch mới nộp xong không chuyển trang; content script giữ dấu toast tới khi sidebar báo
            # nhận, extension cũ không xoá dấu khi "Làm hồ sơ khác"). Bỏ qua, giữ bước hiện tại — trả state để
            # sidebar chạy lại watcher trang.
            return Reply()
        if intent.kind == "event" and intent.value == "submitted" \
                and not tpm.submitted_signal_trusted(conv, current_proc):
            return Reply()
        if intent.kind == "event" and intent.value == "submitted":
            held = split_submit.hold(conv, intent.payload)
            if held:
                return _split_submit_wait_reply(conv) if held == "new" else Reply()
            return tpm.on_submitted(conv)
        if intent.kind == "action" and intent.value == "tpm_adjust_done":
            return await tpm.adjust_done(conv, intent.payload or {})
    # ── Đánh giá trải nghiệm ─────────────────────────────────────────────────────────────
    # Ở TẦNG TOÀN CỤC chứ không nằm trong _handle_done: card đánh giá giờ dựng được ngay từ cú
    # BẤM nút nộp, lúc đó state có thể vẫn là "attaching". Để trong _handle_done thì cú chạm mặt
    # cười rơi vào handler của state hiện tại và phiếu bay mất.
    # LOG mức hài lòng NGAY khi công dân chọn (bước 1) — ẩn danh, chạy nền. Nhờ vậy dù công dân
    # bỏ dở bước 2 (không tích lý do / bỏ đi) thì mức vẫn được ghi. Giữ awaiting_rating (chưa chốt),
    # KHÔNG hiện 2 nút đăng xuất — card vẫn ở bước 2 trên FE.
    if intent.kind == "action" and intent.value == "rate_level":
        now = datetime.now(timezone.utc)
        try:
            level = max(1, min(5, int((intent.payload or {}).get("level"))))
        except (TypeError, ValueError):
            level = None
        if level is None:
            return Reply()
        conv["rating"] = {
            "level": level, "level_label": _rating_level_label(level),
            "reasons": [], "note": "", "skipped": False, "at": now,
        }
        await dossiers_repo.save_rating(
            dossier_id=str(conv["_id"]), level=level, level_label=_rating_level_label(level),
            reasons=[], note="", skipped=False, at=now,
        )
        r = Reply()  # im lặng, không đổi khối
        # CHỈ gia hạn hẹn tự đăng xuất khi cổng đã xác nhận nộp xong. Card có thể đang dựng từ
        # cú BẤM nút — lúc đó cổng còn có thể báo thiếu giấy tờ và công dân phải sửa tiếp; khởi
        # động đồng hồ ở đây là đăng xuất họ giữa chừng.
        if conv.get("submitted_completed"):
            r.actions = [_logout_wait_action(120_000)]
        return r

    # Gửi/bỏ qua đánh giá → lưu (bền, ẩn danh) rồi mới hiện 2 nút đăng xuất.
    # survey_mau01: phiếu Mẫu 01 của tài khoản Ninh Bình (app/citizen_survey) — lưu phiếu đầy đủ vào
    # citizen_surveys, chép mức hài lòng chung sang dossiers.rating, rồi đi tiếp y như phiếu nhanh.
    if intent.kind == "action" and intent.value in ("rate", "rate_skip", survey_form.ACTION):
        now = datetime.now(timezone.utc)
        if intent.value == "rate_skip":
            rating = {"level": None, "level_label": "", "reasons": [], "note": "",
                      "skipped": True, "at": now}
        elif intent.value == survey_form.ACTION:
            answers, missing = survey_form.normalize(intent.payload or {})
            if survey_form.NAME_KEY in missing:
                # Họ tên bắt buộc (03/12/2026). Extension mới chặn ngay trên card; bản cũ chưa biết cờ `required`
                # gửi lên thiếu tên → không lưu, nhắc nhập tên và hiện lại phiếu. Vẫn chờ đánh giá; đồng hồ tự
                # đăng xuất đang chạy giữ nguyên (không gửi lại action).
                r = Reply(*_fmt(vi.SURVEY_MAU01_NEED_NAME))
                r.cards = [_rating_card(conv)]
                return r
            survey_proc = get_procedure(conv.get("procedure_key") or "") or {}
            await survey_store.save(survey_store.build_doc(
                dossier_id=str(conv["_id"]),
                auth_user=conv.get("auth_user") or {},
                procedure_key=str(conv.get("procedure_key") or ""),
                # Tên đầy đủ (kèm mã thủ tục) cho báo cáo; thiếu thì tên đang hiện cho tài khoản.
                procedure_label=str(survey_proc.get("label") or "") or (
                    _proc_title(conv, survey_proc) if survey_proc else ""),
                answers=answers, at=now,
            ))
            level = survey_form.overall_rating_level(answers)
            note = answers.get("gop_y") or ""
            rating = {
                "level": level, "level_label": _rating_level_label(level),
                "reasons": [], "note": note, "form": survey_form.FORM,
                "skipped": level is None and not note, "at": now,
            }
        else:
            payload = intent.payload or {}
            try:
                level = max(1, min(5, int(payload.get("level"))))
            except (TypeError, ValueError):
                level = None
            reasons = [str(x)[:120] for x in (payload.get("reasons") or []) if str(x).strip()][:10]
            note = str(payload.get("note") or "").strip()[:1000]
            rating = {
                "level": level, "level_label": _rating_level_label(level),
                "reasons": reasons, "note": note,
                "skipped": level is None and not reasons and not note, "at": now,
            }
        conv["rating"] = rating
        conv["awaiting_rating"] = False
        await dossiers_repo.save_rating(
            dossier_id=str(conv["_id"]), level=rating["level"], level_label=rating["level_label"],
            reasons=rating["reasons"], note=rating["note"], skipped=rating["skipped"], at=now,
        )
        # Đánh giá xong = công dân coi như đã nộp → HIỆN 2 nút đăng xuất NGAY (cảm ơn đã ở trong
        # card FE). TRƯỚC ĐÂY chờ event `submitted` mới hiện, nhưng event đó cần cổng hiện trang
        # "nộp thành công" được nhận diện — PHẦN LỚN cổng không fire → khối chọn đăng xuất "lúc có
        # lúc không". Đánh dấu đã hiện để lần `submitted` sau (nếu có) không đẻ khối nút thứ hai.
        # Đồng hồ tự-đăng-xuất 2 phút CHỈ khởi động khi cổng đã xác nhận thật (arm_timer) — chưa
        # xác nhận thì hiện nút nhưng chưa auto-đăng-xuất (cổng còn có thể báo thiếu giấy tờ).
        conv["submitted_logout_decision"] = "pending"
        # Luồng tự động trang hộ tịch mới: bấm nộp = đã nộp, đồng hồ tự đăng xuất là bước nối
        # ngay sau đánh giá, không chờ cổng xác nhận.
        return _logout_choice_reply(arm_timer=logout_timer_armed(conv), conv=conv)

    # Chọn "đăng xuất" / "nộp thêm hồ sơ" — Ở TẦNG TOÀN CỤC (như rate/rate_skip). 2 nút này hiện
    # ngay sau khi đánh giá xong, lúc đó state có thể VẪN là "attaching" (cổng chưa phát event
    # `submitted`). Nếu chỉ để trong _handle_done (state="done") thì bấm nút rơi vào fallback "Em
    # chưa nhận rõ yêu cầu". Đặt ở đây để bấm được ở MỌI state.
    if intent.kind == "action" and intent.value == "logout_citizen":
        conv["submitted_logout_decision"] = "logout"
        await dossiers_repo.add_event(str(conv["_id"]), "logout_choice", {"choice": "dang_xuat"})
        r = Reply()
        r.actions = [{"type": "logout_citizen"}]
        return r

    if intent.kind == "action" and intent.value == "continue_dossiers":
        conv["submitted_logout_decision"] = "continue"
        await dossiers_repo.add_event(str(conv["_id"]), "logout_choice", {"choice": "lam_ho_so_khac"})
        r = Reply()
        r.actions = [{"type": "continue_dossiers"}]
        return r

    if intent.kind == "action" and intent.value == "repeat":
        return _repeat_last_reply(conv)
    if intent.kind == "action" and intent.value == "new_procedure" and _kiosk(conv):
        return _kiosk_choose_on_app(conv)
    if intent.kind == "action" and intent.value == page_resume.DECLINE_ACTION:
        return _page_resume_decline(conv)
    if intent.kind == "action" and intent.value == "new_procedure":
        # Bấm CHIP "Làm thủ tục khác" không bao giờ tới đây: sidebar.js chặn trước và chạy
        # returnToStart() → xoá phiên, tạo phiên mới. Nhánh này chỉ chạy khi công dân NÓI
        # bằng miệng (LLM giải ra new_procedure). Một conversation = một hồ sơ, nên đường
        # nói-miệng cũng phải sinh phiên mới; bảo FE chạy đúng luồng của chip cho thống nhất.
        _reset_for_new_procedure(conv)
        r = Reply(*_fmt(vi.CHANGED_PROCEDURE_RESET))
        r.cards = [_service_list_card(conv)]
        # Reset tại chỗ ở trên là đường TƯƠNG THÍCH cho extension bản cũ (bỏ qua action lạ).
        # Bản mới thấy action này sẽ chạy đúng luồng của chip: xoá phiên rồi mở phiên khác.
        if conv.get("dossier_started_at"):
            r.actions = [{"type": "new_conversation", "reason": "new_procedure"}]
        return r
    if intent.kind == "ask_question":
        return _answer_question(conv, intent.value, intent.payload.get("procedure_key"))

    if intent.kind == "action" and intent.value == "liz_commit_report" and state not in ("attaching", "done"):
        # Cổng liz: công dân tích / bỏ tích ô cam kết lúc trợ lý chưa tới chặng nộp (vd đang điền lại) → im; tới lượt dặn
        # tích, extension đọc lại ô.
        return Reply()
    if tpm.is_active(current_proc, conv) and state in ("attaching", "done"):
        # Trang nộp một trang: đính kèm / nhận kết quả / nộp do nút trong khung chat điều phối.
        tpm_reply = await tpm.handle(conv, current_proc, intent)
        if tpm_reply is not None:
            return tpm_reply
    handler = _HANDLERS.get(state, _handle_greet)
    result = handler(conv, intent)
    if asyncio.iscoroutine(result):  # một số handler cần I/O (tạo phiên QR, chạy pipeline...)
        result = await result
    return result


def _apply_lang(conv: dict, payload: dict) -> Reply:
    """Toggle tiếng Mông (chỉ tài khoản Lai Châu thấy switch — FE gate). Đổi ngôn ngữ
    KHÔNG đổi state: câu xác nhận ngắn, các bước đang làm giữ nguyên."""
    lang = "hmong" if str(payload.get("lang") or "").strip().lower() == "hmong" else "vi"
    conv["lang"] = lang
    _TURN_LANG.set(lang)  # lượt xác nhận này đọc đúng thứ tiếng vừa chọn
    if payload.get("silent"):
        # FE tự khôi phục chế độ đã lưu trên máy quầy sau khi phiên bị tạo mới (reload trang
        # chủ, hết hạn, trò chuyện mới) — đổi lang lặng lẽ, không sinh bubble/không đọc.
        return Reply()
    if lang == "hmong":
        return Reply(*_fmt(vi.LANG_ON))
    return Reply(*_fmt(vi.LANG_OFF))


def _apply_location(conv: dict, payload: dict) -> Reply:
    slug = str(payload.get("province_slug", ""))
    prov = province_by_slug(slug)
    loc = {
        "province": (prov or {}).get("text", payload.get("province", "")),
        "province_slug": slug,
        "ward": str(payload.get("ward", "")),
    }
    conv["location"] = loc
    state = conv.get("state", "greet")
    # Màn chào: card đã hiển thị lựa chọn → im lặng, không đẻ bubble "đã cập nhật".
    if state == "greet":
        return Reply()
    # Đang xác nhận thủ tục: nơi làm đổi → hỏi lại câu xác nhận với nơi MỚI.
    if state == "confirm_procedure" and conv.get("procedure_key"):
        return _confirm_procedure_refresh(conv)
    if (state == "guide_login" and conv.get("bca_agency_pending")
            and (get_procedure(conv.get("procedure_key") or "") or {}).get("bcaPortal")):
        # Cổng Bộ Công an đang hỏi cơ quan thực hiện: chọn xong xã trên thẻ → hiện nút "Điền cơ quan thực hiện".
        return _bca_agency_ready(conv)
    return Reply(*_fmt(vi.CHANGED_LOCATION, ward=loc["ward"] or "(chưa chọn xã)", province=loc["province"]))


def _apply_execution_subject(conv: dict, payload: dict) -> Reply:
    requested = str(payload.get("key") or payload.get("value") or "")
    config = _card_subject_config(conv)
    valid_keys = {
        str(option.get("key") or "")
        for option in config.get("options", [])
        if isinstance(option, dict)
    }
    if requested not in valid_keys:
        return Reply()
    conv["execution_subject"] = requested
    # Câu xác nhận có ghi đối tượng ("…cho bản thân — đúng không ạ?") → đổi đối tượng thì sửa
    # câu đó tại chỗ. Client cũ không sửa tại chỗ được: giữ im lặng như trước, kẻo mỗi lần đổi
    # lại đẻ thêm một bong bóng.
    if (conv.get("state") == "confirm_procedure" and conv.get("procedure_key")
            and _supports_replace_last(conv)):
        return _confirm_procedure_refresh(conv)
    return Reply()


def _apply_agency_level(conv: dict, payload: dict) -> Reply:
    """Công dân gạt "Phường/Xã | Sở" trên thẻ nơi làm (agencySoToggle) → ghi lựa chọn, sửa câu xác nhận theo nơi mới."""
    level = str((payload or {}).get("level") or (payload or {}).get("value") or "")
    proc = get_procedure(conv.get("procedure_key") or "")
    if level not in ("so", "xa") or not _agency_so_level(conv, proc):
        return Reply()
    conv["agency_so_toggle"] = level
    # Chọn văn phòng trong list (payload.office): nhớ kèm xã lúc chọn — đổi xã sau đó thì về chi nhánh của xã mới.
    office = str((payload or {}).get("office") or "")
    names = {str(o.get("name") or "") for o in (proc.get("agencySoToggle") or {}).get("soOptions") or []}
    if level == "so" and office in names:
        conv["agency_so_office"] = {"name": office, "ward": (conv.get("location") or {}).get("ward") or ""}
    if conv.get("state") == "confirm_procedure" and conv.get("procedure_key"):
        return _confirm_procedure_refresh(conv)
    return Reply()


def _supports_replace_last(conv: dict) -> bool:
    return (conv.get("client_capabilities") or {}).get("supportsReplaceLast") is True


def _confirm_procedure_refresh(conv: dict) -> Reply:
    """Công dân vừa chỉnh nơi làm/đối tượng ngay trên card xác nhận → câu hỏi theo lựa chọn MỚI.

    Client mới: sửa TẠI CHỖ bong bóng đang có, không đọc lại (công dân vừa tự bấm, đọc lại mỗi
    lần chọn dropdown là ồn). Client cũ: vẽ thêm câu xác nhận như trước.
    """
    r = _to_confirm_procedure(conv, conv["procedure_key"])
    if _supports_replace_last(conv):
        r.replace_last = True
        r.tts_text = ""
        # Thẻ hướng dẫn đã hiện ở lượt xác nhận đầu; sửa tại chỗ không vẽ lại.
        r.actions = [a for a in r.actions if a.get("type") != "procedure_guide"]
    return r


def _procedure_not_recognized(conv: dict) -> Reply:
    conv["procedure_candidates"] = []
    if _kiosk(conv):
        return _kiosk_choose_on_app(conv)
    r = Reply(*_fmt(vi.PROCEDURE_NOT_RECOGNIZED,
                    count=len(_account_procedures(conv))))
    r.cards = [_service_list_card(conv)]
    return r


def _procedure_unclear(conv: dict, keys: list) -> Reply:
    """Câu gõ/nói hợp với nhiều thủ tục → hỏi lại kèm 2–3 nút gợi ý.

    Gợi ý được lưu lại: lượt sau agent chọn thủ tục đọc chúng để ghép câu trả lời ngắn của công dân
    ("cái thứ hai", "người mất là người khuyết tật") với câu trước.
    """
    slug = _account_province_slug(conv)
    procs = [p for k in keys if (p := get_procedure(str(k))) and is_visible_in_province(p, slug)
             and allowed_for_role(p["key"], _account_role(conv))][:3]
    if not procs:
        return _procedure_not_recognized(conv)
    conv["procedure_candidates"] = [p["key"] for p in procs]
    names = [_proc_title(conv, p) for p in procs]
    r = Reply(*_fmt(vi.PROCEDURE_UNCLEAR,
                    options_md="\n".join(f"- **{n}**" for n in names),
                    options_tts=" hay ".join(names)))
    r.chips = [{"label": n, "send": "__action:pick_procedure:" + json.dumps({"key": p["key"]})}
               for p, n in zip(procs, names)]
    return r


def _reset_for_new_procedure(conv: dict) -> None:
    """Đưa hội thoại về chọn thủ tục: bỏ mọi thứ gắn với thủ tục cũ, giữ nơi làm + ngôn ngữ."""
    conv["state"] = "greet"
    conv["procedure_key"] = None
    conv["procedure_variant"] = ""
    conv["bca_case"] = ""
    conv["bca_case_pending"] = False
    conv["bca_case_filling"] = False
    conv["mae_dialog_options"] = {}
    conv["mae_dialog_choice"] = {}
    conv["mae_dialog_choice_labels"] = {}
    conv["doc_method"] = None
    conv["attach_mode"] = None
    conv["attach_has_files"] = False
    # Cách nhận kết quả đã chọn gắn với trang của thủ tục cũ (thủ tục mới chọn sẵn lại theo tài khoản / registry).
    conv["result_method"] = ""
    conv.pop("result_method_autopick", None)
    for flow_state in ("bxd", "lien_thong"):  # lượt tự chọn trực tuyến (lien_thong.online_auto_pick) của thủ tục cũ
        (conv.get(flow_state) or {}).pop("online_auto", None)
    split_submit.clear(conv)
    conv["docs_target"] = ""
    conv["docs_page_context"] = {}
    conv["docs_dispatch_key"] = ""
    conv["owner_phase"] = False
    conv["auto_attach_after_fill"] = False
    conv["eform_flow"] = False
    conv["eforms_filled"] = []
    conv["eforms_attach_started"] = False
    conv["eform_running"] = None
    _clear_documents_adjustment(conv)
    conv["consent"] = None  # chấp thuận gắn với TỪNG thủ tục (phạm vi giấy tờ khác nhau)
    conv["procedure_candidates"] = []


def _switch_procedure_mid_flow(conv: dict, key: str) -> Reply:
    """Đang làm dở thủ tục A mà công dân gọi tên thủ tục B: đi CHUNG đường với "Làm thủ tục khác".

    Chỉ đổi procedure_key tại chỗ thì giữ lại chấp thuận, cách nộp giấy, phiên giấy tờ (đúng danh
    mục của A) và hồ sơ trên sổ (đếm thời gian, mốc) của A cho B. Một conversation = một hồ sơ →
    đã có hồ sơ thì bảo FE mở phiên mới rồi tự chọn B (`procedure_key`). Extension cũ bỏ qua
    `procedure_key`, chỉ mở danh sách thủ tục; reset tại chỗ ở đây giữ nó chạy đúng như cũ.
    """
    started = bool(conv.get("dossier_started_at"))
    _reset_for_new_procedure(conv)
    if started:
        # Sổ hồ sơ dùng mã phiên làm mã hồ sơ: phiên này mang mã thủ tục B thì lượt ghi sổ cuối lượt (router._sync_dossier)
        # đè tên thủ tục của hồ sơ A đã làm / đã nộp thành B. B được làm ở phiên mới → bỏ mốc để sổ của A giữ nguyên.
        conv["dossier_started_at"] = None
    r = _to_confirm_procedure(conv, key)
    if started:
        action = {"type": "new_conversation", "reason": "new_procedure"}
        if conv.get("state") == "confirm_procedure":
            action["procedure_key"] = key
        r.actions = [*(r.actions or []), action]
    return r


def _to_confirm_procedure(conv: dict, key: str) -> Reply:
    account_slug = _account_province_slug(conv)
    proc = get_procedure(key)
    if not proc:
        return _procedure_not_recognized(conv)
    conv["procedure_candidates"] = []
    # Tài khoản Bộ Công an chỉ làm thủ tục Bộ Công an: thủ tục khác coi như không có trong danh mục của
    # tài khoản (cùng choke point nên bấm ô / gọi tên / detect trang đều chặn như nhau).
    if not allowed_for_role(key, _account_role(conv)):
        return _procedure_not_recognized(conv)
    # Thủ tục tạm ẩn (core_registry.TAM_AN_KEYS): coi như không có trong danh mục, kể cả khi extension detect trang.
    if is_tam_an(key):
        return _procedure_not_recognized(conv)
    # Khóa theo tỉnh: choke point DUY NHẤT cho mọi lối chọn (bấm ô, gọi tên, detect). Account
    # khác tỉnh → không mở, giữ state greet, mời chọn thủ tục khác.
    if not is_allowed_in_province(proc, account_slug):
        loc = conv.get("location") or {}
        only_slugs = proc.get("provinceOnly") or []
        only_names = ", ".join(
            (province_by_slug(s) or {}).get("text", s) for s in only_slugs
        ) or "một số tỉnh"
        r = Reply(*_fmt(
            vi.PROCEDURE_PROVINCE_LOCKED,
            procedure=_proc_title(conv, proc),
            provinces=only_names,
            province=loc.get("province") or "tỉnh khác",
        ))
        r.cards = [_service_list_card(conv)]
        return r
    # Đúng tỉnh nhưng tỉnh của tài khoản chưa "Hoàn thiện phần mềm" thủ tục này (bảng theo dõi) → cũng
    # không mở, cùng choke point với khóa tỉnh để bấm ô / gọi tên / detect trang đều chặn như nhau.
    if not is_ready_in_province(proc, account_slug):
        r = Reply(*_fmt(
            vi.PROCEDURE_NOT_READY_IN_PROVINCE,
            procedure=_proc_title(conv, proc),
            province=(province_by_slug(account_slug) or {}).get("text") or "tỉnh của công dân",
        ))
        r.cards = [_service_list_card(conv)]
        return r
    if conv.get("procedure_key") != key:
        conv["attach_mode"] = None  # lựa chọn tách/gộp không được rò sang thủ tục khác
        conv["attach_has_files"] = False  # hồ sơ mới: lượt đầu không gỡ tệp nào
        split_submit.clear(conv)
        conv["procedure_variant"] = ""  # trường hợp giải quyết gắn với TỪNG thủ tục
        conv["agency_so_toggle"] = ""  # nút gạt Phường/Xã | Sở cũng gắn với từng thủ tục (mặc định Sở)
        conv["agency_so_office"] = {}  # văn phòng đất đai chọn trong list cũng gắn với từng thủ tục
        conv["bca_case"] = ""
        conv["mae_dialog_options"] = {}
        conv["mae_dialog_choice"] = {}
        conv["mae_dialog_choice_labels"] = {}
        conv["attachment_context"] = {}
        conv["attachment_context_url"] = ""
        conv["docs_target"] = ""
        conv["docs_page_context"] = {}
        conv["docs_dispatch_key"] = ""
        conv["owner_phase"] = False
        conv["auto_attach_after_fill"] = False
        _clear_documents_adjustment(conv)
    conv["procedure_key"] = key
    if proc.get("bcaPortal"):
        # Cổng Bộ Công an: cơ quan thực hiện do công dân chọn ngay trên trang → khỏi xác nhận nơi làm,
        # mở thẳng trang kê khai.
        return _start_guide_login(conv)
    conv["state"] = "confirm_procedure"
    loc = conv.get("location") or {}
    label = _proc_title(conv, proc)
    hit = page_resume.target(conv, conv.get("page_seen"))
    conv["page_resume"] = {"key": key, "location": dict(loc)} if hit and hit["key"] == key else None
    if conv["page_resume"]:
        # Đã mời đi tiếp hồ sơ này: công dân từ chối bằng nút, "không" hay "làm thủ tục khác" thì màn danh sách
        # (page_resume_probe) không mời lại đúng hồ sơ + bước đó.
        conv["page_resume_offered"] = f"{key}:{hit['step']}"
        if _kiosk(conv):
            # Kiosk: thủ tục đã chọn trên app kiosk, hồ sơ mở ra là của công dân đang đứng ở máy → đi tiếp luôn. Chờ bấm
            # Đồng ý thì công dân/cán bộ hay làm tiếp trên trang trước khi thấy thẻ, trợ lý đứng yên cả hồ sơ.
            return _start_guide_login(conv)
        # Hồ sơ đã mở sẵn trên cổng: cơ quan và đối tượng thực hiện đã chọn trên cổng, trợ lý không đổi được → không
        # hiện thẻ chọn nơi. Chế độ Mông chưa có bản dịch câu "đang mở sẵn" → hỏi xác nhận như cũ, không kèm thẻ.
        if _TURN_LANG.get() == "hmong":
            r = Reply(*_fmt(vi.CONFIRM_PROCEDURE, procedure=label, place=_confirm_place(loc)))
        else:
            r = Reply(*_fmt(vi.PAGE_RESUME_CONFIRM, procedure=label, step=page_resume.STEP_LABELS[hit["step"]]))
        guide = _procedure_guide_action(proc)
        if guide:
            r.actions = [guide]
    elif _procedure_first(conv):
        # Card chọn nơi xuống ĐÂY: công dân đã biết đang làm thủ tục gì rồi mới soát nơi, và
        # sửa được ngay tại chỗ trước khi bấm Đúng rồi.
        subject = _execution_subject_selection(conv, proc) or {}
        r = Reply(*_fmt(
            vi.CONFIRM_PROCEDURE_WITH_LOCATION,
            procedure=label,
            place=_agency_so_place(conv, proc, loc) if _agency_so_level(conv, proc) == "so" else _confirm_place(loc),
            # Dạng ngắn để ghép vào câu; thủ tục không bật chọn đối tượng thì nói "cho bản
            # thân" — đó cũng là mặc định của cổng.
            subject=subject.get("shortLabel") or subject.get("label") or "cho bản thân",
        ))
        r.cards = [_location_card(conv)]
        guide = _procedure_guide_action(proc)
        if guide:
            r.actions = [guide]
    else:
        r = Reply(*_fmt(vi.CONFIRM_PROCEDURE, procedure=label, place=_confirm_place(loc)))
    r.chips = [
        # Đây là nút chốt của cả màn chọn thủ tục + nơi làm → to, tràn ngang như các nút
        # chuyển bước khác, đừng để lẫn với chip phụ bên cạnh.
        {"label": "Đồng ý", "send": "__action:goto_login", "solid": True, "cta": True},
        # Hồ sơ mở sẵn: sidebar chặn new_procedure để mở phiên mới, mà câu chào phiên mới lại thấy đúng hồ sơ đó trên
        # trang → mời lại y hệt. Gửi lệnh riêng cho BE về danh sách ngay trong phiên này.
        {"label": "Chọn thủ tục khác",
         "send": f"__action:{page_resume.DECLINE_ACTION}" if conv["page_resume"] else "__action:new_procedure"},
    ]
    if _kiosk(conv):
        # Kiosk không có danh sách để chọn lại (hồ sơ mở sẵn đã đi tiếp luôn ở trên).
        r.chips = r.chips[:1]
    return r


def _confirm_place(loc: dict) -> str:
    """Nơi làm trong câu xác nhận thủ tục: "Xã, Tỉnh"; chưa chọn xã thì chỉ đọc tỉnh (không chen chữ "chưa chọn xã" vào
    giữa câu hỏi — card bên dưới vẫn để trống ô xã cho công dân chọn)."""
    place = ", ".join(part for part in (loc.get("ward"), loc.get("province")) if part)
    return place or "(chưa chọn tỉnh)"


def _repeat_last_reply(conv: dict) -> Reply:
    """Công dân chưa nghe rõ: đọc lại lời lượt có nội dung gần nhất. Khung chat chỉ thêm một dòng ngắn — thẻ của
    lượt đó vẫn nằm trên màn hình (gắn lại là vẽ trùng thẻ); nút gắn lại để vẫn ở cuối khung."""
    last = conv.get("last_reply") or {}
    lead_md, lead_tts = _fmt(vi.REPEAT_LAST)
    # Lượt trước cũng là lượt nhắc lại → bỏ lời mở đầu cũ, không đọc "nhắc lại" chồng hai lần.
    previous = str(last.get("tts_text") or "").removeprefix(lead_tts).strip()
    if not previous:
        return Reply(*_fmt(vi.VOICE_NOT_UNDERSTOOD))  # chưa có lượt nào để nhắc lại
    r = Reply(lead_md, lead_tts + previous)
    r.chips = [dict(c) for c in last.get("chips") or []]
    return r


def _answer_question(conv: dict, question: str, mentioned_key: str | None = None) -> Reply:
    """Trả lời hỏi-tự-do từ metadata registry (KHÔNG RAG — docs/03a). Xong quay lại state cũ.

    `mentioned_key`: thủ tục được NHẮC TÊN trong câu hỏi (từ intents) — ưu tiên khi phiên
    chưa chọn thủ tục ("làm kết hôn cần gì?" ngay màn chào).
    """
    proc = get_procedure(conv.get("procedure_key") or mentioned_key or "")
    folded = fold(question)
    label = _proc_title(conv, proc) if proc else ""
    if proc and any(k in folded for k in ("giay to", "can gi", "chuan bi", "ho so gom")):
        md, tts_list = _doc_list(proc)
        r = Reply(*_fmt(vi.DOC_LIST_ANSWER, procedure=label,
                        documents_md=md, documents_tts=tts_list))
    elif proc:
        r = Reply(*_fmt(vi.ANSWER_ONLY_DOCS_AND_STEPS, procedure=label))
    else:
        visible = _account_procedures(conv)
        names = ", ".join(_proc_title(conv, p) for p in visible)
        r = Reply(*_fmt(vi.OFF_SCOPE, count=len(visible), procedures=names))
        r.cards = [_service_list_card(conv)]
    return r


def _procedure_first(conv: dict) -> bool:
    """Chọn THỦ TỤC trước, chọn nơi sau (ngay trong lượt xác nhận).

    Nơi làm thủ tục gần như luôn đúng sẵn theo tài khoản quầy, nên bắt soát nó TRƯỚC khi biết
    làm thủ tục gì là bắt công dân đọc một thứ chưa liên quan. Extension cũ không khai cờ →
    giữ nguyên màn chào cũ (nơi ở trên, thủ tục ở dưới).
    """
    return (conv.get("client_capabilities") or {}).get("supportsProcedureFirst") is True


def _list_reset_tpl(conv: dict) -> dict:
    """Câu khi về lại màn chọn thủ tục (bấm Không / đổi thủ tục). Kiosk không có danh sách bên dưới để chỉ xuống."""
    return vi.KIOSK_NOT_THIS if _kiosk(conv) else vi.CHANGED_PROCEDURE_RESET


def _kiosk_page_switch(conv: dict, current_proc: dict, state: str) -> Reply | None:
    """Kiosk: trang đang mở hồ sơ của thủ tục KHÁC thủ tục đang làm dở → công dân đã về màn chọn thủ tục của app kiosk
    và chọn thủ tục mới (app không luôn báo được lúc rời hồ sơ cũ, kiosk chỉ có một tab nên sidebar khôi phục phiên cũ).
    Một conversation = một hồ sơ: đóng phiên cũ, phiên mới tự nhận hồ sơ đang mở (first_greet → page_resume).
    Không gửi procedure_key như _switch_procedure_mid_flow: kiosk chặn chọn thủ tục ở trợ lý (_kiosk_choose_on_app)."""
    if not _kiosk(conv) or state == "greet" or not current_proc or current_proc.get("doiMaThuTuc"):
        return None
    hit = page_resume.target(conv, conv.get("page_seen"))
    if not hit or hit["key"] == conv.get("procedure_key"):
        return None
    if page_resume.same_title(get_procedure(hit["key"]) or {}, current_proc):
        return None
    if not conv.get("dossier_started_at"):
        _reset_for_new_procedure(conv)
        return _to_confirm_procedure(conv, hit["key"])
    _reset_for_new_procedure(conv)
    # Sổ hồ sơ dùng mã phiên làm mã hồ sơ: bỏ mốc để lượt ghi sổ cuối lượt không đổi hồ sơ cũ sang thủ tục mới.
    conv["dossier_started_at"] = None
    r = Reply()
    r.actions = [{"type": "new_conversation", "reason": "new_procedure"}]
    return r


def _kiosk_choose_on_app(conv: dict) -> Reply:
    """Kiosk: gõ/nói tên, mã thủ tục hay "làm thủ tục khác" đều không chọn thủ tục ở trợ lý — chọn trên app kiosk."""
    return Reply(*_fmt(vi.KIOSK_CHOOSE_ON_APP))


def _handle_greet(conv: dict, intent: Intent) -> Reply:
    if _kiosk(conv):
        if intent.kind == "unknown" and intent.payload.get("free_text"):
            return _kiosk_choose_on_app(conv)
        # Không mở mic sau câu chào: trên kiosk không có thủ tục nào để nói tên.
        r = Reply(*_fmt(vi.KIOSK_GREET))
        r.cards = [_greeting_card(conv)]
        return r
    # Công dân đã gõ/nói mà không nhận ra thủ tục → nói thẳng là chưa nhận ra; chào lại từ đầu
    # khiến công dân tưởng trợ lý không nghe thấy gì.
    if intent.kind == "unknown" and intent.payload.get("free_text"):
        return _procedure_not_recognized(conv)
    # Đọc xong câu chào thì tự mở mic một lượt để công dân nói tên thủ tục ngay (extension cũ bỏ qua).
    listen = [{"type": "listen_after_tts"}]
    if intent.kind == "action" and intent.value == "start_only":
        # Có thể là câu ĐẦU của phiên (nói ở màn bắt đầu, chưa có câu chào) → kèm luôn thẻ chọn thủ tục.
        r = Reply(*_fmt(vi.GREET_START_ONLY))
        r.cards = ([_greeting_card(conv)] if _procedure_first(conv)
                   else [_location_card(conv), _greeting_card(conv)])
        r.actions = listen
        return r
    # Lượt đầu / lệnh không thuộc màn chào → chào + card chọn nơi + chọn thủ tục.
    if _procedure_first(conv):
        r = Reply(*_fmt(vi.GREET_PROCEDURE_FIRST))
        r.cards = [_greeting_card(conv)]
        r.actions = listen
        return r
    r = Reply(*_fmt(vi.GREET))
    r.cards = [_location_card(conv), _greeting_card(conv)]
    r.actions = listen
    return r


def _greeting_card(conv: dict) -> dict:
    # greeting: lượt chào — extension mới in câu chào ngắn ở bong bóng cạnh robot thay cho bong bóng chat (câu
    # đầy đủ vẫn đọc qua tts_text). Extension cũ bỏ qua khoá lạ nên hiển thị như trước.
    return {**_service_list_card(conv), "greeting": True}


def _variant_options(proc: dict) -> list[dict]:
    return [o for o in (proc.get("variants") or {}).get("options", []) if isinstance(o, dict)]


def _variant_option(proc: dict, key: str) -> dict:
    options = _variant_options(proc)
    for option in options:
        if option.get("key") == key:
            return option
    return options[0] if options else {}


def _agency_level_proc(conv: dict, proc: dict) -> dict:
    """Thủ tục "Sở hoặc UBND xã" (agencyLevelByAccount): gộp nhánh theo vai trò tài khoản + xã đang chọn, để mọi bước
    chọn cơ quan phía sau (câu dẫn, select_agency, thẻ cần bấm) đọc đúng một cấu hình."""
    loc = conv.get("location") or {}
    # Bản theo xã tài khoản (registry _BAN_THEO_XA, vd Xã Phú Trạch còn mã / link cũ 1.013949) → mở đúng link cũ.
    proc = for_account(proc, conv.get("auth_user")) or proc
    proc = with_agency_level(proc, (conv.get("auth_user") or {}).get("role"), proc.get("agencyWard") or loc.get("ward"))
    # agencyByProvince = {slug tỉnh: cờ chọn cơ quan}: cùng mã TTHC nhưng tỉnh này nộp ở cấp khác (vd Quảng Ngãi
    # 1.002693 nộp UBND xã, tỉnh khác nộp Sở Xây dựng) → gộp đè theo tỉnh đang chọn ở khối cơ quan.
    by_province = proc.get("agencyByProvince") or {}
    if by_province:
        found = find_province(_agency_province(proc, loc)) or province_by_slug(str(loc.get("province_slug") or ""))
        if found and by_province.get(found["slug"]):
            proc = {**proc, **by_province[found["slug"]]}
    if _agency_so_level(conv, proc) == "so":
        office = _agency_so_office(conv, proc)
        proc = {**proc, **proc["agencySoToggle"]["so"]}
        if office:
            proc["agencySoOffice"] = office  # văn phòng chọn trong list đè chi nhánh theo xã ở THẺ "Nộp trực tuyến"
    return proc


def _agency_so_level(conv: dict, proc: dict | None) -> str:
    """Nút gạt "Phường/Xã | Sở" ở thẻ nơi làm (registry agencySoToggle, vd đất đai Quảng Trị): "so" / "xa"; "" = thủ
    tục không có nút gạt, tài khoản không phải cấp xã của đúng tỉnh, hoặc extension cũ chưa vẽ được nút (giữ luồng cũ).
    Chưa gạt lần nào thì mặc định "so"."""
    toggle = (proc or {}).get("agencySoToggle") or {}
    user = conv.get("auth_user") or {}
    if (not toggle or str(user.get("role") or "") != "commune"
            or str(user.get("province_slug") or "") != str(toggle.get("accountProvince") or "")
            or (conv.get("client_capabilities") or {}).get("supportsAgencySoToggle") is not True):
        return ""
    return "xa" if conv.get("agency_so_toggle") == "xa" else "so"


agency_so_level = _agency_so_level  # agent nơi làm (intents._pick_place) đọc lựa chọn đang có


def _agency_so_office(conv: dict, proc: dict | None) -> str:
    """Văn phòng đất đai công dân chọn trong list của thẻ nơi làm (`agency_so_office`), chỉ khi đang tích ô đó, tên có
    trong danh sách và xã chưa đổi kể từ lúc chọn. Rỗng = theo chi nhánh của xã đang chọn."""
    chosen = conv.get("agency_so_office") or {}
    name = str(chosen.get("name") or "")
    if not name or _agency_so_level(conv, proc) != "so":
        return ""
    if fold(chosen.get("ward") or "") != fold((conv.get("location") or {}).get("ward") or ""):
        return ""
    names = {str(o.get("name") or "") for o in ((proc or {}).get("agencySoToggle") or {}).get("soOptions") or []}
    return name if name in names else ""


def _agency_so_place(conv: dict, proc: dict, loc: dict) -> str:
    """Nơi làm trong câu xác nhận khi đang tích "Văn phòng đất đai": tên chi nhánh VPĐK nhận hồ sơ theo xã (đúng tên
    chọn trên cổng); xã vắng bảng thì nhãn chung của lựa chọn."""
    toggle = proc.get("agencySoToggle") or {}
    branch = _agency_so_office(conv, proc) or _agency_card({**proc, **(toggle.get("so") or {})}, loc)
    return branch or str(toggle.get("soLabel") or "")


def _agency_ward_display(proc: dict, loc: dict) -> str:
    """Tên "cấp xã" đọc trong các câu chọn cơ quan: thủ tục chỉ chọn tỉnh (cổng bộ ngành)
    thì đọc tên Sở chuyên ngành thay vì xã."""
    if proc.get("agencyProvinceOnly"):
        return _so_agency(proc, loc) or str(proc.get("agencyDeptLabel") or "Sở chuyên ngành")
    return proc.get("agencyWard") or loc.get("ward") or ""


def _so_agency(proc: dict, loc: dict) -> str:
    """Cơ quan chọn ở ô thứ hai sau khi gạt "Sở", theo TỈNH chọn ở khối cơ quan (agencySoByProvince — cùng bảng
    soAgencyByProvince của Auto Fill). Rỗng = giữ Sở cổng điền sẵn như cũ. Văn phòng đất đai Quảng Trị chọn trong list
    (agencySoOffice) KHÔNG vào ô này — ô này vẫn là Sở NN&MT (người dùng chốt 03/12/2026), văn phòng chỉ chốt thẻ."""
    by_province = proc.get("agencySoByProvince") or {}
    if not by_province or not proc.get("agencySoFirst"):
        return ""
    found = find_province(_agency_province(proc, loc)) or province_by_slug(str(loc.get("province_slug") or ""))
    return str(by_province.get(found["slug"]) or "") if found else ""


def _agency_card(proc: dict, loc: dict) -> str:
    """Chuỗi chốt thẻ "Nộp trực tuyến" cho XÃ của tài khoản (agencyCardIncludesByWard — cùng bảng
    submitCardIncludesByWard của Auto Fill), xã vắng trong bảng thì theo agencyCardIncludes. So tên đã fold dấu
    nên "Ninh Hoà" (dấu cũ) vẫn khớp "Ninh Hòa". Văn phòng đất đai chọn trong list (agencySoOffice) thì chốt thẻ đó."""
    if proc.get("agencySoOffice"):
        return str(proc["agencySoOffice"])
    ward = fold(loc.get("ward") or "")
    if ward:
        for name, card in (proc.get("agencyCardIncludesByWard") or {}).items():
            if fold(name) == ward:
                return str(card or "")
    return str(proc.get("agencyCardIncludes") or "")


def _portal_ward(loc: dict) -> str:
    """Tên xã để CHỌN trên khối cơ quan của cổng khi cổng chưa cập nhật tên xã — lấy theo bảng
    ngoại lệ của catalog. Câu đọc cho công dân vẫn dùng loc["ward"] như cũ."""
    return portal_agency_ward(loc.get("province_slug") or loc.get("province"), loc.get("ward"))


def _agency_province(proc: dict, loc: dict) -> str:
    """Tỉnh để chọn ở khối "Chọn cơ quan thực hiện". Thủ tục của RIÊNG một tỉnh (vd Bắc Ninh
    1.011441) khai agencyProvince cố định — không lấy tỉnh tài khoản, công dân tỉnh khác vẫn
    nộp đúng cổng tỉnh đó."""
    return str(proc.get("agencyProvince") or loc.get("province") or "")


# Thủ tục ĐI VÒNG: cổng trả về mã cầu sau khi đã đổi → dừng, không tải lại vô hạn (như Auto Fill).
_DOI_MA_LAN_TOI_DA = 2


def _doi_ma_thu_tuc_reply(conv: dict, proc: dict, page_url: str) -> Reply | None:
    """Thủ tục ĐI VÒNG (doiMaThuTuc, như content/portal-doi-ma-tthc.js của Auto Fill): trang là eform cổng
    tỉnh mang mã TTHC của thủ tục CẦU → mở lại đúng URL đó với tham số mã của thủ tục đích (phiên cổng tỉnh
    vẫn giữ). URL lấy từ client_context mà sidebar gửi kèm mọi lượt nên sidebar bản cũ cũng chạy được.
    None = trang không phải eform mang mã cầu, để luồng thường xử lý."""
    flow = proc.get("doiMaThuTuc") or {}
    if not flow or not page_url:
        return None
    try:
        parts = urlsplit(page_url)
    except ValueError:
        return None
    # Chỉ thay đúng cặp tham_số=mã_cầu; các tham số khác của eform giữ nguyên từng ký tự.
    tu, sang = f"{flow['thamSo']}={flow['tu']}", f"{flow['thamSo']}={flow['sang']}"
    segments = parts.query.split("&")
    if parts.hostname != flow["host"] or tu not in segments:
        return None
    count = int(conv.get("doi_ma_lan_thu") or 0)
    if count >= _DOI_MA_LAN_TOI_DA:
        logger.warning("doi_ma_tthc: đổi %s lần mà cổng vẫn về mã %s — dừng", count, flow["tu"])
        return Reply()
    conv["doi_ma_lan_thu"] = count + 1
    query = "&".join(sang if segment == tu else segment for segment in segments)
    r = Reply()
    r.actions = [{"type": "navigate", "url": urlunsplit(parts._replace(query=query))}]
    return r


def _missing_capability(conv: dict) -> bool:
    """Thủ tục khai `requiresCapability` mà bản extension trên máy chưa khai cờ đó."""
    need = str((get_procedure(conv.get("procedure_key") or "") or {}).get("requiresCapability") or "")
    return bool(need) and (conv.get("client_capabilities") or {}).get(need) is not True


def _start_guide_login(conv: dict) -> Reply:
    if tpm.is_active(get_procedure(conv.get("procedure_key") or ""), conv) and not tpm.supported(conv):
        # Engine cũ không điền/đính được trang nộp một trang — dẫn vào là công dân kẹt giữa chừng.
        return tpm.update_required_reply(conv)
    if _missing_capability(conv):
        # Bản cũ chưa có engine cho trang này (vd thêm người lưu trú qua modal) — dẫn vào là công dân kẹt giữa chừng.
        r = Reply(*_fmt(vi.BCA_UPDATE_REQUIRED, procedure=_proc_label(conv)))
        r.chips = [{"label": "🆕 Làm thủ tục khác", "send": "__action:new_procedure"}]
        return r
    conv["state"] = "guide_login"
    # MỐC BẮT ĐẦU HỒ SƠ. Đặt ở đây chứ không dùng conversations.created_at vì đây mới là
    # điểm "một hồ sơ mới khởi động" trong luồng: mọi đường làm thủ tục đều đi qua đây
    # (xác nhận thủ tục, hoặc chọn xong Trường hợp giải quyết), và nó chạy KỂ CẢ khi công
    # dân đã đăng nhập cổng sẵn — state chỉ được đặt, không phụ thuộc trạng thái đăng nhập.
    # Router đọc mốc này để upsert collection `dossiers` (nơi lưu bền, không TTL 24h).
    conv.setdefault("dossier_started_at", datetime.now(timezone.utc))
    # Mốc "đã nói" của chặng mở-trang/đăng-nhập — mỗi câu trạng thái chỉ nói 1 lần.
    conv["milestones"] = []
    lien_thong.reset_agency(conv)
    conv["agency_done"] = False
    # Trường hợp (cổng Bộ Công an, registry bcaCase) gắn với lượt chọn cơ quan của hồ sơ này.
    conv["bca_case"] = ""
    conv["bca_case_pending"] = False
    conv["bca_case_filling"] = False
    conv["agency_dispatched_at"] = 0
    conv["agency_no_response"] = 0
    conv["doi_ma_lan_thu"] = 0
    conv["consent"] = None  # thủ tục mới bắt đầu = xin phép lại từ đầu
    conv["owner_context"] = {}
    conv["owner_fields"] = []
    conv["authorization_match"] = {}
    conv["owner_fill_report"] = {}
    conv["owner_info_done"] = False
    conv["main_processing_started"] = False
    conv["auto_attach_after_fill"] = False
    conv["attachment_plan_started"] = False
    conv["attach_action_in_progress"] = False
    conv["attach_action_dispatch_id"] = ""
    conv["attach_action_lease_until"] = None
    conv["business_pages"] = {}
    conv["business_flow"] = {}
    conv["business_result"] = None
    conv["business_prepare_started"] = False
    conv["business_action_started"] = False
    proc = _agency_level_proc(conv, get_procedure(conv["procedure_key"]) or {})
    url = proc.get("keKhaiUrl", "")
    loc = conv.get("location") or {}
    resume_step = _page_resume_step(conv)
    if resume_step:
        # Hồ sơ đang mở sẵn: mở lại trang thủ tục là tạo hồ sơ mới. Đã qua chọn cơ quan + đăng nhập → nhờ extension đọc
        # đủ trang (page_status) để _guide_login_on_page đi tiếp đúng bước đang mở.
        conv["agency_done"] = True
        conv["needed_login"] = False
        r = Reply() if _TURN_LANG.get() == "hmong" else Reply(*_fmt(
            vi.PAGE_RESUME_GO, procedure=_proc_label(conv), step=page_resume.STEP_LABELS[resume_step]))
        r.actions = [{"type": "verify_portal_state"}]
    elif url and proc.get("bcaPortal"):
        # Hướng dẫn chọn cơ quan nói lúc trang đã hiện khối đó (_bca_portal_on_page), không nói trước ở đây.
        r = Reply(*_fmt(vi.BCA_PORTAL_OPEN, procedure=_proc_label(conv)))
        r.actions = [{"type": "navigate", "url": url}]
    elif url and proc.get("agencyDirectSubmit"):
        # Thủ tục nộp thẳng (vd 1.001194): không chọn Tỉnh/Xã, bấm chuỗi Nộp hồ sơ → Nộp trực tuyến → Nộp hồ sơ (BCA).
        r = Reply(*_fmt(vi.GUIDE_AGENCY_DIRECT, procedure=_proc_label(conv)))
        r.actions = [{"type": "navigate", "url": url}]
    elif url and proc.get("needsAgencySelect") and proc.get("agencyProvinceOnly"):
        # Cổng bộ ngành (MAE): DVCQG chỉ cần chọn TỈNH rồi Đồng ý; kết quả đầu tiên
        # "Nộp trực tuyến" là Sở chuyên ngành.
        r = Reply(*_fmt(vi.GUIDE_AGENCY_SELECT_PROVINCE, procedure=_proc_label(conv),
                        province=_agency_province(proc, loc),
                        agency=_agency_ward_display(proc, loc)))
        r.actions = [{"type": "navigate", "url": url}]
    elif url and proc.get("needsAgencySelect"):
        # Cổng React mới: bot TỰ chọn Tỉnh/Xã + Nộp trực tuyến, không hỏi xác nhận lại.
        # Sidebar mở lại trên trang mới sẽ báo page_status → BE ra lệnh tiếp.
        r = Reply(*_fmt(vi.GUIDE_AGENCY_SELECT, procedure=_proc_label(conv),
                        ward=loc.get("ward") or "(chưa chọn xã)", province=loc.get("province") or ""))
        r.actions = [{"type": "navigate", "url": url}]
    elif url and _is_enterprise(proc):
        # Cổng ĐKKD qua mạng: công dân đăng nhập rồi tự mở đăng ký trực tuyến (URL wizard mang mã phiên, không mở thẳng
        # được); tới màn Chọn loại đăng ký thì page_status → lệnh mở hồ sơ, máy điền tự chọn tiếp.
        r = Reply(*_fmt(vi.ENTERPRISE_GUIDE_LOGIN))
        r.actions = [{"type": "navigate", "url": url}]
    elif url and _is_business_flow(proc):
        # Cổng hộ kinh doanh chưa đăng nhập hiện trang chào, không có mã QR → dặn bấm nút ĐĂNG NHẬP góc trên.
        r = Reply(*_fmt(vi.HKD_GUIDE_LOGIN))
        r.actions = [{"type": "navigate", "url": url}]
    elif url:
        r = Reply(*_fmt(vi.GUIDE_LOGIN))
        r.actions = [{"type": "navigate", "url": url}]
    else:
        r = Reply(*_fmt(vi.GUIDE_LOGIN_NO_URL, procedure=_proc_label(conv)))
    r.awaiting_events = ["sso_success"]
    conv["awaiting_events"] = r.awaiting_events
    # Nạp bộ luật nhận diện nút "Gửi hồ sơ" xuống content script ngay từ đầu hồ sơ. Extension
    # bản cũ trên chợ bỏ qua action lạ (runActions là chuỗi if/else) nên gửi kèm là an toàn.
    r.actions = [*r.actions, _arm_submit_watch_action()]
    return r


def _page_resume_decline(conv: dict) -> Reply:
    """Không đi tiếp hồ sơ mở sẵn → về danh sách thủ tục trong phiên này (lúc mời đã nhớ page_resume_offered nên màn danh
    sách không mời lại đúng hồ sơ đó)."""
    conv["page_resume"] = None
    _reset_for_new_procedure(conv)
    r = Reply(*_fmt(_list_reset_tpl(conv)))
    r.cards = [_service_list_card(conv)]
    return r


def _page_resume_probe(conv: dict, state: str) -> Reply:
    """Màn danh sách thủ tục mà tab đã mở sẵn hồ sơ (công dân tự mở trên cổng sau khi bấm Bắt đầu) → mời đi tiếp như
    câu chào đầu phiên. Mỗi cặp thủ tục + bước mời một lần: công dân từ chối rồi về danh sách thì không nhắc lại."""
    if state != "greet":
        return Reply()
    hit = page_resume.target(conv, conv.get("page_seen"))
    if not hit or conv.get("page_resume_offered") == f"{hit['key']}:{hit['step']}":
        return Reply()
    return _to_confirm_procedure(conv, hit["key"])


def _page_resume_step(conv: dict) -> int | str:
    """Bước để đi tiếp khi lượt xác nhận thấy hồ sơ mở sẵn VÀ trang của chính lượt Đồng ý vẫn là hồ sơ đó (công dân có
    thể đã tự đổi bước trên cổng trong lúc chờ → lấy bước mới). Đổi nơi làm sau lượt xác nhận = không đi tiếp. Dùng một
    lần: lần mở trang sau của hồ sơ này đi luồng thường."""
    pending = conv.pop("page_resume", None)
    if not pending or pending.get("key") != conv.get("procedure_key"):
        return 0
    if pending.get("location") != dict(conv.get("location") or {}):
        return 0
    hit = page_resume.target(conv, conv.get("page_seen"))
    return hit["step"] if hit and hit["key"] == pending["key"] else 0


def dossier_has_real_work(conv: dict) -> bool:
    """Hồ sơ đã có lượt ĐIỀN hoặc ĐÍNH KÈM do trợ lý chạy — tiêu chí để một cú bấm nộp được tính.

    Bấm nộp một mình KHÔNG đủ: cán bộ mở sidebar Handfree, chọn thủ tục rồi làm bằng Auto Fill thì
    content script Handfree vẫn bắt được cú bấm → một hồ sơ "đã nộp" không có việc gì của trợ lý,
    và cùng lần nộp đó bị đếm ở cả hai kênh. `dossier_has_activity` dính lại sau lượt đầu vì bước
    "bổ sung giấy tờ" reset trace_request_id về None.
    """
    return bool(conv.get("dossier_has_activity") or conv.get("trace_request_id")
                or conv.get("attach_trace_request_id") or conv.get("attach_done"))


def submit_click_before_dossier(conv: dict, clicked_at_ms: object, sent_at_ms: object = None) -> bool:
    """Cú bấm nộp (giờ bấm thật, đã bù lệch đồng hồ máy quầy) xảy ra TRƯỚC mốc bắt đầu hồ sơ này?

    Cú bấm của hồ sơ trước trên cùng tab có thể tới trễ sau khi công dân đã chọn thủ tục mới — nhận nó là hồ
    sơ mới bị coi đã nộp ngay khi vừa mở trang (luồng tự động chuyển thẳng sang xong, không điền gì). Không có
    giờ bấm (extension cũ) hoặc chưa có mốc bắt đầu → không kết luận được, giữ cách nhận như cũ.
    """
    started = conv.get("dossier_started_at")
    if clicked_at_ms is None or not isinstance(started, datetime):
        return False
    from app.dossiers import repo as dossiers_repo
    clicked = dossiers_repo.client_clicked_at(clicked_at_ms, sent_at_ms)
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    return clicked < started


def submit_click_is_after_text(conv: dict, clicked_at_ms: object, sent_at_ms: object = None) -> bool:
    """Cú bấm (giờ bấm thật, epoch ms) xảy ra SAU mốc dò chữ "nộp thành công" đang ghi?

    Màn kết quả chỉ hiện SAU cú bấm của chính lần nộp đó, nên cú bấm cùng lần luôn sớm hơn mốc
    dò chữ. Không có giờ bấm (extension cũ) → coi là cùng lần như trước.
    `sent_at_ms` (giờ máy lúc gửi): mốc dò chữ là giờ server, giờ bấm là giờ máy quầy — bù độ lệch
    đồng hồ trước khi so (dossiers_repo.client_clicked_at).
    """
    text_at = conv.get("submit_clicked_at")
    if clicked_at_ms is None or not isinstance(text_at, datetime):
        return False
    try:
        clicked = datetime.fromtimestamp(float(clicked_at_ms) / 1000, tz=timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return False
    if sent_at_ms is not None:
        from app.dossiers import repo as dossiers_repo
        clicked = dossiers_repo.client_clicked_at(clicked_at_ms, sent_at_ms)
    if text_at.tzinfo is None:
        text_at = text_at.replace(tzinfo=timezone.utc)
    return clicked > text_at


def _record_submit_click(conv: dict, payload: dict) -> Reply:
    """Công dân vừa bấm "Gửi hồ sơ" trên cổng — CHỈ chấm mốc, không đụng hội thoại.

    Cố ý KHÔNG dùng lại event `submitted`: event đó kéo theo màn chốt "đăng xuất / nộp thêm
    hồ sơ" (_handle_done), bắn ra lúc công dân mới bấm nút là hỏng luồng.

    Không gác theo `state`. Tín hiệu này là sự thật về TRANG, độc lập với việc trợ lý đang ở
    bước nào — thiết kế cũ buộc nó vào state="done" nên mất dấu ở mọi nhánh đi chệch.

    Router lo phần ghi Mongo (handler ở đây là hàm đồng bộ). Bấm nhiều lần thì lần cuối
    thắng — đúng, vì một conversation chỉ ứng với một hồ sơ.
    """
    # Cú bấm là nguồn CHÍNH; đường dò chữ "nộp hồ sơ thành công" chỉ là lưới đỡ cho bản
    # extension cũ. Nếu mốc hiện có do đường dò chữ chấm thì nó nói về CHÍNH lần nộp này —
    # cú bấm đến sau là bấm trên trang thành công, KHÔNG phải lần nộp thứ hai. Đẩy mốc mới ở
    # đây là router thấy mốc lạ và ghi thêm một sự kiện nữa → một lần nộp đếm thành hai.
    # Chỉ nâng nhãn nguồn, giữ nguyên mốc đã ghi.
    #
    # Extension mới gửi kèm giờ bấm thật: cú bấm SAU mốc dò chữ là lần nộp khác (chứng thực tách —
    # tab gốc được ghi bằng dò chữ, rồi tab tách bấm nộp hồ sơ của nó) → phải ghi sự kiện mới.
    if conv.get("submit_clicked_at") and conv.get("submit_clicked_source") == "text" \
            and not submit_click_is_after_text(conv, payload.get("clicked_at"), payload.get("sent_at")):
        conv["submit_clicked_source"] = "click"
    else:
        conv["submit_clicked_at"] = datetime.now(timezone.utc)
        conv["submit_clicked_source"] = "click"
        conv["submit_portal_host"] = str(payload.get("host") or "")[:200]
        conv["submit_dossier_ref"] = str(payload.get("ref") or "")[:100]
        # Background extension báo CÙNG cú bấm này qua đường riêng; hai đường mang chung mã
        # để sổ hồ sơ chỉ ghi một sự kiện. Extension cũ không gửi → rỗng, ghi như cũ.
        conv["submit_click_id"] = str(payload.get("click_id") or "")[:64]
    # KHÔNG hỏi đánh giá ở cú bấm (yêu cầu 21/10/2026): phiếu chỉ hiện khi cổng đã báo nộp thành
    # công (event `submitted` → _handle_done / tpm.on_submitted). Hỏi lúc bấm thì cổng còn có thể
    # báo thiếu giấy tờ, và nút khớp nhầm ở bước giữa làm phiếu bật ra ngay sau khi đính kèm.
    return Reply()  # im lặng: không đẻ bubble, không đổi state


def _arm_submit_watch_action() -> dict:
    """Luật nhận nút nộp — khai ở registry (BE) để thêm cổng khỏi phát hành lại extension."""
    return {"type": "arm_submit_watch", "rules": portal_submit_rules()}


_VARIANT_COUNT_WORDS = {2: "hai", 3: "ba", 4: "bốn"}


def _variant_default_key(proc: dict) -> str:
    """Trường hợp mặc định = option ĐẦU trong registry (trước đây hardcode "cap_moi")."""
    options = _variant_options(proc)
    return str(options[0].get("key") or "") if options else ""


def _variant_chips(proc: dict) -> list[dict]:
    default_key = _variant_default_key(proc)
    # equalChips: các trường hợp ngang hàng, không có mặc định → mọi chip cùng màu tô đậm.
    equal = bool((proc.get("variants") or {}).get("equalChips"))
    return [
        {"label": option.get("chip") or option.get("label", ""),
         "send": f'__action:set_variant:{{"value":"{option.get("key", "")}"}}',
         "solid": equal or option.get("key") == default_key}
        for option in _variant_options(proc)
    ]


def _variant_lists(proc: dict) -> tuple[str, str]:
    """Dựng danh sách trường hợp để nhét vào câu thoại — nội dung lấy TỪ REGISTRY của thủ tục."""
    md_lines, tts_parts = [], []
    for index, option in enumerate(_variant_options(proc), start=1):
        label = str(option.get("label") or "")
        desc = str(option.get("desc") or "").strip()
        md_lines.append(f"{index}. **{label}**" + (f" — {desc}." if desc else "."))
        tts_parts.append(f"trường hợp {index}, {label}" + (f", {desc}" if desc else ""))
    return "\n".join(md_lines), "; ".join(tts_parts)


def _mae_ward_level(proc: dict) -> bool:
    """Hộp thoại cổng bộ chọn cơ quan ở CẤP XÃ (radio "Phường/Xã") thay vì Sở/Ban ngành."""
    return str(proc.get("maeAgencyLevel") or "") == "ward"


_MAE_PROVINCE_PREFIX_RE = re.compile(r"^\s*(?:tỉnh|thành phố|tp\.?)\s+", re.IGNORECASE)


def _mae_province_name(province: str) -> str:
    """Tên tỉnh bỏ tiền tố cho ô Tỉnh của hộp thoại cổng bộ: danh mục cổng bộ đổi tên chậm (vẫn "Tỉnh Bắc Ninh" khi
    tài khoản ghi "Thành phố Bắc Ninh") → engine khớp chứa theo tên trần thì ăn cả hai dạng."""
    return _MAE_PROVINCE_PREFIX_RE.sub("", province or "").strip()


def _supports_mae_ward_agency(conv: dict) -> bool:
    return (conv.get("client_capabilities") or {}).get("supportsMaeWardAgency") is True


def _supports_agency_card(conv: dict) -> bool:
    """Biết bấm "Nộp trực tuyến" ở ĐÚNG thẻ theo chữ (agencyCardIncludes) thay vì thẻ đầu."""
    return (conv.get("client_capabilities") or {}).get("supportsAgencyCard") is True


def _supports_so_agency(conv: dict) -> bool:
    """Biết gạt "Sở" rồi chọn ĐÚNG cơ quan theo tên ở ô thứ hai (soAgency) thay vì giữ Sở cổng điền sẵn."""
    return (conv.get("client_capabilities") or {}).get("supportsSoAgency") is True


def _supports_province_portal(conv: dict) -> bool:
    """Biết đi chặng cổng tỉnh (bảng "Nộp hồ sơ" + modal Thông tin chung theo tên cơ quan)."""
    return (conv.get("client_capabilities") or {}).get("supportsProvincePortal") is True


def _province_row_hint(flow_cfg: dict) -> str:
    """Dòng cần bấm "Nộp hồ sơ" trên bảng cổng tỉnh, để dặn công dân khi trợ lý không tự bấm được."""
    wanted = flow_cfg.get("rowIncludes") or ""
    if isinstance(wanted, list):
        wanted = " – ".join(str(part) for part in wanted if part)
    if wanted:
        return f"dòng có chữ “{wanted}”"
    return f"dòng thứ {int(flow_cfg.get('rowIndex') or 1)}"


def _province_portal_on_page(conv: dict, proc: dict, ctx: dict, manual_check: bool) -> Reply | None:
    """Chặng CỔNG TỈNH của thủ tục đặc thù (registry `provincePortalFlow`, cùng cấu hình content/portal-quangninh.js
    của Auto Fill): bấm "Nộp trực tuyến" ở DVCQG xong cổng ném sang dichvucong.<tỉnh>.gov.vn/nop-ho-so, ở đó còn
    bảng "Danh sách thủ tục hành chính" (một mã ra nhiều dòng đồng bằng / miền núi, hải đảo) và dialog "Đăng nhập
    bằng VNeID" riêng của cổng tỉnh. Modal "Thông tin chung" đi nhánh infoModal chung.

    None = trang không thuộc chặng này, để luồng thường xử lý.
    """
    flow_cfg = proc.get("provincePortalFlow") or {}
    if not flow_cfg:
        return None
    if ctx.get("provinceLoginDialog"):
        conv["needed_login"] = True
        if _say_once(conv, "province_login"):
            slugs = proc.get("provinceOnly") or []
            name = str((province_by_slug(slugs[0]) or {}).get("text") or "") if slugs else ""
            r = Reply(*_fmt(vi.PROVINCE_PORTAL_LOGIN, province=(name[:1].lower() + name[1:]) or "tỉnh"))
            r.actions = [{"type": "collapse_after_tts"}]
            return r
        return Reply()
    rows = int(ctx.get("provinceRows") or 0)
    # Bảng chỉ còn ở trang danh sách: modal đang mở, đã có bảng đính kèm hay stepper thì không phải chặng này.
    if not rows or ctx.get("infoModal") or ctx.get("attachmentTarget") or ctx.get("wizardStep"):
        return None
    hint = _province_row_hint(flow_cfg)
    if not _supports_province_portal(conv):
        if _say_once(conv, "province_row_manual"):
            return Reply(*_fmt(vi.PROVINCE_ROW_MANUAL, row=hint))
        return Reply()
    now = datetime.now(timezone.utc).timestamp()
    if not manual_check and now - float(conv.get("province_row_at") or 0) < _PROVINCE_ROW_GAP_SECONDS:
        return Reply()
    conv["province_row_at"] = now
    r = Reply()
    r.actions = [{"type": "pick_province_row",
                  "rowIncludes": flow_cfg.get("rowIncludes") or "",
                  "rowIndex": int(flow_cfg.get("rowIndex") or 0)}]
    return r


def _mae_ask_process(conv: dict, proc: dict) -> bool:
    """Trang "chọn nơi và loại" (cổng Bộ NN&MT): ô Trường hợp giải quyết chỉ hiện sau khi chọn Sở/xã, và thủ tục không khai
    sẵn trường hợp (variants) thì cổng để trường hợp đầu → xin engine đọc ô đó, từ 2 trường hợp thì dừng trước Đồng ý để hỏi."""
    return bool(proc.get("maeAskProcess")) and not _variant_options(proc) and not proc.get("maeNoProcess") \
        and _supports_mae_process_reread(conv)


def _variant_fill_agency_reply(conv: dict, proc: dict, loc: dict) -> Reply:
    """Lệnh FE chọn Trường hợp giải quyết (kèm Tỉnh/Sở nếu cổng có) rồi bấm Đồng ý.

    Dùng chung cho hai đường vào: page_status thấy màn đó khi đã có sẵn lựa chọn, và ngay sau
    khi công dân vừa chọn trường hợp. `agencyDeptLabel` rỗng = cổng chỉ có hộp thoại Trường hợp
    giải quyết (Bộ Xây dựng) → câu thoại không nhắc tỉnh/sở cho khỏi sai.
    """
    variant = _variant_option(proc, conv.get("procedure_variant") or _variant_default_key(proc))
    province = loc.get("province") or ""
    agency = str(proc.get("agencyDeptLabel") or "")
    variant_label = variant.get("label") or ""
    if _mae_ward_level(proc):
        # Cấp xã: không có tên Sở để đọc, và engine cũ trên chợ chỉ biết gạt radio "Sở/Ban
        # ngành" → client chưa khai cờ thì dặn chọn tay thay vì bắn lệnh nó hiểu sai cấp.
        ward = loc.get("ward") or ""
        if not _supports_mae_ward_agency(conv):
            return Reply(*_fmt(vi.MAE_AGENCY_WARD_FAILED,
                               error="bản trợ lý này chưa tự chọn được cấp xã",
                               province=province, ward=ward))
        r = Reply(*_fmt(vi.AGENCY_WARD_DIALOG_AUTOFILL_GUIDE, province=province, ward=ward))
        r.actions = [{"type": "fill_mae_agency",
                      "province": _mae_province_name(province),
                      "ward": ward,
                      "agencyLevel": "ward",
                      "agency": "",
                      "variant": "",
                      "variantMatch": "",
                      "variantAvoid": "",
                      "askProcess": _mae_ask_process(conv, proc)}]
        return r
    if agency and not _variant_options(proc):
        # Hộp thoại chỉ có Tỉnh + Sở, không có trường hợp giải quyết (Bộ Nội vụ).
        r = Reply(*_fmt(vi.AGENCY_DEPT_DIALOG_AUTOFILL_GUIDE, province=province, agency=agency))
    elif agency:
        r = Reply(*_fmt(vi.MAE_AGENCY_AUTOFILL_GUIDE, province=province, agency=agency,
                        variant_label=variant_label))
    elif variant_label:
        r = Reply(*_fmt(vi.VARIANT_DIALOG_AUTOFILL_GUIDE, variant_label=variant_label))
    else:
        # Hộp thoại Bộ Xây dựng, thủ tục không khai trường hợp: giữ lựa chọn cổng để sẵn.
        r = Reply(*_fmt(vi.MAE_DIALOG_AUTOFILL_GUIDE, choice_md="lựa chọn cổng đã điền sẵn",
                        choice_tts="lựa chọn cổng đã điền sẵn"))
    # Tỉnh mà ô đơn vị của cổng bộ không có tên Sở (maeAgencyByProvince) → chọn đơn vị cổng liệt kê; câu thoại vẫn nói Sở.
    found = find_province(_agency_province(proc, loc)) if proc.get("maeAgencyByProvince") else None
    portal_agency = str(proc["maeAgencyByProvince"].get(found["slug"]) or "") if found else ""
    r.actions = [{"type": "fill_mae_agency",
                  "province": _mae_province_name(province),
                  "agency": portal_agency or agency,
                  "variant": variant.get("key") or "",
                  "variantMatch": variant.get("portalMatch") or "",
                  "variantAvoid": variant.get("portalAvoid") or "",
                  "askProcess": _mae_ask_process(conv, proc)}]
    if proc.get("maeNoProcess"):
        # Trang chọn cơ quan không có ô "Trường hợp giải quyết" → engine khỏi chờ ô đó rồi mới bấm Đồng ý.
        r.actions[0]["noProcess"] = True
    return r


def _to_choose_variant(conv: dict) -> Reply:
    conv["state"] = "choose_variant"
    conv["awaiting_events"] = []
    proc = get_procedure(conv["procedure_key"]) or {}
    options_md, options_tts = _variant_lists(proc)
    count = len(_variant_options(proc))
    r = Reply(*_fmt(vi.CHOOSE_VARIANT, procedure=_proc_label(conv),
                    count=_VARIANT_COUNT_WORDS.get(count, str(count)),
                    options_md=options_md, options_tts=options_tts))
    r.chips = _variant_chips(proc)
    return r


def _handle_choose_variant(conv: dict, intent: Intent) -> Reply:
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    valid_keys = {o.get("key") for o in _variant_options(proc)}
    picked = ""
    if intent.kind == "action" and intent.value == "set_variant":
        picked = str(intent.payload.get("value") or "")
    elif intent.kind == "action" and intent.value.startswith("variant_"):
        # LLM state_action: variant_cap_moi / variant_cap_lai (câu nói tự do).
        picked = intent.value[len("variant_"):]
    if picked in valid_keys:
        conv["procedure_variant"] = picked
        # Câu hỏi này chỉ bật khi ĐANG đứng ở màn chọn trường hợp → chọn xong là điền ngay tại
        # chỗ, KHÔNG điều hướng lại. Đánh dấu mốc để page_status kế tiếp không bắn lệnh lần hai.
        conv["state"] = "guide_login"
        _say_once(conv, "mae_agency_fill")
        return _variant_fill_agency_reply(conv, proc, conv.get("location") or {})
    if intent.kind == "deny":
        conv["state"] = "greet"
        conv["procedure_key"] = None
        conv["procedure_variant"] = ""
        r = Reply(*_fmt(_list_reset_tpl(conv)))
        r.cards = [_service_list_card(conv)]
        return r
    options_md, options_tts = _variant_lists(proc)
    r = Reply(*_fmt(vi.CHOOSE_VARIANT_REMIND, options_md=options_md, options_tts=options_tts))
    r.chips = _variant_chips(proc)
    return r


def _apply_spoken_place(conv: dict, payload: dict) -> Reply:
    """Agent nơi làm đã lấy ra tỉnh/xã/đối tượng → áp như chọn trên card rồi hỏi xác nhận lại.

    Lượt NÓI nên dựng bong bóng mới và đọc lên (khác lượt chỉnh dropdown: sửa tại chỗ, im lặng).
    """
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    changed = False
    subject = str(payload.get("subject") or "")
    if subject and subject in {str(o.get("key") or "") for o in execution_subject_options(proc)}:
        conv["execution_subject"] = subject
        changed = True
    # "Làm ở Sở" / "chuyển sang làm ở phường" (thẻ có lựa chọn "Phường/ Xã | Sở") → đổi như bấm ô tròn trên thẻ.
    level = str(payload.get("agency_level") or "")
    if level in ("so", "xa") and _agency_so_level(conv, proc):
        conv["agency_so_toggle"] = level
        changed = True
    loc = dict(conv.get("location") or {})
    slug = str(payload.get("province_slug") or loc.get("province_slug")
               or _account_province_slug(conv))
    ward = str(payload.get("ward") or "")
    if payload.get("province_slug") or ward:
        prov = province_by_slug(slug) or {}
        # Đổi tỉnh mà chưa nêu xã → bỏ xã cũ (thuộc tỉnh cũ), câu xác nhận sẽ hỏi "(chưa chọn xã)".
        keep_ward = "" if payload.get("province_slug") else loc.get("ward", "")
        conv["location"] = {"province": prov.get("text", loc.get("province", "")),
                            "province_slug": slug, "ward": ward or keep_ward}
        changed = True
    candidates = [str(w) for w in payload.get("ward_candidates") or [] if str(w)]
    if candidates:
        r = Reply(*_fmt(vi.PLACE_WARD_UNCLEAR,
                        options_md="\n".join(f"- **{w}**" for w in candidates),
                        options_tts=" hay ".join(candidates)))
        r.chips = [{"label": w, "send": "__action:set_location:" + json.dumps(
            {"province_slug": slug, "ward": w}, ensure_ascii=False)} for w in candidates]
        return r
    if not changed or (payload.get("ward_unnamed") and not ward):
        # "Làm ở phường khác" mà chưa nói tên → hỏi tên phường/xã (thẻ đã gạt ô nếu có), đừng báo "chưa nghe rõ".
        r = Reply(*_fmt(vi.PLACE_ASK_WARD if payload.get("ward_unnamed") else vi.PLACE_NOT_HEARD))
        r.cards = [_location_card(conv)]
        return r
    return _to_confirm_procedure(conv, conv["procedure_key"])
# ── Hộp thoại "Chọn trường hợp giải quyết" ĐỌC TỪ CỔNG (luồng chung Bộ Xây dựng) ──
# Extension mở từng ô của hộp thoại, đọc danh sách lựa chọn rồi gửi kèm page_status
# (maeDialogOptions). Ô có từ 2 lựa chọn mới hỏi công dân; lựa chọn đi xuống FE dưới dạng NHÃN
# nguyên văn (agencyExact/processExact) nên không phải khai trước cho từng thủ tục, từng tỉnh.
# Cổng Quảng Trị 1.013949 có ~44 trường hợp; ô đơn vị cấp xã Lâm Đồng 124 UBND phường/xã — chặn thấp là mất lựa chọn cuối
# danh sách, xã của tài khoản không còn để khớp (extension portal-mae.js cùng mức).
_MAE_DIALOG_MAX_OPTIONS = 200
# Nhãn trường hợp của cổng Bộ Xây dựng rất dài (>200 ký tự) — cắt ngắn là FE không khớp được nữa.
_MAE_DIALOG_MAX_LABEL = 600
# (key trong maeDialogOptions, tiêu đề nhóm trên thẻ, cụm đọc trong câu hỏi)
# Ô "Chi nhánh tiếp nhận hồ sơ" (receivingBranch) chỉ có ở một số Sở trên cổng Bộ Y tế, bắt buộc, cổng để trống → phải chọn
# trước khi bấm Đồng ý (một chi nhánh thì tự chọn, nhiều thì hỏi như hai ô kia).
# Ô "Cấp thực hiện" (agencyLevel, cổng iGate tỉnh Khánh Hòa…) đứng TRƯỚC ô đơn vị: ô đơn vị chỉ hiện sau khi chọn cấp, nên
# lượt đọc đầu chỉ thấy ô cấp; chọn cấp xong engine đọc lại ô đơn vị (mae_dialog_reread).
_MAE_DIALOG_GROUPS = (
    ("level", "Cấp thực hiện", "cấp thực hiện"),
    ("agency", "Nơi xử lý", "nơi xử lý"),
    ("branch", "Chi nhánh tiếp nhận hồ sơ", "chi nhánh tiếp nhận hồ sơ"),
    ("process", "Trường hợp – thời gian giải quyết", "trường hợp giải quyết"),
)
_MAE_TEST_OPTION_RE = re.compile(r"(?:^|[^a-z0-9])(?:test|kiem thu)(?:$|[^a-z0-9])")
_MAE_DIALOG_DURATION_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(ngày làm việc|ngày|giờ|tháng)",
                                     re.IGNORECASE)


def _supports_mae_dialog_choice(conv: dict) -> bool:
    return (conv.get("client_capabilities") or {}).get("supportsMaeDialogChoice") is True


def _mae_dialog_choice_on(conv: dict, proc: dict) -> bool:
    return bool((proc.get("maeDialogChoice") or {}).get("enabled")) and _supports_mae_dialog_choice(conv)


def _mae_dialog_text(value: object) -> str:
    return " ".join(str(value or "").split())[:_MAE_DIALOG_MAX_LABEL]


def _clean_mae_dialog_options(raw: object) -> dict:
    """Chuẩn hoá dữ liệu FE gửi lên: bỏ trùng/rỗng, chặn số lượng và độ dài."""
    out: dict = {}
    if not isinstance(raw, dict):
        return out
    for key, _title, _ask in _MAE_DIALOG_GROUPS:
        group = raw.get(key)
        if not isinstance(group, dict):
            continue
        labels, seen = [], set()
        for option in list(group.get("options") or [])[:_MAE_DIALOG_MAX_OPTIONS]:
            label = _mae_dialog_text(option.get("label") if isinstance(option, dict) else option)
            if label and fold(label) not in seen:
                seen.add(fold(label))
                labels.append(label)
        # Dòng thử của cổng (Sở Y tế Hà Nội "1.012289-3b-test", Bộ Xây dựng "Đơn vị kiểm thử") không phải lựa chọn thật
        # → không đưa ra hỏi.
        labels = [label for label in labels if not _MAE_TEST_OPTION_RE.search(fold(label))] or labels
        if labels:
            out[key] = {"options": labels, "current": _mae_dialog_text(group.get("current"))}
    return out


def _narrow_mae_branch(options: dict, loc: dict) -> dict:
    """Ô "Chi nhánh tiếp nhận hồ sơ" (Sở Y tế Hà Nội: ~23 "Điểm Hỗ trợ dịch vụ công số <tên phường>") → chi nhánh mang
    đúng tên phường/xã của tài khoản thì chọn luôn, khỏi hỏi. Không khớp đúng một chi nhánh → giữ nguyên, hỏi công dân."""
    group = options.get("branch") or {}
    ward = re.sub(r"^(phuong|xa|dac khu|thi tran)\s+", "", fold(loc.get("ward") or "")).strip()
    if not group or not ward:
        return options
    kept = [label for label in group["options"] if re.search(rf"(?:^|\s){re.escape(ward)}$", fold(label))]
    if len(kept) != 1:
        return options
    return {**options, "branch": {"options": kept, "current": kept[0]}}


def _narrow_mae_process(options: dict, proc: dict) -> dict:
    """Thủ tục tách theo nhánh (vd sửa chữa, cải tạo: nhà ở riêng lẻ / công trình) dùng CHUNG hộp
    thoại cổng → chỉ giữ các trường hợp của nhánh card đã chọn (`maeDialogChoice.processMatch` /
    `processAvoid`, cụm đã fold dấu). Còn đúng một trường hợp thì tự chọn, khỏi hỏi lại. Lọc ra rỗng
    (cổng đổi nhãn) → giữ nguyên danh sách, hỏi công dân như cũ."""
    choice = proc.get("maeDialogChoice") or {}
    match, avoid = fold(choice.get("processMatch") or ""), fold(choice.get("processAvoid") or "")
    group = options.get("process") or {}
    if not group or not (match or avoid):
        return options
    kept = [label for label in group["options"]
            if (not match or match in fold(label)) and (not avoid or avoid not in fold(label))]
    if not kept:
        return options
    # Lựa chọn cổng để sẵn thuộc nhánh kia thì không được coi là trường hợp đang áp (case_pipeline_options đọc nó).
    current = group.get("current") or ""
    if fold(current) not in {fold(label) for label in kept}:
        current = kept[0]
    return {**options, "process": {"options": kept, "current": current}}


def _narrow_mae_level(options: dict, proc: dict) -> dict:
    """Ô "Cấp thực hiện": thủ tục khai `maeDialogChoice.levelMatch` (từ đã fold dấu, vd "xa") khi chỉ một cấp có đơn vị trên
    cổng (Khánh Hòa 1.115148: "Cấp Tỉnh" không có đơn vị nào) → giữ đúng cấp đó, khỏi hỏi. Không khớp đúng một lựa chọn
    (cổng đổi nhãn) → giữ nguyên, hỏi công dân. Thủ tục không khai mà cổng đã chọn sẵn một cấp → giữ cấp đó như trước khi
    extension biết đọc ô này."""
    match = fold((proc.get("maeDialogChoice") or {}).get("levelMatch") or "")
    group = options.get("level") or {}
    if not group:
        return options
    if not match:
        current = group.get("current") or ""
        return {**options, "level": {"options": [current], "current": current}} if current else options
    kept = [label for label in group["options"] if re.search(rf"(?:^|[^a-z0-9]){re.escape(match)}(?:$|[^a-z0-9])",
                                                                 fold(label))]
    if len(kept) != 1:
        return options
    return {**options, "level": {"options": kept, "current": kept[0]}}


def _narrow_mae_agency(options: dict, proc: dict, loc: dict) -> dict:
    """Thủ tục chốt thẻ "Nộp trực tuyến" theo XÃ (agencyCardIncludesByWard, vd Khánh Hòa: Chi nhánh VPĐK đất đai theo xã):
    ô "Đơn vị thực hiện" của trang chọn trường hợp mà liệt kê nhiều chi nhánh thì chỉ giữ chi nhánh của xã tài khoản — đã
    chọn ở DVCQG, khỏi hỏi lại. Không lựa chọn nào khớp (cổng ghi tên khác) → giữ nguyên, hỏi công dân như cũ."""
    group = options.get("agency") or {}
    # Thủ tục gạt "Sở" chọn cơ quan theo tỉnh (agencySoByProvince, vd 8 thủ tục đất đai Khánh Hòa chuyển về Sở NN&MT
    # 07/12/2026) cũng chốt theo thẻ đã bấm: giữ đơn vị mang tên Sở đó nếu ô có, không có thì hỏi công dân.
    by_card = proc.get("agencyCardIncludesByWard") or proc.get("agencySoByProvince")
    card = fold(_agency_card(proc, loc)) if by_card else ""
    if not group:
        return options
    ward = fold(loc.get("ward") or "")
    if card:
        kept = [label for label in group["options"] if card in fold(label)]
    elif (proc.get("maeDialogChoice") or {}).get("agencyByWard") and ward:
        # Đơn vị theo cấp xã ("UBND phường Nha Trang") → giữ đơn vị mang ĐỦ tên phường/xã của tài khoản (kèm tiền tố, để
        # "phường Nha Trang" không ăn "phường Bắc Nha Trang"); không đúng một đơn vị thì hỏi công dân. Không tin giá trị cổng
        # để sẵn: Lâm Đồng tự điền đơn vị ĐẦU danh sách, không phải xã của hồ sơ.
        kept = [label for label in group["options"] if fold(label) == ward or fold(label).endswith(" " + ward)]
        if len(kept) != 1:
            kept = []
    elif len(group["options"]) > 1 and not group.get("current"):
        # Cổng để TRỐNG ô đơn vị và liệt kê Sở của nhiều tỉnh (Bộ Xây dựng: ~30 đơn vị) → giữ đơn vị mang tên tỉnh của tài
        # khoản. Cổng đã chọn sẵn một đơn vị thì giữ nguyên (thủ tục cấp xã: cổng chọn sẵn UBND xã, đừng đổi sang Sở).
        province = re.sub(r"^(tinh|thanh pho)\s+", "", fold(loc.get("province") or "")).strip()
        kept = [label for label in group["options"]
                if province and re.search(rf"(?:^|\s){re.escape(province)}(?:$|\s)", fold(label))]
    else:
        kept = []
    if not kept:
        return options
    current = group.get("current") or ""
    if fold(current) not in {fold(label) for label in kept}:
        current = kept[0]
    return {**options, "agency": {"options": kept, "current": current}}


def _mae_dialog_pending(options: dict) -> list[str]:
    """Các ô cần hỏi công dân: chỉ ô có từ 2 lựa chọn."""
    return [key for key, _t, _a in _MAE_DIALOG_GROUPS
            if len((options.get(key) or {}).get("options") or []) > 1]


def _mae_dialog_duration(label: str) -> str:
    match = _MAE_DIALOG_DURATION_RE.search(label or "")
    return f"{match.group(1)} {match.group(2).lower()}" if match else ""


def _mae_dialog_index(conv: dict, key: str) -> int:
    """Lựa chọn đang áp cho một ô: công dân đã chọn > giá trị cổng đang để > lựa chọn đầu."""
    group = (conv.get("mae_dialog_options") or {}).get(key) or {}
    labels = group.get("options") or []
    # Hộp thoại mở lại có thể đổi thứ tự lựa chọn → ưu tiên khớp theo NHÃN đã chốt.
    picked_label = fold((conv.get("mae_dialog_choice_labels") or {}).get(key) or "")
    for index, label in enumerate(labels):
        if picked_label and fold(label) == picked_label:
            return index
    picked = (conv.get("mae_dialog_choice") or {}).get(key)
    if isinstance(picked, int) and 0 <= picked < len(labels):
        return picked
    current = fold(group.get("current") or "")
    for index, label in enumerate(labels):
        if current and fold(label) == current:
            return index
    return 0


def _mae_dialog_label(conv: dict, key: str) -> str:
    labels = ((conv.get("mae_dialog_options") or {}).get(key) or {}).get("options") or []
    return labels[_mae_dialog_index(conv, key)] if labels else ""


def _mae_dialog_questions(pending: list[str]) -> str:
    return " và ".join(ask for key, _t, ask in _MAE_DIALOG_GROUPS if key in pending)


# Trường hợp giải quyết ghép từ vài ý (vd 1.013949 Quảng Trị: 8 loại hồ sơ × cách nộp tiền × miền núi hay không ≈ 44 nhãn dài
# >200 ký tự) → thủ tục khai `maeDialogChoice.facets`: thẻ hỏi từng ý bằng chữ ngắn, BE ghép các ý thành ĐÚNG nhãn nguyên văn
# của cổng (processExact vẫn là nhãn cổng). Mỗi lựa chọn của một ý khai `all` (mọi cụm phải có), `any` (có ít nhất một cụm),
# `none` (không được có) — cụm đã fold dấu. Có nhãn cổng không xếp được vào đúng MỘT lựa chọn của mọi ý (cổng đổi chữ) → bỏ
# facets, hiện danh sách nguyên văn như cũ.
def _mae_facet_hit(option: dict, text: str) -> bool:
    return (all(fold(s) in text for s in option.get("all") or ())
            and (not option.get("any") or any(fold(s) in text for s in option["any"]))
            and not any(fold(s) in text for s in option.get("none") or ()))


def _mae_facet_pick(facet: dict, label: str) -> int | None:
    text = fold(label)
    hits = [i for i, option in enumerate(facet.get("options") or []) if _mae_facet_hit(option, text)]
    return hits[0] if len(hits) == 1 else None


def _mae_process_facets(conv: dict) -> list[dict]:
    """Các ý của ô Trường hợp giải quyết (rỗng = hỏi danh sách nguyên văn)."""
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    facets = [f for f in (proc.get("maeDialogChoice") or {}).get("facets") or [] if f.get("key") and f.get("options")]
    labels = ((conv.get("mae_dialog_options") or {}).get("process") or {}).get("options") or []
    if not facets or len(labels) < 2:
        return []
    if any(_mae_facet_pick(facet, label) is None for label in labels for facet in facets):
        return []
    return facets


def _mae_facet_label_index(conv: dict, facets: list[dict], picks: dict) -> int | None:
    """Nhãn cổng khớp đúng tổ hợp ý đã chọn; None = cổng không có trường hợp ghép như vậy."""
    labels = ((conv.get("mae_dialog_options") or {}).get("process") or {}).get("options") or []
    want = [picks.get(facet["key"]) for facet in facets]
    for index, label in enumerate(labels):
        if [_mae_facet_pick(facet, label) for facet in facets] == want:
            return index
    return None


def _mae_facet_short(facets: list[dict], label: str) -> str:
    return " · ".join(facet["options"][_mae_facet_pick(facet, label)]["label"] for facet in facets)


def _mae_facet_groups(conv: dict, facets: list[dict]) -> list[dict]:
    current = _mae_dialog_label(conv, "process")
    return [{
        "key": facet["key"],
        "label": facet.get("label") or "",
        "selected": _mae_facet_pick(facet, current) or 0,
        "options": [{"label": option.get("label") or "", "desc": option.get("desc") or ""}
                    for option in facet["options"]],
    } for facet in facets]


def _mae_dialog_card(conv: dict) -> dict:
    options = conv.get("mae_dialog_options") or {}
    facets = _mae_process_facets(conv)
    groups = []
    for key, title, _ask in _MAE_DIALOG_GROUPS:
        if key not in _mae_dialog_pending(options):
            continue
        if key == "process" and facets:
            groups.extend(_mae_facet_groups(conv, facets))
            continue
        groups.append({
            "key": key,
            "label": title,
            "selected": _mae_dialog_index(conv, key),
            "options": [
                {"label": label, "desc": _mae_dialog_duration(label) if key == "process" else ""}
                for label in options[key]["options"]
            ],
        })
    return {"kind": "mae_dialog_choice", "groups": groups, "submitLabel": "Xác nhận"}


_MAE_SHORT_MAX_WORDS = 12
_MAE_SPEAK_MAX_AGENCIES = 5


def _mae_dialog_short_labels(labels: list[str]) -> list[str]:
    """Tên gọn của từng lựa chọn để nói / liệt kê (thẻ vẫn hiện nguyên văn): bỏ phần trong ngoặc (thời gian, danh
    sách loại công trình…), phần mở đầu và phần đuôi giống hệt nhau của mọi lựa chọn ("Cấp giấy phép xây dựng mới đối
    với" ở đầu; "- Cấp điều chỉnh giấy phép xây dựng đối với công trình cấp III, cấp IV" ở đuôi)."""
    bare = [re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", label)).strip(" ,.;-–") for label in labels]
    words = [b.split() for b in bare]
    common = tail = 0
    if len(words) > 1:
        while all(len(w) > common + 1 and w[common].lower() == words[0][common].lower() for w in words):
            common += 1
        while all(len(w) > common + tail + 1 and w[-1 - tail].lower() == words[0][-1 - tail].lower() for w in words):
            tail += 1
    short = [" ".join(w[common:len(w) - tail][:_MAE_SHORT_MAX_WORDS]).strip(" ,.;-–") for w in words]
    short = [s or b or label for s, b, label in zip(short, bare, labels)]
    if len({fold(s) for s in short}) == len(short):
        return short
    # Phần ngoài ngoặc giống hệt nhau, chỗ khác nằm TRONG ngoặc (thẩm định BCNCKT: "(35 ngày - Dự án Nhóm A) Thẩm định
    # Báo cáo …" chỉ khác nhóm dự án) → bỏ phần chung còn sót đúng chữ cuối ("chỉnh · chỉnh · chỉnh"). Lấy chữ trong
    # ngoặc bỏ thời gian ("Dự án Nhóm A"); bỏ thời gian mà vẫn trùng thì giữ cả thời gian.
    inner = [" ".join(re.findall(r"\(([^)]*)\)", label)) for label in labels]
    for notes in ([_MAE_DIALOG_DURATION_RE.sub(" ", text) for text in inner], inner):
        notes = [" ".join(text.split()[:_MAE_SHORT_MAX_WORDS]).strip(" ,.;-–") for text in notes]
        if all(notes) and len({fold(n) for n in notes}) == len(notes):
            return notes
    return short


def _mae_dialog_lists(conv: dict) -> tuple[str, str]:
    """Một dòng ngắn mỗi ô: tên gọn các lựa chọn; nguyên văn dài (kèm thời gian) nằm trên thẻ bên dưới."""
    options = conv.get("mae_dialog_options") or {}
    facets = _mae_process_facets(conv)
    md_lines, tts_parts = [], []
    for key, title, ask in _MAE_DIALOG_GROUPS:
        if key not in _mae_dialog_pending(options):
            continue
        if key == "process" and facets:
            # Vài chục nhãn dài không liệt kê trong bong bóng: nêu các ý cần chọn, lựa chọn nằm trên thẻ.
            names = [str(facet.get("label") or "") for facet in facets]
            md_lines.append(f"**{title}:** cổng có {len(options[key]['options'])} trường hợp, công dân chọn lần lượt "
                            + ", ".join(f"**{name}**" for name in names) + ".")
            tts_parts.append(f"{ask} có {len(options[key]['options'])} lựa chọn, công dân chọn lần lượt "
                             + ", ".join(name.lower() for name in names))
            continue
        count = len(options[key]["options"])
        if key == "branch" or (key == "agency" and count > _MAE_SPEAK_MAX_AGENCIES):
            # Chi nhánh (Hà Nội 23 điểm) / đơn vị của nhiều tỉnh (Bộ Xây dựng ~30) → nói chung số lựa chọn, tên trên thẻ.
            md_lines.append(f"**{title}:** cổng có {count} lựa chọn, công dân chọn trên thẻ bên dưới.")
            tts_parts.append(f"{ask} có {count} lựa chọn, công dân chọn trên thẻ")
            continue
        short = _mae_dialog_short_labels(options[key]["options"])
        md_lines.append(f"**{title}:** " + " · ".join(f"**{label}**" for label in short))
        tts_parts.append(f"{ask} có {len(short)} lựa chọn: " + ", hoặc ".join(short))
    return "\n\n".join(md_lines), ". ".join(tts_parts)


def _to_choose_mae_dialog(conv: dict) -> Reply:
    conv["state"] = "choose_mae_dialog"
    conv["awaiting_events"] = []
    pending = _mae_dialog_pending(conv.get("mae_dialog_options") or {})
    options_md, options_tts = _mae_dialog_lists(conv)
    template = vi.CHOOSE_MAE_DIALOG_FACETS if _mae_process_facets(conv) else vi.CHOOSE_MAE_DIALOG
    r = Reply(*_fmt(template, procedure=_proc_label(conv),
                    questions=_mae_dialog_questions(pending),
                    options_md=options_md, options_tts=options_tts))
    r.cards = [_mae_dialog_card(conv)]
    return r


def _mae_dialog_fill_reply(conv: dict) -> Reply:
    """Lệnh FE chọn ĐÚNG nhãn đã chốt ở hai ô rồi bấm Đồng ý."""
    level = _mae_dialog_label(conv, "level")
    agency = _mae_dialog_label(conv, "agency")
    branch = _mae_dialog_label(conv, "branch")
    process = _mae_dialog_label(conv, "process")
    labels = ((conv.get("mae_dialog_options") or {}).get("process") or {}).get("options") or []
    # Câu nói tên gọn của trường hợp (nhãn cổng rất dài); FE vẫn chọn đúng NHÃN NGUYÊN VĂN (processExact).
    facets = _mae_process_facets(conv)
    process_short = (_mae_facet_short(facets, process) if facets and process
                     else dict(zip(labels, _mae_dialog_short_labels(labels))).get(process, process))
    parts_md, parts_tts = [], []
    if level:
        parts_md.append(f"cấp thực hiện **{level}**")
        parts_tts.append(f"cấp thực hiện {level}")
    if agency:
        parts_md.append(f"nơi xử lý **{agency}**")
        parts_tts.append(f"nơi xử lý {agency}")
    if branch:
        parts_md.append(f"chi nhánh **{branch}**")
        parts_tts.append(f"chi nhánh {branch}")
    if process:
        parts_md.append(f"trường hợp **{process_short}**")
        parts_tts.append(f"trường hợp {process_short}")
    r = Reply(*_fmt(vi.MAE_DIALOG_AUTOFILL_GUIDE,
                    choice_md=", ".join(parts_md) or "lựa chọn cổng đã điền sẵn",
                    choice_tts=", ".join(parts_tts) or "lựa chọn cổng đã điền sẵn"))
    r.actions = [{"type": "fill_mae_agency",
                  "province": "",
                  "agency": "",
                  "variant": "",
                  "variantMatch": "",
                  "variantAvoid": "",
                  # Có ô "Cấp thực hiện": chọn cấp TRƯỚC, ô đơn vị mới hiện. Extension cũ không đọc ô này nên BE không
                  # bao giờ có nhãn cấp để gửi cho nó.
                  "levelExact": level,
                  "agencyExact": agency,
                  "branchExact": branch,
                  "processExact": process,
                  # Lúc đọc trang chưa có ô Trường hợp giải quyết (cổng chỉ hiện sau khi chọn đơn vị) → engine chọn đơn vị
                  # xong mà ô hiện ra từ 2 trường hợp thì KHÔNG bấm Đồng ý, gửi lại lựa chọn (mae_dialog_reread).
                  "askProcess": not process and _supports_mae_process_reread(conv)}]
    proc = _agency_level_proc(conv, get_procedure(conv.get("procedure_key") or "") or {})
    if _mae_ask_process(conv, proc) and not _mae_dialog_choice_on(conv, proc):
        # Trang "chọn nơi và loại" (Bộ NN&MT): engine đi lại Tỉnh → Sở/xã như lượt đầu rồi chọn đúng trường hợp đã chốt.
        base = next(iter(_variant_fill_agency_reply(conv, proc, conv.get("location") or {}).actions), None)
        if base:
            r.actions = [{**base, "processExact": process, "askProcess": not process}]
    return r


def _supports_mae_process_reread(conv: dict) -> bool:
    return (conv.get("client_capabilities") or {}).get("supportsMaeProcessReread") is True


def _mae_dialog_reread(conv: dict, proc: dict, raw: object) -> Reply:
    """Engine đã chọn đơn vị (+ chi nhánh) thì ô Trường hợp giải quyết mới hiện, có từ 2 trường hợp mà công dân chưa chọn →
    engine dừng trước Đồng ý và gửi lại lựa chọn đọc từ cổng. Giữ đơn vị/chi nhánh đã chốt, lọc trường hợp theo nhánh của
    thẻ (sửa chữa: nhà ở riêng lẻ / công trình) rồi hỏi; còn một trường hợp thì chọn luôn."""
    loc = conv.get("location") or {}
    kept = {key: _mae_dialog_label(conv, key) for key in ("level", "agency", "branch")}
    options = _narrow_mae_agency(_narrow_mae_process(_clean_mae_dialog_options(raw), proc), proc, loc)
    for key, label in kept.items():
        if label:
            options[key] = {"options": [label], "current": label}
    if not (options.get("process") or {}).get("options"):
        options.pop("process", None)
    conv["mae_dialog_options"] = _narrow_mae_branch(options, loc)
    conv["mae_dialog_choice"] = {}
    conv["mae_dialog_choice_labels"] = {key: label for key, label in kept.items() if label}
    if _mae_dialog_pending(conv["mae_dialog_options"]):
        return _to_choose_mae_dialog(conv)
    r = _mae_dialog_fill_reply(conv)
    for action in r.actions:
        action["askProcess"] = False  # đã đọc ô trường hợp — chọn đúng nhãn rồi bấm Đồng ý, không hỏi vòng nữa
    return r


def _mae_dialog_on_page(conv: dict, ctx: dict, proc: dict | None = None) -> Reply | None:
    """Hộp thoại đang mở và FE đã đọc được lựa chọn → hỏi hoặc tự chọn. None = để đường cũ lo."""
    options = _narrow_mae_agency(_narrow_mae_process(_clean_mae_dialog_options(ctx.get("maeDialogOptions")), proc or {}),
                                 proc or {}, conv.get("location") or {})
    options = _narrow_mae_level(options, proc or {})
    options = _narrow_mae_branch(options, conv.get("location") or {})
    if not options:
        return None
    if "mae_agency_fill" in (conv.get("milestones") or []):
        # Đã bấm Đồng ý cho lần mở hộp thoại này → page_status đến muộn không được hỏi lại.
        return Reply()
    conv["mae_dialog_options"] = options
    if _mae_dialog_pending(options) and not conv.get("mae_dialog_choice"):
        return _to_choose_mae_dialog(conv)
    if _say_once(conv, "mae_agency_fill"):
        return _mae_dialog_fill_reply(conv)
    return Reply()


# Các bước SAU khi đã qua hộp thoại: cổng có thể mở lại hộp thoại (công dân bấm quay lại, tải lại
# trang, cổng tự đưa về trang chọn) — lúc đó phải chọn lại đúng lựa chọn đã chốt và bấm Đồng ý.
_MAE_DIALOG_REFILL_STATES = (
    "consent", "ask_doc_method", "qr_waiting", "collecting_docs", "choosing_attach_mode",
    "filling", "reviewing", "attaching", "done",
)


def _mae_dialog_reappeared(conv: dict, proc: dict, ctx: dict) -> Reply | None:
    """page_status của thủ tục có hộp thoại chọn nơi/trường hợp. None = để luồng thường xử lý."""
    milestones = conv.setdefault("milestones", [])
    if not ctx.get("maeAgencyBlock"):
        # Đã sang trang kê khai → hộp thoại lần sau mở lại thì được điền lại (bỏ mốc "đã điền").
        if (ctx.get("wizardStep") or ctx.get("formKind")) and "mae_agency_fill" in milestones:
            milestones.remove("mae_agency_fill")
        return None
    if conv.get("state") not in _MAE_DIALOG_REFILL_STATES:
        return None
    if not _say_once(conv, "mae_agency_fill"):
        return Reply()
    if _mae_dialog_choice_on(conv, proc):
        options = _narrow_mae_agency(_narrow_mae_process(_clean_mae_dialog_options(ctx.get("maeDialogOptions")), proc),
                                     proc, conv.get("location") or {})
        options = _narrow_mae_branch(_narrow_mae_level(options, proc), conv.get("location") or {})
        if options:
            conv["mae_dialog_options"] = options
            if _mae_dialog_pending(options) and not conv.get("mae_dialog_choice"):
                return _to_choose_mae_dialog(conv)
            return _mae_dialog_fill_reply(conv)
    return _variant_fill_agency_reply(conv, proc, conv.get("location") or {})


def _handle_choose_mae_dialog(conv: dict, intent: Intent) -> Reply:
    if intent.kind == "event" and intent.value == "page_status":
        if intent.payload.get("maeAgencyBlock"):
            return Reply()  # hộp thoại còn mở → chờ công dân chọn trên thẻ
        # Công dân tự bấm Đồng ý trên cổng (hộp thoại đã đóng) → dẫn đường tiếp như thường.
        conv["state"] = "guide_login"
        _say_once(conv, "mae_agency_fill")
        return _handle_guide_login(conv, intent)
    if intent.kind == "deny":
        conv["state"] = "greet"
        conv["procedure_key"] = None
        conv["procedure_variant"] = ""
        conv["mae_dialog_options"] = {}
        conv["mae_dialog_choice"] = {}
        conv["mae_dialog_choice_labels"] = {}
        r = Reply(*_fmt(_list_reset_tpl(conv)))
        r.cards = [_service_list_card(conv)]
        return r
    options = conv.get("mae_dialog_options") or {}
    pending = _mae_dialog_pending(options)
    facets = _mae_process_facets(conv) if "process" in pending else []
    picks: dict = {}
    if intent.kind == "action" and intent.value == "set_mae_dialog":
        if facets:
            facet_picks: dict = {}
            for facet in facets:
                try:
                    index = int(intent.payload.get(facet["key"]))
                except (TypeError, ValueError):
                    continue
                if 0 <= index < len(facet["options"]):
                    facet_picks[facet["key"]] = index
            if len(facet_picks) == len(facets):
                index = _mae_facet_label_index(conv, facets, facet_picks)
                if index is None:
                    r = Reply(*_fmt(vi.MAE_DIALOG_FACETS_NO_MATCH, choice=" · ".join(
                        facet["options"][facet_picks[facet["key"]]]["label"] for facet in facets)))
                    r.cards = [_mae_dialog_card(conv)]
                    return r
                picks["process"] = index
        for key in pending:
            if key == "process" and facets:
                continue
            try:
                index = int(intent.payload.get(key))
            except (TypeError, ValueError):
                continue
            if 0 <= index < len(options[key]["options"]):
                picks[key] = index
    elif intent.kind == "action" and intent.value.startswith("mae_pick_") and len(pending) == 1 and not facets:
        # Nói "số 2", "cái thứ hai"… chỉ rõ nghĩa khi đang hỏi đúng MỘT ô.
        try:
            index = int(intent.value[len("mae_pick_"):]) - 1
        except ValueError:
            index = -1
        if 0 <= index < len(options[pending[0]]["options"]):
            picks[pending[0]] = index
    if pending and set(picks) == set(pending):
        conv["mae_dialog_choice"] = picks
        conv["mae_dialog_choice_labels"] = {key: options[key]["options"][index]
                                            for key, index in picks.items()}
        conv["state"] = "guide_login"
        _say_once(conv, "mae_agency_fill")
        return _mae_dialog_fill_reply(conv)
    r = Reply(*_fmt(vi.CHOOSE_MAE_DIALOG_REMIND, questions=_mae_dialog_questions(pending)))
    r.cards = [_mae_dialog_card(conv)]
    return r


def _handle_confirm_procedure(conv: dict, intent: Intent) -> Reply:
    if intent.kind == "action" and intent.value == "set_place":
        return _apply_spoken_place(conv, intent.payload or {})
    if intent.kind == "unknown" and (intent.payload or {}).get("free_text"):
        return not_understood_reply(conv)
    if intent.kind == "confirm" or (intent.kind == "action" and intent.value == "goto_login"):
        # "Trường hợp giải quyết" KHÔNG hỏi ở đây nữa: hỏi đúng lúc công dân tới màn đó trên
        # cổng (xem nhánh maeAgencyBlock trong _guide_login_on_page). Hỏi từ đầu khiến công dân
        # phải chọn khi chưa thấy màn hình, và ai tự bấm sang trang kê khai vẫn bị hỏi thừa.
        return _start_guide_login(conv)
    if intent.kind == "deny":
        conv["state"] = "greet"
        conv["procedure_key"] = None
        r = Reply(*_fmt(_list_reset_tpl(conv)))
        r.cards = [_service_list_card(conv)]
        return r
    return _to_confirm_procedure(conv, conv["procedure_key"])  # nhắc lại câu xác nhận


def _say_once(conv: dict, key: str) -> bool:
    """True nếu mốc này CHƯA nói (và đánh dấu đã nói) — chống lặp câu trạng thái."""
    ms = conv.setdefault("milestones", [])
    if key in ms:
        return False
    ms.append(key)
    return True


def _login_ok_prefix(conv: dict) -> tuple[str, str]:
    """Đánh dấu đã qua đăng nhập nhưng không phát thêm câu trạng thái trùng lặp."""
    # Mốc BẮT ĐẦU LÀM HỒ SƠ tính thời gian làm: lần ĐẦU tới trang chỉ thấy được sau khi đăng
    # nhập (thông tin chung, chủ hồ sơ, xin phép, nhận giấy tờ) — thời gian quét QR VNeID, nhập
    # passcode không tính vào. Đã đăng nhập sẵn thì mốc này gần như trùng lúc xác nhận thủ tục.
    if conv.get("dossier_started_at"):
        conv.setdefault("logged_in_at", datetime.now(timezone.utc))
    if conv.get("needed_login", True):
        _say_once(conv, "login_ok")
    return "", ""


def _consent_card(conv: dict) -> dict:
    """Card xin phép xử lý dữ liệu — server-driven toàn bộ chữ nghĩa, FE chỉ render."""
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    attach_mode = consent_log.attach_only_card(conv, proc)
    card_text = vi.CONSENT_ATTACH_CARD_TEXT if attach_mode else vi.CONSENT_CARD_TEXT
    hmong = (conv.get("lang") or "vi") == "hmong"
    documents = []
    for d in proc.get("requiredDocs") or []:
        item = {"icon": d.get("icon", "📄"), "name": d.get("name", ""),
                "sides": d.get("sides", 1), "optional": bool(d.get("optional"))}
        if hmong:
            name_hmong = mong.DOC_SLOT_HMONG.get(str(d.get("key") or ""))
            if name_hmong:
                item["nameHmong"] = name_hmong
        documents.append(item)
    card = {
        "kind": "consent_form",
        "procedure": _proc_label(conv),
        "version": consent_log.VERSION,
        "documents": documents,
        "legal_md": vi.CONSENT_LEGAL_MD,
        **card_text,
        **hkd_tro_ly.consent_card_extra(conv, proc),
    }
    if hmong:
        # Bản Mông chỉ HỖ TRỢ HIỂU — bản tiếng Việt vẫn là bản pháp lý chính (toàn văn
        # Điều 4 giữ nguyên tiếng Việt); FE hiện dòng Mông nghiêng dưới từng phần.
        card["hmong"] = {
            **mong.CONSENT_UI_HMONG,
            **(mong.CONSENT_ATTACH_CARD_HMONG if attach_mode else mong.CONSENT_CARD_HMONG),
        }
    return card


def _to_consent(conv: dict) -> Reply:
    conv["state"] = "consent"
    conv["awaiting_events"] = []
    proc = get_procedure(conv["procedure_key"]) or {}
    _, tts_list = _doc_list(proc)
    pmd, ptts = _login_ok_prefix(conv)
    attach_mode = consent_log.attach_only_card(conv, proc)
    template = vi.CONSENT_ATTACH_INTRO if attach_mode else vi.CONSENT_INTRO
    reached = (vi.INTRO_OWNER_REACHED if conv.get("owner_phase")
               else (vi.INTRO_ATTACH_REACHED if attach_mode else vi.INTRO_FORM_REACHED))
    md, tts = _fmt(template,
                   intro_md=pmd + reached["md"],
                   intro_tts=ptts + reached["tts"],
                   doc_list_tts=tts_list)
    r = Reply(md, tts)
    r.cards = [_consent_card(conv)]
    return _with_eform_preopen(conv, proc, r)


def _with_eform_preopen(conv: dict, proc: dict, r: Reply) -> Reply:
    """Thủ tục có tờ khai trong bảng Thành phần hồ sơ: vừa tới bước này là mở luôn tờ khai (như thủ tục thường vào là
    thấy trang kê khai), rồi mới xin phép / nhận giấy tờ — nhận đủ giấy thì tờ khai đã mở sẵn, điền ngay. Chỉ MỞ,
    không điền; mở không được thì im, tới lúc nhận đủ giấy trợ lý thử mở lại (_eform_open_reply)."""
    if (not _eform_pending(conv, proc) or _eform_open_now(conv, proc)
            or conv.get("owner_phase") or conv.get("docs_target") != "declaration"
            or not (conv.get("client_capabilities") or {}).get("supportsOpenEform")):
        return r
    item = _next_eform(conv, proc) or _eforms(proc)[0]
    r.actions = [*r.actions, {"type": "open_eform", "row": item.get("row"), "label": item.get("label") or "",
                              "variant": item["variant"], "fill": False}]
    return r


def _to_ask_doc_method(conv: dict, intro: tuple[str, str] | None = None) -> Reply:
    proc = get_procedure(conv["procedure_key"]) or {}
    # Mặc định mọi thủ tục vẫn qua cổng consent. Chỉ thủ tục có opt-out tường minh trong
    # registry mới đi thẳng tới nhận tệp; không giả lập consent và không ghi consent_logs.
    if proc.get("requiresConsent", True) and not (conv.get("consent") or {}).get("accepted"):
        return _to_consent(conv)
    conv["state"] = "ask_doc_method"
    conv["awaiting_events"] = []
    # Chỉ truyền danh sách theo bước khi thủ tục THỰC SỰ có; None để `_doc_list` giữ nguyên
    # đường fallback uploadHint của nó (thủ tục không khai requiredDocs vẫn đọc như cũ).
    md_list, tts_list = _doc_list(
        proc, guided.docs_for_target(conv, proc, str(conv.get("docs_target") or "")),
    )
    if intro is None:
        pmd, ptts = _login_ok_prefix(conv)
        if conv.get("owner_phase") and guided.owner_scan_enabled(conv, proc):
            # Nói rõ VIỆC SẮP LÀM: công dân đang ở trang có form, đưa giấy tờ ra mà không
            # biết để làm gì thì tưởng đã sang bước đính kèm.
            reached = (vi.INTRO_AUTHORIZATION_SCAN_REACHED if conv.get("authorization_page")
                       else vi.INTRO_OWNER_SCAN_REACHED)
        elif conv.get("owner_phase"):
            reached = vi.INTRO_OWNER_REACHED
        else:
            reached = (vi.INTRO_ATTACH_REACHED if consent_log.attach_only_card(conv, proc)
                       else vi.INTRO_FORM_REACHED)
        intro = (pmd + reached["md"], ptts + reached["tts"])
    md, tts = _fmt(vi.ASK_DOC_METHOD,
                   intro_md=intro[0], intro_tts=intro[1],
                   procedure=_proc_label(conv), doc_list=md_list, doc_list_tts=tts_list)
    r = Reply(md, tts)
    r.cards = [_doc_options_card()]
    no_docs = hkd_tro_ly.no_docs_chip(conv, proc)
    if no_docs:
        r.chips = [no_docs]
    if wallet_reuse.only_offer(conv, proc):
        r.chips = [*r.chips, wallet_reuse.only_chip()]
    return _with_eform_preopen(conv, proc, r)


async def _handle_consent(conv: dict, intent: Intent) -> Reply:
    """Xin phép xử lý dữ liệu (Luật 91/2025): card gửi `__action:consent:{accepted,checks}`,
    nói/gõ tự nhiên → consent_agree / consent_decline (bảng _STATE_INTENTS)."""
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    accepted: bool | None = None
    method, checks, prechecked = "chip", [], False
    no_docs = intent.kind == "action" and intent.payload.get("noDocs") is True
    if intent.kind == "action" and intent.value == "consent_no_docs":
        # Nói "không có tờ khai, làm cùng trợ lý" = đồng ý bằng lời + vào hỏi đáp (luồng hộ kinh doanh).
        accepted, method, checks, no_docs = True, "verbal", [True, True], True
    elif intent.kind == "action" and intent.value == "consent":
        accepted = bool(intent.payload.get("accepted"))
        checks = list(intent.payload.get("checks") or [])
        prechecked = intent.payload.get("prechecked") is True
    elif (intent.kind == "action" and intent.value == "consent_agree") or intent.kind == "confirm":
        # Nói "đồng ý" là khẳng định tường minh — hợp lệ, ghi rõ method=verbal trong log. Câu hỏi
        # duy nhất đang chờ ở bước này là xin phép, nên "đồng ý"/"đồng ý tất cả" mà bộ phân loại
        # xếp vào confirm cũng là đồng ý xin phép.
        accepted, method, checks = True, "verbal", [True, True]
    elif (intent.kind == "action" and intent.value == "consent_decline") or intent.kind == "deny":
        accepted, method = False, "verbal"
    elif intent.kind == "action" and intent.value == "show_consent":
        r = Reply(*_fmt(vi.CONSENT_RESHOW))
        r.cards = [_consent_card(conv)]
        return r

    if accepted is None:
        return Reply(*_fmt(vi.CONSENT_REMIND))

    entry = consent_log.build_entry(conv, proc, accepted=accepted, method=method, checks=checks,
                                    prechecked=prechecked)
    conv["consent"] = {"accepted": accepted, "id": entry["_id"],
                       "version": entry["version"], "at": entry["at"].isoformat()}
    await consent_log.persist(entry)
    # Trả lời bằng lời: card trên màn hình phải đổi theo (tích đủ ô, khoá nút) để công dân thấy lời
    # vừa nói đã được ghi nhận. Extension cũ bỏ qua action lạ.
    verbal_action = ({"type": "consent_verbal", "accepted": accepted}
                     if method == "verbal" else None)
    if accepted and no_docs and hkd_tro_ly.no_docs_on(conv, proc):
        # Nút / lời nói "không có tờ khai, giấy tờ": đồng ý xong đi thẳng vào hỏi đáp.
        r = await hkd_tro_ly.start_no_docs(conv)
        if verbal_action:
            r.actions = [verbal_action, *r.actions]
        return r
    if accepted:
        intro = _fmt(vi.CONSENT_ACCEPTED, log_id=entry["_id"],
                     time=entry["at_display"], version=entry["version"])
        r = _to_ask_doc_method(conv, intro=intro)
        if verbal_action:
            r.actions = [verbal_action, *r.actions]
        return r
    r = Reply(*_fmt(vi.CONSENT_DECLINED))
    r.chips = [{"label": "✅ Xem lại và đồng ý", "send": "__action:show_consent", "solid": True},
               {"label": "🆕 Làm thủ tục khác", "send": "__action:new_procedure"}]
    if verbal_action:
        r.actions = [verbal_action]
    return r


def _resolve_agency_plan(plan: list | None, loc: dict) -> list:
    """Thay placeholder {province}/{ward} trong agencyFillPlan bằng nơi ở của phiên (chuỗi hiển
    thị theo danh mục, vd "Tỉnh Lâm Đồng"/"Phường Lâm Viên - Đà Lạt"). Đệ quy vào value dạng dict
    (comp diachi = {tinh, xa}). Trả list rỗng nếu không có plan → flow rẽ về dặn chọn tay."""
    if not plan:
        return []
    subs = {"{province}": loc.get("province") or "", "{ward}": _portal_ward(loc)}

    def sub(v):
        if isinstance(v, str):
            return subs.get(v, v)
        if isinstance(v, dict):
            return {k: sub(x) for k, x in v.items()}
        return v

    return [{k: sub(v) for k, v in step.items()} for step in plan]


def _agency_direct_on_page(conv: dict, proc: dict, ctx: dict, manual_check: bool) -> Reply | None:
    """Thủ tục nộp thẳng (agencyDirectSubmit — cùng cờ directSubmit + bcaSubmit của Auto Fill, vd 1.001194 Bộ Công an
    cấp tỉnh): trang DVCQG có khối "Chọn cơ quan thực hiện" nhưng KHÔNG chọn Tỉnh/Xã — extension bấm "Nộp hồ sơ" rồi
    "Nộp trực tuyến"; cổng ném sang trang thủ tục của cổng Bộ Công an (/bocongan/bothutuc/tthc?MaTTHC=<mã>) → bấm tiếp
    "Nộp hồ sơ" bên đó (chỉ khi MaTTHC trùng mã) để tới trang chọn trường hợp hồ sơ. None = không phải việc của nhánh này.
    Hai lệnh cùng loại cách nhau ít nhất _AGENCY_DISPATCH_GAP_SECONDS: trang đổi nhiều nhịp, gửi lần hai là bấm trùng."""
    if not proc.get("agencyDirectSubmit"):
        return None
    now = datetime.now(timezone.utc).timestamp()
    if ctx.get("bcaTthcPage"):
        code = str(proc.get("bcaTthcCode") or "")
        if code and str(ctx.get("bcaTthcCode") or "") != code:
            return Reply()  # trang thủ tục khác (công dân tự mở) → không bấm
        if not manual_check and now - float(conv.get("bca_tthc_dispatched_at") or 0) < _AGENCY_DISPATCH_GAP_SECONDS:
            return Reply()
        conv["bca_tthc_dispatched_at"] = now
        r = Reply()
        r.actions = [{"type": "bca_tthc_submit", "code": code}]
        return r
    if ctx.get("agencyBlock"):
        # Mốc thời gian riêng (agency_selected xoá agency_dispatched_at): đăng nhập xong cổng quăng về lại trang thủ tục
        # thì bấm lại từ đầu như Auto Fill loginStage, nhưng không bấm trùng lúc trang đang chuyển đi.
        if not manual_check and now - float(conv.get("agency_direct_at") or 0) < _AGENCY_DISPATCH_GAP_SECONDS:
            return Reply()
        conv["agency_direct_at"] = now
        r = Reply()
        r.actions = [{"type": "select_agency", "direct": True, "province": "", "ward": ""}]
        return r
    return None


def _guide_login_on_page(conv: dict, proc: dict, loc: dict, ctx: dict) -> Reply:
    """Sidebar báo trạng thái trang (mở lại tab / watcher) → bot quyết theo cái THẤY.

    Reply RỖNG là hợp lệ: trang trung gian hoặc mốc đã nói rồi thì im lặng chờ,
    không đẻ thêm bubble.
    """
    manual_check = ctx.get("manualCheck") is True
    modal_guides = (
        ("vneidLoginCodePrompt", "vneid_login_code_guide", vi.VNEID_LOGIN_CODE_GUIDE),
        ("vneidDataSharingPrompt", "vneid_data_sharing_guide", vi.VNEID_DATA_SHARING_GUIDE),
        ("vneidPasscodePrompt", "vneid_passcode_guide", vi.VNEID_PASSCODE_GUIDE),
    )
    modal_just_closed = False
    if ctx.get("loginPage"):
        # Reset riêng modal đã biến mất trước khi xử lý modal hiện tại. Nhờ vậy chuyển
        # chia sẻ → passcode không lặp, nhưng quay lại modal cũ do lỗi vẫn được nhắc lại.
        milestones = conv.setdefault("milestones", [])
        for signal, milestone, _guide in modal_guides:
            if not ctx.get(signal) and milestone in milestones:
                milestones.remove(milestone)
                modal_just_closed = True
    for signal, milestone, guide in modal_guides:
        if ctx.get(signal) and ctx.get("loginPage"):
            conv["needed_login"] = True
            if _say_once(conv, milestone):
                r = Reply(*_fmt(guide))
                # Khác màn QR cần lộ mã để quét, ba modal này nằm cạnh sidebar và cần
                # giữ BOT mở để công dân đọc hướng dẫn trong lúc nhập/tích chọn.
                r.actions = []
                return r
            return Reply()

    # Khoảnh khắc modal vừa đóng, React chưa chuyển xong màn. Không được rơi xuống nhánh
    # QR và đọc lại hướng dẫn đăng nhập cũ; watcher sẽ báo trạng thái kế tiếp sau đó.
    if modal_just_closed:
        return Reply()

    if proc.get("bcaPortal"):
        return _bca_portal_on_page(conv, ctx)
    if ctx.get("lienThongHome"):
        # Đăng nhập VNeID xong cổng liên thông đưa về TRANG CHỦ chứ không quay lại link kê khai đang mở dở → mở lại
        # đúng link kê khai của thủ tục (im lặng: trang kê khai mở ra thì watcher báo, luồng nói tiếp như thường).
        # Giới hạn số lần: chưa đăng nhập thì cổng lại đẩy sang đăng nhập rồi về trang chủ, không được lặp mãi.
        url = str(proc.get("keKhaiUrl") or "")
        reopen = conv.get("lien_thong_home_reopen") or {}
        count = int(reopen.get("count") or 0) if reopen.get("key") == proc.get("key") else 0
        if "lienthong.dichvucong.gov.vn" in url and count < _LIEN_THONG_HOME_REOPEN_MAX:
            conv["lien_thong_home_reopen"] = {"key": proc.get("key"), "count": count + 1}
            r = Reply()
            r.actions = [{"type": "navigate", "url": url}]
            return r
        return Reply()

    province_reply = _province_portal_on_page(conv, proc, ctx, manual_check)
    if province_reply is not None:
        return province_reply
    if ctx.get("infoModal"):
        # Modal "Thông tin chung": backend gửi đúng đối tượng thực hiện theo flow profile;
        # extension phải chọn thành công rồi mới bấm Xác nhận. Đã BỎ câu "Em xác nhận Thông
        # tin chung…" khỏi luồng; thao tác xác nhận chạy im lặng.
        pmd, ptts = _login_ok_prefix(conv)
        r = Reply(pmd, ptts)
        action = {"type": "confirm_info_modal"}
        if proc.get("flowProfile") == "tu-phap":
            selected = _execution_subject_selection(conv, proc)
            if selected:
                action["executionSubject"] = selected
        # Thủ tục cấp Sở: modal còn ô Cấp thực hiện / Thủ tục / Cơ quan thực hiện phải chọn trước.
        # infoModalFieldsByProvince: tỉnh có cổng xếp khác (vd Bắc Ninh "Đơn vị khác") đè cấu hình chung.
        slug = str(loc.get("province_slug") or _account_province_slug(conv))
        info_fields = (proc.get("infoModalFieldsByProvince") or {}).get(slug) \
            or proc.get("infoModalFields")
        province_flow = proc.get("provincePortalFlow") or {}
        if province_flow:
            # Cổng tỉnh: modal có Cấp thực hiện / Tỉnh / Cơ quan thực hiện / Đơn vị tiếp nhận, thứ tự đổi theo thủ
            # tục → chọn cơ quan THEO TÊN ở bất kỳ ô nào (field không nhãn), ô còn trống lấy lựa chọn đầu như Auto Fill.
            # Extension cũ chỉ bấm Xác nhận với cơ quan cổng để sẵn → dặn chọn tay thay vì nộp nhầm nơi tiếp nhận.
            agency = str(province_flow.get("agency") or "")
            if not _supports_province_portal(conv):
                if _say_once(conv, "province_info_manual"):
                    return Reply(*_fmt(vi.PROVINCE_INFO_MANUAL, agency=agency or "cơ quan tiếp nhận hồ sơ"))
                return Reply()
            if agency and not info_fields:
                info_fields = [{"value": agency}]
            action["fillEmpty"] = True
        if info_fields:
            action["infoFields"] = info_fields
        r.actions = [action]
        return r
    direct_reply = _agency_direct_on_page(conv, proc, ctx, manual_check)
    if direct_reply is not None:
        return direct_reply
    if proc.get("needsAgencySelect") and not conv.get("agency_done") and ctx.get("agencyBlock"):
        # Lệnh chọn cơ quan đang chạy: trang đổi nhiều nhịp (danh sách kết quả hiện ra…) nên watcher báo trạng thái
        # MỚI giữa chừng — gửi lệnh lần hai là lần đó chạy đúng lúc trang chuyển đi, không ai trả lời → sidebar báo
        # "trang chưa sẵn sàng" dù lần đầu đã chọn đúng. Lượt đọc lại trang do công dân yêu cầu vẫn gửi.
        now = datetime.now(timezone.utc).timestamp()
        if not manual_check and now - float(conv.get("agency_dispatched_at") or 0) < _AGENCY_DISPATCH_GAP_SECONDS:
            return Reply()
        # Khối chọn cơ quan còn trên trang = vẫn ở trang chi tiết (formKind lúc này có thể
        # dương tính giả từ ô tìm kiếm) → chọn cơ quan TRƯỚC; FE hiện dòng status, không bubble.
        # agencyProvinceOnly (cổng bộ ngành): ward RỖNG → engine FE tự bỏ qua ô xã, bấm
        # Đồng ý rồi "Nộp trực tuyến" ở kết quả đầu tiên (Sở chuyên ngành).
        # agencySoFirst (Bộ GD&ĐT...): FE chỉ chuyển toggle "Phường/Xã → Sở" (KHÔNG chọn sở
        # cụ thể) rồi Đồng ý; "Nộp trực tuyến" ở kết quả ĐẦU TIÊN của danh sách sau đó mới
        # là Sở chuyên ngành của thủ tục.
        r = Reply()
        # agencyWard: thủ tục đặc thù chỉ nộp qua MỘT xã cố định (vd "Đặc khu Cô Tô", ke_khai_links) — bỏ qua xã tài khoản.
        ward = "" if proc.get("agencyProvinceOnly") else handfree_agency_ward(
            loc.get("province_slug") or loc.get("province"), proc.get("agencyWard") or loc.get("ward"),
        )
        # Tên tỉnh theo khối chọn cơ quan của cổng (có thể còn tên cũ, vd "Tỉnh Bắc Ninh").
        action = {"type": "select_agency",
                  "province": portal_agency_province(_agency_province(proc, loc)), "ward": ward}
        if proc.get("agencySoFirst"):
            action["soMode"] = True
            so_agency = _so_agency(proc, loc)
            if so_agency:
                # Tỉnh tiếp nhận ở cơ quan khác Sở cổng điền sẵn (vd Đà Nẵng 2.000591 → Chi cục ATTP). Engine cũ
                # trên chợ chỉ gạt "Sở" rồi nộp vào Sở điền sẵn → KHÔNG bắn lệnh cho nó, dặn chọn tay.
                if not _supports_so_agency(conv):
                    if _say_once(conv, "so_agency_manual"):
                        return Reply(*_fmt(vi.SO_AGENCY_MANUAL_GUIDE,
                                           province=action["province"], agency=so_agency))
                    return Reply()
                action["soAgency"] = so_agency
        card = _agency_card(proc, loc)
        if card:
            # Trang kết quả ra nhiều thẻ, thẻ đầu là cấp Sở. Engine cũ trên chợ chỉ biết bấm thẻ
            # đầu → KHÔNG bắn lệnh cho nó (nộp nhầm cơ quan mà không ai hay), dặn chọn tay.
            if not _supports_agency_card(conv):
                if _say_once(conv, "agency_card_manual"):
                    # Thủ tục chỉ chọn tỉnh (agencyProvinceOnly, vd cấp đổi GCN Khánh Hòa): ward rỗng → chỉ đọc tỉnh.
                    area = f"{ward}, {action['province']}" if ward else action["province"]
                    return Reply(*_fmt(vi.AGENCY_CARD_MANUAL_GUIDE, area=area, card=card))
                return Reply()
            action["cardIncludes"] = card
        conv["agency_dispatched_at"] = now
        r.actions = [action]
        return r
    if proc.get("maePortal") and ctx.get("maeAgencyBlock"):
        # Trang/hộp thoại "chọn nơi và loại": bot điền Tỉnh + radio Sở + Sở chuyên ngành (nếu
        # cổng có) + Trường hợp giải quyết rồi bấm Đồng ý. Trang tự chuyển bước — im lặng chờ
        # page_status. HỎI TRƯỜNG HỢP NGAY TẠI ĐÂY (không hỏi từ đầu): công dân chỉ phải chọn
        # đúng lúc màn đó đang mở; ai tự bấm sang trang kê khai thì không bao giờ bị hỏi.
        # Luồng chung Bộ Xây dựng: lựa chọn ĐỌC TỪ CỔNG (nơi xử lý + trường hợp/thời gian) — ưu
        # tiên hơn variants khai sẵn; FE chưa đọc được thì rơi xuống đường variants cũ.
        if _mae_dialog_choice_on(conv, proc):
            dialog_reply = _mae_dialog_on_page(conv, ctx, proc)
            if dialog_reply is not None:
                return dialog_reply
            if "mae_agency_fill" in (conv.get("milestones") or []):
                # Đã gửi lệnh chọn + bấm Đồng ý: lúc FE đang mở ô chọn, page_status không đọc được lựa chọn của hộp
                # thoại → chờ hộp thoại đóng, không rơi xuống hỏi lại trường hợp khai sẵn (FE chọn lần hai đè lần một).
                return Reply()
        # Một trường hợp duy nhất (card đã gắn sẵn nhánh) → khỏi hỏi, chọn luôn trường hợp đó.
        if len(_variant_options(proc)) > 1 and not conv.get("procedure_variant"):
            return _to_choose_variant(conv)
        if _say_once(conv, "mae_agency_fill"):
            return _variant_fill_agency_reply(conv, proc, loc)
        return Reply()
    if ctx.get("agencyBlock") and not ctx.get("formKind") and not proc.get("needsAgencySelect"):
        # Liên thông: trang CHỌN CƠ QUAN — có agencyBlock nhưng CHƯA có form kê khai (content.js
        # chỉ tin formKind khi trang có section "kê khai thông tin", còn trang chọn cơ quan thì
        # KHÔNG). Sang trang kê khai (có formKind) thì nhánh dưới đưa vào ask_doc_method.
        plan = lien_thong.agency_plan(conv, proc, _resolve_agency_plan(proc.get("agencyFillPlan"), loc))
        if plan is None:
            # Thủ tục cần công dân trả lời trước (liên thông khai tử: đối tượng mai táng phí).
            return lien_thong.agency_ask(conv, proc)
        if plan:
            # Có cấu hình điền hộ (liên thông khai sinh) → trợ lý điền khối chọn cơ quan qua engine
            # fillFormAngular (FE), nói 1 lần rồi để người dân tự bấm "Chuyển bước tiếp theo".
            if _say_once(conv, "agency_fill"):
                r = Reply(*_fmt(vi.AGENCY_AUTOFILL_GUIDE,
                                ward=loc.get("ward") or "", province=loc.get("province") or ""))
                r.actions = [{"type": "fill_agency_plan", "plan": plan}]
                return lien_thong.agency_reply(conv, proc, r)
            return Reply()
        # Không có cấu hình → dặn người dân tự chọn tỉnh/xã + bấm tiếp (nói 1 lần).
        if _say_once(conv, "agency_manual"):
            return Reply(*_fmt(vi.AGENCY_MANUAL_GUIDE))
        return Reply()
    if _is_business_flow(proc) and ctx.get("businessHost"):
        result = ctx.get("businessResult")
        if isinstance(result, dict) and result.get("ok") is False:
            conv["business_prepare_started"] = False
            errors = [str(value) for value in (result.get("errors") or []) if value]
            r = Reply(*_fmt(
                vi.BUSINESS_FAILED,
                error=errors[0] if errors else "không nhận diện được bước tạo hồ sơ nháp",
            ))
            r.chips = [{
                "label": "🔁 Thử tạo hồ sơ lại",
                "send": "__action:retry_business_prepare",
                "solid": True,
            }]
            return r
        stage = str(ctx.get("businessStage") or "unknown")
        workflow = str(proc.get("businessWorkflow") or "create")
        if workflow == "create":
            prepare_stages = {"home", "select-registration", "confirm"}
            ready_stages = {"main", "main-root"}
        else:
            # THAY ĐỔI nội dung: bootstrap pha 1 chỉ tới màn "Tìm kiếm hộ kinh doanh" rồi
            # dừng nhận giấy tờ tại đó (mã số tra cứu đọc từ Thông báo/GCN). Đứng ở bất kỳ
            # bước nào sau đó (kể cả mở lại giữa chừng) đều chuyển sang nhận giấy tờ —
            # startFullRun sẽ tự đi nốt wizard còn lại.
            prepare_stages = {"home", "select-registration"}
            ready_stages = {"search-business", "select-change", "confirm", "main", "main-root"}
        if stage in prepare_stages:
            r = Reply()
            if _say_once(conv, "business_preparing"):
                template = (vi.ENTERPRISE_PREPARING if _is_enterprise(proc)
                            else vi.BUSINESS_PREPARING if workflow == "create" else vi.BUSINESS_PREPARING_CHANGE)
                r = Reply(*_fmt(template))
            # Một state machine duy nhất sống qua các full postback. Các page_status sau chỉ
            # dùng để quan sát; không khởi động thêm một lượt song song.
            if not conv.get("business_prepare_started"):
                conv["business_prepare_started"] = True
                r.actions = [_business_prepare_action(proc)]
            return r
        if stage in ready_stages:
            conv["business_prepare_started"] = False
            return _to_ask_doc_method(conv)
        return Reply()
    owner_step = _wizard_step(proc, "ownerStep", 1)
    declaration_step = _wizard_step(proc, "declarationStep", 2)
    attachment_step = _wizard_step(proc, "attachmentStep", 3)
    bac_ninh_reply = bac_ninh.arrive_reply(conv, proc, ctx)
    if bac_ninh_reply is not None:
        # Trang 4 tab Bắc Ninh: hỏi điền người ủy quyền trước, rồi xin đồng ý / nhận giấy tờ ở đúng tab.
        return bac_ninh_reply
    if ctx.get("wizardStep") == attachment_step or ctx.get("attachmentTarget"):
        # Cổng có thể mở thẳng Thành phần hồ sơ: attach-only vốn bỏ qua kê khai, còn thủ tục
        # thường có thể được công dân tự chuyển tới bước 3 trước khi bắt đầu với Trợ lý.
        return _to_ask_doc_method(conv)
    if proc.get("mode") != "attach" and (
        ctx.get("formKind") or ctx.get("wizardStep") == declaration_step
    ):
        # Bước "Kê khai thông tin" của wizard: eform nằm trong iframe nên formKind top-frame
        # không thấy — tin số bước stepper.
        return _to_ask_doc_method(conv)
    if ctx.get("wizardStep") == owner_step:
        if field_review.owner_ready(conv, proc, ctx):
            # Cổng đã đổ đủ ô bắt buộc từ tài khoản: chưa xin đồng ý / giấy tờ ở bước này, đưa nút
            # sang Kê khai; tới đó luồng cũ xin đồng ý và nhận giấy tờ để điền tờ khai.
            conv["owner_phase"] = False
            if _say_once(conv, "owner_info"):
                _login_ok_prefix(conv)
                return field_review.owner_ready_reply()
            return Reply()
        # Thủ tục có ownerInfo: xin consent + nhận tài liệu NGAY tại bước chủ hồ sơ.
        if (proc.get("ownerInfo") or {}).get("enabled"):
            conv["owner_phase"] = True
            return _to_ask_doc_method(conv)
        if guided.owner_scan_enabled(conv, proc):
            # Quét sớm: chỉ xin giấy tờ ở bước này khi trang CÒN ô bắt buộc trống (nhánh ủy
            # quyền luôn còn 4 ô). Điền đủ sẵn rồi thì đừng bắt công dân quét lại — đưa thẳng
            # nút chuyển bước, giấy tờ nhận ở bước Thành phần hồ sơ như cũ.
            if guided.needs_scan_at_owner_step(ctx):
                if _say_once(conv, "owner_scan"):
                    _login_ok_prefix(conv)
                    conv["owner_phase"] = True
                    conv["owner_scan_pending"] = True
                    return _to_ask_doc_method(conv)
                return Reply()
            conv["owner_phase"] = False
            if _say_once(conv, "owner_info"):
                _login_ok_prefix(conv)
                r = Reply(*_fmt(vi.GUIDED_OWNER_READY, **guided.step_labels(proc)))
                r.chips = [guided.owner_cta_chip(proc)]
                return r
            return Reply()
        # Các thủ tục chưa bật capability vẫn giữ hướng dẫn thủ công cũ.
        if _say_once(conv, "owner_info"):
            _login_ok_prefix(conv)  # chỉ đánh dấu đã qua đăng nhập, không sinh chữ
            if guided.enabled(conv, proc):
                r = Reply(*_fmt(vi.GUIDED_OWNER_STEP, **guided.step_labels(proc)))
                r.chips = [guided.owner_cta_chip(proc)]
                return r
            template = vi.OWNER_INFO_ATTACH_GUIDE if proc.get("mode") == "attach" else vi.OWNER_INFO_GUIDE
            return Reply(*_fmt(template))
        return Reply()
    if ctx.get("loginPage") and not ctx.get("loggedIn"):
        conv["needed_login"] = True
        if manual_check:
            return Reply(*_fmt(vi.LOGIN_STILL_REQUIRED))
        if ctx.get("loginQrMissing"):
            # VNeID lỗi không dựng mã QR: bảo quét là vô ích → hướng dẫn tải lại trang (một lần mỗi
            # lần mất QR; QR hiện lại thì mở lại mốc để lần lỗi sau vẫn được nhắc).
            if not _say_once(conv, "qr_missing"):
                return Reply()
            if (conv.get("client_capabilities") or {}).get("supportsPageReload") is True:
                r = Reply(*_fmt(vi.LOGIN_QR_MISSING))
                r.chips = [{"label": "🔄 Tải lại trang", "send": "__action:reload_page", "solid": True}]
                return r
            return Reply(*_fmt(vi.LOGIN_QR_MISSING_F5))
        if "qr_missing" in (conv.get("milestones") or []):
            conv["milestones"].remove("qr_missing")
        if _say_once(conv, "qr_guide"):
            # Hướng A: đọc kịch bản đăng nhập (xác nhận cơ quan + VNeID/QR, 1 câu) NGAY trên
            # trang login (panel còn hiện) → đọc xong FE tự thu gọn (collapse_after_tts) lộ QR.
            r = Reply(*_fmt(vi.QR_LOGIN_GUIDE,
                            ward=_agency_ward_display(proc, loc),
                            province=_agency_province(proc, loc)))
            r.actions = [{"type": "collapse_after_tts"}]
            return r
    if manual_check:
        return Reply(*_fmt(vi.PORTAL_NOT_READY))
    return Reply()


def _bca_portal_on_page(conv: dict, ctx: dict) -> Reply:
    """Cổng DVC Bộ Công an (registry `bcaPortal`), dẫn theo cái trang đang hiện.

    Khối "Cơ quan thực hiện" (Tỉnh/Thành phố + Xã/Phường/Đặc khu) phải chọn xong thì cổng mới hiện các mục
    sau, nên đó là việc đầu tiên: trợ lý hỏi nơi đăng ký (thẻ chọn nơi hoặc nói tên) rồi chọn hộ hai ô
    (_bca_fill_agency). content.js báo `bcaAgencyBlock` (có khối) và `bcaAgencyDone` (đã chọn đủ hai ô).
    Không đi các nhánh chung bên dưới: trang này có ô nhập nên formKind dương tính, rơi xuống là bị xin
    giấy tờ khi chưa có pipeline điền.
    """
    manual_check = ctx.get("manualCheck") is True
    if ctx.get("loginPage") and not ctx.get("loggedIn"):
        conv["needed_login"] = True
        if manual_check:
            return Reply(*_fmt(vi.LOGIN_STILL_REQUIRED))
        if _say_once(conv, "qr_guide"):
            r = Reply(*_fmt(vi.BCA_QR_LOGIN_GUIDE))
            r.actions = [{"type": "collapse_after_tts"}]
            return r
        return Reply()
    if not ctx.get("bcaAgencyBlock"):
        return Reply(*_fmt(vi.PORTAL_NOT_READY)) if manual_check else Reply()
    conv["needed_login"] = False  # đã thấy trang kê khai = qua đăng nhập; câu nhắc khi chat theo bước này
    if (get_procedure(conv.get("procedure_key") or "") or {}).get("bcaAgencyFromDocs"):
        # Cơ quan điền theo giấy tờ lúc điền form (comp bca-agency của pipeline, vd "Kính gửi" Phiếu DC02 cấp đổi căn
        # cước) → không hỏi nơi, sang thẳng bước giấy tờ.
        return _bca_to_documents(conv)
    if conv.get("bca_case_filling"):
        return Reply()  # trợ lý đang chọn Trường hợp — chờ bca_case_result
    if conv.get("bca_case_pending"):
        # Đang hỏi Trường hợp: trang đổi (cổng nạp lại ô) không hỏi lặp; công dân bấm kiểm tra lại thì nhắc nút.
        return _bca_case_ask(conv, get_procedure(conv.get("procedure_key") or "") or {}) if manual_check else Reply()
    if ctx.get("bcaAgencyDone"):
        if conv.get("bca_agency_filling"):
            return Reply()  # trợ lý đang chọn hộ — chờ bca_agency_result rồi mới sang bước giấy tờ
        # Công dân tự chọn trên trang → sang bước giấy tờ luôn.
        return _bca_to_documents(conv)
    conv["agency_done"] = False
    if _say_once(conv, "bca_agency") or manual_check:
        return _bca_agency_ask(conv)
    return Reply()


def _bca_location_card(conv: dict) -> dict:
    # Cơ quan thực hiện chỉ cần Tỉnh + Xã; dòng "Đối tượng thực hiện" của thẻ là việc của cổng tư pháp.
    return {**_location_card(conv), "executionSubject": {"current": "", "options": []}}


def _bca_agency_ask(conv: dict) -> Reply:
    """Hỏi nơi đăng ký tạm trú: chọn Tỉnh → Xã trên thẻ, rồi bấm nút "Điền cơ quan thực hiện" (_bca_agency_ready).

    Thẻ đã có sẵn Tỉnh + Xã (nơi theo tài khoản) → đưa luôn nút điền: công dân thường làm ngay ở xã/phường đó,
    không phải chọn lại mới thấy nút. Muốn nơi khác thì đổi trên thẻ như cũ.
    """
    conv["bca_agency_pending"] = True
    loc = conv.get("location") or {}
    place = str((get_procedure(conv.get("procedure_key") or "") or {}).get("bcaAgencyPlace") or "")
    if loc.get("province") and loc.get("ward"):
        tpl = vi.BCA_STAY_AGENCY_ASK_PREFILLED if place else vi.BCA_AGENCY_ASK_PREFILLED
        r = Reply(*_fmt(tpl, ward=loc["ward"], province=loc["province"], place=place))
        r.chips = [dict(_BCA_FILL_AGENCY_CHIP)]
    else:
        r = Reply(*_fmt(vi.BCA_STAY_AGENCY_ASK if place else vi.BCA_AGENCY_ASK, place=place))
    r.cards = [_bca_location_card(conv)]
    return r


_BCA_FILL_AGENCY_CHIP = {"label": "✍️ Điền cơ quan thực hiện", "send": "__action:bca_fill_agency",
                         "solid": True, "cta": True}


def _bca_agency_ready(conv: dict) -> Reply:
    """Đã chọn Tỉnh + Xã trên thẻ: xác nhận lựa chọn và đưa nút điền; bấm nút thì mới chọn trên trang."""
    loc = conv.get("location") or {}
    if not loc.get("province") or not loc.get("ward"):
        return _bca_fill_agency(conv)  # thiếu xã → nhắc chọn tiếp xã
    r = Reply(*_fmt(vi.BCA_AGENCY_READY, ward=loc["ward"], province=loc["province"]))
    r.chips = [dict(_BCA_FILL_AGENCY_CHIP)]
    return r


def _bca_case_options(proc: dict | None) -> list[str]:
    """Nhãn ô "Trường hợp" (registry `bcaCase.options`, đúng chữ trên cổng) của thủ tục phải chọn trường hợp sau cơ quan."""
    return [str(o).strip() for o in ((proc or {}).get("bcaCase") or {}).get("options") or [] if str(o or "").strip()]


def _bca_case_chips(proc: dict) -> list[dict]:
    return [{"label": label, "send": f"__action:bca_case:{i}"} for i, label in enumerate(_bca_case_options(proc))]


def _bca_case_ask(conv: dict, proc: dict) -> Reply:
    """Chọn xong cơ quan, cổng còn bắt chọn "Trường hợp" thì mới hiện tờ khai (xóa đăng ký tạm trú): hỏi bằng nút."""
    conv["bca_case_pending"] = True
    cases = "\n".join(f"{i}. {label}" for i, label in enumerate(_bca_case_options(proc), 1))
    r = Reply(*_fmt(vi.BCA_CASE_ASK, cases=cases))
    r.chips = _bca_case_chips(proc)
    return r


def _bca_pick_case(conv: dict, proc: dict, payload: dict) -> Reply:
    """Công dân bấm một trường hợp → extension chọn ô Trường hợp trên trang (bản có cờ supportsBcaCase), báo lại bằng
    event `bca_case_result`. Bản cũ: dặn công dân chọn tay rồi sang bước giấy tờ — lúc điền tờ khai pipeline vẫn chọn
    lại đúng trường hợp này (case_pipeline_options)."""
    options = _bca_case_options(proc)
    try:
        index = int(payload.get("value"))
    except (TypeError, ValueError):
        index = -1
    if not 0 <= index < len(options):
        return _bca_case_ask(conv, proc)
    case = options[index]
    conv["bca_case"] = case
    conv["bca_case_pending"] = False
    if (conv.get("client_capabilities") or {}).get("supportsBcaCase") is True:
        conv["bca_case_filling"] = True
        r = Reply(*_fmt(vi.BCA_CASE_FILLING, case=case))
        r.actions = [{"type": "bca_select_case", "label": case,
                      "id": str((proc.get("bcaCase") or {}).get("selectId") or "cboBPROC_CASE_CODE")}]
        return r
    return _bca_to_documents(conv, _fmt(vi.BCA_CASE_MANUAL, case=case))


def _bca_case_result(conv: dict, payload: dict) -> Reply:
    conv["bca_case_filling"] = False
    lead = vi.BCA_CASE_FILLED if payload.get("ok") is True else vi.BCA_CASE_MANUAL
    return _bca_to_documents(conv, _fmt(lead, case=str(conv.get("bca_case") or "")))


def _bca_to_documents(conv: dict, lead: tuple[str, str] | None = None) -> Reply:
    """Cơ quan thực hiện đã chọn → bước giấy tờ như mọi thủ tục (xin phép xử lý dữ liệu → QR/Scan). Thủ tục khai
    `bcaCase` mà chưa chọn trường hợp → hỏi trường hợp trước (cổng chưa hiện tờ khai)."""
    conv["agency_done"] = True
    conv["bca_agency_pending"] = False
    conv["bca_agency_filling"] = False
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    if _bca_case_options(proc) and not conv.get("bca_case"):
        r = _bca_case_ask(conv, proc)
    else:
        r = _to_ask_doc_method(conv)
    if lead:
        # Câu "✓ Đã chọn …" là một bong bóng riêng đứng trước lời mời gửi giấy tờ.
        r.actions = [{"type": "lead_message", "md": lead[0]}, *r.actions]
        r.tts_text = f"{lead[1]} {r.tts_text}".strip()
    return r


def _bca_fill_agency(conv: dict) -> Reply:
    """Nơi đã chốt (thẻ / lời nói) → extension chọn Tỉnh rồi Xã ở khối "Cơ quan thực hiện".

    Extension báo lại bằng event `bca_agency_result`. Tên gửi xuống là tên theo danh mục của BE;
    content.js khớp theo tên bỏ tiền tố (cổng ghi "Thành phố Bắc Ninh" khi danh mục ghi "Tỉnh …").
    """
    loc = conv.get("location") or {}
    if not loc.get("province") or not loc.get("ward"):
        r = Reply(*_fmt(vi.BCA_AGENCY_NEED_WARD, province=loc.get("province") or "tỉnh/thành phố"))
        r.cards = [_bca_location_card(conv)]
        return r
    conv["bca_agency_filling"] = True
    r = Reply(*_fmt(vi.BCA_AGENCY_FILLING, ward=loc["ward"], province=loc["province"]))
    r.actions = [{"type": "fill_bca_agency", "province": loc["province"], "ward": loc["ward"]}]
    return r


def _bca_agency_result(conv: dict, payload: dict) -> Reply:
    conv["bca_agency_filling"] = False
    if payload.get("ok") is True:
        return _bca_to_documents(conv, _fmt(vi.BCA_AGENCY_FILLED, ward=str(payload.get("ward") or ""),
                                            province=str(payload.get("province") or "")))
    conv["bca_agency_pending"] = True
    missing = "tỉnh/thành phố" if payload.get("error") == "province_not_found" else "xã/phường"
    loc = conv.get("location") or {}
    r = Reply(*_fmt(vi.BCA_AGENCY_FILL_FAILED, missing=missing,
                    place=", ".join(p for p in (loc.get("ward"), loc.get("province")) if p)))
    r.cards = [_bca_location_card(conv)]
    return r


def _handle_guide_login(conv: dict, intent: Intent) -> Reply:
    loc = conv.get("location") or {}
    proc = _agency_level_proc(conv, get_procedure(conv.get("procedure_key") or "") or {})
    if intent.kind == "event" and intent.value == "page_status":
        return _guide_login_on_page(conv, proc, loc, intent.payload)
    if proc.get("bcaPortal"):
        if intent.kind == "event" and intent.value == "bca_agency_result":
            return _bca_agency_result(conv, intent.payload or {})
        if conv.get("bca_agency_pending") and intent.kind == "action" and intent.value == "bca_fill_agency":
            return _bca_fill_agency(conv)
        if intent.kind == "event" and intent.value == "bca_case_result":
            return _bca_case_result(conv, intent.payload or {})
        if conv.get("bca_case_pending") and intent.kind == "action" and intent.value == "bca_case":
            return _bca_pick_case(conv, proc, intent.payload or {})
    if intent.kind == "action" and intent.value == "reload_page":
        r = Reply()
        r.actions = [{"type": "reload_page"}]
        return r
    if (intent.kind == "action" and intent.value == "retry_business_prepare"
            and _is_business_flow(proc)):
        conv["business_prepare_started"] = True
        r = Reply(*_fmt(vi.ENTERPRISE_PREPARING if _is_enterprise(proc) else vi.BUSINESS_PREPARING))
        r.actions = [_business_prepare_action(proc)]
        return r
    if intent.kind == "action" and intent.value == "select_agency":
        # Tương thích sidebar cũ (tự bắn khi mở lại) — coi như page_status thấy khối cơ quan.
        return _guide_login_on_page(conv, proc, loc, {"agencyBlock": True})
    if intent.kind == "event" and intent.value == "agency_selected":
        conv["agency_done"] = True
        conv["agency_dispatched_at"] = 0
        conv["agency_no_response"] = 0
        # Không tin loggedIn chụp trước điều hướng, kể cả sidebar cũ còn gửi payload này.
        # DVCQG có phiên không đồng nghĩa cổng đích có phiên SSO. Chờ page_status thật:
        # trang login → QR_LOGIN_GUIDE; trang hồ sơ → chuyển bước nhận giấy tờ.
        conv["needed_login"] = False
        return Reply()
    if intent.kind == "event" and intent.value == "agency_failed":
        if conv.get("agency_done"):
            return Reply()  # báo muộn của một lệnh trùng — lần chọn trước đã xong, trang đang sang kê khai
        error = str(intent.payload.get("value") or "")
        conv["agency_dispatched_at"] = 0
        if error == _AGENCY_NO_RESPONSE and not conv.get("agency_no_response"):
            # Không ai trả lời (trang đang chuyển đi, hoặc khối chọn cơ quan chưa vẽ xong) chưa phải là chọn hỏng:
            # chọn lại một lần, im lặng. Trang đã sang chỗ khác thì lệnh này không chạy, watcher của trang mới dẫn tiếp.
            conv["agency_no_response"] = 1
            return _guide_login_on_page(conv, proc, loc, {"agencyBlock": True})
        conv["agency_no_response"] = 0
        if proc.get("agencyDirectSubmit"):
            return Reply(*_fmt(vi.AGENCY_DIRECT_FAILED, error=error or "không rõ"))
        return Reply(*_fmt(vi.AGENCY_SELECT_FAILED, error=error or "không rõ",
                           ward=_agency_ward_display(proc, loc), province=loc.get("province") or ""))
    if intent.kind == "event" and intent.value == "bca_tthc_failed":
        # Trang thủ tục cổng Bộ Công an: không thấy / không bấm được "Nộp hồ sơ" → dặn công dân bấm tay (nói một lần).
        conv["bca_tthc_dispatched_at"] = 0
        if _say_once(conv, "bca_tthc_failed"):
            return Reply(*_fmt(vi.BCA_TTHC_FAILED, error=str(intent.payload.get("value") or "không rõ")))
        return Reply()
    if intent.kind == "event" and intent.value == "agency_card_missing":
        # Tỉnh/xã + Đồng ý đã xong, chỉ không thấy thẻ đúng cơ quan để bấm "Nộp trực tuyến".
        # KHÔNG lùi về thẻ đầu (thẻ đầu là cấp Sở) — dặn công dân bấm đúng thẻ. Khối chọn cơ quan còn trên trang nên lệnh
        # chọn có thể chạy lại và báo lại lần nữa → chỉ dặn một lần mỗi hồ sơ.
        if not _say_once(conv, "agency_card_missing"):
            return Reply()
        return Reply(*_fmt(vi.AGENCY_CARD_MISSING,
                           card=_agency_card(proc, loc) or "cơ quan đúng"))
    if intent.kind == "event" and intent.value == "province_row_failed":
        # Bảng cổng tỉnh không có dòng khớp (hoặc thiếu dòng theo vị trí): KHÔNG bấm dòng khác — mở nhầm biến thể
        # thủ tục (đồng bằng thay vì miền núi) là sai cả hồ sơ. Dặn công dân bấm đúng dòng.
        return Reply(*_fmt(vi.PROVINCE_ROW_FAILED, error=str(intent.payload.get("value") or "không rõ"),
                           row=_province_row_hint(proc.get("provincePortalFlow") or {})))
    if intent.kind == "event" and intent.value == "mae_dialog_reread":
        return _mae_dialog_reread(conv, proc, intent.payload)
    if intent.kind == "event" and intent.value == "mae_agency_failed":
        # Trang MAE không tự điền được → dặn chọn tay đầy đủ (tỉnh, sở, trường hợp) rồi chờ
        # page_status của trang kê khai; chip phao cho công dân yêu cầu kiểm tra lại.
        variant = _variant_option(proc, conv.get("procedure_variant") or _variant_default_key(proc))
        if conv.get("mae_dialog_options"):
            # Hộp thoại Bộ Xây dựng: chỉ có Đơn vị thực hiện + Trường hợp giải quyết, không có
            # Tỉnh/Sở như trang MAE → dặn đúng hai ô đó.
            r = Reply(*_fmt(vi.MAE_DIALOG_FAILED,
                            error=intent.payload.get("value") or "không rõ",
                            agency=_mae_dialog_label(conv, "agency") or "đơn vị đang chọn sẵn",
                            process=_mae_dialog_label(conv, "process") or "trường hợp phù hợp"))
            r.chips = [{"label": "Kiểm tra lại trang hiện tại", "send": "__event:sso_success",
                        "solid": True}]
            return r
        if _mae_ward_level(proc):
            r = Reply(*_fmt(vi.MAE_AGENCY_WARD_FAILED,
                            error=intent.payload.get("value") or "không rõ",
                            province=loc.get("province") or "",
                            ward=loc.get("ward") or ""))
            r.chips = [{"label": "Kiểm tra lại trang hiện tại", "send": "__event:sso_success",
                        "solid": True}]
            return r
        r = Reply(*_fmt(vi.MAE_AGENCY_FAILED,
                        error=intent.payload.get("value") or "không rõ",
                        province=loc.get("province") or "",
                        agency=str(proc.get("agencyDeptLabel") or "Sở chuyên ngành"),
                        variant_label=variant.get("label") or "trường hợp đã chọn"))
        r.chips = [{"label": "Kiểm tra lại trang hiện tại", "send": "__event:sso_success", "solid": True}]
        return r
    if intent.kind == "event" and intent.value == "sso_success":
        # Đây chỉ là yêu cầu "kiểm tra lại" từ nút phao hoặc câu nói tự nhiên. Không được
        # tin lời xác nhận để bỏ qua đăng nhập; extension phải đọc DOM rồi gửi page_status.
        r = Reply()
        r.actions = [{"type": "verify_portal_state"}]
        return r
    if field_review.owner_cta_showing(conv, proc):
        # Đã đăng nhập, đang ở bước chủ hồ sơ đủ ô (trạng thái vẫn là guide_login vì chưa xin đồng ý):
        # nhắc lại đúng câu mời sang Kê khai, không nhắc đăng nhập.
        return field_review.owner_ready_reply()
    # Người dân gõ/nói giữa lúc chờ → nhắc NGẮN đúng việc đang chờ + chip phao
    # (chip chỉ xuất hiện ở đây, không phải bước bắt buộc của flow).
    if proc.get("bcaPortal") and conv.get("bca_agency_pending"):
        # Chọn cơ quan chỉ qua thẻ phía trên (không nhận nói tên tỉnh/phường) — nhắc ngắn, không vẽ thêm thẻ.
        return Reply(*_fmt(vi.BCA_AGENCY_REMIND))
    if proc.get("bcaPortal") and conv.get("bca_case_pending"):
        # Đang hỏi Trường hợp: nhắc ngắn kèm lại các nút.
        r = Reply(*_fmt(vi.BCA_CASE_REMIND))
        r.chips = _bca_case_chips(proc)
        return r
    if conv.get("needed_login"):
        template = vi.WAIT_LOGIN_REMIND
    else:
        template = vi.WAIT_ATTACH_PORTAL_REMIND if proc.get("mode") == "attach" else vi.WAIT_PORTAL_REMIND
    r = Reply(*_fmt(template))
    chip_label = "Kiểm tra lại trang hiện tại"
    r.chips = [{"label": chip_label, "send": "__event:sso_success", "solid": True}]
    r.awaiting_events = ["sso_success"]
    return r


def _picked_doc_method(intent: Intent) -> str:
    """Rút phương thức gửi giấy tờ (qr|scan) từ intent: chip máy __action:doc_method:{value}
    HOẶC nói/gõ tự do (pick_doc_method). "" nếu không phải chọn cách."""
    if intent.kind == "pick_doc_method":
        return intent.value
    if intent.kind == "action" and intent.value == "doc_method":
        return str(intent.payload.get("value") or "")
    return ""


def _scan_pick_template(conv: dict, proc: dict) -> dict:
    """Câu hướng dẫn scan tại quầy, theo đúng checklist của BƯỚC hiện tại."""
    if proc.get("mode") != "attach":
        return vi.SCAN_PICK
    # Chỉ đổi câu khi checklist ĐANG có ô của bước chủ hồ sơ. KHÔNG được suy theo "nhiều hơn
    # một ô": chứng thực chữ ký và chứng thực giao dịch tài sản cũng là attach-only mà vốn
    # nhiều ô, đổi câu cho chúng là nói về căn cước chủ hồ sơ ở thủ tục không hề có thứ đó.
    docs = upload_service.docs_for_conversation(conv)
    owner_keys = guided.owner_doc_keys(proc)
    if owner_keys and any(str(doc.get("key") or "") in owner_keys for doc in docs):
        return vi.SCAN_PICK_OWNER
    # "Tất cả nhận thẳng là <ô>, không phân loại" CHỈ đúng khi checklist có đúng MỘT ô — khi đó
    # upload_session.classify bỏ qua phân loại thật. Checklist nhiều ô (chữ ký, giao dịch tài
    # sản, phân chia di sản) có phân loại → câu chung, không nói "không phân loại".
    if len(docs) == 1:
        return vi.SCAN_PICK_ATTACH
    return vi.SCAN_PICK


def _scan_pick_doc_name(conv: dict) -> str:
    """Tên ô duy nhất cho câu SCAN_PICK_ATTACH (template khác bỏ qua tham số này)."""
    docs = upload_service.docs_for_conversation(conv)
    return str(docs[0].get("name") or "giấy tờ") if len(docs) == 1 else ""


async def _apply_doc_method(conv: dict, method: str, *, reuse_session: bool) -> Reply | None:
    """Chọn/ĐỔI cách gửi giấy tờ. reuse_session=True (đang ở qr_waiting/collecting_docs) → GIỮ
    nguyên phiên upload hiện có (QR & scan cùng đẩy vào /upload/{sid} nên đổi qua lại KHÔNG mất
    file đã tải); =False (từ ask_doc_method) → tạo phiên mới. method lạ (profile ẩn) → None."""
    keep = reuse_session and conv.get("upload_session_id")
    if keep:
        # Phiên đi xuyên nhiều bước nhưng checklist thì theo bước: rút ô chỉ có nghĩa ở bước
        # trước trước khi hiện lại cho công dân.
        await upload_service.sync_for_conversation(conv)
    if method == "qr":
        conv["doc_method"] = "qr"
        conv["state"] = "qr_waiting"
        action = (upload_service.show_qr_action(conv["upload_session_id"]) if keep
                  else await upload_service.create_for_conversation(conv))
        r = Reply(*_fmt(vi.QR_WAITING))
        r.actions = [action]
        r.chips = [_switch_to_scan_chip(), *await _wallet_only_chips(conv)]
        return r
    if method == "scan":
        # Scan tại quầy = upload từ MÁY TÍNH — cùng phiên/classify/OCR/WS với QR, chỉ khác nguồn file.
        conv["doc_method"] = "scan"
        conv["state"] = "collecting_docs"
        if not keep:
            await upload_service.create_for_conversation(conv)
        proc = get_procedure(conv.get("procedure_key") or "") or {}
        template = _scan_pick_template(conv, proc)
        # Chọn tệp từ máy: mỗi đợt tệp tải lên + phân loại ngay, nhưng KHÔNG tự chốt (auto_run=False) — công dân
        # có thể chọn thêm nhiều đợt, tự bấm "Đã đưa đủ" như máy quét. Câu nhắc bấm nút chỉ nối cho client khai
        # supportsScanAutoRun (giữ nguyên câu cũ của bản chợ cũ); lượt Điều chỉnh giấy tờ có nút hoàn tất riêng.
        guide_done = _supports_scan_auto_run(conv) and not bool(conv.get("supplementing_documents"))
        r = Reply(*_fmt(template, note=vi.SCAN_AUTO_RUN_NOTE if guide_done else None,
                        doc_name=_scan_pick_doc_name(conv)))
        r.actions = [{
            "type": "pick_files",
            "session_id": conv["upload_session_id"],
            "auto_run": False,
        }]
        r.chips = [
            {"label": "📁 Chọn thêm tệp từ máy", "send": "__action:pick_files_again"},
            _switch_to_qr_chip(),
            _docs_done_chip(conv),
            *await _wallet_only_chips(conv),
        ]
        return r
    return None


async def _wallet_only_chips(conv: dict) -> list[dict]:
    """Nút chỉ-ví sau khi đã chọn cách gửi: chỉ khi phiên CHƯA có tệp nào (đã gửi thì hỏi ví ở lúc chốt giấy tờ)."""
    if not wallet_reuse.only_offer(conv, get_procedure(conv.get("procedure_key") or "") or {}):
        return []
    progress = await upload_service.progress_of(conv.get("upload_session_id") or "") or {}
    return [] if int(progress.get("files_count") or 0) else [wallet_reuse.only_chip()]


async def _handle_ask_doc_method(conv: dict, intent: Intent) -> Reply:
    method = _picked_doc_method(intent)
    if method in ("qr", "scan"):
        # Lượt bổ sung dùng lại chính upload session đang chứa danh sách tệp cũ.
        # Lượt cung cấp giấy tờ ban đầu vẫn tạo session mới như trước đây.
        reuse_session = bool(
            conv.get("supplementing_documents")
            and conv.get("supplement_reuse_session")
            and conv.get("upload_session_id")
        )
        return await _apply_doc_method(conv, method, reuse_session=reuse_session)
    if (intent.kind == "action" and intent.value == "docs_done"
            and conv.get("supplementing_documents")
            and conv.get("upload_session_id")):
        # Điều chỉnh có thể chỉ là XÓA bớt tệp. Không bắt công dân phải chọn QR/Scan
        # hoặc upload thêm trước khi chốt lại toàn bộ danh sách còn lại.
        await upload_service.complete_session(conv.get("upload_session_id") or "")
        return await _docs_complete(conv, intent.payload)
    if method == "profile":
        # Lấy dữ liệu đã lưu: hỏi SĐT làm chìa khoá tra (docs/08 §1.2).
        conv["awaiting"] = "profile_phone"
        return Reply(*_fmt(vi.PROFILE_ASK_PHONE))
    if intent.kind == "provide_phone" and conv.get("awaiting") == "profile_phone":
        conv["awaiting"] = None
        profile = await profile_service.lookup(intent.value)
        if profile and await profile_service.apply_to_conversation(conv, profile):
            # File đã lưu đổ vào phiên mới → chạy thẳng pipeline như vừa nhận đủ giấy tờ.
            r = await _docs_complete(conv)
            md, tts = _fmt(vi.PROFILE_APPLIED, count=len(profile.get("files", [])))
            r.display_md, r.tts_text = md, tts
            return r
        r = Reply(*_fmt(vi.PROFILE_NOT_FOUND, phone=intent.value))
        r.cards = [_doc_options_card()]
        return r
    # Không rõ → hỏi lại NGẮN kèm thẻ 2 cách ngay bên dưới (danh sách giấy tờ đã ở lượt trước).
    r = Reply(*_fmt(vi.ASK_DOC_METHOD_AGAIN))
    r.cards = [_doc_options_card()]
    return r


async def _ask_docs_again(conv: dict) -> Reply:
    """Phiên chưa có tệp nào thì không có gì để đọc/điền/đính: câu nói bị nghe nhầm thành "xong rồi"
    hay nút chốt bấm sớm đều chỉ quay lại bước gửi giấy tờ. Nút chốt đã khoá phiên trước khi tới đây
    (phiên khoá thì điện thoại tải lên bị 409) nên mở lại phiên."""
    sid = conv.get("upload_session_id") or ""
    if sid:
        await up_store.set_complete(sid, False)
    state = conv.get("state")
    if state == "qr_waiting":
        return await _handle_qr_waiting(conv, Intent("unknown"))
    if state == "collecting_docs":
        return await _handle_collecting_docs(conv, Intent("unknown"))
    r = Reply(*_fmt(vi.ASK_DOC_METHOD_AGAIN))
    r.cards = [_doc_options_card()]
    return r


async def _docs_complete(conv: dict, page_context: dict | None = None) -> Reply:
    """Chốt giấy tờ → chạy đúng nghiệp vụ của trang hiện tại.

    Pipeline xong đẩy `fields_ready`/`attach_ready` qua WS để FE lấy action tương ứng.
    """
    from app.channels.handfree.chat import pipeline_runner

    if hkd_tro_ly.attaching_docs(conv):
        return await hkd_tro_ly.attach_docs_complete(conv)

    proc = get_procedure(conv.get("procedure_key") or "") or {}
    attach_only = proc.get("mode") == "attach"
    # Extension mới phải buộc thao tác vào đúng trang. Nếu DOM chưa sẵn sàng thì giữ nguyên
    # phiên/tệp để thử lại, tuyệt đối không rơi về owner chỉ vì cờ owner_phase từ bước cũ.
    page_bound = bool(
        (conv.get("client_capabilities") or {}).get("supportsPageBoundDocsComplete")
    )
    captured_now = "pageContextCaptured" in (page_context or {})
    target = bac_ninh.docs_target(conv, proc, _resolve_docs_target(proc, page_context, conv))
    adjustment_target = _documents_adjustment_target(conv)
    if adjustment_target:
        # Lượt điều chỉnh phải chạy lại đúng pipeline của bước đã mở yêu cầu. Page context
        # chỉ dùng để chặn thao tác nhầm trang, không được đổi declaration thành attachment
        # (hoặc ngược lại) vì SPA còn giữ DOM của bước trước. Cổng 2-tab cùng trang
        # (samePageAttach) thì trang LUÔN đúng cho cả hai bước — bỏ chốt chặn nhầm trang.
        # Đính kèm bổ sung HkdOnline: máy đính kèm tự mở trang tải tệp từ bất kỳ trang nào của hồ sơ → không chặn.
        if (captured_now and page_bound and target != adjustment_target
                and adjustment_target != "business_attach"
                and not proc.get("samePageAttach") and not tpm.is_active(proc, conv)):
            conv["docs_target"] = adjustment_target
            conv["owner_phase"] = False
            conv["pipeline_status"] = (
                "waiting_attachment_page" if adjustment_target == "attachment"
                else "waiting_declaration_page"
            )
            if adjustment_target == "attachment" and await _adjustment_files_unchanged(conv):
                # Đã đính xong, danh sách tệp không đổi, trang đã rời Thành phần hồ sơ (thường đã sang bước nộp) → không có gì
                # để đính lại: trả về đúng bước đã xong thay vì bảo công dân quay lại trang đính kèm.
                return await _cancel_documents_adjustment(conv, vi.BUSINESS_ATTACH_MORE_NOTHING)
            if adjustment_target == "attachment":
                conv["state"] = "attaching"
                conv["attachment_plan_started"] = False
                return Reply(*_fmt(vi.WAIT_ATTACHMENT_PAGE))
            r = Reply(*_fmt(vi.DOCUMENT_ADJUSTMENT_WRONG_PAGE))
            r.chips = [_docs_done_chip(conv)]
            return r
        target = adjustment_target
        conv["docs_target"] = adjustment_target
        conv["owner_phase"] = False
    elif captured_now and page_bound and not target:
        conv["docs_target"] = ""
        conv["docs_page_context"] = _docs_page_context(page_context)
        conv["owner_phase"] = False
        conv["pipeline_status"] = "waiting_page_target"
        r = Reply(*_fmt(vi.DOCS_TARGET_UNKNOWN))
        r.chips = [_docs_done_chip(conv)]
        return r
    if target and not adjustment_target:
        target, _ = _remember_docs_target(conv, proc, page_context)
    else:
        target = target or str(conv.get("docs_target") or "")

    if not target and page_bound:
        conv["pipeline_status"] = "waiting_page_target"
        r = Reply(*_fmt(vi.DOCS_TARGET_UNKNOWN))
        r.chips = [_docs_done_chip(conv)]
        return r

    # Tương thích extension cũ chưa gửi page context. Đây chỉ là fallback legacy; extension
    # mới luôn đi qua nhánh target ở trên.
    if not target:
        owner_enabled = bool((proc.get("ownerInfo") or {}).get("enabled"))
        if _is_business_flow(proc):
            target = "business"
        elif attach_only:
            target = "attachment"
        elif owner_enabled and conv.get("owner_phase") and not conv.get("owner_info_done"):
            target = "owner"
        else:
            target = "declaration"
        conv["docs_target"] = target

    prog = await upload_service.progress_of(conv.get("upload_session_id") or "") or {}
    received, total = prog.get("received", 0), prog.get("total", 0)
    # Nhánh câu (đủ/thiếu) theo giấy BẮT BUỘC; nhưng SỐ HIỂN THỊ là TỔNG tệp (cả tuỳ chọn).
    files_count = prog.get("files_count", received)
    if not files_count:
        return await _ask_docs_again(conv)
    dispatch_key = f'{conv.get("upload_session_id") or ""}:{target}'
    if conv.get("pipeline_status") == "running" and conv.get("docs_dispatch_key") == dispatch_key:
        return Reply()  # WebSocket complete và nút bấm có thể tới sát nhau.
    conv["docs_dispatch_key"] = dispatch_key

    if target == "business_attach":
        # Chỉ lập kế hoạch đính kèm cho cả phiên; _business_attach_more_reply lọc còn tệp chưa đính.
        conv["state"] = "filling"
        conv["pipeline_status"] = "running"
        conv["business_action_started"] = False
        conv["business_result"] = None
        pipeline_runner.spawn(pipeline_runner.run_hkd_attach(
            conv["_id"], conv.get("upload_session_id") or "", conv.get("procedure_key") or "",
            _attachment_options(conv),
        ))
        return Reply(*_fmt(vi.BUSINESS_ATTACH_MORE_DOCS_COMPLETE, files_count=files_count))

    if target == "business":
        conv["state"] = "filling"
        conv["pipeline_status"] = "running"
        conv["business_action_started"] = False
        conv["business_result"] = None
        pipeline_runner.spawn(pipeline_runner.run_business_registration(
            conv["_id"], conv.get("upload_session_id") or "", conv.get("procedure_key") or "",
            _attachment_options(conv),
        ))
        docs_template = (vi.BUSINESS_DOCS_COMPLETE if proc.get("businessWorkflow") == "create"
                         else vi.BUSINESS_DOCS_COMPLETE_CHANGE)
        return Reply(*_fmt(
            docs_template,
            files_count=files_count,
            sid=conv.get("upload_session_id", ""),
        ))
    # Hai thủ tục chứng thực có hai cách nộp. Máy quầy đã chọn sẵn trong màn Cài đặt
    # (attachment_preferences.attachMode) thì áp luôn, KHÔNG hỏi giữa luồng; extension cũ
    # không gửi preference → vẫn hỏi + chip như trước để bản trên chợ không đổi hành vi.
    preset_split_note = False
    if target == "attachment" and wallet_reuse.should_offer(conv, proc):
        conv["docs_target"] = "attachment"
        return wallet_reuse.start(conv)
    if target == "attachment":
        mode_question, preset_split_note = _attach_mode_gate(conv, proc, files_count)
        if mode_question is not None:
            return mode_question

    if target == "owner":
        conv["auto_attach_after_fill"] = False
        if not _owner_info_enabled(conv, proc):
            conv["pipeline_status"] = "waiting_page_target"
            r = Reply(*_fmt(vi.DOCS_TARGET_UNKNOWN))
            r.chips = [_docs_done_chip(conv)]
            return r
        conv["owner_phase"] = True
        conv["owner_info_done"] = False
        conv["state"] = "owner_filling"
        conv["pipeline_status"] = "running"
        if adjustment_target == "owner":
            # Xong lượt điều chỉnh của bước chủ hồ sơ; để lại thì lần chốt giấy tờ ở Kê khai bị đưa nhầm về đây.
            _clear_documents_adjustment(conv)
        pipeline_runner.spawn(pipeline_runner.run_owner_info(
            conv["_id"], conv.get("upload_session_id") or "", conv.get("procedure_key") or ""))
        return Reply(*_fmt(vi.DOCS_COMPLETE_OWNER, files_count=files_count))

    if target == "declaration" and _eform_pending(conv, proc):
        return await _eform_start(conv, proc, files_count=files_count)

    if target == "declaration" and _account_anchor_pending(conv, proc, page_context):
        # Chờ tờ khai đổ xong dữ liệu tài khoản: đứng ở trạng thái chờ sang Kê khai để page_status kế tiếp của
        # watcher (khi khối người yêu cầu có dữ liệu) khởi chạy lượt trích, không bắt công dân bấm lại.
        conv["owner_phase"] = False
        conv["state"] = "owner_waiting_next"
        conv["pipeline_status"] = ""
        conv["main_processing_started"] = False
        tpl = vi.DOCS_COMPLETE_NEXT_STEP if received >= total else vi.DOCS_FORCED_MISSING
        r = Reply(*_fmt(tpl, received=received, total=total, files_count=files_count,
                        sid=conv.get("upload_session_id", "")))
        r = tpm.docs_received_reply(conv, proc, r, files_count, all_received=received >= total)
        return tu_phap_v2.docs_received_reply(conv, proc, r, files_count, all_received=received >= total)

    if target == "declaration":
        conv["owner_phase"] = False
        conv["state"] = "filling"
        conv["pipeline_status"] = "running"
        conv["main_processing_started"] = True
        # Extension page-bound đã xác nhận người dân bắt đầu từ Kê khai. Điền xong phải
        # tiếp tục chờ bước Thành phần hồ sơ, không rơi về nút rà soát thủ công cũ.
        conv["auto_attach_after_fill"] = bool(
            page_bound and get_attach_pipeline(conv.get("procedure_key") or "")
            and not conv.get("refill_keeps_attach")
            # Tài khoản phường tắt đính kèm thủ tục này (registry.ATTACH_OFF_BY_WARD): điền xong không tự đính.
            and not attach_off(conv)
        )
        pipeline_runner.spawn(pipeline_runner.run_process(
            conv["_id"], conv.get("upload_session_id") or "", conv.get("procedure_key") or ""))
        tpl = vi.DOCS_COMPLETE_NEXT_STEP if received >= total else vi.DOCS_FORCED_MISSING
        r = Reply(*_fmt(tpl, received=received, total=total, files_count=files_count,
                        sid=conv.get("upload_session_id", "")))
        r = tpm.docs_received_reply(conv, proc, r, files_count, all_received=received >= total)
        return tu_phap_v2.docs_received_reply(conv, proc, r, files_count, all_received=received >= total)

    # attachment: áp dụng cả thủ tục attach-only lẫn người dân đi thẳng tới bước Thành phần
    # hồ sơ của thủ tục điền form. Planner dùng attachment_context vừa thu từ đúng trang này.
    conv["owner_phase"] = False
    conv["auto_attach_after_fill"] = False
    conv["state"] = "attaching"
    conv["pipeline_status"] = "running"
    attach_options = ({"splitMode": conv.get("attach_mode") == "split"}
                      if conv.get("attach_mode") in ("merge", "split") else {})
    # samePageAttach: bảng đính kèm Bắc Ninh không đọc được qua collectAttachmentContext chung
    # (DOM checkbox + input file riêng) mà planner cũng không cần — chạy planner ngay.
    if proc.get("samePageAttach") or tpm.is_active(proc, conv) or not _wait_for_attachment_context(conv):
        if tpm.is_active(proc, conv):
            # Lượt điều chỉnh sau khi đã đính: đính lại toàn bộ ngay khi có kế hoạch mới.
            conv["tpm_attach_requested"] = True
        conv["attachment_plan_started"] = True
        pipeline_runner.spawn(pipeline_runner.run_attach(
            conv["_id"], conv.get("upload_session_id") or "", conv.get("procedure_key") or "",
            _attachment_options(conv, attach_options)))
    else:
        conv["pipeline_status"] = "waiting_attachment_page"
    r = Reply(*_fmt(vi.DOCS_COMPLETE_ATTACH, files_count=files_count,
                    sid=conv.get("upload_session_id", ""),
                    note=vi.ATTACH_MODE_PRESET_SPLIT if preset_split_note else None))
    return tu_phap_v2.attach_only_started(conv, proc, r)


async def _wallet_resume(conv: dict) -> Reply:
    """Xong bước Ví cá nhân → đi tiếp đúng luồng cũ: cổng gộp/tách rồi lập kế hoạch đính kèm."""
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    progress = await upload_service.progress_of(conv.get("upload_session_id") or "") or {}
    mode_question, _ = _attach_mode_gate(conv, proc, int(progress.get("files_count") or 0))
    if mode_question is not None:
        return mode_question
    conv["owner_phase"] = False
    conv["auto_attach_after_fill"] = False
    conv["docs_target"] = "attachment"
    conv["state"] = "attaching"
    return await _handle_attaching(conv, Intent("action", "request_attach", {}))


async def _wallet_back(conv: dict) -> Reply:
    """Chế độ "chỉ chọn giấy tờ trong Ví cá nhân" không lấy được giấy nào → về bước chọn cách gửi giấy tờ."""
    return _to_ask_doc_method(conv)


async def _wallet_only_start(conv: dict) -> Reply:
    """Nút "Chỉ chọn giấy tờ trong Ví cá nhân": đọc ví ngay, giấy chọn được vào phiên hồ sơ như tệp vừa gửi."""
    if not conv.get("upload_session_id"):
        await upload_service.create_for_conversation(conv)
    progress = await upload_service.progress_of(conv.get("upload_session_id") or "") or {}
    # Đã có tệp (công dân vừa gửi xong mới bấm nút cũ) → như lượt hỏi thường: có/không, đính cả giấy đã gửi.
    return wallet_reuse.start(conv, only=not int(progress.get("files_count") or 0))


async def _handle_wallet_reuse(conv: dict, intent: Intent) -> Reply:
    return await wallet_reuse.handle(conv, intent, _wallet_resume, _wallet_back)


async def _handle_choosing_attach_mode(conv: dict, intent: Intent) -> Reply:
    """Chọn gộp/tách cho thủ tục chứng thực rồi mới chạy attachment pipeline."""
    from app.channels.handfree.chat import pipeline_runner

    mode = ""
    if intent.kind == "action" and intent.value == "attach_mode":
        mode = str(intent.payload.get("value") or "")
    elif intent.kind == "action" and intent.value == "attach_mode_merge":
        mode = "merge"
    elif intent.kind == "action" and intent.value == "attach_mode_split":
        mode = "split"
    if _kiosk(conv):
        if intent.kind == "action" and intent.value == "kiosk_attach_later":
            return _kiosk_split_warning(conv, vi.KIOSK_ATTACH_LATER)
        if mode == "split":
            return _kiosk_split_warning(conv)
    if mode in ("merge", "split"):
        conv["attach_mode"] = mode
        conv["state"] = "attaching"
        if _wait_for_attachment_context(conv):
            conv["pipeline_status"] = "waiting_attachment_page"
        else:
            conv["pipeline_status"] = "running"
            conv["attachment_plan_started"] = True
            pipeline_runner.spawn(pipeline_runner.run_attach(
                conv["_id"], conv.get("upload_session_id") or "", conv.get("procedure_key") or "",
                _attachment_options(conv, {"splitMode": mode == "split"}),
            ))
        return Reply(*_fmt(vi.ATTACH_MODE_SELECTED, mode=(
            "mỗi tài liệu một hồ sơ riêng" if mode == "split" else "tất cả tài liệu trong một hồ sơ"
        )))

    if _kiosk(conv):
        return _kiosk_split_warning(conv)  # kiosk không có lựa chọn nhiều hồ sơ: hỏi lại đúng câu cảnh báo
    r = Reply(*_fmt(vi.ATTACH_MODE_ASK, files_count=0))
    r.chips = _attach_mode_chips()
    return r


def _reshow_qr_chip() -> dict:
    return {"label": "📱 Mở lại màn hình điện thoại", "send": "__action:reshow_qr"}


def _docs_done_chip(conv: dict) -> dict:
    # Nút chốt xử lý ngay trên MÁY TÍNH (cả QR lẫn scan) — khỏi cầm lại điện thoại. FE khoá nút
    # này tới khi phiên nhận ≥1 ảnh (docsReceived) nên hiện MỜ lúc chưa có ảnh; BE cũng từ chối
    # chốt khi 0 file → không xử lý phiên rỗng.
    return {
        "label": _docs_done_label_for_conv(conv),
        "send": "__action:docs_done",
        "solid": True,
    }


def _supplement_documents_chip() -> dict:
    return {
        "label": "🗂️ Điều chỉnh giấy tờ",
        "send": "__action:add_documents",
    }


async def _start_documents_adjustment(conv: dict, target: str, *, finish_action: str | None = None,
                                      finish_detail: str | None = None) -> Reply:
    """Mở lại cùng phiên giấy tờ và ghi target để lần chốt chạy đúng pipeline."""
    if target not in _DOCUMENT_ADJUSTMENT_LABELS:
        return Reply(*_fmt(vi.DOCS_TARGET_UNKNOWN))

    if not conv.get("supplementing_documents"):
        conv["documents_adjustment_return"] = {
            "conv": deepcopy({k: conv.get(k) for k in _ADJUSTMENT_KEYS}),
            "chips": deepcopy((conv.get("last_reply") or {}).get("chips") or []),
        }
    sid = str(conv.get("upload_session_id") or "")
    session = await up_store.reopen_for_supplement(sid) if sid else None
    if not session:
        conv["upload_session_id"] = None
    back = conv.get("documents_adjustment_return")
    if session and isinstance(back, dict) and "fids" not in back:
        # Tệp có sẵn lúc mở điều chỉnh: chốt lại mà danh sách y nguyên thì biết là không có gì để đính lại.
        back["fids"] = [_upload_fid(f) for f in session.get("files") or []]

    conv["state"] = "ask_doc_method"
    conv["doc_method"] = None
    conv["docs_target"] = target
    conv["documents_adjustment_target"] = target
    conv["docs_dispatch_key"] = ""
    conv["owner_phase"] = False
    conv["auto_attach_after_fill"] = False
    conv["main_processing_started"] = False
    conv["attachment_plan_started"] = False
    conv["attach_plan"] = []
    conv["attach_errors"] = []
    conv["attach_fail_streak"] = 0
    conv["attach_trace_request_id"] = None
    conv["attach_done"] = False
    conv["pipeline_status"] = ""
    conv["pipeline_error"] = ""
    conv["awaiting_events"] = []
    conv["supplementing_documents"] = True
    conv["supplement_reuse_session"] = bool(session)
    if session:
        # Đã qua bước chủ hồ sơ rồi mới mở lại chỗ tải giấy: checklist phải chỉ còn giấy tờ
        # của bước hiện tại, không hiện lại ô căn cước công dân đã dùng để điền form.
        await upload_service.sync_for_conversation(conv, session)
    if target == "owner":
        # Bước Thông tin chủ hồ sơ: chốt lại thì đọc lại giấy tờ và điền lại khối chủ hồ sơ (nhánh owner của
        # _docs_complete), cùng phiên giấy tờ — tệp đã gửi còn nguyên, công dân chỉ thêm / bớt.
        conv["owner_phase"] = True
        conv["owner_info_done"] = False
        conv["owner_fields"] = []
        conv.pop("owner_review", None)
    if target == "business":
        # Đọc lại giấy tờ rồi điền lại các khối HkdOnline; trợ lý hỏi đáp (nếu bật) chạy lại vòng bổ sung theo giấy mới.
        conv.pop("hkd", None)
        conv["hkd_checked"] = False
        conv["business_action_started"] = False
        conv["business_result"] = None
        conv.pop("business_refill_only", None)
    if target == "business_attach":
        conv["business_action_started"] = False
        conv["business_result"] = None
        conv["business_attach_only"] = True
    if target == "declaration":
        # Kết quả cũ chỉ dùng để hiển thị form hiện tại. Lượt chốt sau phải tạo trace mới
        # và nhận fields mới từ OCR/LLM, không được phát lại cache cũ.
        conv["fields"] = []
        conv["fill_report"] = {}
        conv["trace_request_id"] = None
    _clear_attach_action(conv)

    template = (vi.ATTACH_SUPPLEMENT_ASK if session
                else vi.ATTACH_SUPPLEMENT_SESSION_EXPIRED)
    finish_action = finish_action or _DOCUMENT_ADJUSTMENT_LABELS[target].removeprefix("✅ ")
    finish_detail = finish_detail or (
        "tôi sẽ đọc lại toàn bộ danh sách giấy tờ và điền lại tờ khai"
        if target == "declaration"
        else "tôi sẽ đọc lại giấy tờ và điền lại thông tin chủ hồ sơ"
        if target == "owner"
        else "tôi sẽ đọc lại giấy tờ, điền lại các khối dữ liệu và chỉ đính thêm tệp mới"
        if target == "business"
        else "tôi chỉ đính thêm các tệp mới vào hồ sơ đang mở, không điền lại thông tin"
        if target == "business_attach"
        else "tôi sẽ kiểm tra toàn bộ danh sách còn lại và tự bỏ qua những tệp đã có trên hồ sơ"
    )
    r = Reply(*_fmt(
        template,
        session_id=sid,
        finish_action=finish_action,
        finish_detail=finish_detail,
    ))
    r.cards = [_doc_options_card()]
    if session:
        # Hiện ngay danh sách cũ + CTA hoàn tất. QR/Scan chỉ là lựa chọn nếu công dân
        # muốn THÊM tệp; trường hợp chỉ xóa bớt có thể chốt luôn tại đây.
        r.chips = [_docs_done_chip(conv)]
        r.actions = [{"type": "resume_upload_session", "session_id": sid}]
    return r


async def _reattach_now(conv: dict) -> Reply:
    """"Đính kèm lại" sau khi đã đính (user 19/11/2026): CHỈ chạy lại bước đính kèm với đúng các tệp đang có trong phiên —
    như mở "Điều chỉnh giấy tờ" rồi bấm ngay "Hoàn tất điều chỉnh, đính kèm lại" (lập lại kế hoạch theo cài đặt tách
    giấy, gỡ tệp cũ không thuộc lượt mới, bỏ qua tệp đã có), không hỏi xác nhận, không điền lại tờ khai. Không gửi ngữ
    cảnh trang: eForm Nth Bộ Công an có form kê khai + bảng đính kèm cùng trang, chốt chặn "sai trang" sẽ giữ lại.
    Phiên giấy tờ đã hết hạn → giữ câu mời tải lại giấy như lượt điều chỉnh thường."""
    reply = await _start_documents_adjustment(conv, "attachment")
    sid = str(conv.get("upload_session_id") or "")
    if not (sid and conv.get("supplement_reuse_session")):
        return reply
    await upload_service.complete_session(sid)
    return await _docs_complete(conv)


def _docs_adjust_refills(proc: dict | None) -> bool:
    """Thủ tục Bộ Công an có form kê khai + bảng đính kèm cùng trang (registry docsAdjustRefill, user 20/11/2026):
    "Điều chỉnh giấy tờ" chốt xong là ĐIỀN LẠI tờ khai, không đính lại — "đính kèm lại" là lệnh riêng (_reattach_now)."""
    return bool((proc or {}).get("docsAdjustRefill")) and (proc or {}).get("mode") != "attach"


async def _start_refill_adjustment(conv: dict) -> Reply:
    """Mở "Điều chỉnh giấy tờ" đích tờ khai (docsAdjustRefill). Đã đính rồi thì tệp vẫn nằm trên bảng của trang: giữ
    attach_done, lượt điền lại xong không tự đính lại (refill_keeps_attach → fill_report kết luận luôn)."""
    attached = bool(conv.get("attach_done"))
    reply = await _start_documents_adjustment(
        conv, "declaration",
        finish_detail=("tôi sẽ đọc lại toàn bộ danh sách giấy tờ và điền lại tờ khai; tệp đã đính trên trang giữ "
                       "nguyên, muốn đính lại thì nói Đính kèm lại" if attached else None),
    )
    if attached:
        conv["attach_done"] = True
        conv["refill_keeps_attach"] = True
    return reply


def _refill_keeps_attach_ready(conv: dict, proc: dict | None) -> None:
    """"Điền lại tờ khai" ở thủ tục docsAdjustRefill trên cổng dancuquocgia (form + bảng cùng trang): đích là tờ khai dù
    lượt đính đã đổi docs_target; đã đính xong thì lượt điền lại không đính lại. eForm Nth đi _bca_nth_refill_ready."""
    if not _docs_adjust_refills(proc) or _bca_nth(proc):
        return
    conv["docs_target"] = "declaration"
    if conv.get("attach_done"):
        conv["auto_attach_after_fill"] = False
        conv["refill_keeps_attach"] = True


def refill_at_done(proc: dict | None) -> bool:
    """Bước cuối (đã đính, sắp nộp) điền lại tờ khai được tại chỗ: form kê khai còn trên trang cùng bảng đính kèm (eForm Nth
    Bộ Công an, thủ tục docsAdjustRefill). Thủ tục đính ở trang riêng thì không (lệnh điền lại ở bước này bị nuốt)."""
    return _bca_nth(proc) or _docs_adjust_refills(proc)


def _refill_chip() -> dict:
    return {"label": "🔁 Điền lại thông tin", "send": "__action:refill"}


def redo_chips(conv: dict, proc: dict | None) -> list[dict]:
    """Nút làm lại của bước sau điền, đúng việc bước đó làm được: điền lại tờ khai / điều chỉnh giấy tờ / đính kèm lại.
    Dùng khi công dân nói "làm lại" chưa rõ việc nào mà màn hình không còn nút làm lại (bước cuối chỉ còn Nộp hồ sơ)."""
    state = conv.get("state")
    if conv.get("submitted_completed") or state not in {"reviewing", "attaching", "done"}:
        return []
    if state != "done":
        return [_refill_chip(), _supplement_documents_chip()]
    chips = [_refill_chip()] if refill_at_done(proc) else []
    chips.append(_supplement_documents_chip())
    if conv.get("attach_done"):
        chips.append(_reattach_chip())
    return chips


def _bca_done_redo_chips(conv: dict, proc: dict) -> list[dict]:
    """Nút nhỏ cạnh Nộp hồ sơ khi đã đính (form + bảng cùng trang): điền lại / điều chỉnh giấy tờ / đính kèm lại vẫn còn
    trên màn hình sau khi tích cam kết, không phải gõ lệnh."""
    if conv.get("state") != "done" or not conv.get("attach_done") or not refill_at_done(proc):
        return []
    return redo_chips(conv, proc)


def _reattach_chip() -> dict:
    return {"label": "📎 Đính kèm lại", "send": "__action:reattach"}


# Chip ĐỔI cách gửi giấy tờ (chỉ 2 cách vì profile đã ẩn) — send GIỐNG card doc_options nên đi qua
# đường lệnh máy tất định có sẵn, KHÔNG cần sửa FE. Đổi qua lại GIỮ nguyên phiên upload (QR & scan
# cùng đẩy vào /upload/{sid}) → file đã tải không mất.
def _switch_to_scan_chip() -> dict:
    return {"label": "🖨️ Đổi sang Scan tại quầy", "send": '__action:doc_method:{"value":"scan"}'}


def _switch_to_qr_chip() -> dict:
    return {"label": "📱 Đổi sang chụp điện thoại", "send": '__action:doc_method:{"value":"qr"}'}


async def _handle_qr_waiting(conv: dict, intent: Intent) -> Reply:
    # Đổi sang cách khác (scan) giữa chừng → giữ nguyên phiên (file đã tải còn).
    method = _picked_doc_method(intent)
    if method in ("qr", "scan") and method != conv.get("doc_method"):
        return await _apply_doc_method(conv, method, reuse_session=True)
    if intent.kind == "event" and intent.value == "mobile_connected":
        conv["state"] = "collecting_docs"
        proc = get_procedure(conv.get("procedure_key") or "") or {}
        template = vi.MOBILE_CONNECTED_ATTACH if proc.get("mode") == "attach" else vi.MOBILE_CONNECTED
        r = Reply(*_fmt(template))
        r.chips = [_reshow_qr_chip(), _switch_to_scan_chip(), _docs_done_chip(conv)]
        return r
    if intent.kind == "event" and intent.value == "docs_complete":
        return await _docs_complete(conv, intent.payload)
    if intent.kind == "action" and intent.value == "docs_done":
        # Phiên có thể đã chứa tệp từ trước. Công dân đổi ý sau khi mở QR thì được chốt
        # ngay, không bắt buộc phải quét thêm. _docs_complete tự chọn điền hay đính kèm
        # theo đúng trang/target hiện tại.
        await upload_service.complete_session(conv.get("upload_session_id") or "")
        return await _docs_complete(conv, intent.payload)
    if intent.kind == "action" and intent.value == "reshow_qr":
        r = Reply(*_fmt(vi.QR_WAITING))
        r.actions = [upload_service.show_qr_action(conv["upload_session_id"])]
        return r
    # Chưa quét → nhắc lại + hiện lại QR.
    r = Reply(*_fmt(vi.QR_WAITING))
    if conv.get("upload_session_id"):
        r.actions = [upload_service.show_qr_action(conv["upload_session_id"])]
    return r


def _resend_docs_chip() -> dict:
    return {"label": vi.OWNER_RESEND_DOCS_CTA, "send": "__action:resend_docs"}


def _resend_docs(conv: dict) -> Reply:
    """"📷 Gửi lại giấy tờ" sau lượt trích lỗi / bị chặn (giấy tờ của người khác chủ tài khoản VNeID): như nút cùng tên ở
    bước chủ hồ sơ tư pháp (resend_owner_docs) — bỏ phiên giấy tờ cũ, về bước chọn cách gửi (Chụp bằng điện thoại / Scan
    tại quầy) kèm danh sách giấy cần đưa. Trước đây nút này chỉ hiện lại QR của phiên cũ (user 20/11/2026: "gửi lại giấy
    tờ thì phải có chọn như tư pháp"). Giữ tệp cũ để xoá bớt thì dùng "Điều chỉnh giấy tờ"."""
    conv["upload_session_id"] = None
    conv["doc_method"] = None
    conv["supplementing_documents"] = False
    conv["pipeline_status"] = ""
    conv["pipeline_error"] = ""
    conv["pipeline_blocked"] = {}
    conv["fields"] = []
    return _to_ask_doc_method(conv)


async def _handle_collecting_docs(conv: dict, intent: Intent) -> Reply:
    if conv.get("pipeline_status") == "error" and intent.kind == "action":
        # Hai nút của câu báo lỗi / chặn lượt trích (_handle_filling, pipeline_error).
        if intent.value == "resend_docs":
            return _resend_docs(conv)
        if intent.value == "add_documents":
            target = conv.get("docs_target")
            return await _start_documents_adjustment(
                conv, target if target in _DOCUMENT_ADJUSTMENT_LABELS else "declaration")
    if intent.kind == "action" and intent.value == "pick_files_by_hand" and conv.get("doc_method") == "scan":
        r = Reply(*_fmt(vi.PICK_FILES_BY_HAND))
        r.chips = [{"label": "📁 Chọn thêm tệp từ máy", "send": "__action:pick_files_again", "solid": True}]
        return r
    # Đổi sang cách khác (qr↔scan) giữa chừng → giữ nguyên phiên (file đã tải còn).
    if (intent.kind == "action" and intent.value == "request_attach"
            and conv.get("docs_target") == "declaration"):
        return Reply(*_fmt(vi.ATTACH_REQUEST_ON_DECLARATION))
    method = _picked_doc_method(intent)
    if method in ("qr", "scan") and method != conv.get("doc_method"):
        return await _apply_doc_method(conv, method, reuse_session=True)
    if intent.kind == "event" and intent.value == "docs_complete":
        return await _docs_complete(conv, intent.payload)
    # Giấy tờ đang gom để ĐÍNH KÈM: "đính kèm đi" = đúng việc của nút "Đã đưa đủ giấy tờ, đính kèm đi" (nhãn
    # theo docs_target "attachment") → chốt như bấm nút; phiên 0 tệp thì _docs_complete tự từ chối.
    if intent.kind == "action" and (intent.value == "docs_done" or (
            intent.value == "request_attach" and conv.get("docs_target") == "attachment")):
        # Người dân chốt "đã đủ" (nhánh scan / checklist chưa đếm đủ vì PDF gộp trang).
        await upload_service.complete_session(conv.get("upload_session_id") or "")
        return await _docs_complete(conv, intent.payload)
    if intent.kind == "action" and intent.value == "pick_files_again":
        r = Reply(*_fmt(vi.PICK_FILES_AGAIN))
        r.actions = [{
            "type": "pick_files",
            "session_id": conv["upload_session_id"],
            "auto_run": False,  # chờ công dân bấm "Đã đưa đủ" (xem _apply_doc_method)
        }]
        r.chips = [_switch_to_qr_chip(), _docs_done_chip(conv)]
        return r
    if intent.kind == "action" and intent.value == "reshow_qr":
        r = Reply(*_fmt(vi.QR_WAITING))
        r.actions = [upload_service.show_qr_action(conv["upload_session_id"])]
        return r
    if conv.get("doc_method") == "scan":
        proc = get_procedure(conv.get("procedure_key") or "") or {}
        template = _scan_pick_template(conv, proc)
        r = Reply(*_fmt(template, doc_name=_scan_pick_doc_name(conv)))
        r.chips = [
            {"label": "📁 Chọn thêm tệp từ máy", "send": "__action:pick_files_again"},
            _switch_to_qr_chip(),
            _docs_done_chip(conv),
        ]
        return r
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    template = vi.MOBILE_CONNECTED_ATTACH if proc.get("mode") == "attach" else vi.MOBILE_CONNECTED
    r = Reply(*_fmt(template))
    r.chips = [_reshow_qr_chip(), _switch_to_scan_chip(), _docs_done_chip(conv)]
    return r


_SKIPPED_NOTE_ITEMS = 4
_SKIPPED_NOTE_ITEM_CHARS = 240


def attach_skipped_note(conv: dict) -> str:
    """Lý do planner bỏ tệp / dòng còn thiếu tệp: mỗi ý một dòng (ATTACH_PLAN_SKIPPED_NOTE thêm ⚠️ đầu dòng), bỏ ý
    trùng, ý quá dài thì cắt ở ranh giới từ — cắt cả chuỗi theo số ký tự từng làm câu đứt giữa chữ."""
    items: list[str] = []
    for raw in conv.get("attach_errors") or []:
        text = " ".join(str(raw or "").split())
        if not text or text in items:
            continue
        if len(text) > _SKIPPED_NOTE_ITEM_CHARS:
            text = text[:_SKIPPED_NOTE_ITEM_CHARS].rsplit(" ", 1)[0].rstrip(",;:—-") + "…"
        items.append(text)
    return "\n\n⚠️ ".join(items[:_SKIPPED_NOTE_ITEMS])


# Ô gõ / ô ngày Form.io mà extension xoá được (clear) — ô chọn, ô lưới không có đường xoá.
_REFILL_CLEARABLE_COMPS = {"dom-input", "dom-date", "dom-datetime"}


def _with_refill_cleanup(conv: dict, fields: list) -> list:
    """Điền lại sau khi điều chỉnh giấy tờ chỉ GHI ĐÈ ô có giá trị mới: ô bộ giấy cũ có mà bộ mới không có vẫn giữ giá
    trị cũ, xe trợ lý đã thêm vào danh sách vẫn nằm đó → tờ khai lẫn dữ liệu hai bộ giấy. Ghi nhớ những gì CHÍNH trợ lý
    điền ở lượt trước (conv["filled_before"], sống theo phiên vì "Điền lại" xoá conv["fields"]) rồi:
      - ô gõ / ô ngày lượt trước có, lượt này không có → phát lệnh xoá (clear, extension đã hỗ trợ);
      - bản ghi trợ lý đã thêm vào danh sách (skipIfListed, vd biển số xe) mà lượt này không còn → removeListed để
        extension bấm nút xoá dòng của cổng. Bản extension chưa biết khoá này thì bỏ qua, giữ hành vi cũ.
    Ô của panel thêm bản ghi (cùng tiền tố với nút dom-click) không xoá: panel đóng sau khi thêm."""
    key = conv.get("procedure_key") or ""
    before = conv.get("filled_before") or {}
    if before.get("procedure") != key:
        before = {}
    items = [f for f in fields if isinstance(f, dict) and f.get("name")]
    clicks = [f for f in items if f.get("comp") == "dom-click"]
    panels = tuple(dict.fromkeys([
        *(str(p) for p in before.get("panels") or []),
        *(re.sub(r"\[[^\]]*\]$", "", str(f.get("waitName") or f["name"])) + "[" for f in clicks),
    ]))
    listed_now = [str(f["skipIfListed"]) for f in clicks if f.get("skipIfListed")]
    listed_before = [str(v) for v in before.get("listed") or []]
    out = []
    for f in fields:
        stale = [v for v in listed_before if v not in listed_now]
        if isinstance(f, dict) and f.get("comp") == "dom-click" and f.get("skipIfListed") and stale:
            f = {**f, "removeListed": stale}
        out.append(f)
    names_now = {f["name"] for f in items}
    for name, comp in (before.get("names") or {}).items():
        if name not in names_now and comp in _REFILL_CLEARABLE_COMPS and not name.startswith(panels):
            out.append({"name": name, "comp": comp, "value": "", "clear": True})
    conv["filled_before"] = {
        "procedure": key,
        "names": {f["name"]: f.get("comp") for f in items
                  if f.get("comp") in _REFILL_CLEARABLE_COMPS and not f.get("clear") and f.get("value") not in (None, "")},
        "listed": list(dict.fromkeys([*listed_before, *listed_now]))[-20:],
        "panels": list(panels),
    }
    return out


def _fill_fields_reply(conv: dict) -> Reply:
    fields = conv.get("fields") or []
    conv["fields_dispatched"] = True  # lượt đồng bộ sau khi nối lại không phát lệnh điền lần hai
    r = Reply(*_fmt(vi.FILL_READY, count=len(fields)))
    # hợp đồng CŨ nguyên xi (docs/00 §4); thêm lệnh dọn dữ liệu của lượt điền trước khi điền lại
    r.actions = [{"type": "fill_fields", "fields": _with_refill_cleanup(conv, fields)}]
    if conv.get("trace_request_id"):
        r.actions[0]["formSnapshot"] = form_snapshot_config(conv["trace_request_id"])
        if conv.get("second_pass"):
            # Điền xong sidebar hỏi kết quả điền đợt 2 của lượt này rồi ghi lại các ô lớp soát sửa.
            r.actions[0]["secondPass"] = {"requestId": conv["trace_request_id"]}
    proc = get_procedure(conv.get("procedure_key") or "")
    if tpm.is_active(proc, conv):
        r.actions[0]["toolAccount"] = tpm.tool_account(conv)
    review = field_review.fill_action_extra(conv, proc)
    if review:
        # Tô xanh / cam / đỏ thay vì vàng / đỏ → câu cũng đổi; lệnh điền giữ nguyên.
        actions = r.actions
        r = field_review.fill_ready_reply(len(fields))
        r.actions = actions
        r.actions[0]["fieldReview"] = review
        r = tpm.fill_started_reply(conv, proc, r)
    r = bac_ninh.fill_started_reply(conv, proc, r)
    return tu_phap_v2.fill_started_reply(conv, proc, r)


def _owner_fields_reply(conv: dict) -> Reply:
    fields = conv.get("owner_fields") or []
    conv["owner_fields_dispatched"] = True
    if not fields:
        conv["owner_info_done"] = True
        conv["state"] = "owner_waiting_next"
        return Reply(*_fmt(vi.OWNER_FIELDS_EMPTY))
    matched = bool((conv.get("owner_match") or {}).get("matched"))
    # Khi đã đối chiếu đúng người, điền lặng lẽ rồi chỉ báo một lần theo kết quả thật từ FE.
    # Tránh hai bubble liên tiếp kiểu "tìm thấy 3 thông tin" rồi "đã điền 2 mục".
    # Có vòng hỏi bổ sung thì báo cáo điền sẽ mở vòng hỏi ngay → câu "công dân điền giúp em" là thừa.
    proc = get_procedure(conv.get("procedure_key") or "")
    quiet = matched or owner_review.enabled(conv, proc)
    r = Reply() if quiet else Reply(*_fmt(vi.OWNER_FIELDS_UNMATCHED))
    r.actions = [{"type": "fill_owner_fields", "fields": fields}]
    return r


def _join_owner_labels(labels: list[str]) -> str:
    labels = [str(label).strip() for label in labels if str(label).strip()]
    if not labels:
        return "các thông tin trên trang"
    if len(labels) == 1:
        return labels[0]
    return ", ".join(labels[:-1]) + " và " + labels[-1]


def _owner_info_enabled(conv: dict, proc: dict) -> bool:
    """Điền chủ hồ sơ tự động: bật thật trong registry, HOẶC bật qua luồng quét sớm.

    Tách hai đường vì `ownerInfo.enabled` áp cho mọi client: bật nó cho thủ tục attach-only
    sẽ khiến extension cũ nhận giấy tờ ở bước 1 rồi kẹt (không có bước kê khai để đi tiếp).
    """
    if (proc.get("ownerInfo") or {}).get("enabled"):
        return True
    return guided.owner_scan_enabled(conv, proc)


def _guided_blocked_reply(conv: dict, proc: dict, payload: dict, phase: str) -> Reply:
    """Cổng không cho qua bước: đọc lại NGUYÊN VĂN lời cổng báo rồi mời bấm lại.

    Toast của cổng nằm ở góc màn hình và tự tắt sau vài giây — công dân thường không kịp đọc,
    nên không nói lại thì họ chỉ thấy "bấm mà không có gì xảy ra".
    """
    message = str(payload.get("message") or "").strip()
    if message:
        r = Reply(*_fmt(vi.GUIDED_STEP_BLOCKED, portal_message=message))
    else:
        r = Reply(*_fmt(vi.GUIDED_ATTACH_STEP_STUCK if phase == guided.ATTACHMENT else vi.GUIDED_STEP_STUCK))
    chip = guided.cta_chip_for(proc, phase)
    if chip:
        r.chips = [chip]
    return r


def _guided_result_step_reply(conv: dict, proc: dict) -> Reply:
    """Bước Thông tin nhận kết quả.

    Tư pháp form cũ: gạt sẵn cách mặc định của registry (bản giấy có đóng dấu — cách đa số công dân chọn) rồi mời
    đổi. Thủ tục khác: hiện thẻ các cách nhận nhưng KHÔNG gạt sẵn công tắc nào. Công dân bấm/nói một cách thì trợ
    lý CHỈ gạt đúng công tắc đó (_pick_result_method_reply) — địa chỉ, người nhận thì công dân tự điền, điền hộ mà
    sai là kết quả đi lạc chỗ. `default` của registry còn dùng cho khung tách hồ sơ (tab phụ không hỏi được BE).
    Tài khoản phường chọn sẵn trực tuyến (procedure_registry.result_online_default) thì gạt sẵn cách trực tuyến ở mọi
    thủ tục có cách đó (khung tách hồ sơ cũng vậy).

    Client chưa có engine gạt công tắc → giữ nguyên câu hướng dẫn cũ (ba cách, tự bấm).
    """
    if not guided.result_methods_enabled(conv, proc):
        r = Reply(*_fmt(vi.GUIDED_RESULT_STEP, **guided.step_labels(proc)))
        r.chips = [guided.submit_cta_chip()]
        return r
    default = guided.preferred_result_method(conv, proc) or {}
    # Cổng Bộ Y tế (selfSubmit) cũng chọn sẵn: chính cổng đã để sẵn cách mặc định, trợ lý chỉ chốt lại cho thẻ khớp trang.
    # Tài khoản phường chọn sẵn trực tuyến (vd Hạp Lĩnh Bắc Ninh): mọi thủ tục có cách trực tuyến đều chọn sẵn cách đó.
    online = guided.online_result_method(conv, proc)
    if (field_review.legacy_wizard(proc) or guided.self_submit(proc) or online) and default.get("key"):
        key = str(default["key"])
        conv["result_method"] = key
        conv["result_method_autopick"] = key  # báo cáo gạt xong của lượt chọn sẵn này không nói lại "Đã chọn…"
        r = Reply(*_fmt(vi.GUIDED_RESULT_PICK, note=guided.result_hint(proc), label=str(default.get("label") or ""),
                        **guided.step_labels(proc)))
        r.cards = [guided.result_methods_card(proc, key)]
        action = guided.select_result_method_action(proc, key)
        r.actions = [action] if action else []
        r.chips = guided.result_chips(proc)
        return r
    conv["result_method"] = ""
    r = Reply(*_fmt(vi.GUIDED_RESULT_CHOOSE, **guided.step_labels(proc)))
    r.cards = [guided.result_methods_card(proc, "")]
    # Vẫn có nút Gửi hồ sơ: công dân có thể gạt ngay trên trang; chưa chọn gì thì cổng chặn và trợ lý
    # đọc lại lời cổng báo (guided_submit_report).
    r.chips = [guided.submit_cta_chip()]
    return r


def _pick_result_method_reply(conv: dict, proc: dict, intent: Intent) -> Reply:
    """Công dân bấm sang cách khác → gạt đúng công tắc đó, giữ thẻ đang chọn cho khớp trang."""
    key = str(intent.payload.get("method") or "")
    method = guided.result_method(proc, key)
    if not method:
        return Reply()
    conv["result_method"] = key
    conv.pop("result_method_autopick", None)  # công dân tự chọn → báo cáo gạt xong nói như thường
    r = Reply()
    r.cards = [guided.result_methods_card(proc, key)]
    action = guided.select_result_method_action(proc, key)
    r.actions = [action] if action else []
    r.chips = guided.result_chips(proc)
    return r


def _result_method_report_reply(conv: dict, proc: dict, intent: Intent) -> Reply:
    """FE báo kết quả gạt công tắc. Không gạt được thì nói thẳng để công dân tự gạt — im lặng
    là họ ngồi chờ một cú bấm không bao giờ xảy ra."""
    if conv.get("submit_clicked_at") or conv.get("submitted_completed"):
        # Báo cáo gạt công tắc đến MUỘN sau khi hồ sơ đã gửi → "✓ Đã chọn …" lúc này là sai chuyện,
        # lời đúng là "đã gửi/nộp hồ sơ" (đường submit_clicked / submitted lo).
        return Reply()
    key = str(intent.payload.get("method") or conv.get("result_method") or "")
    method = guided.result_method(proc, key) or {}
    label = str(method.get("label") or "")
    labels = guided.step_labels(proc)
    hint = guided.result_hint(proc)
    self_submit = guided.self_submit(proc)
    autopick = conv.pop("result_method_autopick", "")
    if (intent.payload.get("ok") and key == autopick and not method.get("needsInput")
            and not intent.payload.get("missing")):
        return Reply()  # câu chọn sẵn đã nói "đang chọn … Kiểm tra xong → bấm Gửi hồ sơ"
    if not intent.payload.get("ok"):
        if self_submit:
            r = Reply(*_fmt(vi.GUIDED_RESULT_SELECT_FAILED, note=hint, label=label, **labels))
        else:
            # Câu này đã tự chỉ sang nút Gửi hồ sơ, không nối thêm câu chốt nữa cho khỏi lặp.
            r = Reply(*_fmt(vi.GUIDED_RESULT_FAILED, label=label, **labels))
    else:
        # Ô bắt buộc còn trống do FE đọc THẲNG trên trang (dấu * của chính cổng), không khai
        # cứng ở đây: cổng còn đổi, và chỉ cách đòi thêm thông tin mới được FE soi.
        missing = [str(x).strip() for x in (intent.payload.get("missing") or []) if str(x).strip()]
        if missing:
            text = _join_owner_labels(missing)
            r = Reply(*_fmt(vi.GUIDED_RESULT_MISSING, note=hint, label=label,
                            missing_note=text, missing_tts=text, **labels))
        elif method.get("needsInput"):
            tpl = vi.GUIDED_RESULT_HOME_POSTAL if self_submit else vi.GUIDED_RESULT_NEEDS_INPUT
            r = Reply(*_fmt(tpl, note=hint, label=label, **labels))
        else:
            r = Reply(*_fmt(vi.GUIDED_RESULT_PICKED, note=hint, label=label, **labels))
    # Gắn lại thẻ ở lượt CÓ CHỮ này: lượt bấm chọn là Reply rỗng nên router không lưu nó vào
    # last_reply — dựng lại sidebar sau điều hướng mà chỉ có lượt rỗng thì mất đường đổi cách.
    r.cards = [guided.result_methods_card(proc, key)]
    r.chips = guided.result_chips(proc)
    return r


def next_step_by_voice(conv: dict, message: str, page_context: dict | None) -> Intent | None:
    """Câu NÓI về chuyển bước trên wizard cổng → lệnh tất định. None = không phải / không đúng trang
    → bộ phân loại như thường.

    - Thành phần hồ sơ + "sang bước tiếp theo / bước nhận kết quả" → bấm hộ "Bước tiếp theo" (như nút
      "Xong, sang bước nhận kết quả →"; công dân đính kèm tay trên cổng thì không có nút đó để nói).
    - Thông tin nhận kết quả + "gửi hồ sơ / nộp hồ sơ" → chỉ NHẮC công dân tự bấm (nộp hồ sơ không chạy
      bằng lời, xem _VOICE_BLOCKED_SENDS). Không bắt thì bộ phân loại khớp nhầm câu này vào nút cách
      nhận kết quả đang hiện → trợ lý báo "Đã chọn …" ngay lúc công dân muốn gửi.

    Router gọi TRƯỚC bộ phân loại LLM: LLM từng xếp "sang bước nhận kết quả" vào new_procedure → reset
    cả hồ sơ. Chỉ nhận theo trang thật (wizardStep sidebar gửi kèm lượt nói), không theo state: đính
    kèm tay trên cổng thì state vẫn có thể là reviewing/done.
    """
    from app.channels.handfree.chat.intents import asks_next_step, asks_submit

    family_intent = (lien_thong.voice_intent(conv, message, page_context)
                     or bxd.voice_intent(conv, message, page_context)
                     or bac_ninh.voice_intent(conv, message, page_context)
                     or lai_chau.voice_intent(conv, message, page_context)
                     or _bca_voice_intent(conv, message))
    if family_intent is not None:
        return family_intent
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    if not proc.get("wizard") or not guided.result_flow_enabled(conv, proc):
        return None
    step = _docs_page_context(page_context)["wizardStep"]
    if not step:
        return None
    if step == _wizard_step(proc, "attachmentStep", 3) and asks_next_step(message):
        return Intent("action", "guided_next", {"phase": guided.ATTACHMENT, "voice": True})
    if step == _wizard_step(proc, "resultStep", 4) and asks_submit(message):
        return Intent("action", "voice_submit_hint")
    return None


def _voice_step_reply(conv: dict, proc: dict, intent: Intent) -> Reply | None:
    """Câu trả lời cho lệnh nói chuyển bước (next_step_by_voice). Báo cáo cú bấm quay về đường
    guided_step_report như nút."""
    if intent.kind != "action":
        return None
    labels = guided.step_labels(proc)
    if intent.value == "guided_next" and intent.payload.get("voice"):
        r = Reply(*_fmt(vi.VOICE_NEXT_STEP, **labels))
        r.actions = [guided.click_next_action(proc, guided.ATTACHMENT)]
        return r
    if intent.value == "voice_submit_hint":
        r = Reply(*_fmt(vi.VOICE_SUBMIT_SELF, note=guided.result_hint(proc) if guided.self_submit(proc) else None,
                        **labels))
        r.chips = guided.result_chips(proc)
        return r
    return None


async def _handle_guided_action(conv: dict, proc: dict, intent: Intent) -> Reply | None:
    """Các lượt của luồng dẫn từng bước. Trả None để lượt đi tiếp vào state machine cũ."""
    if intent.kind != "action":
        return None

    if intent.value == "guided_next":
        phase = str(intent.payload.get("phase") or "")
        # Không có ownerFields = lượt nói ở extension chưa biết bấm hộ → không đọc được ô trên
        # trang; để cổng tự chặn và guided_step_report báo lại như mọi lần bấm.
        if phase == guided.OWNER and "ownerFields" in intent.payload:
            missing = guided.missing_owner_labels(proc, intent.payload.get("ownerFields"))
            if missing:
                text = _join_owner_labels(missing)
                r = Reply(*_fmt(vi.GUIDED_OWNER_MISSING, missing_note=text, missing_tts=text))
                r.chips = [guided.owner_cta_chip(proc)]
                return r
        r = Reply()
        r.actions = [guided.click_next_action(proc, phase)]
        return r

    if intent.value == "guided_step_report":
        phase = str(intent.payload.get("phase") or "")
        if not intent.payload.get("ok"):
            return _guided_blocked_reply(conv, proc, intent.payload, phase)
        if phase == guided.ATTACHMENT and _say_once(conv, "guided_result"):
            return _guided_result_step_reply(conv, proc)
        # Sang bước chủ hồ sơ → thành phần hồ sơ: watcher trang phát page_status ngay sau đó,
        # nhánh guide_login cũ tự nhận bước đính kèm và nói tiếp. Im ở đây để không hai bubble.
        return Reply()

    if intent.value == "pick_result_method":
        return _pick_result_method_reply(conv, proc, intent)

    if intent.value == "result_method_report":
        return _result_method_report_reply(conv, proc, intent)

    if intent.value == "authorization_attach_report":
        if intent.payload.get("ok"):
            return Reply(*_fmt(vi.GUIDED_AUTHORIZATION_ATTACHED))
        return Reply(*_fmt(
            vi.GUIDED_AUTHORIZATION_ATTACH_FAILED,
            error=str(intent.payload.get("error") or "không rõ"),
        ))

    if intent.value == "certify_identity":
        certify = str(intent.payload.get("value") or "").lower() != "no"
        conv["certify_identity"] = certify
        if certify:
            # Chứng thực luôn thì thẻ căn cước KHÔNG còn là giấy "chỉ để điền form" nữa —
            # chuyển sang ô giấy cần chứng thực, nếu không nó nằm lại ô sắp bị rút khỏi
            # checklist và công dân không còn thấy để xem hay xoá.
            sid = str(conv.get("upload_session_id") or "")
            for source, target in guided.certified_slot_moves(proc):
                await up_store.move_files_between_slots(sid, source, target)
        r = Reply(*_fmt(vi.GUIDED_CERTIFY_YES if certify else vi.GUIDED_CERTIFY_NO))
        r.chips = [guided.owner_cta_chip(proc)]
        return r

    if intent.value == "drop_owner_identity":
        if conv.get("submitted_completed"):
            return Reply(*_fmt(vi.ATTACH_SUPPLEMENT_AFTER_SUBMIT))
        # Thẻ đã chuyển sang ô giấy cần chứng thực lúc trả lời Có → planner bỏ theo số định danh chủ hồ sơ
        # (ownerIdentityNumbers) và xếp giấy còn lại lên dòng STT 1; _reattach_now gỡ tệp cũ khỏi trang.
        conv["certify_identity"] = False
        return await _reattach_now(conv)

    if intent.value == "guided_submit":
        r = Reply(*_fmt(vi.GUIDED_SUBMIT_SENT, **guided.step_labels(proc)))
        r.actions = [guided.submit_action(proc)]
        return r

    if intent.value == "guided_submit_report":
        if intent.payload.get("ok"):
            # Nộp được rồi thì cú bấm nút đã đi vào đường đếm hồ sơ cũ (submit_clicked →
            # submitted). Nói thêm ở đây là chèn bubble vào giữa card đánh giá.
            return Reply()
        return _guided_blocked_reply(conv, proc, intent.payload, guided.RESULT)

    return None


def _reask_doc_method_after_step_switch(conv: dict) -> Reply:
    """Hỏi lại cách cung cấp giấy tờ ở bước MỚI, đồng thời xoá hẳn lời hỏi của bước trước.

    Lời hỏi cũ mang checklist của bước chủ hồ sơ (còn ô căn cước) nên đứng ở bước Thành phần
    hồ sơ là sai bước, mà hai thẻ QR/Scan giống hệt nhau thì thẻ cũ vẫn bấm được. Xoá ở CẢ hai
    nơi: lịch sử (khôi phục phiên) và màn hình đang mở (action cho FE).
    """
    dropped = conv_store.drop_last_bot_history(conv, "ask_doc_method")
    reply = _to_ask_doc_method(conv)
    if dropped:
        reply.actions = [*reply.actions, {"type": "drop_stale_ask", "tag": "doc_method"}]
    return reply


async def _guided_docs_target_switch(
    conv: dict, proc: dict, target_before: str = "",
) -> Reply | None:
    """Trang nhảy sang Thành phần hồ sơ TRONG LÚC trợ lý còn đang chờ giấy tờ của bước chủ hồ sơ.

    Xảy ra khi công dân tự điền form rồi tự bấm Bước tiếp theo. Checklist của bước chủ hồ sơ
    hết nghĩa ở đây: ô "căn cước của chủ hồ sơ" phải rút, còn tệp đã nằm trong ô đó phải
    chuyển sang ô giấy cần chứng thực — trợ lý KHÔNG chạy pipeline chủ hồ sơ nên không có bằng
    chứng nào nói thẻ đó đưa ra để làm gì; giấu tệp đi mà vẫn đính là công dân mất đường bỏ ra.

    Trả None để lượt đi tiếp theo đường cũ (chỉ đổi nhãn nút chốt).
    """
    if not guided.owner_scan_enabled(conv, proc) or conv.get("docs_target") != "attachment":
        return None
    if target_before != "owner":
        return None  # mở thẳng vào bước đính kèm thì không có gì để chuyển
    sid = str(conv.get("upload_session_id") or "")
    sess = await up_store.get(sid) if sid else None
    if not sess:
        # Chưa tạo phiên: công dân chưa kịp chọn cách gửi giấy đã tự điền rồi bấm sang bước
        # sau. Vẫn phải hỏi lại — lần này checklist chỉ còn giấy cần chứng thực.
        conv["owner_phase"] = False
        return _reask_doc_method_after_step_switch(conv)
    owner_keys = guided.owner_doc_keys(proc)
    if not any(str(d.get("key") or "") in owner_keys for d in sess.get("required_docs") or []):
        return None  # phiên đã mang checklist của bước này rồi

    moved = 0
    for source, target in guided.certified_slot_moves(proc):
        count = sum(1 for f in sess.get("files", []) if f.get("doc_key") == source)
        if count:
            await up_store.move_files_between_slots(sid, source, target)
            moved += count
    await upload_service.sync_for_conversation(conv, sess)
    conv["owner_phase"] = False

    if not (sess.get("files") or []) and conv.get("doc_method") != "qr":
        # Chưa đưa tệp nào → hỏi lại cách cung cấp, lần này checklist chỉ còn giấy cần chứng thực.
        # Trừ QR: điện thoại đã bám vào phiên này (đã quét hoặc mã còn trên màn hình), checklist trên điện thoại vừa
        # được đồng bộ ở trên. Hỏi lại là sang trạng thái chọn cách gửi, tệp điện thoại gửi sau đó vào phiên bị bỏ
        # và nút chốt chỉ đưa về câu hỏi chọn cách gửi.
        return _reask_doc_method_after_step_switch(conv)
    # Đã có tệp thì KHÔNG hỏi lại cách cung cấp — hỏi lại là bắt làm lại việc vừa làm.
    r = Reply(*_fmt(vi.GUIDED_DOCS_STEP_SWITCHED,
                    note=vi.GUIDED_IDENTITY_MOVED_NOTE if moved else None))
    r.chips = [_docs_done_chip(conv)]
    r.actions = [_update_docs_done_action(
        conv.get("docs_target") or "",
        adjustment_target=_documents_adjustment_target(conv),
    )]
    return r


async def _authorization_attach_action(conv: dict, proc: dict) -> dict | None:
    """Đính giấy ủy quyền vào ô riêng của bước chủ hồ sơ, ngay sau khi điền xong.

    Giấy này KHÔNG đi cùng đường với giấy đem chứng thực: nó có ô riêng ngay tại bước này.
    Chỉ phát khi bộ phân loại đã xếp được đúng tệp vào ô giấy ủy quyền — tức đã xác minh bên
    được ủy quyền đúng là người đang nộp; không có tệp nào đạt thì im, đừng đính bừa.
    """
    if not (conv.get("authorization_page") and guided.owner_scan_enabled(conv, proc)):
        return None
    key = guided.authorization_doc_key(proc)
    if not key or not _say_once(conv, "uy_quyen_attached"):
        return None
    sid = str(conv.get("upload_session_id") or "")
    sess = await up_store.get(sid) if sid else None
    if not sess:
        return None
    name = next(
        (str(f.get("name") or "") for f in sess.get("files", []) if f.get("doc_key") == key),
        "",
    )
    if not name:
        return None
    return {"type": "attach_authorization_doc", "session_id": sid, "fileName": name}


def _owner_step_follow_up(conv: dict, proc: dict) -> tuple[dict | None, list]:
    """Sau khi xong việc ở bước chủ hồ sơ: (câu phụ, chip) để nối vào chính lượt đó.

    Câu phụ phải đi qua `note=` của `_fmt`, không được nối tay vào display_md — xem chú thích
    ở `_fmt` (chế độ Mông sẽ bắt giọng Mông đọc chữ Việt).
    """
    if not guided.owner_scan_enabled(conv, proc):
        # Tư pháp form cũ có vòng bổ sung ô: nút sang Kê khai như lúc bước chủ hồ sơ đủ ô sẵn — công dân khỏi tự
        # dò nút "Bước tiếp theo" của cổng, và câu nói "sang bước tiếp theo" có nút để khớp.
        if field_review.active(conv, proc) and field_review.legacy_wizard(proc):
            return vi.FR_OWNER_FILLED_NOTE, [field_review.owner_cta()]
        return None, []
    # Chỉ hỏi khi pipeline THẬT SỰ đọc được giấy tờ tùy thân của chủ hồ sơ; không có bằng
    # chứng đã quét căn cước thì hỏi là hỏi vu vơ.
    # Thủ tục đã có ô CCCD riêng trong thành phần hồ sơ (chứng thực chữ ký) không có câu hỏi này: thẻ luôn đính vào ô đó.
    if (conv.get("owner_fields") and conv.get("certify_identity") is None and guided.certified_slot_moves(proc)
            and _say_once(conv, "certify_identity_ask")):
        return vi.GUIDED_CERTIFY_ASK, guided.certify_identity_chips()
    return None, [guided.owner_cta_chip(proc)]


def _owner_report_names(conv: dict, rep: dict) -> tuple[list[str], list[str]]:
    """Đổi kết quả engine thành tên trường do backend cấu hình, giữ đúng thứ tự form."""
    fields = conv.get("owner_fields") or []
    by_label = {
        str(field.get("label") or "").strip().casefold():
            str(field.get("reportLabel") or field.get("label") or "").strip()
        for field in fields if field.get("label")
    }

    missing_raw = [str(value).strip() for value in rep.get("notFound") or []]
    for error in rep.get("errors") or []:
        prefix = str(error).split(":", 1)[0].strip()
        if prefix.casefold() in by_label:
            missing_raw.append(prefix)
    missing_keys = {value.casefold() for value in missing_raw}

    completed_raw = list(rep.get("filledLabels") or []) + list(rep.get("keptLabels") or [])
    completed_keys = {str(value).strip().casefold() for value in completed_raw}
    if not completed_keys:  # tương thích extension cũ: suy ra từ danh sách trường còn thiếu
        completed_keys = {
            str(field.get("label") or "").strip().casefold() for field in fields
            if str(field.get("label") or "").strip().casefold() not in missing_keys
        }

    completed = []
    missing = []
    for field in fields:
        raw = str(field.get("label") or "").strip()
        key = raw.casefold()
        display = str(field.get("reportLabel") or raw).strip()
        if key in completed_keys and display not in completed:
            completed.append(display)
        if key in missing_keys and display not in missing:
            missing.append(display)
    return completed, missing


async def _handle_owner_filling(conv: dict, intent: Intent) -> Reply:
    if intent.kind == "event" and intent.value == "owner_fields_ready":
        return _owner_fields_reply(conv)
    if intent.kind == "event" and intent.value == "pipeline_error":
        conv["owner_info_done"] = True
        conv["state"] = "owner_waiting_next"
        r = Reply(*_fmt(vi.OWNER_PIPELINE_ERROR,
                        error=conv.get("pipeline_error") or "không rõ"))
        # Lối thoát: gửi lại giấy tờ. Trước đây lượt này không có nút nào, công dân kẹt lại.
        r.chips = [{"label": vi.OWNER_RESEND_DOCS_CTA, "send": "__action:resend_owner_docs"}]
        return r
    if intent.kind == "action" and intent.value == "owner_fill_report":
        rep = {
            "filled": int(intent.payload.get("filled") or 0),
            "kept": int(intent.payload.get("kept") or 0),
            "filledLabels": list(intent.payload.get("filledLabels") or []),
            "keptLabels": list(intent.payload.get("keptLabels") or []),
            "notFound": list(intent.payload.get("notFound") or []),
            "errors": list(intent.payload.get("errors") or []),
        }
        conv["owner_fill_report"] = rep
        conv["owner_info_done"] = True
        conv["state"] = "owner_waiting_next"
        proc_owner = get_procedure(conv.get("procedure_key") or "") or {}
        completed, missing = _owner_report_names(conv, rep)
        # Ô còn trống mà hỏi được → hỏi từng ô thay vì bảo công dân tự điền. Đứng TRƯỚC nhánh "trang chưa nhận
        # lệnh": giấy tờ không có thông tin chủ hồ sơ thì engine tìm thấy đủ ô mà không điền ô nào (0 điền, 0
        # giữ, không lỗi) — trang vẫn nhận lệnh, chỉ là chưa có giá trị.
        review = owner_review.start(conv, proc_owner, completed, missing) if not rep["errors"] else None
        if review is not None:
            attach_action = await _authorization_attach_action(conv, proc_owner)
            review.actions = [*([attach_action] if attach_action else []), *review.actions]
            return review
        if rep["filled"] == 0 and rep["kept"] == 0:
            r = Reply(*_fmt(vi.OWNER_FILL_NOT_APPLIED, error=(rep["errors"] or [
                "trang chưa nhận lệnh điền"
            ])[0]))
            r.chips = [{"label": "🔁 Điền lại thông tin chủ hồ sơ",
                        "send": "__action:retry_owner_fill", "solid": True}]
            return r
        attach_action = await _authorization_attach_action(conv, proc_owner)
        missing_text = _join_owner_labels(missing)
        missing_note = (
            f"\n\nCòn thiếu **{missing_text}**, công dân vui lòng tự điền giúp tôi."
            if missing else ""
        )
        missing_tts = (
            f" Còn thiếu {missing_text}, công dân vui lòng tự điền giúp tôi."
            if missing else ""
        )
        note, chips = _owner_step_follow_up(conv, proc_owner)
        chips = owner_review.with_save_chip(conv, proc_owner, chips, missing)
        r = Reply(*_fmt(
            vi.OWNER_FILL_DONE,
            note=note,
            completed=_join_owner_labels(completed),
            missing_note=missing_note,
            missing_tts=missing_tts,
        ))
        r.chips = chips
        if attach_action:
            r.actions = [attach_action]
        return r
    return Reply(*_fmt(vi.OWNER_PROCESSING))


async def _handle_owner_waiting_next(conv: dict, intent: Intent) -> Reply:
    if intent.kind == "action" and intent.value == "add_documents":
        # Xem / thêm / bớt giấy tờ ngay ở bước chủ hồ sơ, giữ nguyên phiên (khác "gửi lại giấy tờ" là bỏ phiên cũ).
        return await _start_documents_adjustment(conv, "owner")
    if intent.kind == "action" and intent.value == "retry_owner_fill":
        conv["state"] = "owner_filling"
        conv["owner_info_done"] = False
        return _owner_fields_reply(conv)
    method = _picked_doc_method(intent)
    if method in ("qr", "scan") or (intent.kind == "action" and intent.value == "resend_owner_docs"):
        # Giấy tờ chủ hồ sơ không đọc được (vd phiên tải ảnh không còn tệp) → nhận lại từ đầu,
        # vẫn ở bước chủ hồ sơ. Trước đây bước này chỉ hiểu "điền lại" nên câu "quét bằng điện
        # thoại" rơi vào im lặng.
        conv["owner_phase"] = True
        conv["owner_info_done"] = False
        conv["owner_fields"] = []
        conv["upload_session_id"] = None
        conv["doc_method"] = None
        conv["supplementing_documents"] = False
        conv["pipeline_status"] = ""
        conv["pipeline_error"] = ""
        if method in ("qr", "scan"):
            conv["state"] = "ask_doc_method"
            return await _apply_doc_method(conv, method, reuse_session=False)
        return _to_ask_doc_method(conv)
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    if (
        intent.kind == "event"
        and intent.value == "page_status"
        and proc.get("mode") == "attach"
        and guided.owner_scan_enabled(conv, proc)
        and _attachment_page_reached(conv, proc, intent.payload)
    ):
        # Thủ tục attach-only KHÔNG có bước Kê khai để chờ: từ Thông tin chủ hồ sơ là sang
        # thẳng Thành phần hồ sơ. Giấy tờ đã nhận ở bước trước nằm CÙNG upload session nên
        # đính kèm dùng lại đúng phiên đó, không bắt công dân quét lần hai.
        # Vẫn phải qua cổng gộp/tách: giấy tờ nhận ở bước TRƯỚC nên nhánh trong _docs_complete
        # (chỉ chạy khi target="attachment") không đi qua, và hai thủ tục chứng thực sẽ âm thầm
        # mất lựa chọn "mỗi tài liệu một hồ sơ riêng". Máy quầy đã đặt sẵn trong Cài đặt thì áp
        # luôn, không hỏi. Bỏ qua cờ báo-trước "sẽ tách": câu ATTACH_PLAN_READY_SPLIT ở bước
        # kế hoạch đã nói rõ, thêm ở đây là hai lần cùng một ý.
        if wallet_reuse.should_offer(conv, proc):
            return wallet_reuse.start(conv)
        progress = await upload_service.progress_of(conv.get("upload_session_id") or "") or {}
        mode_question, _ = _attach_mode_gate(conv, proc, int(progress.get("files_count") or 0))
        if mode_question is not None:
            return mode_question
        conv["owner_phase"] = False
        conv["docs_target"] = "attachment"
        conv["state"] = "attaching"
        return await _handle_attaching(conv, Intent("action", "request_attach", {}))
    if (
        intent.kind == "event"
        and intent.value == "page_status"
        and _eform_pending(conv, proc)
        and (_declaration_page_reached(proc, intent.payload)
             or _attachment_page_reached(conv, proc, intent.payload))
    ):
        if conv.get("main_processing_started"):
            return Reply()
        _enter_eform_phase(conv, reset=True)
        return _eform_guide_reply(conv, proc, vi.EFORM_OPEN_GUIDE)
    if (
        intent.kind == "event"
        and intent.value == "page_status"
        and _declaration_page_reached(proc, intent.payload)
    ):
        if conv.get("main_processing_started"):
            return Reply()
        if _account_anchor_pending(conv, proc, intent.payload):
            return Reply()  # chờ watcher báo khối người yêu cầu đã có dữ liệu tài khoản
        from app.channels.handfree.chat import pipeline_runner
        conv["main_processing_started"] = True
        conv["auto_attach_after_fill"] = bool(
            get_attach_pipeline(conv.get("procedure_key") or "") and not attach_off(conv)
        )
        conv["owner_phase"] = False
        conv["state"] = "filling"
        conv["pipeline_status"] = "running"
        pipeline_runner.spawn(pipeline_runner.run_process(
            conv["_id"], conv.get("upload_session_id") or "", conv.get("procedure_key") or ""))
        return tu_phap_v2.main_form_started_reply(conv, proc, Reply(*_fmt(vi.MAIN_FORM_PROCESSING)))
    return Reply()


def _business_ready_reply(conv: dict) -> Reply:
    """Phát đúng một action khởi động state machine HkdOnline cho mỗi lượt."""
    if conv.get("business_attach_only"):
        return _business_attach_more_reply(conv)
    if conv.get("pipeline_status") != "business_ready":
        return Reply()
    if conv.get("business_action_started"):
        return Reply()
    pages = conv.get("business_pages") or {}
    if not pages:
        return Reply(*_fmt(vi.BUSINESS_FAILED, error="backend chưa trả dữ liệu các khối hồ sơ"))
    conv["business_action_started"] = True
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    workflow = str(proc.get("businessWorkflow") or "create")
    template = (vi.ENTERPRISE_READY if _is_enterprise(proc)
                else vi.BUSINESS_READY if workflow == "create" else vi.BUSINESS_READY_CHANGE)
    r = Reply(*_fmt(template))
    r.actions = [{
        "type": "start_business_registration",
        "pages": pages,
        # "Điền lại" chỉ điền lại các khối, tệp đã đính giữ nguyên trên hồ sơ.
        "attachments": [] if conv.get("business_refill_only") else _business_attachments(conv),
        "session_id": conv.get("upload_session_id") or "",
        "businessDefaults": _business_defaults(conv),
        # Luồng thay đổi: FE cần businessFlow (khóa tra cứu hộ KD, loại thay đổi, thứ tự
        # trang động) để stepChangeBootstrap đi nốt wizard rồi điền đúng các trang cần sửa.
        "workflow": workflow,
        "businessFlow": conv.get("business_flow") or None,
    }]
    return r


def _business_progress_copy(report: dict) -> tuple[str, str, str, str]:
    """Diễn giải snapshot state machine; không suy số tệp đã lưu từ số tệp dự kiến."""
    total = max(1, int(report.get("totalPages") or 8))
    filled = min(total, max(0, int(report.get("filledPages") or 0)))
    current = min(total, max(0, int(report.get("currentPage") or 0)))
    if filled >= total:
        fill_md = f"Đã điền đủ **{filled}/{total} khối dữ liệu**."
        fill_tts = f"Đã điền đủ {filled} trên {total} khối dữ liệu"
    elif current > filled:
        fill_md = f"Đã xử lý đến **khối {current}/{total}**, hoàn tất **{filled}/{total} khối**."
        fill_tts = f"Đã xử lý đến khối {current} trên {total}, hoàn tất {filled} trên {total} khối"
    else:
        fill_md = f"Đã hoàn tất **{filled}/{total} khối dữ liệu**."
        fill_tts = f"Đã hoàn tất {filled} trên {total} khối dữ liệu"

    attached = max(0, int(report.get("attached") or 0))
    uploaded = max(0, int(report.get("uploadedAttachments") or 0))
    planned = max(uploaded, int(report.get("plannedAttachments") or 0))
    if report.get("attachmentCompleted"):
        attachment_md = f"Đã đính kèm hoàn tất **{attached} tệp**."
        attachment_tts = f"Đã đính kèm hoàn tất {attached} tệp"
    elif report.get("attachmentStarted") and uploaded:
        amount = f"{uploaded}/{planned}" if planned else str(uploaded)
        attachment_md = (
            f"Đã tải lên **{amount} tệp**, nhưng chưa hoàn tất bước gán loại và lưu đính kèm."
        )
        attachment_tts = (
            f"Đã tải lên {amount} tệp, nhưng chưa hoàn tất bước gán loại và lưu đính kèm"
        )
    elif report.get("attachmentStarted"):
        attachment_md = "Đã bắt đầu bước đính kèm nhưng **chưa hoàn tất**."
        attachment_tts = "Đã bắt đầu bước đính kèm nhưng chưa hoàn tất"
    else:
        attachment_md = "Chưa bắt đầu bước đính kèm."
        attachment_tts = "Chưa bắt đầu bước đính kèm"
    return fill_md, fill_tts, attachment_md, attachment_tts


async def _handle_business_report(conv: dict, payload: dict) -> Reply:
    """Chốt kết quả thật do state machine trên cổng báo về, có idempotency qua reload."""
    from app.channels.handfree.chat import tracing

    if conv.get("state") == "done" and conv.get("business_result"):
        return Reply()
    errors = [str(value) for value in (payload.get("errors") or []) if value]
    report = {
        "ok": payload.get("ok") is True,
        "cancelled": payload.get("cancelled") is True,
        "mode": str(payload.get("mode") or ""),
        "filledPages": max(0, int(payload.get("filledPages") or 0)),
        "currentPage": max(0, int(payload.get("currentPage") or 0)),
        "totalPages": max(1, int(payload.get("totalPages")
                                 or len((get_procedure(conv.get("procedure_key") or "") or {}).get("pages") or [])
                                 or 8)),
        "attached": max(0, int(payload.get("attached") or 0)),
        "plannedAttachments": max(0, int(payload.get("plannedAttachments") or 0)),
        "uploadedAttachments": max(0, int(payload.get("uploadedAttachments") or 0)),
        "attachmentStarted": payload.get("attachmentStarted") is True,
        "attachmentCompleted": payload.get("attachmentCompleted") is True,
        "errors": errors,
        "phase": str(payload.get("phase") or ""),
    }
    # Full postback có thể khiến cùng một snapshot được watcher gửi lại trước khi FE kịp
    # ACK/xóa RESULT_KEY. Không render lại thông báo dừng/lỗi cho cùng một kết quả.
    if (
        conv.get("business_result") == report
        and conv.get("pipeline_status") in {"business_cancelled", "business_failed"}
    ):
        return Reply()
    conv["business_result"] = report
    await tracing.set_report(conv.get("trace_request_id"), "autofill", report)
    await tracing.set_report(conv.get("attach_trace_request_id"), "attach", report)
    if report["ok"]:
        conv["attach_done"] = True
        conv["state"] = "done"
        _business_attach_commit(conv)
        conv.pop("hkd_nop", None)  # hồ sơ vừa đổi (đính bổ sung / điền lại) → phải Chuẩn bị lại
        conv.pop("business_refill_only", None)
        attach_only = bool(conv.pop("business_attach_only", None))
        _clear_documents_adjustment(conv)
        # Lượt điền lại / điều chỉnh chỉ đính tệp mới → số tệp trên hồ sơ cộng dồn các lượt.
        conv["business_attached_count"] = int(conv.get("business_attached_count") or 0) + report["attached"]
        if attach_only:
            r = Reply(*_fmt(vi.BUSINESS_ATTACH_MORE_DONE, added=report["attached"],
                            attached=conv["business_attached_count"]))
        else:
            r = Reply(*_fmt(
                vi.ENTERPRISE_DONE if _is_enterprise(get_procedure(conv.get("procedure_key") or "")) else vi.BUSINESS_DONE,
                filled_pages=report["filledPages"] or len(conv.get("business_pages") or {}),
                total_pages=report["totalPages"],
                attached=conv["business_attached_count"],
            ))
        r.chips = _business_done_chips(get_procedure(conv.get("procedure_key") or ""), conv)
        return r

    conv["business_action_started"] = False
    # Sau khi dừng/lỗi phải đóng trạng thái tự chạy. Watcher vẫn tiếp tục gửi page_status
    # khi RESULT_KEY được ACK; nếu giữ business_ready, backend sẽ vô tình phát action mới.
    conv["pipeline_status"] = (
        "business_cancelled" if report["cancelled"] else "business_failed"
    )
    error = errors[0] if errors else "không xác định được bước đang lỗi"
    fill_md, fill_tts, attachment_md, attachment_tts = _business_progress_copy(report)
    template = vi.BUSINESS_STOPPED if report["cancelled"] else vi.BUSINESS_FAILED_PROGRESS
    r = Reply(*_fmt(
        template,
        error=error,
        fill_status=fill_md,
        fill_status_tts=fill_tts,
        attachment_status=attachment_md,
        attachment_status_tts=attachment_tts,
    ))
    r.chips = [{"label": "🔁 Thử lại", "send": "__event:business_retry", "solid": True}]
    return r


async def _handle_filling(conv: dict, intent: Intent) -> Reply:
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    if _is_business_flow(proc):
        if hkd_tro_ly.needs_review(conv, proc):
            # Đọc giấy tờ xong: hỏi các mục còn thiếu TRƯỚC khi phát lệnh điền (không thiếu gì → điền luôn).
            review = await hkd_tro_ly.start_review(conv)
            if review is not None:
                return review
        if intent.kind == "event" and intent.value == "business_ready":
            return _business_ready_reply(conv)
        if intent.kind == "event" and intent.value == "business_retry":
            if conv.get("pipeline_status") not in {"business_cancelled", "business_failed"}:
                return Reply()
            conv["pipeline_status"] = "business_ready"
            conv["business_result"] = None
            return _business_ready_reply(conv)
        if intent.kind == "event" and intent.value == "page_status":
            result = intent.payload.get("businessResult")
            if isinstance(result, dict) and result:
                return await _handle_business_report(conv, result)
            ready = {"business_ready", "hkd_attach_ready"} if conv.get("business_attach_only") else {"business_ready"}
            if (conv.get("pipeline_status") in ready
                    and not conv.get("business_action_started")):
                return _business_ready_reply(conv)
            return Reply()
        if intent.kind == "action" and intent.value == "business_report":
            return await _handle_business_report(conv, intent.payload)
        if intent.kind == "event" and intent.value == "pipeline_error":
            r = Reply(*_fmt(vi.PIPELINE_ERROR, error=conv.get("pipeline_error") or "không rõ"))
            r.chips = [{"label": "🔁 Thử lại", "send": "__event:docs_complete", "solid": True}]
            conv["state"] = "collecting_docs"
            return r
        return Reply(*_fmt(vi.BUSINESS_STILL_PROCESSING))
    if (intent.kind == "action" and intent.value == "request_attach"
            and conv.get("docs_target") == "declaration"):
        # Không đổi state: pipeline kê khai vẫn phải nhận fields_ready/fill_report. Khi xong,
        # auto_attach_after_fill sẽ chuyển sang attaching và watcher chờ đúng bước 3.
        return Reply(*_fmt(vi.ATTACH_REQUEST_ON_DECLARATION))
    tpm_auto = tpm.is_active(proc, conv) and tpm.auto_flow(conv)
    if intent.kind == "event" and intent.value == "fields_ready":
        if tpm_auto:
            tpm.on_fields_ready(conv)
        return _fill_fields_reply(conv)
    if (tpm_auto and conv.get("fields") and intent.kind == "event"
            and intent.value in {"attach_ready", "pipeline_error"}):
        # Kế hoạch đính kèm chạy nền từ lúc dữ liệu điền về: kết quả/lỗi của nó về khi form còn
        # đang điền thì giữ đó, fill_report sẽ đính luôn hoặc lập lại kế hoạch.
        return Reply()
    if intent.kind == "event" and intent.value == "pipeline_error":
        blocked = conv.get("pipeline_blocked") or {}
        if blocked.get("message") and blocked["message"][:300] == conv.get("pipeline_error"):
            # Pipeline cố ý không điền (giấy tờ của người khác chủ tài khoản VNeID): nói rõ lý do, không bảo "chụp rõ hơn".
            r = Reply(*_fmt(vi.ACCOUNT_MISMATCH, account=blocked.get("accountName") or "chủ tài khoản",
                            document=blocked.get("documentName") or "người khác"))
            # Như tư pháp (user 20/11/2026): "Gửi lại giấy tờ" về bước CHỌN cách gửi; "Điều chỉnh giấy tờ" xoá tệp sai,
            # thêm tệp đúng trong cùng phiên; "Thử lại" sau khi đã đăng nhập đúng tài khoản chủ hồ sơ.
            r.chips = [{**_resend_docs_chip(), "solid": True}, _supplement_documents_chip(),
                       {"label": "🔁 Thử lại", "send": "__event:docs_complete"}]
            conv["state"] = "collecting_docs"
            return r
        r = Reply(*_fmt(vi.PIPELINE_ERROR, error=conv.get("pipeline_error") or "không rõ"))
        r.chips = [{"label": "🔁 Thử lại", "send": "__event:docs_complete", "solid": True}, _resend_docs_chip()]
        conv["state"] = "collecting_docs"  # quay lại nhận giấy tờ nếu muốn chụp lại
        return r
    if intent.kind == "action" and intent.value == "fill_report":
        # FE báo kết quả điền THẬT trên form: {filled, notFound[], errors[]}.
        rep = {"filled": int(intent.payload.get("filled") or 0),
               "notFound": list(intent.payload.get("notFound") or []),
               "errors": list(intent.payload.get("errors") or [])}
        conv["fill_report"] = rep
        if tpm.is_active(proc, conv):
            return await tpm.fill_report_reply(conv, rep, intent.payload.get("review"))
        if conv.get("eform_flow") and _eforms(proc):
            eform_reply = await _eform_fill_report(conv, proc, rep)
            if eform_reply is not None:
                return eform_reply
            # Xong tờ khai cuối của thủ tục có vòng bổ sung ô: báo như mọi tờ khai tư pháp (ô bắt buộc / Bổ sung /
            # Xem trước → Xác nhận) và chờ trang đính kèm như thường — Xác nhận xong tờ khai đóng, trang về bảng Thành
            # phần hồ sơ thì tự đính (_eform_pending hết, _attachment_page_reached mới tính).
            conv["auto_attach_after_fill"] = True
        # Điền lại tờ khai sau khi đã đính (docsAdjustRefill): tệp còn trên bảng, không đính lại, kết luận luôn.
        keep_attach = bool(conv.pop("refill_keeps_attach", False) and conv.get("attach_done"))
        if keep_attach and _bca_nth(proc):
            conv["bca_nth_refill_after_attach"] = True
        # askBeforeAttach (registry): điền xong DỪNG ở rà soát, công dân bấm "Đính kèm giấy tờ" mới đính.
        auto_wait_attachment = bool(
            conv.get("auto_attach_after_fill")
            and get_attach_pipeline(conv.get("procedure_key") or "")
            and not proc.get("askBeforeAttach")
            and not keep_attach
            and not attach_off(conv)
        )
        # Cổng 2-tab cùng trang (Bắc Ninh): DOM không đổi sau khi điền → watcher (chỉ bắn khi
        # chữ ký trang đổi) sẽ KHÔNG phát page_status nữa. Không được chờ chuyển bước — chạy
        # planner đính kèm ngay tại đây; attach_ready về sẽ phát action như thường.
        # Luồng tab Bắc Ninh: trợ lý tự dẫn sang tab Thành phần hồ sơ sau vòng bổ sung rồi mới đính (bac_ninh._arrive).
        # eForm Nth Bộ Công an có bảng Thành phần hồ sơ cùng trang form (thị thực 1.001194): cũng đính ngay sau khi điền.
        same_page_attach = (auto_wait_attachment and _same_page_attach(conv, proc)
                            and not bac_ninh.enabled(conv, proc))
        conv["state"] = "attaching" if auto_wait_attachment else "reviewing"
        if same_page_attach:
            from app.channels.handfree.chat import pipeline_runner
            conv["pipeline_status"] = "running"
            conv["attachment_plan_started"] = True
            pipeline_runner.spawn(pipeline_runner.run_attach(
                conv["_id"], conv.get("upload_session_id") or "",
                conv.get("procedure_key") or "", _attachment_options(conv),
            ))
        elif auto_wait_attachment:
            # Điền xong nhưng DOM vẫn ở Kê khai: ghi đúng trạng thái đang CHỜ chuyển bước.
            # Nếu người dùng nói sai chính tả khiến LLM trả unknown, fallback phía attaching
            # không được nói dối rằng planner đang chạy.
            conv["pipeline_status"] = "waiting_attachment_page"
            conv["attachment_plan_started"] = False
        from app.channels.handfree.chat import tracing
        await tracing.set_report(conv.get("trace_request_id"), "autofill", bac_ninh.trace_report(conv, proc, rep))
        missing = rep["notFound"]
        note = f"\n\n⚠️ **{len(missing)} ô chưa khớp được**: {', '.join(missing[:8])}" if missing else ""
        # Câu đuôi đi qua note= của _fmt: nối tay sẽ lẫn khối Việt–Mông và bắt giọng Mông
        # đọc chữ Việt (xem chú thích ở _fmt).
        # resultMethodHint: mục Nhận kết quả cuối trang kê khai công dân tự chọn → câu đuôi nhắc chọn trước khi sang
        # trang đính kèm.
        result_hint = bool(proc.get("resultMethodHint"))
        tail = (
            ((vi.WAIT_ATTACHMENT_SAME_PAGE_BCA if _bca_nth(proc) else vi.WAIT_ATTACHMENT_SAME_PAGE)
             if same_page_attach
             else vi.WAIT_ATTACHMENT_RESULT_METHOD if result_hint else vi.WAIT_ATTACHMENT_PAGE)
            if auto_wait_attachment
            # eForm Nth Bộ Công an hỏi trước khi đính (askBeforeAttach) mà bảng Thành phần hồ sơ cùng trang: hỏi đính kèm,
            # nhắc nói "điền lại tờ khai" nếu form chưa đúng (user 19/11/2026).
            # Chỗ đính kèm là ô ảnh đầu trang (bcaPagePhotos, 1.013066): nói đúng ô ảnh, không nói bảng bên dưới.
            else vi.REVIEW_ATTACHMENT_PAGE_PHOTOS_BCA if (proc.get("bcaPagePhotos")
                                                          and _bca_same_page(proc, conv.get("docs_page_context")))
            else vi.REVIEW_ATTACHMENT_SAME_PAGE_BCA if _bca_same_page(proc, conv.get("docs_page_context"))
            # Bảng đính kèm ở trang sau: bấm "Đính kèm giấy tờ" là trợ lý tự sang trang rồi đính (user 20/11/2026).
            else (vi.REVIEW_RESULT_METHOD_NEXT_BCA if result_hint else vi.REVIEW_ATTACHMENT_NEXT_BCA)
            if _bca_nth_next_to_attach(conv, proc)
            else vi.REVIEW_RESULT_METHOD if result_hint
            else (vi.REVIEW_ATTACHMENT_SAME_PAGE if proc.get("samePageAttach") else vi.REVIEW_ATTACHMENT_ACTION)
        )
        v2 = (lien_thong.fill_report_reply(conv, proc, rep, intent.payload.get("review"))
              or bxd.fill_report_reply(conv, proc, rep, intent.payload.get("review"))
              or bac_ninh.fill_report_reply(conv, proc, rep, intent.payload.get("review"))
              or tu_phap_v2.fill_report_reply(conv, proc, rep, intent.payload.get("review"), tail,
                                              auto_wait_attachment))
        if v2 is not None:
            _clear_documents_adjustment(conv)
            # Cổng Lai Châu: thêm nút cam "Đồng ý và tiếp tục" (trợ lý bấm sang Thành phần hồ sơ).
            return lai_chau.fill_report_reply(conv, proc, v2)
        bca_fill = _bca_fill_report_reply(conv, proc, rep, intent.payload.get("review"), keep_attach=keep_attach)
        if bca_fill is not None:
            _clear_documents_adjustment(conv)
            return bca_fill
        nth_fill = _bca_nth_fill_report_reply(conv, proc, rep, intent.payload.get("review"), note=note, tail=tail,
                                              auto_wait=auto_wait_attachment, same_page=same_page_attach)
        if nth_fill is not None:
            _clear_documents_adjustment(conv)
            return nth_fill
        if proc.get("bcaGuestList"):
            _clear_documents_adjustment(conv)
            return _bca_stay_review_reply(conv, proc, rep["filled"], note)
        if proc.get("bcaPortal") and proc.get("hasAttachmentStep") is False:
            # Cấp đổi thẻ căn cước: không có mục đính kèm → không mời đính; nhắc cam đoan rồi "Lưu và Tiếp tục".
            _clear_documents_adjustment(conv)
            if _bca_flow(conv, proc):
                # Luồng mới mà trang không trả số ô tô màu (script đọc ô chưa nạp: extension chưa Tải lại + F5) → vẫn có
                # nút tích ô cam đoan + Nộp hồ sơ; báo cán bộ tải lại để có tô ô và nút bổ sung.
                hint = vi.BCA_COMMIT_SUBMIT_HINT_RELOAD if intent.payload.get("reviewMissing") else vi.BCA_COMMIT_SUBMIT_HINT
                r = Reply(*_fmt(vi.FILL_REPORT_REVIEW, filled=rep["filled"], missing_note=note, note=hint))
                r.chips = _bca_keep_chips(conv, proc)
                return r
            r = Reply(*_fmt(vi.FILL_REPORT_REVIEW, filled=rep["filled"], missing_note=note,
                            note=vi.BCA_CCCD_SUBMIT_HINT))
            r.chips = [{"label": "🔁 Điền lại thông tin", "send": "__action:refill"}, _supplement_documents_chip()]
            return r
        # Vòng bổ sung tách câu đuôi (bước tiếp theo) thành bong bóng riêng sau bong bóng số ô trống.
        reviewing = field_review.reviewing_fill(conv, proc, intent.payload.get("review"))
        r = Reply(*_fmt(vi.FILL_REPORT_REVIEW, filled=rep["filled"], missing_note=note,
                        note=None if reviewing else tail))
        # Một lượt điều chỉnh kê khai kết thúc ở report thật từ extension. Xóa target tạm
        # trước khi render để lần sau nút Điều chỉnh mở một lượt mới độc lập.
        _clear_documents_adjustment(conv)
        if keep_attach:
            # Extension chưa trả số ô (luồng cũ): tệp đã đính còn trên trang → về bước cuối, đính lại là lệnh riêng.
            conv["state"] = "done"
            conv["pipeline_status"] = ""
            # Ô cam kết cùng trang tờ khai (extension bỏ tích khi điền lại): nút tích ô đứng đầu, tích xong mới Nộp.
            commit = _bca_commit_or_submit(conv, proc) if _bca_flow(conv, proc) else _commit_chip(conv, proc)
            r.chips = [*commit, {"label": "🔁 Điền lại thông tin", "send": "__action:refill"},
                       _supplement_documents_chip(), _reattach_chip()]
        elif auto_wait_attachment:
            r.chips = [
                {"label": "🔁 Điền lại thông tin", "send": "__action:refill"},
                _supplement_documents_chip(),
            ]
        else:
            r.chips = [_declaration_next_chip(conv, proc),
                       {"label": "🔁 Điền lại thông tin", "send": "__action:refill"},
                       _supplement_documents_chip()]
        field_review.decorate_fill_report(conv, proc, r, intent.payload.get("review"), tail)
        return lai_chau.fill_report_reply(conv, proc, r)
    # Đang chạy pipeline mà user hỏi/gõ → trấn an.
    return Reply(*_fmt(vi.STILL_READING_DOCUMENTS))


# ── Tờ khai điện tử mở bằng nút "Khai tờ khai" trong bảng Thành phần hồ sơ ──
# (registry: declarationEforms). Trang Kê khai không có tờ khai, mỗi mẫu chỉ hiện khi công dân tự bấm
# nút của dòng đó → trợ lý không tự điền mà bảo công dân mở tờ khai rồi bấm "Điền tờ khai". Pipeline
# chọn mẫu theo formVariant mà extension đọc từ chính frame tờ khai đang mở.
_FILL_EFORM_CHIP = {"label": "✍️ Điền tờ khai", "send": "__action:fill_eform", "solid": True}


def _eforms(proc: dict | None) -> list[dict]:
    return [
        item for item in ((proc or {}).get("declarationEforms") or [])
        if isinstance(item, dict) and item.get("variant")
    ]


def _eform_pending(conv: dict, proc: dict | None) -> bool:
    """Còn ở chặng điền tờ khai: chưa sang đính kèm thì bước Thành phần hồ sơ vẫn là kê khai."""
    if not _eforms(proc) or (proc or {}).get("mode") == "attach" or conv.get("eforms_attach_started"):
        return False
    # Tờ khai lưu bằng Xem trước → Xác nhận (thủ tục có vòng bổ sung ô): Xác nhận xong tờ khai đóng, trang về bảng
    # Thành phần hồ sơ. Đã điền hết mà không còn tờ khai nào mở thì đây là chặng đính kèm — giữ "kê khai" là trợ lý
    # đứng im mãi. Đang điều chỉnh giấy tờ để điền lại thì vẫn là kê khai.
    done = (conv.get("eform_flow") and not conv.get("eform_running") and not _next_eform(conv, proc)
            and not _eform_open_now(conv, proc) and field_review.active(conv, proc or {})
            and _documents_adjustment_target(conv) != "declaration")
    return not done


def _eform_by_variant(proc: dict, variant: str) -> dict:
    return next((item for item in _eforms(proc) if item["variant"] == variant), {})


def _eform_open_now(conv: dict, proc: dict) -> dict | None:
    """Mẫu đang mở trên cổng ở CHÍNH lượt này (router xoá formVariant khi tờ khai đã đóng)."""
    context = conv.get("form_context") or {}
    variant = str(context.get("formVariant") or "")
    if not variant or not _eform_by_variant(proc, variant):
        return None
    return {"formVariant": variant, "formSignature": list(context.get("formSignature") or [])}


def _next_eform(conv: dict, proc: dict) -> dict | None:
    filled = set(conv.get("eforms_filled") or [])
    return next((item for item in _eforms(proc) if item["variant"] not in filled), None)


def _enter_eform_phase(conv: dict, *, reset: bool) -> None:
    conv["eform_flow"] = True
    if reset:
        conv["eforms_filled"] = []
        conv["eforms_attach_started"] = False
    conv["eform_running"] = None
    conv["eform_open_sent"] = False
    conv["state"] = "reviewing"
    conv["owner_phase"] = False
    conv["main_processing_started"] = True
    conv["auto_attach_after_fill"] = False
    conv["pipeline_status"] = ""


def _eform_open_reply(conv: dict, proc: dict) -> Reply | None:
    """Extension tự bấm "Khai tờ khai" ở đúng dòng rồi tự gửi fill_eform khi tờ khai mở ra. Chỉ thử MỘT lần mỗi lượt
    điền: mở xong mà BE vẫn chưa thấy tờ khai thì quay về hướng dẫn bấm tay, không bấm lặp. None = không tự mở."""
    if not (conv.get("client_capabilities") or {}).get("supportsOpenEform") or conv.get("eform_open_sent"):
        return None
    item = _next_eform(conv, proc) or _eforms(proc)[0]
    conv["eform_open_sent"] = True
    r = Reply(*_fmt(vi.EFORM_OPENING, row=item.get("row") or "", label=item.get("label") or ""))
    r.actions = [{"type": "open_eform", "row": item.get("row"), "label": item.get("label") or "",
                  "variant": item["variant"]}]
    return r


def _eform_guide_reply(conv: dict, proc: dict, template: dict, **kw) -> Reply:
    item = _next_eform(conv, proc) or _eforms(proc)[0]
    r = Reply(*_fmt(template, row=item.get("row") or "", label=item.get("label") or "", **kw))
    r.chips = [_FILL_EFORM_CHIP,
               {"label": "📎 Đính kèm giấy tờ ▶", "send": "__action:confirm_review"}]
    return r


async def _eform_start(conv: dict, proc: dict, *, files_count: int) -> Reply:
    """Giấy tờ đã đủ: tờ khai đang mở sẵn thì điền luôn, chưa mở thì chờ công dân mở."""
    # Bộ giấy tờ mới (lần đầu / điều chỉnh) thì điền lại cả hai tờ khai; "Thử lại" sau lỗi pipeline
    # thì giữ các tờ khai đã điền xong.
    _enter_eform_phase(conv, reset=bool(
        _documents_adjustment_target(conv) or not conv.get("eform_flow")
    ))
    if _eform_open_now(conv, proc):
        return await _eform_fill(conv, proc)
    return _eform_open_reply(conv, proc) or _eform_guide_reply(conv, proc, vi.EFORM_DOCS_READY,
                                                               files_count=files_count)


async def _eform_fill(conv: dict, proc: dict) -> Reply:
    """Công dân bấm "Điền tờ khai": chạy pipeline cho đúng mẫu đang mở."""
    from app.channels.handfree.chat import pipeline_runner

    if conv.get("pipeline_status") == "running":
        return Reply(*_fmt(vi.REFILL_ALREADY_RUNNING))
    eform = _eform_open_now(conv, proc)
    if not eform:
        return _eform_open_reply(conv, proc) or _eform_guide_reply(conv, proc, vi.EFORM_NOT_OPEN)
    conv["eform_open_sent"] = False
    sid = str(conv.get("upload_session_id") or "")
    procedure_key = str(conv.get("procedure_key") or "")
    if not sid or not procedure_key:
        return Reply(*_fmt(vi.PIPELINE_ERROR, error="không còn phiên giấy tờ để điền tờ khai"))

    conv["eform_flow"] = True
    conv["eform_running"] = eform
    conv["state"] = "filling"
    conv["pipeline_status"] = "running"
    conv["pipeline_error"] = ""
    conv["fill_report"] = {}
    conv["auto_attach_after_fill"] = False
    # run_process đọc conversation từ Mongo: lưu trước khi tạo task (như điền lại).
    await conv_store.save(conv)
    pipeline_runner.spawn(pipeline_runner.run_process(conv["_id"], sid, procedure_key))
    label = _eform_by_variant(proc, eform["formVariant"]).get("label") or "tờ khai"
    return Reply(*_fmt(vi.EFORM_FILLING, label=label))


async def _eform_fill_report(conv: dict, proc: dict, rep: dict) -> Reply | None:
    """Ghi tờ khai vừa điền xong. Còn tờ khai kế tiếp → câu mời mở tờ khai đó. Hết tờ khai mà thủ tục có vòng bổ sung
    ô (tờ khai lưu bằng Xem trước → Xác nhận như tờ khai tư pháp thường) → None: người gọi báo theo luồng chuẩn (số ô
    bắt buộc, Bổ sung, Xem trước). Thủ tục không có vòng bổ sung giữ câu "lưu, đóng lại rồi đính kèm"."""
    from app.channels.handfree.chat import tracing

    variant = str((conv.get("eform_running") or {}).get("formVariant") or "")
    filled = list(conv.get("eforms_filled") or [])
    if variant and variant not in filled:
        filled.append(variant)
    conv["eforms_filled"] = filled
    conv["eform_running"] = None
    conv["state"] = "reviewing"
    conv["pipeline_status"] = ""
    nxt = _next_eform(conv, proc)
    if not nxt and field_review.active(conv, proc):
        return None
    await tracing.set_report(conv.get("trace_request_id"), "autofill", rep)
    _clear_documents_adjustment(conv)

    missing = rep["notFound"]
    note = f"\n\n⚠️ **{len(missing)} ô chưa khớp được**: {', '.join(missing[:8])}" if missing else ""
    r = Reply(*_fmt(
        vi.FILL_REPORT_REVIEW, filled=rep["filled"], missing_note=note,
        note=vi.EFORM_NEXT if nxt else vi.EFORM_ALL_FILLED,
        row=(nxt or {}).get("row") or "", label=(nxt or {}).get("label") or "",
    ))
    if nxt:
        r.chips = [_FILL_EFORM_CHIP,
                   {"label": "🔁 Điền lại tờ khai đang mở", "send": "__action:refill"},
                   {"label": "📎 Đính kèm giấy tờ ▶", "send": "__action:confirm_review"}]
    else:
        r.chips = [{"label": "📎 Đính kèm giấy tờ ▶", "send": "__action:confirm_review", "solid": True},
                   {"label": "🔁 Điền lại tờ khai đang mở", "send": "__action:refill"},
                   _supplement_documents_chip()]
    r.actions = [*tu_phap_v2.fill_card_done(conv, proc), *r.actions]
    return r


async def _handle_eform_reviewing(conv: dict, proc: dict, intent: Intent) -> Reply | None:
    """Chặng chờ/điền tờ khai điện tử. None = để _handle_reviewing xử lý như thường."""
    if intent.kind == "action" and intent.value in {"fill_eform", "refill"}:
        return await _eform_fill(conv, proc)
    if (intent.kind == "action" and intent.value in {"confirm_review", "request_attach"}) \
            or intent.kind == "confirm":
        # Đang đứng sẵn ở Thành phần hồ sơ: không chờ chuyển bước, lập kế hoạch đính kèm luôn.
        conv["eforms_attach_started"] = True
        conv["docs_target"] = "attachment"
        conv["state"] = "attaching"
        conv["pipeline_status"] = ""
        conv["attachment_plan_started"] = False
        return await _handle_attaching(conv, Intent("action", "request_attach", {}))
    if intent.kind == "action" and intent.value == "add_documents":
        return None
    if intent.kind == "event" and intent.value == "eform_open_failed":
        # Không thấy nút "Khai tờ khai" / tờ khai không mở ra trong thời gian chờ → công dân tự bấm như cũ.
        return _eform_guide_reply(conv, proc, vi.EFORM_NOT_OPEN)
    if intent.kind == "event":
        return Reply()
    # Câu hỏi/gõ khác: nhắc lại đúng việc đang chờ.
    if _next_eform(conv, proc):
        return _eform_guide_reply(conv, proc, vi.EFORM_OPEN_GUIDE)
    return None


async def _restart_declaration_pipeline(conv: dict) -> Reply:
    """Chạy lại OCR/LLM cho chính phiên giấy tờ, không phát lại fields đã cache."""
    from app.channels.handfree.chat import pipeline_runner

    if conv.get("pipeline_status") == "running":
        return Reply(*_fmt(vi.REFILL_ALREADY_RUNNING))
    if conv.get("docs_target") != "declaration":
        return Reply(*_fmt(vi.REFILL_WRONG_PAGE))
    sid = str(conv.get("upload_session_id") or "")
    procedure_key = str(conv.get("procedure_key") or "")
    if not sid or not procedure_key:
        return Reply(*_fmt(vi.PIPELINE_ERROR, error="không còn phiên giấy tờ để điền lại"))

    conv["state"] = "filling"
    conv["pipeline_status"] = "running"
    conv["pipeline_error"] = ""
    conv["fill_report"] = {}
    # Lưu trước khi tạo task: run_process đọc lại conversation từ Mongo để lấy
    # formContext mới nhất. Nếu spawn trước, task nền có thể thắng race và dùng state cũ.
    await conv_store.save(conv)
    pipeline_runner.spawn(pipeline_runner.run_process(
        conv["_id"], sid, procedure_key,
    ))
    return tu_phap_v2.refill_reply(conv, get_procedure(procedure_key), Reply(*_fmt(vi.REFILL_PROCESSING)))


async def _handle_reviewing(conv: dict, intent: Intent) -> Reply:
    from app.channels.handfree.chat import pipeline_runner

    proc = get_procedure(conv.get("procedure_key") or "") or {}
    if conv.get("eform_flow") and _eforms(proc):
        eform_reply = await _handle_eform_reviewing(conv, proc, intent)
        if eform_reply is not None:
            return eform_reply
    if intent.kind == "action" and intent.value == "refill":
        _bca_nth_refill_ready(conv, proc)
        _refill_keeps_attach_ready(conv, proc)
        return await _restart_declaration_pipeline(conv)
    if intent.kind == "action" and intent.value == "add_documents" and _docs_adjust_refills(proc):
        return await _start_refill_adjustment(conv)
    if intent.kind == "action" and intent.value == "add_documents":
        if conv.get("docs_target") != "declaration":
            return Reply(*_fmt(vi.REFILL_WRONG_PAGE))
        return await _start_documents_adjustment(conv, "declaration")
    # Nút cam ô cam kết hiện ngay sau khi điền (thông báo lưu trú không có bước đính kèm, conv còn ở reviewing).
    if intent.kind == "action" and intent.value == "tick_commit":
        return _tick_commit(conv)
    if intent.kind == "event" and intent.value == "commit_result":
        return _commit_result(conv, intent.payload or {})
    if proc.get("bcaGuestList") or (_bca_flow(conv, proc) and proc.get("hasAttachmentStep") is False
                                    and (conv.get("field_review") or {}).get("stats")):
        # Trang không có mục đính kèm: "đúng rồi" hay câu lạ đều nhắc lại tích cam kết rồi nộp, không chuyển đính kèm.
        return _bca_stay_review_reply(conv, proc, (conv.get("fill_report") or {}).get("filled", 0))
    # "Đúng rồi" ở bước này là trả lời câu hỏi đang chờ: đã rà soát xong form.
    if (intent.kind == "action" and intent.value in {"confirm_review", "request_attach"}) \
            or intent.kind == "confirm":
        if attach_off(conv):
            return _attach_off_reply(conv, proc)
        conv["state"] = "attaching"
        # Cổng đính kèm CÙNG TRANG kê khai (samePageAttach): không có trang "Thành phần hồ sơ" để chờ —
        # bấm đính kèm là chạy planner ngay trên trang hiện tại.
        same_page = _same_page_attach(conv, proc)
        if conv.get("docs_target") == "declaration" and not same_page:
            conv["pipeline_status"] = "waiting_attachment_page"
            conv["attachment_plan_started"] = False
            return _bca_nth_next_reply(conv, proc) or Reply(*_fmt(vi.ATTACH_REQUEST_ON_DECLARATION))
        if not same_page and _wait_for_attachment_context(conv):
            conv["pipeline_status"] = "waiting_attachment_page"
            conv["attachment_plan_started"] = False
            return Reply(*_fmt(vi.WAIT_ATTACHMENT_PAGE))
        conv["pipeline_status"] = "running"
        conv["attachment_plan_started"] = True
        pipeline_runner.spawn(pipeline_runner.run_attach(
            conv["_id"], conv.get("upload_session_id") or "", conv.get("procedure_key") or "",
            _attachment_options(conv)))
        return tu_phap_v2.attach_planning_reply(conv, get_procedure(conv.get("procedure_key") or ""))
    r = Reply(*_fmt(vi.FILL_REPORT_REVIEW, filled=(conv.get("fill_report") or {}).get("filled", 0),
                    missing_note=""))
    r.chips = [_declaration_next_chip(conv, proc),
               {"label": "🔁 Điền lại thông tin", "send": "__action:refill"},
               _supplement_documents_chip()]
    return r


async def _handle_attaching(conv: dict, intent: Intent) -> Reply:
    if intent.kind == "action" and intent.value in {"refill", "fill_eform"} and conv.get("eform_flow"):
        proc = get_procedure(conv.get("procedure_key") or "") or {}
        if _eforms(proc):
            # Công dân mở lại một tờ khai để sửa: điền lại đúng mẫu đang mở, không đụng đính kèm.
            return await _eform_fill(conv, proc)
    if intent.kind == "action" and intent.value == "refill":
        _bca_nth_refill_ready(conv, get_procedure(conv.get("procedure_key") or "") or {})
        _refill_keeps_attach_ready(conv, get_procedure(conv.get("procedure_key") or "") or {})
        return await _restart_declaration_pipeline(conv)
    if (intent.kind == "action" and intent.value == "add_documents"
            and _docs_adjust_refills(get_procedure(conv.get("procedure_key") or ""))):
        # Form + bảng đính kèm cùng trang: điều chỉnh giấy tờ = điền lại tờ khai (đang đính dở thì chờ xong).
        if conv.get("attach_action_in_progress"):
            return Reply(*_fmt(vi.ATTACH_RUNNING))
        return await _start_refill_adjustment(conv)
    if intent.kind == "action" and intent.value == "add_documents":
        if conv.get("docs_target") != "declaration":
            return Reply(*_fmt(vi.REFILL_WRONG_PAGE))
        return await _start_documents_adjustment(conv, "declaration")
    if intent.kind == "event" and intent.value in {"attach_started", "attach_heartbeat"}:
        _renew_attach_action(conv, str(intent.payload.get("dispatch_id") or ""))
        return Reply()
    if (intent.kind == "action" and intent.value in {"request_attach", "confirm_review"}
            and attach_off(conv)):
        return _attach_off_reply(conv, get_procedure(conv.get("procedure_key") or "") or {})
    same_page = _same_page_attach(conv, get_procedure(conv.get("procedure_key") or "") or {})
    if (intent.kind == "action" and intent.value in {"request_attach", "confirm_review"}
            and conv.get("docs_target") == "declaration" and not same_page):
        # Bấm lại "Đính kèm giấy tờ" khi còn ở trang kê khai (vd cổng vừa chặn vì ô trống): eForm Nth Bộ Công an thì bấm
        # "Đồng ý và tiếp tục" lần nữa; nơi khác giữ như cũ (request_attach → câu bảo sang trang, confirm_review → xuống dưới).
        if conv.get("pipeline_status") != "running":
            nxt = _bca_nth_next_reply(conv, get_procedure(conv.get("procedure_key") or "") or {})
            if nxt is not None:
                return nxt
        if intent.value == "request_attach":
            return Reply(*_fmt(vi.ATTACH_REQUEST_ON_DECLARATION))
    if (intent.kind == "action" and intent.value == "request_attach"
            and (conv.get("docs_target") == "attachment" or same_page)):
        # Công dân đang đứng đúng trang: dùng plan đã lưu nếu có; nếu chưa có thì khởi động
        # planner ngay. Không rơi xuống câu "đang ở Kê khai" chỉ vì pipeline_status còn là
        # waiting_attachment_page từ thời điểm điền form xong.
        replan = _replan_attach_if_settings_changed(conv)
        if replan is not None:
            return replan
        if conv.get("attach_plan") and not conv.get("attach_action_in_progress"):
            return await _handle_attaching(conv, Intent("event", "attach_ready"))
        if conv.get("pipeline_status") == "error":
            return await _handle_attaching(conv, Intent("event", "pipeline_error"))
        if not conv.get("attachment_plan_started"):
            from app.channels.handfree.chat import pipeline_runner
            conv["attachment_plan_started"] = True
            conv["pipeline_status"] = "running"
            pipeline_runner.spawn(pipeline_runner.run_attach(
                conv["_id"], conv.get("upload_session_id") or "",
                conv.get("procedure_key") or "",
                _attachment_options(conv, _attach_mode_options(conv)),
            ))
            return tu_phap_v2.attach_planning_reply(conv, get_procedure(conv.get("procedure_key") or ""))
        if conv.get("attach_action_in_progress"):
            return Reply(*_fmt(vi.ATTACH_RUNNING))
    if intent.kind == "event" and intent.value == "attach_ready":
        # WS attach_ready và watcher page_status có thể tới sát nhau. Chỉ một lượt được
        # phát action; nếu trang chưa đúng bước, attach_blocked sẽ mở khóa để thử lại.
        if conv.get("attach_action_in_progress"):
            return Reply()
        # Nút "🔁 Đính kèm lại" cũng đi đường này: cán bộ vừa đổi gộp/tách trong Cài đặt thì
        # lập lại kế hoạch theo cài đặt mới thay vì phát lại kế hoạch cũ.
        replan = _replan_attach_if_settings_changed(conv)
        if replan is not None:
            return replan
        plan = conv.get("attach_plan") or []
        if not plan and conv.get("attach_errors") and not conv.get("attach_plan_stt1_virtual"):
            # Planner cố ý không xếp tệp nào và đã ghi lý do (vd trích lục chế độ chỉ giấy ủy quyền): không phát lệnh đính
            # rỗng — extension sẽ báo "không có file", chồng thêm hai câu lỗi lên câu lý do. Nói một câu, mở đường sửa giấy.
            _clear_documents_adjustment(conv)
            conv["state"] = "done"
            r = Reply(*_fmt(vi.ATTACH_PLAN_EMPTY, skipped_note=attach_skipped_note(conv)))
            r.chips = [_supplement_documents_chip()]
            return r
        plan_list = "\n".join(_attachment_plan_line(p) for p in plan[:10]) or "- (không có mục nào)"
        if conv.get("attach_mode") == "split" and conv.get("procedure_key") == "chung-thuc-chu-ky":
            dossier_count = sum(1 for item in plan if not _is_signature_identity_plan_item(item))
            template = vi.ATTACH_PLAN_READY_SIGNATURE_SPLIT
        elif conv.get("attach_mode") == "split":
            dossier_count = len(plan)
            template = vi.ATTACH_PLAN_READY_SPLIT
        else:
            dossier_count = len(plan)
            template = vi.ATTACH_PLAN_READY
        # Planner ghi lý do bỏ tệp vào attach_errors; nói TRƯỚC khi đính để cán bộ không phải
        # đoán vì sao thiếu tệp (trước đây lý do này không bao giờ ra tới màn hình).
        skipped_note = attach_skipped_note(conv)
        r = Reply(*_fmt(
            template, count=dossier_count, plan_list=plan_list,
            skipped_note=skipped_note,
            note=vi.ATTACH_PLAN_SKIPPED_NOTE if skipped_note else None,
        ))
        # Hợp đồng cũ: FE engine attach nhận {attachments, files} — file lấy theo URL phiên,
        # procedure để engine chuẩn hoá plan theo thủ tục (normalizeAttachmentPlan).
        r.actions = [_attach_plan_action(conv, plan)]
        return tu_phap_v2.attach_plan_reply(conv, get_procedure(conv.get("procedure_key") or ""), r)
    if intent.kind == "event" and intent.value == "attach_blocked":
        # FE thấy trang còn ở bước kê khai (wizard chưa sang Thành phần hồ sơ) nên KHÔNG
        # chạy engine → dặn chuyển bước; watcher thấy đúng bước sẽ tự đính (page_status dưới).
        report_dispatch_id = str(intent.payload.get("dispatch_id") or "")
        current_dispatch_id = str(conv.get("attach_action_dispatch_id") or "")
        if report_dispatch_id and current_dispatch_id and report_dispatch_id != current_dispatch_id:
            return Reply()  # report trễ của action cũ không được mở khóa action mới.
        _clear_attach_action(conv)
        return Reply(*_fmt(vi.ATTACH_WRONG_PAGE))
    if intent.kind == "event" and intent.value == "page_status":
        # attach_ready/pipeline_error là tín hiệu WS dùng một lần. Nếu sidebar rớt mạng hoặc
        # reload đúng lúc đó, probe page_status phải phục hồi từ trạng thái bền trong Mongo.
        if conv.get("pipeline_status") == "error":
            return await _handle_attaching(conv, Intent("event", "pipeline_error"))
        plan = conv.get("attach_plan") or []
        proc = get_procedure(conv.get("procedure_key") or "") or {}
        # Tờ khai mở ngay trên bảng Thành phần hồ sơ (declarationEforms): thanh bước đã là 3 nhưng tờ khai còn đang
        # điền / chưa Xác nhận → chưa phải lúc đính kèm.
        attachment_page_reached = (not _eform_pending(conv, proc)
                                   and _attachment_page_reached(conv, proc, intent.payload))
        if attachment_page_reached and plan and not conv.get("attach_done"):
            replan = _replan_attach_if_settings_changed(conv)
            if replan is not None:
                return replan
        if (
            attachment_page_reached
            and plan
            and not conv.get("attach_done")
            and not conv.get("attach_action_in_progress")
            # Hỏng liên tiếp cùng một kế hoạch → chỉ chạy lại khi cán bộ tự bấm.
            and int(conv.get("attach_fail_streak") or 0) < 2
        ):
            r = Reply(*_fmt(vi.ATTACH_PAGE_REACHED))
            r.actions = [_attach_plan_action(conv, plan)]
            return tu_phap_v2.attach_plan_reply(conv, get_procedure(conv.get("procedure_key") or ""), r)
        if (attachment_page_reached and not plan
                and not conv.get("attachment_plan_started")):
            from app.channels.handfree.chat import pipeline_runner
            conv["attachment_plan_started"] = True
            conv["pipeline_status"] = "running"
            pipeline_runner.spawn(pipeline_runner.run_attach(
                conv["_id"], conv.get("upload_session_id") or "", conv.get("procedure_key") or "",
                _attachment_options(conv, _attach_mode_options(conv))))
            return tu_phap_v2.attach_planning_reply(conv, get_procedure(conv.get("procedure_key") or ""))
        return Reply()  # trang chưa tới bước đính kèm → im lặng chờ
    if intent.kind == "action" and intent.value == "attach_report":
        # FE báo kết quả đính THẬT trên trang → hoàn thành (bước nộp cuối người dân tự bấm).
        files = attach_files.parse(conv, intent.payload)
        attach_files.ensure_errors(intent.payload, files)
        if isinstance(intent.payload.get("review"), dict) and field_review.flow_v2(
                conv, get_procedure(conv.get("procedure_key") or "")):
            # eForm Nth Bộ Công an: extension đếm lại ô của form cùng trang sau lượt đính (_attach_plan_action
            # fieldReview) → kết luận đính xong theo số ô mới nhất.
            field_review.update_stats(conv, intent.payload["review"])
        attached = int(intent.payload.get("attached") or 0)
        skipped = int(intent.payload.get("skipped") or 0)
        errors = [str(e) for e in (intent.payload.get("errors") or []) if e]
        report_dispatch_id = str(intent.payload.get("dispatch_id") or "")
        current_dispatch_id = str(conv.get("attach_action_dispatch_id") or "")
        if report_dispatch_id and current_dispatch_id and report_dispatch_id != current_dispatch_id:
            return Reply()  # report trễ không được chốt hoặc xóa lease của lượt đang chạy.
        _clear_attach_action(conv)
        if attached > 0:
            conv["attach_has_files"] = True  # lượt đính kèm sau trên hồ sơ này phải gỡ tệp cũ
        from app.channels.handfree.chat import tracing
        report = {"attached": attached, "skipped": skipped, "errors": errors,
                  "mode": intent.payload.get("mode") or conv.get("attach_mode") or "merge"}
        for key in ("dossiersTotal", "dossiersSucceeded", "dossiersFailed", "queueId"):
            if key in intent.payload:
                report[key] = intent.payload[key]
        await tracing.set_report(conv.get("attach_trace_request_id"), "attach", report)
        if attached == 0 and _SPLIT_QUEUE_BUSY_ERROR in errors:
            # Extension từ chối trước khi đính (hàng đợi tách lượt trước còn treo ở tab cũ): kế hoạch không sai →
            # không tính vào chuỗi hỏng, không bảo sửa giấy, không liệt kê từng tệp cùng một lý do.
            r = Reply(*_fmt(vi.ATTACH_SPLIT_BUSY))
            r.chips = [{"label": "🔁 Đính kèm lại", "send": "__event:attach_ready", "solid": True}]
            return tu_phap_v2.attach_failed_reply(conv, get_procedure(conv.get("procedure_key") or ""), r)
        if attached == 0 and not (skipped > 0 and not errors):
            # Không gắn được tệp nào (thường do trang chưa ở bước Thành phần hồ sơ) →
            # KHÔNG chốt xong, giữ bước attaching để thử lại được.
            # Lần hỏng thứ 2 trở đi: kế hoạch được phát lại Y NGUYÊN nên bấm lại chắc chắn hỏng
            # tiếp. Đổi sang đường thoát thật (sửa giấy tờ → lập kế hoạch mới) và khoá luôn nhánh
            # tự phát lệnh của watcher trang, nếu không cặp "thử → lỗi" tự sinh mãi.
            conv["attach_fail_streak"] = int(conv.get("attach_fail_streak") or 0) + 1
            # Có danh sách tệp lỗi (thẻ attach_files) thì không lặp câu lỗi kỹ thuật vào câu chính.
            note = f": *{errors[0]}*" if errors and not files else ""
            repeated = conv["attach_fail_streak"] >= 2
            r = Reply(*_fmt(vi.ATTACH_NONE_REPEAT if repeated else vi.ATTACH_NONE, error_note=note))
            r.chips = [{"label": "🔁 Đính kèm lại", "send": "__event:attach_ready", "solid": not repeated}]
            if repeated:
                r.chips.insert(0, {**_supplement_documents_chip(), "solid": True})
            r = tu_phap_v2.attach_failed_reply(conv, get_procedure(conv.get("procedure_key") or ""), r)
            return attach_files.apply(r, files)
        conv["attach_fail_streak"] = 0
        conv["attach_done"] = True
        conv["state"] = "done"
        _clear_documents_adjustment(conv)
        # Cổng 2-tab cùng trang: cả hai bước chạy liền một mạch không nghỉ → chốt lại kết quả
        # từng bước (điền đơn + đính kèm) trong một câu cho công dân nắm được toàn cảnh.
        # Tính TRƯỚC để đi qua note= của _fmt; nối tay vào r sẽ lẫn khối Việt–Mông và bắt
        # giọng Mông đọc chữ Việt (xem chú thích ở _fmt).
        proc_done = get_procedure(conv.get("procedure_key") or "") or {}
        fill_rep = conv.get("fill_report") or {}
        filled_count = int(fill_rep.get("filled") or 0)
        recap = (
            vi.SAME_PAGE_TWO_STEP_SUMMARY
            if proc_done.get("samePageAttach") and filled_count > 0 and attached > 0
            else None
        )
        recap_kw = {"filled": filled_count, "attached": attached} if recap else {}
        split_submit.clear(conv)  # lượt đính gộp không được mang sổ của lượt tách trước
        if conv.get("attach_mode") == "split":
            total = int(intent.payload.get("dossiersTotal") or len(conv.get("attach_plan") or []))
            succeeded = int(intent.payload.get("dossiersSucceeded") or attached)
            failed = int(intent.payload.get("dossiersFailed") or max(0, total - succeeded))
            split_submit.start(conv, total)
            if failed or errors:
                err_list = "\n".join(f"- {e}" for e in errors[:5]) or f"- {failed} hồ sơ chưa đính kèm được"
                r = Reply(*_fmt(vi.ATTACH_SPLIT_DONE_WITH_ERRORS, succeeded=succeeded,
                                total=total, error_list=err_list, note=recap, **recap_kw))
            else:
                r = Reply(*_fmt(vi.ATTACH_SPLIT_DONE, succeeded=succeeded, total=total,
                                note=recap, **recap_kw))
        elif attached == 0 and skipped > 0:
            # Cổng bắt tích ô cam kết (Bộ Công an — tách hộ, ảnh 24/11/2026): tệp có sẵn cũng nhắc tích ô trước khi nộp.
            _tpl, commit = _attach_done_template(proc_done)
            r = Reply(*_fmt(vi.ATTACH_ALL_FILES_EXIST_COMMIT if commit else vi.ATTACH_ALL_FILES_EXIST,
                            note=recap, commit=commit, **recap_kw))
        elif errors:
            err_list = "\n".join(f"- {e}" for e in errors[:5])
            # recap_kw đã mang sẵn "attached" khi có câu tóm tắt → gộp dict, không truyền trùng khoá.
            r = Reply(*_fmt(vi.ATTACH_DONE_WITH_ERRORS, error_list=err_list,
                            note=recap, **{**recap_kw, "attached": attached}))
        else:
            done_tpl, commit = _attach_done_template(proc_done)
            if proc_done.get("bcaPagePhotos") and _bca_same_page(proc_done, conv.get("docs_page_context")):
                # Ô ảnh đầu trang (1.013066): báo đã gắn ảnh, không có bảng Thành phần hồ sơ; kết luận số ô theo sau.
                done_tpl = vi.ATTACH_DONE_PAGE_PHOTOS_BCA
            elif not commit and proc_done.get("resultMethodHint") and _bca_same_page(proc_done, conv.get("docs_page_context")):
                # eForm Nth Bộ Công an cùng trang: còn chọn Nơi nhận (cùng trang, trên bảng) rồi "Đồng ý và tiếp tục".
                done_tpl = vi.ATTACH_DONE_SAME_PAGE_BCA
            r = Reply(*_fmt(done_tpl, note=recap, commit=commit, **{**recap_kw, "attached": attached}))
        # Luồng dẫn từng bước: thay lời "tự bấm Nộp hồ sơ" bằng nút chuyển sang bước nhận kết
        # quả. Chế độ tách hồ sơ VẪN có nút, chỉ khác câu chữ: nút bấm qua sendToContent gắn
        # chặt tab của sidebar nên nó luôn chuyển đúng hồ sơ ở tab gốc; các tab tách không có
        # khung lái nên công dân tự bấm trên trang, và câu thoại phải nói rõ điều đó.
        guided_step = guided.result_flow_enabled(conv, proc_done)
        if guided_step and not errors and not (attached == 0 and skipped > 0):
            guided_kw = {"attached": attached, **guided.step_labels(proc_done)}
            if recap:
                guided_kw["filled"] = filled_count
            if conv.get("attach_mode") == "split":
                r = Reply(*_fmt(vi.GUIDED_ATTACH_SPLIT_DONE, succeeded=succeeded, total=total,
                                note=recap, **guided_kw))
            else:
                r = Reply(*_fmt(vi.GUIDED_ATTACH_DONE, note=recap, **guided_kw))
        # Gắn chip SAU khi đã chốt xong Reply: dựng Reply mới ở trên là thay cả danh sách chip,
        # gắn trước thì nút "Điều chỉnh giấy tờ" bị nuốt mất.
        # Thứ tự: sửa giấy tờ trước, nút chuyển bước xuống cuối — nó tràn ngang và nổi bật nên
        # đứng cuối mới không át nút còn lại.
        r.chips = [_supplement_documents_chip()]
        # Đã chứng thực cả thẻ chủ hồ sơ: chừa đường đổi ý ngay tại chỗ. Cần số định danh chủ hồ sơ để planner chỉ bỏ
        # đúng thẻ đó (thiếu thì nó bỏ mọi thẻ căn cước, kể cả thẻ đem chứng thực). Tách nhiều tab: đính lại mở lại cả loạt.
        if (guided_step and conv.get("certify_identity") is True and conv.get("attach_mode") != "split"
                and (conv.get("owner_context") or {}).get("identityNumber")):
            r.chips.append(guided.drop_owner_identity_chip())
        if guided_step:
            r.chips.append(guided.attach_cta_chip())
        elif not errors:
            # Tệp đã có sẵn (không đính trùng) vẫn phải qua ô cam kết trước nút Nộp hồ sơ.
            r.chips += _commit_chip(conv, proc_done)
        if lien_thong.enabled(conv, proc_done):
            r = lien_thong.attach_done_reply(conv, proc_done, r, attached=attached, skipped=skipped, errors=errors,
                                             split=conv.get("attach_mode") == "split")
        elif bxd.enabled(conv, proc_done):
            r = bxd.attach_done_reply(conv, proc_done, r, attached=attached, skipped=skipped, errors=errors,
                                      split=conv.get("attach_mode") == "split")
        elif bac_ninh.enabled(conv, proc_done):
            r = bac_ninh.attach_done_reply(conv, proc_done, r, attached=attached, skipped=skipped, errors=errors)
        elif lai_chau.enabled(conv, proc_done):
            r = lai_chau.attach_done_reply(conv, proc_done, r, attached=attached, skipped=skipped, errors=errors)
        elif _bca_flow(conv, proc_done):
            r = _bca_attach_done_reply(conv, proc_done, r, errors=errors)
        else:
            r = tu_phap_v2.attach_done_reply(conv, proc_done, r, attached=attached, skipped=skipped, errors=errors,
                                             guided_step=bool(guided_step), split=conv.get("attach_mode") == "split")
        if _bca_nth_review(conv, proc_done) and _bca_same_page(proc_done, conv.get("docs_page_context")):
            # eForm Nth có vòng bổ sung ô (supportsBcaNthReview, user 19/11): kết luận theo số ô của form cùng trang —
            # còn ô bắt buộc trống thì chưa hiện "Đồng ý và tiếp tục", chỉ "Bổ sung…" + Điền lại tờ khai.
            r = _bca_nth_attach_done_reply(conv, proc_done, r, errors=errors)
        elif (not errors and _bca_same_page(proc_done, conv.get("docs_page_context"))
                and lai_chau.enabled(conv, proc_done)
                and not any(isinstance(c, dict) and c.get("cta") for c in r.chips or [])):
            # eForm Nth Bộ Công an đính cùng trang (thị thực 1.001194): nút cam "Đồng ý và tiếp tục" — trợ lý bấm nút cùng
            # tên cuối trang (lệnh lc_next, content/laichau/portal.js) sau khi công dân chọn Nơi nhận (user 18/11).
            r.chips = [*(r.chips or []), lai_chau.next_chip()]
        # Đính tách nhiều tab: đính lại sẽ mở lại cả loạt hồ sơ → chỉ đính 1 tab mới có nút đính lại riêng tệp lỗi.
        split_mode = conv.get("attach_mode") == "split"
        r = attach_files.apply(
            r, files, retry=not split_mode,
            hint=vi.ATTACH_FILES_HINT_SPLIT if split_mode else vi.ATTACH_FILES_HINT_RETRY,
        )
        # Không bắt công dân bấm thêm nút hoàn thành. state=done bật watcher; khi cổng báo
        # nộp thành công, event submitted sẽ hiển thị lời chốt rồi tự về màn bắt đầu.
        return r
    if intent.kind == "event" and intent.value == "pipeline_error":
        proc = get_procedure(conv.get("procedure_key") or "") or {}
        if proc.get("mode") == "attach":
            r = Reply(*_fmt(vi.ATTACH_PIPELINE_ERROR, error=conv.get("pipeline_error") or "không rõ"))
            # Attach-only không có state reviewing/confirm_review; thử lại trực tiếp trên chính
            # các tệp đã lưu trong phiên, không bắt người dân tải lại.
            r.chips = [{"label": "🔁 Thử lập kế hoạch lại", "send": "__event:docs_complete", "solid": True}]
            conv["state"] = "collecting_docs"
        else:
            r = Reply(*_fmt(vi.PIPELINE_ERROR, error=conv.get("pipeline_error") or "không rõ"))
            r.chips = [{"label": "🔁 Thử lại", "send": "__action:confirm_review", "solid": True}]
            conv["state"] = "reviewing"
        return tu_phap_v2.attach_failed_reply(conv, proc, r)
    # Chỉ nói "đang lập kế hoạch" khi pipeline THỰC SỰ chạy. Trước đây mọi intent
    # unknown đều rơi vào câu này, khiến công dân chờ dù không có tác vụ nào được spawn.
    if conv.get("pipeline_status") == "running":
        return Reply(*_fmt(vi.ATTACH_PLANNING))
    if (conv.get("docs_target") == "declaration"
            or conv.get("pipeline_status") == "waiting_attachment_page"):
        return Reply(*_fmt(vi.ATTACH_REQUEST_ON_DECLARATION))
    return Reply(*_fmt(vi.ATTACH_REQUEST_UNKNOWN))


def _done_chips() -> list:
    # Không còn nút hoàn thành thủ công; chỉ giữ quyền xoá nếu người dùng chủ động nhập
    # số điện thoại/lưu hồ sơ qua nhánh tương thích cũ.
    return [
        {"label": "🗑️ Xóa dữ liệu", "send": "__action:delete_data"},
    ]


def _portal_needs_submit_click(conv: dict) -> bool:
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    hosts = list((proc.get("detect") or {}).get("urlScope") or [])
    if conv.get("submit_portal_host"):
        hosts.append(conv["submit_portal_host"])
    return needs_submit_click(hosts)


def _supports_rating(conv: dict) -> bool:
    """Client bản mới hiểu card 'rating'. Client cũ không khai → giữ nguyên luồng cũ."""
    return bool((conv.get("client_capabilities") or {}).get("supportsRating"))


def _rating_card(conv: dict | None = None) -> dict:
    """Card đánh giá trải nghiệm (server-driven text) — FE dựng UI 5 mức + lý do + nói.

    Tài khoản Ninh Bình bật cài đặt phiếu Mẫu 01 (và extension hiểu card đó) → card phiếu Mẫu 01 thay thế.
    """
    if survey_form.applies(conv):
        return survey_form.card()
    return {"kind": "rating", **vi.RATING_CARD}


def _rating_logout_delay_ms(conv: dict | None = None) -> int:
    """Hẹn tự đăng xuất trong lúc card đánh giá đang mở: phiếu Mẫu 01 dài hơn phiếu nhanh nên chờ 5 phút
    (đồng hồ FE không gia hạn khi đã chạy — 2 phút dễ đăng xuất công dân giữa lúc đang điền)."""
    return survey_form.LOGOUT_DELAY_MS if survey_form.applies(conv) else 120_000


def _logout_wait_action(delay_ms: int) -> dict:
    """Hẹn tự đăng xuất công dân + chữ hộp đếm ngược 30 giây cuối. Hộp hiện cả khi card đánh giá còn mở (câu hỏi đăng
    xuất chỉ ra sau khi đánh giá xong — bỏ qua đánh giá thì trước đây tự đăng xuất không báo). Extension cũ bỏ qua
    khoá "warning"."""
    w = vi.LOGOUT_WARNING
    warning = {"before_ms": 30_000, "text": w["md"], "tts": w["tts"], "ok": w["ok"], "stay": w["stay"]}
    if _TURN_LANG.get() == "hmong":
        hm = mong.LOGOUT_WARNING
        warning.update(textHmong=hm["md"], ttsHmong=hm["tts"], okHmong=hm["ok"], stayHmong=hm["stay"])
    return {"type": "await_logout_choice", "delay_ms": delay_ms, "warning": warning}


def _rating_invite_tts(conv: dict | None = None) -> str:
    _, tts = _fmt(vi.SURVEY_MAU01_INVITE if survey_form.applies(conv) else vi.RATE_INVITE)
    return tts


def _rating_level_label(level) -> str:
    # Dùng chung helper với Auto Fill để hai kênh không sinh ra hai bộ nhãn lệch nhau.
    return rating_card.level_label(level)


def _split_submit_wait_reply(conv: dict) -> Reply:
    done, total = split_submit.progress(conv)
    r = Reply(*_fmt(vi.SPLIT_SUBMIT_WAITING, done=done, total=total, left=total - done))
    r.chips = [split_submit.done_chip()]
    return r


async def _split_submit_released(conv: dict, proc: dict | None) -> Reply:
    """Đủ hồ sơ tách (hoặc cán bộ bấm "Đã nộp hết") → chạy tiếp nhánh nộp thành công đã giữ lại."""
    if tpm.is_active(proc, conv) and tpm.auto_flow(conv):
        return tpm.on_submitted(conv)
    return await _handle_done(conv, Intent(kind="event", value="submitted"))


def _rating_card_reply(conv: dict | None = None) -> Reply:
    """Hiện card đánh giá NHƯ MỘT KHỐI — KHÔNG bong bóng (title card đã là câu mời), chỉ đọc tts.
    Card tự morph (mời→chọn mức→lý do→cảm ơn) ở FE nên không đẻ thêm bong bóng nào."""
    r = Reply("", _rating_invite_tts(conv))
    r.cards = [_rating_card(conv)]
    r.actions = [_logout_wait_action(_rating_logout_delay_ms(conv))]
    return r


def logout_timer_armed(conv: dict) -> bool:
    """Đồng hồ tự đăng xuất 2 phút chỉ chạy khi cổng đã xác nhận nộp xong (hoặc luồng tự động trang hộ tịch mới: bấm
    nộp = đã nộp)."""
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    return bool(conv.get("submitted_completed") or (tpm.is_active(proc, conv) and tpm.auto_flow(conv)))


def _logout_choice_reply(arm_timer: bool = True, conv: dict | None = None) -> Reply:
    """Câu hỏi đăng xuất + 2 chip (+ hẹn tự đăng xuất) — dùng lại sau khi đánh giá xong.

    arm_timer=False: CHỈ hiện 2 nút, KHÔNG khởi động đồng hồ tự đăng xuất 2 phút. Dùng khi công
    dân đã đánh giá xong nhưng cổng CHƯA xác nhận nộp (event `submitted` phần lớn cổng không fire):
    phải hiện nút để công dân chọn được, nhưng chưa auto-đăng-xuất kẻo cổng còn báo thiếu giấy tờ.
    Nút vẫn bấm tay được (FE returnToStart chạy độc lập với đồng hồ). Khi `submitted` fire sau đó,
    _handle_done sẽ khởi động đồng hồ mà không đẻ khối nút thứ hai.
    """
    r = Reply(*_fmt(vi.DONE_SUBMITTED))
    r.chips = [
        {"label": "Có, hãy đăng xuất", "send": "__action:logout_citizen", "solid": True},
        {"label": "Không, nộp thêm hồ sơ", "send": "__action:continue_dossiers"},
    ]
    if conv is not None and dvc_rating.enabled(conv):
        # Tài khoản Bắc Ninh: thêm lựa chọn đánh giá hồ sơ trên Cổng DVC quốc gia (chat/dvc_rating.py).
        r.chips.append(dvc_rating.offer_chip())
    if arm_timer:
        r.actions = [_logout_wait_action(120_000)]
    return r


def _retry_failed_attach(conv: dict) -> Reply:
    """Nút "Đính lại các tệp lỗi": phát lại kế hoạch đang có mà không gỡ tệp đã lên — engine bỏ qua tệp đã nằm trên
    trang nên chỉ tệp còn thiếu được đính. Đính tách nhiều tab không có nút này (đính lại là mở lại cả loạt hồ sơ)."""
    plan = conv.get("attach_plan") or []
    if (not plan or conv.get("attach_mode") == "split" or conv.get("attach_action_in_progress")
            or conv.get("submitted_completed")):
        return Reply()
    conv["state"] = "attaching"
    conv["attach_done"] = False
    conv["attach_keep_existing"] = True
    r = Reply(*attach_files.retry_say())
    r.actions = [_attach_plan_action(conv, plan)]
    return tu_phap_v2.attach_plan_reply(conv, get_procedure(conv.get("procedure_key") or ""), r)


def _business_refill(conv: dict) -> Reply:
    """Nút "Điền lại" (luồng tờ khai HkdOnline): chạy lại máy điền với dữ liệu đã đọc, không đọc lại giấy, không đính
    lại tệp. Luồng hỏi đáp có câu trả lời ngoài giấy tờ (business_pages không có) nên không áp dụng."""
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    if conv.get("submitted_completed"):
        return Reply(*_fmt(vi.ATTACH_SUPPLEMENT_AFTER_SUBMIT))
    if not _business_redo_ok(proc) or not conv.get("business_pages") or conv.get("hkd"):
        return Reply()
    conv["state"] = "filling"
    conv["pipeline_status"] = "business_ready"
    conv["business_action_started"] = False
    conv["business_result"] = None
    conv["business_refill_only"] = True
    return _business_ready_reply(conv)


async def _handle_done(conv: dict, intent: Intent) -> Reply:
    """Cổng báo nộp thành công: (đánh giá nếu client hỗ trợ →) chờ cán bộ chọn đăng xuất/giữ phiên."""
    if intent.kind == "action" and intent.value == "add_documents":
        if conv.get("submitted_completed"):
            return Reply(*_fmt(vi.ATTACH_SUPPLEMENT_AFTER_SUBMIT))

        # Mở lại CHÍNH phiên cũ: modal vẫn thấy đủ file; planner đọc toàn bộ danh sách
        # còn lại và extension tự bỏ qua file trùng đã có trên cổng.
        # HkdOnline: điền + đính chạy chung một máy → lượt điều chỉnh đọc lại giấy, điền lại cả hồ sơ.
        proc = get_procedure(conv.get("procedure_key") or "") or {}
        if _is_enterprise(proc):
            # Hồ sơ doanh nghiệp: không chạy lại máy điền / máy đính kèm chung trên trang ĐKKD (trùng bản ghi danh sách).
            return Reply(*_fmt(vi.ENTERPRISE_NO_REDO))
        if _docs_adjust_refills(proc):
            # Thủ tục Bộ Công an (form + bảng cùng trang): chốt xong điền lại tờ khai; đính lại là lệnh "Đính kèm lại".
            return await _start_refill_adjustment(conv)
        return await _start_documents_adjustment(conv, "business" if _business_redo_ok(proc) else "attachment")

    if intent.kind == "action" and intent.value == "business_refill":
        return _business_refill(conv)

    if intent.kind == "action" and intent.value == "business_attach_more":
        if conv.get("submitted_completed"):
            return Reply(*_fmt(vi.ATTACH_SUPPLEMENT_AFTER_SUBMIT))
        if not _business_attach_more_on(conv, get_procedure(conv.get("procedure_key") or "")):
            return Reply()
        return await _start_documents_adjustment(conv, "business_attach")

    if intent.kind == "action" and intent.value == "reattach":
        if conv.get("submitted_completed"):
            return Reply(*_fmt(vi.ATTACH_SUPPLEMENT_AFTER_SUBMIT))
        return await _reattach_now(conv)

    if intent.kind == "action" and intent.value == "refill" and not conv.get("submitted_completed"):
        # eForm Nth Bộ Công an: đính xong cùng trang, form kê khai vẫn hiện → "Điền lại tờ khai" chạy lại lượt điền (không
        # đính lại). Thủ tục khác giữ hành vi cũ (lệnh nội bộ ở bước này bị nuốt).
        proc = get_procedure(conv.get("procedure_key") or "") or {}
        if _bca_nth(proc):
            _bca_nth_refill_ready(conv, proc)
            return await _restart_declaration_pipeline(conv)
        if _docs_adjust_refills(proc):
            _refill_keeps_attach_ready(conv, proc)
            return await _restart_declaration_pipeline(conv)

    if intent.kind == "action" and intent.value == attach_files.RETRY_ACTION:
        return _retry_failed_attach(conv)
    if intent.kind == "action" and intent.value == "tick_commit":
        return _tick_commit(conv)
    if intent.kind == "event" and intent.value == "commit_result":
        return _commit_result(conv, intent.payload or {})

    if intent.kind == "event" and intent.value == "submitted":
        # Trang thành công có thể reload/dựng lại sidebar và phát trùng event. Sau lượt đầu,
        # chỉ cho FE khôi phục bộ đếm; KHÔNG phát lại lời nhắn/chip và KHÔNG hồi sinh lựa
        # chọn pending sau khi cán bộ đã chọn logout hoặc tiếp tục nộp hồ sơ.
        if conv.get("submitted_completed"):
            # Reload/nhắc lại ở màn kết thúc: còn chờ ĐÁNH GIÁ thì dựng lại card (kể cả đã log
            # mức ở bước 1 nhưng chưa chốt); còn chờ chọn đăng xuất thì chỉ khôi phục bộ đếm;
            # đã xong thì im (không phát trùng).
            if conv.get("awaiting_rating"):
                return _rating_card_reply(conv)
            if conv.get("submitted_logout_decision") == "pending":
                r = Reply()
                r.actions = [_logout_wait_action(120_000)]
                return r
            return Reply()
        # Cổng Form.io: panel "Nộp hồ sơ thành công" nằm sẵn (ẩn) trong DOM từ bước đầu, bản 1.10.1+ dò
        # nhầm nó thành toast → đăng xuất công dân khi CHƯA nộp. Client mới (supportsRating) luôn bắt được
        # cú bấm nút nộp trước → chưa có cú bấm thì bỏ qua event. Client cũ giữ hành vi cũ.
        if _supports_rating(conv) and not conv.get("submit_clicked_at") and _portal_needs_submit_click(conv):
            return Reply()
        held = split_submit.hold(conv, intent.payload)
        if held:
            return _split_submit_wait_reply(conv) if held == "new" else Reply()
        conv["submitted_completed"] = True
        # TẠM THỜI (gỡ được sau khi bản extension có bắt click nút đã lên chợ): chấm luôn mốc
        # nộp từ đường CŨ — dò chữ "nộp hồ sơ thành công" trên trang. Không có dòng này thì
        # mọi hồ sơ của bản extension đang chạy đều hiện "chưa nộp", nhìn như hệ thống hỏng.
        # CHỈ chấm khi cú bấm chưa chấm: bản mới đã lấy mốc từ cú BẤM NÚT (sớm hơn và chính xác
        # hơn), gán đè ở đây sẽ đẩy thêm một sự kiện thứ hai cho cùng một lần nộp → đếm gấp đôi.
        # Đường cũ hẹp hơn (chỉ chạy khi state="done" và trang đúng câu chữ) nên số sẽ THIẾU so
        # với thực tế — thiếu vẫn hơn bằng 0, và đúng bằng chất lượng tín hiệu vốn có.
        # Ghi kèm nguồn để _record_submit_click biết mốc này là của chính lần nộp này.
        if not conv.get("submit_clicked_at"):
            conv["submit_clicked_at"] = datetime.now(timezone.utc)
            conv["submit_clicked_source"] = "text"
            conv["submit_click_id"] = ""
        # Công dân ĐÃ đánh giá xong và ta đã hiện 2 nút đăng xuất từ trước (lúc đó submitted chưa
        # fire nên chưa kèm đồng hồ) → giờ cổng xác nhận: CHỈ khởi động đồng hồ tự đăng xuất, KHÔNG
        # đẻ khối nút thứ hai (nút đã có sẵn trên màn).
        if conv.get("submitted_logout_decision") == "pending" and conv.get("rating"):
            r = Reply()
            r.actions = [_logout_wait_action(120_000)]
            return r
        conv["submitted_logout_decision"] = "pending"
        # Bản extension mới (supportsRating): chèn bước ĐÁNH GIÁ trải nghiệm TRƯỚC 2 nút đăng
        # xuất. Bản cũ không khai cờ → ra thẳng 2 nút như trước (không vỡ). Hồ sơ chưa điền/đính
        # gì thì không có dòng hồ sơ để lưu phiếu → bỏ bước đánh giá.
        if _supports_rating(conv) and not conv.get("rating") and dossier_has_real_work(conv):
            if conv.get("awaiting_rating"):
                # Card đã dựng (phiên cũ còn dựng từ lúc BẤM nút) và công dân còn đang đánh giá dở.
                # Dựng thêm card thứ hai là hai khối chồng nhau; chỉ khởi động đồng hồ tự đăng xuất
                # (giờ mới đúng lúc, vì cổng đã xác nhận nộp xong).
                r = Reply()
                r.actions = [_logout_wait_action(_rating_logout_delay_ms(conv))]
                return r
            conv["awaiting_rating"] = True
            return _rating_card_reply(conv)
        return _logout_choice_reply(conv=conv)

    if intent.kind == "action" and intent.value == "logout_citizen":
        conv["submitted_logout_decision"] = "logout"
        r = Reply()
        r.actions = [{"type": "logout_citizen"}]
        return r

    if intent.kind == "action" and intent.value == "continue_dossiers":
        conv["submitted_logout_decision"] = "continue"
        r = Reply()
        r.actions = [{"type": "continue_dossiers"}]
        return r

    if intent.kind == "provide_phone" or (intent.kind == "action" and intent.value == "subscribe_phone"):
        phone = intent.value if intent.kind == "provide_phone" else str(intent.payload.get("phone", ""))
        if conv.get("awaiting") == "save_profile_phone":
            conv["awaiting"] = None
            if await profile_service.save_from_conversation(conv, phone):
                await notify_service.subscribe(conv, phone)  # tiện thể đăng ký thông báo luôn
                sess = await up_store.get(conv.get("upload_session_id") or "")
                sess_count = len((sess or {}).get("files", []))
                r = Reply(*_fmt(vi.PROFILE_SAVED, phone=notify_service.normalize_phone(phone), count=sess_count))
                r.chips = _done_chips()
                return r
            return Reply(*_fmt(vi.PHONE_INVALID, phone=phone))
        if await notify_service.subscribe(conv, phone):
            r = Reply(*_fmt(vi.PHONE_SUBSCRIBED, phone=conv.get("phone")))
            r.chips = _done_chips()
            return r
        return Reply(*_fmt(vi.PHONE_INVALID, phone=phone))

    if intent.kind == "action" and intent.value == "save_profile":
        if conv.get("phone"):
            if await profile_service.save_from_conversation(conv, conv["phone"]):
                sess = await up_store.get(conv.get("upload_session_id") or "")
                r = Reply(*_fmt(vi.PROFILE_SAVED, phone=conv["phone"],
                                count=len((sess or {}).get("files", []))))
                r.chips = _done_chips()
                return r
        conv["awaiting"] = "save_profile_phone"
        return Reply(*_fmt(vi.PROFILE_NEED_PHONE))

    if intent.kind == "action" and intent.value == "delete_data":
        if conv.get("profile_id") or conv.get("phone"):
            await profile_service.delete(conv.get("profile_id") or conv.get("phone"))
        await up_store.delete_session(conv.get("upload_session_id") or "")
        conv["fields"] = []
        conv["extracted"] = {}
        conv["upload_session_id"] = None
        return Reply(*_fmt(vi.DATA_DELETED))

    # Event/action nội bộ có thể đã nằm trong hàng đợi từ trước lúc chuyển state=done.
    # Nuốt im lặng để báo cáo trùng không sinh thêm bubble "đã đính xong".
    if intent.kind in {"event", "action"}:
        return Reply()
    proc_done = get_procedure(conv.get("procedure_key") or "") or {}
    if (_bca_nth_review(conv, proc_done) and (conv.get("field_review") or {}).get("chips")
            and (conv.get("field_review") or {}).get("stats")):
        # eForm Nth: câu lạ sau khi đính = nhắc lại kết luận (số ô đỏ + Bổ sung, hoặc nút Đồng ý và tiếp tục).
        return _bca_conclusion_reply(conv, proc_done)
    done_tpl, commit = _attach_done_template(get_procedure(conv.get("procedure_key") or "") or {})
    r = Reply(*_fmt(done_tpl, commit=commit, attached=len(conv.get("attach_plan") or [])))
    r.chips = [_supplement_documents_chip(), *_commit_chip(conv, get_procedure(conv.get("procedure_key") or "") or {})]
    return r


def _attach_done_template(proc: dict) -> tuple[dict, str]:
    """(template, nhãn ô cam kết) cho câu đính kèm xong: cổng bắt tích ô cam kết (registry submitCommitLabel)
    thì nhắc đúng nhãn ô đó trước nút Nộp hồ sơ."""
    commit = str((proc or {}).get("submitCommitLabel") or "")
    return (vi.ATTACH_DONE_COMMIT if commit else vi.ATTACH_DONE), commit


_TICK_COMMIT_SEND = "__action:tick_commit"


def _commit_box(proc: dict) -> tuple[str, str]:
    """(id, nhãn) ô cam kết cuối trang. Trang căn cước không khai submitCommit* (câu cũ COMMIT_TICKED bảo "bấm Nộp hồ
    sơ" mà nút trang đó là "Lưu và Tiếp tục") → nhãn lấy ở bcaSubmit.commitLabel, extension tìm ô theo nhãn."""
    cfg = _bca_submit_config(proc)
    label = str(proc.get("submitCommitLabel") or cfg.get("commitLabel") or "")
    return str(proc.get("submitCommitCheckbox") or cfg.get("commitId") or ""), label


def _commit_chip(conv: dict, proc: dict) -> list[dict]:
    """Nút cam (cta) mang đúng nhãn ô cam kết: bấm là trợ lý tích ô đó trên trang (lệnh tick_commit)."""
    box, label = _commit_box(proc)
    # Ô chỉ có nhãn (không id) chỉ dùng ở luồng Bộ Công an có vòng bổ sung ô (extension mới tìm ô theo nhãn).
    bca_flow = _bca_flow(conv, proc)
    if not label or not (box or bca_flow):
        return []
    if not (conv.get("client_capabilities") or {}).get("supportsTickCommit"):
        return []
    # Luồng Bộ Công an: dấu ☑️ cho rõ đây là nút tích ô (nhãn trơn trông như câu chữ).
    return [{"label": f"{_BCA_COMMIT_MARK}{label}" if bca_flow else label, "send": _TICK_COMMIT_SEND, "solid": True,
             "cta": True}]


# ── Cổng DVC Bộ Công an (registry bcaPortal) — luồng có vòng bổ sung ô (extension cờ supportsBcaFlow) ──
# Điền xong extension (content/bca/field-review.js) tô ô xanh / cam / đỏ và đếm → field_review.conclusion: còn ô bắt
# buộc trống thì nút "Bổ sung các thông tin còn thiếu"; đủ thì nút đi tiếp: "Đính kèm giấy tờ" (trang có mục đính kèm,
# askBeforeAttach) hoặc ô cam kết + "Nộp hồ sơ". Đính xong: ô cam kết + "Nộp hồ sơ". Nút nộp (lệnh bca_submit): extension
# soát lại ô bắt buộc + ô cam kết, đủ thì bấm nút nộp của cổng (trang căn cước Bước 1 là "Lưu và Tiếp tục" sang đặt
# lịch sinh trắc học — nextIds), cổng báo lỗi thì đọc lại. Nộp thành công do watcher báo (submitted) như mọi cổng.
# Chế độ Mông, extension cũ giữ luồng cũ (field_review.active).
_BCA_SUBMIT_SEND = "__action:bca_submit"
_BCA_COMMANDS = {"bca_submit", "bca_submit_report"}
_BCA_COMMIT_MARK = "☑️ "
# Nút nộp của các trang cư trú (cùng bộ id với app/procedures/portal_submit.py); trang khác khai thêm ở bcaSubmit.
_BCA_SUBMIT_IDS = ("btn-save-send", "btnSaveSend", "btn_Save_Send")
_BCA_SUBMIT_TEXTS = ("nop ho so", "luu va nop ho so", "gui ho so")


def _bca_flow(conv: dict, proc: dict | None) -> bool:
    return field_review.bca(proc) and field_review.flow_v2(conv, proc)


def _bca_submit_config(proc: dict | None) -> dict:
    cfg = (proc or {}).get("bcaSubmit")
    return cfg if isinstance(cfg, dict) else {}


def _bca_submit_chip() -> dict:
    return {"label": vi.BCA_SUBMIT_CHIP, "send": _BCA_SUBMIT_SEND, "solid": True, "cta": True}


def _bca_keep_chips(conv: dict, proc: dict, *, attached: bool = False) -> list[dict]:
    """Bộ nút sau điền: nút đi tiếp (cta) + nút sửa nhỏ. Trang có mục đính kèm thì đi tiếp là đính kèm (hỏi trước khi
    đính); không thì ô cam kết + Nộp hồ sơ. `attached`: điền lại sau khi đã đính → ô cam kết + Nộp, thêm Đính kèm lại."""
    small = [{"label": "🔁 Điền lại thông tin", "send": "__action:refill"}, _supplement_documents_chip()]
    if attached:
        return [*_bca_commit_or_submit(conv, proc), *small, _reattach_chip()]
    if proc.get("hasAttachmentStep") is not False:
        return [{"label": "📎 Đính kèm giấy tờ ▶", "send": "__action:confirm_review", "solid": True, "cta": True},
                *small]
    return [*_bca_commit_or_submit(conv, proc), *small]


def _bca_commit_or_submit(conv: dict, proc: dict) -> list[dict]:
    """Nút đi tiếp cuối trang: còn ô cam kết thì CHỈ nút tích ô (tích xong — trợ lý tích hay công dân tự tích trên
    trang — mới hiện Nộp hồ sơ, user 17/11/2026); extension không biết tích ô thì hiện thẳng Nộp hồ sơ."""
    return _commit_chip(conv, proc) or [_bca_submit_chip()]


def _bca_fill_report_reply(conv: dict, proc: dict, rep: dict, review, *, keep_attach: bool = False) -> Reply | None:
    """Khung kết quả điền + khung kết luận (ô đỏ → Bổ sung; đủ → nút đi tiếp). None = luồng cũ.
    `keep_attach`: điền lại sau khi đã đính (docsAdjustRefill) → về bước cuối, đi tiếp là cam kết + Nộp hồ sơ."""
    if not _bca_flow(conv, proc) or not isinstance(review, dict):
        return None
    if keep_attach:
        conv["state"] = "done"
        conv["pipeline_status"] = ""
    stats = field_review.begin(conv, review)
    r = Reply(*tpm.fill_result(conv, rep, stats))
    field_review.conclusion_trail(conv, proc, r, _bca_keep_chips(conv, proc, attached=keep_attach))
    return r


def _bca_conclusion_reply(conv: dict, proc: dict) -> Reply:
    """Câu lạ / "đúng rồi" ở bước rà sau điền: nhắc lại kết luận hiện tại (số ô đỏ hoặc nút đi tiếp)."""
    st = conv.get("field_review") or {}
    md, tts, chips = field_review.conclusion(conv, proc, st.get("chips") or _bca_keep_chips(conv, proc))
    r = Reply(md, tts.strip())
    r.chips = chips
    return r


def _bca_attach_done_reply(conv: dict, proc: dict, reply: Reply, *, errors: list[str]) -> Reply:
    """Đính xong: nút tích ô cam kết (tích xong mới hiện Nộp hồ sơ); tờ khai còn ô trống thì mời bổ sung."""
    if not errors and not any(c.get("send") == _TICK_COMMIT_SEND for c in reply.chips):
        reply.chips = [*reply.chips, _bca_submit_chip()]
    field_review.offer_after_attach(conv, proc, reply)
    return reply


def _bca_submit_reply(conv: dict, proc: dict) -> Reply:
    cfg = _bca_submit_config(proc)
    box, label = _commit_box(proc)
    ids = [str(i) for i in [*(cfg.get("buttonIds") or []), *_BCA_SUBMIT_IDS] if str(i or "").strip()]
    r = Reply(*_fmt(vi.BCA_SUBMITTING))
    r.actions = [{
        "type": "bca_submit",
        "buttonIds": list(dict.fromkeys(ids)),
        "buttonText": list(_BCA_SUBMIT_TEXTS),
        # Nút sang bước sau của cùng trang (căn cước: "Lưu và Tiếp tục" sang đặt lịch) — bấm khi chưa có nút nộp.
        "nextIds": [str(i) for i in cfg.get("nextIds") or [] if str(i or "").strip()],
        "commitId": box,
        "commitLabel": label,
        # Soát ô bắt buộc bằng đúng quy tắc của lượt điền trước khi bấm.
        "fieldReview": field_review.fill_action_extra(conv, proc) or {},
    }]
    return r


def _bca_submit_report(conv: dict, proc: dict, payload: dict) -> Reply:
    missing = [str(x) for x in payload.get("missing") or []]
    if "required" in missing:
        if isinstance(payload.get("stats"), dict):
            field_review.update_stats(conv, payload["stats"])
        required = ((conv.get("field_review") or {}).get("stats") or {}).get("required") or 1
        r = Reply(*_fmt(vi.BCA_SUBMIT_REQUIRED, required=required))
        r.chips = [*field_review.start_chips(conv, proc, _bca_keep_chips(conv, proc)),
                   {**_bca_submit_chip(), "solid": False, "cta": False}]
        return r
    if "commit" in missing:
        _box, label = _commit_box(proc)
        r = Reply(*_fmt(vi.BCA_SUBMIT_COMMIT, commit=label or "cam kết"))
        r.chips = _bca_commit_or_submit(conv, proc)
        return r
    if payload.get("noEngine"):
        r = Reply(*_fmt(vi.BCA_SUBMIT_RELOAD))  # trang không trả lời lệnh bcaSubmit: script chưa nạp
        r.chips = [_bca_submit_chip()]
        return r
    if not payload.get("clicked"):
        r = Reply(*_fmt(vi.BCA_SUBMIT_NO_BUTTON))
        r.chips = [_bca_submit_chip()]
        return r
    if payload.get("confirm"):
        return Reply(*_fmt(vi.BCA_SUBMIT_CONFIRM_ON_PAGE))  # cổng hỏi lại "chắc chắn nộp?" → công dân tự bấm Đồng ý
    message = re.sub(r"\s+", " ", str(payload.get("message") or "")).strip()[:200]
    stats = payload.get("stats") if isinstance(payload.get("stats"), dict) else None
    if payload.get("stage") != "next" and stats and int(stats.get("required") or 0) > 0:
        # Cổng chặn nộp và gắn lỗi dưới ô bắt buộc (extension đọc lại: ô đó tô đỏ) → nêu số ô đỏ, mời xem lại / Bổ sung.
        required = field_review.update_stats(conv, stats)["required"]
        r = Reply(*_fmt(vi.BCA_SUBMIT_FAILED_REQUIRED, message=f": *{message}*" if message else "",
                        required=required))
        r.chips = [*field_review.start_chips(conv, proc, _bca_keep_chips(conv, proc)),
                   {**_bca_submit_chip(), "solid": False, "cta": False}]
        return r
    if message:
        r = Reply(*_fmt(vi.BCA_SUBMIT_FAILED, message=f": *{message}*"))
        r.chips = [*field_review.start_chips(conv, proc, _bca_keep_chips(conv, proc)), _bca_submit_chip()]
        return r
    if payload.get("stage") == "next":
        button = re.sub(r"\s+", " ", str(payload.get("button") or "")).strip().rstrip(" >›»")[:60]
        r = Reply(*_fmt(vi.BCA_SUBMIT_NEXT_PAGE, button=button or "Lưu và Tiếp tục"))
        r.chips = [_bca_submit_chip()]
        return r
    return Reply()  # đã bấm nút nộp: cổng sang màn nộp thành công → watcher báo submitted như mọi lần nộp


def _bca_flow_handle(conv: dict, proc: dict | None, intent: Intent) -> Reply | None:
    """Lệnh nút Nộp hồ sơ của luồng Bộ Công an → Reply; không phải → None (flow cũ xử lý)."""
    if (intent.kind == "event" and intent.value == "commit_result" and (intent.payload or {}).get("source") == "page"
            and _bca_flow(conv, proc)):
        # Công dân tự tích trên trang: xử lý ở mọi bước (bước khác thì im), không để state lạ nói câu thừa.
        return _commit_result(conv, intent.payload or {})
    if intent.kind != "action" or intent.value not in _BCA_COMMANDS or not _bca_flow(conv, proc):
        return None
    payload = intent.payload if isinstance(intent.payload, dict) else {}
    if intent.value == "bca_submit":
        if payload.get("voice") and not payload.get("voiceConfirmed"):
            return _voice_submit_confirm(conv, _BCA_SUBMIT_SEND)
        return _bca_submit_reply(conv, proc)
    return _bca_submit_report(conv, proc, payload)


# ── eForm Nth cổng DVC Bộ Công an (dichvucong.bocongan.gov.vn): trang "xác nhận thông tin nộp" sau "Đồng ý và tiếp tục"
# (thị thực 1.001194, ảnh 18/11): bản xem lại + Mã xác nhận (captcha) + ô "Tôi xin chịu trách nhiệm trước pháp luật về lời
# khai trên" + nút "Nộp hồ sơ". Công dân TỰ nhập mã và tự tích ô (user 18/11), trợ lý hiện nút Nộp hồ sơ; bấm nút thì
# extension (content/portal-dvc.js bcaNthSubmit) soát mã + ô tích rồi mới bấm nút nộp của cổng. ──
_BCA_NTH_SUBMIT_SEND = "__action:bca_nth_submit"
_BCA_NTH_COMMANDS = {"bca_nth_submit", "bca_nth_submit_report"}
_BCA_NTH_CAPABILITY = "supportsBcaNthSubmit"


def _bca_nth_submit_chip() -> dict:
    return {"label": vi.BCA_SUBMIT_CHIP, "send": _BCA_NTH_SUBMIT_SEND, "solid": True, "cta": True}


# ── eForm Nth Bộ Công an, vòng bổ sung ô (extension cờ supportsBcaNthReview, user 19/11/2026) ──
# Điền xong extension (content/bca/field-review.js chạy thêm host bocongan) tô ô xanh / cam / đỏ và đếm. Kết luận sau khi
# đính cùng trang: còn ô bắt buộc trống thì chỉ "Bổ sung các thông tin còn thiếu" + nút sửa nhỏ, đủ thì thêm nút cam
# "Đồng ý và tiếp tục" (lệnh lc_next). Công dân tự gõ đủ trên trang → field_review_status hiện nút. Có "Điền lại tờ khai"
# cả sau khi đã đính (form vẫn trên trang): điền lại không đính lại.
def _bca_nth_review(conv: dict, proc: dict | None) -> bool:
    return _bca_nth(proc) and field_review.flow_v2(conv, proc)


def _bca_nth_refill_chip() -> dict:
    return {"label": vi.BCA_NTH_REFILL_CHIP, "send": "__action:refill"}


def _bca_nth_keep(conv: dict, proc: dict, *, next_ok: bool, small: list[dict] | None = None) -> list[dict]:
    """Bộ nút rà của eForm Nth: nút sửa nhỏ (Điều chỉnh giấy tờ, Điền lại tờ khai) + nút cam "Đồng ý và tiếp tục" khi
    trợ lý bấm hộ được (form + bảng cùng trang, đã đính)."""
    small = [dict(c) for c in (small if small is not None else [_supplement_documents_chip()])
             if not c.get("cta") and c.get("send") != "__action:refill"]
    keep = [*small, _bca_nth_refill_chip()]
    if next_ok and lai_chau.enabled(conv, proc):
        keep.append(lai_chau.next_chip())
    return keep


def _bca_nth_fill_report_reply(conv: dict, proc: dict, rep: dict, review, *, note: str, tail: dict | None,
                               auto_wait: bool, same_page: bool) -> Reply | None:
    """Báo cáo điền eForm Nth có vòng bổ sung ô; None = luồng cũ (extension chưa có bộ đọc ô trên host này)."""
    if not _bca_nth_review(conv, proc) or not isinstance(review, dict):
        return None
    if conv.pop("bca_nth_refill_after_attach", False) and conv.get("attach_done"):
        # Điền lại tờ khai sau khi đã đính cùng trang: không đính lại, kết luận luôn theo số ô.
        conv["state"] = "done"
        conv["pipeline_status"] = ""
        field_review.begin(conv, review)
        r = Reply(*_fmt(vi.FILL_REPORT_REVIEW, filled=rep["filled"], missing_note=note))
        next_ok = _bca_same_page(proc, conv.get("docs_page_context"))
        keep = _bca_nth_keep(conv, proc, next_ok=next_ok)
        if _docs_adjust_refills(proc):
            keep.insert(len(keep) - (1 if keep and keep[-1].get("cta") else 0), _reattach_chip())
        field_review.conclusion_trail(conv, proc, r, keep)
        return r
    r = Reply(*_fmt(vi.FILL_REPORT_REVIEW, filled=rep["filled"], missing_note=note, note=tail))
    r.chips = [_bca_nth_refill_chip(), _supplement_documents_chip()]
    if not auto_wait:
        r.chips.insert(0, _declaration_next_chip(conv, proc))
    # Đính cùng trang chạy ngay sau lượt này → chưa mời bổ sung (con trỏ hỏi ô và lượt tải tệp cùng cuộn một trang),
    # đính xong mới kết luận (_bca_nth_attach_done_reply).
    field_review.decorate_single_page_fill(conv, proc, r, review, offer=not same_page)
    return r


def _bca_nth_attach_done_reply(conv: dict, proc: dict, r: Reply, *, errors: list[str]) -> Reply:
    """Đính xong cùng trang: kết luận theo số ô của form. Chưa có số ô (bộ đọc không trả lời) → nút cũ + Điền lại."""
    keep = _bca_nth_keep(conv, proc, next_ok=not errors, small=r.chips or [])
    st = conv.get("field_review") or {}
    if not st.get("stats") or st.get("running"):
        r.chips = keep
        return r
    field_review.conclusion_trail(conv, proc, r, keep, keep_actions=True)
    return r


def _bca_nth_refill_ready(conv: dict, proc: dict | None) -> None:
    """"Điền lại tờ khai" ở eForm Nth: form kê khai còn hiện (bảng đính kèm cùng trang) thì đích là tờ khai dù lượt đính
    đã đổi docs_target; đã đính xong thì lượt điền lại không đính lại (tệp đã nằm trên bảng)."""
    if not _bca_nth(proc) or _docs_page_context(conv.get("docs_page_context"))["bcaKeKhaiForm"] is not True:
        return
    conv["docs_target"] = "declaration"
    if conv.get("attach_done"):
        conv["auto_attach_after_fill"] = False
        conv["bca_nth_refill_after_attach"] = True


def _bca_nth_confirm_handle(conv: dict, proc: dict | None, intent: Intent) -> Reply | None:
    """Trang xác nhận + nút Nộp hồ sơ của eForm Nth Bộ Công an → Reply; không phải → None (flow cũ xử lý)."""
    if not _bca_nth(proc):
        return None
    payload = intent.payload if isinstance(intent.payload, dict) else {}
    engine = (conv.get("client_capabilities") or {}).get(_BCA_NTH_CAPABILITY) is True
    if intent.kind == "event" and intent.value == "page_status":
        if payload.get("bcaConfirmPage") is not True:
            return None
        # Nói một lần mỗi lượt tới trang (watcher báo lại khi gõ mã / tích ô thì im).
        if not _say_once(conv, "bca_nth_confirm"):
            return Reply()
        if not engine:
            return Reply(*_fmt(vi.BCA_NTH_CONFIRM_MANUAL))
        r = Reply(*_fmt(vi.BCA_NTH_CONFIRM_GUIDE))
        r.chips = [_bca_nth_submit_chip()]
        return r
    if intent.kind != "action" or intent.value not in _BCA_NTH_COMMANDS or not engine:
        return None
    if intent.value == "bca_nth_submit":
        r = Reply(*_fmt(vi.BCA_NTH_SUBMITTING))
        r.actions = [{"type": "bca_nth_submit"}]
        return r
    # bca_nth_submit_report: kết quả lượt bấm (extension không trả lời = script chưa nạp, cổng tự xử lý tiếp).
    missing = [str(m) for m in payload.get("missing") or []]
    if payload.get("noEngine"):
        return Reply(*_fmt(vi.BCA_NTH_NO_ENGINE))
    if "captcha" in missing:
        tpl = vi.BCA_NTH_MISSING_CAPTCHA
    elif "commit" in missing:
        tpl = vi.BCA_NTH_MISSING_COMMIT
    elif payload.get("confirm"):
        return Reply(*_fmt(vi.BCA_NTH_CONFIRM_ASK))  # cổng hỏi lại — công dân tự bấm Đồng ý, trợ lý không bấm thay
    elif payload.get("clicked") and not payload.get("message"):
        return Reply()  # cổng nhận, trang tự chuyển — watcher báo trang mới / nộp thành công
    elif payload.get("message"):
        r = Reply(*_fmt(vi.BCA_NTH_SUBMIT_BLOCKED, message=str(payload.get("message"))[:300]))
        r.chips = [_bca_nth_submit_chip()]
        return r
    else:
        tpl = vi.BCA_NTH_NO_BUTTON
    r = Reply(*_fmt(tpl))
    r.chips = [_bca_nth_submit_chip()]
    return r


def _bca_voice_intent(conv: dict, message: str) -> Intent | None:
    """Câu "nộp hồ sơ" sau khi điền trên cổng Bộ Công an → lệnh nộp (hỏi xác nhận trước), không qua LLM."""
    from app.channels.handfree.chat.intents import asks_submit

    proc = get_procedure(conv.get("procedure_key") or "") or {}
    if (not _bca_flow(conv, proc) or conv.get("state") not in {"reviewing", "done"} or field_review.asking(conv)
            or not asks_submit(message)):
        return None
    return Intent("action", "bca_submit", {"voice": True})


def _bca_stay_review_reply(conv: dict, proc: dict, filled, missing_note: str = "") -> Reply:
    """Thông báo lưu trú: trang không có mục đính kèm → không mời đính, nhắc tích cam kết rồi nộp."""
    if _bca_flow(conv, proc) and (conv.get("field_review") or {}).get("stats"):
        return _bca_conclusion_reply(conv, proc)
    r = Reply(*_fmt(vi.FILL_REPORT_REVIEW, filled=filled, missing_note=missing_note,
                    note=vi.BCA_STAY_SUBMIT_HINT, commit=str(proc.get("submitCommitLabel") or "")))
    r.chips = [{"label": "🔁 Điền lại thông tin", "send": "__action:refill"},
               _supplement_documents_chip(), *_commit_chip(conv, proc)]
    return r


def _tick_commit(conv: dict) -> Reply:
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    box, label = _commit_box(proc)
    r = Reply()
    if box or (label and _bca_flow(conv, proc)):
        # Kèm nhãn: id ô có thể khác giữa các trang cổng, extension tìm theo nhãn khi không thấy id.
        r.actions = [{"type": "tick_commit", "id": box, "label": label}]
    return r


def _commit_result(conv: dict, payload: dict) -> Reply:
    proc = get_procedure(conv.get("procedure_key") or "") or {}
    _box, commit = _commit_box(proc)
    if not commit:
        return Reply()
    bca_flow = _bca_flow(conv, proc)
    if bca_flow and payload.get("source") == "page":
        return _bca_commit_on_page(conv, proc, commit, checked=payload.get("ok") is True)
    if payload.get("ok") is True:
        r = Reply(*_fmt(vi.BCA_COMMIT_TICKED if bca_flow else vi.COMMIT_TICKED, commit=commit))
        r.actions = [{"type": "chip_used", "send": _TICK_COMMIT_SEND}]
        if bca_flow:
            _bca_swap_saved_chips(conv, proc, ticked=True)
            r.chips = [_bca_submit_chip(), *_bca_done_redo_chips(conv, proc)]
        return r
    r = Reply(*_fmt(vi.COMMIT_TICK_FAILED, commit=commit))
    r.chips = _commit_chip(conv, proc)
    return r


def _bca_swap_saved_chips(conv: dict, proc: dict, *, ticked: bool) -> None:
    """Bộ nút đã lưu của lượt điền (field_review hiện lại khi công dân tự điền đủ ô / hỏi xong): ô cam kết đã tích thì
    nút tích thay bằng Nộp hồ sơ, bỏ tích thì ngược lại."""
    st = conv.get("field_review")
    if not isinstance(st, dict) or not st.get("chips"):
        return
    commit = _commit_chip(conv, proc)
    old, new = ((_TICK_COMMIT_SEND, [_bca_submit_chip()]) if ticked else (_BCA_SUBMIT_SEND, commit))
    if not new:
        return
    chips = []
    for chip in st["chips"]:
        if chip.get("send") == old:
            chips.extend(dict(c) for c in new)
        elif chip.get("send") not in {_TICK_COMMIT_SEND, _BCA_SUBMIT_SEND}:
            chips.append(chip)
    st["chips"] = chips


def _bca_commit_on_page(conv: dict, proc: dict, commit: str, *, checked: bool) -> Reply:
    """Công dân tự tích / bỏ tích ô cam kết trên trang (extension theo dõi ô): tích → hiện Nộp hồ sơ; bỏ tích → nút
    tích lại. Chỉ ở bước rà sau điền / sau đính kèm."""
    if conv.get("state") not in {"reviewing", "done"} or field_review.asking(conv):
        return Reply()
    _bca_swap_saved_chips(conv, proc, ticked=checked)
    if checked:
        r = Reply(*_fmt(vi.BCA_COMMIT_TICKED_SELF, commit=commit))
        r.actions = [{"type": "chip_used", "send": _TICK_COMMIT_SEND}]
        r.chips = [_bca_submit_chip(), *_bca_done_redo_chips(conv, proc)]
        return r
    r = Reply(*_fmt(vi.BCA_COMMIT_UNTICKED, commit=commit))
    r.chips = [*_bca_commit_or_submit(conv, proc), *_bca_done_redo_chips(conv, proc)]
    return r


_HANDLERS = {
    "greet": _handle_greet,
    "confirm_procedure": _handle_confirm_procedure,
    "choose_variant": _handle_choose_variant,
    "choose_mae_dialog": _handle_choose_mae_dialog,
    "guide_login": _handle_guide_login,
    "consent": _handle_consent,
    "ask_doc_method": _handle_ask_doc_method,
    "qr_waiting": _handle_qr_waiting,
    "collecting_docs": _handle_collecting_docs,
    "choosing_attach_mode": _handle_choosing_attach_mode,
    wallet_reuse.STATE: _handle_wallet_reuse,
    "owner_filling": _handle_owner_filling,
    "owner_waiting_next": _handle_owner_waiting_next,
    "filling": _handle_filling,
    "reviewing": _handle_reviewing,
    "attaching": _handle_attaching,
    "done": _handle_done,
}


def build_progress(conv: dict) -> dict:
    state = conv.get("state", "greet")
    # Bước Ví cá nhân nằm ngay trước đính kèm, không chen vào thứ tự chung (đổi tổng số bước của mọi thủ tục).
    phase_state = "attaching" if state == wallet_reuse.STATE else state
    step = next((i for i, states in enumerate(vi.STEP_PHASES, 1) if phase_state in states), 1)
    progress = {"step": step, "total": len(vi.STEP_PHASES), "label": vi.STEP_LABELS.get(state, "")}
    if (state == "guide_login" and (conv.get("bca_agency_pending") or conv.get("agency_done"))
            and (get_procedure(conv.get("procedure_key") or "") or {}).get("bcaPortal")):
        progress["label"] = vi.BCA_AGENCY_STEP_LABEL  # đã qua đăng nhập, ở khối cơ quan (cổng Bộ Công an)
        if conv.get("bca_case_pending") or conv.get("bca_case_filling"):
            progress["label"] = vi.BCA_CASE_STEP_LABEL
    # Đọc conv.lang trực tiếp (router GET conversation gọi ngoài handle_turn).
    if (conv.get("lang") or "vi") == "hmong" and progress["label"] == vi.STEP_LABELS.get(state, ""):
        hmong_label = mong.STEP_LABELS_HMONG.get(state, "")
        if hmong_label:
            progress["labelHmong"] = hmong_label
    return progress
