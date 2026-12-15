"""Màn chọn thủ tục handfree: 8 ô "hay dùng" + khóa thủ tục theo tỉnh (provinceOnly).

- _service_list_card gắn frequent/frequentOrder cho đúng 8 key cấu hình.
- public_list_for lọc thủ tục provinceOnly theo tỉnh account.
- _to_confirm_procedure chặn account khác tỉnh (choke point mọi lối chọn: bấm ô, gọi tên, detect).
- _HOAN_THIEN_THEO_TINH: 11 tỉnh theo dõi chỉ thấy + mở được thủ tục cột tỉnh ghi "Hoàn thiện phần mềm".
"""
from app.channels.handfree.chat import flow
from app.channels.handfree import procedure_registry as registry

_HANOI = {"auth_user": {"province_slug": "hanoi"},
          "location": {"province": "Thành phố Hà Nội", "ward": "Phường A"}}
_BACNINH = {"auth_user": {"province_slug": "bacninh"},
            "location": {"province": "Tỉnh Bắc Ninh", "ward": "Phường Song Liễu"}}


def test_card_gan_dung_8_o_hay_dung_theo_thu_tu():
    card = flow._service_list_card(_HANOI)
    freq = sorted((i for i in card["items"] if i.get("frequent")),
                  key=lambda x: x["frequentOrder"])
    assert [i["key"] for i in freq] == list(registry._HOME_FREQUENT_KEYS)
    non = [i for i in card["items"] if not i.get("frequent")]
    assert non and all("frequentOrder" not in i for i in non)



def test_extension_khai_supportsHomeFigma_thi_5_o_theo_figma():
    conv = {**_HANOI, "client_capabilities": {"supportsHomeFigma": True}}
    freq = sorted((i for i in flow._service_list_card(conv)["items"] if i.get("frequent")),
                  key=lambda x: x["frequentOrder"])
    assert [i["key"] for i in freq] == ["chung-thuc-ban-sao", "trich-luc-ks", "ket-hon",
                                        "xac-nhan-tinh-trang-hon-nhan", "khai-sinh-dang-ky"]


def test_public_list_for_khong_khoa_khi_thieu_tinh():
    # Account thiếu tỉnh → KHÔNG lọc theo tỉnh (tránh ẩn nhầm hết); chỉ bỏ thủ tục tạm ẩn (TAM_AN_KEYS).
    assert len(registry.public_list_for("")) == len(
        [p for p in registry.public_list() if not registry.is_tam_an(p["key"])])


def test_khoa_tinh_an_va_chan_goi_ten(monkeypatch):
    # Tạm khóa ket-hon về Bắc Ninh.
    proc = registry._BY_KEY["ket-hon"]
    monkeypatch.setitem(proc, "provinceOnly", ["bacninh"])

    # Account Hà Nội: không thấy trong card + bị chặn khi chọn.
    card = flow._service_list_card(_HANOI)
    assert not any(i["key"] == "ket-hon" for i in card["items"])
    conv = dict(_HANOI, state="greet")
    r = flow._to_confirm_procedure(conv, "ket-hon")
    assert "Bắc Ninh" in r.display_md
    assert conv.get("procedure_key") is None
    assert conv["state"] == "greet"

    # Account Bắc Ninh: thấy + mở được.
    assert any(i["key"] == "ket-hon" for i in flow._service_list_card(_BACNINH)["items"])
    conv2 = dict(_BACNINH, state="greet")
    flow._to_confirm_procedure(conv2, "ket-hon")
    assert conv2["procedure_key"] == "ket-hon"
    assert conv2["state"] == "confirm_procedure"


# ── Lọc theo bảng "Hoàn thiện phần mềm" (_HOAN_THIEN_THEO_TINH, bảng theo dõi 10/11/2026) ──

def _account(slug: str) -> dict:
    return {"auth_user": {"province_slug": slug}, "location": {}}


def _card_keys(slug: str) -> set[str]:
    return {i["key"] for i in flow._service_list_card(_account(slug))["items"]}


def test_moi_thu_tuc_tro_ly_deu_co_dong_trong_bang_hoan_thien():
    # Thủ tục mới đưa lên trợ lý mà quên thêm dòng → ẩn im lặng ở cả 11 tỉnh theo dõi.
    missing = [p["key"] for p in registry.PROCEDURES if p["key"] not in registry._HOAN_THIEN_THEO_TINH]
    assert not missing, "thiếu dòng trong _HOAN_THIEN_THEO_TINH: " + ", ".join(missing)


