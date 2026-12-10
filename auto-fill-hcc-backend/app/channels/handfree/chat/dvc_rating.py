"""Đánh giá hồ sơ trên Cổng DVC quốc gia ("Dịch vụ công của tôi") — tài khoản Bắc Ninh.

Hai lối vào:
  - Nộp xong, sau phiếu đánh giá trợ lý: nút thứ ba "Đánh giá hồ sơ trên dịch vụ công" cạnh 2 nút đăng xuất / nộp thêm.
  - Màn danh sách thủ tục (thẻ service_list, khoá `dvcRating`): mục cùng tên mở lượt đánh giá (`dvc_rating_start`),
    không chọn thủ tục.

Luồng: lệnh `dvc_rating_scan` → extension mở trang danh sách (chưa đăng nhập thì báo `login`, đăng nhập xong tự mở lại),
quét 2 tab "Hồ sơ đang xử lý" + "Hồ sơ đã hoàn thành" (thẻ còn đủ 3 nút mức = chưa đánh giá; còn 1 nút = đã đánh giá) →
`__event:dvc_rating_scanned` → thẻ `dvc_rating` liệt kê hồ sơ chưa đánh giá để công dân tự chọn mức. Bấm mức trên thẻ thì
extension tự bấm trên trang (nút mức → hộp "ĐÁNH GIÁ SỰ HÀI LÒNG" đúng mã hồ sơ → Xác nhận → thẻ còn 1 nút) rồi báo
`__event:dvc_rating_result`. Nói "rất hài lòng cho tất cả" / "để sau" đi đường nói-chọn-nút sẵn có (voice_items).
Xong hết hoặc "Để sau": mở từ danh sách thủ tục → quay lại danh sách thủ tục; mở sau khi nộp → hỏi lại đăng xuất / làm
tiếp như cũ.

Chỉ lưu số lượt theo mức (sự kiện `dvc_rating` của hồ sơ + bộ đếm trong hội thoại), không lưu mã hồ sơ của công dân;
danh sách hồ sơ chỉ giữ trong hội thoại tới khi kết thúc lượt đánh giá.

Bật khi extension khai `supportsDvcRating` + tài khoản bật cài đặt `dvcRatingAssist` (chỉ tài khoản Bắc Ninh) + tiếng
Việt (câu thoại chưa có bản Mông). Bản extension cũ không khai cờ → không có nút, luồng cũ giữ nguyên.
"""
import json
import logging
import re

from app.account_settings.service import DVC_RATING_SETTING as SETTING
from app.channels.handfree.chat import script_vi as vi
from app.dossiers import repo as dossiers_repo

logger = logging.getLogger(__name__)

CAPABILITY = "supportsDvcRating"
LIST_URL = "https://dichvucong.gov.vn/ho-so-cong-dan/dvc-dich-vu-cong-cua-toi"
KEY = "dvc_rating"
COUNTS_KEY = "dvc_rating_counts"
OPEN, START = "dvc_rating", "dvc_rating_start"
# State của hội thoại mở từ màn bắt đầu (không có thủ tục): sidebar khôi phục phiên sau khi đổi trang không hiện lại lưới
# chọn thủ tục như state "greet". Lượt không thuộc luồng này rơi về _handle_greet (state lạ) như màn chào.
STATE = "dvc_rating"
LEVELS = tuple(vi.DVC_RATING_LEVELS)
# Tab của trang có nút đánh giá; tab "Hồ sơ chờ nộp" chưa nộp nên không đánh giá được.
RATE_TABS = ("proc", "done")
_ACTIONS = {OPEN, START, "dvc_rating_all", "dvc_rating_pick", "dvc_rating_later"}
_EVENTS = {"dvc_rating_scanned", "dvc_rating_result"}
# Sự kiện trang trong lúc đang đánh giá: trang "Dịch vụ công của tôi" cũng là tín hiệu nộp xong của Cổng DVC quốc gia
# (portal_submit._HANDFREE_OVERRIDES) — trợ lý tự mở trang này thì không được đẻ lại khối đăng xuất / đồng hồ.
_SWALLOW_EVENTS = {"page_status", "submitted"}
# Câu nói không chọn được nút nào trên thẻ ("có", "không", câu lạ) → nhắc cách đánh giá, không rời luồng.
_CHAT_KINDS = {"unknown", "confirm", "deny"}
_MAX_ITEMS = 60
_VOICE_ITEMS = 5


