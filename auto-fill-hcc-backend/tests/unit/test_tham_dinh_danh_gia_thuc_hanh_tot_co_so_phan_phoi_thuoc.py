"""1.014203 — thẩm định / đánh giá định kỳ / kiểm soát thay đổi GDP-GPP (cổng Bộ Y tế, nộp tại Sở Y tế).

Dữ liệu theo bộ hồ sơ MÔ PHỎNG A / B / C kèm bảng mapping 02/12/2026 (không có giá trị pháp lý).
"""
import asyncio
import base64
import json
from pathlib import Path

import fitz

from app.pipelines.tham_dinh_danh_gia_thuc_hanh_tot_co_so_phan_phoi_thuoc.attach import planner as attach
from app.pipelines.tham_dinh_danh_gia_thuc_hanh_tot_co_so_phan_phoi_thuoc.attach.dinh_kem_khong_tach import (
    planner as khong_tach,
)
from app.pipelines.tham_dinh_danh_gia_thuc_hanh_tot_co_so_phan_phoi_thuoc.process import mapper, runner
from app.pipelines.tham_dinh_danh_gia_thuc_hanh_tot_co_so_phan_phoi_thuoc.process.schema import (
    ALLOWED,
    UI_COMP_BY_NAME,
)
from app.process.schemas import FileItem
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline
from app.services import ocr
from app.services.llm import client as llm_client

KEY = "tham-dinh-danh-gia-thuc-hanh-tot-co-so-phan-phoi-thuoc"
ROOT = Path(__file__).resolve().parents[2]
LINKS = ROOT / "app" / "procedures" / "data" / "ke_khai_links.json"

DAT_ID = "034203010212"
ACCOUNT_DAT = {"applicantFullname": "NHÂM ĐẮC ĐẠT", "applicantIdentityNumber": DAT_ID}
CONG_TY = {
    "CoSo_Ten": "CÔNG TY TNHH DƯỢC PHẨM ĐẮC ĐẠT",
    "CoSo_MaSoDoanhNghiep": "1002187654",
    "CoSo_TruSo": "Thôn Đông Hòa, xã Vũ Thư, tỉnh Hưng Yên",
    "CoSo_DiaDiemKho": "Lô CN-05, Cụm công nghiệp Minh Quang, xã Vũ Thư, tỉnh Hưng Yên",
    "CoSo_Fax": "0227 3 826 213",
    "CoSo_Email": "duocphamdacdat@gmail.com",
    "CoSo_NguoiDungDau": "Ông Nhâm Đắc Đạt – Giám đốc",
    "CoSo_NguoiPTCM": "DS. Trần Thị Hồng Nhung, CCHN dược số 1286/CCHN-D-SYT-TB",
    "CoSo_TieuChuan": "GDP",
    "NguoiLienHe_HoTen": "Ông Nhâm Đắc Đạt – Giám đốc",
    "NguoiLienHe_DienThoai": "0386 203 212",
    "NguoiLienHe_Email": "lienhe.coso@gmail.com",
    "ChuHoSo_HoTen": "Nhâm Đắc Đạt",
    "ChuHoSo_DienThoai": "0386 203 212",
}
BO_B = {
    **CONG_TY,
    "TruongHop": "B",
    "ChuHoSo_NgaySinh": "03/12/2003",
    "ChuHoSo_SoDinhDanh": DAT_ID,
    "ChuHoSo_NgayCap": "22/04/2021",
    "CoSo_GiayPhep": "Giấy chứng nhận đủ điều kiện kinh doanh dược số 186/ĐKKDD-TB và Giấy chứng nhận GDP số "
                     "41/GDP-TB cấp ngày 05/03/2024",
    "CoSo_LanDanhGiaTruoc": "25/01/2024",
    "VanBanDeNghi_SoNgay": "24/2026/CV-ĐĐ ngày 01/12/2026",
}
BO_A = {
    "TruongHop": "A",
    "ChuHoSo_HoTen": "BSCKII. Trần Văn Bình",
    "ChuHoSo_DienThoai": "0913 000 222",
    "NguoiLienHe_HoTen": "Ông Nhâm Đắc Đạt – Chuyên viên Phòng Tổ chức – Hành chính",
    "NguoiLienHe_DienThoai": "0386 203 212",
    "NguoiLienHe_Email": "lienhe.coso@gmail.com",
    "CoSo_Ten": "TRUNG TÂM KIỂM SOÁT BỆNH TẬT TỈNH HƯNG YÊN",
    "CoSo_TruSo": "Số 08 đường Hải Thượng Lãn Ông, phường Phố Hiến, tỉnh Hưng Yên",
    "CoSo_DiaDiemKho": "Kho vắc xin, sinh phẩm và thuốc – Cơ sở 2: Số 459 đường Lý Bôn, phường Trần Hưng Đạo, tỉnh "
                       "Hưng Yên",
    "CoSo_Fax": "0221 3 862 116",
    "CoSo_Email": "ksbt.hungyen@gmail.com",
    "CoSo_NguoiDungDau": "BSCKII. Trần Văn Bình – Giám đốc",
    "CoSo_NguoiPTCM": "DSCKI. Phạm Thị Lan, CCHN dược số 0999/CCHN-D-SYT-HY",
    "VanBanDeNghi_SoNgay": "1856/KSBT-DVT ngày 30/11/2026",
}
BO_C = {
    **CONG_TY,
    "TruongHop": "C",
    "BaoCaoThayDoi_SoNgay": "25/2026/BC-ĐĐ ngày 02/12/2026",
    "NoiDungThayDoi": "1. Mở rộng kho bảo quản tại cùng địa điểm kinh doanh; 2. Bổ sung 01 phương tiện vận chuyển; "
                      "3. Không thay đổi phạm vi kinh doanh",
}


