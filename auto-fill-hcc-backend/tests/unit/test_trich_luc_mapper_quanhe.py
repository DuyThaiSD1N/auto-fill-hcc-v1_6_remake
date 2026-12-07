from app.pipelines.trich_luc.process.mapper import enrich


def _by_name(fields: list[dict]) -> dict[str, dict]:
    return {field["name"]: field for field in fields}


def test_trich_luc_maps_declaration_relationship_to_radio_label():
    result = _by_name(enrich([
        {"name": "ToKhai_LoaiSuKien", "value": "birth"},
        {"name": "ToKhai_HoTenNguoiDuocCap", "value": "TRẦN VĂN TRUNG"},
        {"name": "CopyRequest_QuanHe", "value": "Con đẻ"},
    ]))

    assert result["NYC_QuanHe"]["comp"] == "x-radio"
    assert result["NYC_QuanHe"]["value"] == "Con Đẻ"


def test_trich_luc_ambiguous_ba_relationship_ticks_khac_with_default():
    result = _by_name(enrich([
        {"name": "ToKhai_LoaiSuKien", "value": "birth"},
        {"name": "ToKhai_HoTenNguoiDuocCap", "value": "TRẦN VĂN TRUNG"},
        {"name": "CopyRequest_QuanHe", "value": "Ba"},
    ]))

    # "Ba" nhập nhằng (bố Nam bộ vs Bà) → không đoán vai, chỉ tick "Khác" kèm viền vàng.
    assert result["NYC_QuanHe"]["value"] == "Khác"
    assert result["NYC_QuanHe"].get("default") is True


# --- Form cũ eForm Bộ Tư pháp (key trich-luc-ks-eform) -------------------------------------------------------------

_EFORM_KEY = "trich-luc-ks-eform"


def _popup_detect_key(url: str) -> str | None:
    """Mô phỏng bước khớp URL của popup: urlScope chặn host trước, rồi mới xét urlIncludes (đã lower-case)."""
    from app.procedures.ke_khai_links import with_ke_khai_detect_urls
    from app.procedures.registry import public_list

    url = url.lower()
    for proc in with_ke_khai_detect_urls(public_list()):
        detect = proc.get("detect") or {}
        scope = detect.get("urlScope") or []
        if scope and not any(s and str(s).lower() in url for s in scope):
            continue
        if any(u and str(u).lower() in url for u in detect.get("urlIncludes") or []):
            return proc["key"]
    return None


def test_eform_cu_noi_ve_pipeline_trich_luc():
    from app.pipelines.trich_luc.attach import plan as old_attach
    from app.pipelines.trich_luc.process import run as old_run
    from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure

    entry = get_procedure(_EFORM_KEY)
    assert entry["formVariantOf"] == "trich-luc-ks"
    assert entry["hasAttachmentStep"] is True and entry["supportsSplitDocuments"] is True
    assert entry["collectFormContext"] is True
    assert get_pipeline(_EFORM_KEY) is old_run
    assert get_attach_pipeline(_EFORM_KEY) is old_attach
    # Key gốc vẫn chạy Cổng DVC quốc gia mới.
    assert get_pipeline("trich-luc-ks") is not old_run


def test_eform_cu_nhan_dien_theo_url_moj_khong_tranh_voi_dvc_moi():
    moj = "https://dichvucongnganhtuphap.moj.gov.vn/nop-ho-so/100002?tinhThanhId=1&maThuTuc=2.000635&MaDVC=2.000635.01"
    assert _popup_detect_key(moj) == _EFORM_KEY
    dvc_moi = "https://dichvucong.gov.vn/nop-ho-so?formalityId=019d2bfd-867c-72db-b6a7-dcbd8c763807"
    assert _popup_detect_key(dvc_moi) == "trich-luc-ks"


def test_eform_cu_chi_cho_auto_fill_khong_len_tro_ly():
    from app.channels.handfree.procedure_registry import PROCEDURES as HANDFREE_PROCEDURES

    assert all(p.get("key") != _EFORM_KEY for p in HANDFREE_PROCEDURES)


