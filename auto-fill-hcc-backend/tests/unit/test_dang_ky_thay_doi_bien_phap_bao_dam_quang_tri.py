import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_quang_tri import attach
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_quang_tri.attach import planner as dispatcher
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_quang_tri.process import mapper
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    FIELDS,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-thay-doi-bien-phap-bao-dam-quang-tri"
_MODULE = "app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_quang_tri"
_ND99 = "Nghị định số 99/2022/NĐ-CP"
_SCAN = ("(Hình thức nộp: Bản chụp (bản scan) và người nộp mang bản gốc đến nộp trực tiếp Bộ phận một cửa xác nhận hồ sơ đủ "
         "điều kiện để tiếp nhận hoặc gửi qua dịch vụ bưu chính công ích)")
_COPY = "(01 bản chính hoặc 01 bản sao có chứng thực hoặc 01 bản sao kèm bản chính để đối chiếu)"

# Cột "Tên giấy tờ" của 12 dòng trên cổng Quảng Trị (2 ảnh ánh xạ đính kèm).
_ROWS = [
    "Giấy chứng nhận đã cấp: Hình thức nộp: Bản chụp (bản scan) và người nộp mang bản gốc đến nộp trực tiếp Bộ phận một "
    "cửa xác nhận hồ sơ đủ điều kiện để tiếp nhận hoặc gửi qua dịch vụ bưu chính công ích.",
    "Phiếu yêu cầu yêu cầu đăng ký thay đổi nội dung biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất "
    f"theo Mẫu số 02a ban hành kèm theo Nghị định 99/2022/NĐ-CP): {_SCAN}.",
    f"Trường hợp đăng ký thay đổi quy định tại điểm b khoản 1 Điều 18 {_ND99} thì ngoài giấy tờ quy định tại khoản 1 Điều "
    f"32 {_ND99}, hồ sơ đăng ký còn có thêm Giấy chứng nhận đối với quyền sử dụng đất hoặc Giấy chứng nhận quyền sở hữu nhà "
    "ở, công trình xây dựng, tài sản khác gắn liền với đất trong trường hợp tài sản này đã được cấp Giấy chứng nhận.",
    "Văn bản chuyển giao quyền đòi nợ, chuyển giao nghĩa vụ trong trường hợp đăng ký thay đổi do chuyển giao quyền đòi nợ, "
    f"chuyển giao nghĩa vụ {_SCAN};",
    "Văn bản khác chứng minh có căn cứ đăng ký thay đổi đối với trường hợp không thuộc điểm a và điểm b khoản 2 Điều 32 "
    f"{_ND99} {_SCAN}.",
    "Văn bản sửa đổi, bổ sung hợp đồng bảo đảm trong trường hợp đăng ký thay đổi theo thỏa thuận trong văn bản này "
    f"{_SCAN};",
    "(i) Trường hợp thực hiện thông qua người đại diện thì văn bản có nội dung về đại diện là tài liệu phải có trong hồ sơ "
    f"đăng ký, hồ sơ cung cấp thông tin {_COPY}, trừ trường hợp thực hiện việc đăng ký trực tuyến của người đại diện quy "
    f"định tại khoản 2 Điều 24 {_ND99} (khoản 7 Điều 8 {_ND99}, khoản 4 Điều 24 {_ND99}).",
    "(ii) Trường hợp chi nhánh của pháp nhân, chi nhánh hoặc phòng giao dịch của pháp nhân là tổ chức tín dụng (sau đây gọi "
    "là chi nhánh của pháp nhân) được pháp nhân giao nhiệm vụ thực hiện chức năng của pháp nhân về yêu cầu đăng ký, về yêu "
    "cầu cung cấp thông tin thì văn bản có nội dung về việc pháp nhân giao nhiệm vụ cho chi nhánh thực hiện chức năng của "
    f"pháp nhân trong yêu cầu đăng ký, yêu cầu cung cấp thông tin là tài liệu phải có trong hồ sơ đăng ký {_COPY} (khoản 8 "
    f"Điều 8 {_ND99}).",
    "(iii) Trường hợp được miễn nghĩa vụ nộp phí, thanh toán giá dịch vụ, nghĩa vụ thanh toán khác (quy định tại điểm đ "
    f"khoản 1 Điều 9 {_ND99}) thì người yêu cầu đăng ký có quyền lựa chọn cung cấp một trong giấy tờ, tài liệu sau đây vào "
    "trong hồ sơ đăng ký: Hợp đồng bảo đảm hoặc hợp đồng tín dụng hoặc văn bản khác có thông tin về việc thuộc đối tượng "
    f"được miễn nghĩa vụ thanh toán phí {_COPY}.",
    "(iv) Trường hợp bên bảo đảm hoặc bên nhận bảo đảm gồm nhiều người thì phải có đầy đủ chữ ký, con dấu (nếu có) của các "
    "chủ thể này, trừ trường hợp có văn bản thể hiện nội dung về việc một, một số bên bảo đảm hoặc bên nhận bảo đảm có "
    f"quyền đại diện cho những người còn lại (khoản 4 Điều 12 {_ND99}).",
    "(v) Trường hợp Công ty quản lý tài sản của các tổ chức tín dụng Việt Nam hoặc chủ thể khác trở thành bên nhận bảo đảm "
    "mới mà thuộc diện không phải đăng ký thay đổi bên nhận bảo đảm quy định tại điểm a khoản 1 Điều 18 Nghị định số "
    "99/2022/NĐ-CP là người yêu cầu đăng ký thì văn bản có căn cứ hoặc có nội dung về xác định bên nhận bảo đảm mới là tài "
    f"liệu phải có trong hồ sơ đăng ký {_COPY} (khoản 6 Điều 12 {_ND99}).",
    f"(vi) Trường hợp thay đổi bên nhận bảo đảm quy định tại điểm a khoản 1 và khoản 2 Điều 18 {_ND99} liên quan đến nhiều "
    "biện pháp bảo đảm đã được đăng ký mà có cùng một bên nhận bảo đảm thì người yêu cầu đăng ký nộp 01 bộ hồ sơ đăng ký "
    "thay đổi và 01 Danh mục văn bản được kê khai theo Mẫu số 01đ hoặc Mẫu số 02đ tại Phụ lục tương ứng với biện pháp bảo "
    f"đảm được đăng ký thay đổi (khoản 3 Điều 18 {_ND99}).",
]

