"""Giải quyết chế độ mai táng phí đối với thanh niên xung phong thời kỳ chống Pháp (Bộ Nội vụ, 2.002308).

Dữ liệu trong test là dữ liệu giả."""

import asyncio
import base64

import fitz
import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach import planner as split_engine
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach import planner as khung
from app.pipelines.giai_quyet_che_do_mai_tang_thanh_nien_xung_phong_thoi_ky_chong_phap.attach import planner as dieu_phoi
from app.pipelines.giai_quyet_che_do_mai_tang_thanh_nien_xung_phong_thoi_ky_chong_phap.attach.dinh_kem_khong_tach import (
    planner as khong_tach,
)
from app.pipelines.giai_quyet_che_do_mai_tang_thanh_nien_xung_phong_thoi_ky_chong_phap.process import mapper, runner
from app.pipelines.giai_quyet_che_do_mai_tang_thanh_nien_xung_phong_thoi_ky_chong_phap.process.schema import (
    UI_COMP_BY_NAME,
)
from app.procedures import registry
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.process.schemas import FileItem
from app.services import ocr as ocr_service

KEY = "giai-quyet-che-do-mai-tang-thanh-nien-xung-phong-thoi-ky-chong-phap"
_NGUOI_NHAN = {"formContext": {"applicantFullname": "Trần Văn Nhận", "applicantIdentityNumber": "001086000011"}}
_NOP_THAY = {"formContext": {"applicantFullname": "Lê Thị Nộp", "applicantIdentityNumber": "001190000022"}}
_THEO_TO_KHAI = {**_NOP_THAY, "submitterMode": "owner_as_submitter"}
_DONG = {i: row["componentName"] for i, row in khong_tach.ROWS.items()}


def _values(**overrides):
    values = {
        "MauBanKhai": "Mẫu số 03",
        "ChuHoSo_HoTen": "TRẦN VĂN NHẬN",
        "ChuHoSo_SoDinhDanh": "001086000011",
        "ChuHoSo_NgaySinh": "5/8/1986",
        "ChuHoSo_GioiTinh": "Nam",
        "ChuHoSo_NgayCap": "22/4/2021",
        "ChuHoSo_NoiCap": "Cục trưởng Cục Cảnh sát QLHC về TTXH",
        "ChuHoSo_NoiThuongTru": {"quocGia": "Việt Nam", "tinh": "Thái Nguyên", "xa": "Xã Mẫu Sơn",
                                 "chiTietDuoiXa": "Tổ dân phố Mẫu"},
        "ChuHoSo_DienThoai": "0900 000 111",
        "ChuHoSo_QuanHe": "Con đẻ (con trai cả)",
        "TNXP_HoTen": "TRẦN VĂN MẪU",
        "TNXP_NgaySinh": "12/3/1932",
        "TNXP_SoDinhDanh": "001032000099",
        "TNXP_NgayChet": "02/12/2026",
        "TNXP_SoGiayChungTu": "Số: 15/TLKT",
        "TNXP_NgayCapGiayChungTu": "03/12/2026",
        "TNXP_NoiCapGiayChungTu": "UBND xã Mẫu Sơn, tỉnh Thái Nguyên",
        "TNXP_SoTheBHYT": "CK 2 19 0000000001",
        "TNXP_TinhCapBHYT": "Bảo hiểm y tế tỉnh Bắc Giang",
        "TNXP_NgayCapBHYT": "5/1/2026",
        "HoSoDinhKem": [
            {"tenGiayTo": "Bản khai Mẫu số 03", "loaiBan": "Bản chính"},
            {"tenGiayTo": "Trích lục khai tử số 15/TLKT ngày 03/12/2026 của UBND xã Mẫu Sơn",
             "loaiBan": "Bản sao có chứng thực"},
            {"tenGiayTo": "Giấy tiếp nhận hồ sơ và hẹn trả kết quả", "loaiBan": "Bản chính"},
            {"tenGiayTo": "Căn cước công dân", "loaiBan": "Bản sao"},
        ],
    }
    values.update(overrides)
    return {k: v for k, v in values.items() if v is not None}


