"""Dựng workbook Excel tổng hợp; không truy cập DB để dễ kiểm thử."""
import io
import re
from datetime import datetime, timedelta

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.citizen_survey import excel as survey_excel
from app.procedures.registry import PROCEDURES
from app.reports.integration import account_unit_key, canonical_procedure_id
from app.reports.procedure_meta import KEY_CU, TEN_THEO_MA, cap_thu_tuc, ma_thu_tuc, pham_vi_ho_tro
from app.traces.date_range import VIETNAM_TZ


_LOCAL_HEADERS = [
    "STT",
    "Mã thủ tục",
    "Tên thủ tục",
    "Thủ tục thuộc cấp",
    "Phạm vi hỗ trợ",
    "Số lượng hồ sơ đã tiếp nhận",
]
_COMBINED_HEADERS = [
    "STT",
    "Mã thủ tục",
    "Tên thủ tục",
    "Thủ tục thuộc cấp",
    "Phạm vi hỗ trợ",
    "Số lượng hồ sơ đã tiếp nhận (bản chưa tích hợp giọng nói)",
    "Số lượng hồ sơ đã tiếp nhận (bản đã tích hợp giọng nói)",
    "TỔNG SỐ HỒ SƠ",
]
_LOCAL_WIDTHS = [6, 13, 62, 17, 34, 15]
_COMBINED_WIDTHS = [6, 13, 62, 17, 34, 22, 22, 16]
_THIN = Side(style="thin", color="999999")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
_TOTAL_FILL = PatternFill("solid", fgColor="DDEBF7")
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")


def _sheet_title(account: dict, used: set[str]) -> str:
    # Tên tab đại diện cho đơn vị/tài khoản, không lấy trường địa bàn `xa`.
    raw = account.get("name") or account.get("username") or "Tài khoản"
    base = _INVALID_SHEET_CHARS.sub("-", str(raw)).strip().strip("'") or "Tài khoản"
    candidate = base[:31]
    index = 2
    while candidate.casefold() in used:
        suffix = f" ({index})"
        candidate = f"{base[:31 - len(suffix)]}{suffix}"
        index += 1
    used.add(candidate.casefold())
    return candidate


def _display_date_range(date_from: datetime, date_to: datetime) -> str:
    first = date_from.astimezone(VIETNAM_TZ).strftime("%d/%m/%Y")
    # date_to là mốc loại trừ đầu ngày kế tiếp.
    last = (date_to - timedelta(microseconds=1)).astimezone(VIETNAM_TZ).strftime("%d/%m/%Y")
    return f"Từ ngày {first} đến hết ngày {last} (giờ Việt Nam)"


def _procedure_rows(
    procedures: list[dict],
    handfree_procedures: list[dict] | None = None,
) -> list[dict]:
    registry = {item["key"]: item for item in PROCEDURES}
    combined = handfree_procedures is not None
    rows_by_id: dict[str, dict] = {}
    for item in procedures:
        count = int(item.get("count") or 0)
        if count <= 0:
            continue
        key = KEY_CU.get(item.get("key"), item.get("key")) or "—"
        entry = registry.get(key)
        canonical_id = canonical_procedure_id(key, entry)
        ma = ma_thu_tuc(entry)
        row = rows_by_id.setdefault(canonical_id, {
            "ma": ma,
            "ten": TEN_THEO_MA.get(ma) or (entry or {}).get("label") or item.get("label") or key,
            "cap": cap_thu_tuc(key),
            "pham_vi": pham_vi_ho_tro(entry, key),
            "auto_count": 0,
            "handfree_count": 0,
        })
        row["auto_count"] += count
    for item in handfree_procedures or []:
        count = int(item.get("count") or 0)
        if count <= 0:
            continue
        key = str(item.get("procedureKey") or "").strip()
        key = KEY_CU.get(key, key) or "—"
        entry = registry.get(key)
        canonical_id = (
            str(item.get("canonicalProcedureId") or "").strip()
            or canonical_procedure_id(key, entry)
        )
        ma = item.get("procedureCode") or ma_thu_tuc(entry)
        row = rows_by_id.setdefault(canonical_id, {
            "ma": ma,
            "ten": TEN_THEO_MA.get(ma) or (entry or {}).get("label") or item.get("label") or key,
            "cap": item.get("level") or cap_thu_tuc(key),
            "pham_vi": item.get("supportScope") or pham_vi_ho_tro(entry, key),
            "auto_count": 0,
            "handfree_count": 0,
        })
        row["handfree_count"] += count

    rows = list(rows_by_id.values())
    for row in rows:
        row["total"] = row["auto_count"] + row["handfree_count"]
        if not combined:
            row["count"] = row["auto_count"]
    rows.sort(key=lambda row: (-row["total"], row["ten"]))
    return rows


