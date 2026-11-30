"""Giải quyết chế độ trợ cấp ưu đãi đối với thân nhân liệt sĩ (1.010801) — cổng Bộ Nội vụ, cấp xã. Dữ liệu trong test là
bịa, chỉ giữ cấu trúc hồ sơ mẫu (Bản khai Mẫu 05 + Bằng Tổ quốc ghi công + văn bản đồng thuận + giấy khai sinh + giấy xác
nhận cơ sở giáo dục + giấy xác nhận khuyết tật + giấy xác nhận thu nhập Mẫu 47)."""

import asyncio
import base64
import json

import fitz
import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines._shared import fold
from app.pipelines.giai_quyet_che_do_tro_cap_uu_dai_than_nhan_liet_si.attach import planner as dieu_phoi
from app.pipelines.giai_quyet_che_do_tro_cap_uu_dai_than_nhan_liet_si.attach.dinh_kem_tach import planner as tach
from app.pipelines.giai_quyet_che_do_tro_cap_uu_dai_than_nhan_liet_si.process import mapper
from app.pipelines.giai_quyet_che_do_tro_cap_uu_dai_than_nhan_liet_si.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures import registry
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.process.schemas import FileItem

KEY = "giai-quyet-che-do-tro-cap-uu-dai-than-nhan-liet-si"

# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_NOI_O = {"quocGia": "Việt Nam", "tinh": "Hưng Yên", "xa": "Xã Vũ Thư", "chiTietDuoiXa": "Thôn Đông"}
_FACTS = dict(
    Don_HoTen="LÊ VĂN AN", Don_NgaySinh="03/12/2003", Don_GioiTinh="Nam", Don_SoDinhDanh="034203012345",
    Don_NgayCap="22/04/2021", Don_NoiCap="Cục Cảnh sát QLHC về TTXH", Don_NoiThuongTru=_NOI_O,
    Don_DienThoai="0912 345 678", Don_QuanHe="Con đẻ",
    Don_QueQuan={"quocGia": "Việt Nam", "tinh": "Hưng Yên", "xa": "Xã Vũ Thư", "chiTietDuoiXa": ""},
    Don_QueQuanCu="xã Minh Quang, huyện Vũ Thư, tỉnh Thái Bình",
    LietSi_HoTen="TRẦN THỊ BÌNH", LietSi_NgayHySinh="10/09/2024",
    LietSi_QueQuan={"quocGia": "Việt Nam", "tinh": "Hưng Yên", "xa": "Xã Vũ Thư"},
    LietSi_QueQuanCu="xã Minh Quang, huyện Vũ Thư, tỉnh Thái Bình",
    LietSi_SoBang="01234", LietSi_SoQuyetDinh="1234/QĐ-TTg", LietSi_NgayQuyetDinh="15/10/2026", Bang_ChungThuc="có",
    ThanNhan=[
        {"hoTen": "Trần Văn Cường", "ngaySinh": "1949", "soGiayTo": "Không có", "moiQuanHe": "Cha đẻ",
         "noiThuongTru": "Đã chết tháng 5/1982", "hoanCanh": "Đã chết"},
        {"hoTen": "Lê Văn Dũng", "ngaySinh": "12/05/1976", "soGiayTo": "034076012345", "moiQuanHe": "Chồng",
         "noiThuongTru": "Thôn Đông, xã Vũ Thư, tỉnh Hưng Yên", "hoanCanh": "Thương binh 41%, làm nông nghiệp"},
        {"hoTen": "Lê Văn An", "ngaySinh": "03/12/2003", "soGiayTo": "034203012345", "moiQuanHe": "Con đẻ",
         "noiThuongTru": "Thôn Đông, xã Vũ Thư, tỉnh Hưng Yên", "hoanCanh": "Đang đi học"},
        {"hoTen": "Lê Thị Én", "ngaySinh": "09/02/2012", "soGiayTo": "GKS số 25, quyển 01/2012", "moiQuanHe": "Con đẻ",
         "noiThuongTru": "Thôn Đông, xã Vũ Thư, tỉnh Hưng Yên", "hoanCanh": "Dưới 18 tuổi, học sinh lớp 9"},
    ],
    HoSo_GiayTo=[
        {"ten": "Văn bản đồng thuận về việc xác định người có công nuôi liệt sĩ Trần Thị Bình", "loaiBan": "Bản chính"},
        {"ten": "Bản sao chứng thực Giấy khai sinh số 25, quyển số 01/2012 – Lê Thị Én",
         "loaiBan": "Bản sao chứng thực"},
        {"ten": "Bằng Tổ quốc ghi công số 01234", "loaiBan": "Bản sao chứng thực"},  # mapper tự thêm → bỏ trùng
    ],
)
_ACCOUNT = {"formContext": {"applicantFullname": "Lê Văn An", "applicantIdentityNumber": "034203012345"}}


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _by_key(fields: list[dict]) -> dict:
    return {(item["name"], item.get("occurrence")): item["value"] for item in fields if not item.get("clear")}


