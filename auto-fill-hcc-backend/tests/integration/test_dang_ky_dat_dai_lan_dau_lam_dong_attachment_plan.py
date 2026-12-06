"""Đính kèm [Lâm Đồng] Đăng ký đất đai cấp GCN lần đầu (1.116360).

Bảng thành phần hồ sơ đổi theo Quyết định 40/2026/QĐ-UBND: 20 dòng, Đơn Mẫu 15 xuống STT 19.
Khoá lại slotIndex từng nhóm + luật "thuần LLM, không bỏ sót file nào".
"""

import inspect

from app.pipelines.dang_ky_dat_dai_lan_dau_lam_dong.attach.dinh_kem_khong_tach import planner

# STT (1-based) từng dòng của bảng trên cổng mà planner dùng tới — slotIndex = STT − 1.
_STT = {
    "g_origin": 1,
    "g_household": 8,
    "g_survey": 14,
    "g_finance": 16,
    "g_representation": 18,
    "g_application": 19,
}


def _files(names):
    return [{"name": n, "type": "application/pdf"} for n in names]


def _llm(*types):
    return {i: {"type": t, "documentName": ""} for i, t in enumerate(types)}


def test_slot_index_dung_bang_20_dong_cua_cong():
    for group_key, stt in _STT.items():
        assert planner._GROUPS[group_key]["slotIndex"] == stt - 1, group_key
    assert set(planner._GROUPS) == set(_STT)


def test_don_mau_15_vao_stt_19_khong_con_dong_dau_bang():
    items, _, _ = planner.build_plan_items(_files(["don.pdf"]), [], _llm("application"))

    assert len(items) == 1
    assert items[0]["slotIndex"] == 18
    assert items[0]["target"] == "fixed-slot"
    assert "Mẫu số 15" in items[0]["componentName"]


def test_uy_quyen_vao_o_van_ban_dai_dien_stt_18():
    """Ủy quyền có dòng riêng trên cổng ("Văn bản về việc đại diện…"), không dùng chung ô với Đơn."""
    items, _, _ = planner.build_plan_items(
        _files(["don.pdf", "uy-quyen.pdf"]), [], _llm("application", "authorization")
    )

    by_file = {i["fileName"]: i["slotIndex"] for i in items}
    assert by_file == {"don.pdf": 18, "uy-quyen.pdf": 17}
    uy_quyen = next(i for i in items if i["fileName"] == "uy-quyen.pdf")
    assert uy_quyen["slotKey"] == "g_representation"
    assert "thông qua người đại diện" in uy_quyen["componentName"]
    # Mỗi file 1 attachment riêng → FE KHÔNG gộp PDF.
    assert all(i["sourceFileIndexes"] == [i["fileIndex"]] for i in items)


def test_cccd_va_tai_lieu_la_van_o_don_khong_theo_uy_quyen():
    items, _, _ = planner.build_plan_items(
        _files(["cccd.pdf", "la.pdf"]), [], _llm("identity", "other")
    )

    assert {i["slotIndex"] for i in items} == {18}


def test_bon_tuyen_duong_dung_o():
    """Bộ 4 giấy tờ điển hình: đơn → 19, ủy quyền → 18, trích đo → 14, tài sản riêng → 8."""
    names = ["uy-quyen.pdf", "manh-trich-do.pdf", "don-mau-15.pdf", "tai-san-rieng.pdf"]
    items, _, _ = planner.build_plan_items(
        _files(names), [], _llm("authorization", "survey_adjust", "application", "household_rights")
    )

    by_file = {i["fileName"]: i["slotIndex"] for i in items}
    assert by_file == {
        "don-mau-15.pdf": 18,
        "uy-quyen.pdf": 17,
        "manh-trich-do.pdf": 13,
        "tai-san-rieng.pdf": 7,
    }
    assert len(items) == len(names)
    # 4 file → 4 ô khác nhau, không dồn chung dòng nào.
    assert len({i["slotIndex"] for i in items}) == 4


def test_tai_san_rieng_khong_roi_vao_o_nguon_goc():
    items, _, _ = planner.build_plan_items(_files(["tai-san-rieng.pdf"]), [], _llm("household_rights"))

    assert items[0]["slotIndex"] == 7
    assert "thành viên có chung quyền sử dụng đất" in items[0]["componentName"]