# --- Ô vợ/chồng của trích lục kết hôn (mẫu TrichLucV4: HoTenVoChong / NgaySinhVoChong) -----------------------------

_OPTIONS = {"formContext": {"applicantFullname": "NGUYỄN VĂN NỘP", "applicantIdentityNumber": "001204000001"}}
# req_8ab5b7ddb392: tờ khai cấp bản sao giấy kết hôn cho chính người vợ, "Thông tin khác: Chồng: ... năm sinh: 1985".
_TO_KHAI_KET_HON = {
    "TkNyc_HoTen": "Nguyễn Thị Vợ", "TkNyc_SoGiayToTuyThan": "068188000001",
    "ToKhai_LoaiSuKien": "marriage", "ToKhai_TenGiayTo": "Giấy đăng kí kết hôn",
    "ToKhai_HoTenNguoiDuocCap": "Nguyễn Thị Vợ", "ToKhai_NgaySinh": "10/08/1988",
    "ToKhai_SoDinhDanh": "068188000001", "ToKhai_CoQuanDangKy": "UBND phường 10",
    "ToKhai_So": "54", "ToKhai_NgayDangKy": "17/07/2017", "CopyRequest_QuanHe": "Vợ",
    "HoTich_LoaiSuKien": "marriage", "HoTich_TenGiayTo": "Giấy đăng kí kết hôn",
    "HoTich_HoTenNguoiDuocDangKy": "Nguyễn Thị Vợ", "HoTich_NguoiThan": [{"quanHe": "Chồng", "hoTen": "Trần Văn Chồng", "soGiayTo": ""}],
}


def _enrich_values(values: dict) -> list[dict]:
    return enrich([{"name": k, "value": v} for k, v in values.items()], _OPTIONS)


def test_ket_hon_lay_vo_chong_tu_dong_nguoi_than_khi_agent_khong_tra_o_rieng():
    out = _enrich_values(_TO_KHAI_KET_HON)
    by = _by_name(out)
    # Ô trần trong khối ThongTinVoChong (không có thẻ x-input bọc), khối dựng sau khi chọn loại việc.
    assert by["HoTenVoChong"] == {"name": "HoTenVoChong", "comp": "raw", "value": "TRẦN VĂN CHỒNG", "waitMs": 3000}
    # Tờ khai chỉ ghi năm sinh → ô lịch để trống.
    assert "NgaySinhVoChong" not in by
    names = [f["name"] for f in out]
    assert names.index("HoSo_LoaiYeuCau") < names.index("HoTenVoChong")


def test_ket_hon_o_rieng_vo_chong_thang_va_ngay_sinh_du_thi_dien():
    values = {**_TO_KHAI_KET_HON, "VoChong_HoTen": "Trần Văn Chồng Hai", "VoChong_NgaySinh": "3/4/1985"}
    by = _by_name(_enrich_values(values))
    assert by["HoTenVoChong"]["value"] == "TRẦN VĂN CHỒNG HAI"
    assert by["NgaySinhVoChong"] == {"name": "NgaySinhVoChong", "comp": "x-date", "value": "03/04/1985"}


def test_vo_chong_trung_nguoi_duoc_cap_thi_bo():
    values = {**_TO_KHAI_KET_HON, "VoChong_HoTen": "NGUYỄN THỊ VỢ", "VoChong_NgaySinh": "10/08/1988"}
    by = _by_name(_enrich_values(values))
    assert "HoTenVoChong" not in by and "NgaySinhVoChong" not in by


def test_trich_luc_khac_ket_hon_khong_tra_o_vo_chong():
    values = {**_TO_KHAI_KET_HON, "ToKhai_LoaiSuKien": "birth", "ToKhai_TenGiayTo": "Giấy khai sinh",
              "VoChong_HoTen": "Trần Văn Chồng"}
    assert "HoTenVoChong" not in _by_name(_enrich_values(values))


