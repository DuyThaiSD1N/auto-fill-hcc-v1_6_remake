"""Lazy process entrypoint cho thay đổi, cải chính hộ tịch có yếu tố nước ngoài (2.000748)."""


async def run(files_by_role: dict[str, list[dict]], options: dict) -> dict:
    from app.pipelines.thay_doi_cai_chinh_ho_tich_nuoc_ngoai.process.runner import run as _run

    return await _run(files_by_role, options)


__all__ = ["run"]
