import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach import planner as split_engine
from app.pipelines.cap_moi_chung_chi_hanh_nghe_xay_dung import attach
from app.pipelines.cap_moi_chung_chi_hanh_nghe_xay_dung.attach import planner as dispatcher
from app.pipelines.cap_moi_chung_chi_hanh_nghe_xay_dung.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_moi_chung_chi_hanh_nghe_xay_dung.process import mapper, runner
from app.pipelines.cap_moi_chung_chi_hanh_nghe_xay_dung.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "cap-moi-chung-chi-hanh-nghe-xay-dung"
_C = "data[container]"
_SAO = "Bản sao có chứng thực hoặc tệp tin bản sao điện tử được chứng thực theo quy định: "

# Cột "Tên giấy tờ" của 6 dòng trên cổng (ảnh ánh xạ).
_ROWS = [
    "Đơn đề nghị cấp chứng chỉ hành nghề theo Mẫu số 01 Phụ lục III ban hành kèm theo Nghị định số 212/2026/NĐ-CP (bản "
    "gốc trong trường hợp nộp trực tiếp hoặc thông qua dịch vụ bưu chính; trường hợp nộp trực tuyến thì kê khai thông tin "
    "trên biểu mẫu điện tử tương tác trên Cổng dịch vụ công quốc gia)",
    "Tệp tin ảnh màu cỡ 4x6 cm có nền màu trắng chân dung của người đề nghị cấp chứng chỉ hành nghề được chụp trong thời "
    "gian không quá 06 tháng",
    _SAO + "Văn bằng do cơ sở đào tạo hợp pháp cấp phù hợp với lĩnh vực, hạng chứng chỉ hành nghề đề nghị cấp; trường hợp "
    "trên văn bằng không ghi hoặc ghi không rõ chuyên ngành đào tạo thì phải nộp kèm bảng điểm hoặc phụ lục văn bằng để "
    "làm cơ sở kiểm tra, đánh giá. Trường hợp thông tin về văn bằng, trình độ đào tạo đã được lưu trữ, kết nối, chia sẻ và "
    "xác thực từ Cơ sở dữ liệu ngành Giáo dục hoặc cơ sở dữ liệu có thẩm quyền khác thì cá nhân không phải nộp tài liệu này;",
    _SAO + "Chứng chỉ hành nghề (nếu có) đã được cơ quan có thẩm quyền cấp trước đó phù hợp với thời gian và phạm vi chứng "
    "minh kinh nghiệm. Trường hợp thông tin chứng chỉ hành nghề đã được lưu trữ, cập nhật, kết nối, chia sẻ và xác thực "
    "trong Cơ sở dữ liệu quốc gia về hoạt động xây dựng hoặc cơ sở dữ liệu của cơ quan chuyên môn về xây dựng thì cá nhân "
    "không phải nộp tài liệu này",
    _SAO + "Các quyết định phân công công việc (giao nhiệm vụ) của tổ chức cho cá nhân hoặc văn bản xác nhận của đại diện "
    "hợp pháp của chủ đầu tư và chịu trách nhiệm về tính trung thực của nội dung xác nhận về các công việc mà cá nhân đã "
    "hoàn thành theo nội dung kê khai hoặc văn bản của các cơ quan chuyên môn về xây dựng nội dung liên quan đến kinh "
    "nghiệm của cá nhân; hợp đồng kinh tế và biên bản xác nhận các công việc thực hiện đã kê khai đối với trường hợp cá "
    "nhân hành nghề độc lập;",
    _SAO + "Giấy tờ về cư trú hoặc giấy phép lao động tại Việt Nam đối với người nước ngoài hoặc người Việt Nam định cư ở "
    "nước ngoài",
]


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _fe_find_row(name: str, index: int) -> int | None:
    if 1 <= index <= len(_ROWS) and _fe_matches(_ROWS[index - 1], name):
        return index
    return next((stt for stt, row in enumerate(_ROWS, start=1) if _fe_matches(row, name)), None)


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "image/jpeg" if name.endswith(".jpg") else "application/pdf"} for name in names]


