from app.pipelines._shared import area_remap


def test_numeric_house_token_is_not_remapped_to_commune(monkeypatch):
    monkeypatch.setitem(
        area_remap._REMAP,
        ("lam dong", "1"),
        {"tinh": "Lâm Đồng", "xa": "Phường 1 Bảo Lộc"},
    )

    result = area_remap.remap_area({
        "quocGia": "Việt Nam",
        "tinh": "Lâm Đồng",
        "xa": "Phường Xuân Hương",
        "diaChi": "Cò/1 Đồng Tâm",
    })

    assert result == {
        "quocGia": "Việt Nam",
        "tinh": "Lâm Đồng",
        "xa": "Phường Xuân Hương",
        "diaChi": "Cò/1 Đồng Tâm",
    }


def test_explicit_commune_number_still_remaps(monkeypatch):
    monkeypatch.setitem(
        area_remap._REMAP,
        ("lam dong", "1"),
        {"tinh": "Lâm Đồng", "xa": "Phường 1 Bảo Lộc"},
    )

    result = area_remap.remap_area({
        "quocGia": "Việt Nam",
        "tinh": "Lâm Đồng",
        "xa": "Phường 1",
        "diaChi": "Đồng Tâm",
    })

    assert result["xa"] == "Phường 1 Bảo Lộc"
    assert result["diaChi"] == "Đồng Tâm"


def test_explicit_commune_does_not_scan_street_name(monkeypatch):
    monkeypatch.setitem(
        area_remap._REMAP,
        ("lam dong", "bui thi xuan"),
        {"tinh": "Lâm Đồng", "xa": "Phường Lang Biang - Đà Lạt"},
    )

    result = area_remap.remap_area({
        "quocGia": "Việt Nam",
        "tinh": "Lâm Đồng",
        "xa": "Phường Xuân Hương - Đà Lạt",
        "diaChi": "216 Bùi Thị Xuân",
    })

    assert result == {
        "quocGia": "Việt Nam",
        "tinh": "Lâm Đồng",
        "xa": "Phường Xuân Hương - Đà Lạt",
        "diaChi": "216 Bùi Thị Xuân",
    }


def _ha_noi(xa, dia_chi="Số 1 ngõ 2", **kwargs):
    return area_remap.remap_area({"quocGia": "Việt Nam", "tinh": "Hà Nội", "xa": xa, "diaChi": dia_chi}, **kwargs)


def test_ha_noi_split_ward_uses_remaining_part_destination():
    # NQ 1656: Phú La một phần vào Dương Nội, phần còn lại vào Kiến Hưng.
    assert _ha_noi("Phú La")["xa"] == "Phường Kiến Hưng"
    assert _ha_noi("Phường Phú La")["xa"] == "Phường Kiến Hưng"
    assert _ha_noi("Hà Cầu")["xa"] == "Phường Kiến Hưng"


def test_xa_chia_hai_noi_tinh_ghi_kem_thanh_pho():
    # Tỉnh ghi "Thành phố/TP ..." vẫn phải tra được đơn vị cũ có cờ "chinh".
    assert area_remap.remap_area({"tinh": "Thành phố Hà Nội", "xa": "Phường Phú La"})["xa"] == "Phường Kiến Hưng"
    assert area_remap.remap_area({"tinh": "TP Hà Nội", "xa": "Phú La"})["xa"] == "Phường Kiến Hưng"


def test_da_nang_hoa_lien_phan_con_lai_ve_lien_chieu():
    # NQ 1659 khoản 9-10: Hải Vân nhận một phần xã Hòa Liên, Liên Chiểu nhận phần còn lại.
    for tinh in ("Đà Nẵng", "Thành phố Đà Nẵng", "TP Đà Nẵng"):
        for xa in ("Hòa Liên", "Xã Hòa Liên"):
            assert area_remap.remap_area({"tinh": tinh, "xa": xa})["xa"] == "Phường Liên Chiểu", (tinh, xa)
    assert area_remap.remap_area({"tinh": "Đà Nẵng", "xa": "Hòa Hiệp Bắc"})["xa"] == "Phường Hải Vân"


def test_ha_noi_same_fold_key_units_resolve_by_label_and_accent():
    assert _ha_noi("Phường Vạn Phúc")["xa"] == "Phường Hà Đông"
    assert _ha_noi("Xã Vạn Phúc")["xa"] == "Xã Nam Phù"
    assert _ha_noi("Xã Vân Phúc")["xa"] == "Xã Phúc Lộc"
    assert _ha_noi("Xã Quang Trung")["xa"] == "Xã Kiều Phú"


def test_ha_noi_ward_in_two_districts_needs_district():
    assert _ha_noi("Quang Trung")["xa"] == ""
    assert _ha_noi("Quang Trung", huyen_hint="Hà Đông")["xa"] == "Phường Kiến Hưng"
    assert _ha_noi("Quang Trung", dia_chi="Số 1, quận Đống Đa")["xa"] == "Phường Kim Liên"


def test_ha_noi_ward_split_three_ways_is_not_guessed():
    assert _ha_noi("Phường Nhân Chính")["xa"] == "Phường Nhân Chính"


def test_ha_noi_bare_current_name_is_not_taken_as_old_ward():
    # "Phường Thanh Trì" (Hoàng Mai cũ) đi Vĩnh Hưng, nhưng tên trần là xã Thanh Trì hiện hành.
    assert _ha_noi("Thanh Trì")["xa"] == "Xã Thanh Trì"
    assert _ha_noi("Phường Thanh Trì")["xa"] == "Phường Vĩnh Hưng"


def test_commune_name_starting_like_village_is_kept():
    assert _ha_noi("Sóc Sơn") == {"quocGia": "Việt Nam", "tinh": "Hà Nội", "xa": "Xã Sóc Sơn", "diaChi": "Số 1 ngõ 2"}
    assert _ha_noi("Xã Tô Hiệu")["xa"] == "Xã Phú Xuyên"
    assert _ha_noi("Tổ 3", dia_chi="") == {"quocGia": "Việt Nam", "tinh": "Hà Nội", "xa": "", "diaChi": "Tổ 3"}


def test_ward_in_old_district_tra_bang_3_khoa():
    assert area_remap.ward_in_old_district("Lâm Đồng", "Phường 2", "Bảo Lộc")
    assert area_remap.ward_in_old_district("Lâm Đồng", "2", "TP Bảo Lộc")
    assert not area_remap.ward_in_old_district("Bắc Ninh", "Vân Sơn", "Lục Nam")
    assert not area_remap.ward_in_old_district("Lâm Đồng", "Phường 2", "")


def test_thon_in_ward_tra_danh_muc_thon_cua_xa_hien_hanh():
    assert area_remap.thon_in_ward("Bắc Ninh", "Phường Lục Nam", "Vân Sơn")
    assert area_remap.thon_in_ward("Bắc Ninh", "Phường Lục Nam", "Thôn Vân Sơn")
    # Tên thôn cũ đã gộp cũng tính.
    assert area_remap.thon_in_ward("Bắc Ninh", "Phường Lục Nam", "Kẻn")
    # Trùng tên xã cũ nhập vào xã đó, hoặc chính tên xã: không tính là thôn.
    assert not area_remap.thon_in_ward("Bắc Ninh", "Phường Lục Nam", "Cương Sơn")
    assert not area_remap.thon_in_ward("Bắc Ninh", "Phường Lục Nam", "Lục Nam")
    assert not area_remap.thon_in_ward("Bắc Ninh", "Phường Lục Nam", "Không Có Thôn")


