"""Xuất Excel cho BẢNG THỐNG KÊ (module riêng, độc lập với báo cáo Excel của trang quản trị).

Dựng workbook từ CHÍNH dữ liệu đã gộp Auto Fill + Handfree của /summary (không truy cập DB ở đây
để dễ kiểm thử). Bố cục bám mockup dashboard: 3 sheet thống kê — Tổng quan / Theo đơn vị / Theo
thủ tục — màu xanh #1256C7, gọn và dễ đọc. Chưa gồm thời lượng xử lý.
"""
import io
from datetime import datetime, timezone

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.citizen_survey import excel as survey_excel
from app.dashboard.categories import CATEGORIES
from app.users.roles import BCA_GROUP

_VN_TZ = timezone.utc  # nhãn giờ để dạng UTC+7 khi hiển thị
_CATEGORY_LABELS = {c["id"]: c["label"] for c in CATEGORIES}
_BLUE = "1256C7"
_BLUE_LIGHT = "EAF1FD"
_TOTAL_FILL = PatternFill("solid", fgColor="DDEBF7")
_HEADER_FILL = PatternFill("solid", fgColor=_BLUE)
_HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
_TITLE_FONT = Font(bold=True, color=_BLUE, size=15)
_META_LABEL = Font(bold=True, color="5B6B85", size=10)
_META_VALUE = Font(size=10, color="0F1B33")
_SECTION_FONT = Font(bold=True, color=_BLUE, size=11)
_BOLD = Font(bold=True)
_THIN = Side(style="thin", color="D3DCE8")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
_RIGHT = Alignment(horizontal="right", vertical="center")
_NUMFMT = "#,##0"


def _cap(xa: str | None) -> str:
    text = (xa or "").strip().lower()
    if text.startswith("phường") or text.startswith("phuong"):
        return "Phường"
    if text.startswith("xã") or text.startswith("xa"):
        return "Xã"
    if text.startswith("thị") or text.startswith("thi"):
        return "Thị trấn"
    return "Đơn vị"


def _period_label(rng: dict) -> str:
    start = (rng or {}).get("from")
    end = (rng or {}).get("to")
    if not start and not end:
        return "Tất cả thời gian"
    if start and end and start == end:
        return f"Ngày {start}"
    if start and end:
        return f"Từ {start} đến {end}"
    return f"Đến {end}" if end else f"Từ {start}"


def _scope_label(scope: dict) -> str:
    if scope.get("canViewUnits"):
        # `province` đã chuẩn hoá thường có sẵn tiền tố "Tỉnh"/"Thành phố" → không ghép thêm "tỉnh".
        province = (scope.get("province") or "").strip()
        if not province:
            return "Toàn hệ thống"
        if province == BCA_GROUP:
            return f"Nhóm {BCA_GROUP}"
        lowered = province[:1].lower() + province[1:]
        if lowered.startswith(("tỉnh ", "thành phố ")):
            return f"Toàn {lowered}"
        return f"Toàn tỉnh {province}"
    self_unit = scope.get("self") or {}
    return self_unit.get("name") or self_unit.get("xa") or "Đơn vị của bạn"


def _picked_ids(data: dict) -> set[str]:
    """Đơn vị đã tick khi chọn từ 2 đơn vị trở lên; chọn 1 đơn vị giữ như cũ (bảng đủ mọi đơn vị)."""
    chosen = data.get("selectedUnits") or []
    return {u["unitId"] for u in chosen} if len(chosen) >= 2 else set()


def _write_header(ws, row: int, headers: list[tuple[str, str, int]]) -> None:
    """headers = [(nhãn, align 'l'|'c'|'r', width)]; tô nền xanh + freeze dưới header."""
    for col, (label, align, width) in enumerate(headers, start=1):
        cell = ws.cell(row=row, column=col, value=label)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = _CENTER
        cell.border = _BORDER
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = f"A{row + 1}"


def _body_cell(ws, row: int, col: int, value, align: str, *, num=False, bold=False):
    cell = ws.cell(row=row, column=col, value=value)
    cell.border = _BORDER
    cell.alignment = {"l": _LEFT, "c": _CENTER, "r": _RIGHT}[align]
    if bold:
        cell.font = _BOLD
    if num:
        cell.number_format = _NUMFMT
    return cell


