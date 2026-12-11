"""Hiểu câu trả lời của công dân cho ô đang hỏi: một lượt LLM, rồi kiểm định dạng trước khi điền."""
import difflib
import json
import logging
import re
from dataclasses import dataclass
from datetime import date

from app.channels.handfree.chat.field_review import prompt
from app.channels.handfree.chat.intents import fold
from app.services.llm.client import chat as llm_chat

logger = logging.getLogger(__name__)

ACTIONS = {"value", "skip", "stop", "proceed", "repeat", "back", "command", "unclear"}
_DATE = re.compile(r"^\s*(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})\s*$")
_YEAR = re.compile(r"^\s*(\d{4})\s*$")
_MONTH_YEAR = re.compile(r"^\s*(\d{1,2})\s*/\s*(\d{4})\s*$")
# Tiền tố đơn vị hành chính của option Tỉnh/Xã ("Tỉnh", "Phường"…). Đuôi " - <tên>" ("Phường X - Đà Lạt")
# là một phần tên cổng dùng để phân biệt → giữ nguyên.
_UNIT_PREFIX = re.compile(r"^(tinh|thanh pho|phuong|xa|dac khu|thi tran|huyen|quan|thi xa)\s+")
_MAX_VALUE = 300
# Số hộ chiếu: có cả chữ cái lẫn chữ số (vd 1 chữ + 7 số), không theo độ dài CMND/CCCD.
_PASSPORT = re.compile(r"^(?=.*[A-Z])(?=.*\d)[A-Z0-9]{6,12}$")
# Lời đọc TỪNG chữ số (số định danh, số giấy tờ). Chép tất định: model nhỏ hay rơi/đảo chữ số trong dãy dài.
_DIGIT_WORDS = {"khong": "0", "linh": "0", "le": "0", "mot": "1", "hai": "2", "ba": "3", "bon": "4", "tu": "4",
                "nam": "5", "lam": "5", "sau": "6", "bay": "7", "tam": "8", "chin": "9"}
# Đọc theo hàng ("chín trăm sáu mươi tư") thì không còn là dãy từng chữ số.
_NUMBER_WORDS = {"muoi", "tram", "nghin", "ngan"}
# Số điện thoại: di động 10 số (0xx…), máy bàn 11 số (02x…).
PHONE_LENGTHS = (10, 11)
# Cổng iGate các bộ (ô "SĐT (Không sử dụng SĐT bàn)") chỉ nhận số di động: đúng 10 số, bắt đầu bằng 0.
MOBILE_LENGTHS = (10,)
# Ô email: công dân hay chỉ đọc / gõ phần tên ("Ngọc Minh", "Ngocminh") → cổng Bộ Công an báo "Địa chỉ Email không hợp
# lệ" (user 25/11/2026). Thiếu "@" thì mặc định "@gmail.com"; "a còng" → "@", "chấm com" → ".com"; nói tên nhà cung cấp
# mà rơi "a còng" ("ngọc minh gmail chấm com") → chèn "@" trước tên nhà cung cấp.
_EMAIL_LEAD = re.compile(r"^(?:dia chi )?(?:e ?-?mail|thu dien tu)(?: cua (?:toi|em|minh))?(?: la)?\s*[:：]?\s*")
_EMAIL_AT = re.compile(r"\s*\ba ?(?:cong|moc)\b\s*")
_EMAIL_DOT = re.compile(r"\s*\bcham\s+(?=(?:com|vn|net|org|edu|gov)\b)")
_EMAIL_PROVIDER_TAIL = re.compile(r"\s*(gmail|yahoo|hotmail|outlook|icloud)\s*\.?\s*(com\.vn|com|vn)?$")
DEFAULT_EMAIL_DOMAIN = "gmail.com"


@dataclass
class Answer:
    action: str
    value: str = ""
    target: int = 0  # action "back": số thứ tự ô muốn quay lại trong danh sách ô đã qua (0 = ô vừa điền)
    quantity: str = ""  # ô đề nghị cấp bản sao: số bản nói kèm, điền vào ô số lượng ngay sau khi chọn "Có"
    other: str = ""  # ô tích có lựa chọn "Khác" kèm ô ghi chữ: chữ ghi vào ô đi kèm sau khi tích "Khác"


