"""Facade OCR duy nhất của backend: dịch vụ batch Tiếng Nói.

Mọi pipeline gọi module này để dùng chung cache theo nội dung file và không thể tự chọn
provider/fallback khác. Tiếng Nói tự tách trang PDF, xoay ảnh và OCR nhiều tệp multipart.
"""
import asyncio
import base64
import contextvars
import logging
import re
import weakref
from contextlib import ExitStack, contextmanager, nullcontext
from contextvars import ContextVar

from app.config import settings
from app.monitor import recorder as mon
from app.services import ocr_inflight, ocr_tiengnoi

logger = logging.getLogger(__name__)

# Chữ OCR đã có sẵn theo dataUrl: planner chạy lại trên các đoạn trang đã cắt từ tệp vừa OCR thì lấy
# chữ của đúng các trang đó, không gửi OCR lần hai.
_preset_texts: ContextVar[dict[str, str] | None] = ContextVar("ocr_preset_texts", default=None)


@contextmanager
def preset_texts(texts_by_data_url: dict[str, str]):
    token = _preset_texts.set(dict(texts_by_data_url))
    try:
        yield
    finally:
        _preset_texts.reset(token)


def preset_text(data_url: str) -> str | None:
    """Chữ nạp sẵn của đúng tệp này (planner cắt trang trước khi gửi OCR thì dataUrl đổi, phải tra trước)."""
    return (_preset_texts.get() or {}).get(data_url or "")


# Đính kèm KHÔNG tách chỉ cần nhận loại giấy của cả tệp: tệp dài chỉ đưa các trang đầu + vài trang cuối (hợp đồng,
# lời chứng, trang ký nằm cuối tệp) cho planner. OCR vẫn đọc đủ mọi trang; cache và trace giữ chữ đầy đủ.
_llm_pages: ContextVar[tuple[int, int] | None] = ContextVar("ocr_llm_pages", default=None)
_PAGE_MARK_RE = re.compile(r"(?m)^\s*[─-]{3,}\s*Trang\s+\d+\s*/\s*\d+\s*[─-]{3,}\s*$")


@contextmanager
def llm_pages(head: int, tail: int):
    token = _llm_pages.set((head, tail))
    try:
        yield
    finally:
        _llm_pages.reset(token)


def head_tail_pages(text: str, head: int, tail: int) -> str:
    """Giữ ``head`` trang đầu + ``tail`` trang cuối theo mốc "Trang i/N" (mốc giữ nguyên để planner biết tổng số
    trang). Tệp không quá ``head + tail`` trang → giữ nguyên, nên hai phần không bao giờ trùng trang."""
    marks = list(_PAGE_MARK_RE.finditer(text))
    if len(marks) <= head + tail:
        return text
    starts = [m.start() for m in marks] + [len(text)]
    pages = [text[starts[k]:starts[k + 1]] for k in range(len(marks))]
    total = len(pages)
    note = f"[… lược bỏ trang {head + 1}–{total - tail} …]\n\n"
    return text[:starts[0]] + "".join(pages[:head]) + note + "".join(pages[total - tail:])


def _limit_pages(results: list[dict]) -> list[dict]:
    limit = _llm_pages.get()
    if not limit:
        return results
    out = []
    for item in results:
        text = str(item.get("text") or "")
        short = head_tail_pages(text, *limit)
        # Bản sao dict: bản gốc đã ghi vào trace / cache theo tham chiếu.
        out.append({**item, "text": short} if short != text else item)
    return out

_PAGE_SEPARATOR_RE = re.compile(
    r"(?im)^[\s\u2500-\u257f-]*(?:trang|page)\s+\d+\s*/\s*\d+[\s\u2500-\u257f-]*$"
)


def _has_meaningful_ocr_text(value: str | None) -> bool:
    """Header phân trang do OCR tự sinh không được xem là nội dung tài liệu."""
    without_page_headers = _PAGE_SEPARATOR_RE.sub("", str(value or ""))
    return bool(without_page_headers.strip())


def resolved_label() -> str:
    return "tiengnoi"


