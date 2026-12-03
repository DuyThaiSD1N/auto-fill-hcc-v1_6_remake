"""Danh mục link kê khai gắn lĩnh vực quầy (`category`) + bảng `categories` — bảng ghim dịch vụ theo máy của Auto Fill
lọc theo đó. Khoá thêm, không đổi khoá cũ: bản extension cũ bỏ qua."""
from app.dashboard.categories import CATEGORIES
from app.procedures.router import ke_khai_links

USER = {"id": "u1", "username": "x", "role": "commune", "tinh": "Thành phố Đà Nẵng", "xa": "Phường Hải Châu"}


async def test_link_co_linh_vuc_quay_va_bang_linh_vuc():
    for user in (None, USER):
        res = await ke_khai_links(user)
        assert res["categories"] == CATEGORIES
        by_key = {link["key"]: link for link in res["links"]}
        assert by_key["chung-thuc-ban-sao"]["category"] == "tu-phap"
        ids = {c["id"] for c in CATEGORIES}
        assert all(link["category"] in ids for link in res["links"] if "category" in link)


async def test_khong_sua_danh_muc_goc():
    from app.procedures.ke_khai_links import KE_KHAI_LINKS
    await ke_khai_links(None)
    assert not any("category" in link for link in KE_KHAI_LINKS)
