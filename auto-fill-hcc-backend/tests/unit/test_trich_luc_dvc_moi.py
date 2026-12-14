import asyncio
import re
import unicodedata
from pathlib import Path

import pytest

from app.pipelines.trich_luc_dvc_moi.attach.dinh_kem_khong_tach.planner import build_plan_items
from app.pipelines.trich_luc_dvc_moi.process import mapper, reason
from app.pipelines.trich_luc_dvc_moi.process.schema import UI_COMP_BY_NAME
from app.procedures.registry import PROCEDURES

KEY = "trich-luc-ks"
SNAPSHOT = (Path(__file__).resolve().parents[3] / "html mới" / "trích lụcc" / "trích lục html mới.html")
ACCOUNT = {"applicantFullname": "NGUYEN VAN A", "applicantIdentityNumber": "001090000001"}


@pytest.fixture(autouse=True)
def _che_do_thuong(monkeypatch):
    # Test ở đây mô tả chế độ thường; chế độ demo (che_do_demo.BAT) có bộ test riêng.
    from app.pipelines.trich_luc_dvc_moi import che_do_demo
    monkeypatch.setattr(che_do_demo, "BAT", False)
    # Test ở đây khoá logic của biểu mẫu đủ ô (giới tính, dân tộc, nơi cư trú) — logic giữ lại phòng cổng thêm lại;
    # biểu mẫu hiện hành đã gỡ các ô đó, có bộ test riêng (test_trich_luc_bieu_mau_hien_hanh.py).
    monkeypatch.setattr(mapper, "UI_REMOVED_BY_PORTAL", frozenset())


def _fold(value: str) -> str:
    text = unicodedata.normalize("NFD", value).replace("Đ", "D").replace("đ", "d")
    return re.sub(r"\s+", " ", "".join(c for c in text if unicodedata.category(c) != "Mn")).lower()


def _context(relation="", other="", subject_id="", status="còn sống", event="khai sinh", declared="không có",
             to_khai="không có", doi_chieu="không xác định"):
    return (
        "<phan_vai_da_xac_dinh>\n"
        f"<nguoi_duoc_cap>\nHọ tên: TRAN THI B\nSố định danh: {subject_id}\nTrạng thái: {status}\n</nguoi_duoc_cap>\n"
        f"<giay_to_ho_tich>\nLoại ghi trên tờ khai: {declared}\nLoại trích lục cần cấp: {event}\n</giay_to_ho_tich>\n"
        f"<quan_he>\nQuan hệ ghi trên tờ khai: {to_khai}\nĐối chiếu với người nộp: {doi_chieu}\n"
        f"Kết luận: {relation}\nQuan hệ khác: {other}\nCăn cứ: x\n</quan_he>\n"
        "</phan_vai_da_xac_dinh>"
    )


def _enrich(values: dict, context: str, account=ACCOUNT):
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    return mapper.enrich(fields, {"formContext": account, "_reasoning_context": context})


SUBJECT = {
    "NguoiDuocCap_HoTen": "Tran Thi B",
    "NguoiDuocCap_SoDinhDanh": "001190000002",
    "NguoiDuocCap_NgaySinh": "01/02/1990",
    "NguoiDuocCap_GioiTinh": "Nữ",
    "NguoiDuocCap_SoGiayTo": "001190000002",
    "NguoiDuocCap_NgayCap": "02/03/2021",
    "NguoiDuocCap_NoiCuTru": {"quocGia": "Việt Nam", "tinh": "Lâm Đồng", "xa": "Phường Xuân Hương", "diaChi": "Số 1"},
    "GiayTo_LoaiSuKien": "birth",
    "GiayTo_CoQuanDangKy": "Ủy ban nhân dân phường X",
    "GiayTo_So": "12/1990",
    "GiayTo_NgayDangKy": "05/02/1990",
    "SoLuongBanSao": "02",
}


def _names(out):
    return [f["name"] for f in out]


def test_registry_entry_wires_new_package():
    entry = next(p for p in PROCEDURES if p["key"] == KEY)
    assert entry["hasAttachmentStep"] is True
    assert entry["detect"]["textPriority"] and entry["detect"]["headingDisabled"]
    assert entry["detect"]["urlScope"] == ["://dichvucong.gov.vn/nop-ho-so"]


@pytest.mark.skipif(not SNAPSHOT.exists(), reason="thiếu snapshot cổng")
def test_detect_phrases_and_ui_keys_exist_in_snapshot():
    html = SNAPSHOT.read_text(encoding="utf-8")
    body = _fold(re.sub(r"<[^>]+>", " ", html))
    entry = next(p for p in PROCEDURES if p["key"] == KEY)
    for phrase in entry["detect"]["textIncludes"]:
        assert _fold(phrase) in body
    data_names = set(re.findall(r'data-name="([A-Za-z0-9_]+?)__\d+"', html))
    # Ô "Quan hệ khác" và bốn ô địa chỉ người được cấp chỉ render theo điều kiện → không có trong snapshot.
    # "citizenPhone" (SĐT khối người nộp): cổng thêm sau ngày chụp snapshot này, có trong snapshot TTHN mới hơn.
    # "citizenHotenCha" / "citizenHotenMe": cổng thêm sau ngày chụp snapshot này.
    # Hai ô vợ / chồng chỉ render khi chọn loại trích lục kết hôn.
    conditional = {"citizenField8", "citizenField21", "citizenNDK_TinhThanh", "citizenNDK_PhuongXa", "citizenField38",
                   "citizenPhone", "citizenHotenCha", "citizenHotenMe",
                   "citizenNDK_GioiTinh",  # cổng thêm lại ô giới tính sau ngày chụp snapshot này
                   "citizenHotenVohoacChong", "citizenNgaysinhVohoacChong"}
    for name in set(UI_COMP_BY_NAME) - conditional:
        assert name in data_names, name


_SUBJECT_BLOCK = ("citizenField32", "citizenField21", "citizenField38")


def _subject_block(out):
    return [f for f in out if f["name"].startswith("citizenNDK_") or f["name"] in _SUBJECT_BLOCK]


def test_ban_than_tra_khoi_nguoi_duoc_cap_theo_tai_khoan_va_chi_ghi_khi_o_con_trong():
    context = _context("Mẹ đẻ", subject_id=ACCOUNT["applicantIdentityNumber"]).replace("TRAN THI B", "NGUYEN VAN A")
    values = {**SUBJECT, "NguoiDuocCap_HoTen": "Nguyễn Văn A",
              "NguoiDuocCap_SoDinhDanh": ACCOUNT["applicantIdentityNumber"]}
    out, warnings = _enrich(values, context)
    by = {f["name"]: f["value"] for f in out}
    assert out[0]["name"] == "citizenQuanhe" and out[0]["value"] == "Bản thân"
    # Số giấy tờ lượt trích đọc ra số khác → theo tài khoản; tài khoản lưu tên không dấu → giữ tên có dấu trên giấy.
    assert by["citizenNDK_SoDinhDanh"] == by["citizenNDK_SoGiayToTuyThan"] == ACCOUNT["applicantIdentityNumber"]
    assert by["citizenNDK_HoVaTen"] == "NGUYỄN VĂN A"
    # Tài khoản không gửi ngày sinh, nơi cư trú → theo giấy tờ của chính người đó.
    assert by["citizenNDK_NgaySinh"] == "01/02/1990" and by["citizenNDK_PhuongXa"] == "Phường Xuân Hương"
    # Cổng tự chép khối này từ người nộp: mọi ô của khối chỉ ghi khi còn trống, ô ngoài khối ghi như thường.
    block = _subject_block(out)
    assert all(f.get("onlyIfEmpty") is True for f in block)
    assert not any(f.get("onlyIfEmpty") for f in out if f not in block)
    assert "citizenLoaiViecYeuCau" in by and "citizencauhoi3" in by
    assert not warnings


def test_nguoi_khac_thi_khoi_nguoi_duoc_cap_ghi_de_nhu_cu():
    out, _ = _enrich(SUBJECT, _context("Mẹ đẻ"))
    assert _subject_block(out) and not any(f.get("onlyIfEmpty") for f in out)


def test_kinh_gui_and_tai_left_to_extension_tool_account():
    out, _ = _enrich(SUBJECT, _context("Mẹ đẻ"))
    assert not {"citizenField27", "citizenField37"} & set(_names(out))


def test_cmnd_issuer_never_defaulted():
    values = {**SUBJECT, "NguoiDuocCap_SoGiayTo": "060145645", "NguoiDuocCap_NgayCap": "07/03/1979"}
    out, _ = _enrich(values, _context("Mẹ đẻ"))
    by = {f["name"]: f for f in out}
    assert by["citizenNDK_LoaiGiayToTuyThan"]["value"] == "Chứng minh nhân dân"
    assert "citizenNDK_NoiCap" not in by


def test_no_extract_type_when_not_stated():
    values = {k: v for k, v in SUBJECT.items() if k != "GiayTo_LoaiSuKien"}
    out, _ = _enrich(values, _context("Mẹ đẻ", event="không xác định"))
    names = _names(out)
    assert "citizenLoaiViecYeuCau" not in names and "citizenTenGiayToHoTich" not in names


def test_relation_other_person_fills_subject_block_in_order():
    out, warnings = _enrich(SUBJECT, _context("Mẹ đẻ", subject_id="001190000002"))
    names = _names(out)
    by = {f["name"]: f for f in out}
    assert by["citizenQuanhe"]["value"] == "Mẹ đẻ"
    assert names.index("citizenQuanhe") < names.index("citizenNDK_HoVaTen")
    assert by["citizenNDK_HoVaTen"]["value"] == "TRAN THI B"
    assert by["citizenNDK_NoiCap"]["value"]  # mặc định theo ngày cấp
    address = ["citizenNDK_Noicutru", "citizenField21", "citizenNDK_TinhThanh", "citizenNDK_PhuongXa", "citizenField38"]
    assert [n for n in names if n in address] == address
    assert by["citizenField21"]["value"] == "Việt Nam"
    assert by["citizenNDK_PhuongXa"]["value"] == "Phường Xuân Hương" and by["citizenField38"]["value"] == "Số 1"
    assert by["citizenSoLuongBanSao"]["value"] == "2"
    assert by["citizenLoaiViecYeuCau"]["value"].startswith("Giấy khai sinh")
    assert not warnings