def _write_sheet(
    workbook: Workbook,
    *,
    account: dict,
    procedures: list[dict],
    handfree_procedures: list[dict] | None,
    date_from: datetime,
    date_to: datetime,
    used_titles: set[str],
) -> None:
    worksheet = workbook.create_sheet(title=_sheet_title(account, used_titles))
    combined = handfree_procedures is not None
    headers = _COMBINED_HEADERS if combined else _LOCAL_HEADERS
    widths = _COMBINED_WIDTHS if combined else _LOCAL_WIDTHS
    max_column = len(headers)
    for index, width in enumerate(widths, start=1):
        worksheet.column_dimensions[get_column_letter(index)].width = width

    unit = account.get("name") or account.get("xa") or account.get("username") or "—"
    worksheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_column)
    title = worksheet["A1"]
    title.value = "THỐNG KÊ HỒ SƠ TIẾP NHẬN QUA TRỢ LÝ NHÂN DÂN"
    title.font = Font(bold=True, size=13)
    title.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    worksheet.row_dimensions[1].height = 32

    metadata = [
        f"Đơn vị: {unit}",
        f"Địa bàn: {account.get('xa') or '—'} · {account.get('tinh') or 'Chưa xác định tỉnh'}",
        _display_date_range(date_from, date_to),
    ]
    for row_index, value in enumerate(metadata, start=2):
        worksheet.merge_cells(
            start_row=row_index, start_column=1, end_row=row_index, end_column=max_column,
        )
        cell = worksheet.cell(row=row_index, column=1, value=value)
        cell.font = Font(italic=row_index == 4, size=10)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    header_row = 7
    for column, header in enumerate(headers, start=1):
        cell = worksheet.cell(row=header_row, column=column, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = _HEADER_FILL
        cell.border = _BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    worksheet.row_dimensions[header_row].height = 30
    worksheet.freeze_panes = f"A{header_row + 1}"

    rows = _procedure_rows(procedures, handfree_procedures)
    current_row = header_row
    for index, row in enumerate(rows, start=1):
        current_row = header_row + index
        values = [index, row["ma"], row["ten"], row["cap"], row["pham_vi"]]
        if combined:
            values.extend([row["auto_count"], row["handfree_count"], row["total"]])
        else:
            values.append(row["count"])
        for column, value in enumerate(values, start=1):
            cell = worksheet.cell(row=current_row, column=column, value=value)
            cell.border = _BORDER
            cell.alignment = Alignment(
                horizontal="center" if column in (1, 2, 4) or column >= 6 else "left",
                vertical="center",
                wrap_text=True,
            )

    if not rows:
        current_row = header_row + 1
        worksheet.merge_cells(
            start_row=current_row,
            start_column=1,
            end_row=current_row,
            end_column=max_column,
        )
        cell = worksheet.cell(
            row=current_row,
            column=1,
            value="Không có hồ sơ trong khoảng thời gian đã chọn.",
        )
        cell.border = _BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")

    total_row = current_row + 1
    worksheet.merge_cells(start_row=total_row, start_column=1, end_row=total_row, end_column=5)
    total_label = worksheet.cell(row=total_row, column=1, value="TỔNG CỘNG")
    total_label.font = Font(bold=True)
    total_label.alignment = Alignment(horizontal="center", vertical="center")
    if combined:
        totals = [
            sum(row["auto_count"] for row in rows),
            sum(row["handfree_count"] for row in rows),
            sum(row["total"] for row in rows),
        ]
        for column, value in enumerate(totals, start=6):
            cell = worksheet.cell(row=total_row, column=column, value=value)
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal="center", vertical="center")
    else:
        total_value = worksheet.cell(
            row=total_row, column=6, value=sum(row["count"] for row in rows),
        )
        total_value.font = Font(bold=True)
        total_value.alignment = Alignment(horizontal="center", vertical="center")
    for column in range(1, max_column + 1):
        cell = worksheet.cell(row=total_row, column=column)
        cell.border = _BORDER
        cell.fill = _TOTAL_FILL


