import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_quang_tri import attach
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_quang_tri.attach import planner as dispatcher
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    SYSTEM_PROMPT,
)
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_quang_tri.process import mapper
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_quang_tri.process.schema import ALLOWED
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-quang-tri"

_TEXT = {
    "148": "(3) Một trong các loại giấy tờ theo quy định tại các Điều 148, Điều 149 của Luật Đất đai (nếu có).",
    "trich_do": "(7) Mảnh trích đo bản đồ địa chính thửa đất đối với trường hợp người sử dụng đất có nhu cầu đo đạc để xác "
    "định lại kích thước các cạnh, diện tích của thửa đất.",
    "dai_dien": "(8) Văn bản về việc đại diện theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục "
    "đăng ký đất đai, tài sản gắn liền với đất thông qua người đại diện.",
    "don": "(1) Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18 ban hành kèm theo Nghị định số "
    "151/2025/NĐ-CP.",
    "gia_han": "(6) Văn bản chấp thuận gia hạn thời hạn sở hữu nhà ở của cơ quan có thẩm quyền đối với trường hợp gia hạn "
    "thời hạn sở hữu nhà ở của tổ chức nước ngoài, cá nhân nước ngoài theo quy định của pháp luật về nhà ở.",
    "gcn": "(2) Giấy chứng nhận đã cấp.",
    "so_do": "(4) Sơ đồ nhà ở, công trình xây dựng, trừ trường hợp đã nộp một trong các loại giấy tờ quy định tại các Điều "
    "148, Điều 149 của Luật Đất đai mà có sơ đồ phù hợp với hiện trạng nhà ở, công trình đã xây dựng.",
    "thiet_ke": "(5) Hồ sơ thiết kế xây dựng công trình đã được cơ quan chuyên môn về xây dựng thẩm định hoặc đã có văn bản "
    "chấp thuận kết quả nghiệm thu hoàn thành hạng mục công trình, công trình xây dựng theo quy định của pháp luật về xây "
    "dựng",
}
# Thứ tự trong ảnh ánh xạ của người dùng (STT 1..8) và thứ tự DOM ghi ở file mapping (Giấy tờ 1..8).
_ROWS_ANH = [_TEXT[k] for k in ("148", "trich_do", "dai_dien", "don", "gia_han", "gcn", "so_do", "thiet_ke")]
_ROWS_DOM = [_TEXT[k] for k in ("thiet_ke", "trich_do", "148", "so_do", "dai_dien", "don", "gia_han", "gcn")]


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _fe_find_row(rows: list[str], name: str, index: int) -> int | None:
    """Như findAttachmentRowByComponent của FE: dòng theo STT trước, không khớp tên mới dò dòng khớp đầu tiên."""
    if 1 <= index <= len(rows) and _fe_matches(rows[index - 1], name):
        return index
    return next((stt for stt, row in enumerate(rows, start=1) if _fe_matches(row, name)), None)


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_five_files_like_mapping():
    """Ảnh ánh xạ: Don → dòng 4; GCN → dòng 6; GP_BV (GPXD + bìa + bản vẽ) → dòng 1 và 7 đính chung; TK và
    NT → "+ Thêm giấy tờ" (Bản chính); các dòng cổng tick sẵn mà không có tệp được bỏ tick."""
    attachments, warnings, _ = planner.build_plan_items(
        _files(["Don.pdf", "GCN.pdf", "GP_BV.pdf", "TK.pdf",
                "NT.pdf"]), None,
        {0: ["don_bien_dong"], 1: ["gcn"], 2: ["giay_to_148_149", "so_do_nha"], 3: ["to_khai_thue"],
         4: ["chung_tu_nop_tien"]})
    rows = [(a["fileIndex"], a["componentIndex"], a["documentName"]) for a in attachments if a["target"] == "attp-row"]
    assert rows == [(2, 1, "GP_BV.pdf"),
                    (0, 4, "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất"),
                    (1, 6, "Giấy chứng nhận đã cấp"),
                    (2, 7, "GP_BV.pdf")]
    assert all(a["untickUnplannedRows"] is True and "loaiBan" not in a for a in attachments if a["target"] == "attp-row")
    added = [(a["fileIndex"], a["componentName"], a["loaiBan"]) for a in attachments if a["target"] != "attp-row"]
    assert added == [(3, "Tờ khai lệ phí trước bạ", "Bản chính"),
                     (4, "Giấy nộp tiền vào ngân sách nhà nước", "Bản chính")]
    assert all(a["fallbackComponentName"] == planner._ROWS[4] for a in attachments if a["target"] != "attp-row")
    assert len(warnings) == 1 and "dòng 1, dòng 7" in warnings[0]


