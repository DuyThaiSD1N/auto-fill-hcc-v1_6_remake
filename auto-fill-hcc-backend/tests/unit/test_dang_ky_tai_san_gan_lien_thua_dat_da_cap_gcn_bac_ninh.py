"""Unit test "[Tỉnh Bắc Ninh] Đăng ký tài sản gắn liền với thửa đất đã được cấp Giấy chứng nhận…" (1.115474).

Theo file mapping 14/12/2026 (eform 2881): ô Đơn Mẫu 18 khớp class eform-element-<Khoá>, nơi / ngày khai NAME
element_77741/77742; "- Tên" = họ tên + ", sinh năm"; mục IV (4) trở đi gộp vào ô (3); ủy quyền đất đai = khối
doiTuongKhac* là chủ hồ sơ. Đính kèm theo ảnh ánh xạ: 8 dòng TP-H05, Đơn → 000026, GCN → 000040, GPXD + bản vẽ →
000107.S, Sơ đồ nhà ở → 000108.S, Mảnh trích đo → 000045. Dữ liệu trong test là bịa.
"""

import asyncio
import base64
import json
from datetime import date

import fitz

from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_bac_ninh import attach
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_bac_ninh.attach import catalog, phan_trang
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_bac_ninh.process import mapper, runner, schema
from app.process.schemas import FileItem

_KEY = "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-bac-ninh"

_SAMPLE = {
    "Cccd_HoTen": "TRẦN VĂN BÌNH",
    "Cccd_NamSinh": "1990",
    "Cccd_SoDinhDanh": "0270.9000.1234",
    "Don_KinhGui": "Chi nhánh Văn phòng đăng ký đất đai liên phường Tân Hồng - Văn phòng Đăng ký đất đai Bắc Ninh (1)",
    "Don_Ten": "TRẦN VĂN BÌNH, sinh năm 1990",
    "Don_GiayToNhanThan": "Thẻ căn cước số 027090001234 do Bộ Công an cấp ngày 01/02/2026",
    "Don_DiaChi": "Thôn Đông, xã Tân Hồng, huyện Từ Sơn, tỉnh Bắc Ninh (nay là Thôn Đông, phường Tân Hồng, tỉnh Bắc Ninh)",
    "Don_DienThoai": "0912 345 678",
    "Don_Email": "binh.tv@example.com",
    "Don_NoiDungBienDong": (
        "- Đăng ký bổ sung quyền sở hữu nhà ở vào Giấy chứng nhận đã cấp đối với thửa đất số 12,\n"
        "tờ bản đồ số 3: nhà ở riêng lẻ 02 tầng, diện tích xây dựng 80,0 m²\n"
        "- Đo đạc xác định lại diện tích thửa đất từ 100,0 m² lên 101,2 m²\n"
        "- Có nhu cầu cấp mới Giấy chứng nhận."
    ),
    "Don_MienGiam": "Không.",
    "Don_GiayTo2": "(2) Giấy phép xây dựng số 10/GPXD ngày 01/02/2025 của UBND phường Tân Hồng kèm bản vẽ;",
    "Don_GiayTo3": "Sơ đồ nhà ở số 5/SĐ-2026 ngày 02/12/2026;",
    "Don_GiayToThem": ["Mảnh trích đo bản đồ địa chính số 7/TĐ-2026 ngày 01/12/2026."],
    "Don_ThanhVienHo": "Không (Giấy chứng nhận cấp cho cá nhân).",
    "Don_TranhChap": "Không có tranh chấp.",
    "Don_RanhGioi": "Không thay đổi ranh giới.",
    "Don_NoiKhai": "Hà Nội",
    "Don_NgayKhai": "05/12/2026",
}


def _fields(values: dict) -> list[dict]:
    return [{"name": k, "value": v} for k, v in values.items()]


def _ui(values: dict) -> dict:
    return {f["name"]: f for f in mapper.enrich(_fields(values))}


# ── Điền đơn ──