def test_tu_nop_dien_phan_i_ii_va_eform_mau_05_nhu_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS), _ACCOUNT)
    got = _by_key(fields)
    # Phần I: ô khoá theo tài khoản không phát; ô trùng tên eForm mang occurrence 0.
    assert ("data[fullname]", 0) not in got and ("data[identityNumber]", 0) not in got
    assert got[("data[gender]", 0)] == "Nam" and got[("data[identityDate]", 0)] == "22/04/2021"
    assert got[("data[idIssuePlace]", None)] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert got[("data[province]", 0)] == "Tỉnh Hưng Yên" and got[("data[district]", None)] == "Xã Vũ Thư"
    assert got[("data[address]", 0)] == "Thôn Đông" and got[("data[phoneNumber]", 0)] == "0912345678"
    assert got[("data[isOwnerDossierCheck]", None)] is True
    assert got[("data[ownerFullname]", None)] == "LÊ VĂN AN" and got[("data[ownerBirthday]", None)] == "03/12/2003"
    # eForm Mẫu 05 — người khai (occurrence 1), quê quán ghi địa danh cũ ở ô "Số nhà, đường" bắt buộc.
    assert got[("data[fullname]", 1)] == "LÊ VĂN AN" and got[("data[identityNumber]", 1)] == "034203012345"
    assert got[("data[birthday]", 1)] == "03/12/2003" and got[("data[gender]", 1)] == "Nam"
    assert got[("data[phoneNumber]", 1)] == "0912345678"
    assert got[("data[identityAgency]", None)] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert got[("data[province]", 1)] == "Tỉnh Hưng Yên" and got[("data[village]", None)] == "Xã Vũ Thư"
    assert got[("data[address]", 1)] == "xã Minh Quang, huyện Vũ Thư, tỉnh Thái Bình"
    assert (got[("data[province1]", None)], got[("data[village1]", None)], got[("data[address1]", None)]) == (
        "Tỉnh Hưng Yên", "Xã Vũ Thư", "Thôn Đông")
    assert got[("data[moiQH]", None)] == "Con đẻ"
    # Liệt sĩ.
    assert got[("data[fullname1]", None)] == "TRẦN THỊ BÌNH" and got[("data[ngayHS]", None)] == "10/09/2024"
    assert got[("data[province2]", None)] == "Tỉnh Hưng Yên" and got[("data[village2]", None)] == "Xã Vũ Thư"
    assert got[("data[address2]", None)] == "Trước đây: xã Minh Quang, huyện Vũ Thư, tỉnh Thái Bình"
    assert (got[("data[soBang]", None)], got[("data[quyetDinhSo]", None)], got[("data[ngayCap]", None)]) == (
        "01234", "1234/QĐ-TTg", "15/10/2026")
    # Bảng thân nhân: chép nguyên văn; dòng chỉ có năm sinh để trống ô lịch + cảnh báo.
    assert got[("data[dataGrid][0][hoVaTen]", None)] == "Trần Văn Cường"
    assert ("data[dataGrid][0][ngayNSinh]", None) not in got
    assert got[("data[dataGrid][0][soCCCD]", None)] == "Không có"
    assert got[("data[dataGrid][0][nttt]", None)] == "Đã chết tháng 5/1982"
    assert got[("data[dataGrid][3][soCCCD]", None)] == "GKS số 25, quyển 01/2012"
    assert got[("data[dataGrid][3][ngayNSinh]", None)] == "09/02/2012"
    assert got[("data[dataGrid][1][hoanCanh]", None)] == "Thương binh 41%, làm nông nghiệp"
    assert any("chỉ ghi năm sinh" in w and "dòng 1" in w for w in warnings)
    # Ghi chú + Hồ sơ kèm theo gồm.
    assert got[("data[ghiChu]", None)] == (
        "Hồ sơ đề nghị giải quyết chế độ ưu đãi thân nhân liệt sĩ Trần Thị Bình (Bằng TQGC số 01234, QĐ 1234/QĐ-TTg "
        "ngày 15/10/2026). Người khai: Lê Văn An (con đẻ). Kèm: Văn bản đồng thuận về việc xác định người có công nuôi "
        "liệt sĩ Trần Thị Bình; Bản sao chứng thực Giấy khai sinh số 25, quyển số 01/2012 – Lê Thị Én.")
    rows = [(got[(f"data[hoSoDinhKem][{i}][textField1]", None)], got[(f"data[hoSoDinhKem][{i}][textField2]", None)])
            for i in range(4)]
    assert rows == [
        (mapper.BAN_KHAI_TITLE, "Bản chính"),
        ("Bản sao chứng thực Bằng “Tổ quốc ghi công” số 01234 – liệt sĩ Trần Thị Bình", "Bản sao chứng thực"),
        ("Văn bản đồng thuận về việc xác định người có công nuôi liệt sĩ Trần Thị Bình", "Bản chính"),
        ("Bản sao chứng thực Giấy khai sinh số 25, quyển số 01/2012 – Lê Thị Én", "Bản sao chứng thực"),
    ]
    assert ("data[hoSoDinhKem][4][textField1]", None) not in got
    assert {item["name"] for item in fields} <= set(UI_COMP_BY_NAME)
    assert not any("người làm đơn" in text for text in warnings)


