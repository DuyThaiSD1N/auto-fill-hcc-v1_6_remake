"""Compact agent process pipeline cho "Cấp lại giấy phép khai thác khoáng sản thuộc thẩm quyền của Chủ tịch UBND cấp
tỉnh" (cổng Bộ Công Thương, 1.116659). Xem mapper: occurrence tài khoản / tờ khai, khối tài khoản theo mốc đăng nhập."""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.cap_lai_giay_phep_khai_thac_khoang_san.process import mapper
from app.pipelines.cap_lai_giay_phep_khai_thac_khoang_san.process.prompt import EXTRA_RULES
from app.pipelines.cap_lai_giay_phep_khai_thac_khoang_san.process.schema import (
    ALIASES,
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    FIELDS,
    OCR_MAX_PAGES,
)
from app.services.pdf_utils import trim_files_for_classify


async def run(files_by_role: dict[str, list[dict]], options: dict) -> dict:
    # Chỉ OCR vài trang đầu mỗi PDF (xem OCR_MAX_PAGES): báo cáo ĐTM / BC KQKT thật dài hàng trăm trang.
    trimmed = {role: trim_files_for_classify(files or [], OCR_MAX_PAGES) for role, files in files_by_role.items()}
    res = await runner.run(
        trimmed,
        fields=FIELDS,
        allowed=ALLOWED,
        comp_by_name=COMPACT_COMP_BY_NAME,
        aliases=ALIASES,
        extra_rules=EXTRA_RULES,
        options=options,
    )
    mapped_fields, warnings = mapper.enrich(res["fields"], options)
    res["fields"] = mapped_fields
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