def build_excel(
    *,
    accounts: list[dict],
    stats: dict,
    handfree_stats: dict | None = None,
    date_from: datetime,
    date_to: datetime,
    surveys: list[dict] | None = None,
    survey_scope: str = "",
) -> bytes:
    """Một tài khoản luôn tạo đúng một sheet, kể cả khi không phát sinh hồ sơ.

    `surveys`: phiếu đánh giá Mẫu 01 (Ninh Bình) của các tài khoản trong kỳ → thêm hai sheet cuối; rỗng thì không thêm.
    """
    workbook = Workbook()
    workbook.remove(workbook.active)
    wards = {item["userId"]: item for item in stats.get("wards") or []}
    handfree_units = {
        item.get("unitKey"): item
        for item in (handfree_stats or {}).get("units") or []
        if item.get("unitKey")
    }
    used_titles: set[str] = set()
    for account in accounts:
        account_id = str(account["_id"])
        handfree_unit = handfree_units.get(account_unit_key(account.get("tinh"), account.get("xa"), account_id))
        _write_sheet(
            workbook,
            account=account,
            procedures=(wards.get(account_id) or {}).get("procedures") or [],
            handfree_procedures=(
                (handfree_unit or {}).get("procedures") or []
                if handfree_stats is not None else None
            ),
            date_from=date_from,
            date_to=date_to,
            used_titles=used_titles,
        )
    survey_excel.append_sheets(workbook, surveys or [], scope_label=survey_scope,
                               period_label=_display_date_range(date_from, date_to))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def build_daily_excel(
    *,
    accounts: list[dict],
    daily_counts: list[dict],
    handfree_daily_stats: dict | None = None,
    date_from: datetime,
    date_to: datetime,
    surveys: list[dict] | None = None,
    survey_scope: str = "",
) -> bytes:
    """Một sheet ma trận tài khoản HCC x ngày, cộng Auto Fill và Handfree (+ hai sheet phiếu Mẫu 01 nếu có phiếu)."""
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Tổng hợp theo ngày"

    first_day = date_from.astimezone(VIETNAM_TZ).date()
    last_day = (date_to - timedelta(microseconds=1)).astimezone(VIETNAM_TZ).date()
    days = []
    current = first_day
    while current <= last_day:
        days.append(current)
        current += timedelta(days=1)

    headers = ["STT", "ĐƠN VỊ"] + [
        f"NGÀY {day.strftime('%d/%m')}" for day in days
    ] + ["TỔNG"]
    max_column = len(headers)
    worksheet.column_dimensions["A"].width = 7
    worksheet.column_dimensions["B"].width = 34
    for column in range(3, max_column):
        worksheet.column_dimensions[get_column_letter(column)].width = 13
    worksheet.column_dimensions[get_column_letter(max_column)].width = 14

    worksheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_column)
    title = worksheet["A1"]
    title.value = "BẢNG THEO DÕI HỒ SƠ PHÁT SINH"
    title.font = Font(bold=True, size=14)
    title.alignment = Alignment(horizontal="center", vertical="center")
    worksheet.row_dimensions[1].height = 28

    worksheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_column)
    period = worksheet["A2"]
    period.value = _display_date_range(date_from, date_to)
    period.font = Font(italic=True, size=10)
    period.alignment = Alignment(horizontal="center", vertical="center")

    header_row = 4
    for column, header in enumerate(headers, start=1):
        cell = worksheet.cell(row=header_row, column=column, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = _HEADER_FILL
        cell.border = _BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    worksheet.row_dimensions[header_row].height = 30

    by_account_day = {
        (str(item.get("userId") or ""), str(item.get("date") or "")): int(item.get("count") or 0)
        for item in daily_counts
    }
    handfree_by_unit_day = {
        (str(unit.get("unitKey") or ""), str(item.get("date") or "")): int(item.get("count") or 0)
        for unit in (handfree_daily_stats or {}).get("units") or []
        for item in unit.get("dailyCounts") or []
        if unit.get("unitKey") and isinstance(item, dict)
    }
    for index, account in enumerate(accounts, start=1):
        row = header_row + index
        account_id = str(account["_id"])
        hf_key = account_unit_key(account.get("tinh"), account.get("xa"), account_id)
        day_values = [
            by_account_day.get((account_id, day.isoformat()), 0)
            + handfree_by_unit_day.get((hf_key, day.isoformat()), 0)
            for day in days
        ]
        values = [
            index,
            account.get("name") or account.get("username") or "—",
            *day_values,
            sum(day_values),
        ]
        for column, value in enumerate(values, start=1):
            cell = worksheet.cell(row=row, column=column, value=value)
            cell.border = _BORDER
            cell.alignment = Alignment(
                horizontal="left" if column == 2 else "center",
                vertical="center",
                wrap_text=True,
            )

    total_row = header_row + len(accounts) + 1
    worksheet.merge_cells(start_row=total_row, start_column=1, end_row=total_row, end_column=2)
    total_label = worksheet.cell(row=total_row, column=1, value="TỔNG CỘNG")
    total_label.font = Font(bold=True)
    total_label.alignment = Alignment(horizontal="center", vertical="center")
    for column in range(3, max_column + 1):
        first_data_row = header_row + 1
        last_data_row = header_row + len(accounts)
        cell = worksheet.cell(
            row=total_row,
            column=column,
            value=f"=SUM({get_column_letter(column)}{first_data_row}:{get_column_letter(column)}{last_data_row})",
        )
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for column in range(1, max_column + 1):
        cell = worksheet.cell(row=total_row, column=column)
        cell.border = _BORDER
        cell.fill = _TOTAL_FILL

    worksheet.freeze_panes = "C5"
    worksheet.auto_filter.ref = f"A{header_row}:{get_column_letter(max_column)}{header_row + len(accounts)}"
    worksheet.print_title_rows = f"1:{header_row}"
    worksheet.sheet_properties.pageSetUpPr.fitToPage = True
    worksheet.page_setup.fitToWidth = 1
    worksheet.page_setup.fitToHeight = 0
    worksheet.page_orientation = "landscape"

    survey_excel.append_sheets(workbook, surveys or [], scope_label=survey_scope,
                               period_label=_display_date_range(date_from, date_to))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
