"""Dựng VĂN BẢN ỦY QUYỀN lĩnh lương hưu, trợ cấp BHXH vào tài khoản (Mẫu 13-HSB) ra .docx và .pdf.

Cùng cách làm với giấy ủy quyền (render.py): mẫu dựng một lần thành danh sách khối, hai bộ xuất đọc
chung, nên bản in và bản Word không lệch chữ nhau. Ô trống in dòng chấm để viết tay. Mẫu gốc mỗi bên
MỘT người. Cột "Chứng thực chữ ký của người ủy quyền" để trống cho nơi chứng thực ghi.
Mẫu gốc: "Mau 13-HSB uỷ quyền lĩnh lương vào tài khoản.docx" (người dùng gửi 03/12/2026, dùng cho
tài khoản Bắc Ninh).
"""
import io
from dataclasses import dataclass, field

import fitz
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from app.channels.handfree.authorization_letter.render import FONT, Seg, _esc, _run, _v, pdf_with_sign


@dataclass
class Nguoi:
    hoTen: str = ""
    ngaySinh: str = ""
    soDinhDanh: str = ""
    ngayCap: str = ""
    noiCap: str = ""
    noiCuTru: str = ""
    soDienThoai: str = ""


@dataclass
class SalaryLetter:
    nguoiUyQuyen: Nguoi = field(default_factory=Nguoi)
    nguoiDuocUyQuyen: Nguoi = field(default_factory=Nguoi)
    maSoBhxh: str = ""
    loaiCheDo: str = ""
    noiDung: str = ""        # in sau "Uỷ quyền nhận tiền", vd "lương hưu hằng tháng"
    soTaiKhoan: str = ""
    chuTaiKhoan: str = ""
    nganHang: str = ""
    tuNgay: str = ""         # dd/mm/yyyy
    denNgay: str = ""
    diaDanh: str = ""        # "<địa danh>, ngày … tháng … năm …" trên chỗ ký của hai bên
    ngayKy: str = ""         # dd/mm/yyyy


_BLANK_DATE = "........../........../............."


def _date(value: str) -> Seg:
    value = (value or "").strip()
    return (value, True) if value else (_BLANK_DATE, False)


def _id_lines(p: Nguoi) -> list[tuple[str, object]]:
    # Mẫu gốc tách "do …" (nơi cấp) và "cấp ngày …" thành hai dòng chấm; giữ đúng thứ tự dòng.
    return [
        ("p", [("Số căn cước công dân/số hộ chiếu: ", False), _v(p.soDinhDanh, 60)]),
        ("p", [("do ", False), _v(p.noiCap, 110)]),
        ("p", [("cấp ngày ", False), _date(p.ngayCap)]),
        ("p", [("Nơi cư trú (1): ", False), _v(p.noiCuTru, 91)]),
    ]


def _place_date(dia_danh: str, ngay: str) -> str:
    parts = (ngay or "").strip().split("/")
    day, month, year = parts if len(parts) == 3 and all(parts) else ("...", "...", "....")
    return f"{(dia_danh or '').strip() or '......'}, ngày {day} tháng {month} năm {year}"


def _sign_columns(d: SalaryLetter) -> list[dict]:
    ky = _place_date(d.diaDanh, d.ngayKy)
    return [
        # Nơi chứng thực tự ghi ngày và đóng dấu → luôn để trống.
        {"date": "......, ngày ... tháng ... năm ....", "role": ["Chứng thực chữ ký", "của người ủy quyền (4)"],
         "hint": "(Ký, ghi rõ họ tên và đóng dấu)", "name": ""},
        {"date": ky, "role": ["Người ủy quyền"], "hint": "(Ký, ghi rõ họ tên)",
         "name": d.nguoiUyQuyen.hoTen.strip()},
        {"date": ky, "role": ["Người được ủy quyền"], "hint": "(Ký, ghi rõ họ tên)",
         "name": d.nguoiDuocUyQuyen.hoTen.strip()},
    ]