def test_doi_vai_vo_chong_thi_o_vo_chong_la_nguoi_agent_chon_nham():
    # Không có tờ khai, agent chọn người chồng làm người được đăng ký dù người đăng nhập là người vợ.
    options = {"formContext": {"applicantFullname": "NGUYỄN THỊ VỢ", "applicantIdentityNumber": "068188000001"}}
    values = {
        "Nyc_HoTen": "NGUYỄN THỊ VỢ", "Nyc_SoDinhDanh": "068188000001", "Nyc_NgaySinh": "10/08/1988",
        "HoTich_LoaiSuKien": "marriage", "HoTich_TenGiayTo": "Giấy chứng nhận kết hôn",
        "HoTich_HoTenNguoiDuocDangKy": "Trần Văn Chồng", "HoTich_NgaySinh": "05/06/1985",
        "HoTich_SoDinhDanh": "068085000002", "HoTich_CoQuanDangKy": "UBND phường 10", "HoTich_So": "54",
        "HoTich_NguoiThan": [{"quanHe": "Vợ", "hoTen": "Nguyễn Thị Vợ", "soGiayTo": "068188000001"}],
        "VoChong_HoTen": "Nguyễn Thị Vợ", "VoChong_NgaySinh": "10/08/1988",
    }
    by = _by_name(enrich([{"name": k, "value": v} for k, v in values.items()], options))
    assert by["NDK_HoVaTen"]["value"] == "NGUYỄN THỊ VỢ"
    assert by["HoTenVoChong"]["value"] == "TRẦN VĂN CHỒNG"
    assert by["NgaySinhVoChong"]["value"] == "05/06/1985"


