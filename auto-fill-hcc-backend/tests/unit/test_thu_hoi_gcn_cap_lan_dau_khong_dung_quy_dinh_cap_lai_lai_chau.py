"""[Lai Châu] Thu hồi GCN đã cấp lần đầu không đúng quy định và cấp lại Giấy chứng nhận (mã 1.115586).

Khóa theo file mapping "Mapping_TTHC_1.115586_ThuHoiCapLaiGCN_DVC_LaiChau" + ảnh ánh xạ bước 3:
  - process: người nộp = chủ hồ sơ = người viết Đơn; số CCCD lấy Giấy ủy quyền / Lời chứng thực khi Đơn viết lệch (cảnh
    báo); địa chỉ theo "Cư trú tại" của Đơn; ô Ghi chú liệt kê giấy trong tệp kiến nghị chung (≤ 500 ký tự, scope fieldset
    Thông tin khác); "Về việc" giữ nguyên (không phát);
  - attach: bảng 2 dòng (GCN → dòng 1, tệp kiến nghị → dòng 2, đính nguyên), "Giấy tờ khác" để trống khi mọi giấy nằm
    trong tệp chung; bật "Tách giấy tờ" thì chia trang đúng dòng, không sót trang; tách lỗi quay về đính nguyên tệp.

Dữ liệu trong test là PLACEHOLDER, không phải hồ sơ thật.
"""

import asyncio
import base64

import fitz
import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines._shared import fold
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach import planner as split_engine
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_cap_lai_lai_chau.attach import planner as dispatcher
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_cap_lai_lai_chau.attach.dinh_kem_khong_tach import (
    planner,
)
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_cap_lai_lai_chau.process import mapper
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_cap_lai_lai_chau.process.schema import (
    ALLOWED,
    UI_COMP_BY_NAME,
)
from app.process.schemas import FileItem
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure
from app.services import ocr
from app.services.llm import client as llm_client

KEY = "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-cap-lai-lai-chau"
OWNER = "Lò Văn Mẫu"
OWNER_ID = "012060000002"      # Giấy ủy quyền + Lời chứng thực
DON_ID_LECH = "012060000302"   # Đơn viết tay lệch một chữ số
AGENT = "Lò Văn Nộp"


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def _facts(**extra) -> list[dict]:
    """Hồ sơ như mẫu: Đơn + Bảng áp giá + Giấy ủy quyền + Lời chứng thực chung một tệp, GCN riêng, KHÔNG có thẻ."""
    base = {
        "Don_HoTen": OWNER,
        "Don_SoGiayTo": DON_ID_LECH,
        "Don_DiaChi": {"tinh": "tỉnh Lai Châu", "xa": "phường Tân Phong", "chiTietDuoiXa": "Bản Mẫu"},
        "Uq_HoTen": "Lò Văn Mẫu",
        "Uq_XungHo": "Ông",
        "Uq_NgaySinh": "01/01/1960",
        "Uq_SoCccd": OWNER_ID,
        "Uq_NoiCap": "CTCCSQLHCVTTXH",
        "Uq_NgayCap": "09/08/2021",
        "Uq_DiaChi": {"tinh": "Lai Châu", "xa": "Phường Tân Phong", "chiTietDuoiXa": "Bản Mẫu"},
        "Uq_BenDuocUyQuyen": AGENT,
        "ChungThuc_HoTen": OWNER,
        "ChungThuc_SoCccd": OWNER_ID,
        "Gcn_HoTen": OWNER,
        "Gcn_XungHo": "Ông",
        "TepKienNghi_SoTrang": "4",
        "TepKienNghi_CacGiay": [
            {"trang": "1", "moTa": "Đơn đề nghị (12/11/2026)"},
            {"trang": "2", "moTa": "Bảng tổng hợp áp giá đền bù Khu TĐC mẫu (2006)"},
            {"trang": "3", "moTa": "Giấy ủy quyền Lò Văn Mẫu → Lò Văn Nộp"},
            {"trang": "4", "moTa": "Lời chứng thực số 0001, quyển số 01-SCT/CK, ĐC ngày 13/11/2026"},
        ],
    }
    base.update(extra)
    return [{"name": name, "value": value} for name, value in base.items() if value is not None]