_LONG = "Nội dung giấy tờ có đủ chữ để không bị coi là ảnh chân dung chụp rời. " * 2


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
# Trường hợp A (ảnh ánh xạ 1): cá nhân, cấp mới.
_SAMPLE_A = ["1_DonDeNghi_Mau01_CCHN_NguyenVanA.pdf", "0_DanhMuc_HoSo_CCHN_NguyenVanA.pdf", "2_Anh4x6_NguyenVanA.jpg",
             "2_TrangAnh4x6_NguyenVanA.pdf", "3-1_BanSaoCT_BangTotNghiepCaoDang_NguyenVanA.pdf",
             "3-2_BanSaoCT_BangDiemToanKhoa_NguyenVanA.pdf", "5-1_BanSaoCT_QD15-2023_DongHoaPhat_NguyenVanA.pdf",
             "5-2_BanSaoCT_QD42-2024_TraGiang_NguyenVanA.pdf", "5-3_BanSaoCT_QD18-2025_TraGiang_NguyenVanA.pdf",
             "5-4_BanSaoCT_XacNhanCDT_215-XN-UBND_NguyenVanA.pdf"]
_TYPES_A = {0: ["don_de_nghi"], 1: ["danh_muc"], 3: ["anh_the"], 4: ["van_bang"], 5: ["van_bang"],
            6: ["kinh_nghiem"], 7: ["kinh_nghiem"], 8: ["kinh_nghiem"], 9: ["kinh_nghiem"]}


def test_ca_nhan_cap_moi_nhu_anh_anh_xa():
    """Dòng 1 = Đơn + danh mục, dòng 2 = ảnh jpg (OCR rỗng) + trang in ảnh, dòng 3 = bằng + bảng điểm, dòng 5 = 3 QĐ +
    xác nhận chủ đầu tư; dòng 4, 6 không có giấy → mọi mục gửi untickUnplannedRows để FE bỏ tick."""
    texts = {i: _LONG for i in range(len(_SAMPLE_A))}
    texts[2] = ""
    attachments, warnings, _ = planner.build_plan_items(_files(_SAMPLE_A), texts, _TYPES_A)
    placed = [(a["fileIndex"], a["componentIndex"]) for a in attachments]
    assert placed == [(0, 1), (1, 1), (2, 2), (3, 2), (4, 3), (5, 3), (6, 5), (7, 5), (8, 5), (9, 5)]
    assert attachments[0]["documentName"] == "Đơn đề nghị cấp chứng chỉ hành nghề"
    assert attachments[1]["documentName"] == "Danh mục thành phần hồ sơ"
    # Nhiều tệp cùng loại trên một dòng đánh số " 2", " 3" → không trùng tên tài liệu.
    names = [a["documentName"] for a in attachments if a["componentIndex"] in (3, 5)]
    assert len(set(names)) == len(names) == 6
    assert names[:2] == ["Văn bằng, bảng điểm", "Văn bằng, bảng điểm 2"]
    assert all(a["untickUnplannedRows"] is True for a in attachments)
    assert not any("loaiBan" in a for a in attachments)
    assert not any("bắt buộc" in w or "Chưa nhận diện" in w for w in warnings)


# Trường hợp B (ảnh ánh xạ 2): tổ chức, cấp lại.
_SAMPLE_B = ["1B_DonDeNghi_Mau01_CapLai_CCHN_NguyenVanA.pdf", "1B-2_CongVan56-2026_DeNghiCapLai_TraGiang.pdf",
             "2_Anh4x6_NguyenVanA.jpg", "2_TrangAnh4x6_NguyenVanA.pdf",
             "4B_BanGoc_CCHN_HUY-00000001_BiHuHong_NguyenVanA.pdf"]