@pytest.mark.parametrize("reason_event,code", [
    ("chấm dứt giám sát giám hộ", "supervision_end"), ("nuôi con nuôi", "adoption"),
    ("thay đổi cải chính", "civil_change"), ("khai tử", "death"),
])
def test_all_extract_types_map_to_portal_option(reason_event, code):
    values = {k: v for k, v in SUBJECT.items() if k != "GiayTo_LoaiSuKien"}
    out, _ = _enrich(values, _context("Mẹ đẻ", event=reason_event))
    by = {f["name"]: f for f in out}
    assert by["citizenLoaiViecYeuCau"]["value"] == mapper._EVENT_TO_OPTION[code]


def test_to_khai_ghi_khai_sinh_thang_trich_luc_khai_tu_kem_theo():
    # Tờ khai xin bản sao khai sinh, hồ sơ kèm trích lục khai tử của chính người đó (mở thừa kế).
    values = {**SUBJECT, "GiayTo_LoaiSuKien": "death", "GiayTo_TenGiayTo": "Trích lục khai tử",
              "GiayTo_So": "175/2025", "GiayTo_NgayDangKy": "17/11/2025"}
    out, warnings = _enrich(values, _context("Con đẻ", status="đã chết", event="khai tử", declared="Khai Sinh"))
    by = {f["name"]: f for f in out}
    assert by["citizenLoaiViecYeuCau"]["value"] == mapper._EVENT_TO_OPTION["birth"]
    assert by["citizenTenGiayToHoTich"]["value"] == "Giấy khai sinh"
    assert not {"citizencauhoi3", "citizencauhoi5", "citizenHoSo_CoQuanDangKy"} & set(by)
    assert any("khác loại" in w for w in warnings)


def test_ban_cam_doan_khong_phai_giay_ho_tich_bo_trong_thong_tin_dang_ky():
    # Lượt trích lấy bản cam đoan làm giấy hộ tịch gốc: cơ quan/ngày là nơi/ngày làm cam đoan → bỏ cả cụm,
    # loại việc yêu cầu vẫn giữ.
    values = {**SUBJECT, "GiayTo_LoaiSuKien": "civil_change", "GiayTo_TenGiayTo": "Bản cam đoan",
              "GiayTo_CoQuanDangKy": "UBND Phường Y", "GiayTo_So": "", "GiayTo_NgayDangKy": "03/04/2025"}
    out, warnings = _enrich(values, _context("Mẹ đẻ", event="thay đổi cải chính"))
    by = {f["name"]: f for f in out}
    assert by["citizenLoaiViecYeuCau"]["value"] == mapper._EVENT_TO_OPTION["civil_change"]
    assert not {"citizenTenGiayToHoTich", "citizenHoSo_CoQuanDangKy", "citizencauhoi3", "citizencauhoi5"} & set(by)
    assert any("cam đoan" in w for w in warnings)


def test_giay_ho_tich_that_van_giu_thong_tin_dang_ky():
    values = {**SUBJECT, "GiayTo_LoaiSuKien": "marriage", "GiayTo_TenGiayTo": "Giấy chứng nhận kết hôn",
              "GiayTo_NgayDangKy": "03/04/2001"}
    out, warnings = _enrich(values, _context("Mẹ đẻ", event="kết hôn"))
    by = {f["name"]: f["value"] for f in out}
    assert by["citizenTenGiayToHoTich"] == "Giấy chứng nhận kết hôn"
    assert by["citizenHoSo_CoQuanDangKy"] and by["citizencauhoi5"] == "03/04/2001"
    assert not any("cam đoan" in w for w in warnings)


@pytest.mark.parametrize("declared,code", [
    ("Trích lục khai tử", "death"), ("chấm dứt giám hộ", "guardianship_end"),
    ("nhận cha, mẹ, con", "parent_child"), ("Giấy khai sinh (bản sao)", "birth"),
])
def test_loai_ghi_tren_to_khai_map_dung(declared, code):
    assert mapper._declared_event(_context(declared=declared)) == code


@pytest.mark.parametrize("declared", ["Bản sao", "không có", "khai sinh, kết hôn"])
def test_loai_ghi_tren_to_khai_mo_ho_thi_theo_ket_luan(declared):
    out, _ = _enrich(SUBJECT, _context("Mẹ đẻ", declared=declared))
    by = {f["name"]: f for f in out}
    assert by["citizenLoaiViecYeuCau"]["value"] == mapper._EVENT_TO_OPTION["birth"]
    assert by["citizencauhoi3"]["value"] == "12/1990"


def test_llm_self_rejected_when_identity_differs():
    out, warnings = _enrich(SUBJECT, _context("Bản thân"))
    assert {f["name"]: f["value"] for f in out}["citizenQuanhe"] == "Khác"
    assert "citizenNDK_HoVaTen" in _names(out)
    assert warnings


def test_self_never_for_deceased():
    values = {**SUBJECT, "NguoiDuocCap_SoDinhDanh": ACCOUNT["applicantIdentityNumber"], "GiayTo_LoaiSuKien": "death"}
    out, warnings = _enrich(values, _context("Bản thân", status="đã chết", event="khai tử"))
    assert {f["name"]: f["value"] for f in out}["citizenQuanhe"] == "Khác"
    assert warnings


def test_other_relation_needs_text():
    out, _ = _enrich(SUBJECT, _context("Khác", other="Em ruột"))
    by = {f["name"]: f for f in out}
    assert by["citizenQuanhe"]["value"] == "Khác" and by["citizenField8"]["value"] == "Em ruột"
    out, warnings = _enrich(SUBJECT, _context("Khác"))
    by = {f["name"]: f for f in out}
    assert by["citizenQuanhe"]["value"] == "Khác" and by["citizenQuanhe"].get("default") is True
    assert "citizenField8" not in by and warnings


def test_khong_co_to_khai_chon_khac_khong_de_trong():
    # Hồ sơ chỉ có giấy khai sinh, không tờ khai → không có quan hệ để lấy, cổng không cho để trống.
    out, warnings = _enrich(SUBJECT, _context("Không xác định"))
    by = {f["name"]: f for f in out}
    assert by["citizenQuanhe"]["value"] == "Khác" and by["citizenQuanhe"].get("default") is True
    assert "citizenField8" not in by
    assert "citizenNDK_HoVaTen" in by
    assert warnings


@pytest.mark.parametrize("to_khai,doi_chieu,expected", [
    ("Mẹ", "không xác định", "Mẹ đẻ"),
    ("Bố", "cùng người — số trùng", "Bố đẻ"),
    ("con", "không xác định", "Con đẻ"),
])
def test_quan_he_tren_to_khai_thang_khi_phan_vai_chua_chot(to_khai, doi_chieu, expected):
    out, warnings = _enrich(SUBJECT, _context("Không xác định", to_khai=to_khai, doi_chieu=doi_chieu))
    by = {f["name"]: f for f in out}
    assert by["citizenQuanhe"]["value"] == expected and not by["citizenQuanhe"].get("default")
    assert not warnings


def test_quan_he_tren_to_khai_khong_co_nhan_thi_khac_kem_chu():
    out, _ = _enrich(SUBJECT, _context("Không xác định", to_khai="Em ruột"))
    by = {f["name"]: f["value"] for f in out}
    assert by["citizenQuanhe"] == "Khác" and by["citizenField8"] == "Em ruột"


def test_to_khai_cua_nguoi_khac_khong_lay_quan_he():
    out, warnings = _enrich(SUBJECT, _context("Không xác định", to_khai="Mẹ", doi_chieu="khác người — số lệch"))
    assert {f["name"]: f["value"] for f in out}["citizenQuanhe"] == "Khác"
    assert warnings


def test_child_under_14_without_card_has_no_id_cluster():
    values = {k: v for k, v in SUBJECT.items() if k not in ("NguoiDuocCap_NgayCap", "NguoiDuocCap_SoGiayTo")}
    values["NguoiDuocCap_NgaySinh"] = "01/02/2020"
    values["NguoiDuocCap_SoDinhDanh"] = "001320000002"  # bé gái sinh 2020: mã thế kỷ/giới tính 3, năm 20
    out, _ = _enrich(values, _context("Mẹ đẻ"))
    names = _names(out)
    assert "citizenNDK_SoDinhDanh" in names
    assert "citizenNDK_SoGiayToTuyThan" not in names and "citizenNDK_LoaiGiayToTuyThan" not in names


def test_reason_render_and_truncated_block():
    raw = ("<nguoi_nop>\nHọ tên: A\n</nguoi_nop>\n<nguoi_duoc_cap>\nHọ tên: B\nSố định danh: 1\n</nguoi_duoc_cap>\n"
           "<giay_to_ho_tich>\nLoại trích lục cần cấp: khai sinh\n</giay_to_ho_tich>\n<quan_he>\nKết luận: Mẹ đẻ")
    ctx = reason._render_context(raw, {"formContext": ACCOUNT})
    assert "<phan_vai_da_xac_dinh>" in ctx
    assert reason.labeled_value(reason.section(ctx, "quan_he"), "Kết luận") == "Mẹ đẻ"
    assert reason._render_context("không có khối nào", {}) == ""


def test_reason_hint_marks_documents_with_account_id():
    docs = [{"name": "a", "text": "Số 001 090 000 001"}, {"name": "b", "text": "khác"}]
    content = reason._build_user_content(docs, {"formContext": ACCOUNT})
    assert "Tài liệu chứa đúng số định danh này: 1." in content