def test_nguon_goc_va_bien_lai_dung_o():
    items, _, _ = planner.build_plan_items(
        _files(["nguon-goc.pdf", "bien-lai.pdf"]), [], _llm("origin_doc", "tax_receipt")
    )

    by_file = {i["fileName"]: i["slotIndex"] for i in items}
    assert by_file == {"nguon-goc.pdf": 0, "bien-lai.pdf": 15}


def test_ba_loai_ban_ve_chung_o_manh_trich_do():
    items, _, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf", "c.pdf"]), [], _llm("survey_adjust", "map_extract", "boundary_desc")
    )

    assert {i["slotIndex"] for i in items} == {13}


def test_khong_ro_loai_van_dinh_vao_o_don_khong_bo_sot():
    names = ["la-1.pdf", "don.pdf", "la-2.pdf"]
    items, warnings, _ = planner.build_plan_items(_files(names), [], _llm("other", "application", "other"))

    assert sorted(i["fileIndex"] for i in items) == [0, 1, 2]
    assert {i["slotIndex"] for i in items} == {18}
    assert any("không bỏ sót" in w or "Chưa nhận ra loại" in w for w in warnings)
    # Không có tiêu đề LLM → tên tệp bỏ đuôi (cảnh báo đã nêu tên tệp để cán bộ soát), không "Tài liệu khác".
    unknown = [i for i in items if i["fileName"].startswith("la-")]
    assert [i["documentName"] for i in unknown] == ["la-1", "la-2"]


def test_giay_la_lay_tieu_de_llm_va_ten_trung_danh_so():
    names = ["a.pdf", "b.pdf", "c.pdf"]
    llm = {i: {"type": "other", "documentName": "Biên bản họp gia đình"} for i in range(2)}
    llm[2] = {"type": "other", "documentName": "SƠ ĐỒ NHÀ (bản vẽ).pdf"}
    items, _, classified = planner.build_plan_items(_files(names), [], llm)

    assert [i["documentName"] for i in items] == ["Biên bản họp gia đình", "Biên bản họp gia đình 2", "SƠ ĐỒ NHÀ bản vẽ"]
    assert [row["documentName"] for row in classified] == [i["documentName"] for i in items]


def test_llm_chet_van_dinh_du_file():
    names = ["a.pdf", "b.pdf", "c.pdf"]
    items, warnings, _ = planner.build_plan_items(_files(names), [], {})

    assert sorted(i["fileIndex"] for i in items) == [0, 1, 2]
    assert {i["slotIndex"] for i in items} == {18}
    assert warnings


def test_thuan_llm_khong_con_luoi_keyword():
    """Planner không tự đoán loại từ OCR — phân loại là việc của LLM; ngoại lệ duy nhất là tiêu đề Mẫu 15a/b/c."""
    for name in ("_rule_doc_type", "_looks_like_identity", "_has_any"):
        assert not hasattr(planner, name), f"{name} phải bị gỡ khỏi planner"
    src = inspect.getsource(planner.build_plan_items)
    assert "_danh_sach_kem_don" in src
    # OCR có nội dung dễ gây nhầm nhưng LLM đã xác định loại → planner phải nghe LLM.
    ocr = [{"name": "uy-quyen.pdf", "text": "GIẤY ỦY QUYỀN ... theo Mảnh trích đo địa chính số 497-2019"}]
    items, _, _ = planner.build_plan_items(_files(["uy-quyen.pdf"]), ocr, _llm("authorization"))
    assert items[0]["slotIndex"] == 17


_TEN_15A = "Danh sách người cùng sử dụng đất Mẫu số 15a"
# OCR bảng Mẫu 15a (dữ liệu bịa): bảng nhiều cột, có cột "Căn cước công dân" → LLM hay gọi nhầm CCCD.
_OCR_15A = (
    "───── Trang 1/1 ─────\nMẫu số 15a. Danh sách những người sử dụng đất, Sở chung thửa đất, "
    "CĂN CƯỚC (Kèm theo: Giấy tờ pháp nhân, Cơ quan cấp) Ngày, tháng, năm cấp Số 001090000001 - "
    "01-01-2020 Bộ công an Căn cước công dân (1) (2) (3) (4) (5)"
)
_OCR_DON = (
    "───── Trang 1/2 ─────\nMẫu số 15. Đơn đăng ký đất đai, tài sản gắn liền với đất\n"
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\n"
    "ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT\nKính gửi: Ủy ban nhân dân Phường A.\n"
    "1. Người sử dụng đất: (Trường hợp nhiều người cùng sử dụng đất thì kê khai theo Mẫu số 15a)"
)