def test_to_chuc_cap_lai_nhu_anh_anh_xa():
    texts = {0: _LONG, 1: _LONG, 2: "", 3: _LONG, 4: _LONG}
    types = {0: ["don_de_nghi"], 1: ["cong_van_to_chuc"], 3: ["anh_the"], 4: ["cchn_cu"]}
    attachments, warnings, _ = planner.build_plan_items(_files(_SAMPLE_B), texts, types)
    assert [(a["fileIndex"], a["componentIndex"]) for a in attachments] == [(0, 1), (1, 1), (2, 2), (3, 2), (4, 4)]
    assert attachments[1]["documentName"] == "Công văn đề nghị của tổ chức"
    assert attachments[4]["documentName"] == "Chứng chỉ hành nghề đã được cấp"
    assert any("Công văn của tổ chức" in w and "dòng 1" in w for w in warnings)
    assert not any("bắt buộc" in w for w in warnings)


def test_cccd_va_giay_chua_ro_ve_dong_1_va_thieu_dong_bat_buoc():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["cccd.pdf", "la.pdf", "vb.pdf"]), {0: _LONG, 1: _LONG, 2: _LONG},
        {0: ["identity"], 1: ["other"], 2: ["van_bang"]})
    assert [(a["fileIndex"], a["componentIndex"], a["documentName"]) for a in attachments] == [
        (0, 1, "Căn cước công dân"), (1, 1, "la"), (2, 3, "Văn bằng, bảng điểm")]
    assert any("cccd.pdf" in w and "đính chung" in w for w in warnings)
    assert any("la.pdf" in w and "Chưa nhận diện" in w for w in warnings)
    assert sum("bắt buộc" in w for w in warnings) == 2


def test_tep_gop_khong_tach_dinh_cac_dong_chua_co_tep_rieng():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["bo.pdf", "qd.pdf"]), {0: _LONG, 1: _LONG},
        {0: ["danh_muc", "don_de_nghi", "anh_the", "van_bang", "kinh_nghiem"], 1: ["kinh_nghiem"]})
    assert [(a["fileIndex"], a["componentIndex"]) for a in attachments] == [(0, 1), (0, 2), (0, 3), (1, 5)]
    assert all(a["documentName"] == "bo" for a in attachments if a["fileIndex"] == 0)
    assert any("gộp nhiều giấy tờ" in w for w in warnings)


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, (name, _) in planner._ROWS.items():
        assert _fe_find_row(name, stt) == stt, stt
        assert _fe_find_row(name, 0) == stt, stt  # thứ tự DOM lệch vẫn về đúng dòng


def test_khong_tach_plan_goi_llm_mot_luot_va_nhan_anh_roi(monkeypatch):
    calls = []

    async def fake_ocr(files):
        return [{"name": item["name"], "text": "" if item["name"].endswith(".jpg") else _LONG} for item in files]

    async def fake_chat(messages, **kwargs):
        calls.append(messages[1]["content"])
        return '{"documents":[{"index":0,"docTypes":["don_de_nghi"]}]}'

    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner.client, "chat", fake_chat)
    files = [SimpleNamespace(name="don.pdf", type="application/pdf", dataUrl="data:a"),
             SimpleNamespace(name="anh.jpg", type="image/jpeg", dataUrl="data:b")]
    result = asyncio.run(planner.plan(files, {}))
    assert len(calls) == 1 and "anh.jpg" not in calls[0]
    assert [(a["fileIndex"], a["componentIndex"]) for a in result["attachments"]] == [(0, 1), (1, 2)]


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


def _split_fakes(monkeypatch, pages: int, types: list[list[str]], chia=None):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/{pages} ─────\nnội dung trang {n} {_LONG}" for n in range(1, pages + 1))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": _LONG} for item in files]

    async def fake_classify(documents, *_args):
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(split_engine, "chia_giay", chia)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)