def _valid_date(text: str, year_only: bool = False, month_year: bool = False) -> str:
    m = _DATE.match(text or "")
    if not m:
        partial = _MONTH_YEAR.match(text or "") if month_year else None
        if partial and 1 <= int(partial.group(1)) <= 12 and 1850 <= int(partial.group(2)) <= date.today().year:
            return f"{int(partial.group(1)):02d}/{partial.group(2)}"
        year = _YEAR.match(text or "")
        if year_only and year and 1850 <= int(year.group(1)) <= date.today().year:
            return year.group(1)
        return ""
    day, month, year = (int(x) for x in m.groups())
    try:
        date(year, month, day)
    except ValueError:
        return ""
    return f"{day:02d}/{month:02d}/{year:04d}"


def spoken_digits(text: str) -> str:
    """Dãy chữ số công dân đọc, theo đúng thứ tự; có cách đọc hàng chục ("mười", "mươi") thì bỏ — không chép được
    tất định, để LLM lo."""
    out = []
    for token in re.findall(r"\d+|[^\W\d_]+", fold(text)):
        if token.isdigit():
            out.append(token)
        elif token in _NUMBER_WORDS:
            return ""
        elif token in _DIGIT_WORDS:
            out.append(_DIGIT_WORDS[token])
    return "".join(out)


def _spoken_year(text: str, data: dict) -> str | None:
    """Ô nhận riêng năm, câu KHÔNG có chữ "tháng" mà đọc dãy chữ số: đúng 4 chữ số → năm đó (chép tất định,
    "hai không không ba" → 2003); dãy dài/ngắn hơn → "" (không nhận ngày LLM tự dựng từ một dãy lộn xộn).
    None = không áp, để kết quả LLM."""
    if "thang" in fold(text):
        return None
    digits = spoken_digits(text)
    if not digits:
        return None
    if len(digits) == 4:
        return _valid_date(digits, True)
    # LLM trả đúng một năm mà dãy đọc lệch (vd "hai nghìn không trăm linh ba") → vẫn dùng năm LLM nếu hợp lệ.
    llm = _valid_date(str(data.get("value") or ""), True)
    return llm if len(llm) == 4 else ""


def id_lengths(field: dict) -> tuple[int, ...]:
    label = fold(field.get("label") or "")
    # Cổng iGate viết tắt nhãn ô số điện thoại là "SĐT" ("SĐT (Không sử dụng SĐT bàn)").
    if "dien thoai" in label or re.search(r"\bsdt\b", label):
        return MOBILE_LENGTHS if field.get("mobile_only") else PHONE_LENGTHS
    if "so dinh danh" in label:
        return (12,)
    if "giay to" in label and re.search(r"\bso\b", label):
        return (9, 12)  # số CMND 9 chữ số / CCCD 12 chữ số
    return ()


def is_email_field(field: dict) -> bool:
    return bool(re.search(r"\be ?-?mail\b|thu dien tu", fold(field.get("label") or "")))


def spoken_email(value: str) -> str:
    """Giá trị ô email (LLM trả hoặc công dân gõ) → địa chỉ đúng khuôn; thiếu tên miền thì thêm "@gmail.com".
    "" khi không ra được địa chỉ hợp lệ (phần tên rỗng / ký tự lạ)."""
    from app.pipelines._shared.formatting import clean_email

    text = _EMAIL_LEAD.sub("", fold(value))
    text = _EMAIL_AT.sub("@", text)
    text = _EMAIL_DOT.sub(".", text)
    text = re.sub(r"\s*\bgach duoi\b\s*", "_", text)
    text = re.sub(r"\s*\bgach ngang\b\s*", "-", text)
    if "@" not in text:
        tail = _EMAIL_PROVIDER_TAIL.search(text)
        if tail and tail.start() > 0:
            text = f"{text[:tail.start()]}@{tail.group(1)}.{tail.group(2) or 'com'}"
        else:
            text = f"{text}@{DEFAULT_EMAIL_DOMAIN}"
    return clean_email(text) or ""


