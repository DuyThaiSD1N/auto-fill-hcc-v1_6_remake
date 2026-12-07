"""Unit test attach planner "Đăng ký đất đai lần đầu" (Đà Nẵng).

Trọng tâm: bộ hồ sơ GỘP nhiều giấy tờ trong 1 file mà CÓ Đơn đăng ký Mẫu 15 → thành phần chính "Đơn đăng ký đất
đai". Ưu tiên này nằm ở prompt (LLM-first); luật dò chữ Đơn M15 chỉ dự phòng khi LLM không trả gì cho tệp."""

from app.pipelines.dang_ky_dat_dai_lan_dau_da_nang.attach.dinh_kem_khong_tach import planner as P


def _detect(text: str, llm_type: str | None) -> tuple[str, str, str]:
    llm = {} if llm_type is None else {0: llm_type}
    items, _, cls = P.build_plan_items([{"name": "f.pdf"}], [{"name": "f.pdf", "text": text}], llm)
    if not items:
        return "", "", cls[0]["source"]
    return items[0]["detectedType"], items[0]["componentName"], cls[0]["source"]


_BUNDLE = (
    "TỜ KHAI THUẾ THU NHẬP CÁ NHÂN\n"
    "... nghĩa vụ tài chính ...\n"
    "ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT\n"
    "Mẫu số 15\n"
    "MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH thửa đất số 54\n"
)


def test_bundle_co_don_m15_llm_im_lang_thi_du_phong_ve_don():
    dt, comp, source = _detect(_BUNDLE, None)
    assert dt == "don_m15"
    assert comp == "Đơn đăng ký đất đai"
    assert source == "priority-don-m15"


def test_bundle_llm_da_tra_loi_thi_giu_ket_qua_llm():
    # Luật dò chữ không đè LLM: ưu tiên Đơn M15 trong tệp gộp là việc của prompt.
    dt, _, source = _detect(_BUNDLE, "ho_so_do_dac")
    assert dt == "ho_so_do_dac"
    assert source == "llm"


def test_llm_tra_other_thi_giu_other_dinh_dong_don_ten_theo_tieu_de():
    items, _, cls = P.build_plan_items([{"name": "f.pdf"}], [{"name": "f.pdf", "text": _BUNDLE}], {0: "other"},
                                       {0: "Giấy xác nhận (bản sao).pdf"})
    assert cls[0]["source"] == "llm" and items[0]["detectedType"] == "other"
    assert items[0]["componentName"] == "Đơn đăng ký đất đai"
    assert items[0]["documentName"] == "Giấy xác nhận bản sao"


def test_chi_to_khai_thue_khong_co_don_van_la_nghia_vu_tai_chinh():
    dt, _, source = _detect("TỜ KHAI THUẾ THU NHẬP CÁ NHÂN\nnghĩa vụ tài chính về đất", "nghia_vu_tai_chinh")
    assert dt == "nghia_vu_tai_chinh"
    assert source == "llm"


def test_chi_trich_do_khong_bi_override():
    dt, _, _ = _detect("MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH thửa đất số 54", "ho_so_do_dac")
    assert dt == "ho_so_do_dac"


def test_don_m15_rieng_le_van_dung():
    dt, comp, _ = _detect("ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT\nMẫu số 15", "don_m15")
    assert dt == "don_m15"
    assert comp == "Đơn đăng ký đất đai"