def test_tach_ho_so_to_chuc_cap_lai_dung_dong_khong_sot_trang(monkeypatch):
    """PDF gộp trọn bộ trường hợp B (5 trang): Đơn (tr.1–2), công văn tổ chức (tr.3), ảnh 4x6 (tr.4), bản gốc chứng chỉ
    (tr.5) → Đơn + công văn dòng 1, ảnh dòng 2, chứng chỉ dòng 4; đủ 5 trang."""
    async def fake_chia_giay(pages_by_file, system_prompt):
        return [{"fileIndex": 0, "pages": [1, 2], "docType": "giay_to", "documentName": "Đơn đề nghị"},
                {"fileIndex": 0, "pages": [3], "docType": "giay_to", "documentName": "Công văn"},
                {"fileIndex": 0, "pages": [4], "docType": "giay_to", "documentName": "Ảnh chân dung"},
                {"fileIndex": 0, "pages": [5], "docType": "giay_to", "documentName": "Chứng chỉ hành nghề"}]

    _split_fakes(monkeypatch, 5, [["don_de_nghi"], ["cong_van_to_chuc"], ["anh_the"], ["cchn_cu"]], fake_chia_giay)
    files = [SimpleNamespace(name="HoSo_ToChuc_CapLai.pdf", type="application/pdf", dataUrl=_pdf_data_url(5),
                             role="ho_so")]
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    rows = sorted((a["componentIndex"], tuple(seg["pageIndexes"] or [])) for a in result["attachments"]
                  for seg in a.get("sourceSegments") or [])
    assert rows == [(1, (0, 1)), (1, (2,)), (2, (3,)), (4, (4,))]
    assert sorted(p for _, pages in rows for p in pages) == list(range(5))
    assert result["extracted"]["attachmentMode"] == "split"


def test_tach_loi_quay_ve_khong_tach(monkeypatch):
    async def broken_chia_giay(pages_by_file, system_prompt):
        raise RuntimeError("LLM hỏng")

    _split_fakes(monkeypatch, 3, [["don_de_nghi", "anh_the", "van_bang"]], broken_chia_giay)
    files = [SimpleNamespace(name="bo.pdf", type="application/pdf", dataUrl=_pdf_data_url(3), role="ho_so")]
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    assert [(a["fileIndex"], a["componentIndex"]) for a in result["attachments"]] == [(0, 1), (0, 2), (0, 3)]
    assert not any(a.get("sourceSegments") for a in result["attachments"])
    assert any("tách" in e and "LLM hỏng" in e for e in result["errors"])


def test_tat_tach_dinh_nguyen_tep(monkeypatch):
    async def must_not_split(pages_by_file, system_prompt):
        raise AssertionError("không được chia trang khi tắt tách")

    _split_fakes(monkeypatch, 3, [["don_de_nghi", "anh_the"]], must_not_split)
    files = [SimpleNamespace(name="bo.pdf", type="application/pdf", dataUrl=_pdf_data_url(3), role="ho_so")]
    result = asyncio.run(attach.plan(files, {"splitDocuments": False}))
    assert [(a["fileIndex"], a["componentIndex"]) for a in result["attachments"]] == [(0, 1), (0, 2)]
    assert not any(a.get("sourceSegments") for a in result["attachments"])


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_AREA = {"quocGia": "Việt Nam", "tinh": "Tỉnh Hưng Yên", "xa": "Xã Đông Quan", "chiTietDuoiXa": "Thôn Trưng Trắc B"}
_NOI_CAP = "Cục Cảnh sát đăng ký, quản lý cư trú và dữ liệu quốc gia về dân cư – Bộ Công an"
_KINH_NGHIEM_1 = ("1. Tên Dự án/công trình/hạng mục công trình: Nhà văn hóa thôn Trưng Trắc B\n"
                  "Nhóm dự án/Cấp công trình: Dự án nhóm C / Công trình cấp IV")
