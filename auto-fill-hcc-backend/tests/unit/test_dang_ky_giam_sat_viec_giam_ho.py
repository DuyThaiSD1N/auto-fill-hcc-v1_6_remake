"""Đăng ký giám sát việc giám hộ (3.000323, cổng Bộ Tư pháp, eForm tờ khai Mẫu số 11).

Dữ liệu trong test là dữ liệu giả."""

import asyncio
import base64

import fitz
import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach import planner as split_engine
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach import planner as khung
from app.pipelines.dang_ky_giam_sat_viec_giam_ho.attach import planner as dieu_phoi
from app.pipelines.dang_ky_giam_sat_viec_giam_ho.attach.dinh_kem_khong_tach import planner as khong_tach
from app.pipelines.dang_ky_giam_sat_viec_giam_ho.process import mapper, runner
from app.pipelines.dang_ky_giam_sat_viec_giam_ho.process.schema import ALLOWED, UI_COMP_BY_NAME
from app.procedures import registry
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.process.schemas import FileItem
from app.services import ocr as ocr_service

KEY = "dang-ky-giam-sat-viec-giam-ho"

_TO_KHAI_OCR = """Mẫu số 11
TỜ KHAI ĐĂNG KÝ GIÁM SÁT VIỆC GIÁM HỘ
Kính gửi:(1) Ủy ban nhân dân xã An Bình, tỉnh Hưng Yên
Họ, chữ đệm, tên người yêu cầu: TRẦN VĂN BÌNH
Người giám sát việc giám hộ là cá nhân(4):
Việc giám hộ được giám sát:
Trích lục đăng ký giám hộ số: 12/2025/TLGH ngày 05 tháng 3 năm 2025
Đăng ký tại:(9) Ủy ban nhân dân xã An Bình, tỉnh Hưng Yên (người giám hộ: bà
LÊ THỊ CÚC, sinh ngày 01/01/1960; người được giám hộ: cháu TRẦN GIA AN)
Nội dung giám sát việc giám hộ: Theo dõi, kiểm tra người giám hộ trong việc thực
hiện giám hộ; yêu cầu người giám hộ báo cáo về việc quản lý tài sản.
Tôi cam đoan những nội dung khai trên đây là đúng sự thật."""
_THOA_THUAN_OCR = "VĂN BẢN THỎA THUẬN\nCỬ NGƯỜI GIÁM SÁT VIỆC GIÁM HỘ\nCăn cứ Trích lục đăng ký giám hộ số 12/2025/TLGH"
_UY_QUYEN_OCR = "GIẤY ỦY QUYỀN\nBÊN ỦY QUYỀN: TRẦN VĂN BÌNH\nBÊN ĐƯỢC ỦY QUYỀN: LÊ VĂN AN"
_CCCD_OCR = "BẢN CHỤP THẺ CĂN CƯỚC CỦA NGƯỜI YÊU CẦU\nCĂN CƯỚC\nSố định danh cá nhân: 033095001234\nIDVNM0950012340"


# ---------------- Registry / link kê khai ----------------
def test_registry_va_link_ke_khai():
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "3.000323" and link["needsAgencySelect"] is True
    assert "selectSo" not in link and "provinceOnlyAgency" not in link, "chọn Tỉnh + Phường/Xã như bình thường"
    entry = next(p for p in registry.PROCEDURES if p["key"] == KEY)
    assert entry["detect"]["urlIncludes"] == ["maThuTuc=3.000323"]
    assert entry["mode"] == "agent" and entry["hasAttachmentStep"] is True
    assert entry["supportsSplitDocuments"] is True
    assert registry.get_pipeline(KEY) is runner.run
    assert registry.get_attach_pipeline(KEY) is dieu_phoi.plan


def test_trang_dang_ky_giam_ho_khong_an_nham_thu_tuc_giam_sat():
    """Cụm nhận diện của đăng ký giám hộ không nằm trong tên thủ tục giám sát và ngược lại."""
    by_key = {p["key"]: p for p in registry.PROCEDURES}
    giam_sat = by_key[KEY]["detect"]["textIncludes"][0].lower()
    giam_ho = by_key["dang-ky-giam-ho"]["detect"]["textIncludes"][0].lower()
    assert giam_ho not in "thủ tục đăng ký giám sát việc giám hộ" and giam_sat not in "thủ tục đăng ký giám hộ"


