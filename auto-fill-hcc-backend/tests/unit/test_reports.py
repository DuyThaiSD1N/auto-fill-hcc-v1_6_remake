import io
from datetime import datetime, timezone

import pytest
from openpyxl import load_workbook

from app.core.errors import AppError
from app.reports import service as report_service
from app.reports.excel import build_daily_excel, build_excel
from app.reports.router import _content_disposition
from app.reports.schemas import ExcelExportRequest
from app.reports.service import build_options, select_accounts
from app.traces import repo as traces_repo
from app.traces.date_range import parse_stats_range


def _account(
    account_id: str,
    username: str,
    *,
    xa: str,
    tinh: str,
    name: str | None = None,
    role: str = "commune",
) -> dict:
    return {
        "_id": account_id,
        "username": username,
        "name": name,
        "xa": xa,
        "tinh": tinh,
        "role": role,
    }


def test_report_options_only_lists_provinces_present_in_accounts_and_merges_legacy_names():
    result = build_options([
        _account("u1", "tanphong", xa="Tân Phong", tinh="Lai Châu"),
        _account("u2", "taleng", xa="Tả Lèng", tinh="Tỉnh Lai Châu"),
        _account("u3", "legacy", xa="Đơn vị cũ", tinh="Tỉnh chưa có trong danh mục"),
        {"_id": "u4", "username": "no-place", "role": "user"},
        _account("u5", "tester", xa="Tân Phong", tinh="Lai Châu", role="user"),
    ])

    provinces = {item["value"]: item for item in result["provinces"]}
    assert provinces == {
        "Tỉnh Lai Châu": {
            "value": "Tỉnh Lai Châu",
            "label": "Tỉnh Lai Châu",
            "accountCount": 3,
            "officialAccountCount": 2,
        },
        "Tỉnh chưa có trong danh mục": {
            "value": "Tỉnh chưa có trong danh mục",
            "label": "Tỉnh chưa có trong danh mục",
            "accountCount": 1,
            "officialAccountCount": 1,
        },
    }
    assert len(result["accounts"]) == 5
    assert result["accounts"][0]["tinh"] == "Tỉnh Lai Châu"


def test_select_accounts_by_province_or_exact_account_ids():
    accounts = [
        _account("u1", "tanphong", xa="Tân Phong", tinh="Lai Châu"),
        _account("u2", "taleng", xa="Tả Lèng", tinh="Tỉnh Lai Châu"),
        _account("u3", "songlieu", xa="Song Liễu", tinh="Bắc Ninh"),
    ]
    province_body = ExcelExportRequest(
        dateFrom="2026-08-11",
        dateTo="2026-08-11",
        selectionMode="province",
        province="Tỉnh Lai Châu",
    )
    account_body = ExcelExportRequest(
        dateFrom="2026-08-11",
        dateTo="2026-08-11",
        selectionMode="accounts",
        accountIds=["u3", "u1", "u3"],
    )

    assert [item["_id"] for item in select_accounts(accounts, province_body)] == ["u1", "u2"]
    assert [item["_id"] for item in select_accounts(accounts, account_body)] == ["u3", "u1"]
    # Cờ này chỉ có nghĩa ở chế độ theo tỉnh; chọn đích danh tài khoản không bị đổi phạm vi.
    assert [
        item["_id"]
        for item in select_accounts(accounts, account_body.model_copy(update={"officialOnly": True}))
    ] == ["u3", "u1"]

    missing_body = account_body.model_copy(update={"accountIds": ["deleted-user"]})
    with pytest.raises(AppError) as exc:
        select_accounts(accounts, missing_body)
    assert exc.value.error == "REPORT_ACCOUNT_NOT_FOUND"