def enabled(conv: dict) -> bool:
    caps = conv.get("client_capabilities") or {}
    return (caps.get(CAPABILITY) is True and (conv.get("auth_user") or {}).get(SETTING) is True
            and (conv.get("lang") or "vi") == "vi")


def active(conv: dict) -> bool:
    return (conv.get(KEY) or {}).get("phase") in ("scanning", "choosing")


def offer_chip() -> dict:
    return {"label": vi.DVC_RATING_CHIP, "send": f"__action:{OPEN}"}


def _reply(md: str = "", tts: str = ""):
    from app.channels.handfree.chat.flow import Reply  # flow import module này → nạp muộn tránh vòng import
    return Reply(md, tts)


def _say(tpl: dict, **kw) -> tuple[str, str]:
    return tpl["md"].format(**kw), tpl["tts"].format(**kw)


def _clean(value, limit: int = 300) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _name(title: str, code: str) -> str:
    """Tên thủ tục hiện trên thẻ: bỏ mã TTHC đầu dòng và chữ "Thủ tục", viết hoa chữ đầu."""
    name = _clean(title)
    if code and name.startswith(code):
        name = name[len(code):].strip()
    name = re.sub(r"^(?:thủ tục|Thủ tục|THỦ TỤC)\s+", "", name)
    return name[:1].upper() + name[1:]


def _level(value) -> str:
    value = str(value or "")
    return value if value in LEVELS else ""


def _st(conv: dict) -> dict:
    return conv.setdefault(KEY, {})


def _left(conv: dict) -> list[dict]:
    st = conv.get(KEY) or {}
    rated = set(st.get("rated") or [])
    return [item for item in st.get("pending") or [] if item.get("no") not in rated]


def _arm_timer(conv: dict) -> bool:
    from app.channels.handfree.chat import flow
    return flow.logout_timer_armed(conv)


def _scan_reply(conv: dict, md: str = "", tts: str = ""):
    r = _reply(md, tts)
    r.actions = [{"type": "dvc_rating_scan", "url": LIST_URL}]
    return r


def _open(conv: dict, origin: str):
    # Bấm "Thử lại" giữa lượt đang dở thì giữ lối vào cũ; lượt mới (lượt trước đã đóng) theo lối vào lần này.
    prev = conv.get(KEY) or {}
    conv[KEY] = {"origin": (prev.get("origin") if active(conv) else None) or origin, "phase": "scanning"}
    if conv[KEY]["origin"] == "home":
        conv["state"] = STATE
    return _scan_reply(conv, *_say(vi.DVC_RATING_OPEN))


def _retry_chips() -> list[dict]:
    return [{"label": vi.DVC_RATING_RETRY_CHIP, "send": f"__action:{OPEN}"},
            {"label": vi.DVC_RATING_LATER_CHIP, "send": "__action:dvc_rating_later"}]


