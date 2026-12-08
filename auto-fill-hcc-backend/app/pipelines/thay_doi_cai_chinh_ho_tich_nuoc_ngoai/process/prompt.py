"""Quy tắc trích riêng cho 2.000748, nối sau quy tắc của eForm cũ 1.004859."""

from app.pipelines.thay_doi_ho_tich.process.prompt import EXTRA_RULES as _RULES_CU
from app.pipelines.thay_doi_ho_tich.process.prompt import NOI_DUNG_NGUYEN_VAN_RULES

RIENG_RULES = """

<giay_to_lam_can_cu>
Hồ sơ hay kèm GIẤY TỜ LÀM CĂN CỨ cho việc thay đổi / bổ sung: trích lục đăng ký nhận cha, mẹ, con; tờ khai đăng ký nhận
cha, mẹ, con; quyết định, bản án; giấy tờ nước ngoài và bản dịch; CCCD / hộ chiếu của cha, mẹ. Các giấy này KHÔNG phải
giấy hộ tịch cần sửa:
- ChuThe_* = người ở khối "cho người có tên dưới đây" của TỜ KHAI thay đổi, cải chính (vd đứa con được bổ sung thông tin
  cha), KHÔNG phải cha / mẹ ghi trong trích lục nhận cha, mẹ, con.
- LoaiSuKien + HoSo_So / HoSo_QuyenSo / HoSo_NgayDangKy / HoSo_NoiDangKy theo dòng "Đã đăng ký <sự kiện> tại ... ngày ...
  số ...; Quyển số ..." của TỜ KHAI (đăng ký khai sinh → "birth"); HoSo_So chép đủ như tờ khai (vd "31/2025"), không
  rút theo "Giấy khai sinh số 31" của trích lục.
- ChuThe_SoGiayTo / ChuThe_NgayCapGiayTo / ChuThe_NoiCapGiayTo CHỈ lấy từ CCCD / thẻ căn cước / hộ chiếu của CHÍNH
  người đó. Giấy khai sinh không phải giấy tờ tùy thân: trẻ chưa có thẻ → bỏ ba field này (KHÔNG lấy "Giấy khai sinh
  số ..., UBND ... cấp ngày ..." làm giấy tờ tùy thân). ChuThe_SoDinhDanh vẫn lấy "Số định danh cá nhân" của trẻ.
- Người yêu cầu (NguoiYeuCau_*) là người ký tờ khai thay đổi, cải chính; "Giấy tờ tùy thân: Thẻ căn cước số ..., Bộ
  Công an cấp ngày ..." → NguoiYeuCau_LoaiGiayTo "Thẻ căn cước", NguoiYeuCau_NoiCap "Bộ Công an", NguoiYeuCau_NgayCap
  đúng ngày cấp (KHÔNG lấy ngày sinh).
</giay_to_lam_can_cu>

<ly_do_nguyen_van>
LyDo chép NGUYÊN VĂN toàn bộ mục "Lý do" của tờ khai (kể cả phần viết tràn xuống các dòng dưới): giữ số, ngày, tên cơ
quan, tên người như OCR đọc; chỉ bỏ nhãn "Lý do:" và câu cam đoan in sẵn "Tôi cam đoan ...". KHÔNG tóm tắt.
</ly_do_nguyen_van>"""

EXTRA_RULES = _RULES_CU + NOI_DUNG_NGUYEN_VAN_RULES + RIENG_RULES