def _run(values, options=None):
    fields, warnings = mapper.enrich([{"name": k, "value": v} for k, v in values.items()], options)
    by_key = {(f["name"], f.get("occurrence")): f["value"] for f in fields}
    return fields, by_key, warnings


def test_registry_wires_key_from_ke_khai_links():
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "2.002308" and link["url"].endswith("019d2bfb-4a52-722d-90e3-4cafef5d497c")
    assert link["needsAgencySelect"] is True and not link.get("selectSo")
    proc = registry.get_procedure(KEY)
    assert proc["label"] == link["label"]
    assert proc["supportsSplitDocuments"] is True and proc["hasAttachmentStep"] is True
    assert registry.get_pipeline(KEY) is not None and registry.get_attach_pipeline(KEY) is not None
    assert dieu_phoi.__name__.split(".")[2] == KEY.replace("-", "_")


def test_th_a_mau_03_dien_du_cac_khoi_dung_occurrence():
    fields, got, warnings = _run(_values(), _NGUOI_NHAN)
    assert fields[0] == {"name": "data[isOwnerDossierCheck]", "comp": "dom-checkbox", "value": True}
    # Khối Người nộp (occurrence 0): cổng khoá họ tên / CCCD, ngày sinh đổ sẵn → không phát; giới tính sửa "Nữ" mặc định.
    assert ("data[fullname]", 0) not in got and ("data[identityNumber]", 0) not in got and ("data[birthday]", 0) not in got
    assert got[("data[gender]", 0)] == "Nam" and got[("data[identityDate]", 0)] == "22/04/2021"
    assert got[("data[idIssuePlace]", None)] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert got[("data[province]", 0)] == "Tỉnh Thái Nguyên" and got[("data[address]", 0)] == "Tổ dân phố Mẫu"
    assert got[("data[phoneNumber]", None)] == "0900000111"
    # Chủ hồ sơ = người nhận trợ cấp.
    assert got[("data[chonDoiTuong1]", None)] == "Cá nhân" and got[("data[ownerFullname]", None)] == "TRẦN VĂN NHẬN"
    assert got[("data[ownerBirthday]", None)] == "05/08/1986" and got[("data[ownerPhoneNumber]", None)] == "0900000111"
    assert got[("data[ghiChu]", None)] == (
        "Đề nghị giải quyết chế độ trợ cấp mai táng đối với thanh niên xung phong thời kỳ chống Pháp TRẦN VĂN MẪU (sinh "
        "12/03/1932, chết ngày 02/12/2026); người nhận trợ cấp: TRẦN VĂN NHẬN – con đẻ")
    # Hồ sơ kèm theo: bản khai Mẫu 03 đứng đầu, không đưa CCCD / giấy tiếp nhận hồ sơ.
    assert "Mẫu số 03" in got[("data[hoSoDinhKem][0][textField1]", None)]
    assert got[("data[hoSoDinhKem][1][textField1]", None)].startswith("Trích lục khai tử số 15/TLKT")
    assert got[("data[hoSoDinhKem][1][textField2]", None)] == "Bản sao"
    assert ("data[hoSoDinhKem][2][textField1]", None) not in got
    # Thanh niên xung phong đã chết.
    assert got[("data[HoTenTNXP]", None)] == "TRẦN VĂN MẪU" and got[("data[NgaySinhTNXP]", None)] == "12/03/1932"
    assert got[("data[LoaiGiayToTNXP]", None)] == "Thẻ căn cước công dân"
    assert got[("data[SoGiayToTNXP]", None)] == "001032000099" and got[("data[NgayChetTNXP]", None)] == "02/12/2026"
    assert got[("data[gktSo]", None)] == "15/TLKT" and got[("data[gktNgay]", None)] == "03/12/2026"
    assert got[("data[gktCoQuanCap]", None)] == "Ủy ban nhân dân xã Mẫu Sơn, tỉnh Thái Nguyên"
    # Thẻ BHYT (Mẫu 03): số viết liền, tỉnh cũ đổi sang tỉnh hiện hành, ô tỉnh = data[province] occurrence 1.
    assert got[("data[bhytSo]", None)] == "CK2190000000001" and got[("data[bhytNgayCap]", None)] == "05/01/2026"
    assert got[("data[province]", 1)] == "Thành phố Bắc Ninh"
    # Cá nhân nhận trợ cấp: key trùng khối Người nộp → occurrence 1.
    assert got[("data[fullname]", 1)] == "TRẦN VĂN NHẬN" and got[("data[birthday]", 1)] == "05/08/1986"
    assert got[("data[identityNumber]", 1)] == "001086000011" and got[("data[identityDate]", 1)] == "22/04/2021"
    assert got[("data[LoaiGiayToNTC]", None)] == "Thẻ căn cước công dân"
    assert got[("data[identityAgency]", None)] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert got[("data[QuanHe]", None)] == "Con đẻ"
    assert all(f["name"] in UI_COMP_BY_NAME for f in fields)
    assert warnings == []


