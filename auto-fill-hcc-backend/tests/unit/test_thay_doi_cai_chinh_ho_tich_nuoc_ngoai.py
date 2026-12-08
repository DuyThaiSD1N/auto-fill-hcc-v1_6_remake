"""Thay đổi, cải chính, bổ sung thông tin hộ tịch, xác định lại dân tộc có yếu tố nước ngoài (2.000748).

Cổng Bộ Tư pháp (wizard 4 bước), eForm hộ tịch cùng bộ ô form cũ 1.004859. Ca mẫu theo Mapping_BoSungHoTich của BA: bổ
sung phần ghi về cha (NHÂM ĐẮC ĐẠT) cho con LÒ THỊ AN, người yêu cầu là cha đẻ (dữ liệu hư cấu).
"""
import asyncio
import json
import re
import unicodedata
from pathlib import Path

from app.pipelines.thay_doi_cai_chinh_ho_tich_nuoc_ngoai.attach import planner as attach
from app.pipelines.thay_doi_cai_chinh_ho_tich_nuoc_ngoai.attach.dinh_kem_khong_tach import planner as khong_tach
from app.pipelines.thay_doi_cai_chinh_ho_tich_nuoc_ngoai.attach.dinh_kem_khong_tach.planner import (
    CAN_CU,
    ROWS,
    UY_QUYEN,
    live_rows,
    tep_bo_qua,
)
from app.pipelines.thay_doi_cai_chinh_ho_tich_nuoc_ngoai.attach.dinh_kem_tach import planner as tach
from app.pipelines.thay_doi_cai_chinh_ho_tich_nuoc_ngoai.process import mapper
from app.pipelines.thay_doi_cai_chinh_ho_tich_nuoc_ngoai.process.prompt import EXTRA_RULES
from app.pipelines.thay_doi_cai_chinh_ho_tich_nuoc_ngoai.process.schema import ALLOWED, UI_COMP_BY_NAME
from app.process.schemas import FileItem
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline
from app.services import ocr

KEY = "thay-doi-cai-chinh-ho-tich-nuoc-ngoai"
ROOT = Path(__file__).resolve().parents[2]
LINKS = ROOT / "app" / "procedures" / "data" / "ke_khai_links.json"
MOJ_URL = ("https://dichvucongnganhtuphap.moj.gov.vn/nop-ho-so/150001"
           "?tinhThanhId=12&maThuTuc=2.000748&MaDVC=2.000748.01")
MOJ_BODY = ("Thủ tục thay đổi, cải chính, bổ sung thông tin hộ tịch, xác định lại dân tộc có yếu tố nước ngoài "
            "Thông tin chủ hồ sơ Kê khai thông tin Thành phần hồ sơ Thông tin nhận kết quả "
            "THÔNG TIN VỀ NGƯỜI CÓ NỘI DUNG ĐỀ NGHỊ THAY ĐỔI")
ACCOUNT = {"applicantFullname": "NHÂM ĐẮC ĐẠT", "applicantIdentityNumber": "034203010212"}
DIA_CHI_CHA = {"quocGia": "Việt Nam", "tinh": "Hưng Yên", "xa": "Đông Quan", "chiTietDuoiXa": "Thôn Trưng Trắc B"}
DIA_CHI_CON = {"quocGia": "Việt Nam", "tinh": "Lai Châu", "xa": "Tân Phong", "chiTietDuoiXa": "Tổ dân phố San Thàng"}
NOI_DUNG = ("Bổ sung phần ghi về các thông tin của cha: Từ: - Các thông tin của cha: Để trống; Thành: - Họ, chữ đệm, tên "
            "người cha: NHÂM ĐẮC ĐẠT; Ngày, tháng, năm sinh: 03/12/2003; Dân tộc: Kinh; Quốc tịch: Việt Nam; Nơi cư "
            "trú: Thôn Trưng Trắc B, xã Đông Quan, tỉnh Hưng Yên.")
LY_DO = ("Bổ sung thông tin của cha theo Trích lục đăng ký nhận cha, con số 07/2026/TLCMC ngày 17/11/2026 của UBND "
         "phường Tân Phong; theo nguyện vọng của cha đẻ, có sự đồng ý của mẹ đẻ là bà Lò Thị Mai.")
