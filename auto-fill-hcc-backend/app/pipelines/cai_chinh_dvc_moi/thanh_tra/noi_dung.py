"""Thanh tra NỘI DUNG ĐỀ NGHỊ: nội dung thay đổi, lý do, loại việc đăng ký, tên giấy tờ hộ tịch đã đăng ký.

Cách kiểm riêng: một lượt model đọc lại TỜ KHAI (không có thì BẢN CAM ĐOAN) và viết lại các mục thành câu đủ nghĩa.
Ô chữ tự do thì hai lần viết gần như luôn khác chữ nhau, nên giá trị lượt trích chỉ bị đem ra toà khi MÃ chỉ ra được
lỗi của nó: mục "từ A thành A", lẫn nhãn / câu lý do vào nội dung, giá trị cũ / mới không có trên giấy nào, lý do là
câu cam đoan in sẵn, tên giấy trái dòng tờ khai ghi. Không có tờ khai lẫn bản cam đoan thì không soát:
cán bộ tự ghi các ô này.
"""

import re
import unicodedata
from dataclasses import replace
from datetime import date

from app.pipelines._shared.cccd import mrz_records
from app.pipelines._shared.thanh_tra import engine
from app.pipelines._shared.thanh_tra.ho_so import Case, Field, Finding, Inspector, Unit, alnum, fold, parse_date

from ..process.mapper import _FROM_TO_RE, _GIAY_TO_OPTIONS, _VIEC_OPTIONS, _drop_no_change, _option, verbatim_content
from ..process.reason import _SUBJECT_ANCHOR_RE, section

RULES = """
<nguon>
CHỈ lấy từ TỜ KHAI thay đổi, cải chính (dòng "Đề nghị cơ quan đăng ký việc", "Đã đăng ký ... tại", "Nội dung",
"Lý do"); không có tờ khai thì từ BẢN CAM ĐOAN. Giấy hộ tịch, CCCD, giấy căn cứ chỉ dùng để ĐỐI CHIẾU giá trị cũ /
mới. Không có cả tờ khai lẫn bản cam đoan → mọi mục null.
</nguon>

<noi_dung>
- Gồm các mục thay đổi, nối bằng dấu chấm phẩy. Mỗi mục là một câu đủ nghĩa: "<Cải chính / Thay đổi / Bổ sung>
  <thông tin> của <ai> từ <giá trị cũ> thành <giá trị mới>"; "của <ai>" (người cha, người mẹ, vợ, chồng...) chỉ ghi
  khi tờ khai nêu. Bổ sung thông tin còn trống thì "Bổ sung <thông tin>: <giá trị>".
- Giá trị cũ = giá trị ĐANG GHI trên giấy hộ tịch cần sửa; giá trị mới = giá trị đúng theo tờ khai / giấy căn cứ.
  Giấy cần sửa có trong hồ sơ thì giá trị cũ phải đúng chữ in trên giấy đó; chữ viết tay trên tờ khai OCR đọc lệch
  thì lấy theo chữ in của giấy hộ tịch / giấy căn cứ. Giá trị mới là họ tên một người có giấy in của cơ quan (trích lục
  khai tử, giấy khai sinh, CCCD của chính người đó) → đúng chữ in trên giấy đó. So cả dấu thanh: hai cách viết chỉ
  khác dấu là hai tên khác nhau, chọn đúng cách in. Tín hiệu mã báo tên của A chỉ lệch dấu với chữ in trên giấy, B
  theo chữ in → chọn B. Giá trị mới là ngày / năm sinh của một người có thẻ căn cước trong hồ sơ (cha, mẹ, vợ,
  chồng...) → đúng ngày in trên thẻ của chính người đó: số viết tay trên tờ khai OCR hay đọc lệch.
- Họ tên ở hai bên viết ĐỦ họ, chữ đệm, tên — kể cả khi chỉ sửa một chữ.
- Người khai viết tràn nội dung xuống dòng in sẵn "Lý do" (nhãn đó thường bị gạch, OCR vẫn đọc ra): câu sau nhãn
  có dạng một mục thay đổi ("... của <ai> từ ... thành ...") vẫn là MỘT MỤC của nội dung, giữ lại; câu chỉ ghi "và
  của <ai> từ ... thành ..." thì cùng loại thông tin với mục ngay trước. Lý do thật là dòng "Lý do" nêu vì sao.
- BỎ mục mà giá trị cũ và mới giống hệt nhau; bỏ nhãn "Lý do", câu cam đoan, câu nêu vì sao lạc vào nội dung.
- Khối <doi_chieu_cua_ma> (nếu có) là đối chiếu tất định của mã trên chính các giấy trong hồ sơ: dùng để nhận mục
  viết tràn và gỡ chữ số OCR đọc lệch theo các quy tắc trên.
- Câu trên giấy đã đủ nghĩa thì GIỮ NGUYÊN câu đó, chỉ sửa lỗi OCR ở từ thông thường (vd "nam sinh" → "năm sinh");
  không đặt dấu ngoặc kép.
</noi_dung>

<ly_do>
Câu ngắn nêu VÌ SAO cần sửa theo dòng "Lý do" (vd sai sót khi đăng ký, khai nhầm, không khớp giấy tờ tùy thân).
KHÔNG lấy câu "Tôi cam đoan ..." in sẵn, dòng "Đề nghị cơ quan ...", không chép lại nội dung. Không có tờ khai mà có
bản cam đoan → câu ngắn tóm căn cứ trong bản cam đoan. Dòng "Lý do" trống và không có bản cam đoan → null.
</ly_do>

<viec>
Một trong "Cải chính", "Thay đổi", "Bổ sung", "Xác định lại dân tộc": theo dòng "Đề nghị cơ quan đăng ký việc ..."
của tờ khai khi dòng đó nêu một trong bốn việc; dòng đó trống → theo bản chất nội dung (sai sót → Cải chính; theo
nguyện vọng → Thay đổi; ghi thêm thông tin còn trống → Bổ sung; "Xác định lại dân tộc" CHỈ khi nội dung là dân tộc).
</viec>

<loai_giay>
Một trong "khai sinh", "khai tử", "kết hôn", "giám hộ", "giám sát giám hộ", "nhận cha mẹ con": theo dòng "Đã đăng
ký <loại> tại ..." của tờ khai, hoặc loại của chính giấy hộ tịch cần sửa có trong hồ sơ.
</loai_giay>
"""