def test_theo_to_khai_ghi_ca_o_khoa_phan_i_occurrence_0():
    """Bật "Lấy người nộp theo tờ khai": Phần I = người khai, ô khoá kèm enableInput, dù tài khoản là người khác."""
    options = {"submitterMode": "owner_as_submitter",
               "formContext": {"applicantFullname": "Phạm Thị Cán Bộ", "applicantIdentityNumber": "001190000999"}}
    fields, warnings = mapper.enrich(_facts(**_FACTS), options)
    by_key = {(item["name"], item.get("occurrence")): item for item in fields}
    assert by_key[("data[fullname]", 0)]["value"] == "LÊ VĂN AN" and by_key[("data[fullname]", 0)]["enableInput"] is True
    assert by_key[("data[identityNumber]", 0)]["value"] == "034203012345"
    assert by_key[("data[birthday]", 0)]["value"] == "03/12/2003"
    assert by_key[("data[fullname]", 1)]["value"] == "LÊ VĂN AN"
    assert by_key[("data[isOwnerDossierCheck]", None)]["value"] is True
    assert any("Lấy người nộp theo tờ khai" in text for text in warnings)


def test_theo_to_khai_thieu_ngay_sinh_xoa_o_phan_i_dung_occurrence():
    facts = {k: v for k, v in _FACTS.items() if k != "Don_NgaySinh"}
    fields, _ = mapper.enrich(_facts(**facts), {"submitterMode": "owner_as_submitter"})
    cleared = [item for item in fields if item.get("clear") and item["name"] == "data[birthday]"]
    assert cleared and cleared[0]["occurrence"] == 0