# Hồ sơ mẫu (2 ảnh ánh xạ): 6 tệp, mỗi tệp một giấy (riêng qd.pdf gộp QĐ 1919 + QĐ 322 cùng loại).
_SAMPLE = ["so do.pdf", "phieu yc thay doi.pdf", "qd.pdf", "uy quyen.pdf",
           "cccd chu ho so.pdf", "cccd.pdf"]
_SAMPLE_TYPES = {0: ["gcn"], 1: ["phieu_yeu_cau"], 2: ["can_cu_khac"], 3: ["dai_dien"], 4: ["identity"],
                 5: ["identity"]}


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _fe_row(component_index: int, name: str) -> int:
    """Mô phỏng findAttachmentRowByComponent: thử rows[componentIndex - 1] trước, không khớp thì dòng khớp tên đầu tiên."""
    if _fe_matches(_ROWS[component_index - 1], name):
        return component_index
    return next(i for i, row in enumerate(_ROWS, start=1) if _fe_matches(row, name))


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_like_mapping_images():
    """Ảnh ánh xạ: sổ → dòng 1 (Bản chính), Phiếu 02a → dòng 2 (1 Bản chính), QĐ 1919 + QĐ 322 → dòng 5, giấy ủy quyền và
    2 CCCD đính CHUNG dòng 7 (Bản sao); dòng 3, 4, 6, 8–12 không tệp → FE bỏ tích."""
    attachments, warnings, _ = planner.build_plan_items(_files(_SAMPLE), None, _SAMPLE_TYPES)
    assert [(a["fileIndex"], a["componentIndex"], a["loaiBan"]) for a in attachments] == [
        (0, 1, "Bản chính"), (1, 2, "Bản chính"), (2, 5, "Bản sao"), (3, 7, "Bản sao"), (4, 7, "Bản sao"),
        (5, 7, "Bản sao")]
    assert all(a["target"] == "attp-row" and a["untickUnplannedRows"] for a in attachments)
    assert [a["documentName"] for a in attachments if a["componentIndex"] == 7] == [
        "Văn bản về việc đại diện", "Căn cước công dân", "Căn cước công dân 2"]
    assert warnings == []