# Hồ sơ mẫu của file mapping (dữ liệu mô phỏng), trường hợp A: cá nhân tự nộp, cấp mới.
_FACTS_A = dict(
    NguoiDeNghi_HoTen="NHÂM ĐẮC ĐẠT", NguoiDeNghi_NgaySinh="03/12/2003", NguoiDeNghi_GioiTinh="Nam",
    NguoiDeNghi_QuocTich="Việt Nam", NguoiDeNghi_SoDinhDanh="034203010212", NguoiDeNghi_NgayCap="01/07/2026",
    NguoiDeNghi_NoiCap=_NOI_CAP, NguoiDeNghi_DiaChi=_AREA,
    NguoiDeNghi_DiaChiDayDu="Thôn Trưng Trắc B, xã Đông Quan, tỉnh Hưng Yên",
    NguoiDeNghi_DienThoai="0386 203 212", NguoiDeNghi_Email="nhamdacdat.vt@gmail.com",
    NguoiDeNghi_DonViCongTac="Công ty Cổ phần Tư vấn Giám sát Xây dựng Trà Giang – Số 18 Lê Quý Đôn, phường Trần Hưng "
                             "Đạo, tỉnh Hưng Yên",
    NguoiDeNghi_TrinhDo="Cao đẳng chính quy, ngành Công nghệ kỹ thuật công trình xây dựng",
    NguoiDeNghi_KinhNghiem="03 năm (từ tháng 09/2023 đến tháng 11/2026)",
    CCHNCu_So="Chưa được cấp",
    QuaTrinh=[{"thoiGian": "09/2023 – 07/2024", "donVi": "Công ty TNHH Xây dựng và Thương mại Đông Hòa Phát",
               "kinhNghiem": _KINH_NGHIEM_1, "ghiChu": "TP5-1"},
              {"thoiGian": "08/2024 – 11/2026 (đang công tác)", "donVi": "Công ty Cổ phần Tư vấn Giám sát Xây dựng Trà "
               "Giang (cán bộ giám sát)", "kinhNghiem": "1. Trạm Y tế xã Đông Quan", "ghiChu": "TP5-2; TP5-3; TP5-4"}],
    DeNghi_DiaDanh="Hưng Yên", DeNghi_NgayLap="02/12/2026",
    DeNghi_LinhVuc="Giám sát thi công xây dựng – Giám sát công tác xây dựng công trình (công trình dân dụng)",
    DeNghi_Hang="Hạng III", DeNghi_LoaiDeNghi="cap_moi",
)
# Trường hợp B: tổ chức nộp, cấp lại (chứng chỉ hư hỏng).
_FACTS_B = {
    **{k: v for k, v in _FACTS_A.items() if k not in ("QuaTrinh", "CCHNCu_So", "DeNghi_LoaiDeNghi")},
    "QuaTrinh": [{"thoiGian": "Không kê khai", "donVi": "Không kê khai", "kinhNghiem": "Không kê khai"}],
    "CCHNCu_So": "HUY-00000001", "CCHNCu_NgayCap": "09/10/2026", "CCHNCu_NoiCap": "Sở Xây dựng tỉnh Hưng Yên",
    "CCHNCu_LinhVuc": "Giám sát thi công xây dựng – Giám sát công tác xây dựng công trình (công trình dân dụng), hạng "
                      "III; có giá trị đến 09/10/2036",
    "DeNghi_LoaiDeNghi": "cap_lai",
    "DeNghi_LyDoCapLai": "Chứng chỉ hành nghề số HUY-00000001 bị hư hỏng do ngấm nước, không còn sử dụng được.",
    "ToChuc_Ten": "CÔNG TY CỔ PHẦN TƯ VẤN GIÁM SÁT XÂY DỰNG TRÀ GIANG", "ToChuc_MaSoThue": "1001287315",
    "ToChuc_NgayDangKy": "14/03/2016",
    "ToChuc_NoiDangKy": "Phòng Đăng ký kinh doanh – Sở Kế hoạch và Đầu tư tỉnh Thái Bình",
    "ToChuc_DiaChi": {"quocGia": "Việt Nam", "tinh": "Tỉnh Hưng Yên", "xa": "Phường Trần Hưng Đạo",
                      "chiTietDuoiXa": "Số 18 Lê Quý Đôn"},
    "ToChuc_DienThoai": "0227 3846 215",
}
_CTX_SELF = {"formContext": {"applicantFullname": "NHÂM ĐẮC ĐẠT", "applicantIdentityNumber": "034203010212"}}
_CTX_OTHER = {"formContext": {"applicantFullname": "NGUYỄN VĂN AN", "applicantIdentityNumber": "001099000001"}}


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields}