def _sheet_overview(wb: Workbook, data: dict) -> None:
    ws = wb.create_sheet("Tổng hợp")
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 22
    ws.column_dimensions["D"].width = 22

    scope = data.get("scope") or {}
    kpis = data.get("kpis") or {}
    sources = data.get("sources") or {}

    title = ws.cell(row=2, column=2, value="BÁO CÁO THỐNG KÊ HỒ SƠ HÀNH CHÍNH CÔNG")
    title.font = _TITLE_FONT
    ws.merge_cells("B2:D2")

    now = datetime.now(timezone.utc)
    hf = "Auto Fill + Handfree" if sources.get("handfree") else "Auto Fill (chưa gộp Handfree)"
    chosen = data.get("selectedUnits") or []
    scope_text = _scope_label(scope)
    if len(chosen) >= 2:
        names = ", ".join(u.get("xa") or u.get("name") or "" for u in chosen)
        scope_text = f"{len(chosen)} đơn vị đã chọn: {names}"
    meta = [
        ("Phạm vi", scope_text),
        ("Kỳ báo cáo", _period_label(data.get("range") or {})),
        ("Nguồn số liệu", hf),
        ("Thời điểm xuất", _fmt_now(now)),
    ]
    r = 4
    for label, value in meta:
        lc = ws.cell(row=r, column=2, value=label)
        lc.font = _META_LABEL
        vc = ws.cell(row=r, column=3, value=value)
        vc.font = _META_VALUE
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=4)
        r += 1

    r += 1
    sect = ws.cell(row=r, column=2, value="CHỈ SỐ CHÍNH")
    sect.font = _SECTION_FONT
    r += 1
    top = kpis.get("topProcedure") or {}
    rows = [("Tổng hồ sơ tiếp nhận", kpis.get("dossiers", 0), True)]
    if scope.get("canViewUnits"):
        # Chỉ đếm đơn vị có hồ sơ trong kỳ — khớp màn hình, đơn vị 0 hồ sơ không đưa vào thống kê.
        picked = _picked_ids(data)
        with_data = sum(
            1 for u in data.get("units") or []
            if int(u.get("dossiers") or 0) > 0 and (not picked or u.get("unitId") in picked)
        )
        rows.append(("Số đơn vị có số liệu", with_data, True))
    rows.append(("Loại thủ tục phát sinh", kpis.get("procedureTypes", 0), True))
    rows.append(("Thủ tục nhiều hồ sơ nhất", top.get("count", 0) if top else 0, True))
    for label, value, num in rows:
        lc = ws.cell(row=r, column=2, value=label)
        lc.border = _BORDER
        lc.alignment = _LEFT
        vc = ws.cell(row=r, column=3, value=value)
        vc.border = _BORDER
        vc.alignment = _RIGHT
        vc.font = _BOLD
        if num:
            vc.number_format = _NUMFMT
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=4)
        r += 1
    if top:
        lc = ws.cell(row=r, column=2, value="— Tên thủ tục nhiều nhất")
        lc.font = Font(italic=True, size=10, color="5B6B85")
        lc.alignment = _LEFT
        vc = ws.cell(row=r, column=3, value=top.get("label") or "")
        vc.alignment = _LEFT
        vc.font = Font(size=10)
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=4)
        r += 1

    by_day = data.get("byDay") or []
    if by_day:
        r += 1
        ws.cell(row=r, column=2, value="HỒ SƠ THEO NGÀY").font = _SECTION_FONT
        r += 1
        for col, label in ((2, "Ngày"), (3, "Số hồ sơ")):
            cell = ws.cell(row=r, column=col, value=label)
            cell.fill = _HEADER_FILL
            cell.font = _HEADER_FONT
            cell.alignment = _CENTER
            cell.border = _BORDER
        r += 1
        for item in by_day:
            _body_cell(ws, r, 2, item.get("date"), "c")
            _body_cell(ws, r, 3, int(item.get("count") or 0), "r", num=True)
            r += 1


