"""Loại (lĩnh vực quầy) của thủ tục trên trang thống kê: 6 nhóm theo cách xã/phường chia quầy tiếp nhận.

Gắn theo MÃ TTHC (dòng thống kê gộp hai kênh theo mã, `tthc:<mã>`) và theo KEY cho thủ tục chưa có mã (`key:<key>`).
Danh mục để riêng ở đây thay vì thêm trường vào từng entry registry: registry dùng chung cho extension, còn loại chỉ
phục vụ thống kê và bảng ghim dịch vụ theo máy của handfree (thẻ danh sách thủ tục gắn `category`). Thủ tục mới phải được xếp loại ở đây — test `test_dashboard_loai_thu_tuc.py` báo đỏ khi sót.

Thủ tục ngoài 6 nhóm xếp theo nhóm gần nhất: y tế, giáo dục, nội vụ, lao động → Văn hóa – Xã hội; giao thông,
đăng ký xe, phương tiện → Xây dựng; căn cước, cư trú, hộ chiếu → Hộ tịch; luật sư, công chứng, lý lịch tư pháp →
Tư pháp – Chứng thực; đầu tư, khuyến mại, điện, nước sạch → Kinh tế; thú y, thủy sản → Đất đai – Nông nghiệp.
"""

CATEGORIES: list[dict] = [
    {"id": "tu-phap", "label": "Tư pháp – Chứng thực"},
    {"id": "ho-tich", "label": "Hộ tịch"},
    {"id": "van-hoa-xa-hoi", "label": "Văn hóa – Xã hội"},
    {"id": "kinh-te", "label": "Kinh tế"},
    {"id": "xay-dung", "label": "Xây dựng"},
    {"id": "dat-dai", "label": "Đất đai – Nông nghiệp – Môi trường"},
]

_CODES: dict[str, str] = {
    "tu-phap": """
        2.000815 2.001008 2.000992 2.000884 2.001019 2.001035 2.000913 2.001406 2.001016 2.000942 2.000908
        1.000688 3.000333 2.000950 2.000829 1.000627 1.002153 1.013818
    """,
    "ho-tich": """
        2.000635 1.004873 1.004859 2.000987 1.006714 1.001766 1.004845 1.004837 1.001193 1.004772 2.000528
        1.000689 1.000656 1.000419 1.000894 2.000806 1.004884 1.005461 1.004746 1.001022 2.002516 2.001263
        1.001456 2.001194 1.012549 1.014062 2.000200 1.003460 1.001194 2.001195 2.001159 1.001445 1.010386
        1.010038 1.010041 1.013314 1.004194 1.004222 2.000748
    """,
    "van-hoa-xa-hoi": """
        1.010825 2.000655 1.010816 1.014092 3.000465 1.010814 1.013855 1.013792 1.014076 1.003868 1.010833
        1.010778 1.012290 1.014104 1.012278 1.012289 1.010828 1.010827 2.002307 1.014359 1.010819 1.010803
        1.010801 1.010824 1.116910 2.002862 1.014028 3.000721 1.014589 1.010826 1.014111 1.012943 1.013750
        1.014203 1.012942 1.012945 1.001822 1.004605 1.002003 1.004614 1.004623 1.004628 1.001440 1.001432
        1.014582 1.004650 1.009397 3.000601 1.014027 1.116909 1.001776 1.116907 1.116908 1.001699 1.014113
        1.014581 1.012749 1.012280 1.012292 1.012275 2.001955 1.014335 1.001653
    """,
    "kinh-te": """
        1.001266 2.000591 2.000535 2.000575 1.115377 2.001474 3.000600 3.000598 1.001570 1.009645 1.009759
        1.009646 2.000004 2.001428 2.000720 2.002043 1.001612 1.009748
    """,
    "xay-dung": """
        1.012896 1.000314 1.014159 1.000703 1.001751 1.002693 1.013061 1.013225 1.013229 1.013237 1.012906
        1.013274 1.013226 1.002856 1.002877 2.002288 1.013227 1.002063 2.001485 1.010919 2.000311 1.013239
        2.001659 1.004002 1.014632 2.000076 1.013066 1.012575
    """,
    "dat-dai": """
        1.115680 1.115578 2.001827 1.003650 1.004344 1.005319 1.115465 1.115557 1.115464 1.012783 1.004359
        2.001064 1.115577 1.013949 1.116366 1.115438 1.012812 1.013997 1.012818 1.115447 1.115148 1.012784
        1.115458 1.115591 1.115462 1.013947 1.011443 1.003681 1.115679 1.115683 1.115684 1.115678 1.115682
        1.115687 1.115690 1.115681 1.115685 1.115686 1.115689 1.115688 1.115692 1.115693 1.115651 1.115650
        1.115677 1.115652 1.115668 1.115670 1.115671 1.115667 1.115666 1.115694 1.116365 1.116358 1.012817
        1.012766 1.013977 1.013980 1.012756 1.012787 1.115849 1.115848 1.115811 1.115820 1.115841 1.115832
        1.115846 1.115835 1.115837 1.115840 1.116531 1.012790 1.115436 1.115476 1.115446 1.115585 1.012796
        1.013992 1.013831 1.115468 1.115470 1.115460 1.013833 1.011441 1.011442 1.013995 1.115443 1.115583
        1.013978 1.116360 1.012753 1.116356 1.115590 1.013962 1.012791 1.117088 1.014365 1.014366 1.014367
        1.012781
    """,
}