# Tài khoản Xuân Hương (cờ noiDungNguyenVan): ô "Nội dung" là nguyên văn dòng "Nội dung" của tờ khai. Luật này đi theo
# thanh tra vào cả toà án, để giá trị thay lượt trích (nếu có) cũng không bị viết gọn lại.
NGUYEN_VAN_RULES = """
<noi_dung_nguyen_van>
Hồ sơ này GHI ĐÈ cách viết nội dung ở <noi_dung>: có tờ khai thì "NoiDung" là NGUYÊN VĂN toàn bộ dòng "Nội dung" của
tờ khai (kể cả phần viết tràn xuống dòng dưới), đủ mọi chữ, đúng thứ tự và cách diễn đạt của người khai. KHÔNG tách
thành các mục, KHÔNG thêm / bớt chữ, KHÔNG thêm dấu chấm phẩy, không tóm tắt. Chỉ được bỏ nhãn "Nội dung:" và số chú
thích in sẵn, sửa lỗi OCR ở từ thông thường, thay đúng tại chỗ họ tên / ngày theo chữ in trên giấy như trên, bỏ nhãn
"Lý do" và câu lý do lạc vào nội dung. Hai cách ghi chỉ khác ở chỗ một bên viết gọn, một bên nguyên văn → chọn bên
nguyên văn. Không có tờ khai → theo <noi_dung>.
</noi_dung_nguyen_van>
"""


def _text_key(value) -> str:
    return alnum(value)


def _spelled(value) -> str:
    """Chữ cái + chữ số GIỮ dấu: "Tạm" / "Tâm" là hai giá trị khác nhau."""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFC", str(value or "")).casefold())


