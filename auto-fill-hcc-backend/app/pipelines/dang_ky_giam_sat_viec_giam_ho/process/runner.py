"""Compact agent điền eForm "Đăng ký giám sát việc giám hộ" (3.000323)."""

import re

from app.pipelines._shared.compact_agent import runner
from app.pipelines.dang_ky_giam_ho.process.mapper import _fold
from app.pipelines.dang_ky_giam_sat_viec_giam_ho.process import mapper
from app.pipelines.dang_ky_giam_sat_viec_giam_ho.process.prompt import EXTRA_RULES
from app.pipelines.dang_ky_giam_sat_viec_giam_ho.process.schema import (
    ALIASES,
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    FIELDS,
)

_PAGE_HEADER = r"[\t ─-╿-]*(?:trang|page)\s+\d+\s*/\s*\d+"
_CONTENT_END = (
    r"Tôi\s+cam\s+đoan|Đề\s+nghị\s+cấp\s+bản\s+sao|Làm\s+tại|Người\s+yêu\s+cầu\s*\n|"
    r"Đăng\s+ký\s+tại|Trích\s+lục\s+đăng\s+ký\s+giám\s+hộ|Việc\s+giám\s+hộ\s+được\s+giám\s+sát|"
    r"(?im:^" + _PAGE_HEADER + r")"
)
_CONTENT_RE = re.compile(
    r"Nội\s+dung\s+giám\s+sát\s+việc\s+giám\s+hộ\s*(?:\(\s*\d{1,2}\s*\))?\s*:\s*(?P<body>.+?)(?=" + _CONTENT_END + r"|\Z)",
    re.IGNORECASE | re.DOTALL,
)
_REGISTRATION_RE = re.compile(
    r"Trích\s+lục\s+đăng\s+ký\s+giám\s+hộ\s+số\s*:?\s*(?P<number>[^\s,;]+?)[\s,;]*"
    r"ngày\s*(?P<d>\d{1,2})\s*(?:tháng|/|-|\.)\s*(?P<m>\d{1,2})\s*(?:năm|/|-|\.)\s*(?P<y>\d{4})",
    re.IGNORECASE,
)
_AGENCY_RE = re.compile(
    r"Đăng\s+ký\s+tại\s*(?:\(\s*\d{1,2}\s*\))?\s*:\s*(?P<agency>[^\n]+)",
    re.IGNORECASE,
)


def _fields_dict(raw_fields) -> dict:
    if isinstance(raw_fields, dict):
        return dict(raw_fields)
    if isinstance(raw_fields, list):
        return {item["name"]: item.get("value") for item in raw_fields if isinstance(item, dict) and item.get("name")}
    return {}


def _clean(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def ocr_facts(text: str) -> dict[str, str]:
    """Dữ kiện mục "Việc giám hộ được giám sát" dò thẳng trên chữ OCR (nguyên văn, không qua LLM)."""
    out: dict[str, str] = {}
    content = _CONTENT_RE.search(text or "")
    if content:
        body = _clean(content.group("body"))
        if re.search(r"[A-Za-zÀ-ỹ]{3}", body.replace("…", "").replace(".", "")):
            out["Supervision_Content"] = body
    registration = _REGISTRATION_RE.search(text or "")
    if registration:
        out["Guardianship_RegistrationNumber"] = registration.group("number").strip(" .:")
        out["Guardianship_RegistrationDate"] = (
            f"{int(registration.group('d')):02d}/{int(registration.group('m')):02d}/{registration.group('y')}"
        )
    agency = _AGENCY_RE.search(text or "")
    if agency:
        value = mapper.clean_agency(agency.group("agency"))
        if value and not set(value) <= set(".… "):
            out["Guardianship_RegistrationAgency"] = value
    return out


def _compact_field_fallback(raw_fields, documents: list[dict]):
    fields = _fields_dict(raw_fields)
    text = "\n\n".join(str(d.get("text") or "") for d in documents or [])
    if not text:
        return raw_fields
    for key, value in ocr_facts(text).items():
        current = _clean(fields.get(key))
        if not current:
            fields[key] = value
        elif key == "Supervision_Content":
            # LLM hay cắt cụt đoạn nội dung dài: bản OCR cùng đoạn mở đầu mà dài hơn thì lấy bản OCR (nguyên văn).
            head = _fold(current)[:30]
            if len(value) > len(current) and _fold(value).startswith(head):
                fields[key] = value
    return fields


async def run(files_by_role: dict[str, list[dict]], options: dict) -> dict:
    res = await runner.run(
        files_by_role,
        fields=FIELDS,
        allowed=ALLOWED,
        comp_by_name=COMPACT_COMP_BY_NAME,
        aliases=ALIASES,
        extra_rules=EXTRA_RULES,
        compact_field_fallback=_compact_field_fallback,
        options=options,
    )
    res["fields"] = mapper.enrich(res["fields"], options)
    return res