BASE = {
    "NguoiYeuCau_HoTen": "NHÂM ĐẮC ĐẠT",
    "NguoiYeuCau_NgaySinh": "03/12/2003",
    "NguoiYeuCau_SoDinhDanh": "034203010212",
    "NguoiYeuCau_LoaiGiayTo": "Thẻ căn cước",
    "NguoiYeuCau_NgayCap": "01/07/2026",
    "NguoiYeuCau_NoiCap": "Bộ Công an",
    "NguoiYeuCau_NoiCuTru": DIA_CHI_CHA,
    "NguoiYeuCau_QuanHeCuThe": "Cha đẻ.",
    "DanhSachCccd": [
        {"HoTen": "NHÂM ĐẮC ĐẠT", "SoDinhDanh": "034203010212", "NgaySinh": "03/12/2003", "GioiTinh": "Nam",
         "QuocTich": "Việt Nam", "NgayCap": "01/07/2026", "NoiCap": "BỘ CÔNG AN", "NoiCuTru": DIA_CHI_CHA},
        {"HoTen": "LÒ THỊ MAI", "SoDinhDanh": "012304000001", "NgaySinh": "14/05/2004", "GioiTinh": "Nữ",
         "QuocTich": "Việt Nam", "NgayCap": "20/10/2025", "NoiCap": "BỘ CÔNG AN", "NoiCuTru": DIA_CHI_CON},
    ],
    "LoaiSuKien": "birth",
    "TenGiayTo": "Giấy khai sinh",
    "HoSo_So": "31/2025",
    "HoSo_QuyenSo": "01/2025",
    "HoSo_NgayDangKy": "02/04/2025",
    "HoSo_NoiDangKy": "UBND xã San Thàng, thành phố Lai Châu, tỉnh Lai Châu",
    "ViecDangKy": "bổ sung phần ghi về các thông tin của cha",
    "NoiDungThayDoi": NOI_DUNG,
    "LyDo": LY_DO,
    "ChuThe_HoTen": "LÒ THỊ AN",
    "ChuThe_NgaySinh": "21/03/2025",
    "ChuThe_GioiTinh": "Nữ",
    "ChuThe_DanToc": "Giáy",
    "ChuThe_QuocTich": "Việt Nam",
    "ChuThe_SoDinhDanh": "012325000002",
    "ChuThe_NoiCuTru": DIA_CHI_CON,
    "SoLuongBanSao": 2,
}

# Chữ OCR rút gọn của các tệp mẫu (TP1 tờ khai, TP2.1 trích lục, TP2.2 tờ khai NCMC + 2 CCCD) — mốc trang như dịch vụ OCR.
TO_KHAI = ("CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM Độc lập - Tự do - Hạnh phúc\n"
           "TỜ KHAI ĐĂNG KÝ VIỆC THAY ĐỔI, CẢI CHÍNH, BỔ SUNG THÔNG TIN HỘ TỊCH, XÁC ĐỊNH LẠI DÂN TỘC\n"
           "Kính gửi: Ủy ban nhân dân phường Tân Phong, tỉnh Lai Châu\n"
           "Họ, chữ đệm, tên người yêu cầu: NHÂM ĐẮC ĐẠT\nNgày, tháng, năm sinh: 03/12/2003\n"
           "Quan hệ với người được thay đổi, cải chính, xác định lại dân tộc, bổ sung thông tin hộ tịch:\nCha đẻ.\n"
           "Đề nghị cơ quan đăng ký việc bổ sung phần ghi về các thông tin của cha cho người có tên dưới đây:\n"
           "Họ, chữ đệm, tên: LÒ THỊ AN\n"
           "Đề nghị cấp bản sao(7): Có ☒, Không ☐; số lượng: 02 bản(7).\n"
           "Ý kiến của người được thay đổi họ, chữ đệm, tên (nếu người đó từ đủ 9 tuổi trở lên)")
