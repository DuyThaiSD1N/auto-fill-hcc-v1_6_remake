"""Luật prompt cho thủ tục 1.011443 (Lào Cai, cổng iGate mới).

Dữ kiện nguồn KHÔNG đổi theo cổng (cùng Phiếu yêu cầu xóa đăng ký Mẫu 03a, GCN, CCCD, văn bản ủy quyền…) → dùng nguyên luật
của pipeline cổng cũ xoa_dang_ky_bien_phap_bao_dam_lao_cai; chỉ mapper sang ô UI là khác.
"""

from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_lao_cai.process.prompt import EXTRA_RULES

__all__ = ["EXTRA_RULES"]