CARD = {
    "Cccd_HoTen": "LÒ VĂN MẪU", "Cccd_SoDinhDanh": OWNER_ID, "Cccd_NgaySinh": "01/01/1960", "Cccd_GioiTinh": "Nam",
    "Cccd_NgayCap": "12/07/2022", "Cccd_NoiCap": "CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI",
    "Cccd_DanToc": "Thái",
    "Cccd_NoiCuTru": {"tinh": "Lai Châu", "xa": "Thị xã Lai Châu", "chiTietDuoiXa": "Bản Cũ"},
}


# ---------------------------------------------------------------- process/mapper


def test_mapper_ho_so_mau_dien_chu_ho_so_theo_giay_uy_quyen_va_don():
    fields, warnings = mapper.enrich(_facts())
    values = _values(fields)

    assert values["CongDan_tenCongDan"] == "LÒ VĂN MẪU"
    # Đơn viết lệch số → lấy số Giấy ủy quyền + Lời chứng thực (mapping dòng 14), cảnh báo đối chiếu.
    assert values["CongDan_soCmnd"] == values["CongDan_soCCCD"] == OWNER_ID
    assert any(DON_ID_LECH in w and OWNER_ID in w for w in warnings)
    assert values["CongDan_ngaySinhCongDan"] == "01/01/1960"
    assert values["CongDan_gioiTinhCongDan"] == "Nam"
    assert values["CongDan_ngayCapCmnd"] == "09/08/2021"
    assert values["CongDan_noiCapCmnd"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    # Địa chỉ theo "Cư trú tại" của Đơn.
    assert values["CongDan_maTinhThanh"] == "Tỉnh Lai Châu"
    assert values["CongDan_maPhuongXa"] == "Phường Tân Phong"
    assert values["CongDan_diaChi"] == "Bản Mẫu"
    assert values["CongDan_noiOHienTai"] == values["CongDan_diaChiThuongTru"] == "Bản Mẫu, Phường Tân Phong, Tỉnh Lai Châu"
    # Có người được ủy quyền đi nộp → cảnh báo, không đổi người nộp.
    assert any(AGENT.upper() in w for w in warnings)
    # Không có thẻ → không có dân tộc, cảnh báo.
    assert "CongDan_danTocCongDan" not in values
    assert any("Dân tộc" in w for w in warnings)


def test_mapper_ghi_chu_liet_ke_tep_kien_nghi_co_scope():
    fields, _ = mapper.enrich(_facts())
    note = next(item for item in fields if item["name"] == "HoSoOnline_ghiChu")
    assert note["comp"] == "dom-input" and note["scope"] == "#fieldset-thong-tin-khac"
    assert note["value"] == (
        "Tệp “Văn bản kiến nghị” là tệp đính kèm chung 4 trang: Tr.1 Đơn đề nghị (12/11/2026); Tr.2 Bảng tổng hợp áp giá "
        "đền bù Khu TĐC mẫu (2006); Tr.3 Giấy ủy quyền Lò Văn Mẫu → Lò Văn Nộp; Tr.4 Lời chứng thực số 0001, quyển số "
        "01-SCT/CK, ĐC ngày 13/11/2026."
    )
    # "Về việc" cổng điền sẵn đúng tên thủ tục → không phát.
    assert all(item["name"] != "HoSoOnline_veViec" for item in fields)


def test_mapper_ghi_chu_chi_khi_tep_co_tu_hai_giay_va_khong_qua_500_ky_tu():
    one = mapper.enrich(_facts(TepKienNghi_CacGiay=[{"trang": "1-2", "moTa": "Đơn đề nghị"}]))[0]
    assert all(item["name"] != "HoSoOnline_ghiChu" for item in one)

    many = [{"trang": str(n), "moTa": "Giấy kèm theo rất dài " + "x" * 60} for n in range(1, 13)]
    value = mapper.ghi_chu({"TepKienNghi_CacGiay": many})
    assert value and len(value) <= 500 and value.endswith("; …")
    # Không có tổng số trang → lấy trang cuối của danh sách.
    assert mapper.ghi_chu({"TepKienNghi_CacGiay": [{"trang": "1", "moTa": "A"}, {"trang": "2-3", "moTa": "B"}]}) == (
        "Tệp “Văn bản kiến nghị” là tệp đính kèm chung 3 trang: Tr.1 A; Tr.2-3 B.")


def test_mapper_the_dung_nguoi_thang_the_nguoi_khac_bi_bo():
    values = _values(mapper.enrich(_facts(**CARD))[0])
    assert values["CongDan_ngayCapCmnd"] == "12/07/2022"
    assert values["CongDan_danTocCongDan"] == "Thái"
    # Địa chỉ vẫn theo Đơn (thẻ in địa danh trước sáp nhập).
    assert values["CongDan_maPhuongXa"] == "Phường Tân Phong"

    other = {**CARD, "Cccd_HoTen": "NGUYỄN THỊ KHÁC", "Cccd_SoDinhDanh": "012199000009"}
    values = _values(mapper.enrich(_facts(**other))[0])
    assert values["CongDan_soCmnd"] == OWNER_ID and values["CongDan_ngayCapCmnd"] == "09/08/2021"
    assert "CongDan_danTocCongDan" not in values


def test_mapper_giay_uy_quyen_cua_nguoi_khac_khong_dung():
    fields, warnings = mapper.enrich(_facts(Uq_HoTen="Nguyễn Văn Khác", Uq_SoCccd="012199000001",
                                             ChungThuc_HoTen=None, ChungThuc_SoCccd=None))
    values = _values(fields)
    # Chỉ còn Đơn → số theo Đơn, không cảnh báo lệch; ngày cấp/nơi cấp không có nguồn.
    assert values["CongDan_soCmnd"] == DON_ID_LECH
    assert "CongDan_ngayCapCmnd" not in values
    assert not any("khác số" in w for w in warnings)


def test_mapper_xoa_o_cong_do_san_tru_khi_tai_khoan_la_chu_ho_so():
    fields, warnings = mapper.enrich(_facts(Don_DiaChi=None, Uq_DiaChi=None))
    cleared = {item["name"]: item for item in fields if item.get("clear")}
    assert cleared["CongDan_diaChi"]["markEmpty"] is True
    assert "HoSoOnline_ghiChu" not in cleared
    assert any("Số nhà/Đường" in w for w in warnings)

    options = {"formContext": {"identityNumber": OWNER_ID}}
    fields, _ = mapper.enrich(_facts(Don_DiaChi=None, Uq_DiaChi=None), options)
    assert not any(item.get("clear") for item in fields)


def test_schema_ui_va_o_khong_phat():
    fields, _ = mapper.enrich(_facts(**CARD))
    assert {item["name"] for item in fields} <= set(UI_COMP_BY_NAME)
    for name in ("HoSoOnline_veViec", "CongDan_fax", "CongDan_website", "CongDan_soGCNGP", "CongDan_maDMQuocGia"):
        assert name not in UI_COMP_BY_NAME
    assert {"Don_SoGiayTo", "Uq_SoCccd", "ChungThuc_SoCccd", "TepKienNghi_CacGiay"} <= ALLOWED


# ---------------------------------------------------------------- attach (đính nguyên tệp)

_DON = ("CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc Lập – Tự Do – Hạnh Phúc\nĐƠN ĐỀ NGHỊ\n(V/v thu hồi giấy chứng nhận quyền "
        "sử dụng đất)\nKính gửi UBND phường Tân Phong, tỉnh Lai Châu.\nTên tôi là: Lò Văn Mẫu")
_BANG = "BẢNG TỔNG HỢP ÁP GIÁ ĐỀN BÙ\nDự án: Khu tái định cư mẫu"
_UQ = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nGIẤY ỦY QUYỀN\nI/ BÊN ỦY QUYỀN\nÔng: Lò Văn Mẫu"
_CT = "Lời chứng chứng thực chữ ký của một người trong một giấy tờ, văn bản tại Trung tâm Phục vụ hành chính công"
_GCN_1 = ("IV. Những thay đổi sau khi cấp giấy chứng nhận\nCỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nGIẤY CHỨNG NHẬN\nQUYỀN SỬ "
          "DỤNG ĐẤT\nQUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT\nI. Người sử dụng đất")
_GCN_2 = "II - Thửa đất, nhà ở và tài sản khác gắn liền với đất\nIII - Sơ đồ thửa đất\nSố vào sổ cấp GCN: CH00001"
_CCCD = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nCĂN CƯỚC CÔNG DÂN\nHọ và tên / Full name:\nLÒ VĂN MẪU"


def _paged(pages: list[str]) -> str:
    return "\n".join(f"───── Trang {n + 1}/{len(pages)} ─────\n{text}" for n, text in enumerate(pages))


_TEXTS = {
    "don-de-nghi.pdf": _paged([_DON, _BANG, _UQ, _CT]),
    "giay-chung-nhan.pdf": _paged([_GCN_1, _GCN_2]),
    "cccd.pdf": _CCCD,
    "uy-quyen.pdf": _paged([_UQ, _CT]),
    "bien-lai.pdf": "Biên lai thu phí",
    "gop-ca-bo.pdf": _paged([_DON, _BANG, _GCN_1, _GCN_2]),
}


def _files(names: list[str], sizes: dict | None = None) -> list[dict]:
    out = []
    for name in names:
        size = (sizes or {}).get(name)
        data = base64.b64encode(b"x" * size).decode() if size else base64.b64encode(name.encode()).decode()
        out.append({"name": name, "type": "application/pdf", "dataUrl": f"data:application/pdf;base64,{data}"})
    return out


def _texts(names: list[str]) -> dict[int, str]:
    return {index: _TEXTS[name] for index, name in enumerate(names) if name in _TEXTS}


def test_bang_2_dong_tu_khoa_khong_chong_nhau():
    assert [slot["slotIndex"] for slot in planner.SLOTS] == [0, 1]
    assert planner.SLOTS[0]["slotName"].startswith("Giấy chứng nhận đã cấp (bản gốc)")
    assert planner.SLOTS[1]["slotName"].startswith("Văn bản kiến nghị việc cấp Giấy chứng nhận")
    for slot in planner.SLOTS:
        for keyword in slot["slotKeywords"]:
            owners = [other["slotIndex"] for other in planner.SLOTS if keyword in fold(other["slotName"])]
            assert owners == [slot["slotIndex"]], keyword


def test_ho_so_mau_gcn_dong_1_tep_kien_nghi_dong_2_khong_giay_to_khac():
    names = ["giay-chung-nhan.pdf", "don-de-nghi.pdf"]
    attachments, warnings, classified = planner.build_plan_items(_files(names), _texts(names))

    assert [(i["fileName"], i["slotIndex"], i["detectedType"]) for i in attachments] == [
        ("giay-chung-nhan.pdf", 0, "giay_chung_nhan"), ("don-de-nghi.pdf", 1, "van_ban_kien_nghi")]
    assert all(item["target"] == "fixed-slot" and item["tickRow"] for item in attachments)
    assert warnings == []
    assert {entry["source"] for entry in classified} == {"ocr"}
    AttachmentPlanResp.model_validate({"attachments": attachments})


def test_giay_rieng_le_vao_giay_to_khac():
    names = ["don-de-nghi.pdf", "giay-chung-nhan.pdf", "cccd.pdf", "uy-quyen.pdf", "bien-lai.pdf"]
    attachments, warnings, _ = planner.build_plan_items(_files(names), _texts(names))
    others = [(item["fileName"], item["componentName"]) for item in attachments if item["target"] == "new"]
    assert others == [("cccd.pdf", "Căn cước công dân"), ("uy-quyen.pdf", "Giấy ủy quyền"),
                      ("bien-lai.pdf", "bien-lai")]
    assert any("bien-lai.pdf" in w and "Giấy tờ khác" in w for w in warnings)


def test_llm_first_va_co_them_dong_kia():
    names = ["gop-ca-bo.pdf", "bien-lai.pdf"]
    attachments, warnings, classified = planner.build_plan_items(
        _files(names), _texts(names), {0: "van_ban_kien_nghi", 1: "other"}, {0: {"giay_chung_nhan"}},
        {1: "Biên lai thu phí lệ phí"})
    # Tệp gộp mở đầu bằng Đơn mà còn GCN → đính nguyên vào cả hai dòng.
    assert [(i["fileName"], i.get("slotIndex"), i["target"]) for i in attachments] == [
        ("gop-ca-bo.pdf", 0, "fixed-slot"), ("gop-ca-bo.pdf", 1, "fixed-slot"), ("bien-lai.pdf", None, "new")]
    assert attachments[2]["componentName"] == "Biên lai thu phí lệ phí"
    assert any("cả dòng đó" in w for w in warnings)
    assert classified[0]["source"] == "llm" and classified[0]["coThem"] == ["giay_chung_nhan"]


def test_du_phong_luat_do_tieu_de_tung_trang_khi_llm_im():
    names = ["gop-ca-bo.pdf"]
    attachments, _, _ = planner.build_plan_items(_files(names), _texts(names))
    assert [(i["slotIndex"], i["detectedType"]) for i in attachments] == [
        (0, "giay_chung_nhan"), (1, "van_ban_kien_nghi")]


def test_dong_da_co_tep_rieng_thi_khong_dinh_them_tep_gop():
    names = ["gop-ca-bo.pdf", "giay-chung-nhan.pdf"]
    attachments, _, _ = planner.build_plan_items(_files(names), _texts(names))
    assert [(i["fileName"], i["slotIndex"]) for i in attachments] == [
        ("giay-chung-nhan.pdf", 0), ("gop-ca-bo.pdf", 1)]


def test_ocr_rong_doan_theo_ten_tep():
    names = ["2dondenghimau_signed_1.pdf", "2giaychungnhanmau_signed_2.pdf"]
    attachments, _, classified = planner.build_plan_items(_files(names), {})
    assert [(item["fileName"], item["slotIndex"]) for item in attachments] == [
        ("2giaychungnhanmau_signed_2.pdf", 0), ("2dondenghimau_signed_1.pdf", 1)]
    assert {entry["source"] for entry in classified} == {"filename"}


def test_tep_qua_6mb_nen_duoc_thi_dinh_khong_thi_loai_trung_thi_bo():
    names = ["don-de-nghi.pdf", "giay-chung-nhan.pdf"]
    files = _files(names, {"don-de-nghi.pdf": 7 * 1024 * 1024, "giay-chung-nhan.pdf": 6_100_000})
    attachments, warnings, classified = planner.build_plan_items(files, _texts(names))
    assert [item["fileName"] for item in attachments] == ["giay-chung-nhan.pdf"]
    assert classified[0]["skipped"] is True
    assert any("vượt giới hạn 6 MB" in w and "don-de-nghi.pdf" in w for w in warnings)
    assert any("sát giới hạn 6 MB" in w and "6.100.000" in w for w in warnings)

    replaced = {"0": {"bytes": 5_500_000}}
    attachments, warnings, _ = planner.build_plan_items(files, _texts(names), replaced=replaced)
    assert [item["fileName"] for item in attachments] == ["giay-chung-nhan.pdf", "don-de-nghi.pdf"]
    assert any("đã nén" in w for w in warnings)

    twice = _files(["don-de-nghi.pdf", "don-de-nghi.pdf"])
    attachments, warnings, _ = planner.build_plan_items(twice, {0: _TEXTS["don-de-nghi.pdf"]})
    assert len(attachments) == 1 and any("trùng nội dung" in w for w in warnings)


# ---------------------------------------------------------------- attach (tách giấy tờ)

_PAGES = [_DON, _BANG, _UQ, _CT, _GCN_1, _GCN_2]


def _pdf_data_url(pages: int) -> str:
    with fitz.open() as doc:
        for n in range(pages):
            doc.new_page().insert_text((72, 72), f"page {n + 1}")
        data = doc.tobytes()
    return "data:application/pdf;base64," + base64.b64encode(data).decode("ascii")


@pytest.fixture
def gia_lap(monkeypatch):
    """OCR giả: tệp gộp 6 trang (Đơn, bảng áp giá, ủy quyền, lời chứng thực, GCN 2 trang); tệp con lấy chữ nạp sẵn.
    LLM phân loại trả rỗng → planner dự phòng theo tiêu đề."""
    original = _pdf_data_url(len(_PAGES))
    calls = {"chia_giay": 0}

    async def fake_ocr(files, **_):
        return [{"name": f.get("name"),
                 "text": ocr.preset_text(f.get("dataUrl")) or (_paged(_PAGES) if f.get("dataUrl") == original else "")}
                for f in files]

    async def fake_chat(*_a, **_k):
        return "{}"

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(llm_client, "chat", fake_chat)
    files = [FileItem(name="ho_so_gop.pdf", type="application/pdf", dataUrl=original, role="other")]
    return files, calls


def _chia(monkeypatch, calls, documents):
    async def fake_chia_giay(pages_by_file, system_prompt):
        calls["chia_giay"] += 1
        if isinstance(documents, Exception):
            raise documents
        return documents

    monkeypatch.setattr(split_engine, "chia_giay", fake_chia_giay)


def test_bat_tach_chia_dung_dong_khong_sot_trang(gia_lap, monkeypatch):
    files, calls = gia_lap
    _chia(monkeypatch, calls, [
        {"fileIndex": 0, "pages": [1], "docType": "giay_to", "documentName": "Đơn đề nghị"},
        {"fileIndex": 0, "pages": [2], "docType": "giay_to", "documentName": "Bảng tổng hợp áp giá đền bù"},
        {"fileIndex": 0, "pages": [3, 4], "docType": "giay_to", "documentName": "Giấy ủy quyền"},
        {"fileIndex": 0, "pages": [5, 6], "docType": "giay_to", "documentName": "Giấy chứng nhận"},
    ])
    result = asyncio.run(dispatcher.plan(files, {"splitDocuments": True}))
    items = result["attachments"]

    assert calls["chia_giay"] == 1
    AttachmentPlanResp.model_validate({"attachments": items})
    rows = {(i["target"], i.get("slotIndex"), i.get("componentName")): i["sourceSegments"] for i in items}
    assert rows[("fixed-slot", 0, planner.SLOTS[0]["slotName"])] == [{"fileIndex": 0, "pageIndexes": [4, 5]}]
    assert rows[("fixed-slot", 1, planner.SLOTS[1]["slotName"])] == [{"fileIndex": 0, "pageIndexes": [0]}]
    assert rows[("new", None, "Giấy ủy quyền")] == [{"fileIndex": 0, "pageIndexes": [2, 3]}]
    pages = sorted(p for i in items for s in i["sourceSegments"] for p in s["pageIndexes"])
    assert pages == [0, 1, 2, 3, 4, 5]


def test_tat_tach_dinh_nguyen_tep(gia_lap, monkeypatch):
    files, calls = gia_lap
    _chia(monkeypatch, calls, AssertionError("tắt tách thì không được chia trang"))
    for options in ({}, {"splitDocuments": False}, {"splitDocuments": "true"},
                    {"splitDocuments": True, "supportsSourceSegments": False}):
        items = asyncio.run(dispatcher.plan(files, options))["attachments"]
        assert all("sourceSegments" not in item for item in items), options
        # Tệp gộp mở đầu bằng Đơn, các trang sau có GCN → cả hai dòng nhận nguyên tệp.
        assert [(item["slotIndex"], item["fileIndex"]) for item in items] == [(0, 0), (1, 0)], options
    assert calls["chia_giay"] == 0


def test_tach_loi_quay_ve_dinh_nguyen_tep(gia_lap, monkeypatch):
    files, calls = gia_lap
    _chia(monkeypatch, calls, RuntimeError("LLM hỏng"))
    result = asyncio.run(dispatcher.plan(files, {"splitDocuments": True}))
    items = result["attachments"]
    assert calls["chia_giay"] == 1
    assert items and all("sourceSegments" not in item and item["fileIndex"] == 0 for item in items)
    assert any("đính nguyên tệp" in e for e in result["errors"])


# ---------------------------------------------------------------- registry + trợ lý


def test_registry_va_ke_khai_links_cung_key():
    procedure = get_procedure(KEY)
    assert procedure["label"].startswith("[Lai Châu]")
    assert procedure["hasAttachmentStep"] is True and procedure["supportsSplitDocuments"] is True
    assert "6 MB" in procedure["uploadHint"]
    assert callable(get_pipeline(KEY)) and callable(get_attach_pipeline(KEY))

    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "1.115586" and link["needsAgencySelect"] is True
    assert link["label"].startswith("Lai Châu - ")
    assert not link.get("provinceOnlyAgency") and not link.get("selectSo")
    # Trang nộp in "1.115586 - <tên thủ tục>": đủ mọi cụm nhận diện; bản Lào Cai 1.115687 cùng tên thì không khớp.
    page = ("Một phần 1.115586 - Thu hồi Giấy chứng nhận đã cấp lần đầu không đúng quy định của pháp luật đất đai do "
            "người sử dụng đất, chủ sở hữu tài sản gắn liền với đất phát hiện và cấp lại Giấy chứng nhận sau khi thu hồi")
    phrases = procedure["detect"]["textIncludes"]
    assert all(fold(p) in fold(page) for p in phrases)
    assert not all(fold(p) in fold(page.replace("1.115586", "1.115687")) for p in phrases)
    assert procedure["detect"]["urlScope"] == ["dichvucong.laichau.gov.vn"]


def test_tro_ly_cung_key_va_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(KEY)
    assert procedure["provinceOnly"] == ["laichau"]
    assert procedure["laiChauFeeStep"] and procedure["agencyProvince"] == "Lai Châu"
    assert procedure["supportsSplitDocuments"] is True
    assert procedure["detect"] == get_procedure(KEY)["detect"]
    assert procedure["keKhaiUrl"] == next(item["url"] for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert get_procedure(KEY)["label"] == "[Lai Châu] " + procedure["label"]
    assert handfree.get_pipeline(KEY) is get_pipeline(KEY)
    assert handfree.get_attach_pipeline(KEY) is get_attach_pipeline(KEY)
    assert handfree.is_allowed_in_province(procedure, "laichau")
    assert not handfree.is_allowed_in_province(procedure, "bacninh")
    assert "Lai Châu" not in procedure["shortLabel"]
    assert {doc["key"] for doc in procedure["requiredDocs"] if not doc.get("optional")} == {"gcn", "kien_nghi"}
    assert PROCEDURE_HMONG[KEY] and PROCEDURE_HINTS[KEY]