TRICH_LUC = ("TỈNH LAI CHÂU UBND PHƯỜNG TÂN PHONG Số: 07/2026/TLCMC\nTRÍCH LỤC ĐĂNG KÝ NHẬN CHA, CON\n"
             "Xác nhận đăng ký việc nhận cha, con giữa: Họ, chữ đệm, tên cha/mẹ: NHÂM ĐẮC ĐẠT Ngày, tháng, năm sinh: "
             "03/12/2003 Và Họ, chữ đệm, tên con: LÒ THỊ AN Ngày, tháng, năm sinh: 21/03/2025 Giấy khai sinh số 31, "
             "UBND xã San Thàng cấp ngày 02/04/2025. Việc nhận cha, con có hiệu lực kể từ ngày cấp Trích lục.")
TK_NCMC = ("CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM\nTỜ KHAI ĐĂNG KÝ NHẬN CHA, MẸ, CON\n"
           "Kính gửi: Ủy ban nhân dân phường Tân Phong, tỉnh Lai Châu Họ, chữ đệm, tên người yêu cầu: NHÂM ĐẮC ĐẠT "
           "Quan hệ với người được nhận cha/mẹ/con: Cha. Ý kiến của người mẹ: Tôi đồng ý việc ông Nhâm Đắc Đạt nhận "
           "cháu LÒ THỊ AN là con. Lò Thị Mai")
CCCD_CHA = ("BẢN CHỤP THẺ CĂN CƯỚC CỦA NGƯỜI CHA\nCĂN CƯỚC IDENTITY CARD Số định danh cá nhân 034203010212 Họ, chữ đệm "
            "và tên khai sinh NHÂM ĐẮC ĐẠT Ngày sinh 03/12/2003 Nam Nơi cư trú Thôn Trưng Trắc B, Đông Quan, Hưng Yên "
            "IDVNM2030102129034203010212<<7 NHAM<<DAC<DAT<<<<<<<<")
CCCD_ME = ("BẢN CHỤP THẺ CĂN CƯỚC CỦA NGƯỜI MẸ\nCĂN CƯỚC IDENTITY CARD Số định danh cá nhân 012304000001 Họ, chữ đệm và "
           "tên khai sinh LÒ THỊ MAI Ngày sinh 14/05/2004 Nữ Nơi cư trú Tổ dân phố San Thàng, Tân Phong, Lai Châu "
           "IDVNM3040000019012304000001<<7 LO<<THI<MAI<<<<<<<<<<")
UY_QUYEN_TEXT = ("CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM\nGIẤY ỦY QUYỀN\nBên ủy quyền: NHÂM ĐẮC ĐẠT. Bên được ủy quyền: "
                 "NGUYỄN VĂN B. Nội dung ủy quyền: thực hiện thủ tục bổ sung thông tin hộ tịch cho con.")


def _ocr(pages: list[str]) -> str:
    return "\n".join(f"───── Trang {i + 1}/{len(pages)} ─────\n{t}" for i, t in enumerate(pages))


TP1 = [TO_KHAI]
TP21 = [TRICH_LUC]
TP22 = [TK_NCMC, CCCD_CHA, CCCD_ME]
TRON_BO = [TO_KHAI, TRICH_LUC, TK_NCMC, CCCD_CHA, CCCD_ME]
TRICH_YEU = ("Bổ sung phần ghi về cha (NHÂM ĐẮC ĐẠT, sinh 03/12/2003) trong Giấy khai sinh số 31/2025, Quyển số 01/2025 "
             "của LÒ THỊ AN (sinh 21/03/2025) do UBND xã San Thàng, thành phố Lai Châu, tỉnh Lai Châu đăng ký ngày "
             "02/04/2025, theo Trích lục đăng ký nhận cha, con số 07/2026/TLCMC ngày 17/11/2026.")
# Bảng "Thành phần hồ sơ" thật trên cổng (ảnh ánh xạ đính kèm của BA).
_PORTAL_ROWS = [
    "- Mẫu hộ tịch điện tử tương tác thực hiện đăng ký thay đổi, cải chính, bổ sung thông tin hộ tịch, xác định lại dân "
    "tộc",
    "- Giấy tờ làm căn cứ thay đổi, cải chính, bổ sung thông tin hộ tịch.",
    "- Văn bản ủy quyền theo quy định của pháp luật trong trường hợp ủy quyền thực hiện việc đăng ký thay đổi, cải "
    "chính, bổ sung thông tin hộ tịch. Trường hợp người được ủy quyền là ông, bà, cha, mẹ, vợ, chồng, anh, chị, em ruột "
    "của người ủy quyền thì văn bản ủy quyền không phải chứng thực.",
]


