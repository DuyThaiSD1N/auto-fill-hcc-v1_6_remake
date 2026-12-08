"""[Bộ VHTTDL] Thủ tục công nhận điểm du lịch (mã 1.004528).

Khóa theo file mapping "Mapping cong nhan diem du lich" + ảnh ánh xạ đính kèm:
  - process: khối người nộp chỉ điền từ CCCD của chính người nộp; ô số điện thoại người nộp chỉ nhận số di động (số máy
    bàn của Đơn → lấy di động người đại diện khi người nộp là người đại diện); tổ chức sở hữu điểm du lịch khác người nộp
    → tích "Thông tin người ủy quyền" và điền tổ chức (MST = số GCN ĐKDN, ngày cấp lần đầu); khối đơn: Fax / Website /
    Tên điểm du lịch; biên lai không điền;
  - attach: bảng 2 dòng Đơn / Bản thuyết minh; tệp gộp hai giấy → đính chung 2 dòng; tách giấy tờ khoá ở
    test_vhttdl_tach_giay_to.py.

Dữ liệu trong test là PLACEHOLDER, không phải hồ sơ thật.
"""

import base64

import fitz

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.cong_nhan_diem_du_lich.attach.dinh_kem_khong_tach import planner
from app.pipelines.cong_nhan_diem_du_lich.process import mapper
from app.pipelines.cong_nhan_diem_du_lich.process.prompt import EXTRA_RULES
from app.pipelines.cong_nhan_diem_du_lich.process.schema import (
    ALLOWED,
    S_DON,
    S_NOP,
    S_UQ,
    UI_FIELDS,
    UY_QUYEN_CHECKBOX,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure

KEY = "cong-nhan-diem-du-lich"
NOP_ID = "001090000009"


def _facts(**extra) -> list[dict]:
    base = {
        "ToChuc_Ten": "Công ty TNHH Du lịch Mẫu",
        "ToChuc_DiaChi": {"tinh": "Tỉnh Ninh Bình", "xa": "Xã Cúc Phương", "chiTietDuoiXa": "Thôn Mẫu"},
        "ToChuc_DienThoai": "0229 3 000 001",
        "ToChuc_Fax": "0229 3 000 002",
        "ToChuc_Email": "lienhe@dulichmau.vn",
        "ToChuc_Website": "www.dulichmau.vn",
        "Diem_Ten": "Điểm du lịch sinh thái Mẫu.",
        "KinhGui": "Sở Du lịch tỉnh Ninh Bình",
        "Gcn_So": "2700000001",
        "Gcn_NgayCapLanDau": "15/3/2024",
        "Gcn_CoQuanCap": "Phòng Đăng ký kinh doanh – Sở Tài chính tỉnh Ninh Bình",
        "DaiDien_HoTen": "Ông Nguyễn Văn Mẫu",
        "DaiDien_DienThoai": "0912 000 001",
    }
    base.update(extra)
    return [{"name": k, "value": v} for k, v in base.items() if v is not None]


def _card(**extra) -> dict:
    return {
        "Cccd_HoTen": "NGUYỄN VĂN MẪU", "Cccd_SoDinhDanh": NOP_ID, "Cccd_NgaySinh": "12/05/1988",
        "Cccd_NgayCap": "10/08/2021", "Cccd_NoiCap": "CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI",
        "Cccd_NoiCuTru": {"tinh": "Tỉnh Ninh Bình", "xa": "Xã Cúc Phương", "chiTietDuoiXa": "Thôn Mẫu"}, **extra,
    }


def _ctx(identity=NOP_ID, name="NGUYỄN VĂN MẪU") -> dict:
    return {"formContext": {"identityNumber": identity, "applicantFullname": name}}


def _by(fields: list[dict]) -> dict:
    return {(f["section"], f["name"]): f["value"] for f in fields}


def test_ui_fields_khong_trung_va_bo_o_cong_khoa():
    keys = [(s, l) for s, l, _c, _a in UI_FIELDS]
    assert len(keys) == len(set(keys))
    labels = {l for _s, l, _c, _a in UI_FIELDS}
    assert "Tên người nộp / Tên đơn vị" not in labels
    assert not any(s == "" for s, *_ in UI_FIELDS)  # mọi ô đều có tiêu đề khối thật
    assert "Tên khách hàng/ Đơn vị" not in labels  # không thu phí → biên lai để trống


def test_ho_so_mau_co_cccd_cua_nguoi_nop_va_tich_uy_quyen_cho_to_chuc():
    fields, warnings = mapper.enrich(_facts(**_card()), _ctx())
    got = _by(fields)
    assert got[(S_NOP, "Ngày sinh")] == "12/05/1988"
    assert got[(S_NOP, "Ngày cấp")] == "10/08/2021"
    assert got[(S_NOP, "Địa chỉ hành chính")] == "Xã Cúc Phương, Tỉnh Ninh Bình"
    assert got[(S_NOP, "Địa chỉ chi tiết")] == "Thôn Mẫu"
    assert got[(S_NOP, "Email")] == "lienhe@dulichmau.vn"
    # Đơn chỉ có số máy bàn → di động của người đại diện (chính là người nộp).
    assert got[(S_NOP, "Số điện thoại")] == "0912000001"

    names = [f["name"] for f in fields]
    assert names.index(UY_QUYEN_CHECKBOX) < names.index("Tên người / Tên đơn vị ủy quyền")
    assert got[(S_UQ, "Tên người / Tên đơn vị ủy quyền")] == "Công ty TNHH Du lịch Mẫu"
    assert got[(S_UQ, "CMND/Hộ chiếu/MST Doanh nghiệp")] == "2700000001"
    assert got[(S_UQ, "Ngày cấp")] == "15/03/2024"
    assert got[(S_UQ, "Địa chỉ hành chính")] == "Xã Cúc Phương, Tỉnh Ninh Bình"
    assert (S_UQ, "Số điện thoại") not in got  # số máy bàn không vào ô số điện thoại

    assert got[(S_DON, "Fax")] == "0229 3 000 002"
    assert got[(S_DON, "Website (nếu có)")] == "www.dulichmau.vn"
    assert got[(S_DON, "Tên điểm du lịch")] == "Điểm du lịch sinh thái Mẫu"
    assert any("Sở Du lịch tỉnh Ninh Bình" in w for w in warnings)
    assert any("ô cam kết" in w for w in warnings)


def test_cccd_cua_nguoi_khac_khong_dien_khoi_nguoi_nop():
    fields, warnings = mapper.enrich(_facts(**_card(Cccd_SoDinhDanh="001090000077")), _ctx())
    got = _by(fields)
    assert (S_NOP, "Ngày sinh") not in got and (S_NOP, "Địa chỉ hành chính") not in got
    assert any("không phải của chủ tài khoản" in w for w in warnings)


def test_nguoi_nop_khac_nguoi_dai_dien_khong_lay_di_dong_cua_dai_dien():
    fields, warnings = mapper.enrich(_facts(), _ctx(name="TRẦN THỊ KHÁC"))
    assert (S_NOP, "Số điện thoại") not in _by(fields)
    assert any("chỉ nhận số DI ĐỘNG" in w and "0229 3 000 001" in w for w in warnings)


def test_khong_tich_uy_quyen_khi_thieu_mst_hoac_tu_nop():
    fields, warnings = mapper.enrich(_facts(Gcn_So=None), _ctx())
    assert UY_QUYEN_CHECKBOX not in [f["name"] for f in fields]
    assert any("Không tích" in w and "mã số doanh nghiệp" in w for w in warnings)
    # Cá nhân sở hữu điểm du lịch chính là người nộp.
    fields, _ = mapper.enrich(_facts(ToChuc_Ten="Nguyễn Văn Mẫu", Gcn_So=None), _ctx())
    assert UY_QUYEN_CHECKBOX not in [f["name"] for f in fields]
    # Đăng nhập bằng tài khoản của tổ chức (MST).
    fields, _ = mapper.enrich(_facts(), _ctx(identity="2700000001", name="CÔNG TY TNHH DU LỊCH MẪU"))
    assert UY_QUYEN_CHECKBOX not in [f["name"] for f in fields]


def test_prompt_va_schema():
    assert {"ToChuc_Ten", "Diem_Ten", "Gcn_So", "Gcn_NgayCapLanDau", "DaiDien_DienThoai"} <= ALLOWED
    assert "cấp lần đầu" in EXTRA_RULES and "Đường dây nóng" in EXTRA_RULES


_TEXTS = {
    "don.pdf": "ĐƠN ĐỀ NGHỊ CÔNG NHẬN ĐIỂM DU LỊCH Kính gửi: Sở Du lịch tỉnh Mẫu",
    "tm.pdf": "BẢN THUYẾT MINH VỀ ĐIỀU KIỆN CÔNG NHẬN ĐIỂM DU LỊCH (Kèm theo Đơn đề nghị công nhận điểm du lịch)",
    "gop.pdf": "ĐƠN ĐỀ NGHỊ CÔNG NHẬN ĐIỂM DU LỊCH Kính gửi … BẢN THUYẾT MINH VỀ ĐIỀU KIỆN CÔNG NHẬN ĐIỂM DU LỊCH",
    "chi-tiet.pdf": "CHI TIẾT THỦ TỤC HÀNH CHÍNH Mã thủ tục 1.004528",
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


def test_bang_2_dong_ban_chinh():
    assert planner.SLOT_TEXTS[0].startswith("(1) Đơn") and planner.SLOT_TEXTS[1].startswith("(2) Bản thuyết minh")
    assert set(planner.ROW_LOAI_BAN.values()) == {"Bản chính"}


def test_tung_giay_rieng_theo_tieu_de_ocr():
    names = ["don.pdf", "tm.pdf", "chi-tiet.pdf"]
    attachments, warnings, _ = planner.build_plan_items(_files(names), {i: _TEXTS[n] for i, n in enumerate(names)})
    assert _rows(attachments) == {0: ["don.pdf"], 1: ["tm.pdf"]}
    assert any("Không đính 'chi-tiet.pdf'" in w for w in warnings)
    assert not any("Thiếu" in w for w in warnings)
    AttachmentPlanResp(attachments=attachments)


def test_tep_gop_dinh_chung_2_dong_theo_anh_xa():
    # OCR thấy tiêu đề Bản thuyết minh sau Đơn.
    attachments, warnings, _ = planner.build_plan_items(_files(["gop.pdf"]), {0: _TEXTS["gop.pdf"]})
    assert _rows(attachments) == {0: ["gop.pdf"], 1: ["gop.pdf"]}
    assert any("đính chung" in w for w in warnings) and not any("Thiếu" in w for w in warnings)
    # LLM trả alsoTypes.
    attachments, _, _ = planner.build_plan_items(_files(["x.pdf"]), {}, {0: ("don_de_nghi", ["thuyet_minh"])})
    assert _rows(attachments) == {0: ["x.pdf"], 1: ["x.pdf"]}
    # Bản thuyết minh chỉ NHẮC Đơn → không lấp dòng Đơn.
    attachments, warnings, _ = planner.build_plan_items(_files(["tm.pdf"]), {0: _TEXTS["tm.pdf"]})
    assert _rows(attachments) == {1: ["tm.pdf"]}
    assert any("Thiếu Đơn" in w for w in warnings)


def test_ocr_rong_tep_ho_so_nhieu_trang_dinh_chung_2_dong():
    files = [_pdf_nhieu_trang("Ho so cong nhan diem du lich.pdf", 5)]
    attachments, _, classified = planner.build_plan_items(files, {})
    assert classified[0]["source"] == "filename"
    assert _rows(attachments) == {0: [files[0]["name"]], 1: [files[0]["name"]]}
    # Một trang → chỉ là Đơn.
    files = [_pdf_nhieu_trang("Ho so cong nhan diem du lich.pdf", 1)]
    attachments, warnings, _ = planner.build_plan_items(files, {})
    assert _rows(attachments) == {0: [files[0]["name"]]}
    assert any("Thiếu Bản thuyết minh" in w for w in warnings)


def test_giay_la_vao_dong_thuyet_minh_cccd_vao_dong_don():
    llm = {0: ("don_de_nghi", []), 1: ("thuyet_minh", []), 2: ("other", []), 3: ("cccd", [])}
    attachments, warnings, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf", "c.pdf", "d.pdf"]), {}, llm, {2: "Bản đồ ranh giới điểm du lịch"})
    by_row = {(i["fileName"], i["slotIndex"], i["documentName"]) for i in attachments}
    assert ("c.pdf", 1, "Bản đồ ranh giới điểm du lịch") in by_row
    assert ("d.pdf", 0, "Căn cước công dân") in by_row
    assert any("KHÔNG có dòng \"Giấy tờ khác\"" in w for w in warnings)


def test_registry_va_ke_khai_links_cung_key():
    procedure = get_procedure(KEY)
    assert procedure["detect"]["urlIncludes"] == ["matthc=1.004528"]
    assert procedure["hasAttachmentStep"] is True and procedure["supportsSplitDocuments"] is True
    assert callable(get_pipeline(KEY)) and callable(get_attach_pipeline(KEY))
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "1.004528" and link["selectSo"] is True and link["needsAgencySelect"] is True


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