def test_nop_thay_bo_tich_chu_ho_so_eform_van_theo_nguoi_khai():
    options = {"formContext": {"applicantFullname": "Phạm Thị Cán Bộ", "applicantIdentityNumber": "001190000999"}}
    fields, warnings = mapper.enrich(_facts(**_FACTS), options)
    got = _by_key(fields)
    assert got[("data[isOwnerDossierCheck]", None)] is False and ("data[fullname]", 0) not in got
    assert got[("data[ownerFullname]", None)] == "LÊ VĂN AN" and got[("data[fullname]", 1)] == "LÊ VĂN AN"
    assert any("nộp thay" in text for text in warnings)


def test_noi_o_theo_mau_05_khong_theo_dia_danh_cu_tren_the():
    facts = {**_FACTS, "Person1_HoTen": "LÊ VĂN AN", "Person1_SoDinhDanh": "034203012345",
             "Person1_NoiCuTru": {"tinh": "Thái Bình", "xa": "Minh Quang", "chiTietDuoiXa": "Thôn Đông"}}
    got = _by_key(mapper.enrich(_facts(**facts), _ACCOUNT)[0])
    assert got[("data[ownerProvince]", None)] == "Tỉnh Hưng Yên" and got[("data[village1]", None)] == "Xã Vũ Thư"
    assert got[("data[hoSoDinhKem][4][textField1]", None)] == "Căn cước công dân số 034203012345 – Lê Văn An"


def test_thieu_liet_si_va_bang_than_nhan_canh_bao():
    facts = {k: v for k, v in _FACTS.items() if not k.startswith(("LietSi_", "ThanNhan"))}
    fields, warnings = mapper.enrich(_facts(**facts), _ACCOUNT)
    got = _by_key(fields)
    assert ("data[ghiChu]", None) not in got
    assert any("họ tên liệt sĩ" in w for w in warnings) and any("Liệt sĩ có những thân nhân" in w for w in warnings)


def test_schema_fields():
    assert {"Don_QueQuan", "Don_QueQuanCu", "Don_QuanHe", "LietSi_HoTen", "LietSi_SoBang", "LietSi_NgayQuyetDinh",
            "ThanNhan", "HoSo_GiayTo", "Bang_ChungThuc"} <= ALLOWED
    assert "Don_TieuDe" not in ALLOWED
    assert COMPACT_COMP_BY_NAME["ThanNhan"] == "x-array" and COMPACT_COMP_BY_NAME["LietSi_QueQuan"] == "x-select-area"


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM
# --------------------------------------------------------------------------------------
_TAIL = " Nội dung khai và chữ ký trên văn bản là đúng sự thật, nếu sai xin chịu trách nhiệm trước pháp luật. " * 3
_OCR = {
    "ban_khai": "Mẫu số 05 CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM BẢN KHAI Tình hình thân nhân liệt sĩ Họ và tên: LÊ VĂN AN "
                "Mối quan hệ với liệt sĩ: Con đẻ Họ và tên liệt sĩ: TRẦN THỊ BÌNH Liệt sĩ có những thân nhân sau" + _TAIL,
    "bang_tqgc": "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM TỔ QUỐC GHI CÔNG Liệt sĩ: TRẦN THỊ BÌNH Nguyên quán: xã Vũ Thư Đã "
                 "hy sinh ngày 10 tháng 9 năm 2024 Bằng số 01234 THỦ TƯỚNG CHÍNH PHỦ BẢN SAO" + _TAIL,
    "van_ban_dong_thuan": "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM VĂN BẢN ĐỒNG THUẬN Về việc xác định người có công nuôi "
                          "liệt sĩ Trần Thị Bình Chúng tôi là các thân nhân của liệt sĩ" + _TAIL,
    "giay_khai_sinh": "ỦY BAN NHÂN DÂN XÃ MINH QUANG Số: 25 Quyển số: 01/2012 GIẤY KHAI SINH Họ và tên: LÊ THỊ ÉN Giới "
                      "tính: Nữ Ngày, tháng, năm sinh: 09/02/2012 Họ và tên mẹ: TRẦN THỊ BÌNH" + _TAIL,
    "gxn_co_so_giao_duc": "TRƯỜNG ĐẠI HỌC KỸ THUẬT MẪU GIẤY XÁC NHẬN Sinh viên đang theo học tại Trường Anh: LÊ VĂN AN "
                          "Mã số sinh viên 2251030000 Hình thức đào tạo Chính quy" + _TAIL,
    "gxn_khuyet_tat": "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM GIẤY XÁC NHẬN KHUYẾT TẬT Số hiệu 11635.000123 Họ và tên: LÊ "
                      "VĂN GIANG Dạng khuyết tật: Khuyết tật vận động Mức độ khuyết tật: Khuyết tật đặc biệt nặng" + _TAIL,
    "gxn_thu_nhap": "Mẫu số 47 ỦY BAN NHÂN DÂN XÃ VŨ THƯ GIẤY XÁC NHẬN THU NHẬP Ông/bà: LÊ VĂN GIANG theo Giấy xác nhận "
                    "khuyết tật số hiệu 11635.000123 hiện không có thu nhập hằng tháng" + _TAIL,
}
_TYPES = list(_OCR)


