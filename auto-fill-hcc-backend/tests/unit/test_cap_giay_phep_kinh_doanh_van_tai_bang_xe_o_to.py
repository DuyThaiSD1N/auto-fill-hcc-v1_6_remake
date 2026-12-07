import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines._shared import fold
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach import planner as split_engine
from app.pipelines.cap_giay_phep_kinh_doanh_van_tai_bang_xe_o_to import attach
from app.pipelines.cap_giay_phep_kinh_doanh_van_tai_bang_xe_o_to.attach import planner as dispatcher
from app.pipelines.cap_giay_phep_kinh_doanh_van_tai_bang_xe_o_to.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_giay_phep_kinh_doanh_van_tai_bang_xe_o_to.process import mapper, runner
from app.pipelines.cap_giay_phep_kinh_doanh_van_tai_bang_xe_o_to.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "cap-giay-phep-kinh-doanh-van-tai-bang-xe-o-to"
_DV = "data[T_DonViKinhDoanh]"

# Cột "Tên giấy tờ" của 4 dòng trên cổng (ảnh ánh xạ).
_ROWS = [
    "Giấy đề nghị cấp Giấy phép kinh doanh theo mẫu quy định, (Click chuột vào đây để mở Biểu mẫu giấy tờ)",
    "Bản sao hoặc bản sao có chứng thực hoặc bản sao điện tử được chứng thực từ bản chính hoặc bản sao điện tử từ sổ gốc "
    "hoặc bản chính Quyết định thành lập và quy định chức năng, nhiệm vụ bộ phận quản lý an toàn của đơn vị kinh doanh "
    "vận tải bằng xe ô tô, bằng xe bốn bánh có gắn động cơ",
    "Bản sao hoặc bản sao có chứng thực hoặc bản sao điện tử được chứng thực từ bản chính hoặc bản sao điện tử từ sổ gốc "
    "văn bằng, chứng chỉ của người trực tiếp điều hành hoạt động vận tải",
    "Bản sao hoặc bản sao có chứng thực hoặc bản sao điện tử được chứng thực từ bản chính hoặc bản sao điện tử từ sổ gốc "
    "hoặc bản chính Quyết định giao nhiệm vụ đối với người điều hành vận tải",
]


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _fe_find_row(name: str, index: int) -> int | None:
    if 1 <= index <= len(_ROWS) and _fe_matches(_ROWS[index - 1], name):
        return index
    return next((stt for stt, row in enumerate(_ROWS, start=1) if _fe_matches(row, name)), None)


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
_SAMPLE = ["01a_Giay_de_nghi.pdf", "01b_Giay_de_nghi_mau_HKD.pdf", "03_QD_thanh_lap.pdf", "04_QD_giao_nhiem_vu.pdf",
           "00_Bo_ho_so.pdf"]
_SAMPLE_TYPES = {0: ["giay_de_nghi"], 1: ["giay_de_nghi"], 2: ["qd_bo_phan_an_toan"], 3: ["qd_giao_nhiem_vu"],
                 4: ["danh_muc", "giay_de_nghi", "qd_bo_phan_an_toan", "qd_giao_nhiem_vu"]}


def test_sample_like_mapping():
    """Ảnh ánh xạ: dòng 1 = 01a + tệp gộp 00_Bo_ho_so (không tách); 01b (mẫu hộ kinh doanh) vẫn đính dòng 1 sau bản mẫu
    Phụ lục I (không bỏ tệp); dòng 2 = 03,
    dòng 4 = 04; dòng 3 chưa có văn bằng → nhắc bổ sung. Tệp gộp không đính lặp vào dòng 2 / 4 đã có tệp riêng."""
    attachments, warnings, _ = planner.build_plan_items(_files(_SAMPLE), None, _SAMPLE_TYPES, {0, 4})
    placed = [(a["fileIndex"], a["componentIndex"], a["documentName"]) for a in attachments]
    assert placed == [
        (0, 1, "Giấy đề nghị cấp phép kinh doanh vận tải"),
        (4, 1, "00 Bo ho so"),
        (1, 1, "Giấy đề nghị cấp phép kinh doanh vận tải 2"),
        (2, 2, "Quyết định thành lập bộ phận quản lý an toàn"),
        (3, 4, "Quyết định giao nhiệm vụ người điều hành"),
    ]
    assert not any("loaiBan" in a for a in attachments)
    assert not any("01b_Giay_de_nghi_mau_HKD.pdf" in w for w in warnings)
    assert any("dòng 3" in w and "văn bằng" in w for w in warnings)
    assert not any("bắt buộc" in w for w in warnings)


