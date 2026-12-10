"""Bù lần nộp bị bỏ của hồ sơ chứng thực Auto Fill lặp nhiều lượt tách tab trên cùng một khóa hồ sơ.

Từ 24/11 `/dossiers/submit-click` chỉ nhận số lần nộp = số tab của lượt đính kèm CUỐI. Tab gốc giữ nguyên khóa qua
nhiều lượt tách (một bộ giấy làm nhiều bản: mỗi lượt mở N tab mới = N hồ sơ mới trên cổng), nên từ lượt thứ hai mọi cú
bấm nộp bị bỏ im lặng — thống kê đếm mỗi lần nộp của nhóm này là một hồ sơ nên thiếu hẳn số hồ sơ.

Cú bấm bị bỏ không được lưu ở đâu → tái tạo: lượt tách nào đã chạm hạn mức cũ (số lần nộp đã có ≥ số tab của lượt)
mà nhận ít lần nộp hơn số tab thì bù cho đủ số tab, giờ nộp = giờ lượt đính + 1 phút, mỗi tab cách 10 giây (không
vượt sang lượt kế). Bỏ qua lượt bị đính lại ngay (lượt kế cùng dung lượng, cùng số tệp, cách < 60 giây — lượt hỏng).

Sự kiện mang id "backfill-quota:<request_id>:<k>", source "click"; bản gốc (submit_count, submit_clicked_at) cất vào
`submit_quota_backfill` để --revert. Chạy lại không ghi đôi.

Chạy trong container backend:
    python -m scripts.bu_lan_nop_tach_tab_lap                          # chạy thử: in số liệu
    python -m scripts.bu_lan_nop_tach_tab_lap --tu 2026-11-24 --den 2026-12-09 --ho-so <id>
    python -m scripts.bu_lan_nop_tach_tab_lap --truoc "2026-12-09 15:52" --apply   # mốc = trước giờ deploy bản sửa
    python -m scripts.bu_lan_nop_tach_tab_lap --revert [--apply]
"""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone

from app.db.mongo import close, connect, get_db

VN = timezone(timedelta(hours=7))
CHUNG_THUC = ["chung-thuc-ban-sao", "chung-thuc-chu-ky", "chung-thuc-chu-ky-nguoi-dich-ctv"]
ID_PREFIX = "backfill-quota:"
BACKUP = "submit_quota_backfill"
GAP = timedelta(minutes=20)  # app.dossiers.repo.AUTOFILL_SUBMIT_GAP
RETRY_WITHIN = timedelta(seconds=60)


def _vn_day(value: str, end: bool = False) -> datetime:
    day = datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=VN)
    if end:
        day += timedelta(days=1)
    return day.astimezone(timezone.utc).replace(tzinfo=None)


def _missing(lots: list[dict], events: list[datetime], before: datetime | None = None) -> tuple[list[dict], int]:
    """[{request_id, at, count, until}] cần bù + số lượt bỏ qua vì bị đính lại ngay."""
    out, retries, so_far = [], 0, 0
    for i, lot in enumerate(lots):
        nxt = lots[i + 1] if i + 1 < len(lots) else None
        until = nxt["at"] if nxt else None
        got = sum(1 for t in events if t >= lot["at"] and (until is None or t < until))
        k = lot["k"]
        # Lượt từ `before` trở đi chạy trên bản BE đã sửa (cú bấm được ghi) hoặc còn đang nộp dở → không bù.
        if (i and lot["split"] and so_far >= k - got and got < k and (before is None or lot["at"] < before)):
            if nxt and nxt["bytes"] == lot["bytes"] and nxt["k"] == k and nxt["at"] - lot["at"] < RETRY_WITHIN:
                retries += 1
            else:
                out.append({"request_id": lot["request_id"], "at": lot["at"], "count": k - got, "until": until})
        so_far += got
    return out, retries


def _new_events(fill: dict) -> list[dict]:
    start = fill["at"] + timedelta(minutes=1)
    step = timedelta(seconds=10)
    if fill["until"] is not None:
        room = fill["until"] - timedelta(seconds=5) - fill["at"]
        start = fill["at"] + min(timedelta(minutes=1), room / 2)
        step = min(step, (fill["until"] - timedelta(seconds=5) - start) / max(fill["count"], 1))
    return [{"at": start + step * j, "id": f"{ID_PREFIX}{fill['request_id']}:{j + 1}", "source": "click",
             "host": "dichvucongnganhtuphap.moj.gov.vn"} for j in range(fill["count"])]


def _last_submit(events: list[datetime]) -> datetime | None:
    """Mốc nộp cuối theo luật khoảng nghỉ: dừng ở lần nộp ngay trước khoảng nghỉ dài hơn GAP."""
    last = None
    for t in sorted(events):
        if last is not None and t - last > GAP:
            break
        last = t
    return last


