"""1.115148 Bắc Ninh — tính hoặc tính lại tiền sử dụng đất (NĐ 50/2026), cổng dichvucong.bacninh.gov.vn, chỉ đính kèm.

Đính kèm: Văn bản đề nghị → thành phần TP-G12.00011111 dòng Bản chính; giấy khác → "File đính kèm khác". Khối ủy quyền
(nút "Điền thông tin người ủy quyền" / lượt ủy quyền của trợ lý) = chủ hồ sơ (người đề nghị mục I). Dữ liệu dưới đây là
dữ liệu bịa. Ca tách giấy tờ nằm ở test_bac_ninh_tach_giay_to.py.
"""

import json
from pathlib import Path

import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.channels.handfree import procedure_registry as handfree_registry
from app.channels.handfree.chat import script_mong
from app.channels.handfree.chat.procedure_picker import prompt as picker_prompt
from app.dashboard import categories
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_bac_ninh import process as process_mod
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_bac_ninh.attach.dinh_kem_khong_tach import planner
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_bac_ninh.handfree import field_review
from app.process.schemas import FileItem
from app.procedures import registry
from app.services import ocr as ocr_service
from app.services.llm import client as llm_client

KEY = "tinh-tien-su-dung-dat-nd-50-2026-bac-ninh"
MA = "TP-G12.00011111"

VAN_BAN = (
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\nVĂN BẢN ĐỀ NGHỊ\n"
    "TÍNH HOẶC TÍNH LẠI TIỀN SỬ DỤNG ĐẤT\n(Theo quy định tại khoản 2 Điều 12 Nghị định số 50/2026/NĐ-CP)\n"
    "I. THÔNG TIN NGƯỜI SỬ DỤNG ĐẤT (NGƯỜI ĐỀ NGHỊ)\n1. Họ và tên: NGUYỄN VĂN MẪU\n"
    "II. THÔNG TIN VỀ THỬA ĐẤT ĐỀ NGHỊ TÍNH LẠI\n4. Giấy chứng nhận quyền sử dụng đất số phát hành AA 000001\n"
    "6. Thông báo nộp tiền sử dụng đất số 01/TB-TCS\n"
    "VI. TÀI LIỆU KÈM THEO (1) Giấy chứng nhận; (2) Quyết định; (3) Thông báo nộp tiền\nNGƯỜI ĐỀ NGHỊ"
)
THONG_BAO = "CƠ QUAN THUẾ\nTHÔNG BÁO NỘP TIỀN SỬ DỤNG ĐẤT\nSố: 01/TB-TCS\nNgười nộp: Nguyễn Văn Mẫu"
CHUNG_TU = "GIẤY NỘP TIỀN VÀO NGÂN SÁCH NHÀ NƯỚC\nSố: 0000001\nNội dung: nộp tiền sử dụng đất"
GCN = "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT\nSố phát hành AA 000001"
QUYET_DINH = "ỦY BAN NHÂN DÂN XÃ MẪU\nQUYẾT ĐỊNH\nVề việc cho phép chuyển mục đích sử dụng đất"
UY_QUYEN = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nGIẤY ỦY QUYỀN\nBÊN ỦY QUYỀN (bên A): Nguyễn Văn Mẫu"
CCCD = "CĂN CƯỚC CÔNG DÂN\nSố định danh cá nhân 001090000001\nCó giá trị đến 01/01/2040\nNơi thường trú: Thôn Mẫu"


def _file(name: str) -> FileItem:
    return FileItem(name=name, type="application/pdf", dataUrl="data:application/pdf;base64,AAAA", role="attachment")