def test_th_b_mau_04_khong_dien_bhyt_va_ho_so_kem_theo_mau_04():
    values = _values(MauBanKhai="04", HoSoDinhKem=[
        {"tenGiayTo": "Bản khai Mẫu số 04", "loaiBan": "Bản chính"},
        {"tenGiayTo": "Giấy chứng nhận là thanh niên xung phong số 1/GCN-TĐTN của Tỉnh đoàn Mẫu", "loaiBan": "Bản sao"},
        {"tenGiayTo": "Trích lục khai tử số 15/TLKT", "loaiBan": "Bản sao"},
    ])
    _, got, warnings = _run(values, _NGUOI_NHAN)
    assert not any(name in ("data[bhytSo]", "data[bhytNgayCap]") for name, _ in got)
    assert ("data[province]", 1) not in got, "TH b không hưởng BHYT → để trống ô tỉnh cấp thẻ"
    assert "Mẫu số 04" in got[("data[hoSoDinhKem][0][textField1]", None)]
    assert got[("data[hoSoDinhKem][1][textField1]", None)].startswith("Giấy chứng nhận là thanh niên xung phong")
    assert got[("data[hoSoDinhKem][2][textField2]", None)] == "Bản sao"
    assert not any("BHYT" in w for w in warnings)


def test_mau_ban_khai_suy_tu_the_bhyt_hoac_bang_ho_so():
    assert mapper.mau_ban_khai({"MauBanKhai": "Mẫu số 04"}) == "04"
    assert mapper.mau_ban_khai({"TNXP_SoTheBHYT": "CK2190000000001"}) == "03"
    assert mapper.mau_ban_khai({"HoSoDinhKem": [{"tenGiayTo": "Bản khai Mẫu số 04 Thông tư 21"}]}) == "04"
    assert mapper.mau_ban_khai({}) == ""


def test_nop_thay_khong_co_giay_to_chi_sua_gioi_tinh_theo_so():
    _, got, warnings = _run(_values(), _NOP_THAY)
    assert got[("data[gender]", 0)] == "Nữ"
    assert not any(occ == 0 and name != "data[gender]" for name, occ in got)
    assert ("data[phoneNumber]", None) not in got, "số điện thoại là của người nhận trợ cấp"
    assert got[("data[fullname]", 1)] == "TRẦN VĂN NHẬN"
    assert any("Người nộp khác người nhận trợ cấp" in w for w in warnings)