def test_identity_goes_to_add_document_as_copy_and_bundled_identity_stays():
    attachments, _, _ = planner.build_plan_items(
        _files(["cccd.pdf", "don-cccd.pdf"]), None, {0: ["identity"], 1: ["don_bien_dong", "identity"]})
    assert [(a["fileIndex"], a.get("componentIndex") or a["componentName"]) for a in attachments] == [
        (1, 4), (0, "Căn cước công dân (bản sao)")]
    assert attachments[1]["loaiBan"] == "Bản sao"


def test_other_rows_and_unknown():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["td.pdf", "uq.pdf", "gh.pdf", "tk.pdf", "la.pdf"]), None,
        {0: ["manh_trich_do"], 1: ["authorization"], 2: ["van_ban_gia_han"], 3: ["ho_so_thiet_ke"], 4: ["other"]})
    assert [(a["fileIndex"], a["componentIndex"]) for a in attachments] == [(0, 2), (1, 3), (4, 4), (2, 5), (3, 8)]
    assert any("la.pdf" in w for w in warnings)
    assert any("Đơn đăng ký biến động" in w for w in warnings) and any("Giấy chứng nhận" in w for w in warnings)


def test_component_names_resolve_in_both_row_orders():
    for stt, name in planner._ROWS.items():
        assert _fe_find_row(_ROWS_ANH, name, stt) == stt, stt
        assert _ROWS_DOM[_fe_find_row(_ROWS_DOM, name, stt) - 1] == _ROWS_ANH[stt - 1], stt


def test_prompt_is_quang_tri():
    assert "Quảng Trị" in SYSTEM_PROMPT and "Khánh Hòa" not in SYSTEM_PROMPT


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — TÁCH
# --------------------------------------------------------------------------------------
def _pdf_data_url(pages: int) -> str:
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        return "data:application/pdf;base64," + base64.b64encode(doc.tobytes()).decode()


def test_dispatcher_picks_mode_from_split_setting(monkeypatch):
    calls = []

    async def fake_tach(files, options, session):
        calls.append("tach")
        return {}

    async def fake_khong_tach(files, options, session):
        calls.append("khong_tach")
        return {}

    monkeypatch.setattr(dispatcher.tach, "plan", fake_tach)
    monkeypatch.setattr(dispatcher.khong_tach, "plan", fake_khong_tach)
    for options in ({"splitDocuments": True}, {}, None, {"splitDocuments": "true"}):
        asyncio.run(attach.plan([], options))
    assert calls == ["tach", "khong_tach", "khong_tach", "khong_tach"]


def _split_fixtures(monkeypatch, pages: int, starts: list[tuple[int, str]], types: dict[int, list[str]]):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/{pages} ─────\nnội dung trang {n}" for n in range(1, pages + 1))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: starts}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents):
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(pages), role="ho_so")]


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    """PDF gộp 8 trang: Đơn (tr.1–2), GCN + trang bổ sung (tr.3–4), giấy phép xây dựng (tr.5–6), bản vẽ (tr.7–8)."""
    files = _split_fixtures(monkeypatch, 8, [(0, "Đơn"), (2, "Giấy chứng nhận"), (4, "Giấy phép"), (6, "Bản vẽ")],
                            {0: ["don_bien_dong"], 1: ["gcn"], 2: ["giay_to_148_149"], 3: ["so_do_nha"]})

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    placed = [(a["componentIndex"], a["sourceSegments"][0]["pageIndexes"]) for a in result["attachments"]]
    assert placed == [(1, [4, 5]), (4, [0, 1]), (6, [2, 3]), (7, [6, 7])]


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    files = _split_fixtures(monkeypatch, 4, [], {0: ["don_bien_dong", "gcn"]})

    async def broken_segment(pages_by_file):
        raise RuntimeError("LLM lỗi")

    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    assert [a["componentIndex"] for a in result["attachments"]] == [4, 6]
    assert any("Tách giấy tờ" in error for error in result["errors"])


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"quocGia": "Việt Nam", "tinh": "Khánh Hòa", "xa": "Phường Nam Nha Trang",
         "chiTietDuoiXa": "số 10 Đường Mẫu, tổ 1"}
_PARCEL = {"quocGia": "Việt Nam", "tinh": "Khánh Hòa", "xa": "Phường Nam Nha Trang",
           "chiTietDuoiXa": "12 Khu Tập thể Mẫu"}