def test_mau_15a_luon_mot_ten_du_llm_goi_cccd_hay_tai_lieu_khac():
    """12/11/2026: cùng tệp Mẫu 15a, LLM lúc trả identity ("Căn cước công dân"), lúc other ("Tài liệu khác - …"),
    lúc application với tên tự đặt → nay luôn một tên cố định, vào ô Đơn, không cảnh báo chưa nhận ra loại."""
    names = ["don.pdf", "ds.pdf"]
    ocr = [{"name": "don.pdf", "text": _OCR_DON}, {"name": "ds.pdf", "text": _OCR_15A}]
    for llm_type, llm_name in (
        ("identity", "Căn cước công dân"),
        ("other", "Danh sách những người sử dụng đất Mẫu 15a"),
        ("application", "Danh sách người sử dụng đất Mẫu 15a"),
        ("", ""),
    ):
        llm = {0: {"type": "application", "documentName": "Đơn đăng ký đất đai Mẫu số 15"},
               1: {"type": llm_type, "documentName": llm_name}}
        items, warnings, classified = planner.build_plan_items(_files(names), ocr, llm)
        ds = next(i for i in items if i["fileName"] == "ds.pdf")
        assert ds["documentName"] == ds["detectedType"] == _TEN_15A, llm_type
        assert ds["slotIndex"] == 18 and ds["slotKey"] == "g_application"
        assert not any("Chưa nhận ra loại" in w for w in warnings), llm_type
        assert next(c for c in classified if c["fileName"] == "ds.pdf")["docType"] == "application"
        # Đơn mở đầu "Mẫu số 15." và chỉ nhắc 15a trong thân → giữ tên LLM, xếp trước bảng 15a.
        don = next(i for i in items if i["fileName"] == "don.pdf")
        assert don["documentName"] == "Đơn đăng ký đất đai Mẫu số 15"
        assert [i["fileName"] for i in items] == ["don.pdf", "ds.pdf"]


def test_don_mat_tieu_de_mau_15_nhac_15a_sau_kinh_gui_khong_bi_doi_ten():
    text = _OCR_DON.replace("Mẫu số 15. Đơn đăng ký đất đai, tài sản gắn liền với đất\n", "")
    assert planner._danh_sach_kem_don(text) is None
    assert planner._danh_sach_kem_don(_OCR_DON) is None


def test_nhan_tieu_de_mau_15b_15c_va_chu_hoa():
    assert planner._danh_sach_kem_don("MẪU SỐ 15B. DANH SÁCH CÁC THỬA ĐẤT") == "b"
    assert planner._danh_sach_kem_don("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nMẫu 15c Danh sách nhà ở") == "c"
    assert planner._danh_sach_kem_don("Mẫu số 15 Bộ hồ sơ") is None
    assert planner._danh_sach_kem_don("Mẫu số 150a") is None
    assert planner._danh_sach_kem_don("") is None


def test_slot_key_khong_trung_keyword_extension():
    """slotKey cố ý KHÔNG nằm trong FIXED_SLOT_KEYWORDS (content.js) → FE dùng thẳng slotIndex."""
    from pathlib import Path

    content = Path(__file__).resolve().parents[3] / "auto-fill-hcc-extension" / "content.js"
    if not content.exists():  # repo backend đứng một mình
        return
    text = content.read_text(encoding="utf-8")
    block = text.split("FIXED_SLOT_KEYWORDS = {", 1)[1].split("};", 1)[0]
    for group_key in planner._GROUPS:
        assert f"{group_key}:" not in block, group_key


