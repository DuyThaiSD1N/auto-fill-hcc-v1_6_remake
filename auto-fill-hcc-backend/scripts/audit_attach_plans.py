"""Quét tĩnh bước đính kèm của các thủ tục — OCR + LLM GIẢ, không gọi mạng, không chạm Mongo.

    .venv/bin/python -m scripts.audit_attach_plans                       # mọi thủ tục trong _ATTACH_PIPELINE
    .venv/bin/python -m scripts.audit_attach_plans <key> [<key> ...]     # vài thủ tục
    .venv/bin/python -m scripts.audit_attach_plans --out /tmp/x.csv      # ghi CSV (mặc định in bảng gọn)
    .venv/bin/python -m scripts.audit_attach_plans --typed <key> ...     # thêm kịch bản T

Ba tệp giả (2 PDF hai trang + 1 ảnh), chữ OCR trung tính khác nhau từng tệp. Kịch bản, mỗi kịch bản chạy cả chế độ
không tách và tách:
  A  LLM trả loại "other" cho mọi tệp + tiêu đề sạch, khác nhau → tệp chưa học phải vào một dòng; tên theo tiêu đề
  K  như A nhưng chữ OCR đầy tiêu đề giấy tờ                → kế hoạch đổi so với A = luật dò chữ đè kết quả LLM
  B  LLM ném lỗi                                              → vẫn không bỏ sót tệp
  C  LLM trả tiêu đề bẩn (ngoặc, dài, đuôi .pdf)              → tên phải được làm sạch
  U  LLM trả mã loại lạ                                       → vẫn không bỏ sót tệp
  T  (``--typed`` / ``audit_typed``) LLM trả LẦN LƯỢT từng loại đã học (đọc từ prompt) + "other", tiêu đề RỖNG
     → không bỏ tệp theo loại; tên cố định / tên dự phòng ≤45, không ngoặc, "/", dấu chấm, đuôi tệp, không rỗng
Mã lỗi: 1-bo-sot · 2-sai-dich (lệch schema) · 2-tu-khoa-de-llm · 3-khong-dat-ten · 4-ten-la-ten-tep ·
4-ten-chung-chung · 4-ten-dai (>45) · 4-ten-ngoac-duoi · 4-bo-qua-tieu-de-llm · 4-ten-trung.

LLM giả trả tiêu đề dưới mọi khoá planner hay đọc (title, tenGiay, documentName…); planner đọc khoá khác thì thêm vào
``_TITLE_KEYS``. Chế độ tách: LLM giả không trả bảng chia trang nên planner thường rơi về đính nguyên tệp — chế độ này
chỉ kiểm được đường dự phòng.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import collections
import csv
import json
import re
import sys
from collections.abc import Callable
from typing import Any

NAMES = ["scan_0001.pdf", "IMG_2034.jpg", "zalo_3456.pdf"]
TITLES = ["Giấy xác nhận thử nghiệm An", "Biên bản thử nghiệm Bình", "Văn bản thử nghiệm Cường"]
DIRTY = "Bản sao (công chứng) giấy xác nhận thử nghiệm số {i} có nội dung dài quá năm mươi ký tự.pdf"
NEUTRAL = ("Nội dung giấy tờ thử nghiệm, không có tiêu đề rõ ràng. Văn bản gồm nhiều dòng mô tả chung chung về "
           "một sự việc, ghi ngày tháng năm, địa điểm, người lập và các nội dung trình bày kèm theo. ") * 4
KEYWORD = ("TỜ KHAI ĐỀ NGHỊ. ĐƠN ĐỀ NGHỊ. CĂN CƯỚC CÔNG DÂN. GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT. GIẤY KHAI SINH. "
           "GIẤY CHỨNG NHẬN KẾT HÔN. HỢP ĐỒNG. GIẤY ỦY QUYỀN. SỔ HỘ KHẨU. TRÍCH LỤC KHAI TỬ. QUYẾT ĐỊNH. "
           "GIẤY PHÉP. BẢN VẼ. GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP. XÁC NHẬN CƯ TRÚ.")
MODES = ("A", "K", "B", "C", "U")
_TITLE_KEYS = ("title", "documentName", "name", "label", "ten", "titleText", "tenGiay", "tieuDe", "tenTaiLieu",
               "tenGiayTo", "document_name")
_TYPE_KEYS = ("type", "docType", "doc_type", "loai", "category", "slotKey")
_BAD_NAME = re.compile(r"t[aà]i li[eệ]u kh[aá]c|gi[aấ]y t[oờ] kh[aá]c$", re.I)
_EXT = re.compile(r"\.(pdf|jpe?g|png)$", re.I)
_BAD_FIXED = re.compile(r"[()\[\]{}/.]")


def _pdf(tag: str) -> str:
    import fitz

    doc = fitz.open()
    for page in range(2):
        doc.new_page().insert_text((72, 72), f"page {page + 1} {tag}")
    return "data:application/pdf;base64," + base64.b64encode(doc.tobytes()).decode()


def _png() -> str:
    import fitz

    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 40), 0)
    pix.set_rect(pix.irect, (200, 200, 200))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode()


class _Fakes:
    """OCR + LLM giả; ``state`` đổi theo kịch bản."""

    def __init__(self) -> None:
        # PDF mỗi tệp một nội dung: planner có bộ phát hiện tệp trùng byte sẽ bỏ tệp giống hệt.
        self.pdfs = {n: _pdf(n) for n in NAMES if n.endswith(".pdf")}
        self.png = _png()
        self.state = {"text": NEUTRAL, "mode": "A"}

    def files(self) -> list:
        from app.process.schemas import FileItem

        return [FileItem(name=n, role="", type="application/pdf" if n.endswith(".pdf") else "image/png",
                         dataUrl=self.pdfs.get(n) or self.png) for n in NAMES]

    async def ocr(self, files, *_a, **_k) -> list[dict]:
        from app.services import ocr_tiengnoi

        out = []
        for f in files:
            name = f.get("name") if isinstance(f, dict) else getattr(f, "name", "")
            kind = f.get("type") if isinstance(f, dict) else getattr(f, "type", "")
            i = NAMES.index(name) if name in NAMES else 3
            # Số hiệu + mã định danh 12 số riêng từng tệp: planner chống nộp trùng so chữ OCR VÀ số dài ≥9 chữ số,
            # ba giấy khác người phải không bị coi là một.
            text = (self.state["text"] + f" Số hiệu văn bản {['AK', 'BQ', 'CX', 'DZ'][i]}-{i * 37 + 11}."
                    f" Mã định danh {100000000011 + i * 111111111}.")
            if "pdf" in str(kind):
                text = ocr_tiengnoi.join_pages([{"text": text}, {"text": text}], 2)
            out.append({"name": name, "type": kind, "provider": "fake", "text": text})
        return out

    def _answer(self, i: int) -> dict[str, Any]:
        if self.state["mode"] == "T":
            kind = self.state["type"]
            return {"index": i, "fileIndex": i, "confidence": 0.9, "pages": [1, 2], "docTypes": [kind],
                    **{k: kind for k in _TYPE_KEYS}, **{k: "" for k in _TITLE_KEYS}, "label": kind,
                    "segments": [{"pages": [1, 2], "type": kind, "docType": kind, "title": ""}]}
        title = DIRTY.format(i=i + 1) if self.state["mode"] == "C" else TITLES[i % 3]
        kind = "loai_giay_chua_hoc" if self.state["mode"] == "U" else "other"
        return {"index": i, "fileIndex": i, "confidence": 0.9, "pages": [1, 2],
                **{k: kind for k in _TYPE_KEYS}, **{k: title for k in _TITLE_KEYS},
                "segments": [{"pages": [1, 2], "type": kind, "docType": kind, "title": title}]}

    async def chat(self, messages, *_a, **_k) -> str:
        if self.state["mode"] == "B":
            raise RuntimeError("LLM giả lỗi")
        prompt = json.dumps(messages, ensure_ascii=False)
        # Planner gọi từng tệp: tìm tên tệp trong prompt để trả đúng tiêu đề tệp đó.
        hit = [i for i, n in enumerate(NAMES) if n in prompt or n.rsplit(".", 1)[0] in prompt]
        all_docs = [self._answer(i) for i in range(len(NAMES))]
        return json.dumps({**self._answer(hit[0] if len(hit) == 1 else 0),
                           "documents": all_docs, "files": all_docs, "items": all_docs}, ensure_ascii=False)


def install_fakes(setattr_fn: Callable[[Any, str, Any], None]) -> _Fakes:
    """Thay OCR / cache OCR / LLM / asyncio.sleep bằng bản giả. ``setattr_fn`` = ``monkeypatch.setattr`` trong test
    (tự hoàn nguyên) hoặc ``setattr`` khi chạy CLI."""
    from app.services import ocr, ocr_cache
    from app.services.llm import client

    fakes = _Fakes()

    async def _empty(*_a, **_k):
        return {}

    async def _none(*_a, **_k):
        return None

    real_sleep = asyncio.sleep

    async def _fast_sleep(*_a, **_k):
        await real_sleep(0)

    # _ocr_for_classify (Khánh Hòa…) đọc cache OCR trên Mongo: không có Mongo thì mỗi lần chờ ~30s chọn server.
    setattr_fn(ocr_cache, "get_many", _empty)
    setattr_fn(ocr_cache, "put_many", _none)
    setattr_fn(ocr_cache, "put_many_bg", lambda *_a, **_k: None)
    for name in ("ocr_per_file", "_run_uncached", "_ocr_per_file_uncached", "_ocr_per_file"):
        if hasattr(ocr, name):
            setattr_fn(ocr, name, fakes.ocr)
    if hasattr(ocr, "ocr_in_background"):
        setattr_fn(ocr, "ocr_in_background", lambda *_a, **_k: None)
    for name in ("chat", "chat_text", "chat_self_hosted"):
        if hasattr(client, name):
            setattr_fn(client, name, fakes.chat)
    setattr_fn(asyncio, "sleep", _fast_sleep)
    return fakes


def _covered(items: list[dict]) -> set:
    idx: set = set()
    for it in items:
        if it.get("sourceSegments"):
            idx |= {s.get("fileIndex") for s in it["sourceSegments"]}
        elif it.get("sourceFileIndexes"):
            idx |= set(it["sourceFileIndexes"])
        else:
            idx.add(it.get("fileIndex"))
    return idx


def _where(it: dict) -> tuple:
    return (it.get("target"), it.get("slotKey") or it.get("slotIndex"),
            it.get("componentName") or it.get("componentIndex"))


def _sig(items: list[dict]) -> list:
    return sorted((tuple(sorted(_covered([it]), key=str)), str(_where(it))) for it in items)


def _check(mode: str, res: dict, base_sig: list | None) -> list[tuple[str, str]]:
    from app.attachments.schemas import AttachmentPlanItem

    out: list[tuple[str, str]] = []
    items = res.get("attachments") or []
    miss = set(range(len(NAMES))) - _covered(items)
    if miss and not res.get("nothingToAttach"):
        out.append(("1-bo-sot", f"{len(miss)} tệp không vào dòng nào ({','.join(NAMES[i] for i in sorted(miss))})"))
    for it in items:
        try:
            AttachmentPlanItem.model_validate(it)
        except Exception as exc:  # noqa: BLE001
            out.append(("2-sai-dich", f"item lệch schema: {str(exc).splitlines()[0][:80]}"))
            break
    if mode == "K" and base_sig is not None and _sig(items) != base_sig:
        out.append(("2-tu-khoa-de-llm", "OCR có từ khoá thì kế hoạch đổi dù LLM trả cùng đáp án"))
    if mode not in ("A", "C"):
        return out
    names = [str(it.get("documentName") or "") for it in items]
    stems = {n.rsplit(".", 1)[0] for n in NAMES}
    for name in names:
        base = _EXT.sub("", name)
        if not name.strip():
            out.append(("3-khong-dat-ten", "documentName rỗng"))
        elif base in stems or name in NAMES:
            out.append(("4-ten-la-ten-tep", f"tên = tên tệp: {name}"))
        elif _BAD_NAME.search(name):
            out.append(("4-ten-chung-chung", f"tên chung chung: {name[:60]}"))
        if len(name) > 45:
            out.append(("4-ten-dai", f"{len(name)} ký tự: {name[:60]}"))
        if re.search(r"[()\[\]]", name) or _EXT.search(name):
            out.append(("4-ten-ngoac-duoi", name[:60]))
    if mode == "A":
        # Cổng siết ký tự (Quảng Ninh: chỉ chữ/số/"_"/"-") thay dấu cách bằng "_" — vẫn là tiêu đề LLM.
        if items and not any(t in n.replace("_", " ") for t in TITLES for n in names) and not any(
                code in ("4-ten-la-ten-tep", "3-khong-dat-ten") for code, _ in out):
            out.append(("4-bo-qua-tieu-de-llm", f"không dùng tiêu đề LLM: {sorted(set(names))[:3]}"))
        groups: dict[str, set] = collections.defaultdict(set)
        for it, name in zip(items, names, strict=True):
            groups[name].add(str(_where(it)))
        for name, wheres in groups.items():
            if name and names.count(name) > 1:
                out.append(("4-ten-trung", f"'{name[:40]}' x{names.count(name)}"
                            + (" (khác dòng)" if len(wheres) > 1 else " (cùng dòng)")))
    return list(dict.fromkeys(out))


async def audit(keys: list[str], fakes: _Fakes, timeout: float = 30) -> list[tuple[str, str, str, str, str]]:
    """→ [(key, kịch bản, tach|khong-tach, mã lỗi, chi tiết)]. Planner ném lỗi → mã ``0-loi-chay``."""
    from app.procedures import registry

    rows: list[tuple[str, str, str, str, str]] = []
    for key in keys:
        plan = registry._ATTACH_PIPELINE[key]
        for split in (False, True):
            label = "tach" if split else "khong-tach"
            options = {"splitDocuments": True, "supportsSourceSegments": True} if split else {}
            base_sig = None
            for mode in MODES:
                fakes.state["mode"] = mode
                fakes.state["text"] = KEYWORD if mode == "K" else NEUTRAL
                try:
                    res = await asyncio.wait_for(plan(fakes.files(), options, session=None), timeout)
                except Exception as exc:  # noqa: BLE001
                    rows.append((key, mode, label, "0-loi-chay", f"{type(exc).__name__}: {str(exc)[:120]}"))
                    continue
                if mode == "A":
                    base_sig = _sig(res.get("attachments") or [])
                rows += [(key, mode, label, code, detail) for code, detail in _check(mode, res, base_sig)]
    return rows


def learned_types(key: str) -> list[str]:
    """Mã loại giấy thủ tục đã học — đọc từ chuỗi prompt (<allowed_types>, <doc_type(s)>, <type_definitions>) trong
    các module đính kèm của gói, kể cả prompt mượn từ gói khác qua import."""
    import importlib
    import inspect
    import pkgutil
    import types as _types

    from app.procedures import registry

    base = importlib.import_module(inspect.getmodule(registry._ATTACH_PIPELINE[key]).__name__.split(".attach")[0]
                                   + ".attach")
    mods = [base] + [importlib.import_module(m.name)
                     for m in pkgutil.walk_packages(base.__path__, base.__name__ + ".")]
    texts: list[str] = []
    for mod in mods:
        for value in vars(mod).values():
            if isinstance(value, str):
                texts.append(value)
            elif isinstance(value, _types.ModuleType) and value.__name__.startswith("app.pipelines."):
                texts += [v for v in vars(value).values() if isinstance(v, str)]
            elif callable(value) and getattr(value, "__module__", "").startswith("app.pipelines."):
                # build_system_prompt(...) / hàm dựng prompt: lấy nguyên văn mã nguồn hàm.
                try:
                    texts.append(inspect.getsource(value))
                except (OSError, TypeError):
                    pass
    found: set[str] = set()
    # Bảng định tuyến / tập loại hợp lệ / danh mục nhãn (Bắc Ninh: LLM trả nhãn tiếng Việt trong CATALOG).
    table = re.compile(r"ALLOWED|ROUTE|DISPLAY|NAMES|LABEL|SLOT|CATALOG|_TYPES$")
    for mod in mods:
        for var, value in vars(mod).items():
            if not table.search(var.upper()) or "OCR" in var.upper():
                continue
            if isinstance(value, dict):
                found |= {k for k in value if isinstance(k, str) and 0 < len(k) < 120}
            elif isinstance(value, (set, frozenset, list, tuple)):
                for item in value:
                    head = item[0] if isinstance(item, tuple) and item else item
                    if isinstance(head, str) and 0 < len(head) < 120:
                        found.add(head)
            elif isinstance(value, str) and var.upper().endswith("TYPES"):
                found |= set(re.findall(r"^\s*-\s*([a-z][a-z0-9_]+)\s*:", value, re.M))
    for text in texts:
        for block in re.findall(r"<allowed_types>(.*?)</allowed_types>", text, re.S):
            found |= set(re.findall(r"\b[a-z][a-z0-9_]{1,40}\b", block))
        for tag in ("doc_types?", "type_definitions"):
            for block in re.findall(rf"<{tag}>(.*?)</{tag}>", text, re.S):
                found |= set(re.findall(r"^\s*-\s*([a-z][a-z0-9_]+)\s*:", block, re.M))
    found.discard("other")
    return sorted(found)


async def audit_typed(keys: list[str], fakes: _Fakes, timeout: float = 30) -> list[tuple[str, str, str, str, str]]:
    """Kịch bản T → [(key, "T:<loại>", tach|khong-tach, mã lỗi, chi tiết)]."""
    from app.procedures import registry

    rows: list[tuple[str, str, str, str, str]] = []
    for key in keys:
        plan = registry._ATTACH_PIPELINE[key]
        for split in (False, True):
            label = "tach" if split else "khong-tach"
            options = {"splitDocuments": True, "supportsSourceSegments": True} if split else {}
            for kind in ["other", *learned_types(key)]:
                fakes.state.update({"mode": "T", "type": kind, "text": NEUTRAL})
                try:
                    res = await asyncio.wait_for(plan(fakes.files(), options, session=None), timeout)
                except Exception as exc:  # noqa: BLE001
                    rows.append((key, f"T:{kind}", label, "0-loi-chay", f"{type(exc).__name__}: {str(exc)[:120]}"))
                    continue
                items = res.get("attachments") or []
                miss = set(range(len(NAMES))) - _covered(items)
                if miss and not res.get("nothingToAttach"):
                    rows.append((key, f"T:{kind}", label, "1-bo-sot", f"{len(miss)} tệp không vào dòng nào"))
                for it in items:
                    name = str(it.get("documentName") or "")
                    if not name.strip():
                        rows.append((key, f"T:{kind}", label, "3-khong-dat-ten", "documentName rỗng"))
                    elif len(name) > 45 or _BAD_FIXED.search(name):
                        rows.append((key, f"T:{kind}", label, "4-ten-co-dinh", f"{len(name)} ký tự: {name[:60]}"))
    return list(dict.fromkeys(rows))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("keys", nargs="*")
    parser.add_argument("--out", help="ghi CSV đầy đủ")
    parser.add_argument("--typed", action="store_true", help="thêm kịch bản T (từng loại đã học, tiêu đề rỗng)")
    args = parser.parse_args()
    from app.procedures import registry

    keys = args.keys or list(registry._ATTACH_PIPELINE)
    fakes = install_fakes(setattr)
    rows = asyncio.run(audit(keys, fakes))
    if args.typed:
        rows += asyncio.run(audit_typed(keys, fakes))
    if args.out:
        with open(args.out, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["key", "mode", "split", "code", "detail"])
            writer.writerows(rows)
    by_key: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for key, _mode, _split, code, _detail in rows:
        by_key[key][code] += 1
    for key, codes in sorted(by_key.items()):
        print(key, dict(codes))
    print(f"{len(keys)} thủ tục, {len(by_key)} có lỗi, {len(rows)} dòng lỗi", file=sys.stderr)


if __name__ == "__main__":
    main()