# ---------------- Điền eForm ----------------
_CA_NHAN = [
    {"name": "Requester_FullName", "value": "Trần Văn Bình"},
    {"name": "Requester_BirthDate", "value": "02/03/1995"},
    {"name": "Requester_IdNumber", "value": "033095001234"},
    {"name": "Requester_IdIssueDate", "value": "01/07/2025"},
    {"name": "Requester_IdIssuePlace", "value": "BỘ CÔNG AN"},
    {"name": "Requester_ResidenceDomestic",
     "value": {"quocGia": "Việt Nam", "tinh": "Tỉnh Hưng Yên", "xa": "Xã Bình Nguyên", "diaChi": "Thôn Đông"}},
    {"name": "Supervisor_Type", "value": "Cá nhân"},
    {"name": "Supervisor_FullName", "value": "TRẦN VĂN BÌNH"},
    {"name": "Supervisor_Gender", "value": "Nam"},
    {"name": "Supervisor_Ethnicity", "value": "Kinh"},
    {"name": "Guardianship_RegistrationNumber", "value": "12/2025/TLGH"},
    {"name": "Guardianship_RegistrationDate", "value": "05/03/2025"},
    {"name": "Guardianship_RegistrationAgency",
     "value": "Ủy ban nhân dân xã An Bình, tỉnh Hưng Yên (người giám hộ: bà LÊ THỊ CÚC; người được giám hộ: cháu AN)"},
    {"name": "Supervision_Content", "value": "Theo dõi, kiểm tra người giám hộ trong việc thực hiện giám hộ."},
    {"name": "CopyRequest_WantsCopy", "value": "Có"},
    {"name": "CopyRequest_Quantity", "value": "02"},
]


def _ui(fields):
    return {f["name"]: f["value"] for f in mapper.enrich(fields)}


def test_ca_nhan_trung_nguoi_yeu_cau_dien_du_hai_khoi():
    out = mapper.enrich(_CA_NHAN)
    ui = {f["name"]: f["value"] for f in out}
    assert ui["HoVaTenC"] == "TRẦN VĂN BÌNH" and ui["SoDinhDanhC"] == "033095001234"
    assert ui["LoaiGiayToDinhDanhC"] == "Thẻ căn cước" and ui["NoiCapDDC"] == "Bộ Công an"
    assert ui["NgayCapDDC"] == "01/07/2025", "ngày cấp theo hồ sơ, không theo ô cổng điền sẵn"
    assert (ui["TT_SoNhaToDanPhoC"], ui["TT_TinhThanhC"], ui["TT_PhuongXaC"]) == ("Thôn Đông", "Tỉnh Hưng Yên",
                                                                                  "Xã Bình Nguyên")
    # Người giám sát trùng người yêu cầu → ngày sinh, giấy tờ, nơi cư trú lấy từ người yêu cầu.
    assert ui["LoaiNguoiGiamSat"] == mapper.CA_NHAN
    assert (ui["Hoten"], ui["Ngaysinh"], ui["giotinh"], ui["dantoc"], ui["quoctich"]) == (
        "TRẦN VĂN BÌNH", "02/03/1995", "Nam", "Kinh", "Việt Nam")
    assert (ui["Socc"], ui["loaigiaytocc"], ui["ngaycapcc"], ui["noicapcc"]) == (
        "033095001234", "Thẻ căn cước", "01/07/2025", "Bộ Công an")
    assert (ui["noicutru1"], ui["noicutru"], ui["tinhtp"], ui["xaphuong"]) == (
        "Thường trú", "Thôn Đông", "Tỉnh Hưng Yên", "Xã Bình Nguyên")
    assert ui["coquandk"] == "Ủy ban nhân dân xã An Bình, tỉnh Hưng Yên"
    assert (ui["ngaydk"], ui["so"], ui["spluong"]) == ("05/03/2025", "12/2025/TLGH", "2")
    assert "quyenso" not in ui, "tờ khai không ghi quyển số → để trống"
    # Khối người đại diện pháp nhân để trống; ô tích loại người giám sát đứng trước khối người giám sát.
    assert not {"hotendem", "chucvu", "socccb", "ngaycapcccb", "noicapcccb", "loaigiaytocb"} & set(ui)
    names = [f["name"] for f in out]
    assert names.index("LoaiNguoiGiamSat") < names.index("Hoten")
    assert all(f["comp"] == UI_COMP_BY_NAME[f["name"]] for f in out)