def _viec_key(value) -> str:
    return _option(value, _VIEC_OPTIONS) or alnum(value)


def _giay_key(value) -> str:
    return _option(value, _GIAY_TO_OPTIONS) or alnum(value)


UNITS = (
    Unit("noi_dung", "Nội dung đề nghị thay đổi, cải chính, bổ sung",
         # So GIỮ dấu: hai cách viết tên chỉ khác dấu là hai tên khác nhau (vụ chữ in của tên mới mở được).
         (Field("NoiDung", "các mục thay đổi, mỗi mục một câu đủ nghĩa", "free", canon=_spelled),)),
    Unit("ly_do", "Lý do", (Field("LyDo", "câu ngắn nêu lý do", "free", canon=_text_key),)),
    Unit("viec", "Loại việc đăng ký",
         (Field("ViecDangKy", '"Cải chính" / "Thay đổi" / "Bổ sung" / "Xác định lại dân tộc"', "free",
                canon=_viec_key),)),
    Unit("loai_giay", "Tên giấy tờ hộ tịch đã đăng ký",
         (Field("HoSo_LoaiGiayTo", '"khai sinh" / "khai tử" / "kết hôn" / "giám hộ" / "giám sát giám hộ" / '
                                   '"nhận cha mẹ con"', "free", canon=_giay_key),)),
)

_OWNERS = ("tờ khai thay đổi, cải chính", "bản cam đoan", "giấy hộ tịch", "giấy khác")
_COMMITMENT_RE = re.compile(r"ban cam doan|cam doan")
_BOILERPLATE_RE = re.compile(r"toi cam doan|chiu trach nhiem truoc phap luat|de nghi co quan|noi dung khai tren")
_REASON_LABEL_RE = re.compile(r"\bly do\b")
_REGISTERED_LINE_RE = re.compile(r"đã\s*(?:được\s*)?đăng\s*ký(.*)", re.IGNORECASE)


def _has_source(case: Case) -> bool:
    """Hồ sơ có tờ khai (khối "cho người có tên dưới đây") hoặc bản cam đoan."""
    text = "\n".join(str(document.get("text") or "") for document in case.documents)
    return bool(_SUBJECT_ANCHOR_RE.search(text)) or bool(_COMMITMENT_RE.search(fold(text)))


def _items(text) -> list[tuple[str, str]]:
    out = []
    for part in str(text or "").split(";"):
        match = _FROM_TO_RE.search(part.strip().rstrip("."))
        if match:
            out.append((match.group(1), match.group(2)))
    return out


def _word_key(word: str) -> str:
    """Khóa một từ: bỏ dấu, bỏ dấu câu; số bỏ chữ số 0 đứng đầu ("03" / "3")."""
    key = re.sub(r"[^0-9a-z]+", "", fold(word))
    return key.lstrip("0") or key if key.isdigit() else key


def _off_paper(text, case: Case) -> list[str]:
    """Giá trị cũ / mới của các mục "từ … thành …" có SỐ hoặc TÊN RIÊNG (chữ viết hoa đầu) không xuất hiện trên giấy
    nào của hồ sơ. Chữ thường người viết tự thêm ("tuổi", "tương đương") không xét."""
    paper = " ".join(str(document.get("text") or "") for document in case.documents)
    words = {_word_key(word) for word in re.split(r"[\s/.,;:()\-]+", paper)}
    out = []
    for value in (value for item in _items(text) for value in item):
        tokens = [token for token in re.split(r"[\s/.,;:()\-]+", value)
                  if token and (any(ch.isdigit() for ch in token) or token[0].isupper())]
        if any(_word_key(token) and _word_key(token) not in words for token in tokens):
            out.append(value)
    return out


def _line_value(case: Case, pattern: re.Pattern) -> str:
    for document in case.documents:
        for line in str(document.get("text") or "").splitlines():
            match = pattern.search(line)
            if match and match.group(1).strip(" .:…()0123456789"):
                return match.group(1)
    return ""


_DATE_RE = re.compile(r"(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4})")


_REASON_LABEL_RAW_RE = re.compile(r"(?i)\bl[ýy]\s*do\b")


