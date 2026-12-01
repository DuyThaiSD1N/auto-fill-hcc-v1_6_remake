"""[Bộ Y tế] Cấp lại giấy phép hành nghề (cấp trước 01/01/2024) — 2 chế độ người nộp + đính kèm không bỏ tệp.

Cuối file: cài đặt "Lấy người nộp theo tờ khai" ở 3 thủ tục hành nghề cá nhân cùng cổng (1.014092 CCHN dược,
1.012289 cấp mới + 1.012292 điều chỉnh GPHN chuyển tiếp)."""

import asyncio
import re
from pathlib import Path

import pytest

from app.pipelines.cap_chung_chi_hanh_nghe_duoc.process import mapper as cchn_duoc_mapper
from app.pipelines.cap_chung_chi_hanh_nghe_duoc.process import runner as cchn_duoc_runner
from app.pipelines.cap_lai_giay_phep_hanh_nghe_truoc_2024.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_lai_giay_phep_hanh_nghe_truoc_2024.process import mapper
from app.pipelines.cap_moi_giay_phep_hanh_nghe_chuyen_tiep.process import mapper as cap_moi_mapper
from app.pipelines.cap_moi_giay_phep_hanh_nghe_chuyen_tiep.process import runner as cap_moi_runner
from app.pipelines.dieu_chinh_giay_phep_hanh_nghe_chuyen_tiep.process import mapper as dieu_chinh_mapper
from app.pipelines.dieu_chinh_giay_phep_hanh_nghe_chuyen_tiep.process import runner as dieu_chinh_runner
from app.procedures.registry import public_list

_KEY = "cap-lai-giay-phep-hanh-nghe-truoc-2024"
_ROOT = Path(__file__).resolve().parents[2].parent

_OWNER = {
    "NguoiHanhNghe_HoTen": "NGUYEN VAN A",
    "NguoiHanhNghe_SoDinhDanh": "001000000001",
    "NguoiHanhNghe_NgaySinh": "01/02/1990",
    "NguoiHanhNghe_GioiTinh": "Nam",
    "NguoiHanhNghe_NgayCap": "03/04/2021",
    "NguoiHanhNghe_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    "NguoiHanhNghe_ThuongTru": {"tinh": "Thành phố Đà Nẵng", "xa": "Hải Châu", "diaChi": "Tổ 1"},
    "NguoiHanhNghe_DienThoai": "0900000001",
}
_SUBMITTER = {
    "NguoiNop_HoTen": "TRAN THI B",
    "NguoiNop_SoDinhDanh": "001000000002",
    "NguoiNop_NgaySinh": "05/06/1992",
    "NguoiNop_GioiTinh": "Nữ",
}


def _run(values, options=None):
    fields, warnings = mapper.enrich([{"name": k, "value": v} for k, v in values.items()], options)
    return {f["name"]: f["value"] for f in fields}, [f["name"] for f in fields], warnings


def _account(name, identity):
    return {"formContext": {"applicantFullname": name, "applicantIdentityNumber": identity}}


def test_registry_detect_va_co_buoc_dinh_kem():
    entry = next(p for p in public_list() if p["key"] == _KEY)
    assert entry["mode"] == "agent" and entry["hasAttachmentStep"] is True
    assert any("cấp lại giấy phép hành nghề" in t for t in entry["detect"]["textIncludes"])


def test_khong_mo_chong_detect_voi_thu_tuc_cap_moi():
    cap_moi = next(p for p in public_list() if p["key"] == "cap-moi-giay-phep-hanh-nghe-chuyen-tiep")
    assert not any("cấp lại giấy phép hành nghề" in t for t in cap_moi["detect"]["textIncludes"])


def test_khong_co_moc_tai_khoan_thi_tu_nop_giu_tich():
    ui, order, _ = _run(_OWNER)
    assert ui["data[isOwnerDossierCheck]"] is True
    assert ui["data[fullname]"] == "NGUYEN VAN A" and ui["data[identityNumber]"] == "001000000001"
    assert order.index("data[isOwnerDossierCheck]") < order.index("data[fullname]")
    assert not any(k.startswith("data[owner") for k in ui)


def test_che_do_theo_tai_khoan_khop_nguoi_hanh_nghe_la_tu_nop_khong_de_o_cong_da_dien():
    ui, _, _ = _run(_OWNER, _account("Nguyễn Văn A", "001000000001"))
    assert ui["data[isOwnerDossierCheck]"] is True
    assert "data[fullname]" not in ui and "data[identityNumber]" not in ui, "cổng đã đổ từ tài khoản"
    assert ui["data[birthday]"] == "01/02/1990"
    assert not any(k.startswith("data[owner") for k in ui)