def test_reason_hint_so_lech_va_dong_ho_ten_tai_khoan():
    docs = [
        {"name": "a", "text": "Họ, chữ đệm, tên người cha: NGUYỄN VĂN A\nSố: 001090000007"},
        {"name": "b", "text": "Họ tên: Nguyen Van Anh\nSố: 001090000001"},
    ]
    content = reason._build_user_content(docs, {"formContext": ACCOUNT})
    assert "Tài liệu chứa đúng số định danh này: 2." in content
    assert "Tài liệu chứa số lệch 1–2 chữ số so với số này: 1." in content
    # "Nguyen Van Anh" không phải "Nguyen Van A": khớp nguyên từ.
    assert 'tài liệu 1: "Họ, chữ đệm, tên người cha: NGUYỄN VĂN A"' in content
    assert "tài liệu 2:" not in content


def _context_khong_xac_dinh_nguoi_duoc_cap():
    return ("<phan_vai_da_xac_dinh>\n<nguoi_duoc_cap>\nKhông xác định\n</nguoi_duoc_cap>\n"
            "<giay_to_ho_tich>\nLoại trích lục cần cấp: không xác định\n</giay_to_ho_tich>\n"
            "<quan_he>\nĐối chiếu với người nộp: không xác định\nDòng giấy ghi quan hệ: không có\n"
            "Kết luận: Không xác định\n</quan_he>\n</phan_vai_da_xac_dinh>")


def test_chi_co_the_nguoi_nop_la_ban_than_to_vang_va_giu_thong_tin_the():
    """Hồ sơ chỉ có CCCD của chủ tài khoản (không tờ khai / ủy quyền / giấy hộ tịch) → xin bản sao cho bản thân."""
    values = {"NguoiDuocCap_HoTen": "Nguyen Van A", "NguoiDuocCap_SoDinhDanh": ACCOUNT["applicantIdentityNumber"],
              "NguoiDuocCap_SoGiayTo": ACCOUNT["applicantIdentityNumber"], "NguoiDuocCap_NgaySinh": "01/01/1990",
              "NguoiDuocCap_GioiTinh": "Nam"}
    out, warnings = _enrich(values, _context_khong_xac_dinh_nguoi_duoc_cap())
    by = {f["name"]: f for f in out}
    assert by["citizenQuanhe"]["value"] == "Bản thân" and by["citizenQuanhe"].get("default") is True
    assert by["citizenNDK_SoDinhDanh"]["value"] == ACCOUNT["applicantIdentityNumber"]
    assert warnings
    # Thẻ đọc ra là của người khác (khác số tài khoản) → không suy "Bản thân", bỏ khối như cũ.
    other = {**values, "NguoiDuocCap_SoDinhDanh": "001090000099", "NguoiDuocCap_SoGiayTo": "001090000099"}
    out, _ = _enrich(other, _context_khong_xac_dinh_nguoi_duoc_cap())
    by = {f["name"]: f for f in out}
    assert by["citizenQuanhe"]["value"] == "Khác"
    # Loại cư trú "Thường trú" là mặc định (viền vàng), không phải dữ liệu đọc từ thẻ người khác.
    assert not [n for n in by if (n.startswith("citizenNDK_") and n != "citizenNDK_LoaiCuTru")
                or n == "citizenField32"]
    assert by["citizenNDK_LoaiCuTru"].get("default") is True


def test_so_luot_trich_trung_tai_khoan_nhung_khac_ten_giu_quan_he_phan_vai():
    # Lượt trích chép số giấy tờ tùy thân của người đi khai (= người nộp) sang người được cấp.
    out, _ = _enrich({**SUBJECT, "NguoiDuocCap_SoDinhDanh": ACCOUNT["applicantIdentityNumber"]}, _context("Mẹ đẻ"))
    by = {f["name"]: f["value"] for f in out}
    assert by["citizenQuanhe"] == "Mẹ đẻ"
    assert by.get("citizenNDK_SoDinhDanh") != ACCOUNT["applicantIdentityNumber"]


def test_so_luot_trich_trung_tai_khoan_cung_ten_la_ban_than():
    values = {**SUBJECT, "NguoiDuocCap_HoTen": "Nguyễn Văn A",
              "NguoiDuocCap_SoDinhDanh": ACCOUNT["applicantIdentityNumber"]}
    context = _context("Không xác định").replace("Họ tên: TRAN THI B", "Họ tên: NGUYỄN VĂN A")
    out, _ = _enrich(values, context)
    assert {f["name"]: f["value"] for f in out}["citizenQuanhe"] == "Bản thân"


def test_phan_vai_ban_than_so_lech_mot_chu_so_van_la_ban_than():
    out, _ = _enrich(SUBJECT, _context("Bản thân", subject_id="001090000007"))
    assert {f["name"]: f["value"] for f in out}["citizenQuanhe"] == "Bản thân"


_OCR_KHAI_SINH = ("Họ, chữ đệm, tên: TRẦN THỊ B\nHọ, chữ đệm, tên người mẹ: NGUYỄN VĂN A\n"
                  "Họ, chữ đệm, tên người đi khai sinh: NGUYỄN VĂN A\nQuan hệ với người được khai sinh: Mẹ")


def _enrich_evidence(relation, role, quote, ocr=_OCR_KHAI_SINH, event="khai sinh", account=ACCOUNT):
    context = _context(relation, event=event).replace(
        "Kết luận:", f"Vai người nộp trên giấy: {role}\nDòng giấy ghi quan hệ: {quote}\nKết luận:")
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in SUBJECT.items()]
    out, _ = mapper.enrich(fields, {"formContext": account, "_reasoning_context": context, "_ocr_text": ocr})
    return {f["name"]: f["value"] for f in out}["citizenQuanhe"]


@pytest.mark.parametrize("relation,role,quote,expected", [
    ("Mẹ đẻ", "mẹ", "Họ, chữ đệm, tên người mẹ: NGUYỄN VĂN A", "Mẹ đẻ"),
    ("Mẹ đẻ", "không có", "không có", "Khác"),
    # Dòng chép không có trong OCR (diễn giải) → không phải căn cứ.
    ("Mẹ đẻ", "mẹ", "Giấy khai sinh tài liệu 1: người mẹ = người nộp", "Khác"),
    # Vai không khớp nhãn: người mẹ trên giấy không thể là "Bố đẻ".
    ("Bố đẻ", "mẹ", "Họ, chữ đệm, tên người mẹ: NGUYỄN VĂN A", "Khác"),
    # Vai người đi khai không kèm dòng quan hệ → chỉ là người làm thủ tục.
    ("Mẹ đẻ", "người đi khai", "Họ, chữ đệm, tên người đi khai sinh: NGUYỄN VĂN A", "Khác"),
    ("Mẹ đẻ", "người đi khai có dòng quan hệ", "Quan hệ với người được khai sinh: Mẹ", "Mẹ đẻ"),
    # Dòng vai cha / mẹ phải ghi chính tên người nộp.
    ("Mẹ đẻ", "mẹ", "Họ, chữ đệm, tên: TRẦN THỊ B", "Khác"),
    # Căn cứ là dòng "Quan hệ với ...: X" → nhãn theo X, kể cả khi LLM đảo chiều nhãn.
    ("Con đẻ", "người đi khai có dòng quan hệ", "Quan hệ với người được khai sinh: Mẹ", "Mẹ đẻ"),
    ("Mẹ đẻ", "người đi khai", "Quan hệ với người được khai sinh: Mẹ", "Khác"),
])
def test_nhan_chi_tiet_phai_co_can_cu_kiem_duoc(relation, role, quote, expected):
    assert _enrich_evidence(relation, role, quote) == expected


def test_can_cu_ten_nguoi_nop_lech_mot_ky_tu_do_ocr_van_nhan():
    account = {"applicantFullname": "NGUYỄN THỊ HOÀNG ANH", "applicantIdentityNumber": "001190000009"}
    ocr = "Họ, chữ đệm, tên người mẹ: NGUYỄN THỊ HOÀNG AN"
    assert _enrich_evidence("Mẹ đẻ", "mẹ", ocr, ocr=ocr, account=account) == "Mẹ đẻ"


@pytest.mark.parametrize("relation", ["Vợ", "Chồng"])
def test_trich_luc_ket_hon_to_khai_xin_cho_vo_chong_giu_quan_he(relation):
    # Tờ khai xin cấp cho người kia trên giấy kết hôn → người được cấp là người kia, quan hệ theo tờ khai.
    out, _ = _enrich({**SUBJECT, "GiayTo_LoaiSuKien": "marriage"},
                     _context(relation, subject_id=SUBJECT["NguoiDuocCap_SoDinhDanh"], event="kết hôn"))
    by = {f["name"]: f["value"] for f in out}
    assert by["citizenQuanhe"] == relation
    assert by["citizenNDK_SoDinhDanh"] == SUBJECT["NguoiDuocCap_SoDinhDanh"]


def test_ban_than_ma_luot_trich_doc_nguoi_khac_khong_ghep_hai_nguoi():
    out, _ = _enrich({**SUBJECT, "GiayTo_LoaiSuKien": "marriage"},
                     _context("Bản thân", subject_id=ACCOUNT["applicantIdentityNumber"], event="kết hôn"))
    by = {f["name"]: f["value"] for f in out}
    assert by["citizenQuanhe"] == "Bản thân"
    # Lượt trích đọc khối người được cấp theo người kia trên giấy kết hôn: chỉ trả ô lấy được từ tài khoản, không
    # ghép ngày sinh / giới tính / nơi cư trú của người kia vào.
    assert by["citizenNDK_HoVaTen"] == "NGUYEN VAN A"
    assert by["citizenNDK_SoDinhDanh"] == ACCOUNT["applicantIdentityNumber"]
    assert not {"citizenNDK_NgaySinh", "citizenNDK_GioiTinh", "citizenNDK_NgayCap", "citizenNDK_PhuongXa"} & set(by)
    # Không có ngày cấp thì loại thẻ / nơi cấp chỉ là suy đoán → chỉ trả số.
    assert by["citizenNDK_SoGiayToTuyThan"] == ACCOUNT["applicantIdentityNumber"]
    assert "citizenNDK_LoaiGiayToTuyThan" not in by and "citizenNDK_NoiCap" not in by


