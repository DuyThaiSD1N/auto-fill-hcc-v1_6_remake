"""Compact agent process pipeline cho "Cấp Giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao" (1.002396)."""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.cap_giay_chung_nhan_du_dieu_kien_kinh_doanh_hoat_dong_the_thao.process import mapper
from app.pipelines.cap_giay_chung_nhan_du_dieu_kien_kinh_doanh_hoat_dong_the_thao.process.prompt import EXTRA_RULES
from app.pipelines.cap_giay_chung_nhan_du_dieu_kien_kinh_doanh_hoat_dong_the_thao.process.schema import (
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
        # Bản tóm tắt có các đoạn dài (tóm tắt mục 4, trình độ nhân viên, cơ sở vật chất mục 7) chép nguyên văn.
        max_tokens=4500,
    )
    mapped_fields, warnings = mapper.enrich(res["fields"], options)
    res["fields"] = mapped_fields
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
