"""Compact agent process pipeline cho "Đăng ký phương tiện lần đầu đối với phương tiện chưa khai thác trên đường thủy
nội địa" (1.004088).

Chủ phương tiện cá nhân thường chính là tài khoản đăng nhập; nộp thay thì context_builder (dùng chung với 1.012906 /
1.000703) neo NGƯỜI NỘP vào đúng thẻ CCCD của họ. Bật "Lấy người nộp theo tờ khai" thì không neo tài khoản."""

from app.pipelines._shared.compact_agent import runner
from app.pipelines.cap_moi_chung_chi_hanh_nghe_moi_gioi_bat_dong_san.process.runner import _submitter_context

from . import mapper
from .prompt import EXTRA_RULES
from .schema import ALIASES, ALLOWED, COMPACT_COMP_BY_NAME, FIELDS


async def _context(documents: list[dict], options: dict) -> str:
    if str((options or {}).get("submitterMode") or "") == mapper.OWNER_AS_SUBMITTER:
        return ('\n\n<nguoi_nop_context result="theo_to_khai">\nNgười nộp lấy theo tờ khai = CHỦ PHƯƠNG TIỆN (cá nhân) / '
                "người đại diện theo pháp luật (tổ chức). Chỉ trả NguoiDeNghi_* (và ChuPT_*, PhuongTien_*, NguonGoc_*, "
                "XacNhan_*, Don_*), KHÔNG trả NguoiNop_*.\n</nguoi_nop_context>")
    return await _submitter_context(documents, options)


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
    res["fields"], warnings = mapper.enrich(res["fields"], options)
    if warnings:
        res.setdefault("errors", []).extend(warnings)
    return res
