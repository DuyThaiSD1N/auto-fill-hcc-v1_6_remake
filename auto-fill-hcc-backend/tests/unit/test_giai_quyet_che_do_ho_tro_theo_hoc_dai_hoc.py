"""Giải quyết chế độ hỗ trợ để theo học đến trình độ đại học… (1.010821) — cổng Bộ Nội vụ, liên thông xã → Sở Nội vụ.
Dữ liệu trong test là bịa, chỉ giữ cấu trúc hồ sơ mẫu: bộ miễn, giảm học phí NĐ 238 (Đơn Phụ lục IV + Phiếu cung cấp
thông tin trong một tệp; Quyết định, danh sách, Giấy xác nhận Phụ lục V, dự toán, hóa đơn, bằng, CT07, CCCD, giấy khai sinh
trong tệp thứ hai) và bộ người có công (Đơn Mẫu 20 + Giấy xác nhận Mẫu 41)."""

import asyncio
import base64
import json

import fitz
import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines._shared import fold
from app.pipelines.giai_quyet_che_do_ho_tro_theo_hoc_dai_hoc.attach import planner as dieu_phoi
from app.pipelines.giai_quyet_che_do_ho_tro_theo_hoc_dai_hoc.attach.dinh_kem_khong_tach import planner as khong_tach
from app.pipelines.giai_quyet_che_do_ho_tro_theo_hoc_dai_hoc.attach.dinh_kem_tach import planner as tach
from app.pipelines.giai_quyet_che_do_ho_tro_theo_hoc_dai_hoc.process import mapper
from app.pipelines.giai_quyet_che_do_ho_tro_theo_hoc_dai_hoc.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures import registry
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.process.schemas import FileItem
from tests.unit.test_bo_y_te_tach_giay_to import kiem_bat_tach, kiem_chia_loi, kiem_dieu_phoi, kiem_khai_bao, kiem_tat_tach

KEY = "giai-quyet-che-do-ho-tro-theo-hoc-dai-hoc"
PIPELINE = "giai_quyet_che_do_ho_tro_theo_hoc_dai_hoc"

# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_KH = {"quocGia": "Việt Nam", "tinh": "Tỉnh Khánh Hòa", "xa": "Phường Nam Nha Trang"}
_ND238 = dict(
    Don_HoTen="Lê Văn An", Don_SoDinhDanh="056210000111", Don_NgaySinh="03/04/2010", Don_DienThoai="0912 000 111",
    Don_NoiThuongTru={**_KH, "chiTietDuoiXa": "Lô 5 Ô DC 10, Đường 15A"},
    Don_DoiTuong="Người tốt nghiệp Trung học Cơ sở học tiếp lên trình độ Trung cấp theo quy định tại Khoản 12 Điều 15 "
                 "của Nghị định số 238/2025/NĐ-CP",
    Don_QueQuan={"quocGia": "Việt Nam", "tinh": "Tỉnh Khánh Hòa", "xa": "", "chiTietDuoiXa": ""},
    CuTru_NoiThuongTru={**_KH, "chiTietDuoiXa": "Lô 5 Ô DC 13 Đường 15A"},
    Person1_HoTen="LÊ VĂN AN", Person1_SoDinhDanh="056210000111", Person1_NgaySinh="03/04/2010", Person1_GioiTinh="Nam",
    Person1_NgayCap="05/07/2024", Person1_NoiCap="BỘ CÔNG AN",
    Person1_NoiCuTru={"quocGia": "Việt Nam", "tinh": "Khánh Hòa", "xa": "Vĩnh Trường",
                      "chiTietDuoiXa": "Lô 5 Ô Dc 13 Đường 15A"},
    TK_So="0011 000 222 333", TK_NganHang="Vietcombank chi nhánh Nha Trang", TK_ChuTaiKhoan="Trần Thị Bình",
    Hoc_Truong="Trường Cao đẳng Mẫu", Hoc_Nganh="CÔNG NGHỆ THÔNG TIN (UDPM)", Hoc_TrinhDo="Trung cấp",
    Hoc_KhoaHoc="2025 - 2027", Hoc_HocKy="HK1", Hoc_NamHoc="2026-2027", QD_So="12/2026/QĐ-CĐM", QD_Ngay="02/10/2026",
    HoSo_GiayTo=[
        {"ten": "Đơn đề nghị chi trả tiền miễn, giảm học phí (Phụ lục IV NĐ 238/2025/NĐ-CP)", "loaiBan": "Bản chính"},
        {"ten": "Phiếu cung cấp thông tin nhận chế độ", "loaiBan": "Bản chính"},
        {"ten": "Bằng tốt nghiệp THCS", "loaiBan": "Bản sao chứng thực"},
        {"ten": "Bằng tốt nghiệp THCS", "loaiBan": "Bản sao chứng thực"},  # hai bản sao cùng bằng → một dòng
        {"ten": "Thẻ Căn cước", "loaiBan": "BẢN SAO"},
    ],
)
_ACCOUNT = {"formContext": {"applicantFullname": "Lê Văn An", "applicantIdentityNumber": "056210000111"}}

