"""Cấp giấy xác nhận thân nhân của người có công (1.010833) — cổng Bộ Nội vụ, cấp xã. Dữ liệu trong test là bịa, chỉ
giữ cấu trúc hồ sơ mẫu (Mẫu 03 + bản sao CCCD + bản sao Giấy chứng nhận thương binh)."""

import asyncio
import base64
import json

import fitz
import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines._shared import fold
from app.pipelines.cap_giay_xac_nhan_than_nhan_nguoi_co_cong.attach import planner as dieu_phoi
from app.pipelines.cap_giay_xac_nhan_than_nhan_nguoi_co_cong.attach.dinh_kem_tach import planner as tach
from app.pipelines.cap_giay_xac_nhan_than_nhan_nguoi_co_cong.process import mapper
from app.pipelines.cap_giay_xac_nhan_than_nhan_nguoi_co_cong.process.schema import ALLOWED, UI_COMP_BY_NAME
from app.procedures import registry
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.process.schemas import FileItem

KEY = "cap-giay-xac-nhan-than-nhan-nguoi-co-cong"

# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_NOI_O = {"tinh": "Hưng Yên", "xa": "Xã Vũ Thư", "chiTietDuoiXa": "Thôn Đông"}
_CCCD_CU = {"tinh": "Thái Bình", "xa": "Minh Quang", "chiTietDuoiXa": "Thôn Đông"}
_FACTS = dict(
    Don_HoTen="TRẦN VĂN AN", Don_NgaySinh="05/06/2005", Don_GioiTinh="Nam", Don_SoDinhDanh="034205012345",
    Don_NgayCap="22/04/2021", Don_NoiCap="Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    Don_NoiThuongTru=_NOI_O, Don_DienThoai="0912 345 678", Don_QuanHe="Con đẻ",
    Person1_HoTen="TRẦN VĂN AN", Person1_SoDinhDanh="034205012345", Person1_NgaySinh="05/06/2005",
    Person1_GioiTinh="Nam", Person1_NgayCap="22/04/2021",
    Person1_NoiCap="Cục Cảnh sát quản lý hành chính về trật tự xã hội", Person1_NoiCuTru=_CCCD_CU,
    Person1_ChungThuc="có",
    NCC_HoTen="TRẦN VĂN BÌNH", NCC_GioiTinh="Nam",
    NCC_ThuocDien="Thương binh, tỷ lệ tổn thương cơ thể 41% (Giấy chứng nhận thương binh số 01234/TB)",
    GCN_TenGiay="Giấy chứng nhận thương binh", GCN_So="01234/TB",
    GCN_CoQuanCap="Sở Lao động – Thương binh và Xã hội tỉnh Thái Bình", GCN_NgayCap="20/05/1999", GCN_ChungThuc="có",
)
_ACCOUNT = {"formContext": {"applicantFullname": "Trần Văn An", "applicantIdentityNumber": "034205012345"}}


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_tu_nop_dien_ca_hai_khoi_ghi_chu_va_bang_ho_so_nhu_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS), _ACCOUNT)
    values = _values(fields)
    # Ô khoá theo tài khoản (họ tên, CCCD) không phát khi tự nộp theo tài khoản.
    assert "data[fullname]" not in values and "data[identityNumber]" not in values
    assert values["data[isOwnerDossierCheck]"] is True
    assert values["data[gender]"] == values["data[ownerGender]"] == "Nam"
    assert values["data[identityDate]"] == values["data[ownerIdentityDate]"] == "22/04/2021"
    assert values["data[idIssuePlace]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    # Nơi ở theo Mẫu 03 (địa danh hiện hành), không theo địa danh cũ trên thẻ.
    assert values["data[province]"] == values["data[ownerProvince]"] == "Tỉnh Hưng Yên"
    assert values["data[district]"] == values["data[ownerDistrict]"] == "Xã Vũ Thư"
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Đông"
    assert values["data[phoneNumber]"] == values["data[ownerPhoneNumber]"] == "0912345678"
    assert values["data[ownerFullname]"] == "TRẦN VĂN AN" and values["data[ownerIdentityNumber]"] == "034205012345"
    assert values["data[ghiChu]"] == (
        "Đề nghị cấp giấy xác nhận thân nhân của người có công: TRẦN VĂN AN là con đẻ của ông TRẦN VĂN BÌNH – thương "
        "binh, tỷ lệ tổn thương cơ thể 41% (Giấy chứng nhận thương binh số 01234/TB do Sở Lao động – Thương binh và Xã "
        "hội tỉnh Thái Bình cấp ngày 20/05/1999).")
    rows = [(values[f"data[hoSoDinhKem][{i}][textField1]"], values[f"data[hoSoDinhKem][{i}][textField2]"])
            for i in range(3)]
    assert rows == [
        ("Bản sao chứng thực Giấy chứng nhận thương binh số 01234/TB do Sở Lao động – Thương binh và Xã hội tỉnh Thái "
         "Bình cấp ngày 20/05/1999 của ông Trần Văn Bình", "Bản sao chứng thực"),
        ("Bản sao chứng thực Căn cước công dân số 034205012345 của Trần Văn An", "Bản sao chứng thực"),
        (mapper.MAU_03_TITLE, "Bản chính"),
    ]
    assert "data[hoSoDinhKem][3][textField1]" not in values
    assert {item["name"] for item in fields} <= set(UI_COMP_BY_NAME)
    assert not any("người làm đơn" in text for text in warnings)


def test_theo_to_khai_ghi_ca_o_khoa_theo_than_nhan():
    """Bật "Lấy người nộp theo tờ khai": Phần I = thân nhân, ô khoá kèm enableInput, dù tài khoản là người khác."""
    options = {"submitterMode": "owner_as_submitter",
               "formContext": {"applicantFullname": "Lê Thị Cán Bộ", "applicantIdentityNumber": "001190000999"}}
    fields, warnings = mapper.enrich(_facts(**_FACTS), options)
    by_name = {item["name"]: item for item in fields}
    assert by_name["data[fullname]"]["value"] == "TRẦN VĂN AN" and by_name["data[fullname]"]["enableInput"] is True
    assert by_name["data[identityNumber]"]["value"] == "034205012345"
    assert by_name["data[birthday]"]["value"] == "05/06/2005"
    assert by_name["data[isOwnerDossierCheck]"]["value"] is True
    assert any("Lấy người nộp theo tờ khai" in text for text in warnings)


def test_nop_thay_bo_tich_chu_ho_so():
    options = {"formContext": {"applicantFullname": "Lê Thị Cán Bộ", "applicantIdentityNumber": "001190000999"}}
    fields, warnings = mapper.enrich(_facts(**_FACTS), options)
    values = _values(fields)
    assert values["data[isOwnerDossierCheck]"] is False and "data[fullname]" not in values
    assert values["data[ownerFullname]"] == "TRẦN VĂN AN"
    assert any("nộp thay" in text for text in warnings)


def test_mau_03_thieu_xa_thi_lay_noi_cu_tru_tren_the():
    facts = {**_FACTS, "Don_NoiThuongTru": {"tinh": "Hưng Yên"},
             "Person1_NoiCuTru": {"tinh": "Hưng Yên", "xa": "Xã Vũ Thư", "chiTietDuoiXa": "Thôn Tây"}}
    values = _values(mapper.enrich(_facts(**facts), _ACCOUNT)[0])
    assert values["data[address]"] == "Thôn Tây" and values["data[district]"] == "Xã Vũ Thư"


def test_khong_co_giay_chung_nhan_thi_chi_hai_dong_ho_so_va_ghi_chu_ngan():
    facts = {k: v for k, v in _FACTS.items() if not k.startswith("GCN_")}
    facts["NCC_ThuocDien"] = "Thương binh"
    values = _values(mapper.enrich(_facts(**facts), _ACCOUNT)[0])
    assert values["data[ghiChu]"].endswith("của ông TRẦN VĂN BÌNH – thương binh.")
    assert values["data[hoSoDinhKem][0][textField1]"].startswith("Bản sao chứng thực Căn cước công dân")
    assert values["data[hoSoDinhKem][1][textField1]"] == mapper.MAU_03_TITLE
    assert "data[hoSoDinhKem][2][textField1]" not in values


def test_schema_fields():
    assert {"Don_QuanHe", "NCC_HoTen", "NCC_ThuocDien", "GCN_So", "GCN_ChungThuc", "Person1_ChungThuc"} <= ALLOWED
    assert "Don_TieuDe" not in ALLOWED


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM
# --------------------------------------------------------------------------------------
_GCN_OCR = ("BẢN SAO SỞ LAO ĐỘNG – THƯƠNG BINH VÀ XÃ HỘI TỈNH THÁI BÌNH Số: 01234/TB GIẤY CHỨNG NHẬN THƯƠNG BINH Họ và "
            "tên: TRẦN VĂN BÌNH Sinh ngày: 12/05/1976 Tỷ lệ tổn thương cơ thể: 41% Hạng thương binh 3/4 Chứng thực bản "
            "sao đúng với bản chính Số chứng thực 1001")
_MAU03_OCR = ("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM GIẤY XÁC NHẬN THÂN NHÂN NGƯỜI CÓ CÔNG VỚI CÁCH MẠNG 1. Thông tin về thân "
              "nhân người có công với cách mạng a) Họ và tên: TRẦN VĂN AN d) CCCD số 034205012345 2. Thông tin về người "
              "có công với cách mạng a) Họ và tên: TRẦN VĂN BÌNH g) Thương binh (Giấy chứng nhận thương binh số "
              "01234/TB) Người đề nghị xác nhận")
_CCCD_OCR = ("BẢN SAO BẢN SAO CĂN CƯỚC CÔNG DÂN (2 MẶT) CĂN CƯỚC CÔNG DÂN Số / No.: 034205012345 Họ và tên / Full name: "
             "TRẦN VĂN AN Ngày sinh 05/06/2005 Nơi thường trú Thôn Đông, Minh Quang Chứng thực bản sao đúng với bản "
             "chính Số chứng thực 1002")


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


# Ảnh ánh xạ: 3 tệp lẻ + bộ hồ sơ gộp đúng 3 trang đó (không dùng).
_LE_FILES = [_pdf("gcn-thuong-binh.pdf", 1), _pdf("mau-03.pdf", 1), _pdf("cccd.pdf", 1), _pdf("tron-bo.pdf", 3)]
_LE_TEXTS = {"gcn-thuong-binh.pdf": _paged([_GCN_OCR]), "mau-03.pdf": _paged([_MAU03_OCR]),
             "cccd.pdf": _paged([_CCCD_OCR]), "tron-bo.pdf": _paged([_GCN_OCR, _MAU03_OCR, _CCCD_OCR])}


@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
def test_tat_tach_dung_anh_xa_va_bo_tep_tron_bo(monkeypatch, options):
    types = [{"index": 0, "docTypes": ["giay_chung_nhan_ncc"]}, {"index": 1, "docTypes": ["giay_xac_nhan_than_nhan"]},
             {"index": 2, "docTypes": ["cccd"]},
             {"index": 3, "docTypes": ["giay_chung_nhan_ncc", "giay_xac_nhan_than_nhan", "cccd"]}]
    out = _plan(monkeypatch, options, _LE_FILES, _LE_TEXTS, types=types)
    assert [(a["fileIndex"], a["componentIndex"], a["loaiBan"]) for a in out["attachments"]] == [
        (0, 1, "Bản sao"), (2, 1, "Bản sao"), (1, 2, "Bản chính"), (1, 3, "Bản chính")]
    assert all(a["target"] == "attp-row" and not a.get("sourceSegments") for a in out["attachments"])
    assert any("tron-bo.pdf" in e and "trùng nội dung" in e for e in out["errors"])
    assert any("dòng 3" in e and "Đơn đề nghị" in e for e in out["errors"])
    assert not any("Chưa có" in e for e in out["errors"])


def test_tat_tach_tep_gop_duy_nhat_vao_moi_dong_cua_giay(monkeypatch):
    out = _plan(monkeypatch, {}, [_pdf("tron-bo.pdf", 3)], {"tron-bo.pdf": _LE_TEXTS["tron-bo.pdf"]},
                types=[{"index": 0, "docTypes": ["giay_chung_nhan_ncc", "giay_xac_nhan_than_nhan", "cccd"]}])
    assert [a["componentIndex"] for a in out["attachments"]] == [1, 2, 3]
    assert all(a["documentName"].startswith("tron-bo") for a in out["attachments"])  # tệp gộp giữ tên gốc
    assert any("gộp nhiều giấy" in e for e in out["errors"])


def test_don_de_nghi_rieng_vao_dong_3_khong_dung_lai_mau_03(monkeypatch):
    don = "ĐƠN ĐỀ NGHỊ cấp giấy xác nhận thân nhân của người có công Kính gửi UBND xã Người làm đơn " * 3
    files = [_pdf("mau-03.pdf", 1), _pdf("don.pdf", 1)]
    out = _plan(monkeypatch, {}, files, {"mau-03.pdf": _paged([_MAU03_OCR]), "don.pdf": _paged([don])},
                types=[{"index": 0, "docTypes": ["giay_xac_nhan_than_nhan"]}, {"index": 1, "docTypes": ["don_de_nghi"]}])
    assert [(a["fileIndex"], a["componentIndex"]) for a in out["attachments"]] == [(0, 2), (1, 3)]
    assert not any("đính lại" in e for e in out["errors"])


def test_bat_tach_cat_tep_tron_bo_dung_dong(monkeypatch):
    segments = [{"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "type": "giay_chung_nhan_ncc"},
                {"fileIndex": 0, "pageFrom": 2, "pageTo": 2, "type": "giay_xac_nhan_than_nhan"},
                {"fileIndex": 0, "pageFrom": 3, "pageTo": 3, "type": "cccd"}]
    out = _plan(monkeypatch, {"splitDocuments": True}, [_pdf("tron-bo.pdf", 3)],
                {"tron-bo.pdf": _LE_TEXTS["tron-bo.pdf"]}, segments=segments)
    assert [(a["componentIndex"], a["sourceSegments"][0]["pageIndexes"]) for a in out["attachments"]] == [
        (1, [0]), (1, [2]), (2, [1]), (3, [1])]
    covered = {p for a in out["attachments"] for s in a["sourceSegments"] for p in s["pageIndexes"]}
    assert covered == {0, 1, 2}


def test_bat_tach_bo_tep_gop_trung_cac_tep_le(monkeypatch):
    segments = [{"fileIndex": i, "pageFrom": 1, "pageTo": 1, "type": t} for i, t in
                ((0, "giay_chung_nhan_ncc"), (1, "giay_xac_nhan_than_nhan"), (2, "cccd"))]
    segments += [{"fileIndex": 3, "pageFrom": p, "pageTo": p, "type": t} for p, t in
                 ((1, "giay_chung_nhan_ncc"), (2, "giay_xac_nhan_than_nhan"), (3, "cccd"))]
    out = _plan(monkeypatch, {"splitDocuments": True}, _LE_FILES, _LE_TEXTS, segments=segments)
    assert [(a["fileIndex"], a["componentIndex"]) for a in out["attachments"]] == [(0, 1), (2, 1), (1, 2), (1, 3)]
    assert any("tron-bo.pdf" in e and "trùng nội dung" in e for e in out["errors"])


def test_bat_tach_ma_chia_giay_loi_thi_dinh_nguyen_tep(monkeypatch):
    out = _plan(monkeypatch, {"splitDocuments": True}, [_pdf("tron-bo.pdf", 3)],
                {"tron-bo.pdf": _LE_TEXTS["tron-bo.pdf"]},
                types=[{"index": 0, "docTypes": ["giay_chung_nhan_ncc", "giay_xac_nhan_than_nhan", "cccd"]}],
                split_fails=True)
    assert out["errors"][0].startswith("attachment_agent (tách)")
    assert not any(a.get("sourceSegments") for a in out["attachments"])


def test_rule_type_theo_tieu_de():
    assert tach._rule_type(_MAU03_OCR) == "giay_xac_nhan_than_nhan"
    assert tach._rule_type(_GCN_OCR) == "giay_chung_nhan_ncc"
    assert tach._rule_type(_CCCD_OCR) == "cccd"
    assert tach._normalize_type("Bằng Tổ quốc ghi công") == "giay_chung_nhan_ncc"
    assert tach._normalize_type("Giấy khai sinh") == "giay_to_quan_he"


_PORTAL_ROWS = [
    "- Bản sao được chứng thực từ một trong các giấy tờ sau: + Giấy chứng nhận người có công hoặc Kỷ niệm chương …",
    "Giấy xác nhận thân nhân của người có công",
    "- Đơn đề nghị cấp giấy xác nhận thân nhân của người có công.",
]


def test_ten_dong_vao_dung_dong_tren_fe():
    """Như findAttachmentRowByComponent: thử STT trước (khớp tên), không khớp mới dò dòng đầu tiên khớp."""
    def find(name, index):
        row, want = fold(_PORTAL_ROWS[index - 1]), fold(name)
        if want in row or row in want:
            return index
        return next(i for i, r in enumerate(_PORTAL_ROWS, 1) if fold(name) in fold(r))

    for index, row in tach._ROWS.items():
        assert find(row["componentName"], index) == index


# --------------------------------------------------------------------------------------
# REGISTRY + TRỢ LÝ
# --------------------------------------------------------------------------------------
def test_registry_dung_key_ke_khai_links():
    proc = registry.get_procedure(KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == KEY)
    assert link["code"] == "1.010833" and link["label"] == proc["label"]
    assert proc["supportsSplitDocuments"] is True and proc["collectFormContext"] is True
    assert registry.get_pipeline(KEY).__module__.startswith("app.pipelines.cap_giay_xac_nhan_than_nhan_nguoi_co_cong")
    assert registry.get_attach_pipeline(KEY).__module__.startswith(
        "app.pipelines.cap_giay_xac_nhan_than_nhan_nguoi_co_cong")


def test_tro_ly_chon_co_quan_cap_xa_toan_quoc():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    proc = handfree.get_procedure(KEY)
    assert proc["keKhaiUrl"].endswith("d92070224137") and handfree.procedure_code(proc) == "1.010833"
    assert proc["maePortal"] is True and proc["maeAgencyLevel"] == "ward" and proc["supportsSplitDocuments"] is True
    assert "provinceOnly" not in proc and "agencySoFirst" not in proc
    assert handfree.is_allowed_in_province(proc, "khanhhoa") and handfree.is_allowed_in_province(proc, "laichau")
    assert handfree.get_pipeline(KEY) is registry.get_pipeline(KEY)
    assert field_review_registry.get(KEY)["required"] == ()
    assert PROCEDURE_HMONG[KEY] and PROCEDURE_HINTS[KEY]
