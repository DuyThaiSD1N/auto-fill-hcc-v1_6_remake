"""Compact agent process pipeline cho "Đăng cai tổ chức giải thi đấu vô địch từng môn thể thao cấp tỉnh" (1.001782)."""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.dang_cai_to_chuc_giai_thi_dau_vo_dich_tung_mon_the_thao_cap_tinh.process import mapper
from app.pipelines.dang_cai_to_chuc_giai_thi_dau_vo_dich_tung_mon_the_thao_cap_tinh.process.prompt import EXTRA_RULES
from app.pipelines.dang_cai_to_chuc_giai_thi_dau_vo_dich_tung_mon_the_thao_cap_tinh.process.schema import (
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
