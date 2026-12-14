"""API bảng thống kê (self-service HCC xã/tỉnh + báo cáo cấp Tỉnh).

Chỉ trả SỐ LIỆU TỔNG HỢP (không PII/OCR). Phạm vi LUÔN khóa theo token qua app/dashboard/scope.py:
HCC xã/tỉnh xem chính mình (1 đơn vị); tài khoản Tỉnh (province_admin) xem mọi HCC xã/tỉnh cùng
tỉnh; admin xem toàn hệ thống. Endpoint KHÔNG nhận tỉnh/xã/userId tùy ý từ client — tham số `unit`
chỉ được chấp nhận nếu nằm trong phạm vi đã phân giải; `province` chỉ thu hẹp phạm vi của admin
toàn hệ thống (tài khoản khác gửi lên thì bỏ qua).

Số liệu = TỔNG hai hệ Auto Fill + Handfree (Handfree best-effort, xem app/dashboard/combine.py).
`/summary` trả luôn `units[]` (bảng Theo đơn vị) để mỗi lần tải chỉ gọi Handfree một lần.
"""
import io
import logging
import tempfile
import urllib.parse
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse

from app.core.deps import require_dashboard
from app.core.errors import AppError
from app.dashboard.combine import (
    fetch_handfree,
    fetch_handfree_daily,
    merge_daily,
    merge_procedures,
)
from app.dashboard import procedures as dashboard_procedures
from app.citizen_survey import image as survey_image
from app.dashboard.categories import CATEGORIES, category_of_row
from app.citizen_survey import store as survey_store
from app.dashboard import ratings as dashboard_ratings
from app.dashboard.export import (
    build_catalog_workbook,
    build_dashboard_workbook,
    build_ratings_workbook,
    export_filename,
    ratings_filename,
)
from app.dashboard.scope import narrow_to_province, province_options, resolve_dashboard_scope
from app.dossiers import repo as dossiers_repo
from app.dossiers import stats as dossier_stats
from app.reports.integration import account_unit_key
from app.stats import cutover
from app.traces.date_range import parse_stats_range
from app.users import tdp_rollup

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])
logger = logging.getLogger(__name__)

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_EXPORT_LOG_CAP = 5000  # số dòng nhật ký tối đa đưa vào file Excel
# Số ảnh phiếu Mẫu 01 tối đa một lần tải (~65 KB/ảnh → ~65 MB). Ảnh chưa lưu (phiếu gửi trước 03/12/2026) phải vẽ bù
# ~0,15 s/phiếu, nên lần xuất đầu của kỳ dài chậm; các lần sau đọc ảnh đã lưu.
SURVEY_IMAGE_CAP = 1000
_SURVEY_IMAGE_BATCH = 100


def _scope_summary(scope: dict) -> dict:
    return {
        "role": scope["role"],
        "scopeKind": scope["scopeKind"],
        "province": scope["province"],
        "canViewUnits": scope["canViewUnits"],
        "unitCount": len(scope["units"]),
        "self": scope["self"],
    }


async def _resolve(user: dict, province: str | None) -> dict:
    return narrow_to_province(await resolve_dashboard_scope(user), province)


def _range(dateFrom: str | None, dateTo: str | None) -> tuple[datetime, datetime]:
    start, end = parse_stats_range(dateFrom, dateTo)
    date_from = start or _EPOCH
    date_to = end or (datetime.now(timezone.utc) + timedelta(days=1))
    return date_from, date_to


def _resolve_user_ids(scope: dict, unit: str | None) -> tuple[list[str], list[dict]]:
    """Đơn vị đang lọc → (user_id cần đếm, đơn vị đã chọn; rỗng = toàn phạm vi).

    `unit` là "all", một unitId, hoặc nhiều unitId cách nhau dấu phẩy (web chọn nhiều xã). Web
    quản trị cũ và web thống kê bản cũ chỉ gửi một mã → chạy y như trước.
    """
    wanted = list(dict.fromkeys(x.strip() for x in (unit or "").split(",") if x.strip() and x.strip() != "all"))
    if not wanted:
        return [u["unitId"] for u in scope["units"]], []
    by_id = {u["unitId"]: u for u in scope["units"]}
    if any(x not in by_id for x in wanted):
        raise AppError("UNIT_OUT_OF_SCOPE", "Đơn vị không thuộc phạm vi tài khoản.", 403)
    chosen = [by_id[x] for x in wanted]
    return [u["unitId"] for u in chosen], chosen


