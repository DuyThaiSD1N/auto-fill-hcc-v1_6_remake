"""Luật prompt cho thủ tục 1.011442 (Lào Cai, cổng iGate mới).

Dữ kiện nguồn KHÔNG đổi theo cổng (cùng Phiếu yêu cầu đăng ký thay đổi Mẫu 02a, GCN, văn bản căn cứ thay đổi, giấy giới
thiệu / ủy quyền…) → dùng nguyên luật của pipeline cổng cũ dang_ky_thay_doi_bien_phap_bao_dam_lao_cai; chỉ mapper sang ô
UI là khác.
"""

from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_lao_cai.process.prompt import EXTRA_RULES

__all__ = ["EXTRA_RULES"]