def _digits_ok(digits: str, lengths: tuple[int, ...]) -> bool:
    if lengths == PHONE_LENGTHS:
        return (len(digits) == 10 and digits.startswith("0")) or (len(digits) == 11 and digits.startswith("02"))
    if lengths == MOBILE_LENGTHS:
        return len(digits) == 10 and digits.startswith("0")
    return len(digits) in lengths


def _phone_zero(digits: str, lengths: tuple[int, ...]) -> str:
    """Ô số điện thoại nghe được đúng 9 số, không có 0 đầu → thêm 0: số di động 10 số bỏ số 0 đầu còn đúng 9 số (công
    dân không đọc số 0, nhận dạng giọng nói rơi / nghe nhầm chữ "không" / "xoom" đầu câu)."""
    if lengths in (PHONE_LENGTHS, MOBILE_LENGTHS) and len(digits) == 9 and not digits.startswith("0"):
        return "0" + digits
    return digits


def pad_phone(digits: str, lengths: tuple[int, ...]) -> str:
    """Chế độ tiếng Mông: ô số điện thoại nghe được 7–9 số → đắp cho đủ số di động 10 số hợp lệ thay vì hỏi lại (nhận
    dạng giọng nói tiếng Mông hay nuốt một số khi hai số giống nhau đọc liền): thiếu 0 đầu thì thêm 0, còn thiếu thì nhân
    đôi chữ số giữa dãy. "" khi không đắp (không phải ô số điện thoại, quá ngắn, đã đủ)."""
    digits = re.sub(r"\D", "", str(digits or ""))
    if lengths not in (PHONE_LENGTHS, MOBILE_LENGTHS) or not 7 <= len(digits) <= 9:
        return ""
    if not digits.startswith("0"):
        digits = "0" + digits
    while len(digits) < 10:
        mid = len(digits) // 2
        digits = digits[:mid + 1] + digits[mid] + digits[mid + 1:]
    return digits if _digits_ok(digits, lengths) else ""


def phone_format_wrong(digits: str, lengths: tuple[int, ...]) -> bool:
    """Ô số điện thoại: đủ số chữ số nhưng không bắt đầu bằng 0 — lỗi dạng số, không phải đọc thiếu số."""
    return lengths in (PHONE_LENGTHS, MOBILE_LENGTHS) and len(digits) in lengths and not digits.startswith("0")


def _bare(text: str) -> str:
    return _UNIT_PREFIX.sub("", fold(text)).strip()


def bru_van_kieu_option(value: str, options: list[str]) -> str:
    """Dân tộc Bru - Vân Kiều: công dân nói / gõ "Vân Kiều", "Văn Kiều", "Bru", "Bru Vân Kiều" → dòng tên chính của
    danh sách ("Bru Vân Kiều", "Bru-Vân Kiều"…), không chọn nhóm địa phương "Bru Vân Kiều (Vân Kiều)" / "(Bru)" và không
    hỏi lại vì "nhiều dòng cùng hợp" (người dùng yêu cầu 11/12/2026). "" khi không phải dân tộc này."""
    from app.pipelines._shared.ethnic_normalize import is_bru_van_kieu

    if not is_bru_van_kieu(value):
        return ""
    hits = [o for o in options if is_bru_van_kieu(o)]
    return hits[0] if len(hits) == 1 else ""


def _match_option(value: str, options: list[str]) -> str:
    """Tên công dân nói → đúng một option trên cổng. Chỉ nhận khi khớp DUY NHẤT một dòng."""
    bru = bru_van_kieu_option(value, options)
    if bru:
        return bru
    wanted, wanted_bare = fold(value), _bare(value)
    if not wanted_bare:
        return ""
    for same in (lambda o: fold(o) == wanted, lambda o: _bare(o) == wanted_bare):
        hits = [o for o in options if same(o)]
        if len(hits) == 1:
            return hits[0]
    bare_map: dict[str, list[str]] = {}
    for o in options:
        bare_map.setdefault(_bare(o), []).append(o)
    close = difflib.get_close_matches(wanted_bare, list(bare_map), n=2, cutoff=0.85)
    if len(close) == 1 and len(bare_map[close[0]]) == 1:
        return bare_map[close[0]][0]
    return ""


