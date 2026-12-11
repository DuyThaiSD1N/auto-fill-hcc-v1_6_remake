import re
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.pipelines.khai_sinh_dvc_moi.attach.dinh_kem_khong_tach.planner import ROW_CHUNG_SINH, ROWS, build_plan_items
from app.pipelines.khai_sinh_dvc_moi.process import mapper, reason
from app.pipelines.khai_sinh_dvc_moi.process.schema import UI_COMP_BY_NAME
from app.procedures.registry import PROCEDURES

KEY = "khai-sinh-dang-ky-thuong"
HTML_DIR = Path(__file__).resolve().parents[3] / "html mới"
SNAPSHOTS = {
    KEY: HTML_DIR / "khai sinh" / "khai sinh html mới.html",
    "trich-luc-ks": HTML_DIR / "trích lụcc" / "trích lục html mới.html",
    "thay-doi-cai-chinh-ho-tich": HTML_DIR / "cải chính" / "cải chính html mới.html",
}
MOTHER = {"applicantFullname": "NGUYEN THI A", "applicantIdentityNumber": "001190000001"}
RELATION = "citizenQuanhevoinguoiduockhaisinh"


def _fold(value: str) -> str:
    text = unicodedata.normalize("NFD", value).replace("Đ", "D").replace("đ", "d")
    return re.sub(r"\s+", " ", "".join(c for c in text if unicodedata.category(c) != "Mn")).lower()


def _body(path: Path) -> str:
    html = path.read_text(encoding="utf-8")
    html = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", html)
    return _fold(re.sub(r"<[^>]+>", " ", html))


def _phrases(key: str) -> list[str]:
    return [_fold(p) for p in next(p for p in PROCEDURES if p["key"] == key)["detect"]["textIncludes"]]


def _context(relation="", detail="", loai="Đã xác định được cả cha lẫn mẹ", co_ho_so="Không"):
    return (
        "<phan_vai_da_xac_dinh>\n<con>\nHọ tên: TRAN VAN C\n</con>\n"
        f"<quan_he>\nKết luận: {relation}\nQuan hệ cụ thể: {detail}\n</quan_he>\n"
        f"<loai_khai_sinh>\nKết luận: {loai}\nĐã có hồ sơ, giấy tờ cá nhân: {co_ho_so}\n</loai_khai_sinh>\n"
        "</phan_vai_da_xac_dinh>"
    )


def _enrich(values: dict, context: str, account=MOTHER):
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    return mapper.enrich(fields, {"formContext": account, "_reasoning_context": context})


def _today_minus(days: int) -> str:
    return (date.today() - timedelta(days=days)).strftime("%d/%m/%Y")


BASE = {
    "Con_HoTen": "Tran Van C",
    "Con_NgaySinh": _today_minus(10),
    "Con_GioiTinh": "Nam",
    "Con_NoiSinh": {"quocGia": "Việt Nam", "tinh": "Lâm Đồng", "xa": "Phường Xuân Hương", "diaChi": "Bệnh viện X"},
    "Me_HoTen": "Nguyen Thi A",
    "Me_SoDinhDanh": "001190000001",
    "Me_SoGiayTo": "001190000001",
    "Me_NgayCap": "02/03/2021",
    "Me_NoiCuTru": {"quocGia": "Việt Nam", "tinh": "Lâm Đồng", "xa": "Phường Xuân Hương", "diaChi": "Số 1"},
    "Cha_HoTen": "Zhang Tao",
    "Cha_QuocTich": "Trung Quốc",
    "Cha_LoaiGiayTo": "Hộ chiếu",
    "Cha_SoGiayTo": "EA1234567",
    "Cha_NgaySinh": "1998",
    "SoLuongBanSao": "10",
}


def _by(out):
    return {f["name"]: f for f in out}


def test_registry_entry():
    entry = next(p for p in PROCEDURES if p["key"] == KEY)
    assert entry["hasAttachmentStep"] and entry["detect"]["urlScope"] == ["://dichvucong.gov.vn/nop-ho-so"]


@pytest.mark.skipif(not all(p.exists() for p in SNAPSHOTS.values()), reason="thiếu snapshot cổng")
def test_detect_three_new_portal_forms_do_not_collide():
    bodies = {key: _body(path) for key, path in SNAPSHOTS.items()}
    for key in SNAPSHOTS:
        for page, body in bodies.items():
            assert all(p in body for p in _phrases(key)) == (key == page), (key, page)