def test_moi_muc_gui_co_bo_tick_dong_khong_co_tep():
    """Cổng tick sẵn cả 4 dòng; hồ sơ thiếu văn bằng thì dòng 3 không có tệp mà vẫn tick → mọi mục gửi
    untickUnplannedRows để FE bỏ tick hết rồi tick lại dòng có tệp (dòng 3 để trống không tick)."""
    attachments, _, _ = planner.build_plan_items(_files(_SAMPLE), None, _SAMPLE_TYPES, {0, 4})
    assert 3 not in {a["componentIndex"] for a in attachments}
    assert attachments and all(a["target"] == "attp-row" and a["untickUnplannedRows"] is True for a in attachments)

    dumped = AttachmentPlanResp.model_validate({"attachments": attachments}).model_dump(mode="json")
    assert all(a["untickUnplannedRows"] is True for a in dumped["attachments"])


def test_bundle_alone_covers_its_rows():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["bo.pdf"]), None, {0: ["danh_muc", "giay_de_nghi", "qd_bo_phan_an_toan", "van_bang", "qd_giao_nhiem_vu"]})
    assert [a["componentIndex"] for a in attachments] == [1, 2, 3, 4]
    assert all(a["documentName"] == "bo" for a in attachments)
    assert any("gộp nhiều giấy tờ" in w for w in warnings)


def test_two_forms_without_phu_luc_flag_keep_both():
    attachments, _, _ = planner.build_plan_items(_files(["a.pdf", "b.pdf"]), None,
                                                 {0: ["giay_de_nghi"], 1: ["giay_de_nghi"]})
    assert [(a["fileIndex"], a["componentIndex"]) for a in attachments] == [(0, 1), (1, 1)]


def test_extras_unknown_and_missing():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["cccd.pdf", "la.pdf", "dm.pdf", "vb.pdf"]), None,
        {0: ["identity"], 1: ["other"], 2: ["danh_muc"], 3: ["van_bang"]})
    assert [(a["fileIndex"], a["componentIndex"], a["documentName"]) for a in attachments] == [
        (0, 1, "Căn cước công dân"), (1, 1, "la"), (2, 1, "Danh mục thành phần hồ sơ"),
        (3, 3, "Văn bằng, chứng chỉ người điều hành vận tải")]
    assert any("cccd.pdf" in w and "không có dòng riêng" in w for w in warnings)
    assert any("la.pdf" in w for w in warnings) and not any("dm.pdf" in w for w in warnings)
    assert sum("bắt buộc" in w for w in warnings) == 3


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, (name, _) in planner._ROWS.items():
        assert _fe_find_row(name, stt) == stt, stt


def test_llm_phu_luc_flag_only_when_true(monkeypatch):
    async def fake_chat(messages, **kwargs):
        return ('{"documents":[{"index":0,"docTypes":["giay_de_nghi"],"mauPhuLucI":true},'
                '{"index":1,"docTypes":["giay_de_nghi"],"mauPhuLucI":"true"}]}')

    monkeypatch.setattr(planner.client, "chat", fake_chat)
    types, flags = asyncio.run(planner._classify_with_llm([{"index": 0, "text": "a"}, {"index": 1, "text": "b"}]))
    assert types == {0: ["giay_de_nghi"], 1: ["giay_de_nghi"]} and flags == {0}


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — TÁCH
# --------------------------------------------------------------------------------------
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