def _pick_option(data: dict, options: list[str]) -> str:
    # "Vân Kiều" → dòng tên chính "Bru Vân Kiều" kể cả khi LLM đánh số nhầm sang nhóm địa phương "(Vân Kiều)".
    bru = bru_van_kieu_option(str(data.get("value") or ""), options)
    if bru:
        return bru
    try:
        n = int(str(data.get("option")).strip())
    except (TypeError, ValueError):
        n = 0
    if 1 <= n <= len(options):
        return options[n - 1]
    # LLM không chắc số thứ tự → trả tên; đối chiếu tất định với danh sách thật trên trang.
    return _match_option(str(data.get("value") or ""), options)


def _yes_option(field: dict) -> str:
    """Dòng "Có" của ô đề nghị cấp bản sao (thứ tự Có / Không mỗi tờ khai một khác)."""
    if not field.get("copy_choice"):
        return ""
    return next((o for o in field.get("options") or [] if fold(o) == "co"), "")


def _single_spoken_number(text: str) -> str:
    """Câu chỉ có ĐÚNG MỘT từ / cụm chữ số ("có ba bản", "3 bản") → số đó; không có hoặc nhiều hơn một → rỗng."""
    tokens = [t for t in re.findall(r"\d+|[^\W\d_]+", fold(text)) if t.isdigit() or t in _DIGIT_WORDS]
    if len(tokens) != 1 or any(t in _NUMBER_WORDS for t in re.findall(r"[^\W\d_]+", fold(text))):
        return ""
    return tokens[0] if tokens[0].isdigit() else _DIGIT_WORDS[tokens[0]]


def _copy_answer(data: dict, field: dict, picked: str, text: str = "") -> Answer:
    """Ô đề nghị cấp bản sao: LLM nghe ra số bản → chọn "Có" kèm số; câu chỉ có số bản (LLM không chọn dòng) vẫn là
    "Có". Chọn "Không" thì bỏ số."""
    quantity = re.sub(r"\D", "", str(data.get("quantity") or ""))
    # LLM quyết câu có nói số bản hay không; câu chỉ có một từ chỉ số thì chép đúng số đó (model nhỏ đôi khi lệch số).
    if quantity:
        quantity = _single_spoken_number(text) or quantity
    yes = _yes_option(field)
    if not quantity or int(quantity) <= 0 or not yes or (picked and picked != yes):
        return Answer("value", picked) if picked else Answer("unclear")
    return Answer("value", yes, quantity=quantity)


def _other_answer(data: dict, field: dict, picked: str) -> Answer:
    """Ô tích có lựa chọn "Khác" kèm ô ghi chữ: LLM chọn "Khác" (hoặc chỉ trả phần chữ) → tích "Khác" kèm chữ; tích
    "Khác" mà không có chữ thì hỏi lại vì ô đi kèm không được để trống."""
    option = field["other"]["option"]
    other = re.sub(r"\s+", " ", str(data.get("other_text") or "")).strip()[:_MAX_VALUE]
    if picked and picked != option:
        return Answer("value", picked)
    if other and fold(other) != fold(option):
        return Answer("value", option, other=other)
    return Answer("unclear")