async def _survey_account_ids(resolved: dict, unit: str | None) -> list[str]:
    """Tài khoản có phiếu Mẫu 01 tính cho đơn vị đang lọc (cả tổ dân phố của xã). Đơn vị ngoài phạm vi → 403."""
    ids, _ = _resolve_user_ids(resolved, unit)
    rollup = tdp_rollup.TdpRollup(await tdp_rollup.load_tdp_parents(), ids)
    return rollup.expand(ids)


async def _surveys_in_scope(
    user: dict, province: str | None, unit: str | None, dateFrom: str | None, dateTo: str | None,
) -> list[dict]:
    """Phiếu đánh giá Mẫu 01 của đơn vị đang lọc (cả tổ dân phố của xã) trong kỳ — gắn vào file Excel.

    Best-effort: phần phiếu lỗi thì file báo cáo chính vẫn phải xuất được (chỉ thiếu hai sheet phiếu). Phạm vi
    đơn vị đã được /summary hoặc /ratings kiểm (403) trước khi tới đây.
    """
    try:
        account_ids = await _survey_account_ids(await _resolve(user, province), unit)
        date_from, date_to = _range(dateFrom, dateTo)
        return await survey_store.list_for(user_ids=account_ids, date_from=date_from, date_to=date_to)
    except Exception:  # noqa: BLE001
        logger.exception("Không lấy được phiếu đánh giá Mẫu 01 để xuất Excel")
        return []


def _selection(chosen: list[dict]) -> dict:
    # `selected` giữ hợp đồng cũ (một đơn vị hoặc null); chọn từ 2 đơn vị thì đọc `selectedUnits`.
    return {"selected": chosen[0] if len(chosen) == 1 else None, "selectedUnits": chosen}


@router.get("/scope")
async def scope(user: dict = Depends(require_dashboard), province: str | None = Query(None)):
    """Phạm vi + danh sách đơn vị (dựng bộ chọn đơn vị). Không kèm số liệu → không gọi Handfree.

    Admin toàn hệ thống nhận thêm `provinces` (luôn đủ mọi tỉnh, kể cả khi đang lọc một tỉnh).
    """
    full = await resolve_dashboard_scope(user)
    resolved = narrow_to_province(full, province)
    body = {**_scope_summary(resolved), "units": resolved["units"]}
    if full["scopeKind"] == "all":
        body["provinces"] = province_options(full["units"])
    return body


@router.get("/procedures")
async def procedures(user: dict = Depends(require_dashboard)):
    """Danh mục thủ tục của Trợ lý (handfree): dùng chung + riêng của tỉnh tài khoản; admin xem hết."""
    return dashboard_procedures.catalog(await resolve_dashboard_scope(user))


class _CatalogExportBody(BaseModel):
    keys: list[str] = Field(default_factory=list, max_length=2000)
    note: str = Field("", max_length=300)
    # Tỉnh đang lọc (slug) → cột Kênh ghi đúng cho tỉnh đó; web bản cũ không gửi.
    province: str = Field("", max_length=40)


@router.post("/procedures/export")
async def procedures_export(body: _CatalogExportBody, user: dict = Depends(require_dashboard)):
    """Excel danh mục theo đúng các dòng web đang lọc (web gửi key theo thứ tự hiển thị).

    Bộ lọc tỉnh/phạm vi/từ khoá nằm ở web nên web gửi danh sách key; backend vẫn lọc lại theo phạm vi
    tài khoản để không xuất được thủ tục ngoài phạm vi.
    """
    by_key = {item["key"]: item for item in dashboard_procedures.catalog(await resolve_dashboard_scope(user))["items"]}
    items = [by_key[key] for key in dict.fromkeys(body.keys) if key in by_key]
    now = datetime.now(timezone.utc)
    content = build_catalog_workbook(items, body.note.strip(), now, body.province.strip())
    day = now.astimezone(timezone(timedelta(hours=7))).strftime("%Y-%m-%d")
    quoted = urllib.parse.quote(f"Danh muc thu tuc - {day}.xlsx")
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quoted}"},
    )