@pytest.mark.skipif(not SNAPSHOTS[KEY].exists(), reason="thiếu snapshot cổng")
def test_ui_keys_exist_in_snapshot():
    data_names = set(re.findall(r'data-name="([A-Za-z0-9_]+?)__\d+"', SNAPSHOTS[KEY].read_text(encoding="utf-8")))
    for name in UI_COMP_BY_NAME:
        if name.endswith("_TrongNuoc") or name == "citizenField62":  # chỉ hiện theo điều kiện
            continue
        if name == "citizenPhone":  # SĐT khối người nộp: cổng thêm sau ngày chụp snapshot này (có ở snapshot TTHN)
            continue
        assert name in data_names, name


def test_mother_submits_order_and_blocks():
    out, warnings = _enrich(BASE, _context("Mẹ"))
    names = [f["name"] for f in out]
    by = _by(out)
    assert names[:3] == [RELATION, "citizenLoaiDangKy", "citizenLoaikhaisinh_NgdcKS"]
    assert by[RELATION]["value"] == "Mẹ" and not by[RELATION].get("default")
    assert "citizenField62" not in by
    assert by["citizenLoaiDangKy"]["value"] == "Đăng ký đúng hạn"
    assert by["citizenQuoctich_NgdcKS"]["value"] == "Việt Nam" and by["citizenQuoctich_NgdcKS"]["default"]
    assert by["citizenNoisinhnks_TrongNuoc"]["radio"] == "citizenNoisinhnks"
    assert names.index("citizenMeNoicutru") < names.index("citizenMeNoicutru_TrongNuoc")
    assert by["citizenField24"]["value"] == "Hộ chiếu" and by["citizenSoGiayToTuyThan_cha"]["value"] == "EA1234567"
    assert "citizenNDK_NgaySinhCha" not in by          # chỉ có năm sinh
    assert "citizenCoquancap_cha" not in by            # hộ chiếu không mặc định cơ quan cấp
    assert by["citizenSoluongbansao"]["value"] == "10"
    assert not warnings


def test_late_registration_and_existing_documents():
    out, _ = _enrich({**BASE, "Con_NgaySinh": _today_minus(90)}, _context("Mẹ"))
    assert _by(out)["citizenLoaiDangKy"]["value"] == "Đăng ký quá hạn"
    out, _ = _enrich(BASE, _context("Mẹ", co_ho_so="Có"))
    assert _by(out)["citizenLoaiDangKy"]["value"] == "Đăng ký cho người đã có hồ sơ, giấy tờ cá nhân"


def test_self_registration_maps_to_other_with_text():
    account = {"applicantFullname": "TRAN VAN C", "applicantIdentityNumber": ""}
    out, _ = _enrich(BASE, _context("Bản thân"), account=account)
    by = _by(out)
    assert by[RELATION]["value"] == "Khác" and by["citizenField62"]["value"] == "Bản thân"


def test_other_requester_uses_declaration_relation_only_when_requester_is_account():
    account = {"applicantFullname": "LE THI D", "applicantIdentityNumber": "001160000009"}
    values = {**BASE, "NguoiYeuCau_HoTen": "Le Thi D", "NguoiYeuCau_SoDinhDanh": "001160000009",
              "NguoiYeuCau_QuanHe": "Bà nội"}
    by = _by(_enrich(values, _context("Khác"), account=account)[0])
    assert by[RELATION]["value"] == "Khác" and by["citizenField62"]["value"] == "Bà nội"
    out, warnings = _enrich({**values, "NguoiYeuCau_SoDinhDanh": "001160000000"}, _context("Khác"), account=account)
    assert "citizenField62" not in _by(out) and warnings


def test_quan_he_cu_the_cua_phan_vai_chi_dung_khi_ket_luan_khac():
    account = {"applicantFullname": "LE THI D", "applicantIdentityNumber": "001160000009"}
    by = _by(_enrich(BASE, _context("Khác", "Bà ngoại"), account=account)[0])
    assert by["citizenField62"]["value"] == "Bà ngoại"
    out, warnings = _enrich(BASE, _context("Không xác định", "Người nộp không xuất hiện trong hồ sơ"), account=account)
    assert _by(out)[RELATION]["value"] == "Khác" and "citizenField62" not in _by(out) and warnings


def test_dead_parent_skips_residence_with_warning():
    out, warnings = _enrich({**BASE, "Me_DaChet": True}, _context("Khác"), account={})
    assert "citizenMeNoicutru" not in _by(out) and any("mẹ đã chết" in w for w in warnings)


