"""[Bộ VHTTDL] Thủ tục công nhận hạng cơ sở lưu trú du lịch hạng 1–3 sao (mã 1.004594).

Khóa theo file mapping "Mapping - Cong nhan hang co so luu tru du lich - BVHTTDL" + ảnh ánh xạ đính kèm:
  - process: Đơn Mẫu số 07 mục I–III vào các khối cơ sở lưu trú / cơ sở vật chất / nhân viên; 4 ô tích cam kết; khối
    người nộp chỉ điền từ CCCD của chính người nộp (hoặc ngày sinh người đại diện khi tài khoản trùng số định danh); số
    máy bàn không vào ô số điện thoại người nộp; biên lai = doanh nghiệp, đủ 5 ô mới điền; nhãn lặp giữa các khối KHÔNG
    được gửi section rỗng (engine sẽ điền nhầm ô khối người nộp);
  - attach: bảng 4 dòng thứ tự trang (3)(4)(1)(2); bộ hồ sơ gộp một tệp có trang bìa → đính chung 4 dòng; trang bìa lẻ
    (bật tách) đi cùng dòng Đơn; tách giấy tờ khoá ở test_vhttdl_tach_giay_to.py.

Dữ liệu trong test là PLACEHOLDER, không phải hồ sơ thật.
"""

import base64