def test_each_document_type_goes_to_its_row():
    types = ["gcn", "phieu_yeu_cau", "chuyen_giao", "can_cu_khac", "hd_sua_doi", "dai_dien", "giao_nhiem_vu", "mien_phi",
             "nhieu_chu_the", "ben_nhan_moi", "danh_muc"]
    attachments, warnings, _ = planner.build_plan_items(
        _files([f"f{i}.pdf" for i in range(len(types))]), None, {i: [t] for i, t in enumerate(types)})
    assert [a["componentIndex"] for a in attachments] == [1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 12]
    assert 3 not in {a["componentIndex"] for a in attachments}  # điểm b khoản 1 Điều 18: không tự đính
    assert warnings == []


def test_cccd_without_representation_goes_to_add_document():
    attachments, _, _ = planner.build_plan_items(_files(["so.pdf", "phieu.pdf", "cccd.pdf"]), None,
                                                 {0: ["gcn"], 1: ["phieu_yeu_cau"], 2: ["identity"]})
    cccd = attachments[-1]
    assert (cccd["target"], cccd["componentName"], cccd["loaiBan"]) == ("add-document-dialog", "Căn cước công dân",
                                                                        "Bản sao")
    assert cccd["fallbackComponentName"] == planner._ROWS[2]


def test_bundled_file_and_extra_documents():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["ho-so.pdf", "hd-the-chap.pdf", "la.pdf"]), None,
        {0: ["phieu_yeu_cau", "gcn", "dai_dien", "identity"], 1: ["hop_dong_the_chap"], 2: ["other"]})
    assert [(a.get("componentIndex") or a["componentName"], a["documentName"]) for a in attachments] == [
        (1, "ho-so.pdf"), (2, "ho-so.pdf"), (7, "ho-so.pdf"), ("Hợp đồng thế chấp", "Hợp đồng thế chấp"),
        ("Giấy tờ khác", "la")]
    assert any("gộp nhiều giấy tờ" in w and "dòng 1, dòng 2, dòng 7" in w for w in warnings)
    assert any("la.pdf" in w and "Chưa nhận diện" in w for w in warnings)
    assert any("văn bản làm căn cứ thay đổi" in w for w in warnings)


def test_missing_gcn_and_phieu_warn():
    _, warnings, _ = planner.build_plan_items(_files(["cccd.pdf"]), None, {0: ["identity"]})
    assert any("Giấy chứng nhận đã cấp (dòng 1)" in w for w in warnings)
    assert any("Mẫu số 02a (dòng 2)" in w for w in warnings)


def test_component_names_resolve_to_their_own_row_on_fe():
    assert len(planner._ROWS) == len(_ROWS) == 12
    for stt, name in planner._ROWS.items():
        assert _fe_row(stt, name) == stt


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


# Giấy cắt theo thứ tự trang của bản scan gộp 16 trang: sổ (2), Phiếu (2), QĐ 1919 (4), QĐ 322 (2), giấy ủy quyền (kèm
# trang trắng, 2), CCCD chủ hồ sơ (2), CCCD người được ủy quyền (2).
_SPLIT_TYPES = [["gcn"], ["phieu_yeu_cau"], ["can_cu_khac"], ["can_cu_khac"], ["dai_dien"], ["identity"], ["identity"]]


