"""Process pipeline cho [Lào Cai - cổng iGate mới] Xóa đăng ký biện pháp bảo đảm bằng QSDĐ, TSGLVĐ (1.011443)."""


async def run(files_by_role: dict[str, list[dict]], options: dict) -> dict:
    from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_igate_lao_cai.process.runner import run as _run

    return await _run(files_by_role, options)


__all__ = ["run"]