def test_khai_tu_vo_chong_van_giu_nhan():
    values = {**SUBJECT, "GiayTo_LoaiSuKien": "death"}
    out, _ = _enrich(values, _context("Vợ", status="đã chết", event="khai tử"))
    assert {f["name"]: f["value"] for f in out}["citizenQuanhe"] == "Vợ"


@pytest.mark.parametrize("name,line,expected", [
    ("Nguyễn Văn A", "Họ tên mẹ: NGUYEN VAN A", "exact"),
    ("Nguyễn Văn A", "Họ tên: Nguyễn Văn An", ""),
    ("Nguyễn Trinh Hương", "Người vợ: Nguyễn Trinh Hưng", "near"),
    ("Nguyễn Minh Nhã", "Người đi khai tử: Nguyễn Nhã", ""),
    ("Nguyễn Thị Ưa", "Họ và tên Nguyễn Thị Ưu", "near"),
    ("Nguyễn Văn An", "Họ tên: Nguyễn Văn Anh", ""),
])
def test_name_match(name, line, expected):
    assert reason.name_match(name, line) == expected


def test_attach_plan_puts_every_file_on_the_single_row():
    items = build_plan_items(["gks.pdf", "cccd.jpg", "uy-quyen.pdf"])
    assert [i["fileIndex"] for i in items] == [0, 1, 2]
    assert {i["slotIndex"] for i in items} == {0}
    assert all(i["target"] == "fixed-slot" and i["noChooserClick"] for i in items)


def test_attach_plan_async_contract(monkeypatch):
    from app.pipelines.trich_luc_dvc_moi.attach import plan
    from app.pipelines.trich_luc_dvc_moi.attach.dinh_kem_khong_tach import planner
    from app.process.schemas import FileItem
    from app.services import ocr

    async def fake_ocr(files):
        return [{"text": "VĂN BẢN ỦY QUYỀN ..."} for _ in files]

    async def fake_chat(*_args, **_kwargs):
        return '{"documents":[{"index":0,"documentName":"Văn bản ủy quyền"}]}'

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(planner.client, "chat", fake_chat)
    files = [FileItem(name="IMG_9.jpg", type="image/jpeg", dataUrl="data:,", role=""),
             FileItem(name="ghi-chu.docx", type="application/msword", dataUrl="data:,", role="")]
    res = asyncio.run(plan(files, {}))
    assert res["errors"] == []
    # Tệp OCR được → tên theo giấy tờ; tệp không OCR → giữ tên gốc. Mọi tệp vẫn vào dòng duy nhất.
    assert [i["documentName"] for i in res["attachments"]] == ["Văn bản ủy quyền", "ghi-chu"]
    assert {i["slotIndex"] for i in res["attachments"]} == {0}


def test_attach_ten_trung_duoc_danh_so():
    items = build_plan_items(["a.jpg", "b.jpg"], {0: "Căn cước công dân", 1: "Căn cước công dân"})
    assert [i["documentName"] for i in items] == ["Căn cước công dân", "Căn cước công dân 2"]


_CUM_GIAY_TO = ("citizenNDK_SoGiayToTuyThan", "citizenNDK_NgayCap", "citizenNDK_NoiCap",
                "citizenNDK_LoaiGiayToTuyThan", "citizenNDK_SoDinhDanh")


def _the_cua_nguoi_nop(**extra):
    return {"NguoiDuocCap_HoTen": "Tran Van C", "NguoiDuocCap_LoaiGiayTo": "Căn cước",
            "NguoiDuocCap_SoGiayTo": ACCOUNT["applicantIdentityNumber"], "NguoiDuocCap_NgayCap": "28/06/2021",
            "NguoiDuocCap_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
            "GiayTo_LoaiSuKien": "death", **extra}


def test_khai_tu_khong_lay_the_cua_nguoi_nop_cho_nguoi_da_chet():
    out, warnings = _enrich(_the_cua_nguoi_nop(), _context("Không xác định", status="đã chết", event="khai tử"))
    names = _names(out)
    assert "citizenNDK_HoVaTen" in names
    assert not [n for n in _CUM_GIAY_TO if n in names]
    assert any("trùng số của người nộp" in w for w in warnings)


def test_nguoi_khac_ten_khong_lay_the_cua_nguoi_nop():
    out, warnings = _enrich(_the_cua_nguoi_nop(GiayTo_LoaiSuKien="birth"), _context("Mẹ đẻ"))
    by = {f["name"]: f["value"] for f in out}
    assert by.get("citizenQuanhe") == "Mẹ đẻ"
    assert not [n for n in _CUM_GIAY_TO if n in by]
    assert any("trùng số của người nộp" in w for w in warnings)


def test_chinh_chu_tai_khoan_chua_chot_quan_he_van_giu_the():
    values = _the_cua_nguoi_nop(NguoiDuocCap_HoTen="Nguyen Van A", GiayTo_LoaiSuKien="birth")
    out, _ = _enrich(values, _context("Không xác định"))
    by = {f["name"]: f["value"] for f in out}
    assert by.get("citizenNDK_SoGiayToTuyThan") == ACCOUNT["applicantIdentityNumber"]


def test_khai_tu_giu_giay_to_that_cua_nguoi_da_chet():
    values = _the_cua_nguoi_nop(NguoiDuocCap_SoGiayTo="123456789", NguoiDuocCap_NgayCap="01/02/1990",
                                NguoiDuocCap_LoaiGiayTo="CMND", NguoiDuocCap_NoiCap="Công an tỉnh Lâm Đồng")
    out, _ = _enrich(values, _context("Không xác định", status="đã chết", event="khai tử"))
    by = {f["name"]: f["value"] for f in out}
    assert by.get("citizenNDK_SoGiayToTuyThan") == "123456789"


def _the_nguoi_khac(**extra):
    # Hồ sơ chỉ có CCCD của một người khác (không phải người nộp đang đăng nhập), giấy hộ tịch không ghi giấy tờ.
    return {**SUBJECT, "NguoiDuocCap_HoTen": "Trần Văn Ông", "NguoiDuocCap_GioiTinh": "Nam",
            "NguoiDuocCap_NgaySinh": "1934", "NguoiDuocCap_SoDinhDanh": "", "NguoiDuocCap_SoGiayTo": "001168000009",
            "NguoiDuocCap_NgayCap": "28/06/2021", "GiayTo_LoaiSuKien": "death", "GiayTo_NgayDangKy": "02/06/2008",
            **extra}


def test_so_the_ma_hoa_gioi_tinh_nam_sinh_khac_nguoi_duoc_cap_thi_bo():
    out, warnings = _enrich(_the_nguoi_khac(), _context("Con đẻ"))
    assert "citizenNDK_SoGiayToTuyThan" not in _names(out) and "citizenNDK_NgayCap" not in _names(out)
    assert any("không khớp người được cấp" in w for w in warnings)


def test_the_cap_sau_ngay_khai_tu_thi_bo():
    # Số khớp giới tính + năm sinh nhưng thẻ cấp SAU ngày đăng ký khai tử → không thể là thẻ người đã chết.
    out, _ = _enrich(_the_nguoi_khac(NguoiDuocCap_SoGiayTo="001034000009"), _context("Con đẻ"))
    assert "citizenNDK_SoGiayToTuyThan" not in _names(out)


def test_the_khop_nguoi_da_chet_van_giu():
    out, _ = _enrich(_the_nguoi_khac(NguoiDuocCap_SoGiayTo="001034000009", NguoiDuocCap_NgayCap="01/01/2005"),
                     _context("Con đẻ"))
    assert "citizenNDK_SoGiayToTuyThan" in _names(out)


def test_chi_co_so_dinh_danh_van_dien_loai_va_so_giay_to():
    # Số CCCD chính là số định danh: không đọc được số giấy tờ / ngày cấp thì vẫn điền từ số định danh.
    values = {k: v for k, v in SUBJECT.items() if k not in ("NguoiDuocCap_SoGiayTo", "NguoiDuocCap_NgayCap")}
    out, _ = _enrich(values, _context("Mẹ đẻ"))
    by = {f["name"]: f["value"] for f in out}
    assert by.get("citizenNDK_SoGiayToTuyThan") == SUBJECT["NguoiDuocCap_SoDinhDanh"]
    assert by.get("citizenNDK_LoaiGiayToTuyThan")


def test_to_khai_ghep_the_dung_nguoi_lech_nam_sinh_van_giu():
    # Tờ khai ghi ngày sinh người được cấp lệch năm mã hoá trong thẻ, nhưng người yêu cầu cùng tên + đúng số thẻ.
    values = {**SUBJECT, "NguoiDuocCap_NgaySinh": "01/02/1970"}
    context = _context("Không xác định").replace(
        "<quan_he>\n", "<quan_he>\nNgười yêu cầu tờ khai: TRAN THI B — 001190000002\n")
    out, warnings = _enrich(values, context)
    by = {f["name"]: f["value"] for f in out}
    assert by.get("citizenNDK_SoGiayToTuyThan") == "001190000002"
    assert by.get("citizenNDK_LoaiGiayToTuyThan")
    assert any("kiểm tra lại ngày sinh" in w for w in warnings)
    assert not any("không khớp người được cấp" in w for w in warnings)


def _area_fields(out):
    return {f["name"]: f for f in out if f["name"] in {"citizenNDK_TinhThanh", "citizenNDK_PhuongXa", "citizenField38"}}


