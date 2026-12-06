"""Unit test "Cấp, cấp lại, chuyển đổi GCNKNCM, CCCM" (dvc.moc — process contact-block + attach attp-row)."""

from app.pipelines.cap_gcnkncm_cccm.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_gcnkncm_cccm.process import mapper
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure


def _map(vals: dict) -> dict:
    fields = [{"name": k, "value": v} for k, v in vals.items()]
    out, _ = mapper.enrich(fields)
    return {f["name"]: f["value"] for f in out}


_BASE = {
    "NguoiNop_HoTen": "NGUYỄN VĂN A",
    "NguoiNop_NgaySinh": "10/08/1986",
    "NguoiNop_GioiTinh": "Nam",
    "NguoiNop_SoDinhDanh": "001000000001",
    "NguoiNop_QuocTich": "Việt Nam",
    "NguoiNop_ThuongTru": {"tinh": "Thành phố Đà Nẵng", "xa": "Xã Thu Bồn", "diaChi": "Thôn 1"},
    "NguoiNop_DienThoai": "0900000001",
}


def test_ca_nhan_contact_block_va_khoi_b():
    d = _map({**_BASE, "DoiTuong": "Cá nhân", "DoiTuong_Ten": "NGUYỄN VĂN A"})
    assert d["data[chonDoiTuong]"] == "Cá nhân"
    assert d["data[fullname]"] == "NGUYỄN VĂN A"
    assert d["data[birthday]"] == "10/08/1986"
    assert d["data[identityNumber]"] == "001000000001"
    # SĐT vào ô "Số điện thoại" = data[phoneNumber] (KHÔNG phải ô "SĐT người được ủy quyền").
    assert d["data[phoneNumber]"] == "0900000001"
    assert "data[AuthorityApplicantPhoneNumber]" not in d
    assert d["data[nation]"] == "Việt Nam"
    assert d["data[province]"] == "Thành phố Đà Nẵng"
    assert d["data[district]"] == "Xã Thu Bồn"
    # Khối B cá nhân: tên + địa chỉ; KHÔNG có ô tổ chức.
    assert d["data[fullName]"] == "NGUYỄN VĂN A"
    assert "data[diachicanhan]" in d
    assert "data[ownerFullname]" not in d


def test_ca_nhan_thuan_khong_co_dangky():
    """Cá nhân thuần không có giấy ĐKKD → các ô đăng ký để trống."""
    d = _map({**_BASE, "DoiTuong": "Cá nhân"})
    assert "data[dangkyhogiadinh]" not in d
    assert "data[captaicaNhan]" not in d


def test_to_chuc_dien_khoi_doanh_nghiep():
    d = _map({
        **_BASE, "DoiTuong": "Tổ chức", "DoiTuong_Ten": "CÔNG TY TNHH X",
        "DoiTuong_SoDangKy": "0401234567", "DoiTuong_NgayCapDangKy": "01/02/2020",
        "DoiTuong_NoiCapDangKy": "Sở KH&ĐT Đà Nẵng", "DoiTuong_DiaChi": "12 Lê Lợi, Đà Nẵng",
        "DoiTuong_DienThoai": "02363888888",
    })
    assert d["data[chonDoiTuong]"] == "Tổ chức"
    assert d["data[ownerFullname]"] == "CÔNG TY TNHH X"
    assert d["data[dangkydoanhnghiep]"] == "0401234567"
    assert d["data[ngaythangnamdoanhnghiep]"] == "01/02/2020"
    assert d["data[diaChitoChuc]"] == "12 Lê Lợi, Đà Nẵng"
    assert d["data[phoneNumberTC]"] == "02363888888"
    # KHÔNG lẫn field cá nhân.
    assert "data[fullName]" not in d


def test_remap_tinh_cu_sang_moi():
    d = _map({**_BASE, "NguoiNop_ThuongTru": {"tinh": "Quảng Nam", "xa": "Xã Thu Bồn", "diaChi": "Thôn 1"},
              "DoiTuong": "Cá nhân"})
    # Quảng Nam (cũ) → Thành phố Đà Nẵng (sau sáp nhập) để khớp SELECT.
    assert d["data[province]"] == "Thành phố Đà Nẵng"


