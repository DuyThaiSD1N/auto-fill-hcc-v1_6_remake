"""Chấm lại độ chính xác điền form trên dữ liệu đã lưu ở kho (web xem hcc-vault) rồi xuất Excel theo thủ tục / đơn vị / ô.

Mẫu số = ô trợ lý có trả giá trị (cách đếm của trang "Người dùng sửa"). Ô cán bộ đổi giá trị:
  - xoá trắng → "xoa", chỉ khác định dạng → "tuong_duong" (lấy sẵn từ kho, không gọi LLM);
  - còn lại (ocr / llm / other của kho) → LLM phân loại (app/fill_accuracy).
Ô trợ lý không điền mà cán bộ tự thêm không tính.

Bộ đệm `<out>/judged.jsonl` chỉ lưu khoá lượt, tên + nhãn ô và loại — không lưu giá trị; chạy lại sẽ bỏ qua lượt đã chấm.

    .venv/bin/python scripts/fill_accuracy_backfill.py --from 2026-11-01 --to 2026-12-03 --out <thư mục> [--procedure <key>] [--limit-runs N]
"""

import argparse
import asyncio
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import prod_trace  # noqa: E402

from app.fill_accuracy.context import ocr_snippet, similarity  # noqa: E402
from app.fill_accuracy.judge import BATCH, judge  # noqa: E402

_JUDGED_BY_LLM = ("ocr", "llm", "other")
_COLS = ("ocr_sai", "chon_sai", "thieu", "tuong_duong", "thong_tin_moi", "xoa", "chua_cham")


def _client() -> prod_trace.Client:
    cfg = prod_trace._load_config()
    return prod_trace.Client(cfg["PROD_TRACE_API"], cfg["PROD_TRACE_USER"], cfg["PROD_TRACE_PASS"])


def _value(v):
    if v is None:
        return ""
    if isinstance(v, dict):
        return " | ".join(str(v[k]) for k in sorted(v) if v[k] not in (None, ""))
    if isinstance(v, list):
        return " | ".join(str(x) for x in v if x not in (None, ""))
    return str(v)


def list_runs(c, args) -> list[dict]:
    items, page = [], 1
    while True:
        res = c.get("/api/form-review/runs", dateFrom=args.date_from, dateTo=args.date_to, page=page, pageSize=100,
                    **({"procedure": args.procedure} if args.procedure else {}))
        items += res["items"]
        if not res["items"] or len(items) >= res["total"]:
            return items
        page += 1


def filled_by_unit(c, args, user_ids: set[str]) -> dict[tuple, int]:
    out = {}
    for uid in user_ids:
        st = c.get("/api/form-review/stats", dateFrom=args.date_from, dateTo=args.date_to, userId=uid,
                   **({"procedure": args.procedure} if args.procedure else {}))
        for p in st["byProcedure"]:
            out[(uid, p["key"])] = p["filled"]
    return out


def _rows_to_judge(c, rid: str) -> list[dict]:
    run = c.get(f"/api/runs/{rid}") or {}
    review = run.get("formReview") or {}
    ocr = [t for t in (run.get("ocrTexts") or {}).values() if t]
    out = []
    for r in review.get("rows") or []:
        if r.get("verdict") not in _JUDGED_BY_LLM:
            continue
        shown = r.get("fill") if _value(r.get("fill")) else ((r.get("second") or {}).get("value") or r.get("be"))
        ai, final = _value(shown), _value(r.get("final"))
        # Ô chọn chưa chọn được đọc lại ra chính nhãn ô (chữ gợi ý) → trợ lý chưa điền ô này, không chấm.
        if ai.strip().casefold() == (r.get("label") or "").strip().casefold():
            continue
        out.append({"name": r.get("name"), "label": r.get("label"), "verdict": r["verdict"], "ai": ai, "final": final,
                    "near_ai": ocr_snippet(ai, ocr), "near_final": ocr_snippet(final, ocr)})
    return out