def test_noi_cu_tru_bo_tinh_bia_va_suy_tinh_tu_ten_xa():
    # Tờ khai chỉ ghi "xã Bình Chương", LLM tự điền một tỉnh không có trên giấy.
    values = {**SUBJECT, "NguoiDuocCap_NoiCuTru": {"tinh": "Tỉnh Thái Nguyên", "xa": "Bình Chương", "diaChi": "Thôn 1"}}
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    out, _ = mapper.enrich(fields, {"formContext": ACCOUNT, "_reasoning_context": _context(),
                                    "_ocr_text": "Nơi cư trú: Thôn 1, xã Bình Chương"})
    area = _area_fields(out)
    assert area["citizenNDK_TinhThanh"]["value"] == "Quảng Ngãi"
    assert area["citizenNDK_PhuongXa"]["value"] == "Xã Bình Chương"


def test_noi_cu_tru_xa_khong_chon_duoc_thi_bo_trong_va_bao():
    values = {**SUBJECT, "NguoiDuocCap_NoiCuTru": {"tinh": "Lâm Đồng", "xa": "Xã Khongcothat", "diaChi": "Số 1"}}
    out, warnings = _enrich(values, _context())
    area = _area_fields(out)
    assert "citizenNDK_PhuongXa" not in area
    # Ô chi tiết chỉ giữ số nhà / đường, không nối thêm tên xã đã đọc.
    assert area["citizenField38"]["value"] == "Số 1"
    assert area["citizenField38"].get("default") is True
    assert any("Phường/Xã" in w for w in warnings)


def test_noi_cu_tru_phuong_so_co_so_0_dau_van_doi_sang_don_vi_moi():
    # CMND cũ in "Phường 06" (không ghi thành phố trong ô huyện): vẫn ra phường mới, chi tiết không kèm phường cũ.
    values = {**SUBJECT, "NguoiDuocCap_NoiCuTru": {"tinh": "Lâm Đồng", "xa": "Phường 06", "diaChi": "Số 1 - Đường A"}}
    out, warnings = _enrich(values, _context())
    area = _area_fields(out)
    assert area["citizenNDK_PhuongXa"]["value"] == "Phường Cam Ly - Đà Lạt"
    assert area["citizenField38"]["value"] == "Số 1 - Đường A"
    assert area["citizenField38"].get("default") is not True
    assert not any("Phường/Xã" in w for w in warnings)


# Giấy chứng nhận kết hôn mẫu cũ: ô "Số:" góc trên viết tay OCR không ra chữ số, LLM vớ dòng "Số:" của khối CMND.
_OCR_GIAY_KET_HON = """Mẫu TP/HT-1999-B.2
Số: ...M.......
Quyển số:...01...
GIẤY CHỨNG NHẬN KẾT HÔN
Họ và tên chồng: TRAN VAN C
Giấy CMND/Giấy tờ hợp lệ thay thế(3): ....

Số: 123456789
Cấp tại: Công an tỉnh Lâm Đồng
Họ và tên vợ: LE THI D
Giấy CMND/Giấy tờ hợp lệ thay thế(3): ....

Số: 987654321
Cấp tại: Công an tỉnh Lâm Đồng"""
_CHONG = {"NguoiDuocCap_HoTen": "Tran Van C", "NguoiDuocCap_NgaySinh": "10/04/1975", "NguoiDuocCap_GioiTinh": "Nam",
          "NguoiDuocCap_LoaiGiayTo": "CMND", "NguoiDuocCap_SoGiayTo": "123456789", "NguoiDuocCap_NgayCap": "10/01/1991",
          "NguoiDuocCap_NoiCap": "Công an tỉnh Lâm Đồng", "GiayTo_LoaiSuKien": "marriage",
          "GiayTo_TenGiayTo": "Giấy chứng nhận kết hôn", "GiayTo_CoQuanDangKy": "UBND Phường X"}


def _enrich_ket_hon(values: dict):
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    return mapper.enrich(fields, {"formContext": ACCOUNT, "_ocr_text": _OCR_GIAY_KET_HON,
                                  "_reasoning_context": _context("Không xác định", event="kết hôn")})


@pytest.mark.parametrize("so", ["123456789", "987654321"])
def test_so_dang_ky_trung_so_cmnd_thi_bo_trong(so):
    out, warnings = _enrich_ket_hon({**_CHONG, "GiayTo_So": so})
    by = {f["name"]: f["value"] for f in out}
    assert "citizencauhoi3" not in by
    assert by["citizenNDK_SoGiayToTuyThan"] == "123456789"
    assert any("trùng số CMND/CCCD" in w for w in warnings)


def test_so_dang_ky_that_van_giu():
    out, warnings = _enrich_ket_hon({**_CHONG, "GiayTo_So": "111"})
    assert {f["name"]: f["value"] for f in out}["citizencauhoi3"] == "111"
    assert not any("trùng số CMND/CCCD" in w for w in warnings)


# Trích lục (bản sao) mẫu in: số trích lục đầu giấy + dòng "Số: <n> ngày ..." dưới nơi đăng ký.
_OCR_TRICH_LUC_KHAI_TU = """UBND PHƯỜNG X
Số: 27/TLKT-BS
Phường X, ngày 02 tháng 3 năm 2021
TRÍCH LỤC KHAI TỬ
(BẢN SAO)
Họ, chữ đệm, tên: TRAN THI B
Đã được đăng ký khai tử tại: UBND phường X
Số: 9 ngày 02 tháng 3 năm 2021
Thực hiện trích lục từ: Sổ đăng ký khai tử"""
_OCR_TO_KHAI = """TỜ KHAI
CẤP BẢN SAO TRÍCH LỤC HỘ TỊCH
Đã đăng ký tại: UBND phường X ngày 02 tháng 3 năm 2021 số 9 Quyển số: 01"""
_KHAI_TU = {**SUBJECT, "GiayTo_LoaiSuKien": "death", "GiayTo_TenGiayTo": "Trích lục khai tử",
            "GiayTo_NgayDangKy": "02/03/2021"}


def _so_dang_ky(values: dict, ocr: str, event="khai tử") -> str:
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    out, _ = mapper.enrich(fields, {"formContext": ACCOUNT, "_ocr_text": ocr,
                                    "_reasoning_context": _context("Không xác định", event=event)})
    return {f["name"]: f["value"] for f in out}.get("citizencauhoi3", "")


@pytest.mark.parametrize("llm_value,expected", [
    ("27/TLKT-BS", "9"), ("9", "9"), ("9 ngày 02/03/2021", "9"), ("", "9"),
    ("9/2021", "9/2021"),  # cách ghi "<số>/<năm>" cán bộ quen dùng → giữ
])
def test_so_dang_ky_trich_luc_lay_so_goc_trong_than(llm_value, expected):
    assert _so_dang_ky({**_KHAI_TU, "GiayTo_So": llm_value}, _OCR_TRICH_LUC_KHAI_TU) == expected


@pytest.mark.parametrize("line,expected", [
    ("Số: 32 ngày 02 tháng 3 năm 2021", "32"),
    ("Số: 35/2021 ngày 02/3/2021", "35/2021"),
    ("Cấp số: 7 Quyển số: 01 Ngày đăng ký: 02/3/2021", "7"),
])
def test_so_dang_ky_trich_luc_cac_dang_dong_goc(line, expected):
    ocr = _OCR_TRICH_LUC_KHAI_TU.replace("Số: 9 ngày 02 tháng 3 năm 2021", line)
    assert _so_dang_ky({**_KHAI_TU, "GiayTo_So": "27/TLKT-BS"}, ocr) == expected


def test_so_dang_ky_trich_luc_dang_noi_ghi():
    ocr = ("Số: 328/2023/TLKT-BS\nTRÍCH LỤC KHAI TỬ\n"
           "Nơi ghi: UBND xã X, Sổ đăng ký khai tử, quyển số 02, số 33/2023, ngày 05/01/2023")
    assert _so_dang_ky({**_KHAI_TU, "GiayTo_So": "328/2023/TLKT-BS"}, ocr) == "33/2023"


def test_trich_luc_khong_co_dong_goc_thi_giu_so_dau_giay():
    ocr = "Số: 27/TLKT-BS\nTRÍCH LỤC KHAI TỬ\nHọ, chữ đệm, tên: TRAN THI B"
    assert _so_dang_ky({**_KHAI_TU, "GiayTo_So": "27/TLKT-BS"}, ocr) == "27/TLKT-BS"


def test_so_dang_ky_trich_luc_khai_sinh():
    ocr = "Số: 64 /TLKS-BS\nTRÍCH LỤC KHAI SINH\nĐăng ký khai sinh tại: UBND phường X\nSố: 140 ngày: 17/4/2013"
    assert _so_dang_ky({**SUBJECT, "GiayTo_So": "64/TLKS-BS"}, ocr, event="khai sinh") == "140"


def test_so_lech_han_dong_goc_thi_giu_luot_trich():
    # Lượt trích đọc số từ nguồn khác (tờ khai) khác hẳn số dòng gốc: không tự đổi, để thanh tra / cán bộ xử.
    assert _so_dang_ky({**_KHAI_TU, "GiayTo_So": "15"}, _OCR_TRICH_LUC_KHAI_TU) == "15"


def test_ho_so_co_to_khai_cung_so_goc():
    ocr = _OCR_TO_KHAI + "\n" + _OCR_TRICH_LUC_KHAI_TU
    assert _so_dang_ky({**_KHAI_TU, "GiayTo_So": "27/TLKT-BS"}, ocr) == "9"


def test_trich_luc_khac_loai_khong_lay_so_dau_giay():
    assert _so_dang_ky({**SUBJECT, "GiayTo_So": "12/1990"}, _OCR_TRICH_LUC_KHAI_TU, event="khai sinh") == "12/1990"


