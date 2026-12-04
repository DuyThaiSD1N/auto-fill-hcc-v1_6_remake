"""Pipeline đăng ký khai tử có yếu tố nước ngoài (1.001766): trích compact → mapper ra ô eForm khai tử 2053."""

import re

from app.pipelines._shared.compact_agent import runner
from app.pipelines.khai_tu_dang_ky_lai.process.mapper import _fold
from app.pipelines.khai_tu_dang_ky_lai.process.runner import (
    _apply_identity_facts,
    _cccd_front_facts,
    _cccd_issue_facts,
    _digits,
    _fields_dict,
    _id_in_text,
    _ocr_text,
    _requester_hint,
)

from . import mapper
from .prompt import EXTRA_RULES
from .schema import ALIASES, ALLOWED, COMPACT_COMP_BY_NAME, FIELDS

_ROLES = (("Requester", "ToKhai_NguoiYeuCau"), ("Deceased", "ToKhai_NguoiChet"))
# Số in trên mặt trước thẻ CCCD / CMND ("Số / No.: 0123...", "Số định danh cá nhân / Personal identification number: ...").
_CARD_NUMBER_RE = re.compile(r"(?:Số\s*/\s*No\.?|Số định danh cá nhân[^:\n]*):\s*(\d{12}|\d{9})(?!\d)", re.IGNORECASE)


def _is_card_number(value) -> bool:
    """Chỉ số CMND 9 / CCCD 12 chữ số mới dò mặt thẻ; số hộ chiếu (có chữ cái) bỏ qua để không cắt mất chữ."""
    text = str(value or "").strip().replace(" ", "")
    return text.isdigit() and len(text) in (9, 12)


def _card_of(text: str, name) -> str:
    """Số trên tấm thẻ DUY NHẤT trong hồ sơ in đúng họ tên này; không có thẻ nào hoặc nhiều thẻ khác số → ""."""
    want = _fold(name)
    if not want:
        return ""
    found = {match.group(1) for match in _CARD_NUMBER_RE.finditer(text)
             if _fold(_cccd_front_facts(text, match.group(1)).get("name")) == want}
    return found.pop() if len(found) == 1 else ""


def _date_in_text(value, text: str) -> bool:
    """Ngày dd/mm/yyyy có trên giấy tờ (kể cả dạng "ngày 28 tháng 6 năm 2021"); giá trị không phải ngày → coi như có."""
    match = re.match(r"^\s*(\d{1,2})\D+(\d{1,2})\D+(\d{4})\s*$", str(value or ""))
    if not match:
        return True
    day, month, year = int(match.group(1)), int(match.group(2)), match.group(3)
    return re.search(rf"(?<!\d)0?{day}\D{{1,12}}0?{month}\D{{1,12}}{year}(?!\d)", text) is not None


def _replace_unread_numbers(fields: dict, text: str) -> None:
    """Số định danh agent trả mà KHÔNG có trên giấy tờ nào → thay bằng số trên thẻ in đúng họ tên người đó.

    req_589f1ba2e777: dòng "Giấy tờ tùy thân" của người yêu cầu trên tờ khai chỉ ghi "Căn cước công dân", agent chép số
    và ngày cấp của VÍ DỤ trong prompt ("001090012345", "02/03/2022") dù CCCD của người đó có trong hồ sơ. Ngày cấp không
    có trên giấy cũng bỏ (mặt sau thẻ sẽ bù). Không tìm được thẻ cùng họ tên thì giữ nguyên, không đoán.
    """
    for prefix, declared in _ROLES:
        keys = (f"{prefix}_IdNumber", f"{declared}_SoDinhDanh")
        numbers = [fields.get(key) for key in keys if _digits(fields.get(key))]
        if not numbers or any(_id_in_text(number, text) for number in numbers):
            continue
        card = _card_of(text, fields.get(f"{prefix}_FullName") or fields.get(f"{declared}_HoTen"))
        if not card:
            continue
        for key in keys:
            fields.pop(key, None)
        fields[f"{prefix}_IdNumber"] = card
        if not _date_in_text(fields.get(f"{prefix}_IdIssueDate"), text):
            fields.pop(f"{prefix}_IdIssueDate", None)


def _compact_field_fallback(raw_fields, documents: list[dict]):
    """Số định danh (agent trích hoặc chép từ tờ khai) khớp số in trên một thẻ trong hồ sơ → nhân thân theo thẻ."""
    fields = _fields_dict(raw_fields)
    text = _ocr_text(documents)
    if not fields or not text:
        return raw_fields
    _replace_unread_numbers(fields, text)
    for prefix, declared in _ROLES:
        for id_number in (fields.get(f"{prefix}_IdNumber"), fields.get(f"{declared}_SoDinhDanh")):
            if not _is_card_number(id_number):
                continue
            facts = {**_cccd_front_facts(text, id_number), **_cccd_issue_facts(text, id_number)}
            if not facts:
                continue
            fields[f"{prefix}_IdNumber"] = _digits(id_number)
            _apply_identity_facts(fields, prefix, facts)
            if prefix == "Requester" and facts.get("birthDate"):
                fields["Requester_BirthDate"] = facts["birthDate"]
            break
    return fields


async def run(files_by_role: dict[str, list[dict]], options: dict) -> dict:
    res = await runner.run(
        files_by_role,
        fields=FIELDS,
        allowed=ALLOWED,
        comp_by_name=COMPACT_COMP_BY_NAME,
        aliases=ALIASES,
        extra_rules=EXTRA_RULES + _requester_hint(options),
        compact_field_fallback=_compact_field_fallback,
        options=options,
    )
    res["fields"] = mapper.enrich(res["fields"], options)
    return res