def test_bac_ninh_old_village_renamed_to_to_dan_pho_in_detail():
    def dia_chi(xa, chi_tiet):
        return area_remap.remap_area({"tinh": "Bắc Ninh", "xa": xa, "diaChi": chi_tiet})["diaChi"]

    assert dia_chi("Ngũ Thái", "Thôn Cửu Yên") == "Tổ dân phố Vũ Kiệt"
    assert dia_chi("Xuân Lâm", "THÔN DOÃN THƯỢNG") == "Tổ dân phố Thanh Lâm"
    assert dia_chi("Phường Song Liễu", "Khu phố Ngọc Lâm") == "Tổ dân phố Ngọc Liễu"
    assert dia_chi("Song Liễu", "Xóm.Ngọc Tỉnh") == "Tổ dân phố Liễu Khê"
    assert dia_chi("Song Liễu", "TDP Ngọc Tỉnh") == "TDP Liễu Khê"
    assert dia_chi("Song Liễu", "Số 5 Ngọc Tỉnh") == "Số 5 Liễu Khê"
    # Tên dài khớp trọn, không bị "Mãn Xá" cắt đôi; đổi xong gọi lại vẫn y nguyên.
    assert dia_chi("Hà Mãn", "Thôn Mãn Xá Đông") == "Tổ dân phố Mãn Xá"
    assert dia_chi("Song Liễu", "Thôn Mãn Xá") == "Tổ dân phố Mãn Xá"
    assert dia_chi("Song Liễu", "Tổ dân phố Mãn Xá") == "Tổ dân phố Mãn Xá"
    assert dia_chi("Song Liễu", "Thôn Đồng Ngư") == "Tổ dân phố Đồng Ngư"
    # Địa chỉ tài khoản cổng ghi cả tên cũ lẫn tên mới: đổi xong không lặp tổ dân phố.
    assert dia_chi("Song Liễu", "Khu dân cư Ngọc Tỉnh, TDP Liễu Khê") == "Tổ dân phố Liễu Khê"
    assert dia_chi("Song Liễu", "TDP Liễu Khê, Thôn Ngọc Tỉnh") == "Tổ dân phố Liễu Khê"
    assert dia_chi("Song Liễu", "Thôn Ngọc Tỉnh, TDP Ngọc Tỉnh, Bến Long") == "Tổ dân phố Liễu Khê"
    assert dia_chi("Song Liễu", "Số 5 Ngọc Tỉnh, TDP Liễu Khê") == "Số 5 Liễu Khê, TDP Liễu Khê"
    assert dia_chi("Song Liễu", "Thôn Ngọc Tỉnh, Thôn Ngọc Lâm") == "Tổ dân phố Liễu Khê, Tổ dân phố Ngọc Liễu"


def test_lai_chau_muong_kim_old_ban_renamed_in_detail():
    def dia_chi(xa, chi_tiet):
        return area_remap.remap_area({"tinh": "Lai Châu", "xa": xa, "diaChi": chi_tiet})["diaChi"]

    assert dia_chi("Mường Kim", "Bản Ngã Ba") == "Bản Chiềng Ban"
    assert dia_chi("Xã Mường Kim", "Bản Chiềng Ban 2") == "Bản Nà Dân"
    assert dia_chi("Mường Kim", "Bản Chiềng Ban 1") == "Bản Chiềng Ban"
    assert dia_chi("Mường Kim", "Thôn Mường 2") == "Bản Mường"
    assert dia_chi("Mường Kim", "BẢN CÁP NA 3") == "BẢN Cáp Na"
    # Xã cũ Tà Mung / Pha Mu cũng về Xã Mường Kim rồi mới đổi bản.
    assert dia_chi("Tà Mung", "Bản Nậm Pắt") == "Bản Tà Mung"
    assert dia_chi("Pha Mu", "Bản Chít") == "Bản Pha Mu"
    # Bản không sắp xếp giữ nguyên, "Chít" bên trong không bị đổi.
    assert dia_chi("Mường Kim", "Bản Hua Chít") == "Bản Hua Chít"
    assert dia_chi("Mường Kim", "Bản Pá Chít Tấu") == "Bản Pá Chít Tấu"
    assert dia_chi("Mường Kim", "Bản Mường, xã Mường Kim") == "Bản Mường, xã Mường Kim"


def test_to_tran_chi_la_to_dan_pho_khi_bang_khai_to_dan_pho():
    """Đại Lộc (Đà Nẵng) khai thôn cũ "1" → thôn Đại Hòa. "Tổ 1, Khu …" của thị trấn Ái Nghĩa cũ là tổ trong
    khu, không phải Thôn 1 → giữ nguyên; "Thôn 1" vẫn đổi."""
    def dia_chi(chi_tiet):
        return area_remap.remap_area({"tinh": "Đà Nẵng", "xa": "Xã Đại Lộc", "diaChi": chi_tiet})["diaChi"]

    assert dia_chi("Tổ 1, Khu Mẫu") == "Tổ 1, Khu Mẫu"
    assert dia_chi("Tổ 2, Thôn 1") == "Tổ 2, Thôn Đại Hòa"
    assert dia_chi("Thôn 1") == "Thôn Đại Hòa"
    assert dia_chi("Tổ 1, Thôn Đại Hòa") == "Tổ 1, Thôn Đại Hòa"


def test_quang_tri_dong_son_to_dan_pho_moi():
    def dia_chi(tinh, xa, chi_tiet):
        return area_remap.remap_area({"tinh": tinh, "xa": xa, "diaChi": chi_tiet})["diaChi"]

    qt = "Quảng Trị"
    assert dia_chi(qt, "Phường Đồng Sơn", "Tổ dân phố 1 Phương Xuân") == "Tổ dân phố Phương Xuân"
    assert dia_chi(qt, "Đồng Sơn", "TDP Mỹ Cương 2") == "TDP Mỹ Cương"
    assert dia_chi(qt, "Đồng Sơn", "Tổ dân phố 4 Phú Vinh") == "Tổ dân phố Phú Vinh"
    assert dia_chi(qt, "Đồng Sơn", "Tổ dân phố 8") == "Tổ dân phố Cộn"
    assert dia_chi(qt, "Đồng Sơn", "TDP 5") == "TDP Quảng Bình"
    assert dia_chi(qt, "Đồng Sơn", "Tổ 9") == "Tổ dân phố Đồng Lực"
    assert dia_chi(qt, "Đồng Sơn", "Số 12, Tổ dân phố 10") == "Số 12, Tổ dân phố Đồng Sơn"
    assert dia_chi(qt, "Đồng Sơn", "Tổ dân phố 11") == "Tổ dân phố Đồng Sơn"
    assert dia_chi(qt, "Đồng Sơn", "Tổ dân phố Trung Nghĩa 3") == "Tổ dân phố Trung Nghĩa"
    assert dia_chi(qt, "Đồng Sơn", "Tổ dân phố Trung Nghĩa 6") == "Tổ dân phố Nghĩa Ninh"
    assert dia_chi(qt, "Đồng Sơn", "TDP 1 Trung Nghĩa") == "TDP Trung Nghĩa"
    assert dia_chi(qt, "Đồng Sơn", "Thôn Rẫy Cau") == "Tổ dân phố Nghĩa Ninh"
    assert dia_chi(qt, "Đồng Sơn", "Thôn Thuận Phong") == "Tổ dân phố Thuận Đức"
    assert dia_chi(qt, "Đồng Sơn", "Tổ dân phố Thuận Hoà") == "Tổ dân phố Thuận Phước"
    # Số nhà trần không bị đổi; tên trùng tên tỉnh / phường giữ nguyên.
    assert dia_chi(qt, "Đồng Sơn", "Số 3 Lý Thường Kiệt") == "Số 3 Lý Thường Kiệt"
    assert dia_chi(qt, "Đồng Sơn", "Tổ dân phố Quảng Bình") == "Tổ dân phố Quảng Bình"
    # Giấy tờ cũ ghi tỉnh Quảng Bình, phường/xã cũ: ra Phường Đồng Sơn rồi mới đổi tổ dân phố.
    assert dia_chi("Quảng Bình", "Xã Thuận Đức", "Thôn Thuận Ninh") == "Tổ dân phố Thuận Phước"
    assert dia_chi("Quảng Bình", "Phường Đồng Sơn", "Tổ dân phố 7") == "Tổ dân phố Đồng Lực"
    # Phường khác cùng tỉnh không bị đụng.
    assert dia_chi(qt, "Phường Đồng Hới", "Tổ dân phố 7") == "Tổ dân phố 7"