def _paged(pages: list[str]) -> str:
    return "\n".join(f"───── Trang {p}/{len(pages)} ─────\n{t}" for p, t in enumerate(pages, start=1))


def _pdf(name, pages):
    doc = fitz.open()
    for _ in range(pages):
        doc.new_page()
    data = base64.b64encode(doc.tobytes()).decode()
    doc.close()
    return FileItem(name=name, type="application/pdf", role="doc", dataUrl=f"data:application/pdf;base64,{data}")


def _plan(monkeypatch, options, files, texts, *, segments=None, types=None, split_fails=False):
    async def fake_ocr(items):
        return [{"name": f["name"], "text": texts[f["name"]]} for f in items]

    async def fake_chat(messages, **_kwargs):
        if "docTypes" in messages[0]["content"]:  # prompt chế độ không tách
            return json.dumps({"documents": types or []})
        if split_fails:
            raise RuntimeError("LLM hết giờ")
        return json.dumps({"documents": segments or []})

    monkeypatch.setattr("app.services.ocr.ocr_per_file", fake_ocr)
    monkeypatch.setattr("app.services.llm.client.chat", fake_chat)
    out = asyncio.run(dieu_phoi.plan(files, options))
    AttachmentPlanResp.model_validate(out)
    return out


# Ảnh ánh xạ: 7 tệp lẻ (dòng 3 nhận 5 tệp theo thứ tự 3.1 → 3.5) + bộ hồ sơ gộp 7 trang trùng các tệp lẻ (không dùng).
_LE_FILES = [_pdf(f"{i + 1}_{t}.pdf", 1) for i, t in enumerate(_TYPES)] + [_pdf("tron-bo.pdf", len(_TYPES))]
_LE_TEXTS = {f"{i + 1}_{t}.pdf": _paged([_OCR[t]]) for i, t in enumerate(_TYPES)}
_LE_TEXTS["tron-bo.pdf"] = _paged([_OCR[t] for t in _TYPES])


@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
def test_tat_tach_dung_anh_xa_va_bo_tep_tron_bo(monkeypatch, options):
    # Thứ tự tải lên đảo ngược để kiểm dòng 3 vẫn xếp 3.1 → 3.5.
    files = list(reversed(_LE_FILES[:7])) + [_LE_FILES[7]]
    types = [{"index": i, "docTypes": [_TYPES[6 - i]]} for i in range(7)] + [{"index": 7, "docTypes": list(_TYPES)}]
    out = _plan(monkeypatch, options, files, _LE_TEXTS, types=types)
    got = [(a["componentIndex"], a["detectedType"], a["loaiBan"]) for a in out["attachments"]]
    assert got == [(1, "ban_khai", "Bản chính"), (2, "bang_tqgc", "Bản sao")] + [
        (3, t, "Bản chính") for t in _TYPES[2:]]
    assert all(a["target"] == "attp-row" and not a.get("sourceSegments") for a in out["attachments"])
    assert any("tron-bo.pdf" in e and "trùng nội dung" in e for e in out["errors"])
    assert not any("Chưa có" in e for e in out["errors"])