def test_ca_nhan_cap_moi_dien_nhu_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS_A), _CTX_SELF)
    v = _values(fields)
    assert fields[0]["name"] == "data[chonDoiTuong]" and v["data[chonDoiTuong]"] == "Cá nhân"
    assert (v["data[fullname]"], v["data[identityNumber]"], v["data[birthday]"]) == (
        "NHÂM ĐẮC ĐẠT", "034203010212", "03/12/2003")
    assert v["data[gender]"] == "Nam" and v["data[identityDate]"] == "01/07/2026"
    assert v["data[identityAgency]"] == "Bộ Công an"  # ô chọn: thẻ cấp từ 01/7/2024
    assert v["data[phoneNumber]"] == "0386203212" and v["data[email]"] == "nhamdacdat.vt@gmail.com"
    assert (v["data[nation]"], v["data[province]"], v["data[district]"], v["data[address]"]) == (
        "Việt Nam", "Tỉnh Hưng Yên", "Xã Đông Quan", "Thôn Trưng Trắc B")
    assert v["data[tenHoSo]"] == ("Đề nghị cấp mới chứng chỉ hành nghề hoạt động xây dựng giám sát thi công xây dựng – "
                                  "Giám sát công tác xây dựng công trình (công trình dân dụng) hạng III – Nhâm Đắc Đạt")
    assert not any(name.startswith(("data[organization]", "data[taxCode]")) for name in v)
    assert (v[f"{_C}[tinhThanh]"], v[f"{_C}[ngayThangNam]"]) == ("Tỉnh Hưng Yên", "02/12/2026")
    assert (v[f"{_C}[hoVaTen]"], v[f"{_C}[ngaySinh]"], v[f"{_C}[quocTich]"], v[f"{_C}[soCCCD]"]) == (
        "NHÂM ĐẮC ĐẠT", "03/12/2003", "Việt Nam", "034203010212")
    assert v[f"{_C}[ngayCapCCCD]"] == "01/07/2026" and v[f"{_C}[noiCapCCCD]"] == _NOI_CAP  # ô chữ: nguyên văn
    assert v[f"{_C}[diaChiThuongTru]"] == "Thôn Trưng Trắc B, xã Đông Quan, tỉnh Hưng Yên"
    assert (v[f"{_C}[soDienThoai]"], v[f"{_C}[email]"]) == ("0386203212", "nhamdacdat.vt@gmail.com")
    assert v[f"{_C}[donViCongTac]"].startswith("Công ty Cổ phần Tư vấn Giám sát Xây dựng Trà Giang – Số 18")
    assert v[f"{_C}[thoiGianKinhNghiem]"] == "3"
    assert not any(f"{_C}[{k}]" in v for k in ("soChungChi", "ngayCapChungChi", "noiCapChungChi", "linhVucHoatDong",
                                                 "lyDoCapLai", "soThongBao"))
    grid = f"{_C}[danhSachQuaTrinh]"
    assert (v[f"{grid}[0][thoiGianCongTac]"], v[f"{grid}[0][ghiChu]"]) == ("09/2023 – 07/2024", "TP5-1")
    assert v[f"{grid}[0][kinhNghiemThucHien]"] == _KINH_NGHIEM_1  # giữ xuống dòng giữa các ý
    assert v[f"{grid}[1][donViCongTac]"].startswith("Công ty Cổ phần") and v[f"{grid}[1][ghiChu]"] == "TP5-2; TP5-3; TP5-4"
    assert v[f"{_C}[linhVucHanhNghe]"].startswith("Giám sát thi công xây dựng") and v[f"{_C}[hang]"] == "III"
    assert v[f"{_C}[loaiDeNghi]"] == "capMoi"
    assert not any("enableInput" in item for item in fields)
    assert warnings == []
    assert all(item["name"] in UI_COMP_BY_NAME for item in fields)


