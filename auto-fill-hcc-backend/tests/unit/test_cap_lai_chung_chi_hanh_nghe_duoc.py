"""[Bộ Y tế] Cấp lại Chứng chỉ hành nghề dược theo hình thức xét hồ sơ (bị hư hỏng hoặc bị mất) — mã 1.014100.

Khóa theo file mapping "Mapping Cap lai CCHN duoc - Bo Y te" + ảnh ánh xạ đính kèm:
  - process: Phần I / II như cấp CCHN dược 1.014092 (tự nộp giữ tích "Người nộp là chủ hồ sơ", nộp thay bỏ tích và điền
    owner_*); thêm data[ghiChu] = lý do cấp lại (Đơn Mẫu 04 mục 11); thiếu giới tính thì cảnh báo;
  - attach: bảng attp-row 2 dòng — Đơn Mẫu 04 (kèm ảnh, CCCD) / Chứng chỉ đã được cấp; hồ sơ mẫu một tệp 3 trang (Đơn 1–2,
    chứng chỉ 3) không tách → đính chung cả 2 dòng; bật "Tách giấy tờ" → mỗi giấy đúng dòng, không sót trang.

Dữ liệu trong test là PLACEHOLDER, không phải hồ sơ thật.
"""

import base64

import fitz
import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.cap_lai_chung_chi_hanh_nghe_duoc.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_lai_chung_chi_hanh_nghe_duoc.process import mapper, runner
from app.pipelines.cap_lai_chung_chi_hanh_nghe_duoc.process.prompt import EXTRA_RULES
from app.pipelines.cap_lai_chung_chi_hanh_nghe_duoc.process.schema import ALLOWED, UI_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure
from tests.unit import test_bo_y_te_tach_giay_to as chung

KEY = "cap-lai-chung-chi-hanh-nghe-duoc"
PIPELINE = "cap_lai_chung_chi_hanh_nghe_duoc"
ID = "001088000009"


def _facts(**extra) -> list[dict]:
    base = {
        "NguoiDeNghi_HoTen": "NGUYỄN VĂN MẪU",
        "NguoiDeNghi_NgaySinh": "15/03/1988",
        "NguoiDeNghi_GioiTinh": "Nam",
        "NguoiDeNghi_SoDinhDanh": ID,
        "NguoiDeNghi_NgayCap": "15/08/2024",
        "NguoiDeNghi_NoiCap": "Bộ Công an",
        "NguoiDeNghi_ThuongTru": {"tinh": "Thành phố Hà Nội", "xa": "Phường Cầu Giấy", "diaChi": "Số 1 ngõ Mẫu"},
        "NguoiDeNghi_DienThoai": "0912 000 001",
        "NguoiDeNghi_Email": "mau@example.com",
        "LyDoCapLai": "Hư hỏng – Chứng chỉ bị ngấm nước, nhòe mực",
    }
    base.update(extra)
    return [{"name": k, "value": v} for k, v in base.items() if v is not None]


def _ctx(identity=ID, name="NGUYỄN VĂN MẪU") -> dict:
    return {"formContext": {"identityNumber": identity, "applicantFullname": name}}


def _by(fields: list[dict]) -> dict:
    return {f["name"]: f["value"] for f in fields}


def test_tu_nop_dien_phan_i_giu_tich_va_ghi_chu_ly_do():
    fields, warnings = mapper.enrich(_facts(), _ctx())
    got = _by(fields)
    assert got["data[fullname]"] == "NGUYỄN VĂN MẪU"
    assert got["data[identityDate]"] == "15/08/2024"
    assert got["data[gender]"] == "Nam"
    assert got["data[province]"] == "Thành phố Hà Nội" and got["data[address]"] == "Số 1 ngõ Mẫu"
    assert got["data[phoneNumber]"] == "0912000001"
    assert "data[isOwnerDossierCheck]" not in got and "data[ownerFullname]" not in got
    assert got["data[ghiChu]"] == "Hư hỏng – Chứng chỉ bị ngấm nước, nhòe mực"
    assert not any("Giới tính" in w for w in warnings)


def test_nop_thay_bo_tich_dien_chu_ho_so():
    fields, _ = mapper.enrich(_facts(), _ctx(identity="001090000088", name="TRẦN THỊ NỘP"))
    got = _by(fields)
    assert got["data[fullname]"] == "TRẦN THỊ NỘP"
    assert got["data[isOwnerDossierCheck]"] is False
    assert got["data[ownerFullname]"] == "NGUYỄN VĂN MẪU" and got["data[ownerIdentityNumber]"] == ID
    assert got["data[ghiChu]"].startswith("Hư hỏng")