def _mock(monkeypatch, texts: dict[str, str], llm_reply: str | Exception = "{}"):
    async def fake_ocr(files, **_):
        return [{"name": f["name"], "text": texts.get(f["name"], "")} for f in files]

    async def fake_chat(messages, **_):
        if isinstance(llm_reply, Exception):
            raise llm_reply
        return llm_reply

    monkeypatch.setattr(ocr_service, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(llm_client, "chat", fake_chat)


# --------------------------------------------------------------------------------------
# Khai báo
# --------------------------------------------------------------------------------------
def test_link_ke_khai_va_registry_chi_dinh_kem():
    links = json.loads(Path("app/procedures/data/ke_khai_links.json").read_text(encoding="utf-8"))
    items = links if isinstance(links, list) else next(iter(links.values()))
    link = next(i for i in items if i["key"] == KEY)
    assert link["code"] == "1.115148" and link["needsAgencySelect"] is True
    assert not link.get("selectSo") and not link.get("provinceOnlyAgency")  # UBND xã tiếp nhận: Tỉnh + Phường/Xã

    proc = registry.get_procedure(KEY)
    assert proc["mode"] == "attach"
    assert proc["supportsSplitDocuments"] is True
    assert proc["detect"]["urlScope"] == ["dichvucong.bacninh.gov.vn"]
    assert proc["detect"]["urlIncludes"] == ["maThuTucHanhChinh=1.115148"]
    assert registry.get_pipeline(KEY).__module__.endswith("tinh_tien_su_dung_dat_nd_50_2026_bac_ninh.process")
    assert registry.get_attach_pipeline(KEY).__module__.endswith(
        "tinh_tien_su_dung_dat_nd_50_2026_bac_ninh.attach.planner")
    assert categories.BY_CODE["1.115148"] == "nong-nghiep-moi-truong"


def test_extension_auto_fill_co_nut_dien_nguoi_uy_quyen():
    popup = Path("../auto-fill-hcc-extension/popup.js")
    if not popup.exists():
        pytest.skip("không có thư mục extension cạnh backend")
    text = popup.read_text(encoding="utf-8")
    start = text.index("const BAC_NINH_AUTHORIZED_PERSON_CONFIG")
    assert f'["{KEY}", {{' in text[start:text.index("]);", start)]


# --------------------------------------------------------------------------------------
# Đính kèm — chế độ không tách
# --------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_luat_tieu_de_khi_llm_khong_tra(monkeypatch):
    texts = {"1.pdf": VAN_BAN, "2.pdf": THONG_BAO, "3.pdf": CHUNG_TU, "4.pdf": GCN, "5.pdf": QUYET_DINH,
             "6.pdf": UY_QUYEN, "7.pdf": CCCD}
    _mock(monkeypatch, texts)
    res = await planner.plan([_file(n) for n in texts], {}, None)
    AttachmentPlanResp.model_validate({"attachments": res["attachments"]})

    labels = [c["label"] for c in res["extracted"]["classified"]]
    assert labels == ["van_ban_de_nghi", "thong_bao_nop_tien", "chung_tu_nop_tien", "gcn", "quyet_dinh", "uy_quyen",
                      "cccd"]
    van_ban = res["attachments"][0]
    assert (van_ban["target"], van_ban["componentName"], van_ban["slotKey"]) == ("existing", MA, "banChinh")
    # Văn bản đề nghị nhắc tên GCN / thông báo trong thân bài vẫn là Văn bản đề nghị; giấy khác → File đính kèm khác.
    assert all(a["target"] == "supplementary" and a["componentName"] == "" for a in res["attachments"][1:])
    assert not res["errors"]
    names = [a["documentName"] for a in res["attachments"]]
    assert len(set(names)) == len(names) and all(len(n) <= 45 for n in names)


@pytest.mark.asyncio
async def test_llm_phan_loai_la_chinh(monkeypatch):
    reply = json.dumps({"documents": [
        {"index": 0, "label": "van_ban_de_nghi", "documentName": "Văn bản đề nghị tính lại tiền sử dụng đất"},
        {"index": 1, "label": "gcn", "documentName": "Giấy chứng nhận quyền sử dụng đất"},
    ]}, ensure_ascii=False)
    _mock(monkeypatch, {"a.pdf": "trang scan mờ", "b.pdf": "trang scan mờ"}, reply)
    res = await planner.plan([_file("a.pdf"), _file("b.pdf")], {}, None)
    assert [a["componentName"] for a in res["attachments"]] == [MA, ""]
    assert [c["routeSrc"] for c in res["extracted"]["classified"]] == ["llm", "llm"]


@pytest.mark.asyncio
async def test_llm_loi_van_xep_theo_chu_va_ten_tep(monkeypatch):
    _mock(monkeypatch, {"van-ban-de-nghi.pdf": "", "cccd.jpg.pdf": "", "x.pdf": VAN_BAN}, RuntimeError("LLM sập"))
    res = await planner.plan([_file("van-ban-de-nghi.pdf"), _file("cccd.jpg.pdf"), _file("x.pdf")], {}, None)
    assert [c["label"] for c in res["extracted"]["classified"]] == ["van_ban_de_nghi", "cccd", "van_ban_de_nghi"]
    assert any("LLM sập" in e for e in res["errors"])


@pytest.mark.asyncio
async def test_thieu_van_ban_de_nghi_canh_bao(monkeypatch):
    _mock(monkeypatch, {"tb.pdf": THONG_BAO, "cccd.pdf": CCCD})
    res = await planner.plan([_file("tb.pdf"), _file("cccd.pdf")], {}, None)
    assert planner.THIEU_VAN_BAN in res["errors"]
    assert all(a["target"] == "supplementary" for a in res["attachments"])


# --------------------------------------------------------------------------------------
# Khối "Thông tin trong trường hợp được ủy quyền"
# --------------------------------------------------------------------------------------
def _fake_runner(monkeypatch, raw: dict, seen: dict):
    async def fake_run(files_by_role, **kw):
        seen.update(kw)
        return {"fields": [{"name": k, "value": v} for k, v in raw.items()], "errors": []}

    monkeypatch.setattr(process_mod.runner, "run", fake_run)


@pytest.mark.asyncio
async def test_khoi_uy_quyen_la_chu_ho_so(monkeypatch):
    seen: dict = {}
    _fake_runner(monkeypatch, {
        "ChuHoSo_HoTen": "Nguyễn Văn Mẫu", "ChuHoSo_GioiTinh": "Nam", "ChuHoSo_SoDinhDanh": "001 090 000001",
        "ChuHoSo_NgaySinh": "15/08/1990", "ChuHoSo_NgayCap": "10/05/2021",
        "ChuHoSo_NoiCap": "Cục Cảnh sát QLHC về TTXH", "ChuHoSo_DienThoai": "0900 000 111",
        "ChuHoSo_ThuongTru": {"quocGia": "Việt Nam", "tinh": "Bắc Ninh", "xa": "Phường Mẫu", "chiTietDuoiXa": "Thôn Mẫu"},
    }, seen)
    res = await process_mod.run({"attachment": []}, {"purpose": "authorized_person"})
    got = {f["name"]: f["value"] for f in res["fields"]}
    assert got["doiTuongKhachoTen"] == "Nguyễn Văn Mẫu"
    assert got["doiTuongKhacsoDinhDanh"] == "001090000001"
    assert got["doiTuongKhacnoiCap"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert got["doiTuongKhacsoDienThoai"] == "0900000111"
    assert got["doiTuongKhactinhThanhId"] == "Bắc Ninh" and got["doiTuongKhacphuongXaId"] == "Phường Mẫu"
    assert got["doiTuongKhacdiaChiChiTiet"] == "Thôn Mẫu"
    assert "authorizedSubject" not in res  # dưới 60 tuổi → loại mặc định của registry
    assert "NGƯỜI ĐỀ NGHỊ" in seen["extra_rules"] and "bên B" in seen["extra_rules"]


@pytest.mark.asyncio
async def test_khoi_uy_quyen_nguoi_cao_tuoi_va_thieu_cccd(monkeypatch):
    _fake_runner(monkeypatch, {"ChuHoSo_HoTen": "Trần Thị Mẫu", "ChuHoSo_SoDinhDanh": "001050000001",
                               "ChuHoSo_NgaySinh": "01/01/1950"}, {})
    res = await process_mod.run({"attachment": []}, {})
    assert res["authorizedSubject"] == "Người cao tuổi"

    _fake_runner(monkeypatch, {"ChuHoSo_HoTen": "Trần Thị Mẫu"}, {})
    res = await process_mod.run({"attachment": []}, {"purpose": "authorized_person"})
    assert res["fields"] == [] and any("CCCD" in e for e in res["errors"])


# --------------------------------------------------------------------------------------
# Trợ lý
# --------------------------------------------------------------------------------------
def test_len_tro_ly_bac_ninh():
    proc = next(p for p in handfree_registry.PROCEDURES if p["key"] == KEY)
    assert proc["mode"] == "attach" and proc["samePageAttach"] is True
    assert proc["provinceOnly"] == ["bacninh"]
    assert proc["supportsSplitDocuments"] is True
    assert proc["agencyProvince"] == "Bắc Ninh" and proc["needsAgencySelect"] is True
    assert not proc.get("agencyProvinceOnly") and not proc.get("agencySoFirst")
    assert proc["bacNinhTabFlow"]["twoTabs"] is True
    assert proc["bacNinhAuthorizedPerson"]["subjectOption"] == "Cá nhân khác là Công dân Việt Nam"
    assert proc["detect"]["urlIncludes"] == ["maThuTucHanhChinh=1.115148"]
    assert handfree_registry._HOAN_THIEN_THEO_TINH[KEY] == frozenset({"bacninh"})
    assert KEY in picker_prompt.PROCEDURE_HINTS and KEY in script_mong.PROCEDURE_HMONG
    assert field_review.PROCEDURE_KEYS == (KEY,) and field_review.REQUIRED == ()