def _overflow_lines(case: Case) -> list[tuple[str, str]]:
    """(phần chữ sau nhãn, khóa giá trị mới) của các mục "từ … thành …" mà người khai viết sau nhãn "Lý do" trên giấy.
    Chỉ khi cùng giấy còn một dòng "Lý do" KHÁC không mang mục thay đổi (lý do thật): một dòng "Lý do" duy nhất có
    "từ … sang …" thường chính là câu lý do."""
    out = []
    for document in case.documents:
        items, plain = [], 0
        for line in str(document.get("text") or "").splitlines():
            label = _REASON_LABEL_RAW_RE.search(line)
            if not label:
                continue
            rest = line[label.end():].strip(" ():").rstrip(".")
            match = _FROM_TO_RE.search(rest)
            if match and alnum(match.group(2)):
                items.append((rest, alnum(match.group(2))))
            elif alnum(rest):
                plain += 1
        if plain:
            out += items
    return out


def _dropped_overflow(ours, theirs, case: Case) -> str:
    """Mục người khai viết tràn xuống dòng "Lý do" mà B có, A bỏ (A coi cả dòng là lý do)."""
    for _, value in _overflow_lines(case):
        if any(alnum(new) == value for _, new in _items(theirs)) and not any(
                alnum(new) == value for _, new in _items(ours)):
            return value
    return ""


def _card_births(case: Case) -> set[tuple[int, int, int]]:
    """(yy, mm, dd) ngày sinh in ở vùng máy đọc (MRZ) các thẻ căn cước trong hồ sơ."""
    return {record["birth"] for document in case.documents for record in mrz_records(document.get("text"))
            if record.get("birth")}


def _dates(text) -> list[date]:
    return [day for d, m, y in _DATE_RE.findall(str(text or "")) if (day := parse_date(f"{d}/{m}/{y}"))]


def _card_days(case: Case) -> list[tuple[date, str]]:
    """(ngày sinh đủ 4 chữ số năm, họ tên không dấu) của các thẻ căn cước: ngày in trên thẻ khớp vùng MRZ của chính thẻ đó."""
    out = []
    for document in case.documents:
        text = str(document.get("text") or "")
        printed = _dates(text)
        for record in mrz_records(text):
            day = next((d for d in printed if (d.year % 100, d.month, d.day) == record.get("birth")), None)
            if day:
                out.append((day, str(record.get("name") or "").upper()))
    return out


def _card_year_fix(text, case: Case) -> tuple[str, str, int, str] | None:
    """Mục ngày / năm sinh có ngày mới viết tay không khớp thẻ căn cước nào, mà ĐÚNG MỘT thẻ của một người có tên trong
    khối phân vai in cùng ngày, tháng khác năm → năm theo thẻ (OCR đọc lệch chữ số viết tay). Trả (nội dung đã sửa,
    dòng in ngày sinh trên thẻ, số tài liệu, ghi chú)."""
    cards = []
    for index, document in enumerate(case.documents, start=1):
        doc_text = str(document.get("text") or "")
        lines = doc_text.splitlines()
        for record in mrz_records(doc_text):
            name = str(record.get("name") or "")
            for line in lines:
                day = next((d for d in _dates(line) if (d.year % 100, d.month, d.day) == record.get("birth")), None)
                if day and name and name in fold(case.context):
                    cards.append((day, line.strip(), index))
                    break
    out = str(text or "")
    for part in out.split(";"):
        item = part.strip().rstrip(".")
        match = _FROM_TO_RE.search(item)
        # Chỉ mục sửa ngày / năm sinh ("<việc> năm sinh của <ai> từ … thành …").
        if not match or "sinh" not in fold(item[:match.start()]).split():
            continue
        for found in _DATE_RE.finditer(match.group(2)):
            day = parse_date("/".join(found.groups()))
            if not day or any(card == day for card, _, _ in cards):
                continue
            near = [card for card in cards if (card[0].month, card[0].day) == (day.month, day.day)]
            if len(near) != 1:
                continue
            card, line, index = near[0]
            fixed_part = part.replace(found.group(0), found.group(0)[:-4] + str(card.year), 1)
            return (out.replace(part, fixed_part, 1), line, index,
                    f'ngày "{found.group(0)}" của mục ngày / năm sinh không khớp thẻ căn cước nào; thẻ của một người trong '
                    f'hồ sơ in cùng ngày, tháng, năm {card.year} (khớp vùng máy đọc MRZ của thẻ)')
    return None