@router.get("/summary")
async def summary(
    user: dict = Depends(require_dashboard),
    dateFrom: str | None = Query(None),
    dateTo: str | None = Query(None),
    unit: str | None = Query(None),
    province: str | None = Query(None),
):
    resolved = await _resolve(user, province)
    date_from, date_to = _range(dateFrom, dateTo)
    all_units = resolved["units"]
    all_ids = [u["unitId"] for u in all_units]
    ids, chosen = _resolve_user_ids(resolved, unit)
    sel_units = chosen or all_units

    # Auto Fill: MỘT aggregation cho toàn phạm vi → wards per-đơn-vị + procedures + total.
    # Qua app/stats/cutover.py: đến hết 14/9/2026 đếm theo cách cũ (suy từ trace), từ 15/9
    # đếm hồ sơ ĐÃ NỘP.
    af = (
        await cutover.dossier_stats(
            user_ids=all_ids,
            date_from=date_from,
            date_to=date_to,
            experience="autofill",
        )
        if all_ids else {"wards": [], "procedures": [], "totalDossiers": 0, "totalRequests": 0}
    )
    af_wards = {ward["userId"]: ward for ward in af.get("wards") or []}

    # Handfree: một lần gọi per-đơn-vị cho toàn phạm vi. Nếu KHÔNG lọc đơn vị thì lấy luôn theo ngày.
    hf_units_by_key, hf_daily_all, hf_ok = await fetch_handfree(
        all_units, date_from, date_to, want_daily=not chosen
    )

    def _hf_key(u: dict) -> str:
        return account_unit_key(u.get("tinh"), u.get("xa"), u.get("unitId"))

    # Bảng Theo đơn vị: gộp AF + HF từng đơn vị (đơn vị 0 hồ sơ vẫn liệt kê).
    unit_rows: list[dict] = []
    units_by_proc: dict[str, int] = {}
    for u in all_units:
        af_procs = (af_wards.get(u["unitId"]) or {}).get("procedures") or []
        hf_procs = (hf_units_by_key.get(_hf_key(u)) or {}).get("procedures") or []
        procs = merge_procedures(af_procs, hf_procs)
        dossiers = sum(p["count"] for p in procs)
        top = procs[0] if procs else None
        for proc in procs:
            units_by_proc[proc["key"]] = units_by_proc.get(proc["key"], 0) + 1
        unit_rows.append({
            "unitId": u["unitId"],
            "name": u["name"],
            "xa": u.get("xa"),
            "tinh": u.get("tinh"),
            "role": u.get("role"),
            # Đơn vị tạm khóa vẫn nằm trong bảng và vẫn cộng vào tổng; FE gắn nhãn "Tạm khóa".
            "accessDisabled": bool(u.get("accessDisabled")),
            "dossiers": dossiers,
            "requests": int((af_wards.get(u["unitId"]) or {}).get("requests") or 0),
            "procedureTypes": len(procs),
            "topProcedure": {"label": top["label"], "count": top["count"]} if top else None,
        })
    unit_rows.sort(key=lambda r: (-r["dossiers"], (r["xa"] or ""), r["name"] or ""))

    # Phần đang chọn (KPIs + Theo thủ tục): đơn vị đã chọn → cộng các ward tương ứng; toàn phạm vi → tổng.
    if chosen:
        af_procs_sel = [p for u in chosen for p in (af_wards.get(u["unitId"]) or {}).get("procedures") or []]
        af_requests = sum(int((af_wards.get(u["unitId"]) or {}).get("requests") or 0) for u in chosen)
    else:
        af_procs_sel = af.get("procedures") or []
        af_requests = int(af.get("totalRequests") or 0)
    hf_procs_sel: list[dict] = []
    for u in sel_units:
        hf_unit = hf_units_by_key.get(_hf_key(u))
        if hf_unit:
            hf_procs_sel.extend(hf_unit.get("procedures") or [])

    by_procedure = merge_procedures(af_procs_sel, hf_procs_sel)
    total = sum(p["count"] for p in by_procedure)
    top = by_procedure[0] if by_procedure else None
    by_procedure = [
        {**p, "units": units_by_proc.get(p["key"], 0), "category": category_of_row(p["key"])} for p in by_procedure
    ]

    # Biểu đồ theo ngày = hồ sơ/ngày Auto Fill + Handfree (chỉ gộp HF khi khoảng đủ ngắn).
    af_daily = (
        await cutover.daily_dossier_counts(
            user_ids=ids,
            date_from=date_from,
            date_to=date_to,
            experience="autofill",
        )
        if ids else []
    )
    hf_daily = await fetch_handfree_daily(sel_units, date_from, date_to) if chosen else hf_daily_all
    by_day = merge_daily(af_daily, hf_daily)

    return {
        "scope": _scope_summary(resolved),
        **_selection(chosen),
        "range": {"from": dateFrom, "to": dateTo},
        "sources": {"autofill": True, "handfree": hf_ok},
        # Cách đếm hồ sơ đang áp cho khoảng đang xem (đổi mốc 15/9/2026) — FE hiện chú thích.
        "counting": cutover.counting_info(date_from, date_to),
        "kpis": {
            "dossiers": total,
            "requests": af_requests,
            "procedureTypes": len(by_procedure),
            "topProcedure": {"label": top["label"], "count": top["count"]} if top else None,
        },
        "byProcedure": by_procedure,
        "categories": CATEGORIES,
        "byDay": by_day,
        "units": unit_rows,
    }


