"""Điều chỉnh / gia hạn / sửa chữa cải tạo GPXD (cổng Bộ Xây dựng): LLM trả other thì luật dò chữ không xếp lại tệp
(kể cả vòng nhận trang gộp theo tiêu đề trang); giấy lạ mang tiêu đề LLM đọc trên giấy, trùng tên cùng dòng đánh số;
LLM không trả tệp nào thì luật dò chữ mới chạy. Dữ liệu giả."""

import pytest

from app.pipelines.dieu_chinh_giay_phep_xay_dung.attach.dinh_kem_khong_tach import planner as dieu_chinh
from app.pipelines.gia_han_giay_phep_xay_dung.attach.dinh_kem_khong_tach import planner as gia_han
from app.pipelines.sua_chua_cai_tao_gpxd.attach.dinh_kem_khong_tach import planner as sua_chua

_PDF = "application/pdf"
# Trang mở đầu bằng tiêu đề GCN QSDĐ — đủ để luật dò chữ (và vòng nhận trang gộp) xếp vào dòng đất đai.
_TU_KHOA = "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, quyền sở hữu tài sản gắn liền với đất\nThửa đất số 1, tờ bản đồ số 2"
_DON = {dieu_chinh: "don_dieu_chinh", gia_han: "don_gia_han", sua_chua: "don_gpxd"}
_DAT_DAI = {dieu_chinh: "giay_to_dat_dai", gia_han: "giay_to_dat_dai", sua_chua: "gcn_qsdd"}


def _files():
    return [{"name": n, "type": _PDF} for n in ("don.pdf", "la1.pdf", "la2.pdf")]


def _run(module, llm_types, llm_titles=None):
    files = _files()
    texts = {0: "ĐƠN ĐỀ NGHỊ", 1: _TU_KHOA, 2: _TU_KHOA}
    if module is gia_han:
        return module.build_plan_items(files, texts, llm_types, llm_titles)
    ocr = [{"name": f["name"], "text": texts[i]} for i, f in enumerate(files)]
    return module.build_plan_items(files, ocr, llm_types, llm_titles)


@pytest.mark.parametrize("module", [dieu_chinh, gia_han, sua_chua], ids=lambda m: m.__name__.split(".")[2])
def test_llm_other_giu_other_ten_theo_tieu_de_danh_so(module):
    items, _, _ = _run(module, {0: _DON[module], 1: "other", 2: "other"},
                       {1: "Giấy xác nhận (bản sao).pdf", 2: "Giấy xác nhận bản sao"})
    la = [i for i in items if i["fileName"] != "don.pdf"]
    # Mỗi tệp lạ đúng một mục, ở dòng Đơn, không bị kéo sang dòng đất đai.
    assert sorted(i["fileName"] for i in la) == ["la1.pdf", "la2.pdf"]
    assert {i["detectedType"] for i in la} == {"other"}
    assert [i["documentName"] for i in la] == ["Giấy xác nhận bản sao", "Giấy xác nhận bản sao 2"]


@pytest.mark.parametrize("module", [dieu_chinh, gia_han, sua_chua], ids=lambda m: m.__name__.split(".")[2])
def test_llm_im_lang_thi_luat_do_chu_du_phong(module):
    items, _, _ = _run(module, {0: _DON[module]})
    la1 = [i for i in items if i["fileName"] == "la1.pdf"]
    assert la1 and la1[0]["detectedType"] == _DAT_DAI[module]


def test_ten_co_dinh_khong_ngoac_khong_viet_tat():
    names = [r["documentName"] for r in dieu_chinh._ROWS.values()] + [r["documentName"] for r in sua_chua._ROWS.values()]
    names += list(gia_han._DOCUMENT_NAMES.values())
    assert all(len(n) <= 45 and "(" not in n and "GPXD" not in n for n in names), names


# Bộ bản vẽ cũ: tờ nào cũng mang khung cấp phép, không nhắc điều chỉnh.
_BAN_VE_DA_CAP = "\n".join(
    f"───── Trang {i}/6 ─────\nMẶT BẰNG TẦNG {i}\nGIẤY PHÉP XÂY DỰNG Số: 12/GPXD\nTỷ lệ 1/100" for i in range(1, 7))


def _run_ban_ve(llm_types):
    files = [{"name": "ban_ve.pdf", "type": _PDF}]
    return dieu_chinh.build_plan_items(files, [{"name": "ban_ve.pdf", "text": _BAN_VE_DA_CAP}], llm_types)


def test_dieu_chinh_llm_xep_ban_ve_dieu_chinh_thi_dem_dau_khong_de():
    items, _, classified = _run_ban_ve({0: "hstk_dieu_chinh"})
    # Kết quả LLM giữ nguyên ở dòng bản vẽ điều chỉnh; vòng nhận trang gộp chỉ được THÊM dòng, không đổi dòng LLM.
    assert items[0]["detectedType"] == "hstk_dieu_chinh"
    assert classified[0] == {"fileName": "ban_ve.pdf", "docType": "hstk_dieu_chinh", "source": "llm"}


def test_dieu_chinh_llm_im_lang_thi_dem_dau_xep_ban_ve_da_cap():
    items, _, _ = _run_ban_ve({})
    assert [i["detectedType"] for i in items] == ["gpxd_da_cap"]