def _blocks(d: SalaryLetter) -> list[tuple[str, object]]:
    a, b = d.nguoiUyQuyen, d.nguoiDuocUyQuyen
    return [
        ("nation", "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM"),
        ("motto", "Độc lập - Tự do - Hạnh phúc"),
        ("title", "VĂN BẢN ỦY QUYỀN"),
        ("sec", "I. Người ủy quyền:"),
        ("p", [("Họ và tên: ", False), _v(a.hoTen, 44), (" sinh ngày ", False), _date(a.ngaySinh)]),
        ("p", [("Mã số BHXH: ", False), _v(d.maSoBhxh, 95)]),
        ("p", [("Loại chế độ được hưởng: ", False), _v(d.loaiCheDo, 74)]),
        ("p", [("Số điện thoại liên hệ: ", False), _v(a.soDienThoai, 82)]),
        *_id_lines(a),
        ("sec", "II. Người được ủy quyền:"),
        ("p", [("Họ và tên: ", False), _v(b.hoTen, 44), (" sinh ngày ", False), _date(b.ngaySinh)]),
        *_id_lines(b),
        ("p", [("Số điện thoại: ", False), _v(b.soDienThoai, 92)]),
        ("sec", "III. Nội dung ủy quyền (2):"),
        ("p", [("Uỷ quyền nhận tiền ", False), _v(d.noiDung, 83)]),
        ("p", [("vào tài khoản số: ", False), _v(d.soTaiKhoan, 27), (" tên chủ tài khoản ", False),
               _v(d.chuTaiKhoan, 30)]),
        ("p", [("Mở tại ngân hàng: ", False), _v(d.nganHang, 85)]),
        ("p", [("IV. Thời hạn ủy quyền: ", True), ("(3) Từ ngày ", False), _date(d.tuNgay),
               (" đến ngày ", False), _date(d.denNgay)]),
        ("p_ind", [("Chúng tôi cam kết chấp hành đúng nội dung ủy quyền như đã nêu ở trên.", False)]),
        ("p_ind", [("Mọi tranh chấp phát sinh giữa bên uỷ quyền và bên được uỷ quyền sẽ do hai bên tự giải "
                    "quyết.", False)]),
        ("p_ind", [("Tôi xin chịu trách nhiệm trước pháp luật và hoàn trả lại tiền nếu không thực hiện đúng "
                    "cam kết./.", False)]),
        ("sign", _sign_columns(d)),
    ]


# ── DOCX ──

_BODY_PT = 14       # mẫu gốc chữ 14
_SIGN_PT = 12


def _no_borders(table) -> None:
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    table._tbl.tblPr.append(borders)


def to_docx(d: SalaryLetter) -> bytes:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.top_margin = sec.bottom_margin = Cm(1.5)
    sec.left_margin, sec.right_margin = Cm(2.5), Cm(1.5)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = FONT, Pt(_BODY_PT)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    # Dòng gần đơn, không cách sau đoạn: mẫu gốc chữ 14 vừa một trang cùng chỗ ký.
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(0)

    for kind, value in _blocks(d):
        if kind == "sign":
            doc.add_paragraph().paragraph_format.space_after = Pt(6)
            table = doc.add_table(rows=1, cols=3)
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            _no_borders(table)
            # Hàng chữ ký không tách đôi qua trang (tên người ký rơi sang trang sau).
            tr_pr = table.rows[0]._tr.get_or_add_trPr()
            tr_pr.append(OxmlElement("w:cantSplit"))
            for cell, col in zip(table.rows[0].cells, value):
                cell.width = Cm(5.9)
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                _run(p, col["date"], italic=True, size=_SIGN_PT)
                for line in col["role"]:
                    pr = cell.add_paragraph()
                    pr.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    _run(pr, line, bold=True, size=_SIGN_PT + 1)
                ph = cell.add_paragraph()
                ph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                _run(ph, col["hint"], italic=True, size=_SIGN_PT)
                if col["name"]:
                    # Khoảng trống ký tươi, tên in ngay dưới chỗ ký.
                    for _ in range(3):
                        cell.add_paragraph()
                    pn = cell.add_paragraph()
                    pn.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    _run(pn, col["name"], bold=True, size=_SIGN_PT + 1)
                for par in cell.paragraphs:
                    par.paragraph_format.space_after = Pt(0)
            continue
        par = doc.add_paragraph()
        if kind in ("nation", "motto", "title"):
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _run(par, value, bold=True, size={"title": 15, "motto": 13}.get(kind, 13))
            if kind in ("motto", "title"):
                par.paragraph_format.space_after = Pt(14)
        elif kind == "sec":
            par.paragraph_format.space_before = Pt(3)
            _run(par, value, bold=True, size=_BODY_PT)
        else:
            par.alignment = WD_ALIGN_PARAGRAPH.LEFT
            if kind == "p_ind":
                par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                par.paragraph_format.first_line_indent = Cm(1)
            for text, bold in value:
                _run(par, text, bold=bold, size=_BODY_PT)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ── PDF ──