_MAX_LOG_PROCEDURES = 5


def _log_procedures(value: object) -> list[str]:
    """Bộ lọc thủ tục của Nhật ký: các key nối bằng dấu phẩy, tối đa 5; trống = mọi thủ tục."""
    # Gọi hàm route trực tiếp (test, /export) thì tham số không truyền vẫn là đối tượng Query.
    if not isinstance(value, str):
        return []
    keys = list(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))
    if len(keys) > _MAX_LOG_PROCEDURES:
        raise AppError("TOO_MANY_PROCEDURES", f"Chỉ lọc tối đa {_MAX_LOG_PROCEDURES} thủ tục một lần.", 400)
    return keys


@router.get("/logs")
async def logs(
    user: dict = Depends(require_dashboard),
    dateFrom: str | None = Query(None),
    dateTo: str | None = Query(None),
    unit: str | None = Query(None),
    province: str | None = Query(None),
    status: Literal["all", "submitted", "unsubmitted"] = Query("all"),
    source: Literal["all", "autofill", "handfree"] = Query("all"),
    page: int = Query(1, ge=1),
    pageSize: int = Query(15, ge=1, le=100),
    procedure: str | None = Query(None, max_length=1000),
):
    """Nhật ký hồ sơ (mỗi HỒ SƠ = 1 dòng). KHÔNG PII, không thời lượng.

    Trước đây mỗi *lượt* điền/đính kèm là một dòng, nên một hồ sơ làm hai bước hiện thành hai
    dòng trùng tên thủ tục — số ở đầu bảng là số lượt chứ không phải số hồ sơ. Giờ đọc thẳng
    collection `dossiers`, nhờ đó có thêm mốc NỘP và phiếu đánh giá (hai thứ tầng trace không có).

    Gộp CẢ HAI trải nghiệm. Trước đây khóa cứng experience="autofill" từ thời Handfree còn nằm
    ở một backend riêng; giờ hai bên dùng chung Mongo nên khóa như vậy là nhật ký thiếu hẳn
    phần Trợ lý người dân, trong khi KPI ngay phía trên lại cộng cả hai — cùng một màn hình
    mà hai con số không khớp nhau.
    """
    procedures = _log_procedures(procedure)
    resolved = await _resolve(user, province)
    date_from, date_to = _range(dateFrom, dateTo)
    ids, _chosen = _resolve_user_ids(resolved, unit)
    unit_by_id = {u["unitId"]: u for u in resolved["units"]}
    # Hồ sơ của tổ dân phố thuộc xã cha: số liệu phía trên đã cộng dồn nên nhật ký cũng phải có.
    rollup = tdp_rollup.TdpRollup(await tdp_rollup.load_tdp_parents(), ids)

    result = await dossiers_repo.list_for_dashboard(
        user_ids=rollup.expand(ids), date_from=date_from, date_to=date_to,
        skip=(page - 1) * pageSize, limit=pageSize,
        experience=None if source == "all" else source,
        # "Đã hoàn thành" = đã bấm nộp — đúng tập mà thống kê đếm từ 15/9/2026.
        submitted=None if status == "all" else (status == "submitted"),
        procedures=procedures,
    )
    items = []
    for row in result["items"]:
        unit_id = rollup.unit(row["userId"])
        unit_meta = unit_by_id.get(unit_id) or {}
        items.append({
            "dossierId": row["dossierId"],
            "receivedAt": row["startedAt"],
            "submittedAt": row["submittedAt"],
            "submitCount": row["submitCount"],
            "unitId": unit_id,
            "unitName": unit_meta.get("xa") or unit_meta.get("name") or "—",
            "procedure": row["procedure"],
            "procedureLabel": row["procedureLabel"] or row["procedure"],
            "rating": row["rating"],
            "experience": row["experience"],
        })
    return {
        "scope": _scope_summary(resolved),
        "range": {"from": dateFrom, "to": dateTo},
        "source": source,
        "status": status,
        "items": items,
        "total": result["total"],
        "page": page,
        "pageSize": pageSize,
    }