def test_nhieu_trich_luc_cung_loai_giu_so_luot_trich():
    other = _OCR_TRICH_LUC_KHAI_TU.replace("27/TLKT-BS", "28/TLKT-BS").replace("Số: 9 ngày", "Số: 10 ngày")
    ocr = _OCR_TRICH_LUC_KHAI_TU + "\n" + other
    assert _so_dang_ky({**_KHAI_TU, "GiayTo_So": "9/2021"}, ocr) == "9/2021"


def _co_quan(values: dict, ocr: str, event="khai tử") -> str:
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    out, _ = mapper.enrich(fields, {"formContext": ACCOUNT, "_ocr_text": ocr,
                                    "_reasoning_context": _context("Không xác định", event=event)})
    return {f["name"]: f["value"] for f in out}.get("citizenHoSo_CoQuanDangKy", "")


@pytest.mark.parametrize("llm_value,expected", [
    ("UBND phường X", "UBND phường X, huyện Y, tỉnh Z"),       # cắt mất huyện, tỉnh → lấy đủ dòng
    ("UBND xã Khác", "UBND xã Khác"),                          # cơ quan khác hẳn → giữ lượt trích
])
def test_co_quan_dang_ky_chep_du_cap_nhu_dong_goc(llm_value, expected):
    ocr = ("Số: 64 /TLKS-BS\nTRÍCH LỤC KHAI SINH\nĐăng ký khai sinh tại: UBND phường X, huyện Y, tỉnh Z\n"
           "Số: 140 ngày: 17/4/2013")
    assert _co_quan({**SUBJECT, "GiayTo_CoQuanDangKy": llm_value}, ocr, event="khai sinh") == expected


def test_ma_trich_luc_khac_khong_thay_so_dang_ky():
    # Trích lục cải chính: số đầu giấy là của việc cải chính, không phải số đăng ký gốc.
    ocr = "Số: 452/2026/TLCCHT\nTRÍCH LỤC\nSố: 385 ngày 06/06/1985"
    assert _so_dang_ky({**_KHAI_TU, "GiayTo_So": "385/1985"}, ocr) == "385/1985"


def _run_with_vision(monkeypatch, fields: list[dict], vision_reply: str):
    from app.pipelines.trich_luc_dvc_moi.process import runner as tl_runner

    calls = []

    async def fake_shared_run(*_args, **_kwargs):
        return {"fields": [dict(f) for f in fields], "reasoning_context": _context("Không xác định", event="kết hôn"),
                "ocr_text": _OCR_GIAY_KET_HON}

    async def fake_chat(messages, **_kwargs):
        calls.append(messages)
        return {"content": vision_reply, "usage": {}}

    monkeypatch.setattr(tl_runner.runner, "run", fake_shared_run)
    monkeypatch.setattr(tl_runner, "_page_images", lambda files: [b"jpeg"])
    monkeypatch.setattr(tl_runner.ocr_qwen, "chat", fake_chat)
    res = asyncio.run(tl_runner.run({"doc": [{"name": "a.pdf", "type": "application/pdf", "dataUrl": "data:,"}]},
                                    {"formContext": ACCOUNT}))
    return res, calls


def _compact(values: dict) -> list[dict]:
    return [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]


def test_thieu_ngay_dang_ky_thi_qwen_doc_anh_bu(monkeypatch):
    res, calls = _run_with_vision(monkeypatch, _compact(_CHONG), '{"ngay_dang_ky": "25/11/2005"}')
    by = {f["name"]: f["value"] for f in res["fields"]}
    assert len(calls) == 1
    assert by["citizencauhoi5"] == "25/11/2005"
    assert res["extracted"]["visionPatched"] == ["GiayTo_NgayDangKy"]


def test_da_co_ngay_dang_ky_thi_khong_goi_qwen(monkeypatch):
    res, calls = _run_with_vision(monkeypatch, _compact({**_CHONG, "GiayTo_NgayDangKy": "01/02/2003"}),
                                  '{"ngay_dang_ky": "25/11/2005"}')
    assert calls == []
    assert {f["name"]: f["value"] for f in res["fields"]}["citizencauhoi5"] == "01/02/2003"


def test_khong_thay_giay_ho_tich_thi_khong_goi_qwen(monkeypatch):
    values = {k: v for k, v in _CHONG.items() if not k.startswith("GiayTo_")}
    _, calls = _run_with_vision(monkeypatch, _compact(values), '{"ngay_dang_ky": "25/11/2005"}')
    assert calls == []


@pytest.mark.parametrize("reply", ['{"ngay_dang_ky": "10/01/1991"}', '{"ngay_dang_ky": "01/01/1960"}',
                                   '{"ngay_dang_ky": "31/02/2005"}', '{"ngay_dang_ky": ""}', "không đọc được"])
def test_ngay_qwen_doc_khong_hop_ly_thi_bo(monkeypatch, reply):
    # Trùng ngày cấp CMND, trước ngày sinh, ngày không có thật, trống, trả lời không phải JSON.
    res, calls = _run_with_vision(monkeypatch, _compact(_CHONG), reply)
    assert len(calls) == 1
    assert "citizencauhoi5" not in {f["name"] for f in res["fields"]}


# Trích lục khai tử chỉ in "Nơi chết", không có dòng cư trú. _KHAI_TU mang sẵn nơi cư trú Số 1, Phường Xuân Hương.
_DONG_DANG_KY = "Đã được đăng ký khai tử tại"
_DONG_NOI_CHET = "Nơi chết: Số 1, phường Xuân Hương, tỉnh Lâm Đồng"
_OCR_NOI_CHET = _OCR_TRICH_LUC_KHAI_TU.replace(_DONG_DANG_KY, f"{_DONG_NOI_CHET}\n{_DONG_DANG_KY}")
_DONG_CU_TRU = "Nơi cư trú cuối cùng: Số 1, phường Xuân Hương, tỉnh Lâm Đồng"


def _enrich_khai_tu(ocr: str, values=_KHAI_TU, event="khai tử"):
    return mapper.enrich(_compact(values), {"formContext": ACCOUNT, "_ocr_text": ocr,
                                            "_reasoning_context": _context("Không xác định", event=event)})


@pytest.mark.parametrize("ocr", [
    _OCR_NOI_CHET,
    _OCR_NOI_CHET.replace("phường Xuân Hương,", "phường Xuân\nHương,"),  # OCR xuống dòng giữa địa chỉ
    _OCR_NOI_CHET + "\n\n---\n\n===== cccd.jpg =====\nNơi thường trú: Số 9, phường Y, tỉnh Z",  # CCCD người thân
])
def test_khai_tu_noi_chet_khong_phai_noi_cu_tru(ocr):
    out, warnings = _enrich_khai_tu(ocr)
    by = {f["name"]: f["value"] for f in out}
    assert not _area_fields(out)
    assert by["citizenNDK_Noicutru"] == "1" and by["citizenField21"] == "Việt Nam"
    assert any("không ghi nơi cư trú" in w for w in warnings)


def test_khai_tu_chet_tai_nha_lay_dia_chi_nha_lam_noi_cu_tru_to_vang():
    ocr = _OCR_NOI_CHET.replace("Nơi chết: Số 1,", "Nơi chết: Tại nhà ở Số 1,")
    out, warnings = _enrich_khai_tu(ocr)
    area = _area_fields(out)
    assert area["citizenNDK_PhuongXa"]["value"] == "Phường Xuân Hương" and area["citizenField38"]["value"] == "Số 1"
    assert area["citizenNDK_PhuongXa"].get("default") and area["citizenField38"].get("default")
    assert any("chết tại nhà" in w for w in warnings)


def test_khai_tu_khong_co_dia_chi_nao_van_mo_san_o_cu_tru():
    values = {k: v for k, v in _KHAI_TU.items() if k != "NguoiDuocCap_NoiCuTru"}
    out, warnings = _enrich_khai_tu(_OCR_NOI_CHET.replace(_DONG_NOI_CHET, "Nơi chết: Bệnh viện A, tỉnh Lâm Đồng"), values)
    by = {f["name"]: f["value"] for f in out}
    assert not _area_fields(out) and by["citizenNDK_Noicutru"] == "1"
    assert any("không ghi nơi cư trú" in w for w in warnings)


@pytest.mark.parametrize("ocr", [
    _OCR_NOI_CHET.replace(_DONG_NOI_CHET, f"{_DONG_CU_TRU}\n{_DONG_NOI_CHET}"),  # cư trú trùng nơi chết
    _OCR_NOI_CHET.replace(_DONG_NOI_CHET, f"{_DONG_CU_TRU}\nNơi chết: Bệnh viện A, tỉnh Lâm Đồng"),
])
def test_khai_tu_co_dong_cu_tru_thi_giu_noi_cu_tru(ocr):
    out, _ = _enrich_khai_tu(ocr)
    area = _area_fields(out)
    assert area["citizenNDK_PhuongXa"]["value"] == "Phường Xuân Hương" and area["citizenField38"]["value"] == "Số 1"


def test_khai_sinh_co_dong_noi_chet_van_giu_noi_cu_tru():
    out, _ = _enrich_khai_tu(_OCR_NOI_CHET, SUBJECT, "khai sinh")
    assert _area_fields(out)["citizenNDK_PhuongXa"]["value"] == "Phường Xuân Hương"


def _co_quan_dang_ky(ocr: str, llm_value="UBND phường X") -> str:
    out, _ = _enrich_khai_tu(ocr, {**_KHAI_TU, "GiayTo_CoQuanDangKy": llm_value})
    return {f["name"]: f["value"] for f in out}["citizenHoSo_CoQuanDangKy"]


_OCR_CO_QUAN_DU = _OCR_TRICH_LUC_KHAI_TU.replace("tại: UBND phường X", "tại: UBND phường X, thành phố Y, tỉnh Z")