def test_loai_khai_sinh_fallback_when_reason_missing():
    values = {k: v for k, v in BASE.items() if not k.startswith("Cha_")}
    out, _ = _enrich(values, "")
    assert _by(out)["citizenLoaikhaisinh_NgdcKS"]["value"] == "Chưa xác định được cha"


@pytest.mark.parametrize("ghi", ["Hán", "Hán (Hoa)", "Hán/Hoa", "Hoa", "HÁN"])
def test_dan_toc_han_quy_ve_hoa_theo_danh_muc_cong(ghi):
    # Danh mục cổng chỉ có "Hoa"; gửi "Hán" thì cổng khớp nhầm sang "Kháng".
    out, _ = _enrich({**BASE, "Cha_DanToc": ghi, "Me_DanToc": "Kinh", "Con_DanToc": ghi}, _context("Mẹ"))
    by = _by(out)
    assert by["citizenDanToc_cha"]["value"] == "Hoa"
    assert by["citizenDanToc_NgdcKS"]["value"] == "Hoa"
    assert by["citizenDanToc_me"]["value"] == "Kinh"


@pytest.mark.parametrize("ghi, mong", [("K'Ho", "Cơ Ho"), ("Kháng", "Kháng"), ("Hà Nhì", "Hà Nhì"), ("Tày", "Tày")])
def test_dan_toc_khac_giu_nhu_cu(ghi, mong):
    by = _by(_enrich({**BASE, "Con_DanToc": ghi, "Me_DanToc": ghi}, _context("Mẹ"))[0])
    assert by["citizenDanToc_NgdcKS"]["value"] == mong and by["citizenDanToc_me"]["value"] == mong


def test_reason_parsing():
    raw = "<con>\nHọ tên: B\n</con>\n<quan_he>\nKết luận: Mẹ\n</quan_he>\n<loai_khai_sinh>\nKết luận: Trẻ bị bỏ rơi"
    ctx = reason._render_context(raw, {"formContext": MOTHER})
    assert reason.labeled_value(reason.section(ctx, "loai_khai_sinh"), "Kết luận") == "Trẻ bị bỏ rơi"
    assert reason._render_context("rỗng", {}) == ""


def test_attach_rows():
    items = build_plan_items(["gcs.pdf", "uq.pdf", "mth.pdf", "br.pdf", "cccd.pdf"],
                             {1: "authorization", 2: "surrogacy_doc", 3: "abandoned_record", 4: "lạ"})
    assert [i["slotName"] for i in items] == [
        ROW_CHUNG_SINH["slotName"], ROWS["authorization"]["slotName"], ROWS["surrogacy_doc"]["slotName"],
        ROWS["abandoned_record"]["slotName"], ROW_CHUNG_SINH["slotName"],
    ]


def test_giay_ket_hon_ghi_cmnd_cu_cua_cha_van_nhan_nguoi_nop_la_cha():
    # Giấy kết hôn ghi CMND 9 số của chồng; tài khoản là số định danh 12 số → khác loại, không phải hai người.
    values = {"Cha_HoTen": "Trần Văn D", "Cha_SoGiayTo": "025123456", "Me_HoTen": "Lê Thị E",
              "Me_SoDinhDanh": "001197000005"}
    out, warnings = _enrich(values, _context(relation="Khác"),
                            {"applicantFullname": "TRẦN VĂN D", "applicantIdentityNumber": "001084000004"})
    relation = next(f for f in out if f["name"] == "citizenQuanhevoinguoiduockhaisinh")
    assert relation["value"] == "Cha" and not any("không phải cha/mẹ" in w for w in warnings)


def test_so_cung_loai_khac_nhau_thi_van_la_nguoi_khac_du_trung_ten():
    values = {"Cha_HoTen": "Trần Văn D", "Cha_SoDinhDanh": "001084999999", "Me_HoTen": "Lê Thị E"}
    out, _ = _enrich(values, _context(relation="Khác"),
                     {"applicantFullname": "TRẦN VĂN D", "applicantIdentityNumber": "001084000004"})
    assert next(f for f in out if f["name"] == "citizenQuanhevoinguoiduockhaisinh")["value"] == "Khác"


