"""Compact agent process pipeline cho "Giải quyết chế độ trợ cấp ưu đãi đối với thân nhân liệt sĩ" (1.010801).

Neo người nộp (tài khoản đăng nhập) dùng lại của cấp trích lục hồ sơ người có công (1.010828): cùng prefix facts Don_* /
Person1_* / NguoiNop_*; bật "Lấy người nộp theo tờ khai" thì bỏ mốc tài khoản.
"""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.cap_trich_luc_sao_ho_so_nguoi_co_cong.process.runner import _submitter_context

from . import mapper
from .prompt import EXTRA_RULES
from .schema import ALIASES, ALLOWED, COMPACT_COMP_BY_NAME, FIELDS


async def run(files_by_role: dict[str, list[dict]], options: dict) -> dict:
    res = await runner.run(
        files_by_role,
        fields=FIELDS,
        allowed=ALLOWED,
        comp_by_name=COMPACT_COMP_BY_NAME,
        aliases=ALIASES,
        extra_rules=EXTRA_RULES,
        options=options,
        context_builder=_submitter_context,
    )
    res["fields"], warnings = mapper.enrich(res["fields"], options)
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