def test_tat_tach_tep_gop_duy_nhat_vao_moi_dong_mot_lan(monkeypatch):
    out = _plan(monkeypatch, {}, [_LE_FILES[7]], {"tron-bo.pdf": _LE_TEXTS["tron-bo.pdf"]},
                types=[{"index": 0, "docTypes": list(_TYPES)}])
    assert [a["componentIndex"] for a in out["attachments"]] == [1, 2, 3]
    assert all(a["documentName"].startswith("tron-bo") for a in out["attachments"])  # tệp gộp giữ tên gốc
    assert any("gộp nhiều giấy" in e for e in out["errors"])


def test_thieu_giay_bat_buoc_canh_bao_tung_dong(monkeypatch):
    out = _plan(monkeypatch, {}, [_LE_FILES[0]], {_LE_FILES[0].name: _LE_TEXTS[_LE_FILES[0].name]},
                types=[{"index": 0, "docTypes": ["ban_khai"]}])
    assert [a["componentIndex"] for a in out["attachments"]] == [1]
    assert any("dòng 2" in e for e in out["errors"]) and any("dòng 3" in e for e in out["errors"])


def test_bat_tach_cat_tep_tron_bo_dung_dong_khong_sot_trang(monkeypatch):
    # Bản khai 2 trang (trang 2 nối tiếp bảng thân nhân) + Bằng 2 trang (mặt sau lời chứng) + 5 giấy chứng minh.
    pages = [_OCR["ban_khai"], "6 Lê Văn An 03/12/2003 Con đẻ Đang đi học Người khai" + _TAIL, _OCR["bang_tqgc"],
             "CHỨNG THỰC BẢN SAO ĐÚNG VỚI BẢN CHÍNH Số chứng thực 1356" + _TAIL] + [_OCR[t] for t in _TYPES[2:]]
    segments = [{"fileIndex": 0, "pageFrom": 1, "pageTo": 2, "type": "ban_khai"},
                {"fileIndex": 0, "pageFrom": 3, "pageTo": 4, "type": "bang_tqgc"}]
    segments += [{"fileIndex": 0, "pageFrom": p, "pageTo": p, "type": t} for p, t in zip(range(5, 10), _TYPES[2:])]
    out = _plan(monkeypatch, {"splitDocuments": True}, [_pdf("tron-bo.pdf", 9)], {"tron-bo.pdf": _paged(pages)},
                segments=segments)
    got = [(a["componentIndex"], a["sourceSegments"][0]["pageIndexes"]) for a in out["attachments"]]
    assert got == [(1, [0, 1]), (2, [2, 3]), (3, [4]), (3, [5]), (3, [6]), (3, [7]), (3, [8])]
    covered = sorted(p for a in out["attachments"] for s in a["sourceSegments"] for p in s["pageIndexes"])
    assert covered == list(range(9))
    assert not any("Chưa có" in e for e in out["errors"])


def test_bat_tach_ma_chia_giay_loi_thi_dinh_nguyen_tep(monkeypatch):
    out = _plan(monkeypatch, {"splitDocuments": True}, [_LE_FILES[7]], {"tron-bo.pdf": _LE_TEXTS["tron-bo.pdf"]},
                types=[{"index": 0, "docTypes": list(_TYPES)}], split_fails=True)
    assert out["errors"][0].startswith("attachment_agent (tách)")
    assert [a["componentIndex"] for a in out["attachments"]] == [1, 2, 3]
    assert not any(a.get("sourceSegments") for a in out["attachments"])


