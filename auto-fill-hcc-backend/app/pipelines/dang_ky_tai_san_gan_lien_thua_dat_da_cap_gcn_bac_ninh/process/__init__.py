"""Process pipeline for [Bắc Ninh] Đăng ký tài sản gắn liền với thửa đất đã được cấp Giấy chứng nhận (1.115474)."""


async def run(files_by_role: dict[str, list[dict]], options: dict) -> dict:
    from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_bac_ninh.process.runner import run as _run

    return await _run(files_by_role, options)


__all__ = ["run"]