def _error_results(files: list[dict], exc: Exception) -> list[dict]:
    """Giữ lỗi theo từng tệp để sự cố batch không làm API vỡ shape response."""
    return [
        {
            "name": item.get("name"),
            "type": item.get("type"),
            "text": "",
            "error": f"OCR Tiếng Nói: {exc}",
            "provider": "tiengnoi",
        }
        for item in files
    ]


async def _ocr_per_file_uncached(
    files: list[dict],
    *,
    classify: bool = False,
) -> list[dict]:
    max_tokens = (
        settings.ocr_tiengnoi_max_tokens
        if classify
        else settings.ocr_tiengnoi_fill_max_tokens
    )
    try:
        results = await ocr_tiengnoi.ocr_per_file(
            files, max_tokens=max_tokens
        )
    except Exception as exc:  # noqa: BLE001 — trả lỗi per-file, không fallback provider khác
        return _error_results(files, exc)

    for item in results:
        item["provider"] = "tiengnoi"
        if not item.get("error") and not _has_meaningful_ocr_text(item.get("text")):
            item["error"] = "OCR Tiếng Nói không đọc được nội dung"
    return results


async def _run_uncached(files: list[dict], *, classify: bool) -> list[dict]:
    """Giữ tương thích với các adapter/mock cũ khi chạy OCR điền biểu mẫu.

    ``classify`` chỉ là contract mới của upload-session. Không truyền keyword này ở luồng
    mặc định để các adapter nội bộ cũ vẫn dùng được đúng chữ ký một tham số.
    """
    if classify:
        return await _ocr_per_file_uncached(files, classify=True)
    return await _ocr_per_file_uncached(files)


def _cache_key(item: dict):
    """Khóa cache của MỘT file, dù nó đến bằng dataUrl (pipeline) hay path (upload-session).

    Hai đường phải ra CÙNG một khóa: có vậy lượt OCR lúc nhận tệp mới dùng lại được cho lượt
    trích xuất sau khi cán bộ bấm "đủ giấy tờ" — trước đây upload-session không có khóa nên mỗi
    tệp bị OCR hai lần, và lượt thứ hai rơi đúng vào khoảng chờ mà cán bộ cảm nhận được.
    """
    from app.services import ocr_cache

    data_url = (item or {}).get("dataUrl") or ""
    if data_url:
        return ocr_cache.content_key(data_url)
    return ocr_cache.content_key_from_path((item or {}).get("path") or "")


async def ocr_per_file(files: list[dict], *, classify: bool = False, head_pages: int | None = None) -> list[dict]:
    """OCR từng file, có cache theo hash nội dung.

    Khi cache bật, phân loại và trích xuất DÙNG CHUNG một lượt OCR ở trần token của trích xuất:
    text cắt ở trần phân loại (thấp hơn) không đủ dày cho trích xuất nên cache nó là bẫy — lượt
    sau vẫn phải OCR lại mà lại tưởng là đã có. ``classify`` chỉ còn tác dụng khi cache tắt.

    ``head_pages``: người gọi chỉ đọc ngần ấy trang đầu (phân loại). PDF chưa có cache mà dài hơn thì chỉ OCR các
    trang đầu rồi trả ngay; phần còn lại OCR nền vào cache cho lượt điền / đính kèm sau.
    """
    return _limit_pages(await _ocr_per_file_preset(files, classify=classify, head_pages=head_pages))


async def _ocr_per_file_preset(files: list[dict], *, classify: bool, head_pages: int | None = None) -> list[dict]:
    preset = _preset_texts.get()
    if preset:
        hits = {i: preset[f.get("dataUrl")] for i, f in enumerate(files or []) if f.get("dataUrl") in preset}
        if hits:
            misses = [f for i, f in enumerate(files) if i not in hits]
            fresh = iter(await _ocr_per_file_preset(misses, classify=classify, head_pages=head_pages)
                         if misses else [])
            return [
                {"name": f.get("name"), "type": f.get("type"), "text": hits[i], "provider": "tiengnoi"}
                if i in hits else next(fresh)
                for i, f in enumerate(files)
            ]
    async with mon.span("ocr.call", files=len(files or []), classify=classify):
        # Chỉ phân loại truyền head_pages: lượt điền / đính kèm gọi đúng chữ ký cũ.
        return await _ocr_per_file(files, classify=classify, **({"head_pages": head_pages} if head_pages else {}))


