"""Map dữ kiện nguồn → ô Form.io bước 1 cho thủ tục 1.011442 (Lào Cai, cổng iGate mới — cấp Sở).

Chọn người GIỮ NGUYÊN mapper cổng cũ (dang_ky_thay_doi_bien_phap_bao_dam_lao_cai/process/mapper.py): chủ hồ sơ = người
yêu cầu đăng ký ở mục 1 Phiếu 02a (cá nhân hoặc tổ chức); người nộp theo mốc tài khoản, hoặc theo tờ khai (người được
giới thiệu / ủy quyền → người liên hệ trên Phiếu → chủ hồ sơ cá nhân). Bước 1 cổng mới là CÙNG form "FORM NGUOI NOP" với
1.011441 và mapper cũ hai thủ tục cùng bộ ô CongDan_* / ChuHoSo_* → dùng chung lớp đổi tên ô của
dang_ky_bien_phap_bao_dam_igate_lao_cai (khoá họ tên / CCCD / ngày sinh theo tài khoản, nơi cấp 2 option, ChuHS Doanh
nghiệp / Tổ chức theo tên, dom-expect ô thiếu, không tích "Người nộp hồ sơ là chủ hồ sơ", không ghi Fax / Ghi chú).
"""

from app.pipelines.dang_ky_bien_phap_bao_dam_igate_lao_cai.process.mapper import enrich_theo_mapper_cu
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_lao_cai.process import mapper as _goc


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    return enrich_theo_mapper_cu(_goc, fields, options)