def test_thieu_gioi_tinh_va_ly_do_thi_canh_bao():
    fields, warnings = mapper.enrich(_facts(NguoiDeNghi_GioiTinh=None, LyDoCapLai=None, NguoiDeNghi_HoTen=None), _ctx())
    assert "data[ghiChu]" not in _by(fields)
    assert any("Giới tính" in w for w in warnings) and any("lý do cấp lại" in w for w in warnings)
    assert any("Đơn Mẫu 04" in w for w in warnings) and not any("Mẫu 02" in w for w in warnings)


def test_schema_prompt_va_neo_nguoi_nop():
    assert "LyDoCapLai" in ALLOWED and UI_COMP_BY_NAME["data[ghiChu]"] == "dom-input"
    assert "Chỗ ở hiện nay" in EXTRA_RULES and "CCCD > Đơn Mẫu 04 > Chứng chỉ" in EXTRA_RULES


@pytest.mark.asyncio
async def test_neo_nguoi_nop_doi_ten_giay_nguon():
    text = await runner._submitter_context([{"text": "CĂN CƯỚC TRẦN THỊ NỘP 001090000088"}],
                                           _ctx(identity="001090000088", name="TRẦN THỊ NỘP"))
    assert "Đơn Mẫu 04" in text and "Mẫu 02" not in text and "lý lịch tư pháp" not in text


_DON = ("Mẫu số 04 ĐƠN ĐỀ NGHỊ\nCấp lại Chứng chỉ hành nghề dược\nKính gửi: Sở Y tế …\n8. Đã được cấp Chứng chỉ hành "
        "nghề dược số: 01/CCHN-D-SYT\n11. Lý do (mất, hư hỏng): Hư hỏng\nNGƯỜI LÀM ĐƠN")
