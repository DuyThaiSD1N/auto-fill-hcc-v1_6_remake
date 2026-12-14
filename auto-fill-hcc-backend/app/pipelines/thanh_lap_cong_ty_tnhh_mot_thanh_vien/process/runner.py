"""Compact agent pipeline cho thủ tục thành lập công ty TNHH một thành viên (2.001583)."""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.thanh_lap_cong_ty_tnhh_mot_thanh_vien.process import mapper
from app.pipelines.thanh_lap_cong_ty_tnhh_mot_thanh_vien.process.prompt import EXTRA_RULES
from app.pipelines.thanh_lap_cong_ty_tnhh_mot_thanh_vien.process.schema import (
    ALIASES,
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    DEFAULT_PAGE,
    FIELDS,
)

_ALL_PAGES = {"__all__", "all", "tat-ca"}

# Trần token ĐẦU RA như bản TNHH hai thành viên (đo trên cổng LLM thật: 2500 vừa đủ cho bảng ngành nghề + nhân thân +
# đoạn quyền hạn, cao hơn thì input hồ sơ dài làm vượt ngữ cảnh 32k). Cặp với quy tắc "JSON nén" ở prompt.py.
_MAX_OUTPUT_TOKENS = 2500


async def run(files_by_role: dict[str, list[dict]], options: dict) -> dict:
    res = await runner.run(
        files_by_role,
        fields=FIELDS,
        allowed=ALLOWED,
        comp_by_name=COMPACT_COMP_BY_NAME,
        aliases=ALIASES,
        extra_rules=EXTRA_RULES,
        max_tokens=_MAX_OUTPUT_TOKENS,
    )
    opts = options or {}
    page = opts.get("page") or opts.get("businessPage") or DEFAULT_PAGE
    compact = res["fields"]

    if opts.get("allPages") or str(page).lower() in _ALL_PAGES:
        res["pages"] = mapper.enrich_all(compact)
        res["fields"] = res["pages"].get(DEFAULT_PAGE, [])
        res.setdefault("extracted", {})["page"] = "__all__"
        return res

    res["fields"] = mapper.enrich(compact, page=page)
    res.setdefault("extracted", {})["page"] = page
    return res
