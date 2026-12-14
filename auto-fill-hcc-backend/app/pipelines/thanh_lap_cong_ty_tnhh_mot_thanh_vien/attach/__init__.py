"""Lazy attachment entrypoint for thanh-lap-cong-ty-tnhh-mot-thanh-vien."""


async def plan(files, options=None, session=None):
    from app.pipelines.thanh_lap_cong_ty_tnhh_mot_thanh_vien.attach.planner import plan as _plan

    return await _plan(files, options, session)


__all__ = ["plan"]
