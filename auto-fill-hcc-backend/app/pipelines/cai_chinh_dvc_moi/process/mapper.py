"""Dịch dữ kiện đã trích sang ô SurveyJS của biểu mẫu thay đổi, cải chính hộ tịch (Cổng DVC quốc gia mới)."""

import re
import unicodedata

from app.pipelines._shared.area_remap import remap_area
from app.pipelines._shared.compact_agent.issuer import (
    default_issuer,
    id_doc_type,
    issuer_by_issue_date,
    normalize_issuer,
    short_issuer,
)
from app.pipelines._shared.ethnic_normalize import co_ho_local_group
from app.pipelines._shared.formatting import upper_person_name
from app.pipelines._shared.tai_khoan import account_context, matches_account

from .reason import _one_edit_apart, labeled_value, requester_context, section
from .schema import UI_COMP_BY_NAME

_SELF = "Bản thân"
_OTHER = "Khác"
# Option nguyên văn của cổng. Tra theo cụm lõi đã fold; cụm dài đứng trước ("giám sát giám hộ" trước
# "giám hộ") để không khớp nhầm cụm ngắn hơn.
_VIEC_OPTIONS = {
    "cai chinh": "Cải chính thông tin hộ tịch",
    "thay doi": "Thay đổi thông tin hộ tịch",
    "bo sung": "Bổ sung thông tin hộ tịch",
    "xac dinh lai dan toc": "Xác định lại dân tộc",
}
_GIAY_TO_OPTIONS = {
    "khai sinh": "Giấy khai sinh",
    "khai tu": "Trích lục khai tử",
    "ket hon": "Giấy chứng nhận kết hôn",
    "giam sat giam ho": "Trích lục đăng ký đăng ký giám sát việc giám hộ",
    "giam ho": "Trích lục đăng ký giám hộ",
    "nhan cha me con": "Trích lục đăng ký nhận cha, mẹ, con",
}
_HCM_PROVINCE_KEYS = {"hochiminh", "tphochiminh", "thanhphohochiminh", "tphcm", "hcm"}

# Cấu hình theo tài khoản: phường Xuân Hương (Lâm Đồng) luôn để "Số lượng bản sao" = 0, và ô "Nội dung" chép NGUYÊN
# VĂN dòng "Nội dung" của tờ khai, không viết gọn thành các mục "… từ … thành …" như nơi khác (cả form cũ eForm Bộ Tư
# pháp mà Xuân Hương vẫn nộp). Mapper không biết tài khoản nên router (Auto Fill) và pipeline_runner (Handfree) gọi
# with_account_process_options để server tự đặt cờ; cờ luôn bị ghi đè theo tài khoản, client không tự bật được cho
# xã khác.
PROCEDURE_KEY = "thay-doi-cai-chinh-ho-tich"
EFORM_PROCEDURE_KEY = "thay-doi-cai-chinh-ho-tich-eform"
ZERO_COPIES_OPTION = "zeroCopies"
VERBATIM_CONTENT_OPTION = "noiDungNguyenVan"
_WARD_PREFIXES = ("xa ", "phuong ", "thi tran ")


def _fold(value) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text.replace("Đ", "D").replace("đ", "d")).strip().lower()


def is_lam_dong_xuan_huong(user: dict | None) -> bool:
    """True khi tài khoản thuộc phường Xuân Hương - Đà Lạt, tỉnh Lâm Đồng."""
    if not user:
        return False
    tinh = re.sub(r"[^a-z0-9]+", " ", _fold(user.get("tinh"))).strip()
    xa = re.sub(r"[^a-z0-9]+", " ", _fold(user.get("xa"))).strip()
    for prefix in _WARD_PREFIXES:
        if xa.startswith(prefix):
            xa = xa[len(prefix):].strip()
            break
    return "lam dong" in tinh and xa in {"xuan huong", "xuan huong da lat"}


def with_account_process_options(options: dict | None, user: dict | None, procedure: str) -> dict:
    """Trả bản sao options với các cờ riêng của Xuân Hương (số lượng bản sao = 0, nội dung nguyên văn) do server quyết
    theo tài khoản."""
    result = dict(options or {})
    result.pop(ZERO_COPIES_OPTION, None)
    result.pop(VERBATIM_CONTENT_OPTION, None)
    if procedure in (PROCEDURE_KEY, EFORM_PROCEDURE_KEY) and is_lam_dong_xuan_huong(user):
        result[VERBATIM_CONTENT_OPTION] = True
        if procedure == PROCEDURE_KEY:
            result[ZERO_COPIES_OPTION] = True
    return result