# Thủ tục cấu hình chưa ghi mã TTHC (dòng thống kê là `key:<key>`).
_KEYS: dict[str, str] = {
    "van-hoa-xa-hoi": """
        ho-tro-mai-tang thi-tuyen-cong-chuc-mot-cua-moha xet-tuyen-vien-chuc-lai-chau ho-tro-chi-phi-hoa-tang-quang-ngai
    """,
    "kinh-te": "thanh-lap-cong-ty-tnhh-hai-thanh-vien",
    "xay-dung": "cap-gcnkncm-cccm cap-gcn-so-nha-da-nang xac-nhan-ho-so-so-nha-da-nang",
    "dat-dai": """
        giao-thue-chuyen-muc-dich-dat-giao-rung-gia-han-tuyen-quang-vbdlis dinh-chinh-gcn-cap-lan-dau-sai-sot-tuyen-quang-ilis
        dang-ky-dat-dai-lan-dau-tuyen-quang-vbdlis dang-ky-dat-dai-lan-dau-tuyen-quang-ilis dang-ky-dat-dai-lan-dau
        giao-thue-dat-lao-cai giao-thue-chuyen-muc-dich-dat-quang-ngai xac-dinh-lai-dien-tich-dat-o-quang-ngai
        dinh-chinh-sai-sot-quang-ngai dang-ky-dat-dai-lan-dau-quang-ngai chuyen-muc-dich-su-dung-dat-quang-ninh-mien-nui-hai-dao
        cap-doi-gcn-da-nang giao-thue-chuyen-muc-dich-dat-da-nang tach-hop-thua-dat-da-nang dinh-chinh-gcn-da-cap-da-nang
        chuyen-muc-dich-su-dung-dat-da-nang dang-ky-dat-dai-lan-dau-da-nang
    """,
}

# Không phải thủ tục hành chính (bước hoàn thiện tài khoản cổng) → không thuộc loại nào.
UNCATEGORIZED_KEYS = frozenset({"dien-thong-tin-tai-khoan-bac-ninh"})


def _invert(groups: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for category, values in groups.items():
        for value in values.split():
            assert value not in out, f"{value} xếp hai loại"
            out[value] = category
    return out


BY_CODE = _invert(_CODES)
BY_KEY = _invert(_KEYS)


def category_of_row(row_key: str) -> str | None:
    """Loại của một dòng thống kê theo khoá gộp (`tthc:<mã>` / `key:<key>`)."""
    if row_key.startswith("tthc:"):
        return BY_CODE.get(row_key[5:])
    return BY_KEY.get(row_key[4:] if row_key.startswith("key:") else row_key)


def category_of_procedure(key: str, codes: list[str]) -> str | None:
    """Loại của một thủ tục trong danh mục: theo mã TTHC đầu tiên đã xếp loại, không có thì theo key."""
    return next((BY_CODE[c] for c in codes if c in BY_CODE), None) or BY_KEY.get(key)