def _fold(value: str) -> str:
    text = unicodedata.normalize("NFD", value).replace("Đ", "D").replace("đ", "d")
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if unicodedata.category(c) != "Mn").lower()).strip()


def _entry(key: str) -> dict:
    return next(p for p in PROCEDURES if p["key"] == key)


def _enrich(values: dict, options: dict | None = None):
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    out = mapper.enrich(fields, {"formContext": ACCOUNT, **(options or {})})
    return out, {f["name"]: f for f in out}


def _context(rows: list[str]) -> dict:
    return {"attachmentContext": {"components": [{"index": i + 1, "componentName": n} for i, n in enumerate(rows)]}}


def _files(*names: str) -> list[FileItem]:
    return [FileItem(name=n, type="application/pdf", dataUrl="data:,", role="") for n in names]


# ── Registry / nhận diện ──

def test_registry_nhan_dien_theo_ma_tren_cong_bo_tu_phap():
    entry = _entry(KEY)
    link = next(item for item in json.loads(LINKS.read_text(encoding="utf-8"))["links"] if item["key"] == KEY)
    assert link["code"] == "2.000748"
    assert entry["detect"] == {"urlIncludes": ["maThuTuc=2.000748"]}
    assert entry["supportsSplitDocuments"] is True and entry["hasAttachmentStep"] is True
    assert entry["collectFormContext"] is True
    assert get_pipeline(KEY).__module__ == "app.pipelines.thay_doi_cai_chinh_ho_tich_nuoc_ngoai.process"
    assert get_attach_pipeline(KEY).__module__ == "app.pipelines.thay_doi_cai_chinh_ho_tich_nuoc_ngoai.attach.planner"


def _scope_ok(detect: dict, url: str) -> bool:
    scope = detect.get("urlScope") or []
    return not scope or any(part and part.lower() in url for part in scope)


def test_trang_cong_bo_tu_phap_tu_nhan_dien_khong_nham_ban_trong_nuoc():
    """Mô phỏng popup.js: bước 0 (textPriority) không rule nào cướp — kể cả bản trong nước 1.004859 có chữ tiêu đề
    trùng (urlScope Cổng DVC quốc gia chặn) — bước 1 (urlIncludes) chỉ khớp 2.000748."""
    url, body = MOJ_URL.lower(), _fold(MOJ_BODY)
    priority = [
        p["key"] for p in PROCEDURES
        if (d := p.get("detect") or {}).get("textPriority") and _scope_ok(d, url)
        and d.get("textIncludes") and all(_fold(x) in body for x in d["textIncludes"])
    ]
    assert priority == []
    by_url = [
        p["key"] for p in PROCEDURES
        if _scope_ok(d := p.get("detect") or {}, url) and any(u and u.lower() in url for u in d.get("urlIncludes") or [])
    ]
    assert by_url == [KEY]


# ── Process / mapper ──

def test_schema_them_quan_he_cu_the_va_so_luong_ban_sao():
    assert {"NguoiYeuCau_QuanHeCuThe", "SoLuongBanSao", "NoiDungThayDoi", "LyDo", "ChuThe_HoTen"} <= ALLOWED
    assert UI_COMP_BY_NAME["nycQuanHeKhac"] == "raw" and UI_COMP_BY_NAME["SoLuong"] == "raw"
    assert "TraKQ" not in UI_COMP_BY_NAME and "CapBanSao" not in UI_COMP_BY_NAME
    # Mapping BA: nội dung, lý do chép nguyên văn; trích lục nhận cha mẹ con là giấy làm căn cứ.
    assert "<noi_dung_nguyen_van>" in EXTRA_RULES and "<ly_do_nguyen_van>" in EXTRA_RULES
    assert "<giay_to_lam_can_cu>" in EXTRA_RULES


