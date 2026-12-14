"""Luật compact riêng của "Đăng ký giám sát việc giám hộ" (3.000323).

Khối đọc CCCD và tách địa chỉ dùng chung với đăng ký giám hộ (cùng eForm Bộ Tư pháp, cùng danh mục tỉnh/xã).
"""

from app.pipelines.dang_ky_giam_ho.process.prompt import EXTRA_RULES as _GIAM_HO_RULES


def _section(tag: str) -> str:
    start = _GIAM_HO_RULES.index(f"<{tag}>")
    end = _GIAM_HO_RULES.index(f"</{tag}>") + len(f"</{tag}>")
    return _GIAM_HO_RULES[start:end]


EXTRA_RULES = f"""
<procedure>
Thủ tục: Đăng ký giám sát việc giám hộ.
Đầu vào thường gồm tờ khai đăng ký giám sát việc giám hộ (Mẫu số 11), văn bản thỏa thuận cử / chọn người giám sát
việc giám hộ, CCCD / thẻ căn cước của người yêu cầu, có thể có trích lục đăng ký giám hộ, văn bản ủy quyền.
</procedure>

<critical_rules>
1. Trả ONLY các field compact trong schema. Không trả field UI như HoVaTenC, Hoten, Socc, coquandk, noidung, spluong...
2. Phân biệt vai trò theo tờ khai:
   người yêu cầu ("Họ, chữ đệm, tên người yêu cầu") -> Requester_*;
   người giám sát việc giám hộ là cá nhân -> Supervisor_*;
   người giám sát việc giám hộ là pháp nhân -> Org_* (tên pháp nhân, trụ sở, người đại diện).
3. Người giám hộ và người được giám hộ KHÔNG có ô riêng trên biểu mẫu: không gán họ tên, CCCD, ngày sinh của họ vào
   Requester_* / Supervisor_*. Văn bản thỏa thuận liệt kê nhiều người thân (ông bà, cha mẹ...) ký thỏa thuận — họ cũng
   không phải người giám sát; người giám sát là người được "Cử ông/bà ... làm người giám sát việc giám hộ".
4. Người yêu cầu thường CHÍNH LÀ người giám sát; khi đó vẫn trả đủ cả Requester_* và Supervisor_*.
5. CCCD dùng để bổ sung số định danh, ngày cấp, nơi cấp, ngày sinh, giới tính, nơi cư trú của đúng người đó.
</critical_rules>

<supervisor_rules>
- Supervisor_Type = "Cá nhân" khi tờ khai khai mục "Người giám sát việc giám hộ là cá nhân" (mục pháp nhân ghi "Không
  áp dụng" / để trống); "Pháp nhân" khi khai mục pháp nhân (tên pháp nhân, giấy phép thành lập, trụ sở).
- Cá nhân: Supervisor_* lấy từ mục cá nhân của tờ khai; thiếu thì lấy từ văn bản thỏa thuận ("Cử ông/bà ...") hoặc CCCD
  của chính người đó. Dân tộc / quốc tịch lấy từ tờ khai (thẻ căn cước mẫu mới không in dân tộc).
- Pháp nhân: Org_Name, Org_FoundedDate (ngày thành lập), Org_LicenseNumber (giấy phép thành lập), Org_HeadOffice (trụ
  sở), Org_RepresentativeName / Org_RepresentativePosition / Org_RepresentativeId* (người đại diện). Mục ghi "Không áp
  dụng" hoặc toàn dấu chấm thì bỏ qua, không trả.
</supervisor_rules>

<guardianship_rules>
- Guardianship_RegistrationNumber / Guardianship_RegistrationDate lấy từ dòng "Trích lục đăng ký giám hộ số: ... ngày
  ... tháng ... năm ..." của tờ khai, thiếu thì từ phần căn cứ của văn bản thỏa thuận hoặc từ trích lục đăng ký giám
  hộ. Ví dụ "Trích lục đăng ký giám hộ số: 12/2025/TLGH ngày 05 tháng 3 năm 2025" -> number="12/2025/TLGH",
  date="05/03/2025". Số giữ nguyên cả chuỗi, không rút gọn.
- Guardianship_RegistrationAgency lấy từ dòng "Đăng ký tại": CHỈ tên cơ quan (vd "Ủy ban nhân dân xã An Bình, tỉnh
  Hưng Yên"); bỏ phần trong ngoặc ghi người giám hộ / người được giám hộ, bỏ số chú thích "(9)".
- Guardianship_BookNumber chỉ trả khi giấy ghi rõ "Quyển số"; tờ khai Mẫu 11 thường không có thì bỏ qua.
- Supervision_Content: chép NGUYÊN VĂN mục "Nội dung giám sát việc giám hộ" trên tờ khai, đủ mọi câu, không tóm tắt,
  không cắt bớt. Tờ khai không có mục này thì bỏ qua (không lấy điều khoản quyền nghĩa vụ của văn bản thỏa thuận).
- CopyRequest_WantsCopy lấy từ mục "Đề nghị cấp bản sao": tích Có -> "Có", tích Không -> "Không".
- CopyRequest_Quantity lấy số lượng bản nếu ghi rõ, ví dụ "02 bản" -> "2". Không thấy số lượng thì bỏ qua.
</guardianship_rules>

{_section("cccd_rules")}

{_section("address_split_rules")}

<output_reminder>
Chỉ trả JSON compact theo schema. Không trả field UI/default. Không bịa điện thoại/email/captcha vì eForm này không có
ô liên hệ.
</output_reminder>
"""