def _sheet_units(wb: Workbook, data: dict) -> None:
    ws = wb.create_sheet("Theo đơn vị")
    ws.sheet_view.showGridLines = False
    # Đơn vị 0 hồ sơ trong kỳ không đưa vào thống kê (khớp màn hình bảng thống kê).
    picked = _picked_ids(data)
    units = [
        u for u in data.get("units") or []
        if int(u.get("dossiers") or 0) > 0 and (not picked or u.get("unitId") in picked)
    ]
    _write_header(ws, 1, [
        ("STT", "c", 6),
        ("Đơn vị", "l", 34),
        ("Cấp", "c", 12),
        ("Số hồ sơ", "r", 13),
        ("Loại thủ tục", "r", 13),
        ("Thủ tục nhiều nhất", "l", 42),
    ])
    ranked = sorted(units, key=lambda u: (-int(u.get("dossiers") or 0), (u.get("xa") or ""), u.get("name") or ""))
    total = 0
    r = 2
    for idx, u in enumerate(ranked, start=1):
        top = u.get("topProcedure") or {}
        dossiers = int(u.get("dossiers") or 0)
        total += dossiers
        _body_cell(ws, r, 1, idx, "c")
        _body_cell(ws, r, 2, u.get("name") or u.get("xa") or "—", "l")
        _body_cell(ws, r, 3, _cap(u.get("xa")), "c")
        _body_cell(ws, r, 4, dossiers, "r", num=True, bold=True)
        _body_cell(ws, r, 5, int(u.get("procedureTypes") or 0), "r", num=True)
        _body_cell(ws, r, 6, (top.get("label") or "—") if top else "—", "l")
        r += 1
    _total_row(ws, r, total, span_label="A{0}:C{0}", value_col=4, extra_cols=[5, 6])


def _sheet_procedures(wb: Workbook, data: dict) -> None:
    ws = wb.create_sheet("Theo thủ tục")
    ws.sheet_view.showGridLines = False
    procs = data.get("byProcedure") or []
    # "Đơn vị phát sinh" đếm trên toàn phạm vi → chỉ đúng khi không lọc đơn vị.
    show_units = bool((data.get("scope") or {}).get("canViewUnits")) and not (
        data.get("selected") or data.get("selectedUnits")
    )
    headers = [("Hạng", "c", 6), ("Tên thủ tục", "l", 52), ("Loại", "l", 22), ("Số hồ sơ", "r", 13)]
    if show_units:
        headers.append(("Đơn vị phát sinh", "r", 16))
    headers.append(("Tỷ trọng", "r", 12))
    _write_header(ws, 1, headers)

    total = sum(int(p.get("count") or 0) for p in procs)
    r = 2
    for idx, p in enumerate(procs, start=1):
        count = int(p.get("count") or 0)
        _body_cell(ws, r, 1, idx, "c")
        _body_cell(ws, r, 2, p.get("label") or "—", "l")
        _body_cell(ws, r, 3, _CATEGORY_LABELS.get(p.get("category") or "", ""), "l")
        _body_cell(ws, r, 4, count, "r", num=True, bold=True)
        col = 5
        if show_units:
            _body_cell(ws, r, col, int(p.get("units") or 0), "r", num=True)
            col += 1
        pct = round(count / total * 100, 1) if total else 0
        pc = _body_cell(ws, r, col, pct / 100, "r")
        pc.number_format = "0.0%"
        r += 1
    last_col = 6 if show_units else 5
    _total_row(ws, r, total, span_label=f"A{{0}}:C{{0}}", value_col=4,
               extra_cols=[c for c in range(5, last_col + 1)])


def _total_row(ws, row: int, total: int, *, span_label: str, value_col: int, extra_cols: list[int]) -> None:
    ws.merge_cells(span_label.format(row))
    label = ws.cell(row=row, column=1, value="TỔNG CỘNG")
    label.font = _BOLD
    label.alignment = _CENTER
    for col in range(1, value_col + 1 + len(extra_cols)):
        cell = ws.cell(row=row, column=col)
        cell.fill = _TOTAL_FILL
        cell.border = _BORDER
    val = ws.cell(row=row, column=value_col, value=total)
    val.font = _BOLD
    val.alignment = _RIGHT
    val.number_format = _NUMFMT
    val.fill = _TOTAL_FILL


def _fmt_now(now: datetime) -> str:
    # Hiển thị theo giờ Việt Nam (UTC+7).
    from datetime import timedelta
    vn = now.astimezone(timezone(timedelta(hours=7)))
    return vn.strftime("%H:%M ngày %d/%m/%Y (giờ Việt Nam)")


def _fmt_received(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        from datetime import timedelta
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone(timedelta(hours=7))).strftime("%H:%M %d/%m/%Y")
    except (ValueError, TypeError):
        return str(iso)


