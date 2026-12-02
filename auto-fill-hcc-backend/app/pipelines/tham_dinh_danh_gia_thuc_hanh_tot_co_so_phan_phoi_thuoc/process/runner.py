"""Compact agent process pipeline cho 1.014203 (thẩm định / đánh giá định kỳ / kiểm soát thay đổi GDP-GPP).

HAI vai: CHỦ HỒ SƠ (người đứng đầu / người đại diện theo pháp luật của cơ sở) và NGƯỜI NỘP (tài khoản đăng nhập). Mốc
người nộp dùng chung với các thủ tục dược cùng cổng (chỉ nhận đoạn văn bản có dấu hiệu thẻ căn cước, dò theo từng trang
vì hồ sơ hay là một PDF gộp); bật "Lấy người nộp theo tờ khai" thì bỏ mốc tài khoản."""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.cap_gcn_du_dieu_kien_kinh_doanh_duoc_so_y_te.process.runner import _submitter_context
from app.pipelines.tham_dinh_danh_gia_thuc_hanh_tot_co_so_phan_phoi_thuoc.process import mapper
from app.pipelines.tham_dinh_danh_gia_thuc_hanh_tot_co_so_phan_phoi_thuoc.process.prompt import EXTRA_RULES
from app.pipelines.tham_dinh_danh_gia_thuc_hanh_tot_co_so_phan_phoi_thuoc.process.schema import (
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
        context_builder=_submitter_context,
    )
    mapped_fields, warnings = mapper.enrich(res["fields"], options)
    res["fields"] = mapped_fields
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
