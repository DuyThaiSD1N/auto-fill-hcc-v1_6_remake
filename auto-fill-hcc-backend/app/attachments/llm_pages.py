"""Đính kèm KHÔNG tách: planner chỉ nhận chữ OCR của 8 trang đầu + 2 trang cuối khi tệp dài hơn 10 trang.

Nhận loại giấy của cả tệp chỉ cần tiêu đề các trang đầu và phần cuối tệp (hợp đồng, lời chứng, trang ký); trang giữa
tệp dài (phụ lục, danh sách lô đất…) chiếm phần lớn token LLM. OCR vẫn đọc đủ mọi trang (``ocr.llm_pages``).
"""

import functools
from contextlib import nullcontext

from app.services import ocr

HEAD_PAGES = 8
TAIL_PAGES = 2

# Giữ đủ chữ cho planner tự chia trang (sourceSegments / pageFrom… / khung tách dùng chung) ngay ở chế độ không tách
# hoặc dựng danh sách trang theo tổng "Trang i/N" (bớt trang là đính thiếu trang), và planner đã tự chia hạn mức chữ
# cho MỌI trang (representative_excerpt: bớt trang không giảm chữ mà mất tiêu đề các trang giữa tệp). Test quét code
# (tests/unit/test_llm_pages_dinh_kem.py) đỏ khi package mới tự chia trang mà chưa có ở đây.
FULL_PAGE_PACKAGES = frozenset({
    "bao_cao_to_chuc_dai_hoi_hoi_cap_tinh",
    "bau_to_truong_to_hoa_giai",
    "cai_chinh_dvc_moi",
    "cap_ban_sao_chung_thuc_tu_ban_chinh_hop_dong_giao_dich",
    "cap_ban_sao_so_goc",
    "cap_doi_gcn_bac_ninh",
    "cap_doi_gcn_do_dac_lai_quang_tri",
    "cap_doi_gcn_khanh_hoa",
    "cap_doi_gcn_quyen_su_dung_dat_quang_tri",
    "cap_doi_gcn_va_dang_ky_bien_dong_doi_ten_quang_tri",
    "cap_doi_gcn_va_dang_ky_tai_san_gan_lien_thua_dat_quang_tri",
    "cap_giay_phep_kinh_doanh_van_tai_bang_xe_o_to",
    "cap_giay_phep_lien_van_viet_lao_campuchia",
    "cap_giay_phep_thi_cong_cong_trinh_tren_duong_bo_dang_khai_thac",
    "cap_giay_phep_xay_dung",
    "cap_giay_xac_nhan_than_nhan_nguoi_co_cong",
    "cap_ho_chieu_pho_thong_o_trong_nuoc",
    "cap_hoc_tap_bac_ninh",
    "cap_lai_cap_doi_gcn_ho_kinh_doanh",
    "cap_lai_dieu_chinh_gcn_du_dieu_kien_kinh_doanh_duoc_so_y_te",
    "cap_lai_giay_chung_nhan_do_bi_mat_bac_ninh",
    "cap_lai_the_huong_dan_vien_du_lich_da_nang",
    "cap_moi_chung_chi_hanh_nghe_moi_gioi_bat_dong_san",
    "cap_moi_chung_chi_hanh_nghe_xay_dung",
    "cap_moi_giay_phep_hanh_nghe_chuyen_tiep",
    "cap_phieu_ly_lich_tu_phap_cong_an_cap_tinh",
    "cap_the_tam_tru_cho_nguoi_nuoc_ngoai_tai_viet_nam",
    "cap_thi_thuc_cho_nguoi_nuoc_ngoai_tai_viet_nam",
    "cham_dut_hoat_dong_ho_kinh_doanh",
    "chap_thuan_chu_truong_dau_tu_bql_quang_tri",
    "chap_thuan_chu_truong_dau_tu_ubnd_tinh_quang_tri",
    "chap_thuan_dieu_chinh_chu_truong_dau_tu_ubnd_tinh_quang_tri",
    "chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh",
    "chung_thuc_ban_sao",
    "chung_thuc_chu_ky",
    "chung_thuc_chu_ky_nguoi_dich_ctv",
    "chung_thuc_di_chuc",
    "chung_thuc_giao_dich_tai_san",
    "chung_thuc_phan_chia_di_san",
    "chung_thuc_sua_doi_giao_dich",
    "chung_thuc_tu_choi_di_san",
    "cong_nhan_che_do_khang_chien_nhiem_chat_doc_hoa_hoc",
    "cung_cap_thong_tin_quy_hoach",
    "dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua",
    "dang_ky_bien_dong_chuyen_muc_dich_sdd_khong_xin_phep_quang_tri",
    "dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_khanh_hoa",
    "dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_bac_ninh",
    "dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_quang_tri",
    "dang_ky_bien_dong_thoa_thuan_thanh_vien_ho_gia_dinh_quang_tri",
    "dang_ky_bien_phap_bao_dam_khanh_hoa",
    "dang_ky_bien_phap_bao_dam_quang_tri",
    "dang_ky_cap_gcn_dien_tich_tang_them_thay_doi_ranh_gioi",
    "dang_ky_cap_gcn_dien_tich_tang_them_thay_doi_ranh_gioi_igate_lao_cai",
    "dang_ky_cap_gcn_dien_tich_tang_them_thay_doi_ranh_gioi_quang_tri",
    "dang_ky_cap_gcn_nhan_chuyen_nhuong_du_an_bat_dong_san",
    "dang_ky_dat_dai_lan_dau_khanh_hoa",
    "dang_ky_dat_dai_lan_dau_nha_nuoc_giao_quan_ly",
    "dang_ky_dat_dai_lan_dau_tuyen_quang",
    "dang_ky_dien_tich_tang_them_lam_dong",
    "dang_ky_kinh_doanh",
    "dang_ky_lai_phuong_tien_chuyen_quyen_so_huu_khong_doi_co_quan",
    "dang_ky_mau_con_dau",
    "dang_ky_nha_o_xa_hoi_tuyen_quang",
    "dang_ky_noi_quy_lao_dong",
    "dang_ky_nuoi_con_nuoi_trong_nuoc",
    "dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn",
    "dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa",
    "dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_quang_tri",
    "dang_ky_thanh_lap_ho_kinh_doanh",
    "dang_ky_thay_doi_bien_phap_bao_dam_bac_ninh",
    "dang_ky_thay_doi_bien_phap_bao_dam_khanh_hoa",
    "dang_ky_thay_doi_bien_phap_bao_dam_quang_tri",
    "dang_ky_thay_doi_kinh_doanh",
    "di_chuyen_ho_so_nguoi_huong_tro_cap",
    "dieu_chinh_du_an_dau_tu_bql_quang_tri",
    "dieu_chinh_giay_phep_hanh_nghe_chuyen_tiep",
    "dieu_chinh_giay_phep_xay_dung",
    "dieu_chinh_huu_tri_xa_hoi",
    "dinh_chinh_gcn_cap_lan_dau_sai_sot_khanh_hoa",
    "dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri",
    "dinh_chinh_gcn_cap_lan_dau_sai_sot_tuyen_quang",
    "dinh_chinh_gcn_da_cap_da_nang",
    "dinh_chinh_gcn_da_cap_khanh_hoa",
    "dinh_chinh_gcn_da_cap_quang_tri",
    "dk_giay_cn_thua_dat_dien_tich_tang_them",
    "gia_han_luu_hanh_phuong_tien_lao",
    "giai_quyet_che_do_mai_tang_cuu_chien_binh_2002307",
    "giai_quyet_che_do_tro_cap_uu_dai_than_nhan_liet_si",
    "giao_dat_o_khong_dau_gia_quang_tri",
    "giao_thue_chuyen_muc_dich_dat_giao_rung_gia_han_tuyen_quang",
    "giao_thue_chuyen_muc_dich_dat_khanh_hoa",
    "giao_thue_chuyen_muc_dich_dat_quang_tri",
    "giao_thue_dat_giao_rung_gia_han_su_dung_dat",
    "ho_tro_co_so_san_xuat_thiet_hai_dich_benh_dong_vat",
    "ket_hon",
    "khai_sinh_co_ho_so",
    "khai_sinh_dang_ky_lai",
    "sua_chua_cai_tao_gpxd",
    "tach_thua_hop_thua_dat_khanh_hoa",
    "tach_thua_hop_thua_dat_ninh_binh",
    "tach_thua_hop_thua_dat_quang_tri",
    "tach_thua_hop_thua_dong_thoi_chuyen_quyen_su_dung_dat_quang_tri",
    "tam_ngung_kinh_doanh",
    "tham_dinh_danh_gia_thuc_hanh_tot_co_so_phan_phoi_thuoc",
    "thay_doi_ho_tich",
    "thong_bao_ket_qua_dai_hoi_phe_duyet_dieu_le_hoi_cap_tinh",
    "thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri",
    "thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri",
    "tinh_tien_su_dung_dat_nd_50_2026_khanh_hoa",
    "tinh_tien_su_dung_dat_nd_50_2026_lam_dong",
    "tinh_tien_su_dung_dat_nd_50_2026_quang_tri",
    "trich_luc",
    "trinh_bao_mat_ho_chieu_pho_thong_cap_tinh",
    "trinh_bao_mat_ho_chieu_pho_thong_cap_xa",
    "tro_cap_tho_cung_liet_si",
    "uu_dai_ncc_tu_tran",
    "xac_dinh_lai_dien_tich_dat_o",
    "xac_dinh_lai_dien_tich_dat_o_gcn_truoc_2004",
    "xac_dinh_lai_dien_tich_dat_o_igate_lao_cai",
    "xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru",
    "xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_khanh_hoa",
    "xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri",
    "xac_nhan_tiep_tuc_dat_nong_nghiep",
    "xac_nhan_tiep_tuc_dat_nong_nghiep_igate_lao_cai",
    "xac_nhan_tiep_tuc_su_dung_dat_nong_nghiep_bac_ninh",
    "xac_nhan_tiep_tuc_su_dung_dat_nong_nghiep_khanh_hoa",
    "xac_nhan_tiep_tuc_su_dung_dat_nong_nghiep_quang_tri",
    "xac_nhan_tthn",
    "xoa_dang_ky_bien_phap_bao_dam_khanh_hoa",
    "xoa_dang_ky_bien_phap_bao_dam_quang_tri",
    "xoa_dang_ky_thue_cho_thue_lai_qsdd_du_an_ket_cau_ha_tang",
})


def applies(attach_fn, options: dict | None) -> bool:
    if (options or {}).get("splitDocuments") is True or isinstance(attach_fn, functools.partial):
        return False
    parts = str(getattr(attach_fn, "__module__", "") or "").split(".")
    return parts[:2] == ["app", "pipelines"] and len(parts) > 2 and parts[2] != "_shared" \
        and parts[2] not in FULL_PAGE_PACKAGES


def scope(attach_fn, options: dict | None):
    return ocr.llm_pages(HEAD_PAGES, TAIL_PAGES) if applies(attach_fn, options) else nullcontext()
