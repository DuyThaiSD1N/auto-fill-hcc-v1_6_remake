"""Prompt hai bước chấm một ô trợ lý đã điền mà cán bộ đổi giá trị trước khi nộp.

Agent phân tích trả các nhận định về hai giá trị và giấy tờ; agent kết luận soát lại, sửa và chốt nhận định. Loại của ô
suy ra từ nhận định đã chốt bằng ``classify`` — định nghĩa chỉ số, không phải phán đoán: để model tự ghép quy tắc thì nó
hay quy lỗi trái với chính nhận định của nó.
"""

import json

CATEGORIES = ("tuong_duong", "ocr_sai", "chon_sai", "thieu", "thong_tin_moi")
EVIDENCE = ("giay_ghi_nhu_can_bo", "giay_ghi_nhu_tro_ly", "khong_co_can_cu")

_CONTEXT = """Trợ lý AI đọc giấy tờ người dân (OCR) rồi điền vào các ô biểu mẫu trên cổng dịch vụ công; sau đó cán bộ một
cửa rà lại và có thể đổi giá trị trước khi nộp. Mỗi mục là MỘT ô mà giá trị cán bộ chốt khác giá trị trợ lý đã điền:
- "thu_tuc": tên thủ tục; "o": nhãn ô trên biểu mẫu;
- "tro_ly": giá trị trợ lý điền; "can_bo": giá trị cuối cùng cán bộ chốt;
- "do_giong": độ giống ký tự (%) giữa hai giá trị do máy đo, sau khi bỏ hoa/thường, dấu câu, khoảng trắng — chỉ để tham khảo;
- "giay_gan_tro_ly" / "giay_gan_can_bo": đoạn chữ OCR của giấy tờ quanh chỗ giống giá trị trợ lý / giá trị cán bộ nhất
  (null = giấy tờ không có đoạn nào đủ giống). Chữ OCR có thể lỗi; đây là căn cứ DUY NHẤT về việc giấy tờ ghi gì."""

ANALYZE_PROMPT = _CONTEXT + """

Nhiệm vụ: PHÂN TÍCH từng mục, chưa kết luận lỗi. Trả lời các câu hỏi sau một cách khách quan:
- "cung_thong_tin": hai giá trị có cùng chỉ một thông tin không, chỉ khác cách viết (viết tắt/đầy đủ — kể cả viết tắt
  đơn vị hành chính, tổ dân phố, thôn…; hoa/thường; dấu câu; khoảng trắng; định dạng ngày, số điện thoại; thêm/bớt tiền tố
  loại đơn vị hành chính; đổi thứ tự thành phần)? true/false.
- "them_chi_tiet": giá trị cán bộ có giữ trọn ý giá trị trợ lý và chỉ THÊM chi tiết (địa danh, năm, số nhà, phần tên…)? true/false.
- "giong_ky_tu": hai chuỗi có giống nhau phần lớn ký tự (chỉ lệch vài ký tự, chữ số, dấu, ký tự trông giống nhau)? true/false.
- "can_cu": giấy tờ nói gì về thông tin của ô — CHỈ dựa vào hai đoạn giấy được đưa, không suy đoán giấy "lẽ ra" ghi gì:
    "giay_ghi_nhu_can_bo" = có đoạn giấy ghi đúng thông tin cán bộ chốt (có thể bị OCR làm lệch vài ký tự);
    "giay_ghi_nhu_tro_ly" = đoạn giấy ghi như trợ lý điền, không đoạn nào ghi như cán bộ;
    "khong_co_can_cu" = hai đoạn đều null hoặc không đoạn nào nói về thông tin của ô.
- "sai_loai": giá trị trợ lý KHÔNG THỂ là một giá trị hợp lệ của ô vì sai KIỂU dữ liệu (ô email chứa số điện thoại, ô ngày
  chứa tên, ô họ tên chứa địa chỉ…)? Cùng kiểu dữ liệu mà khác nội dung (tên khác, số khác, lý do khác, nơi khác) → false.

Chỉ trả về JSON, không giải thích:
{"phan_tich": [{"id": "<id>", "cung_thong_tin": bool, "them_chi_tiet": bool, "giong_ky_tu": bool,
"can_cu": "<một trong 3 căn cứ>", "sai_loai": bool}]} — đủ mọi id, đúng thứ tự."""