def test_official_only_province_keeps_hcc_roles_and_excludes_admin_user_and_legacy():
    accounts = [
        _account("u-commune", "commune", xa="Tân Phong", tinh="Lai Châu", role="commune"),
        _account("u-province", "province", xa="Tân Phong", tinh="Lai Châu", role="province"),
        _account("u-user", "tester", xa="Tân Phong", tinh="Lai Châu", role="user"),
        _account("u-admin", "admin", xa="Tân Phong", tinh="Lai Châu", role="admin"),
        {"_id": "u-legacy", "username": "legacy", "xa": "Tân Phong", "tinh": "Lai Châu"},
    ]
    all_body = ExcelExportRequest(
        dateFrom="2026-08-11",
        dateTo="2026-08-11",
        selectionMode="province",
        province="Tỉnh Lai Châu",
    )
    official_body = all_body.model_copy(update={"officialOnly": True})

    assert [item["_id"] for item in select_accounts(accounts, all_body)] == [
        "u-commune",
        "u-province",
        "u-user",
        "u-admin",
        "u-legacy",
    ]
    assert [item["_id"] for item in select_accounts(accounts, official_body)] == [
        "u-commune",
        "u-province",
    ]


def test_official_only_province_reports_clear_error_when_no_hcc_account():
    accounts = [
        _account("u-user", "tester", xa="Song Liễu", tinh="Bắc Ninh", role="user"),
        _account("u-admin", "admin", xa="Song Liễu", tinh="Bắc Ninh", role="admin"),
    ]
    body = ExcelExportRequest(
        dateFrom="2026-08-11",
        dateTo="2026-08-11",
        selectionMode="province",
        province="Tỉnh Bắc Ninh",
        officialOnly=True,
    )

    with pytest.raises(AppError) as exc:
        select_accounts(accounts, body)
    assert exc.value.error == "REPORT_PROVINCE_OFFICIAL_EMPTY"
    assert "hành chính công" in exc.value.message


def test_daily_summary_rejects_named_non_hcc_accounts():
    accounts = [
        _account("u-hcc", "hcc", xa="Bắc Giang", tinh="Bắc Ninh", role="commune"),
        _account("u-test", "tester", xa="Bắc Giang", tinh="Bắc Ninh", role="user"),
    ]
    body = ExcelExportRequest(
        dateFrom="2026-08-18",
        dateTo="2026-08-19",
        selectionMode="accounts",
        accountIds=["u-hcc", "u-test"],
        reportLayout="daily_summary",
    )

    with pytest.raises(AppError) as exc:
        select_accounts(accounts, body)

    assert exc.value.error == "REPORT_DAILY_OFFICIAL_ONLY"


def test_excel_has_one_safe_unique_sheet_per_account_including_empty_account():
    date_from, date_to = parse_stats_range("2026-08-11", "2026-08-11")
    accounts = [
        _account("u1", "songlieu-a", xa="Xã không dùng 1", tinh="Bắc Ninh", name="HCC Song/Liễu"),
        _account("u2", "songlieu-b", xa="Xã không dùng 2", tinh="Tỉnh Bắc Ninh", name="HCC Song?Liễu"),
    ]
    stats = {
        "wards": [
            {
                "userId": "u1",
                "procedures": [{"key": "chung-thuc-ban-sao", "label": "Tên cũ", "count": 3}],
            }
        ]
    }

    content = build_excel(
        accounts=accounts,
        stats=stats,
        date_from=date_from,
        date_to=date_to,
    )
    workbook = load_workbook(io.BytesIO(content))

    assert workbook.sheetnames == ["HCC Song-Liễu", "HCC Song-Liễu (2)"]
    first = workbook[workbook.sheetnames[0]]
    second = workbook[workbook.sheetnames[1]]
    assert first["A2"].value == "Đơn vị: HCC Song/Liễu"
    assert first["A3"].value == "Địa bàn: Xã không dùng 1 · Bắc Ninh"
    assert first["A4"].value == "Từ ngày 11/08/2026 đến hết ngày 11/08/2026 (giờ Việt Nam)"
    assert all("Tài khoản:" not in str(first.cell(row=row, column=1).value) for row in range(1, 8))
    assert first["A7"].value == "STT"
    assert first["F8"].value == 3
    assert first["F9"].value == 3
    assert second["A8"].value == "Không có hồ sơ trong khoảng thời gian đã chọn."
    assert second["F9"].value == 0