def test_quang_tri_quang_trach_thon_moi():
    def dia_chi(tinh, xa, chi_tiet):
        return area_remap.remap_area({"tinh": tinh, "xa": xa, "diaChi": chi_tiet})["diaChi"]

    qt = "Quảng Trị"
    assert dia_chi(qt, "Xã Quảng Trạch", "Thôn Đông Dương") == "Thôn Quảng Phương"
    assert dia_chi(qt, "Quảng Trạch", "Thôn Tô Xá") == "Thôn Quảng Phương"
    assert dia_chi(qt, "Quảng Trạch", "THÔN TÚ LOAN 2") == "THÔN Tú Loan"
    assert dia_chi(qt, "Quảng Trạch", "Tú Loan 3") == "Tú Loan"
    assert dia_chi(qt, "Quảng Trạch", "Xóm Tú Loan 1") == "Thôn Tú Loan"
    assert dia_chi(qt, "Quảng Trạch", "Thôn Đông Tiến") == "Thôn Hòa Bình"
    # Thôn giữ nguyên, thôn mới gọi lại vẫn y nguyên.
    assert dia_chi(qt, "Quảng Trạch", "Thôn Pháp Kệ") == "Thôn Pháp Kệ"
    assert dia_chi(qt, "Quảng Trạch", "Thôn Quảng Phương") == "Thôn Quảng Phương"
    assert dia_chi(qt, "Quảng Trạch", "Thôn Tú Loan") == "Thôn Tú Loan"
    # Tên xã cũ "Quảng Phương" (trùng tên thôn mới) không bị coi là thôn.
    assert dia_chi(qt, "Quảng Trạch", "Thôn Pháp Kệ, xã Quảng Phương") == "Thôn Pháp Kệ, xã Quảng Phương"
    # Giấy tờ cũ ghi tỉnh Quảng Bình, xã cũ: ra Xã Quảng Trạch rồi mới đổi thôn.
    assert dia_chi("Quảng Bình", "Xã Quảng Phương", "Thôn Tô Xá") == "Thôn Quảng Phương"
    assert dia_chi("Quảng Bình", "Xã Quảng Hưng", "Thôn Tú Loan 1") == "Thôn Tú Loan"
    # Xã khác cùng tỉnh không bị đụng.
    assert dia_chi(qt, "Xã Trung Thuần", "Thôn Đông Tiến") == "Thôn Đông Tiến"


def test_quang_tri_phuong_quang_tri_khu_pho_theo_phuong_cu():
    # NQ 14/NQ-HĐND ngày 29/6/2026 của HĐND phường Quảng Trị: khu phố đánh số trùng nhau giữa Phường 1,
    # 2, 3, An Đôn cũ -> chỉ đổi khi giấy tờ ghi phường cũ.
    def dia_chi(xa, chi_tiet, huyen="Thị xã Quảng Trị"):
        return area_remap.remap_area(
            {"tinh": "Quảng Trị", "xa": xa, "huyen": huyen, "diaChi": chi_tiet}
        )["diaChi"]

    assert dia_chi("Phường 1", "Khu phố 4") == "Khu phố 2"
    assert dia_chi("Phường 1", "Khu phố 1") == "Khu phố 1"
    assert dia_chi("Phường 3", "Khu phố 1") == "Khu phố 3"
    assert dia_chi("Phường 3", "Khu phố 5") == "Khu phố Thạch Hãn"
    assert dia_chi("Phường 3", "Số 12 Trần Hưng Đạo, Khu phố 6") == "Số 12 Trần Hưng Đạo, Khu phố 4"
    assert dia_chi("Phường 3", "KP 8") == "KP 5"
    assert dia_chi("Phường 2", "Khu phố 3") == "Khu phố Thành Cổ"
    assert dia_chi("Phường 2", "Khu phố 4") == "Khu phố Trí Bưu"
    assert dia_chi("Phường An Đôn", "Khu phố 1", huyen="") == "Khu phố An Đôn"
    assert dia_chi("P.An Đôn", "Khu phố 3", huyen="") == "Khu phố An Đôn"
    assert dia_chi("Xã Hải Lệ", "Thôn Tân Mỹ", huyen="") == "Khu phố Như Lệ"
    assert dia_chi("Xã Hải Lệ", "Thôn Tích Tường", huyen="") == "Khu phố Tích Tường"
    # Khu phố bị chia (Phường 1 KP2, Phường 3 KP3, Phường 2 KP5...) giữ nguyên.
    assert dia_chi("Phường 1", "Khu phố 2") == "Khu phố 2"
    assert dia_chi("Phường 3", "Khu phố 3") == "Khu phố 3"
    assert dia_chi("Phường 2", "Khu phố 5") == "Khu phố 5"
    # Ô xã đã là phường hiện hành: không biết khu phố cũ của phường nào -> giữ nguyên.
    assert dia_chi("Phường Quảng Trị", "Khu phố 4", huyen="") == "Khu phố 4"
    # Phường 1 của Đông Hà không bị đụng.
    assert dia_chi("Phường 1", "Khu phố 4", huyen="Thành phố Đông Hà") == "Khu phố 4"


def test_village_rename_only_inside_its_ward():
    result = area_remap.remap_area({"tinh": "Bắc Ninh", "xa": "Trí Quả", "diaChi": "Thôn Thanh Bình"})
    assert result["xa"] == "Phường Trí Quả"
    assert result["diaChi"] == "Thôn Thanh Bình"