def test_tu_xin_trich_luc_ket_hon_cua_minh_qua_tai_khoan_nguoi_khac():
    """req_f88d18f33588: người vợ tự xin bản sao giấy kết hôn của mình, tờ khai ghi quan hệ "Vợ", hồ sơ chỉ một CCCD
    (agent chép vào cả Nyc_* lẫn ChuThe_*), tài khoản VNeID là người khác."""
    values = {
        **_TO_KHAI_KET_HON,
        "TkNyc_HoTen": "Nguyễn Thị Vợ", "TkNyc_SoGiayToTuyThan": "068188000001",
        "HoTich_SoDinhDanh": "068188000001", "HoTich_SoGiayToTuyThan": "068188000001",
        "Nyc_HoTen": "NGUYỄN THỊ VỢ", "Nyc_SoDinhDanh": "068188000001", "Nyc_NgaySinh": "10/08/1988",
        "Nyc_NgayCap": "06/06/2023", "Nyc_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
        "ChuThe_HoTen": "NGUYỄN THỊ VỢ", "ChuThe_SoDinhDanh": "068188000001", "ChuThe_NgaySinh": "10/08/1988",
        "ChuThe_NgayCap": "06/06/2023",
    }
    options = {"formContext": {"applicantFullname": "NGUYỄN VĂN NỘP", "applicantIdentityNumber": "001204000001",
                               "applicantBirthday": "11/08/2004", "applicantIdDate": "10/04/2021"}}
    by = _by_name(enrich([{"name": k, "value": v} for k, v in values.items()], options))
    assert by["NYC_QuanHe"]["value"] == "Bản thân"
    assert by["NgaySinhC"] == {"name": "NgaySinhC", "comp": "x-date", "value": "10/08/1988", "aliases": ["NYC_NgaySinh"]}
    assert by["NgayCapDDC"]["value"] == "06/06/2023"
    assert by["HoVaTenC"]["value"] == by["NDK_HoVaTen"]["value"] == "NGUYỄN THỊ VỢ"
    assert by["NDK_NgayCap"]["value"] == "06/06/2023"
    assert by["NDK_NoiCap"]["value"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"


def test_khong_co_the_thi_ngay_sinh_nguoi_yeu_cau_theo_to_khai():
    values = {**_TO_KHAI_KET_HON, "TkNyc_NgaySinh": "10/08/1988"}
    assert _by_name(_enrich_values(values))["NgaySinhC"]["value"] == "10/08/1988"


# --- Ô cha / mẹ của bản sao Giấy khai sinh (khối ThongTinChaMe: HoTenCha / HoTenMe) ------------------------------

# req_8ccc50f1e6e5: tờ khai cấp bản sao giấy khai sinh, "Thông tin khác: Hồ Văn Cha - 73, 1973 Huỳnh Thị Mẹ 8, 9, 1983".
_TO_KHAI_KHAI_SINH = {
    "TkNyc_HoTen": "Hồ Văn Cha", "TkNyc_SoGiayToTuyThan": "068073000001",
    "ToKhai_LoaiSuKien": "birth", "ToKhai_TenGiayTo": "Giấy khai sinh",
    "ToKhai_HoTenNguoiDuocCap": "Hồ Thị Con", "ToKhai_NgaySinh": "30/01/2007", "ToKhai_SoDinhDanh": "068307000002",
    "ToKhai_CoQuanDangKy": "UBND phường 1", "ToKhai_So": "96", "ToKhai_NgayDangKy": "06/06/2007",
    "Cha_HoTen": "Hồ Văn Cha", "Me_HoTen": "Huỳnh Thị Mẹ",
}


def test_khai_sinh_dien_ho_ten_cha_me_sau_loai_viec():
    out = _enrich_values(_TO_KHAI_KHAI_SINH)
    by = _by_name(out)
    assert by["HoTenCha"] == {"name": "HoTenCha", "comp": "raw", "value": "HỒ VĂN CHA", "waitMs": 3000}
    assert by["HoTenMe"] == {"name": "HoTenMe", "comp": "raw", "value": "HUỲNH THỊ MẸ", "waitMs": 3000}
    names = [f["name"] for f in out]
    assert names.index("HoSo_LoaiYeuCau") < names.index("HoTenCha") < names.index("HoTenMe")
    assert "HoTenVoChong" not in by


def test_khai_sinh_cha_me_lay_tu_dong_nguoi_than_cua_giay_khai_sinh():
    values = {k: v for k, v in _TO_KHAI_KHAI_SINH.items() if k not in ("Cha_HoTen", "Me_HoTen")}
    values.update({"HoTich_LoaiSuKien": "birth", "HoTich_HoTenNguoiDuocDangKy": "Hồ Thị Con",
                   "HoTich_NguoiThan": [{"quanHe": "người cha", "hoTen": "Hồ Văn Cha"},
                                        {"quanHe": "Mẹ", "hoTen": "Huỳnh Thị Mẹ"}]})
    by = _by_name(_enrich_values(values))
    assert by["HoTenCha"]["value"] == "HỒ VĂN CHA" and by["HoTenMe"]["value"] == "HUỲNH THỊ MẸ"


def test_ket_hon_khong_tra_o_cha_me():
    by = _by_name(_enrich_values({**_TO_KHAI_KET_HON, "Cha_HoTen": "Hồ Văn Cha"}))
    assert "HoTenCha" not in by and "HoTenMe" not in by


def test_quan_he_ba_ma_nguoi_yeu_cau_trung_ten_cha_thi_tick_bo_de():
    # Tờ khai ghi tên viết tay lệch ("Hồ Văn Anh") nhưng thẻ của người yêu cầu in đúng tên người cha.
    values = {**_TO_KHAI_KHAI_SINH, "TkNyc_HoTen": "Hồ Văn Anh", "CopyRequest_QuanHe": "Ba",
              "Nyc_HoTen": "HỒ VĂN CHA", "Nyc_SoDinhDanh": "068073000001"}
    quanhe = _by_name(_enrich_values(values))["NYC_QuanHe"]
    assert quanhe["value"] == "Bố Đẻ" and quanhe.get("default") is True


def test_quan_he_ba_khong_trung_cha_me_van_la_khac():
    values = {**_TO_KHAI_KHAI_SINH, "TkNyc_HoTen": "Hồ Văn Khác", "CopyRequest_QuanHe": "Ba"}
    assert _by_name(_enrich_values(values))["NYC_QuanHe"]["value"] == "Khác"