# Một file chụp chung thẻ vợ chồng: OCR xếp hai mặt trước rồi hai mặt sau (vợ: thẻ căn cước mới; chồng: CCCD chip).
_OCR_THE_VO_CHONG = """===== the vo chong.pdf (tiengnoi) =====
───── Trang 1/2 ─────
CĂN CƯỚC
IDENTITY CARD
Số định danh cá nhân / Personal identification number:
001190000001
Họ, chữ đệm và tên khai sinh / Full name:
NGUYỄN THỊ A

CĂN CƯỚC CÔNG DÂN
Citizen Identity Card
Số / No.: 001088000002
Họ và tên / Full name:
TRẦN VĂN B
Có giá trị đến 01/01/2048

───── Trang 2/2 ─────
Nơi cư trú / Place of residence: Số 1, Phường Xuân Hương - Đà Lạt, Lâm Đồng
Ngày, tháng, năm cấp / Date of issue:
15/08/2025
Ngày, tháng, năm hết hạn /Date of expiry:
01/01/2045
BỘ CÔNG AN/MINISTRY OF PUBLIC SECURITY
IDVNM1900000014001190000001<<4
9001018F4501016VNM<<<<<<<<<<<<2
NGUYEN<<THI<A<<<<<<<<<<<<<<<<<<

Đặc điểm nhận dạng / Personal identification:
Sẹo chấm cách 1cm trên đuôi mắt trái.
Ngày, tháng, năm / Date, month, year: 10/05/2021
CỤC TRƯỞNG CỤC CẢNH SÁT
QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI
IDVNMO880000027001088000002<<7
8801018M4801016VNM<<<<<<<<<<<<8
TRAN<<VAN<B<<<<<<<<<<<<<<<<<<<<
"""


