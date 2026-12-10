"""Compact agent process pipeline cho "Chấp thuận thay đổi nội dung ghi trong giấy phép xuất bản bản tin" (1.009386)."""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin.process import mapper
from app.pipelines.chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin.process.prompt import EXTRA_RULES
from app.pipelines.chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin.process.schema import (
    ALIASES,
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    FIELDS,
)


async def run(files_by_role: dict[str, list[dict]], options: dict) -> dict:
    res = await runner.run(
        files_by_role,
        fields=FIELDS,
        allowed=ALLOWED,
        comp_by_name=COMPACT_COMP_BY_NAME,
        aliases=ALIASES,
        extra_rules=EXTRA_RULES,
        options=options,
        max_tokens=2500,
    )
    mapped_fields, warnings = mapper.enrich(res["fields"], options)
    res["fields"] = mapped_fields
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