# Hồ sơ mẫu của file mapping: người thứ nhất tự nộp, người thứ hai cùng đứng tên (CCCD mô phỏng có ngày sinh).
_FACTS = dict(
    ChuHoSo_HoTen="VŨ VĂN KHANG", ChuHoSo_NgaySinh="12/08/1956", ChuHoSo_SoDinhDanh="049056001111",
    ChuHoSo_NgayCap="01/04/2021", ChuHoSo_NoiCap="Cục Cảnh sát Quản lý hành chính về trật tự xã hội",
    ChuHoSo_NoiCuTru=_HOME, ChuHoSo_DienThoai="0912000222",
    VoChong_HoTen="ĐỖ THỊ LAN", VoChong_SoDinhDanh="054156002222",
    Don_NoiDungDeNghi="Bổ sung tài sản gắn liền với đất.",
    ThuaDat_SoThua="88", ThuaDat_SoTo="9", ThuaDat_DiaChi=_PARCEL,
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "VŨ VĂN KHANG"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "049056001111"
    assert values["data[identityDate]"] == values["data[ownerIdentityDate]"] == "01/04/2021"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "12/08/1956"
    assert values["data[gender]"] == values["data[ownerGender]"] == "Nam"
    assert values["data[phoneNumber]"] == values["data[ownerPhoneNumber]"] == "0912000222"
    assert values["data[province]"] == values["data[province1]"] == "Tỉnh Khánh Hòa"
    assert values["data[district]"] == values["data[district1]"] == "Phường Nam Nha Trang"
    assert values["data[address]"] == values["data[ownerAddress]"] == "Số 10 Đường Mẫu, tổ 1"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == "Bổ sung tài sản gắn liền với đất."
    assert (values["data[test1]"], values["data[test2]"]) == ("054156002222", "ĐỖ THỊ LAN")
    assert values["data[diaChiThuaDat]"] == "12 Khu Tập thể Mẫu, phường Nam Nha Trang, tỉnh Khánh Hòa"
    assert (values["data[test4]"], values["data[test5]"]) == ("9", "88")
    assert warnings == []


def test_missing_request_uses_default_by_case():
    facts = {key: value for key, value in _FACTS.items() if key != "Don_NoiDungDeNghi"}
    fields, warnings = mapper.enrich(_facts(**facts))
    assert _values(fields)["data[noidungyeucaugiaiquyet]"] == mapper.DEFAULT_REQUEST
    assert any("Nội dung biến động" in w for w in warnings)
    fields, _ = mapper.enrich(_facts(**facts), {"truongHop": "thay_doi"})
    assert _values(fields)["data[noidungyeucaugiaiquyet]"] == mapper.DEFAULT_REQUEST_THAY_DOI


def test_missing_phone_and_parcel_warn():
    facts = {key: value for key, value in _FACTS.items()
             if key not in {"ChuHoSo_DienThoai", "ThuaDat_SoThua", "ThuaDat_SoTo", "ThuaDat_DiaChi"}}
    _, warnings = mapper.enrich(_facts(**facts))
    assert any("số điện thoại" in w for w in warnings) and any("số tờ, số thửa" in w for w in warnings)


def test_schema_has_base_quang_tri_facts():
    assert {"ChuHoSo_GioiTinh", "VoChong_HoTen", "Don_NoiDungDeNghi", "ThuaDat_DiaChi"} <= ALLOWED


# --------------------------------------------------------------------------------------
# REGISTRY + NHẬN DIỆN + LINK KÊ KHAI + TRỢ LÝ
# --------------------------------------------------------------------------------------
def _detect(url: str, body: str) -> str:
    text = fold(body)
    best, best_score = "", 0
    for procedure in PROCEDURES:
        detect = procedure.get("detect") or {}
        if not detect.get("textPriority"):
            continue
        if detect.get("urlScope") and not any(scope.lower() in url for scope in detect["urlScope"]):
            continue
        phrases = [fold(phrase) for phrase in detect.get("textIncludes") or []]
        if phrases and all(phrase in text for phrase in phrases) and sum(map(len, phrases)) > best_score:
            best, best_score = procedure["key"], sum(map(len, phrases))
    return best


def test_detect_by_province_domain():
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect("https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc", title) == _KEY
    assert _detect("https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc", title) == (
        "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-khanh-hoa")


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_quang_tri.")
    assert get_attach_pipeline(_KEY).__module__.startswith(
        "app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_quang_tri.attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.013995" and link["label"] == procedure["label"]
    assert link["provinceOnlyAgency"] is True and "selectSo" not in link


def test_tro_ly_chi_tai_khoan_quang_tri_ten_day_du():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.013995"
    assert procedure["agencyProvinceOnly"] is True and procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["caseOptions"][0]["options"] == {"truongHop": "thay_doi"}
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.display_label(procedure, "quangtri") == procedure["label"]
    assert handfree.display_label(procedure, "khanhhoa") == procedure["shortLabel"]
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