def _fmt_duration(start_iso: str | None, end_iso: str | None) -> str:
    """Thời gian làm hồ sơ = lúc tiếp nhận → lần bấm nộp đầu; cùng cách ghi với bảng web (lib/format.ts fmtDuration)."""
    if not start_iso or not end_iso:
        return "—"
    try:
        start, end = datetime.fromisoformat(start_iso), datetime.fromisoformat(end_iso)
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        total = round((end - start).total_seconds())
    except (ValueError, TypeError):
        return "—"
    if total < 0:
        return "—"
    if total < 1:
        return "< 1 giây"
    h, m, sec = total // 3600, total % 3600 // 60, total % 60
    return " ".join(part for part in (h and f"{h} giờ", m and f"{m} phút", sec and f"{sec} giây") if part)


# Nhãn nguồn dùng chung với trang quản trị hồ sơ (fe/src/pages/Dossiers.tsx) để cán bộ đọc
# hai màn không phải dịch lại trong đầu.
SOURCE_LABELS = {"autofill": "No handfree", "handfree": "Handfree"}


def _sheet_logs(wb: Workbook, logs: list[dict], total: int | None = None) -> None:
    ws = wb.create_sheet("Nhật ký hồ sơ")
    ws.sheet_view.showGridLines = False
    # Mỗi dòng là một HỒ SƠ (không còn là một lượt điền/đính kèm) → bỏ cột "Bước", thêm mốc
    # nộp và phiếu đánh giá. Giữ đúng thứ tự cột của bảng trên màn hình.
    _write_header(ws, 1, [
        ("Mã hồ sơ", "l", 22),
        ("Thời gian tiếp nhận", "c", 20),
        ("Thời gian nộp hồ sơ", "c", 20),
        ("Thời gian làm hồ sơ", "c", 20),
        ("Đơn vị tiếp nhận", "l", 28),
        ("Thủ tục", "l", 52),
        ("Nguồn", "c", 16),
        ("Đánh giá", "c", 16),
    ])
    if not logs:
        cell = ws.cell(row=2, column=1, value="Chưa có hồ sơ nào trong kỳ.")
        cell.alignment = _LEFT
        ws.merge_cells("A2:H2")
        return
    r = 2
    for it in logs:
        rating = it.get("rating") or {}
        # Phân biệt ba trạng thái: chưa từng được hỏi (—), hỏi mà bỏ qua, và có mức thật.
        if not rating:
            rating_text = "—"
        elif rating.get("level") is None:
            rating_text = "Bỏ qua"
        else:
            rating_text = rating.get("levelLabel") or str(rating.get("level"))
        _body_cell(ws, r, 1, it.get("dossierId") or "—", "l")
        _body_cell(ws, r, 2, _fmt_received(it.get("receivedAt")), "c")
        _body_cell(ws, r, 3, _fmt_received(it.get("submittedAt")) if it.get("submittedAt") else "chưa nộp", "c")
        _body_cell(ws, r, 4, _fmt_duration(it.get("receivedAt"), it.get("submittedAt")), "c")
        _body_cell(ws, r, 5, it.get("unitName") or "—", "l")
        _body_cell(ws, r, 6, it.get("procedureLabel") or "—", "l")
        # Nhật ký gộp hai trải nghiệm nên phải nói rõ từng dòng đến từ đâu.
        _body_cell(ws, r, 7, SOURCE_LABELS.get(it.get("experience"), "—"), "c")
        _body_cell(ws, r, 8, rating_text, "c")
        r += 1
    if total and total > len(logs):
        # Kỳ vượt trần số dòng của file: nói rõ là đã cắt, không để người xem tưởng đủ.
        note = ws.cell(row=r + 1, column=1, value=(
            f"Kỳ này có {total:,} hồ sơ; file chỉ gồm {len(logs):,} hồ sơ mới nhất. "
            "Chọn khoảng ngày ngắn hơn để xuất đủ.").replace(",", "."))
        note.font = Font(bold=True, color="C8203F")
        ws.merge_cells(start_row=r + 1, start_column=1, end_row=r + 1, end_column=8)


# Mỗi tab của bảng thống kê xuất đúng sheet của tab đó; không truyền `view` (web bản cũ) = đủ các sheet.
EXPORT_VIEWS = {"overview": "Tong quan", "units": "Theo don vi", "procedures": "Theo thu tuc", "logs": "Nhat ky ho so"}