@router.get("/ratings")
async def ratings(
    user: dict = Depends(require_dashboard),
    dateFrom: str | None = Query(None),
    dateTo: str | None = Query(None),
    unit: str | None = Query(None),
    province: str | None = Query(None),
):
    """Phiếu đánh giá của công dân trên hồ sơ ĐÃ NỘP trong kỳ (cả Auto Fill lẫn Handfree).

    Tổng phần trên theo đơn vị đang lọc; `units[]` luôn cho toàn phạm vi (giống `/summary`) và chỉ
    gồm đơn vị có hồ sơ đã nộp. Tài khoản xã/phường không xem được đơn vị khác → `units` rỗng.
    """
    resolved = await _resolve(user, province)
    date_from, date_to = _range(dateFrom, dateTo)
    all_units = resolved["units"]
    all_ids = [u["unitId"] for u in all_units]
    ids, chosen = _resolve_user_ids(resolved, unit)
    # Hồ sơ của tổ dân phố tính vào xã cha, như mọi con số khác của bảng thống kê.
    rollup = tdp_rollup.TdpRollup(await tdp_rollup.load_tdp_parents(), all_ids)
    rows = await dossier_stats.rating_counts(
        user_ids=rollup.expand(all_ids), date_from=date_from, date_to=date_to,
    )
    per_unit: dict[str, dict[str, int]] = {}
    dashboard_ratings.add_rows(per_unit, rows, rollup.unit)

    units = []
    if resolved["canViewUnits"]:
        for u in all_units:
            row = dashboard_ratings.summarize(per_unit.get(u["unitId"]))
            if row["submitted"]:
                units.append({"unitId": u["unitId"], "name": u["name"], "xa": u.get("xa"), **row})
        units.sort(key=lambda r: (-r["rated"], -r["submitted"], r["xa"] or "", r["name"] or ""))
    return {
        "scope": _scope_summary(resolved),
        **_selection(chosen),
        "range": {"from": dateFrom, "to": dateTo},
        **dashboard_ratings.summarize(dashboard_ratings.merge(per_unit, ids)),
        "units": units,
    }


@router.get("/ratings/export")
async def ratings_export(
    user: dict = Depends(require_dashboard),
    dateFrom: str | None = Query(None),
    dateTo: str | None = Query(None),
    unit: str | None = Query(None),
    province: str | None = Query(None),
):
    """Excel màn "Đánh giá công dân": cùng dữ liệu, phạm vi và bộ lọc với /ratings (khóa theo token)."""
    data = await ratings(user=user, dateFrom=dateFrom, dateTo=dateTo, unit=unit, province=province)
    surveys = await _surveys_in_scope(user, province, unit, dateFrom, dateTo)
    content = build_ratings_workbook(data, surveys)
    logger.info(
        "Xuất Excel đánh giá: user=%s role=%s scope=%s province=%s unit=%s",
        user.get("id"), user.get("role"), data["scope"]["scopeKind"], data["scope"]["province"], unit or "all",
    )
    quoted = urllib.parse.quote(ratings_filename(data))
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quoted}"},
    )


@router.get("/ratings/survey-images/info")
async def survey_images_info(
    user: dict = Depends(require_dashboard),
    dateFrom: str | None = Query(None),
    dateTo: str | None = Query(None),
    unit: str | None = Query(None),
    province: str | None = Query(None),
):
    """Số phiếu Mẫu 01 (Ninh Bình) cùng phạm vi + bộ lọc với /ratings — web hiện nút "Xuất ảnh phiếu" khi > 0."""
    account_ids = await _survey_account_ids(await _resolve(user, province), unit)
    date_from, date_to = _range(dateFrom, dateTo)
    count = await survey_store.count_for(user_ids=account_ids, date_from=date_from, date_to=date_to)
    return {"count": count, "cap": SURVEY_IMAGE_CAP}