import fitz

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.cong_nhan_hang_co_so_luu_tru_du_lich.attach.dinh_kem_khong_tach import planner
from app.pipelines.cong_nhan_hang_co_so_luu_tru_du_lich.process import mapper
from app.pipelines.cong_nhan_hang_co_so_luu_tru_du_lich.process.prompt import EXTRA_RULES
from app.pipelines.cong_nhan_hang_co_so_luu_tru_du_lich.process.schema import (
    ALLOWED,
    S_ANY,
    S_BL,
    S_CS,
    S_NOP,
    S_NV,
    S_VC,
    UI_FIELDS,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure

KEY = "cong-nhan-hang-co-so-luu-tru-du-lich"
GD_ID = "001080000001"
NOP_ID = "001090000009"


def _facts(**extra) -> list[dict]:
    base = {
        "DaiDien_HoTen": "NGUYỄN VĂN MẪU",
        "DaiDien_SoCccd": GD_ID,
        "DaiDien_NgaySinh": "15/08/1980",
        "DoanhNghiep_Ten": "CÔNG TY TNHH DU LỊCH MẪU",
        "CoSo_Loai": "Khách sạn",
        "CoSo_Ten": "Khách sạn Mẫu Riverside (Mau Riverside Hotel)",
        "CoSo_DiaChi": "Số 1 đường Mẫu, phường Hoa Lư, tỉnh Ninh Bình.",
        "CoSo_DienThoai": "0229 3 000 001",
        "CoSo_Fax": "0229 3 000 002",
        "CoSo_Email": "info@khachsanmau.vn",
        "CoSo_Website": "www.khachsanmau.vn",
        "Gcn_So": "2700000001",
        "Gcn_CoQuanCap": "Phòng Đăng ký kinh doanh – Sở Tài chính tỉnh Ninh Bình",
        "CamKet_AnNinh": "Giấy chứng nhận số 01/GCN-PC06 do Công an tỉnh cấp",
        "CamKet_Pccc": "Văn bản nghiệm thu PCCC số 02/NT-PCCC",
        "CamKet_MoiTruong": "Giấy phép môi trường số 03/GPMT-UBND",
        "CamKet_Attp": "Giấy chứng nhận ATTP số 04/2025/ATTP-CNĐK",
        "VonDauTuBanDau": "85.000.000.000 đồng (Tám mươi lăm tỷ đồng)",
        "VonDauTuNangCap": "12.500.000.000 đồng",
        "DienTichMatBang": "2.450",
        "DienTichXayDung": "1.380",
        "TongSoBuong": "62 buồng (128 giường)",
        "BangBuong": "Superior: 24 – 1.200.000; Suite: 2 – 3.800.000",
        "DichVu": "- Lưu trú; lễ tân 24/24 giờ.\n  - Nhà hàng Á – Âu 150 chỗ.  \n\n- Bể bơi ngoài trời.",
        "NV_TongSo": "46 người",
        "NV_BanGiamDoc": "3", "NV_LeTan": "8", "NV_Bep": "9", "NV_Buong": "12", "NV_BanBar": "8",
        "NV_BoPhanKhac": "6",
        "TD_TrenDaiHoc": "1 (người)", "TD_DaiHoc": "12 (người)", "TD_CaoDang": "10", "TD_TrungCap": "13",
        "TD_SoCap": "7", "TD_Thpt": "3", "ChungChiKhac": "29 (người)",
        "DaoTaoNghiepVu": "93,5% (43/46 người)",
        "DaoTaoNgoaiNgu": "60,9% (28/46 người)",
        "HangDeNghi": "Khách sạn 3 sao (hạng ba sao)",
    }
    base.update(extra)
    return [{"name": n, "value": v} for n, v in base.items() if v is not None]


def _ui(fields: list[dict]) -> dict:
    return {(f["section"], f["name"]): f for f in fields}


def _ctx(identity: str | None) -> dict:
    return {"formContext": {"identityNumber": identity}} if identity else {}


# ---------------------------------------------------------------- schema


def test_nhan_lap_giua_cac_khoi_khong_gui_section_rong():
    """Section rỗng khớp lỏng MỌI khối → nhãn có ở khối khác mà gửi rỗng sẽ điền vào ô khối người nộp / biên lai."""
    labels_other = {label for section, label, *_ in UI_FIELDS if section != S_ANY}
    labels_any = [label for section, label, *_ in UI_FIELDS if section == S_ANY]
    assert len(labels_any) == len(set(labels_any))
    assert not labels_other & set(labels_any)
    keys = [(section, label) for section, label, *_ in UI_FIELDS]
    assert len(keys) == len(set(keys))


def test_khong_khai_o_cong_khoa_va_khoi_uy_quyen():
    khai = {label for _, label, *_ in UI_FIELDS}
    assert "Tên người nộp / Tên đơn vị" not in khai
    assert "CMND/Hộ chiếu/MST Doanh nghiệp" not in khai
    assert "Địa chỉ hành chính" not in khai
    assert "Tên người / Đơn vị ủy quyền" not in khai


# ---------------------------------------------------------------- process


def test_ho_so_mau_dien_co_so_vat_chat_va_nhan_vien():
    fields, warnings = mapper.enrich(_facts(), _ctx(NOP_ID))
    ui = _ui(fields)
    val = {k: f["value"] for k, f in ui.items()}

    assert val[(S_ANY, "Loại cơ sở lưu trú du lịch")] == "Khách sạn"
    assert val[(S_ANY, "Tên cơ sở lưu trú du lịch")] == "Khách sạn Mẫu Riverside (Mau Riverside Hotel)"
    # Nhãn lặp: gửi cụm đoán + ô mốc duy nhất đứng trước.
    assert val[(S_CS, "Địa chỉ")] == "Số 1 đường Mẫu, phường Hoa Lư, tỉnh Ninh Bình"
    assert ui[(S_CS, "Địa chỉ")]["after"] == ["Tên cơ sở lưu trú du lịch"]
    assert ui[(S_CS, "Email")]["after"] == ["Fax"]
    assert val[(S_ANY, "Điện thoại")] == "0229 3 000 001"
    assert val[(S_ANY, "Giấy chứng nhận đăng ký doanh nghiệp/hộ kinh doanh số")] == "2700000001"
    assert "Giấy chứng nhận đăng ký doanh nghiệp" in ui[(S_ANY, "Giấy chứng nhận đăng ký doanh nghiệp/hộ kinh doanh số")]["aliases"]
    assert val[(S_ANY, "Tổng vốn đầu tư ban đầu")] == "85.000.000.000 đồng (Tám mươi lăm tỷ đồng)"
    assert val[(S_ANY, "Tổng diện tích mặt bằng (m2)")] == "2.450"

    assert val[(S_VC, "Tổng số")] == "62"
    assert ui[(S_VC, "Tổng số")]["after"] == ["Tổng diện tích mặt bằng xây dựng (m2)"]
    assert val[(S_NV, "Tổng số")] == "46"
    assert val[(S_ANY, "Dịch vụ có trong cơ sở lưu trú du lịch")] == (
        "- Lưu trú; lễ tân 24/24 giờ.\n- Nhà hàng Á – Âu 150 chỗ.\n- Bể bơi ngoài trời.")
    assert (val[(S_ANY, "Trên đại học")], val[(S_ANY, "Đại học")]) == ("1", "12")
    assert val[(S_ANY, "Bàn, bar")] == "8" and val[(S_ANY, "Chứng chỉ khác")] == "29"
    assert val[(S_ANY, "Được đào tạo nghiệp vụ (%)")] == "93,5"
    assert val[(S_ANY, "Được đào tạo ngoại ngữ (%)")] == "60,9"

    ticks = [f["name"] for f in fields if f["comp"] == "liz-checkbox"]
    assert ticks == ["Đủ điều kiện về an ninh, trật tự", "Phòng cháy, chữa cháy", "Bảo vệ môi trường",
                     "An toàn thực phẩm"]

    assert any("Bảng loại buồng" in w and "Superior: 24" in w for w in warnings)
    assert any("Hạng đề nghị 3 sao" in w and "hạng 3 sao" in w for w in warnings)


def test_nguoi_nop_khong_nhan_so_may_ban_va_chi_dien_tu_the_cua_chinh_minh():
    fields, warnings = mapper.enrich(_facts(), _ctx(NOP_ID))
    nop = {f["name"]: f["value"] for f in fields if f["section"] == S_NOP}
    assert nop == {"Email": "info@khachsanmau.vn"}  # không thẻ, tài khoản không phải người đại diện
    assert any("DI ĐỘNG" in w and "0229 3 000 001" in w for w in warnings)
    assert any("không có CCCD của người nộp" in w for w in warnings)

    # Tài khoản là người đại diện (số định danh trên giấy xác nhận thời gian làm việc) → điền ngày sinh.
    fields, _ = mapper.enrich(_facts(), _ctx(GD_ID))
    assert {f["name"]: f["value"] for f in fields if f["section"] == S_NOP}["Ngày sinh"] == "15/08/1980"

    # Có thẻ của chính người nộp + số di động.
    card = {"Cccd_HoTen": "LÊ THỊ NỘP", "Cccd_SoDinhDanh": NOP_ID, "Cccd_NgaySinh": "01/01/1990",
            "Cccd_NgayCap": "20/08/2024", "Cccd_NoiCap": "BỘ CÔNG AN",
            "Cccd_NoiCuTru": {"tinh": "Ninh Bình", "xa": "Phường Hoa Lư", "chiTietDuoiXa": "Số 9 ngõ 1"},
            "CoSo_DienThoai": "0912 000 001"}
    fields, warnings = mapper.enrich(_facts(**card), _ctx(NOP_ID))
    nop = {f["name"]: f for f in fields if f["section"] == S_NOP}
    assert nop["Ngày cấp"]["value"] == "20/08/2024" and nop["Địa chỉ"]["value"] == "Số 9 ngõ 1"
    assert nop["Địa chỉ"]["aliases"] == ["Địa chỉ chi tiết"]
    assert nop["Số điện thoại"]["value"] == "0912000001"
    assert not any("DI ĐỘNG" in w for w in warnings)

    # Thẻ của người KHÁC tài khoản → không điền khối người nộp.
    fields, _ = mapper.enrich(_facts(**{**card, "Cccd_SoDinhDanh": "001111111111"}), _ctx(NOP_ID))
    assert "Ngày cấp" not in {f["name"] for f in fields if f["section"] == S_NOP}


def test_bien_lai_du_5_o_moi_dien():
    fields, _ = mapper.enrich(_facts(), {})
    bl = {f["name"]: f["value"] for f in fields if f["section"] == S_BL}
    assert bl == {
        "Tên khách hàng/đơn vị": "CÔNG TY TNHH DU LỊCH MẪU",
        "MST/Số CCCD": "2700000001",
        "Địa chỉ": "Số 1 đường Mẫu, phường Hoa Lư, tỉnh Ninh Bình",
        "Số điện thoại": "02293000001",
        "Email": "info@khachsanmau.vn",
    }
    assert all("after" not in f for f in fields if f["section"] == S_BL)

    fields, warnings = mapper.enrich(_facts(CoSo_Email=None), {})
    assert not [f for f in fields if f["section"] == S_BL]
    assert any("Thông tin biên lai" in w and "Email" in w for w in warnings)


def test_cam_ket_thieu_khong_tich_va_hang_4_sao_canh_bao_sai_thu_tuc():
    fields, warnings = mapper.enrich(_facts(CamKet_Attp=None, HangDeNghi="Khách sạn 4 sao"), {})
    assert "An toàn thực phẩm" not in [f["name"] for f in fields if f["comp"] == "liz-checkbox"]
    assert any("an toàn thực phẩm" in w and "chưa tích" in w for w in warnings)
    assert any("4 sao" in w and "Cục Du lịch Quốc gia" in w for w in warnings)
    assert mapper.so_sao("hạng hai sao") == 2 and mapper.so_sao("không rõ") is None


def test_prompt_tach_vai_va_bat_buoc_tra_muc_iii():
    assert "NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT" in EXTRA_RULES and "Công ty CŨ" in EXTRA_RULES
    assert "Trên đại học" in EXTRA_RULES
    for name in ("CoSo_Ten", "TongSoBuong", "NV_TongSo", "HangDeNghi"):
        assert name in ALLOWED and name in EXTRA_RULES


# ---------------------------------------------------------------- attach

_TEXTS = {
    "don.pdf": "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM ĐƠN ĐỀ NGHỊ CÔNG NHẬN HẠNG CƠ SỞ LƯU TRÚ DU LỊCH Kính gửi: Sở Du lịch",
    "tdg.pdf": "BẢN TỰ ĐÁNH GIÁ CHẤT LƯỢNG CỦA CƠ SỞ LƯU TRÚ DU LỊCH (Theo TCVN 4391:2015)",
    "van_bang.pdf": "Thành phần hồ sơ (4) CHỨNG THỰC BẢN SAO ĐÚNG VỚI BẢN CHÍNH BẰNG KỸ SƯ Ngành: Công nghệ thông tin",
    "ds.pdf": "DANH SÁCH NGƯỜI QUẢN LÝ VÀ NHÂN VIÊN TRONG CƠ SỞ LƯU TRÚ DU LỊCH Ghi chú: Bản sao kèm theo",
    "bia.pdf": "CÔNG TY TNHH DU LỊCH MẪU HỒ SƠ ĐỀ NGHỊ CÔNG NHẬN HẠNG CƠ SỞ LƯU TRÚ DU LỊCH (1) Đơn đề nghị (2) Bản tự "
               "đánh giá (3) Danh sách người quản lý (4) Bản sao có chứng thực văn bằng",
    "chi-tiet-thu-tuc.pdf": "CHI TIẾT THỦ TỤC HÀNH CHÍNH Mã thủ tục 1.004594",
}


def _files(names: list[str]) -> list[dict]:
    return [{"name": n, "type": "application/pdf",
             "dataUrl": "data:application/pdf;base64," + base64.b64encode(n.encode()).decode()} for n in names]


def _pdf_nhieu_trang(name: str, pages: int) -> dict:
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        data = doc.tobytes()
    return {"name": name, "type": "application/pdf",
            "dataUrl": "data:application/pdf;base64," + base64.b64encode(data).decode()}


def _rows(attachments: list[dict]) -> dict[int, list[str]]:
    rows: dict[int, list[str]] = {}
    for item in attachments:
        rows.setdefault(item["slotIndex"], []).append(item["fileName"])
    return rows


def test_bang_4_dong_dung_thu_tu_trang_va_loai_ban():
    assert [planner.SLOT_TEXTS[i][:3] for i in range(4)] == ["(3)", "(4)", "(1)", "(2)"]
    assert planner.ROW_LOAI_BAN == {0: "Bản chính", 1: "Bản sao", 2: "Bản chính", 3: "Bản chính"}


def test_tung_giay_rieng_vao_dung_dong_bia_le_di_cung_don():
    names = ["don.pdf", "tdg.pdf", "van_bang.pdf", "ds.pdf", "bia.pdf", "chi-tiet-thu-tuc.pdf"]
    attachments, warnings, classified = planner.build_plan_items(
        _files(names), {i: _TEXTS[n] for i, n in enumerate(names)})
    assert _rows(attachments) == {2: ["don.pdf", "bia.pdf"], 3: ["tdg.pdf"], 1: ["van_bang.pdf"], 0: ["ds.pdf"]}
    assert next(i for i in attachments if i["fileName"] == "van_bang.pdf")["loaiBan"] == "Bản sao"
    assert any("chi-tiet-thu-tuc.pdf" in w and "Không đính" in w for w in warnings)
    assert not any("Thiếu" in w for w in warnings)
    assert {c["source"] for c in classified} == {"ocr"}
    assert all(len(i["documentName"]) <= 45 and i["target"] == "fixed-slot" for i in attachments)
    AttachmentPlanResp.model_validate({"attachments": attachments})


def test_trang_bia_le_khong_lap_dong_con_thieu():
    """Bật tách: trang bìa là một giấy đã cắt 1 trang — hồ sơ thiếu danh sách thì vẫn phải báo thiếu."""
    names = ["don.pdf", "tdg.pdf", "van_bang.pdf", "bia.pdf"]
    attachments, warnings, _ = planner.build_plan_items(_files(names), {i: _TEXTS[n] for i, n in enumerate(names)})
    assert _rows(attachments)[2] == ["don.pdf", "bia.pdf"] and 0 not in _rows(attachments)
    assert any("Thiếu Danh sách người quản lý" in w and "dòng 1" in w for w in warnings)


def test_bo_ho_so_gop_mot_tep_dinh_chung_4_dong_theo_anh_xa():
    files = [_pdf_nhieu_trang("Ho so cong nhan hang co so luu tru du lich - Mau.pdf", 21)]
    # LLM chết, OCR rỗng → nhận bìa theo tên tệp.
    attachments, warnings, classified = planner.build_plan_items(files, {})
    assert classified[0]["source"] == "filename" and classified[0]["docType"] == "bia_ho_so"
    assert sorted(i["slotIndex"] for i in attachments) == [0, 1, 2, 3]
    names = {i["slotIndex"]: i["documentName"] for i in attachments}
    assert names[2] == "Đơn đề nghị công nhận hạng Mẫu 07" and names[0] == "Danh sách người quản lý và nhân viên"
    assert {i["slotIndex"]: i["loaiBan"] for i in attachments}[1] == "Bản sao"
    assert any("bộ hồ sơ gộp" in w and "4 dòng" in w for w in warnings)
    assert not any("Thiếu" in w for w in warnings)

    # Có thêm Đơn tải riêng → tệp gộp chỉ phủ 3 dòng còn lại.
    files.append(_files(["don.pdf"])[0])
    attachments, _, _ = planner.build_plan_items(files, {1: _TEXTS["don.pdf"]}, {0: ("bia_ho_so", [])})
    assert _rows(attachments) == {2: ["don.pdf"], 0: [files[0]["name"]], 1: [files[0]["name"]], 3: [files[0]["name"]]}


def test_llm_truoc_giay_la_vao_dong_don_cccd_vao_dong_ban_sao():
    names = ["don.pdf", "x.pdf", "the.pdf"]
    llm = {0: ("don_de_nghi", ["tu_danh_gia"]), 1: ("other", []), 2: ("cccd", [])}
    attachments, warnings, _ = planner.build_plan_items(_files(names), {}, llm, {1: "Giấy chứng nhận ATTP"})
    by_row = [(i["fileName"], i["slotIndex"], i["documentName"]) for i in attachments]
    assert ("x.pdf", 2, "Giấy chứng nhận ATTP") in by_row
    assert ("the.pdf", 1, "Căn cước công dân") in by_row
    # Đơn gộp cả bản tự đánh giá, dòng 4 không có tệp riêng → đính thêm vào dòng 4.
    assert ("don.pdf", 3, "Bản tự đánh giá chất lượng") in by_row
    assert any("KHÔNG có dòng \"Giấy tờ khác\"" in w for w in warnings)
    assert any("Thiếu Danh sách" in w for w in warnings)


def test_ocr_rong_doan_theo_ten_tep_va_tep_trung():
    names = ["01_Don_de_nghi.pdf", "02_Tu_danh_gia.pdf", "03_Danh_sach.pdf", "04_Van_bang_GD.pdf"]
    attachments, _, classified = planner.build_plan_items(_files(names), {})
    assert [(i["fileName"], i["slotIndex"]) for i in attachments] == [
        ("01_Don_de_nghi.pdf", 2), ("02_Tu_danh_gia.pdf", 3), ("03_Danh_sach.pdf", 0), ("04_Van_bang_GD.pdf", 1)]
    assert {c["source"] for c in classified} == {"filename"}

    twice = _files(["don.pdf"]) * 2
    attachments, warnings, _ = planner.build_plan_items(twice, {0: _TEXTS["don.pdf"]})
    assert len(attachments) == 1 and any("trùng nội dung" in w for w in warnings)


# ---------------------------------------------------------------- registry + trợ lý


def test_registry_va_ke_khai_links_cung_key():
    procedure = get_procedure(KEY)
    assert procedure["detect"]["urlIncludes"] == ["matthc=1.004594"]
    assert procedure["hasAttachmentStep"] is True and procedure["supportsSplitDocuments"] is True
    assert callable(get_pipeline(KEY)) and callable(get_attach_pipeline(KEY))
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "1.004594" and link["selectSo"] is True and link["needsAgencySelect"] is True


def test_tro_ly_cung_key_va_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(KEY)
    assert "provinceOnly" not in procedure  # mặc định toàn quốc
    assert handfree._HOAN_THIEN_THEO_TINH[KEY] is handfree._TAT_CA
    assert procedure["agencyDeptLabel"] == "Sở Văn hóa, Thể thao và Du lịch"
    assert procedure["supportsSplitDocuments"] is True
    assert procedure["keKhaiUrl"] == next(item["url"] for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert procedure["detect"]["urlIncludes"][1] in procedure["keKhaiUrl"]
    assert handfree.get_pipeline(KEY) is get_pipeline(KEY)
    assert handfree.get_attach_pipeline(KEY) is get_attach_pipeline(KEY)
    assert PROCEDURE_HMONG[KEY] and PROCEDURE_HINTS[KEY]