def test_to_chuc_cap_lai_dien_nhu_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS_B), _CTX_SELF)
    v = _values(fields)
    assert fields[0]["name"] == "data[chonDoiTuong]" and v["data[chonDoiTuong]"] == "Tổ chức"
    # Tooltip của cổng: tổ chức nộp → ô CCCD/CMND/MST là mã số thuế, ngày cấp = ngày đăng ký lần đầu; nơi cấp không chọn.
    assert (v["data[fullname]"], v["data[identityNumber]"], v["data[identityDate]"]) == (
        "NHÂM ĐẮC ĐẠT", "1001287315", "14/03/2016")
    assert "data[identityAgency]" not in v
    assert (v["data[organization]"], v["data[taxCode]"], v["data[organizationPhoneNumber]"]) == (
        "CÔNG TY CỔ PHẦN TƯ VẤN GIÁM SÁT XÂY DỰNG TRÀ GIANG", "1001287315", "02273846215")
    assert (v["data[nation1]"], v["data[province1]"], v["data[district1]"], v["data[address1]"]) == (
        "Việt Nam", "Tỉnh Hưng Yên", "Phường Trần Hưng Đạo", "Số 18 Lê Quý Đôn")
    assert v["data[tenHoSo]"] == ("Đề nghị cấp lại chứng chỉ hành nghề hoạt động xây dựng số HUY-00000001 – Nhâm Đắc Đạt "
                                  "– nộp qua CÔNG TY CỔ PHẦN TƯ VẤN GIÁM SÁT XÂY DỰNG TRÀ GIANG")
    assert (v[f"{_C}[soChungChi]"], v[f"{_C}[ngayCapChungChi]"], v[f"{_C}[noiCapChungChi]"]) == (
        "HUY-00000001", "09/10/2026", "Sở Xây dựng tỉnh Hưng Yên")
    assert v[f"{_C}[linhVucHoatDong]"].endswith("có giá trị đến 09/10/2036")
    assert not any("danhSachQuaTrinh" in name for name in v)  # cấp lại không kê khai quá trình
    assert v[f"{_C}[loaiDeNghi]"] == "capLai" and v[f"{_C}[lyDoCapLai]"].startswith("Chứng chỉ hành nghề số")
    assert v[f"{_C}[thoiGianKinhNghiem]"] == "3"  # vẫn bắt buộc ở eForm
    assert len(warnings) == 1 and "mã số thuế" in warnings[0]


def test_nop_thay_khong_co_the_giu_tai_khoan_va_lay_nguoi_nop_theo_to_khai():
    fields, warnings = mapper.enrich(_facts(**_FACTS_A), _CTX_OTHER)
    v = _values(fields)
    assert (v["data[fullname]"], v["data[identityNumber]"]) == ("NGUYỄN VĂN AN", "001099000001")
    assert "data[birthday]" not in v and "data[address]" not in v
    assert v[f"{_C}[hoVaTen]"] == "NHÂM ĐẮC ĐẠT"
    assert any("khác người đề nghị" in w for w in warnings)

    options = {**_CTX_OTHER, "submitterMode": "owner_as_submitter"}
    items = {item["name"]: item for item in mapper.enrich(_facts(**_FACTS_A), options)[0]}
    for name in ("data[fullname]", "data[identityNumber]", "data[birthday]"):
        assert items[name].get("enableInput") is True, name
    assert items["data[fullname]"]["value"] == "NHÂM ĐẮC ĐẠT"
    facts = {key: value for key, value in _FACTS_A.items() if key != "NguoiDeNghi_NgaySinh"}
    items = {item["name"]: item for item in mapper.enrich(_facts(**facts), options)[0]}
    assert items["data[birthday]"].get("clear") is True