def _cache_state(value: dict | None, need_tokens: int) -> tuple[str, str | None]:
    if value is None:
        return ("miss", "not_found")
    if value.get("provider") != "tiengnoi":
        return ("miss", "provider")
    if not _has_meaningful_ocr_text(value.get("text")):
        return ("miss", "empty")
    # Bản ghi cũ chưa có max_tokens đều do luồng fill ghi (chỉ upload-session dùng trần
    # phân loại, mà đường đó trước đây không ghi cache được) → coi như đã đủ dày.
    if (value.get("max_tokens") or need_tokens) < need_tokens:
        return ("miss", "thin")
    return ("hit", None)


_bg_tasks: set[asyncio.Task] = set()


async def _ocr_rest(item: dict, key: str, at, known: list[dict], total: int, need_tokens: int) -> None:
    """OCR nền các trang còn lại → ghép với trang đã có → ghi cache (chờ ghi xong) → xoá dấu."""
    beat = asyncio.create_task(ocr_inflight.keep_alive(key, at))
    try:
        await ocr_inflight.yield_to_classify()
        rest = await ocr_tiengnoi.ocr_page_range(item, len(known), total - 1, need_tokens)
        pages = known + rest
        text = ocr_tiengnoi.join_pages(pages, total)
        # Thiếu trang không vào cache: lượt sau OCR lại đủ, không nhận mãi bản thiếu.
        if all(page["ok"] for page in pages) and _has_meaningful_ocr_text(text):
            from app.services import ocr_cache

            await ocr_cache.put_many([(key, text, "tiengnoi", need_tokens)])
        else:
            logger.warning("OCR nền thiếu trang, không ghi cache (%d trang)", total)
    except Exception as e:  # noqa: BLE001 — lượt sau tự OCR như cũ
        logger.warning("OCR nền lỗi: %r", e)
    finally:
        beat.cancel()
        await ocr_inflight.release(key, at)


# Khóa phụ trong cache giữ bản OCR TRANG ĐẦU (đọc lúc phân loại) khi lượt khác đang OCR cả tệp cùng lúc.
_HEAD_KEY_SUFFIX = "#dau"


def _with_head_pages(full_text: str, head_text: str) -> str:
    """Bản OCR cả tệp với các trang đầu thay bằng bản đọc riêng lúc phân loại (cùng đầu trang "Trang i/N").

    Mô hình OCR không ổn định giữa các lần chạy: cùng một trang lúc đọc đúng, lúc chép lặp dòng phía trên thay vì
    đọc dòng viết tay. Bản trang đầu là bản cán bộ đã thấy và đã dùng để phân loại → các lượt sau dùng chung bản đó.
    """
    full = _split_ocr_pages(full_text)
    head = _split_ocr_pages(head_text)
    if len(full) < 2 or not head or not head[0][0].strip():
        return full_text
    out = list(full)
    for index, (header, body) in enumerate(head):
        if index >= len(out) or out[index][0].strip() != header.strip() or not _has_meaningful_ocr_text(body):
            continue
        out[index] = (out[index][0], "\n" + body.strip() + ("\n\n" if index < len(out) - 1 else ""))
    return "".join(header + body for header, body in out)


async def _merge_cached_head(key: str, need_tokens: int) -> None:
    """Cache đã có CẢ bản cả tệp lẫn bản trang đầu → ghi lại bản cả tệp với các trang đầu theo bản trang đầu."""
    from app.services import ocr_cache

    found = await ocr_cache.get_many([key, key + _HEAD_KEY_SUFFIX])
    full, head = found.get(key), found.get(key + _HEAD_KEY_SUFFIX)
    if not full or not head:
        return
    merged = _with_head_pages(full.get("text") or "", head.get("text") or "")
    if merged != full.get("text"):
        await ocr_cache.put_many([(key, merged, "tiengnoi", full.get("max_tokens") or need_tokens)])