async def judge_runs(runs: list[dict], out_dir: Path, workers: int, llm_parallel: int) -> None:
    cache = out_dir / "judged.jsonl"
    done = set()
    if cache.exists():
        done = {json.loads(line)["rid"] for line in cache.read_text(encoding="utf-8").splitlines() if line.strip()}
    todo = [r for r in runs if r["requestId"] not in done
            and sum(r["counts"].get(v, 0) for v in _JUDGED_BY_LLM) > 0]
    print(f"cần chấm {len(todo)} lượt (đã có {len(done)})", flush=True)
    clients = [_client() for _ in range(workers)]
    sem = asyncio.Semaphore(llm_parallel)
    loop = asyncio.get_running_loop()
    chunk = max(1, BATCH // 2)
    with ThreadPoolExecutor(workers) as pool, cache.open("a", encoding="utf-8") as fh:
        for start in range(0, len(todo), chunk * llm_parallel):
            group = todo[start:start + chunk * llm_parallel]
            fetched = await asyncio.gather(*[
                loop.run_in_executor(pool, _rows_to_judge, clients[i % workers], r["requestId"])
                for i, r in enumerate(group)])
            items, index = [], {}
            for run, rows in zip(group, fetched):
                for j, row in enumerate(rows):
                    key = f"{len(items)}"
                    index[key] = (run, row)
                    items.append({"id": key, "thu_tuc": run.get("procedureLabel") or run["procedure"],
                                  "o": row["label"] or row["name"], "tro_ly": row["ai"], "can_bo": row["final"],
                                  "do_giong": similarity(row["ai"], row["final"]), "giay_gan_tro_ly": row["near_ai"], "giay_gan_can_bo": row["near_final"]})

            async def one(batch):
                async with sem:
                    try:
                        return await judge(batch)
                    except Exception as e:  # noqa: BLE001
                        print(f"  LLM lỗi: {type(e).__name__}: {str(e)[:120]}", flush=True)
                        return {}
            results = await asyncio.gather(*[one(items[i:i + BATCH]) for i in range(0, len(items), BATCH)])
            verdict = {k: v for res in results for k, v in res.items()}
            per_run = defaultdict(list)
            for key, (run, row) in index.items():
                got = verdict.get(key) or {}
                per_run[run["requestId"]].append({"name": row["name"], "label": row["label"], "viewer": row["verdict"],
                                                  "loai": got.get("loai", "chua_cham"),
                                                  **{k: v for k, v in got.items() if k != "loai"}})
            for run, rows in zip(group, fetched):
                fh.write(json.dumps({"rid": run["requestId"], "fields": per_run.get(run["requestId"], [])},
                                    ensure_ascii=False) + "\n")
            fh.flush()
            print(f"  {min(start + len(group), len(todo))}/{len(todo)} lượt", flush=True)


def report(runs: list[dict], filled: dict, out_dir: Path, xlsx: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    judged = {}
    for line in (out_dir / "judged.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            judged[row["rid"]] = row["fields"]
    by_proc = defaultdict(Counter)
    by_unit = defaultdict(Counter)
    by_field = defaultdict(Counter)
    labels, units = {}, {}
    for r in runs:
        proc, uid = r["procedure"] or "", r["userId"] or ""
        labels[proc] = r.get("procedureLabel") or labels.get(proc) or proc
        units[uid] = r.get("unitName") or uid
        cnt = Counter({"luot": 1, "xoa": r["counts"].get("cleared", 0), "tuong_duong": r["counts"].get("format", 0)})
        for f in judged.get(r["requestId"], []):
            cnt[f["loai"]] += 1
            if f["loai"] not in ("tuong_duong", "thong_tin_moi"):
                by_field[(proc, f["label"] or f["name"])][f["loai"]] += 1
        by_proc[proc] += cnt
        by_unit[(uid, proc)] += cnt
    for (uid, proc), n in filled.items():
        by_unit[(uid, proc)]["dien"] += n
        by_proc[proc]["dien"] += n

    def pct(a, b):
        return round(a / b, 4) if b else None

    head = ["Lượt đối chiếu", "Ô trợ lý điền", "OCR sai", "Tỷ lệ OCR sai", "Chọn sai", "Tỷ lệ chọn sai", "Thiếu",
            "Tương đương (khác cách viết)", "Thông tin mới (không phải lỗi)", "Cán bộ xoá", "Chưa chấm được"]

    def stat_cells(c):
        return [c["luot"], c["dien"], c["ocr_sai"], pct(c["ocr_sai"], c["dien"]), c["chon_sai"],
                pct(c["chon_sai"], c["dien"]), c["thieu"], c["tuong_duong"], c["thong_tin_moi"], c["xoa"], c["chua_cham"]]

    wb = Workbook()
    sheets = [("Theo thủ tục", ["Thủ tục", "Key"] + head,
               [[labels[p], p] + stat_cells(c) for p, c in sorted(by_proc.items(), key=lambda kv: -kv[1]["dien"])]),
              ("Đơn vị × thủ tục", ["Đơn vị", "Thủ tục", "Key"] + head,
               [[units.get(u, u), labels.get(p, p), p] + stat_cells(c)
                for (u, p), c in sorted(by_unit.items(), key=lambda kv: (units.get(kv[0][0]) or "", -kv[1]["dien"]))
                if c["luot"]]),
              ("Theo ô", ["Thủ tục", "Ô", "OCR sai", "Chọn sai", "Thiếu", "Cán bộ xoá", "Chưa chấm được"],
               [[labels.get(p, p), f, c["ocr_sai"], c["chon_sai"], c["thieu"], c["xoa"], c["chua_cham"]]
                for (p, f), c in sorted(by_field.items(), key=lambda kv: (-(kv[1]["ocr_sai"] + kv[1]["chon_sai"])))])]
    wb.remove(wb.active)
    for title, header, rows in sheets:
        ws = wb.create_sheet(title)
        ws.append(header)
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        for row in rows:
            ws.append(row)
        for col in ws.iter_cols(min_row=2):
            if col[0].column_letter and header[col[0].column - 1].startswith("Tỷ lệ"):
                for cell in col:
                    cell.number_format = "0.00%"
        ws.freeze_panes = "A2"
        for i, h in enumerate(header, 1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = 45 if h in ("Thủ tục", "Đơn vị", "Ô") else 14
    tot = sum(by_proc.values(), Counter())
    print(f"TỔNG lượt {tot['luot']} · ô điền {tot['dien']} · OCR sai {tot['ocr_sai']} ({pct(tot['ocr_sai'], tot['dien'])}) "
          f"· chọn sai {tot['chon_sai']} · thiếu {tot['thieu']} · tương đương {tot['tuong_duong']} "
          f"· thông tin mới {tot['thong_tin_moi']} · xoá {tot['xoa']} · chưa chấm {tot['chua_cham']}")
    wb.save(xlsx)
    print(f"đã ghi {xlsx}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="date_from", required=True)
    ap.add_argument("--to", dest="date_to", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--procedure")
    ap.add_argument("--limit-runs", type=int)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--llm-parallel", type=int, default=2)
    ap.add_argument("--xlsx")
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    c = _client()
    runs_file = out_dir / "runs.json"
    if runs_file.exists():
        runs = json.loads(runs_file.read_text(encoding="utf-8"))
    else:
        runs = list_runs(c, args)
        runs_file.write_text(json.dumps(runs, ensure_ascii=False), encoding="utf-8")
    if args.limit_runs:
        runs = runs[:args.limit_runs]
    print(f"{len(runs)} lượt có ảnh chụp form", flush=True)
    filled_file = out_dir / "filled.json"
    if filled_file.exists():
        filled = {tuple(k.split("\t")): v for k, v in json.loads(filled_file.read_text(encoding="utf-8")).items()}
    else:
        filled = filled_by_unit(c, args, {r["userId"] for r in runs if r["userId"]})
        filled_file.write_text(json.dumps({"\t".join(k): v for k, v in filled.items()}), encoding="utf-8")
    asyncio.run(judge_runs(runs, out_dir, args.workers, args.llm_parallel))
    report(runs, filled, out_dir, Path(args.xlsx) if args.xlsx else out_dir / "do_chinh_xac_dien_form.xlsx")


if __name__ == "__main__":
    main()