def test_daily_excel_has_one_matrix_sheet_with_account_day_and_total_columns():
    date_from, date_to = parse_stats_range("2026-08-18", "2026-08-19")
    accounts = [
        _account(
            "u1", "hccpbacgiang", xa="Phường Bắc Giang", tinh="Bắc Ninh",
            name="Phường Bắc Giang",
        ),
        _account(
            "u2", "hiephoa_bacninh", xa="Xã Hiệp Hòa", tinh="Bắc Ninh",
            name="Xã Hiệp Hoà",
        ),
    ]
    content = build_daily_excel(
        accounts=accounts,
        daily_counts=[
            {"userId": "u1", "date": "2026-08-18", "count": 58},
            {"userId": "u1", "date": "2026-08-19", "count": 51},
            {"userId": "u2", "date": "2026-08-18", "count": 26},
            {"userId": "u2", "date": "2026-08-19", "count": 92},
        ],
        date_from=date_from,
        date_to=date_to,
    )
    workbook = load_workbook(io.BytesIO(content), data_only=False)
    worksheet = workbook["Tổng hợp theo ngày"]

    assert workbook.sheetnames == ["Tổng hợp theo ngày"]
    assert [worksheet.cell(row=4, column=column).value for column in range(1, 6)] == [
        "STT", "ĐƠN VỊ", "NGÀY 18/08", "NGÀY 19/08", "TỔNG",
    ]
    assert [worksheet.cell(row=5, column=column).value for column in range(1, 6)] == [
        1, "Phường Bắc Giang", 58, 51, 109,
    ]
    assert [worksheet.cell(row=6, column=column).value for column in range(1, 6)] == [
        2, "Xã Hiệp Hoà", 26, 92, 118,
    ]
    assert worksheet["C7"].value == "=SUM(C5:C6)"
    assert worksheet["E7"].value == "=SUM(E5:E6)"
    assert worksheet.freeze_panes == "C5"
    assert worksheet.sheet_view.showGridLines is None


@pytest.mark.asyncio
async def test_report_stats_query_uses_exact_user_ids_and_half_open_date_range(monkeypatch):
    captured: dict = {}

    class AggregateResult:
        async def to_list(self, *, length: int):
            captured["length"] = length
            return []

    class Traces:
        def aggregate(self, pipeline, *, allowDiskUse: bool):
            captured["pipeline"] = pipeline
            captured["allowDiskUse"] = allowDiskUse
            return AggregateResult()

    class Database:
        traces = Traces()

    monkeypatch.setattr(traces_repo, "get_db", lambda: Database())
    start = datetime(2026, 8, 10, 17, tzinfo=timezone.utc)
    end = datetime(2026, 8, 11, 17, tzinfo=timezone.utc)

    result = await traces_repo.stats_by_user_ids(
        user_ids=["u1", "u2", "u1"],
        date_from=start,
        date_to=end,
    )

    assert captured["pipeline"][0] == {
        "$match": {
            "$and": [
                {
                    "user_id": {"$in": ["u1", "u2"]},
                    "created_at": {"$gte": start, "$lt": end},
                },
                {"$or": [
                    {"experience": "autofill"},
                    {"experience": {"$exists": False}},
                    {"experience": None},
                ]},
            ],
        }
    }
    assert captured["allowDiskUse"] is True
    assert result["totalDossiers"] == 0