def _in_memory(item: dict) -> dict:
    """Tệp dạng path → bản ``dataUrl`` trong RAM (đọc được sau khi tệp gốc bị xoá)."""
    if not str(item.get("path") or "").strip():
        return item
    with ExitStack() as stack:
        name, data, mime = ocr_tiengnoi._open_input(item, stack)
        raw = data if isinstance(data, (bytes, bytearray)) else data.read()
    return {"name": name, "type": mime, "dataUrl": f"data:{mime};base64,{base64.b64encode(raw).decode()}"}


async def _ocr_head(item: dict, key: str, total: int, head: int, need_tokens: int) -> dict:
    """OCR ``head`` trang đầu của một PDF dài (chữ đánh số theo tổng trang thật) và giao phần còn lại cho OCR nền."""
    out = {"name": (item or {}).get("name"), "type": (item or {}).get("type"), "provider": "tiengnoi",
           "_head": (head, total)}
    # Giữ dấu TRƯỚC khi OCR: lượt điền đến trong lúc đang đọc trang đầu cũng phải chờ thay vì OCR cả tệp.
    at = await ocr_inflight.claim(key)
    try:
        async with mon.span("ocr.remote_head", pages=head, total=total):
            pages = await ocr_tiengnoi.ocr_page_range(item, 0, head - 1, need_tokens)
    except Exception as e:  # noqa: BLE001 — tệp hỏng: trả lỗi như OCR thường
        if at is not None:
            await ocr_inflight.release(key, at)
        return {**out, "text": "", "error": str(e)}
    out["text"] = ocr_tiengnoi.join_pages(pages, total)
    if not _has_meaningful_ocr_text(out["text"]):
        out["error"] = "OCR Tiếng Nói không đọc được nội dung"
    elif at is None and key and all(page["ok"] for page in pages):
        # Lượt khác (OCR nền lúc nhận tệp) đang đọc cả tệp: giữ bản trang đầu để bản cả tệp ghép vào, khỏi để lượt điền
        # dùng một bản đọc khác với bản vừa phân loại. Bên nào ghi xong sau thì ghép.
        from app.services import ocr_cache

        try:
            await ocr_cache.put_many([(key + _HEAD_KEY_SUFFIX, out["text"], "tiengnoi", need_tokens)])
            await _merge_cached_head(key, need_tokens)
        except Exception as e:  # noqa: BLE001 — chỉ là bù chất lượng, lỗi thì giữ như cũ
            logger.warning("OCR giữ bản trang đầu lỗi: %r", e)
    if at is not None:
        # Chạy ngoài ngữ cảnh lượt phân loại (lượt đó đã trả và ghi Monitor xong); trang đầu lỗi thì nền đọc lại cả tệp.
        known = pages if all(page["ok"] for page in pages) else []
        # Nền nhường lượt phân loại xong mới đọc tệp, lúc đó request tải lên đã xoá tệp tạm → giữ bản trong RAM.
        try:
            item = await asyncio.to_thread(_in_memory, item)
        except Exception as e:  # noqa: BLE001 — không đọc được thì nền tự báo lỗi như cũ
            logger.warning("OCR nền không giữ được tệp: %r", e)
        task = asyncio.create_task(_ocr_rest(item, key, at, known, total, need_tokens), context=contextvars.Context())
        _bg_tasks.add(task)
        task.add_done_callback(_bg_tasks.discard)
    return out


# OCR nền cả tệp ngay khi nhận chạy ngoài request tải lên nên không chịu giới hạn lượt của phiên: tự giới hạn theo
# worker để một phiên gửi dồn hàng trăm tệp không đè OCR dùng chung (lô chưa tới lượt thì lượt sau tự OCR như cũ).
_BG_FULL_PARALLEL = 4
_bg_full_slots: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = weakref.WeakKeyDictionary()


def ocr_in_background(files: list[dict]) -> None:
    """OCR nền cả tệp (trần token của lượt điền / đính kèm) vào cache, không chờ. Lượt sau thấy dấu ``ocr_inflight``
    thì chờ nền, nền xong thì trúng cache."""
    if not settings.ocr_cache_enabled or not files:
        return
    mon.flag("ocr_bg_upload")
    task = asyncio.create_task(_ocr_full_bg(list(files)), context=contextvars.Context())
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)