def _entry(key: str) -> dict:
    return next(p for p in PROCEDURES if p["key"] == key)


def _enrich(values: dict, account: dict | None = ACCOUNT_DAT, **options):
    fields = [{"name": k, "comp": "x-input", "value": v} for k, v in values.items()]
    opts = {**options, **({"formContext": account} if account else {})}
    out, warnings = mapper.enrich(fields, opts)
    return {f["name"]: f["value"] for f in out}, warnings


# ── Registry ──

def test_key_trung_link_va_folder_va_registry():
    link = next(i for i in json.loads(LINKS.read_text(encoding="utf-8"))["links"] if i["key"] == KEY)
    assert link["code"] == "1.014203" and link["selectSo"] is True
    assert (ROOT / "app" / "pipelines" / KEY.replace("-", "_")).is_dir()
    entry = _entry(KEY)
    assert entry["supportsSplitDocuments"] is True and entry["hasAttachmentStep"] is True
    assert entry["collectFormContext"] is True and entry["mode"] == "agent"
    assert get_pipeline(KEY) is runner.run and get_attach_pipeline(KEY) is attach.plan


def test_cum_nhan_dien_chi_khop_thu_tuc_nay():
    phrase = _entry(KEY)["detect"]["textIncludes"][0]
    assert phrase in _entry(KEY)["label"].lower()
    assert [p["key"] for p in PROCEDURES if phrase in str(p.get("label") or "").lower()] == [KEY]


def test_ten_o_dung_ban_mapping():
    assert {"data[fax]", "data[ownerFax]", "data[ghiChu]", "data[isOwnerDossierCheck]"} <= set(UI_COMP_BY_NAME)
    assert not {"data[chonDoiTuong]", "data[organization]", "data[taxCode]", "data[ownerTaxCode]"} & set(UI_COMP_BY_NAME)
    assert {"TruongHop", "NguoiLienHe_DienThoai", "CoSo_DiaDiemKho", "NoiDungThayDoi"} <= ALLOWED


# ── Điền form (mapper) ──