@pytest.mark.parametrize("ocr", [
    _OCR_CO_QUAN_DU,
    _OCR_CO_QUAN_DU.replace("thành phố Y, ", "thành phố Y,\n"),  # xuống dòng, không nuốt dòng "Số: ..." ngay dưới
    f"{_DONG_DANG_KY}: UBND phường X, thành phố Y, tỉnh Z\n\n---\n\n===== cccd.jpg =====\nHọ và tên: A",  # cuối tệp
])
def test_khai_tu_co_quan_dang_ky_lay_nguyen_dong(ocr):
    assert _co_quan_dang_ky(ocr) == "UBND phường X, thành phố Y, tỉnh Z"


@pytest.mark.parametrize("ocr", [
    _OCR_TO_KHAI + "\n" + _OCR_CO_QUAN_DU,
    _OCR_CO_QUAN_DU + "\n" + _OCR_CO_QUAN_DU.replace("phường X,", "phường W,"),
])
def test_co_to_khai_hoac_nhieu_noi_dang_ky_giu_gia_tri_luot_trich(ocr):
    assert _co_quan_dang_ky(ocr) == "UBND phường X"


def test_noi_cu_tru_xa_cu_doi_sang_don_vi_moi_thi_chi_tiet_khong_kem_ten_xa_cu():
    values = {**SUBJECT, "NguoiDuocCap_NoiCuTru": {"tinh": "Lâm Đồng", "huyen": "Đà Lạt", "xa": "Phường 9",
                                                   "diaChi": "Số 1"}}
    out, _ = _enrich(values, _context())
    area = _area_fields(out)
    assert area["citizenNDK_PhuongXa"]["value"] == "Phường Lâm Viên - Đà Lạt"
    assert area["citizenField38"]["value"] == "Số 1"


@pytest.mark.parametrize("llm_value,number,book", [("359/Q.S: 03", "359", "03"), ("359, QS: 03", "359", "03"),
                                                   ("20/2014", "20/2014", "")])
def test_so_dang_ky_dinh_quyen_so_thi_tach(llm_value, number, book):
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in {**_KHAI_TU, "GiayTo_So": llm_value}.items()]
    out, _ = mapper.enrich(fields, {"formContext": ACCOUNT, "_ocr_text": "",
                                    "_reasoning_context": _context("Không xác định", event="khai tử")})
    by = {f["name"]: f["value"] for f in out}
    assert by.get("citizencauhoi3") == number and by.get("citizencauhoi4", "") == book


# req_d80eef96706f: giấy khai sinh mẫu cũ, OCR đọc nhãn "Quyển" thành "Quyền" ngay dưới ô "Số".
_OCR_KHAI_SINH_MAU_CU = """ỦY BAN NHÂN DÂN    CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM    TP/HT
Xã phường ....    Độc lập - Tự do - Hạnh phúc    Số ...388
Huyện, Quận ....    Quyền: 01
Tỉnh, Thành phố ....
GIẤY KHAI SINH
Họ và tên: Nguyễn Thị A Nam, nữ: Nữ
Đăng ký ngày 19 tháng 9 năm 1995"""


def _quyen_so(values: dict, ocr: str) -> dict:
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    out, _ = mapper.enrich(fields, {"formContext": ACCOUNT, "_ocr_text": ocr,
                                    "_reasoning_context": _context("Không xác định", event="khai sinh")})
    return {f["name"]: f["value"] for f in out}


@pytest.mark.parametrize("ocr,expected", [
    (_OCR_KHAI_SINH_MAU_CU, "01"),
    ("Số: 388\nQuyển số: 02", "02"),
    ("TỜ KHAI\nĐã đăng ký tại: UBND xã X ngày 19 tháng 9 năm 1995 số 388 Quyển số 03", "03"),
    # Quyển số không đứng cạnh số đăng ký đã chọn, hoặc là sổ chứng thực → không lấy.
    ("Số: 999\nQuyển số: 05", ""),
    ("Số chứng thực: 388 Quyển số: 07 SCT/BS", ""),
    # Hai giấy ghi hai quyển số khác nhau cho cùng số → không biết của giấy nào.
    ("Số: 388\nQuyển số: 01\n---\nSố: 388\nQuyển số: 09", ""),
])
def test_quyen_so_lay_theo_nhan_ngay_duoi_so_dang_ky_khi_luot_trich_bo_trong(ocr, expected):
    by = _quyen_so({**SUBJECT, "GiayTo_So": "388", "GiayTo_NgayDangKy": "19/09/1995"}, ocr)
    assert by.get("citizencauhoi3") == "388"
    assert by.get("citizencauhoi4", "") == expected


def test_quyen_so_luot_trich_co_san_thi_giu():
    by = _quyen_so({**SUBJECT, "GiayTo_So": "388", "GiayTo_QuyenSo": "04"}, _OCR_KHAI_SINH_MAU_CU)
    assert by["citizencauhoi4"] == "04"


def test_dan_toc_chuan_hoa_theo_danh_muc():
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in {**SUBJECT, "NguoiDuocCap_DanToc": "Churu"}.items()]
    out, _ = mapper.enrich(fields, {"formContext": ACCOUNT, "_ocr_text": "",
                                    "_reasoning_context": _context("Không xác định", event="khai sinh")})
    assert {f["name"]: f["value"] for f in out}["citizenField32"] == "Chu Ru"


@pytest.mark.parametrize("ocr,expected", [
    ("CĂN CƯỚC\nSố định danh cá nhân: 001190000002\nNGUYỄN TRINH HƯƠNG", "Bản thân"),  # số tài khoản có trên thẻ
    ("GIẤY CHỨNG NHẬN KẾT HÔN\nHọ và tên người vợ Nguyễn Trinh Hưng", "Khác"),          # không có căn cứ trên giấy
])
def test_ban_than_ten_lech_mot_chu_va_so_tai_khoan_co_tren_giay(ocr, expected):
    account = {"applicantFullname": "Nguyễn Trinh Hương", "applicantIdentityNumber": "001190000002"}
    values = {**SUBJECT, "NguoiDuocCap_HoTen": "Nguyễn Trinh Hưng", "NguoiDuocCap_SoDinhDanh": "250199202",
              "NguoiDuocCap_SoGiayTo": "250199202"}
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    context = _context("Bản thân", subject_id="250199202").replace("Họ tên: TRAN THI B", "Họ tên: Nguyễn Trinh Hưng")
    out, _ = mapper.enrich(fields, {"formContext": account, "_ocr_text": ocr, "_reasoning_context": context})
    assert {f["name"]: f["value"] for f in out}["citizenQuanhe"] == expected


def test_nhan_giay_to_chu_tai_khoan_ma_nguoi_duoc_cap_khac_tai_khoan_thi_khong_ban_than():
    # Chỉ có CCCD của người KHÁC chủ tài khoản: phân vai ghi đúng người được cấp nhưng gắn nhầm "Nguồn: giấy tờ chủ tài
    # khoản" → không chọn "Bản thân", khối người được cấp giữ người đọc từ thẻ.
    context = _context("Không xác định", subject_id="001190000002", doi_chieu="khác người").replace(
        "Trạng thái: còn sống", "Trạng thái: còn sống\nNguồn: giấy tờ chủ tài khoản")
    out, _ = _enrich(SUBJECT, context)
    by = {f["name"]: f["value"] for f in out}
    assert by["citizenQuanhe"] != "Bản thân" and by["citizenNDK_HoVaTen"] == "TRAN THI B"
    # Nhãn đúng (người được cấp là chính chủ tài khoản) vẫn chọn "Bản thân".
    own = {**SUBJECT, "NguoiDuocCap_HoTen": "Nguyen Van A", "NguoiDuocCap_SoDinhDanh": "001090000001",
           "NguoiDuocCap_SoGiayTo": "001090000001"}
    context = (_context("Không xác định", subject_id="001090000001").replace("Họ tên: TRAN THI B", "Họ tên: NGUYEN VAN A")
               .replace("Trạng thái: còn sống", "Trạng thái: còn sống\nNguồn: giấy tờ chủ tài khoản"))
    out, _ = _enrich(own, context)
    assert {f["name"]: f["value"] for f in out}["citizenQuanhe"] == "Bản thân"


_RAW_KET_HON = (
    "<nguoi_nop>\nHọ tên: Nguyễn Thị A\nSố định danh: 001190000001\nVai trong hồ sơ: Vợ\n</nguoi_nop>\n"
    "<nguoi_duoc_cap>\nHọ tên: TRAN VAN B\nSố định danh: C1234567\n</nguoi_duoc_cap>\n"
    "<giay_to_ho_tich>\nLoại trích lục cần cấp: kết hôn\n</giay_to_ho_tich>\n"
    "<quan_he>\nNgười yêu cầu tờ khai: không có\nVai người nộp trên giấy: vợ\nKết luận: Vợ\n</quan_he>"
)


def test_giay_ket_hon_nguoi_nop_la_vo_thi_nguoi_duoc_cap_la_nguoi_nop():
    ctx = reason._render_context(_RAW_KET_HON, {})
    assert reason.labeled_value(reason.section(ctx, "nguoi_duoc_cap"), "Họ tên") == "Nguyễn Thị A"
    assert reason.labeled_value(reason.section(ctx, "quan_he"), "Kết luận") == "Bản thân"


def test_giay_ket_hon_dong_to_khai_ghi_khong_co_kem_chu_van_chinh():
    raw = _RAW_KET_HON.replace("Người yêu cầu tờ khai: không có", "Người yêu cầu tờ khai: không có — không có")
    ctx = reason._render_context(raw, {})
    assert reason.labeled_value(reason.section(ctx, "quan_he"), "Kết luận") == "Bản thân"


def test_giay_ket_hon_co_to_khai_thi_giu_phan_vai():
    raw = _RAW_KET_HON.replace("Người yêu cầu tờ khai: không có", "Người yêu cầu tờ khai: Nguyễn Thị A")
    ctx = reason._render_context(raw, {})
    assert reason.labeled_value(reason.section(ctx, "nguoi_duoc_cap"), "Họ tên") == "TRAN VAN B"