_CCHN = "SỞ Y TẾ Số: 01/CCHN-D-SYT\nCHỨNG CHỈ HÀNH NGHỀ DƯỢC\nGIÁM ĐỐC SỞ Y TẾ\nCHỨNG NHẬN:\nÔng/Bà: NGUYỄN VĂN MẪU"
_TEXTS = {
    "don.pdf": _DON,
    "cchn.pdf": _CCHN,
    "gop.pdf": _DON + "\n" + _CCHN,
    "chi-tiet.pdf": "CHI TIẾT THỦ TỤC HÀNH CHÍNH Mã thủ tục 1.014100",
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


def _rows(attachments: list[dict]) -> dict[str, list[str]]:
    rows: dict[str, list[str]] = {}
    for item in attachments:
        rows.setdefault(item["componentName"], []).append(item["fileName"])
    return rows


DON_ROW = "Đơn đề nghị cấp lại Chứng chỉ hành nghề dược"
CCHN_ROW = "Chứng chỉ hành nghề dược đã được cấp"


def test_tung_giay_rieng_theo_tieu_de_ocr():
    names = ["don.pdf", "cchn.pdf", "chi-tiet.pdf"]
    attachments, warnings, _ = planner.build_plan_items(_files(names), {i: _TEXTS[n] for i, n in enumerate(names)})
    assert _rows(attachments) == {DON_ROW: ["don.pdf"], CCHN_ROW: ["cchn.pdf"]}
    assert all(i["target"] == "attp-row" and i["loaiBan"] == "Scan tệp tin" for i in attachments)
    assert any("Không đính 'chi-tiet.pdf'" in w for w in warnings)
    assert not any("Thiếu" in w or "Chưa có" in w or "đính chung" in w for w in warnings)
    AttachmentPlanResp(attachments=attachments)


def test_don_chi_nhac_so_chung_chi_khong_lap_dong_2():
    attachments, warnings, _ = planner.build_plan_items(_files(["don.pdf"]), {0: _TEXTS["don.pdf"]})
    assert _rows(attachments) == {DON_ROW: ["don.pdf"]}
    assert any("Chưa có bản Chứng chỉ" in w for w in warnings)


def test_ho_so_mau_mot_tep_dinh_chung_2_dong():
    # OCR thấy bản chứng chỉ sau Đơn.
    attachments, warnings, _ = planner.build_plan_items(_files(["gop.pdf"]), {0: _TEXTS["gop.pdf"]})
    assert _rows(attachments) == {DON_ROW: ["gop.pdf"], CCHN_ROW: ["gop.pdf"]}
    assert any("đính chung" in w and "Tách giấy tờ" in w for w in warnings)
    # LLM trả alsoTypes.
    attachments, _, _ = planner.build_plan_items(_files(["x.pdf"]), {}, {0: ("don_de_nghi", ["cchn_da_cap"])})
    assert _rows(attachments) == {DON_ROW: ["x.pdf"], CCHN_ROW: ["x.pdf"]}
    # OCR rỗng, tệp 3 trang tên "Ho so cap lai CCHN duoc" → Đơn gộp chứng chỉ (mapping).
    files = [_pdf_nhieu_trang("Ho so cap lai CCHN duoc - Mau.pdf", 3)]
    attachments, _, classified = planner.build_plan_items(files, {})
    assert classified[0]["source"] == "filename"
    assert _rows(attachments) == {DON_ROW: [files[0]["name"]], CCHN_ROW: [files[0]["name"]]}
    # Đơn 2 trang → chỉ là Đơn.
    files = [_pdf_nhieu_trang("Don de nghi Mau 04.pdf", 2)]
    attachments, _, _ = planner.build_plan_items(files, {})
    assert _rows(attachments) == {DON_ROW: [files[0]["name"]]}


def test_cccd_anh_va_giay_la_vao_dong_don_ten_khac_nhau():
    llm = {0: ("don_de_nghi", []), 1: ("cccd", []), 2: ("cccd", []), 3: ("other", []), 4: ("anh_chan_dung", [])}
    attachments, warnings, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf", "c.pdf", "d.pdf", "e.pdf"]), {}, llm, {3: "Đơn trình báo mất giấy tờ"})
    assert set(_rows(attachments)) == {DON_ROW}
    names = [i["documentName"] for i in attachments]
    assert len(names) == len(set(names)) and "Đơn trình báo mất giấy tờ" in names and "Ảnh chân dung" in names
    assert any("chưa rõ loại" in w for w in warnings)


def test_registry_va_ke_khai_links_cung_key():
    procedure = get_procedure(KEY)
    assert procedure["detect"]["textIncludes"] == ["cấp lại chứng chỉ hành nghề dược", "hư hỏng hoặc bị mất"]
    assert procedure["hasAttachmentStep"] is True and procedure["supportsSplitDocuments"] is True
    assert callable(get_pipeline(KEY)) and callable(get_attach_pipeline(KEY))
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "1.014100" and link["selectSo"] is True
    # Trang cấp CCHN dược 1.014092 không bị nhận nhầm: thiếu cụm "hư hỏng hoặc bị mất".
    assert "hư hỏng hoặc bị mất" not in get_procedure("cap-chung-chi-hanh-nghe-duoc")["label"].lower()


def test_tro_ly_cung_key_va_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(KEY)
    assert "provinceOnly" not in procedure  # mặc định toàn quốc
    assert handfree._HOAN_THIEN_THEO_TINH[KEY] is handfree._TAT_CA
    assert procedure["agencyDeptLabel"] == "Sở Y tế" and procedure["flowProfile"] == "xay-dung"
    assert procedure["supportsSplitDocuments"] is True
    assert procedure["keKhaiUrl"] == next(item["url"] for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert procedure["detect"]["urlIncludes"][2] in procedure["keKhaiUrl"]
    assert handfree.get_pipeline(KEY) is get_pipeline(KEY)
    assert handfree.get_attach_pipeline(KEY) is get_attach_pipeline(KEY)
    assert PROCEDURE_HMONG[KEY] and PROCEDURE_HINTS[KEY]


# ---- Tách giấy tờ (bộ kiểm chung của các thủ tục Bộ Y tế) ----
_TITLES = ["ĐƠN ĐỀ NGHỊ Cấp lại Chứng chỉ hành nghề dược (Mẫu số 04)", "CHỨNG CHỈ HÀNH NGHỀ DƯỢC số 01/CCHN-D",
           "CĂN CƯỚC CÔNG DÂN"]
_LLM = ("_classify_with_llm", {"ĐƠN ĐỀ NGHỊ": ("don_de_nghi", []), "CHỨNG CHỈ HÀNH NGHỀ DƯỢC": ("cchn_da_cap", []),
                               "CĂN CƯỚC": ("cccd", [])})


@pytest.fixture
def _llm_gia(monkeypatch):
    monkeypatch.setattr(chung, "LLM_GIA", {**chung.LLM_GIA, PIPELINE: _LLM})


def test_khai_co_tach_o_ca_loi_va_tro_ly():
    chung.kiem_khai_bao(KEY)


@pytest.mark.asyncio
async def test_dieu_phoi_chi_tach_khi_bat_va_client_cat_duoc_trang(monkeypatch):
    await chung.kiem_dieu_phoi(monkeypatch, PIPELINE)


@pytest.mark.asyncio
async def test_bat_tach_moi_giay_vao_dung_dong_khong_sot_trang(monkeypatch, _llm_gia):
    await chung.kiem_bat_tach(monkeypatch, PIPELINE, _TITLES, (0, 1))


@pytest.mark.asyncio
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, _llm_gia, options):
    await chung.kiem_tat_tach(monkeypatch, PIPELINE, _TITLES, options)


@pytest.mark.asyncio
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch, _llm_gia):
    await chung.kiem_chia_loi(monkeypatch, PIPELINE, _TITLES)