async def run(args) -> None:
    db = get_db()
    if args.revert:
        query = {BACKUP: {"$exists": True}}
        if args.ho_so:
            query["_id"] = args.ho_so
        docs = await db.dossiers.find(query, {BACKUP: 1}).to_list(None)
        print("hồ sơ sẽ trả lại:", len(docs), "· sự kiện gỡ:", sum(len(d[BACKUP].get("ids") or []) for d in docs))
        if args.apply:
            for d in docs:
                b = d[BACKUP]
                await db.dossiers.update_one({"_id": d["_id"]}, {
                    "$pull": {"submit_events": {"id": {"$regex": f"^{ID_PREFIX}"}}},
                    "$set": {"submit_count": b["submit_count"], "submit_clicked_at": b["submit_clicked_at"]},
                    "$unset": {BACKUP: ""},
                })
            print("đã trả lại.")
        return

    match = {"experience": "autofill", "procedure": {"$in": CHUNG_THUC}, BACKUP: {"$exists": False},
             "started_at": {"$gte": _vn_day(args.tu)}}
    if args.den:
        match["started_at"]["$lt"] = _vn_day(args.den, end=True)
    if args.ho_so:
        match = {"_id": args.ho_so, "experience": "autofill", BACKUP: {"$exists": False}}
    docs = await db.dossiers.find(match, {"procedure": 1, "province": 1, "ward": 1, "submit_events": 1,
                                          "submit_count": 1, "submit_clicked_at": 1, "started_at": 1}).to_list(None)
    before = (datetime.strptime(args.truoc, "%Y-%m-%d %H:%M").replace(tzinfo=VN).astimezone(timezone.utc)
              .replace(tzinfo=None) if args.truoc else None)
    by_unit, by_day, by_proc = Counter(), Counter(), Counter()
    touched = added = retries_total = 0
    for d in docs:
        traces = await db.traces.find({"dossier_id": d["_id"], "kind": "attach"},
                                      {"request_id": 1, "created_at": 1, "dossier_ids": 1, "split": 1,
                                       "total_bytes": 1}).sort("created_at", 1).to_list(None)
        if len(traces) < 2:
            continue
        lots = [{"request_id": t.get("request_id") or str(t["_id"]), "at": t["created_at"],
                 "k": max(len(t.get("dossier_ids") or []), 1), "split": t.get("split") is True,
                 "bytes": t.get("total_bytes")} for t in traces]
        events = [e["at"] for e in d.get("submit_events") or [] if isinstance(e.get("at"), datetime)]
        fills, retries = _missing(lots, events, before)
        retries_total += retries
        if not fills:
            continue
        new = [e for f in fills for e in _new_events(f)]
        touched += 1
        added += len(new)
        by_unit[f"{d.get('ward')} · {d.get('province')}"] += len(new)
        by_proc[d.get("procedure")] += len(new)
        for e in new:
            by_day[e["at"].replace(tzinfo=timezone.utc).astimezone(VN).strftime("%Y-%m-%d")] += 1
        if args.ho_so:
            for f in fills:
                print("  lượt", f["request_id"], f["at"].replace(tzinfo=timezone.utc).astimezone(VN).strftime("%H:%M"),
                      "bù", f["count"])
        if args.apply:
            last = _last_submit(events + [e["at"] for e in new])
            await db.dossiers.update_one({"_id": d["_id"], BACKUP: {"$exists": False}}, {
                "$set": {BACKUP: {"submit_count": d.get("submit_count"),
                                  "submit_clicked_at": d.get("submit_clicked_at"),
                                  "ids": [e["id"] for e in new], "at": datetime.now(timezone.utc)},
                         "submit_clicked_at": last},
                "$inc": {"submit_count": len(new)},
                "$push": {"submit_events": {"$each": new, "$sort": {"at": 1}}},
            })
    print(f"hồ sơ xét: {len(docs)} · hồ sơ bù: {touched} · lần nộp bù: {added} · lượt bỏ qua vì đính lại ngay: "
          f"{retries_total}")
    print("theo thủ tục:", dict(by_proc))
    print("theo ngày:", dict(sorted(by_day.items())))
    print("theo đơn vị:")
    for unit, n in by_unit.most_common():
        print(f"  {n:5d}  {unit}")
    print("ĐÃ GHI." if args.apply else "Chạy thử — thêm --apply để ghi.")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--tu", default="2026-11-24", help="ngày VN bắt đầu hồ sơ (YYYY-MM-DD)")
    p.add_argument("--den", default="", help="ngày VN cuối (YYYY-MM-DD)")
    p.add_argument("--truoc", default="", help="giờ VN 'YYYY-MM-DD HH:MM': chỉ bù lượt đính trước mốc này")
    p.add_argument("--ho-so", default="", help="chỉ một hồ sơ")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--revert", action="store_true")
    asyncio.run(_main(p.parse_args()))


async def _main(args) -> None:
    connect()
    try:
        await run(args)
    finally:
        close()


if __name__ == "__main__":
    main()
