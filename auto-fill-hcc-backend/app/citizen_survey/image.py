"""Ảnh toàn bộ phiếu Mẫu 01 đã điền (PNG) — lưu khi người dân gửi phiếu, xuất trên màn "Đánh giá công dân".

Người dùng yêu cầu 03/12/2026: lưu cả hình ảnh form đánh giá sau khi điền xong + nút xuất trên web thống kê.
Máy chủ vẽ lại phiếu từ câu trả lời đã chuẩn hoá (không chụp màn hình extension): không cần nâng extension,
phiếu gửi trước ngày có tính năng cũng xuất được ảnh (vẽ bù từ `citizen_surveys`).

Câu chữ, đáp án, thứ tự lấy hết từ `form.py` (nguồn duy nhất) → ảnh khớp đúng card trợ lý và file Excel.
Ảnh gồm: đơn vị (theo tài khoản), thủ tục, thời điểm gửi, họ tên, độ tuổi, cách sử dụng, bảng 6 dòng mức hài
lòng, câu 7–10 và góp ý — ô đã chọn tích dấu ✓ màu mực. KHÔNG in mã hồ sơ, tên tệp ảnh trong .zip cũng không mang
mã hồ sơ (người dùng yêu cầu 03/12/2026); mã hồ sơ chỉ còn là `_id` của phiếu trong DB.
"""
import io
import logging
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.citizen_survey import form
from app.citizen_survey.excel import unit_label, vn_date

logger = logging.getLogger(__name__)

# Phiên bản cách vẽ — đổi nội dung ảnh thì tăng số: ảnh đã lưu bản cũ không được dùng lại khi xuất mà vẽ lại.
# 2 (03/12/2026): bỏ dòng "Mã hồ sơ" (ảnh bản 1 có in mã hồ sơ).
VERSION = 2

WIDTH = 1240  # khổ A4 ở 150 dpi
_MARGIN = 80
_CONTENT = WIDTH - 2 * _MARGIN

_INK = (24, 24, 24)
_MUTED = (96, 104, 118)
_LINE = (150, 156, 166)
_FILL = (240, 243, 248)
_NA_FILL = (226, 229, 234)
_PEN = (22, 74, 176)  # màu mực của dấu tích và chữ người dân ghi

_FONT_DIRS = (Path("/usr/share/fonts/truetype/msttcorefonts"), Path("C:/Windows/Fonts"),
              Path("/System/Library/Fonts/Supplemental"))
_FONT_FILES = {
    "r": ("times.ttf", "Times New Roman.ttf"),
    "b": ("timesbd.ttf", "Times New Roman Bold.ttf"),
    "i": ("timesi.ttf", "Times New Roman Italic.ttf"),
}
_FALLBACK = (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("C:/Windows/Fonts/arial.ttf"))

_VN_TZ = timezone(timedelta(hours=7))


@lru_cache(maxsize=1)
def _font_paths() -> dict[str, str | None]:
    for folder in _FONT_DIRS:
        found = {k: next((folder / n for n in names if (folder / n).is_file()), None) for k, names in _FONT_FILES.items()}
        if all(found.values()):
            return {k: str(p) for k, p in found.items()}
    fallback = next((str(p) for p in _FALLBACK if p.is_file()), None)
    logger.warning("[phieu-mau01] không thấy Times New Roman, ảnh phiếu dùng font dự phòng %s", fallback)
    return {k: fallback for k in _FONT_FILES}


