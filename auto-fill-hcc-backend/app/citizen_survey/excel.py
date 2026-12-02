"""Hai sheet phiếu Mẫu 01 gắn thêm vào các file Excel báo cáo.

Dùng chung cho: xuất báo cáo của trang quản trị (`app/reports`), xuất Excel bảng thống kê
(`/dashboard/export`) và xuất Excel màn "Đánh giá công dân" (`/dashboard/ratings/export`). Không có phiếu
nào trong phạm vi thì không thêm sheet → báo cáo các tỉnh khác giữ nguyên như cũ.

- "Tổng hợp Mẫu 01": số phiếu theo từng mức của 6 dòng hài lòng, tỷ lệ hài lòng, các câu chọn đáp án và
  bảng theo đơn vị (khi có từ hai đơn vị).
- "Phiếu Mẫu 01": mỗi phiếu một dòng (ngày, họ tên người đánh giá nếu có ghi, đơn vị theo tài khoản, thủ tục vừa
  làm, mọi câu trả lời).
"""
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.citizen_survey import form

SUMMARY_TITLE = "Tổng hợp Mẫu 01"
LIST_TITLE = "Phiếu Mẫu 01"

_BLUE = "1256C7"
_HEADER_FILL = PatternFill("solid", fgColor=_BLUE)
_HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
_TITLE_FONT = Font(bold=True, color=_BLUE, size=15)
_SECTION_FONT = Font(bold=True, color=_BLUE, size=11)
_META_LABEL = Font(bold=True, color="5B6B85", size=10)
_TOTAL_FILL = PatternFill("solid", fgColor="DDEBF7")
_THIN = Side(style="thin", color="D3DCE8")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
_PCT = "0.0%"


def vn_date(value: str) -> str:
    text = str(value or "")
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        return f"{text[8:]}/{text[5:7]}/{text[:4]}"
    return text


def unit_label(doc: dict) -> str:
    return str(doc.get("xa") or doc.get("account_name") or doc.get("username") or "—")


def _cell(ws, row: int, col: int, value, *, align=_LEFT, font=None, fill=None, fmt=None):
    cell = ws.cell(row=row, column=col, value=value)
    cell.alignment = align
    cell.border = _BORDER
    if font is not None:
        cell.font = font
    if fill is not None:
        cell.fill = fill
    if fmt:
        cell.number_format = fmt
    return cell


def _header(ws, row: int, labels: list[str]) -> None:
    for col, label in enumerate(labels, start=1):
        _cell(ws, row, col, label, align=_CENTER, font=_HEADER_FONT, fill=_HEADER_FILL)


def _ratio(part: int, whole: int):
    return (part / whole) if whole else None


def summarize(docs: list[dict]) -> dict:
    """Đếm theo câu — tách riêng để test không cần dựng workbook."""
    keys = form.item_keys()
    items = []
    for index, (key, text) in enumerate(zip(keys, form.ITEMS)):
        counts = {code: 0 for code in range(0, len(form.LEVELS) + 1)}
        for doc in docs:
            value = ((doc.get("answers") or {}).get("r") or {}).get(key)
            if value in counts:
                counts[value] += 1
        answered = sum(counts[c] for c in range(1, len(form.LEVELS) + 1))
        items.append({
            "key": key, "text": text, "na": index in form.NA_ITEMS,
            "counts": counts, "answered": answered,
            "satisfied": counts[1] + counts[2],
        })
    choices = []
    for q in form.META + form.MORE:
        if not q.get("o"):
            continue
        counts = {opt: 0 for opt in q["o"]}
        for doc in docs:
            value = (doc.get("answers") or {}).get(q["k"])
            for picked in (value if isinstance(value, list) else [value]):
                if picked in counts:
                    counts[picked] += 1
        choices.append({"key": q["k"], "label": q["l"], "n": q.get("n"), "multi": bool(q.get("multi")),
                        "counts": counts})
    units: dict[str, dict] = {}
    for doc in docs:
        label = unit_label(doc)
        unit = units.setdefault(label, {"unit": label, "tinh": doc.get("tinh") or "", "count": 0,
                                        "answered": 0, "satisfied": 0})
        unit["count"] += 1
        overall = ((doc.get("answers") or {}).get("r") or {}).get(form.OVERALL_ITEM)
        if overall in (1, 2, 3, 4):
            unit["answered"] += 1
            unit["satisfied"] += 1 if overall in (1, 2) else 0
    return {"total": len(docs), "items": items, "choices": choices,
            "units": sorted(units.values(), key=lambda u: (-u["count"], u["unit"]))}