def test_chuan_hoa_hang_so_nam_loai_de_nghi_va_canh_bao_thieu():
    assert [mapper.hang(x) for x in ("Hạng III", "hạng 2", "I", "III;", "")] == ["III", "II", "I", "III", None]
    assert [mapper.so_nam(x) for x in ("03 năm (từ 09/2023)", "3,5 năm", "10", "")] == ["3", "3.5", "10", None]
    assert [mapper.loai_de_nghi(x) for x in ("cap_moi", "cap lai", "capLai", "")] == ["capMoi", "capLai", "capLai", None]
    facts = {k: v for k, v in _FACTS_A.items()
             if k not in ("NguoiDeNghi_DienThoai", "NguoiDeNghi_Email", "QuaTrinh", "DeNghi_Hang")}
    fields, warnings = mapper.enrich(_facts(**facts), _CTX_SELF)
    assert any("Số điện thoại" in w for w in warnings) and any("Email" in w for w in warnings)
    assert any("quá trình" in w for w in warnings) and any("Hạng" in w for w in warnings)


def test_schema_and_runner_context():
    assert {"NguoiDeNghi_HoTen", "NguoiNop_HoTen", "CCHNCu_So", "QuaTrinh", "DeNghi_LoaiDeNghi", "ToChuc_Ten"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["QuaTrinh"] == "x-array" and COMPACT_COMP_BY_NAME["ToChuc_DiaChi"] == "x-select-area"
    assert UI_COMP_BY_NAME[f"{_C}[loaiDeNghi]"] == "dom-radio"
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


def test_detect_khong_lan_voi_moi_gioi_bat_dong_san():
    url = "https://dvc.moc.gov.vn/vi/padsvc/apply-online/abc"
    assert _detect(url, get_procedure(_KEY)["label"]) == _KEY
    moi_gioi = get_procedure("cap-moi-chung-chi-hanh-nghe-moi-gioi-bat-dong-san")["label"]
    assert _detect(url, moi_gioi) != _KEY


def test_registry_and_ke_khai_link_chon_so():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["collectFormContext"] is True
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.cap_moi_chung_chi_hanh_nghe_xay_dung.process")
    assert get_attach_pipeline(_KEY).__module__.startswith("app.pipelines.cap_moi_chung_chi_hanh_nghe_xay_dung.attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.013237" and link["label"] == procedure["label"] and link["selectSo"] is True


def test_tro_ly_toan_quoc_chon_so_xay_dung():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.013237"
    assert procedure["agencySoFirst"] is True and procedure["agencyDeptLabel"] == "Sở Xây dựng"
    assert procedure["supportsSplitDocuments"] is True and "provinceOnly" not in procedure
    assert field_review_registry.get(_KEY)["required"] == ()
    assert all(handfree.is_allowed_in_province(procedure, slug) for slug in ("laocai", "quangtri", "khanhhoa", "danang"))
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]


def test_giay_la_mang_tieu_de_llm():
    """Giấy lạ: tiêu đề LLM đọc trên giấy (bỏ ngoặc / đuôi); không có thì tên tệp bỏ đuôi."""
    attachments, _, _ = planner.build_plan_items(
        _files(["a.pdf", "b_c.pdf"]), {0: _LONG, 1: _LONG}, {0: ["other"], 1: ["other"]},
        {0: "Giấy khám sức khỏe (bản sao).pdf"})
    assert [a["documentName"] for a in attachments] == ["Giấy khám sức khỏe bản sao", "b c"]