def test_bang_thon_trong_data_hop_le():
    # Dữ liệu thôn nằm ở data/thon_<tinh>.json: không dòng nào sai, xã nào cũng có trong danh mục hiện
    # hành (gõ sai tên xã thì bảng không bao giờ khớp mà không ai biết).
    assert area_remap._THON_DATA_PROBLEMS == []
    assert len(area_remap._TO_DAN_PHO_MOI) >= 4
    for tinh, xa in area_remap._TO_DAN_PHO_MOI:
        assert area_remap.is_current_area(tinh, xa), (tinh, xa)
    # Dòng "xa_cu": xã cũ phải là xã cũ nhập vào xã hiện hành trong bảng phường/xã.
    for (tinh, xa), cac_xa_cu in area_remap._TO_DAN_PHO_THEO_XA_CU.items():
        assert area_remap.is_current_area(tinh, xa), (tinh, xa)
        xa_cu_that = {
            area_remap._khoa_xa_cu(cu)
            for t, cu, moi in area_remap._REMAP_SOURCE_ENTRIES
            if area_remap._fold_province(t) == area_remap._fold_province(tinh)
            and area_remap._fold(moi) == area_remap._fold(xa)
        }
        for xa_cu in cac_xa_cu:
            assert xa_cu in xa_cu_that, (xa, xa_cu, xa_cu_that)
    # Đặt tên remap_thon_*.json thì _load_remap_files() nạp nhầm thành bảng phường/xã.
    assert not list(area_remap._DATA_DIR.glob("remap_thon*.json"))


def _ghi_json(path, data):
    import json

    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_bang_thon_bao_dong_sai(tmp_path):
    xa = {"tinh": "Tỉnh Thử", "xa": "Xã Thử"}
    _ghi_json(tmp_path / "thon_thu.json", [
        {**xa, "loai": "Ấp", "thon_cu": "Mỹ Hòa", "thon_moi": "Mỹ Thạnh"},
        {**xa, "loai": "Ấp", "thon_cu": "Mỹ Hòa", "thon_moi": "Mỹ Thạnh"},  # trùng y hệt: không sao
        {**xa, "loai": "Ấp", "thon_cu": "Mỹ An"},
        {**xa, "loai": "Khu vực", "thon_cu": "Mỹ An", "thon_moi": "Mỹ Thạnh"},
        {**xa, "loai": "Thôn", "thon_cu": "Mỹ An", "thon_moi": "Mỹ Thạnh"},
        {**xa, "loai": "Ấp", "thon_cu": "MỸ HÒA", "thon_moi": "Mỹ Lợi"},
    ])
    _ghi_json(tmp_path / "thon_hong.json", {"tinh": "Tỉnh Thử"})
    _ghi_json(tmp_path / "remap_thu.json", [{"khong": "phai bang thon"}])

    bang, loi = area_remap._load_thon_files(tmp_path)

    assert bang == {("Tỉnh Thử", "Xã Thử"): {"Mỹ Hòa": ("Mỹ Thạnh", "Ấp")}}
    assert len(loi) == 5
    assert "thon_hong.json" in loi[0]
    assert "thiếu thon_moi" in loi[1]
    assert "Khu vực" in loi[2]
    assert "đã khai loại" in loi[3]
    assert "đã khai sang" in loi[4]


def test_bang_thon_them_bang_chi_bang_file_json(tmp_path):
    xa = {"tinh": "Tỉnh Thử", "xa": "Xã Thử", "loai": "Ấp"}
    _ghi_json(tmp_path / "thon_thu.json", [
        {**xa, "thon_cu": "Bình Hòa 1", "thon_moi": "Bình Hòa"},
        {**xa, "thon_cu": "Bình Hòa 2", "thon_moi": "Bình Hòa"},
        # Một xã vừa có ấp vừa có bản: loại theo từng thôn mới.
        {**xa, "loai": "Bản", "thon_cu": "Ka Lu", "thon_moi": "Ka Rôông"},
        # Khối phố (Quảng Nam cũ) thành tổ dân phố.
        {**xa, "loai": "Tổ dân phố", "thon_cu": "9", "thon_moi": "Tứ Bàn"},
        {**xa, "loai": "Tổ dân phố", "thon_cu": "Mỹ Nam", "thon_moi": "Mỹ Nam"},
    ])
    try:
        area_remap._build_thon_index(tmp_path)
        doi = lambda chi_tiet: area_remap._remap_thon("Tỉnh Thử", "Thử", chi_tiet)  # noqa: E731
        assert doi("Ấp Bình Hòa 2") == "Ấp Bình Hòa"
        assert doi("Khóm Bình Hòa 1") == "Ấp Bình Hòa"
        assert doi("ẤP BÌNH HÒA 1, Xã Thử") == "ẤP Bình Hòa, Xã Thử"
        assert doi("Bình Hòa 1") == "Bình Hòa"
        assert doi("Thôn Ka Lu") == "Bản Ka Rôông"
        assert doi("Ấp Bình Hòa 1, Thôn Ka Lu") == "Ấp Bình Hòa, Bản Ka Rôông"
        assert doi("Khối phố 9, Xã Thử") == "Tổ dân phố Tứ Bàn, Xã Thử"
        assert doi("khối phố Mỹ Nam") == "Tổ dân phố Mỹ Nam"
        assert doi("Số 9 Mỹ Nam") == "Số 9 Mỹ Nam"
        # Tên trần sau cấp hành chính / đường phố là tên xã, tên đường: giữ nguyên.
        assert doi("Số 4 đường Bình Hòa 2") == "Số 4 đường Bình Hòa 2"
        assert doi("Kiệt 5 Ka Lu") == "Kiệt 5 Ka Rôông"
        assert doi("kiệt Ka Lu") == "kiệt Ka Lu"
        assert doi("Bình Hòa 1, xã Bình Hòa 2") == "Bình Hòa, xã Bình Hòa 2"
        assert area_remap._remap_thon("Tỉnh Thử", "Xã Khác", "Ấp Bình Hòa 1") == "Ấp Bình Hòa 1"
    finally:
        area_remap._build_thon_index()
    assert ("Tỉnh Thử", "Xã Thử") not in area_remap._TO_DAN_PHO_MOI


