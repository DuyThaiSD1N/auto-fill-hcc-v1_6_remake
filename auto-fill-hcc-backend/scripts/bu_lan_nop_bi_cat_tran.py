"""Bù lần nộp bị cắt khỏi `submit_events` khi mảng chạm trần cũ 50 sự kiện.

`add_submit_event` cộng `submit_count` rồi `$push … $slice: -50` → hồ sơ quá 50 lần nộp mất các sự kiện SỚM NHẤT, mà
thống kê chứng thực đếm từng sự kiện là một hồ sơ → thiếu đúng `submit_count - len(submit_events)` hồ sơ. Số lần biết
chính xác, chỉ mất giờ: các sự kiện bị cắt nằm trước sự kiện sớm nhất còn lại → tái tạo rải đều từ mốc bắt đầu hồ sơ
tới ngay trước sự kiện đó.

Sự kiện mang id "backfill-cap:<k>", source "click"; KHÔNG cộng `submit_count` (đã gồm các lần này). Danh sách id cất
vào `submit_cap_backfill` để --revert. Chạy lại không ghi đôi. Phải chạy trên image đã nâng trần, không thì lần nộp kế
tiếp cắt lại.

Chạy trong container backend:
    python -m scripts.bu_lan_nop_bi_cat_tran              # chạy thử
    python -m scripts.bu_lan_nop_bi_cat_tran --apply
    python -m scripts.bu_lan_nop_bi_cat_tran --revert [--apply]
"""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone

from app.db.mongo import close, connect, get_db

VN = timezone(timedelta(hours=7))
ID_PREFIX = "backfill-cap:"
BACKUP = "submit_cap_backfill"
OLD_CAP = 50
# Chỉ ba thủ tục thống kê đếm từng lần nộp (app/dossiers/stats.py::_SUBMIT_IS_A_DOSSIER); thủ tục khác một hồ sơ một lần.
CHUNG_THUC = ["chung-thuc-ban-sao", "chung-thuc-chu-ky", "chung-thuc-chu-ky-nguoi-dich-ctv"]


async def run(args) -> None:
    db = get_db()
    if args.revert:
        docs = await db.dossiers.find({BACKUP: {"$exists": True}}, {BACKUP: 1}).to_list(None)
        print("hồ sơ sẽ trả lại:", len(docs), "· sự kiện gỡ:", sum(len(d[BACKUP].get("ids") or []) for d in docs))
        if args.apply:
            for d in docs:
                await db.dossiers.update_one({"_id": d["_id"]}, {
                    "$pull": {"submit_events": {"id": {"$regex": f"^{ID_PREFIX}"}}}, "$unset": {BACKUP: ""}})
            print("đã trả lại.")
        return

    query = {"procedure": {"$in": CHUNG_THUC}, BACKUP: {"$exists": False}, f"submit_events.{OLD_CAP - 1}": {"$exists": True},
             "$expr": {"$gt": ["$submit_count", {"$size": {"$ifNull": ["$submit_events", []]}}]}}
    docs = await db.dossiers.find(query, {"procedure": 1, "experience": 1, "province": 1, "ward": 1,
                                          "started_at": 1, "submit_count": 1, "submit_events": 1}).to_list(None)
    by_unit, by_proc, by_day = Counter(), Counter(), Counter()
    added = 0
    for d in docs:
        events = d.get("submit_events") or []
        times = [e["at"] for e in events if isinstance(e.get("at"), datetime)]
        missing = int(d.get("submit_count") or 0) - len(events)
        if missing <= 0 or not times:
            continue
        first = min(times)
        start = d.get("started_at") if isinstance(d.get("started_at"), datetime) else first
        if start >= first:
            start = first - timedelta(seconds=10 * missing)
        step = (first - start) / (missing + 1)
        new = [{"at": start + step * (j + 1), "id": f"{ID_PREFIX}{j + 1}", "source": "click",
                **({"host": events[0]["host"]} if events[0].get("host") else {})} for j in range(missing)]
        added += missing
        by_unit[f"{d.get('ward')} · {d.get('province')}"] += missing
        by_proc[f"{d.get('experience')} · {d.get('procedure')}"] += missing
        for e in new:
            by_day[e["at"].replace(tzinfo=timezone.utc).astimezone(VN).strftime("%Y-%m-%d")] += 1
        if args.apply:
            await db.dossiers.update_one({"_id": d["_id"], BACKUP: {"$exists": False}}, {
                "$set": {BACKUP: {"ids": [e["id"] for e in new], "at": datetime.now(timezone.utc)}},
                "$push": {"submit_events": {"$each": new, "$sort": {"at": 1}}},
            })
    print(f"hồ sơ bị cắt: {len(docs)} · lần nộp bù: {added}")
    print("theo kênh · thủ tục:", dict(by_proc))
    print("theo ngày:", dict(sorted(by_day.items())))
    print("theo đơn vị:")
    for unit, n in by_unit.most_common():
        print(f"  {n:5d}  {unit}")
    print("ĐÃ GHI." if args.apply else "Chạy thử — thêm --apply để ghi.")


async def _main(args) -> None:
    connect()
    try:
        await run(args)
    finally:
        close()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--apply", action="store_true")
    p.add_argument("--revert", action="store_true")
    asyncio.run(_main(p.parse_args()))


if __name__ == "__main__":
    main()
