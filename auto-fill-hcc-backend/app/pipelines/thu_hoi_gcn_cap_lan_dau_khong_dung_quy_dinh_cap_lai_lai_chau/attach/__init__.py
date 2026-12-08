"""Lazy attachment entrypoint cho Thu hồi GCN cấp lần đầu không đúng quy định và cấp lại — Lai Châu (1.115586)."""


async def plan(files, options=None, session=None):
    from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_cap_lai_lai_chau.attach.planner import plan as _plan

    return await _plan(files, options, session)


__all__ = ["plan"]