def test_ca_mau_bo_sung_thong_tin_cha_dung_mapping():
    out, by = _enrich(BASE)
    want = {
        "HoVaTenC": "NHÂM ĐẮC ĐẠT",
        "SoDinhDanhC": "034203010212",
        "SoGiayToTuyThanC": "034203010212",
        "LoaiGiayToTuyThanC": "Thẻ căn cước",
        # Cổng điền sẵn ngày cấp = ngày sinh (sai) → ghi đè theo thẻ / tờ khai.
        "NgayCapDDC": "01/07/2026",
        "NoiCapDDC": "Bộ Công an",
        "nycLoaiCuTru": "Thường trú",
        "nycNoiCuTru": "Trong Nước",
        "nycQuanHe": "Khác",
        "nycQuanHeKhac": "Cha đẻ",
        "ntdHoTen": "LÒ THỊ AN",
        "ntdNgaySinh": "21/03/2025",
        "ntdGioiTinh": "Nữ",
        "ntdDanToc": "Giáy",
        "ntdQuocTich": "Việt Nam",
        "ntdSoDDCN": "012325000002",
        "ntdLoaiCuTru": "Thường trú",
        "ntdNoiCuTru": "Trong Nước",
        "viecDangKy": "Bổ sung hộ tịch",
        "nghiepVuDK": "Hồ sơ khai sinh",
        "soDangKyHSGoc": "31/2025",
        "quyenDangKyHSGoc": "01/2025",
        "ngayDangKyHSGoc": "02/04/2025",
        "noiDangKyHSGoc": "UBND xã San Thàng, thành phố Lai Châu, tỉnh Lai Châu",
        "noiDungDK": NOI_DUNG,
        "lyDoDK": LY_DO,
        "SoLuong": "2",
    }
    assert {name: by[name]["value"] for name in want if name in by} == want
    assert by["nycNoiCuTru_TrongNuoc"]["value"] == {"quocGia": "Việt Nam", "tinh": "Hưng Yên", "xa": "Xã Đông Quan",
                                                     "diaChi": "Thôn Trưng Trắc B"}
    assert by["ntdNoiCuTru_TrongNuoc"]["value"]["diaChi"] == "Tổ dân phố San Thàng"
    # Ô ghi quan hệ chỉ dựng sau khi tích "Khác" → đứng ngay sau radio, trước khối Mục II.
    names = [f["name"] for f in out]
    assert names.index("nycQuanHeKhac") == names.index("nycQuanHe") + 1 < names.index("ntdHoTen")
    # Trẻ chưa có thẻ: khối giấy tờ tùy thân Mục II để trống; form không có TraKQ / CapBanSao.
    assert not {"ntdLoaiGiayToTuyThan", "ntdSoGiayToTuyThan", "TraKQ", "CapBanSao"} & set(by)
    assert all(by[name]["comp"] == UI_COMP_BY_NAME[name] for name in by)


def test_giay_khai_sinh_doc_nham_thanh_giay_to_tuy_than_thi_bo_ca_khoi():
    values = {**BASE, "ChuThe_SoGiayTo": "31", "ChuThe_NgayCapGiayTo": "02/04/2025",
              "ChuThe_NoiCapGiayTo": "UBND xã San Thàng, thành phố Lai Châu, tỉnh Lai Châu"}
    _, by = _enrich(values)
    assert not {"ntdLoaiGiayToTuyThan", "ntdSoGiayToTuyThan", "ntdNgayCapGiayToTuyThan",
                "ntdNoiCapGiayToTuyThan"} & set(by)
    assert by["ntdSoDDCN"]["value"] == "012325000002"


def test_quan_he_va_so_luong_doc_lai_tu_ocr_khi_llm_bo_trong():
    values = {k: v for k, v in BASE.items() if k not in ("NguoiYeuCau_QuanHeCuThe", "SoLuongBanSao")}
    _, by = _enrich(values, {"_ocrText": _ocr(TP1)})
    assert by["nycQuanHeKhac"]["value"] == "Cha đẻ"
    assert by["SoLuong"]["value"] == "2"
    # Không có chữ nào để đọc → không bịa.
    _, by = _enrich(values)
    assert "nycQuanHeKhac" not in by and "SoLuong" not in by