def test_nguoi_giam_sat_khac_nguoi_yeu_cau_khong_lay_cheo():
    fields = [f for f in _CA_NHAN if f["name"] != "Supervisor_FullName"] + [
        {"name": "Supervisor_FullName", "value": "Lê Văn An"}]
    ui = _ui(fields)
    assert ui["Hoten"] == "LÊ VĂN AN"
    assert not {"Ngaysinh", "Socc", "ngaycapcc", "noicutru"} & set(ui)


def test_ban_sao_khong_hoac_co_khong_ghi_so_luong():
    base = [f for f in _CA_NHAN if not f["name"].startswith("CopyRequest")]
    assert "spluong" not in _ui(base + [{"name": "CopyRequest_WantsCopy", "value": "Không"},
                                        {"name": "CopyRequest_Quantity", "value": "2"}])
    assert _ui(base + [{"name": "CopyRequest_WantsCopy", "value": "Có"}])["spluong"] == "1"


def test_phap_nhan_dien_ten_tru_so_va_nguoi_dai_dien():
    fields = [
        {"name": "Supervisor_Type", "value": "Pháp nhân"},
        {"name": "Org_Name", "value": "Trung tâm Bảo trợ xã hội tỉnh"},
        {"name": "Org_FoundedDate", "value": "10/10/2010"},
        {"name": "Org_LicenseNumber", "value": "123/QĐ-UBND"},
        {"name": "Org_HeadOffice", "value": {"tinh": "Tỉnh Hưng Yên", "xa": "Phường Phố Hiến", "diaChi": "Số 5"}},
        {"name": "Org_RepresentativeName", "value": "Nguyễn Văn Đức"},
        {"name": "Org_RepresentativePosition", "value": "Giám đốc"},
        {"name": "Org_RepresentativeIdNumber", "value": "033080005678"},
        {"name": "Org_RepresentativeIdIssueDate", "value": "15/08/2021"},
    ]
    ui = _ui(fields)
    assert ui["LoaiNguoiGiamSat"] == mapper.PHAP_NHAN
    assert (ui["Hoten"], ui["Ngaysinh"], ui["Socc"]) == ("Trung tâm Bảo trợ xã hội tỉnh", "10/10/2010", "123/QĐ-UBND")
    assert (ui["noicutru"], ui["tinhtp"], ui["xaphuong"]) == ("Số 5", "Tỉnh Hưng Yên", "Phường Phố Hiến")
    assert (ui["hotendem"], ui["chucvu"], ui["socccb"], ui["ngaycapcccb"]) == (
        "NGUYỄN VĂN ĐỨC", "Giám đốc", "033080005678", "15/08/2021")
    assert ui["noicapcccb"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    # Ô chỉ có khi là cá nhân (giới tính, dân tộc, quốc tịch, loại cư trú) không điền.
    assert not {"giotinh", "dantoc", "quoctich", "noicutru1"} & set(ui)


def test_clean_agency():
    assert mapper.clean_agency("(9) UBND phường Đông Hải (người giám hộ: ông A)") == "UBND phường Đông Hải"
    assert mapper.clean_agency("Ủy ban nhân dân xã An Bình, tỉnh Hưng Yên (người giám hộ: bà") == \
        "Ủy ban nhân dân xã An Bình, tỉnh Hưng Yên"


def test_ocr_lay_nguyen_van_noi_dung_va_trich_luc():
    facts = runner.ocr_facts(_TO_KHAI_OCR)
    assert facts == {
        "Supervision_Content": "Theo dõi, kiểm tra người giám hộ trong việc thực hiện giám hộ; yêu cầu người giám hộ "
                               "báo cáo về việc quản lý tài sản.",
        "Guardianship_RegistrationNumber": "12/2025/TLGH",
        "Guardianship_RegistrationDate": "05/03/2025",
        "Guardianship_RegistrationAgency": "Ủy ban nhân dân xã An Bình, tỉnh Hưng Yên",
    }
    # Tờ khai trống (dấu chấm) → không lấy.
    assert runner.ocr_facts("Nội dung giám sát việc giám hộ: ………………\nĐăng ký tại: ……………") == {}


def test_llm_cat_cut_noi_dung_thi_lay_ban_ocr():
    docs = [{"text": _TO_KHAI_OCR}]
    out = runner._compact_field_fallback({"Supervision_Content": "Theo dõi, kiểm tra người giám hộ"}, docs)
    assert out["Supervision_Content"].endswith("quản lý tài sản.")
    assert out["Guardianship_RegistrationNumber"] == "12/2025/TLGH"
    kept = runner._compact_field_fallback({"Supervision_Content": "Nội dung khác hẳn do LLM đọc"}, docs)
    assert kept["Supervision_Content"] == "Nội dung khác hẳn do LLM đọc"
    assert set(out) <= ALLOWED


# ---------------- Đính kèm: hai chế độ theo cài đặt "Tách giấy tờ" ----------------
def _paged(pages):
    return "\n".join(f"───── Trang {p}/{len(pages)} ─────\n{t}" for p, t in enumerate(pages, start=1))


def _pdf(name, pages):
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        data = base64.b64encode(doc.tobytes()).decode()
    return FileItem(name=name, type="application/pdf", role="doc", dataUrl=f"data:application/pdf;base64,{data}")


_THEO_CHU = (("TỜ KHAI ĐĂNG KÝ GIÁM SÁT", "to_khai"), ("VĂN BẢN THỎA THUẬN", "thoa_thuan"),
             ("GIẤY ỦY QUYỀN", "uy_quyen"), ("CĂN CƯỚC", "cccd"))


def _plan(monkeypatch, options, files, texts, *, segments=None):
    async def fake_ocr(items, **_):
        return [{"name": f["name"], "text": ocr_service.preset_text(f.get("dataUrl") or "") or texts.get(f["name"], "")}
                for f in items]

    async def fake_classify(docs, *_args, **_kwargs):
        answers = {int(d["index"]): [t for kw, t in _THEO_CHU if kw in str(d.get("text") or "")] or ["other"]
                   for d in docs}
        return answers, [{"index": i, "docTypes": t, "tenGiay": ""} for i, t in answers.items()]

    async def fake_chia_giay(pages_by_file, system_prompt):
        assert "giám sát việc giám hộ" in system_prompt
        if isinstance(segments, Exception):
            raise segments
        return segments

    monkeypatch.setattr(ocr_service, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khung, "classify_files", fake_classify)
    monkeypatch.setattr(split_engine, "chia_giay", fake_chia_giay)
    out = asyncio.run(dieu_phoi.plan(files, options))
    AttachmentPlanResp.model_validate(out)
    return out


def _rows(out):
    return [(a["documentName"], a["target"], a["componentIndex"],
             tuple(tuple(s["pageIndexes"]) for s in a.get("sourceSegments") or []) or None) for a in out["attachments"]]


# Bộ hồ sơ scan chung một PDF: tờ khai (tr.1-2) + văn bản thỏa thuận (tr.3-4) + bản chụp thẻ căn cước (tr.5).
_TRON_BO = ([_pdf("ho-so.pdf", 5)],
            {"ho-so.pdf": _paged([_TO_KHAI_OCR, "Tôi cam đoan", _THOA_THUAN_OCR, "Điều 4. Cam kết", _CCCD_OCR])})


@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
def test_tat_tach_tep_gop_dinh_nguyen_tep_vao_dong_2(monkeypatch, options):
    out = _plan(monkeypatch, options, *_TRON_BO)
    assert _rows(out) == [("ho-so", "existing", 2, None)]
    assert out["attachments"][0]["componentName"].startswith("Văn bản là căn cứ chứng minh việc thoả thuận")
    assert any("ho-so.pdf" in e and "gộp nhiều giấy" in e for e in out["errors"])


def test_tat_tach_tep_le_dung_dong_to_khai_khong_dinh(monkeypatch):
    files = [_pdf("to-khai.pdf", 1), _pdf("thoa-thuan.pdf", 1), _pdf("uy-quyen.pdf", 1), _pdf("cccd.pdf", 1)]
    texts = {"to-khai.pdf": _TO_KHAI_OCR, "thoa-thuan.pdf": _THOA_THUAN_OCR, "uy-quyen.pdf": _UY_QUYEN_OCR,
             "cccd.pdf": _CCCD_OCR}
    out = _plan(monkeypatch, {}, files, texts)
    assert _rows(out) == [
        ("Văn bản thỏa thuận cử người giám sát việc giám hộ", "existing", 2, None),
        ("Văn bản ủy quyền", "existing", 3, None),
        ("Thẻ căn cước", "new", None, None),
    ]
    assert out["attachments"][2]["needsAddComponent"] is True
    assert any("to-khai.pdf" in e and "Tờ khai bản giấy không đính" in e for e in out["errors"])
    assert not out.get("nothingToAttach")


def test_chi_co_to_khai_thi_khong_co_gi_de_dinh(monkeypatch):
    out = _plan(monkeypatch, {}, [_pdf("to-khai.pdf", 1)], {"to-khai.pdf": _TO_KHAI_OCR})
    assert out["attachments"] == [] and out["nothingToAttach"] is True


def test_bat_tach_moi_giay_dung_dong_khong_sot_trang(monkeypatch):
    segments = [{"fileIndex": 0, "pages": [1, 2], "docType": "giay_to", "documentName": "Tờ khai"},
                {"fileIndex": 0, "pages": [3, 4], "docType": "giay_to", "documentName": "Văn bản thỏa thuận"},
                {"fileIndex": 0, "pages": [5], "docType": "giay_to", "documentName": "Thẻ căn cước"}]
    out = _plan(monkeypatch, {"splitDocuments": True}, *_TRON_BO, segments=segments)
    assert _rows(out) == [
        ("Văn bản thỏa thuận cử người giám sát việc giám hộ", "existing", 2, ((2, 3),)),
        ("Thẻ căn cước", "new", None, ((4,),)),
    ]
    assert out["extracted"]["attachmentMode"] == "split"
    pages = [part["pages"] for part in out["extracted"]["tachGiayTo"]]
    assert sorted(p for part in pages for p in part) == [1, 2, 3, 4, 5], "chia trang không sót trang"
    assert not any(str(e).startswith("Giấy chưa được đính") for e in out["errors"]), "tờ khai bỏ cố ý, không báo lỗi"
    assert not any("gộp nhiều giấy" in e for e in out["errors"])


def test_bat_tach_ma_chia_giay_loi_thi_dinh_nguyen_tep(monkeypatch):
    out = _plan(monkeypatch, {"splitDocuments": True}, *_TRON_BO, segments=RuntimeError("LLM hết giờ"))
    assert out["errors"][0].startswith("attachment_agent (tách)")
    assert _rows(out) == [("ho-so", "existing", 2, None)]


def test_rule_type_va_normalize():
    assert khong_tach.rule_type(_TO_KHAI_OCR) == "to_khai", "tờ khai chỉ nhắc văn bản thỏa thuận bằng chữ thường"
    assert khong_tach.rule_type(_paged([_TO_KHAI_OCR, _THOA_THUAN_OCR])) == "thoa_thuan"
    assert khong_tach.rule_type(_UY_QUYEN_OCR) == "uy_quyen"
    assert khong_tach.rule_type(_CCCD_OCR) == "cccd"
    assert khong_tach.rule_type("TRÍCH LỤC ĐĂNG KÝ GIÁM HỘ") == "trich_luc"
    assert khong_tach.normalize_type("Văn bản thỏa thuận") == "thoa_thuan"
    assert khong_tach.normalize_type("căn cước") == "cccd"


def test_tro_ly_khai_cung_key_tu_phap_toan_quoc():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    proc = handfree.get_procedure(KEY)
    core = next(p for p in registry.PROCEDURES if p["key"] == KEY)
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert proc["label"] == core["label"]
    assert proc["detect"] == core["detect"]
    assert proc["keKhaiUrl"] == link["url"]
    assert proc["mode"] == "agent" and proc["flowProfile"] == "tu-phap"
    assert proc["supportsSplitDocuments"] is True
    assert proc["needsAgencySelect"] is True and not proc.get("agencySoFirst")
    assert "provinceOnly" not in proc
    assert handfree._HOAN_THIEN_THEO_TINH[KEY] is handfree._TAT_CA
    assert PROCEDURE_HINTS[KEY] and PROCEDURE_HMONG[KEY]
    assert handfree.get_pipeline(KEY) is runner.run
    assert handfree.get_attach_pipeline(KEY) is dieu_phoi.plan
    assert set(field_review.get(KEY)["required"]) <= set(UI_COMP_BY_NAME)