def test_khop_theo_ten_khong_dau_khi_tai_khoan_khong_co_cccd():
    ui, _, _ = _run(_OWNER, {"formContext": {"applicantFullname": "nguyen van a"}})
    assert ui["data[isOwnerDossierCheck]"] is True


def test_nop_thay_co_cccd_nguoi_nop_bo_tich_dien_ca_hai_phan():
    ui, order, warnings = _run({**_OWNER, **_SUBMITTER}, _account("TRẦN THỊ B", "001000000002"))
    assert ui["data[isOwnerDossierCheck]"] is False
    assert order.index("data[isOwnerDossierCheck]") < order.index("data[ownerFullname]")
    assert ui["data[birthday]"] == "05/06/1992" and ui["data[gender]"] == "Nữ", "Phần I = người nộp"
    assert ui["data[ownerFullname]"] == "NGUYEN VAN A" and ui["data[ownerIdentityNumber]"] == "001000000001"
    assert ui["data[ownerBirthday]"] == "01/02/1990"
    assert not warnings


def test_nop_thay_khong_co_cccd_nguoi_nop_khong_muon_nhan_than_nguoi_hanh_nghe():
    ui, _, warnings = _run(_OWNER, _account("TRẦN THỊ B", "001000000002"))
    assert ui["data[isOwnerDossierCheck]"] is False
    assert "data[birthday]" not in ui and "data[gender]" not in ui
    assert ui["data[ownerFullname]"] == "NGUYEN VAN A"
    assert any("không có CCCD người nộp" in w for w in warnings)


def test_cccd_nguoi_nop_khong_khop_tai_khoan_thi_khong_dien_phan_mot():
    ui, _, warnings = _run({**_OWNER, **_SUBMITTER}, _account("LE VAN C", "001000000003"))
    assert ui["data[isOwnerDossierCheck]"] is False and "data[birthday]" not in ui
    assert any("không khớp tài khoản" in w for w in warnings)


def test_che_do_nguoi_nop_la_chu_ho_so_bo_qua_moc_tai_khoan():
    options = {**_account("TRẦN THỊ B", "001000000002"), "submitterMode": "owner_as_submitter"}
    ui, _, _ = _run({**_OWNER, **_SUBMITTER}, options)
    assert ui["data[isOwnerDossierCheck]"] is True
    assert ui["data[birthday]"] == "01/02/1990"
    # Theo tờ khai người nộp khác tài khoản → ghi đè cả họ tên + CCCD cổng đã đổ, không để khối lai.
    assert ui["data[fullname]"] == "NGUYEN VAN A" and ui["data[identityNumber]"] == "001000000001"
    assert not any(k.startswith("data[owner") for k in ui)


def test_dinh_kem_moi_loai_dung_dong_va_cccd_other_vao_dong_don():
    names = ["don.pdf", "cchn.jpg", "anh.jpg", "cccd.jpg", "la.pdf"]
    types = {0: "don_de_nghi", 1: "giay_phep_cu", 2: "anh_chan_dung", 3: "cccd", 4: "other"}
    items, warnings, _ = planner.build_plan_items([{"name": n} for n in names], types)
    assert [i["fileIndex"] for i in items] == [0, 1, 2, 3, 4], "không bỏ tệp nào"
    comp = [i["componentName"] for i in items]
    assert comp[1] == "hợp lệ giấy phép hành nghề đã được cấp" and comp[2] == "02 ảnh chân dung cỡ 04"
    assert comp[3] == comp[4] == comp[0] == "Đơn theo Mẫu 08 Phụ lục I"
    assert items[3]["documentName"] == "Căn cước công dân" and items[4]["documentName"] == "la.pdf"
    assert warnings and "la.pdf" in warnings[0] and "cccd.jpg" not in warnings[0]


def test_llm_loi_van_dinh_vao_dong_don():
    items, _, _ = planner.build_plan_items([{"name": "a.pdf"}], {})
    assert items[0]["componentName"] == "Đơn theo Mẫu 08 Phụ lục I"