async def _ocr_full_bg(files: list[dict]) -> None:
    from app.services import ocr_cache

    need_tokens = settings.ocr_tiengnoi_fill_max_tokens
    slots = _bg_full_slots.setdefault(asyncio.get_running_loop(), asyncio.Semaphore(_BG_FULL_PARALLEL))
    claimed: list[tuple[str, object]] = []
    beats: list[asyncio.Task] = []
    try:
        async with slots:
            # Nhường TRƯỚC khi giữ dấu: lượt điền đến trong lúc nền đang nhường thì tự OCR, không phải chờ nền.
            await ocr_inflight.yield_to_classify()
            keys = await asyncio.to_thread(lambda: [_cache_key(item) for item in files])
            cached = await ocr_cache.get_many([key for key in keys if key])
            todo: list[dict] = []
            for item, key in zip(files, keys):
                if not key or _cache_state(cached.get(key), need_tokens)[0] == "hit":
                    continue
                # Giữ dấu chỉ khi bắt đầu OCR thật: dấu lúc còn xếp hàng bắt lượt sau chờ lâu hơn tự OCR. Tệp trùng
                # trong lô / đang OCR ở lượt khác thì claim trả None → bỏ qua.
                at = await ocr_inflight.claim(key)
                if at is None:
                    continue
                claimed.append((key, at))
                beats.append(asyncio.create_task(ocr_inflight.keep_alive(key, at)))
                todo.append(item)
            if not todo:
                return
            results = await _run_uncached(todo, classify=False)
            to_cache = [(key, result["text"], "tiengnoi", need_tokens)
                        for (key, _at), result in zip(claimed, results)
                        if not result.get("error") and _has_meaningful_ocr_text(result.get("text"))]
            if to_cache:
                await ocr_cache.put_many(to_cache)
                # Lượt phân loại đọc riêng trang đầu trong lúc nền đang chạy → các trang đó theo bản phân loại.
                for key, *_ in to_cache:
                    await _merge_cached_head(key, need_tokens)
    except Exception as e:  # noqa: BLE001 — lượt sau tự OCR như cũ
        logger.warning("OCR nền lúc nhận tệp lỗi: %r", e)
    finally:
        for beat in beats:
            beat.cancel()
        for key, at in claimed:
            await ocr_inflight.release(key, at)


