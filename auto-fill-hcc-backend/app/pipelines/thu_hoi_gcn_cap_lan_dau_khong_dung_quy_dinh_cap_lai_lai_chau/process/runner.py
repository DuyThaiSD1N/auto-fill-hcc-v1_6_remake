"""Compact agent pipeline cho thủ tục 1.115586 (Lai Châu).

Hồ sơ hay nộp CHUNG một tệp kiến nghị (Đơn + giấy kèm) cho dòng Văn bản kiến nghị; cán bộ có khi tải hai lần cùng một
tệp → dùng lại bộ OCR theo nội dung + gạn tài liệu trùng chữ của 1.115557.
"""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.cap_lai_giay_chung_nhan_do_bi_mat_lai_chau.process.runner import drop_duplicate_documents, ocr_unique
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_cap_lai_lai_chau.process import mapper
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_cap_lai_lai_chau.process.prompt import EXTRA_RULES
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_cap_lai_lai_chau.process.schema import (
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
        document_filter=drop_duplicate_documents,
        ocr_fn=ocr_unique,
    )
    res["fields"], warnings = mapper.enrich(res["fields"], options)
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