def test_ban_than_thi_khong_co_o_quan_he_khac():
    values = {**BASE, "ChuThe_HoTen": "NHÂM ĐẮC ĐẠT", "ChuThe_SoDinhDanh": "034203010212",
              "NguoiYeuCau_QuanHeCuThe": "Bản thân"}
    _, by = _enrich(values)
    assert by["nycQuanHe"]["value"] == "Bản thân" and "nycQuanHeKhac" not in by


def test_quan_he_cu_the_chuan_hoa():
    assert mapper.quan_he_cu_the(" cha đẻ. ") == "Cha đẻ"
    assert mapper.quan_he_cu_the("Bản thân") == "" and mapper.quan_he_cu_the("Khác") == ""
    assert mapper.so_luong_ban_sao("02 bản") == "2" and mapper.so_luong_ban_sao(0) == ""


# ── Đính kèm ──

def test_dong_lay_theo_bang_that_tren_trang():
    rows = live_rows(_context(_PORTAL_ROWS))
    assert {k: v["componentIndex"] for k, v in rows.items()} == {CAN_CU: 2, UY_QUYEN: 3}
    assert rows[CAN_CU]["componentName"] == _PORTAL_ROWS[1]
    # Đoạn tên mặc định nằm trong đúng dòng của cổng (extension khớp theo chữ chứa nhau).
    for key, row in ROWS.items():
        hits = [i for i, text in enumerate(_PORTAL_ROWS) if _fold(row["componentName"]) in _fold(text)]
        assert hits and hits[0] + 1 == row["componentIndex"], key


def test_nhan_to_khai_va_tep_gop_tron_bo():
    pages = {0: TP1, 1: TP21, 2: TP22, 3: TRON_BO}
    assert tep_bo_qua(pages) == {0: "to_khai", 3: "trung"}
    # Chỉ nộp tệp gộp → còn giấy chưa tải riêng → vẫn đính.
    assert tep_bo_qua({0: TRON_BO}) == {}
    # Tờ khai nhận cha mẹ con là giấy làm căn cứ, không phải tờ khai thay đổi, cải chính.
    assert tep_bo_qua({0: [TK_NCMC]}) == {}
    # Hai thẻ CCCD khác người chung khuôn in không bị coi là trùng.
    assert tep_bo_qua({0: [CCCD_CHA, CCCD_ME], 1: [CCCD_CHA]}) == {}


def _patch(monkeypatch, texts: list[str], no_split: dict | None = None, split: dict | None = None):
    async def fake_ocr(files):
        return [{"text": texts[i]} for i, _ in enumerate(files)]

    async def fake_chat(messages, max_tokens=None, **_):
        if "TỪNG TRANG" in messages[0]["content"]:
            return json.dumps(split or {"documents": []})
        return json.dumps(no_split or {"documents": []})

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khong_tach.client, "chat", fake_chat)


def test_tat_tach_dinh_nguyen_tep_bo_to_khai_va_tep_gop(monkeypatch):
    _patch(monkeypatch, [_ocr(TP1), _ocr(TP21), _ocr(TP22), _ocr(TRON_BO)], no_split={
        "trichYeu": TRICH_YEU,
        "documents": [
            {"index": 0, "docType": "to_khai", "coGiayKhac": False,
             "documentName": "Tờ khai thay đổi cải chính hộ tịch"},
            {"index": 1, "docType": "can_cu", "coGiayKhac": False, "documentName": "Trích lục đăng ký nhận cha con"},
            {"index": 2, "docType": "can_cu", "coGiayKhac": True, "documentName": "Tờ khai đăng ký nhận cha mẹ con"},
            {"index": 3, "docType": "to_khai", "coGiayKhac": True,
             "documentName": "Tờ khai thay đổi cải chính hộ tịch"},
        ]})
    names = ["TP1_ToKhai.pdf", "TP2.1_TrichLuc.pdf", "TP2.2_GiayTo_KemTheo.pdf", "HoSo_TronBo.pdf"]
    for options in ({}, {"splitDocuments": "true"}, None):
        res = asyncio.run(attach.plan(_files(*names), {**(options or {}), **_context(_PORTAL_ROWS)}))
        got = [(i["fileName"], i["documentName"], i["target"], i["componentIndex"]) for i in res["attachments"]]
        assert got == [
            ("TP2.1_TrichLuc.pdf", "Trích lục đăng ký nhận cha con", "existing", 2),
            ("TP2.2_GiayTo_KemTheo.pdf", "Tờ khai đăng ký nhận cha mẹ con", "existing", 2),
        ]
        assert all("sourceSegments" not in i for i in res["attachments"])
        assert res["attachments"][0]["componentName"] == _PORTAL_ROWS[1]
        skipped = {c["fileName"]: c["docType"] for c in res["extracted"]["classified"] if c["target"] == "skipped"}
        assert skipped == {"TP1_ToKhai.pdf": "to_khai", "HoSo_TronBo.pdf": "trung"}
        assert f"Ghi chú (Trích yếu nội dung hồ sơ) đề xuất: {TRICH_YEU}" in res["errors"]
        assert any("TP1_ToKhai.pdf" in e and "dòng 1" in e for e in res["errors"])


