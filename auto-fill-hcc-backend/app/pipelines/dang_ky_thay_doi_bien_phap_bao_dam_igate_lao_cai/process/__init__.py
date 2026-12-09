"""Process pipeline cho [Lào Cai - cổng iGate mới] Đăng ký thay đổi biện pháp bảo đảm bằng QSDĐ, TSGLVĐ (1.011442)."""


async def run(files_by_role: dict[str, list[dict]], options: dict) -> dict:
    from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_igate_lao_cai.process.runner import run as _run

    return await _run(files_by_role, options)


__all__ = ["run"]