@pytest.mark.asyncio
async def test_export_service_selects_accounts_queries_stats_and_returns_named_workbook(monkeypatch):
    accounts = [
        _account("u1", "tanphong", xa="Tân Phong", tinh="Lai Châu", name="HCC Phường Tân Phong"),
        _account("u2", "taleng", xa="Tả Lèng", tinh="Tỉnh Lai Châu", name="HCC Xã Tả Lèng"),
    ]
    captured: dict = {}

    async def fake_accounts():
        return accounts

    async def fake_stats(*, user_ids, date_from, date_to, experience):
        captured.update({
            "user_ids": user_ids,
            "date_from": date_from,
            "date_to": date_to,
            "experience": experience,
        })
        return {"wards": []}

    async def no_data_day(*_args):
        return None

    monkeypatch.setattr(report_service, "_all_accounts", fake_accounts)
    monkeypatch.setattr(report_service.traces_repo, "stats_by_user_ids", fake_stats)
    monkeypatch.setattr(report_service, "_first_data_day", no_data_day)
    body = ExcelExportRequest(
        dateFrom="2026-08-11",
        dateTo="2026-08-11",
        selectionMode="province",
        province="Tỉnh Lai Châu",
        officialOnly=True,
    )

    content, filename = await report_service.export_excel(body)
    workbook = load_workbook(io.BytesIO(content))

    assert captured["user_ids"] == ["u1", "u2"]
    assert captured["experience"] == "autofill"
    assert captured["date_from"] == datetime(2026, 8, 10, 17, tzinfo=timezone.utc)
    assert captured["date_to"] == datetime(2026, 8, 11, 17, tzinfo=timezone.utc)
    assert workbook.sheetnames == ["HCC Phường Tân Phong", "HCC Xã Tả Lèng"]
    assert filename == "[Lai Châu] Báo cáo hồ sơ ngày 11-08-2026.xlsx"


@pytest.mark.asyncio
async def test_export_service_builds_daily_summary_without_using_detail_stats(monkeypatch):
    accounts = [
        _account(
            "u1", "hccpbacgiang", xa="Phường Bắc Giang", tinh="Bắc Ninh",
            name="Phường Bắc Giang",
        ),
    ]
    captured: dict = {}

    async def fake_accounts():
        return accounts

    async def fake_daily(*, user_ids, date_from, date_to, experience):
        captured.update({
            "user_ids": user_ids,
            "date_from": date_from,
            "date_to": date_to,
            "experience": experience,
        })
        return [{"userId": "u1", "date": "2026-08-18", "count": 58}]

    async def detail_must_not_run(**_kwargs):
        raise AssertionError("daily summary must not query detail stats")

    async def fake_handfree_daily(selected_accounts, selected_body):
        assert selected_accounts == accounts
        assert selected_body.reportLayout == "daily_summary"
        return {
            "source": "handfree",
            "units": [{
                "unitKey": "thanh pho bac ninh::phuong bac giang",
                "dailyCounts": [{"date": "2026-08-18", "count": 7}],
            }],
        }

    monkeypatch.setattr(report_service, "_all_accounts", fake_accounts)
    monkeypatch.setattr(report_service.traces_repo, "daily_dossier_counts_by_user_ids", fake_daily)
    monkeypatch.setattr(report_service.traces_repo, "stats_by_user_ids", detail_must_not_run)
    monkeypatch.setattr(report_service, "fetch_handfree_daily_stats", fake_handfree_daily)
    body = ExcelExportRequest(
        dateFrom="2026-08-18",
        dateTo="2026-08-18",
        selectionMode="accounts",
        accountIds=["u1"],
        reportLayout="daily_summary",
    )

    content, filename = await report_service.export_excel(body)
    workbook = load_workbook(io.BytesIO(content))

    assert captured["user_ids"] == ["u1"]
    assert captured["experience"] == "autofill"
    assert workbook.sheetnames == ["Tổng hợp theo ngày"]
    assert workbook["Tổng hợp theo ngày"]["C5"].value == 65
    assert filename == "[Phường Bắc Giang] Tổng hợp hồ sơ ngày 18-08-2026.xlsx"


