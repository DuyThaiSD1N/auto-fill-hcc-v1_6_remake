"""Pipeline 2.000748: trích (bộ field eForm cũ 1.004859 + field riêng) → đọc tất định tờ khai → mapper."""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.thay_doi_ho_tich.process import declaration
from app.pipelines.thay_doi_ho_tich.process.runner import _identity_context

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
        context_builder=_identity_context,
    )
    ocr_text = res.get("ocr_text") or ""
    # Như form cũ: agent hay dồn người yêu cầu của tờ khai vào Cccd_* → đọc lại khối đó tất định, bù ô còn thiếu.
    res["fields"] = declaration.fill_missing(res["fields"], ocr_text, COMPACT_COMP_BY_NAME)
    res["fields"] = mapper.enrich(res["fields"], {**(options or {}), "_ocrText": ocr_text})
    return res