def test_the_chup_chung_vo_chong_lay_ngay_cap_noi_cap_theo_mrz():
    # LLM ghép chéo: mẹ nhận ngày cấp / nơi cấp của thẻ CCCD người cha, cha nhận ngày cấp thẻ của mẹ.
    values = {
        **BASE,
        "Me_LoaiGiayTo": "Căn cước công dân", "Me_NgayCap": "10/05/2021",
        "Me_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
        "Cha_HoTen": "Trần Văn B", "Cha_QuocTich": "Việt Nam", "Cha_SoDinhDanh": "001088000002",
        "Cha_LoaiGiayTo": "Căn cước công dân", "Cha_SoGiayTo": "001088000002", "Cha_NgayCap": "15/08/2025",
        "Cha_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    }
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    out, _ = mapper.enrich(fields, {"formContext": MOTHER, "_reasoning_context": _context("Mẹ"),
                                    "_ocr_text": _OCR_THE_VO_CHONG})
    by = {f["name"]: f["value"] for f in out}
    assert by["citizenLoaiGiaytotuythan_me"] == "Thẻ căn cước"
    assert by["citizenNgaythangnamcap__me"] == "15/08/2025"
    assert by["citizenCoquancap_me"] == "Bộ Công an"
    assert by["citizenField24"] == "Căn cước công dân"
    assert by["citizenNgaythangnamcap__cha"] == "10/05/2021"
    assert by["citizenCoquancap_cha"] == "Cục Cảnh sát QLHC về TTXH"


def test_khong_co_mat_sau_khop_mrz_thi_giu_ngay_cap_llm():
    values = {**BASE, "Me_LoaiGiayTo": "Căn cước công dân"}
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    out, _ = mapper.enrich(fields, {"formContext": MOTHER, "_reasoning_context": _context("Mẹ"),
                                    "_ocr_text": "CĂN CƯỚC CÔNG DÂN\nSố: 001190000001"})
    by = {f["name"]: f["value"] for f in out}
    assert by["citizenNgaythangnamcap__me"] == "02/03/2021"
    assert by["citizenLoaiGiaytotuythan_me"] == "Căn cước công dân"


# Hồ sơ chỉ có giấy chứng sinh + CCCD mẹ + CCCD cha (không tờ khai, không giấy kết hôn).
_GCS = "GIẤY CHỨNG SINH\nHọ, chữ đệm, tên khai sinh của mẹ: NGUYỄN THỊ A\nSố ĐDCN/Hộ chiếu số: 001190000001\n"
_CCCD_ME = ("CĂN CƯỚC CÔNG DÂN\nSố / No.: 001190000001\nHọ và tên / Full name: NGUYỄN THỊ A\n"
            "Ngày sinh / Date of birth: 01/01/1990\nGiới tính / Sex: Nữ Quốc tịch / Nationality: Việt Nam\n")
_CCCD_CHA = ("CĂN CƯỚC CÔNG DÂN\nSố / No.: 001088000002\nHọ và tên / Full name:\nTRẦN VĂN B\n"
             "Ngày sinh / Date of birth: 01/01/1988\nGiới tính / Sex: Nam Quốc tịch / Nationality: Việt Nam\n")
_RAW_KHONG_CHA = (
    "<con>\nHọ tên: Trần Văn C\nSố định danh:\n</con>\n<me>\nHọ tên: Nguyễn Thị A\nSố định danh: 001190000001\n</me>\n"
    "<cha>\nHọ tên: Không xác định\nSố định danh:\n</cha>\n<quan_he>\nKết luận: Khác\n</quan_he>\n"
    "<loai_khai_sinh>\nKết luận: Chưa xác định được cha\nĐã có hồ sơ, giấy tờ cá nhân: Không\n</loai_khai_sinh>"
)
_NGUOI_KHAC = {"applicantFullname": "LÊ VĂN D", "applicantIdentityNumber": "001080000009"}


def _docs(*texts):
    return [{"name": f"{i}.pdf", "text": t} for i, t in enumerate(texts)]


_CHA_NOP = {"applicantFullname": "TRẦN VĂN B", "applicantIdentityNumber": "001088000002"}


@pytest.mark.parametrize("account", [_NGUOI_KHAC, _CHA_NOP])
def test_khong_to_khai_co_cccd_cha_thi_cha_theo_cccd(account):
    ctx = reason._render_context(_RAW_KHONG_CHA, {"formContext": account}, _docs(_CCCD_CHA, _CCCD_ME, _GCS))
    cha = reason.section(ctx, "cha")
    assert reason.labeled_value(cha, "Họ tên") == "TRẦN VĂN B"
    assert reason.labeled_value(cha, "Số định danh") == "001088000002"
    loai = reason.section(ctx, "loai_khai_sinh")
    assert reason.labeled_value(loai, "Kết luận") == "Đã xác định được cả cha lẫn mẹ"
    assert reason.labeled_value(loai, "Đã có hồ sơ, giấy tờ cá nhân") == "Không"


@pytest.mark.parametrize("extra, account", [
    ("TỜ KHAI ĐĂNG KÝ KHAI SINH\nHọ, chữ đệm, tên người cha:\n", _NGUOI_KHAC),  # tờ khai để trống cha
    ("GIẤY ỦY QUYỀN\nBên được ủy quyền: TRẦN VĂN B\n", _NGUOI_KHAC),  # tên nam có ở giấy khác
])
def test_khong_tu_gan_cha_khi_vai_khong_chac(extra, account):
    ctx = reason._render_context(_RAW_KHONG_CHA, {"formContext": account}, _docs(_CCCD_CHA, _CCCD_ME, _GCS, extra))
    assert reason.labeled_value(reason.section(ctx, "cha"), "Họ tên") == ""
    assert reason.labeled_value(reason.section(ctx, "loai_khai_sinh"), "Kết luận") == "Chưa xác định được cha"


def test_cha_tu_nop_thi_quan_he_la_cha():
    ctx = reason._render_context(_RAW_KHONG_CHA, {"formContext": _CHA_NOP}, _docs(_CCCD_CHA, _CCCD_ME, _GCS))
    values = {**BASE, "Cha_HoTen": "Trần Văn B", "Cha_SoDinhDanh": "001088000002"}
    by = _by(_enrich(values, ctx, account=_CHA_NOP)[0])
    assert by["citizenQuanhevoinguoiduockhaisinh"]["value"] == "Cha"
    assert by["citizenLoaikhaisinh_NgdcKS"]["value"] == "Đã xác định được cả cha lẫn mẹ"


def test_da_co_ten_ca_cha_lan_me_thi_loai_khai_sinh_xac_dinh_ca_hai():
    raw = _RAW_KHONG_CHA.replace("Họ tên: Không xác định", "Họ tên: Trần Văn B")
    ctx = reason._render_context(raw, {"formContext": _NGUOI_KHAC}, _docs(_CCCD_ME, _GCS))
    loai = reason.section(ctx, "loai_khai_sinh")
    assert reason.labeled_value(loai, "Kết luận") == "Đã xác định được cả cha lẫn mẹ"
    assert reason.labeled_value(loai, "Đã có hồ sơ, giấy tờ cá nhân") == "Không"
