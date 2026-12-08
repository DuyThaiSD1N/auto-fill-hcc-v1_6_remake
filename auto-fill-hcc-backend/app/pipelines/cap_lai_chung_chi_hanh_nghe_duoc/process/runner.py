"""Compact agent process pipeline cho "Cấp lại Chứng chỉ hành nghề dược" (1.014100).

Neo NGƯỜI NỘP (tên + CCCD tài khoản cổng tự đổ vào Phần I) bằng context_builder của cấp CCHN dược 1.014092, chỉ đổi tên
giấy nguồn (Đơn Mẫu 04 + chứng chỉ đã cấp thay cho Đơn Mẫu 02 + Phiếu lý lịch tư pháp)."""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.cap_chung_chi_hanh_nghe_duoc.process.runner import _submitter_context as _cap_context
from app.pipelines.cap_lai_chung_chi_hanh_nghe_duoc.process import mapper
from app.pipelines.cap_lai_chung_chi_hanh_nghe_duoc.process.prompt import EXTRA_RULES
from app.pipelines.cap_lai_chung_chi_hanh_nghe_duoc.process.schema import (
    ALIASES,
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    FIELDS,
)


async def _submitter_context(documents: list[dict], options: dict) -> str:
    text = await _cap_context(documents, options)
    return (text.replace("Đơn Mẫu 02 / Phiếu lý lịch tư pháp", "Đơn Mẫu 04 / Chứng chỉ hành nghề dược đã cấp")
                .replace("Đơn Mẫu 02", "Đơn Mẫu 04"))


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
    mapped_fields, warnings = mapper.enrich(res["fields"], options)
    res["fields"] = mapped_fields
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