@lru_cache(maxsize=32)
def _font(style: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = _font_paths()[style]
    if path:
        return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def _wrap(text: str, font, width: float) -> list[str]:
    """Ngắt dòng theo từ; từ dài hơn cả dòng thì cắt theo ký tự. Giữ xuống dòng của người viết."""
    lines: list[str] = []
    for para in str(text or "").replace("\r", "").split("\n"):
        words = para.split()
        if not words:
            lines.append("")
            continue
        line = ""
        for word in words:
            trial = f"{line} {word}" if line else word
            if font.getlength(trial) <= width:
                line = trial
                continue
            if line:
                lines.append(line)
            while font.getlength(word) > width:
                cut = len(word)
                while cut > 1 and font.getlength(word[:cut]) > width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        lines.append(line)
    return lines


class _Canvas:
    """Ghi lệnh vẽ trong lúc dàn trang (biết chiều cao rồi mới tạo ảnh), cuối cùng vẽ một lượt."""

    def __init__(self) -> None:
        self.ops: list = []
        self.y = 0

    def text(self, x: float, y: float, value: str, font, fill=_INK, anchor: str = "la") -> None:
        self.ops.append(lambda d: d.text((x, y), value, font=font, fill=fill, anchor=anchor))

    def rect(self, box, outline=_LINE, fill=None, width: int = 1) -> None:
        self.ops.append(lambda d: d.rectangle(box, outline=outline, fill=fill, width=width))

    def mark(self) -> int:
        return len(self.ops)

    def frame_behind(self, mark: int, box, outline=_LINE, fill=None) -> None:
        """Khung vẽ SAU khi biết chiều cao nội dung nhưng nằm DƯỚI nội dung đó."""
        self.ops.insert(mark, lambda d: d.rectangle(box, outline=outline, fill=fill, width=1))

    def line(self, points, fill=_LINE, width: int = 1) -> None:
        self.ops.append(lambda d: d.line(points, fill=fill, width=width, joint="curve"))

    def checkbox(self, x: float, y: float, checked: bool, size: int = 24) -> None:
        self.rect((x, y, x + size, y + size), outline=_INK, fill=(255, 255, 255), width=2)
        if checked:
            s = size
            self.line([(x + s * 0.18, y + s * 0.52), (x + s * 0.42, y + s * 0.78), (x + s * 0.86, y + s * 0.16)],
                      fill=_PEN, width=max(3, s // 7))

    def render(self, height: int) -> Image.Image:
        image = Image.new("RGB", (WIDTH, height), (255, 255, 255))
        draw = ImageDraw.Draw(image)
        for op in self.ops:
            op(draw)
        return image


def _line_h(font) -> int:
    ascent, descent = font.getmetrics()
    return int((ascent + descent) * 1.22)


def _para(c: _Canvas, x: float, width: float, text: str, font, fill=_INK, gap: int = 0) -> None:
    for line in _wrap(text, font, width):
        c.text(x, c.y, line, font, fill)
        c.y += _line_h(font)
    c.y += gap


def _options(c: _Canvas, x0: float, width: float, options: list[str], picked: set[str], shown: list[str] | None = None) -> None:
    """Các ô chọn nằm nối nhau, hết dòng thì xuống dòng."""
    font = _font("r", 23)
    box, pad, gap = 24, 10, 34
    lh = max(_line_h(font), box + 10)
    x = x0
    for index, opt in enumerate(options):
        label = (shown or [])[index] if shown and index < len(shown) else opt
        item_w = box + pad + font.getlength(label)
        if x > x0 and x + item_w > x0 + width:
            x = x0
            c.y += lh
        checked = opt in picked
        c.checkbox(x, c.y + 2, checked, box)
        c.text(x + box + pad, c.y + box // 2 + 2, label, _font("b", 23) if checked else font,
               _PEN if checked else _INK, anchor="lm")
        x += item_w + gap
    c.y += lh


def _section(c: _Canvas, title: str, hint: str = "") -> None:
    c.y += 18
    bold = _font("b", 25)
    c.text(_MARGIN, c.y, title.upper(), bold)
    if hint:
        c.text(_MARGIN + bold.getlength(title.upper()) + 14, c.y + 3, f"({hint})", _font("i", 21), _MUTED)
    c.y += _line_h(bold) + 6


def _when(doc: dict) -> str:
    at = doc.get("updated_at") or doc.get("created_at")
    if not isinstance(at, datetime):
        return f"ngày {vn_date(doc['ngay'])}" if doc.get("ngay") else ""
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)  # Mongo trả giờ UTC không kèm múi
    return at.astimezone(_VN_TZ).strftime("%H:%M, ngày %d/%m/%Y")


def _rating_table(c: _Canvas, rates: dict) -> None:
    levels = list(form.LEVELS)
    na = set(form.NA_ITEMS)
    cols = levels + ([form.NOT_USED] if na else [])
    stt_w, opt_w = 58, 112
    text_w = _CONTENT - stt_w - opt_w * len(cols)
    head_font, body_font = _font("b", 20), _font("r", 22)
    x_text = _MARGIN + stt_w
    x_opts = [x_text + text_w + i * opt_w for i in range(len(cols))]
    right = _MARGIN + _CONTENT

    head_lines = [_wrap(col, head_font, opt_w - 12) for col in cols]
    head_h = max(len(lines) for lines in head_lines) * _line_h(head_font) + 20
    top = c.y
    c.rect((_MARGIN, top, right, top + head_h), outline=_LINE, fill=_FILL)
    c.text(_MARGIN + stt_w / 2, top + head_h / 2, "STT", head_font, anchor="mm")
    c.text(x_text + 12, top + head_h / 2, "Nội dung", head_font, anchor="lm")
    for x, lines in zip(x_opts, head_lines):
        lh = _line_h(head_font)
        y = top + (head_h - lh * len(lines)) / 2
        for line in lines:
            c.text(x + opt_w / 2, y + lh / 2, line, head_font, anchor="mm")
            y += lh
    c.y = top + head_h

    for index, (key, text) in enumerate(zip(form.item_keys(), form.ITEMS)):
        lines = _wrap(text, body_font, text_w - 24)
        row_h = max(56, len(lines) * _line_h(body_font) + 20)
        y0 = c.y
        value = rates.get(key)
        for col, x in enumerate(x_opts):
            code = col + 1 if col < len(levels) else 0
            usable = col < len(levels) or index in na
            if not usable:
                c.rect((x, y0, x + opt_w, y0 + row_h), outline=_LINE, fill=_NA_FILL)
                continue
            c.checkbox(x + (opt_w - 26) / 2, y0 + (row_h - 26) / 2, value == code, 26)
        c.text(_MARGIN + stt_w / 2, y0 + row_h / 2, str(index + 1), body_font, anchor="mm")
        ty = y0 + (row_h - len(lines) * _line_h(body_font)) / 2
        for line in lines:
            c.text(x_text + 12, ty, line, body_font)
            ty += _line_h(body_font)
        c.line([(_MARGIN, y0 + row_h), (right, y0 + row_h)])
        c.y = y0 + row_h
    # Khung + vạch dọc của cả bảng (vẽ sau ô xám để đường kẻ không bị lấp).
    bottom = c.y
    c.rect((_MARGIN, top, right, bottom), outline=_INK, width=2)
    for x in [x_text, *x_opts]:
        c.line([(x, top), (x, bottom)])


def render_png(doc: dict) -> bytes:
    """Phiếu đã lưu (`citizen_surveys`) → ảnh PNG cả phiếu."""
    answers = doc.get("answers") or {}
    rates = answers.get("r") or {}
    c = _Canvas()
    c.y = 56

    title, _, code = str(form.CARD.get("title") or "").partition(" · ")
    c.text(_MARGIN, c.y, "TRỢ LÝ NHÂN DÂN", _font("b", 20), _MUTED)
    if code:
        c.text(WIDTH - _MARGIN, c.y, code, _font("b", 22), anchor="ra")
    c.y += 46
    big = _font("b", 36)
    c.text(WIDTH / 2, c.y, title.upper(), big, anchor="ma")
    c.y += _line_h(big) + 4
    sub = _font("i", 22)
    for line in _wrap(form.CARD.get("subtitle") or "", sub, _CONTENT):
        c.text(WIDTH / 2, c.y, line, sub, _MUTED, anchor="ma")
        c.y += _line_h(sub)
    c.y += 18

    # Hệ thống tự ghi (không hỏi trên phiếu): đơn vị theo tài khoản, thủ tục, giờ gửi. Không in mã hồ sơ.
    label_font, value_font = _font("b", 22), _font("r", 22)
    unit = str(doc.get("xa") or doc.get("account_name") or doc.get("username") or "—")
    if doc.get("tinh") and str(doc["tinh"]) not in unit:
        unit = f"{unit}, {doc['tinh']}"
    info = [("Đơn vị", unit), ("Thủ tục", str(doc.get("procedure_label") or doc.get("procedure_key") or "—")),
            ("Thời điểm gửi phiếu", _when(doc) or "—")]
    label_w = max(label_font.getlength(f"{k}:") for k, _ in info) + 14
    box_top = c.y
    c.y += 14
    mark = c.mark()
    for key, value in info:
        c.text(_MARGIN + 18, c.y, f"{key}:", label_font, _MUTED)
        _para(c, _MARGIN + 18 + label_w, _CONTENT - 36 - label_w, value, value_font)
    c.y += 10
    c.frame_behind(mark, (_MARGIN, box_top, _MARGIN + _CONTENT, c.y), fill=_FILL)
    c.y += 8

    _section(c, "Thông tin người đánh giá")
    q_font = _font("b", 23)
    for q in form.META:
        label = q["l"] + (f" ({q['hint']})" if q.get("hint") and q.get("type") != "text" else "")
        if q.get("type") == "text":
            value = str(answers.get(q["k"]) or "").strip()
            c.text(_MARGIN, c.y, f"{q['l']}:", q_font)
            x = _MARGIN + q_font.getlength(f"{q['l']}:") + 14
            if value:
                _para(c, x, _MARGIN + _CONTENT - x, value, _font("b", 24), _PEN)
            else:
                c.text(x, c.y, "(không ghi)", _font("i", 22), _MUTED)
                c.y += _line_h(q_font)
            c.y += 8
            continue
        _para(c, _MARGIN, _CONTENT, f"{label}:", q_font, gap=4)
        value = answers.get(q["k"])
        picked = set(value if isinstance(value, list) else [value] if value else [])
        _options(c, _MARGIN + 24, _CONTENT - 24, q["o"], picked, q.get("show"))
        c.y += 8

    _section(c, f"I. {form.CARD.get('rateTitle') or 'Mức độ hài lòng'}", form.CARD.get("rateHint") or "")
    _rating_table(c, rates)

    _section(c, f"II. {form.CARD.get('moreTitle') or 'Ý kiến khác'}")
    for q in form.MORE:
        head = f"{q['n']}. {q['l']}" if q.get("n") else q["l"]
        if q.get("type") == "area":
            _para(c, _MARGIN, _CONTENT, head, q_font, gap=6)
            note = str(answers.get(q["k"]) or "").strip()
            note_font = _font("r", 23)
            top = c.y
            c.y += 12
            mark = c.mark()
            if note:
                _para(c, _MARGIN + 18, _CONTENT - 36, note, note_font, _PEN)
            else:
                c.text(_MARGIN + 18, c.y, "(không có góp ý)", _font("i", 22), _MUTED)
                c.y += _line_h(note_font)
            c.y = max(c.y + 10, top + 90)
            c.frame_behind(mark, (_MARGIN, top, _MARGIN + _CONTENT, c.y))
            c.y += 10
            continue
        _para(c, _MARGIN, _CONTENT, head, q_font, gap=4)
        value = answers.get(q["k"])
        _options(c, _MARGIN + 24, _CONTENT - 24, q["o"], {value} if value else set())
        c.y += 8

    c.y += 22
    c.line([(_MARGIN, c.y), (_MARGIN + _CONTENT, c.y)])
    c.y += 12
    foot = _font("i", 19)
    _para(c, _MARGIN, _CONTENT, "Phiếu điện tử người dân điền trên Trợ lý nhân dân sau khi nộp hồ sơ; hệ thống lưu ảnh "
                                f"phiếu khi người dân bấm \"{form.CARD.get('submitLabel') or 'Gửi đánh giá'}\". "
                                f"{form.CARD.get('privacy') or ''}", foot, _MUTED)
    c.y += 40

    image = c.render(int(c.y))
    # Ảnh chỉ có chữ + vài màu → bảng 32 màu: tệp ~3 lần nhỏ hơn RGB mà chữ vẫn mịn. FASTOCTREE nhanh gấp ~6
    # lần MEDIANCUT — xuất lần đầu phải vẽ bù cả trăm phiếu cũ.
    out = io.BytesIO()
    image.quantize(colors=32, method=Image.Quantize.FASTOCTREE).save(out, "PNG")
    return out.getvalue()


def _ascii(text: str) -> str:
    folded = unicodedata.normalize("NFD", str(text or "").replace("đ", "d").replace("Đ", "D"))
    plain = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-") or "don-vi"


def zip_entry_name(index: int, doc: dict) -> str:
    """Tên ảnh trong tệp .zip: số thứ tự (cũ → mới, không trùng trong một tệp), ngày, đơn vị — không dấu, không họ
    tên người dân, không mã hồ sơ."""
    day = vn_date(doc.get("ngay")).replace("/", "-") or "khong-ngay"
    return f"{index:04d}_{day}_{_ascii(unit_label(doc))}.png"
