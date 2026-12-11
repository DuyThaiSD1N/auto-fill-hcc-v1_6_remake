"""Compact-agent pipeline cho "Giải quyết chế độ mai táng phí đối với thanh niên xung phong thời kỳ chống Pháp" (2.002308).

context_builder khoanh phần THANH NIÊN XUNG PHONG ĐÃ CHẾT và phần CÁ NHÂN NHẬN TRỢ CẤP (= chủ hồ sơ) của bản khai Mẫu số
03 / 04 rồi neo NGƯỜI NỘP theo tài khoản đăng nhập (cổng tự đổ họ tên + CCCD ở khối Người nộp): khớp người nhận trợ cấp →
người nộp là chủ hồ sơ; có thẻ CCCD khớp → trích NguoiNop_* từ thẻ đó; không thì bỏ NguoiNop_*. Cài đặt "Lấy người nộp
theo tờ khai" (options.submitterMode) bỏ neo tài khoản: người nộp = người nhận trợ cấp.
"""

import re

from app.pipelines._shared.compact_agent import runner
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.process.runner import (
    _matches_anchor,
    _norm_text,
    find_submitter_card,
)
from app.pipelines.giai_quyet_che_do_khang_chien.process.runner import _bounded_section
from app.pipelines.giai_quyet_che_do_mai_tang_thanh_nien_xung_phong_thoi_ky_chong_phap.process import mapper
from app.pipelines.giai_quyet_che_do_mai_tang_thanh_nien_xung_phong_thoi_ky_chong_phap.process.prompt import EXTRA_RULES
from app.pipelines.giai_quyet_che_do_mai_tang_thanh_nien_xung_phong_thoi_ky_chong_phap.process.schema import (
    ALIASES,
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    FIELDS,
)

_NGUOI_NHAN = r"Họ tên cá nhân\s*\(?\s*hoặc tên tổ chức\s*\)?\s*nhận trợ cấp"


def ban_khai_tnxp(text: str) -> str:
    """Phần thanh niên xung phong đã chết của bản khai (tới dòng người nhận trợ cấp)."""
    return _bounded_section(
        text,
        (r"Họ và tên thanh niên xung phong",),
        (_NGUOI_NHAN, r"Họ tên cá nhân"),
    )


def ban_khai_nguoi_nhan(text: str) -> str:
    """Phần cá nhân / tổ chức nhận trợ cấp mai táng của bản khai (tới phần ký, xác nhận UBND)."""
    return _bounded_section(
        text,
        (_NGUOI_NHAN,),
        (r"Xác nhận của UBND", r"Xác nhận của Ủy ban", r"^\s*[^\n]*,\s*ngày\s+\d+\s+tháng"),
    )


def _khop(scope: str, name: str, identity: str) -> bool:
    """Bản khai in số định danh mỗi chữ số một ô (OCR tách dòng) → ghép chữ số liền nhau trước khi so."""
    return _matches_anchor(re.sub(r"(?<=\d)\s+(?=\d)", "", scope), name, identity)


async def _context(documents: list[dict], options: dict) -> str:
    form = (options or {}).get("formContext") or {}
    raw_name = form.get("applicantFullname") or form.get("fullname") or ""
    name = _norm_text(raw_name)
    identity = re.sub(r"\D+", "", str(form.get("applicantIdentityNumber") or form.get("identityNumber") or ""))[:20]

    parts: list[str] = []
    recipients: list[str] = []
    for index, document in enumerate(documents, start=1):
        text = str(document.get("text") or "")
        if tnxp := ban_khai_tnxp(text):
            parts.append(f'<thanh_nien_xung_phong_ocr document="{index}">\nBản khai — THANH NIÊN XUNG PHONG ĐÃ CHẾT, '
                         f"nguồn của TNXP_* (không phải người nhận trợ cấp).\n{tnxp}\n</thanh_nien_xung_phong_ocr>")
        if nhan := ban_khai_nguoi_nhan(text):
            recipients.append(nhan)
            parts.append(f'<nguoi_nhan_tro_cap_ocr document="{index}">\nBản khai — CÁ NHÂN NHẬN TRỢ CẤP MAI TÁNG = chủ '
                         f"hồ sơ, nguồn chính của ChuHoSo_*.\n{nhan}\n</nguoi_nhan_tro_cap_ocr>")

    if str((options or {}).get("submitterMode") or "") == mapper.OWNER_AS_SUBMITTER:
        parts.insert(0, '<nguoi_nop_context result="owner_match">\nNgười nộp lấy theo tờ khai = người nhận trợ cấp trên '
                        "bản khai. Chỉ trả ChuHoSo_*, không trả NguoiNop_*.\n</nguoi_nop_context>")
    elif not name and not identity:
        parts.insert(0, '<nguoi_nop_context result="khong_giay_to">\nForm không có mốc người nộp. Không trả '
                        "NguoiNop_*.\n</nguoi_nop_context>")
    elif any(_khop(scope, name, identity) for scope in recipients):
        parts.insert(0, '<nguoi_nop_context result="owner_match">\nNgười nộp chính là người nhận trợ cấp trên bản khai. '
                        "Chỉ trả ChuHoSo_*, không lặp NguoiNop_*.\n</nguoi_nop_context>")
    elif matched := find_submitter_card(documents, name, identity):
        index, card = matched
        parts.insert(0, f'<nguoi_nop_context result="co_giay_to">\nNgười nộp (tài khoản) là "{raw_name}". Tài liệu '
                        f"#{index} là thẻ CCCD của người này → trích NguoiNop_* từ ĐÚNG thẻ dưới đây, không lấy cho "
                        f'ChuHoSo_*.\n<cccd_nguoi_nop tai_lieu="{index}">\n{card}\n</cccd_nguoi_nop>\n'
                        "</nguoi_nop_context>")
    else:
        parts.insert(0, '<nguoi_nop_context result="khong_giay_to">\nKhông giấy tờ nào khớp người nộp. Không trả '
                        "NguoiNop_*.\n</nguoi_nop_context>")
    return "\n\n" + "\n".join(parts)


async def run(files_by_role: dict[str, list[dict]], options: dict) -> dict:
    res = await runner.run(
        files_by_role,
        fields=FIELDS,
        allowed=ALLOWED,
        comp_by_name=COMPACT_COMP_BY_NAME,
        aliases=ALIASES,
        extra_rules=EXTRA_RULES,
        options=options,
        context_builder=_context,
    )
    mapped_fields, warnings = mapper.enrich(res["fields"], options)
    res["fields"] = mapped_fields
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