def test_theo_to_khai_mo_khoa_o_tai_khoan_va_xoa_ngay_sinh_khi_thieu():
    fields, got, warnings = _run(_values(), _THEO_TO_KHAI)
    by_occ = {(f["name"], f.get("occurrence")): f for f in fields}
    assert fields[0]["value"] is True
    for name, value in (("data[fullname]", "TRẦN VĂN NHẬN"), ("data[identityNumber]", "001086000011"),
                        ("data[birthday]", "05/08/1986")):
        assert by_occ[(name, 0)]["value"] == value and by_occ[(name, 0)]["enableInput"] is True, name
    assert any("Lấy người nộp theo tờ khai" in w and "Lê Thị Nộp" in w for w in warnings)

    fields, _, _ = _run(_values(ChuHoSo_NgaySinh=None), _THEO_TO_KHAI)
    for occurrence in (0, 1):  # cổng kéo ngày sinh tài khoản vào cả hai ô
        birthday = next(f for f in fields if f["name"] == "data[birthday]" and f.get("occurrence") == occurrence)
        assert birthday["clear"] is True and birthday["markEmpty"] is True and birthday["value"] == ""


def test_khong_co_cccd_nguoi_nhan_thi_canh_bao_dia_chi_noi_cap():
    values = _values(ChuHoSo_NoiThuongTru=None, ChuHoSo_DienThoai=None, ChuHoSo_NoiCap=None, ChuHoSo_NgayCap=None)
    _, got, warnings = _run(values, _NGUOI_NHAN)
    assert ("data[province]", 0) not in got and ("data[identityAgency]", None) not in got
    assert got[("data[province]", 1)] == "Thành phố Bắc Ninh", "ô tỉnh BHYT không lẫn với địa chỉ người nộp"
    text = " ".join(warnings)
    assert "nơi cư trú" in text and "số điện thoại" in text and "Nơi cấp" in text


_MAU_03_OCR = (
    "Mẫu số 03 Thông tư số 21/2026/TT-BNV\nCỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nBẢN KHAI CỦA CÁ NHÂN HOẶC TỔ CHỨC\nĐỀ "
    "NGHỊ GIẢI QUYẾT CHẾ ĐỘ TRỢ CẤP MAI TÁNG ĐỐI VỚI\nTHANH NIÊN XUNG PHONG ĐÃ CHẾT\nHọ và tên thanh niên xung phong: "
    "TRẦN VĂN MẪU\nSố định danh cá nhân: 0\n0\n1\n0\n3\n2\n0\n0\n0\n0\n9\n9\nChết ngày 02 tháng 12 năm 2026\nTheo Giấy "
    "chứng tử số: 15/TLKT, ngày 03 tháng 12 năm 2026\nSố thẻ bảo hiểm y tế: CK 2 19 0000000001\nHọ tên cá nhân (hoặc tên "
    "tổ chức) nhận trợ cấp mai táng: TRẦN VĂN NHẬN\nSố định danh cá nhân: 0\n0\n1\n0\n8\n6\n0\n0\n0\n0\n1\n1\nQuan hệ "
    "với thanh niên xung phong: Con đẻ\nMẫu Sơn, ngày 05 tháng 12 năm 2026\nXác nhận của UBND cấp xã"
)
_MAU_04_OCR = _MAU_03_OCR.replace("Mẫu số 03", "Mẫu số 04").replace(
    "Số thẻ bảo hiểm y tế: CK 2 19 0000000001\n",
    "thuộc đơn vị thanh niên xung phong: Đại đội Mẫu\nĐược công nhận là thanh niên xung phong thời kỳ kháng chiến "
    "chống Pháp theo giấy tờ sau: Giấy chứng nhận số 1/GCN-TĐTN\n")
_GCN_OCR = ("TỈNH ĐOÀN MẪU\nSố: 1/GCN-TĐTN\nCỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nGIẤY CHỨNG NHẬN LÀ THANH NIÊN XUNG PHONG "
            "hoàn thành nhiệm vụ trong kháng chiến chống Pháp\nÔng (bà): TRẦN VĂN MẪU\nBẢN SAO CHỨNG THỰC")
_TRICH_LUC_OCR = ("ỦY BAN NHÂN DÂN XÃ MẪU SƠN\nSố: 15/TLKT\nCỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nTRÍCH LỤC KHAI TỬ\nHọ, "
                  "chữ đệm, tên: TRẦN VĂN MẪU\nCHỨNG THỰC BẢN SAO ĐÚNG VỚI BẢN CHÍNH")