def test_bo_b_tu_nop_dung_bang_mapping():
    by, warnings = _enrich(BO_B)
    assert "data[fullname]" not in by and "data[identityNumber]" not in by  # khoá theo tài khoản
    assert by["data[birthday]"] == "03/12/2003"
    assert by["data[gender]"] == "Nam"  # suy từ số CCCD
    assert by["data[identityDate]"] == "22/04/2021"
    assert by["data[idIssuePlace]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert (by["data[province]"], by["data[district]"], by["data[address]"]) == ("Tỉnh Hưng Yên", "Xã Vũ Thư",
                                                                                 "Thôn Đông Hòa")
    assert by["data[phoneNumber]"] == "0386203212"
    assert by["data[email]"] == "lienhe.coso@gmail.com"
    assert by["data[fax]"] == "0227 3 826 213"
    assert by["data[isOwnerDossierCheck]"] is False
    assert by["data[ownerFullname]"] == "Nhâm Đắc Đạt"
    assert by["data[ownerIdentityNumber]"] == DAT_ID and by["data[ownerBirthday]"] == "03/12/2003"
    assert by["data[ownerDistrict]"] == "Xã Vũ Thư" and by["data[ownerAddress]"] == "Thôn Đông Hòa"
    assert by["data[ownerPhoneNumber]"] == "0386203212"
    assert by["data[ownerEmail]"] == "lienhe.coso@gmail.com"
    assert by["data[ownerFax]"] == "0227 3 826 213" and by["data[ownerNation]"] == "Việt Nam"
    assert by["data[ghiChu]"] == (
        "Trường hợp B – Đề nghị đánh giá định kỳ việc duy trì đáp ứng GDP và cấp Giấy chứng nhận GDP cho CÔNG TY TNHH "
        "DƯỢC PHẨM ĐẮC ĐẠT – mã số doanh nghiệp 1002187654; trụ sở chính: Thôn Đông Hòa, xã Vũ Thư, tỉnh Hưng Yên; địa "
        "điểm kinh doanh (kho): Lô CN-05, Cụm công nghiệp Minh Quang, xã Vũ Thư, tỉnh Hưng Yên; người đại diện theo "
        "pháp luật: Ông Nhâm Đắc Đạt – Giám đốc; người chịu trách nhiệm chuyên môn về dược: DS. Trần Thị Hồng Nhung, "
        "CCHN dược số 1286/CCHN-D-SYT-TB; Giấy chứng nhận đủ điều kiện kinh doanh dược số 186/ĐKKDD-TB và Giấy chứng "
        "nhận GDP số 41/GDP-TB cấp ngày 05/03/2024; lần đánh giá liền trước ngày 25/01/2024; công văn đề nghị số "
        "24/2026/CV-ĐĐ ngày 01/12/2026."
    )
    # Hồ sơ không có CCCD → địa chỉ chủ hồ sơ theo trụ sở, báo đối chiếu.
    assert len(warnings) == 1 and "theo trụ sở" in warnings[0]


def test_bo_a_nop_thay_nguoi_lien_he_la_nguoi_nop():
    by, warnings = _enrich(BO_A)
    # Phần I: người nộp = người liên hệ (Nhâm Đắc Đạt), không lấy nhân thân chủ hồ sơ.
    assert "data[birthday]" not in by and "data[province]" not in by
    assert by["data[gender]"] == "Nam"
    assert by["data[phoneNumber]"] == "0386203212" and by["data[email]"] == "lienhe.coso@gmail.com"
    assert by["data[fax]"] == "0221 3 862 116"
    # Phần II: người đứng đầu, bỏ học hàm; SĐT di động của giám đốc; email chung của trung tâm.
    assert by["data[isOwnerDossierCheck]"] is False
    assert by["data[ownerFullname]"] == "Trần Văn Bình"
    assert by["data[ownerPhoneNumber]"] == "0913000222"
    assert by["data[ownerEmail]"] == "ksbt.hungyen@gmail.com"
    assert (by["data[ownerProvince]"], by["data[ownerDistrict]"], by["data[ownerAddress]"]) == (
        "Tỉnh Hưng Yên", "Phường Phố Hiến", "Số 08 đường Hải Thượng Lãn Ông")
    assert by["data[ghiChu]"] == (
        "Trường hợp A – Đề nghị đánh giá đáp ứng GDP và cấp Giấy chứng nhận GDP cho cơ sở có hoạt động phân phối "
        "thuốc không vì mục đích thương mại: TRUNG TÂM KIỂM SOÁT BỆNH TẬT TỈNH HƯNG YÊN; địa chỉ trụ sở: Số 08 đường "
        "Hải Thượng Lãn Ông, phường Phố Hiến, tỉnh Hưng Yên; địa điểm phân phối (kho): Kho vắc xin, sinh phẩm và thuốc "
        "– Cơ sở 2: Số 459 đường Lý Bôn, phường Trần Hưng Đạo, tỉnh Hưng Yên; người đứng đầu cơ sở: BSCKII. Trần Văn "
        "Bình – Giám đốc; người chịu trách nhiệm chuyên môn về dược: DSCKI. Phạm Thị Lan, CCHN dược số "
        "0999/CCHN-D-SYT-HY; công văn đề nghị số 1856/KSBT-DVT ngày 30/11/2026."
    )
    text = " ".join(warnings)
    assert "không có CCCD của người nộp" in text
    assert "Chưa có số CCCD của chủ hồ sơ (Trần Văn Bình)" in text and "ngày sinh của chủ hồ sơ" in text
    assert "số điện thoại người nộp" not in text  # đã có theo người liên hệ