def _finish(conv: dict, md: str, tts: str):
    """Kết thúc lượt đánh giá.

    Mở từ danh sách thủ tục (chưa nộp hồ sơ nào trong phiên) → quay lại danh sách thủ tục, không hỏi đăng xuất.
    Mở sau khi nộp → hỏi lại đăng xuất / làm tiếp (2 nút như trước khi vào đánh giá).
    """
    st = _st(conv)
    st["phase"] = "closed"
    st.pop("pending", None)
    st.pop("rated", None)
    end = {"type": "dvc_rating_end"}  # extension bỏ dấu "đang quét" (không tự mở lại danh sách sau đăng nhập)
    if st.get("origin") == "home":
        from app.channels.handfree.chat.flow import _service_list_card  # nạp muộn: flow import module này
        conv["state"] = "greet"
        back_md, back_tts = _say(vi.GREET_START_ONLY)
        r = _reply(f"{md}\n\n{back_md}", f"{tts} {back_tts}")
        r.cards = [_service_list_card(conv)]
        r.actions = [end]
        return r
    arm = _arm_timer(conv)
    ask_md, ask_tts = _say(vi.DVC_RATING_ASK_LOGOUT_TIMER if arm else vi.DVC_RATING_ASK_LOGOUT)
    conv["submitted_logout_decision"] = "pending"
    r = _reply(f"{md}\n\n{ask_md}", f"{tts} {ask_tts}")
    from app.channels.handfree.chat.flow import _logout_wait_action  # nạp muộn: flow import module này
    r.actions = [end, *([_logout_wait_action(120_000)] if arm else [])]
    r.chips = [
        {"label": "Có, hãy đăng xuất", "send": "__action:logout_citizen", "solid": True},
        {"label": "Không, nộp thêm hồ sơ", "send": "__action:continue_dossiers"},
    ]
    return r


def card(conv: dict, items: list[dict], drafts: int) -> dict:
    return {
        "kind": "dvc_rating",
        **vi.DVC_RATING_CARD,
        "levels": [{"value": k, "label": label} for k, label in vi.DVC_RATING_LEVELS.items()],
        "allLevel": "rat",
        "items": items,
        "drafts": drafts,
    }


def voice_items(card_: dict) -> list[dict]:
    """Câu nói chọn được trên thẻ: một mức cho tất cả, "để sau", một mức cho vài hồ sơ đầu."""
    levels = vi.DVC_RATING_LEVELS
    out = [{"label": vi.DVC_RATING_VOICE_ALL.format(level=label),
            "send": "__action:dvc_rating_all:" + json.dumps({"level": k})} for k, label in levels.items()]
    out.append({"label": vi.DVC_RATING_LATER_CHIP, "send": "__action:dvc_rating_later"})
    for item in (card_.get("items") or [])[:_VOICE_ITEMS]:
        if not isinstance(item, dict) or not item.get("no"):
            continue
        out += [{"label": vi.DVC_RATING_VOICE_ONE.format(level=label, name=item.get("name") or ""),
                 "desc": f"mã hồ sơ {item['no']}",
                 "send": "__action:dvc_rating_pick:" + json.dumps({"no": item["no"], "level": k},
                                                                    ensure_ascii=False)}
                for k, label in levels.items()]
    return out


def _scanned(conv: dict, payload: dict):
    st = _st(conv)
    if not payload.get("ok"):
        reason = _clean(payload.get("reason"), 40)
        if reason == "login":
            if st.get("login_told"):
                return _reply()  # extension báo lại sau mỗi lần tải trang đăng nhập — nhắc một lần là đủ
            st["login_told"] = True
            r = _reply(*_say(vi.DVC_RATING_LOGIN))
        else:
            r = _reply(*_say(vi.DVC_RATING_SCAN_FAILED))
        r.chips = _retry_chips()
        return r
    rows = [row for row in (payload.get("items") or [])[:_MAX_ITEMS * 2] if isinstance(row, dict)]
    submitted = [row for row in rows if row.get("tab") in RATE_TABS]
    need = []
    for row in submitted:
        no = _clean(row.get("no"), 60)
        if not no or _level(row.get("rated")) or any(item["no"] == no for item in need):
            continue
        code = _clean(row.get("code"), 40)
        need.append({
            "no": no, "code": code, "name": _name(row.get("title") or "", code),
            "status": _clean(row.get("status"), 60), "unit": _clean(row.get("unit"), 160),
            "date": _clean(row.get("date"), 40), "tab": row.get("tab"),
        })
    need = need[:_MAX_ITEMS]
    try:
        drafts = max(0, int(payload.get("drafts") or 0))
    except (TypeError, ValueError):
        drafts = 0
    st.pop("login_told", None)
    if not need:
        note = vi.DVC_RATING_NONE_DRAFT_NOTE.format(drafts=drafts) if drafts else ""
        return _finish(conv, *_say(vi.DVC_RATING_NONE, total=len(submitted), draft_note=note))
    st.update(phase="choosing", pending=[{"no": i["no"], "name": i["name"]} for i in need], rated=[])
    r = _reply(*_say(vi.DVC_RATING_FOUND, total=len(submitted), need=len(need)))
    r.cards = [card(conv, need, drafts)]
    return r