_TIEP_NHAN_OCR = ("ỦY BAN NHÂN DÂN XÃ MẪU SƠN\nTRUNG TÂM PHỤC VỤ HÀNH CHÍNH CÔNG\nMã hồ sơ: 000.00.00.H00-0001\nGIẤY TIẾP "
                  "NHẬN HỒ SƠ VÀ HẸN TRẢ KẾT QUẢ\nThành phần hồ sơ nộp gồm: Bản khai; Trích lục khai tử số 15/TLKT")
_CCCD_OCR = "CĂN CƯỚC CÔNG DÂN Số / No.: 001086000011 Họ và tên / Full name: TRẦN VĂN NHẬN"


def test_context_khoanh_hai_phan_va_ghep_so_dinh_danh_tach_dong():
    docs = [{"text": _MAU_03_OCR}]
    own = asyncio.run(runner._context(docs, _NGUOI_NHAN))
    assert 'result="owner_match"' in own, "số định danh in mỗi chữ số một ô vẫn khớp tài khoản"
    tnxp = own.split("<thanh_nien_xung_phong_ocr", 1)[1].split("</thanh_nien_xung_phong_ocr>", 1)[0]
    assert "TRẦN VĂN MẪU" in tnxp and "TRẦN VĂN NHẬN" not in tnxp
    recipient = own.split("<nguoi_nhan_tro_cap_ocr", 1)[1]
    assert "TRẦN VĂN NHẬN" in recipient and "Xác nhận của UBND" not in recipient
    assert 'result="khong_giay_to"' in asyncio.run(runner._context(docs, _NOP_THAY))
    assert 'result="owner_match"' in asyncio.run(runner._context(docs, _THEO_TO_KHAI))


# ---------------- Đính kèm: hai trường hợp, hai chế độ theo cài đặt "Tách giấy tờ" ----------------
def _paged(pages):
    return "\n".join(f"───── Trang {p}/{len(pages)} ─────\n{t}" for p, t in enumerate(pages, start=1))


def _pdf(name, pages):
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        data = base64.b64encode(doc.tobytes()).decode()
    return FileItem(name=name, type="application/pdf", role="doc", dataUrl=f"data:application/pdf;base64,{data}")


_THEO_CHU = (("Mẫu số 03", "ban_khai_mau_03"), ("Mẫu số 04", "ban_khai_mau_04"), ("GIẤY CHỨNG NHẬN LÀ", "xac_nhan_tnxp"),
             ("TRÍCH LỤC KHAI TỬ", "trich_luc_khai_tu"), ("GIẤY TIẾP NHẬN", "giay_tiep_nhan"),
             ("CĂN CƯỚC", "cccd"))


def _plan(monkeypatch, options, files, texts, *, segments=None, classify=None):
    """OCR giả (giấy đã cắt lấy chữ nạp sẵn); LLM phân loại giả liệt kê loại giấy theo tiêu đề có trong chữ (hoặc theo
    ``classify``); lượt chia giấy giả trả ``segments`` (Exception thì ném)."""
    async def fake_ocr(items, **_):
        return [{"name": f["name"], "text": ocr_service.preset_text(f.get("dataUrl") or "") or texts.get(f["name"], "")}
                for f in items]

    async def fake_classify(docs, *_args, **_kwargs):
        answers = {}
        for doc in docs:
            text = str(doc.get("text") or "")
            answers[int(doc["index"])] = (classify or {}).get(int(doc["index"])) or [
                t for kw, t in _THEO_CHU if kw in text] or ["other"]
        return answers, [{"index": i, "docTypes": t, "tenGiay": ""} for i, t in answers.items()]

    async def fake_chia_giay(pages_by_file, system_prompt):
        assert "thanh niên xung phong" in system_prompt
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
    return [(a["fileIndex"], a["componentIndex"], a["loaiBan"],
             tuple(s["pageIndexes"][0] for s in a.get("sourceSegments") or []) or None) for a in out["attachments"]]