def test_attach_llm_first_routes_va_component_index():
    """LLM-PRIMARY (không rule). Thứ tự dòng THẬT: Sức khỏe(1) · GCNKNCM(2) · Ảnh(3) · Đơn(4)."""
    files = [
        {"name": "don.pdf", "type": "application/pdf"},
        {"name": "gcnkncm.pdf", "type": "application/pdf"},
        {"name": "suckhoe.pdf", "type": "application/pdf"},
    ]
    # llm_types = kết quả phân loại của LLM (build_plan_items HOÀN TOÀN dựa LLM, không dùng OCR/rule).
    llm_types = {0: "don_de_nghi", 1: "gcnkncm", 2: "giay_kham_suc_khoe"}
    attachments, warnings, classified = planner.build_plan_items(files, [], llm_types)
    by = {a["fileName"]: a for a in attachments}
    assert by["don.pdf"]["detectedType"] == "don_de_nghi"
    assert by["don.pdf"]["componentIndex"] == 4
    assert by["don.pdf"]["componentName"] == "Đơn đề nghị theo quy định"
    assert by["gcnkncm.pdf"]["detectedType"] == "gcnkncm"
    assert by["gcnkncm.pdf"]["componentIndex"] == 2
    assert by["gcnkncm.pdf"]["componentName"] == "thuyền trưởng hoặc máy trưởng"
    assert by["suckhoe.pdf"]["detectedType"] == "giay_kham_suc_khoe"
    assert by["suckhoe.pdf"]["componentIndex"] == 1
    assert all(a["source"] == "llm" for a in classified if not a.get("skipped"))
    assert all(a["target"] == "attp-row" for a in attachments)


def test_attach_cccd_va_other_dinh_chung_dong_don():
    """CCCD/other không có dòng riêng → đính chung dòng Đơn (4): CCCD tên chuẩn, giấy lạ không tiêu đề = tên tệp bỏ
    đuôi; cảnh báo liệt kê tệp."""
    files = [{"name": "cccd.jpg", "type": "image/jpeg"}, {"name": "la.pdf", "type": "application/pdf"}]
    llm_types = {0: "cccd", 1: "other"}
    attachments, warnings, classified = planner.build_plan_items(files, [], llm_types)
    by = {a["fileName"]: a for a in attachments}
    assert set(by) == {"cccd.jpg", "la.pdf"}
    for name, doc_type in (("cccd.jpg", "cccd"), ("la.pdf", "other")):
        assert by[name]["componentIndex"] == 4 and by[name]["componentName"] == "Đơn đề nghị theo quy định"
        assert by[name]["target"] == "attp-row" and by[name]["detectedType"] == doc_type
    assert by["cccd.jpg"]["documentName"] == "Căn cước công dân"
    assert by["la.pdf"]["documentName"] == "la"
    assert all(c.get("routedTo") == "don_de_nghi" and not c.get("skipped") for c in classified)
    assert len(warnings) == 1 and "cccd.jpg" in warnings[0] and "la.pdf" in warnings[0]


def test_registry_process_and_attach():
    proc = get_procedure("cap-gcnkncm-cccm")
    assert proc is not None and proc["mode"] == "agent" and proc["hasAttachmentStep"] is True
    assert get_pipeline("cap-gcnkncm-cccm") is not None
    assert get_attach_pipeline("cap-gcnkncm-cccm") is not None


async def test_gcnkncm_tach_giay_vao_dung_dong(monkeypatch):
    """Cấp GCNKNCM, CCCM: bật "Tách giấy tờ" → PDF gộp chia
    theo trang, mỗi giấy vào đúng dòng, không sót trang; tắt tách đính
    nguyên tệp; LLM chia giấy lỗi quay về không tách."""
    from app.pipelines.cap_gcnkncm_cccm.attach import plan
    from app.pipelines.cap_gcnkncm_cccm.attach.dinh_kem_khong_tach import planner as khong_tach
    from tests.integration.test_an_toan_thuc_pham_attachment_plan import kiem_ba_ca_tach

    theo_giay = await kiem_ba_ca_tach(monkeypatch, plan, khong_tach, {
        "A": "don_de_nghi",
        "B": "giay_kham_suc_khoe",
        "C": "gcnkncm",
    })
    assert {m: i["componentName"] for m, i in theo_giay.items()} == {
        "A": "Đơn đề nghị theo quy định",
        "B": "Giấy chứng nhận sức khỏe do cơ sở y tế",
        "C": "thuyền trưởng hoặc máy trưởng",
    }
    assert all(i["untickUnplannedRows"] is True for i in theo_giay.values())