def build_dashboard_workbook(
    data: dict, logs: list[dict] | None = None, view: str | None = None, *, logs_total: int | None = None,
    surveys: list[dict] | None = None,
) -> bytes:
    """Đủ sheet: 4 sheet cho tài khoản Tỉnh (có 'Theo đơn vị'), 3 sheet cho HCC xã/phường. Có `view`: một sheet."""
    wb = Workbook()
    wb.remove(wb.active)
    can_view_units = (data.get("scope") or {}).get("canViewUnits")
    if view in (None, "overview"):
        _sheet_overview(wb, data)
    if view == "units" or (view is None and can_view_units):
        _sheet_units(wb, data)
    if view in (None, "procedures"):
        _sheet_procedures(wb, data)
    if view in (None, "logs"):
        _sheet_logs(wb, logs or [], logs_total)
    # Phiếu đánh giá Mẫu 01 (Ninh Bình) trong phạm vi đang xuất: router chỉ truyền khi xuất đủ sheet / tab Tổng quan.
    survey_excel.append_sheets(wb, surveys or [], scope_label=_scope_label(data.get("scope") or {}),
                               period_label=_period_label(data.get("range") or {}))
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


_SUPPORT_LABELS = {"attach": "Chỉ đính kèm", "fill_attach": "Điền + đính kèm", "fill": "Chỉ điền"}


def catalog_channel(item: dict, province_slug: str = "") -> str:
    """Kênh chạy thủ tục ở tỉnh đang xem (không chọn tỉnh = mọi kênh có thủ tục)."""
    af_only = item.get("autofillProvinces") or []
    af = item.get("autofill", True) and (not province_slug or not af_only or province_slug in af_only)
    hf = item.get("handfree") and province_slug not in (item.get("handfreeOff") or [])
    if af and hf:
        return "Auto Fill + Trợ lý người dân"
    return "Chỉ Auto Fill" if af else "Chỉ Trợ lý người dân"


