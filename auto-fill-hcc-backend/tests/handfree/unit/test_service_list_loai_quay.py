"""Thẻ danh sách thủ tục handfree gắn loại quầy (app/dashboard/categories.py) cho bảng ghim dịch vụ theo máy.

Chỉ THÊM trường (`category` trên từng thủ tục, `categories` trên thẻ): extension cũ trên chợ bỏ qua, màn chọn y như cũ.
"""
from app.channels.handfree.chat import flow
from app.dashboard.categories import CATEGORIES

_HANOI = {"auth_user": {"province_slug": "hanoi"},
          "location": {"province": "Thành phố Hà Nội", "ward": "Phường A"}}


def test_the_danh_sach_kem_loai_theo_so():
    card = flow._service_list_card(_HANOI)
    assert card["categories"] == CATEGORIES
    assert [c["id"] for c in card["categories"]] == [
        "tu-phap", "cong-an", "nong-nghiep-moi-truong", "xay-dung", "y-te", "noi-vu", "giao-duc-dao-tao",
        "van-hoa-the-thao-du-lich", "tai-chinh", "cong-thuong"]


def test_moi_thu_tuc_tren_the_deu_co_loai_hop_le():
    ids = {c["id"] for c in CATEGORIES}
    items = flow._service_list_card(_HANOI)["items"]
    assert items and all(it.get("category") in ids for it in items)
    by_key = {it["key"]: it["category"] for it in items}
    assert by_key["chung-thuc-ban-sao"] == "tu-phap"
    assert by_key["ket-hon"] == "tu-phap"