def test_bo_a_co_cccd_chu_ho_so_thi_lay_noi_thuong_tru_va_gioi_tinh():
    values = {**BO_A, "ChuHoSo_SoDinhDanh": "033072000777", "ChuHoSo_NgaySinh": "20/08/1972",
              "ChuHoSo_NgayCap": "15/07/2021",
              "ChuHoSo_ThuongTru": {"tinh": "Tỉnh Hưng Yên", "xa": "Phường Phố Hiến",
                                    "diaChi": "Số 12, ngõ 45, đường Nguyễn Văn Linh"}}
    by, warnings = _enrich(values)
    assert by["data[ownerIdentityNumber]"] == "033072000777" and by["data[ownerGender]"] == "Nam"
    assert by["data[ownerIdIssuePlace]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert by["data[ownerAddress]"] == "Số 12, ngõ 45, đường Nguyễn Văn Linh"
    assert not any("theo trụ sở" in w for w in warnings)


def test_bo_c_ghi_chu_bao_cao_thay_doi():
    by, _ = _enrich(BO_C)
    assert by["data[ownerFullname]"] == "Nhâm Đắc Đạt" and by["data[phoneNumber]"] == "0386203212"
    assert by["data[ghiChu]"] == (
        "Trường hợp C – Báo cáo thay đổi về Thực hành tốt phân phối thuốc, nguyên liệu làm thuốc của CÔNG TY TNHH DƯỢC "
        "PHẨM ĐẮC ĐẠT (Báo cáo số 25/2026/BC-ĐĐ ngày 02/12/2026); địa chỉ kho: Lô CN-05, Cụm công nghiệp Minh Quang, "
        "xã Vũ Thư, tỉnh Hưng Yên; nội dung thay đổi: 1. Mở rộng kho bảo quản tại cùng địa điểm kinh doanh; 2. Bổ sung "
        "01 phương tiện vận chuyển; 3. Không thay đổi phạm vi kinh doanh."
    )


def test_truong_hop_va_ten():
    assert mapper.truong_hop({"TruongHop": "Trường hợp C – Kiểm soát thay đổi"}) == "C"
    assert mapper.truong_hop({"NoiDungThayDoi": "1. Mở rộng kho"}) == "C"
    assert mapper.truong_hop({"CoSo_LanDanhGiaTruoc": "25/01/2024"}) == "B"
    assert mapper.clean_name("DSCKI. Phạm Thị Lan") == "Phạm Thị Lan"
    assert mapper.gender_from_identity("001305000001") == "Nữ"


def test_khong_doc_duoc_tai_khoan_thi_khong_dung_phan_i():
    by, warnings = _enrich(BO_B, account=None)
    assert not [k for k in by if k.startswith("data[") and not k.startswith("data[owner")
                and k not in ("data[isOwnerDossierCheck]", "data[ghiChu]")]
    assert any("Không đọc được tài khoản" in w for w in warnings)


def test_lay_nguoi_nop_theo_to_khai_mo_khoa_khi_khac_tai_khoan():
    other = {"applicantFullname": "TRẦN VĂN BÌNH", "applicantIdentityNumber": "001090000001"}
    by, warnings = _enrich(BO_B, other, submitterMode="owner_as_submitter")
    assert by["data[fullname]"] == "Nhâm Đắc Đạt" and by["data[identityNumber]"] == DAT_ID
    assert by["data[phoneNumber]"] == "0386203212"
    assert any("Lấy người nộp theo tờ khai" in w for w in warnings)


# ── Đính kèm ──

def _page(*lines: str) -> str:
    return "BẢN MÔ PHỎNG – KHÔNG CÓ GIÁ TRỊ PHÁP LÝ\n" + "\n".join(lines)


PAGES_C = [
    _page("DANH MỤC HỒ SƠ", "Trường hợp C: Kiểm soát thay đổi đối với cơ sở phân phối thuốc",
          "1 Báo cáo thay đổi C1 – Báo cáo thay đổi số 25/2026/BC-ĐĐ (Mẫu số 06/GDP)",
          "2 Tài liệu kỹ thuật tương ứng với sự thay đổi C2; C3 – Hồ sơ tổng thể (Mẫu số 05/GDP)"),
    _page("Mẫu số 06/GDP: Báo cáo thay đổi của cơ sở phân phối", "CÔNG TY TNHH DƯỢC PHẨM ĐẮC ĐẠT",
          "BÁO CÁO THAY ĐỔI VỀ THỰC HÀNH TỐT PHÂN PHỐI THUỐC, NGUYÊN LIỆU LÀM THUỐC", "Kính gửi: Sở Y tế tỉnh Hưng Yên"),
    ("tài liệu tương ứng). – Tài liệu kỹ thuật tương ứng với sự thay đổi số 26/2026/TL-ĐĐ; – Hồ sơ tổng thể của cơ sở "
     "đã cập nhật nội dung thay đổi (Mẫu số 05/GDP). Đề nghị Sở Y tế tỉnh Hưng Yên đánh giá. THỦ TRƯỞNG ĐƠN VỊ"),
    _page("CÔNG TY TNHH DƯỢC PHẨM ĐẮC ĐẠT Số: 26/2026/TL-ĐĐ", "TÀI LIỆU KỸ THUẬT TƯƠNG ỨNG VỚI SỰ THAY ĐỔI",
          "(Kèm theo Báo cáo thay đổi số 25/2026/BC-ĐĐ)"),
    _page("Khu K8: kết cấu khung thép", "3. TRANG THIẾT BỊ, PHƯƠNG TIỆN BỔ SUNG"),
    _page("Khu K8 và xe 17C-246.19 chỉ đưa vào sử dụng sau khi có ý kiến của Sở Y tế. XÁC NHẬN CỦA GIÁM ĐỐC"),
    _page("Mẫu số 05/GDP tại Phụ lục IV Thông tư số 03/2018/TT-BYT",
          "HỒ SƠ TỔNG THỂ VỀ CƠ SỞ PHÂN PHỐI THUỐC, NGUYÊN LIỆU LÀM THUỐC"),
    "- Danh mục các đạt kiểm tra GDP được tiến hành tại cơ sở",
    "STT Họ và tên Chức danh Trình độ chuyên môn",
    "K2 Khu biệt trữ 16 ≤ 30 °C",
    "4. Danh mục thiết bị bảo quản, phương tiện vận chuyển",
    "- Danh mục các quy định, hồ sơ, tài liệu liên quan; SOP-17 Kiểm soát thay đổi",
    "Tự đánh giá: cơ sở duy trì đáp ứng đầy đủ các nguyên tắc, tiêu chuẩn GDP. GIÁM ĐỐC",
]
PAGES_A = [
    _page("DANH MỤC HỒ SƠ", "Trường hợp A: Cơ sở có hoạt động phân phối thuốc, nguyên liệu làm thuốc không vì mục "
          "đích thương mại"),
    _page("SỞ Y TẾ TỈNH HƯNG YÊN TRUNG TÂM KIỂM SOÁT BỆNH TẬT TỈNH HƯNG YÊN", "Số: 1856/KSBT-DVT",
          "V/v đề nghị đánh giá đáp ứng GDP và cấp Giấy chứng nhận GDP", "Kính gửi: Sở Y tế tỉnh Hưng Yên."),
    _page("Hồ sơ gửi kèm (mỗi loại 01 bản chính và 01 bản sao):", "GIÁM ĐỐC Trần Văn Bình"),
    _page("BẢN SAO ỦY BAN NHÂN DÂN TỈNH HƯNG YÊN Số: 2156/QĐ-UBND", "QUYẾT ĐỊNH",
          "Về việc tổ chức lại Trung tâm Kiểm soát bệnh tật tỉnh Hưng Yên"),
    _page("Hưng Yên và Thủ trưởng các cơ quan, đơn vị liên quan chịu trách nhiệm thi hành Quyết định này./."),
    _page("Mẫu số 05/GDP tại Phụ lục IV Thông tư số 03/2018/TT-BYT",
          "HỒ SƠ TỔNG THỂ VỀ CƠ SỞ PHÂN PHỐI THUỐC, NGUYÊN LIỆU LÀM THUỐC"),
    "STT Thời gian Nội dung kiểm tra, đánh giá",
]


def _ocr_text(pages: list[str]) -> str:
    return "\n".join(f"───── Trang {i + 1}/{len(pages)} ─────\n{t}" for i, t in enumerate(pages))


def _pdf(count: int) -> str:
    doc = fitz.open()
    for _ in range(count):
        doc.new_page()
    raw = doc.tobytes()
    doc.close()
    return "data:application/pdf;base64," + base64.b64encode(raw).decode()


def _files(*specs: tuple[str, int]) -> list[FileItem]:
    return [FileItem(name=n, type="application/pdf", dataUrl=_pdf(c), role="") for n, c in specs]


def _patch(monkeypatch, texts: list[str], chat):
    async def fake_ocr(files):
        # Như dịch vụ thật: tệp ảo của chế độ tách đã nạp sẵn chữ (ocr.preset_texts) thì không OCR lại.
        out = []
        for i, f in enumerate(files):
            preset = ocr.preset_text(f.get("dataUrl"))
            out.append({"name": f.get("name"), "text": preset if preset is not None else texts[i]})
        return out

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(llm_client, "chat", chat)


def test_tat_tach_bo_c_mot_tep_dinh_ca_dong_7_va_8(monkeypatch):
    async def fake_chat(messages, **_):
        return json.dumps({"truongHop": "C", "documents": [{"index": 0, "docTypes": [
            "danh_muc_ho_so", "bao_cao_thay_doi", "tai_lieu_ky_thuat_thay_doi", "ho_so_tong_the"]}]})

    _patch(monkeypatch, [_ocr_text(PAGES_C)], fake_chat)
    for options in ({}, {"splitDocuments": "true"}, None):
        res = asyncio.run(attach.plan(_files(("Bo_C.pdf", 13)), options))
        got = [(i["componentIndex"], i["fileIndex"], i["documentName"]) for i in res["attachments"]]
        assert got == [(7, 0, "Bo_C.pdf"), (8, 0, "Bo_C.pdf")]
        assert all(i["target"] == "attp-row" and i["loaiBan"] == "Bản chính" and "sourceSegments" not in i
                   for i in res["attachments"])
        assert res["extracted"]["truongHop"] == "C"
        assert not res["errors"]


def test_tat_tach_llm_loi_thi_nhan_theo_tieu_de_trang(monkeypatch):
    async def fake_chat(*_a, **_k):
        raise RuntimeError("llm hỏng")

    _patch(monkeypatch, [_ocr_text(PAGES_A), _ocr_text(PAGES_C)], fake_chat)
    assert khong_tach.rule_types(_ocr_text(PAGES_C)) == ["danh_muc_ho_so", "bao_cao_thay_doi",
                                                         "tai_lieu_ky_thuat_thay_doi", "ho_so_tong_the"]
    res = asyncio.run(attach.plan(_files(("Bo_A.pdf", 7)), {}))
    assert [(i["componentIndex"], i["detectedType"]) for i in res["attachments"]] == [
        (3, "van_ban_de_nghi"), (2, "tai_lieu_phap_ly"), (1, "ho_so_tong_the")]
    assert res["extracted"]["truongHop"] == "A"


def test_tat_tach_bo_b_tung_tep_rieng_va_tep_chi_co_danh_muc(monkeypatch):
    async def fake_chat(messages, **_):
        return json.dumps({"truongHop": "", "documents": [
            {"index": 0, "docTypes": ["danh_muc_ho_so"]},
            {"index": 1, "docTypes": ["van_ban_de_nghi"]},
            {"index": 2, "docTypes": ["ho_so_tong_the"]},
            {"index": 3, "docTypes": ["bao_cao_03_nam"]},
            {"index": 4, "docTypes": ["cccd"]},
        ]})

    _patch(monkeypatch, ["Trường hợp B: Đánh giá định kỳ", "a", "b", "c", "CĂN CƯỚC CÔNG DÂN"], fake_chat)
    names = (("B0.pdf", 1), ("B1.pdf", 2), ("B2.pdf", 6), ("B3.pdf", 3), ("cccd.jpg", 1))
    res = asyncio.run(attach.plan(_files(*names), {}))
    got = [(i["componentIndex"], i["fileName"], i["documentName"]) for i in res["attachments"]]
    assert got == [
        (4, "B0.pdf", "Danh mục hồ sơ"),
        (4, "B1.pdf", "Văn bản đề nghị cấp Giấy chứng nhận GDP, GPP"),
        (5, "B2.pdf", "Tài liệu kỹ thuật cập nhật Hồ sơ tổng thể"),
        (6, "B3.pdf", "Báo cáo hoạt động 03 năm và duy trì GDP, GPP"),
        (4, "cccd.jpg", "CCCD"),
    ]
    # Danh mục đi cùng dòng chính không cần báo; CCCD thì báo.
    assert [e for e in res["errors"] if "cccd.jpg" in e] and not [e for e in res["errors"] if "B0.pdf" in e]


def test_thieu_dong_cua_truong_hop_thi_canh_bao(monkeypatch):
    async def fake_chat(messages, **_):
        return json.dumps({"truongHop": "B", "documents": [{"index": 0, "docTypes": ["van_ban_de_nghi"]}]})

    _patch(monkeypatch, ["x"], fake_chat)
    res = asyncio.run(attach.plan(_files(("B1.pdf", 2)), {}))
    assert [i["componentIndex"] for i in res["attachments"]] == [4]
    assert any("dòng 5, 6" in e for e in res["errors"])


_SPLIT_C = {
    "tep": [{"fileIndex": 0, "tieuDeTrang": ["Danh mục hồ sơ", "Báo cáo thay đổi", "", "Tài liệu kỹ thuật tương ứng",
                                             "", "", "Hồ sơ tổng thể", "", "", "", "", "", ""]}],
    "documents": [
        {"fileIndex": 0, "pages": [1], "documentName": "Danh mục hồ sơ"},
        {"fileIndex": 0, "pages": [2, 3], "documentName": "Báo cáo thay đổi"},
        {"fileIndex": 0, "pages": [4, 5, 6], "documentName": "Tài liệu kỹ thuật"},
        # trang 13 LLM bỏ sót → gộp vào giấy liền trước, không mất trang.
        {"fileIndex": 0, "pages": [7, 8, 9, 10, 11, 12], "documentName": "Hồ sơ tổng thể"},
    ],
}


def test_bat_tach_moi_giay_dung_dong_va_khong_sot_trang(monkeypatch):
    calls = []

    async def fake_chat(messages, **_):
        calls.append(messages[0]["content"])
        if "TỪNG TRANG" in messages[0]["content"]:
            return json.dumps(_SPLIT_C, ensure_ascii=False)
        payload = json.loads(messages[1]["content"].split("\n", 1)[1])
        guess = {"DANH MỤC": "danh_muc_ho_so", "BÁO CÁO THAY ĐỔI": "bao_cao_thay_doi",
                 "TÀI LIỆU KỸ THUẬT": "tai_lieu_ky_thuat_thay_doi", "HỒ SƠ TỔNG THỂ": "ho_so_tong_the"}
        docs = [{"index": d["index"], "docTypes": [v for k, v in guess.items() if k in d["ocrText"]][:1]}
                for d in payload]
        return json.dumps({"truongHop": "C", "documents": docs}, ensure_ascii=False)

    _patch(monkeypatch, [_ocr_text(PAGES_C)], fake_chat)
    res = asyncio.run(attach.plan(_files(("Bo_C.pdf", 13)), {"splitDocuments": True}))
    got = [(i["componentIndex"], i["documentName"], [s["pageIndexes"] for s in i["sourceSegments"]])
           for i in res["attachments"]]
    assert got == [
        (7, "Danh mục hồ sơ", [[0]]),
        (7, "Báo cáo thay đổi Mẫu 06-GDP", [[1, 2]]),
        (8, "Tài liệu kỹ thuật tương ứng với sự thay đổi", [[3, 4, 5]]),
        (8, "Hồ sơ tổng thể", [[6, 7, 8, 9, 10, 11, 12]]),
    ]
    pages = sorted(p for i in res["attachments"] for s in i["sourceSegments"] for p in s["pageIndexes"])
    assert pages == list(range(13))
    assert all(i["fileIndex"] == 0 and i["fileName"] == "Bo_C.pdf" for i in res["attachments"])


def test_bat_tach_loi_thi_quay_ve_dinh_nguyen_tep(monkeypatch):
    async def fake_chat(messages, **_):
        if "TỪNG TRANG" in messages[0]["content"]:
            raise RuntimeError("llm hỏng")
        return json.dumps({"truongHop": "A", "documents": [{"index": 0, "docTypes": [
            "danh_muc_ho_so", "van_ban_de_nghi", "tai_lieu_phap_ly", "ho_so_tong_the"]}]})

    _patch(monkeypatch, [_ocr_text(PAGES_A)], fake_chat)
    res = asyncio.run(attach.plan(_files(("Bo_A.pdf", 7)), {"splitDocuments": True}))
    assert [(i["componentIndex"], i["fileIndex"]) for i in res["attachments"]] == [(3, 0), (2, 0), (1, 0)]
    assert all("sourceSegments" not in i for i in res["attachments"])
    assert any("(tách)" in e for e in res["errors"])


# ── Trợ lý người dân ──

def test_tro_ly_cung_key_luong_bo_y_te_cap_so():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat import script_mong
    from app.channels.handfree.chat.field_review import registry as field_review
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS

    proc = handfree.get_procedure(KEY)
    assert proc["flowProfile"] == "xay-dung" and proc["supportsSplitDocuments"] is True
    assert proc["agencyProvinceOnly"] is True and proc["agencySoFirst"] is True
    assert proc["agencyDeptLabel"] == "Sở Y tế"
    assert "maThuTuc=1.014203" in proc["detect"]["urlIncludes"]
    link = next(i for i in json.loads(LINKS.read_text(encoding="utf-8"))["links"] if i["key"] == KEY)
    assert proc["keKhaiUrl"] == link["url"]
    assert "provinceOnly" not in proc  # toàn quốc
    assert handfree._HOAN_THIEN_THEO_TINH[KEY] == handfree._TAT_CA
    assert KEY in PROCEDURE_HINTS
    assert KEY in script_mong.PROCEDURE_HMONG
    config = field_review.get(KEY)
    assert config["required"] == () and config["noAsk"] == ("ghiChu",)


def test_tep_chua_ro_loai_ten_theo_tieu_de_llm_va_khu_trung():
    raw = [{"name": n} for n in ("scan_1.pdf", "scan_2.pdf", "IMG_3.jpg", "la.pdf")]
    items, _, _ = khong_tach.build_items(
        raw, {0: ["other"], 1: ["other"], 2: ["other"], 3: ["other"]}, "B",
        {0: "Giấy ủy quyền", 1: "Giấy ủy quyền", 2: "Quyết định (bản sao).pdf"},
    )
    assert [i["documentName"] for i in items] == ["Giấy ủy quyền", "Giấy ủy quyền 2", "Quyết định bản sao", "la"]


async def test_llm_tra_ten_giay_tep_chua_ro_loai(monkeypatch):
    async def fake_chat(messages, **kwargs):
        return '{"truongHop":"B","documents":[{"index":1,"docTypes":["other"],"tenGiay":"Giấy ủy quyền"}]}'

    monkeypatch.setattr(llm_client, "chat", fake_chat)
    titles: dict[int, str] = {}
    types, case = await khong_tach._classify_with_llm([{"index": 1, "text": "x"}], titles)
    assert types == {1: ["other"]} and case == "B" and titles == {1: "Giấy ủy quyền"}