def test_so_thu_tuc_moi_tinh_dung_bang_hoan_thien():
    counts = {slug: len(_card_keys(slug)) for slug in registry._TINH_THEO_DOI}
    assert counts == {
        # Bảng thu-tuc-20261111-0856.xlsx (khớp Excel 100%, không còn ghi đè tay). 12/11 người dùng mở thêm cấp lại
        # GCN bị mất Bắc Ninh 1.115465 (STT 50) cho Bắc Ninh, đính chính GCN Khánh Hòa 1.012790 (STT 103) cho Khánh Hòa.
        # 12/11: +1 mọi tỉnh khai-sinh-nuoc-ngoai (_TAT_CA); Lâm Đồng +2 bản riêng 1.116360 / 1.116356;
        # +1 mọi tỉnh thẻ HDV quốc tế 1.004628 (người dùng mở lại toàn quốc); Lâm Đồng +1 bản riêng 1.116366.
        # Bắc Ninh +1 bản riêng 1.011442 (đăng ký thay đổi BPBĐ, chưa có trong bảng — tạm mở Bắc Ninh).
        # 16/11: +2 mọi tỉnh Bộ Công an thong-bao-luu-tru (2.001159) + dang-ky-thuong-tru (1.004222) (_TAT_CA).
        # 16/11: +1 mọi tỉnh Bộ Công an cap-doi-the-can-cuoc (2.001195) (_TAT_CA, người dùng: toàn quốc).
        # 16/11: +1 mọi tỉnh Bộ Công an cap-the-can-cuoc-duoi-14-tuoi (1.012549 / 1.014062) (_TAT_CA).
        # 16/11: +1 mọi tỉnh dang-ky-xe-lan-dau-san-xuat-lap-rap-trong-nuoc (1.012575) (_TAT_CA, mặc định toàn quốc).
        # 16/11: Lào Cai -1 tro-cap-xa-hoi-hang-thang (1.001776), người dùng ẩn cho Cam Đường.
        # 16/11: +1 mọi tỉnh Bộ Công an cap-lai-the-can-cuoc (2.001194) (_TAT_CA, mặc định toàn quốc).
        # 16/11: +1 mọi tỉnh Bộ Công an cap-the-can-cuoc-tu-du-14-tuoi (2.000200 / 1.014061) (_TAT_CA, mặc định).
        # 16/11: +1 mọi tỉnh Bộ Công an dieu-chinh-thong-tin-ve-cu-tru (1.010039) (_TAT_CA, mặc định toàn quốc).
        # 16/11: +1 mọi tỉnh Bộ Công an xac-nhan-thong-tin-ve-cu-tru (1.010041) (_TAT_CA, mặc định toàn quốc).
        # 18/11: +1 mọi tỉnh tư pháp dang-ky-hoat-dong-trung-tam-tu-van-phap-luat (1.000627) (_TAT_CA, mặc định).
        # 18/11: +1 mọi tỉnh tư pháp dang-ky-hanh-nghe-luat-su-voi-tu-cach-ca-nhan (1.002153) (_TAT_CA, mặc định).
        # 18/11: +1 mọi tỉnh Bộ Y tế cap-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te (1.014076) (_TAT_CA, mặc định).
        # 18/11: +1 mọi tỉnh Bộ Công an dang-ky-mau-con-dau (2.001428) (_TAT_CA, mặc định toàn quốc).
        # 18/11: +1 mọi tỉnh Bộ Công an cap-ho-chieu-pho-thong-o-trong-nuoc (1.001456) (_TAT_CA, mặc định toàn quốc).
        # 18/11: +1 mọi tỉnh Bộ Công an cap-thi-thuc-cho-nguoi-nuoc-ngoai-tai-viet-nam (1.001194) (_TAT_CA, mặc định).
        # 19/11: +1 mọi tỉnh Bộ Công an cap-the-tam-tru-cho-nguoi-nuoc-ngoai-tai-viet-nam (1.003460) (_TAT_CA, mặc định).
        # 19/11: +1 mọi tỉnh Bộ Nội vụ cong-nhan-che-do-khang-chien-nhiem-chat-doc-hoa-hoc (1.010816) (_TAT_CA,
        # người dùng: toàn quốc).
        # 19/11: +1 mọi tỉnh Bộ Xây dựng cap-giay-phep-lien-van-viet-lao-campuchia (1.002877) (_TAT_CA, mặc định).
        # 19/11: +1 riêng Lâm Đồng tinh-tien-su-dung-dat-nd-50-2026-lam-dong (1.115148) (provinceOnly lamdong).
        # 19/11: +1 mọi tỉnh Bộ Công an trinh-bao-mat-ho-chieu-pho-thong-cap-xa (1.010386) (_TAT_CA, mặc định).
        # 20/11: +1 mọi tỉnh Bộ Công an trinh-bao-mat-ho-chieu-pho-thong-cap-tinh (1.001445) (_TAT_CA, mặc định).
        # 20/11: +1 mọi tỉnh Bộ Công an tach-ho (1.010038) (_TAT_CA, mặc định toàn quốc).
        # 20/11: +1 mọi tỉnh Bộ Công an xoa-dang-ky-tam-tru (1.010028) (_TAT_CA, mặc định toàn quốc).
        # 20/11: +1 mọi tỉnh Bộ Công an dang-ky-xe-lan-dau-nhap-khau (1.013066) (_TAT_CA, mặc định toàn quốc).
        # 20/11: +1 mọi tỉnh Bộ Công an dang-ky-sang-ten-di-chuyen-xe-cap-tinh (2.000076) (_TAT_CA, mặc định toàn quốc).
        # 20/11: +1 mọi tỉnh Bộ Công an thu-hoi-chung-nhan-dang-ky-bien-so-xe-cap-tinh (2.001485) (_TAT_CA, mặc định).
        # 20/11: +2 mọi tỉnh Bộ Công an thu-hoi-chung-nhan-dang-ky-bien-so-xe-cap-xa (1.010919), …-tai-cuc (2.000311) (_TAT_CA, mặc định).
        # 21/11: +1 Bắc Ninh dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-bac-ninh (1.115460, {"bacninh"}).
        # 24/11: +1 mọi tỉnh Bộ Công an xoa-dang-ky-thuong-tru (1.003197) (_TAT_CA, mặc định toàn quốc).
        # 24/11: +1 mọi tỉnh tư pháp khai-tu-nuoc-ngoai (1.001766) (_TAT_CA, mặc định toàn quốc).
        # 24/11: +1 mọi tỉnh tư pháp khai-tu-luu-dong (1.000419) (_TAT_CA, mặc định toàn quốc).
        # 24/11: +1 Bắc Ninh xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-bac-ninh (1.115462, {"bacninh"}).
        # 24/11: +1 mọi tỉnh Bộ Xây dựng cap-giay-phep-thi-cong-cong-trinh-tren-duong-bo-dang-khai-thac (1.013061) (_TAT_CA, mặc định toàn quốc).
        # 24/11: +1 mọi tỉnh Bộ Công an cap-phieu-ly-lich-tu-phap-cong-an-cap-tinh (3.000333) (_TAT_CA, mặc định toàn quốc).
        # 25/11: +1 Lai Châu to-chuc-kinh-te-nhan-chuyen-nhuong-qsdd-du-an-lai-chau (1.115591, provinceOnly laichau).
        # 26/11: +1 mọi tỉnh Bộ Nội vụ giai-quyet-che-do-mai-tang-cuu-chien-binh-2002307 (2.002307) (_TAT_CA, mặc định).
        # 26/11: +6 Ninh Bình đất đai *-ninh-binh (1.013978, 1.013949, 1.012783, 1.013831, 1.012790, 1.012796, {"ninhbinh"}).
        # 27/11: +1 mọi tỉnh dang-ky-thanh-lap-ho-kinh-doanh (1.001612, bản Cổng DVC quốc gia) (_TAT_CA, mặc định toàn quốc).
        # 27/11: +1 Ninh Bình tach-thua-hop-thua-dat-ninh-binh (1.012784, {"ninhbinh"}).
        # 27/11: +3 Lai Châu dinh-chinh-sai-sot (1.115585), dang-ky-dat-dai-tai-san-lan-dau-nguoi-o-nuoc-ngoai (1.115583),
        # ho-tro-mai-tang-dan-toc-thieu-so-lai-chau (2.002862) (provinceOnly laichau).
        # 29/11: +1 mọi tỉnh Bộ Nội vụ cap-giay-xac-nhan-than-nhan-nguoi-co-cong (1.010833) (_TAT_CA, mặc định toàn quốc).
        # 30/11: +1 mọi tỉnh Bộ Nội vụ giai-quyet-che-do-tro-cap-uu-dai-than-nhan-liet-si (1.010801) (_TAT_CA, mặc định).
        # 01/12: +1 mọi tỉnh tư pháp cap-ban-sao-chung-thuc-tu-ban-chinh-hop-dong-giao-dich (2.000942) (_TAT_CA, mặc định).
        # 02/12: -1 mọi tỉnh dang-ky-thanh-lap-ho-kinh-doanh (1.001612) TẠM ẨN (core_registry.TAM_AN_KEYS).
        # 02/12: +1 mọi tỉnh Bộ Y tế tham-dinh-danh-gia-thuc-hanh-tot-co-so-phan-phoi-thuoc (1.014203) (_TAT_CA, mặc định).
        # 02/12: +1 mọi tỉnh Bộ Xây dựng cap-moi-chung-chi-hanh-nghe-xay-dung (1.013237) (_TAT_CA, mở toàn quốc).
        # 08/12: +1 mọi tỉnh tư pháp thay-doi-cai-chinh-ho-tich-nuoc-ngoai (2.000748) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 mọi tỉnh Bộ Nội vụ giai-quyet-che-do-ho-tro-theo-hoc-dai-hoc (1.010821) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 Lai Châu thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-cap-lai-lai-chau (1.115586, provinceOnly laichau).
        # 08/12: +1 mọi tỉnh Bộ VHTTDL cap-giay-phep-ban-tin (1.009374) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 mọi tỉnh Bộ VHTTDL cong-nhan-hang-co-so-luu-tru-du-lich (1.004594) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 mọi tỉnh Bộ VHTTDL cong-nhan-diem-du-lich (1.004528) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 mọi tỉnh Bộ VHTTDL cap-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop (2.001098) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 mọi tỉnh Bộ VHTTDL sua-doi-bo-sung-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop (1.005452) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 mọi tỉnh Bộ Y tế cap-lai-chung-chi-hanh-nghe-duoc (1.014100) (_TAT_CA, mặc định toàn quốc).
        # 10/12: +1 mọi tỉnh Bộ VHTTDL chap-thuan-thay-doi-noi-dung-giay-phep-xuat-ban-ban-tin (1.009386) (_TAT_CA, mặc định toàn quốc).
        # 10/12: +1 mọi tỉnh Bộ VHTTDL dang-cai-to-chuc-giai-thi-dau-vo-dich-tung-mon-the-thao-cap-tinh (1.001782) (_TAT_CA).
        # 11/12: +1 mọi tỉnh Bộ VHTTDL cap-giay-chung-nhan-du-dieu-kien-kinh-doanh-hoat-dong-the-thao (1.002396) (_TAT_CA).
        # 11/12: +1 mọi tỉnh Bộ Nội vụ giai-quyet-che-do-mai-tang-thanh-nien-xung-phong-thoi-ky-chong-phap (2.002308) (_TAT_CA).
        # 11/12: +1 mọi tỉnh Bộ Công Thương cap-lai-giay-phep-khai-thac-khoang-san (1.116659) (_TAT_CA).
        # 11/12: +1 Bắc Ninh tinh-tien-su-dung-dat-nd-50-2026-bac-ninh (1.115148, {"bacninh"}).
        # 14/12: +3 mọi tỉnh cổng ĐKKD thành lập công ty TNHH 1TV (2.001583) / TNHH 2TV / cổ phần (2.002043) (_TAT_CA).
        # 14/12: +1 mọi tỉnh tư pháp nhap-quoc-tich-viet-nam-o-trong-nuoc (2.002039) (_TAT_CA, mặc định toàn quốc).
        # 14/12: +1 mọi tỉnh tư pháp dang-ky-giam-sat-viec-giam-ho (3.000323) (_TAT_CA, mặc định toàn quốc).
        # 14/12: +1 Bắc Ninh dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-bac-ninh (1.115474, {"bacninh"}).
        # 14/12: +1 mọi tỉnh Bộ Xây dựng dang-ky-phuong-tien-lan-dau-chua-khai-thac (1.004088) (_TAT_CA, mặc định).
        # 15/12: +1 mọi tỉnh trừ Đà Nẵng cap-chung-chi-hanh-nghe-duoc (1.014092) mở toàn quốc (trước chỉ danang).
        "laichau": 186, "bacninh": 191, "lamdong": 175, "danang": 177, "quangninh": 182, "ninhbinh": 178,
        # 24/11: +1 Khánh Hòa tinh-tien-su-dung-dat-nd-50-2026-khanh-hoa (1.115148, {"khanhhoa"}).
        # 25/11: +1 Khánh Hòa dinh-chinh-gcn-cap-lan-dau-sai-sot-khanh-hoa (1.012796, {"khanhhoa"}).
        # 27/11: +1 Khánh Hòa xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-khanh-hoa (1.013314, {"khanhhoa"}).
        # 29/11: +1 Quảng Trị giao-thue-chuyen-muc-dich-dat-quang-tri (1.013949, {"quangtri"}).
        # 29/11: +1 Quảng Trị dang-ky-dat-dai-lan-dau-quang-tri (1.013978, {"quangtri"}).
        # 29/11: +1 Quảng Trị tinh-tien-su-dung-dat-nd-50-2026-quang-tri (1.115148, {"quangtri"}).
        # 29/11: +1 Quảng Trị dinh-chinh-gcn-cap-lan-dau-sai-sot-quang-tri (1.012796, {"quangtri"}).
        # 29/11: +1 Quảng Trị xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-quang-tri (1.013314, {"quangtri"}).
        # 29/11: +1 Quảng Trị dang-ky-dat-dai-lan-dau-to-chuc-quang-tri (1.012753, {"quangtri"}).
        # 29/11: +1 Quảng Trị thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-quang-tri (1.012818, {"quangtri"}).
        # 29/11: +1 Quảng Trị dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri (1.013831, {"quangtri"}).
        # 29/11: +1 Quảng Trị xoa-dang-ky-bien-phap-bao-dam-quang-tri (1.011443, {"quangtri"}).
        # 29/11: +1 Quảng Trị dang-ky-bien-phap-bao-dam-quang-tri (1.011441, {"quangtri"}).
        # 30/11: +1 Quảng Trị xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-quang-tri (1.013947, {"quangtri"}).
        # 30/11: +1 Quảng Trị dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-quang-tri (1.013833, {"quangtri"}).
        # 30/11: +1 Quảng Trị tach-thua-hop-thua-dat-quang-tri (1.012784, {"quangtri"}).
        # 30/11: +1 mọi tỉnh Bộ Nội vụ giai-quyet-che-do-tro-cap-uu-dai-than-nhan-liet-si (1.010801) (_TAT_CA).
        # 01/12: +1 mọi tỉnh tư pháp cap-ban-sao-chung-thuc-tu-ban-chinh-hop-dong-giao-dich (2.000942) (_TAT_CA).
        # 01/12: +1 Quảng Trị cap-doi-gcn-quyen-su-dung-dat-quang-tri (1.012783, {"quangtri"}).
        # 01/12: +1 Quảng Trị dinh-chinh-gcn-da-cap-quang-tri (1.012790, {"quangtri"}).
        # 01/12: +1 Quảng Trị dang-ky-bien-dong-chuyen-muc-dich-sdd-khong-xin-phep-quang-tri (1.013992, {"quangtri"}).
        # 01/12: +1 Quảng Trị dang-ky-thay-doi-bien-phap-bao-dam-quang-tri (1.011442, {"quangtri"}).
        # 01/12: +1 Khánh Hòa dang-ky-bien-phap-bao-dam-khanh-hoa (1.011441, {"khanhhoa"}).
        # 01/12: +1 Khánh Hòa xoa-dang-ky-bien-phap-bao-dam-khanh-hoa (1.011443, {"khanhhoa"}).
        # 01/12: +1 Quảng Trị dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-quang-tri (1.013995, {"quangtri"}).
        # 01/12: +1 mọi tỉnh Bộ Xây dựng cap-giay-phep-kinh-doanh-van-tai-bang-xe-o-to (1.000703) (_TAT_CA, mặc định).
        # 02/12: -1 mọi tỉnh dang-ky-thanh-lap-ho-kinh-doanh (1.001612) TẠM ẨN (core_registry.TAM_AN_KEYS).
        # 02/12: +1 Khánh Hòa dang-ky-thay-doi-bien-phap-bao-dam-khanh-hoa (1.011442, {"khanhhoa"}).
        # 02/12: +1 mọi tỉnh Bộ Y tế tham-dinh-danh-gia-thuc-hanh-tot-co-so-phan-phoi-thuoc (1.014203) (_TAT_CA, mặc định).
        # 02/12: +1 mọi tỉnh Bộ Xây dựng cap-moi-chung-chi-hanh-nghe-xay-dung (1.013237) (_TAT_CA, mở toàn quốc).
        # 03/12: +1 Quảng Trị giao-dat-o-khong-dau-gia-quang-tri (1.013962, {"quangtri"}).
        # 03/12: +1 Quảng Trị thu-hoi-gcn-da-cap-khong-dung-quy-dinh-quang-tri (1.012791, {"quangtri"}).
        # 03/12: +1 Khánh Hòa tach-thua-hop-thua-dat-khanh-hoa (1.012784, {"khanhhoa"}).
        # 05/12: +1 Quảng Trị chap-thuan-chu-truong-dau-tu-ubnd-tinh-quang-tri (1.009645, {"quangtri"}).
        # 05/12: +1 Quảng Trị dang-ky-cap-gcn-dien-tich-tang-them-thay-doi-ranh-gioi-quang-tri (1.012781, {"quangtri"}).
        # 05/12: +1 Quảng Trị dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-quang-tri (1.013980, {"quangtri"}).
        # 05/12: +1 Quảng Trị cap-doi-gcn-va-dang-ky-tai-san-gan-lien-thua-dat-quang-tri (1.014367, {"quangtri"}).
        # 05/12: +1 Quảng Trị cap-doi-gcn-va-dang-ky-bien-dong-doi-ten-quang-tri (1.014366, {"quangtri"}).
        # 05/12: +1 Quảng Trị tach-thua-hop-thua-dong-thoi-chuyen-quyen-su-dung-dat-quang-tri (1.014365, {"quangtri"}).
        # 07/12: +1 Quảng Trị dieu-chinh-du-an-dau-tu-bql-quang-tri (1.009759, {"quangtri"}).
        # 07/12: +1 Quảng Trị chap-thuan-dieu-chinh-chu-truong-dau-tu-ubnd-tinh-quang-tri (1.009646, {"quangtri"}).
        # 07/12: +1 Quảng Trị chap-thuan-chu-truong-dau-tu-bql-quang-tri (1.009748, {"quangtri"}).
        # 08/12: +1 Quảng Trị cap-doi-gcn-do-dac-lai-quang-tri (1.117058, {"quangtri"}).
        # 08/12: +1 mọi tỉnh Bộ Nội vụ giai-quyet-che-do-ho-tro-theo-hoc-dai-hoc (1.010821) (_TAT_CA).
        # 08/12: +1 mọi tỉnh Bộ VHTTDL cap-giay-phep-ban-tin (1.009374) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 mọi tỉnh Bộ VHTTDL cong-nhan-hang-co-so-luu-tru-du-lich (1.004594) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 mọi tỉnh Bộ VHTTDL cong-nhan-diem-du-lich (1.004528) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 mọi tỉnh Bộ VHTTDL cap-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop (2.001098) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 mọi tỉnh Bộ VHTTDL sua-doi-bo-sung-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop (1.005452) (_TAT_CA, mặc định toàn quốc).
        # 08/12: +1 mọi tỉnh Bộ Y tế cap-lai-chung-chi-hanh-nghe-duoc (1.014100) (_TAT_CA, mặc định toàn quốc).
        # 10/12: +1 mọi tỉnh Bộ VHTTDL chap-thuan-thay-doi-noi-dung-giay-phep-xuat-ban-ban-tin (1.009386) (_TAT_CA, mặc định toàn quốc).
        # 10/12: +1 mọi tỉnh Bộ VHTTDL dang-cai-to-chuc-giai-thi-dau-vo-dich-tung-mon-the-thao-cap-tinh (1.001782) (_TAT_CA).
        # 11/12: +1 mọi tỉnh Bộ VHTTDL cap-giay-chung-nhan-du-dieu-kien-kinh-doanh-hoat-dong-the-thao (1.002396) (_TAT_CA).
        # 11/12: +1 mọi tỉnh Bộ Nội vụ giai-quyet-che-do-mai-tang-thanh-nien-xung-phong-thoi-ky-chong-phap (2.002308) (_TAT_CA).
        # 14/12: +3 mọi tỉnh cổng ĐKKD thành lập công ty TNHH 1TV (2.001583) / TNHH 2TV / cổ phần (2.002043) (_TAT_CA).
        # 14/12: +1 mọi tỉnh tư pháp nhap-quoc-tich-viet-nam-o-trong-nuoc (2.002039) (_TAT_CA, mặc định toàn quốc).
        # 14/12: +1 mọi tỉnh tư pháp dang-ky-giam-sat-viec-giam-ho (3.000323) (_TAT_CA, mặc định toàn quốc).
        # 14/12: +1 mọi tỉnh Bộ Xây dựng dang-ky-phuong-tien-lan-dau-chua-khai-thac (1.004088) (_TAT_CA, mặc định).
        # 15/12: +1 mọi tỉnh trừ Đà Nẵng cap-chung-chi-hanh-nghe-duoc (1.014092) mở toàn quốc (trước chỉ danang).
        "quangngai": 172, "laocai": 170, "quangtri": 202, "khanhhoa": 184, "tuyenquang": 172,
    }