def _code_notes(case: Case) -> str:
    """Đối chiếu của mã đưa cho lượt đọc của thanh tra (chỉ nêu sự thật trên giấy, không nêu kết quả lượt trích): mục
    viết tràn sau nhãn "Lý do", ngày viết tay trong nội dung lệch năm với ngày sinh in trên thẻ căn cước."""
    notes = [f'- Phần "{rest}" viết sau nhãn in sẵn "Lý do" có dạng một mục thay đổi ("… từ … thành …") → đó là MỘT '
             f'MỤC RIÊNG của nội dung, "NoiDung" phải có thêm mục này (thông tin cần sửa không ghi lại thì cùng loại với '
             f'mục ngay trước), không phải lý do.'
             for rest, _ in _overflow_lines(case)]
    cards = _card_days(case)
    # Chỉ ngày ở dòng mục sửa ngày / năm sinh ("… năm sinh của <ai> từ … thành <ngày>").
    written = [day for document in case.documents for line in str(document.get("text") or "").splitlines()
               if (match := _FROM_TO_RE.search(line)) and "sinh" in fold(line[:match.start()]).split()
               for day in _dates(match.group(2))]
    for day in dict.fromkeys(written):
        if any(card == day for card, _ in cards):
            continue
        for card, name in cards:
            if (card.month, card.day) == (day.month, day.day) and card.year != day.year:
                notes.append(f'- Ngày "{day.strftime("%d/%m/%Y")}" ở dòng nội dung viết tay không khớp ngày sinh trên '
                             f'thẻ căn cước nào; thẻ căn cước của {name or "một người trong hồ sơ"} in ngày sinh '
                             f'{card.strftime("%d/%m/%Y")} (cùng ngày, tháng) → mục đó là ngày / năm sinh của chính '
                             f'người này thì giá trị mới theo ngày in trên thẻ.')
    return "\n".join(notes)


def _card_date_fix(ours, theirs, case: Case) -> str:
    """Ngày mới của A lệch NĂM (cùng ngày, tháng) với ngày sinh in ở vùng MRZ của một thẻ trong hồ sơ, B ghi đúng ngày
    trên thẻ đó, còn ngày của A không khớp thẻ nào: chữ số viết tay của A bị OCR đọc lệch."""
    cards = _card_births(case)
    if not cards:
        return ""
    key = lambda day: (day.year % 100, day.month, day.day)  # noqa: E731
    theirs_days = [day for _, new in _items(theirs) for day in _dates(new) if key(day) in cards]
    for day in (day for _, new in _items(ours) for day in _dates(new)):
        if key(day) in cards:
            continue
        if any((other.month, other.day) == (day.month, day.day) and other.year != day.year for other in theirs_days):
            return day.strftime("%d/%m/%Y")
    return ""