def build_catalog_workbook(items: list[dict], note: str, now: datetime, province_slug: str = "") -> bytes:
    """Danh mục thủ tục đúng các dòng đang lọc trên trang: STT, tên, mã TTHC, Trợ lý hỗ trợ, áp dụng."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Danh mục thủ tục"
    ws.sheet_view.showGridLines = False
    ws.cell(row=1, column=1, value="Danh mục thủ tục Trợ lý đang hỗ trợ").font = _TITLE_FONT
    meta = f"{note} · {len(items)} thủ tục · Xuất lúc {_fmt_now(now)}" if note else f"{len(items)} thủ tục · Xuất lúc {_fmt_now(now)}"
    ws.cell(row=2, column=1, value=meta).font = _META_VALUE
    _write_header(ws, 4, [("STT", "c", 7), ("Tên thủ tục", "l", 100), ("Mã TTHC", "c", 16), ("Loại", "l", 22),
                       ("Trợ lý hỗ trợ", "l", 18), ("Kênh", "l", 28), ("Áp dụng", "l", 30)])
    for i, item in enumerate(items, start=1):
        row = 4 + i
        _body_cell(ws, row, 1, i, "c")
        _body_cell(ws, row, 2, item.get("label") or item.get("key"), "l")
        _body_cell(ws, row, 3, ", ".join(item.get("codes") or []), "c")
        _body_cell(ws, row, 4, _CATEGORY_LABELS.get(item.get("category") or "", ""), "l")
        _body_cell(ws, row, 5, _SUPPORT_LABELS.get(item.get("support") or "", ""), "l")
        _body_cell(ws, row, 6, catalog_channel(item, province_slug), "l")
        provinces = [p["name"] for p in item.get("provinces") or []]
        _body_cell(ws, row, 7, f"Riêng · {', '.join(provinces)}" if provinces else "Dùng chung", "l")
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def export_filename(data: dict, view: str | None = None) -> str:
    scope = data.get("scope") or {}
    selected = data.get("selected") or {}
    chosen = data.get("selectedUnits") or []
    if len(chosen) >= 2:
        who = f"{len(chosen)}-don-vi"
    elif selected:
        who = selected.get("name") or selected.get("xa") or "don-vi"
    else:
        who = _scope_label(scope)
    period = _period_label(data.get("range") or {})
    tab = f" - {EXPORT_VIEWS[view]}" if view in EXPORT_VIEWS else ""
    return f"Thong ke ho so{tab} - {who} - {period}.xlsx".replace("/", "-")


_PCTFMT = "0.0%"


def _ratio(part: int, whole: int):
    """Tỷ lệ dạng số (Excel định dạng %); mẫu bằng 0 thì để trống thay vì 0%."""
    return part / whole if whole else None


def _ratings_header(ws, row: int, labels: tuple[str, str, str]) -> None:
    for col, label in enumerate(labels, start=2):
        cell = ws.cell(row=row, column=col, value=label)
        cell.fill, cell.font, cell.alignment, cell.border = _HEADER_FILL, _HEADER_FONT, _CENTER, _BORDER


def _ratings_overview(wb: Workbook, data: dict) -> None:
    ws = wb.create_sheet("Tổng hợp")
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 22

    title = ws.cell(row=2, column=2, value="BÁO CÁO ĐÁNH GIÁ CỦA CÔNG DÂN")
    title.font = _TITLE_FONT
    ws.merge_cells("B2:D2")
    scope_text = _scope_label(data.get("scope") or {})
    chosen = data.get("selectedUnits") or []
    if len(chosen) >= 2:
        scope_text = f"{len(chosen)} đơn vị đã chọn: " + ", ".join(u.get("xa") or u.get("name") or "" for u in chosen)
    elif data.get("selected"):
        scope_text = data["selected"].get("name") or data["selected"].get("xa") or scope_text
    r = 4
    for label, value in (
        ("Phạm vi", scope_text),
        ("Kỳ báo cáo", _period_label(data.get("range") or {})),
        ("Cách tính", "Phiếu đánh giá trên hồ sơ ĐÃ NỘP trong kỳ (Auto Fill + Handfree)"),
        ("Thời điểm xuất", _fmt_now(datetime.now(timezone.utc))),
    ):
        ws.cell(row=r, column=2, value=label).font = _META_LABEL
        ws.cell(row=r, column=3, value=value).font = _META_VALUE
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=4)
        r += 1

    submitted = int(data.get("submitted") or 0)
    rated = int(data.get("rated") or 0)
    satisfied = int(data.get("satisfied") or 0)
    r += 1
    ws.cell(row=r, column=2, value="CHỈ SỐ CHÍNH").font = _SECTION_FONT
    r += 1
    _ratings_header(ws, r, ("Chỉ số", "Giá trị", "Tỷ lệ"))
    r += 1
    rows = [
        ("Hồ sơ đã nộp", submitted, None),
        ("Có đánh giá (chấm mức)", rated, _ratio(rated, submitted)),
        ("Công dân bỏ qua", int(data.get("skipped") or 0), _ratio(int(data.get("skipped") or 0), submitted)),
        ("Chưa có phiếu", int(data.get("unrated") or 0), _ratio(int(data.get("unrated") or 0), submitted)),
        ("Hài lòng (Rất hài lòng + Hài lòng)", satisfied, _ratio(satisfied, rated)),
    ]
    for label, value, ratio in rows:
        _body_cell(ws, r, 2, label, "l")
        _body_cell(ws, r, 3, value, "r", num=True, bold=True)
        _body_cell(ws, r, 4, ratio, "r").number_format = _PCTFMT
        r += 1
    _body_cell(ws, r, 2, "Mức đánh giá trung bình (thang 5)", "l")
    _body_cell(ws, r, 3, data.get("average"), "r", bold=True).number_format = "0.00"
    _body_cell(ws, r, 4, None, "r")
    ws.cell(row=r + 1, column=2, value="Tỷ lệ hài lòng tính trên số phiếu có chấm mức; các tỷ lệ khác tính trên hồ sơ đã nộp.").font = _META_LABEL

    r += 3
    ws.cell(row=r, column=2, value="PHÂN BỐ MỨC ĐÁNH GIÁ").font = _SECTION_FONT
    r += 1
    _ratings_header(ws, r, ("Mức", "Số hồ sơ", "Tỷ lệ trên hồ sơ đã nộp"))
    r += 1
    levels = [(f"{lv['level']} — {lv['label']}", int(lv.get("count") or 0)) for lv in data.get("levels") or []]
    levels += [("Công dân bỏ qua", int(data.get("skipped") or 0)), ("Chưa có phiếu", int(data.get("unrated") or 0))]
    for label, count in levels:
        _body_cell(ws, r, 2, label, "l")
        _body_cell(ws, r, 3, count, "r", num=True)
        _body_cell(ws, r, 4, _ratio(count, submitted), "r").number_format = _PCTFMT
        r += 1
    for col, value in ((2, "TỔNG (= hồ sơ đã nộp)"), (3, submitted), (4, 1 if submitted else None)):
        cell = _body_cell(ws, r, col, value, "l" if col == 2 else "r", bold=True, num=col == 3)
        cell.fill = _TOTAL_FILL
        if col == 4:
            cell.number_format = _PCTFMT


def _ratings_units(wb: Workbook, data: dict) -> None:
    ws = wb.create_sheet("Theo đơn vị")
    ws.sheet_view.showGridLines = False
    picked = _picked_ids(data)
    units = [u for u in data.get("units") or [] if not picked or u.get("unitId") in picked]
    level_cols = [(f"Mức {lv['level']}", lv["level"]) for lv in (units[0]["levels"] if units else data.get("levels") or [])]
    headers = [("STT", "c", 6), ("Đơn vị", "l", 34), ("Cấp", "c", 10), ("Đã nộp", "r", 11), ("Có đánh giá", "r", 12),
               ("Mức TB", "r", 9), ("Hài lòng", "r", 10)]
    headers += [(label, "r", 9) for label, _ in level_cols] + [("Bỏ qua", "r", 9), ("Chưa có phiếu", "r", 13)]
    _write_header(ws, 1, headers)
    totals = [0] * (2 + len(level_cols) + 2)  # đã nộp, có đánh giá, từng mức, bỏ qua, chưa có phiếu
    satisfied_total = 0
    r = 2
    for idx, u in enumerate(units, start=1):
        counts = {lv["level"]: int(lv.get("count") or 0) for lv in u.get("levels") or []}
        values = [int(u.get("submitted") or 0), int(u.get("rated") or 0)]
        values += [counts.get(level, 0) for _, level in level_cols]
        values += [int(u.get("skipped") or 0), int(u.get("unrated") or 0)]
        totals = [a + b for a, b in zip(totals, values)]
        satisfied_total += int(u.get("satisfied") or 0)
        _body_cell(ws, r, 1, idx, "c")
        _body_cell(ws, r, 2, u.get("name") or u.get("xa") or "—", "l")
        _body_cell(ws, r, 3, _cap(u.get("xa")), "c")
        _body_cell(ws, r, 4, values[0], "r", num=True, bold=True)
        _body_cell(ws, r, 5, values[1], "r", num=True)
        _body_cell(ws, r, 6, u.get("average"), "r").number_format = "0.00"
        _body_cell(ws, r, 7, _ratio(int(u.get("satisfied") or 0), values[1]), "r").number_format = _PCTFMT
        for offset, value in enumerate(values[2:], start=8):
            _body_cell(ws, r, offset, value, "r", num=True)
        r += 1
    ws.merge_cells(f"A{r}:C{r}")
    ws.cell(row=r, column=1, value="TỔNG CỘNG").font = _BOLD
    ws.cell(row=r, column=1).alignment = _CENTER
    row_values = {4: totals[0], 5: totals[1], 6: None, 7: _ratio(satisfied_total, totals[1])}
    row_values.update({col: value for col, value in enumerate(totals[2:], start=8)})
    for col in range(1, len(headers) + 1):
        cell = ws.cell(row=r, column=col)
        cell.fill, cell.border = _TOTAL_FILL, _BORDER
        if col in row_values:
            cell.value = row_values[col]
            cell.font, cell.alignment = _BOLD, _RIGHT
            cell.number_format = _PCTFMT if col == 7 else _NUMFMT


def build_ratings_workbook(data: dict, surveys: list[dict] | None = None) -> bytes:
    """Excel màn "Đánh giá công dân" từ CHÍNH dữ liệu của /ratings: Tổng hợp (+ Theo đơn vị khi xem được nhiều đơn vị).

    `surveys`: phiếu Mẫu 01 (Ninh Bình) cùng phạm vi + kỳ → thêm "Tổng hợp Mẫu 01" và "Phiếu Mẫu 01".
    """
    wb = Workbook()
    wb.remove(wb.active)
    _ratings_overview(wb, data)
    if (data.get("scope") or {}).get("canViewUnits") and data.get("units"):
        _ratings_units(wb, data)
    survey_excel.append_sheets(wb, surveys or [], scope_label=_scope_label(data.get("scope") or {}),
                               period_label=_period_label(data.get("range") or {}))
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def ratings_filename(data: dict) -> str:
    return export_filename(data).replace("Thong ke ho so", "Danh gia cong dan", 1)
