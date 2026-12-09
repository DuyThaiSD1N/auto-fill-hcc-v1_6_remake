"""Map dữ kiện nguồn → ô Form.io bước 1 cho thủ tục 1.011443 (Lào Cai, cổng iGate mới).

Schema nguồn (pipeline cổng cũ xoa_dang_ky_bien_phap_bao_dam_lao_cai) cùng bộ khoá với giao_thue_dat_lao_cai, và mapper cổng
cũ của 1.011443 cũng chạy trên mapper 1.115650 → ở cổng mới dùng lại nguyên mapper cổng mới của 1.115650
(giao_thue_dat_igate_lao_cai), gồm hai chế độ người nộp (cài đặt "Lấy người nộp theo tờ khai", ``options.submitterMode``):

  • theo tài khoản (mặc định): người nộp = người trong hồ sơ KHỚP tài khoản đăng nhập (CCCD → người ghi trong giấy tờ →
    bên được ủy quyền → khối phẳng); cổng khoá Họ tên/CCCD/Ngày sinh theo tài khoản nên chỉ bù Giới tính, Ngày/Nơi cấp,
    Tỉnh → Phường/Xã → Địa chỉ, SĐT, Email của đúng người đó.
  • theo tờ khai (``owner_as_submitter``): người nộp = bên được ủy quyền → khối NguoiNop_* → người yêu cầu xóa (cá nhân);
    khác tài khoản thì bỏ khoá ba ô đó rồi ghi cả khối theo người trong hồ sơ + cảnh báo.

Chủ hồ sơ = người yêu cầu xóa ở mục 1 Phiếu 03a (cá nhân → "Cá nhân"; ngân hàng / quỹ tín dụng → "Doanh nghiệp" / "Tổ
chức"). Không tích "Người nộp hồ sơ là chủ hồ sơ", không ghi "Ghi chú". Phần riêng giữ từ mapper cổng cũ: Phiếu 03a ghi
người đại diện khác người yêu cầu mà hồ sơ không có văn bản ủy quyền → nhắc bổ sung (dòng 8 thành phần hồ sơ).
"""

from app.pipelines.giao_thue_dat_igate_lao_cai.process import mapper as _giao_thue_dat
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_lao_cai.process import mapper as _goc


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = {f["name"]: f["value"] for f in fields if f.get("value") not in (None, "", {}, [])}
    out, warnings = _giao_thue_dat.enrich(fields, options)

    representative = _goc._strip_honorific(values.get("Don_NguoiDaiDien"))
    requester = _goc._strip_honorific(values.get("ChuHoSo_HoTen"))
    if representative and _goc._fold(representative) != _goc._fold(requester) and not _goc._has_proxy(values):
        warnings.append(
            f"Phiếu 03a ghi người đại diện \"{representative}\" nhưng hồ sơ không có văn bản ủy quyền. Nếu người này ký "
            "hoặc đi nộp thay người yêu cầu thì phải bổ sung văn bản có nội dung về đại diện (dòng 8 thành phần hồ sơ)."
        )
    return out, warnings