# TH a: một PDF gộp Mẫu 03 (tr.1) + trích lục (tr.2) + giấy tiếp nhận hồ sơ (tr.3).
_TH_A = ([_pdf("ho-so-mau-03.pdf", 3)], {"ho-so-mau-03.pdf": _paged([_MAU_03_OCR, _TRICH_LUC_OCR, _TIEP_NHAN_OCR])})
# TH b: một PDF gộp Mẫu 04 (tr.1) + giấy chứng nhận TNXP (tr.2) + trích lục (tr.3) + giấy tiếp nhận hồ sơ (tr.4).
_TH_B = ([_pdf("ho-so-mau-04.pdf", 4)],
         {"ho-so-mau-04.pdf": _paged([_MAU_04_OCR, _GCN_OCR, _TRICH_LUC_OCR, _TIEP_NHAN_OCR])})


@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
def test_tat_tach_th_a_dinh_nguyen_tep_dong_1_va_4_bo_tich_2_3(monkeypatch, options):
    out = _plan(monkeypatch, options, *_TH_A)
    assert _rows(out) == [(0, 1, "Bản chính", None), (0, 4, "Bản sao", None)]
    assert out["attachments"][0]["untickRows"] == [_DONG[2], _DONG[3]]
    assert all(a["target"] == "attp-row" for a in out["attachments"])
    assert any("ho-so-mau-03.pdf" in e and "dòng 1, 4" in e for e in out["errors"])
    assert not any("Chưa có" in e or "cần bổ sung" in e for e in out["errors"])


def test_tat_tach_th_b_dinh_nguyen_tep_dong_2_3_4_bo_tich_1(monkeypatch):
    out = _plan(monkeypatch, {}, *_TH_B)
    assert _rows(out) == [(0, 2, "Bản chính", None), (0, 3, "Bản sao", None), (0, 4, "Bản sao", None)]
    assert out["attachments"][0]["untickRows"] == [_DONG[1]]
    assert not any("cần bổ sung" in e for e in out["errors"])


def test_bat_tach_th_a_moi_giay_dung_dong_bo_giay_tiep_nhan(monkeypatch):
    segments = [{"fileIndex": 0, "pages": [p], "docType": "giay_to", "documentName": f"Giấy {p}"} for p in (1, 2, 3)]
    out = _plan(monkeypatch, {"splitDocuments": True}, *_TH_A, segments=segments)
    assert _rows(out) == [(0, 1, "Bản chính", (0,)), (0, 4, "Bản sao", (1,))]
    assert out["attachments"][0]["untickRows"] == [_DONG[2], _DONG[3]]
    assert out["extracted"]["attachmentMode"] == "split"
    pages = [part["pages"] for part in out["extracted"]["tachGiayTo"]]
    assert sorted(p for part in pages for p in part) == [1, 2, 3], "chia trang không sót trang"
    assert any("Giấy tiếp nhận hồ sơ" in e and "không đính" in e for e in out["errors"])


def test_bat_tach_th_b_moi_giay_dung_dong(monkeypatch):
    segments = [{"fileIndex": 0, "pages": [p], "docType": "giay_to", "documentName": f"Giấy {p}"} for p in (1, 2, 3, 4)]
    out = _plan(monkeypatch, {"splitDocuments": True}, *_TH_B, segments=segments)
    assert _rows(out) == [(0, 2, "Bản chính", (0,)), (0, 3, "Bản sao", (1,)), (0, 4, "Bản sao", (2,))]
    assert out["attachments"][0]["untickRows"] == [_DONG[1]]
    assert not any("gộp nhiều giấy" in e for e in out["errors"])


def test_bat_tach_ma_chia_giay_loi_thi_dinh_nguyen_tep(monkeypatch):
    out = _plan(monkeypatch, {"splitDocuments": True}, *_TH_B, segments=RuntimeError("LLM hết giờ"))
    assert out["errors"][0].startswith("attachment_agent (tách)")
    assert _rows(out) == [(0, 2, "Bản chính", None), (0, 3, "Bản sao", None), (0, 4, "Bản sao", None)]