@pytest.mark.asyncio
async def test_tu_ngay_som_hon_ngay_co_ho_so_thi_ky_bao_cao_bat_dau_tu_ngay_co_so_lieu(monkeypatch):
    """Chọn từ 01/04 mà hồ sơ đầu tiên (Auto Fill hoặc Handfree) ngày 20/10 → tiêu đề, truy vấn, tên file từ 20/10."""
    accounts = [_account("u1", "banbo", xa="Xã Bản Bo", tinh="Tỉnh Lai Châu", name="HCC Xã Bản Bo")]
    captured: dict = {}

    async def fake_accounts():
        return accounts

    async def fake_daily(*, user_ids, date_from, date_to, experience):
        day = "2026-10-20" if experience == "handfree" else "2026-11-02"
        return [{"userId": "u1", "date": day, "count": 3}, {"userId": "u1", "date": "2026-09-01", "count": 0}]

    async def fake_stats(*, user_ids, date_from, date_to, experience):
        captured["date_from"] = date_from
        return {"wards": []}

    monkeypatch.setattr(report_service, "_all_accounts", fake_accounts)
    monkeypatch.setattr(report_service.cutover, "daily_dossier_counts", fake_daily)
    monkeypatch.setattr(report_service.cutover, "dossier_stats", fake_stats)
    body = ExcelExportRequest(dateFrom="2026-04-01", dateTo="2026-12-07", selectionMode="accounts", accountIds=["u1"])

    content, filename = await report_service.export_excel(body)
    sheet = load_workbook(io.BytesIO(content))["HCC Xã Bản Bo"]

    assert sheet["A4"].value == "Từ ngày 20/10/2026 đến hết ngày 07/12/2026 (giờ Việt Nam)"
    assert captured["date_from"] == datetime(2026, 10, 19, 17, tzinfo=timezone.utc)
    assert filename == "[HCC Xã Bản Bo] Báo cáo hồ sơ từ 20-10-2026 đến 07-12-2026.xlsx"


def test_report_filename_is_clear_for_range_combined_and_account_selection():
    province_body = ExcelExportRequest(
        dateFrom="2026-08-20",
        dateTo="2026-08-25",
        selectionMode="province",
        province="Tỉnh Bắc Ninh",
        includeHandfree=True,
    )
    one_account_body = ExcelExportRequest(
        dateFrom="2026-08-25",
        dateTo="2026-08-25",
        selectionMode="accounts",
        accountIds=["u1"],
    )
    multiple_accounts_body = one_account_body.model_copy(
        update={"accountIds": ["u1", "u2", "u3"]}
    )

    assert report_service._filename(province_body, []) == (
        "[Bắc Ninh] Báo cáo hồ sơ tổng hợp từ 20-08-2026 đến 25-08-2026.xlsx"
    )
    assert report_service._filename(one_account_body, [{
        "name": "HCC Phường Hải Châu",
        "username": "hccphuonghaichau",
    }]) == "[HCC Phường Hải Châu] Báo cáo hồ sơ ngày 25-08-2026.xlsx"
    assert report_service._filename(multiple_accounts_body, [{}, {}, {}]) == (
        "[3 tài khoản] Báo cáo hồ sơ ngày 25-08-2026.xlsx"
    )


def test_report_download_header_carries_utf8_filename_and_ascii_fallback():
    header = _content_disposition("[Bắc Ninh] Báo cáo hồ sơ ngày 25-08-2026.xlsx")

    assert header.startswith(
        'attachment; filename="[Bac Ninh] Bao cao ho so ngay 25-08-2026.xlsx"; '
        "filename*=UTF-8''"
    )
    assert "%5BB%E1%BA%AFc%20Ninh%5D%20B%C3%A1o%20c%C3%A1o" in header
    assert "\r" not in header and "\n" not in header


def test_ma_thu_tuc_key_cu_va_bien_the_tinh_lay_ma_goc():
    from app.reports.excel import _procedure_rows

    rows = _procedure_rows(
        [{"key": "ho-tro-mai-tang", "count": 2}, {"key": "ho-tro-mai-tang-1116910", "count": 3},
         {"key": "dang-ky-dat-dai-lan-dau-tuyen-quang-ilis", "count": 1}],
    )
    by_ma = {row["ma"]: row for row in rows}
    assert by_ma["1.116910"]["total"] == 5 and len(rows) == 2
    assert by_ma["1.013978"]["total"] == 1


def test_thu_tuc_tach_quy_trinh_gop_mot_dong_ten_day_du():
    from app.reports.excel import _procedure_rows

    rows = _procedure_rows([{"key": "sua-chua-cai-tao-gpxd-nha-o-rieng-le", "count": 1},
                            {"key": "sua-chua-cai-tao-gpxd-cong-trinh", "count": 2}])
    assert len(rows) == 1 and rows[0]["ma"] == "1.013229" and rows[0]["total"] == 3
    assert rows[0]["ten"].endswith("cấp III, cấp IV và nhà ở riêng lẻ")