def test_bang_thon_ten_de_nham_chi_doi_khi_co_tien_to(tmp_path, monkeypatch):
    xa = {"tinh": "Tỉnh Thử", "xa": "Xã Thử", "loai": "Thôn"}
    _ghi_json(tmp_path / "thon_thu.json", [
        {**xa, "thon_cu": "Đông", "thon_moi": "Đông Hòa"},
        {**xa, "thon_cu": "Tây Sơn", "thon_moi": "Đông Hòa"},
        {**xa, "thon_cu": "Hải Lộc", "thon_moi": "Hải Thành"},
        {**xa, "thon_cu": "8", "thon_moi": "Ngọn Rào"},
        {**xa, "thon_cu": "Tân Lịch", "thon_moi": "4"},
        # "Tây Sơn" là thôn cũ (đã sang Đông Hòa) mà cũng khai là thôn mới: không biết giấy ghi cái nào.
        {**xa, "thon_cu": "Bắc Sơn", "thon_moi": "Tây Sơn"},
        # Thôn mới "05" (đánh số có số 0): thôn cũ "5" sang chỗ khác vẫn là trùng tên, vì người ta viết "Thôn 5".
        {**xa, "thon_cu": "Trung Hòa", "thon_moi": "05"},
        {**xa, "thon_cu": "5", "thon_moi": "03"},
    ])
    # Xã cũ "Hải Lộc" nhập vào Xã Thử: "Hải Lộc" trần trên giấy là tên xã cũ, không phải thôn.
    monkeypatch.setattr(
        area_remap, "_REMAP_SOURCE_ENTRIES", [*area_remap._REMAP_SOURCE_ENTRIES, ("Tỉnh Thử", "Xã Hải Lộc", "Xã Thử")]
    )
    try:
        area_remap._build_thon_index(tmp_path)
        assert len(area_remap._THON_DATA_PROBLEMS) == 2
        assert "\"Tây Sơn\" (sang \"Đông Hòa\") trùng tên một thôn mới" in area_remap._THON_DATA_PROBLEMS[0]
        assert "\"5\" (sang \"03\") trùng tên một thôn mới" in area_remap._THON_DATA_PROBLEMS[1]
        doi = lambda chi_tiet: area_remap._remap_thon("Tỉnh Thử", "Xã Thử", chi_tiet)  # noqa: E731
        assert doi("Thôn 5") == "Thôn 5"
        # Tên một tiếng chỉ đổi khi có tiền tố.
        assert doi("Thôn Đông") == "Thôn Đông Hòa"
        assert doi("Đông Hà") == "Đông Hà"
        assert doi("Đông") == "Đông"
        # Trùng tên xã cũ: có tiền tố thôn mới đổi.
        assert doi("Thôn Hải Lộc") == "Thôn Hải Thành"
        assert doi("Số 2, Hải Lộc") == "Số 2, Hải Lộc"
        # Số đi liền tên (xã cũ) là thôn khác: chỉ đổi khi số đứng riêng.
        assert doi("Thôn 8") == "Thôn Ngọn Rào"
        assert doi("Thôn 8, Xuân Trạch") == "Thôn Ngọn Rào, Xuân Trạch"
        assert doi("Thôn 8 Xuân Trạch") == "Thôn 8 Xuân Trạch"
        # Thôn mới tên số: "TDP 4" cũ có thể là đơn vị khác, không đổi thành "Thôn 4".
        assert doi("Thôn Tân Lịch") == "Thôn 4"
        assert doi("Tổ dân phố 4") == "Tổ dân phố 4"
        # Dòng mơ hồ bị bỏ: "Thôn Tây Sơn" giữ nguyên; "Bắc Sơn" chỉ là tên cũ nên vẫn đổi.
        assert doi("Thôn Tây Sơn") == "Thôn Tây Sơn"
        assert doi("Thôn Bắc Sơn") == "Thôn Tây Sơn"
    finally:
        area_remap._build_thon_index()
    assert area_remap._THON_DATA_PROBLEMS == []


def test_quang_ninh_ten_trung_xa_phuong_theo_nhan():
    def xa(ten):
        return area_remap.remap_area({"tinh": "Tỉnh Quảng Ninh", "xa": ten, "diaChi": ""})["xa"]

    # Phường Hạ Long mới (NQ 1679 khoản 43) không bị nhầm với xã Hạ Long cũ của Vân Đồn.
    assert xa("Phường Hạ Long") == "Phường Hạ Long"
    assert xa("Hạ Long") == "Phường Hạ Long"
    assert xa("Xã Hạ Long") == "Đặc khu Vân Đồn"
    assert xa("Phường Hải Hòa") == "Phường Móng Cái 1"
    assert xa("Phường Bắc Sơn") == "Phường Vàng Danh"
    assert xa("Xã Bắc Sơn") == "Xã Hải Sơn"
    assert xa("Phường Thanh Sơn") == "Phường Uông Bí"
    assert xa("Xã Thanh Sơn") == "Xã Ba Chẽ"
    # Tên trần trùng ở hai đơn vị khác đích: không đoán.
    assert xa("Bắc Sơn") == "Bắc Sơn"


def test_quang_ninh_don_vi_nhap_truoc_2025():
    def xa(ten):
        return area_remap.remap_area({"tinh": "Quảng Ninh", "xa": ten, "diaChi": ""})["xa"]

    # NQ 837/NQ-UBTVQH14 (1/1/2020)
    assert xa("Xã Phú Hải") == "Xã Quảng Hà"
    assert xa("Quảng Thắng") == "Xã Quảng Hà"
    assert xa("Tình Húc") == "Xã Bình Liêu"
    assert xa("Thị trấn Trới") == "Phường Hoành Bồ"
    # NQ 1199/NQ-UBTVQH15 (1/11/2024)
    assert xa("Minh Cầm") == "Xã Lương Minh"
    assert xa("Tân Việt") == "Phường An Sinh"
    assert xa("Phường Hòa Lạc") == "Phường Móng Cái 1"
    assert xa("Yết Kiêu") == "Phường Hồng Gai"
    # Nhập vào đơn vị sau đó bị chia 2 nơi: để nguyên, cán bộ tự chọn.
    assert xa("Cẩm Hải") == "Cẩm Hải"
    assert xa("Điền Công") == "Điền Công"


def _viet_tat(tinh, xa="", quoc_gia="Việt Nam"):
    out = area_remap.remap_area({"quocGia": quoc_gia, "tinh": tinh, "xa": xa, "diaChi": "Số 1"})
    return out["tinh"], out["xa"]


def test_tinh_viet_tat_tren_don_doi_ra_ten_day_du():
    assert _viet_tat("KH") == ("Khánh Hòa", "")
    assert _viet_tat("Tỉnh KH") == ("Khánh Hòa", "")
    assert _viet_tat("K.Hòa") == ("Khánh Hòa", "")
    assert _viet_tat("LĐ") == ("Lâm Đồng", "")
    assert _viet_tat("Q.Ngãi") == ("Quảng Ngãi", "")
    assert _viet_tat("TT-Huế") == ("Huế", "")
    assert _viet_tat("TP.HCM") == ("Hồ Chí Minh", "")
    # Viết tắt tỉnh cũ đi qua bảng sáp nhập y như tên đầy đủ.
    assert _viet_tat("LA") == ("Tây Ninh", "")
    # "NT" là Ninh Thuận hay Nha Trang thì cũng về Khánh Hòa.
    assert _viet_tat("NT") == ("Khánh Hòa", "")
    # Tên đầy đủ không bị đụng.
    assert _viet_tat("Khánh Hòa") == ("Khánh Hòa", "")


def test_tinh_viet_tat_khong_xoa_xa_dung():
    assert _viet_tat("KH", "Phường Nha Trang") == ("Khánh Hòa", "Phường Nha Trang")
    assert _viet_tat("LĐ", "Phường Xuân Hương - Đà Lạt") == ("Lâm Đồng", "Phường Xuân Hương - Đà Lạt")


def test_tinh_viet_tat_mo_ho_lay_xa_lam_bang_chung():
    assert _viet_tat("QN", "Phường Hạ Long") == ("Quảng Ninh", "Phường Hạ Long")
    assert _viet_tat("HN", "Phường Ba Đình") == ("Hà Nội", "Phường Ba Đình")
    # "ĐL" là Đà Lạt chứ không phải Đắk Lắk khi xã thuộc Đà Lạt.
    assert _viet_tat("ĐL", "Phường Lâm Viên - Đà Lạt") == ("Lâm Đồng", "Phường Lâm Viên - Đà Lạt")
    # Không có xã để gỡ: giữ nguyên như cũ, không đoán.
    assert _viet_tat("QN") == ("QN", "")
    assert _viet_tat("HN") == ("HN", "")


def test_tinh_viet_tat_khong_ap_cho_dia_chi_nuoc_ngoai():
    assert _viet_tat("TQ", quoc_gia="Trung Quốc") == ("TQ", "")