def _summary_sheet(wb, docs: list[dict], *, scope_label: str, period_label: str) -> None:
    data = summarize(docs)
    ws = wb.create_sheet(SUMMARY_TITLE)
    ws.cell(row=1, column=1, value="TỔNG HỢP PHIẾU ĐÁNH GIÁ MẪU SỐ 01 — NGƯỜI DÂN").font = _TITLE_FONT
    meta = [("Phạm vi", scope_label or "—"), ("Thời gian", period_label or "Tất cả thời gian"),
            ("Số phiếu", data["total"])]
    for offset, (label, value) in enumerate(meta):
        ws.cell(row=2 + offset, column=1, value=label).font = _META_LABEL
        ws.cell(row=2 + offset, column=2, value=value)

    r = 6
    ws.cell(row=r, column=1, value="I. Mức độ hài lòng").font = _SECTION_FONT
    r += 1
    _header(ws, r, ["STT", "Nội dung", *form.LEVELS, form.NOT_USED, "Số phiếu trả lời", "Tỷ lệ hài lòng"])
    for index, item in enumerate(data["items"], start=1):
        r += 1
        _cell(ws, r, 1, index, align=_CENTER)
        _cell(ws, r, 2, item["text"])
        for col, code in enumerate(range(1, len(form.LEVELS) + 1), start=3):
            _cell(ws, r, col, item["counts"][code], align=_CENTER)
        na_col = 3 + len(form.LEVELS)
        _cell(ws, r, na_col, item["counts"][0] if item["na"] else "—", align=_CENTER)
        _cell(ws, r, na_col + 1, item["answered"], align=_CENTER)
        _cell(ws, r, na_col + 2, _ratio(item["satisfied"], item["answered"]), align=_CENTER, fmt=_PCT)
    r += 1
    ws.cell(row=r, column=2, value="Tỷ lệ hài lòng = (Rất hài lòng + Hài lòng) / số phiếu trả lời dòng đó, "
                                   "không tính \"Không sử dụng\".").font = Font(italic=True, size=9, color="5B6B85")

    r += 2
    ws.cell(row=r, column=1, value="II. Thông tin chung và ý kiến khác").font = _SECTION_FONT
    r += 1
    _header(ws, r, ["Câu", "Nội dung", "Đáp án", "Số phiếu", "Tỷ lệ"])
    for choice in data["choices"]:
        label = choice["label"] + (" (chọn được nhiều)" if choice["multi"] else "")
        for opt, count in choice["counts"].items():
            r += 1
            _cell(ws, r, 1, choice["n"] or "", align=_CENTER)
            _cell(ws, r, 2, label)
            _cell(ws, r, 3, opt)
            _cell(ws, r, 4, count, align=_CENTER)
            _cell(ws, r, 5, _ratio(count, data["total"]), align=_CENTER, fmt=_PCT)

    if len(data["units"]) > 1:
        r += 2
        ws.cell(row=r, column=1, value="III. Theo đơn vị").font = _SECTION_FONT
        r += 1
        _header(ws, r, ["STT", "Đơn vị", "Tỉnh", "Số phiếu", "Hài lòng chung"])
        for index, unit in enumerate(data["units"], start=1):
            r += 1
            _cell(ws, r, 1, index, align=_CENTER)
            _cell(ws, r, 2, unit["unit"])
            _cell(ws, r, 3, unit["tinh"])
            _cell(ws, r, 4, unit["count"], align=_CENTER)
            _cell(ws, r, 5, _ratio(unit["satisfied"], unit["answered"]), align=_CENTER, fmt=_PCT)

    widths = [7, 58, 16, 14, 14, 16, 16, 16, 16]
    for col, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col)].width = width


def _list_sheet(wb, docs: list[dict]) -> None:
    ws = wb.create_sheet(LIST_TITLE)
    item_heads = [f"{i}. {text}" for i, text in enumerate(form.ITEMS, start=1)]
    more_heads = [f"{q['n']}. {q['l']}" for q in form.MORE]
    heads = ["STT", "Ngày", "Người đánh giá", "Đơn vị", "Tỉnh", "Tài khoản", "Thủ tục", "Độ tuổi", "Cách sử dụng",
             *item_heads, *more_heads]
    _header(ws, 1, heads)
    ws.row_dimensions[1].height = 75
    for index, doc in enumerate(docs, start=1):
        answers = doc.get("answers") or {}
        rates = answers.get("r") or {}
        row = [
            index, vn_date(doc.get("ngay")), answers.get(form.NAME_KEY) or "", unit_label(doc), doc.get("tinh") or "",
            doc.get("username") or "", doc.get("procedure_label") or "",
            answers.get("do_tuoi") or "", "; ".join(answers.get("cach") or []),
            *[form.level_text(key, rates.get(key)) for key in form.item_keys()],
            *[(answers.get(q["k"]) or "") for q in form.MORE],
        ]
        for col, value in enumerate(row, start=1):
            _cell(ws, index + 1, col, value, align=_CENTER if col in (1, 2) else _LEFT)
    widths = [6, 12, 24, 24, 16, 16, 42, 14, 26] + [16] * len(form.ITEMS) + [18] * (len(form.MORE) - 1) + [48]
    for col, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = "D2"  # giữ STT, Ngày, Người đánh giá khi cuộn ngang


def append_sheets(wb, docs: list[dict], *, scope_label: str = "", period_label: str = "") -> bool:
    """Thêm hai sheet Mẫu 01 vào workbook; không có phiếu thì không thêm gì (trả False)."""
    if not docs:
        return False
    _summary_sheet(wb, docs, scope_label=scope_label, period_label=period_label)
    _list_sheet(wb, docs)
    return True