async def _result(conv: dict, payload: dict):
    st = _st(conv)
    no = _clean(payload.get("no"), 60)
    pending = {item["no"]: item for item in st.get("pending") or []}
    if no not in pending:
        return _reply()
    level = _level(payload.get("level"))
    if not payload.get("ok") or not level:
        return _reply(*_say(vi.DVC_RATING_CLICK_FAILED, name=pending[no]["name"], no=no))
    if no in (st.get("rated") or []):
        return _reply()
    st.setdefault("rated", []).append(no)
    counts = conv.setdefault(COUNTS_KEY, {})
    counts[level] = int(counts.get(level) or 0) + 1
    logger.info("[dvc_rating] %s đã đánh giá 1 hồ sơ mức=%s", conv.get("_id"), level)
    if st.get("origin") != "home":
        await dossiers_repo.add_event(str(conv.get("_id") or ""), "dvc_rating", {"level": level})
    if _left(conv):
        return _reply()  # thẻ tự đổi dòng sang "✓ Đã đánh giá" — không thêm bong bóng cho từng hồ sơ
    return _finish(conv, *_say(vi.DVC_RATING_DONE, count=len(st.get("rated") or [])))


def _apply(conv: dict, nos: list[str], level: str, md: str, tts: str):
    r = _reply(md, tts)
    r.actions = [{"type": "dvc_rating_apply", "items": nos, "level": level}]
    return r


async def handle(conv: dict, intent) -> object | None:
    """Reply khi lượt này thuộc luồng đánh giá trên Cổng DVC; None để flow xử lý như cũ."""
    kind, value, payload = intent.kind, intent.value, intent.payload if isinstance(intent.payload, dict) else {}
    if kind == "action" and value in (OPEN, START):
        if not enabled(conv):
            return None
        return _open(conv, "home" if value == START else "submit")
    if kind == "event" and value in _EVENTS:
        if not active(conv):
            return _reply()
        return _scanned(conv, payload) if value == "dvc_rating_scanned" else await _result(conv, payload)
    if not active(conv):
        return None
    st = _st(conv)
    if kind == "event":
        return _reply() if value in _SWALLOW_EVENTS else None
    if kind == "action" and value == "dvc_rating_later":
        return _finish(conv, *_say(vi.DVC_RATING_LATER, left=len(_left(conv))))
    if st.get("phase") == "scanning":
        if kind == "action" and value in _ACTIONS:
            return _reply()
        if kind in _CHAT_KINDS:
            return _reply(*_say(vi.DVC_RATING_BUSY))
    elif kind == "action" and value in ("dvc_rating_all", "dvc_rating_pick"):
        level = _level(payload.get("level"))
        left = _left(conv)
        if not level or not left:
            return _reply()
        label = vi.DVC_RATING_LEVELS[level]
        if value == "dvc_rating_all":
            return _apply(conv, [i["no"] for i in left], level,
                          *_say(vi.DVC_RATING_APPLY_ALL, level=label, count=len(left)))
        item = next((i for i in left if i["no"] == _clean(payload.get("no"), 60)), None)
        if item is None:
            return _reply()
        return _apply(conv, [item["no"]], level, *_say(vi.DVC_RATING_APPLY_ONE, level=label, name=item["name"],
                                                         no=item["no"]))
    elif kind in _CHAT_KINDS:
        return _reply(*_say(vi.DVC_RATING_HELP))
    # Công dân chuyển sang việc khác (chọn thủ tục, đăng xuất…) → thôi đánh giá, flow xử lý lượt này như thường.
    st["phase"] = "closed"
    return None