async def _ocr_per_file(files: list[dict], *, classify: bool, head_pages: int | None = None) -> list[dict]:
    from app.services import ocr_cache

    rec = mon.current()
    if not settings.ocr_cache_enabled or not files:
        async with mon.span("ocr.remote", files=len(files or [])) as remote:
            results = await _run_uncached(files, classify=classify)
        if rec is not None and files:
            _record_files(rec, files, results, [None] * len(files),
                          [("off", None)] * len(files), remote)
        return results

    need_tokens = settings.ocr_tiengnoi_fill_max_tokens
    # Băm = giải mã base64 + sha256 từng file (CPU) → nhóm tiền xử lý, không tính vào OCR.
    with mon.span("pre.hash", files=len(files)):
        keys = [_cache_key(item) for item in files]
    async with mon.span("ocr.cache", files=len(files)) as cache_span:
        raw_cached = await ocr_cache.get_many([key for key in keys if key])
    cached: dict = {}
    states: list[tuple[str, str | None]] = []
    for key in keys:
        state = _cache_state(raw_cached.get(key), need_tokens) if key else ("miss", "no_key")
        if state[0] == "hit":
            cached[key] = raw_cached[key]
        states.append(state)
    if not head_pages:
        # Tệp đang OCR nền (phân loại vừa đọc trang đầu, thường ở tiến trình khác): chờ bản đủ thay vì OCR lại cả tệp.
        waiting = [key for key, (state, _) in zip(keys, states) if key and state == "miss"]
        ready = await ocr_inflight.wait_cached(waiting, lambda v: _cache_state(v, need_tokens)[0] == "hit") \
            if waiting else {}
        for idx, key in enumerate(keys):
            if key in ready:
                cached[key] = ready[key]
                states[idx] = ("hit", "bg")
    # Cùng một tệp có mặt hai lần trong một lượt (cán bộ chọn trùng): chỉ OCR bản đầu, bản sau dùng chung kết quả.
    first_miss: dict[str, int] = {}
    for idx, key in enumerate(keys):
        if key and key not in cached:
            if key in first_miss:
                states[idx] = ("hit", "dup_in_request")
            else:
                first_miss[key] = idx
    hits = sum(1 for state, _ in states if state == "hit")
    cache_span.attrs["hit"] = hits
    cache_span.attrs["miss"] = len(states) - hits

    miss_idx = [idx for idx, (state, _) in enumerate(states) if state != "hit"]
    totals: dict[int, int] = {}
    if head_pages and miss_idx:
        counted = await asyncio.to_thread(
            lambda: {idx: ocr_tiengnoi.pdf_page_count(files[idx]) for idx in miss_idx if keys[idx]})
        totals = {idx: total for idx, total in counted.items() if total > head_pages}
        for idx in totals:
            states[idx] = ("miss", "head")
    miss_files = [files[idx] for idx in miss_idx if idx not in totals]
    remote = None

    async def full() -> list[dict]:
        nonlocal remote
        if not miss_files:
            return []
        async with mon.span("ocr.remote", files=len(miss_files), max_tokens=need_tokens) as remote:
            return await _run_uncached(miss_files, classify=False)

    heads_order = sorted(totals)
    # Lượt phân loại (có head_pages) giữ dấu để OCR nền nhường máy OCR — kể cả nền phần còn lại của chính lượt này.
    async with (ocr_inflight.classifying() if head_pages and miss_idx else nullcontext()):
        fresh, head_results = await asyncio.gather(full(), asyncio.gather(*(
            _ocr_head(files[idx], keys[idx], totals[idx], head_pages, need_tokens) for idx in heads_order)))
    heads = dict(zip(heads_order, head_results))
    if heads:
        mon.flag("ocr_head")

    results: list[dict] = []
    fresh_iter = iter(fresh)
    to_cache: list[tuple[str, str, str | None, int | None]] = []
    for idx, (item, key) in enumerate(zip(files, keys)):
        if key and key in cached:
            results.append({
                "name": (item or {}).get("name"),
                "type": (item or {}).get("type"),
                "text": cached[key]["text"],
                "provider": "tiengnoi",
                "_cached": True,
            })
            continue
        if states[idx] == ("hit", "dup_in_request"):
            results.append({**results[first_miss[key]],
                            "name": (item or {}).get("name"), "type": (item or {}).get("type")})
            continue
        if idx in heads:
            results.append(heads[idx])
            continue

        result = next(fresh_iter)
        results.append(result)
        if key and not result.get("error") and _has_meaningful_ocr_text(result.get("text")):
            to_cache.append((key, result["text"], "tiengnoi", need_tokens))

    ocr_cache.put_many_bg(to_cache)
    if rec is not None:
        _record_files(rec, files, results, keys, states, remote)
    return results


