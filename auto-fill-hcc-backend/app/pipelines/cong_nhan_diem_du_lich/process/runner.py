"""Compact agent process pipeline cho "Công nhận điểm du lịch" (1.004528)."""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.cong_nhan_diem_du_lich.process import mapper
from app.pipelines.cong_nhan_diem_du_lich.process.prompt import EXTRA_RULES
from app.pipelines.cong_nhan_diem_du_lich.process.schema import (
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
        max_tokens=2000,
    )
    mapped_fields, warnings = mapper.enrich(res["fields"], options)
    res["fields"] = mapped_fields
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