def test_tinh_chi_thay_thu_tuc_da_hoan_thien():
    kh = _card_keys("khanhhoa")
    assert "dang-ky-dat-dai-lan-dau-khanh-hoa" in kh          # STT 44: Khánh Hòa hoàn thiện
    assert "cap-doi-gcn-khanh-hoa" in kh                       # STT 93: Khánh Hòa hoàn thiện (bảng 11:55)
    assert "khai-tu-lien-thong" in kh                          # STT 110: Khánh Hòa hoàn thiện (bảng 11/11)
    assert "khai-tu-lien-thong" in _card_keys("tuyenquang")    # STT 110: Tuyên Quang hoàn thiện (bảng 11/11)
    assert "dinh-chinh-gcn-da-cap-khanh-hoa" in kh             # STT 103: 12/11 người dùng mở cho Khánh Hòa
    assert "dinh-chinh-gcn-cap-lan-dau-sai-sot-khanh-hoa" in kh  # 25/11: 1.012796 bản Khánh Hòa
    assert "dinh-chinh-gcn-cap-lan-dau-sai-sot-khanh-hoa" not in _card_keys("tuyenquang")
    assert "cap-lai-giay-chung-nhan-do-bi-mat-bac-ninh" in _card_keys("bacninh")  # STT 50: 12/11 mở cho Bắc Ninh
    assert "cap-gcn-dang-ky-tau-ca" not in kh                  # STT 118: Khánh Hòa chưa cập nhật
    assert "cap-phep-long-duong-via-he" in _card_keys("danang")  # STT 138: chỉ Đà Nẵng
    assert "cap-phep-long-duong-via-he" not in _card_keys("laichau")
    assert "cap-gcn-dang-ky-tau-ca" not in _card_keys("bacninh")  # STT 118: Bắc Ninh Pending
    assert "tro-cap-xa-hoi-hang-thang" not in _card_keys("laocai")  # 16/11: ẩn 1.001776 cho Cam Đường
    assert "tro-cap-xa-hoi-hang-thang" in _card_keys("bacninh")
    assert "hoa-giai-tranh-chap-dat-dai" in _card_keys("lamdong")  # STT 231
    # 1.004628: vắng bảng 11/11, 12/11 người dùng mở lại cả 11 tỉnh.
    assert all("cap-the-huong-dan-vien-du-lich-quoc-te" in _card_keys(s) for s in registry._TINH_THEO_DOI)
    # 12/11: 1.116360 + 1.116356 bản Lâm Đồng mở riêng cho Lâm Đồng.
    for key in ("dang-ky-dat-dai-lan-dau-lam-dong", "dang-ky-dien-tich-tang-them-lam-dong",
                "giao-thue-dat-giao-rung-gia-han-su-dung-dat", "tinh-tien-su-dung-dat-nd-50-2026-lam-dong"):
        assert key in _card_keys("lamdong") and key not in _card_keys("khanhhoa"), key
    # 24/11: 1.115148 bản Khánh Hòa chỉ mở cho Khánh Hòa.
    assert "tinh-tien-su-dung-dat-nd-50-2026-khanh-hoa" in kh
    assert "tinh-tien-su-dung-dat-nd-50-2026-khanh-hoa" not in _card_keys("lamdong")
    # 27/11: 1.013314 bản Khánh Hòa chỉ mở cho Khánh Hòa; bản chung (form Quảng Ngãi) vẫn chỉ Quảng Ngãi.
    assert "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-khanh-hoa" in kh
    assert "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-khanh-hoa" not in _card_keys("quangngai")
    assert "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru" not in kh
    # 1.013997: STT 230, cả 11 tỉnh
    assert all("ho-tro-co-so-san-xuat-thiet-hai-dich-benh-dong-vat" in _card_keys(s) for s in registry._TINH_THEO_DOI)
    # Bảng không mở khóa provinceOnly: bản Bắc Ninh ghi _TAT_CA vẫn không lọt sang tỉnh khác.
    assert "tach-hop-thua-dat-bac-ninh" in _card_keys("bacninh")
    assert "tach-hop-thua-dat-bac-ninh" not in _card_keys("laichau")