def test_tat_tach_uy_quyen_vao_dong_3_va_llm_loi_van_dinh_dong_2(monkeypatch):
    _patch(monkeypatch, [_ocr([UY_QUYEN_TEXT]), _ocr(TP21)], no_split={"documents": [
        {"index": 0, "docType": "uy_quyen", "documentName": "Giấy ủy quyền"},
        {"index": 1, "docType": "can_cu", "documentName": "Trích lục đăng ký nhận cha con"},
    ]})
    res = asyncio.run(attach.plan(_files("uq.pdf", "tl.pdf"), {}))
    assert [(i["documentName"], i["componentIndex"]) for i in res["attachments"]] == [
        ("Giấy ủy quyền", 3), ("Trích lục đăng ký nhận cha con", 2)]

    async def broken_chat(*_a, **_k):
        raise RuntimeError("llm hỏng")

    _patch(monkeypatch, [_ocr(TP1), _ocr(TP21)])
    monkeypatch.setattr(khong_tach.client, "chat", broken_chat)
    res = asyncio.run(attach.plan(_files("tk.pdf", "tl.pdf"), {}))
    # Tờ khai vẫn nhận theo chữ OCR; giấy còn lại về dòng giấy tờ làm căn cứ.
    assert [(i["fileName"], i["componentIndex"]) for i in res["attachments"]] == [("tl.pdf", 2)]
    assert any(e.startswith("attachment_agent:") for e in res["errors"])


def test_chi_co_to_khai_thi_nhac_bo_sung_giay_to_can_cu(monkeypatch):
    _patch(monkeypatch, [_ocr(TP1)])
    res = asyncio.run(attach.plan(_files("tk.pdf"), {}))
    assert res["attachments"] == []
    assert any("Giấy tờ làm căn cứ" in e and "dòng 2" in e for e in res["errors"])


def test_tach_dung_dong_bo_to_khai_va_khong_sot_trang(monkeypatch):
    pages = [TO_KHAI, TRICH_LUC, TK_NCMC, CCCD_CHA, CCCD_ME, UY_QUYEN_TEXT]
    _patch(monkeypatch, [_ocr(pages)], split={"trichYeu": TRICH_YEU, "documents": [
        {"fileIndex": 0, "pages": [1], "docType": "to_khai", "documentName": "Tờ khai thay đổi cải chính hộ tịch"},
        {"fileIndex": 0, "pages": [2], "docType": "can_cu", "documentName": "Trích lục đăng ký nhận cha con"},
        {"fileIndex": 0, "pages": [3], "docType": "can_cu", "documentName": "Tờ khai đăng ký nhận cha mẹ con"},
        {"fileIndex": 0, "pages": [4], "docType": "can_cu", "documentName": "Căn cước công dân", "matThe": "ca_hai",
         "chuThe": "NHÂM ĐẮC ĐẠT"},
        # trang 5 (CCCD mẹ) LLM bỏ sót → gộp vào giấy liền trước, không mất trang.
        {"fileIndex": 0, "pages": [6], "docType": "uy_quyen", "documentName": "Giấy ủy quyền"},
    ]})
    res = asyncio.run(attach.plan(_files("hoso.pdf"), {"splitDocuments": True, **_context(_PORTAL_ROWS)}))
    got = [(i["documentName"], i["componentIndex"], i["sourceSegments"][0]["pageIndexes"]) for i in res["attachments"]]
    assert got == [
        ("Trích lục đăng ký nhận cha con", 2, [1]),
        ("Tờ khai đăng ký nhận cha mẹ con", 2, [2]),
        ("Căn cước công dân Đạt", 2, [3, 4]),
        ("Giấy ủy quyền", 3, [5]),
    ]
    covered = sorted(p for i in res["attachments"] for s in i["sourceSegments"] for p in s["pageIndexes"])
    assert covered == [1, 2, 3, 4, 5]  # chỉ bỏ trang tờ khai thay đổi, cải chính
    assert any("Không đính tờ khai bản giấy" in e and "trang 1" in e for e in res["errors"])
    assert res["extracted"]["trichYeu"] == TRICH_YEU