def faults(unit: Unit, ours, theirs, case: Case) -> list[str]:
    """Lỗi của giá trị lượt trích (A) mà MÃ chỉ ra được, so với giá trị thanh tra (B)."""
    out = []
    if unit.key == "noi_dung":
        same = [old for old, new in _items(ours) if _spelled(old) and _spelled(old) == _spelled(new)]
        if same and not any(_spelled(old) == _spelled(new) for old, new in _items(theirs)):
            out.append(f'A có mục giá trị cũ và mới giống hệt nhau ("{same[0][:40]}")')
        if _REASON_LABEL_RE.search(fold(ours)) and not _REASON_LABEL_RE.search(fold(theirs)):
            out.append("A lẫn nhãn / phần lý do vào nội dung")
        missing = _off_paper(ours, case)
        if missing and not _off_paper(theirs, case):
            out.append(f'giá trị "{missing[0][:40]}" của A không có trên giấy nào, mọi giá trị của B đều có')
        if _dropped_overflow(ours, theirs, case):
            out.append('A bỏ mục người khai viết tràn xuống dòng in sẵn "Lý do" ("… từ … thành …"), B giữ mục đó')
        wrong = _card_date_fix(ours, theirs, case)
        if wrong:
            out.append(f'ngày "{wrong}" của A lệch năm với ngày sinh in ở vùng máy đọc (MRZ) thẻ căn cước trong hồ sơ, '
                       f'B ghi đúng ngày trên thẻ')
    elif unit.key == "ly_do":
        if _BOILERPLATE_RE.search(fold(ours)) and not _BOILERPLATE_RE.search(fold(theirs)):
            out.append("A là câu cam đoan / dòng đề nghị in sẵn, không phải lý do")
    elif unit.key == "loai_giay":
        # Loại việc không soát theo dòng (4): cán bộ hay chốt theo bản chất nội dung dù dòng đó ghi việc khác.
        line = _line_value(case, _REGISTERED_LINE_RE)
        want = _option(line, _GIAY_TO_OPTIONS)
        if want and _option(theirs, _GIAY_TO_OPTIONS) == want and _option(ours, _GIAY_TO_OPTIONS) != want:
            out.append(f'dòng tờ khai "{line.strip()[:60]}" ghi đúng giá trị của B, không phải của A')
    return out


def _printed_names(case: Case) -> list[tuple[str, str, int]]:
    """(cụm chữ IN HOA ≥2 tiếng, dòng, số tài liệu): họ tên in máy trên giấy hộ tịch / giấy căn cứ."""
    out = []
    for index, document in enumerate(case.documents, start=1):
        for line in str(document.get("text") or "").splitlines():
            run: list[str] = []
            for word in re.split(r"[\s,.:;()\-]+", unicodedata.normalize("NFC", line)) + [""]:
                if word.isalpha() and word.isupper():
                    run.append(word)
                    continue
                if len(run) >= 2:
                    out.append((" ".join(run), line.strip(), index))
                run = []
    return out


def _printed_hit(value: str, printed: list[tuple[str, str, int]]) -> tuple[str, str, int] | None:
    """Cách viết in hoa DUY NHẤT trên giấy trùng ``value`` khi bỏ dấu mà khác dấu; None khi chính ``value`` có bản in,
    không có hoặc có nhiều cách viết in."""
    words = value.split()
    if len(words) < 2 or not all(word[:1].isupper() for word in words):
        return None
    hits = {}
    for run, line, index in printed:
        parts = run.split()
        for start in range(len(parts) - len(words) + 1):
            window = " ".join(parts[start:start + len(words)])
            if fold(window) == fold(value):
                hits.setdefault(window, (line, index))
    if len(hits) != 1 or unicodedata.normalize("NFC", value).upper() in hits:
        return None
    window, (line, index) = next(iter(hits.items()))
    return (window if value.isupper() else " ".join(word.capitalize() for word in window.split())), line, index


def _shared_kept(old: str, new: str, old_fixed: str, new_fixed: str) -> bool:
    """Tiếng hai bên cùng ghi (trùng khi bỏ dấu, trùng cả dấu) phải vẫn trùng sau khi thay."""
    before = {fold(w): w for w in old.split()}
    after_old = {fold(w): w for w in old_fixed.split()}
    after_new = {fold(w): w for w in new_fixed.split()}
    return all(after_old.get(key) == after_new.get(key)
               for key, word in before.items() if word in new.split())