def _dia_chi(tinh, xa, huyen=None, dia_chi="Thôn 1"):
    out = area_remap.remap_area({"quocGia": "Việt Nam", "tinh": tinh, "xa": xa, "diaChi": dia_chi}, huyen_hint=huyen)
    return out["tinh"], out["xa"]


def test_tuyen_quang_ten_cu_khong_kem_huyen_trong_bang():
    # Bảng cũ ghi "Xã Bằng Cốc (huyện Hàm Yên)": giấy tờ ghi "Xã Bằng Cốc" không bao giờ khớp.
    assert _dia_chi("Tuyên Quang", "Xã Bằng Cốc") == ("Tuyên Quang", "Xã Hàm Yên")
    assert _dia_chi("Hà Giang", "Thị trấn Đồng Văn") == ("Tuyên Quang", "Xã Đồng Văn")
    assert _dia_chi("Hà Giang", "Pả Vi") == ("Tuyên Quang", "Xã Mèo Vạc")
    # Tả Lủng có ở cả Đồng Văn lẫn Mèo Vạc: cần huyện, thiếu thì để trống nhưng tỉnh phải là tỉnh mới.
    assert _dia_chi("Hà Giang", "Xã Tả Lủng") == ("Tuyên Quang", "")
    assert _dia_chi("Hà Giang", "Xã Tả Lủng", huyen="Mèo Vạc") == ("Tuyên Quang", "Xã Mèo Vạc")
    assert _dia_chi("Hà Giang", "Xã Tả Lủng", dia_chi="Thôn 1, huyện Đồng Văn") == ("Tuyên Quang", "Xã Đồng Văn")


def test_tuyen_quang_xa_chia_hai_noi():
    # NQ 1684: một phần → khoản trước, phần còn lại → khoản sau; chọn nơi nhận phần còn lại.
    assert _dia_chi("Tuyên Quang", "Xã Kim Phú") == ("Tuyên Quang", "Phường Minh Xuân")
    assert _dia_chi("Hà Giang", "Xã Yên Định") == ("Tuyên Quang", "Xã Ngọc Đường")
    assert _dia_chi("Hà Giang", "Phường Quang Trung") == ("Tuyên Quang", "Phường Hà Giang 2")
    # Một nơi giữ tên cũ thì vẫn chọn nơi đó.
    assert _dia_chi("Tuyên Quang", "Xã Thái Bình") == ("Tuyên Quang", "Xã Thái Bình")
    assert _dia_chi("Hà Giang", "Xã Việt Lâm") == ("Tuyên Quang", "Xã Việt Lâm")


def test_tuyen_quang_don_vi_nhap_2024():
    # NQ 1106/NQ-UBTVQH15 (1/9/2024): Hồng Lạc + Vân Sơn → xã Hồng Sơn.
    assert _dia_chi("Tuyên Quang", "Xã Hồng Lạc") == ("Tuyên Quang", "Xã Hồng Sơn")
    assert _dia_chi("Tuyên Quang", "Vân Sơn") == ("Tuyên Quang", "Xã Hồng Sơn")


def test_hung_yen_phuong_thi_tran_cu():
    # Bảng cũ ghi "An Tảo (phường)", "Như Quỳnh (thị trấn)": giấy tờ ghi kèm nhãn không khớp.
    assert _dia_chi("Hưng Yên", "Phường An Tảo") == ("Hưng Yên", "Phường Phố Hiến")
    assert _dia_chi("Hưng Yên", "Thị trấn Như Quỳnh") == ("Hưng Yên", "Xã Như Quỳnh")
    assert _dia_chi("Thái Bình", "Thị trấn Diêm Điền") == ("Hưng Yên", "Xã Thái Thuỵ")
    assert _dia_chi("Thái Bình", "Phường Kỳ Bá") == ("Hưng Yên", "Phường Trần Lãm")


def test_hung_yen_xa_chia_hai_noi():
    # NQ 1666 khoản 27/29: Đình Dù một phần vào Như Quỳnh, phần còn lại vào Đại Đồng.
    assert _dia_chi("Hưng Yên", "Xã Đình Dù") == ("Hưng Yên", "Xã Đại Đồng")
    assert _dia_chi("Hưng Yên", "Xã Ngọc Thanh") == ("Hưng Yên", "Phường Sơn Nam")
    # Lạc Đạo: nơi giữ tên cũ.
    assert _dia_chi("Hưng Yên", "Xã Lạc Đạo") == ("Hưng Yên", "Xã Lạc Đạo")


def test_hung_yen_thai_binh_don_vi_nhap_2024():
    # NQ 1248/NQ-UBTVQH15 (1/12/2024): Hồng Nam → Phương Nam → (2025) Tân Hưng.
    assert _dia_chi("Hưng Yên", "Xã Hồng Nam") == ("Hưng Yên", "Xã Tân Hưng")
    assert _dia_chi("Hưng Yên", "Xã Bình Kiều") == ("Hưng Yên", "Xã Khoái Châu")
    assert _dia_chi("Hưng Yên", "Phường Quang Trung") == ("Hưng Yên", "Phường Phố Hiến")
    # NQ 1201/NQ-UBTVQH15 (1/11/2024): Quỳnh Bảo → Trang Bảo Xá → (2025) Quỳnh An.
    assert _dia_chi("Thái Bình", "Xã Quỳnh Bảo") == ("Hưng Yên", "Xã Quỳnh An")
    # Đông Quang cũ (Đông Hưng) khác Đông Quang lập năm 2024 (Tiền Hải): cần huyện.
    assert _dia_chi("Thái Bình", "Xã Đông Quang", huyen="Đông Hưng") == ("Hưng Yên", "Xã Nam Đông Hưng")
    assert _dia_chi("Thái Bình", "Xã Đông Quang", huyen="Tiền Hải") == ("Hưng Yên", "Xã Đông Tiền Hải")
    assert _dia_chi("Thái Bình", "Xã Đông Quang") == ("Hưng Yên", "")


def test_tinh_moi_ten_cu_cua_tinh_cu_khac_theo_nhan():
    # Thị trấn Yên Phú (Bắc Mê, Hà Giang) khác xã Yên Phú (Hàm Yên, Tuyên Quang) hiện hành.
    assert _dia_chi("Tuyên Quang", "Thị trấn Yên Phú") == ("Tuyên Quang", "Xã Bắc Mê")
    assert _dia_chi("Tuyên Quang", "Xã Yên Phú") == ("Tuyên Quang", "Xã Yên Phú")
    assert _dia_chi("Tuyên Quang", "Thị trấn Vinh Quang") == ("Tuyên Quang", "Xã Hoàng Su Phì")
    assert _dia_chi("Hưng Yên", "Phường Tiền Phong") == ("Hưng Yên", "Phường Thái Bình")
    assert _dia_chi("Hưng Yên", "Xã Tiền Phong") == ("Hưng Yên", "Xã Hồng Quang")
    # Thái Hưng có ở Thái Thụy và Hưng Hà (Thái Bình cũ): không đoán, không trả tên cũ đã mất.
    assert _dia_chi("Hưng Yên", "Xã Thái Hưng") == ("Hưng Yên", "")
    # So có dấu: Việt Hùng (Vũ Thư) khác Việt Hưng (Văn Lâm).
    assert _dia_chi("Hưng Yên", "Việt Hùng") == ("Hưng Yên", "Xã Vạn Xuân")
    assert _dia_chi("Hưng Yên", "Việt Hưng") == ("Hưng Yên", "Xã Đại Đồng")