def test_prompt_co_bay_va_rang_buoc_khong_bo_sot():
    from app.pipelines.dang_ky_dat_dai_lan_dau_lam_dong.attach.dinh_kem_khong_tach.prompt import (
        SYSTEM_PROMPT,
        build_user_prompt,
    )

    assert "household_rights" in SYSTEM_PROMPT
    assert "TUYỆT ĐỐI KHÔNG BỎ SÓT" in SYSTEM_PROMPT
    assert "KHÔNG BỊA" in SYSTEM_PROMPT
    # Hai bẫy gây phân loại sai trên bộ giấy tờ đất đai.
    assert "NHẮC TỚI MẢNH TRÍCH ĐO ≠ LÀ MẢNH TRÍCH ĐO" in SYSTEM_PROMPT
    assert "TÀI SẢN RIÊNG ≠ NGUỒN GỐC ĐẤT" in SYSTEM_PROMPT
    # Prompt mô tả theo TÊN Ô, không hardcode số dòng (bảng đã đổi một lần rồi).
    assert "STT 19" not in SYSTEM_PROMPT
    assert "3 phần tử" in build_user_prompt([{"index": i, "text": ""} for i in range(3)])
    # Tên bảng kèm Đơn trong prompt trùng tên cố định của planner (LLM và planner ra cùng một tên).
    for ten in planner._DANH_SACH_KEM_DON.values():
        assert f'"{ten}"' in SYSTEM_PROMPT
    assert "KHÔNG phải identity" in SYSTEM_PROMPT


def test_dien_don_tu_nop_bam_nut_nguoi_nop_la_chu_ho_so():
    """Phần điền (process mapper): tự nộp → điền Phần I + thửa đất, bấm data[BUTTON3] chép xuống Phần III. Dữ liệu bịa."""
    from app.pipelines.dang_ky_dat_dai_lan_dau_lam_dong.process import mapper

    raw = [
        {"name": "Nguoi_HoTen", "value": "Nguyễn Văn An"},
        {"name": "Nguoi_SoDinhDanh", "value": "001090000001"},
        {"name": "Nguoi_NgaySinh", "value": "01/02/1990"},
        {"name": "Nguoi_GioiTinh", "value": "Nam"},
        {"name": "Nguoi_DienThoai", "value": "0900000001"},
        {"name": "Nguoi_ThuongTru", "value": {"quocGia": "Việt Nam", "tinh": "Lâm Đồng", "xa": "Phường Xuân Hương - Đà Lạt",
                                              "chiTietDuoiXa": "Số 1 đường A"}},
        {"name": "ThuaDat_DiaChi", "value": {"tinh": "Lâm Đồng", "xa": "Phường Xuân Hương - Đà Lạt"}},
    ]
    fields, warnings = mapper.enrich(raw, {})
    by_name = {f["name"]: f["value"] for f in fields}
    assert by_name["data[fullname]"] == "Nguyễn Văn An"
    assert by_name["data[identityNumber]"] == "001090000001"
    assert by_name["data[phoneNumber]"] == "0900000001"
    assert by_name["data[province2]"] and by_name["data[village2]"]
    assert by_name["data[BUTTON3]"] is True and "data[ownerFullname]" not in by_name
    assert not warnings


def test_tro_ly_mo_rieng_lam_dong_cung_key_voi_loi():
    """Trợ lý (12/11/2026): cùng key lõi → process/attach tự nối; chỉ tài khoản Lâm Đồng thấy; luồng iGate 4 bước."""
    from app.channels.handfree import procedure_registry as handfree
    from app.pipelines.dang_ky_dat_dai_lan_dau_lam_dong.attach import planner as dieu_phoi
    from app.procedures import registry as core

    key = "dang-ky-dat-dai-lan-dau-lam-dong"
    proc = handfree.get_procedure(key)
    assert handfree.get_pipeline(key) is core.get_pipeline(key)
    # Registry trỏ bộ điều phối tách / không tách (03/12/2026), không trỏ thẳng planner không tách.
    assert handfree.get_attach_pipeline(key) is core.get_attach_pipeline(key) is dieu_phoi.plan
    assert proc["provinceOnly"] == ["lamdong"] and proc["bxdFlow"]["capability"] == "supportsBxdFlowLamDong"
    assert "1.116360" in proc["detect"]["textIncludes"] and proc["detect"]["urlScope"] == ["lamdong.gov.vn"]
    assert handfree.is_visible_in_province(proc, "lamdong")
    assert not handfree.is_visible_in_province(proc, "khanhhoa")