def test_tinh_ngoai_bang_theo_doi_khong_loc_them():
    keys = _card_keys("gialai")
    assert {"hoa-giai-tranh-chap-dat-dai", "khai-tu-lien-thong", "cap-phep-long-duong-via-he"} <= keys
    # Tỉnh ngoài bảng theo dõi: chỉ lọc provinceOnly + thủ tục tạm ẩn (TAM_AN_KEYS), không lọc gì thêm.
    expected = [p["key"] for p in registry.public_list()
                if registry.is_allowed_in_province(p, "gialai") and not registry.is_tam_an(p["key"])]
    assert [p["key"] for p in registry.public_list_for("gialai")] == expected


def test_agent_chon_thu_tuc_chi_thay_thu_tuc_da_hoan_thien():
    from app.channels.handfree.chat.procedure_picker.agent import procedures_for
    keys = {p["key"] for p in procedures_for("khanhhoa")}
    assert "cap-gcn-dang-ky-tau-ca" not in keys and "dang-ky-dat-dai-lan-dau-khanh-hoa" in keys


def test_chon_thu_tuc_tinh_chua_hoan_thien_bi_chan():
    # Detect trang / gọi tên thủ tục chưa hoàn thiện ở tỉnh tài khoản → không mở, mời chọn thủ tục khác.
    conv = dict(_account("khanhhoa"), state="greet")
    r = flow._to_confirm_procedure(conv, "cap-gcn-dang-ky-tau-ca")
    assert "chưa làm được" in r.display_md and "Khánh Hòa" in r.display_md
    assert conv.get("procedure_key") is None and conv["state"] == "greet"
    assert [c.get("kind") for c in r.cards] == [flow._service_list_card(conv).get("kind")]

    conv2 = dict(_account("khanhhoa"), state="greet")
    flow._to_confirm_procedure(conv2, "dang-ky-dat-dai-lan-dau-khanh-hoa")
    assert conv2["procedure_key"] == "dang-ky-dat-dai-lan-dau-khanh-hoa"


def test_supportsHomeFigma_kem_ten_icon_vuesax_theo_figma_ban_cu_khong_co():
    conv = {**_HANOI, "client_capabilities": {"supportsHomeFigma": True}}
    icons = {i["key"]: i["iconVx"] for i in flow._service_list_card(conv)["items"] if i.get("iconVx")}
    assert icons == {"chung-thuc-ban-sao": "shield-security", "trich-luc-ks": "document-copy", "ket-hon": "lovely",
                     "xac-nhan-tinh-trang-hon-nhan": "profile-tick", "khai-sinh-dang-ky": "profile-add",
                     "khai-sinh-dang-ky-lai": "user-edit", "dang-ky-kinh-doanh": "shop"}
    # dang-ky-thanh-lap-ho-kinh-doanh vẫn khai iconVx "shop" nhưng đang TẠM ẨN (TAM_AN_KEYS) nên không lên danh sách.
    assert all("iconVx" not in i for i in flow._service_list_card(_HANOI)["items"])