def verbatim_content(options: dict | None) -> bool:
    """Ô "Nội dung" chép nguyên văn dòng "Nội dung" của tờ khai (cờ server đặt theo tài khoản Xuân Hương)."""
    return (options or {}).get(VERBATIM_CONTENT_OPTION) is True


def _digits(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


def _option(value, table: dict) -> str:
    key = re.sub(r"[^a-z ]+", " ", _fold(value))
    key = re.sub(r"\s+", " ", key)
    for core, option in table.items():
        if core in key:
            return option
    return ""


def _id_doc_type_with_number(number, hint, issuer: str = "") -> str:
    # Căn cước/CCCD luôn 12 chữ số → số 9 chữ số chỉ có thể là CMND cũ.
    if len(_digits(number)) == 9:
        return "Chứng minh nhân dân"
    return id_doc_type(hint or "Căn cước", issuer)


def _area(value):
    if not isinstance(value, dict):
        return None
    province = str(value.get("tinh") or "").strip()
    if re.sub(r"[^a-z0-9]+", "", _fold(province)) in _HCM_PROVINCE_KEYS:
        province = "Thành phố Hồ Chí Minh"
    area = {
        "quocGia": value.get("quocGia") or "Việt Nam",
        "tinh": province,
        "xa": str(value.get("xa") or "").strip(),
        "diaChi": str(value.get("diaChi") or "").strip(),
    }
    if not area["tinh"] and not area["xa"] and not area["diaChi"]:
        return None
    huyen = str(value.get("huyen") or "").strip()
    remapped = remap_area({**area, "huyen": huyen} if huyen else dict(area))
    # Ô chi tiết chỉ gồm phần dưới xã: không ghép lại tên xã cũ đã sáp nhập (cán bộ phải xoá tay).
    return remapped if isinstance(remapped, dict) else area


_FROM_TO_RE = re.compile(r"\btừ\s+(.+?)\s+(?:thành|sang)\s+(.+?)\s*$", re.I)


def _drop_no_change(text):
    """Bỏ mục "… từ X thành X" (cũ = mới): bản cam đoan hay ghi cả thông tin chỉ để khẳng định cùng người, LLM chép
    thành một mục cải chính vô nghĩa. Không còn mục nào thì giữ nguyên câu gốc."""
    parts = [p.strip() for p in str(text or "").split(";") if p.strip()]
    kept = []
    for part in parts:
        match = _FROM_TO_RE.search(part.rstrip("."))
        if match and " ".join(match.group(1).lower().split()) == " ".join(match.group(2).lower().split()):
            continue
        kept.append(part)
    return "; ".join(kept) if kept else text


def _renamed_to(noi_dung, name) -> bool:
    """Nội dung đề nghị đổi tên CỦA CHÍNH người có nội dung thay đổi sang đúng ``name`` (giá trị MỚI của một mục
    "từ … thành …"); mục sửa tên cha / mẹ / con không tính. Mục "tên vợ / chồng" vẫn tính: trên giấy kết hôn vợ,
    chồng chính là chủ giấy."""
    target = _fold(name)
    for part in str(noi_dung or "").split(";"):
        match = _FROM_TO_RE.search(part.strip().rstrip("."))
        head = _fold(part[:match.start()]) if match else ""
        if re.search(r"\b(cha|me|bo|con)\b", head):
            continue
        if match and target and target in _fold(match.group(2)):
            return True
    return False


def _relation(values: dict, context: str, options: dict | None) -> tuple[str, bool, str]:
    """(Bản thân / Khác, có phải suy đoán, cảnh báo). Số định danh hai phía quyết định trước, rồi họ tên."""
    account_name, account_id = requester_context(options)
    subject = section(context, "nguoi_thay_doi")
    subject_id = _digits(values.get("NguoiThayDoi_SoDinhDanh")) or _digits(labeled_value(subject, "Số định danh"))
    subject_name = values.get("NguoiThayDoi_HoTen") or labeled_value(subject, "Họ tên")
    deceased = _fold(labeled_value(subject, "Trạng thái")) == "da chet"
    # Nguồn d của bước phân vai: không có tờ khai / ủy quyền / giấy hộ tịch, chỉ có giấy tờ của chủ tài khoản →
    # suy là làm cho bản thân, không đọc từ giấy tờ nào → tô vàng để cán bộ rà.
    from_account_docs = _fold(labeled_value(subject, "Nguồn")) == "giay to chu tai khoan"

    reasoned = _fold(labeled_value(section(context, "quan_he"), "Kết luận"))
    declared = _fold(_declared_relation(context, options))
    declared_self = declared == "ban than"
    # Chủ tài khoản tự khai tờ khai với quan hệ khác "Bản thân" (mẹ đẻ, chồng...) mà bước phân vai vẫn ra "Bản thân"
    # (model so nhầm người nộp với người yêu cầu tờ khai) → không tin kết luận đó.
    if declared and not declared_self and reasoned == "ban than":
        reasoned = "khac"
    if account_id and subject_id:
        return (_SELF if account_id == subject_id and not deceased else _OTHER), from_account_docs, ""
    if account_name and subject_name:
        # Cải chính / thay đổi TÊN: tên đang ghi trong sổ vốn khác tên hiện tại của chủ tài khoản, so tên sẽ ra
        # "Khác" oan → tên mới trong nội dung là tên tài khoản thì là "Bản thân". Kết luận "Bản thân" của bước phân
        # vai chỉ tin khi hai tên lệch một ký tự (OCR / sửa một chữ): cha mẹ nộp cho con, model hay so nhầm người nộp
        # với người đi khai rồi kết luận "Bản thân" dù tên khác hẳn. Tờ khai do chính chủ tài khoản khai ghi quan hệ
        # "Bản thân" cũng đủ chốt.
        near = _one_edit_apart(_fold(account_name), _fold(subject_name))
        same = (_fold(account_name) == _fold(subject_name) or (reasoned == "ban than" and near) or declared_self
                or _renamed_to(values.get("NoiDung"), account_name)) and not deceased
        # Chỉ khớp họ tên (thiếu số định danh) → tô vàng để cán bộ rà.
        return (_SELF if same else _OTHER), True, ""
    if reasoned == "khac" or (reasoned == "ban than" and not deceased):
        return (_OTHER if reasoned == "khac" else _SELF), True, ""
    return "", False, "Chưa xác định được người nộp có phải người có nội dung thay đổi — cán bộ chọn ô Quan hệ."


def _declared_relation(context: str, options: dict | None) -> str:
    """Quan hệ ghi trên tờ khai chỉ là của NGƯỜI YÊU CẦU tờ khai: dùng được khi người đó chính là chủ tài khoản
    (khác người → bên được ủy quyền nộp thay, quan hệ trên tờ khai không phải của họ). Số định danh OCR hay rớt
    chữ số → chỉ so số khi cả hai đủ 12 chữ số, còn lại so họ tên. Tờ khai không ghi quan hệ → quan hệ của bên
    được ủy quyền trên giấy ủy quyền khi bước phân vai kết luận bên đó là người nộp (giấy ủy quyền hay sai chính
    tả tên, OCR số thừa / thiếu chữ số nên không so tất định được)."""
    block = section(context, "quan_he")
    declared = labeled_value(block, "Quan hệ trên tờ khai")
    if declared:
        account_name, account_id = requester_context(options)
        requester_id = _digits(labeled_value(block, "Số định danh người yêu cầu tờ khai"))
        if len(account_id) == 12 and len(requester_id) == 12:
            return declared if account_id == requester_id else ""
        requester_name = labeled_value(block, "Người yêu cầu tờ khai")
        return declared if account_name and requester_name and _fold(account_name) == _fold(requester_name) else ""
    if any(requester_context(options)) and _fold(labeled_value(block, "Người được ủy quyền là người nộp")) == "co":
        return labeled_value(block, "Quan hệ trên giấy ủy quyền")
    return ""


def _self_subject_values(values: dict, options: dict | None) -> dict:
    """Field của khối người có nội dung thay đổi khi quan hệ là "Bản thân": khóa nào tài khoản gửi thì lấy theo tài
    khoản (form SurveyJS chỉ đọc được họ tên + số định danh của khối người nộp), khóa còn lại theo giấy tờ.

    Lượt trích có thể đọc khối này theo người KHÁC chủ tài khoản → chỉ giữ giá trị đọc từ giấy khi đó đúng là chủ tài
    khoản, không ghép nhân thân hai người vào một khối."""
    account = account_context(options)
    same_person = matches_account(account, values.get("NguoiThayDoi_HoTen"), values.get("NguoiThayDoi_SoDinhDanh"),
                                  values.get("NguoiThayDoi_NgaySinh"))
    if not same_person:
        values = {key: value for key, value in values.items() if not key.startswith("NguoiThayDoi_")}
    out = {**values, **{f"NguoiThayDoi_{key}": account[key]
                        for key in ("NgaySinh", "GioiTinh", "DanToc", "NgayCap", "NoiCap") if account.get(key)}}
    name = str(account.get("HoTen") or "").strip()
    # Tài khoản lưu tên không dấu thì không đè lên tên có dấu đọc từ giấy.
    if name and not (name.isascii() and not str(values.get("NguoiThayDoi_HoTen") or "x").isascii()):
        out["NguoiThayDoi_HoTen"] = name
    number = _digits(account.get("SoDinhDanh"))
    if len(number) == 12:
        out["NguoiThayDoi_SoDinhDanh"] = out["NguoiThayDoi_SoGiayTo"] = number
    residence = account.get("NoiCuTru")
    if isinstance(residence, dict) and residence.get("tinh") and residence.get("xa"):
        out["NguoiThayDoi_NoiCuTru"] = {"quocGia": "Việt Nam", **residence}
    else:
        # Ô nơi cư trú là ô địa chỉ gộp, engine điền không có chế độ "chỉ ghi khi còn trống": địa chỉ đọc từ giấy
        # sẽ đè lên địa chỉ cổng vừa chép từ tài khoản → không trả.
        out.pop("NguoiThayDoi_NoiCuTru", None)
    return out


def _submitter_phone(value, context: str) -> str:
    """Số điện thoại người nộp đọc từ giấy: chỉ khi người nộp có trong hồ sơ và số đúng dạng di động/cố định VN."""
    if _fold(labeled_value(section(context, "nguoi_nop"), "Có trong hồ sơ")) != "co":
        return ""
    digits = _digits(value)
    if digits.startswith("84") and len(digits) in (11, 12):
        digits = "0" + digits[2:]
    return digits if re.fullmatch(r"0\d{9,10}", digits) else ""


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = {f.get("name"): f.get("value") for f in fields or [] if isinstance(f, dict)}
    options = options or {}
    context = str(options.get("_reasoning_context") or "")
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    def add(name: str, value, default: bool = False) -> dict | None:
        if name in seen or value in (None, "", {}, []):
            return None
        field = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": value}
        if default:
            field["default"] = True  # extension tô viền vàng: giá trị không đọc từ giấy tờ
        out.append(field)
        seen.add(name)
        return field

    # Ô SĐT là ô duy nhất người nộp tự điền trong khối người nộp (khối khóa theo tài khoản).
    add("citizenPhone", _submitter_phone(values.get("NguoiNop_SoDienThoai"), context))
    # Khối người nộp cổng đổ theo tài khoản nhưng hay bỏ trống radio nơi cư trú → mặc định "Trong Nước",
    # chỉ ghi khi ô còn trống để không đè lựa chọn có sẵn.
    nyc_residence = add("citizenNycNoicutru", "Trong Nước", default=True)
    if nyc_residence:
        nyc_residence["onlyIfEmpty"] = True

    # Quan hệ phải chốt TRƯỚC: "Bản thân" thì cổng tự đổ khối người có nội dung thay đổi, chọn khác thì cổng
    # dựng lại khối đó — điền nhân thân trước sẽ bị xóa.
    relation, guessed, warning = _relation(values, context, options)
    if warning:
        warnings.append(warning)
    add("citizenQuanhevsngcaichinhhotich1", relation, default=guessed)
    if relation == _OTHER:
        declared = _declared_relation(context, options)
        add("citizenMqhkhac", "" if _fold(declared) in {"khac", "ban than"} else declared)

    # "Bản thân": cổng tự chép khối người có nội dung thay đổi từ khối người nộp. Vẫn trả khối này để đối chiếu được
    # dữ liệu: ô nào tài khoản có giá trị thì lấy theo tài khoản, ô tài khoản không gửi mới theo giấy tờ; các ô của
    # khối chỉ ghi khi còn trống (onlyIfEmpty) nên không đè lên dữ liệu cổng vừa chép.
    self_filing = relation == _SELF
    if self_filing:
        values = _self_subject_values(values, options)
    block_start = len(out)
    name = values.get("NguoiThayDoi_HoTen")
    if not name and not self_filing:
        warnings.append("Không đọc được người có nội dung thay đổi — cán bộ nhập khối này.")
    add("citizenNDKHoTen", upper_person_name(name))
    personal_id = _digits(values.get("NguoiThayDoi_SoDinhDanh"))
    add("citizenNDKSodinhdanh", personal_id if len(personal_id) == 12 else "")
    add("citizenNDK_NgaySinh", values.get("NguoiThayDoi_NgaySinh"))

    issue_date = values.get("NguoiThayDoi_NgayCap")
    card_number = _digits(values.get("NguoiThayDoi_SoGiayTo")) or (personal_id if issue_date else "")
    if card_number:
        # Mặc định cơ quan cấp theo ngày chỉ đúng với thẻ căn cước 12 số; CMND do công an tỉnh cấp.
        issuer = normalize_issuer(values.get("NguoiThayDoi_NoiCap")) or (
            default_issuer(issue_date) if len(card_number) == 12 else "")
        # Chốt lại theo ngày cấp trước khi suy loại giấy tờ: tờ khai in sẵn tên Cục, thẻ cấp từ 01/7/2024 là thẻ căn cước.
        issuer = issuer_by_issue_date(issuer, issue_date)
        # "Bản thân" mà không có ngày cấp: số là của tài khoản, còn loại thẻ / nơi cấp chỉ là suy đoán → không trả.
        known_card = not self_filing or bool(issue_date)
        if known_card:
            add("citizenNDKLoaiGiaytotuythan",
                _id_doc_type_with_number(card_number, values.get("NguoiThayDoi_LoaiGiayTo"), issuer))
        add("citizenNDKSogiaytotuythan", card_number)
        add("citizenNDKNgaycapgiaytotuythan", issue_date)
        if known_card:
            # Ô chữ tự do: tên Cục ghi dạng viết tắt như trên thẻ và trên mẫu tờ khai.
            add("citizenNDKCoquancap", short_issuer(issuer))

    add("citizenNDKLoaicutru", "Thường trú", default=True)
    add("citizenNDKGioitinh", values.get("NguoiThayDoi_GioiTinh"))
    quoc_tich = values.get("NguoiThayDoi_QuocTich")
    add("citizenNDKQuocTich", quoc_tich or "Việt Nam", default=not quoc_tich)
    # Danh mục dân tộc của cổng không có "Khác": nhóm địa phương Cill/K'Ho/Lạch quy về Cơ Ho.
    add("citizenNDKDantoc", co_ho_local_group(values.get("NguoiThayDoi_DanToc")))
    area = _area(values.get("NguoiThayDoi_NoiCuTru"))
    if area:
        # Radio "Trong Nước" phải chọn trước: các ô địa chỉ chỉ hiện sau khi chọn.
        add("citizenNDKNoiCuTru", "Trong Nước")
        area_field = add("citizenNDKNoiCuTru_TrongNuoc", area)
        if area_field:
            area_field["radio"] = "citizenNDKNoiCuTru"
    if self_filing:
        for field in out[block_start:]:
            field["onlyIfEmpty"] = True

    viec = values.get("ViecDangKy") or labeled_value(section(context, "viec_dang_ky"), "Loại việc")
    add("citizenViecDangKy", _option(viec, _VIEC_OPTIONS))
    giay_to = values.get("HoSo_LoaiGiayTo") or labeled_value(
        section(context, "viec_dang_ky"), "Giấy tờ hộ tịch đã đăng ký")
    add("citizenLoainghiepvu", _option(giay_to, _GIAY_TO_OPTIONS))
    add("citizenTTSodangkyhosogoc", values.get("HoSo_So"))
    add("citizenTTQuyensodangkyhosogoc", values.get("HoSo_QuyenSo"))
    add("citizenTTngayDangKyHSGoc", values.get("HoSo_NgayDangKy"))
    add("citizenTTNoidangkyhosogoc", values.get("HoSo_NoiDangKy"))
    # Chỉ dọn khi nội dung dựng từ bản cam đoan (phân vai có dòng "Thông tin cần sửa"); nội dung của tờ khai giữ
    # nguyên để cán bộ thấy cả mục OCR đọc mất chữ khác nhau.
    from_commitment = "thông tin cần sửa" in section(context, "viec_dang_ky").lower()
    noi_dung = values.get("NoiDung")
    add("citizenTTNoidungdk", _drop_no_change(noi_dung) if from_commitment else noi_dung)
    add("citizenLydothaydoi", values.get("LyDo"))
    if options.get(ZERO_COPIES_OPTION) is True:
        add("citizenSoluongbansao", "0", default=True)
    else:
        quantity = _digits(values.get("SoLuongBanSao"))
        add("citizenSoluongbansao", str(int(quantity)) if quantity else "")
    return out, warnings