def test_than_don_khop_class_eform_va_nguoi_nhan_khop_name():
    ui = _ui(_SAMPLE)
    v = {name: f["value"] for name, f in ui.items()}
    assert v["KinhGui"] == "Chi nhánh Văn phòng đăng ký đất đai liên phường Tân Hồng - Văn phòng Đăng ký đất đai Bắc Ninh"
    assert v["Ten2"] == "TRẦN VĂN BÌNH, sinh năm 1990"
    assert v["GiayToNhanThanphapNhan"] == "Thẻ căn cước số 027090001234 do Bộ Công an cấp ngày 01/02/2026"
    assert v["DiaChi"] == _SAMPLE["Don_DiaChi"]  # nguyên văn Đơn, giữ "(nay là …)"
    assert v["MaSoThueNeuCo"] == "027090001234"  # Đơn trống → số định danh cá nhân
    assert v["DienThoaiLienHeNeuCo"] == "0912345678"
    assert v["IIIThongTinVeDoiTuongDuocMienGiamNghiaVuTaiChinhVe"] == "Không."
    assert v["1ThanhVienHoGiaDinh5"].startswith("Không")
    assert v["element_77741"] == "Hà Nội" and v["element_77742"] == "05/12/2026"
    assert ui["IINoiDungBienDong3"]["comp"] == "bn-textarea"
    assert v["nhanTaiNhahoTen"] == "TRẦN VĂN BÌNH" and v["nhanTaiNhasoCCCD"] == "027090001234"
    assert v["nhanTaiNhaemail"] == "binh.tv@example.com"
    assert v["nhanTaiNhadiaChi"] == "Thôn Đông"
    # Khối UBND xác nhận không phát.
    assert not {"element_77765", "element_77767", "element_77768"} & set(v)
    assert all(f["comp"] == schema.UI_COMP_BY_NAME[f["name"]] for f in ui.values())


def test_noi_dung_bien_dong_moi_gach_dau_dong_mot_dong():
    lines = _ui(_SAMPLE)["IINoiDungBienDong3"]["value"].split("\n")
    assert lines == [
        "- Đăng ký bổ sung quyền sở hữu nhà ở vào Giấy chứng nhận đã cấp đối với thửa đất số 12, tờ bản đồ số 3: nhà "
        "ở riêng lẻ 02 tầng, diện tích xây dựng 80,0 m²",
        "- Đo đạc xác định lại diện tích thửa đất từ 100,0 m² lên 101,2 m²",
        "- Có nhu cầu cấp mới Giấy chứng nhận.",
    ]
    # Không có gạch đầu dòng nào → giữ nguyên từng dòng.
    assert _ui({"Don_NoiDungBienDong": "Bổ sung nhà ở\nCấp mới GCN"})["IINoiDungBienDong3"]["value"] == \
        "Bổ sung nhà ở\nCấp mới GCN"


def test_muc_iv_gop_4_tro_di_vao_o_3():
    v = _ui(_SAMPLE)
    assert v["2"]["value"] == "Giấy phép xây dựng số 10/GPXD ngày 01/02/2025 của UBND phường Tân Hồng kèm bản vẽ"
    assert v["3"]["value"] == ("Sơ đồ nhà ở số 5/SĐ-2026 ngày 02/12/2026; (4) Mảnh trích đo bản đồ địa chính số "
                               "7/TĐ-2026 ngày 01/12/2026.")
    two = _ui({**_SAMPLE, "Don_GiayToThem": ["Giấy A", "Giấy B."]})["3"]["value"]
    assert two == "Sơ đồ nhà ở số 5/SĐ-2026 ngày 02/12/2026; (4) Giấy A; (5) Giấy B."
    assert _ui({**_SAMPLE, "Don_GiayToThem": None})["3"]["value"] == "Sơ đồ nhà ở số 5/SĐ-2026 ngày 02/12/2026"


def test_ten_va_giay_to_khi_don_khong_ghi():
    data = {k: v for k, v in _SAMPLE.items() if k not in ("Don_Ten", "Don_GiayToNhanThan", "Cccd_NamSinh")}
    v = _ui({**data, "Cccd_NgayCap": "01/02/2026", "Cccd_NoiCap": "BỘ CÔNG AN"})
    assert v["Ten2"]["value"] == "TRẦN VĂN BÌNH"
    assert v["GiayToNhanThanphapNhan"]["value"] == "Thẻ căn cước số 027090001234 do Bộ Công an cấp ngày 01/02/2026"
    # CCCD không có → tên + năm sinh tách từ dòng "- Tên" của Đơn; MST Đơn ghi thì theo Đơn.
    v = _ui({"Don_Ten": "Ông: LÊ THỊ CÚC, sinh năm 1975", "Don_MaSoThue": "8012345678"})
    assert v["Ten2"]["value"] == "LÊ THỊ CÚC, sinh năm 1975"
    assert v["MaSoThueNeuCo"]["value"] == "8012345678"


def test_ngay_khai_sai_dinh_dang_khong_phat():
    assert "element_77742" not in _ui({**_SAMPLE, "Don_NgayKhai": "…/12/2026"})


