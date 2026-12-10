"""Phân vai hồ sơ đăng ký khai sinh cho người ĐÃ CÓ HỒ SƠ, GIẤY TỜ CÁ NHÂN trước bước trích field.

Agent chỉ trả text phân vai. Python kiểm tra lại mỏ neo người, giới tính, thế hệ
và loại tài liệu trước khi cho kết quả này điều khiển agent trích xuất.
"""

import re
import unicodedata
from datetime import date

from app.config import settings
from app.pipelines._shared.compact_agent.issuer import (
    ISSUER_BO_CONG_AN,
    ISSUER_CUC,
    normalize_issuer,
)
from app.pipelines._shared.area_remap import (
    canonical_province,
    is_current_area,
    remap_area,
)
from app.pipelines._shared.cccd import id_birth_year as _id_birth_year, id_gender as _id_gender
from app.pipelines._shared.formatting import normalize_date
from app.services.llm import client

_REASON_MAX_TOKENS = 1100
_FAMILY_TAGS = ("con", "me", "cha")
_ROLE_PREFIX = {
    "con": "Subject_",
    "me": "Mother_",
    "cha": "Father_",
}
_FULL_NAME_FIELD = {
    "con": "Subject_FullName",
    "me": "Mother_FullName",
    "cha": "Father_FullName",
}
_ID_FIELD = {
    "con": "Subject_IdNumber",
    "me": "Mother_IdNumber",
    "cha": "Father_IdNumber",
}
_CONTEXT_EVIDENCE_FIELDS = {
    "Subject_Ethnicity": ("con", "Dân tộc"),
    "Subject_Nationality": ("con", "Quốc tịch"),
    "Mother_Ethnicity": ("me", "Dân tộc"),
    "Mother_Nationality": ("me", "Quốc tịch"),
    "Father_Ethnicity": ("cha", "Dân tộc"),
    "Father_Nationality": ("cha", "Quốc tịch"),
}
_ROLE_TAGS = (
    "nguoi_yeu_cau",
    "con",
    "me",
    "cha",
    "to_khai_dang_ky_khai_sinh",
    "quan_he_nguoi_yeu_cau",
)
_IDENTITY_MARKERS = (
    "can cuoc cong dan",
    "citizen identity card",
    "can cuoc",
    "identity card",
    "chung minh nhan dan",
)

_ROLE_PROMPT = """
Bạn là agent PHÂN VAI hồ sơ ĐĂNG KÝ KHAI SINH CHO NGƯỜI ĐÃ CÓ HỒ SƠ, GIẤY TỜ CÁ NHÂN. Chỉ xác định:
- người yêu cầu;
- người được đăng ký khai sinh (CON — thường là NGƯỜI LỚN, đã có CCCD/học bạ/bằng cấp nhưng CHƯA
  từng được đăng ký khai sinh);
- MẸ;
- CHA;
- QUAN HỆ giữa người yêu cầu và người được đăng ký khai sinh.

Đọc toàn bộ OCR, không trích field biểu mẫu, không trả JSON.

⚠️ ĐẶC THÙ THỦ TỤC: người được khai sinh CHƯA TỪNG có giấy khai sinh. Hồ sơ KHÔNG có giấy khai sinh
cũ/trích lục khai sinh của người đó; thay vào đó là GIẤY TỜ CÁ NHÂN (CCCD/CMND, thẻ BHYT, giấy tờ cư
trú, học bạ, bằng tốt nghiệp, chứng chỉ, giấy chứng nhận kết hôn, trích lục khai tử của cha/mẹ, giấy
đề nghị xác nhận của cơ quan quản lý). Đừng đi tìm "số/ngày đăng ký khai sinh trước đây" — không có.

THỨ TỰ PHÂN VAI — TỜ KHAI TRƯỚC, GIẤY TỜ KHÁC CHỈ LÀ NGUỒN BÙ:
0. HỒ SƠ CÓ TỜ KHAI ĐĂNG KÝ KHAI SINH thì TỜ KHAI CHỐT VAI, không giấy tờ nào lật ngược được:
   - mục "Đề nghị cơ quan đăng ký khai sinh cho người có tên dưới đây" → <con>;
   - "Họ, chữ đệm, tên người mẹ" → <me>; "Họ, chữ đệm, tên người cha" → <cha>;
   - "Họ, chữ đệm, tên người yêu cầu" → <nguoi_yeu_cau>.
   Lấy ĐÚNG người ghi ở từng mục, kể cả khi tờ khai viết tay/OCR mờ hoặc thiếu số định danh.
   CCCD/CMND và trích lục khai tử chỉ dùng để BÙ các mục tờ khai bỏ trống (số định danh, ngày-nơi
   cấp, dân tộc, nơi cư trú) cho CHÍNH người đó, TUYỆT ĐỐI không dùng để đổi người giữa các vai.
   Quy tắc suy vai theo giới tính/thế hệ ở mục 3, 4b CHỈ áp dụng khi hồ sơ KHÔNG có tờ khai.
   Tờ khai ghi "Nơi cư trú: Đã chết" cho cha/mẹ → Trạng thái của vai đó là "đã chết".
1. Không có tờ khai thì mới xét nhãn rõ trên GIẤY ĐỀ NGHỊ XÁC NHẬN của cơ quan quản lý, học bạ, hồ sơ
   học tập hoặc giấy chứng nhận kết hôn: "người được khai sinh/con", "mẹ", "cha".
   Người được khai sinh CHƯA TỪNG đăng ký khai sinh: giấy khai sinh / trích lục khai sinh có trong hồ sơ
   KHÔNG phải của người đó — thường là giấy của CON / cháu họ (nộp kèm để chứng minh họ tên, quan hệ) hoặc
   của cha/mẹ họ. Người có thẻ CCCD/CMND trong hồ sơ, hoặc người được nhắc trong bản cam đoan / đơn, mà
   đứng tên ở mục "người cha" / "người mẹ" của giấy đó thì giấy đó là giấy của CON họ — người được khai
   sinh trên giấy đó KHÔNG phải <con>, cha/mẹ trên giấy đó KHÔNG phải <cha>/<me>.
1b. CĂN CỨ CHỈ ĐÍCH DANH người được khai sinh (xét TRƯỚC quy tắc thế hệ mục 3 và mục 4b):
   - bản cam đoan về việc chưa được đăng ký khai sinh / đơn / giấy đề nghị xác nhận mà người lập xin đăng
     ký khai sinh cho CHÍNH MÌNH, hoặc ghi rõ đăng ký khai sinh cho người có tên;
   - giấy ủy quyền có nội dung đăng ký khai sinh: bên ỦY QUYỀN ủy quyền làm thủ tục cho chính mình
     thì bên ủy quyền là <con>; bên được ủy quyền chỉ là người đi nộp hộ.
   Có căn cứ này thì theo đúng căn cứ, không suy theo thế hệ.
2. Giấy khai tử chỉ chứng minh danh tính, năm sinh, giới tính và trạng thái đã chết của người trên giấy.
   KHÔNG mặc định người trong giấy khai tử là cha/mẹ. Chỉ gán cha/mẹ khi có quan hệ rõ hoặc khi quy tắc
   thế hệ tại mục 3 xác định được duy nhất. Giấy chứng tử, giấy báo tử, ảnh bia mộ dùng y như giấy khai
   tử (họ tên, năm sinh, năm mất, trạng thái đã chết); bản cam đoan nói bia mộ / giấy đó là của cha/mẹ
   thì gán đúng vai. Giấy chứng sinh là nguồn nhân thân của người được sinh và người mẹ ghi trên giấy.
3. Khi không có nhãn quan hệ, không có căn cứ mục 1b, nhưng hồ sơ thể hiện đúng một gia đình hợp lý:
   - người có năm sinh lớn nhất/gần hiện tại nhất là con;
   - người nam lớn hơn con ít nhất khoảng 15 tuổi là cha;
   - người nữ lớn hơn con ít nhất khoảng 15 tuổi là mẹ.
   Chỉ áp dụng khi mỗi vai có đúng một ứng viên và con trùng họ với ít nhất một người thuộc thế hệ trước;
   mơ hồ thì ghi "Không xác định".
   Người trẻ nhất KHÔNG trùng họ với người nam nào lớn hơn thì chưa chắc là con (thường là người đi nộp
   hộ): khi đó con là người CÒN SỐNG có thẻ, trùng họ với đúng một người nam lớn hơn ≥15 tuổi (kể cả
   người trong giấy khai tử) — người nam đó là cha.
   Người trẻ nhất mà giấy khai sinh của họ ghi một người có thẻ trong hồ sơ là cha/mẹ thì là CON/CHÁU của
   người được khai sinh (xem mục 1), không phải <con>.
4. CCCD/CMND chỉ cho biết thông tin của chính người trên thẻ. Tên file và thứ tự tải lên chỉ là tín hiệu
   phụ, không đủ để tự gán vai.
4b. Hồ sơ KHÔNG có tờ khai, chỉ có ĐÚNG MỘT thẻ căn cước/CMND và không tài liệu nào chỉ đích danh
   người được đăng ký khai sinh: người trên thẻ đó CHÍNH LÀ CON (người được đăng ký khai sinh) — chính
   chủ tự đi làm cho mình. Đổ TOÀN BỘ nhân thân đọc được trên thẻ vào <con>. Từ HAI thẻ trở lên thì
   KHÔNG áp dụng quy tắc này, phải phân vai theo nhãn hoặc theo thế hệ ở mục 3.
   NGOẠI LỆ: hồ sơ có giấy khai tử / chứng tử / bia mộ của một người CÙNG THẾ HỆ với người trên thẻ (năm sinh
   cách nhau dưới 15 năm) → hai người đó là vợ chồng, tức CHA và MẸ (theo giới tính) của người được đăng ký
   lại: người trên thẻ vào <cha>/<me>, KHÔNG vào <con>; <con> theo giấy khác, không có thì Không xác định.
5. Người yêu cầu:
   - CÓ TỜ KHAI/ĐƠN đăng ký khai sinh: lấy ĐÚNG người ghi ở mục người yêu cầu trên tờ khai.
     TUYỆT ĐỐI KHÔNG lấy theo requester_context — đó chỉ là tài khoản VNeID đang đăng nhập cổng,
     rất thường là người nộp hộ và KHÁC người ghi trên tờ khai.
   - KHÔNG có tờ khai: không giấy tờ nào nói ai là người yêu cầu → ghi "Không xác định" cho cả khối
     <nguoi_yeu_cau>; KHÔNG dựng nhân thân người yêu cầu từ CCCD của con/cha/mẹ trong hồ sơ.
   Người yêu cầu có thể đồng thời là con, cha hoặc mẹ. Ở thủ tục này người yêu cầu RẤT THƯỜNG chính là
   người được khai sinh (đã trưởng thành, tự đi làm giấy khai sinh cho mình).
6. Vợ/chồng, người ký, chủ hộ, người nhận công văn không tự động là cha/mẹ/con. Bên ĐƯỢC ỦY QUYỀN
   trên giấy ủy quyền là người đi nộp hộ, không tự động là cha/mẹ/con.
   Ngoại lệ có căn cứ trên giấy: giấy xác nhận thông tin cư trú / phiếu thông tin dân cư của người được khai sinh
   ghi "Quan hệ với chủ hộ: Con" thì CHỦ HỘ ghi trên giấy đó là cha hoặc mẹ của người được khai sinh — là cha
   nếu chủ hộ là nam, là mẹ nếu nữ (theo giới tính ghi trên giấy, thẻ của chủ hộ, hoặc chữ số thứ tư của số
   định danh chủ hộ: 0 / 2 là nam, 1 / 3 là nữ); không rõ giới tính thì để Không xác định. Quan hệ khác
   ("Cháu", "Em"…) thì chủ hộ KHÔNG phải cha/mẹ.
7. Một người không được đồng thời là con và cha/mẹ. Không ghép tên, số định danh, ngày sinh hoặc nguồn
   của hai người khác nhau.

QUAN HỆ NGƯỜI YÊU CẦU — BẮT BUỘC kết luận, đây là căn cứ để tích ô trên biểu mẫu:
Đối chiếu HAI người với nhau: NGƯỜI YÊU CẦU và NGƯỜI ĐƯỢC ĐĂNG KÝ KHAI SINH. Theo thứ tự:
a. CÓ TỜ KHAI/ĐƠN đăng ký khai sinh: lấy đúng dòng "Quan hệ với người được khai sinh".
   Ghi "Bản thân"/"Tự khai"/"Chính mình" → bản thân; ghi cha/bố → cha; ghi mẹ → mẹ;
   ghi ông/bà/anh/chị/em/con/cháu/người được ủy quyền → khác.
   Dòng này thắng mọi suy luận khác.
b. Tờ khai KHÔNG ghi rõ quan hệ nhưng có họ tên người yêu cầu: so họ tên + số định danh của người
   yêu cầu với <con>, <cha>, <me>. Trùng <con> → bản thân; trùng <cha> → cha; trùng <me> → mẹ;
   không trùng ai → khác.
c. KHÔNG CÓ TỜ KHAI/ĐƠN đăng ký khai sinh: chỉ kết luận bản thân / cha / mẹ khi CHÍNH giấy tờ nói ai đi làm
   thủ tục (bản cam đoan / đơn viết ngôi thứ nhất do chính người được khai sinh, hoặc cha / mẹ của họ
   đứng tên xin đăng ký khai sinh). Giấy tờ không nói ai đi nộp → kết luận "khác"; KHÔNG suy người yêu cầu là
   con/cha/mẹ chỉ vì hồ sơ có CCCD của họ. Phần mềm tự đối chiếu với tài khoản VNeID đăng nhập cổng.

Khối <con> là NGƯỜI ĐƯỢC ĐĂNG KÝ KHAI SINH — KHÔNG phải con của người yêu cầu. Người tự đăng ký khai sinh cho
mình thì <con> chính là người đó (trùng <nguoi_yeu_cau>); con cái của họ không vào khối nào. <me>/<cha> là mẹ/cha
của người trong <con>.
Chỉ trả TEXT theo đúng năm khối sau, không markdown/code fence và không thêm JSON:
Mỗi nhãn đúng một dòng; "Căn cứ phân vai" tối đa 20 từ. Chỉ ghi KẾT LUẬN, không trình bày chuỗi suy luận.
<nguoi_yeu_cau>
Họ tên: ...
Số CCCD/CMND: ...
Ngày sinh: ...
Giới tính: ...
Dân tộc: ...
Quốc tịch: ...
Nguồn: ...
Căn cứ phân vai: ...
Vai trò đồng thời: con|mẹ|cha|không xác định
</nguoi_yeu_cau>
<con>
Họ tên: ...
Số CCCD/CMND: ...
Ngày sinh: ...
Giới tính: ...
Dân tộc: ...
Quốc tịch: ...
Trạng thái: còn sống|đã chết|không xác định
Nguồn: ...
Căn cứ phân vai: ...
</con>
<me>
Họ tên: ...
Số CCCD/CMND: ...
Ngày sinh: ...
Giới tính: ...
Dân tộc: ...
Quốc tịch: ...
Trạng thái: còn sống|đã chết|không xác định
Nguồn: ...
Căn cứ phân vai: ...
</me>
<cha>
Họ tên: ...
Số CCCD/CMND: ...
Ngày sinh: ...
Giới tính: ...
Dân tộc: ...
Quốc tịch: ...
Trạng thái: còn sống|đã chết|không xác định
Nguồn: ...
Căn cứ phân vai: ...
</cha>
<quan_he_nguoi_yeu_cau>
Người yêu cầu: ...
Người được đăng ký khai sinh: ...
Kết luận: bản thân|cha|mẹ|khác|không xác định
Căn cứ: ...
</quan_he_nguoi_yeu_cau>
""".strip()


def _fold(value) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("Đ", "D").replace("đ", "d").lower()
    return re.sub(r"\s+", " ", text).strip()


def _digits(value) -> str:
    return re.sub(r"\D+", "", str(value or ""))