def _patch_split(monkeypatch, segment):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/16 ─────\nnội dung trang {n}" for n in range(1, 17))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        if len(documents) == 1:  # tệp gốc (chia giấy hỏng) gộp cả
            return {0: ["gcn", "phieu_yeu_cau", "can_cu_khac", "dai_dien", "identity"]}
        return {item["index"]: _SPLIT_TYPES[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(16), role="ho_so")]


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    async def fake_segment(pages_by_file):
        return {0: [(0, "Giấy chứng nhận N 455087"), (2, "Phiếu yêu cầu Mẫu 02a"), (4, "Quyết định số 1919"),
                    (8, "Quyết định số 322"), (10, "Giấy ủy quyền"), (12, "CCCD ĐẶNG VĂN LỘC"),
                    (14, "CCCD ĐẶNG VĂN HẢI")]}

    files = _patch_split(monkeypatch, fake_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    rows = [(a["componentIndex"], a["sourceSegments"][0]["pageIndexes"]) for a in result["attachments"]]
    assert rows == [(1, [0, 1]), (2, [2, 3]), (5, [4, 5, 6, 7]), (5, [8, 9]), (7, [10, 11]), (7, [12, 13]),
                    (7, [14, 15])]
    pages = sorted(p for a in result["attachments"] for seg in a["sourceSegments"] for p in seg["pageIndexes"])
    assert pages == list(range(16))


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    async def broken_segment(pages_by_file):
        raise RuntimeError("LLM hỏng")

    files = _patch_split(monkeypatch, broken_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [a["componentIndex"] for a in result["attachments"]] == [1, 2, 5, 7]
    assert all("sourceSegments" not in a for a in result["attachments"])
    assert any("Tách giấy tờ" in e for e in result["errors"])


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Bắc Ninh", "xa": "Lạc Vệ", "chiTietDuoiXa": "Thôn Đông Sơn"}
_CUC = "CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI"
_CU = "NGÂN HÀNG NÔNG NGHIỆP VÀ PHÁT TRIỂN NÔNG THÔN VIỆT NAM – CHI NHÁNH THÀNH PHỐ BẮC NINH – PHÒNG GIAO DỊCH CHỢ VÀ"
_MOI = "NGÂN HÀNG NÔNG NGHIỆP VÀ PHÁT TRIỂN NÔNG THÔN VIỆT NAM – CHI NHÁNH KINH BẮC BẮC NINH – PHÒNG GIAO DỊCH CHỢ VÀ"
_FACTS = dict(
    ChuHoSo_HoTen="ĐẶNG VĂN LỘC", ChuHoSo_SoDinhDanh="027060001234", ChuHoSo_NgaySinh="01/06/1960",
    ChuHoSo_GioiTinh="Nam", ChuHoSo_NgayCap="01/05/2021", ChuHoSo_NoiCap=_CUC, ChuHoSo_NoiCuTru=_HOME,
    NguoiNop_HoTen="ĐẶNG VĂN HẢI", NguoiNop_SoDinhDanh="027084005678", NguoiNop_NgaySinh="01/04/1984",
    NguoiNop_GioiTinh="Nam", NguoiNop_NgayCap="01/04/2024", NguoiNop_NoiCap=_CUC, NguoiNop_NoiCuTru=_HOME,
    HopDong_BaoDam="Hợp đồng số 012 ngày 01/04/2006.", ThayDoi_CanCu="Quyết định số 1919/QĐ-NHNo-TCNS ngày 27/06/2025",
    ThayDoi_Muc="tên bên nhận thế chấp", ThayDoi_Truoc=_CU + ".", ThayDoi_Sau=_MOI + ".",
    NguoiYeuCau_Ten=_MOI + ".", NguoiYeuCau_DienThoai="02223830947",
    UyQuyen_NoiDung="ủy quyền đi xóa biện pháp đảm bảo bằng quyền sử dụng đất",
    ThuaDat_SoTo="7P", ThuaDat_SoThua="25", ThuaDat_DiaChi="Thôn Đông Sơn - Xã Lạc Vệ, Huyện Tiên Sơn, Tỉnh Bắc Ninh",
)
_NOI_DUNG = (
    "Đăng ký thay đổi nội dung biện pháp bảo đảm bằng quyền sử dụng đất (thửa đất số 25, tờ bản đồ số 7P, tại Thôn Đông "
    "Sơn - Xã Lạc Vệ, Huyện Tiên Sơn, Tỉnh Bắc Ninh; Hợp đồng số 012 ngày 01/04/2006): thay đổi tên bên nhận thế chấp từ "
    f"{_CU} thành {_MOI} theo Quyết định số 1919/QĐ-NHNo-TCNS ngày 27/06/2025"
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def _cleared(fields: list[dict]) -> set[str]:
    return {item["name"] for item in fields if item.get("clear")}


def test_sample_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    # Phần I — bên được ủy quyền Đặng Văn Hải (ngày cấp theo CCCD 01/04/2024, không theo giấy ủy quyền).
    assert values["data[fullname]"] == "ĐẶNG VĂN HẢI" and values["data[identityNumber]"] == "027084005678"
    assert values["data[identityDate]"] == "01/04/2024" and values["data[birthday]"] == "01/04/1984"
    assert values["data[identityAgency]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert values["data[gender]"] == "Nam" and values["data[address]"] == "Thôn Đông Sơn"
    assert values["data[province]"].endswith("Bắc Ninh") and values["data[district]"] == "Xã Tân Chi"
    # Phần II — bên bảo đảm Đặng Văn Lộc.
    assert values["data[isOwnerDossier]"] is False and "data[isCheckPostOfficerQBH]" not in values
    assert values["data[ownerFullname]"] == "ĐẶNG VĂN LỘC" and values["data[ownerIdentityNumber]"] == "027060001234"
    assert values["data[ownerIdentityDate]"] == "01/05/2021" and values["data[ownerBirthday]"] == "01/06/1960"
    assert values["data[ownerGender]"] == "Nam" and values["data[ownerAddress]"] == "Thôn Đông Sơn"
    assert values["data[district1]"] == "Xã Tân Chi"
    # Điện thoại: không ai có số riêng; số trên Phiếu là của ngân hàng → trống, ô bắt buộc tô đỏ.
    assert {"data[phoneNumber]", "data[ownerPhoneNumber]", "data[email]", "data[ownerEmail]"} <= _cleared(fields)
    assert "data[phoneNumber]" in {item["name"] for item in fields if item.get("markEmpty")}
    # Phần III, IV.
    assert values["data[noidungyeucaugiaiquyet]"] == _NOI_DUNG
    assert values["data[diaChiThuaDat]"] == "Thôn Đông Sơn - Xã Lạc Vệ, Huyện Tiên Sơn, Tỉnh Bắc Ninh"
    assert (values["data[test4]"], values["data[test5]"]) == ("7P", "25")
    assert "data[test1]" not in values and "data[test2]" not in values
    assert any("số điện thoại của người nộp" in w and "của ngân hàng" in w for w in warnings)
    assert any("XÓA biện pháp bảo đảm" in w for w in warnings)
    assert any("phòng giao dịch" in w and "dòng 8" in w for w in warnings)
    assert not any("số tờ, số thửa" in w or "Phiếu yêu cầu Mẫu 02a mục 3" in w for w in warnings)


def test_bank_phone_never_used_for_people():
    fields, _ = mapper.enrich(_facts(**_FACTS, ChuHoSo_DienThoai="02223 830947", NguoiNop_DienThoai="02223.830947"))
    values = _values(fields)
    assert "data[phoneNumber]" not in values and "data[ownerPhoneNumber]" not in values


def test_self_submit_ticks_both_boxes_and_keeps_own_phone():
    facts = {key: value for key, value in _FACTS.items() if not key.startswith("NguoiNop_")}
    fields, warnings = mapper.enrich(_facts(**facts, ChuHoSo_DienThoai="0912 345 678"))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "ĐẶNG VĂN LỘC"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[phoneNumber]"] == values["data[ownerPhoneNumber]"] == "0912345678"
    assert not any("số điện thoại" in w for w in warnings)


def test_free_text_change_and_handwritten_name():
    facts = {key: value for key, value in _FACTS.items() if not key.startswith("ThayDoi_")}
    fields, _ = mapper.enrich(_facts(**dict(facts, ChuHoSo_HoTen="Đặng văn Lộc",
                                            ThayDoi_NoiDung="Bổ sung tài sản bảo đảm là nhà ở cấp 4 trên thửa đất")))
    values = _values(fields)
    assert values["data[ownerFullname]"] == "Đặng Văn Lộc"
    assert values["data[noidungyeucaugiaiquyet]"].endswith(
        "01/04/2006): bổ sung tài sản bảo đảm là nhà ở cấp 4 trên thửa đất")


def test_missing_change_and_parcel_warn():
    facts = {key: _FACTS[key] for key in ("ChuHoSo_HoTen", "ChuHoSo_SoDinhDanh", "ChuHoSo_NoiCuTru")}
    fields, warnings = mapper.enrich(_facts(**facts))
    assert "data[noidungyeucaugiaiquyet]" not in _values(fields)
    assert any("Phiếu yêu cầu Mẫu 02a mục 3" in w for w in warnings)
    assert any("số tờ, số thửa" in w for w in warnings)
    assert not any("XÓA" in w or "dòng 8" in w for w in warnings)


def test_schema_fields():
    assert {"HopDong_BaoDam", "ThayDoi_CanCu", "ThayDoi_Muc", "ThayDoi_Truoc", "ThayDoi_Sau", "ThayDoi_NoiDung",
            "NguoiYeuCau_Ten", "NguoiYeuCau_DienThoai", "UyQuyen_NoiDung", "ThuaDat_SoTo"} <= ALLOWED
    descs = {field["name"]: field["desc"] for field in FIELDS}
    assert "01/04/2024" in descs["NguoiNop_NgayCap"] and "'7P'" in descs["ThuaDat_SoTo"]
    assert "ngân hàng" in descs["ChuHoSo_DienThoai"]
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-input"
    assert COMPACT_COMP_BY_NAME["NguoiNop_NoiCuTru"] == "x-select-area"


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


def test_detect_by_province_domain_and_not_steal_other_bpbd():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    tail = " bằng quyền sử dụng đất, tài sản gắn liền với đất"
    page = "Đăng ký thay đổi biện pháp bảo đảm" + tail + " " + " ".join(_ROWS)
    assert _detect(url, page) == _KEY
    assert _detect(url, "Đăng ký biện pháp bảo đảm" + tail) == "dang-ky-bien-phap-bao-dam-quang-tri"
    assert _detect(url, "Xóa đăng ký biện pháp bảo đảm" + tail) == "xoa-dang-ky-bien-phap-bao-dam-quang-tri"
    assert _detect("https://dichvucong.khanhhoa.gov.vn/x", "Đăng ký thay đổi biện pháp bảo đảm" + tail) != _KEY


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.011442" and link["label"] == procedure["label"]
    assert link["provinceOnlyAgency"] is True and "selectSo" not in link


def test_tro_ly_chi_tai_khoan_quang_tri_chon_tinh():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.011442"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "bacninh")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert _KEY in handfree._TEN_DAY_DU_THEO_TINH["quangtri"]
    assert handfree.display_label(procedure, "quangtri") == procedure["label"]
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