def _printed_spelling(text, case: Case) -> tuple[str, str, int, list[str]] | None:
    """Họ tên trong mục "từ … thành …" (chữ viết tay trên tờ khai / cam đoan) chỉ lệch DẤU với đúng MỘT cách viết in hoa
    trên giấy, còn chính nó không có bản in nào → thay bằng chữ in. Mục mà việc sửa chính là đổi dấu (hai bên trùng khi
    bỏ dấu) không đụng; thay làm lệch tiếng chung của hai bên thì bỏ. Trả (nội dung đã thay, dòng in, tài liệu, ghi chú)."""
    printed = _printed_names(case)
    out, quote, doc, notes = str(text or ""), "", 0, []
    for old, new in _items(text):
        if fold(old) == fold(new):
            continue
        hit_old, hit_new = _printed_hit(old, printed), _printed_hit(new, printed)
        old_fixed = hit_old[0] if hit_old else old
        new_fixed = hit_new[0] if hit_new else new
        if not (hit_old or hit_new) or not _shared_kept(old, new, old_fixed, new_fixed):
            continue
        for value, hit in ((old, hit_old), (new, hit_new)):
            if hit:
                out = out.replace(value, hit[0], 1)
                quote, doc = quote or hit[1], doc or hit[2]
                notes.append(f'"{value}" chỉ lệch dấu với chữ in "{hit[0]}" trên giấy, cách viết của A không có bản in nào')
    return (out, quote, doc, notes) if notes else None


async def find(inspector: Inspector, case: Case, title: str) -> list[Finding]:
    if not _has_source(case):
        return []
    if verbatim_content(case.options):
        inspector = replace(inspector, rules=f"{inspector.rules}{NGUYEN_VAN_RULES}")
    # Nội dung dựng từ bản cam đoan thì mapper đã bỏ mục "từ A thành A" trước khi điền: xét lỗi trên đúng giá trị form
    # sẽ hiện, không trên bản thô của lượt trích.
    from_commitment = "thông tin cần sửa" in section(case.context, "viec_dang_ky").lower()
    notes = _code_notes(case)
    # Đối chiếu của mã đặt cuối phần nghiệp vụ (sát câu hỏi), không đặt cạnh khối phân vai đứng trước OCR dài.
    reader = replace(inspector, rules=f"{inspector.rules}\n<doi_chieu_cua_ma>\n{notes}\n</doi_chieu_cua_ma>") \
        if notes else inspector
    out = []
    for finding in await engine.llm_findings(reader, case, title):
        spec = finding.unit.fields[0]
        ours = case.values.get(spec.name)
        if spec.name == "NoiDung" and from_commitment:
            ours = _drop_no_change(ours)
        reasons = faults(finding.unit, ours, finding.values.get(spec.name), case)
        out.append(Finding(inspector, finding.unit, finding.values, finding.quote, finding.doc, finding.note,
                           finding.owner, backed=bool(reasons), evidence=tuple(reasons)))
    # Hai lượt model cùng chép tên theo chữ viết tay / cam đoan dù giấy hộ tịch in rõ: mã thay theo chữ in.
    ours = case.values.get("NoiDung")
    printed = None if any(f.unit.key == "noi_dung" and f.backed for f in out) else _printed_spelling(ours, case)
    if printed:
        fixed, quote, doc, notes = printed
        out = [f for f in out if f.unit.key != "noi_dung"]
        out.append(Finding(inspector, UNITS[0], {"NoiDung": fixed}, quote, doc, "họ tên in trên giấy hộ tịch / giấy căn cứ",
                           _OWNERS[0], backed=True, evidence=tuple(notes)))
    # Năm sinh viết tay OCR đọc lệch mà lượt model chưa sửa: mã sửa trên giá trị sẽ ra toà (B có căn cứ, không thì A).
    base = next((f for f in out if f.unit.key == "noi_dung" and f.backed), None)
    year = _card_year_fix(base.values.get("NoiDung") if base else ours, case)
    if year:
        fixed, quote, doc, note = year
        out = [f for f in out if f.unit.key != "noi_dung"]
        out.append(Finding(inspector, UNITS[0], {"NoiDung": fixed}, quote, doc, "ngày sinh in trên thẻ căn cước",
                           _OWNERS[0], backed=True, evidence=(*(base.evidence if base else ()), note)))
    return out


INSPECTOR = Inspector("noi_dung", "NỘI DUNG ĐỀ NGHỊ (nội dung, lý do, loại việc, tên giấy tờ)", UNITS, RULES,
                      owners=_OWNERS, accepted=_OWNERS[:2], find=find)