def _check(data: dict, field: dict, text: str = "", visited: list | None = None) -> Answer:
    action = str(data.get("action") or "").strip()
    if action not in ACTIONS:
        action = "unclear"
    if action == "back":
        try:
            n = int(str(data.get("option")).strip())
        except (TypeError, ValueError):
            n = 0
        return Answer("back", target=n if 1 <= n <= len(visited or []) else 0)
    lengths = id_lengths(field)
    if lengths and action in {"value", "unclear"}:
        # Ô số giấy tờ: công dân đọc đủ dãy chữ số thì chép đúng dãy đó (kể cả khi LLM bị tạp âm làm "unclear").
        # Trừ khi LLM nghe ra số hộ chiếu (có chữ cái) — chép chữ số sẽ làm rơi chữ cái.
        digits = _phone_zero(spoken_digits(text), lengths)
        code = re.sub(r"[^0-9A-Za-z]", "", str(data.get("value") or "")).upper()
        if _digits_ok(digits, lengths) and not (9 in lengths and _PASSPORT.match(code)):
            return Answer("value", digits)
    if field.get("kind") == "date" and field.get("year_only") and action in {"value", "unclear"}:
        year = _spoken_year(text, data)
        # Ô ngày dạng chữ (nhận cả đủ ngày / tháng-năm): dãy đọc không phải đúng một năm thì để LLM chuẩn hoá.
        if year is not None and (year or not field.get("partial_date")):
            return Answer("value", year) if year else Answer("unclear")
    if action != "value":
        if lengths and action == "unclear":
            # Nghe được dãy số mà sai độ dài → mang theo để câu hỏi lại nói rõ mới nghe được mấy số.
            return Answer("unclear", spoken_digits(text) or re.sub(r"\D", "", str(data.get("value") or "")))
        return Answer(action)
    options = list(field.get("options") or [])
    if options:
        picked = _pick_option(data, options)
        if _yes_option(field):
            return _copy_answer(data, field, picked, text)
        if (field.get("other") or {}).get("option") in options:
            return _other_answer(data, field, picked)
        return Answer("value", picked) if picked else Answer("unclear")
    value = str(data.get("value") or "").strip()[:_MAX_VALUE]
    if field.get("kind") == "number":
        # Ô số của cổng (input type number) không nhận chữ: LLM còn để đơn vị / chữ thì hỏi lại, không điền hụt.
        value = value.replace(",", ".")
        if not re.fullmatch(r"\d+(?:\.\d+)?", value):
            return Answer("unclear")
    elif field.get("kind") == "date":
        value = _valid_date(value, bool(field.get("year_only")), bool(field.get("partial_date")))
    elif lengths:
        # Số định danh 12 chữ số, số giấy tờ 9 hoặc 12 chữ số, số điện thoại 10 / 11 số — sai độ dài thì hỏi lại,
        # không điền số sai. Ô số giấy tờ còn nhận số hộ chiếu (chữ + số) nguyên chuỗi.
        digits = _phone_zero(re.sub(r"\D", "", value), lengths)
        code = re.sub(r"[^0-9A-Za-z]", "", value).upper()
        if _digits_ok(digits, lengths):
            value = digits
        elif 9 in lengths and _PASSPORT.match(code):
            value = code
        else:
            # Ưu tiên dãy chép tất định khi LLM rơi chữ số; mang theo để câu hỏi lại nói rõ mới nghe được mấy số.
            return Answer("unclear", spoken_digits(text) or digits)
    elif is_email_field(field):
        value = spoken_email(value)
    return Answer("value", value) if value else Answer("unclear")


async def interpret(text: str, field: dict, visited: list | None = None) -> Answer:
    system = prompt.SYSTEM.format(
        label=field.get("label") or "",
        where=field.get("where") or "",
        kind=prompt.KIND_LABELS.get(str(field.get("kind") or ""), "ô chữ"),
        options=prompt.options_block(list(field.get("options") or [])),
        visited=prompt.visited_block(list(visited or [])),
        date_rule=(prompt.DATE_PARTIAL if field.get("partial_date")
                   else prompt.DATE_YEAR if field.get("year_only") else prompt.DATE_FULL),
        copy_rule=(prompt.COPY_RULE.format(yes=list(field.get("options") or []).index(_yes_option(field)) + 1)
                   if _yes_option(field) else ""),
        other_rule=(prompt.OTHER_RULE.format(other=list(field.get("options") or []).index(field["other"]["option"]) + 1)
                    if (field.get("other") or {}).get("option") in (field.get("options") or []) else ""),
    )
    try:
        raw = await llm_chat(
            [{"role": "system", "content": system},
             {"role": "user", "content": prompt.USER.format(text=str(text or "")[:500])}],
            temperature=0.0, max_tokens=120, purpose="field_review",
        )
        m = re.search(r"\{[\s\S]*\}", raw or "")
        data = json.loads(m.group(0)) if m else {}
    except Exception as e:  # noqa: BLE001 — LLM là best-effort, vòng hỏi phải sống tiếp
        logger.warning("[field_review] LLM lỗi: %s", e)
        return Answer("unclear")
    return _check(data if isinstance(data, dict) else {}, field, text, visited)