def _pdf_data_url(pages: int) -> str:
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        return "data:application/pdf;base64," + base64.b64encode(doc.tobytes()).decode()


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    """Tệp gộp 7 trang: danh mục (tr.1), Giấy đề nghị (tr.2–3), bìa văn bằng (tr.4), QĐ thành lập (tr.5–6), QĐ giao
    nhiệm vụ (tr.7) → mỗi giấy vào đúng dòng, không sót trang."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/7 ─────\nnội dung trang {n}" for n in range(1, 8))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_chia_giay(pages_by_file, system_prompt):
        return [{"fileIndex": 0, "pages": [1], "docType": "giay_to", "documentName": "Danh mục"},
                {"fileIndex": 0, "pages": [2, 3], "docType": "giay_to", "documentName": "Giấy đề nghị"},
                {"fileIndex": 0, "pages": [4], "docType": "giay_to", "documentName": "Bìa văn bằng"},
                {"fileIndex": 0, "pages": [5, 6], "docType": "giay_to", "documentName": "QĐ thành lập"},
                {"fileIndex": 0, "pages": [7], "docType": "giay_to", "documentName": "QĐ giao nhiệm vụ"}]

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    types = [["danh_muc"], ["giay_de_nghi"], ["danh_muc"], ["qd_bo_phan_an_toan"], ["qd_giao_nhiem_vu"]]

    async def fake_classify(documents, *_args):
        return {item["index"]: types[item["index"]] for item in documents}, set()

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(split_engine, "chia_giay", fake_chia_giay)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="00_Bo_ho_so.pdf", type="application/pdf", dataUrl=_pdf_data_url(7), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    rows = sorted((a["componentIndex"], tuple(seg["pageIndexes"] or [])) for a in result["attachments"]
                  for seg in a.get("sourceSegments") or [])
    assert [row for row, _ in rows] == [1, 1, 1, 2, 4]
    assert sorted(p for _, pages in rows for p in pages) == list(range(7))


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_AREA = {"quocGia": "Việt Nam", "tinh": "Lào Cai", "xa": "Phường Cam Đường", "chiTietDuoiXa": "Tổ 12"}
# Hồ sơ mẫu của file mapping (dữ liệu mô phỏng): chủ hộ tự nộp, đồng thời là người điều hành và người đại diện.
_FACTS = dict(
    DaiDien_HoTen="HOÀNG VĂN MINH", DaiDien_NgaySinh="15/03/1985", DaiDien_SoDinhDanh="010085003847",
    DaiDien_NgayCap="10/05/2023", DaiDien_NoiCap="Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    DaiDien_DiaChi=_AREA,
    DonVi_Ten="HỘ KINH DOANH VẬN TẢI HOÀNG MINH", DonVi_MaSoThue="5300987654", DonVi_TenQuocTe="Không",
    DonVi_DiaChi=_AREA, DonVi_DienThoai="0912 345 678", DonVi_Fax="không",
    GCNDK_SoGiay="5300987654", GCNDK_CoQuanCap="Phòng Kinh tế, Hạ tầng và Đô thị - UBND phường Cam Đường",
    GCNDK_NgayCap="15/10/2026",
    DieuHanh=[{"hoTen": "HOÀNG VĂN MINH", "ngaySinh": "15/03/1985", "soDinhDanh": "010085003847",
               "trinhDo": "tốt nghiệp trung học phổ thông", "chuyenMon": "Không", "ngayBatDau": "20/11/2026"}],
    DeNghi_SoVanBan="01/GĐN", DeNghi_DiaDanh="Lào Cai", DeNghi_NgayLap="01/12/2026",
    DeNghi_KinhGui="Sở Xây dựng tỉnh Lào Cai", DeNghi_LoaiHinh="Kinh doanh vận tải hàng hóa bằng xe ô tô",
    DeNghi_LoaiDeNghi="cap_moi",
)
_CTX_SELF = {"formContext": {"applicantFullname": "HOÀNG VĂN MINH", "applicantIdentityNumber": "010085003847"}}
_CTX_OTHER = {"formContext": {"applicantFullname": "NGUYỄN VĂN AN", "applicantIdentityNumber": "001099000001"}}


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _by_name(fields: list[dict]) -> dict:
    return {item["name"]: item for item in fields}


def test_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS), _CTX_SELF)
    items = _by_name(fields)
    v = {name: item["value"] for name, item in items.items()}
    assert fields[0]["name"] == "data[chonDoiTuong]" and v["data[chonDoiTuong]"] == "Tổ chức"
    assert (v["data[fullname]"], v["data[identityNumber]"], v["data[birthday]"]) == (
        "HOÀNG VĂN MINH", "010085003847", "15/03/1985")
    assert v["data[gender]"] == "Nam" and v["data[identityDate]"] == "10/05/2023"
    assert v["data[identityAgency]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert v["data[phoneNumber]"] == "0912345678" and v["data[nation]"] == "Việt Nam"
    assert (v["data[province]"], v["data[district]"], v["data[address]"]) == ("Tỉnh Lào Cai", "Phường Cam Đường", "Tổ 12")
    assert v["data[tenHoSo]"] == "Đề nghị cấp mới Giấy phép kinh doanh vận tải hàng hóa bằng xe ô tô"
    assert (v["data[organization]"], v["data[taxCode]"], v["data[organizationPhoneNumber]"]) == (
        "HỘ KINH DOANH VẬN TẢI HOÀNG MINH", "5300987654", "0912345678")
    assert (v["data[province1]"], v["data[district1]"], v["data[address1]"]) == ("Tỉnh Lào Cai", "Phường Cam Đường", "Tổ 12")
    assert (v["data[SoVanBan]"], v["data[TinhThanh]"], v["data[DT]"]) == ("01/GĐN", "Tỉnh Lào Cai", "01/12/2026")
    assert v["data[T_CoQuan]"] == "Lào Cai"
    assert v[f"{_DV}[LoaiHinhDoanhNghiep]"] == "Hộ kinh doanh"
    assert v[f"{_DV}[MaSoDoanhNghiep]"] == v[f"{_DV}[GiayDangKyToChuc][SoGiay]"] == "5300987654"
    assert f"{_DV}[TenTiengAnh]" not in v and f"{_DV}[DanhBaLienLac][Fax]" not in v
    assert v[f"{_DV}[DiaChiHoatDong][TinhThanh][TinhThanh]"] == "Tỉnh Lào Cai"
    assert v[f"{_DV}[DiaChiHoatDong][XaPhuong][XaPhuong]"] == "Phường Cam Đường"
    assert v[f"{_DV}[GiayDangKyToChuc][NgayCap]"] == "15/10/2026"
    dh = f"{_DV}[NguoiDieuHanh]"
    assert (v[f"{dh}[HoVaTen]"], v[f"{dh}[NgaySinh]"], v[f"{dh}[GioiTinh]"]) == ("HOÀNG VĂN MINH", "15/03/1985", "Nam")
    assert (v[f"{dh}[GiayToTuyThan][SoGiay]"], v[f"{dh}[GiayToTuyThan][NgayCap]"]) == ("010085003847", "10/05/2023")
    assert (v[f"{dh}[TrinhDoChuyenMon]"], v[f"{dh}[ChuyenMonDaoTao]"], v[f"{dh}[TrangThaiLamViec]"]) == (
        "Phổ thông", "Không", "Đang điều hành")
    assert v[f"{dh}[QuaTrinhCongTac][ThoiGianBatDau]"] == "20/11/2026"
    assert not any(name.startswith(f"{_DV}[NguoiDieuHanh2]") for name in v)
    assert v[f"{_DV}[NguoiDaiDien][HoVaTen]"] == "HOÀNG VĂN MINH"
    assert v["data[ThamDinh][LoaiHinhKinhDoanh][0][LoaiHinhKinhDoanh]"] == "Kinh doanh vận tải hàng hóa bằng xe ô tô"
    assert v["data[ThamDinh][LyDoCapGPKDT]"] == "Cấp mới GPKDVT"
    assert v["data[xacNhanThongTin]"] is True and v["data[diadientheophap]"] == "Hoàng Văn Minh"
    assert not any("enableInput" in item for item in fields)
    assert len(warnings) == 1 and "Nơi đỗ xe" in warnings[0]
    assert all(item["name"] in UI_COMP_BY_NAME for item in fields)


def test_other_account_without_card_keeps_account_identity():
    """Nộp thay, hồ sơ không có CCCD người nộp: Phần I chỉ ghi lại tên / số của tài khoản; tờ khai vẫn theo đơn vị."""
    fields, warnings = mapper.enrich(_facts(**_FACTS), _CTX_OTHER)
    v = {item["name"]: item["value"] for item in fields}
    assert (v["data[fullname]"], v["data[identityNumber]"]) == ("NGUYỄN VĂN AN", "001099000001")
    assert "data[birthday]" not in v and "data[address]" not in v
    assert v[f"{_DV}[NguoiDaiDien][HoVaTen]"] == "HOÀNG VĂN MINH"
    assert any("khác người đại diện" in w for w in warnings)


def test_owner_as_submitter_overrides_account_and_unlocks():
    options = {**_CTX_OTHER, "submitterMode": "owner_as_submitter"}
    fields, warnings = mapper.enrich(_facts(**_FACTS), options)
    items = _by_name(fields)
    for name in ("data[fullname]", "data[identityNumber]", "data[birthday]"):
        assert items[name].get("enableInput") is True, name
    assert items["data[fullname]"]["value"] == "HOÀNG VĂN MINH"
    assert any("Lấy người nộp theo tờ khai" in w for w in warnings)
    facts = {key: value for key, value in _FACTS.items() if key != "DaiDien_NgaySinh"}
    items = _by_name(mapper.enrich(_facts(**facts), options)[0])
    assert items["data[birthday]"].get("clear") is True


def test_loai_hinh_and_reason_variants():
    assert mapper.loai_hinh_list("Kinh doanh vận tải hành khách bằng xe taxi; vận tải hàng hóa bằng xe ô tô") == [
        "Kinh doanh vận tải hành khách bằng xe taxi", "Kinh doanh vận tải hàng hóa bằng xe ô tô"]
    assert mapper.loai_hinh_list("hàng hóa bằng xe bốn bánh có gắn động cơ") == [
        "Kinh doanh vận tải hàng hóa bằng xe bốn bánh có gắn động cơ"]
    fields, warnings = mapper.enrich(_facts(**{**_FACTS, "DeNghi_LoaiDeNghi": "cap_lai"}), _CTX_SELF)
    v = {item["name"]: item["value"] for item in fields}
    assert "data[ThamDinh][LyDoCapGPKDT]" not in v and v["data[tenHoSo]"].startswith("Đề nghị cấp lại")
    assert any("CẤP LẠI" in w for w in warnings)


def test_schema_and_runner_context():
    assert {"DaiDien_HoTen", "NguoiNop_HoTen", "DonVi_Ten", "GCNDK_SoGiay", "DieuHanh", "DeNghi_LoaiHinh"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["DieuHanh"] == "x-array" and COMPACT_COMP_BY_NAME["DonVi_DiaChi"] == "x-select-area"
    context = asyncio.run(runner._context([], {"submitterMode": "owner_as_submitter"}))
    assert "theo_to_khai" in context and "KHÔNG trả NguoiNop_*" in context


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


def test_detect_does_not_swap_with_phu_hieu():
    url = "https://dvc.moc.gov.vn/vi/padsvc/apply-online/abc"
    assert _detect(url, get_procedure(_KEY)["label"]) == _KEY
    phu_hieu = get_procedure("cap-cap-lai-phu-hieu-xe-kinh-doanh-van-tai")["label"]
    assert _detect(url, phu_hieu) == "cap-cap-lai-phu-hieu-xe-kinh-doanh-van-tai"


def test_registry_and_ke_khai_link():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["collectFormContext"] is True
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.cap_giay_phep_kinh_doanh_van_tai_bang_xe_o_to.process")
    assert get_attach_pipeline(_KEY).__module__.startswith(
        "app.pipelines.cap_giay_phep_kinh_doanh_van_tai_bang_xe_o_to.attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.000703" and link["label"] == procedure["label"] and link["selectSo"] is True


def test_tro_ly_toan_quoc_chon_so_xay_dung():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.000703"
    assert procedure["agencySoFirst"] is True and procedure["agencyDeptLabel"] == "Sở Xây dựng"
    assert field_review_registry.get(_KEY)["required"] == ()
    assert all(handfree.is_allowed_in_province(procedure, slug) for slug in ("laocai", "quangtri", "khanhhoa"))
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]


def test_giay_la_mang_tieu_de_llm_va_ten_trung_danh_so():
    """Giấy lạ: tiêu đề LLM đọc trên giấy (bỏ ngoặc / đuôi); không có thì tên tệp bỏ đuôi; tên trùng cùng dòng " 2"."""
    attachments, _, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf", "c.pdf", "d.pdf"]), None,
        {0: ["other"], 1: ["other"], 2: ["giay_de_nghi"], 3: ["giay_de_nghi"]}, None,
        {0: "Hợp đồng thuê xe (bản sao).pdf"})
    assert [(a["fileIndex"], a["documentName"]) for a in attachments] == [
        (0, "Hợp đồng thuê xe bản sao"), (1, "b"), (2, "Giấy đề nghị cấp phép kinh doanh vận tải"),
        (3, "Giấy đề nghị cấp phép kinh doanh vận tải 2")]