def test_tep_le_cccd_vao_dong_ban_khai_tep_tiep_nhan_khong_dinh(monkeypatch):
    files = [_pdf("mau-04.pdf", 1), _pdf("gcn.pdf", 1), _pdf("trich-luc.pdf", 1), _pdf("cccd.pdf", 1),
             _pdf("tiep-nhan.pdf", 1)]
    texts = {"mau-04.pdf": _MAU_04_OCR, "gcn.pdf": _GCN_OCR, "trich-luc.pdf": _TRICH_LUC_OCR, "cccd.pdf": _CCCD_OCR,
             "tiep-nhan.pdf": _TIEP_NHAN_OCR}
    out = _plan(monkeypatch, {}, files, texts)
    assert [(a["fileIndex"], a["componentIndex"]) for a in out["attachments"]] == [(0, 2), (3, 2), (1, 3), (2, 4)]
    assert [a["documentName"] for a in out["attachments"] if a["fileIndex"] != 3] == [
        "Bản khai Mẫu số 04", "Giấy xác nhận thanh niên xung phong", "Trích lục khai tử"]
    assert any("tiep-nhan.pdf" in e and "không đính" in e for e in out["errors"])
    assert next(c for c in out["extracted"]["classified"] if c["fileIndex"] == 4)["skipped"] == "giay_tiep_nhan"


def test_chi_co_giay_tiep_nhan_thi_khong_co_gi_de_dinh(monkeypatch):
    out = _plan(monkeypatch, {}, [_pdf("tiep-nhan.pdf", 1)], {"tiep-nhan.pdf": _TIEP_NHAN_OCR})
    assert out["attachments"] == [] and out["nothingToAttach"] is True
    assert any("tiep-nhan.pdf" in e and "không đính" in e for e in out["errors"])


def test_mau_04_thieu_giay_xac_nhan_thi_canh_bao_va_van_bo_tich_dong_1(monkeypatch):
    files = [_pdf("mau-04.pdf", 1), _pdf("trich-luc.pdf", 1)]
    out = _plan(monkeypatch, {}, files, {"mau-04.pdf": _MAU_04_OCR, "trich-luc.pdf": _TRICH_LUC_OCR})
    assert out["attachments"][0]["untickRows"] == [_DONG[1]]
    assert any("dòng 3" in e and "cần bổ sung" in e for e in out["errors"])


def test_rule_type_va_normalize():
    assert khong_tach.rule_type(_MAU_03_OCR) == "ban_khai_mau_03"
    assert khong_tach.rule_type(_MAU_04_OCR) == "ban_khai_mau_04"
    assert khong_tach.rule_type(_GCN_OCR) == "xac_nhan_tnxp"
    assert khong_tach.rule_type(_TRICH_LUC_OCR) == "trich_luc_khai_tu"
    assert khong_tach.rule_type(_TIEP_NHAN_OCR) == "giay_tiep_nhan"
    assert khong_tach.rule_type(_CCCD_OCR) == "cccd"
    assert khong_tach.normalize_type("Bản khai mẫu 04") == "ban_khai_mau_04"
    assert khong_tach.normalize_type("Thẻ đội viên thanh niên xung phong") == "xac_nhan_tnxp"
    assert khong_tach.normalize_type("Giấy chứng tử") == "trich_luc_khai_tu"
    assert khong_tach.normalize_type("Giấy tiếp nhận hồ sơ") == "giay_tiep_nhan"


# ---------------- Trợ lý người dân ----------------
def test_tro_ly_chon_co_quan_cap_xa_va_tach_giay():
    from app.channels.handfree.procedure_registry import get_procedure

    proc = get_procedure(KEY)
    assert proc["supportsSplitDocuments"] is True and proc["keKhaiUrl"].endswith("4cafef5d497c")
    assert proc["maePortal"] is True and proc["maeAgencyLevel"] == "ward"
    assert "agencySoFirst" not in proc and "agencyProvinceOnly" not in proc and "provinceOnly" not in proc
    assert proc["bxdFlow"]["resultGroups"][0]["name"] == "receivingKind"