_UQ = {
    "ChuHoSo_HoTen": "Trần Văn Bình",
    "ChuHoSo_GioiTinh": "Nam",
    "ChuHoSo_SoDinhDanh": "0270.9000.1234",
    "ChuHoSo_NgaySinh": "01/01/1960",
    "ChuHoSo_NoiCap": "CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI",
    "ChuHoSo_ThuongTru": {"quocGia": "Việt Nam", "tinh": "Bắc Ninh", "xa": "Phường Tân Hồng", "diaChi": "Thôn Đông"},
    "ChuHoSo_DienThoai": "0912 345 678",
}


def test_uy_quyen_dat_dai_khoi_doi_tuong_khac_la_chu_ho_so():
    out, warnings = mapper.enrich_authorized(_fields(_UQ))
    assert warnings == []
    by = {f["name"]: f["value"] for f in out}
    assert by["doiTuongKhachoTen"] == "Trần Văn Bình"
    assert by["doiTuongKhacsoDinhDanh"] == "027090001234"
    assert by["doiTuongKhacnoiCap"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert by["doiTuongKhacdiaChiChiTiet"] == "Thôn Đông"
    assert mapper.authorized_subject(_fields(_UQ), date(2026, 12, 14)) == "Người cao tuổi"
    assert mapper.authorized_subject(_fields({**_UQ, "ChuHoSo_NgaySinh": "01/01/1990"}), date(2026, 12, 14)) is None


def test_runner_tach_luot_theo_purpose(monkeypatch):
    calls = []

    async def fake_run(files_by_role, **kwargs):
        calls.append(kwargs)
        if kwargs["fields"] is schema.FIELDS_UYQUYEN:
            return {"fields": [{"name": "ChuHoSo_HoTen", "value": "Trần Văn Bình"},
                               {"name": "ChuHoSo_SoDinhDanh", "value": "027090001234"},
                               {"name": "ChuHoSo_NgaySinh", "value": "01/01/1950"}]}
        return {"fields": [{"name": "Don_KinhGui", "value": "Văn phòng đăng ký đất đai tỉnh Bắc Ninh"}]}

    monkeypatch.setattr(runner.runner, "run", fake_run)
    res = asyncio.run(runner.run({}, {"purpose": "authorized_person"}))
    assert calls[-1]["fields"] is schema.FIELDS_UYQUYEN
    assert calls[-1]["extra_rules"] is runner.RULES_UYQUYEN
    assert res["authorizedSubject"] == "Người cao tuổi"
    res = asyncio.run(runner.run({}, {}))
    assert calls[-1]["fields"] is schema.FIELDS
    assert calls[-1]["compact_field_fallback"] is runner.apply_ocr_fallback
    assert [f["name"] for f in res["fields"]] == ["KinhGui"]
    assert "authorizedSubject" not in res


# ── Đính kèm: bộ mẫu scan chung (chữ bịa) ──
_TRANG = [
    ("Mẫu số 18. Đơn đăng ký biến động đất đai, tài sản gắn liền với đất CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM ĐƠN ĐĂNG "
     "KÝ BIẾN ĐỘNG ĐẤT ĐAI", 1),
    ("III. Thông tin về đối tượng được miễn, giảm (nếu có): Không. IV. Giấy tờ liên quan đến nội dung biến động nộp kèm "
     "theo đơn này gồm có: (1) Giấy chứng nhận đã cấp; (2) Giấy phép xây dựng số 10/GPXD", 0),
    ("Hướng dẫn kê khai đơn: (1) Đối với hộ gia đình, cá nhân thì ghi Chi nhánh Văn phòng đăng ký đất đai", 0),
    ("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU TÀI SẢN GẮN LIỀN VỚI ĐẤT", 1),
    ("6. Những thay đổi sau khi cấp Giấy chứng nhận: Nội dung thay đổi và cơ sở pháp lý", 0),
    ("ỦY BAN NHÂN DÂN PHƯỜNG TÂN HỒNG Số: 10/GPXD GIẤY PHÉP XÂY DỰNG (Sử dụng cho nhà ở riêng lẻ)", 1),
    ("CHỦ ĐẦU TƯ PHẢI THỰC HIỆN CÁC NỘI DUNG SAU ĐÂY: 1. Phải hoàn toàn chịu trách nhiệm", 0),
    ("BẢN VẼ KÈM THEO GIẤY PHÉP XÂY DỰNG SỐ 10/GPXD MẶT BẰNG ĐỊNH VỊ", 0),
    ("VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI CHI NHÁNH LIÊN PHƯỜNG Số: 5/SĐ-2026 SƠ ĐỒ NHÀ Ở, CÔNG TRÌNH XÂY DỰNG", 1),
    ("VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH Số: 7/TĐ-2026", 1),
    ("CĂN CƯỚC Số định danh cá nhân / Personal identification number: 027090001234", 1),
    ("|", 0),
]
_LOAI = ["don_18", "gcn", "giay_to_tai_san", "so_do_nha", "trich_do", "cccd"]
_STARTS = [i + 1 for i, (_, opens) in enumerate(_TRANG) if opens]
_BO = "\n".join(f"───── Trang {i}/{len(_TRANG)} ─────\n{body} " + ("x" * 60 if body != "|" else "")
                for i, (body, _) in enumerate(_TRANG, 1))


def _pdf(pages: int) -> str:
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        return "data:application/pdf;base64," + base64.b64encode(doc.tobytes()).decode()


def _bo_ho_so():
    return [FileItem(name="ho-so-chung.pdf", type="application/pdf", dataUrl=_pdf(len(_TRANG)), role="")]


def _patch(monkeypatch, calls: list, fail: bool = False):
    async def fake_ocr(files):
        return [{"name": f["name"], "text": _BO} for f in files]

    async def fake_chat(messages, *_a, **_k):
        calls.append(messages[0]["content"])
        if fail:
            raise RuntimeError("LLM hỏng")
        return json.dumps({"giayTo": [{"fileIndex": 0, "trangDau": p, "loai": loai, "ten": ""}
                                      for p, loai in zip(_STARTS, _LOAI)]})

    monkeypatch.setattr(phan_trang, "ocr_files", fake_ocr)
    monkeypatch.setattr(phan_trang.client, "chat", fake_chat)


# Không tách: tệp chung → mỗi dòng có giấy nhận NGUYÊN tệp; CCCD một mục File đính kèm khác.
_DONG = [("existing", "TP-H05.000026"), ("existing", "TP-H05.000040"), ("existing", "TP-H05.000107.S"),
         ("existing", "TP-H05.000108.S"), ("existing", "TP-H05.000045"), ("supplementary", "")]


def test_khong_tach_dinh_nguyen_tep_vao_moi_dong_co_giay(monkeypatch):
    calls: list = []
    _patch(monkeypatch, calls)
    for options in ({}, {"splitDocuments": False}, {"splitDocuments": "true"},
                    {"splitDocuments": True, "supportsSourceSegments": False}):
        res = asyncio.run(attach.plan(_bo_ho_so(), options))
        assert [(a["target"], a["componentName"]) for a in res["attachments"]] == _DONG
        assert all(a["slotKey"] == "banChinh" for a in res["attachments"])
        assert all(a["fileIndex"] == 0 and "sourceSegments" not in a for a in res["attachments"])
        assert res["extracted"]["attachmentMode"] == "whole_files"
    assert calls and all(c == phan_trang.SEGMENT_SYSTEM_PROMPT for c in calls)  # MỘT lượt LLM cho cả bộ


def test_tach_moi_giay_mot_muc_dung_dong_va_khong_sot_trang(monkeypatch):
    _patch(monkeypatch, [])
    res = asyncio.run(attach.plan(_bo_ho_so(), {"splitDocuments": True}))
    rows = [(a["componentName"], a["sourceSegments"][0]["pageIndexes"]) for a in res["attachments"]]
    assert rows == [
        ("TP-H05.000026", [0, 1, 2]),    # Đơn + trang mục III–V + hướng dẫn kê khai
        ("TP-H05.000040", [3, 4]),       # GCN + trang những thay đổi
        ("TP-H05.000107.S", [5, 6, 7]),  # GPXD + nghĩa vụ chủ đầu tư + bản vẽ
        ("TP-H05.000108.S", [8]),
        ("TP-H05.000045", [9]),
        ("", [10, 11]),                  # CCCD + mặt sau trắng
    ]
    assert sorted(p for _, ps in rows for p in ps) == list(range(len(_TRANG)))
    assert res["extracted"]["attachmentMode"] == "split_documents"


def test_tach_loi_thi_dinh_nguyen_tep_theo_tieu_de_trang(monkeypatch):
    _patch(monkeypatch, [], fail=True)
    res = asyncio.run(attach.plan(_bo_ho_so(), {"splitDocuments": True}))
    assert all("sourceSegments" not in a for a in res["attachments"])
    assert [(a["target"], a["componentName"]) for a in res["attachments"]] == _DONG
    # Từ khoá: trang mục IV của Đơn nhắc GPXD, trang bản vẽ / nghĩa vụ chủ đầu tư / thay đổi GCN không mở giấy mới.
    assert [d["label"] for d in res["extracted"]["giayTo"]] == _LOAI
    assert any("đính nguyên tệp" in e for e in res["errors"])


def test_tep_rieng_theo_ten_khi_khong_doc_duoc_chu(monkeypatch):
    async def fake_ocr(files):
        return [{"name": f["name"], "text": ""} for f in files]

    monkeypatch.setattr(phan_trang, "ocr_files", fake_ocr)
    names = ["TP1_DonDangKyBienDong_Mau18.pdf", "TP2_GCN_DaCap.pdf", "TP3_GiayPhepXayDung_KemBanVe.pdf",
             "TP4_SoDoNhaO.pdf", "TP5_ManhTrichDo.pdf", "UyQuyen.pdf"]
    files = [FileItem(name=n, type="application/pdf", dataUrl=_pdf(1), role="") for n in names]
    res = asyncio.run(attach.plan(files, {}))
    assert [(a["fileIndex"], a["componentName"]) for a in res["attachments"]] == [
        (0, "TP-H05.000026"), (1, "TP-H05.000040"), (2, "TP-H05.000107.S"), (3, "TP-H05.000108.S"),
        (4, "TP-H05.000045"), (5, "TP-H05.000046")]


def test_bang_dong_dung_8_thanh_phan_cua_anh_anh_xa_va_prompt():
    codes = [code for _, code, _, _ in catalog.CATALOG if code]
    assert codes == ["TP-H05.000026", "TP-H05.000040", "TP-H05.000107.S", "TP-H05.000108.S", "TP-H05.000109.S",
                     "TP-H05.000110.S", "TP-H05.000045", "TP-H05.000046"]
    assert all(slot == "banChinh" for _, _, slot, _ in catalog.CATALOG)
    assert catalog.resolve("cccd") == ("supplementary", "", "banChinh")
    assert catalog.resolve(catalog.normalize("la_lam")) == ("supplementary", "", "banChinh")
    prompt = phan_trang.SEGMENT_SYSTEM_PROMPT
    assert all(label in prompt for label in catalog.LABELS)
    assert "BẢN VẼ KÈM THEO GIẤY PHÉP XÂY DỰNG" in prompt and "Hướng dẫn kê khai đơn" in prompt


# ── Registry lõi + trợ lý ──

def test_registry_loi_va_link_ke_khai_cung_key():
    from app.attachments.llm_pages import FULL_PAGE_PACKAGES
    from app.dashboard.categories import BY_CODE
    from app.procedures.ke_khai_links import KE_KHAI_LINKS
    from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

    proc = get_procedure(_KEY)
    assert proc["detect"] == {"urlScope": ["dichvucong.bacninh.gov.vn"],
                              "urlIncludes": ["maThuTucHanhChinh=1.115474"]}
    assert proc["supportsSplitDocuments"] is True and proc["hasAttachmentStep"] is True
    assert get_pipeline(_KEY) is not None and get_attach_pipeline(_KEY) is not None
    trung = [p["key"] for p in PROCEDURES
             if "maThuTucHanhChinh=1.115474" in ((p.get("detect") or {}).get("urlIncludes") or [])]
    assert trung == [_KEY]
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.115474" and link["selectSo"] is True and link["provinceOnlyAgency"] is True
    assert proc["label"] == "[Tỉnh Bắc Ninh] " + link["label"].removeprefix("Bắc Ninh - ")
    assert "dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_bac_ninh" in FULL_PAGE_PACKAGES
    assert BY_CODE["1.115474"] == "nong-nghiep-moi-truong"


def test_tro_ly_co_the_bac_ninh_chon_so_va_uy_quyen_dat_dai():
    from app.channels.handfree.chat.field_review import registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG
    from app.channels.handfree.procedure_registry import _HOAN_THIEN_THEO_TINH, get_procedure, procedure_code

    tl = get_procedure(_KEY)
    assert procedure_code(tl) == "1.115474"
    assert tl["provinceOnly"] == ["bacninh"]
    assert tl["agencyProvinceOnly"] is True and tl["agencySoFirst"] is True
    assert tl["samePageAttach"] is True and tl["bacNinhTabFlow"]
    assert tl["supportsSplitDocuments"] is True
    assert tl["bacNinhAuthorizedPerson"]["subjectOption"] == "Cá nhân khác là Công dân Việt Nam"
    assert tl["bacNinhAuthorizedAsk"] is True
    assert "KinhGui" in registry.get(_KEY)["noAsk"]
    assert _HOAN_THIEN_THEO_TINH[_KEY] == frozenset({"bacninh"})
    assert PROCEDURE_HINTS[_KEY] and PROCEDURE_HMONG[_KEY]
