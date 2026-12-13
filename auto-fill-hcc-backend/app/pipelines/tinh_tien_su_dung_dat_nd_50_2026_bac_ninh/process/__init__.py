"""Lượt khối "Thông tin trong trường hợp được ủy quyền" (doiTuongKhac*) của 1.115148 Bắc Ninh.

Thủ tục chỉ đính kèm (mode "attach"): pipeline process CHỈ chạy cho nút "Điền thông tin người ủy quyền" (Auto Fill,
``purpose="authorized_person"``) / lượt ủy quyền của trợ lý (``bacNinhAuthorizedPerson``) — mọi purpose đều trích chủ hồ
sơ. Mapper / fallback dùng chung với 1.115460 / 1.115443 (cùng bộ ô doiTuongKhac* của cổng Bắc Ninh); chủ hồ sơ đủ 60
tuổi → ``authorizedSubject`` "Người cao tuổi".
"""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.cap_lai_giay_chung_nhan_do_bi_mat_bac_ninh.process.fallback import apply_authorized_fallback
from app.pipelines.dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_bac_ninh.process.mapper import (
    authorized_subject,
    enrich_authorized,
)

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
        compact_field_fallback=apply_authorized_fallback,
    )
    raw = res["fields"]
    res["fields"], warnings = enrich_authorized(raw)
    subject = authorized_subject(raw)
    if subject and res["fields"]:
        res["authorizedSubject"] = subject
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
