"""Cờ attachCompress: extension chỉ gửi bản nén ở bước đính kèm cho thủ tục mà planner không đọc dung lượng / bytes
của tệp nhận được."""
from app.procedures import attach_compress
from app.procedures.registry import get_attach_pipeline, get_procedure, public_list


def _allows(key: str) -> bool:
    return attach_compress.allows_compressed_upload(get_attach_pipeline(key))


def test_planner_chi_ocr_phan_loai_duoc_nen():
    for key in ("cap-gcn-attp-nong-lam-thuy-san", "chung-thuc-ban-sao", "ho-tro-mai-tang-1116910"):
        assert _allows(key), key
        assert get_procedure(key) in public_list() and get_procedure(key)["attachCompress"] is True


def test_planner_do_dung_luong_giu_ban_goc():
    # Tự đo dung lượng để chia dòng / ô dự phòng theo trần 6MB của cổng.
    assert not _allows("cho-thue-dat-thue-rung")
    public_list()
    assert "attachCompress" not in get_procedure("cho-thue-dat-thue-rung")


def test_goi_attach_khac_duoc_quet_theo():
    # Không tự đo, nhưng gọi planner của gói khác có đo dung lượng.
    assert not _allows("dieu-chinh-quyet-dinh-giao-dat-igate-lao-cai")
    # Khung tách giấy theo trang cắt PDF chỉ để phân loại, trỏ kế hoạch về tệp gốc → vẫn nén được.
    assert _allows("cap-doi-gcn-bac-ninh")


def test_import_ten_ham_chi_quet_ham_do():
    # ATTP chế độ tách chỉ mượn hàm chia trang của khai sinh; module đó có hàm nén tệp khác không được dùng tới.
    assert _allows("cap-gcn-attp-nong-lam-thuy-san")
    # Tự nén thay tệp (replaceFiles) ngay trong planner.
    assert not _allows("cap-phieu-ly-lich-tu-phap-cong-an-cap-tinh")
