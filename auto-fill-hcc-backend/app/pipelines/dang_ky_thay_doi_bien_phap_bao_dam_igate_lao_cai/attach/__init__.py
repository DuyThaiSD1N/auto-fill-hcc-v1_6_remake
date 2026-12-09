"""Lazy attachment entrypoint cho [Lào Cai - cổng iGate mới] Đăng ký thay đổi biện pháp bảo đảm bằng QSDĐ, TSGLVĐ
(1.011442)."""


async def plan(files, options=None, session=None):
    from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_igate_lao_cai.attach.planner import plan as _plan

    return await _plan(files, options, session)


__all__ = ["plan"]