_MAU_20 = dict(
    Don_HoTen="Nguyễn Thị Cúc", Don_SoDinhDanh="034180000222", Don_NgaySinh="12/05/1980", Don_DienThoai="0988000222",
    NCC_HoTen="NGUYỄN VĂN DŨNG", NCC_NgaySinh="20/01/1960", NCC_SoDinhDanh="034060000333", NCC_NgayCap="01/02/2022",
    NCC_NoiCap="Cục Cảnh sát QLHC về TTXH", NCC_DienThoai="0977000333", NCC_LoaiDoiTuong="Thương binh",
    NCC_TyLeTonThuong="41%", NCC_SoHoSo="TB-12345", NCC_NoiQuanLy="Sở Nội vụ tỉnh Hưng Yên",
    DeNghi_HoTen="Nguyễn Thị Cúc", DeNghi_NgaySinh="12/05/1980", DeNghi_GioiTinh="Nữ", DeNghi_SoDinhDanh="034180000222",
    DeNghi_NgayCap="03/03/2021", DeNghi_NoiCap="Cục Cảnh sát QLHC về TTXH", DeNghi_DienThoai="0988000222",
    DeNghi_QuanHe="Con đẻ",
    DeNghi_QueQuan={"quocGia": "Việt Nam", "tinh": "Hưng Yên", "xa": "Xã Vũ Thư", "chiTietDuoiXa": "Thôn Đông"},
    DeNghi_NoiThuongTru={"quocGia": "Việt Nam", "tinh": "Hưng Yên", "xa": "Xã Vũ Thư", "chiTietDuoiXa": "Thôn Tây"},
    HocSinh=[
        {"hoTen": "Trần Văn Em", "ngaySinh": "09/09/2006", "soGiayTo": "034206000444",
         "noiThuongTru": "Thôn Tây, xã Vũ Thư, tỉnh Hưng Yên", "quanHe": "Cháu"},
        {"hoTen": "Trần Thị Gấm", "ngaySinh": "2008", "soGiayTo": "GKS số 12", "noiThuongTru": "Thôn Tây",
         "quanHe": "Cháu"},
    ],
    NhanTroCap="Trực tiếp",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _by_key(fields: list[dict]) -> dict:
    return {(item["name"], item.get("occurrence")): item["value"] for item in fields if not item.get("clear")}


def test_bo_nd_238_dien_nhu_mapping_khong_co_nguoi_co_cong():
    fields, warnings = mapper.enrich(_facts(**_ND238), _ACCOUNT)
    got = _by_key(fields)
    # Phần I tự nộp: ô khoá theo tài khoản không phát; ô trùng tên eForm mang occurrence 0; nơi ở theo CT07.
    assert ("data[fullname]", 0) not in got and ("data[identityNumber]", 0) not in got
    assert got[("data[gender]", 0)] == "Nam" and got[("data[identityDate]", 0)] == "05/07/2024"
    assert got[("data[idIssuePlace]", None)] == "Bộ Công an"
    assert (got[("data[province]", 0)], got[("data[district]", 0)], got[("data[address]", 0)]) == (
        "Tỉnh Khánh Hòa", "Phường Nam Nha Trang", "Lô 5 Ô DC 13 Đường 15A")
    assert got[("data[phoneNumber]", None)] == "0912000111" and got[("data[isOwnerDossierCheck]", None)] is True
    assert got[("data[ownerFullname]", None)] == "LÊ VĂN AN" and got[("data[ownerAddress]", None)] == "Lô 5 Ô DC 13 Đường 15A"
    assert any("khác Xác nhận thông tin về cư trú" in w for w in warnings)
    # Mục người có công trống: xoá ngày sinh tài khoản cổng đổ sẵn + cảnh báo.
    cleared = [f for f in fields if f.get("clear")]
    assert [(f["name"], f["occurrence"]) for f in cleared] == [("data[birthday]", 1)]
    assert ("data[fullname]", 1) not in got and ("data[la]", None) not in got
    assert any("không có thông tin người có công" in w for w in warnings)
    # Người đề nghị = chủ hồ sơ; quê quán chỉ tới tỉnh.
    assert (got[("data[fullname1]", None)], got[("data[birthday1]", None)], got[("data[identityNumber1]", None)]) == (
        "LÊ VĂN AN", "03/04/2010", "056210000111")
    assert got[("data[identityAgency1]", None)] == "Bộ Công an" and got[("data[phoneNumber1]", None)] == "0912000111"
    assert got[("data[province]", 1)] == "Tỉnh Khánh Hòa" and ("data[district]", 1) not in got
    assert any("Quê quán của người đề nghị" in w for w in warnings)
    assert (got[("data[province1]", None)], got[("data[district1]", None)], got[("data[address1]", None)]) == (
        "Tỉnh Khánh Hòa", "Phường Nam Nha Trang", "Lô 5 Ô DC 13 Đường 15A")
    # Có số tài khoản → "Qua Tài khoản cá nhân".
    assert got[("data[quaTK]", None)] is True and ("data[trucTiep]", None) not in got
    # Bảng người được đề nghị: một dòng người học.
    assert got[("data[dataGrid][0][textField1]", None)] == "LÊ VĂN AN"
    assert got[("data[dataGrid][0][birthday1]", None)] == "03/04/2010"
    assert got[("data[dataGrid][0][textField3]", None)] == "056210000111"
    assert got[("data[dataGrid][0][textArea]", None)] == "Lô 5 Ô DC 13 Đường 15A, Phường Nam Nha Trang, Tỉnh Khánh Hòa"
    assert ("data[dataGrid][0][textField4]", None) not in got and ("data[dataGrid][1][textField1]", None) not in got
    # Ghi chú: trường, ngành, đối tượng, quyết định, tài khoản (eForm không có ô tài khoản).
    assert got[("data[ghiChu]", None)] == (
        "Đề nghị giải quyết chế độ hỗ trợ theo học cho Lê Văn An – Trường Cao đẳng Mẫu, ngành Công nghệ thông tin (UDPM), "
        "trình độ Trung cấp, khóa 2025 - 2027, HK1 năm học 2026-2027. Đối tượng: Người tốt nghiệp Trung học Cơ sở học "
        "tiếp lên trình độ Trung cấp theo quy định tại Khoản 12 Điều 15 của Nghị định số 238/2025/NĐ-CP. Quyết định số "
        "12/2026/QĐ-CĐM ngày 02/10/2026. Nhận qua tài khoản 0011000222333 – Vietcombank chi nhánh Nha Trang, chủ tài "
        "khoản Trần Thị Bình.")
    rows = [(got.get((f"data[hoSoDinhKem][{i}][textField1]", None)), got.get((f"data[hoSoDinhKem][{i}][textField2]", None)))
            for i in range(5)]
    assert rows == [
        ("Đơn đề nghị chi trả tiền miễn, giảm học phí (Phụ lục IV NĐ 238/2025/NĐ-CP)", "Bản chính"),
        ("Phiếu cung cấp thông tin nhận chế độ", "Bản chính"),
        ("Bằng tốt nghiệp THCS", "Bản sao chứng thực"),
        ("Thẻ Căn cước", "Bản sao"),
        (None, None),
    ]
    assert {item["name"] for item in fields} <= set(UI_COMP_BY_NAME)


def test_bo_mau_20_dien_nguoi_co_cong_nguoi_de_nghi_va_bang():
    fields, warnings = mapper.enrich(_facts(**_MAU_20), {})
    got = _by_key(fields)
    assert not any(f.get("clear") for f in fields)
    # Người có công: ô trùng tên Phần I → occurrence 1.
    assert (got[("data[fullname]", 1)], got[("data[birthday]", 1)], got[("data[identityNumber]", 1)]) == (
        "NGUYỄN VĂN DŨNG", "20/01/1960", "034060000333")
    assert got[("data[gender]", 1)] == "Nam"  # theo số định danh
    assert got[("data[identityDate]", 1)] == "01/02/2022"
    assert got[("data[identityAgency]", None)] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert (got[("data[textField]", None)], got[("data[la]", None)], got[("data[tyLeTonThuong]", None)]) == (
        "0977000333", "Thương binh", "41%")
    assert (got[("data[soHoSo]", None)], got[("data[noiQuanLy]", None)]) == ("TB-12345", "Sở Nội vụ tỉnh Hưng Yên")
    # Người đề nghị theo mục 2 Mẫu 20.
    assert (got[("data[fullname1]", None)], got[("data[gender1]", None)], got[("data[la1]", None)]) == (
        "Nguyễn Thị Cúc", "Nữ", "Con đẻ")
    assert (got[("data[province]", 1)], got[("data[district]", 1)], got[("data[address]", 1)]) == (
        "Tỉnh Hưng Yên", "Xã Vũ Thư", "Thôn Đông")
    assert (got[("data[province1]", None)], got[("data[district1]", None)], got[("data[address1]", None)]) == (
        "Tỉnh Hưng Yên", "Xã Vũ Thư", "Thôn Tây")
    assert got[("data[trucTiep]", None)] is True and ("data[quaTK]", None) not in got
    # Bảng chép nguyên văn; dòng chỉ có năm sinh để trống ô lịch + cảnh báo.
    assert got[("data[dataGrid][0][textField1]", None)] == "Trần Văn Em"
    assert got[("data[dataGrid][0][birthday1]", None)] == "09/09/2006"
    assert got[("data[dataGrid][1][textField3]", None)] == "GKS số 12"
    assert got[("data[dataGrid][1][textField4]", None)] == "Cháu" and ("data[dataGrid][1][birthday1]", None) not in got
    assert any("chỉ ghi năm sinh" in w and "dòng 2" in w for w in warnings)
    assert got[("data[ghiChu]", None)].startswith(
        "Đề nghị giải quyết chế độ hỗ trợ theo học cho Trần Văn Em. Người có công: Nguyễn Văn Dũng (Thương binh).")
    assert got[("data[hoSoDinhKem][0][textField1]", None)] == mapper.DON_TITLE
    assert not any("người có công" in w and "bắt buộc" in w for w in warnings)


def test_mau_20_nguoi_co_cong_con_song_khong_khai_nguoi_de_nghi():
    facts = {k: v for k, v in _MAU_20.items() if not k.startswith("DeNghi_")}
    got = _by_key(mapper.enrich(_facts(**facts), {})[0])
    assert ("data[fullname1]", None) not in got and ("data[province]", 1) not in got
    assert got[("data[fullname]", 1)] == "NGUYỄN VĂN DŨNG"


def test_don_khong_doc_duoc_nguoi_lam_don_thi_lay_nguoi_de_nghi():
    facts = {k: v for k, v in _MAU_20.items() if not k.startswith("Don_")}
    got = _by_key(mapper.enrich(_facts(**facts), {})[0])
    assert got[("data[ownerFullname]", None)] == "Nguyễn Thị Cúc"
    assert got[("data[ownerProvince]", None)] == "Tỉnh Hưng Yên" and got[("data[ownerAddress]", None)] == "Thôn Tây"


def test_theo_to_khai_ghi_ca_o_khoa_phan_i_occurrence_0():
    options = {"submitterMode": "owner_as_submitter",
               "formContext": {"applicantFullname": "Phạm Thị Cán Bộ", "applicantIdentityNumber": "001190000999"}}
    fields, warnings = mapper.enrich(_facts(**_ND238), options)
    by_key = {(item["name"], item.get("occurrence")): item for item in fields}
    assert by_key[("data[fullname]", 0)]["value"] == "LÊ VĂN AN" and by_key[("data[fullname]", 0)]["enableInput"] is True
    assert by_key[("data[identityNumber]", 0)]["value"] == "056210000111"
    assert by_key[("data[birthday]", 0)]["value"] == "03/04/2010"
    assert by_key[("data[birthday]", 1)].get("clear") is True
    assert by_key[("data[isOwnerDossierCheck]", None)]["value"] is True
    assert any("Lấy người nộp theo tờ khai" in text for text in warnings)


def test_nop_thay_bo_tich_chu_ho_so_nguoi_de_nghi_van_theo_chu_ho_so():
    options = {"formContext": {"applicantFullname": "Phạm Thị Cán Bộ", "applicantIdentityNumber": "001190000999"}}
    fields, warnings = mapper.enrich(_facts(**_ND238), options)
    got = _by_key(fields)
    assert got[("data[isOwnerDossierCheck]", None)] is False and ("data[fullname]", 0) not in got
    assert got[("data[ownerFullname]", None)] == "LÊ VĂN AN" and got[("data[fullname1]", None)] == "LÊ VĂN AN"
    assert any("nộp thay" in text for text in warnings)


def test_schema_fields():
    assert {"Don_QueQuan", "CuTru_NoiThuongTru", "Don_DoiTuong", "NCC_HoTen", "NCC_SoHoSo", "DeNghi_QuanHe", "HocSinh",
            "NhanTroCap", "TK_So", "Hoc_Truong", "QD_So", "HoSo_GiayTo"} <= ALLOWED
    assert "Don_TieuDe" not in ALLOWED
    assert COMPACT_COMP_BY_NAME["HocSinh"] == "x-array" and COMPACT_COMP_BY_NAME["CuTru_NoiThuongTru"] == "x-select-area"
    assert UI_COMP_BY_NAME["data[quaTK]"] == "dom-checkbox" and UI_COMP_BY_NAME["data[dataGrid][0][birthday1]"] == "dom-date"


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM
# --------------------------------------------------------------------------------------
_DON = "Phụ lục IV ĐƠN ĐỀ NGHỊ CHI TRẢ TIỀN MIỄN, GIẢM HỌC PHÍ Kính gửi: Trường Cao đẳng Mẫu Họ và tên: Lê Văn An"
_PHIEU = "PHIẾU CUNG CẤP THÔNG TIN NHẬN CHẾ ĐỘ Họ và tên Phụ huynh: Trần Thị Bình Số tài khoản người nhận: 0011000222333"
_QD = ("TRƯỜNG CAO ĐẲNG MẪU QUYẾT ĐỊNH V/v Phê duyệt danh sách hưởng chế độ miễn, giảm học phí Điều 1. Phê duyệt danh "
       "sách học sinh, sinh viên (Theo danh sách đính kèm)")
_DS = ("DANH SÁCH HỌC SINH, SINH VIÊN ĐỀ NGHỊ CẤP BÙ TIỀN MIỄN, GIẢM HỌC PHÍ (Đính kèm quyết định phê duyệt danh sách) "
       "Họ và Tên Lê Văn An Số TK")
_GXN = ("Phụ lục V GIẤY XÁC NHẬN (Dùng cho các cơ sở giáo dục nghề nghiệp) Trường: CAO ĐẲNG MẪU Xác nhận anh/chị: Lê Văn "
        "An Mã số sinh viên Đề nghị quý cơ quan xem xét giải quyết")
_CT07 = "Mẫu CT07 XÁC NHẬN THÔNG TIN VỀ CƯ TRÚ Theo đề nghị của Ông/Bà: LÊ VĂN AN Số định danh cá nhân 056210000111"
_CCCD = "CĂN CƯỚC IDENTITY CARD Số định danh cá nhân 056210000111 IDVNM2100001114"
_PAGES_1 = [_DON, "", _PHIEU, ""]
_PAGES_2 = [_QD, "", _DS, "", _GXN, "", _CT07, "", _CCCD, ""]


def _paged(pages: list[str]) -> str:
    return "\n".join(f"───── Trang {p}/{len(pages)} ─────\n{t}" for p, t in enumerate(pages, start=1))


def _pdf(name, pages):
    doc = fitz.open()
    for _ in range(pages):
        doc.new_page()
    data = base64.b64encode(doc.tobytes()).decode()
    doc.close()
    return FileItem(name=name, type="application/pdf", role="doc", dataUrl=f"data:application/pdf;base64,{data}")


def _plan(monkeypatch, options, files, texts, types):
    async def fake_ocr(items, **_kwargs):
        return [{"name": f["name"], "text": texts[f["name"]]} for f in items]

    async def fake_chat(messages, **_kwargs):
        assert "docTypes" in messages[0]["content"]
        return json.dumps({"documents": types})

    monkeypatch.setattr("app.services.ocr.ocr_per_file", fake_ocr)
    monkeypatch.setattr("app.services.llm.client.chat", fake_chat)
    out = asyncio.run(dieu_phoi.plan(files, options))
    AttachmentPlanResp.model_validate(out)
    return out


_FILES = [_pdf("don.pdf", 4), _pdf("tphs.pdf", 10)]
_TEXTS = {"don.pdf": _paged(_PAGES_1), "tphs.pdf": _paged(_PAGES_2)}


@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
def test_tat_tach_dung_anh_xa_hai_tep_hai_dong(monkeypatch, options):
    """Ảnh ánh xạ: tệp Đơn + Phiếu → dòng 1; tệp 20 trang Quyết định … Giấy xác nhận … → dòng 2, không tách."""
    types = [{"index": 0, "docTypes": ["don_de_nghi", "phieu_thong_tin"], "tenGiay": "Đơn đề nghị chi trả"},
             {"index": 1, "docTypes": ["quyet_dinh", "danh_sach", "giay_xac_nhan", "xac_nhan_cu_tru", "cccd"],
              "tenGiay": "Quyết định"}]
    out = _plan(monkeypatch, options, _FILES, _TEXTS, types)
    got = [(a["componentIndex"], a["fileIndex"], a["documentName"], a["loaiBan"]) for a in out["attachments"]]
    assert got == [(1, 0, "don", "Bản chính"), (2, 1, "tphs", "Bản chính")]
    assert all(a["target"] == "attp-row" and not a.get("sourceSegments") for a in out["attachments"])
    assert not any("Chưa có" in e for e in out["errors"]) and not any("gộp nhiều giấy" in e for e in out["errors"])


def test_tat_tach_tep_gop_ca_bo_vao_hai_dong_va_tep_le_mang_tieu_de():
    attachments, _, warnings = khong_tach.build_plan_items(
        [{"name": "ca-bo.pdf"}, {"name": "scan_001.pdf"}, {"name": "scan_002.pdf"}],
        {0: ["don_de_nghi", "giay_xac_nhan"], 1: ["hoa_don"], 2: ["other"]},
        titles={1: "Hóa đơn giá trị gia tăng", 2: ""})
    got = [(a["componentIndex"], a["fileIndex"], a["documentName"]) for a in attachments]
    # Tệp gộp giữ tên gốc (bỏ đuôi, trùng thì đánh số); tệp chưa rõ loại tên máy quét → tên mặc định của dòng.
    assert got == [(1, 0, "ca-bo"), (2, 0, "ca-bo 2"), (2, 1, "Hóa đơn giá trị gia tăng"),
                   (2, 2, "Giấy xác nhận của cơ sở giáo dục")]
    assert any("gộp nhiều giấy" in w for w in warnings)
    assert any("chưa rõ loại" in w and "scan_002.pdf" in w for w in warnings)


def test_thieu_giay_xac_nhan_canh_bao():
    _, _, warnings = khong_tach.build_plan_items([{"name": "don.pdf"}], {0: ["don_de_nghi", "phieu_thong_tin"]})
    assert any("Giấy xác nhận" in w and "dòng 2" in w for w in warnings)
    assert not any("Chưa có Đơn" in w for w in warnings)


def test_rule_type_theo_tieu_de_dau_tep():
    for text, doc_type in ((_DON, "don_de_nghi"), (_PHIEU, "phieu_thong_tin"), (_QD, "quyet_dinh"), (_DS, "danh_sach"),
                           (_GXN, "giay_xac_nhan"), (_CT07, "xac_nhan_cu_tru"), (_CCCD, "cccd"), ("", "other")):
        assert khong_tach.rule_type(text) == doc_type, doc_type
    assert khong_tach.normalize_type("Hóa đơn") == "hoa_don" and khong_tach.normalize_type("Đơn đề nghị") == "don_de_nghi"


_PORTAL_ROWS = ["- Đơn đề nghị theo Mẫu số 20 Phụ lục I Nghị định số 131/2021/NĐ-CP.",
                "- Giấy xác nhận theo Mẫu số 41 Phụ lục I Nghị định số 131/2021/NĐ-CP."]


def test_ten_dong_vao_dung_dong_tren_fe():
    """Như findAttachmentRowByComponent: thử STT trước (khớp tên), không khớp mới dò dòng đầu tiên khớp."""
    for index, row in khong_tach.ROWS.items():
        assert [i for i, r in enumerate(_PORTAL_ROWS, 1) if fold(row["componentName"]) in fold(r)] == [index]


_TITLES = ["ĐƠN ĐỀ NGHỊ CHI TRẢ TIỀN MIỄN, GIẢM HỌC PHÍ (Phụ lục IV)", "GIẤY XÁC NHẬN (Phụ lục V)",
           "XÁC NHẬN THÔNG TIN VỀ CƯ TRÚ"]


def test_khai_co_tach_o_ca_loi_va_tro_ly():
    kiem_khai_bao(KEY)
    assert "theo TỪNG TRANG" in tach.SYSTEM_PROMPT


@pytest.mark.asyncio
async def test_dieu_phoi_chi_tach_khi_bat_va_client_cat_duoc_trang(monkeypatch):
    await kiem_dieu_phoi(monkeypatch, PIPELINE)


@pytest.mark.asyncio
async def test_bat_tach_moi_giay_vao_dung_dong_khong_sot_trang(monkeypatch):
    items = await kiem_bat_tach(monkeypatch, PIPELINE, _TITLES, (0, 1))
    assert [i["componentIndex"] for i in items] == [1, 2, 2]


@pytest.mark.asyncio
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, options):
    await kiem_tat_tach(monkeypatch, PIPELINE, _TITLES, options)


