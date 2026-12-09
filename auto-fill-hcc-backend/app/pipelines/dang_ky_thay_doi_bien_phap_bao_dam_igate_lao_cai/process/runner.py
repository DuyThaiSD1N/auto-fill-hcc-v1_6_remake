"""Compact agent pipeline cho thủ tục 1.011442 — Lào Cai, cổng iGate mới (Form.io)."""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_igate_lao_cai.process import mapper
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_igate_lao_cai.process.prompt import EXTRA_RULES
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_igate_lao_cai.process.schema import (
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
        # Như cổng cũ: danh sách ứng viên + nội dung thay đổi vượt 1800 token mặc định → JSON bị cắt.
        max_tokens=3200,
    )
    # options mang formContext (tài khoản đăng nhập) — mốc chọn người nộp — và submitterMode.
    res["fields"], warnings = mapper.enrich(res["fields"], options)
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