def test_tach_bo_phan_trung_cua_tep_gop(monkeypatch):
    _patch(monkeypatch, [_ocr(TRON_BO), _ocr(TP21)], split={"documents": [
        {"fileIndex": 0, "pages": [1], "docType": "to_khai", "documentName": "Tờ khai thay đổi cải chính hộ tịch"},
        {"fileIndex": 0, "pages": [2], "docType": "can_cu", "documentName": "Trích lục đăng ký nhận cha con"},
        {"fileIndex": 0, "pages": [3, 4, 5], "docType": "can_cu", "documentName": "Tờ khai đăng ký nhận cha mẹ con"},
        {"fileIndex": 1, "pages": [1], "docType": "can_cu", "documentName": "Trích lục đăng ký nhận cha con"},
    ]})
    res = asyncio.run(attach.plan(_files("tron_bo.pdf", "trich_luc.pdf"), {"splitDocuments": True}))
    got = [(i["fileName"], i["documentName"], (i.get("sourceSegments") or [{}])[0].get("pageIndexes"))
           for i in res["attachments"]]
    assert got == [
        ("tron_bo.pdf", "Tờ khai đăng ký nhận cha mẹ con", [2, 3, 4]),
        ("trich_luc.pdf", "Trích lục đăng ký nhận cha con", None),  # tệp một giấy → đính nguyên tệp
    ]


def test_tach_loi_quay_ve_khong_tach(monkeypatch):
    _patch(monkeypatch, [_ocr(TP21)], no_split={"documents": [
        {"index": 0, "docType": "can_cu", "documentName": "Trích lục đăng ký nhận cha con"}]})

    async def fake_chat(messages, **_):
        if "TỪNG TRANG" in messages[0]["content"]:
            raise RuntimeError("llm hỏng")
        return json.dumps({"documents": [{"index": 0, "docType": "can_cu",
                                          "documentName": "Trích lục đăng ký nhận cha con"}]})

    monkeypatch.setattr(tach.client, "chat", fake_chat)
    res = asyncio.run(attach.plan(_files("tl.pdf"), {"splitDocuments": True}))
    item = res["attachments"][0]
    assert (item["componentIndex"], item["documentName"]) == (2, "Trích lục đăng ký nhận cha con")
    assert "sourceSegments" not in item
    assert any("(tách)" in e for e in res["errors"])


# ── Trợ lý người dân ──

def test_tro_ly_cung_key_detect_luong_tu_phap_va_hien_toan_quoc():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    proc = handfree.get_procedure(KEY)
    assert proc["detect"] == _entry(KEY)["detect"]
    assert proc["flowProfile"] == "tu-phap" and proc["supportsSplitDocuments"] is True
    assert handfree.get_owner_info_pipeline(KEY) is not None
    link = next(item for item in json.loads(LINKS.read_text(encoding="utf-8"))["links"] if item["key"] == KEY)
    assert proc["keKhaiUrl"] == link["url"]
    assert "provinceOnly" not in proc
    assert handfree._HOAN_THIEN_THEO_TINH[KEY] == handfree._TAT_CA
    assert KEY in PROCEDURE_HINTS and KEY in PROCEDURE_HMONG
    config = field_review.get(KEY)
    assert "nycQuanHe" in config["required"] and "noiDungDK" in config["required"]