async def _write_survey_zip(docs: list[dict]):
    """Ảnh từng phiếu (cũ → mới) vào một tệp .zip tạm. Phiếu chưa có ảnh lưu thì vẽ bù rồi lưu luôn.

    Đọc ảnh theo lô và ghi ra tệp tạm (tràn ra đĩa khi quá 16 MB) để kỳ dài không giữ cả nghìn ảnh trong RAM.
    """
    out = tempfile.SpooledTemporaryFile(max_size=16 * 1024 * 1024)
    written = drawn = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as archive:  # PNG đã nén, nén lại chỉ tốn CPU
        for start in range(0, len(docs), _SURVEY_IMAGE_BATCH):
            batch = docs[start:start + _SURVEY_IMAGE_BATCH]
            stored = await survey_store.images_for([str(doc["_id"]) for doc in batch])
            for index, doc in enumerate(batch, start=start + 1):
                png = stored.get(str(doc["_id"]))
                if png is None:
                    png = await survey_store.render_image(doc)
                    if png is None:
                        continue
                    drawn += 1
                    await survey_store.store_image(str(doc["_id"]), png)
                archive.writestr(survey_image.zip_entry_name(index, doc), png)
                written += 1
    size = out.tell()
    out.seek(0)
    return out, size, written, drawn


def _iter_file(handle, chunk: int = 1024 * 1024):
    try:
        while data := handle.read(chunk):
            yield data
    finally:
        handle.close()


@router.get("/ratings/survey-images")
async def survey_images_export(
    user: dict = Depends(require_dashboard),
    dateFrom: str | None = Query(None),
    dateTo: str | None = Query(None),
    unit: str | None = Query(None),
    province: str | None = Query(None),
):
    """Tệp .zip ảnh toàn bộ phiếu Mẫu 01 đã điền, cùng phạm vi + bộ lọc với /ratings (khóa theo token).

    Tối đa SURVEY_IMAGE_CAP phiếu một lần — nhiều hơn thì báo chọn kỳ ngắn hơn thay vì cắt bớt âm thầm.
    """
    resolved = await _resolve(user, province)
    account_ids = await _survey_account_ids(resolved, unit)
    _, chosen = _resolve_user_ids(resolved, unit)
    date_from, date_to = _range(dateFrom, dateTo)
    docs = await survey_store.list_for(user_ids=account_ids, date_from=date_from, date_to=date_to,
                                       limit=SURVEY_IMAGE_CAP + 1)
    if not docs:
        raise AppError("NO_SURVEY_MAU01", "Không có phiếu đánh giá Mẫu 01 nào trong kỳ và đơn vị đang chọn.", 404)
    if len(docs) > SURVEY_IMAGE_CAP:
        raise AppError(
            "SURVEY_IMAGE_TOO_MANY",
            f"Kỳ đang chọn có hơn {SURVEY_IMAGE_CAP:,} phiếu Mẫu 01".replace(",", ".")
            + " — chọn khoảng ngày ngắn hơn rồi xuất lại.",
            422,
        )
    handle, size, written, drawn = await _write_survey_zip(docs)
    if not written:
        handle.close()
        raise AppError("SURVEY_IMAGE_FAILED", "Không tạo được ảnh phiếu — vui lòng thử lại sau.", 500)
    data = {"scope": _scope_summary(resolved), **_selection(chosen), "range": {"from": dateFrom, "to": dateTo}}
    filename = export_filename(data).replace("Thong ke ho so", "Anh phieu Mau 01", 1).removesuffix(".xlsx") + ".zip"
    logger.info(
        "Xuất ảnh phiếu Mẫu 01: user=%s role=%s scope=%s unit=%s phieu=%d ve_bu=%d bytes=%d",
        user.get("id"), user.get("role"), resolved["scopeKind"], unit or "all", written, drawn, size,
    )
    return StreamingResponse(
        _iter_file(handle),
        media_type="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(filename)}",
            "Content-Length": str(size),
        },
    )