def test_rule_type_theo_tieu_de():
    for doc_type, text in _OCR.items():
        assert tach._rule_type(text) == doc_type, doc_type
    assert tach._normalize_type("Bằng Tổ quốc ghi công") == "bang_tqgc"
    assert tach._normalize_type("Giấy xác nhận thu nhập Mẫu 47") == "gxn_thu_nhap"


_PORTAL_ROWS = [
    "Đơn đề nghị Mẫu số 05 Phụ lục I Nghị định số 131/2021/NĐ- CP. (Cổng DVC cấu hình văn bản đề nghị dưới dạng EForm "
    "điện tử (Cá nhân dùng mã định danh đăng nhập qua VneID, không cần ký số))",
    "- Bản sao được chứng thực từ Bằng “Tổ quốc ghi công”. (Thay thế thành phần hồ sơ “Bản sao được chứng thực từ giấy "
    "khai sinh hoặc trích lục khai sinh” bằng dữ liệu từ Cơ sở dữ liệu hộ tịch điện tử …)",
    "- Và một trong các giấy tờ sau: Trường hợp thân nhân là người có công nuôi liệt sĩ phải có văn bản đồng thuận … "
    "Trường hợp thân nhân là con chưa đủ 18 tuổi phải có thêm bản sao được chứng thực từ giấy khai sinh hoặc trích lục "
    "khai sinh … giấy xác nhận thu nhập theo Mẫu số 47 Phụ lục I Nghị định số 131/2021/NĐ-CP …",
]


def test_ten_dong_vao_dung_dong_tren_fe():
    """Như findAttachmentRowByComponent: thử STT trước (khớp tên), không khớp mới dò dòng đầu tiên khớp."""
    for index, row in tach._ROWS.items():
        assert [i for i, r in enumerate(_PORTAL_ROWS, 1) if fold(row["componentName"]) in fold(r)] == [index]


# --------------------------------------------------------------------------------------
# REGISTRY + TRỢ LÝ
# --------------------------------------------------------------------------------------
def test_registry_dung_key_ke_khai_links():
    proc = registry.get_procedure(KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == KEY)
    assert link["code"] == "1.010801" and link["label"] == proc["label"]
    assert link["needsAgencySelect"] is True and "provinceOnlyAgency" not in link
    assert proc["supportsSplitDocuments"] is True and proc["collectFormContext"] is True
    module = "app.pipelines.giai_quyet_che_do_tro_cap_uu_dai_than_nhan_liet_si"
    assert registry.get_pipeline(KEY).__module__.startswith(module)
    assert registry.get_attach_pipeline(KEY).__module__.startswith(module)


def test_nhan_dien_khong_tranh_thu_tuc_liet_si_khac():
    title = fold("Giải quyết chế độ trợ cấp ưu đãi đối với thân nhân liệt sĩ")
    hits = [p["key"] for p in registry.PROCEDURES
            if (p.get("detect") or {}).get("textIncludes")
            and all(fold(x) in title for x in p["detect"]["textIncludes"])]
    assert hits == [KEY]


def test_tro_ly_chon_co_quan_cap_xa_toan_quoc():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    proc = handfree.get_procedure(KEY)
    assert proc["keKhaiUrl"].endswith("60aeab6fb018") and handfree.procedure_code(proc) == "1.010801"
    assert proc["maePortal"] is True and proc["maeAgencyLevel"] == "ward" and proc["supportsSplitDocuments"] is True
    assert "provinceOnly" not in proc and "agencySoFirst" not in proc
    assert handfree.is_allowed_in_province(proc, "khanhhoa") and handfree.is_allowed_in_province(proc, "quangtri")
    assert handfree.get_pipeline(KEY) is registry.get_pipeline(KEY)
    assert field_review_registry.get(KEY)["required"] == ()
    assert PROCEDURE_HMONG[KEY] and PROCEDURE_HINTS[KEY]