CONCLUDE_PROMPT = _CONTEXT + """
Mỗi mục kèm "phan_tich" — nhận định của người phân tích trước về hai giá trị và giấy tờ, gồm:
"cung_thong_tin", "them_chi_tiet", "giong_ky_tu", "can_cu", "sai_loai" (định nghĩa dưới đây).

Nhiệm vụ: SOÁT LẠI và CHỐT từng nhận định — tự đối chiếu với hai giá trị, "do_giong" và hai đoạn giấy; nhận định nào sai thì
sửa, đúng thì giữ. Định nghĩa:
- "cung_thong_tin": hai giá trị cùng chỉ một thông tin, chỉ khác cách viết (viết tắt/đầy đủ, hoa/thường, dấu câu, khoảng
  trắng, định dạng ngày/số điện thoại, thêm/bớt tiền tố loại đơn vị hành chính, đổi thứ tự thành phần).
- "them_chi_tiet": giá trị cán bộ giữ trọn ý giá trị trợ lý và chỉ THÊM chi tiết.
- "giong_ky_tu": hai chuỗi giống nhau phần lớn ký tự — chỉ lệch vài ký tự, chữ số, dấu tiếng Việt, ký tự trông giống nhau,
  dính/tách chữ (đặc trưng của đọc lệch chữ). Hai thông tin khác hẳn nhau thì false dù trùng vài chữ chung.
- "can_cu": CHỈ dựa vào hai đoạn giấy được đưa, không suy đoán giấy "lẽ ra" ghi gì —
  "giay_ghi_nhu_can_bo" = có đoạn giấy ghi đúng thông tin cán bộ chốt (có thể lệch vài ký tự do OCR);
  "giay_ghi_nhu_tro_ly" = đoạn giấy ghi như trợ lý, không đoạn nào ghi như cán bộ;
  "khong_co_can_cu" = hai đoạn đều null hoặc không đoạn nào nói về thông tin của ô.
- "sai_loai": giá trị trợ lý KHÔNG THỂ là một giá trị hợp lệ của ô vì sai KIỂU dữ liệu (ô email chứa số điện thoại, ô
  ngày chứa tên, ô họ tên chứa địa chỉ…). Cùng kiểu dữ liệu mà khác nội dung (tên khác, số khác, lý do khác, nơi khác) → false.

Chỉ trả về JSON, không giải thích:
{"ket_luan": [{"id": "<id>", "cung_thong_tin": bool, "them_chi_tiet": bool, "giong_ky_tu": bool,
"can_cu": "<một trong 3 căn cứ>", "sai_loai": bool}]} — đủ mọi id, đúng thứ tự."""


def classify(flags: dict) -> str:
    """Định nghĩa chỉ số từ nhận định đã chốt (thứ tự là ưu tiên): khác cách viết → tương đương; chỉ thêm chi tiết → thiếu;
    sai loại dữ liệu → chọn sai; lệch vài ký tự → OCR sai (khi OCR đọc lệch thì chính chữ OCR cũng lệch giống trợ lý nên
    không xét căn cứ); khác hẳn mà giấy ghi như cán bộ → chọn sai; còn lại → thông tin mới (không phải lỗi trợ lý)."""
    if flags.get("cung_thong_tin"):
        return "tuong_duong"
    if flags.get("them_chi_tiet"):
        return "thieu"
    if flags.get("sai_loai"):
        return "chon_sai"
    if flags.get("giong_ky_tu"):
        return "ocr_sai"
    if flags.get("can_cu") == "giay_ghi_nhu_can_bo":
        return "chon_sai"
    return "thong_tin_moi"


def build_analyze_prompt(items: list[dict]) -> str:
    """``items``: [{id, thu_tuc, o, tro_ly, can_bo, do_giong, giay_gan_tro_ly, giay_gan_can_bo}]."""
    return "Các mục cần phân tích:\n" + json.dumps(items, ensure_ascii=False, indent=1)


def build_conclude_prompt(items: list[dict], analysis: dict[str, dict]) -> str:
    rows = [{**item, "phan_tich": analysis.get(str(item["id"]))} for item in items]
    return "Các mục cần kết luận:\n" + json.dumps(rows, ensure_ascii=False, indent=1)