def test_tinh_moi_kem_huyen_cu_cua_tinh_cu_khac():
    assert _dia_chi("Hưng Yên", "Xã Minh Tân", huyen="Đông Hưng") == ("Hưng Yên", "Xã Tiên Hưng")
    assert _dia_chi("Tuyên Quang", "Xã Tân Thành", huyen="Bắc Quang") == ("Tuyên Quang", "Xã Tân Quang")
    # "Tân Hòa" là tên có thật của Thái Bình cũ: không bị sửa chính tả sang "Tân Học".
    assert _dia_chi("Hưng Yên", "Xã Tân Hòa", huyen="Hưng Hà") == ("Hưng Yên", "Xã Ngự Thiên")


def test_tinh_cu_ten_trung_khong_huyen_van_doi_tinh_moi():
    assert _dia_chi("Thái Bình", "Xã Minh Tân") == ("Hưng Yên", "")


def test_khanh_hoa_xa_chia_hai_noi():
    # NQ 1667 khoản 18/20/21: một phần vào xã Cam Lâm, phần còn lại vào Cam Hiệp / Cam An.
    assert _dia_chi("Khánh Hòa", "Xã Cam Hiệp Bắc") == ("Khánh Hòa", "Xã Cam Hiệp")
    assert _dia_chi("Khánh Hòa", "Cam Hiệp Nam") == ("Khánh Hòa", "Xã Cam Hiệp")
    assert _dia_chi("Khánh Hòa", "Xã Cam An Bắc") == ("Khánh Hòa", "Xã Cam An")
    assert _dia_chi("Ninh Thuận", "Phường Đông Hải") == ("Khánh Hòa", "Phường Đông Hải")
    # Cam Hòa chia 3 nơi (khoản 18, 19, 20): không đoán.
    assert _dia_chi("Khánh Hòa", "Xã Cam Hòa") == ("Khánh Hòa", "Xã Cam Hòa")


def test_khanh_hoa_ninh_thuan_don_vi_nhap_2024():
    # NQ 1196/NQ-UBTVQH15 (1/11/2024): Phước Tiến, Phước Tân, Tân Lập → Tân Tiến → (2025) Nha Trang.
    assert _dia_chi("Khánh Hòa", "Phường Phước Tiến") == ("Khánh Hòa", "Phường Nha Trang")
    assert _dia_chi("Khánh Hòa", "Phường Phước Tân") == ("Khánh Hòa", "Phường Nha Trang")
    assert _dia_chi("Khánh Hòa", "Phường Xương Huân") == ("Khánh Hòa", "Phường Nha Trang")
    assert _dia_chi("Khánh Hòa", "Phường Phương Sơn") == ("Khánh Hòa", "Phường Tây Nha Trang")
    assert _dia_chi("Khánh Hòa", "Xã Ninh Vân") == ("Khánh Hòa", "Phường Đông Ninh Hòa")
    assert _dia_chi("Khánh Hòa", "Diên Xuân") == ("Khánh Hòa", "Xã Diên Lâm")
    # Xã cùng tên của Bác Ái (Ninh Thuận cũ) vẫn theo nhãn.
    assert _dia_chi("Khánh Hòa", "Xã Phước Tiến") == ("Khánh Hòa", "Xã Bác Ái")
    assert _dia_chi("Khánh Hòa", "Xã Phước Tân") == ("Khánh Hòa", "Xã Bác Ái Tây")
    # NQ 1198/NQ-UBTVQH15 (1/11/2024): Mỹ Hương, Tấn Tài, Thanh Sơn → Kinh Dinh/Phủ Hà → (2025) Phan Rang.
    assert _dia_chi("Ninh Thuận", "Phường Tấn Tài") == ("Khánh Hòa", "Phường Phan Rang")
    assert _dia_chi("Ninh Thuận", "Mỹ Hương") == ("Khánh Hòa", "Phường Phan Rang")
    assert _dia_chi("Khánh Hòa", "Phường Thanh Sơn") == ("Khánh Hòa", "Phường Phan Rang")
    assert _dia_chi("Khánh Hòa", "Xã Thành Sơn") == ("Khánh Hòa", "Xã Tây Khánh Sơn")


def test_khanh_hoa_ten_trung_phuong_nha_trang_xa_van_ninh():
    assert _dia_chi("Khánh Hòa", "Phường Vạn Thắng") == ("Khánh Hòa", "Phường Nha Trang")
    assert _dia_chi("Khánh Hòa", "Xã Vạn Thắng") == ("Khánh Hòa", "Xã Vạn Thắng")
    assert _dia_chi("Khánh Hòa", "Phường Vạn Thạnh") == ("Khánh Hòa", "Phường Nha Trang")
    assert _dia_chi("Khánh Hòa", "Xã Vạn Thạnh") == ("Khánh Hòa", "Xã Đại Lãnh")
    # Tên trần: cần huyện, thiếu thì để trống.
    assert _dia_chi("Khánh Hòa", "Vạn Thạnh", huyen="Vạn Ninh") == ("Khánh Hòa", "Xã Đại Lãnh")
    assert _dia_chi("Khánh Hòa", "Vạn Thạnh", dia_chi="Tổ 2, TP Nha Trang") == ("Khánh Hòa", "Phường Nha Trang")
    assert _dia_chi("Khánh Hòa", "Vạn Thạnh") == ("Khánh Hòa", "")


def test_o_tinh_ghi_thanh_pho_huyen_cu():
    """Đơn viết tay ghi "phường X NT - KH", "TP Cam Ranh", "Q.1": LLM đặt thành phố/huyện cũ vào ô tỉnh → trước đây
    lọt nguyên ra ngoài, ô Tỉnh lẫn Phường/Xã trên cổng đều không chọn được."""
    assert _dia_chi("Nha Trang", "Vĩnh Phước") == ("Khánh Hòa", "Phường Bắc Nha Trang")
    assert _dia_chi("TP. Nha Trang", "Vĩnh Phước") == ("Khánh Hòa", "Phường Bắc Nha Trang")
    assert _dia_chi("TP Cam Ranh", "Cam Phú") == ("Khánh Hòa", "Phường Cam Ranh")
    assert _dia_chi("H. Diên Khánh", "Diên Phú")[0] == "Khánh Hòa"
    assert _dia_chi("Q. Hoàn Kiếm", "Hàng Bạc") == ("Hà Nội", "Phường Hoàn Kiếm")
    # Cấp huyện không còn tên đơn vị nào: xã cũ chỉ có ở một tỉnh → tỉnh đó.
    assert _dia_chi("Q.1", "Bến Nghé")[1] == "Phường Sài Gòn"
    # Cụm "thành phố - tỉnh", tỉnh viết tắt.
    assert _dia_chi("NT - KH", "Vĩnh Phước") == ("Khánh Hòa", "Phường Bắc Nha Trang")
    assert _dia_chi("Nha Trang, Khánh Hòa", "Vĩnh Phước") == ("Khánh Hòa", "Phường Bắc Nha Trang")
    # LLM chẻ tên phường mới mang tên thành phố: xã "Tây" + tỉnh "Nha Trang".
    assert _dia_chi("Nha Trang", "Tây") == ("Khánh Hòa", "Phường Tây Nha Trang")


