"""Bộ Xây dựng (đấu nối tạm, liên vận Việt-Lào, xe tập lái, phù hiệu xe ô tô, GCNKNCM/CCCM): giấy chưa rõ loại mang
tiêu đề LLM đọc trên giấy (làm sạch, ≤45 ký tự), trùng tên cùng dòng đánh số; LLM đã trả other thì luật dò chữ không
đè. Dữ liệu giả."""

import pytest

from app.pipelines.cap_bo_sung_xe_tap_lai_cap_lai_giay_phep_xe_tap_lai.attach.dinh_kem_khong_tach import planner as xe
from app.pipelines.cap_gcnkncm_cccm.attach.dinh_kem_khong_tach import planner as gcnkncm
from app.pipelines.cap_giay_phep_lien_van_viet_lao.attach.dinh_kem_khong_tach import planner as lien_van
from app.pipelines.cap_lai_phu_hieu_xe_oto.attach.dinh_kem_khong_tach import planner as phu_hieu
from app.pipelines.chap_thuan_dau_noi_tam.attach.dinh_kem_khong_tach import planner as dau_noi

_PDF = "application/pdf"
_TEXT = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM Độc lập - Tự do - Hạnh phúc " * 6
_TEXT_CCCD = "CĂN CƯỚC CÔNG DÂN Số 001000000001 Họ và tên NGUYEN VAN A"

# (module, loại của Đơn)
_CASES = [
    (dau_noi, "don_de_nghi"),
    (lien_van, "giay_de_nghi"),
    (xe, "danh_sach_de_nghi"),
    (phu_hieu, "de_nghi"),
    (gcnkncm, "don_de_nghi"),
]


def _build(module, files, ocr, llm_types, titles):
    if module is lien_van:
        items, _, _ = module.build_plan_items(files, ocr, llm_types, False, titles)
    else:
        items, _, _ = module.build_plan_items(files, ocr, llm_types, titles)
    return {i["fileName"]: i for i in items}


@pytest.mark.parametrize("module,don", _CASES, ids=lambda v: v.__name__.split(".")[2] if hasattr(v, "__name__") else v)
def test_giay_la_mang_tieu_de_llm_lam_sach_va_danh_so(module, don):
    files = [{"name": n, "type": _PDF} for n in ("don.pdf", "la1.pdf", "la2.pdf", "la3.pdf")]
    ocr = [{"name": f["name"], "text": _TEXT} for f in files]
    titles = {1: "Giấy xác nhận (bản sao) hồ sơ.pdf", 2: "Giấy xác nhận (bản sao) hồ sơ.pdf"}
    by = _build(module, files, ocr, {0: don, 1: "other", 2: "other", 3: "other"}, titles)
    assert set(by) == {"don.pdf", "la1.pdf", "la2.pdf", "la3.pdf"}
    assert by["la1.pdf"]["documentName"] == "Giấy xác nhận bản sao hồ sơ"
    assert by["la2.pdf"]["documentName"] == "Giấy xác nhận bản sao hồ sơ 2"
    # Không có tiêu đề → tên tệp bỏ đuôi.
    assert by["la3.pdf"]["documentName"] == "la3"
    assert all(len(i["documentName"]) <= 45 for i in by.values())


@pytest.mark.parametrize("module,don", _CASES, ids=lambda v: v.__name__.split(".")[2] if hasattr(v, "__name__") else v)
def test_llm_tra_other_thi_luat_do_chu_khong_de(module, don):
    files = [{"name": n, "type": _PDF} for n in ("don.pdf", "the.pdf", "im.pdf")]
    ocr = [{"name": "don.pdf", "text": _TEXT}, {"name": "the.pdf", "text": _TEXT_CCCD},
           {"name": "im.pdf", "text": _TEXT_CCCD}]
    # LLM trả other cho the.pdf (dù chữ giống CCCD) → giữ other; im.pdf LLM không trả → luật dò chữ dự phòng.
    by = _build(module, files, ocr, {0: don, 1: "other"}, {1: "Tờ xác nhận thử nghiệm"})
    assert by["the.pdf"]["detectedType"] == "other"
    assert by["the.pdf"]["documentName"] == "Tờ xác nhận thử nghiệm"
    if module is not gcnkncm:  # gói này không có luật dò chữ dự phòng
        assert by["im.pdf"]["detectedType"] == "cccd"
        assert by["im.pdf"]["documentName"] == "Căn cước công dân"