_OCR_KET_HON_MAU_MOI = (
    "Thông tin đăng ký kết hôn\nSố: 168/2026 Ngày, tháng, năm đăng ký: 02/12/2026\n"
    "Họ, chữ đệm, tên người vợ: TRẦN THỊ HOA\nNgày, tháng, năm sinh: 04/11/2004\nDân tộc: Kinh Quốc tịch: Việt Nam\n"
    "Giấy tờ tùy thân: Thẻ căn cước công dân số 068304000001\nSố lần kết hôn: 1\n"
    "Họ, chữ đệm, tên người chồng: LÊ VĂN NAM\nNgày, tháng, năm sinh: 23/10/2005\nDân tộc: Kinh Quốc tịch: Việt Nam\n"
    "Giấy tờ tùy thân: Thẻ căn cước công dân số 068205000002\n"
    "Nơi đăng ký kết hôn/ghi chú kết hôn trong nước: Ủy ban nhân dân xã Ka Đô, tỉnh Lâm Đồng"
)
_RAW_KHONG_XAC_DINH = (
    "<nguoi_nop>\nHọ tên: Nguyễn Văn Khác\nSố định danh: 001204000009\nCó trong hồ sơ: Không\n</nguoi_nop>\n"
    "<nguoi_duoc_cap>\nHọ tên: Không xác định\nSố định danh: Không xác định\n</nguoi_duoc_cap>\n"
    "<giay_to_ho_tich>\nLoại ghi trên tờ khai: không có\nLoại trích lục cần cấp: không xác định\n</giay_to_ho_tich>\n"
    "<quan_he>\nNgười yêu cầu tờ khai: không có\nKết luận: Không xác định\n</quan_he>"
)


def test_chi_co_giay_ket_hon_cua_nguoi_khac_thi_nguoi_duoc_cap_la_nguoi_chong():
    # req_93c0afbb8b2a: hồ sơ chỉ có giấy kết hôn của hai người khác người nộp, phân vai bỏ "Không xác định" → khối
    # người được cấp trống. Quy tắc c: mặc định người chồng.
    account = {"applicantFullname": "Nguyễn Văn Khác", "applicantIdentityNumber": "001204000009"}
    ctx = reason._render_context(_RAW_KHONG_XAC_DINH, {"formContext": account},
                                 [{"name": "kh.jpg", "text": _OCR_KET_HON_MAU_MOI}])
    subject = reason.section(ctx, "nguoi_duoc_cap")
    assert reason.labeled_value(subject, "Họ tên") == "LÊ VĂN NAM"
    assert reason.labeled_value(subject, "Ngày sinh") == "23/10/2005"
    assert reason.labeled_value(subject, "Giới tính") == "Nam"
    assert reason.labeled_value(reason.section(ctx, "giay_to_ho_tich"), "Loại trích lục cần cấp") == "kết hôn"
    assert reason.labeled_value(reason.section(ctx, "quan_he"), "Kết luận") == ""  # vẫn "Không xác định"


def test_chi_co_giay_ket_hon_nguoi_nop_la_vo_thi_ban_than():
    account = {"applicantFullname": "Trần Thị Hoa", "applicantIdentityNumber": "068304000001"}
    ctx = reason._render_context(_RAW_KHONG_XAC_DINH, {"formContext": account},
                                 [{"name": "kh.jpg", "text": _OCR_KET_HON_MAU_MOI}])
    subject = reason.section(ctx, "nguoi_duoc_cap")
    assert reason.labeled_value(subject, "Họ tên") == "TRẦN THỊ HOA"
    assert reason.labeled_value(subject, "Giới tính") == "Nữ"
    assert reason.labeled_value(reason.section(ctx, "quan_he"), "Kết luận") == "Bản thân"


@pytest.mark.parametrize("extra", [
    "TỜ KHAI CẤP BẢN SAO TRÍCH LỤC HỘ TỊCH",
    "GIẤY ỦY QUYỀN",
    "GIẤY KHAI SINH\nHọ, chữ đệm, tên: LÊ VĂN CON",
    "Họ, chữ đệm, tên người chồng: PHẠM VĂN KHÁC",  # hai giấy kết hôn → không biết của ai
])
def test_giay_ket_hon_kem_giay_khac_thi_khong_tu_chon(extra):
    ctx = reason._render_context(_RAW_KHONG_XAC_DINH, {}, [{"text": _OCR_KET_HON_MAU_MOI}, {"text": extra}])
    assert reason.labeled_value(reason.section(ctx, "nguoi_duoc_cap"), "Họ tên") == ""


def test_phan_vai_da_co_nguoi_duoc_cap_thi_giu_nguyen():
    raw = _RAW_KHONG_XAC_DINH.replace("Họ tên: Không xác định", "Họ tên: TRẦN THỊ HOA", 1)
    ctx = reason._render_context(raw, {}, [{"text": _OCR_KET_HON_MAU_MOI}])
    assert reason.labeled_value(reason.section(ctx, "nguoi_duoc_cap"), "Họ tên") == "TRẦN THỊ HOA"


def test_so_ho_chieu_giu_chu_cai():
    assert mapper._card_number({"NguoiDuocCap_LoaiGiayTo": "Hộ chiếu", "NguoiDuocCap_SoGiayTo": "c 1234567"}) == "C1234567"
    assert mapper._card_number({"NguoiDuocCap_LoaiGiayTo": "CCCD", "NguoiDuocCap_SoGiayTo": "001 190 000001"}) == "001190000001"


def test_gioi_tinh_dien_vao_o_bat_buoc_moi_cua_cong():
    # req_c2666b692d1e: cổng gỡ ô "citizenField13" rồi thêm ô bắt buộc "citizenNDK_GioiTinh"; lượt trích đọc "Nữ" mà
    # mapper vẫn trả ô cũ (bị lọc) → ô giới tính trên cổng trống, đỏ.
    out, _ = _enrich(SUBJECT, _context("Mẹ đẻ"))
    by = {f["name"]: f for f in out}
    assert by["citizenNDK_GioiTinh"] == {"name": "citizenNDK_GioiTinh", "comp": "sjs-dropdown", "value": "Nữ"}
    assert "citizenField13" not in by
    for raw, want in (("nam", "Nam"), ("NỮ", "Nữ"), ("2", "Nữ"), ("không rõ", None)):
        out, _ = _enrich({**SUBJECT, "NguoiDuocCap_GioiTinh": raw}, _context("Mẹ đẻ"))
        assert {f["name"]: f["value"] for f in out}.get("citizenNDK_GioiTinh") == want, raw


# Hồ sơ chỉ có TỜ KHAI ĐĂNG KÝ KHAI SINH (không phải tờ khai cấp bản sao): phân vai kết luận "không xác định" →
# loại theo tiêu đề tờ khai, cơ quan theo dòng "Kính gửi". Tên, số minh họa.
_OCR_TO_KHAI_DANG_KY_KS = (
    "===== tk.jpeg (tiengnoi) =====\n"
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\n"
    "TỜ KHAI ĐĂNG KÝ KHAI SINH\n"
    "Kính gửi:(1) UBND Xã Hòa Bình, Tỉnh Lâm Đồng\n"
    "Họ, chữ đệm, tên người yêu cầu: TRẦN THỊ MẸ\n"
    "Họ, chữ đệm, tên: TRAN THI B\n"
    "Đề nghị cấp bản sao(6): Có □ , Không [X]\n"
)


def _enrich_ocr(values: dict, context: str, ocr: str):
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    return mapper.enrich(fields, {"formContext": ACCOUNT, "_reasoning_context": context, "_ocr_text": ocr})


def test_to_khai_dang_ky_khai_sinh_ra_loai_va_co_quan_kinh_gui():
    values = {"NguoiDuocCap_HoTen": "TRAN THI B", "NguoiDuocCap_NgaySinh": "01/02/2020"}
    out, _ = _enrich_ocr(values, _context(event="không xác định"), _OCR_TO_KHAI_DANG_KY_KS)
    by = {f["name"]: f["value"] for f in out}
    assert by["citizenLoaiViecYeuCau"] == mapper._EVENT_TO_OPTION["birth"]
    assert by["citizenHoSo_CoQuanDangKy"] == "Ủy ban nhân dân Xã Hòa Bình, Tỉnh Lâm Đồng"


def test_to_khai_dang_ky_khong_de_co_quan_lay_tu_giay_ho_tich():
    out, _ = _enrich_ocr(SUBJECT, _context("Mẹ đẻ"), _OCR_TO_KHAI_DANG_KY_KS)
    by = {f["name"]: f["value"] for f in out}
    assert by["citizenHoSo_CoQuanDangKy"] == "Ủy ban nhân dân phường X"


@pytest.mark.parametrize("title, code", [
    ("TỜ KHAI ĐĂNG KÝ KẾT HÔN", "marriage"),
    ("TỜ KHAI ĐĂNG KÝ LẠI KHAI SINH", "birth"),
    ("TỜ KHAI ĐĂNG KÝ CHẤM DỨT GIÁM SÁT VIỆC GIÁM HỘ", "supervision_end"),
    ("TỜ KHAI ĐĂNG KÝ NHẬN CHA, MẸ, CON", "parent_child"),
])
def test_tieu_de_to_khai_dang_ky_ra_dung_loai(title, code):
    assert mapper._registration_form_event(f"{title}\nKính gửi: UBND phường X")[0] == code


def test_hai_loai_to_khai_dang_ky_thi_khong_tu_chon():
    ocr = "TỜ KHAI ĐĂNG KÝ KHAI SINH\nKính gửi: UBND xã A\nTỜ KHAI ĐĂNG KÝ KHAI TỬ\nKính gửi: UBND xã A"
    assert mapper._registration_form_event(ocr) == ("", "")
    out, _ = _enrich_ocr({"NguoiDuocCap_HoTen": "TRAN THI B"}, _context(event="không xác định"), ocr)
    assert "citizenLoaiViecYeuCau" not in _names(out)