def _syllable_close(a: str, b: str) -> bool:
    """Hai tiếng chỉ lệch đúng MỘT ký tự (thêm/bớt/thay) — mức sai lệch của OCR chữ viết tay."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    short, long = (a, b) if len(a) < len(b) else (b, a)
    return any(long[:i] + long[i + 1:] == short for i in range(len(long)))


def _names_align(a, b) -> bool:
    """Cùng một người nhưng tên bị ghi lệch nhẹ ở MỘT tiếng.

    Tên trên tờ khai là chữ viết tay, OCR hay rụng/thêm một ký tự so với CCCD
    ("Vũ Huy Hoà" ↔ "Vũ Huy Hoàn", "Ngô Thị Hồng Thiệu" ↔ "Ngô Thị Hồng Thêu").
    Bắt buộc phải so khớp lỏng ở mức này, nếu không cả vai cha/mẹ bị coi là hai
    người khác nhau rồi bị xoá sạch field. Chỉ nới ở tên — mọi nơi gọi hàm này
    đều còn chốt thêm bằng số định danh hoặc năm sinh.
    """
    folded_a = _fold(split_name_note(a)[0])
    folded_b = _fold(split_name_note(b)[0])
    if not folded_a or not folded_b:
        return False
    if folded_a == folded_b:
        return True
    words_a, words_b = folded_a.split(), folded_b.split()
    if len(words_a) != len(words_b) or len(words_a) < 2:
        return False
    diff = [(x, y) for x, y in zip(words_a, words_b) if x != y]
    return len(diff) == 1 and _syllable_close(*diff[0])


def _one_syllable_apart(a, b) -> bool:
    """Hai tên cùng số tiếng và chỉ khác ĐÚNG MỘT tiếng."""
    words_a = _fold(split_name_note(a)[0]).split()
    words_b = _fold(split_name_note(b)[0]).split()
    if len(words_a) < 2 or len(words_a) != len(words_b):
        return False
    return sum(1 for x, y in zip(words_a, words_b) if x != y) == 1


def _document_hits(name, documents: list[dict]) -> int:
    """Số TÀI LIỆU trong hồ sơ có chứa nguyên văn họ tên này."""
    folded = _fold(name)
    if not folded:
        return 0
    return sum(1 for document in documents if folded in _fold(document.get("text")))


def _self_name_consensus(requester_name, subject_name, documents: list[dict]) -> str:
    """Người yêu cầu CHÍNH LÀ người được khai sinh → hai mục trên tờ khai phải cùng một tên.

    Tờ khai viết tay nên OCR đọc hỏng đúng một mục là chuyện thường ("Nguyễn Thị Thu Hà" ở dòng
    người yêu cầu, "Nguyễn Thị Ha Hà" ở mục người được khai sinh). Bản thân tờ khai không phân
    xử được ai đúng, nên đếm số TÀI LIỆU trong hồ sơ ghi đúng từng tên: tên còn nằm trên CCCD,
    giấy chứng nhận kết hôn, bản tường trình... là tên thật; tên chỉ xuất hiện ở đúng một dòng
    của tờ khai là dòng bị đọc hỏng.

    Chỉ nới ở mức LỆCH MỘT TIẾNG: lệch nhiều hơn thì đó là hai cái tên khác nhau (vd tên khai
    sinh cũ khác tên đang dùng), không được tự ý gộp.
    """
    if not _one_syllable_apart(requester_name, subject_name):
        return ""
    requester_hits = _document_hits(requester_name, documents)
    subject_hits = _document_hits(subject_name, documents)
    if requester_hits > subject_hits:
        return str(requester_name).strip()
    if subject_hits > requester_hits:
        return str(subject_name).strip()
    return ""


def _self_card_name(requester_section: str, subject_section: str, documents: list[dict]) -> str:
    """Người tự đi đăng ký khai sinh cho mình: họ tên lấy theo CCCD của CHÍNH người đó.

    Tờ khai viết tay hay bị OCR đọc lệch tên ("Tôn chủ Kim nhung" ↔ thẻ "TÔN NỮ KIM NHUNG"), lệch
    quá một ký tự thì phép so tên lỏng không bắt được. SỐ ĐỊNH DANH trùng với tấm thẻ mới là bằng
    chứng chắc chắn cùng người, và tên IN trên thẻ là tên chuẩn cho cả người yêu cầu lẫn người được
    đăng ký lại. Nhiều thẻ khác tên cùng khớp số thì không chốt.
    """
    ids = {_role_id(requester_section), _role_id(subject_section)} - {""}
    if not ids:
        return ""
    names = {
        _fold(person["name"]): str(person["name"]).strip()
        for document in _identity_units(documents)
        if (person := _person_from_document(document))
        and person.get("is_identity")
        and person.get("id") in ids
    }
    if len(names) != 1:
        return ""
    card_name = next(iter(names.values()))
    # Số trùng mà tên trên thẻ khác người (tờ khai chép nhầm số thẻ của mẹ vào dòng của con) hoặc rụng cả tiếng
    # (OCR mặt thẻ bỏ tên đệm) thì không phải bằng chứng: chỉ nhận khi cùng số tiếng, cùng họ, cùng tên.
    declared = [_role_name(requester_section), _role_name(subject_section)]
    return card_name if any(_same_name_shape(card_name, name) for name in declared if name) else ""


def _same_name_shape(a, b) -> bool:
    words_a, words_b = _fold(a).split(), _fold(b).split()
    return len(words_a) == len(words_b) >= 2 and words_a[0] == words_b[0] and words_a[-1] == words_b[-1]


def _section(text: str, tag: str) -> str:
    raw = str(text or "")
    opening = re.search(rf"<{tag}>\s*", raw, flags=re.IGNORECASE)
    if not opening:
        return ""
    remainder = raw[opening.end():]
    closing = re.search(rf"\s*</{tag}>", remainder, flags=re.IGNORECASE)
    if closing:
        return remainder[:closing.start()].strip()

    # Model có thể hết max_tokens trước thẻ đóng. Vẫn lấy đến khối kế tiếp/EOF
    # để một khối cuối bị cụt không làm mất toàn bộ kết quả phân vai.
    other_tags = "|".join(re.escape(item) for item in _ROLE_TAGS if item != tag)
    next_opening = re.search(rf"\s*<(?:{other_tags})>", remainder, flags=re.IGNORECASE)
    return remainder[:next_opening.start()].strip() if next_opening else remainder.strip()


def _labeled_value(section: str, label: str) -> str:
    match = re.search(
        rf"(?im)^\s*{re.escape(label)}\s*:\s*(.*?)\s*$",
        section,
    )
    return match.group(1).strip() if match else ""


def _requester_context(options: dict | None) -> tuple[str, str]:
    ctx = (options or {}).get("formContext") or {}
    return (
        str(ctx.get("applicantFullname") or "").strip(),
        _digits(ctx.get("applicantIdentityNumber")),
    )


# Người dân gạch mục cha/mẹ trống bằng chính chữ "Không có" trên tờ khai. Đó là LỜI KHAI KHÔNG
# CÓ NGƯỜI, không phải họ tên — không chặn thì cả khối cha/mẹ được dựng cho một người tên "Không có".
_UNKNOWN_NAME_VALUES = {"khong", "khong co", "khong ro", "chua xac dinh", "khuyet danh"}


def _is_unknown(section: str) -> bool:
    if not section:
        return True
    name = _fold(split_name_note(_labeled_value(section, "Họ tên"))[0])
    return not name or "khong xac dinh" in name or name in _UNKNOWN_NAME_VALUES


def _role_name(section: str) -> str:
    if _is_unknown(section):
        return ""
    return split_name_note(_labeled_value(section, "Họ tên"))[0]


def _role_id(section: str) -> str:
    value = _digits(_labeled_value(section, "Số CCCD/CMND"))
    return value if len(value) in {9, 12} else ""


def _role_year(section: str) -> int | None:
    value = _labeled_value(section, "Ngày sinh")
    years = re.findall(r"(?<!\d)(?:18|19|20)\d{2}(?!\d)", value)
    return int(years[-1]) if years else None


def _year_of(value) -> int | None:
    """Năm sinh đọc từ một giá trị field thô ("1970", "10/05/2000", "Không xác định")."""
    years = re.findall(r"(?<!\d)(?:18|19|20)\d{2}(?!\d)", str(value or ""))
    return int(years[-1]) if years else None


def reconcile_birth_with_id(birth, id_number, gender=None):
    """Sửa NĂM sinh OCR đọc lệch theo năm mã hoá trong số CCCD, giữ nguyên ngày/tháng.

    req_f0fa659d2248: mặt trước thẻ của bà DƯƠNG THỊ VẬY bị OCR đọc "01/01/1994", trong khi số
    027139005852 (và MRZ "390101") nói sinh 1939. Năm sai làm bà thành người trẻ nhất hồ sơ → bị
    phân nhầm làm CON thay vì MẸ, cả khối cha/mẹ sụp theo.
    """
    year = _id_birth_year(id_number, gender)
    text = str(birth or "").strip()
    if not year:
        return birth
    if not text:
        return str(year)
    years = list(re.finditer(r"(?<!\d)(?:18|19|20|21)\d{2}(?!\d)", text))
    if not years:
        return birth
    last = years[-1]
    if int(last.group(0)) == year:
        return birth
    return text[:last.start()] + str(year) + text[last.end():]


def _role_is_subject(values: dict, prefix: str) -> bool:
    """Vai cha/mẹ vừa trích ra có ĐÚNG LÀ chính người con hay không.

    CHA VÀ CON TRÙNG TÊN LÀ CHUYỆN THƯỜNG ở hồ sơ hộ tịch (con trai đặt trùng tên bố), nên chỉ
    riêng tên trùng thì CHƯA đủ để kết luận agent chép nhầm dữ liệu con sang vai cha — xoá theo
    tên trùng là mất trắng toàn bộ Father_*/Mother_* của một người có thật. Đúng luật đang dùng ở
    bước phân vai (_validate_family_sections): số định danh, năm sinh hoặc giới tính khác nhau là
    bằng chứng chắc chắn đây là hai người, phải giữ vai lại.
    """
    subject_name = _fold(str(values.get("Subject_FullName") or ""))
    role_name = _fold(str(values.get(f"{prefix}FullName") or ""))
    if not subject_name or not role_name or role_name != subject_name:
        return False

    subject_id = _digits(values.get("Subject_IdNumber"))
    role_id = _digits(values.get(f"{prefix}IdNumber"))
    if subject_id and role_id:
        return subject_id == role_id

    subject_year = _year_of(values.get("Subject_BirthDate")) or _year_of(
        values.get("Subject_BirthDateFromId")
    )
    role_year = _year_of(values.get(f"{prefix}BirthDateOrYear"))
    if subject_year and role_year and subject_year != role_year:
        return False

    subject_gender = _fold(values.get("Subject_Gender"))
    role_gender = _fold(values.get(f"{prefix}Gender"))
    if subject_gender and role_gender and subject_gender != role_gender:
        return False

    # Không có gì phân biệt được hai người: giữ nguyên cách xử lý thận trọng cũ.
    return True


# Khối vai dựng từ nhãn quan hệ IN SẴN trên tờ khai ("Người cha:", "Người mẹ:"). Cả hai pipeline
# khai sinh đều ghi câu căn cứ bắt đầu bằng cụm này.
_DECLARATION_BASIS_PREFIX = "Nhãn quan hệ in sẵn trên tờ khai"


def _from_declaration_label(section: str) -> bool:
    """Vai này có được chốt từ một nhãn quan hệ in sẵn trên tờ khai hay không."""
    return _labeled_value(section, "Căn cứ phân vai").startswith(_DECLARATION_BASIS_PREFIX)


def _unknown_role_section(reason: str) -> str:
    return (
        "Họ tên: Không xác định\n"
        "Số CCCD/CMND: Không xác định\n"
        "Ngày sinh: Không xác định\n"
        "Giới tính: Không xác định\n"
        "Dân tộc: Không xác định\n"
        "Quốc tịch: Không xác định\n"
        "Trạng thái: Không xác định\n"
        "Nguồn: Không xác định\n"
        f"Căn cứ phân vai: {reason}"
    )


def _as_family_section(section: str, basis: str) -> str:
    if not _labeled_value(section, "Trạng thái"):
        section += "\nTrạng thái: Không xác định"
    return section + f"\nCăn cứ kiểm tra thế hệ: {basis}"


def _first_match(text: str, patterns: tuple[str, ...]) -> str:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
        if match:
            return match.group(1).strip()
    return ""


# ---------------------------------------------------------------------------
# GIẤY TỜ TÙY THÂN CỦA CHA/MẸ — SỐ, NGÀY CẤP, NƠI CẤP LUÔN ĐỌC TỪ CHÍNH TẤM THẺ
#
# Ba ô này là thuộc tính CỦA TẤM THẺ, không phải của con người: tờ khai chỉ chép tay lại,
# mà chữ viết tay bị OCR đọc lệch số hoặc bỏ trống là chuyện thường. Vì vậy khi trong hồ sơ
# có CCCD/CMND mang đúng họ tên cha (hoặc mẹ) mà tờ khai ghi, thì số định danh/ngày cấp/nơi
# cấp phải lấy theo tấm thẻ đó, không lấy theo tờ khai.
# ---------------------------------------------------------------------------

# "Ngày, tháng, năm sinh" và "Ngày, tháng, năm hết hạn" dùng CHUNG cụm mở đầu với ngày cấp
# in ở mặt sau thẻ, nên phải loại hai nhãn đó ra trước khi bắt ngày.
_ISSUE_DATE_PATTERNS = (
    r"Ng[aà]y\s*c[aấ]p(?:\s*/\s*Date\s+of\s+issue)?\s*:?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{4})",
    # Thẻ căn cước mẫu 2024: "Ngày, tháng, năm cấp / Date of issue:" rồi xuống dòng mới tới ngày.
    r"Ng[aà]y,?\s*th[aá]ng,?\s*n[aă]m\s*c[aấ]p(?:\s*/\s*Date\s+of\s+issue)?\s*:?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{4})",
    r"Date\s+of\s+issue\s*:?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{4})",
    r"Ng[aà]y,?\s*th[aá]ng,?\s*n[aă]m(?!\s*(?:sinh|h[eế]t\s+h[aạ]n))"
    r"(?:\s*/\s*Date,?\s*month,?\s*year)?\s*:?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{4})",
)


def _card_issue_date(text: str) -> str:
    return normalize_date(_first_match(text, _ISSUE_DATE_PATTERNS))


def _card_issue_place(text: str) -> str:
    """Cơ quan cấp in trên thẻ. CMND ghi "Công an tỉnh ..."; CCCD/căn cước ghi Cục/Bộ."""
    explicit = _first_match(text, (
        r"N[oơ]i\s*c[aấ]p(?:\s*/\s*Place\s+of\s+issue)?\s*:?\s*([^\n\r]+)",
    ))
    if explicit:
        return normalize_issuer(explicit)
    police = _first_match(text, (
        r"(C[oô]ng\s+an\s+(?:t[iỉ]nh|th[aà]nh\s+ph[oố])[^\n\r]*)",
    ))
    if police:
        return police.strip(" .,;:-")
    folded = _fold(text)
    # Mặt sau CCCD hay bị OCR nuốt mất chữ "Cục trưởng Cục Cảnh sát", chỉ còn phần đuôi.
    if "cuc canh sat" in folded or "quan ly hanh chinh" in folded or "qlhc" in folded:
        return ISSUER_CUC
    if "bo cong an" in folded:
        return ISSUER_BO_CONG_AN
    return ""


# ---------------------------------------------------------------------------
# MẶT SAU CCCD/CĂN CƯỚC GHÉP VỚI NGƯỜI BẰNG MRZ, KHÔNG BẰNG THỨ TỰ TRANG
#
# Mặt sau thẻ không in họ tên nên không biết là của ai — trừ dải MRZ in ở CUỐI mặt sau, dòng 1
# mang đủ 12 số định danh. Người dân hay scan dồn mọi mặt trước lên một trang, mọi mặt sau xuống
# trang kế (req_e30f70b0d62b: trang 2 ba mặt trước con/mẹ/cha, trang 3 ba mặt sau), nên ghép theo
# vị trí trang là ghép sai người: agent đã tráo ngày cấp/nơi cấp của con và mẹ. Ngày cấp, nơi
# cấp in NGAY TRÊN dải MRZ của chính tấm thẻ đó.
# ---------------------------------------------------------------------------

# Dòng 1 MRZ: "IDVNM" + 9 ký tự số thẻ + 1 check digit + 12 số định danh + "<<". OCR hay đọc số 0
# thành chữ O ("IDVNMO62009749902706...") nên nhận cả chữ rồi mới chuẩn hoá.
_MRZ_ID_LINE_RE = re.compile(r"IDVNM[0-9A-Z]{10}([0-9OQDIl]{12})<", flags=re.IGNORECASE)
_MRZ_DIGIT_FIXES = str.maketrans({"O": "0", "o": "0", "Q": "0", "D": "0", "I": "1", "l": "1"})
_ISSUE_PLACE_MARKERS = (
    ("bo cong an", ISSUER_BO_CONG_AN),
    ("cuc canh sat", ISSUER_CUC),
    ("quan ly hanh chinh ve trat tu", ISSUER_CUC),
)


def _last_issue_date(text: str) -> str:
    """Ngày cấp GẦN dải MRZ nhất — đoạn phía trên có thể còn đuôi của thẻ trước."""
    found = [
        (match.start(), match.group(1))
        for pattern in _ISSUE_DATE_PATTERNS
        for match in re.finditer(pattern, text, flags=re.IGNORECASE)
    ]
    return normalize_date(max(found)[1]) if found else ""


def _last_issue_place(text: str) -> str:
    folded = _fold(text)
    found = [
        (folded.rfind(marker), issuer)
        for marker, issuer in _ISSUE_PLACE_MARKERS
        if marker in folded
    ]
    return max(found)[1] if found else ""


def _before_can_cuoc_law(value: str) -> bool:
    match = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", value or "")
    return bool(match) and (int(match.group(3)), int(match.group(2))) < (2024, 7)


def _mrz_card_backs(documents: list[dict]) -> dict[str, dict]:
    """Số định danh → ngày cấp/nơi cấp đọc từ mặt sau thẻ có dải MRZ mang đúng số đó.

    Đoạn mặt sau của một thẻ = từ sau dải MRZ trước đó (hoặc đầu trang) tới dòng 1 MRZ của nó.
    Cùng một số mà hai mặt sau ghi khác nhau thì không chốt được — bỏ số đó.
    """
    backs: dict[str, dict] = {}
    conflicted: set[str] = set()
    for document in documents:
        for page in _PAGE_BREAK_RE.split(str(document.get("text") or "")):
            start = 0
            for match in _MRZ_ID_LINE_RE.finditer(page):
                segment, start = page[start:match.start()], match.end()
                identity = match.group(1).translate(_MRZ_DIGIT_FIXES)
                if not identity.isdigit():
                    continue
                card = {
                    "issue_date": _last_issue_date(segment),
                    "issue_place": _last_issue_place(segment),
                }
                # Thẻ cấp trước 01/07/2024 (Luật Căn cước có hiệu lực) là CCCD do Cục Cảnh sát QLHC cấp; chữ "BỘ CÔNG AN"
                # cạnh đó là quốc hiệu đầu thẻ / đuôi thẻ khác chụp chung trang.
                if card["issue_place"] == ISSUER_BO_CONG_AN and _before_can_cuoc_law(card["issue_date"]) and any(
                        marker in _fold(segment) for marker in ("cuc canh sat", "quan ly hanh chinh")):
                    card["issue_place"] = ISSUER_CUC
                if not any(card.values()):
                    continue
                if identity in backs and backs[identity] != card:
                    conflicted.add(identity)
                backs[identity] = card
    return {identity: card for identity, card in backs.items() if identity not in conflicted}


_CARD_NAME_STOPS = (
    r"\s(?:Giới\s*tính|Nam\s*/\s*nữ|Sex)\b",
    r"\s(?:Ngày(?:,\s*tháng,\s*năm)?\s+sinh|Năm\s+sinh|Sinh\s+ngày|Date\s+of\s+birth)\b",
    r"\s(?:Địa\s*chỉ|Nơi\s+(?:thường\s+trú|cư\s+trú|sinh)|Quê\s+quán|Dân\s*tộc|Quốc\s*tịch)\s*:",
    r"\s(?:Mã\s*số|Số\s+định\s+danh|Số\s+CCCD|Số\s+CMND)\b",
)


def _person_from_document(document: dict) -> dict | None:
    """Đọc nhân thân chính của CCCD hoặc người được khai tử ngay từ OCR."""
    text = str(document.get("text") or "")
    folded = _fold(text)
    is_identity = any(marker in folded for marker in _IDENTITY_MARKERS)
    death_match = re.search(
        r"Phần\s+ghi\s+về\s+người\s+được\s+khai\s+tử\s*:",
        text,
        flags=re.IGNORECASE,
    )
    is_death = bool(
        death_match
        or "trich luc khai tu" in folded
        or "giay bao tu" in folded
        or "giay chung tu" in folded
    )
    if not is_identity and not is_death:
        return None
    # Trích lục khai tử hay ghi "Giấy tờ tùy thân: Căn cước công dân số ..." của người đã mất. Đó
    # vẫn là giấy khai tử, không phải tấm thẻ: tính là thẻ thì người đã mất thành ứng viên CON.
    is_identity = is_identity and not is_death

    # Với sổ/trích lục khai tử, chỉ đọc phần người được khai tử; không lấy người
    # đi khai tử, người ký hay cán bộ xuất hiện phía sau.
    block = text[death_match.end():] if death_match else text
    # Thẻ căn cước mẫu 2024 ghi nhãn song ngữ "Họ, chữ đệm và tên khai sinh / Full name:" và in giá
    # trị ở DÒNG DƯỚI; không nhận dạng này thì cả tấm thẻ bị bỏ qua khi phân vai (req_f0fa659d2248).
    name = _first_match(block, (
        # Giấy chứng tử mẫu cũ: "Họ và tên người chết:".
        r"^\s*Họ\s+(?:và\s+)?tên\s+người\s+chết\s*:\s*([^\n\r]+)",
        r"^\s*Họ\s+và\s+tên(?:\s*/\s*Full\s*name)?\s*:\s*([^\n\r]+)",
        r"^\s*Họ,\s*chữ\s*đệm(?:,\s*|\s+và\s+)tên(?:\s+khai\s+sinh)?(?:\s*/\s*Full\s*name)?\s*:\s*([^\n\r]+)",
        r"^\s*Họ,\s*chữ\s*đệm,\s*tên\s*:\s*([^\n\r]+)",
        # CMND mẫu cũ: "Họ tên: ...".
        r"^\s*Họ\s+tên\s*:\s*([^\n\r]+)",
    ))
    # Thẻ BHYT, sổ hộ khẩu... in cả tấm trên MỘT dòng ("Họ và tên: X Giới tính: Nữ Ngày sinh: ...
    # Địa chỉ: ..."); không cắt ở nhãn kế tiếp thì nguyên dòng thành họ tên (req_ce5b69530bb6).
    name = _cut_at(name, _CARD_NAME_STOPS)
    birth = _first_match(block, (
        r"^\s*Ngày\s+sinh(?:\s*/\s*Date\s+of\s+birth)?\s*:\s*([^\n\r]+)",
        r"^\s*Ngày,\s*tháng,\s*năm\s+sinh(?:\s*/\s*Date\s+of\s+birth)?\s*:\s*([^\n\r]+)",
        r"^\s*Sinh\s+ngày\s*:?\s*([^\n\r]+)",
    ))
    # Thẻ căn cước mẫu 2024 in hai nhãn trên MỘT dòng ("Date of birth:  Giới tính / Sex:") và ngày
    # sinh ở DÒNG DƯỚI ("01/01/1927 Nữ"). Dòng nhãn khi đó chỉ bắt được chữ "Giới tính / Sex:" →
    # người mất năm sinh, luật thế hệ không chốt được gia đình (req_06248b349f90).
    if not re.search(r"\d{4}", birth):
        birth = _first_match(block, (
            r"Date\s+of\s+birth\s*:[^\n\r]*[\r\n]+\s*(\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{4})",
        )) or birth
    # Thẻ mẫu cũ in ngày sinh và giới tính trên CÙNG một dòng ("28/05/1955 Giới tính / Sex: Nữ").
    birth = _cut_at(birth, (r"Gi[oớ]i\s*t[ií]nh", r"\bSex\b"))
    # OCR thẻ hay rụng dấu ":" sau nhãn song ngữ ("Giới tính / Sex Nam", "Số / No 0..."); bắt buộc ":" thì
    # cả tấm thẻ mất số + giới tính và biến khỏi bước phân vai.
    gender = _first_match(block, (
        r"Giới\s*tính(?:\s*/\s*Sex)?\s*:?\s*(Nam|Nữ|Male|Female)",
    ))
    # Mẫu 2024 in hai nhãn trên MỘT dòng ("Date of birth:  Giới tính / Sex:") và ngày sinh + giới tính
    # ở DÒNG DƯỚI ("01/01/1990 Nam").
    next_line = re.search(
        r"Date\s+of\s+birth\s*:[^\n\r]*[\r\n]+\s*(\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{4})(?:\s+(Nam|Nữ))?",
        block,
        flags=re.IGNORECASE,
    )
    if next_line and not re.search(r"\d{4}", birth):
        birth = next_line.group(1)
    # Thẻ mẫu cũ in ngày sinh và giới tính trên CÙNG một dòng ("28/05/1955 Giới tính / Sex: Nữ").
    birth = _cut_at(birth, (r"Gi[oớ]i\s*t[ií]nh", r"\bSex\b"))
    if next_line and not gender and next_line.group(2):
        gender = next_line.group(2)
    if is_death:
        # Giấy khai tử: chỉ dòng "Số định danh cá nhân" ĐẦU TIÊN là của người chết. Dòng đó trống thì người
        # chết không có số — tìm tiếp xuống dưới sẽ vớ số người đi khai tử, hoặc số trên giấy khác bị ghép
        # chung trang (phiếu từ chối tiếp nhận không có dòng họ tên nên dính vào trang trích lục).
        label = re.search(
            r"Số\s+định\s+danh\s+cá\s+nhân(?:\s*/[^:\n]+)?\s*:[ \t]*(?:\n[ \t]*)?([0-9][0-9 ]{8,})?",
            block,
            flags=re.IGNORECASE,
        )
        id_number = (label.group(1) or "").strip() if label else ""
    else:
        id_number = _first_match(block, (
            r"Số\s*/\s*No\.?\s*:?\s*([0-9 ]{9,})",
            r"Số\s+định\s+danh\s+cá\s+nhân(?:\s*/[^:\n]+)?\s*:\s*([0-9 ]{9,})",
            r"^\s*SỐ\s+([0-9 ]{9,})",
        ))
    ethnicity = _first_match(block, (
        r"Dân\s*tộc\s*:\s*([^\n\r]+?)(?=\s+Quốc\s*tịch|$)",
    ))
    nationality = _first_match(block, (
        r"Quốc\s*tịch(?:\s*/\s*Nationality)?\s*:?\s*([^\n\r]+)",
    ))
    # Số CCCD 12 chữ số mã hoá sẵn giới tính + năm sinh. OCR rụng dòng "Giới tính"/"Ngày sinh" ở
    # một tấm thì vẫn đọc được từ số, không thì cả người biến khỏi bước phân vai theo thế hệ.
    if is_identity and not gender:
        gender = _id_gender(id_number)
    if is_identity:
        birth = reconcile_birth_with_id(birth, id_number, gender)
    # CMND 9 số mẫu cũ không in giới tính, số cũng không mã hoá: vẫn là một người trên giấy (đối chiếu tên / số).
    if is_identity and not gender and len(_digits(id_number)) == 9:
        gender = "Không xác định"
    if not name or not birth or not gender:
        return None

    status = "đã chết" if is_death else "không xác định"
    section = (
        f"Họ tên: {name}\n"
        f"Số CCCD/CMND: {_digits(id_number) or 'Không xác định'}\n"
        f"Ngày sinh: {birth}\n"
        f"Giới tính: {gender}\n"
        f"Dân tộc: {ethnicity or 'Không xác định'}\n"
        f"Quốc tịch: {nationality or 'Không xác định'}\n"
        f"Trạng thái: {status}\n"
        f"Nguồn: {document.get('name') or '(không tên)'}\n"
        "Căn cứ phân vai: Nhân thân chính đọc trực tiếp từ OCR của tài liệu."
    )
    return {
        "section": section,
        "name": name,
        "year": _role_year(section),
        "gender": _fold(gender),
        "score": 10,
        "is_identity": is_identity,
        # Ba khoá dưới chỉ có nghĩa với CCCD/CMND — trích lục khai tử không cấp giấy tờ tùy thân.
        "id": _digits(id_number) if is_identity else "",
        "issue_date": _card_issue_date(block) if is_identity else "",
        "issue_place": _card_issue_place(block) if is_identity else "",
        # Giấy tờ tùy thân CỦA NGƯỜI CHẾT chép trên giấy khai tử (cha / mẹ đã mất không còn thẻ để nộp).
        "death_id": _death_id_facts(block, id_number) if is_death else {},
        "source": str(document.get("name") or "(không tên)"),
    }


_DEATH_DECLARANT_RE = re.compile(r"ng[uư][oờ]i\s+đi\s+(?:khai\s+tử|đăng\s+ký)", re.IGNORECASE)


def _death_id_facts(block: str, id_number: str) -> dict:
    """Số / ngày cấp / nơi cấp giấy tờ tùy thân của người chết, đọc ở dòng "Giấy tờ tùy thân" của phần người được khai tử
    ("…Căn cước công dân số X, Cục CS QLHC về TTXH cấp ngày dd/mm/yyyy"). Chỉ đọc TRƯỚC phần người đi khai tử: dòng
    giấy tờ phía sau là của người đi khai."""
    stop = _DEATH_DECLARANT_RE.search(block)
    part = block[:stop.start()] if stop else block
    line = _first_match(part, (r"Gi[aấ]y\s*t[oờ]\s*t[uù]y\s*th[aâ]n\s*:?\s*([^\n\r]+)",))
    number = re.search(r"(?<!\d)(\d{12}|\d{9})(?!\d)", line)
    number = number.group(1) if number else _digits(id_number)
    date = re.search(r"c[aấ]p\s*ng[aà]y\s*:?\s*(\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{4})", line, flags=re.IGNORECASE)
    place = ""
    if number and date:
        between = line[line.find(number) + len(number):date.start()] if number in line else ""
        place = _card_issue_place(between.strip(" ,.;:-")) if between.strip(" ,.;:-") else ""
    if len(number) not in {9, 12}:
        return {}
    return {"id": number, "issue_date": re.sub(r"\s+", "", date.group(1)) if date else "", "issue_place": place}


# ---------------------------------------------------------------------------
# TỜ KHAI ĐĂNG KÝ KHAI SINH — NGUỒN SỐ 1 CỦA PHÂN VAI
#
# Tờ khai là giấy tờ DUY NHẤT trong hồ sơ ghi thẳng quan hệ ("người mẹ", "người cha",
# "người được đăng ký khai sinh"). CCCD/CMND chỉ nói về CHÍNH người trên thẻ, không
# nói vai, nên chỉ dùng để BÙ field tờ khai bỏ trống/mờ. Python tự đọc tờ khai để một
# lượt phân vai hỏng của LLM không làm mất trắng khối con/cha/mẹ — sanitize_extracted_fields
# xoá sạch field của vai bị ghi "Không xác định".
# ---------------------------------------------------------------------------

# Mỗi dòng chỉ khớp MỘT nhãn; thứ tự trong tuple là thứ tự thử: nhãn "người yêu cầu"/
# "người mẹ"/"người cha" phải thử TRƯỚC nhãn trần "Họ, chữ đệm, tên:" của người được đăng ký khai sinh.
_NAME_LABEL = r"H[oọ][,.]?(?:\s*ch[uữ]\s*[dđ][eệ]m)?[,.]?\s*(?:v[aà]\s+)?t[eê]n"
_DECLARATION_ANCHORS = (
    ("nguoi_yeu_cau", rf"^\s*{_NAME_LABEL}\s+(?:c[uủ]a\s+)?(?:ng[uư][oờ]i\s+)?y[eê]u\s*c[aầ]u\s*:\s*(.*)$"),
    ("me", rf"^\s*{_NAME_LABEL}\s+(?:c[uủ]a\s+)?(?:ng[uư][oờ]i\s+)?m[eẹ]\s*:\s*(.*)$"),
    ("cha", rf"^\s*{_NAME_LABEL}\s+(?:c[uủ]a\s+)?(?:ng[uư][oờ]i\s+)?(?:cha|b[oố])\s*:\s*(.*)$"),
    ("con", rf"^\s*{_NAME_LABEL}\s*:\s*(.*)$"),
)
# Hết phần khai nhân thân — không để khối cha/mẹ nuốt sang mục cam đoan.
_DECLARATION_TERMINATORS = (
    r"^\s*[DĐ][aã]\s+[dđ][aă]ng\s+k[yý]\s+khai\s+sinh\s+t[aạ]i",
    r"^\s*T[oô]i\s+cam\s+[dđ]oan",
    r"^\s*[DĐ][eề]\s+ngh[iị]\s+c[aấ]p\s+b[aả]n\s+sao",
    r"^\s*Gi[aấ]y\s+khai\s+sinh\s+s[oố]",
)


def _strip_marker(value) -> str:
    """Bỏ chú thích chân trang "(2)", "(5)" biểu mẫu in sẵn đứng trước giá trị thật."""
    return re.sub(r"^(?:\s*\(\d+\))+\s*", "", str(value or "")).strip()


# Người dân rất hay ghi chú trạng thái ngay sau họ tên cha/mẹ trên tờ khai: "Hồ Bá Thích (Mất)",
# "Nguyễn Văn A (đã chết)". Chú thích đó KHÔNG phải một phần họ tên: giữ lại thì tên lệch hẳn một
# tiếng so với CCCD/trích lục khai tử nên khối vai không bù được số định danh/giới tính, rồi
# sanitize_extracted_fields coi vai đó là người lạ và xoá trắng toàn bộ Father_*/Mother_*.
_DEATH_NOTE_RE = re.compile(r"\b(?:da\s+chet|da\s+mat|chet|mat|tu\s+tran|qua\s+doi)\b")


def split_name_note(value) -> tuple[str, str]:
    """Tách "Hồ Bá Thích (Mất)" thành ("Hồ Bá Thích", "Mất").

    Ghi chú còn được viết trong ngoặc nhọn / ngoặc vuông ("<Đã chết>"); để dính vào họ tên thì mọi phép so tên với
    trích lục khai tử, CCCD của chính người đó đều trượt."""
    text = str(value or "").strip()
    note = " ".join(found.strip() for found in re.findall(r"[(<\[]([^)>\]]*)[)>\]]", text))
    name = re.sub(r"\s*[(<\[][^)>\]]*[)>\]]", " ", text)
    return re.sub(r"\s+", " ", name).strip(" .,;:-"), note.strip()


def _cut_at(value, stops: tuple[str, ...]) -> str:
    """Một dòng tờ khai thường gộp nhiều nhãn ("Năm sinh: ... Dân tộc: ... Quốc tịch: ...")."""
    text = str(value or "")
    for stop in stops:
        match = re.search(stop, text, flags=re.IGNORECASE)
        if match:
            text = text[:match.start()]
    return text.strip(" .,;:-")


# ---------------------------------------------------------------------------
# GIẤY ỦY QUYỀN — NGƯỜI ĐƯỢC ỦY QUYỀN LÀ NGƯỜI YÊU CẦU
#
# Hồ sơ có giấy ủy quyền nghĩa là người đi nộp là BÊN ĐƯỢC ỦY QUYỀN, nên khối "Thông tin người yêu
# cầu" phải mang nhân thân người đó (ô quan hệ tích "Khác"), không phải người được khai sinh.
# Python đọc thẳng mục "Bên được ủy quyền" từ OCR để không phụ thuộc agent trích xuất.
# ---------------------------------------------------------------------------

_AUTHORIZED_TAG = "nguoi_duoc_uy_quyen"
_AUTHORIZED_BASIS = 'Mục "Bên được ủy quyền" trên giấy ủy quyền, Python đọc trực tiếp OCR.'

# Sau nhãn mục chỉ được là chú thích trong ngoặc ("(Bên B)", "(sau đây gọi là Bên B)") rồi dấu ":"
# kèm dữ liệu, hoặc hết dòng. Câu văn mở đầu bằng nhãn ("Người được uỷ quyền được quyền thay mặt ...
# để:") nằm trong phần nội dung ủy quyền, KHÔNG phải dòng mở mục: bắt nhầm thì dòng kế tiếp
# ("- Nộp hộ và nhận hộ hồ sơ ...") bị đọc thành họ tên người yêu cầu.
_HEADER_TAIL = r"\s*(?:\([^)]*\))?\)?\s*(?:[:.\-–]\s*(.*))?$"
# Dòng MỞ mục người được ủy quyền. Neo đầu dòng để không bắt nhầm câu cam kết "... giữa bên ủy
# quyền và bên được ủy quyền" hay dòng chữ ký "BÊN ỦY QUYỀN   BÊN ĐƯỢC ỦY QUYỀN".
_AUTHORIZED_HEADER_RE = re.compile(
    r"^(?:[ivx]+\s*[.)/]\s*|\d+\s*[.)/]\s*|[a-d]\s*[.)]\s*|[-+*•]\s*)?(?:ben\s+b\s*[(:-]?\s*)?"
    r"(?:ben|nguoi)\s+(?:duoc|nhan)\s+uy\s+quyen\b" + _HEADER_TAIL
)
# Dòng mở mục khác → hết mục người được ủy quyền.
_AUTHORIZED_BLOCK_END_RE = re.compile(
    r"^(?:[ivx]+\s*[.)/]|\d+\s*[.)/])\s|"
    r"^(?:ben\s+uy\s+quyen|nguoi\s+uy\s+quyen|noi\s+dung|pham\s+vi|thoi\s+han|cam\s+ket)\b|"
    r"^[─━\-]{3,}\s*trang\b"
)
# Giấy ủy quyền viết ngôi thứ nhất, không có mục "Bên được ủy quyền": "Tôi là: ... Bằng giấy này, tôi
# ủy quyền cho: Ông: ... Nội dung ủy quyền: ...". Nhân thân bên được ủy quyền nằm từ dòng "tôi ủy quyền
# cho" tới dòng nội dung/phạm vi ủy quyền. Cần chữ "tôi"/"nay" đứng ngay trước để không bắt câu chú
# thích "Trường hợp người yêu cầu ủy quyền cho người khác ..." của tờ khai.
_FIRST_PERSON_AUTHORIZED_RE = re.compile(
    r"^(?:.*[\s,.;:])?(?:toi|nay|chung\s+toi)\s+(?:xin\s+|dong\s+y\s+)?uy\s+quyen\s+cho\b"
)
_FIRST_PERSON_AUTHORIZED_END_RE = re.compile(
    r"^(?:noi\s+dung|pham\s+vi|thoi\s+han|cam\s+ket|(?:ben|nguoi)\s+(?:(?:duoc|nhan)\s+)?uy\s+quyen)\b|"
    r"^[─━\-]{3,}\s*trang\b"
)
# Họ tên người Việt dài nhất cỡ "Công Tằng Tôn Nữ Thị Kim Hoa"; dài hơn là câu văn đọc nhầm.
_MAX_NAME_WORDS = 8
_AUTHORIZED_NAME_LABEL_RE = re.compile(
    r"^[-+*•]?\s*(?:ong\s*/\s*ba|ong\s*\(\s*ba\s*\)|ong|ba|anh|chi|"
    r"ho\s*,?\s*(?:va\s+)?(?:chu\s*dem\s*,?\s*(?:va\s+)?)?ten|ten)\s*:"
)
_AUTHORIZED_RESIDENCE_LABEL_RE = re.compile(
    r"^[-+*•]?\s*(?:noi\s*(?:dang\s*ky\s*)?(?:thuong\s*tru|cu\s*tru|o(?:\s*hien\s*nay)?)|dia\s*chi|"
    r"(?:ho\s*khau\s*)?thuong\s*tru|hktt|cho\s*o(?:\s*hien\s*nay)?)\b[^:]*:"
)
_AUTHORIZED_NAME_STOPS = (
    r"\bsinh\s+n[aă]m\b", r"\bn[aă]m\s+sinh\b", r"\bng[aà]y\s+sinh\b", r"\bsinh\s+ng[aà]y\b",
    r"\bs[oố]\s+(?:CCCD|CMND|c[aă]n\s+c[uư][oớ]c|đ[iị]nh\s+danh)", r"\bCCCD\b", r"\bCMND\b",
    r"\bgi[oớ]i\s+t[ií]nh\b", r"[,;(]",
)
_HONORIFIC_RE = re.compile(r"^(?:ông\s*/\s*bà|ông|bà|anh|chị)\s*[:.]?\s+", re.IGNORECASE)
_AUTHORIZED_ID_RE = re.compile(
    r"(?:cccd|cmnd|can\s*cuoc(?:\s*cong\s*dan)?|dinh\s*danh(?:\s*ca\s*nhan)?|chung\s*minh\s*nhan\s*dan)"
    r"[^\d\n]{0,25}?(\d[\d .]{7,18}\d)"
)
_AUTHORIZED_BIRTH_RE = re.compile(
    r"(?:sinh\s*nam|nam\s*sinh|ngay\s*sinh|sinh\s*ngay)[^\d\n]{0,6}(\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{4})"
)
_AUTHORIZED_ISSUE_DATE_RE = re.compile(
    r"(?:ngay\s*cap|cap\s*ngay)[^\d\n]{0,6}(\d{1,2}[/.-]\d{1,2}[/.-]\d{4})"
)


def _authorized_block_lines(
    text: str, header_re: re.Pattern = _AUTHORIZED_HEADER_RE, end_re: re.Pattern = _AUTHORIZED_BLOCK_END_RE
) -> list[str]:
    """Các dòng thuộc mục "Bên được ủy quyền" đầu tiên có dữ liệu; rỗng nếu không có giấy ủy quyền."""
    lines = str(text or "").splitlines()
    for index, line in enumerate(lines):
        header = header_re.match(_fold(line))
        if not header:
            continue
        block: list[str] = []
        # Giá trị có thể viết liền trên dòng mở mục: "Bên được ủy quyền: Ông Nguyễn Văn A, sinh năm ..."
        inline = line[line.find(":") + 1:].strip() if ":" in line else ""
        if inline:
            block.append(inline)
        for follow in lines[index + 1:index + 12]:
            folded = _fold(follow)
            if end_re.match(folded):
                break
            if follow.strip():
                block.append(follow.strip())
        if block:
            return block
    return []


def _authorized_person_from_lines(block: list[str]) -> dict:
    name = residence = issue_place = ""
    for index, line in enumerate(block):
        folded = _fold(line)
        value = line[line.find(":") + 1:].strip() if ":" in line else ""
        if not name and (_AUTHORIZED_NAME_LABEL_RE.match(folded) or (index == 0 and not value)):
            candidate = value or line
            name = _HONORIFIC_RE.sub("", _cut_at(_HONORIFIC_RE.sub("", candidate), _AUTHORIZED_NAME_STOPS))
        elif not residence and _AUTHORIZED_RESIDENCE_LABEL_RE.match(folded):
            residence = value
        elif not issue_place and re.match(r"^[-+*•]?\s*noi\s*cap\b", folded):
            issue_place = value
    joined = _fold("\n".join(block))
    id_match = _AUTHORIZED_ID_RE.search(joined)
    birth_match = _AUTHORIZED_BIRTH_RE.search(joined)
    issue_match = _AUTHORIZED_ISSUE_DATE_RE.search(joined)
    # Họ tên phải có ít nhất hai tiếng chữ cái — dòng trống "Ông/bà: ......" không phải họ tên;
    # quá dài là câu văn (vd dòng nội dung ủy quyền) chứ không phải họ tên.
    if not 2 <= len(re.findall(r"[^\W\d_]{1,}", name)) <= _MAX_NAME_WORDS:
        name = ""
    return {
        "name": re.sub(r"\s+", " ", name).strip(" .,;:-"),
        "id": _digits(id_match.group(1)) if id_match else "",
        "birth": birth_match.group(1) if birth_match else "",
        "issue_date": issue_match.group(1) if issue_match else "",
        "issue_place": _cut_at(issue_place, (r"[,;]",)),
        "residence": residence,
    }


def _authorized_person(documents: list[dict]) -> dict | None:
    """Người được ủy quyền ghi trên giấy ủy quyền trong hồ sơ; None nếu không có."""
    for document in documents:
        text = str(document.get("text") or "")
        if "uy quyen" not in _fold(text):
            continue
        for header_re, end_re in (
            (_AUTHORIZED_HEADER_RE, _AUTHORIZED_BLOCK_END_RE),
            (_FIRST_PERSON_AUTHORIZED_RE, _FIRST_PERSON_AUTHORIZED_END_RE),
        ):
            person = _authorized_person_from_lines(_authorized_block_lines(text, header_re, end_re))
            if person["name"] or person["id"]:
                return {**person, "source": document.get("name") or "(không tên)"}
    return None


def _render_authorized(documents: list[dict]) -> str:
    person = _authorized_person(documents)
    if not person:
        return ""
    lines = [
        f"Họ tên: {person['name'] or 'Không xác định'}",
        f"Năm sinh: {person['birth'] or 'Không xác định'}",
        f"Số CCCD/CMND: {person['id'] or 'Không xác định'}",
        f"Ngày cấp: {person['issue_date'] or 'Không xác định'}",
        f"Nơi cấp: {person['issue_place'] or 'Không xác định'}",
        f"Nơi cư trú: {person['residence'] or 'Không xác định'}",
        f"Nguồn: {person['source']}",
        f"Căn cứ: {_AUTHORIZED_BASIS}",
    ]
    return (
        f"<{_AUTHORIZED_TAG}>\n"
        + "\n".join(lines)
        + f"\n</{_AUTHORIZED_TAG}>\n"
        "Hồ sơ có GIẤY ỦY QUYỀN: người đi nộp là người trong khối <nguoi_duoc_uy_quyen>. BẮT BUỘC trả "
        "Authorized_* theo đúng người đó (ngày cấp/nơi cấp/nơi cư trú bù từ CCCD của chính người đó nếu "
        "có trong hồ sơ). Người được ủy quyền KHÔNG phải con/cha/mẹ trừ khi trùng cả họ tên lẫn số định "
        "danh với vai đó.\n"
    )


def authorized_residence_area(line) -> dict | None:
    """Dòng nơi cư trú trên giấy ủy quyền -> object địa bàn; giấy ủy quyền hay ngăn bằng gạch ngang."""
    return _residence_from_declaration_line(re.sub(r"\s+[-–]\s+", ", ", str(line or "")))


# ---------------------------------------------------------------------------
# GIẤY ỦY QUYỀN — NGƯỜI ỦY QUYỀN LÀ NGƯỜI YÊU CẦU (cấu hình theo tài khoản)
#
# Phường Hiệp Hòa (Bắc Ninh) coi BÊN ỦY QUYỀN là người yêu cầu ở mục I; nơi khác vẫn là bên được ủy
# quyền (xem trên). Server đặt cờ theo tài khoản (mapper.with_account_process_options); có cờ thì
# Python đọc thêm mục "Bên ủy quyền" ra khối <nguoi_uy_quyen> cho mapper.
# ---------------------------------------------------------------------------

GRANTOR_AS_REQUESTER_OPTION = "grantorAsRequester"
GRANTOR_TAG = "nguoi_uy_quyen"
_GRANTOR_BASIS = 'Mục "Bên ủy quyền" trên giấy ủy quyền, Python đọc trực tiếp OCR.'

# Dòng MỞ mục bên ủy quyền. Bỏ dòng nhắc cả hai bên ("Bên ủy quyền và bên được ủy quyền cam kết...",
# dòng chữ ký "BÊN ỦY QUYỀN   BÊN ĐƯỢC ỦY QUYỀN").
_GRANTOR_HEADER_RE = re.compile(
    r"^(?:[ivx]+\s*[.)/]\s*|\d+\s*[.)/]\s*|[a-d]\s*[.)]\s*|[-+*•]\s*)?(?:ben\s+a\s*[(:-]?\s*)?"
    r"(?:ben|nguoi)\s+uy\s+quyen\b(?!.*\b(?:duoc|nhan)\s+uy\s+quyen)(?!\s*va\b)" + _HEADER_TAIL
)
# Dòng mở mục khác → hết mục bên ủy quyền.
_GRANTOR_BLOCK_END_RE = re.compile(
    r"^(?:[ivx]+\s*[.)/]|\d+\s*[.)/])\s|"
    r"^(?:ben\s+b\b|(?:ben|nguoi)\s+(?:duoc|nhan)\s+uy\s+quyen|noi\s+dung|pham\s+vi|thoi\s+han|cam\s+ket)\b|"
    r"^[─━\-]{3,}\s*trang\b"
)
# Giấy ủy quyền viết ngôi thứ nhất, không có mục "Bên ủy quyền": "Tôi tên là: ... Bằng giấy này, tôi ủy
# quyền cho mẹ tôi: Họ và tên: ...". Nhân thân bên ủy quyền nằm từ dòng "Tôi tên là" tới dòng "ủy quyền cho".
_FIRST_PERSON_GRANTOR_RE = re.compile(r"^toi\s+(?:ten\s+)?la\s*:?\s*(.*)$")
_FIRST_PERSON_GRANTOR_END_RE = re.compile(
    r"^.*\buy\s+quyen\s+cho\b|^(?:noi\s+dung|pham\s+vi|thoi\s+han|cam\s+ket)\b|^[─━\-]{3,}\s*trang\b"
)
# Dòng ngay dưới chữ "Người ủy quyền" ở cuối giấy là chỗ ký/điểm chỉ, không phải họ tên.
_SIGNATURE_NOISE_RE = re.compile(r"\b(?:ngon\s+(?:tro|cai)|van\s+tay|diem\s+chi|ky\s*,?\s*(?:ghi\s+ro|ten))\b")


def grantor_as_requester(options: dict | None) -> bool:
    return (options or {}).get(GRANTOR_AS_REQUESTER_OPTION) is True


def _grantor_person(documents: list[dict]) -> dict | None:
    """Bên ủy quyền ghi trên giấy ủy quyền trong hồ sơ; None nếu không có."""
    for document in documents:
        text = str(document.get("text") or "")
        if "uy quyen" not in _fold(text):
            continue
        for header_re, end_re in (
            (_GRANTOR_HEADER_RE, _GRANTOR_BLOCK_END_RE),
            (_FIRST_PERSON_GRANTOR_RE, _FIRST_PERSON_GRANTOR_END_RE),
        ):
            person = _authorized_person_from_lines(_authorized_block_lines(text, header_re, end_re))
            if _SIGNATURE_NOISE_RE.search(_fold(person["name"])):
                person["name"] = ""
            if person["name"] or person["id"]:
                return {**person, "source": document.get("name") or "(không tên)"}
    return None


def _render_grantor(documents: list[dict], options: dict | None) -> str:
    person = _grantor_person(documents) if grantor_as_requester(options) else None
    if not person:
        return ""
    lines = [
        f"Họ tên: {person['name'] or 'Không xác định'}",
        f"Năm sinh: {person['birth'] or 'Không xác định'}",
        f"Số CCCD/CMND: {person['id'] or 'Không xác định'}",
        f"Ngày cấp: {person['issue_date'] or 'Không xác định'}",
        f"Nơi cấp: {person['issue_place'] or 'Không xác định'}",
        f"Nơi cư trú: {person['residence'] or 'Không xác định'}",
        f"Nguồn: {person['source']}",
        f"Căn cứ: {_GRANTOR_BASIS}",
    ]
    return f"<{GRANTOR_TAG}>\n" + "\n".join(lines) + f"\n</{GRANTOR_TAG}>\n"


# ---------------------------------------------------------------------------
# TỜ KHAI HỘ TỊCH CỦA THỦ TỤC KHÁC — CHỈ LẤY NHÂN THÂN NGƯỜI YÊU CẦU
#
# Người dân hay nộp nhầm tờ khai của thủ tục khác (vd "Tờ khai cấp bản sao trích lục hộ tịch")
# thay cho tờ khai đăng ký khai sinh. Tờ đó không chốt được vai con/cha/mẹ, nhưng dòng
# "Họ, chữ đệm, tên người yêu cầu" vẫn là lời khai về người đang đi nộp hồ sơ. Dòng quan hệ của
# biểu mẫu khác hỏi chuyện khác (quan hệ với người được cấp bản sao...) và OCR đọc ra những chữ như
# "Bản chính" → KHÔNG tin; mapper luôn tích "Khác" cho cán bộ soát.
# ---------------------------------------------------------------------------

OTHER_DECLARATION_TAG = "nguoi_yeu_cau_to_khai_khac"
_OTHER_DECLARATION_BASIS = (
    'Dòng "người yêu cầu" trên tờ khai của thủ tục khác, Python đọc trực tiếp OCR; '
    "không dùng dòng quan hệ."
)
_OTHER_REQUESTER_RE = re.compile(_DECLARATION_ANCHORS[0][1], flags=re.IGNORECASE)
# Khối người yêu cầu dừng ở dòng họ tên kế tiếp (người được cấp bản sao...) hoặc câu đề nghị.
_OTHER_REQUESTER_END_RE = re.compile(
    rf"^\s*(?:{_NAME_LABEL}\b|[DĐ][eề]\s+ngh[iị]|T[oô]i\s+cam\s+[dđ]oan|K[ií]nh\s+g[uử]i)",
    flags=re.IGNORECASE,
)
_OTHER_LINE_LABEL_RE = re.compile(r"^[^:]{2,40}:")


def _other_declaration_lines(text: str) -> list[str]:
    lines = str(text or "").splitlines()
    for index, line in enumerate(lines):
        if _OTHER_REQUESTER_RE.match(line):
            end = next(
                (
                    stop
                    for stop in range(index + 1, len(lines))
                    if _OTHER_REQUESTER_END_RE.match(lines[stop])
                ),
                len(lines),
            )
            return lines[index:end]
    return []


def _other_declaration_residence(block: list[str]) -> str:
    """Dòng "Nơi cư trú", nối cả dòng tràn (vd tên tỉnh rơi xuống dòng dưới, không có nhãn)."""
    for index, line in enumerate(block):
        found = re.search(r"N[oơ]i\s+c[uư]\s+tr[uú]\s*:?\s*(.*)$", line, flags=re.IGNORECASE)
        if not found:
            continue
        parts = [_strip_marker(found.group(1))]
        for extra in block[index + 1:]:
            if _OTHER_LINE_LABEL_RE.match(extra.strip()):
                break
            parts.append(extra.strip())
        return ", ".join(part.strip(" ,.;") for part in parts if part.strip(" ,.;"))
    return ""


def _other_declaration_requester(documents: list[dict]) -> dict | None:
    """Người yêu cầu ghi trên tờ khai KHÔNG phải tờ khai đăng ký khai sinh; None nếu không có."""
    reregistration = {id(document) for document in _declaration_documents(documents)}
    for document in documents:
        text = str(document.get("text") or "")
        if id(document) in reregistration or "to khai" not in _fold(text):
            continue
        block = _other_declaration_lines(text)
        if not block:
            continue
        head = _OTHER_REQUESTER_RE.match(block[0]).group(1)
        name = split_name_note(
            _strip_marker(_cut_at(head, (r"Ng[aà]y[,\s]", r"N[aă]m\s+sinh", r"Sinh\s+ng[aà]y")))
        )[0]
        body = "\n".join(block)
        identity = _digits(_first_match(body, (
            r"S[oố]\s+[dđ][iị]nh\s+danh[^:\n]*:?\s*([0-9][0-9 ]{8,})",
            r"(?:CCCD|CMND|C[aă]n\s+c[uư][oớ]c|Ch[uứ]ng\s+minh)[^0-9\n]{0,40}?([0-9][0-9 ]{8,})",
        )))
        issue_date = normalize_date(_first_match(body, (
            r"(?:C[aấ]p\s+ng[aà]y|Ng[aà]y\s+c[aấ]p)\s*:?\s*(\d{1,2}[/.-]\d{1,2}[/.-]\d{4})",
        )).replace(".", "/"))
        issue_place = _cut_at(
            _first_match(body, (r"N[oơ]i\s+c[aấ]p\s*:?\s*([^\n\r]+)",)),
            (r"Quan\s*h[eệ]", r"C[aấ]p\s+ng[aà]y"),
        )
        if len(_fold(name).split()) < 2 and len(identity) not in {9, 12}:
            continue
        return {
            "name": name if len(_fold(name).split()) >= 2 else "",
            "id": identity if len(identity) in {9, 12} else "",
            "issue_date": issue_date,
            "issue_place": normalize_issuer(issue_place) if issue_place else "",
            "residence": _other_declaration_residence(block),
            "source": document.get("name") or "(không tên)",
        }
    return None


def _render_other_declaration(documents: list[dict]) -> str:
    person = _other_declaration_requester(documents)
    if not person:
        return ""
    lines = [
        f"Họ tên: {person['name'] or 'Không xác định'}",
        f"Số CCCD/CMND: {person['id'] or 'Không xác định'}",
        f"Ngày cấp: {person['issue_date'] or 'Không xác định'}",
        f"Nơi cấp: {person['issue_place'] or 'Không xác định'}",
        f"Nơi cư trú: {person['residence'] or 'Không xác định'}",
        f"Nguồn: {person['source']}",
        f"Căn cứ: {_OTHER_DECLARATION_BASIS}",
    ]
    return (
        f"<{OTHER_DECLARATION_TAG}>\n"
        + "\n".join(lines)
        + f"\n</{OTHER_DECLARATION_TAG}>\n"
        "Khối <nguoi_yeu_cau_to_khai_khac> do Python tự điền vào mục người yêu cầu; KHÔNG dùng nó để "
        "trả Requester_* hay đổi vai con/cha/mẹ.\n"
    )


_DECLARATION_TITLE_RE = re.compile(r"\bto khai\W+dang ky\W+(?:lai\W+)?khai sinh\b")


def _has_declaration_title(text) -> bool:
    """Có dòng tiêu đề "TỜ KHAI ĐĂNG KÝ (LẠI) KHAI SINH" (tiêu đề có thể gãy sang dòng sau). Chỉ đếm cụm "tờ khai" và
    "đăng ký khai sinh" rời nhau trong cả tệp thì tập scan kèm trích lục ("Đăng ký khai sinh tại: ...") và phiếu tra
    tàng thư ("tờ khai chứng minh nhân dân") bị nhận là tờ khai."""
    lines = [_fold(line) for line in str(text or "").splitlines()]
    return any(_DECLARATION_TITLE_RE.search(" ".join(lines[index:index + 2])) for index in range(len(lines)))


def _declaration_documents(documents: list[dict]) -> list[dict]:
    return [document for document in documents if _has_declaration_title(document.get("text"))]


def _declaration_start(lines: list[str]) -> int:
    """Dòng tiêu đề "TỜ KHAI ĐĂNG KÝ KHAI SINH" — mốc mở đầu phần khai nhân thân.

    Người dân hay nộp cả tập scan thành MỘT file, nên trước tờ khai còn bản cam đoan, đơn từ.
    Bản cam đoan cũng có dòng "Họ tên Cha: ..." nên quét từ đầu file thì vai cha bị chốt theo
    bản cam đoan, rồi nuốt luôn số CCCD ở mục "Các giấy tờ cá nhân của tôi" — vốn là của CON.
    """
    for index, line in enumerate(lines):
        if "to khai" not in _fold(line):
            continue
        window = _fold(" ".join(lines[index:index + 3]))
        if "dang ky khai sinh" in window:
            return index
    return 0


def _declaration_blocks(text) -> dict[str, str]:
    """Cắt tờ khai thành từng khối theo nhãn quan hệ in sẵn trên biểu mẫu."""
    lines = str(text or "").splitlines()
    lines = lines[_declaration_start(lines):]
    anchors: list[tuple[int, str, str]] = []
    stop_index = len(lines)
    # "Đề nghị ... đăng ký khai sinh cho người có tên dưới đây" mở đầu khối người được đăng ký
    # khai sinh. Nhãn trần "Họ, chữ đệm, tên:" đứng TRƯỚC dòng này vẫn thuộc người yêu cầu (OCR hay
    # rụng mất chữ "người yêu cầu"), nên không được nhận nhầm thành <con>.
    subject_start = next(
        (
            index
            for index, line in enumerate(lines)
            if re.search(
                r"[dđ][aă]ng\s+k[yý]\s+(?:l[aạ]i\s+)?khai\s+sinh\s+cho\s+ng[uư][oờ]i",
                line,
                flags=re.IGNORECASE,
            )
        ),
        -1,
    )
    for index, line in enumerate(lines):
        matched = False
        for tag, pattern in _DECLARATION_ANCHORS:
            found = re.match(pattern, line, flags=re.IGNORECASE)
            if found:
                if tag == "con" and 0 <= subject_start > index:
                    break
                anchors.append((index, tag, _strip_marker(found.group(1))))
                matched = True
                break
        if matched or index == 0:
            continue
        if any(re.match(pattern, line, flags=re.IGNORECASE) for pattern in _DECLARATION_TERMINATORS):
            stop_index = min(stop_index, index)

    blocks: dict[str, str] = {}
    for position, (index, tag, name) in enumerate(anchors):
        if index >= stop_index or tag in blocks:
            continue
        end = anchors[position + 1][0] if position + 1 < len(anchors) else len(lines)
        blocks[tag] = "\n".join([name, *lines[index + 1:min(end, stop_index)]])
    return blocks


# Câu "Căn cứ phân vai" của khối vai dựng TẤT ĐỊNH từ tờ khai. Dùng làm dấu nhận biết: chỉ khối
# mang đúng căn cứ này mới đủ chắc để dựng lại vai khi bước lọc đã xoá trắng field trích xuất.
_DECLARATION_ROLE_BASIS = f"{_DECLARATION_BASIS_PREFIX} đăng ký khai sinh."


def _person_from_declaration_block(tag: str, block: str, source: str) -> dict | None:
    head = block.splitlines()[0] if block else ""
    name, name_note = split_name_note(
        _strip_marker(_cut_at(head, (r"Ng[aà]y[,\s]", r"N[aă]m\s+sinh", r"Sinh\s+ng[aà]y")))
    )
    if len(_fold(name).split()) < 2:
        return None

    birth = _cut_at(
        _strip_marker(_first_match(block, (
            r"Ng[aà]y,?\s*th[aá]ng,?\s*n[aă]m\s+sinh\s*:\s*([^\n\r]+)",
            r"Ng[aà]y\s+sinh\s*:\s*([^\n\r]+)",
            r"N[aă]m\s+sinh\s*:\s*([^\n\r]+)",
        ))),
        (r"ghi\s+b[aằ]ng\s+ch[uữ]", r"D[aâ]n\s*t[oộ]c", r"Gi[oớ]i\s*t[ií]nh", r"Qu[oố]c\s*t[iị]ch"),
    )
    birth = fix_slash_month(birth)
    gender = _first_match(block, (r"Gi[oớ]i\s*t[ií]nh\s*:?\s*(?:\(\d+\))?\s*(Nam|N[uữ])",))
    ethnicity = _cut_at(
        _strip_marker(_first_match(block, (r"D[aâ]n\s*t[oộ]c\s*:?\s*([^\n\r]+)",))),
        (r"Qu[oố]c\s*t[iị]ch",),
    )
    nationality = _cut_at(
        _strip_marker(_first_match(block, (r"Qu[oố]c\s*t[iị]ch\s*:?\s*([^\n\r]+)",))),
        (r"N[oơ]i\s+sinh", r"D[aâ]n\s*t[oộ]c"),
    )
    identity = _digits(_first_match(block, (
        r"S[oố]\s+[dđ][iị]nh\s+danh[^:\n]*:?\s*([0-9][0-9 ]{8,})",
        r"(?:CCCD|CMND|C[aă]n\s+c[uư][oớ]c|Ch[uứ]ng\s+minh)[^0-9\n]{0,40}?([0-9][0-9 ]{8,})",
        # Mẫu tờ khai chỉ in "Giấy tờ tùy thân: (3) <số>": không nhận thì vai mất số định danh, thẻ mang
        # đúng số đó không được đối chiếu và ngày sinh viết tay sai năm của tờ khai thắng ngày in trên thẻ.
        r"Gi[aấ]y\s+t[oờ]\s+t[uùư][yỳ]\s+th[aâ]n\s*:?\s*(?:\(\s*\d{1,2}\s*\)\s*)?[^0-9\n]{0,40}?([0-9][0-9 ]{8,})",
    )))
    residence = _strip_marker(_first_match(block, (r"N[oơ]i\s+c[uư]\s+tr[uú]\s*:?\s*([^\n\r]+)",)))
    # Quê quán chỉ có ở mục người được đăng ký khai sinh.
    hometown = (
        _strip_marker(_first_match(block, (r"Qu[eê]\s+qu[aá]n\s*:?\s*([^\n\r]+)",)))
        if tag == "con"
        else ""
    )
    # Dòng giấy tờ tùy thân: "CCCD số 0240..., Cục CSQLHC về TTXH cấp ngày 17-12-2021".
    issue_date = _declared_date(_first_match(block, (
        r"c[aấ]p\s+ng[aà]y\s*:?\s*(\d{1,2}\s*[-/.]\s*\d{1,2}\s*[-/.]\s*\d{4})",
    )))

    # "Nơi cư trú: Đã chết" là cách tờ khai ghi cha/mẹ đã mất (biểu mẫu không có ô trạng thái);
    # cách còn lại là chú thích ngay sau họ tên — "Hồ Bá Thích (Mất)".
    if tag == "con":
        status = "còn sống"
    elif any(keyword in _fold(residence) for keyword in ("da chet", "da mat", "tu tran")) or re.search(
        r"^\(?\s*chet\s*\)?$", _fold(residence)
    ):
        status = "đã chết"
    elif _DEATH_NOTE_RE.search(_fold(name_note)):
        status = "đã chết"
    else:
        status = "không xác định"

    section = (
        f"Họ tên: {name}\n"
        f"Số CCCD/CMND: {identity or 'Không xác định'}\n"
        + (f"Ngày cấp: {issue_date}\n" if issue_date else "")
        + f"Ngày sinh: {birth or 'Không xác định'}\n"
        f"Giới tính: {gender or 'Không xác định'}\n"
        f"Dân tộc: {ethnicity or 'Không xác định'}\n"
        f"Quốc tịch: {nationality or 'Không xác định'}\n"
        f"{_RESIDENCE_LABEL}: {residence or 'Không xác định'}\n"
        + (f"{_HOMETOWN_LABEL}: {hometown}\n" if hometown else "")
        + f"Trạng thái: {status}\n"
        f"Nguồn: {source}\n"
        f"Căn cứ phân vai: {_DECLARATION_ROLE_BASIS}"
    )
    # Tờ khai in nhãn "Dân tộc:" mà để trống ("Dân tộc: (2) Quốc tịch: (2)"): LLM hay chép dân tộc của
    # con sang cha/mẹ. Không được bù từ LLM; chỉ giấy Python đọc thật (trích lục khai tử…) mới được bù.
    blank_labels = (
        {"Dân tộc"} if not ethnicity and re.search(r"D[aâ]n\s*t[oộ]c", block, flags=re.IGNORECASE) else set()
    )
    return {"section": section, "name": name, "id": identity, "blank_labels": blank_labels}


_SLASH_MONTH_RE = re.compile(r"(?<!\d)(\d{1,2})(\s*[-/.]\s*)([2-9])1(\s*[-/.]\s*)(\d{4})(?!\d)")


def fix_slash_month(value) -> str:
    """Ngày viết tay: nét gạch "/" sau tháng hay bị OCR đọc thành số 1 ("10/2/1937" → "10/21/1937"). Tháng đọc ra
    21, 31, …, 91 (không có tháng nào như vậy) → bỏ số 1 cuối."""
    return _SLASH_MONTH_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{m.group(4)}{m.group(5)}", str(value or ""))


def _declared_date(value) -> str:
    """Ngày tờ khai ghi ("05-11-1991", "5/11/1991") → dd/mm/yyyy; chỉ ghi năm thì trả đúng năm."""
    text = str(value or "")
    full = re.search(r"(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{4})", text)
    if full:
        return f"{int(full.group(1)):02d}/{int(full.group(2)):02d}/{full.group(3)}"
    year = re.search(r"\b(1[89]\d\d|20\d\d)\b", text)
    return year.group(1) if year else ""


def _blank_identity_line(section: str) -> str:
    """Trả khối vai với dòng "Số CCCD/CMND" bị xoá về "Không xác định"."""
    return _set_role_label(section, "Số CCCD/CMND", "Không xác định")


def _drop_shared_declaration_ids(roles: dict[str, dict]) -> dict[str, dict]:
    """Số định danh mà tờ khai ghi cho NHIỀU vai gia đình thì không định danh được ai → bỏ hẳn.

    Người dân rất hay chép số CCCD của CHÍNH MÌNH xuống cả dòng "Giấy tờ tùy thân" của mục
    người cha và người mẹ. Giữ số đó lại thì <cha>/<me> mang số (và qua bước bù nhân thân là
    cả GIỚI TÍNH) của con, rồi bị _validate_family_sections xoá trắng vì "trùng con" /
    "cha có giới tính Nữ" — mất sạch khối cha/mẹ dù hồ sơ có CCCD riêng của họ đọc được.
    Bỏ số đi thì phần bù theo HỌ TÊN + năm sinh vẫn ghép đúng người từ CCCD thật.

    Chỉ đếm trong _FAMILY_TAGS: một người KHÔNG thể vừa là con vừa là cha/mẹ, nhưng người yêu
    cầu trùng con/cha/mẹ là chuyện bình thường nên <nguoi_yeu_cau> giữ nguyên số.
    """
    counts: dict[str, int] = {}
    for tag, person in roles.items():
        if tag in _FAMILY_TAGS and person.get("id"):
            counts[person["id"]] = counts.get(person["id"], 0) + 1
    shared = {identity for identity, count in counts.items() if count > 1}
    if not shared:
        return roles

    cleaned: dict[str, dict] = {}
    for tag, person in roles.items():
        if tag in _FAMILY_TAGS and person.get("id") in shared:
            person = {**person, "id": "", "section": _blank_identity_line(person["section"])}
        cleaned[tag] = person
    return cleaned


def _declaration_roles(documents: list[dict]) -> dict[str, dict]:
    """Người yêu cầu/con/cha/mẹ đọc TẤT ĐỊNH từ tờ khai — không qua LLM, không phụ thuộc CCCD."""
    roles: dict[str, dict] = {}
    for document in _declaration_documents(documents):
        source = str(document.get("name") or "(không tên)")
        for tag, block in _declaration_blocks(document.get("text")).items():
            if tag in roles:
                continue
            person = _person_from_declaration_block(tag, block, source)
            if person:
                roles[tag] = person
    return _drop_shared_declaration_ids(roles)


def _declaration_relation(documents: list[dict]) -> str:
    """Dòng "Quan hệ với người được khai sinh" in sẵn trên tờ khai — căn cứ mạnh nhất của ô (5)."""
    for document in _declaration_documents(documents):
        value = _first_match(str(document.get("text") or ""), (
            r"Quan\s*h[eệ]\s+v[oớ]i\s+ng[uư][oờ]i\s+[dđ][uư][oợ]c\s+(?:khai\s+sinh|"
            r"[dđ][aă]ng\s+k[yý]\s+l[aạ]i[^:\n]*)\s*:\s*([^\n\r]+)",
        ))
        relation = _normalized_relation(_strip_marker(value))
        if relation:
            return relation
    return ""


def _same_role_person(section: str, person: dict) -> bool:
    """Khối vai này có đúng là người mà tờ khai đã chốt hay không.

    Không có số định danh hai bên thì so tên — nhưng CHA VÀ CON TRÙNG TÊN LÀ CHUYỆN
    THƯỜNG, nên tên khớp mà năm sinh lệch nhau thì chắc chắn là hai người khác nhau.
    """
    section_id, person_id = _role_id(section), str(person.get("id") or "")
    if section_id and len(person_id) in {9, 12}:
        return section_id == person_id
    if not _names_align(_role_name(section), person.get("name")):
        return False
    section_year = _role_year(section)
    person_year = _role_year(person.get("section") or "")
    return not (section_year and person_year and section_year != person_year)


_MERGE_PROTECTED_LABELS = {"Họ tên", "Nguồn", "Căn cứ phân vai"}


def _merge_role_section(primary: str, secondary: str, keep_blank=frozenset()) -> str:
    """Giữ nguyên giá trị tờ khai; chỉ nhãn còn trống mới lấy bù từ nguồn phụ (CCCD/khai tử).

    `keep_blank`: nhãn tờ khai cố ý để trống, nguồn phụ này không được bù.
    """
    if not secondary:
        return primary
    merged: list[str] = []
    for line in primary.splitlines():
        label, separator, value = line.partition(":")
        label = label.strip()
        if (
            separator
            and label not in _MERGE_PROTECTED_LABELS
            and label not in keep_blank
            and "khong xac dinh" in _fold(value)
        ):
            fallback = _labeled_value(secondary, label)
            if fallback and "khong xac dinh" not in _fold(fallback):
                line = f"{label}: {fallback}"
        elif separator and label == "Ngày sinh" and re.fullmatch(r"\d{4}", value.strip()):
            # Tờ khai mục cha/mẹ chỉ in ô "Năm sinh"; giấy tờ của chính người đó (CCCD, trích lục khai tử)
            # ghi đủ ngày CÙNG năm thì lấy ngày đủ — khác năm vẫn giữ theo tờ khai.
            fallback = _labeled_value(secondary, label)
            if re.search(r"\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{4}", fallback or "") and \
                    _year_of(fallback) == int(value.strip()):
                line = f"{label}: {fallback}"
        merged.append(line)
    return "\n".join(merged)


def _repair_family_from_declaration(
    sections: dict[str, str],
    documents: list[dict],
) -> dict[str, str]:
    """Tờ khai thắng; CCCD/trích lục khai tử chỉ bù field còn trống của CHÍNH người đó."""
    roles = _declaration_roles(documents)
    if not roles:
        return sections

    # Nguồn bù: nhân thân LLM đã phân vai + nhân thân Python đọc thẳng từ CCCD/trích lục khai tử.
    # Chỉ được dùng cho đúng người mà tờ khai đã chốt vai, không dùng để đổi vai.
    # Cặp (khối, do LLM viết?): nhãn tờ khai cố ý để trống chỉ được bù từ giấy Python đọc thật.
    fallbacks = [(section, True) for section in sections.values() if section and not _is_unknown(section)]
    fallbacks += [
        (person["section"], False)
        for document in _identity_units(documents)
        if (person := _person_from_document(document))
    ]

    result = dict(sections)
    for tag, person in roles.items():
        if tag not in _FAMILY_TAGS:
            continue
        existing = result.get(tag) or ""
        # Vai đã có sẵn ĐÚNG người thì xếp lên đầu hàng bù; agent gán nhầm người khác vào vai này
        # thì bỏ hẳn kết quả đó — tờ khai là nguồn số 1.
        ordered = fallbacks
        if not _is_unknown(existing) and _same_role_person(existing, person):
            ordered = [(existing, True), *fallbacks]

        merged = person["section"]
        blank = frozenset(person.get("blank_labels") or ())
        for candidate, from_llm in ordered:
            if _same_role_person(candidate, person):
                merged = _merge_role_section(merged, candidate, blank if from_llm else frozenset())
        result[tag] = merged
    return result


# Hồ sơ scan gộp nhiều giấy tờ vào một file: tách theo mốc trang OCR rồi mới đọc từng tấm thẻ,
# bằng không CCCD của cha ở trang giữa không bao giờ được đối chiếu với tờ khai.
_PAGE_BREAK_RE = re.compile(
    r"^[─━\-]{3,}\s*Trang\s+(\d+)\s*/\s*\d+\s*[─━\-]{3,}$",
    flags=re.IGNORECASE | re.MULTILINE,
)
_UNIT_NAME_LINE_RE = re.compile(
    r"^\s*H[oọ][,.]?\s*(?:v[aà]\s+)?(?:ch[uữ]\s*[dđ][eệ]m[,.]?\s*(?:v[aà]\s+)?)?t[eê]n",
    flags=re.IGNORECASE | re.MULTILINE,
)


# CMND mẫu cũ in "SỐ 0xxxxxxxx" đầu dòng, không có nhãn song ngữ.
_CARD_FRONT_ID_RE = re.compile(r"(?:Số\s*/\s*No\.?\s*:?|^\s*SỐ\s+)\s*([0-9 ]{9,})", flags=re.MULTILINE)
_CARD_FRONT_HEADER_RE = re.compile(r"^\s*C[OỘ]NG\s+H[OÒ]A\s+X[AÃ]\s+H[OỘ]I", flags=re.IGNORECASE | re.MULTILINE)


def _split_card_fronts(unit: dict) -> list[dict]:
    """Một trang scan nhiều mặt trước CCCD (thẻ cha + thẻ mẹ chụp chung) → mỗi thẻ một giấy.

    Không tách thì `_person_from_document` chỉ đọc thẻ ĐẦU trang, thẻ sau không được đối chiếu với tờ
    khai; vai đó giữ ngày sinh viết tay của tờ khai, sai năm là cả vai bị xoá ở bước kiểm tra thế hệ.
    """
    text = str(unit.get("text") or "")
    ids = list(_CARD_FRONT_ID_RE.finditer(text))
    if len({_digits(match.group(1)) for match in ids}) < 2:
        return [unit]
    starts = [0]
    for previous, match in zip(ids, ids[1:]):
        headers = [header.start() for header in _CARD_FRONT_HEADER_RE.finditer(text, previous.end(), match.start())]
        starts.append(headers[-1] if headers else match.start())
    name = unit.get("name") or "(không tên)"
    return [
        {**unit, "name": f"{name} (thẻ {index})", "text": text[start:end].strip()}
        for index, (start, end) in enumerate(zip(starts, starts[1:] + [len(text)]), start=1)
    ]


def _identity_units(documents: list[dict]) -> list[dict]:
    """Cắt tài liệu OCR nhiều trang thành từng giấy tờ; trang không có dòng họ tên gộp vào trang trước."""
    units: list[dict] = []
    for document in documents:
        parts = _PAGE_BREAK_RE.split(str(document.get("text") or ""))
        if len(parts) < 3:
            units.append(document)
            continue
        name = document.get("name") or "(không tên)"
        pages: list[dict] = []
        for position in range(1, len(parts) - 1, 2):
            page, body = parts[position], parts[position + 1].strip()
            if not body:
                continue
            if pages and not _UNIT_NAME_LINE_RE.search(body):
                pages[-1]["text"] += "\n" + body
                continue
            pages.append({**document, "name": f"{name} (trang {page})", "text": body})
        units.extend(pages or [document])
    return [card for unit in units for card in _split_card_fronts(unit)]


def _set_role_label(section: str, label: str, value: str) -> str:
    """Trả khối vai với MỘT nhãn được đặt lại, giữ nguyên các nhãn còn lại."""
    lines = []
    for line in section.splitlines():
        name, separator, _ = line.partition(":")
        if separator and name.strip() == label:
            line = f"{label}: {value}"
        lines.append(line)
    return "\n".join(lines)


# TH1: hồ sơ CÓ CCCD/CMND nhưng không tấm nào mang họ tên hay số định danh cha/mẹ mà tờ khai ghi
# (nộp nhầm thẻ, hoặc thẻ lệch cả tên lẫn số). Nhân thân/giấy tờ trích từ những thẻ đó là của NGƯỜI
# KHÁC, nên vai này điền theo tờ khai (tô vàng cho cán bộ soát) thay vì bỏ trống.

# TH2: thẻ trùng số định danh tờ khai ghi → họ tên, số, ngày sinh, giới tính IN trên thẻ thắng tờ khai
# viết tay; các nhãn còn lại giữ tờ khai, thẻ chỉ bù ô trống.

# Thẻ khớp họ tên người tờ khai ghi (lệch do OCR chữ viết tay) dù số tờ khai lệch/hỏng: vẫn là thẻ của
# người đó → nhân thân IN trên thẻ thắng như TH2.

# Nhân thân cha/mẹ dựng lại từ khối phân vai khi agent trích nhầm người hoặc bỏ trống cả vai.


# TH1 mở rộng: vai trên tờ khai lệch cả tên lẫn số với MỌI CCCD (thường do OCR tờ khai viết tay hỏng).
# CCCD chưa thuộc vai nào mà hợp DUY NHẤT với vai đó theo giới tính + ngày sinh → thẻ của vai đó:
# nhân thân theo thẻ, tờ khai chỉ bù ô thẻ không có, tô vàng cho cán bộ soát.
# Xa hơn thì nhiều khả năng là ông/bà nộp kèm thẻ, không phải cha/mẹ.


_ID_CENTURY_BY_CODE = {"0": 1900, "1": 1900, "2": 2000, "3": 2000, "4": 2100, "5": 2100, "8": 1800, "9": 1800}


def _is_card_unit(document: dict) -> bool:
    """Trang này là tấm thẻ thật. Tờ khai ghi "Căn cước công dân số ..." ở mục giấy tờ tùy thân và có
    dòng "Họ, chữ đệm, tên:" của con — không loại ra thì chính tờ khai thành một "thẻ" mang tên con."""
    folded = _fold(document.get("text"))
    return "to khai" not in folded and any(
        marker in folded for marker in ("full name", "date of birth", "chung minh nhan dan")
    )


def _requester_section(person: dict, sections: dict[str, str]) -> str:
    """Đổi khối người yêu cầu đọc từ tờ khai sang shape <nguoi_yeu_cau> (có "Vai trò đồng thời")."""
    role = next(
        (tag for tag in _FAMILY_TAGS if _same_role_person(sections.get(tag) or "", person)),
        "",
    )
    label = {"con": "con", "cha": "cha", "me": "mẹ"}.get(role, "không xác định")
    body = "\n".join(
        line for line in person["section"].splitlines() if not line.startswith("Trạng thái:")
    )
    return f"{body}\nVai trò đồng thời: {label}"


_MALE_VALUES = {"nam", "male"}
_FEMALE_VALUES = {"nu", "female"}
# Khoảng cách tuổi TỐI ĐA khi Python tự chốt vai đè lên agent: xa hơn thì nhiều khả năng đó là
# ông/bà nộp kèm thẻ, không phải cha/mẹ.
_MAX_MOTHER_GAP = 50
_MAX_FATHER_GAP = 70
_GENERATION_BASIS = (
    "Đúng ba người, người trẻ nhất là con; hai người lớn hơn thuộc hai giới và cách ít nhất 15 năm."
)


def _is_dead(person: dict) -> bool:
    return "da chet" in _fold(_labeled_value(person.get("section") or "", "Trạng thái"))


def _same_document_person(a: dict, b: dict) -> bool:
    """Hai giấy tờ nói về cùng MỘT người.

    Cùng loại số (12 hoặc 9 chữ số) thì số quyết định. Thiếu số hoặc một bên CMND cũ, một bên
    CCCD mới thì phải khớp CẢ họ tên lẫn năm sinh — cha và con trùng tên là chuyện thường.
    """
    id_a, id_b = a.get("id") or "", b.get("id") or ""
    if id_a and id_b and len(id_a) == len(id_b):
        return id_a == id_b
    return bool(a.get("year")) and a.get("year") == b.get("year") and _names_align(
        a.get("name"), b.get("name")
    )


def _people_from_documents(documents: list[dict], exclude: dict | None = None) -> list[dict]:
    """Mỗi NGƯỜI trong hồ sơ đúng một lần, đọc thẳng từ CCCD/CMND và giấy khai tử.

    Cha/mẹ đã mất hay nộp CẢ thẻ cũ lẫn trích lục khai tử: gộp làm một người, giữ bản đọc từ thẻ
    nhưng mang trạng thái "đã chết" để người đó không bao giờ bị chọn làm con.

    exclude: bỏ hẳn một người khỏi danh sách (thẻ của chính người đăng nhập cổng nộp kèm hồ sơ).
    """
    people: list[dict] = []
    for document in _identity_units(documents):
        person = _person_from_document(document)
        if not person or not person.get("year"):
            continue
        if exclude and _same_document_person(exclude, person):
            continue
        index = next(
            (i for i, known in enumerate(people) if _same_document_person(known, person)),
            None,
        )
        if index is None:
            people.append(person)
            continue
        known = people[index]
        keep = person if person.get("is_identity") and not known.get("is_identity") else known
        if (_is_dead(known) or _is_dead(person)) and not _is_dead(keep):
            keep = {**keep, "section": _set_role_label(keep["section"], "Trạng thái", "đã chết")}
        people[index] = keep
    return people


def _family_from_documents(
    documents: list[dict],
    strict: bool = False,
    exclude: dict | None = None,
) -> dict[str, dict] | None:
    """Ba người đọc thẳng từ giấy tờ in sẵn → con/cha/mẹ theo thế hệ, hoặc None nếu mơ hồ.

    Luật chung: đúng ba người; người trẻ nhất CÒN SỐNG là con; hai người lớn hơn con ≥15 tuổi,
    một nam một nữ; con trùng họ với ít nhất một người thế hệ trước.

    strict=True (dùng để ĐÈ kết quả agent) thêm: con phải trùng họ CHA, và khoảng cách tuổi
    không quá xa (mẹ ≤ 50, cha ≤ 70 tuổi so với con) — ngoài ngưỡng đó để agent tự xử.
    """
    people = _people_from_documents(documents, exclude)
    if len(people) != 3:
        return None
    ordered = sorted(people, key=lambda item: item["year"])
    child, older = ordered[-1], ordered[:-1]
    if _is_dead(child) or child["year"] == older[-1]["year"]:
        return None
    if child["year"] - max(item["year"] for item in older) < 15:
        return None
    men = [item for item in older if item["gender"] in _MALE_VALUES]
    women = [item for item in older if item["gender"] in _FEMALE_VALUES]
    if len(men) != 1 or len(women) != 1:
        return None
    father, mother = men[0], women[0]
    child_surname = _surname(child["name"])
    if not child_surname:
        return None
    if strict:
        if child_surname != _surname(father["name"]):
            return None
        if child["year"] - mother["year"] > _MAX_MOTHER_GAP:
            return None
        if child["year"] - father["year"] > _MAX_FATHER_GAP:
            return None
    elif child_surname not in {_surname(father["name"]), _surname(mother["name"])}:
        return None
    return {"con": child, "cha": father, "me": mother}


def _authorized_identity(documents: list[dict]) -> dict | None:
    """Người được ủy quyền theo shape `_same_document_person` cần (id, name, year); None nếu không có."""
    person = _authorized_person(documents)
    if not person:
        return None
    # Giấy ủy quyền chỉ ghi "birth" dạng chữ; thiếu khoá year thì phép khớp tên + năm luôn trượt.
    return {"id": person["id"], "name": person["name"], "year": _year_of(person["birth"])}


def _child_is_authorized(family: dict | None, documents: list[dict]) -> bool:
    """Người con suy theo thế hệ chính là người ĐƯỢC ỦY QUYỀN đi nộp hồ sơ.

    Người được ủy quyền đi nộp hộ thì không thể là người được đăng ký khai sinh. Hồ sơ không tờ
    khai kèm thẻ của người đi nộp trẻ hơn cả nhà: luật "người trẻ nhất là con" xếp người đó vào
    <con>, đẩy người được khai sinh sang <cha> rồi đè lên phân vai đúng của agent.
    """
    child = (family or {}).get("con")
    authorized = _authorized_identity(documents) if child else None
    if not authorized:
        return False
    if _same_document_person(authorized, child):
        return True
    # Số CCCD viết tay trên giấy ủy quyền hay bị OCR đọc lệch một hai chữ số; khi đó hai số cùng 12
    # chữ số mà khác nhau nên phép so số ở trên trả False → khớp dự phòng theo tên + năm sinh.
    return bool(authorized["year"]) and authorized["year"] == child.get("year") and _names_align(
        authorized["name"], child.get("name")
    )


def _has_own_card(section: str, documents: list[dict]) -> bool:
    return any(
        person.get("is_identity") and _same_role_person(section, person) for person in _people_from_documents(documents)
    )


def _subject_from_relation_block(raw: str, sections: dict[str, str], documents: list[dict]) -> dict[str, str]:
    """Agent tự kết luận người được khai sinh CHÍNH LÀ người yêu cầu nhưng lại ghi khối <con> là người khác.

    Agent hay hiểu thẻ <con> theo nghĩa đen "con của người yêu cầu" và đặt con cái của người lập bản cam đoan vào
    đó, trong khi chính khối quan hệ của nó ghi người được khai sinh là người yêu cầu. Theo kết luận đó của agent.
    """
    if _declaration_source_names(documents):
        return sections
    relation = _section(raw, "quan_he_nguoi_yeu_cau")
    subject_name = _labeled_value(relation, "Người được đăng ký khai sinh")
    requester = _section(raw, "nguoi_yeu_cau")
    requester_name = _role_name(requester)
    child = sections.get("con") or ""
    if not (
        subject_name and requester_name and _names_align(subject_name, requester_name)
        and not _names_align(subject_name, _role_name(child))
    ):
        return sections
    lines = [line for line in requester.splitlines() if not line.startswith(("Vai trò đồng thời", "Căn cứ phân vai"))]
    section = "\n".join(lines + ["Trạng thái: còn sống"])
    return {**sections, "con": _as_family_section(section, "Agent kết luận người yêu cầu tự đăng ký khai sinh cho mình.")}


def _agent_family_plausible(sections: dict[str, str]) -> bool:
    """Agent đã có <con> còn sống và mọi cha/mẹ đã chốt đều đúng giới tính, khác người, đủ một thế hệ với con."""
    child = sections.get("con") or ""
    if _is_unknown(child) or "da chet" in _fold(_labeled_value(child, "Trạng thái")):
        return False
    child_year = _role_year(child)
    for tag, wrong_gender in (("cha", {"nu", "female"}), ("me", {"nam", "male"})):
        parent = sections.get(tag) or ""
        if _is_unknown(parent):
            continue
        if _fold(_labeled_value(parent, "Giới tính")) in wrong_gender:
            return False
        if _role_id(parent) and _role_id(parent) == _role_id(child):
            return False
        parent_year = _role_year(parent)
        if child_year and parent_year and child_year - parent_year < 15:
            return False
    return True


def _override_family_by_generation(
    sections: dict[str, str],
    documents: list[dict],
    applicant_card: dict | None = None,
) -> dict[str, str]:
    """Hồ sơ KHÔNG có tờ khai đăng ký lại → thế hệ thắng agent.

    Ca 3 CCCD hoặc 2 CCCD + 1 trích lục khai tử: vai chỉ suy được từ năm sinh + giới tính IN SẴN
    trên giấy tờ, Python đọc tất định được. Agent lại hay tráo (xếp người đã mất vào <con>, xếp con
    vào <me> vì cùng giới...), rồi bước kiểm tra xoá sạch các vai sai và biểu mẫu ra trắng. Nên khi
    luật thế hệ chốt được DUY NHẤT một gia đình hợp lý thì dùng luôn gia đình đó; agent chỉ còn
    được bù nhãn trống cho ĐÚNG người mà Python đã chốt.

    Giấy khai sinh cũ KHÔNG chặn bước này: hồ sơ hay scan cả tập thành một file, và giấy khai sinh
    trong đó nhiều khi là của CON người được khai sinh (req_06248b349f90: agent lấy chồng của
    người đó làm "cha"), hoặc chỉ là câu "bản chính giấy khai sinh bị mất" trong bản cam đoan.

    Hồ sơ kèm thẻ của CHÍNH người đăng nhập cổng (cán bộ/người nộp hộ, applicant_card) thì có bốn
    người và luật ba người không chạy — bỏ thẻ đó ra rồi thử lại. Chỉ bỏ khi cả bộ không chốt được,
    để ca người đăng nhập chính là con/cha/mẹ vẫn đi đường cũ.
    """
    if _declaration_source_names(documents):
        return sections
    family = _family_from_documents(documents, strict=True) or (
        applicant_card and _family_from_documents(documents, strict=True, exclude=applicant_card)
    )
    # Luật thế hệ xếp người được ủy quyền làm con → không đủ căn cứ đè, giữ phân vai của agent.
    if not family or _child_is_authorized(family, documents):
        return sections
    # Agent đã chốt người được khai sinh theo giấy tờ (bản cam đoan, giấy ủy quyền, giấy khai sinh của con
    # họ...) KHÁC người luật thế hệ chọn, và gia đình của agent không tự mâu thuẫn → luật thế hệ chỉ còn là dự
    # phòng: "người trẻ nhất là con" chọn nhầm con/cháu của người được khai sinh khi hồ sơ kèm giấy tờ của họ.
    # Người agent chọn phải có thẻ của CHÍNH MÌNH: người chỉ có tên trên giấy khai sinh còn nguyên (con của chủ thẻ)
    # thì không đủ căn cứ thắng một gia đình đọc thẳng từ thẻ + giấy khai tử.
    if (
        "con" in family
        and _agent_family_plausible(sections)
        and not _same_role_person(sections.get("con") or "", family["con"])
        and _has_own_card(sections.get("con") or "", documents)
    ):
        return sections
    result = dict(sections)
    for tag, person in family.items():
        merged = _as_family_section(person["section"], _GENERATION_BASIS)
        existing = sections.get(tag) or ""
        if not _is_unknown(existing) and _same_role_person(existing, person):
            merged = _merge_role_section(merged, existing)
        result[tag] = merged
    return result


def _repair_family_by_generation(
    raw: str,
    sections: dict[str, str],
    documents: list[dict],
) -> dict[str, str]:
    """Chốt ca đúng ba người khi nhãn quan hệ thiếu nhưng thế hệ xác định duy nhất.

    Mỗi người có thể xuất hiện hai lần (người yêu cầu đồng thời là cha/mẹ/con),
    nên gom theo họ tên trước khi xét năm sinh.
    """
    # Ưu tiên nhân thân được Python đọc trực tiếp từ từng tài liệu. Nhờ vậy raw
    # reason dài/bị cụt vẫn không làm mất người trẻ nhất hoặc nhầm giấy khai tử.
    family = _family_from_documents(documents)
    if family and not _child_is_authorized(family, documents):
        return {
            tag: _as_family_section(person["section"], _GENERATION_BASIS)
            for tag, person in family.items()
        }

    # Giấy tờ in sẵn đã cho đúng ba người mà luật thế hệ vẫn không chốt được → mơ hồ thật, giữ
    # nguyên. Chỉ khi OCR giấy tờ không đọc đủ người mới dựa vào nhân thân agent tự ghi ra.
    if len(_people_from_documents(documents)) == 3:
        return sections

    candidates: dict[str, dict] = {}
    for tag in ("nguoi_yeu_cau", *_FAMILY_TAGS):
        section = _section(raw, tag)
        name = _role_name(section)
        year = _role_year(section)
        gender = _fold(_labeled_value(section, "Giới tính"))
        if not name or not year or gender not in _MALE_VALUES | _FEMALE_VALUES:
            continue
        key = _fold(name)
        current = candidates.get(key)
        score = sum(bool(_labeled_value(section, label)) for label in (
            "Số CCCD/CMND", "Ngày sinh", "Giới tính", "Trạng thái", "Nguồn",
        ))
        if not current or score > current["score"]:
            candidates[key] = {
                "section": section,
                "name": name,
                "year": year,
                "gender": gender,
                "score": score,
            }

    if len(candidates) != 3:
        return sections

    ordered = sorted(candidates.values(), key=lambda item: item["year"])
    youngest = ordered[-1]
    older = ordered[:-1]
    if _is_dead(youngest) or _child_is_authorized({"con": youngest}, documents):
        return sections
    if youngest["year"] - max(item["year"] for item in older) < 15:
        return sections
    child_surname = _surname(youngest["name"])
    older_surnames = {_surname(item["name"]) for item in older}
    if not child_surname or child_surname not in older_surnames:
        return sections

    men = [item for item in older if item["gender"] in _MALE_VALUES]
    women = [item for item in older if item["gender"] in _FEMALE_VALUES]
    if len(men) != 1 or len(women) != 1:
        return sections

    return {
        "con": _as_family_section(youngest["section"], _GENERATION_BASIS),
        "cha": _as_family_section(men[0]["section"], _GENERATION_BASIS),
        "me": _as_family_section(women[0]["section"], _GENERATION_BASIS),
    }


_SPOUSE_BASIS = "Thẻ duy nhất đi cùng giấy khai tử của người cùng thế hệ (cách dưới 15 năm): hai người là cha mẹ."


def _single_card_spouse(documents: list[dict]) -> tuple[dict, dict] | None:
    """(chủ thẻ, người đã chết cùng thế hệ) khi hồ sơ không tờ khai chỉ có đúng một thẻ của người còn sống."""
    if _declaration_source_names(documents):
        return None
    people = _people_from_documents(documents)
    cards = [p for p in people if p.get("is_identity") and not _is_dead(p)]
    if len(cards) != 1 or not cards[0].get("year"):
        return None
    card = cards[0]
    dead = [
        p for p in people
        if _is_dead(p) and p.get("year") and abs(p["year"] - card["year"]) < 15 and not _same_document_person(p, card)
    ]
    return (card, dead[0]) if len(dead) == 1 else None


def _demote_single_card_spouse(sections: dict[str, str], documents: list[dict]) -> dict[str, str]:
    """Agent xếp chủ thẻ duy nhất vào <con> dù hồ sơ có giấy khai tử của người cùng thế hệ → chủ thẻ là cha/mẹ.

    Hồ sơ người con tự đăng ký khai sinh không kèm giấy khai tử của người cùng lứa với mình; người góa đi đăng ký lại cho con
    thì kèm thẻ của mình + khai tử của vợ/chồng. Agent hay áp máy móc "một thẻ → người được khai sinh" bất chấp
    ngoại lệ trong prompt, rồi khối cha/mẹ thật rỗng.
    """
    pair = _single_card_spouse(documents)
    if not pair or not _same_role_person(sections.get("con") or "", pair[0]):
        return sections
    result = dict(sections)
    placed = False
    for person in pair:
        gender = _fold(_labeled_value(person["section"], "Giới tính"))
        tag = "cha" if gender in {"nam", "male"} else "me" if gender in {"nu", "female"} else ""
        if not tag:
            continue
        existing = result.get(tag) or ""
        if _is_unknown(existing):
            result[tag] = _as_family_section(person["section"], _SPOUSE_BASIS)
            placed = placed or person is pair[0]
        elif _same_role_person(existing, person):
            placed = placed or person is pair[0]
    if not placed:
        return sections
    result["con"] = _unknown_role_section(_SPOUSE_BASIS)
    return result


def _repair_single_identity_as_subject(
    sections: dict[str, str],
    documents: list[dict],
) -> dict[str, str]:
    """Hồ sơ chỉ có ĐÚNG MỘT thẻ căn cước/CMND → người trên thẻ là NGƯỜI ĐƯỢC ĐĂNG KÝ KHAI SINH.

    Người lớn tự đi đăng ký khai sinh cho chính mình thường chỉ nộp thẻ của họ. Khi đó không có
    nhãn quan hệ nào để phân vai, quy tắc thế hệ (cần đúng ba người) cũng không chạy được, nên <con>
    rỗng và CẢ khối "người được đăng ký khai sinh" trên biểu mẫu bị bỏ trắng dù hồ sơ có đủ nhân
    thân của chính người đó.

    CHỈ áp dụng khi có ĐÚNG MỘT thẻ: từ hai thẻ trở lên là hồ sơ có người thân đi nộp hộ, phải phân
    vai theo nhãn hoặc theo thế hệ chứ không được gán bừa. Caller cũng chỉ gọi khi <con> còn trống —
    giấy khai sinh cũ/tờ khai đã chỉ đích danh người được đăng ký khai sinh thì giữ nguyên kết quả đó.
    """
    cards = [
        person
        for document in _identity_units(documents)
        if (person := _person_from_document(document)) and person.get("is_identity")
    ]
    if len(cards) != 1:
        return sections
    # Thẻ duy nhất đi cùng giấy khai tử của người CÙNG THẾ HỆ: chủ thẻ là cha/mẹ, không phải người được khai sinh.
    if _single_card_spouse(documents):
        return sections
    basis = "Hồ sơ chỉ có một thẻ căn cước/CMND và không có vai nào khác được xác định."
    return {**sections, "con": _as_family_section(cards[0]["section"], basis)}


def _fill_missing_roles_by_generation(
    raw: str,
    sections: dict[str, str],
    documents: list[dict],
) -> dict[str, str]:
    """Hồ sơ không tờ khai, agent đã chốt một phần vai → bù vai còn trống theo quy tắc thế hệ.

    req_f0fa659d2248: agent (và bước ghép dòng họ) chốt con NGUYỄN ĐĂNG THÚC + cha NGUYỄN ĐĂNG KY
    nhưng bỏ trống mẹ, dù hồ sơ có đúng ba người và thẻ nữ DƯƠNG THỊ VẬY (1939) chỉ có thể là mẹ.
    Chỉ nhận khi mọi vai ĐÃ CÓ người khớp đúng người quy tắc thế hệ chọn — không bao giờ đổi vai.
    """
    if _declaration_source_names(documents):
        return sections
    if all(not _is_unknown(sections.get(tag) or "") for tag in _FAMILY_TAGS):
        return sections
    generated = _repair_family_by_generation(raw, sections, documents)
    if generated is sections:
        return sections
    result = dict(sections)
    for tag in _FAMILY_TAGS:
        current = sections.get(tag) or ""
        if _is_unknown(current):
            result[tag] = generated[tag]
        elif not _names_align(_role_name(current), _role_name(generated[tag])):
            return sections
    return result


def _applicant_card_as_father(sections: dict[str, str], applicant_card: dict | None) -> dict[str, str]:
    """Thẻ của chủ tài khoản đăng nhập bị loại khỏi phân vai (thẻ cán bộ / người nộp hộ). Cha hay tự đăng nhập VNeID của
    mình để nộp cho con: thẻ nam, CÙNG HỌ người được khai sinh, hơn 15–50 tuổi, vai cha đang trống → đó là cha."""
    if not applicant_card or not _is_unknown(sections.get("cha") or "") or applicant_card.get("gender") not in _MALE_VALUES:
        return sections
    child = sections.get("con") or ""
    child_year, card_year = (_role_year(child) if not _is_unknown(child) else None), applicant_card.get("year")
    child_name, card_name = _fold(_role_name(child)).split(), _fold(applicant_card.get("name")).split()
    if not (child_year and card_year and child_name and card_name and child_name[0] == card_name[0]
            and 15 <= child_year - card_year <= _MAX_MOTHER_GAP):
        return sections
    return {**sections, "cha": _as_family_section(
        applicant_card["section"], "Thẻ của người đăng nhập cổng: nam, cùng họ người được khai sinh, hơn 15–50 tuổi.")}


def _fill_mother_by_generation(sections: dict[str, str], documents: list[dict]) -> dict[str, str]:
    """Hồ sơ không tờ khai, đã chốt người được khai sinh mà vai mẹ trống → bù mẹ khi hồ sơ có ĐÚNG MỘT người nữ (thẻ /
    giấy khai tử) lớn hơn người đó 15–50 tuổi, không giữ vai khác và không phải người được ủy quyền đi nộp.

    Quy tắc thế hệ "đúng ba người" không chạy khi hồ sơ kèm thêm người đi nộp (vợ / con được ủy quyền), nên thẻ mẹ nộp
    đủ trong hồ sơ vẫn bị bỏ trống. Không bao giờ đổi vai đã chốt.
    """
    if _declaration_source_names(documents) or not _is_unknown(sections.get("me") or ""):
        return sections
    child = sections.get("con") or ""
    child_year = _role_year(child) if not _is_unknown(child) else None
    if not child_year:
        return sections
    taken = [_role_name(sections.get(tag) or "") for tag in ("con", "cha") if not _is_unknown(sections.get(tag) or "")]
    authorized = _authorized_identity(documents)
    women = [
        person
        for person in _people_from_documents(documents)
        if person["gender"] in _FEMALE_VALUES
        and 15 <= child_year - person["year"] <= _MAX_MOTHER_GAP
        and not any(_names_align(person["name"], name) for name in taken)
        and not (authorized and _same_document_person(authorized, person))
    ]
    if len(women) != 1:
        return sections
    return {**sections, "me": _as_family_section(
        women[0]["section"], "Đã chốt người được khai sinh; đúng một người nữ trong hồ sơ hơn người đó 15–50 tuổi.")}


def _surname(name) -> str:
    return _fold(name).split(" ", 1)[0]


def _lineage_suspect(sections: dict[str, str]) -> bool:
    """Kết quả phân vai đáng ngờ về dòng họ: không có cha/mẹ nào, hoặc cha khác họ con."""
    father = sections.get("cha") or ""
    if _is_unknown(father):
        return _is_unknown(sections.get("me") or "")
    child_name = _role_name(sections.get("con") or "")
    return bool(child_name) and _surname(child_name) != _surname(_role_name(father))


def _lineage_pairs(people: list[dict]) -> list[tuple[dict, dict]]:
    """Mọi cặp (con còn thẻ, cha) cùng họ, cha là nam lớn hơn con ≥15 tuổi."""
    return [
        (child, father)
        for child in people
        if child.get("is_identity")
        for father in people
        if father is not child
        and father["gender"] in _MALE_VALUES
        and child["year"] - father["year"] >= 15
        and _surname(child["name"]) == _surname(father["name"])
    ]


def _lineage_mother(people: list[dict], child: dict, father: dict) -> dict | None:
    """Người mẹ đi kèm cặp con/cha vừa chốt: ĐÚNG MỘT người nữ hơn con 15–50 tuổi.

    Mẹ giữ họ riêng nên không ghép được theo dòng họ; nhưng khi cặp con/cha đã chắc thì thẻ nữ
    duy nhất thuộc thế hệ trước con chính là mẹ. Trước đây bước này bỏ trống mẹ nên CCCD mẹ nộp
    đủ trong hồ sơ vẫn không được điền.
    """
    women = [
        person
        for person in people
        if person is not child
        and person is not father
        and person["gender"] in _FEMALE_VALUES
        and 15 <= child["year"] - person["year"] <= _MAX_MOTHER_GAP
    ]
    return women[0] if len(women) == 1 else None


def _repair_family_by_lineage(
    sections: dict[str, str],
    documents: list[dict],
    applicant_card: dict | None = None,
) -> dict[str, str]:
    """Hồ sơ không có tờ khai/giấy khai sinh, agent không ghép được cha/mẹ nào → ghép theo DÒNG HỌ.

    Quy tắc "người trẻ nhất là con" gãy khi hồ sơ kèm thẻ của người nộp hộ khác họ. req_f0fa659d2248:
    thẻ NGUYỄN ĐĂNG THÚC (1965), thẻ DƯƠNG THỊ VẬY (1994), trích lục khai tử NGUYỄN ĐĂNG KY (1933).
    Agent chọn người trẻ nhất (Vậy) làm con, không ai cùng họ để làm cha → xoá cả khối cha, biểu mẫu
    gần như trắng. Con theo họ cha, nên cặp duy nhất "người còn sống có thẻ + người nam cùng họ lớn
    hơn ≥15 tuổi" mới là con/cha thật (Thúc ← Ky); người lẻ còn lại chỉ là người đi nộp hộ.

    Chỉ chốt khi có ĐÚNG MỘT cặp như vậy — nhiều cặp (ông/cha/cháu cùng họ) là mơ hồ, giữ nguyên;
    riêng khi mơ hồ mà hồ sơ có thẻ của người đăng nhập cổng (applicant_card) thì bỏ thẻ đó ra thử lại.
    Mẹ giữ họ riêng nên không ghép theo dòng họ, mà theo thế hệ của người con vừa chốt.
    """
    if _declaration_source_names(documents) or _valid_birth_source_names(documents):
        return sections
    people: dict[str, dict] = {}
    for document in _identity_units(documents):
        person = _person_from_document(document)
        if not person or not person.get("year"):
            continue
        key = _fold(person["name"])
        # Cùng một người vừa có thẻ vừa xuất hiện ở giấy khác: giữ bản đọc từ thẻ.
        if key not in people or (person.get("is_identity") and not people[key].get("is_identity")):
            people[key] = person

    candidates = list(people.values())
    pairs = _lineage_pairs(candidates)
    if len(pairs) != 1 and applicant_card:
        candidates = [person for person in candidates if not _same_document_person(applicant_card, person)]
        pairs = _lineage_pairs(candidates)
    if len(pairs) != 1:
        return sections
    child, father = pairs[0]
    # Cặp dòng họ duy nhất lại lấy người được ủy quyền làm con → đó là người đi nộp, không chốt.
    if _child_is_authorized({"con": child}, documents):
        return sections
    basis ="Không có tờ khai; cặp duy nhất cùng họ, cha là nam hơn con ít nhất 15 tuổi."
    repaired = {
        **sections,
        "con": _as_family_section(child["section"], basis),
        "cha": _as_family_section(father["section"], basis),
    }
    # Đổi sang người con khác thì người mẹ agent ghép cho người con cũ không còn căn cứ → ghép lại
    # theo thế hệ của người con mới; không có đúng một ứng viên thì mới để trống.
    if not _names_align(_role_name(sections.get("con") or ""), child["name"]):
        mother = _lineage_mother(candidates, child, father)
        repaired["me"] = (
            _as_family_section(
                mother["section"],
                "Không có tờ khai; người nữ duy nhất hơn người con đã chốt theo dòng họ 15–50 tuổi.",
            )
            if mother
            else _unknown_role_section("Người con được chốt lại theo dòng họ; không có căn cứ về mẹ.")
        )
    return repaired


def _valid_birth_source_names(documents: list[dict]) -> list[str]:
    """Chỉ nhận tài liệu thực sự ghi nhận khai sinh, không nhận giấy khai tử/kết hôn."""
    names: list[str] = []
    for document in documents:
        folded = _fold(document.get("text"))
        is_birth_record = (
            "giay khai sinh" in folded
            or "giay khai sanh" in folded
            or "trich luc khai sinh" in folded
            or (
                "to khai" in folded
                and "dang ky lai" in folded
                and "khai sinh" in folded
            )
        )
        if is_birth_record:
            names.append(str(document.get("name") or "(không tên)"))
    return names


def _declaration_source_names(documents: list[dict]) -> list[str]:
    """Chỉ nhận TỜ KHAI ĐĂNG KÝ KHAI SINH — nguồn duy nhất chốt ô quan hệ người yêu cầu.

    Học bạ, bằng tốt nghiệp, giấy đề nghị xác nhận và tờ khai cấp bản sao trích lục KHÔNG tính:
    chúng không có dòng "Quan hệ với người được khai sinh".
    """
    names: list[str] = []
    for document in documents:
        if _has_declaration_title(document.get("text")):
            names.append(str(document.get("name") or "(không tên)"))
    return names


_BIRTH_OWNER_PATTERNS = (r"^\s*Họ,\s*chữ\s*đệm,\s*tên\s*:\s*([^\n\r]+)",)


# Phiếu "KẾT QUẢ KIỂM TRA THÔNG TIN CÔNG DÂN" (khai thác CSDL quốc gia về dân cư) in dân tộc
# theo số định danh — CCCD thì không in dân tộc.
_POPULATION_ID_RE = re.compile(r"Số\s+định\s+danh\s+cá\s+nhân\s+của\s+công\s+dân\s*:\s*(\d{12})\b", re.IGNORECASE)
_POPULATION_ETHNIC_RE = re.compile(r"Dân\s*tộc\s+của\s+công\s+dân\s*:\s*([^\n\r]+)", re.IGNORECASE)
_POPULATION_ETHNIC_LABEL = "Nguồn dân tộc"


def _apply_population_ethnicity(sections: dict[str, str], documents: list[dict]) -> dict[str, str]:
    """Vai chưa rõ dân tộc mà hồ sơ có phiếu tra cứu dân cư của đúng số định danh vai đó → lấy theo phiếu."""
    found: dict[str, tuple[str, str]] = {}
    for unit in _identity_units(documents):
        text = str(unit.get("text") or "")
        ids = set(_POPULATION_ID_RE.findall(text))
        ethnic = _POPULATION_ETHNIC_RE.search(text)
        if len(ids) == 1 and ethnic and ethnic.group(1).strip():
            found.setdefault(ids.pop(), (ethnic.group(1).strip(), str(unit.get("name") or "(không tên)")))
    if not found:
        return sections
    result = dict(sections)
    for tag in _FAMILY_TAGS:
        section = result.get(tag) or ""
        hit = found.get(_role_id(section)) if not _is_unknown(section) else None
        current = _fold(_labeled_value(section, "Dân tộc"))
        if not hit or (current and "khong xac dinh" not in current):
            continue
        if _labeled_value(section, "Dân tộc"):
            section = _set_role_label(section, "Dân tộc", hit[0])
        else:
            section += f"\nDân tộc: {hit[0]}"
        result[tag] = section + f"\n{_POPULATION_ETHNIC_LABEL}: {hit[1]}"
    return result


def _apply_population_ethnicity_fill(fields: list[dict], context: str) -> list[dict]:
    """Agent bỏ sót *_Ethnicity mà khối vai đã chốt dân tộc theo phiếu tra cứu dân cư → điền bù."""
    from app.pipelines.khai_sinh_co_ho_so.process.schema import COMPACT_COMP_BY_NAME

    names = {str(field.get("name") or "") for field in fields}
    result = list(fields)
    for tag in _FAMILY_TAGS:
        section = _section(context, tag)
        prefix = _ROLE_PREFIX[tag]
        value = _labeled_value(section, "Dân tộc")
        if (
            not _labeled_value(section, _POPULATION_ETHNIC_LABEL)
            or prefix + "Ethnicity" in names
            or prefix + "FullName" not in names
            or not value
        ):
            continue
        result.append({"name": prefix + "Ethnicity", "comp": COMPACT_COMP_BY_NAME[prefix + "Ethnicity"], "value": value})
    return _infer_family_ethnicity(result)


def _infer_family_ethnicity(fields: list[dict]) -> list[dict]:
    """Vai còn trống dân tộc → suy trong gia đình, tô vàng: cha/mẹ theo con; con theo cha/mẹ khi cha mẹ cùng dân tộc."""
    from app.pipelines.khai_sinh_co_ho_so.process.schema import COMPACT_COMP_BY_NAME

    names = {str(field.get("name") or "") for field in fields}
    known = {
        str(field["name"]).split("_", 1)[0]: str(field.get("value") or "").strip()
        for field in fields
        if str(field.get("name") or "").endswith("_Ethnicity") and str(field.get("value") or "").strip()
    }
    parents = {known[p] for p in ("Father", "Mother") if p in known}
    guesses = {"Father": known.get("Subject"), "Mother": known.get("Subject"),
               "Subject": parents.pop() if len(parents) == 1 else None}
    result = list(fields)
    for prefix, value in guesses.items():
        if value and prefix not in known and prefix + "_FullName" in names:
            result.append({"name": prefix + "_Ethnicity", "comp": COMPACT_COMP_BY_NAME[prefix + "_Ethnicity"],
                           "value": value, "default": True})
    return result


_RELATION_LABELS = ("bản thân", "cha", "mẹ", "khác")


def _normalized_relation(value: str) -> str:
    """Quy kết luận quan hệ của agent về đúng một nhãn; không khớp thì trả rỗng."""
    folded = _fold(value)
    if not folded or "khong xac dinh" in folded:
        return ""
    if "ban than" in folded or "chinh minh" in folded or "tu khai" in folded:
        return "bản thân"
    words = folded.split()
    if "me" in words:
        return "mẹ"
    if "cha" in words or "bo" in words:
        return "cha"
    if "khac" in words:
        return "khác"
    # Dòng quan hệ trên tờ khai ghi họ hàng khác ("Con", "Cháu", "Ông", "Người được ủy quyền"...) → người thứ ba.
    if words[0] in _OTHER_RELATION_WORDS or "uy quyen" in folded:
        return "khác"
    return ""


# Không có "ba": miền Nam gọi cha là "ba".
_OTHER_RELATION_WORDS = {"con", "chau", "anh", "chi", "em", "ong", "co", "chu", "bac", "di", "cau", "vo", "chong"}


def _anchor_is_role(applicant: tuple[str, str], section: str) -> bool:
    """Người đang đăng nhập cổng có đúng là người trong khối vai này không.

    Khớp số định danh trước; chỉ khi một bên thiếu số mới so họ tên (hai người trùng tên là
    chuyện thường, nhưng số định danh khác nhau thì chắc chắn là hai người).
    """
    name, ident = applicant
    if _is_unknown(section):
        return False
    role_id = _role_id(section)
    if ident and role_id:
        return ident == role_id
    role_name = _role_name(section)
    return bool(name and role_name and _fold(name) == _fold(role_name))


def _requester_role(requester: str, sections: dict[str, str]) -> str:
    """Người yêu cầu (đã đọc từ giấy) trùng khối vai nào: <con> → bản thân, <cha> → cha, <me> → mẹ."""
    if _is_unknown(requester):
        return ""
    anchor = (_role_name(requester), _role_id(requester))
    for tag, relation in (("con", "bản thân"), ("cha", "cha"), ("me", "mẹ")):
        if _anchor_is_role(anchor, sections.get(tag) or ""):
            return relation
    return ""


def names_say_self_not_parent(requester_name, subject_name, parent_name) -> bool:
    """Ô quan hệ ghi cha/mẹ nhưng tên lại nói người yêu cầu CHÍNH LÀ người được khai sinh.

    Dòng quan hệ trên tờ khai là chữ viết tay, OCR hay đọc "bản thân" thành chữ vô nghĩa có dính
    "bố"/"mẹ" ("bố/thuỷ"), rồi agent tích Cha dù người yêu cầu mang đúng tên người được đăng ký
    lại. Cha và con TRÙNG TÊN là chuyện thường, nên chỉ lật về "bản thân" khi tên cha/mẹ đọc được
    và là người khác hẳn người yêu cầu.
    """
    return bool(
        parent_name
        and _names_align(requester_name, subject_name)
        and not _names_align(requester_name, parent_name)
    )


_ADULT_AGE = 18


def _validated_relation(
    raw: str,
    sections: dict[str, str],
    has_declaration: bool,
    applicant: tuple[str, str] = ("", ""),
    documents: list[dict] | None = None,
    requester: str = "",
) -> tuple[str, str]:
    """Chốt quan hệ người yêu cầu <-> người được đăng ký khai sinh.

    KHÔNG CÓ TỜ KHAI thì kết luận tất định theo mỏ neo VNeID của cổng: người đang đăng nhập TRÙNG
    <con> nghĩa là chính chủ tự đi làm cho mình → "bản thân"; không trùng thì không tài liệu nào
    nói ai đang đi nộp → "khác", và phần mềm chỉ tích "Khác" để tách khối người yêu cầu (cổng đã
    điền sẵn từ VNeID) khỏi khối người được đăng ký khai sinh.

    CÓ TỜ KHAI thì agent đọc và tư duy trước; Python chỉ chặn kết luận không đứng vững: chọn cha/mẹ
    trong khi chính khối <cha>/<me> lại Không xác định, hoặc trong khi người yêu cầu mang đúng tên
    người được khai sinh còn cha/mẹ là người khác.
    """
    if not has_declaration:
        if _anchor_is_role(applicant, sections.get("con", "")):
            return "bản thân", (
                "Hồ sơ không có tờ khai, nhưng người đang đăng nhập cổng trùng người được đăng ký "
                "lại khai sinh → chính chủ tự đi làm cho mình."
            )
        # Người đăng nhập chính là cha / mẹ đã chốt (thẻ của họ trong hồ sơ) → họ đi làm cho con.
        for tag, relation in (("cha", "cha"), ("me", "mẹ")):
            if _anchor_is_role(applicant, sections.get(tag, "")):
                return relation, f"Hồ sơ không có tờ khai; người đang đăng nhập cổng trùng khối <{tag}>."
        if applicant[0] or applicant[1]:
            return "khác", (
                "Hồ sơ không có tờ khai đăng ký khai sinh và người đăng nhập cổng không phải người "
                "được đăng ký khai sinh; giữ nguyên khối người yêu cầu do cổng điền từ VNeID."
            )
        # Không có mốc tài khoản (cổng chưa đổ khối người yêu cầu lúc chạy): không biết ai đang đăng nhập nên KHÔNG
        # được suy ra "khác". Nhận kết luận agent đọc từ giấy (bản cam đoan / đơn ngôi thứ nhất...); giấy không nói thì
        # theo ca phổ biến của thủ tục: người lớn tự đi đăng ký khai sinh cho mình (mapper tô vàng ô quan hệ).
        # Giấy tờ đã chỉ đích danh người yêu cầu (bản cam đoan / đơn ngôi thứ nhất) → so người đó với các vai đã chốt;
        # kết luận của agent có thể ngược với chính khối vai (người cam đoan là <con> mà agent ghi "cha").
        own = _requester_role(requester, sections)
        if own:
            return own, "Không có mốc tài khoản đăng nhập; người yêu cầu ghi trên giấy tờ trùng khối vai đã chốt."
        section = _section(raw, "quan_he_nguoi_yeu_cau")
        relation = _normalized_relation(_labeled_value(section, "Kết luận"))
        tag = {"cha": "cha", "mẹ": "me"}.get(relation)
        if relation in {"bản thân", "cha", "mẹ"} and not (tag and _is_unknown(sections.get(tag, ""))):
            return relation, (
                "Không có mốc tài khoản đăng nhập; theo giấy tờ: "
                + (_labeled_value(section, "Căn cứ") or "agent không nêu căn cứ.")
            )
        # Chỉ người đã thành niên mới tự đi làm cho mình; người chưa đủ 18 tuổi thì cha / mẹ / người khác đi làm —
        # không đoán là ai, để trống cho người dùng chọn.
        year = _role_year(sections.get("con", ""))
        if not _is_unknown(sections.get("con", "")) and year and date.today().year - year >= _ADULT_AGE:
            return "bản thân", (
                "Hồ sơ không có tờ khai, không có mốc tài khoản đăng nhập. Mặc định nghiệp vụ: người được "
                "đăng ký khai sinh đã thành niên tự đi làm cho chính mình."
            )
        return "không xác định", (
            "Hồ sơ không có tờ khai, không có mốc tài khoản đăng nhập, giấy tờ không cho biết ai đi làm thủ tục."
        )

    section = _section(raw, "quan_he_nguoi_yeu_cau")
    # Ưu tiên số 1: chính dòng "Quan hệ với người được khai sinh" trên tờ khai, Python tự đọc.
    # Kết luận của agent chỉ dùng khi tờ khai không đọc được dòng này.
    declared = _declaration_relation(documents or [])
    relation = declared or _normalized_relation(_labeled_value(section, "Kết luận"))
    basis = (
        'Dòng "Quan hệ với người được khai sinh" trên tờ khai.'
        if declared
        else (_labeled_value(section, "Căn cứ") or "Agent không nêu căn cứ.")
    )

    # "Con" / "Cháu"... trên dòng quan hệ có hai chiều đọc; người yêu cầu trùng hẳn một khối vai thì theo khối đó.
    if relation == "khác" and (own := _requester_role(requester, sections)):
        return own, f"{basis} Người yêu cầu trùng khối vai đã chốt."

    if relation in {"cha", "mẹ"}:
        tag = "cha" if relation == "cha" else "me"
        if _is_unknown(sections.get(tag, "")):
            relation, basis = "", f"Agent kết luận {relation} nhưng khối <{tag}> Không xác định."
        elif names_say_self_not_parent(
            _role_name(requester), _role_name(sections.get("con", "")), _role_name(sections.get(tag, ""))
        ):
            return "bản thân", (
                f"Ô quan hệ đọc ra {relation}, nhưng người yêu cầu trùng tên người được khai sinh "
                f"còn khối <{tag}> là người khác → chính chủ tự đi làm cho mình."
            )

    if not relation:
        if not _is_unknown(sections.get("con", "")):
            return "bản thân", (
                f"{basis} Mặc định nghiệp vụ: người được đăng ký khai sinh tự đi làm cho chính mình."
            )
        return "không xác định", basis

    return relation, basis


def _source_hints(documents: list[dict], options: dict | None) -> str:
    requester_name, requester_id = _requester_context(options)
    declaration_sources = _declaration_source_names(documents)
    return (
        "<requester_context>\n"
        "Đây là TÀI KHOẢN VNeID đang đăng nhập cổng, KHÔNG phải kết luận về người yêu cầu: "
        "hồ sơ CÓ tờ khai thì lấy người ghi trên tờ khai, hồ sơ KHÔNG có tờ khai thì để "
        "Không xác định.\n"
        f'Họ tên trên cổng: "{requester_name or "không có"}"\n'
        f'Số định danh trên cổng: "{requester_id or "không có"}"\n'
        + ("" if requester_name or requester_id else
           "Không có tài khoản: <quan_he_nguoi_yeu_cau> chỉ kết luận bản thân / cha / mẹ khi CHÍNH giấy tờ nói ai "
           "đi làm thủ tục (bản cam đoan / đơn đề nghị viết ngôi thứ nhất do chính người được khai sinh hoặc cha / "
           "mẹ đứng tên); không có thì Kết luận: không xác định.\n")
        + "</requester_context>\n"
        "<declaration_source_check>\n"
        "Tờ khai đăng ký khai sinh được Python nhận diện: "
        + (", ".join(declaration_sources) if declaration_sources else "Không có")
        + "\n</declaration_source_check>"
    )


def _build_user_content(documents: list[dict], options: dict | None) -> str:
    body = "\n\n---\n\n".join(
        f"===== Tài liệu {index}: {document.get('name') or '(không tên)'} =====\n"
        f"{str(document.get('text') or '').strip()}"
        for index, document in enumerate(documents, start=1)
    )
    return f"{_source_hints(documents, options)}\n\nOCR hồ sơ:\n\n{body}"


def _validated_requester(section: str, options: dict | None, has_declaration: bool) -> str:
    """Chốt khối <nguoi_yeu_cau> trước khi ghim vào prompt trích xuất.

    CÓ TỜ KHAI: tờ khai là nguồn duy nhất — giữ nguyên kết quả agent, KHÔNG so với mỏ neo của cổng.
    Mỏ neo đó là tài khoản VNeID đang đăng nhập (thường là người nộp hộ), so vào sẽ xoá oan người
    thật ghi trên tờ khai rồi làm khối người yêu cầu bị chắp vá từ nhiều nguồn.

    KHÔNG CÓ TỜ KHAI: không giấy tờ nào nói ai là người yêu cầu, nên chỉ giữ khối này khi nó khớp
    mỏ neo của cổng; lệch thì trả "Không xác định" để không ai bị gán nhầm vai người yêu cầu.
    """
    if has_declaration:
        return section or _unknown_role_section("Agent không đọc được người yêu cầu trên tờ khai.")

    requester_name, requester_id = _requester_context(options)
    if not requester_name and not requester_id:
        return section or _unknown_role_section("Cổng không truyền mỏ neo người yêu cầu.")

    section_id = _role_id(section)
    section_name = _fold(_role_name(section))
    id_matches = bool(requester_id and section_id and requester_id == section_id)
    name_matches = bool(requester_name and section_name and _fold(requester_name) == section_name)
    if id_matches or (not requester_id and name_matches):
        return section

    return (
        "Họ tên: Không xác định\n"
        "Số CCCD/CMND: Không xác định\n"
        "Ngày sinh: Không xác định\n"
        "Giới tính: Không xác định\n"
        "Dân tộc: Không xác định\n"
        "Quốc tịch: Không xác định\n"
        "Nguồn: Không xác định\n"
        "Căn cứ phân vai: Kết quả agent không khớp mỏ neo người yêu cầu trên cổng.\n"
        "Vai trò đồng thời: không xác định"
    )


# ---------------------------------------------------------------------------
# THẺ CỦA CHÍNH NGƯỜI ĐĂNG NHẬP CỔNG NỘP KÈM HỒ SƠ
#
# Mục "Thông tin người yêu cầu" trên cổng LUÔN là tài khoản VNeID đang đăng nhập. Cán bộ một cửa
# (hoặc người nộp hộ) hay scan kèm CCCD của chính mình vào hồ sơ: bốn thẻ cán bộ/con/mẹ/cha. Tấm
# thẻ mang đúng số định danh của tài khoản đăng nhập (cổng truyền qua formContext) chắc chắn là
# thẻ người yêu cầu → điền mục I theo thẻ đó, và KHÔNG cho thẻ đó tham gia phân vai con/cha/mẹ.
# ---------------------------------------------------------------------------

APPLICANT_CARD_BASIS = "Thẻ căn cước trùng tài khoản VNeID đang đăng nhập cổng (người nộp hồ sơ)."
_CARD_RESIDENCE_RE = re.compile(
    r"N[oơ]i\s+(?:th[uư][oờ]ng\s+tr[uú]|c[uư]\s+tr[uú])\s*(?:/\s*Place\s+of\s+residence)?\s*:\s*"
    r"([^\n\r]*)(?:\r?\n([^\n\r:]*)(?=\r?\n|$))?",
    flags=re.IGNORECASE,
)


def _card_residence(text: str) -> str:
    """Dòng "Nơi thường trú/Nơi cư trú" in trên thẻ, ghép cả dòng bị xuống giữa chừng.

    Thẻ in phần chi tiết (thôn/tổ dân phố) trên dòng nhãn, còn "xã, huyện, tỉnh" ở dòng dưới →
    ghép bằng dấu phẩy để bước tách địa chỉ đếm từ cuối được đúng.
    """
    match = _CARD_RESIDENCE_RE.search(str(text or ""))
    if not match:
        return ""
    parts = [part.strip(" ,") for part in match.groups() if part and part.strip(" ,")]
    return ", ".join(parts)


def _applicant_card(documents: list[dict], options: dict | None) -> dict | None:
    """Tấm CCCD/căn cước trong hồ sơ là của CHÍNH tài khoản đang đăng nhập cổng, hoặc None.

    Có số định danh thì chỉ so số (hai người trùng tên là chuyện thường); cổng không truyền số mới
    so họ tên. Chỉ nhận khi hồ sơ có từ HAI người trở lên và đúng MỘT thẻ khớp — hồ sơ một thẻ là
    ca chính chủ tự đi làm, đã có đường xử lý riêng.
    """
    name, identity = _requester_context(options)
    if not name and not identity:
        return None
    matches: dict[str, dict] = {}
    for unit in _identity_units(documents):
        person = _person_from_document(unit)
        if not person or not person.get("is_identity"):
            continue
        if identity and person.get("id"):
            same = identity == person["id"]
        else:
            same = bool(name) and _fold(name) == _fold(person["name"])
        if same:
            matches.setdefault(person.get("id") or _fold(person["name"]), {
                **person, "residence": _card_residence(unit.get("text")),
            })
    if len(matches) != 1 or len(_people_from_documents(documents)) < 2:
        return None
    card = next(iter(matches.values()))
    back = _mrz_card_backs(documents).get(card.get("id") or "") or {}
    return {
        **card,
        "issue_date": back.get("issue_date") or card.get("issue_date") or "",
        "issue_place": back.get("issue_place") or card.get("issue_place") or "",
    }


def _applicant_card_section(card: dict) -> str:
    """Khối <nguoi_yeu_cau> dựng tất định từ thẻ của người đăng nhập cổng."""
    section = card["section"]
    for label, value in (
        ("Nguồn", card.get("source")),
        ("Căn cứ phân vai", APPLICANT_CARD_BASIS),
        ("Ngày cấp", card.get("issue_date")),
        ("Nơi cấp", card.get("issue_place")),
        ("Nơi cư trú", card.get("residence")),
        ("Vai trò đồng thời", "không xác định"),
    ):
        if not value:
            continue
        if _labeled_value(section, label):
            section = _set_role_label(section, label, value)
        else:
            section += f"\n{label}: {value}"
    return section


def _parent_birth_from_documents(section: str, documents, child_year: int) -> str:
    """Ngày/năm sinh của CHÍNH người này đọc từ một giấy tờ khác trong hồ sơ.

    Chỉ gọi khi năm sinh trên tờ khai phi lý (cha/mẹ trẻ hơn con). Dòng năm sinh cha/mẹ là chữ
    VIẾT TAY nên OCR đọc lệch một chữ số là chuyện thường ("1938" → "1981"), trong khi trích lục
    khai tử/CCCD là chữ IN. Nhãn quan hệ in sẵn trên tờ khai đã chốt AI là cha/mẹ, nên gặp đúng
    một giấy mang họ tên đó với năm sinh hợp thế hệ thì lấy năm sinh ấy, thay vì xoá trắng vai và
    mất luôn họ tên, dân tộc, quốc tịch, trạng thái đã chết mà tờ khai ghi rõ.
    """
    if not _from_declaration_label(section):
        return ""
    name = _role_name(section)
    if not name:
        return ""
    found = set()
    for document in _identity_units(documents):
        person = _person_from_document(document)
        if not person or not _names_align(name, person.get("name")):
            continue
        year = person.get("year")
        birth = _labeled_value(person.get("section") or "", "Ngày sinh")
        if year and birth and child_year - year >= 15:
            found.add(birth)
    return found.pop() if len(found) == 1 else ""


def _llm_parent_birth(section: str, llm_section: str, child_year: int) -> str:
    """Năm sinh agent phân vai đọc cho CÙNG người (họ tên khớp) khi năm này hợp thế hệ với con."""
    if not llm_section or not _names_align(_role_name(section), _role_name(llm_section)):
        return ""
    year = _role_year(llm_section)
    return _labeled_value(llm_section, "Ngày sinh") if year and child_year - year >= 15 else ""


def _child_birth_from_card(section: str, documents, parent_years=()) -> str:
    """Ngày sinh in trên CHÍNH tấm CCCD/CMND của người trong khối <con>.

    Dòng ngày sinh người được khai sinh trên tờ khai là chữ VIẾT TAY: OCR đọc "1991" thành
    "1941" là con trở nên già hơn cả cha lẫn mẹ, rồi luật thế hệ xoá trắng CẢ HAI vai dù tờ khai
    ghi rõ họ tên, CCCD từng người. Số viết tay trên tờ khai cũng có thể hỏng nên không tự suy
    năm từ con số đó — phải có tấm thẻ in sẵn.

    Khối <con> có số định danh thì thẻ mang đúng số đó thắng. Khối dựng từ tờ khai thường KHÔNG
    có số (tờ khai không in dòng CCCD cho người được khai sinh; năm lệch thì bước dựng vai cũng
    không bù số từ thẻ) → đành khớp theo họ tên. Cha và con trùng tên là chuyện thường, nên khớp
    theo tên chỉ được dùng để CỨU ca năm tờ khai làm hỏng phép so thế hệ với cha/mẹ đã ghi, và
    năm trên thẻ phải hợp thế hệ với tất cả cha/mẹ đó.
    """
    child_id = _role_id(section)
    child_name = _role_name(section)
    if not child_id and not child_name:
        return ""
    found = set()
    for document in _identity_units(documents):
        person = _person_from_document(document)
        # Thẻ thật phải đọc được số định danh: trang tờ khai nhắc chữ "căn cước" cũng bị nhận là
        # giấy tờ tùy thân, mang theo đúng dòng ngày sinh viết tay ta đang muốn thay.
        if not person or not person.get("is_identity") or not person.get("id"):
            continue
        if child_id:
            if person.get("id") != child_id:
                continue
        elif not _names_align(child_name, person.get("name")):
            continue
        birth = _labeled_value(person.get("section") or "", "Ngày sinh")
        if person.get("year") and birth:
            found.add(birth)
    if len(found) != 1:
        return ""
    birth = found.pop()
    if child_id:
        return birth
    declared_year, card_year = _role_year(section), _year_of(birth)
    years = [year for year in parent_years if year]
    if not years or not declared_year or not card_year:
        return ""
    breaks_generation = any(declared_year - year < 15 for year in years)
    fits_generation = all(card_year - year >= 15 for year in years)
    return birth if breaks_generation and fits_generation else ""


# Vai cha/mẹ chốt từ nhãn tờ khai nhưng năm sinh lệch thế hệ với con và không nguồn nào sửa được:
# giữ nguyên theo tờ khai, năm sinh đúng như OCR, ô năm sinh tô vàng cho cán bộ soát.
_GENERATION_MISMATCH_LABEL = "Đối chiếu thế hệ"
_GENERATION_MISMATCH_VALUE = (
    "Năm sinh tờ khai ghi không cách con đủ một thế hệ, không giấy tờ nào sửa được; "
    "vẫn điền đầy đủ theo tờ khai, năm sinh cần soát lại."
)


def _validate_family_sections(sections: dict[str, str], documents=(), llm_sections=None) -> dict[str, str]:
    """Loại kết luận tự mâu thuẫn trước khi ghim vào prompt trích xuất.

    llm_sections: khối vai đúng như agent phân vai trả, TRƯỚC khi Python ghép lại theo tờ khai — dùng để cứu năm
    sinh cha/mẹ khi chữ viết tay trên tờ khai bị OCR đọc lệch."""
    result = dict(sections)

    # Mục cha/mẹ bị gạch "Không có" trên tờ khai phải trả về khối Không xác định, nếu không cả vai
    # đó được dựng cho một người tên "Không có" rồi chảy thẳng ra biểu mẫu.
    for tag in _FAMILY_TAGS:
        declared = split_name_note(_labeled_value(result.get(tag, ""), "Họ tên"))[0]
        if _fold(declared) in _UNKNOWN_NAME_VALUES:
            result[tag] = _unknown_role_section('Tờ khai ghi mục này là "Không có".')

    # Số định danh của cha/mẹ trùng số của con mà họ tên là hai người khác nhau: người dân chép nhầm số
    # của con xuống dòng giấy tờ của cha/mẹ (hoặc trích lục khai tử ghi số của người đi khai). Sai là ở
    # con số, không phải ở người → chỉ bỏ số; giới tính bù theo tấm thẻ mang số đó cũng là của con.
    child_id = _role_id(result.get("con", ""))
    child_name = _role_name(result.get("con", ""))
    for tag, wrong_gender in (("cha", {"nu", "female"}), ("me", {"nam", "male"})):
        section = result.get(tag, "")
        name = _role_name(section)
        if child_id and _role_id(section) == child_id and name and child_name and not _names_align(name, child_name):
            section = _blank_identity_line(section)
            if _fold(_labeled_value(section, "Giới tính")) in wrong_gender:
                section = _set_role_label(section, "Giới tính", "Không xác định")
            result[tag] = section

    # Cha/mẹ phải phù hợp giới tính khi OCR đã xác định rõ.
    if _fold(_labeled_value(result.get("cha", ""), "Giới tính")) in {"nu", "female"}:
        result["cha"] = _unknown_role_section("Ứng viên cha có giới tính Nữ.")
    if _fold(_labeled_value(result.get("me", ""), "Giới tính")) in {"nam", "male"}:
        result["me"] = _unknown_role_section("Ứng viên mẹ có giới tính Nam.")
    if "da chet" in _fold(_labeled_value(result.get("con", ""), "Trạng thái")):
        result["con"] = _unknown_role_section("Người được đăng ký khai sinh không thể là người đã chết.")

    # Một người không thể vừa là con vừa là cha/mẹ. Nhưng CHA VÀ CON TRÙNG TÊN LÀ CHUYỆN
    # THƯỜNG (tờ khai viết tay còn hay rụng một tiếng: "Vũ Huy Hoàn" → "Vũ Huy Hoà"), nên chỉ
    # riêng tên trùng thì CHƯA đủ: số định danh hoặc năm sinh khác nhau là bằng chứng chắc chắn
    # đây là hai người, không được xoá vai cha/mẹ.
    # Năm sinh của con quyết định cả phép so thế hệ bên dưới → thẻ in sẵn của chính người con
    # thắng dòng viết tay trên tờ khai.
    card_birth = _child_birth_from_card(
        result.get("con", ""),
        documents,
        [_role_year(result.get(tag, "")) for tag in ("cha", "me")],
    )
    if card_birth and _year_of(card_birth) != _role_year(result.get("con", "")):
        result["con"] = _set_role_label(result["con"], "Ngày sinh", card_birth)
    child_id = _role_id(result.get("con", ""))
    child_name = _fold(_role_name(result.get("con", "")))
    child_year = _role_year(result.get("con", ""))
    child_gender = _fold(_labeled_value(result.get("con", ""), "Giới tính"))
    child_declared = _from_declaration_label(result.get("con", ""))
    for tag in ("cha", "me"):
        parent_id = _role_id(result.get(tag, ""))
        parent_name = _fold(_role_name(result.get(tag, "")))
        parent_year = _role_year(result.get(tag, ""))
        parent_gender = _fold(_labeled_value(result.get(tag, ""), "Giới tính"))
        if child_id and parent_id:
            same_person = child_id == parent_id
        elif child_declared and _from_declaration_label(result.get(tag, "")):
            # Tờ khai in sẵn HAI nhãn quan hệ khác nhau cho hai khối này, nên đây là hai người
            # kể cả khi trùng tên — con trai đặt trùng tên bố là chuyện thường. Xoá vai ở đây là
            # mất trắng khối cha/mẹ mà chính tờ khai đã ghi rõ.
            same_person = False
        else:
            same_person = bool(child_name and parent_name and child_name == parent_name) and not (
                child_year and parent_year and child_year != parent_year
            ) and not (
                child_gender
                and parent_gender
                and "khong xac dinh" not in child_gender
                and "khong xac dinh" not in parent_gender
                and child_gender != parent_gender
            )
        if same_person:
            result[tag] = _unknown_role_section("Trùng chính người đã được phân vai là con.")

    # Nếu có đủ năm sinh, cha/mẹ phải thuộc thế hệ trước con ít nhất khoảng 15 năm.
    if child_year:
        for tag in ("cha", "me"):
            section = result.get(tag, "")
            parent_year = _role_year(section)
            if not parent_year or child_year - parent_year >= 15:
                continue
            birth = _parent_birth_from_documents(section, documents, child_year) or _llm_parent_birth(
                section, (llm_sections or {}).get(tag, ""), child_year
            )
            if birth:
                # Giấy tờ khác của chính người đó (hoặc agent phân vai đọc cả hồ sơ) chốt được năm sinh hợp lý:
                # sửa mỗi dòng năm sinh, giữ nguyên cả khối để biểu mẫu vẫn có đủ mục cha/mẹ.
                result[tag] = _set_role_label(section, "Ngày sinh", birth)
                continue
            if _from_declaration_label(section):
                # Nhãn in sẵn trên tờ khai đã chốt đây là cha/mẹ, chỉ dòng năm sinh viết tay là lệch
                # (req_b8cad8dd0b61: mẹ "06/05/1983", con 1979) → giữ nguyên cả khối theo tờ khai, năm sinh
                # để ĐÚNG như OCR đọc, tô vàng cho cán bộ soát.
                result[tag] = f"{section}\n{_GENERATION_MISMATCH_LABEL}: {_GENERATION_MISMATCH_VALUE}"
                continue
            # Không nhãn tờ khai mà cũng không nguồn nào cứu được năm sinh: khối cha/mẹ sai thế hệ là
            # suy đoán hỏng, điền ra biểu mẫu còn tệ hơn bỏ trống.
            result[tag] = _unknown_role_section(
                "Năm sinh không tạo được khoảng cách thế hệ cha/mẹ - con hợp lý."
            )
    return result


# Nhãn ghi trong khối vai cho ba ô "Giấy tờ tùy thân". Có dòng "Nguồn giấy tờ tùy thân" nghĩa là
# ba ô này đã được chốt tất định từ một tấm CCCD/CMND đúng người, bước trích xuất không được đổi.
_ID_CARD_SOURCE_LABEL = "Nguồn giấy tờ tùy thân"
_ID_CARD_LABELS = (
    ("Số CCCD/CMND", "id", "IdNumber"),
    ("Ngày cấp", "issue_date", "IdIssueDate"),
    ("Nơi cấp", "issue_place", "IdIssuePlace"),
)

# Hồ sơ CÓ CCCD/CMND nhưng không tấm nào mang họ tên cha/mẹ mà tờ khai ghi (nộp nhầm thẻ, hoặc
# thẻ lệch cả tên lẫn số so với tờ khai). Số định danh/ngày cấp/nơi cấp trích từ những thẻ đó là
# của NGƯỜI KHÁC, nên vai này điền theo tờ khai (tô vàng cho cán bộ soát) thay vì bỏ trống.
_NO_CARD_MATCH_LABEL = "Đối chiếu CCCD"
_NO_CARD_MATCH_VALUE = "Không có CCCD/CMND nào trong hồ sơ mang họ tên này, giấy tờ tùy thân lấy theo tờ khai."


_ID_LINE_ISSUE_RE = re.compile(
    r"^[\s,.;:-]*(?:do\s+)?(.*?)\s*c[aấ]p\s*(?:ng[aà]y\s*)?:?\s*(\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{4})",
    flags=re.IGNORECASE,
)


def _apply_id_line_facts(sections: dict[str, str], documents: list[dict]) -> dict[str, str]:
    """Không có thẻ: bản cam đoan / đơn ghi giấy tờ tùy thân của chính người đó trên MỘT dòng ("số …, <cơ quan> cấp ngày
    …") → ngày cấp, nơi cấp đọc tất định từ dòng mang đúng số định danh của vai (lượt trích hay bỏ sót dòng này)."""
    result = dict(sections)
    for tag in ("con", "cha", "me"):
        section = result.get(tag) or ""
        number = _role_id(section)
        if not number or _is_unknown(section) or _labeled_value(section, _ID_CARD_SOURCE_LABEL) or _labeled_value(
                section, "Ngày cấp"):
            continue
        for document in documents:
            for line in str(document.get("text") or "").splitlines():
                squeezed = re.sub(r"(?<=\d)\s+(?=\d)", "", line)
                at = squeezed.find(number)
                match = _ID_LINE_ISSUE_RE.match(squeezed[at + len(number):]) if at >= 0 else None
                if not match:
                    continue
                issued = normalize_date(re.sub(r"\s+", "", match.group(2)).replace(".", "/").replace("-", "/"))
                place = normalize_issuer(match.group(1).strip(" ,.;:-"))
                # "Công an tỉnh" chỉ cấp CMND 9 số; số 12 chữ số do Cục / Bộ cấp (để mapper mặc định theo ngày cấp).
                if place not in (ISSUER_CUC, ISSUER_BO_CONG_AN) and not (len(number) == 9 and _fold(place).startswith("cong an")):
                    place = ""
                result[tag] = (f"{section}\nNgày cấp: {issued}" + (f"\nNơi cấp: {place}" if place else "")
                               + f"\n{_ID_CARD_SOURCE_LABEL}: dòng giấy tờ tùy thân trên {document.get('name') or 'giấy'}")
                break
            if result[tag] != section:
                break
    return result


def _declared_id_without_card(context: str, tag: str) -> str:
    """Số định danh tờ khai ghi cho vai này, khi hồ sơ không có CCCD/CMND nào mang họ tên người đó."""
    section = _section(context, tag)
    if not section or _is_unknown(section) or not _labeled_value(section, _NO_CARD_MATCH_LABEL):
        return ""
    return _role_id(section)


def _card_belongs_to_role(section: str, card: dict) -> bool:
    """Tấm thẻ này có đúng là của người mà khối vai đang nói tới hay không.

    Cha và con trùng tên là chuyện thường nên tên khớp mà năm sinh lệch thì là hai người.
    """
    if not _names_align(_role_name(section), card.get("name")):
        return False
    section_year, card_year = _role_year(section), card.get("year")
    return not (section_year and card_year and section_year != card_year)


def _stamp_identity_card(section: str, card: dict) -> str:
    """Ghi đè ba ô giấy tờ tùy thân của khối vai bằng giá trị đọc thẳng từ tấm thẻ."""
    values = {
        label: str(card.get(key) or "").strip()
        for label, key, _ in _ID_CARD_LABELS
    }
    # OCR đọc rụng chữ số ngay trên thẻ ("02415000852") thì số đó không dùng được; giữ số tờ khai.
    if len(_digits(values["Số CCCD/CMND"])) not in {9, 12}:
        values["Số CCCD/CMND"] = ""
    if not any(values.values()):
        return section

    lines, seen = [], set()
    for line in section.splitlines():
        label, separator, _ = line.partition(":")
        label = label.strip()
        if separator and label in values:
            seen.add(label)
            if values[label]:
                line = f"{label}: {values[label]}"
        lines.append(line)
    lines.extend(
        f"{label}: {value}"
        for label, value in values.items()
        if value and label not in seen
    )
    # Nhãn nguồn ép bước trích lấy ĐÚNG ba ô theo khối: thẻ không đọc ra ngày cấp / nơi cấp (mặt trước CMND cũ, thiếu
    # mặt sau) mà vẫn gắn nhãn thì hai ô đó bị ép rỗng dù giấy khác trong hồ sơ có ghi.
    if values.get("Ngày cấp") or values.get("Nơi cấp"):
        lines.append(f"{_ID_CARD_SOURCE_LABEL}: {card.get('source') or '(không tên)'}")
    return "\n".join(lines)


# TH2: thẻ trùng số định danh tờ khai ghi → các nhãn nhân thân IN trên thẻ thắng tờ khai viết tay.
_SAME_ID_LABEL = "Đối chiếu CCCD trùng số"
_SAME_ID_VALUE = "Thẻ mang đúng số định danh tờ khai ghi; họ tên, ngày sinh, giới tính lấy theo thẻ."
_SAME_ID_CARD_LABELS = (("Họ tên", "FullName"), ("Ngày sinh", "BirthDateOrYear"), ("Giới tính", "Gender"))


# Thẻ đã chốt là của CHÍNH người tờ khai ghi nhờ họ tên (lệch do OCR chữ viết tay) dù số tờ khai lệch
# hoặc hỏng: nhân thân IN trên thẻ chắc hơn bản viết tay, nên cũng lấy theo thẻ như TH2.
_OWN_CARD_LABEL = "Đối chiếu CCCD cùng người"
_OWN_CARD_VALUE = "Thẻ khớp họ tên người tờ khai ghi; họ tên, ngày sinh, giới tính lấy theo thẻ."


def _stamp_own_card(section: str, card: dict) -> str:
    """Khối vai + thẻ khớp họ tên: nhân thân theo thẻ, ô trống khác thẻ bù (giống TH2)."""
    stamped = _stamp_same_id_card(section, card)
    return stamped.replace(f"{_SAME_ID_LABEL}: {_SAME_ID_VALUE}", f"{_OWN_CARD_LABEL}: {_OWN_CARD_VALUE}")


def _stamp_same_id_card(section: str, card: dict) -> str:
    """Khối vai + tấm thẻ trùng số: họ tên/ngày sinh/giới tính theo thẻ, ô trống khác thẻ bù."""
    card_section = card.get("section") or ""
    for label, _suffix in _SAME_ID_CARD_LABELS:
        value = _labeled_value(card_section, label)
        if value and "khong xac dinh" not in _fold(value):
            section = _set_role_label(section, label, value)
    section = _stamp_identity_card(_merge_role_section(section, card_section), card)
    return f"{section}\n{_SAME_ID_LABEL}: {_SAME_ID_VALUE}"


# TH1 mở rộng: vai trên tờ khai lệch cả tên lẫn số với MỌI CCCD (thường do OCR tờ khai viết tay hỏng).
# CCCD chưa thuộc vai nào mà hợp DUY NHẤT với vai đó theo giới tính + ngày sinh → thẻ của vai đó:
# nhân thân theo thẻ, tờ khai chỉ bù ô thẻ không có, tô vàng cho cán bộ soát.
_GENERATION_CARD_LABEL = "Đối chiếu CCCD theo thế hệ"
_GENERATION_CARD_VALUE = (
    "Tờ khai lệch cả tên lẫn số với mọi CCCD; thẻ chốt theo ngày sinh + giới tính, nhân thân theo thẻ, "
    "tờ khai chỉ bù ô thẻ không có."
)
_GENERATION_STAMP_LABELS = ("Họ tên", "Ngày sinh", "Giới tính", "Dân tộc", "Quốc tịch")
_ROLE_GENDERS = {"cha": _MALE_VALUES, "me": _FEMALE_VALUES}
_ROLE_MAX_GAP = {"cha": _MAX_FATHER_GAP, "me": _MAX_MOTHER_GAP}


def _stamp_generation_card(section: str, card: dict) -> str:
    """Khối vai tờ khai + tấm thẻ chốt theo thế hệ: nhân thân theo thẻ, nhãn thẻ không có giữ tờ khai."""
    card_section = card.get("section") or ""
    for label in _GENERATION_STAMP_LABELS:
        value = _labeled_value(card_section, label)
        if value and "khong xac dinh" not in _fold(value):
            section = _set_role_label(section, label, value)
    section = _stamp_identity_card(_merge_role_section(section, card_section), card)
    lines = [line for line in section.splitlines() if not line.startswith(f"{_NO_CARD_MATCH_LABEL}:")]
    return "\n".join(lines) + f"\n{_GENERATION_CARD_LABEL}: {_GENERATION_CARD_VALUE}"


def _card_matches_section(card: dict, section: str) -> bool:
    if not section or _is_unknown(section):
        return False
    declared_id = _role_id(section)
    return bool(declared_id and card.get("id") == declared_id) or _names_align(
        _role_name(section), card.get("name")
    )


def _years_compatible(declared_year, card_year) -> bool:
    """Năm sinh tờ khai ghi cho vai và năm trên thẻ có thể là CÙNG một người không.

    Lệch ≤2 năm, hoặc chỉ khác đúng MỘT chữ số (OCR chữ viết tay đọc "1965" thành "1985") thì vẫn có
    thể cùng người; lệch hẳn (tờ khai 1957, thẻ 1972) là hai người — vd thẻ của con/cháu người được
    đăng ký nộp kèm. Tờ khai không ghi năm thì không có gì để cãi.
    """
    if not declared_year or not card_year:
        return True
    if abs(declared_year - card_year) <= 2:
        return True
    a, b = str(declared_year), str(card_year)
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1


def _assign_cards_by_generation(sections: dict[str, str], cards: list[dict]) -> dict[str, str]:
    """Vai tờ khai không khớp CCCD nào → lấy CCCD còn thừa hợp giới tính + ngày sinh (duy nhất).

    Con: người trẻ nhất trong số thẻ còn thừa, cách mọi người còn lại ≥15 năm, cùng họ cha hoặc mẹ.
    Cha/mẹ: đúng giới, lớn hơn con 15–70 năm (cha) / 15–50 năm (mẹ). Không chốt được → giữ tờ khai.
    """
    open_tags = [
        tag for tag in _FAMILY_TAGS
        if _from_declaration_label(sections.get(tag) or "")
        and not any(_card_matches_section(card, sections.get(tag) or "") for card in cards)
    ]
    if not open_tags:
        return sections
    free = [
        card for card in cards
        if card.get("year") and not any(_card_matches_section(card, sections.get(tag) or "") for tag in _FAMILY_TAGS)
    ]
    if not free:
        return sections

    assigned: dict[str, dict] = {}
    if "con" in open_tags:
        youngest = max(free, key=lambda card: card["year"])
        # Năm sinh cha/mẹ tờ khai ghi vẫn dùng để so thế hệ kể cả khi vai đó chưa khớp thẻ nào.
        others = [card["year"] for card in free if card is not youngest] + [
            year for tag in ("cha", "me")
            if (year := _role_year(sections.get(tag) or ""))
        ]
        if (
            others
            and all(youngest["year"] - year >= 15 for year in others)
            and _years_compatible(_role_year(sections.get("con") or ""), youngest["year"])
        ):
            assigned["con"] = youngest
    child_year = assigned["con"]["year"] if "con" in assigned else _role_year(sections.get("con") or "")
    if child_year:
        for tag in ("cha", "me"):
            if tag not in open_tags:
                continue
            fits = [
                card for card in free
                if all(card is not other for other in assigned.values())
                and card.get("gender") in _ROLE_GENDERS[tag]
                and 15 <= child_year - card["year"] <= _ROLE_MAX_GAP[tag]
                and _years_compatible(_role_year(sections.get(tag) or ""), card["year"])
            ]
            if len(fits) == 1:
                assigned[tag] = fits[0]
    # Con chốt theo thế hệ phải cùng họ cha hoặc mẹ — không thì người "trẻ nhất" có thể chỉ là mẹ
    # kém cha nhiều tuổi; khi đó bỏ cả lượt chốt vì cha/mẹ đã tính tuổi theo người đó.
    if "con" in assigned:
        parent_names = [
            assigned[tag]["name"] if tag in assigned else _role_name(sections.get(tag) or "")
            for tag in ("cha", "me")
        ]
        if _surname(assigned["con"]["name"]) not in {_surname(name) for name in parent_names if name}:
            return sections

    result = dict(sections)
    for tag, card in assigned.items():
        result[tag] = _stamp_generation_card(result[tag], card)
    return result


def _assign_child_card_when_parent_name_copied(sections: dict[str, str], cards: list[dict]) -> dict[str, str]:
    """Tờ khai chép họ tên cha/mẹ xuống dòng người được khai sinh → họ tên con theo CCCD đúng ngày sinh.

    Dòng con ghi y hệt họ tên cha/mẹ trên cùng tờ khai, còn ngày sinh viết đúng của con: thẻ cha/mẹ
    khớp tên nên _assign_cards_by_generation không coi vai con là đang mở. Đúng MỘT thẻ mang trọn ngày
    sinh tờ khai ghi cho con mà tên khác cha/mẹ → thẻ đó của con, chốt như theo thế hệ (tô vàng).
    """
    child = sections.get("con") or ""
    if not child or _is_unknown(child) or not _from_declaration_label(child):
        return sections
    child_name = _fold(_role_name(child))
    parent_names = {_fold(_role_name(sections.get(tag) or "")) for tag in ("cha", "me")}
    birth = _declared_date(_labeled_value(child, "Ngày sinh"))
    if not child_name or child_name not in parent_names or len(birth) != 10:
        return sections
    fits = [
        card for card in cards
        if _declared_date(_labeled_value(card.get("section") or "", "Ngày sinh")) == birth
        and _fold(card.get("name")) not in parent_names
    ]
    if len(fits) != 1:
        return sections
    return {**sections, "con": _stamp_generation_card(child, fits[0])}


def _apply_identity_card_facts(
    sections: dict[str, str],
    documents: list[dict],
) -> dict[str, str]:
    """Số định danh/ngày cấp/nơi cấp của CHA và MẸ lấy theo CCCD, không theo tờ khai.

    Điều kiện áp dụng đúng như nghiệp vụ yêu cầu: họ tên đọc được ở khối vai (nguồn số 1 là
    tờ khai) khớp với họ tên in trên một tấm CCCD/CMND trong hồ sơ. Khớp nhiều hơn một thẻ
    thì không thẻ nào chốt được người, để nguyên tờ khai còn hơn điền nhầm thẻ người khác.

    TRÍCH LỤC KHAI TỬ cũng là giấy tờ nói về CHÍNH người đó, chỉ không cấp số giấy tờ tùy thân.
    Cha/mẹ đã mất thì tờ khai thường bỏ trống hoặc ghi mờ năm sinh, dân tộc, giới tính — những
    nhãn đó phải được bù từ trích lục, bằng không khối cha/mẹ ra biểu mẫu chỉ còn mỗi họ tên.
    """
    people = [
        person
        for document in _identity_units(documents)
        if (person := _person_from_document(document))
    ]
    if not people:
        return sections
    # Mặt sau gộp vào mặt trước theo thứ tự trang có thể là mặt sau của người khác; MRZ thì không.
    backs = _mrz_card_backs(documents)
    for person in people:
        back = backs.get(person.get("id") or "")
        if person.get("is_identity") and back:
            person.update({key: value for key, value in back.items() if value})

    cards = [person for person in people if person.get("is_identity") and person.get("id")]
    result = dict(sections)
    for tag in ("cha", "me"):
        section = result.get(tag) or ""
        if not section or _is_unknown(section):
            continue
        # TH2 — thẻ mang ĐÚNG số định danh tờ khai ghi cho vai này: chắc chắn là thẻ của người đó,
        # kể cả khi tên viết tay trên tờ khai bị OCR đọc lệch hẳn. Họ tên, ngày sinh, giới tính và ba
        # ô giấy tờ tùy thân lấy theo thẻ (bản IN); các nhãn còn lại giữ tờ khai, thẻ chỉ bù ô trống.
        declared_id = _role_id(section)
        same_id = [card for card in cards if declared_id and card.get("id") == declared_id]
        if len(same_id) == 1:
            section = _stamp_same_id_card(section, same_id[0])
            result[tag] = section
        # TH1 — không thẻ nào mang tên hoặc số của người tờ khai ghi. Chỉ so HỌ TÊN (bỏ qua năm
        # sinh): thẻ đúng tên mà lệch năm vẫn có thể là thẻ thật bị OCR đọc lệch năm.
        if cards and not same_id and _from_declaration_label(section) and not any(
            _names_align(_role_name(section), card.get("name")) for card in cards
        ):
            section = f"{section}\n{_NO_CARD_MATCH_LABEL}: {_NO_CARD_MATCH_VALUE}"
            result[tag] = section
        matched = [person for person in people if _card_belongs_to_role(section, person)]
        if not matched:
            continue
        # Nhân thân: hồ sơ chốt được DUY NHẤT một người khớp vai này thì mọi nhãn tờ khai bỏ
        # trống đều lấy bù (năm sinh, giới tính, dân tộc, quốc tịch...) — tờ khai vẫn thắng ở
        # nhãn nào nó có ghi. Khớp nhiều người thì không ai chốt được, giữ nguyên tờ khai.
        if len(matched) == 1:
            section = _merge_role_section(section, matched[0]["section"])
        own_cards = [person for person in matched if person.get("is_identity")]
        # Không có thẻ của chính người đó (cha / mẹ đã mất): ba ô giấy tờ tùy thân theo dòng giấy tờ của người chết
        # chép trên giấy khai tử. Có thẻ thì thẻ thắng.
        deaths = [person for person in matched if person.get("death_id")]
        if not own_cards and len(deaths) == 1:
            section = _stamp_identity_card(section, {**deaths[0]["death_id"], "source": deaths[0]["source"]})
        if len(own_cards) == 1:
            if _labeled_value(section, _SAME_ID_LABEL):
                section = _stamp_identity_card(
                    _merge_role_section(section, own_cards[0]["section"]), own_cards[0]
                )
            else:
                # Khớp tên nhưng số tờ khai lệch/hỏng: vẫn là thẻ của người đó → nhân thân theo thẻ.
                section = _stamp_own_card(section, own_cards[0])
        result[tag] = section
    result = _assign_child_card_when_parent_name_copied(result, cards)
    return _assign_cards_by_generation(result, cards)


# Nhân thân cha/mẹ mà khối phân vai đã chốt sẵn. Dùng để dựng lại vai khi agent trích xuất bỏ
# sót cả khối — hồ sơ scan gộp 20 trang thì agent hay chỉ trả về người xuất hiện ở trang đầu.
_ROLE_CONTEXT_FIELDS = (
    ("Họ tên", "FullName"),
    ("Giới tính", "Gender"),
    ("Ngày sinh", "BirthDateOrYear"),
    ("Dân tộc", "Ethnicity"),
    ("Quốc tịch", "Nationality"),
)


def _identity_card_overrides(context: str, tag: str, rebuild: bool = False) -> dict:
    """Ba ô giấy tờ tùy thân đã chốt từ CCCD trong khối vai → giá trị bắt buộc của bước trích.

    rebuild=True thì lấy thêm cả nhân thân của khối, dùng cho vai agent trả về RỖNG hoàn toàn:
    điền mỗi số định danh mà thiếu họ tên thì biểu mẫu ra một khối cha nửa vời, tệ hơn bỏ trống.
    """
    section = _section(context, tag)
    if not section or _is_unknown(section):
        return {}
    if not _labeled_value(section, _ID_CARD_SOURCE_LABEL):
        return {}
    prefix = _ROLE_PREFIX[tag]
    labels = [(label, suffix) for label, _key, suffix in _ID_CARD_LABELS]
    if rebuild or _labeled_value(section, _GENERATION_CARD_LABEL):
        # Vai chốt CCCD theo thế hệ: nhân thân trong khối đã là thẻ trước, tờ khai bù.
        labels += list(_ROLE_CONTEXT_FIELDS)
    elif _labeled_value(section, _SAME_ID_LABEL) or _labeled_value(section, _OWN_CARD_LABEL):
        # TH2 (hoặc thẻ khớp tên cùng người): họ tên/ngày sinh/giới tính đã chốt theo thẻ → bước trích
        # không được đổi.
        labels += list(_SAME_ID_CARD_LABELS)
    overrides = {}
    for label, suffix in labels:
        value = _labeled_value(section, label)
        if value and "khong xac dinh" not in _fold(value):
            overrides[prefix + suffix] = value
    return overrides


def _declaration_role_rebuild(context: str, tag: str) -> dict:
    """Nhân thân cha/mẹ dựng lại từ khối phân vai, CHỈ khi khối đó đọc tất định từ tờ khai.

    Dùng cho vai bị loại vì lệch tên: agent hay lấy tên cha/mẹ từ giấy tờ phụ trong hồ sơ
    (bản cam đoan, trích lục khai tử) trong khi tờ khai — thứ CHỐT VAI — ghi tên khác. Xoá
    trắng cả vai khi đó là mất nhiều hơn được, vì tờ khai vẫn đủ dữ liệu điền khối cha/mẹ.
    Khối phân vai suy ra từ nguồn khác (giấy khai tử, suy theo thế hệ) KHÔNG đủ chắc để
    lật lại kết quả trích xuất nên hàm này bỏ qua.
    """
    section = _section(context, tag)
    if not section or _is_unknown(section):
        return {}
    if _DECLARATION_ROLE_BASIS not in _labeled_value(section, "Căn cứ phân vai"):
        return {}
    prefix = _ROLE_PREFIX[tag]
    labels = list(_ROLE_CONTEXT_FIELDS)
    if _labeled_value(section, _ID_CARD_SOURCE_LABEL):
        labels += [(label, suffix) for label, _key, suffix in _ID_CARD_LABELS]
    values: dict[str, str] = {}
    for label, suffix in labels:
        value = _labeled_value(section, label)
        if value and "khong xac dinh" not in _fold(value):
            values[prefix + suffix] = value
    # Không CCCD nào trong hồ sơ là của người này → số định danh chỉ còn nguồn tờ khai.
    declared_id = _declared_id_without_card(context, tag)
    if declared_id:
        values[prefix + "IdNumber"] = declared_id
    # Thiếu họ tên thì khối dựng lại chỉ là mảnh vụn (quốc tịch/dân tộc trơ trọi) — thà bỏ trống.
    if not values.get(prefix + "FullName"):
        return {}
    return values


# Nhãn "Nơi cư trú" trong khối vai: dòng đọc TẤT ĐỊNH từ tờ khai, không qua LLM. Có nhãn này
# nghĩa là tờ khai CÓ ghi nơi cư trú của vai đó và bước trích xuất phải dùng đúng nó.
_RESIDENCE_LABEL = "Nơi cư trú"
_HOMETOWN_LABEL = "Quê quán"

# Tờ khai ghi cha/mẹ đã mất bằng chính ô nơi cư trú — để nguyên cho nhánh xử lý "đã chết".
_DEAD_RESIDENCE_MARKERS = ("da chet", "da mat", "tu tran")

# Nhãn cấp huyện đứng ngay trước tỉnh. Biểu mẫu chỉ có 2 cấp (xã – tỉnh) nên cụm này phải bỏ.
_DISTRICT_LABEL_RE = re.compile(
    r"^(huyện|huyen|quận|quan|thị xã|thi xa|tp\.?|thành phố|thanh pho)\b",
    re.IGNORECASE,
)


# Nhãn xã/phường đứng GIỮA một cụm địa chỉ (không phải đầu cụm).
_COMMUNE_LABEL_INSIDE_RE = re.compile(r"(?<=\S)\s+(?=(?:xã|phường|thị trấn|đặc khu)\s+\S)", re.IGNORECASE)


def _area_or_none(tinh: str, xa: str, dia_chi: str, huyen: str = "") -> dict | None:
    """Ghép object địa chỉ rồi CHỈ trả về khi xã/phường thật sự chọn được trên cổng."""
    if not tinh or not xa:
        return None
    # Tờ khai viết "tỉnh Lâm Đồng"/"TP Hà Nội"; danh mục nhận cả nhãn đầy đủ lẫn tên trần, nhưng
    # các field khác của thủ tục này đều đang là tên trần nên dẫn về một kiểu cho khỏi lệch.
    tinh = canonical_province(tinh) or tinh
    area = remap_area(
        {"quocGia": "Việt Nam", "tinh": tinh, "xa": xa, "diaChi": dia_chi},
        huyen_hint=huyen,
    )
    if not isinstance(area, dict):
        return None
    if not str(area.get("xa") or "").strip():
        return None
    return area if is_current_area(str(area.get("tinh") or ""), str(area.get("xa") or "")) else None


def _residence_from_declaration_line(line: str) -> dict | None:
    """Dòng "Nơi cư trú" trên tờ khai -> object {quocGia, tinh, xa, diaChi}.

    Tách bằng cách ĐẾM TỪ CUỐI như quy tắc địa chỉ chung: phần cuối là tỉnh, phần sát trước
    tỉnh là xã (tờ khai hiện hành chỉ còn 2 cấp), mọi phần phía trước là chi tiết. Tờ khai cũ
    còn ghi cấp huyện xen giữa thì bỏ cụm đó — nhận ra bằng nhãn "huyện/quận/TP", hoặc bằng
    chính kết quả tra danh mục khi nhãn bị lược.

    Trả None khi không chắc (thiếu vế, ô ghi "Đã chết", hoặc tách ra một xã KHÔNG có trong danh
    mục hiện hành). Không chắc thì giữ nguyên kết quả bước trích xuất còn hơn điền một ô chết.
    """
    text = " ".join(str(line or "").split())
    folded = _fold(text)
    if not text or "khong xac dinh" in folded:
        return None
    if any(marker in folded for marker in _DEAD_RESIDENCE_MARKERS):
        return None

    # Chữ viết tay hay ngăn bằng dấu chấm đứng riêng ("Xã Yên Bình . Tỉnh Lào Cai"); chấm dính chữ là
    # viết tắt ("TP. Huế", "P.Kim Trà") nên không tách.
    parts = [part.strip(" .;") for part in re.split(r"[,\n]|\s\.\s", text)]
    parts = [part for part in parts if part]
    if len(parts) < 2:
        return None

    tinh, rest = parts[-1], parts[:-1]
    # Viết tay hay quên dấu phẩy giữa chi tiết và xã ("Thôn 1 Xã Yên Bình, Tỉnh Lào Cai") → cả cụm
    # thành tên xã, tra danh mục trượt. Nhãn xã/phường đứng giữa cụm là ranh giới chắc chắn.
    commune = _COMMUNE_LABEL_INSIDE_RE.search(rest[-1])
    if commune:
        rest = [*rest[:-1], rest[-1][:commune.start()].strip(), rest[-1][commune.start():].strip()]
    # Nhãn cấp huyện ghi rõ -> bỏ thẳng, không cần đoán.
    if len(rest) >= 2 and _DISTRICT_LABEL_RE.match(rest[-1]):
        return _area_or_none(tinh, rest[-2], ", ".join(rest[:-2]), huyen=rest[-1])
    # Không có nhãn: thử hiểu phần sát tỉnh là XÃ trước (tờ khai 2 cấp, dạng phổ biến nhất),
    # trượt danh mục thì mới hiểu nó là huyện bị lược nhãn (tờ khai cũ 3 cấp).
    return (
        _area_or_none(tinh, rest[-1], ", ".join(rest[:-1]))
        or (
            _area_or_none(tinh, rest[-2], ", ".join(rest[:-2]), huyen=rest[-1])
            if len(rest) >= 2
            else None
        )
    )


def _declaration_residence_overrides(context: str, tag: str) -> dict:
    """Nơi cư trú của vai này đã chốt từ tờ khai -> giá trị bắt buộc của bước trích xuất.

    Đọc từ khối tờ khai GỐC, không đọc dòng "Nơi cư trú" của khối vai: khối vai bù nhãn trống bằng
    CCCD/kết quả agent, nên tờ khai bỏ trống ô này thì dòng đó đã là địa chỉ in trên thẻ.
    """
    section = _section(context, tag)
    if not section or _is_unknown(section):
        return {}
    if _DECLARATION_ROLE_BASIS not in _labeled_value(section, "Căn cứ phân vai"):
        return {}
    declared = _section(context, f"{_DECLARED_ROLES_TAG}_{tag}")
    area = _residence_from_declaration_line(_declared_value(declared, _RESIDENCE_LABEL))
    return {_ROLE_PREFIX[tag] + "ResidenceDomestic": area} if area else {}

    if not relation:
        if not _is_unknown(sections.get("con", "")):
            return "bản thân", (
                f"{basis} Mặc định nghiệp vụ: người được đăng ký khai sinh tự đi làm cho chính mình."
            )
        return "không xác định", basis

def _requester_declaration_residence_override(context: str) -> dict:
    """Nơi cư trú người yêu cầu theo tờ khai, khi mục I đúng là người tờ khai ghi.

    Giấy ủy quyền/thẻ người đăng nhập chốt người yêu cầu KHÁC người trên tờ khai thì để nguyên.
    """
    declared = _section(context, f"{_DECLARED_ROLES_TAG}_nguoi_yeu_cau")
    requester = _section(context, "nguoi_yeu_cau")
    if not declared or not requester or _is_unknown(requester):
        return {}
    if not _names_align(_role_name(requester), _role_name(declared)):
        return {}
    area = _residence_from_declaration_line(_declared_value(declared, _RESIDENCE_LABEL))
    return {"Requester_ResidenceDomestic": area} if area else {}


def _declaration_hometown_override(context: str) -> dict:
    """Quê quán người được đăng ký đã ghi trên tờ khai -> giá trị bắt buộc của bước trích xuất.

    CMND/CCCD cũ cũng IN quê quán, theo địa giới TRƯỚC sáp nhập ("Hương Trà, Thừa Thiên - Huế"),
    nên agent hay lấy theo thẻ dù tờ khai đã ghi theo địa giới mới. Đọc từ khối tờ khai gốc vì
    khối <con> có thể đã được bù bằng CCCD.
    """
    section = _section(context, f"{_DECLARED_ROLES_TAG}_con")
    if not section:
        return {}
    area = _residence_from_declaration_line(_labeled_value(section, _HOMETOWN_LABEL))
    return {_ROLE_PREFIX["con"] + "HometownDomestic": area} if area else {}


def _apply_declaration_residence_overrides(
    fields: list[dict],
    context: str,
    invalid_prefixes: set[str],
) -> list[dict]:
    """Đặt lại Nơi cư trú cha/mẹ theo TỜ KHAI, kể cả khi agent đã lấy theo CCCD.

    Mục 1 của <uu_tien_nguon> nói rõ tờ khai là nguồn số 1 cho nơi cư trú, nhưng CCCD cũng IN
    nơi thường trú nên agent rất hay lấy nhầm theo thẻ — và lấy nhầm KHÔNG ĐỀU giữa hai vai
    (req_e783af63a58e: cha đúng theo tờ khai, mẹ lại theo CCCD). Dặn bằng chữ không đủ, nên
    chốt lại bằng Python ở đây. Người yêu cầu cũng vậy (mục I).

    Chỉ ghi đè khi CẢ HAI điều kiện đúng: khối vai dựng tất định từ tờ khai, và dòng nơi cư trú
    tờ khai tách ra được một xã/phường CÓ trong danh mục hiện hành. Thiếu một trong hai thì giữ
    nguyên kết quả của bước trích xuất. Vai chốt CCCD theo thế hệ cũng theo tờ khai: thẻ chỉ thắng
    nhân thân, địa chỉ luôn ưu tiên tờ khai (thẻ in địa chỉ cũ, có khi trước cả lần chuyển nhà).
    """
    from app.pipelines.khai_sinh_co_ho_so.process.schema import COMPACT_COMP_BY_NAME

    overrides: dict[str, dict] = {}
    for tag in ("cha", "me"):
        if _ROLE_PREFIX[tag] in invalid_prefixes:
            continue
        overrides.update(_declaration_residence_overrides(context, tag))
    overrides.update(_requester_declaration_residence_override(context))
    if _ROLE_PREFIX["con"] not in invalid_prefixes:
        overrides.update(_declaration_hometown_override(context))
    if not overrides:
        return fields

    result, seen = [], set()
    for field in fields:
        name = str(field.get("name") or "")
        if name in overrides:
            field = {**field, "value": overrides[name]}
            seen.add(name)
        result.append(field)
    for name, value in overrides.items():
        if name in seen:
            continue
        comp = COMPACT_COMP_BY_NAME.get(name)
        if comp:
            result.append({"name": name, "comp": comp, "value": value})
    return result


def _apply_identity_card_overrides(
    fields: list[dict],
    context: str,
    invalid_prefixes: set[str],
    empty_prefixes: set[str],
) -> list[dict]:
    """Đặt lại ba ô giấy tờ tùy thân của cha/mẹ theo CCCD, kể cả khi agent trả thiếu."""
    from app.pipelines.khai_sinh_co_ho_so.process.schema import COMPACT_COMP_BY_NAME

    overrides: dict[str, str] = {}
    # <con> chỉ mang nhãn nguồn giấy tờ khi đọc từ dòng giấy tờ tùy thân của bản cam đoan / đơn (_apply_id_line_facts).
    for tag in ("con", "cha", "me"):
        prefix = _ROLE_PREFIX[tag]
        if prefix in invalid_prefixes:
            continue
        overrides.update(_identity_card_overrides(context, tag, rebuild=prefix in empty_prefixes))
    if not overrides:
        return fields

    result, seen = [], set()
    for field in fields:
        name = str(field.get("name") or "")
        if name in overrides:
            field = {**field, "value": overrides[name]}
            seen.add(name)
        result.append(field)
    for name, value in overrides.items():
        if name in seen:
            continue
        comp = COMPACT_COMP_BY_NAME.get(name)
        if comp:
            result.append({"name": name, "comp": comp, "value": value})
    return result


_SUBJECT_GENERATION_FIELDS = (
    ("Họ tên", "FullName"),
    ("Ngày sinh", "BirthDate"),
    ("Giới tính", "Gender"),
    ("Dân tộc", "Ethnicity"),
    ("Quốc tịch", "Nationality"),
    ("Số CCCD/CMND", "IdNumber"),
    ("Ngày cấp", "IdIssueDate"),
    ("Nơi cấp", "IdIssuePlace"),
)


def _apply_generation_card_overrides(fields: list[dict], context: str) -> list[dict]:
    """Vai chốt CCCD theo thế hệ: con lấy nhân thân theo khối (cha/mẹ đã chốt ở BƯỚC 5), tô vàng cả ba.

    Hồ sơ có hai nguồn cãi nhau cho cùng một vai (tờ khai và thẻ) nên cán bộ phải soát lại.
    """
    from app.pipelines.khai_sinh_co_ho_so.process.schema import COMPACT_COMP_BY_NAME

    overrides: dict[str, str] = {}
    marked: set[str] = set()
    for tag in _FAMILY_TAGS:
        section = _section(context, tag)
        if not _labeled_value(section, _GENERATION_CARD_LABEL):
            continue
        prefix = _ROLE_PREFIX[tag]
        if tag == "con":
            for label, suffix in _SUBJECT_GENERATION_FIELDS:
                value = _labeled_value(section, label)
                if value and "khong xac dinh" not in _fold(value):
                    overrides[prefix + suffix] = value
        marked |= {prefix + "FullName", prefix + "IdNumber"}
    if not marked:
        return fields

    result, seen = [], set()
    for field in fields:
        name = str(field.get("name") or "")
        if name in overrides:
            field = {**field, "value": overrides[name]}
            seen.add(name)
        if name in marked:
            field = {**field, "default": True}
        result.append(field)
    for name, value in overrides.items():
        comp = COMPACT_COMP_BY_NAME.get(name)
        if name in seen or not comp:
            continue
        field = {"name": name, "comp": comp, "value": value}
        if name in marked:
            field["default"] = True
        result.append(field)
    return result


_MRZ_BACKS_TAG = "mat_sau_the_theo_mrz"
_MRZ_BACK_LINE_RE = re.compile(r"^(\d{12}) \| Ngày cấp: ([^|]*) \| Nơi cấp: (.*)$", flags=re.MULTILINE)
_MRZ_OVERRIDE_PREFIXES = ("Subject_", "Mother_", "Father_", "Requester_", "Authorized_")


def _render_mrz_backs(documents: list[dict]) -> str:
    lines = [
        f"{identity} | Ngày cấp: {card['issue_date']} | Nơi cấp: {card['issue_place']}"
        for identity, card in _mrz_card_backs(documents).items()
    ]
    if not lines:
        return ""
    return (
        f"<{_MRZ_BACKS_TAG}>\n"
        "Ngày cấp/Nơi cấp đọc từ mặt sau thẻ, ghép với người bằng số định danh trong dải MRZ. "
        "Người có *_IdNumber trùng số nào thì *_IdIssueDate/*_IdIssuePlace BẮT BUỘC lấy đúng dòng "
        "đó, KHÔNG ghép mặt sau theo thứ tự trang.\n"
        + "\n".join(lines)
        + f"\n</{_MRZ_BACKS_TAG}>\n"
    )

    # Cha/mẹ phải phù hợp giới tính khi OCR đã xác định rõ.
    if _fold(_labeled_value(result.get("cha", ""), "Giới tính")) in {"nu", "female"}:
        result["cha"] = _unknown_role_section("Ứng viên cha có giới tính Nữ.")
    if _fold(_labeled_value(result.get("me", ""), "Giới tính")) in {"nam", "male"}:
        result["me"] = _unknown_role_section("Ứng viên mẹ có giới tính Nam.")
    if "da chet" in _fold(_labeled_value(result.get("con", ""), "Trạng thái")):
        result["con"] = _unknown_role_section("Người được đăng ký khai sinh không thể là người đã chết.")

def _apply_mrz_issue_overrides(fields: list[dict], context: str) -> list[dict]:
    """Ngày cấp/nơi cấp của MỌI vai theo mặt sau thẻ mang đúng số định danh của vai đó."""
    from app.pipelines.khai_sinh_co_ho_so.process.schema import COMPACT_COMP_BY_NAME

    backs = {
        identity: (date.strip(), place.strip())
        for identity, date, place in _MRZ_BACK_LINE_RE.findall(_section(context, _MRZ_BACKS_TAG))
    }
    if not backs:
        return fields
    ids = {
        prefix: _digits(field.get("value"))
        for field in fields
        for prefix in _MRZ_OVERRIDE_PREFIXES
        if field.get("name") == f"{prefix}IdNumber"
    }
    overrides: dict[str, str] = {}
    for prefix, identity in ids.items():
        date, place = backs.get(identity, ("", ""))
        if date:
            overrides[f"{prefix}IdIssueDate"] = date
        if place:
            overrides[f"{prefix}IdIssuePlace"] = place
    if not overrides:
        return fields

    result, seen = [], set()
    for field in fields:
        name = str(field.get("name") or "")
        if name in overrides:
            field = {**field, "value": overrides[name]}
            seen.add(name)
        result.append(field)
    for name, value in overrides.items():
        comp = COMPACT_COMP_BY_NAME.get(name)
        if name not in seen and comp:
            result.append({"name": name, "comp": comp, "value": value})
    return result


def _render_context(raw: str, options: dict | None, documents: list[dict]) -> str:
    """Kiểm tra tất định kết quả LLM rồi ghim vào prompt trích xuất."""
    sections = {tag: _section(raw, tag) for tag in _FAMILY_TAGS}
    sections = _subject_from_relation_block(raw, sections, documents)

    # TỜ KHAI TRƯỚC, CCCD SAU: nhãn quan hệ in sẵn trên tờ khai là căn cứ mạnh nhất và Python
    # đọc được tất định, nên chốt vai từ đó trước mọi suy luận dựa trên thẻ căn cước bên dưới.
    sections = _repair_family_from_declaration(sections, documents)
    # Đối chiếu từng khối cha/mẹ của tờ khai với CCCD trong hồ sơ: trùng số → nhân thân theo thẻ (TH2);
    # không thẻ nào trùng tên hay số → thẻ của người khác, vai này điền theo tờ khai (TH1).
    sections = _apply_identity_card_facts(sections, documents)

    # Không tờ khai mà hồ sơ kèm CCCD của chính người đăng nhập cổng (cán bộ/người nộp hộ): thẻ đó
    # là của người yêu cầu, được bỏ ra khi phân vai con/cha/mẹ nếu cả bộ không chốt được.
    applicant_card = None if _declaration_source_names(documents) else _applicant_card(documents, options)

    # Không tờ khai, không giấy khai sinh cũ (ca 3 CCCD / 2 CCCD + 1 khai tử): năm sinh + giới tính
    # in sẵn trên giấy tờ chốt được đúng một gia đình thì Python thắng agent.
    sections = _override_family_by_generation(sections, documents, applicant_card)

    # Nếu LLM trả không ra ai → thử suy từ thế hệ (3 người, nam/nữ, cách 15 năm).
    if not any(not _is_unknown(s) for s in sections.values()):
        sections = _repair_family_by_generation(raw, sections, documents)

    # Agent không ghép được cha/mẹ nào, hoặc ghép một người cha KHÁC HỌ con → thử ghép theo dòng họ.
    if _lineage_suspect(sections):
        sections = _repair_family_by_lineage(sections, documents, applicant_card)

    # Còn vai trống → bù theo quy tắc thế hệ, chỉ khi kết quả không ngược với vai đã chốt.
    sections = _fill_missing_roles_by_generation(raw, sections, documents)
    sections = _fill_mother_by_generation(sections, documents)
    sections = _applicant_card_as_father(sections, applicant_card)

    # Thẻ duy nhất đi cùng giấy khai tử của người cùng thế hệ → chủ thẻ là cha/mẹ, không phải người được khai sinh.
    sections = _demote_single_card_spouse(sections, documents)

    # Vẫn chưa có người được khai sinh mà hồ sơ chỉ có đúng một thẻ → thẻ đó chính là người đó.
    if _is_unknown(sections.get("con") or ""):
        sections = _repair_single_identity_as_subject(sections, documents)

    if not any(not _is_unknown(s) for s in sections.values()):
        return ""

    sections = _validate_family_sections(sections, documents, {tag: _section(raw, tag) for tag in _FAMILY_TAGS})

    # Tờ khai chốt AI là cha/mẹ; tấm CCCD của chính người đó chốt SỐ ĐỊNH DANH, NGÀY CẤP, NƠI CẤP.
    sections = _apply_identity_card_facts(sections, documents)
    sections = _apply_id_line_facts(sections, documents)
    sections = _apply_population_ethnicity(sections, documents)

    # Tờ khai quyết định CẢ ô "Quan hệ với người được khai sinh" LẪN nhân thân người yêu cầu;
    # Python tự kiểm tra loại tài liệu, không tin LLM.
    declaration_sources = _declaration_source_names(documents)
    declaration_value = "Có" if declaration_sources else "Không"
    declaration_source = ", ".join(declaration_sources) if declaration_sources else "Không có"

    # Người yêu cầu: có tờ khai thì tờ khai thắng; không có thì mới soi mỏ neo của cổng.
    requester_raw = _section(raw, "nguoi_yeu_cau")
    # Agent bỏ trống người yêu cầu nhưng tờ khai có ghi → dựng tất định từ tờ khai (tờ khai trước,
    # CCCD chỉ bù field trống ở bước trích xuất).
    if _is_unknown(requester_raw):
        declared_requester = _declaration_roles(documents).get("nguoi_yeu_cau")
        if declared_requester:
            requester_raw = _requester_section(declared_requester, sections)
    requester = _validated_requester(requester_raw, options, bool(declaration_sources))
    # Thẻ của người đăng nhập không thuộc vai nào trong gia đình → đó là người yêu cầu, dựng mục I
    # tất định từ chính tấm thẻ. Người đăng nhập là con/cha/mẹ thì giữ đường xử lý cũ (bản thân...).
    if applicant_card and not any(
        _anchor_is_role((applicant_card["name"], applicant_card.get("id") or ""), sections.get(tag) or "")
        for tag in _FAMILY_TAGS
    ):
        requester = _applicant_card_section(applicant_card)

    relation_value, relation_basis = _validated_relation(
        raw, sections, bool(declaration_sources), _requester_context(options), documents, requester
    )

    # Người yêu cầu và người được khai sinh là MỘT người thì chỉ được có MỘT họ tên; tờ khai
    # viết tay hay để OCR đọc lệch một trong hai dòng nên chốt lại bằng số tài liệu ghi đúng tên.
    self_name = (
        _self_card_name(requester, sections.get("con") or "", documents)
        or _self_name_consensus(_role_name(requester), _role_name(sections.get("con") or ""), documents)
        if relation_value == "bản thân"
        else ""
    )
    self_name_line = f"Họ tên thống nhất: {self_name}\n" if self_name else ""

    return (
        "\n\n<phan_vai_da_xac_dinh>\n"
        "Dùng đúng các vai dưới đây; không tự đổi người giữa Subject/Father/Mother.\n"
        "<nguoi_yeu_cau>\n"
        f"{requester}\n"
        "</nguoi_yeu_cau>\n"
        "<con>\n"
        f"{sections.get('con') or _unknown_role_section('Agent không xác định được.')}\n"
        "</con>\n"
        "<me>\n"
        f"{sections.get('me') or _unknown_role_section('Agent không xác định được.')}\n"
        "</me>\n"
        "<cha>\n"
        f"{sections.get('cha') or _unknown_role_section('Agent không xác định được.')}\n"
        "</cha>\n"
        "<quan_he_nguoi_yeu_cau>\n"
        f"Kết luận: {relation_value}\n"
        f"{self_name_line}"
        f"Căn cứ: {relation_basis}\n"
        "</quan_he_nguoi_yeu_cau>\n"
        "<to_khai_dang_ky_khai_sinh>\n"
        f"Có tờ khai đăng ký khai sinh: {declaration_value}\n"
        f"Nguồn: {declaration_source}\n"
        "Căn cứ: Kết quả kiểm tra trực tiếp loại tài liệu OCR bằng Python.\n"
        "</to_khai_dang_ky_khai_sinh>\n"
        f"{_render_mrz_backs(documents)}"
        f"{_render_declared_roles(documents)}"
        f"{_render_authorized(documents)}"
        f"{_render_grantor(documents, options)}"
        f"{'' if declaration_sources else _render_other_declaration(documents)}"
        "Khối <cha>/<me> có dòng \"Nguồn giấy tờ tùy thân\" nghĩa là Số CCCD/CMND, Ngày cấp, "
        "Nơi cấp trong khối đó đã đọc thẳng từ chính tấm CCCD/CMND của người đó: BẮT BUỘC trả "
        "y nguyên vào *_IdNumber, *_IdIssueDate, *_IdIssuePlace, không lấy theo tờ khai.\n"
        f"Khối <cha>/<me> có dòng \"{_NO_CARD_MATCH_LABEL}\" nghĩa là KHÔNG tấm CCCD/CMND nào trong hồ sơ "
        "là của người đó: trích TOÀN BỘ Father_*/Mother_* theo tờ khai (họ tên, số định danh, năm sinh...), "
        "TUYỆT ĐỐI không lấy số, ngày cấp, nơi cấp, ngày sinh từ CCCD của người khác.\n"
        f"Khối <cha>/<me> có dòng \"{_GENERATION_MISMATCH_LABEL}\" nghĩa là chỉ năm sinh tờ khai ghi bị lệch: "
        "vai đó VẪN LÀ cha/mẹ, BẮT BUỘC trích ĐẦY ĐỦ Father_*/Mother_* theo tờ khai (họ tên, năm sinh, dân tộc, "
        "quốc tịch, nơi cư trú, giấy tờ tùy thân), không được bỏ vai.\n"
        f"Khối <con>/<cha>/<me> có dòng \"{_GENERATION_CARD_LABEL}\" nghĩa là tờ khai lệch với mọi CCCD và "
        "tấm thẻ trong khối đã được chốt theo ngày sinh + giới tính: nhân thân, số định danh, ngày cấp, nơi cấp "
        "lấy theo THẺ đó, chỉ ô thẻ không có mới lấy theo tờ khai; nơi cư trú vẫn lấy theo tờ khai.\n"
        f"Khối <cha>/<me> có dòng \"{_OWN_CARD_LABEL}\" nghĩa là CCCD khớp họ tên người tờ khai ghi (số tờ khai "
        "lệch do viết tay/OCR): họ tên, ngày sinh, giới tính, số định danh, ngày cấp, nơi cấp lấy theo THẺ; "
        "dân tộc, quốc tịch, nơi cư trú vẫn lấy theo tờ khai.\n"
        f"Khối <cha>/<me> có dòng \"{_SAME_ID_LABEL}\" nghĩa là CCCD mang ĐÚNG số tờ khai ghi: họ tên, "
        "ngày sinh, giới tính, số định danh, ngày cấp, nơi cấp của Father_*/Mother_* BẮT BUỘC lấy y nguyên "
        "theo khối đó (theo thẻ); dân tộc, quốc tịch, nơi cư trú vẫn lấy theo tờ khai.\n"
        "Subject_* chỉ thuộc <con>; Mother_* chỉ thuộc <me>; Father_* chỉ thuộc <cha>. "
        "Nếu một khối ghi Không xác định thì bỏ toàn bộ field của vai đó. "
        f"Khối <cha>/<me> có dòng \"{_NO_CARD_MATCH_LABEL}\" nghĩa là KHÔNG tấm CCCD/CMND nào trong hồ sơ "
        "là của người đó: trả nhân thân và số định danh theo tờ khai, KHÔNG lấy ngày cấp/nơi cấp từ thẻ người khác. "
        f"Khối <con>/<cha>/<me> có dòng \"{_GENERATION_CARD_LABEL}\" nghĩa là tờ khai lệch với mọi CCCD và "
        "tấm thẻ trong khối đã được chốt theo ngày sinh + giới tính: nhân thân, số định danh, ngày cấp, nơi cấp, "
        "nơi cư trú lấy theo THẺ đó; chỉ ô thẻ không có mới lấy theo tờ khai. "
        f"Khối <cha>/<me> có dòng \"{_OWN_CARD_LABEL}\" nghĩa là CCCD khớp họ tên người tờ khai ghi (số tờ khai "
        "lệch do viết tay/OCR): nhân thân theo THẺ như trường hợp trùng số. "
        f"Khối <cha>/<me> có dòng \"{_SAME_ID_LABEL}\" nghĩa là CCCD mang ĐÚNG số tờ khai ghi: họ tên, "
        "số định danh, ngày sinh, giới tính, ngày cấp, nơi cấp theo thẻ; các field khác theo tờ khai. "
        "Requester_* chỉ được trả khi khối tờ khai đăng ký khai sinh ghi Có; khi đó BẮT BUỘC trả "
        "Requester_RelationToSubject kể cả khi người yêu cầu trùng <con>/<cha>/<me>. "
        "Khối tờ khai ghi Không thì BỎ TRỐNG toàn bộ Requester_* — cổng giữ nguyên khối người "
        "yêu cầu đã điền sẵn từ tài khoản VNeID.\n"
        "</phan_vai_da_xac_dinh>"
    )


def _context_id_is_shared(context: str, tag: str, expected_id: str) -> bool:
    """Số định danh của vai này còn được gán cho vai gia đình khác trong khối phân vai.

    Tờ khai hay ghi nhầm CCCD của người này sang mục người kia (vd mục "Giấy tờ tùy thân"
    của MẸ chép đúng số CCCD của CHA) và agent phân vai chép y nguyên. Một người không thể
    vừa là cha vừa là mẹ/con, nên số bị trùng vai KHÔNG dùng làm mỏ neo nhận dạng được.
    """
    if not expected_id:
        return False
    return any(
        _role_id(_section(context, other)) == expected_id
        for other in _FAMILY_TAGS
        if other != tag
    )


def _identity_matches(fields_by_name: dict, context: str, tag: str) -> bool:
    """Field của vai này có đúng là của người mà khối phân vai đã chốt không.

    SỐ ĐỊNH DANH KHỚP là bằng chứng mạnh nhất, nhưng số LỆCH KHÔNG đủ để kết luận sai người:
    ở thủ tục này người dân tự viết tay số CCCD vào tờ khai, còn field trích xuất đọc từ chính
    tấm thẻ — OCR chữ viết tay rụng/nhân đôi một chữ số là chuyện thường (vd tờ khai đọc ra
    "012198001016" trong khi thẻ ghi "012198007016"). Nếu chỉ so số thì đúng một chữ số sai sẽ
    xoá trắng CẢ khối "người được đăng ký khai sinh" — khối quan trọng nhất của biểu mẫu.

    Nên khi số lệch, HỌ TÊN mới là trọng tài: tên khớp → cùng một người, giữ nguyên vai (số đúng
    lấy từ thẻ); tên cũng khác → đúng là field của người khác, lúc đó mới xoá.
    """
    section = _section(context, tag)
    if _is_unknown(section):
        return False

    expected_id = _role_id(section)
    actual_id = _digits(fields_by_name.get(_ID_FIELD.get(tag, "")))
    if expected_id and actual_id and not _context_id_is_shared(context, tag, expected_id):
        if expected_id == actual_id:
            return True
        # Số LỆCH chưa đủ để xoá vai. Số trong khối phân vai thường đọc từ tờ khai viết tay —
        # thứ OCR hay rụng/thêm chữ số ("086062010934" ↔ "086063010739") — còn số ở field trích
        # xuất đọc từ CCCD, tức đúng con số ta muốn giữ. Xoá vai vì lệch số là xoá trắng cả khối
        # của đúng người đó. Chỉ chốt "người khác" khi số trích được đang thuộc về MỘT VAI KHÁC
        # trong khối phân vai; ngoài ra để họ tên phân xử.
        if _context_id_is_shared(context, tag, actual_id):
            return False

    # Không có/không khớp số định danh thì so tên. Tên trong khối phân vai có thể đọc từ tờ
    # khai viết tay còn field trích xuất đọc từ CCCD, nên phải chấp nhận lệch một tiếng do OCR —
    # bằng không cả vai cha/mẹ bị coi là người lạ rồi bị xoá trắng.
    actual_name = fields_by_name.get(_FULL_NAME_FIELD[tag])
    if _names_align(_role_name(section), actual_name):
        return True
    # Khối phân vai đã chốt tên thật của người tự đi đăng ký khai sinh cho mình (xem _self_name_consensus).
    # Agent trích đúng tên đó thì KHÔNG được coi là người lạ rồi xoá trắng khối con.
    if tag == "con":
        unified = _labeled_value(_section(context, "quan_he_nguoi_yeu_cau"), "Họ tên thống nhất")
        return bool(unified) and _names_align(unified, actual_name)
    return False


# Ô ngày sinh của từng vai + giới tính mặc định của vai (cha nam, mẹ nữ) khi agent không trả *_Gender.
_BIRTH_FIELDS_BY_PREFIX = {
    "Subject_": (("Subject_BirthDate", "Subject_BirthDateFromId"), None),
    "Mother_": (("Mother_BirthDateOrYear",), "Nữ"),
    "Father_": (("Father_BirthDateOrYear",), "Nam"),
}


def _reconcile_birth_fields(fields: list[dict]) -> list[dict]:
    """Ngày sinh agent chép từ mặt trước thẻ phải khớp năm mã hoá trong số CCCD của chính vai đó."""
    values = {field.get("name"): field.get("value") for field in fields if field.get("name")}
    fixes: dict[str, object] = {}
    for prefix, (names, default_gender) in _BIRTH_FIELDS_BY_PREFIX.items():
        id_number = values.get(prefix + "IdNumber")
        gender = values.get(prefix + "Gender") or default_gender
        for name in names:
            if name in values:
                fixed = reconcile_birth_with_id(values[name], id_number, gender)
                if fixed != values[name]:
                    fixes[name] = fixed
    if not fixes:
        return fields
    return [
        {**field, "value": fixes[field["name"]]} if field.get("name") in fixes else field
        for field in fields
    ]


def _parent_birth_from_context(fields: list[dict], context: str) -> list[dict]:
    """Năm sinh cha/mẹ agent trích chép từ tờ khai mà trẻ hơn con < 15 năm (chữ viết tay đọc lệch) → lấy theo khối
    vai đã kiểm thế hệ; khối đó cũng không có năm hợp lý thì bỏ field, không điền con số phi lý. Agent chỉ trả năm
    mà khối vai có ngày đủ cùng năm → lấy ngày đủ."""
    values = {field.get("name"): field.get("value") for field in fields if field.get("name")}
    # Năm sinh con lấy cả theo field trích lẫn khối <con> đã chốt: một trong hai đọc lệch (thẻ mờ) thì năm cha/mẹ đúng
    # vẫn bị coi là phi lý và bị xoá.
    child_years = {year for year in (_year_of(values.get("Subject_BirthDate")), _role_year(_section(context, "con")))
                   if year}
    if not child_years:
        return fields
    fixes: dict[str, str | None] = {}
    for prefix, tag in (("Father_", "cha"), ("Mother_", "me")):
        name = prefix + "BirthDateOrYear"
        year = _year_of(values.get(name))
        if not year:
            continue
        if any(child_year - year >= 15 for child_year in child_years):
            # Agent chép "Năm sinh" của tờ khai trong khi khối vai đã có ngày đủ CÙNG năm (trích lục khai tử,
            # CCCD của chính người đó) → lấy ngày đủ.
            full = _labeled_value(_section(context, tag), "Ngày sinh")
            if re.fullmatch(r"\d{4}", str(values.get(name) or "").strip()) and _year_of(full) == year and \
                    re.search(r"\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{4}", full):
                # Dòng khối vai có thể chép nguyên dấu cách quanh "/" ("11 / 10 / 19xx") → chuẩn về dd/mm/yyyy liền,
                # bằng không ô ngày sinh cha/mẹ trên form không nhận giá trị.
                fixes[name] = _declared_date(full)
            continue
        section = _section(context, tag)
        # Vai giữ theo tờ khai với năm sinh đúng như OCR (xem _flag_generation_mismatch_births) → không bỏ.
        if _labeled_value(section, _GENERATION_MISMATCH_LABEL):
            continue
        context_year = _role_year(section)
        # Chuẩn ngày về dd/mm/yyyy như trên; giá trị không phải ngày/năm (vd "Không rõ") thì giữ nguyên dòng gốc.
        raw = _labeled_value(section, "Ngày sinh")
        fixes[name] = (_declared_date(raw) or raw) if context_year and any(
            child_year - context_year >= 15 for child_year in child_years) else None
    out = []
    for field in fields:
        name = field.get("name")
        if name not in fixes:
            out.append(field)
        elif fixes[name]:
            out.append({**field, "value": fixes[name]})
    return out


_FOREIGN_ID_SUFFIXES = ("IdNumber", "IdIssueDate", "IdIssuePlace", "BirthDateFromId")


def _id_fits_role(id_number, section: str) -> bool:
    """Số CCCD mang mã năm sinh + giới tính khớp chính vai → là thẻ của người đó.

    Python chỉ đọc được thẻ theo vài mẫu quen thuộc; thẻ in lệch mẫu thì không đọc ra, vai bị coi là
    "không có thẻ nào" (TH1) trong khi agent vẫn đọc đúng thẻ. Mã trong số là bằng chứng độc lập.
    """
    own_year = _role_year(section)
    id_year = _id_birth_year(id_number, _labeled_value(section, "Giới tính"))
    return bool(own_year and id_year and abs(own_year - id_year) <= 1)


def _drop_foreign_ids(fields: list[dict], context: str) -> list[dict]:
    """Số định danh agent gán cho một vai mà năm mã hoá trong số lệch năm sinh của vai đó >2 năm và
    TRÙNG năm sinh của người khác trong gia đình → số của người khác (vd số CCCD của mẹ gán cho con).

    Bỏ số đó thay vì để bước sửa năm sinh theo số định danh đổi ngày sinh của vai thành năm sinh
    của người kia. Không trùng ai thì giữ — có thể chính năm sinh tờ khai bị OCR đọc lệch.
    """
    if not context:
        return fields
    values = {field.get("name"): field.get("value") for field in fields if field.get("name")}
    years = {tag: _role_year(_section(context, tag)) for tag in _FAMILY_TAGS}
    drop: set[str] = set()
    flag: set[str] = set()
    for tag in _FAMILY_TAGS:
        prefix = _ROLE_PREFIX[tag]
        id_number = _digits(values.get(prefix + "IdNumber"))
        # Số sai độ dài (OCR rụng/nhân đôi chữ số): khối vai có số hợp lệ (thẻ/tờ khai) thì bỏ để bước
        # sau điền số đó; không có số nào thay được thì vẫn điền số OCR đọc ra nhưng tô vàng để sửa.
        if id_number and len(id_number) not in {9, 12}:
            if _role_id(_section(context, tag)):
                drop.add(prefix + "IdNumber")
            else:
                flag.add(prefix + "IdNumber")
            continue
        own_year = years[tag]
        # Không ràng giới tính: số mang giới tính khác vai càng chứng tỏ là số của người khác.
        id_year = _id_birth_year(id_number)
        if not own_year or not id_year or abs(own_year - id_year) <= 2:
            continue
        if any(other != tag and year == id_year for other, year in years.items()):
            drop |= {prefix + suffix for suffix in _FOREIGN_ID_SUFFIXES}
    if not drop and not flag:
        return fields
    return [
        {**field, "default": True} if field.get("name") in flag else field
        for field in fields
        if field.get("name") not in drop
    ]


# Nhân thân đọc NGUYÊN VĂN từ tờ khai (chưa qua bước bù/sửa nào từ CCCD) — nền để lấp ô trống.
_DECLARED_ROLES_TAG = "to_khai_goc"
_DECLARED_ROLE_PREFIX = {"nguoi_yeu_cau": "Requester_", **_ROLE_PREFIX}
_DECLARED_FAMILY_LABELS = (
    ("Họ tên", "FullName"),
    ("Giới tính", "Gender"),
    ("Dân tộc", "Ethnicity"),
    ("Quốc tịch", "Nationality"),
    ("Số CCCD/CMND", "IdNumber"),
)
_DECLARED_REQUESTER_LABELS = (("Họ tên", "FullName"), ("Số CCCD/CMND", "IdNumber"))
_DECLARED_BIRTH_SUFFIX = {"con": "BirthDate", "me": "BirthDateOrYear", "cha": "BirthDateOrYear"}


def _render_declared_roles(documents: list[dict]) -> str:
    roles = _declaration_roles(documents)
    blocks = [
        f"<{_DECLARED_ROLES_TAG}_{tag}>\n{roles[tag]['section']}\n</{_DECLARED_ROLES_TAG}_{tag}>\n"
        for tag in _DECLARED_ROLE_PREFIX
        if tag in roles
    ]
    if not blocks:
        return ""
    return (
        f"<{_DECLARED_ROLES_TAG}>\n"
        "Nhân thân đọc NGUYÊN VĂN từ tờ khai, chỉ dùng để lấp ô còn trống.\n"
        + "".join(blocks)
        + f"</{_DECLARED_ROLES_TAG}>\n"
    )


def _declared_value(section: str, label: str) -> str:
    value = _labeled_value(section, label)
    return "" if not value or "khong xac dinh" in _fold(value) else value


def _apply_declaration_fill(fields: list[dict], context: str) -> list[dict]:
    """Ô nào còn TRỐNG mà tờ khai có ghi thì điền theo tờ khai.

    Không bao giờ đè giá trị đã có: nhân thân đã chốt theo thẻ (TH2, cùng người, chốt theo thế hệ)
    giữ nguyên, tờ khai chỉ bù. Dùng cho vai agent bỏ sót (cha/mẹ đã mất không có thẻ, người yêu
    cầu), vai bị loại ở bước lọc, và ô dân tộc/quốc tịch/nơi cư trú agent bỏ trống.
    Vai mà khối phân vai đã xoá vì dữ liệu phi lý (trùng con, sai giới, sai thế hệ) thì bỏ qua.
    """
    from app.pipelines.khai_sinh_co_ho_so.process.schema import COMPACT_COMP_BY_NAME

    if not _section(context, _DECLARED_ROLES_TAG):
        return fields
    present = {
        str(field.get("name") or "")
        for field in fields
        if field.get("value") not in (None, "", {}, [])
    }
    additions: dict = {}
    for tag, prefix in _DECLARED_ROLE_PREFIX.items():
        declared = _section(context, f"{_DECLARED_ROLES_TAG}_{tag}")
        if not declared:
            continue
        if tag in _FAMILY_TAGS and _is_unknown(_section(context, tag)):
            continue
        labels = _DECLARED_FAMILY_LABELS if tag in _FAMILY_TAGS else _DECLARED_REQUESTER_LABELS
        for label, suffix in labels:
            value = _declared_value(declared, label)
            if label == "Họ tên":
                value = split_name_note(value)[0]
            if label == "Số CCCD/CMND":
                value = _digits(value) if len(_digits(value)) in {9, 12} else ""
            if value and prefix + suffix not in present:
                additions[prefix + suffix] = value
        # Ngày cấp tờ khai ghi đi kèm số tờ khai ghi — ô số đang mang số KHÁC thì bỏ qua. Tờ khai
        # không đọc được số (OCR rụng) thì ngày cấp vẫn là của giấy tờ người đó, vẫn lấp.
        issue_date = _declared_date(_declared_value(declared, "Ngày cấp"))
        current_id = _digits(additions.get(prefix + "IdNumber") or next(
            (field.get("value") for field in fields if field.get("name") == prefix + "IdNumber"), ""
        ))
        declared_id = _digits(_declared_value(declared, "Số CCCD/CMND"))
        if (
            issue_date
            and prefix + "IdIssueDate" not in present
            and (not declared_id or not current_id or current_id == declared_id)
        ):
            additions[prefix + "IdIssueDate"] = issue_date
        birth_suffix = _DECLARED_BIRTH_SUFFIX.get(tag)
        birth = _declared_date(_declared_value(declared, "Ngày sinh")) if birth_suffix else ""
        if birth and prefix + birth_suffix not in present:
            additions[prefix + birth_suffix] = birth
        residence = _declared_value(declared, _RESIDENCE_LABEL)
        area = _residence_from_declaration_line(residence) if residence else None
        if area and prefix + "ResidenceDomestic" not in present:
            additions[prefix + "ResidenceDomestic"] = area
    if not additions:
        return fields
    result = [field for field in fields if str(field.get("name") or "") not in additions]
    for name, value in additions.items():
        comp = COMPACT_COMP_BY_NAME.get(name)
        if comp:
            result.append({"name": name, "comp": comp, "value": value})
    return result


def sanitize_extracted_fields(fields: list[dict], context: str) -> list[dict]:
    """Không cho field của một người chảy sang vai khác sau bước trích xuất.
    
    Bổ sung validation chặt chẽ:
    1. Phát hiện duplicate (cùng tên/CCCD ở Father và Mother)
    2. Kiểm tra giới tính (Father phải Nam, Mother phải Nữ)
    3. Loại bỏ trùng lặp với Subject
    4. Xóa địa chỉ "Đã chết" không hợp lệ từ LLM
    """
    fields = _parent_birth_from_context(_reconcile_birth_fields(_drop_foreign_ids(fields, context)), context)
    values = {
        field.get("name"): field.get("value")
        for field in fields
        if field.get("name")
    }
    
    # ===== BƯỚC 1: PHÁT HIỆN VÀ SỬA DUPLICATE + GIỚI TÍNH SAI =====
    father_name = _fold(str(values.get("Father_FullName") or ""))
    mother_name = _fold(str(values.get("Mother_FullName") or ""))
    father_id = _digits(values.get("Father_IdNumber"))
    mother_id = _digits(values.get("Mother_IdNumber"))
    subject_birth = _fold(str(values.get("Subject_BirthDate") or ""))
    
    # ĐỌC GIỚI TÍNH TRỰC TIẾP TỪ EXTRACTED FIELDS (LLM output)
    father_gender_extracted = _fold(str(values.get("Father_Gender") or ""))
    mother_gender_extracted = _fold(str(values.get("Mother_Gender") or ""))
    
    # Tập các prefix cần XÓA
    invalid_prefixes = set()
    
    # KIỂM TRA 0A: Phát hiện duplicate TÊN giữa Father và Mother TRƯỚC
    # Nếu Father_FullName = Mother_FullName → Chỉ giữ 1, xóa cái còn lại
    if father_name and mother_name and father_name == mother_name:
        # Kiểm tra giới tính để quyết định giữ Father hay Mother
        # Nếu Father có giới tính Nữ → XÓA Father, giữ Mother
        if father_gender_extracted in {"nu", "nữ", "female"}:
            invalid_prefixes.add("Father_")
        # Nếu Mother có giới tính Nam → XÓA Mother, giữ Father
        elif mother_gender_extracted in {"nam", "male"}:
            invalid_prefixes.add("Mother_")
        # Không rõ → ưu tiên XÓA Father (giữ Mother)
        else:
            invalid_prefixes.add("Father_")
    
    # KIỂM TRA 0B: Phát hiện duplicate CCCD
    if father_id and mother_id and father_id == mother_id:
        # Tương tự logic trên
        if father_gender_extracted in {"nu", "nữ", "female"}:
            invalid_prefixes.add("Father_")
        elif mother_gender_extracted in {"nam", "male"}:
            invalid_prefixes.add("Mother_")
        else:
            invalid_prefixes.add("Father_")
    
    # KIỂM TRA 0C: Father có giới tính Nữ (KHÔNG duplicate)
    if father_gender_extracted in {"nu", "nữ", "female"} and father_name and "Father_" not in invalid_prefixes:
        invalid_prefixes.add("Father_")
    
    # KIỂM TRA 0D: Mother có giới tính Nam (KHÔNG duplicate)
    if mother_gender_extracted in {"nam", "male"} and mother_name and "Mother_" not in invalid_prefixes:
        invalid_prefixes.add("Mother_")
    
    # KIỂM TRA 2: Father/Mother CHÍNH LÀ Subject (con) — agent chép nhầm dữ liệu con sang vai đó.
    # Xét TỪNG VAI độc lập (trước đây chỉ cần một vai đã bị loại ở bước trên là cả phép kiểm tra
    # này bị bỏ qua) và chỉ loại khi KHÔNG có bằng chứng nào cho thấy đây là hai người khác nhau
    # — xem _role_is_subject.
    for prefix in ("Father_", "Mother_"):
        if prefix not in invalid_prefixes and _role_is_subject(values, prefix):
            invalid_prefixes.add(prefix)
    
    # KIỂM TRA 2B: cha/mẹ CÙNG ngày sinh với con → chắc chắn là dữ liệu của con bị chép sang vai đó.
    if subject_birth:
        if _fold(str(values.get("Father_BirthDateOrYear") or "")) == subject_birth:
            invalid_prefixes.add("Father_")
        if _fold(str(values.get("Mother_BirthDateOrYear") or "")) == subject_birth:
            invalid_prefixes.add("Mother_")

    # KIỂM TRA 3: vai KHÔNG có nhân thân (không họ tên, không số định danh) thì BỎ HẲN vai đó.
    # Hồ sơ chỉ có con + CCCD mẹ mà LLM vẫn trả rơi rớt Father_QuocTich/Father_ResidenceDomestic sẽ
    # khiến mapper dựng một khối "cha" rỗng với quốc tịch/loại cư trú mặc định — thà bỏ trống.
    # "Rỗng" khác hẳn "sai người": khối phân vai đã chốt được đúng tấm CCCD của vai này thì bước
    # cuối dựng lại vai từ khối đó, thay vì để mất trắng cha/mẹ chỉ vì agent bỏ sót.
    empty_prefixes: set[str] = set()
    for prefix, name_key, id_key in (
        ("Father_", "Father_FullName", "Father_IdNumber"),
        ("Mother_", "Mother_FullName", "Mother_IdNumber"),
    ):
        if not str(values.get(name_key) or "").strip() and not _digits(values.get(id_key)):
            invalid_prefixes.add(prefix)
            empty_prefixes.add(prefix)
    
    # ===== BƯỚC 3: KIỂM TRA CONTEXT MATCHING (logic cũ) =====
    # Vai bị loại ở ĐÂY (người trích ra khác người khối phân vai đã chốt) còn cứu được ở BƯỚC 4B;
    # vai bị loại ở các bước trên là dữ liệu hỏng thật nên phải nhớ riêng để không dựng lại.
    broken_prefixes = set(invalid_prefixes)
    mismatched_prefixes: set[str] = set()
    if context:
        for tag in _FAMILY_TAGS:
            # Vai chốt CCCD theo thế hệ: nhân thân bị đặt lại theo khối ở BƯỚC 5/5B, không loại cả vai
            # chỉ vì agent trích theo tên tờ khai — mất theo nơi sinh, quê quán, nơi cư trú của vai.
            if _labeled_value(_section(context, tag), _GENERATION_CARD_LABEL):
                continue
            if not _identity_matches(values, context, tag):
                mismatched_prefixes.add(_ROLE_PREFIX[tag])
                invalid_prefixes.add(_ROLE_PREFIX[tag])
                continue
            # Tên khớp tờ khai nhưng số lại khác số tờ khai, trong khi hồ sơ không có CCCD nào mang
            # tên người này → số đó chép từ thẻ của NGƯỜI KHÁC, kéo theo ngày cấp/nơi cấp/ngày sinh
            # của người đó. Loại cả vai để BƯỚC 4B dựng lại trọn vẹn theo tờ khai.
            declared_id = _declared_id_without_card(context, tag)
            actual_id = _digits(values.get(_ID_FIELD[tag]))
            if (
                declared_id and actual_id and actual_id != declared_id
                and not _id_fits_role(actual_id, _section(context, tag))
            ):
                mismatched_prefixes.add(_ROLE_PREFIX[tag])
                invalid_prefixes.add(_ROLE_PREFIX[tag])

    # Không có tờ khai thì Requester_* là do agent tự bịa (hay gặp: "Khác") — lọt xuống mapper là nó
    # coi như có tờ khai rồi ghi đè nơi cư trú người yêu cầu cổng đã điền sẵn từ VNeID thành rỗng.
    no_declaration = bool(context) and _fold(
        _labeled_value(_section(context, "to_khai_dang_ky_khai_sinh"), "Có tờ khai đăng ký khai sinh")
    ) == "khong"

    # ===== BƯỚC 4: LỌC FIELDS =====
    result: list[dict] = []
    for field in fields:
        name = str(field.get("name") or "")
        value = field.get("value")
        
        # Xóa các prefix không hợp lệ
        if any(name.startswith(prefix) for prefix in invalid_prefixes):
            continue
        
        # KIỂM TRA 5: Xóa địa chỉ "Đã chết" không hợp lệ từ LLM
        if name in ("Father_ResidenceDomestic", "Mother_ResidenceDomestic"):
            if isinstance(value, dict):
                dia_chi = _fold(str(value.get("diaChi") or ""))
                tinh = str(value.get("tinh") or "").strip()
                xa = str(value.get("xa") or "").strip()
                # Nếu LLM tự thêm "Đã chết" nhưng không có tinh/xa → xóa
                if not tinh and not xa and ("da chet" in dia_chi or "chet" in dia_chi):
                    continue
        
        evidence = _CONTEXT_EVIDENCE_FIELDS.get(name) if context else None
        if evidence:
            tag, label = evidence
            ctx_value = _fold(_labeled_value(_section(context, tag), label))
            if not ctx_value or "khong xac dinh" in ctx_value or ctx_value == "khong co":
                if not name.endswith("_Ethnicity"):
                    continue
                # Dân tộc hiếm khi có giấy ghi (CCCD không in): giữ giá trị agent, tô vàng cho cán bộ soát.
                field = {**field, "default": True}
        if no_declaration and name.startswith("Requester_"):
            continue
        result.append(field)

    # ===== BƯỚC 4B: DỰNG LẠI CHA/MẸ BỊ LOẠI VÌ LỆCH TÊN =====
    # Chỉ vai mà tờ khai đã chốt tất định mới được dựng lại, và chỉ khi lý do loại duy nhất là
    # lệch tên. Đánh dấu default để extension tô vàng: hồ sơ đang có hai tên cho cùng một vai,
    # cán bộ phải soát lại chứ không nhận nguyên.
    # Hồ sơ có CCCD nhưng không thẻ nào mang tên người tờ khai ghi thì agent hay bỏ trống cả vai
    # (hai nguồn cãi nhau) — vai trống đó cũng dựng lại theo tờ khai, không để mất khối cha/mẹ.
    rebuilt_prefixes: set[str] = set()
    if context:
        from app.pipelines.khai_sinh_co_ho_so.process.schema import COMPACT_COMP_BY_NAME

        for tag in ("cha", "me"):
            prefix = _ROLE_PREFIX[tag]
            mismatched = prefix in mismatched_prefixes and prefix not in broken_prefixes
            empty_without_card = prefix in empty_prefixes and bool(_declared_id_without_card(context, tag))
            if not (mismatched or empty_without_card):
                continue
            rebuilt = _declaration_role_rebuild(context, tag)
            if not rebuilt:
                continue
            for name, value in rebuilt.items():
                comp = COMPACT_COMP_BY_NAME.get(name)
                if comp:
                    result.append({"name": name, "comp": comp, "value": value, "default": True})
            rebuilt_prefixes.add(prefix)
        # Người được khai sinh: bước trích lấy nhầm một tấm thẻ khác trong hồ sơ (lệch cả số lẫn tên khối <con> đã
        # chốt) thì xoá xong mất trắng mục II → dựng nhân thân cốt lõi từ chính khối <con>, tô vàng.
        if "Subject_" in mismatched_prefixes and "Subject_" not in broken_prefixes:
            section = _section(context, "con")
            subject = {
                "Subject_" + suffix: value
                for label, suffix in (("Họ tên", "FullName"), ("Ngày sinh", "BirthDate"), ("Giới tính", "Gender"),
                                      ("Số CCCD/CMND", "IdNumber"), ("Dân tộc", "Ethnicity"), ("Quốc tịch", "Nationality"),
                                      ("Ngày cấp", "IdIssueDate"), ("Nơi cấp", "IdIssuePlace"))
                if (value := _labeled_value(section, label)) and "khong xac dinh" not in _fold(value)
            }
            if subject.get("Subject_FullName") and not _is_unknown(section):
                for name, value in subject.items():
                    if comp := COMPACT_COMP_BY_NAME.get(name):
                        result.append({"name": name, "comp": comp, "value": value, "default": True})
    invalid_prefixes -= rebuilt_prefixes
    empty_prefixes |= rebuilt_prefixes

    # Vai giữ nguyên kết quả trích xuất nhưng agent bỏ trống số định danh: không CCCD nào trong hồ
    # sơ là của người này nên số tờ khai là nguồn duy nhất — điền vào và tô vàng cho cán bộ soát.
    if context:
        from app.pipelines.khai_sinh_co_ho_so.process.schema import COMPACT_COMP_BY_NAME

        for tag in ("cha", "me"):
            prefix, id_field = _ROLE_PREFIX[tag], _ID_FIELD[tag]
            if prefix in invalid_prefixes or prefix in rebuilt_prefixes:
                continue
            # Không có tờ khai: số định danh ghi ngay trong khối vai đã chốt (bản cam đoan ghi số giấy tờ của cha/mẹ).
            declared_id = _declared_id_without_card(context, tag) or (
                _role_id(_section(context, tag)) if no_declaration and len(_role_id(_section(context, tag))) == 12 else "")
            if declared_id and not any(
                field.get("name") == id_field and _digits(field.get("value")) for field in result
            ):
                result = [field for field in result if field.get("name") != id_field]
                result.append({
                    "name": id_field, "comp": COMPACT_COMP_BY_NAME[id_field],
                    "value": declared_id, "default": True,
                })

    # ===== BƯỚC 5: GIẤY TỜ TÙY THÂN CHA/MẸ LẤY THEO CCCD =====
    # Chạy CUỐI CÙNG để giá trị đọc thẳng từ tấm thẻ không bị bước lọc nào phía trên ghi đè.
    if context:
        result = _apply_identity_card_overrides(
            result, context, invalid_prefixes - empty_prefixes, empty_prefixes
        )

    # ===== BƯỚC 5B: VAI CHỐT CCCD THEO THẾ HỆ → NHÂN THÂN CON THEO THẺ, TÔ VÀNG =====
    if context:
        result = _apply_generation_card_overrides(result, context)

    # ===== BƯỚC 6: NƠI CƯ TRÚ CHA/MẸ + QUÊ QUÁN CON LẤY THEO TỜ KHAI =====
    # Chạy sau BƯỚC 5 vì hai bước không giẫm ô nhau: bước trên chốt ba ô giấy tờ tùy thân theo
    # CCCD, bước này chốt ô nơi cư trú/quê quán theo tờ khai — đúng thứ tự nguồn đã quy định.
    if context:
        result = _apply_declaration_residence_overrides(
            result, context, invalid_prefixes - empty_prefixes
        )

    # ===== BƯỚC 7: NGÀY CẤP/NƠI CẤP THEO MRZ MẶT SAU THẺ =====
    # Chạy sau BƯỚC 5: mặt sau ghép bằng số định danh in trong MRZ chắc hơn mọi cách ghép theo
    # vị trí trang, và là căn cứ duy nhất cho CON (BƯỚC 5 chỉ chốt cha/mẹ).
    if context:
        result = _apply_mrz_issue_overrides(result, context)

    # ===== BƯỚC 8: TỜ KHAI LẤP CHỖ TRỐNG =====
    # Chạy SAU CÙNG: ô nào mọi bước trên để trống mà tờ khai có ghi thì điền theo tờ khai — tránh
    # "có mà không điền". Không đè giá trị đã chốt theo thẻ.
    if context:
        result = _apply_declaration_fill(result, context)
        result = _apply_population_ethnicity_fill(result, context)
        result = _flag_generation_mismatch_births(result, context)
        # Cơ quan đăng ký khai sinh trước đây: câu tờ khai/cam đoan đọc tất định thắng agent.

    return result


def _flag_generation_mismatch_births(fields: list[dict], context: str) -> list[dict]:
    """Vai giữ theo tờ khai dù năm sinh lệch thế hệ: năm sinh để ĐÚNG như OCR tờ khai, tô vàng.

    Không sửa năm theo mã năm trong số CCCD (bước đầu hàm sanitize có thể đã đổi) — cán bộ tự soát.
    """
    declared = {}
    for tag in ("cha", "me"):
        section = _section(context, tag)
        if _labeled_value(section, _GENERATION_MISMATCH_LABEL):
            declared[f"{_ROLE_PREFIX[tag]}BirthDateOrYear"] = _declared_date(_labeled_value(section, "Ngày sinh"))
    if not declared:
        return fields
    return [
        {**field, "value": declared[field["name"]] or field.get("value"), "default": True}
        if field.get("name") in declared
        else field
        for field in fields
    ]


async def build_context(documents: list[dict], options: dict | None = None) -> str:
    """OCR docs -> text phân vai đã qua kiểm tra tất định."""
    if not documents:
        return ""
    messages = [
        {"role": "system", "content": _ROLE_PROMPT},
        {"role": "user", "content": _build_user_content(documents, options)},
    ]
    raw = await client.chat(
        messages,
        max_tokens=_REASON_MAX_TOKENS,
        temperature=0,
        enable_thinking=settings.agent_reasoning,
    )
    return _render_context(raw, options, documents)