_PAGE = fitz.paper_rect("a4")
# Khớp bản Word: lề trái 2,5 cm, phải 1,5 cm, trên/dưới 1,5 cm.
_WHERE = fitz.Rect(_PAGE.x0 + 71, _PAGE.y0 + 43, _PAGE.x1 - 43, _PAGE.y1 - 43)
# Ba cột ký rộng ra sát lề như hộp chữ ký của mẫu gốc, để dòng "…, ngày … tháng … năm …" đủ một dòng.
_SIGN_WHERE = fitz.Rect(_PAGE.x0 + 34, _WHERE.y0, _PAGE.x1 - 28, _WHERE.y1)
_FONT_SIZES = (14, 13, 12.5)   # thử giảm nhẹ để vừa một trang cùng chỗ ký


def _style(size: float) -> str:
    return f"font-family:serif;font-size:{size}pt;line-height:1.3"


def _html_doc(d: SalaryLetter, size: float) -> str:
    out = []
    for kind, value in _blocks(d):
        if kind == "nation":
            out.append(f'<p style="text-align:center;font-weight:bold;font-size:{size - 1}pt;margin:0">'
                       f'{_esc(value)}</p>')
        elif kind == "motto":
            out.append(f'<p style="text-align:center;font-weight:bold;font-size:{size - 1}pt;margin:0 0 12pt">'
                       f'<u>{_esc(value)}</u></p>')
        elif kind == "title":
            out.append(f'<p style="text-align:center;font-weight:bold;font-size:{size + 1}pt;margin:0 0 12pt">'
                       f'{_esc(value)}</p>')
        elif kind == "sec":
            out.append(f'<p style="font-weight:bold;margin:3pt 0 1pt">{_esc(value)}</p>')
        elif kind == "sign":
            continue  # đặt riêng ở to_pdf (bảng trong Story giáp đáy trang bị cắt mất hàng)
        else:
            segs = "".join(f"<b>{_esc(t)}</b>" if bold else _esc(t) for t, bold in value)
            # Dòng điền căn trái: dòng chấm dài xuống hàng thì không bị giãn chữ như căn đều.
            style = "margin:1pt 0;" + ("text-align:justify;text-indent:28pt" if kind == "p_ind" else "text-align:left")
            out.append(f'<p style="{style}">{segs}</p>')
    return f'<div style="{_style(size)}">{"".join(out)}</div>'


def _sign_html(d: SalaryLetter, size: float) -> str:
    sign_size = 12
    cells = []
    for col in next(v for k, v in _blocks(d) if k == "sign"):
        role = "<br>".join(f"<b>{_esc(line)}</b>" for line in col["role"])
        name = f'{"<br>" * 4}<b>{_esc(col["name"])}</b>' if col["name"] else ""
        cells.append(f'<td style="width:33%;text-align:center;vertical-align:top">'
                     f'<i style="font-size:{sign_size - 1}pt">{_esc(col["date"])}</i><br>{role}<br>'
                     f'<i>{_esc(col["hint"])}</i>{name}</td>')
    return (f'<div style="{_style(sign_size)}"><table style="width:100%"><tr>{"".join(cells)}</tr></table></div>')


def _pdf_at(d: SalaryLetter, size: float) -> fitz.Document:
    return pdf_with_sign(_html_doc(d, size), _sign_html(d, size), where=_WHERE, sign_where=_SIGN_WHERE)


def to_pdf(d: SalaryLetter) -> bytes:
    doc = None
    for size in _FONT_SIZES:
        doc = _pdf_at(d, size)
        if len(doc) == 1:
            break
    if len(doc) > 1:
        doc = _pdf_at(d, _FONT_SIZES[0])  # nhiều trang thì in cỡ chuẩn
    return doc.tobytes(garbage=3, deflate=True)