@pytest.mark.asyncio
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch):
    await kiem_chia_loi(monkeypatch, PIPELINE, _TITLES)


# --------------------------------------------------------------------------------------
# REGISTRY + TRỢ LÝ
# --------------------------------------------------------------------------------------
def test_registry_dung_key_ke_khai_links():
    proc = registry.get_procedure(KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == KEY)
    assert link["code"] == "1.010821" and link["label"] == proc["label"]
    assert link["needsAgencySelect"] is True and "provinceOnlyAgency" not in link
    assert proc["supportsSplitDocuments"] is True and proc["collectFormContext"] is True
    module = f"app.pipelines.{PIPELINE}"
    assert registry.get_pipeline(KEY).__module__.startswith(module)
    assert registry.get_attach_pipeline(KEY).__module__.startswith(module)


def test_nhan_dien_khong_tranh_thu_tuc_mien_giam_hoc_phi():
    title = fold("Giải quyết chế độ hỗ trợ để theo học đến trình độ đại học tại các cơ sở giáo dục thuộc hệ thống giáo "
                 "dục quốc dân")
    hits = [p["key"] for p in registry.PROCEDURES
            if (p.get("detect") or {}).get("textIncludes")
            and all(fold(x) in title for x in p["detect"]["textIncludes"])]
    assert hits == [KEY]
    don_pl_iv = fold("Đơn đề nghị chi trả tiền miễn giảm học phí theo mẫu tại Phụ lục IV")
    assert not all(fold(x) in don_pl_iv for x in registry.get_procedure(KEY)["detect"]["textIncludes"])


def test_tro_ly_chon_co_quan_cap_xa_toan_quoc():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    proc = handfree.get_procedure(KEY)
    assert proc["keKhaiUrl"].endswith("7bd8df9cf897") and handfree.procedure_code(proc) == "1.010821"
    assert proc["maePortal"] is True and proc["maeAgencyLevel"] == "ward" and proc["supportsSplitDocuments"] is True
    assert "provinceOnly" not in proc and "agencySoFirst" not in proc
    assert handfree.is_allowed_in_province(proc, "khanhhoa") and handfree.is_allowed_in_province(proc, "quangtri")
    assert handfree.get_pipeline(KEY) is registry.get_pipeline(KEY)
    assert field_review_registry.get(KEY)["required"] == ()
    assert PROCEDURE_HMONG[KEY] and PROCEDURE_HINTS[KEY]