def test_o_tinh_thanh_pho_cu_tra_theo_tinh_cu_cua_thanh_pho():
    """Tỉnh mới gộp nhiều tỉnh cũ: tra xã cũ theo tỉnh cũ của thành phố, không theo tỉnh mới — "Phường 1" Vũng Tàu
    (Bà Rịa - Vũng Tàu cũ) không phải "Phường 1" của TP.HCM/Bình Dương cũ."""
    assert _dia_chi("Vũng Tàu", "Phường 1")[1] == "Phường Vũng Tàu"
    assert _dia_chi("Pleiku", "Hội Thương") == ("Gia Lai", "Phường Pleiku")


def test_o_tinh_thanh_pho_cu_khong_bi_sua_chinh_ta_sang_tinh_khac():
    """correct_area() từng "sửa" tên thành phố lạ sang tỉnh có xã trùng tên ("Quy Nhơn" → "Ninh Bình")."""
    assert _dia_chi("Quy Nhơn", "Lý Thường Kiệt")[0] == "Gia Lai"


def test_thanh_pho_trong_bang_giu_lam_goi_y_huyen():
    """Phường đánh số trùng ở Đà Lạt và Bảo Lộc cũ: ô tỉnh đã ghi thành phố thì đủ căn cứ, không bỏ trống."""
    assert _dia_chi("Đà Lạt", "Phường 1") == ("Lâm Đồng", "Phường Xuân Hương - Đà Lạt")
    assert _dia_chi("Bảo Lộc", "Phường 1") == ("Lâm Đồng", "Phường 1 Bảo Lộc")
    # Không ghi thành phố thì vẫn để trống như cũ.
    assert _dia_chi("Lâm Đồng", "Phường 1") == ("Lâm Đồng", "")


def test_phuong_xa_viet_tat():
    assert _dia_chi("Khánh Hòa", "P. Vĩnh Phước") == ("Khánh Hòa", "Phường Bắc Nha Trang")
    assert _dia_chi("Khánh Hòa", "P.Vĩnh Phước") == ("Khánh Hòa", "Phường Bắc Nha Trang")
    assert _dia_chi("Khánh Hòa", "Ph. Vĩnh Phước") == ("Khánh Hòa", "Phường Bắc Nha Trang")
    # Phần đuôi mang tên thành phố cũ viết tắt.
    assert _dia_chi("Khánh Hòa", "Bắc NT") == ("Khánh Hòa", "Phường Bắc Nha Trang")
    assert _dia_chi("KH", "P. Tây N.Trang") == ("Khánh Hòa", "Phường Tây Nha Trang")
    assert _dia_chi("Lâm Đồng", "Xuân Hương ĐL") == ("Lâm Đồng", "Phường Xuân Hương - Đà Lạt")
    # Một chữ số / tên trần không bị coi là viết tắt.
    assert _dia_chi("Lâm Đồng", "1") == ("Lâm Đồng", "")
    assert area_remap._expand_abbrev("Phan Rang") == "Phan Rang"
    assert area_remap._expand_abbrev("Xuân Hương") == "Xuân Hương"
    # Số phường / xã có số 0 đầu (CMND cũ).
    assert area_remap._expand_abbrev("Phường 06") == "Phường 6"
    assert area_remap._expand_abbrev("P.06") == "Phường 6"
    assert area_remap._expand_abbrev("Phường 10") == "Phường 10"
    assert _dia_chi("Lâm Đồng", "Phường 06") == ("Lâm Đồng", "Phường Cam Ly - Đà Lạt")


def test_dia_chi_dung_va_nuoc_ngoai_khong_doi():
    assert _dia_chi("Khánh Hòa", "Phường Bắc Nha Trang") == ("Khánh Hòa", "Phường Bắc Nha Trang")
    out = area_remap.remap_area({"quocGia": "Lào", "tinh": "Viêng Chăn", "xa": "P. Sisattanak", "diaChi": ""})
    assert (out["tinh"], out["xa"]) == ("Viêng Chăn", "P. Sisattanak")


def test_lam_dong_xa_lac_duong_moi_khong_doi_sang_lang_biang():
    """Xã Lạc Dương (mới) trùng tên thị trấn Lạc Dương cũ (→ Lang Biang). Giấy tờ sau sáp nhập ghi "Xã Lạc
    Dương", LLM cắt nhãn còn tên trần (có khi tự thêm huyện "Đà Lạt") → giữ xã mới; chỉ thị trấn hoặc kèm huyện
    Lạc Dương cũ mới ra Lang Biang."""

    def _xa(xa, huyen=None):
        return area_remap.remap_area({"tinh": "Lâm Đồng", "xa": xa}, huyen_hint=huyen)["xa"]

    assert _xa("Xã Lạc Dương") == "Xã Lạc Dương"
    assert _xa("Lạc Dương") == "Xã Lạc Dương"
    assert _xa("Lạc Dương", "Đà Lạt") == "Xã Lạc Dương"
    assert _xa("Đạ Nhim") == "Xã Lạc Dương"
    assert _xa("Thị trấn Lạc Dương") == "Phường Lang Biang - Đà Lạt"
    assert _xa("TT Lạc Dương") == "Phường Lang Biang - Đà Lạt"
    assert _xa("Lạc Dương", "Lạc Dương") == "Phường Lang Biang - Đà Lạt"
    assert _xa("Lạc Dương", "huyện Lạc Dương") == "Phường Lang Biang - Đà Lạt"
    assert _xa("Lát") == "Phường Lang Biang - Đà Lạt"


def test_quang_tri_xa_ai_tu_moi_khong_doi_sang_trieu_phong():
    """Xã Ái Tử (mới: Triệu Ái, Triệu Giang, Triệu Long) trùng tên thị trấn Ái Tử cũ. Đơn khuyết tật ghi "Xã Ái
    Tử", LLM cắt nhãn còn "Ái Tử" → trước đây ra Xã Triệu Phong theo dòng "Thị trấn Ái Tử". Người dùng chốt
    (10/12/2026) bỏ dòng thị trấn: mọi cách viết "Ái Tử" đều giữ Xã Ái Tử."""

    def _xa(xa, huyen=None):
        return area_remap.remap_area({"tinh": "Quảng Trị", "xa": xa}, huyen_hint=huyen)["xa"]

    assert _xa("Xã Ái Tử") == "Xã Ái Tử"
    assert _xa("Ái Tử") == "Xã Ái Tử"
    assert _xa("Ái Tử", "Triệu Phong") == "Xã Ái Tử"
    assert _xa("Xã Ái Tử", "huyện Triệu Phong") == "Xã Ái Tử"
    assert _xa("Thị trấn Ái Tử") == "Xã Ái Tử"
    assert _xa("Triệu Long") == "Xã Ái Tử"
    assert _xa("Xã Triệu Ái") == "Xã Ái Tử"
    assert _xa("Xã Triệu Thành") == "Xã Triệu Phong"
    full = area_remap.remap_area({"tinh": "Quảng Trị", "xa": "Ái Tử", "diaChi": "Thôn Phú Mỹ Kiên"})
    assert (full["xa"], full["diaChi"]) == ("Xã Ái Tử", "Thôn Phú Mỹ Kiên")