@router.get("/export")
async def export(
    user: dict = Depends(require_dashboard),
    dateFrom: str | None = Query(None),
    dateTo: str | None = Query(None),
    unit: str | None = Query(None),
    province: str | None = Query(None),
    view: Literal["overview", "units", "procedures", "logs"] | None = Query(None),
    status: Literal["all", "submitted", "unsubmitted"] = Query("all"),
    source: Literal["all", "autofill", "handfree"] = Query("all"),
    category: str | None = Query(None, max_length=40),
    procedure: str | None = Query(None, max_length=1000),
):
    """Xuất Excel thống kê từ dữ liệu đã gộp AF+HF. Tỉnh: 4 sheet (kèm Theo đơn vị); xã/phường: 3 sheet.

    `view` = tab đang xem → chỉ sheet của tab đó (web bản cũ không gửi → đủ các sheet như trước).
    Nhật ký hồ sơ (cả Auto Fill lẫn Handfree) đưa vào sheet cuối. Ghi log mỗi lượt xuất để
    phục vụ audit.
    """
    procedures = _log_procedures(procedure)
    data = await summary(user=user, dateFrom=dateFrom, dateTo=dateTo, unit=unit, province=province)
    if view == "units" and not data["scope"]["canViewUnits"]:
        raise AppError("UNIT_OUT_OF_SCOPE", "Tài khoản không xem được số liệu theo đơn vị.", 403)
    # Tab Theo thủ tục đang lọc một loại → sheet chỉ gồm thủ tục loại đó, tỷ trọng tính trong loại.
    if view == "procedures" and category:
        data["byProcedure"] = [p for p in data["byProcedure"] if p.get("category") == category]

    # Nhật ký hồ sơ cho sheet cuối: lấy theo đúng phạm vi đang xuất (đơn vị đang chọn hoặc toàn bộ).
    units = data.get("units") or []
    chosen = data.get("selectedUnits") or []
    ids = [u["unitId"] for u in chosen] or [u["unitId"] for u in units]
    date_from, date_to = _range(dateFrom, dateTo)
    unit_by_id = {u["unitId"]: u for u in units}
    rollup = tdp_rollup.TdpRollup(await tdp_rollup.load_tdp_parents(), ids)
    # Cùng nguồn với /logs — file xuất ra phải khớp đúng thứ cán bộ đang nhìn trên màn hình.
    # Tab khác Nhật ký không cần sheet nhật ký → bỏ hẳn truy vấn (có thể tới hàng chục nghìn dòng).
    log_res = await dossiers_repo.list_for_dashboard(
        user_ids=rollup.expand(ids),
        date_from=date_from,
        date_to=date_to,
        skip=0,
        limit=_EXPORT_LOG_CAP,
        # Hàm dùng chung phân trang màn hình chặn 100 dòng/lần → file phải truyền trần riêng, không thì
        # kỳ dài chỉ ra 100 hồ sơ mới nhất.
        max_limit=_EXPORT_LOG_CAP,
        # Cùng bộ lọc Trạng thái / Nguồn của tab Nhật ký (mặc định gộp cả hai nguồn, mọi trạng thái).
        experience=None if source == "all" else source,
        submitted=None if status == "all" else (status == "submitted"),
        procedures=procedures,
    ) if view in (None, "logs") else {"items": [], "total": 0}
    logs = [
        {
            "dossierId": row["dossierId"],
            "receivedAt": row["startedAt"],
            "submittedAt": row["submittedAt"],
            "unitName": (unit_by_id.get(rollup.unit(row["userId"])) or {}).get("xa")
            or (unit_by_id.get(rollup.unit(row["userId"])) or {}).get("name")
            or "—",
            "procedureLabel": row["procedureLabel"] or row["procedure"],
            "rating": row["rating"],
            "experience": row["experience"],
        }
        for row in log_res["items"]
    ]

    # Phiếu Mẫu 01 đi kèm file đủ sheet và file của tab Tổng quan (tab khác chỉ xuất đúng sheet của tab).
    surveys = await _surveys_in_scope(user, province, unit, dateFrom, dateTo) if view in (None, "overview") else []
    content = build_dashboard_workbook(data, logs, view, logs_total=int(log_res.get("total") or 0), surveys=surveys)
    filename = export_filename(data, view)
    logger.info(
        "Xuất Excel dashboard: user=%s role=%s scope=%s province=%s unit=%s view=%s log_rows=%s",
        user.get("id"), user.get("role"), data["scope"]["scopeKind"], data["scope"]["province"],
        unit or "all", view or "all", len(logs),
    )
    quoted = urllib.parse.quote(filename)
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quoted}"},
    )