def _fe_fold(text: str) -> str:
    import unicodedata

    text = str(text or "").replace("Đ", "D").replace("đ", "d")
    text = "".join(ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn")
    text = re.sub(r"\s*[-‐-―]\s*", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def test_dong_dau_tien_khop_moi_component_la_dong_dung_loai_giay():
    """Engine attp-row lấy dòng ĐẦU TIÊN chứa componentName — dòng đó phải đúng loại giấy (bảng 34 dòng trùng)."""
    # Tên tệp snapshot có dấu (macOS lưu NFD) → chọn theo nội dung: trang có bảng thành phần hồ sơ.
    pages = [f.read_text(encoding="utf-8", errors="replace") for d in (_ROOT / "thongtin").glob("109_*")
             for f in d.glob("*.html")]
    html = next((p for p in pages if "table-tbt" in p and "rdo_File" in p), None)
    if html is None:
        return
    rows = [_fe_fold(re.sub(r"(?s)<[^>]+>", " ", r)) for r in re.findall(r'(?s)<tr[^>]*class="[^"]*item[^"]*"[^>]*>(.*?)</tr>', html)]
    assert len(rows) >= 30
    expect = {
        "don_de_nghi": "don theo mau 08",
        "giay_phep_cu": "giay phep hanh nghe da duoc cap",
        "anh_chan_dung": "02 anh chan dung",
        "so_yeu_ly_lich": "so yeu ly lich",
        "suc_khoe": "giay kham suc khoe",
        "thuc_hanh": "hoan thanh qua trinh thuc hanh",
        "quyet_dinh_thu_hoi": "quyet dinh thu hoi",
        "ket_qua_danh_gia": "kiem tra danh gia nang luc",
    }
    for doc_type, must in expect.items():
        key = _fe_fold(planner._ROWS[doc_type]["componentName"])
        first = next((r for r in rows if key in r), None)
        assert first is not None and must in first, (doc_type, key)


def test_hai_loai_chung_mot_dong_dung_chung_component_de_engine_khong_ghi_de():
    """Engine gom theo componentName rồi set ô upload 1 lần — 2 tên khác nhau cùng trỏ 1 dòng thì ghi đè nhau."""
    assert planner._ROWS["suc_khoe"]["componentName"] == planner._ROWS["ket_qua_danh_gia"]["componentName"]


# --- Cài đặt "Lấy người nộp theo tờ khai" ở các thủ tục hành nghề cá nhân cùng cổng (dữ liệu bịa) ---
# (mapper, tiền tố chủ hồ sơ, runner, có phát tích "Người nộp là chủ hồ sơ" khi tự nộp không)
_HANH_NGHE = {
    "cchn-duoc-1.014092": (cchn_duoc_mapper, "NguoiDeNghi_", cchn_duoc_runner, False),
    "cap-moi-gphn-1.012289": (cap_moi_mapper, "NguoiHanhNghe_", cap_moi_runner, False),
    "dieu-chinh-gphn-1.012292": (dieu_chinh_mapper, "NguoiHanhNghe_", dieu_chinh_runner, True),
}
_THEO_TO_KHAI = {"submitterMode": "owner_as_submitter"}
_CAN_BO = _account("LÊ THỊ CÁN BỘ", "001000000009")


def _owner_as(prefix: str, **drop) -> dict:
    return {k.replace("NguoiHanhNghe_", prefix): v for k, v in _OWNER.items() if k not in drop}


def _run_full(mod, values, options):
    fields, warnings = mod.enrich([{"name": k, "value": v} for k, v in values.items()], options)
    return {f["name"]: f for f in fields}, warnings


@pytest.mark.parametrize("case", list(_HANH_NGHE))
def test_theo_to_khai_can_bo_dang_nhap_phan_mot_theo_nguoi_hanh_nghe(case):
    mod, prefix, _, tick = _HANH_NGHE[case]
    by, warnings = _run_full(mod, {**_owner_as(prefix), **_SUBMITTER}, {**_CAN_BO, **_THEO_TO_KHAI})
    # Tự nộp: Phần I = chủ hồ sơ, ghi đè họ tên + CCCD tài khoản (cổng khoá theo VNeID → enableInput).
    assert by["data[fullname]"]["value"] == "NGUYEN VAN A" and by["data[fullname]"].get("enableInput") is True
    assert by["data[identityNumber]"]["value"] == "001000000001"
    assert by["data[identityNumber]"].get("enableInput") is True
    assert by["data[birthday]"]["value"] == "01/02/1990" and by["data[gender]"]["value"] == "Nam"
    # Giữ tích: chỉ điền ngày sinh Phần II (cổng không chép ô này), không phát ô owner* khác / không bỏ tích.
    assert not any(k.startswith("data[owner") and k != "data[ownerBirthday]" for k in by), "không mở Phần II"
    if "gphn" in case:
        assert by["data[ownerBirthday]"]["value"] == "01/02/1990"
    assert by.get("data[isOwnerDossierCheck]", {}).get("value") is not False
    if tick:
        assert by["data[isOwnerDossierCheck]"]["value"] is True
    else:
        assert "data[isOwnerDossierCheck]" not in by, "giữ tích mặc định của cổng"
    assert any("Lấy người nộp theo tờ khai" in w and "LÊ THỊ CÁN BỘ" in w for w in warnings)
    assert any("TRAN THI B" in w and "Lấy người nộp theo tờ khai" in w for w in warnings)


@pytest.mark.parametrize("case", list(_HANH_NGHE))
def test_theo_to_khai_tai_khoan_la_nguoi_hanh_nghe_khong_mo_khoa_khong_canh_bao(case):
    mod, prefix, _, _ = _HANH_NGHE[case]
    by, warnings = _run_full(mod, _owner_as(prefix), {**_account("Nguyễn Văn A", "001000000001"), **_THEO_TO_KHAI})
    assert not any(f.get("enableInput") for f in by.values())
    assert by["data[birthday]"]["value"] == "01/02/1990"
    assert not any("Lấy người nộp theo tờ khai" in w for w in warnings)


@pytest.mark.parametrize("case", list(_HANH_NGHE))
def test_theo_to_khai_giay_khong_co_ngay_sinh_thi_xoa_ngay_sinh_tai_khoan(case):
    mod, prefix, _, _ = _HANH_NGHE[case]
    owner = _owner_as(prefix, NguoiHanhNghe_NgaySinh=None)
    by, _ = _run_full(mod, owner, {**_CAN_BO, **_THEO_TO_KHAI})
    birthday = by["data[birthday]"]
    assert birthday["value"] == "" and birthday.get("clear") is True and birthday.get("markEmpty") is True


@pytest.mark.parametrize("case", list(_HANH_NGHE))
def test_tat_cai_dat_tai_khoan_khac_van_la_nop_thay(case):
    mod, prefix, _, _ = _HANH_NGHE[case]
    by, warnings = _run_full(mod, _owner_as(prefix), _CAN_BO)
    assert by["data[isOwnerDossierCheck]"]["value"] is False
    assert by["data[ownerFullname]"]["value"] == "NGUYEN VAN A"
    assert not any(f.get("enableInput") for f in by.values())
    assert not any("Lấy người nộp theo tờ khai" in w for w in warnings)


@pytest.mark.parametrize("case", list(_HANH_NGHE))
def test_theo_to_khai_khong_dua_moc_tai_khoan_vao_prompt(case):
    _, _, run_mod, _ = _HANH_NGHE[case]
    docs = [{"text": "CĂN CƯỚC CÔNG DÂN số 001000000009 họ và tên LÊ THỊ CÁN BỘ"}]
    assert asyncio.run(run_mod._submitter_context(docs, _CAN_BO))
    assert asyncio.run(run_mod._submitter_context(docs, {**_CAN_BO, **_THEO_TO_KHAI})) == ""


async def test_gphn_2024_tach_giay_vao_dung_dong(monkeypatch):
    """Cấp lại GPHN cấp trước 01/01/2024: bật "Tách giấy tờ" → PDF gộp chia
    theo trang, mỗi giấy vào đúng dòng, không sót trang; tắt tách đính
    nguyên tệp; LLM chia giấy lỗi quay về không tách."""
    from app.pipelines.cap_lai_giay_phep_hanh_nghe_truoc_2024.attach import plan
    from app.pipelines.cap_lai_giay_phep_hanh_nghe_truoc_2024.attach.dinh_kem_khong_tach import planner as khong_tach
    from tests.integration.test_an_toan_thuc_pham_attachment_plan import kiem_ba_ca_tach

    theo_giay = await kiem_ba_ca_tach(monkeypatch, plan, khong_tach, {
        "A": "don_de_nghi",
        "B": "giay_phep_cu",
        "C": "so_yeu_ly_lich",
    })
    assert {m: i["componentName"] for m, i in theo_giay.items()} == {
        "A": "Đơn theo Mẫu 08 Phụ lục I",
        "B": "hợp lệ giấy phép hành nghề đã được cấp",
        "C": "Sơ yếu lý lịch tự thuật của người hành nghề",
    }