def _record_files(rec, files: list[dict], results: list[dict], keys: list,
                  states: list[tuple[str, str | None]], remote) -> None:
    """Ghi meta + THAM CHIẾU text OCR từng file vào recorder (không copy, không I/O)."""
    split = None
    if remote is not None and getattr(remote, "id", None) is not None:
        split = next((s for s in reversed(rec.spans)
                      if s.name == "ocr.split" and s.parent == remote.id), None)
    pages_of_miss = list((split.attrs.get("pages") if split else None) or [])
    miss_idx = 0
    hits = 0
    for idx, (item, result, key, (state, reason)) in enumerate(zip(files, results, keys, states)):
        text = (result or {}).get("text") or ""
        pages = None
        if state != "hit" and (result or {}).get("_head"):
            pages = result["_head"][1]
        elif state != "hit":
            pages = pages_of_miss[miss_idx] if miss_idx < len(pages_of_miss) else None
            miss_idx += 1
        else:
            hits += 1
        data_url = (item or {}).get("dataUrl") or ""
        rec.ocr_files.append({
            "idx": idx,
            "name": (item or {}).get("name"),
            "type": (item or {}).get("type"),
            "sha256": key.split(":", 1)[-1] if key else None,
            "bytes": (len(data_url) * 3 // 4) if data_url else None,
            "cache": state,
            "reason": reason,
            "pages": pages,
            "chars": len(text),
            "provider": (result or {}).get("provider"),
            "error": (result or {}).get("error"),
            "text": text,
        })
    rec.count("ocr_files", len(files))
    rec.count("ocr_hit", hits)
    rec.count("ocr_miss", len(files) - hits)
    if any((r or {}).get("error") for r in results):
        rec.flag("ocr_error")


# Bảng kẻ ô điền tay hay làm mô hình OCR kẹt: in dòng đầu bảng rồi lặp dòng trống "| | | |" tới hết trần token, mất cả
# chữ trong bảng lẫn phần còn lại của trang (Biên bản ủy quyền hỏa táng Bắc Ninh, req_d2dc3f07c0a6). Cắt trang thành
# ba dải ngang tại khe trắng giữa hai dòng chữ rồi OCR từng dải thì đọc được (dải chồng mép thì dòng bảng nằm ở mép bị
# đọc hai lần, một lần cụt — LLM lấy nhầm bản cụt). Pipeline nào gặp mẫu giấy như vậy truyền
# ``ocr_per_file_doc_lai_bang_lap`` làm ``ocr_fn`` của runner.
_EMPTY_TABLE_ROW_RE = re.compile(r"^\s*\|(?:\s*\|)+\s*$")
_STUCK_EMPTY_ROWS = 10
_STRIP_CUTS = (1 / 3, 2 / 3)
_STRIP_CUT_WINDOW = 0.08
_STRIP_DPI = 200
_STRIP_MAX_PAGES = 4


def stuck_on_empty_rows(text: str | None) -> bool:
    """OCR kẹt: từ ``_STUCK_EMPTY_ROWS`` dòng bảng rỗng liền nhau trở lên (dòng trắng xen giữa không tính)."""
    run = 0
    for line in str(text or "").splitlines():
        if _EMPTY_TABLE_ROW_RE.match(line):
            run += 1
            if run >= _STUCK_EMPTY_ROWS:
                return True
        elif line.strip():
            run = 0
    return False


def _split_ocr_pages(text: str) -> list[tuple[str, str]]:
    """[(dòng đầu trang hoặc "", chữ trang)] theo khuôn "Trang i/N"; không có đầu trang thì cả tệp là một trang."""
    marks = list(_PAGE_SEPARATOR_RE.finditer(text))
    if not marks:
        return [("", text)]
    pages = []
    for k, mark in enumerate(marks):
        end = marks[k + 1].start() if k + 1 < len(marks) else len(text)
        # Ghép lại đầu + chữ là ra đúng chuỗi cũ (chữ trước đầu trang 1, nếu có, đi theo đầu trang 1).
        pages.append((text[0 if k == 0 else mark.start():mark.end()], text[mark.end():end]))
    return pages


_DARK = bytes(1 if value < 128 else 0 for value in range(256))


def _cut_rows(gray, targets=_STRIP_CUTS, window: float = _STRIP_CUT_WINDOW) -> list[float]:
    """Đường cắt (tỉ lệ chiều cao) gần mỗi mốc ``targets``: hàng điểm ảnh ít điểm tối nhất trong ±``window`` — khe
    trắng giữa hai dòng chữ (trong bảng chỉ còn vạch dọc), nên không dòng nào bị cắt đôi giữa hai dải."""
    width, height, stride = gray.width, gray.height, gray.stride
    samples = gray.samples
    cuts = []
    for target in targets:
        lo, hi = max(1, int(height * (target - window))), min(height - 1, int(height * (target + window)))
        best = min(range(lo, hi), key=lambda y: (
            samples[y * stride:y * stride + width].translate(_DARK).count(1), abs(y - height * target)))
        cuts.append(best / height)
    return cuts


def _render_strips(raw: bytes, mime: str, page_indexes: list[int]) -> dict[int, list[bytes]]:
    import pymupdf

    kind = "pdf" if "pdf" in (mime or "") else (mime or "").rsplit("/", 1)[-1] or None
    out: dict[int, list[bytes]] = {}
    with pymupdf.open(stream=raw, filetype=kind) as doc:
        for index in page_indexes:
            if index >= doc.page_count:
                continue
            page = doc[index]
            rect = page.rect
            edges = [0.0, *_cut_rows(page.get_pixmap(dpi=_STRIP_DPI, colorspace=pymupdf.csGRAY)), 1.0]
            out[index] = [
                page.get_pixmap(dpi=_STRIP_DPI, clip=pymupdf.Rect(
                    rect.x0, rect.y0 + rect.height * top, rect.x1, rect.y0 + rect.height * bottom,
                )).tobytes("png")
                for top, bottom in zip(edges, edges[1:])
            ]
    return out


async def _reread_in_strips(item: dict, text: str) -> str | None:
    """OCR lại theo dải ngang các trang bị kẹt (tối đa ``_STRIP_MAX_PAGES`` trang) → chữ cả tệp; không làm được → None."""
    import base64
    from contextlib import ExitStack

    pages = _split_ocr_pages(text)
    stuck = [i for i, (_head, body) in enumerate(pages) if stuck_on_empty_rows(body)][:_STRIP_MAX_PAGES]
    if not stuck:
        return None
    with ExitStack() as stack:
        _name, data, mime = ocr_tiengnoi._open_input(item, stack)
        raw = data if isinstance(data, (bytes, bytearray)) else await asyncio.to_thread(data.read)
    strips = await asyncio.to_thread(_render_strips, bytes(raw), mime, stuck)
    files = [
        {"name": f"{item.get('name') or 'file'} — trang {index + 1} dải {n + 1}", "type": "image/png",
         "dataUrl": "data:image/png;base64," + base64.b64encode(png).decode()}
        for index in stuck for n, png in enumerate(strips.get(index) or [])
    ]
    if not files:
        return None
    async with mon.span("ocr.strips", files=len(files)):
        results = iter(await _run_uncached(files, classify=False))
    changed = False
    for index in stuck:
        parts = [next(results) for _ in strips.get(index) or []]
        body = "\n".join(str(p.get("text") or "").strip() for p in parts if not p.get("error") and p.get("text"))
        if body.strip() and not stuck_on_empty_rows(body):
            pages[index] = (pages[index][0], "\n" + body + "\n\n")
            changed = True
    if not changed:
        return None
    return "".join(head + body for head, body in pages).strip()


async def ocr_per_file_doc_lai_bang_lap(files: list[dict]) -> list[dict]:
    """Như ``ocr_per_file``; tệp nào OCR kẹt lặp dòng bảng trống thì đọc lại trang đó theo dải ngang (xem trên).
    Cache vẫn giữ chữ gốc; lỗi khi đọc lại thì giữ kết quả cũ."""
    results = await ocr_per_file(files)
    out = []
    for item, result in zip(files, results):
        text = (result or {}).get("text")
        if result and not result.get("error") and stuck_on_empty_rows(text):
            try:
                fixed = await _reread_in_strips(item, str(text))
            except Exception as e:  # noqa: BLE001 — đọc lại là phần thêm, hỏng thì giữ chữ cũ
                logger.warning("OCR đọc lại theo dải lỗi (%s): %r", item.get("name"), e)
                fixed = None
            if fixed:
                mon.flag("ocr_strips")
                result = {**result, "text": fixed}
        out.append(result)
    return out


async def ocr_tokens_per_file(files: list[dict]) -> list[dict]:
    """OCR token/bbox cho màn rà soát, vẫn chỉ gọi dịch vụ Tiếng Nói."""
    try:
        results = await ocr_tiengnoi.ocr_tokens_per_file(
            files, max_tokens=settings.ocr_tiengnoi_fill_max_tokens
        )
    except Exception as exc:  # noqa: BLE001 — review best-effort, không fallback
        results = _error_results(files, exc)
        for item in results:
            item["tokens"] = []
    for item in results:
        item["provider"] = "tiengnoi"
    return results
