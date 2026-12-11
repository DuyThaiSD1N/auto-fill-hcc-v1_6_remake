"""OCR Tiếng Nói vintern-v12 — POST /v1/ocr, batch nhiều tệp trong một request.

Gửi nhiều file trong 1 request multipart; server tự tách trang PDF, tự xoay ảnh và OCR
song song, trả results[] KHỚP THỨ TỰ files gửi lên. Keyless: để trống
`ocr_tiengnoi_api_key` = không gửi Bearer.

Đây là adapter OCR duy nhất của backend. `max_tokens` ngắn dùng cho phân loại; giới hạn dài
dùng cho fill và lập kế hoạch đính kèm.
"""
import asyncio
import base64
from contextlib import ExitStack
import logging
from pathlib import Path
import re
import time
from typing import BinaryIO

import fitz
import httpx

from app.config import settings
from app.monitor import recorder as mon
from app.services.endpoint_pool import Pool, Target

logger = logging.getLogger(__name__)

_DATA_URL_RE = re.compile(r"^data:([^;,]*)(;base64)?,(.*)$", re.DOTALL)


def _decode_data_url(f: dict) -> tuple[str, bytes, str]:
    """Giải mã contract cũ ``{name,type,dataUrl}`` của process/attach."""
    du = f.get("dataUrl") or ""
    m = _DATA_URL_RE.match(du)
    if not m:
        raise ValueError(f"dataUrl không hợp lệ cho {f.get('name')}")
    mime = m.group(1) or f.get("type") or "application/octet-stream"
    payload = m.group(3)
    payload += "=" * (-len(payload) % 4)
    raw = base64.b64decode(payload)
    return (f.get("name") or "file", raw, mime)


def _open_input(f: dict, stack: ExitStack) -> tuple[str, bytes | BinaryIO, str]:
    """Mở nguồn OCR dạng path mà không đưa cả file upload-session vào RAM.

    Chỉ cho đọc file nằm dưới kho upload-session; path do client tự gửi hoặc path traversal
    đều bị chặn trước khi mở file. ``ExitStack`` giữ handle sống đến khi httpx gửi xong.
    """
    path = str(f.get("path") or "").strip()
    if not path:
        return _decode_data_url(f)
    storage_root = (Path(settings.storage_dir) / "upload_sessions").resolve()
    resolved_path = Path(path).resolve()
    if not resolved_path.is_relative_to(storage_root):
        raise ValueError("Đường dẫn OCR nằm ngoài kho upload-session.")
    handle = stack.enter_context(resolved_path.open("rb"))
    mime = f.get("type") or "application/octet-stream"
    return (f.get("name") or resolved_path.name or "file", handle, mime)


# Máy OCR vừa lỗi (không với tới, quá trần, HTTP 5xx; LB thì quá trần không tính) bị xếp SAU trong khoảng này: một máy chết thì
# các request kế tiếp đi thẳng máy còn lại thay vì mất 10 s (không với tới) hay cả trần chờ (treo) cho
# mỗi phần. Không loại hẳn — mọi máy cùng lỗi vẫn thử đủ. LB (nếu có) gọi trước; máy chính / phụ do BE tự
# chia theo tốc độ đo được (app/services/endpoint_pool.py).
POOL = Pool(down_s=300)


def _ocr_targets() -> list[Target]:
    """Các máy OCR theo vai: LB (nếu có), máy chính, máy phụ (nếu có). Key phụ / LB trống → dùng key chính."""
    key = settings.ocr_tiengnoi_api_key
    targets = []
    if settings.ocr_tiengnoi_lb_base_url:
        targets.append(Target(settings.ocr_tiengnoi_lb_base_url, "lb", api_key=key))
    targets.append(Target(settings.ocr_tiengnoi_base_url, "chinh", api_key=key))
    if settings.fallback_ocr_tiengnoi_base_url:
        targets.append(Target(settings.fallback_ocr_tiengnoi_base_url, "phu",
                              api_key=settings.fallback_ocr_tiengnoi_api_key or key))
    return targets


# Máy OCR không với tới (tailnet rớt) phải bỏ qua nhanh để kịp sang máy còn lại.
_CONNECT_TIMEOUT_S = 10

# Quá trần chờ (ReadTimeout / WriteTimeout) nghĩa là gateway đã nhận request nhưng đang xếp hàng; gateway không dừng
# request client đã bỏ, nên gửi lại sang máy khác chỉ cộng thêm tải vào cùng cụm GPU (LB chia cho chính các máy đó)
# → lượt báo lỗi luôn, không chuyển máy, không gửi lại; và trong _BUSY_S sau đó không gửi kèm nhóm chậm.
# Chỉ không với tới / HTTP lỗi (trả về nhanh) mới chuyển máy.
_BUSY_S = 120.0
_busy_until = 0.0


def _is_busy_timeout(exc: BaseException) -> bool:
    return isinstance(exc, (httpx.ReadTimeout, httpx.WriteTimeout))


def _cluster_busy() -> bool:
    return time.monotonic() < _busy_until


def _rewind(decoded: list[tuple[str, bytes | BinaryIO, str]]) -> None:
    """Đưa con trỏ file handle về 0 trước khi gửi lại sang server dự phòng.

    httpx đã đọc hết stream ở lần POST trước → không seek lại thì server backup nhận file RỖNG.
    ``bytes`` (đến từ dataUrl) không cần seek.
    """
    for _name, data, _mime in decoded:
        seek = getattr(data, "seek", None)
        if callable(seek):
            seek(0)


async def _post_once(
    decoded: list[tuple[str, bytes | BinaryIO, str]],
    max_tokens: int | None,
    *,
    include_tokens: bool,
    base_url: str,
    api_key: str,
    timeout_s: float | None = None,
) -> dict:
    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    parts = [("files", (name, data, mime)) for (name, data, mime) in decoded]
    mt = settings.ocr_tiengnoi_max_tokens if max_tokens is None else max_tokens
    timeout = httpx.Timeout(timeout_s or settings.ocr_tiengnoi_timeout_ms / 1000, connect=_CONNECT_TIMEOUT_S)
    form_data = {"max_tokens": str(mt)}
    if include_tokens:
        form_data["include_tokens"] = "true"
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(
            base_url.rstrip("/") + "/v1/ocr",
            files=parts,
            data=form_data,
            headers=headers,
        )
    if r.status_code >= 400:
        raise RuntimeError(f"OCR tiengnoi HTTP {r.status_code}: {r.text[:300]}")
    return r.json()


async def _post(
    decoded: list[tuple[str, bytes | BinaryIO, str]],
    max_tokens: int | None = None,
    *,
    include_tokens: bool = False,
    timeout_s: float | None = None,
    avoid: frozenset[str] = frozenset(),
    units: int | None = None,
    progress: dict | None = None,
) -> dict:
    """POST OCR theo POOL.order: máy lỗi thì seek(0) rồi thử máy kế. ``avoid`` = máy vừa trả trang lỗi (xếp cuối);
    ``units`` = số trang của lượt để đo tốc độ máy (mặc định số tệp). Kết quả mang ``_served`` = máy đã trả lời.
    ``progress["url"]`` = máy đang chờ, để bản gửi kèm khi nhóm treo né đúng máy đó."""
    last_exc: Exception | None = None
    for idx, target in enumerate(POOL.order(_ocr_targets(), avoid=avoid)):
        if progress is not None:
            progress["url"] = target.url
        if idx > 0:
            _rewind(decoded)
        try:
            async with mon.span("ocr.server", target=target.kind, attempt=idx + 1):
                # LB quá trần = một máy phía sau đang chậm, không phải LB hỏng: giữ LB đầu hàng để LB tự né máy
                # chậm; bỏ LB thì BE gọi thẳng chia đều vào chính máy chậm đó.
                with POOL.track(target.url, keep_on=lambda e, lb=target.kind == "lb": lb and _is_busy_timeout(e)) as m:
                    m["units"] = units or len(decoded)
                    data = await _post_once(
                        decoded, max_tokens, include_tokens=include_tokens,
                        base_url=target.url, api_key=target.api_key, timeout_s=timeout_s,
                    )
            # Máy phục vụ (lb / chinh / phu) đếm vào timing.n; phải chuyển máy sau một máy lỗi → cờ ocr_fallback.
            mon.count(f"ocr_{target.kind}")
            if idx > 0:
                mon.flag("ocr_fallback")
                logger.warning("OCR %s [%s] OK sau khi máy trước lỗi", target.kind, target.url)
            data["_served"] = target.url
            return data
        except Exception as e:  # noqa: BLE001
            last_exc = e
            logger.warning("OCR %s lỗi [%s]: %r", target.kind, type(e).__name__, e)
            if _is_busy_timeout(e):
                global _busy_until
                _busy_until = time.monotonic() + _BUSY_S
                mon.flag("ocr_busy")
                raise
    raise last_exc if last_exc else RuntimeError("Không có endpoint OCR nào khả dụng")


def _tokens(res: dict) -> list[dict]:
    out: list[dict] = []
    groups = [(None, res.get("tokens") or [])]
    groups.extend(
        (page.get("page"), page.get("tokens") or [])
        for page in (res.get("pages") or [])
        if isinstance(page, dict)
    )
    for page_no, tokens in groups:
        for token in tokens:
            if not isinstance(token, dict):
                continue
            item = {
                "text": token.get("text") or "",
                "bbox": token.get("bbox") or [0, 0, 0, 0],
                "confidence": token.get("confidence", 0),
            }
            if token.get("page") is not None:
                item["page"] = token.get("page")
            elif page_no is not None:
                item["page"] = page_no
            out.append(item)
    return out


# Gateway OCR song song theo trang nhưng có trần mỗi request → hồ sơ nhiều trang gửi một request
# phải xếp hàng. Chia nhóm tệp liền nhau gửi song song: đo trên OCR prod, 4 nhóm nhanh ~1,7 lần,
# chữ OCR không lệch hơn gửi lại một lần; 8 nhóm không nhanh thêm đáng kể mà chiếm gấp đôi chỗ của
# người dùng khác. Hồ sơ ít trang lợi chưa tới 1 giây → vẫn một request.
_MAX_GROUPS = 4
_GROUP_MIN_PAGES = 9
# Một PDF nhiều trang cũng xếp hàng trong trần song song của một request → cắt thành vài PDF con gửi
# song song rồi ghép lại đúng khuôn "Trang i/N" của gateway. Đo trên OCR prod (18 PDF thật 6–97 trang):
# 6–15 trang nhanh 1,6–2,1 lần khi cắt phần 2–4 trang; 16–40 trang tốt nhất 4 trang/phần (~2,3 lần);
# trên 40 trang phần to hơn, khoảng 8 phần là đủ (~2,8 lần) — cắt quá nhiều phần lại chậm. Chữ OCR không
# lệch hơn gửi lại nguyên tệp. Dưới 6 trang không đáng cắt.
_SPLIT_MIN_PAGES = 6
_MAX_PARTS = 8
_PAGE_HEADER = "───── Trang {page}/{total} ─────"


def _page_count(f: dict, data: bytes | BinaryIO) -> int:
    """Số trang để chia nhóm; ảnh và tệp không mở được tính 1."""
    try:
        if isinstance(data, (bytes, bytearray)):
            if bytes(data[:5]) != b"%PDF-":
                return 1
            document = fitz.open(stream=data, filetype="pdf")
        else:
            document = fitz.open(str(f.get("path")))
        try:
            return max(1, document.page_count)
        finally:
            document.close()
    except Exception:  # noqa: BLE001 - chỉ để chia nhóm, sai thì gửi như ảnh một trang
        return 1


def _page_groups(pages: list[int], max_groups: int = _MAX_GROUPS) -> list[list[int]]:
    """Nhóm chỉ số tệp LIỀN NHAU, cân theo số trang (không tách tệp)."""
    count = min(max_groups, len(pages))
    if count < 2 or sum(pages) < _GROUP_MIN_PAGES:
        return [list(range(len(pages)))]
    target = sum(pages) / count
    groups: list[list[int]] = []
    current: list[int] = []
    filled = 0
    for index, page in enumerate(pages):
        if current and filled + page / 2 > target and len(groups) < count - 1:
            groups.append(current)
            current, filled = [], 0
        current.append(index)
        filled += page
    return groups + [current]


def _cut_pdf(raw: bytes, first: int, last: int) -> bytes:
    source = fitz.open(stream=raw, filetype="pdf")
    part = fitz.open()
    try:
        part.insert_pdf(source, from_page=first, to_page=last)
        return part.tobytes(garbage=1)
    finally:
        part.close()
        source.close()


def _split_units(
    decoded: list[tuple[str, bytes | BinaryIO, str]], pages: list[int],
) -> list[tuple[int, int, tuple[str, bytes | BinaryIO, str]]]:
    """(chỉ số tệp, số trang, input gửi OCR); PDF đủ lớn cắt thành các phần trang liền nhau."""
    units = []
    for index, ((name, data, mime), count) in enumerate(zip(decoded, pages)):
        if count < _SPLIT_MIN_PAGES:
            units.append((index, count, (name, data, mime)))
            continue
        raw = data if isinstance(data, (bytes, bytearray)) else data.read()
        size = max(-(-count // _MAX_PARTS), min(4, -(-count // 4)))
        for first in range(0, count, size):
            last = min(count, first + size) - 1
            units.append((index, last - first + 1, (name, _cut_pdf(bytes(raw), first, last), "application/pdf")))
    return units


def _merge_parts(parts: list[tuple[int, dict | None]]) -> dict | None:
    """Ghép kết quả các phần của MỘT tệp như gateway trả cho cả tệp (đánh lại số trang toàn tệp)."""
    if len(parts) == 1:
        return parts[0][1]
    pages: list[dict] = []
    missing: list[str] = []
    for count, res in parts:
        got = (res or {}).get("pages") if isinstance((res or {}).get("pages"), list) else None
        if res is None or got is None:
            got = [{"ok": False, "text": ""}] * count
            first = len(pages) + 1
            missing.append(str(first) if count == 1 else f"{first}–{first + count - 1}")
        pages.extend(got)
    total = len(pages)
    pages = [{**page, "index": i} for i, page in enumerate(pages)]
    return {
        "ok": all(page.get("ok") is not False for page in pages),
        "num_pages": total,
        "pages": pages,
        "text": "\n\n".join(
            f"{_PAGE_HEADER.format(page=i + 1, total=total)}\n{page.get('text') or ''}" for i, page in enumerate(pages)
        ),
        # Phần mất hẳn phải mang lỗi: tệp có lỗi không vào cache OCR và lộ ra trong trace, không thì bấm
        # lại vẫn nhận nguyên bản thiếu trang từ cache.
        "error": "; ".join(filter(None, [
            f"OCR thiếu trang {', '.join(missing)}" if missing else "",
            next((res.get("error") for _c, res in parts if res and res.get("error")), None),
        ])) or None,
    }


# Một nhóm rơi vào máy đang tắc (LB chia lần lượt không né máy bận) phải chờ hết trần (72–108 s với hồ
# sơ 14–26 trang) mới sang máy khác, trong khi các nhóm cùng lượt xong sau 2–20 s → cả hồ sơ chờ theo nó.
# Nhóm chờ quá _HEDGE_FACTOR lần nhóm chậm nhất đã xong (và quá _HEDGE_MIN_S) thì gửi thêm một bản sang máy
# khác, lấy bản về trước, huỷ bản kia. Chỉ áp khi có nhóm đã xong để so — lượt một nhóm giữ nguyên. Cụm đang
# quá trần (_cluster_busy) thì không gửi kèm: nhóm chậm là do cả cụm xếp hàng, bản kèm chỉ nối thêm vào hàng.
_HEDGE_FACTOR = 2.5
_HEDGE_MIN_S = 15.0
_HEDGE_TICK_S = 1.0


def _own_bytes(items: list[tuple[str, bytes | BinaryIO, str]]) -> list[tuple[str, bytes, str]]:
    """Bản gửi kèm đọc tệp riêng: bản gốc có thể đang seek/đọc lại handle khi chuyển máy."""
    return [(name, data if isinstance(data, (bytes, bytearray)) else Path(data.name).read_bytes(), mime)
            for name, data, mime in items]


async def _gather_hedged(
    decoded: list[tuple[str, bytes | BinaryIO, str]],
    groups: list[list[int]],
    max_tokens: int | None,
    *,
    include_tokens: bool,
    timeout_s: float,
    pages: list[int],
) -> list[dict | BaseException]:
    """Như ``gather(_post(nhóm)…, return_exceptions=True)`` nhưng nhóm chậm bất thường được gửi kèm sang máy khác."""
    loop = asyncio.get_running_loop()
    started = loop.time()

    def send(items, group, progress=None, avoid=frozenset()):
        return asyncio.ensure_future(_post(
            items, max_tokens, include_tokens=include_tokens, timeout_s=timeout_s,
            units=sum(pages[i] for i in group), progress=progress, avoid=avoid,
        ))

    progress: list[dict] = [{} for _ in groups]
    tasks: list[list[asyncio.Future]] = [
        [send([decoded[i] for i in group], group, progress[k])] for k, group in enumerate(groups)
    ]
    out: list[dict | BaseException | None] = [None] * len(groups)
    done_s: list[float] = []
    pending = set(range(len(groups)))
    try:
        while pending:
            await asyncio.wait([t for k in pending for t in tasks[k]], timeout=_HEDGE_TICK_S,
                               return_when=asyncio.FIRST_COMPLETED)
            elapsed = loop.time() - started
            for k in list(pending):
                ok = next((t for t in tasks[k] if t.done() and not t.cancelled() and t.exception() is None), None)
                if ok is not None:
                    out[k] = ok.result()
                    done_s.append(elapsed)
                elif all(t.done() for t in tasks[k]):
                    out[k] = tasks[k][0].exception() or tasks[k][-1].exception()
                else:
                    continue
                pending.discard(k)
                for t in tasks[k]:
                    t.cancel()
            if not done_s or len(groups) < 2 or elapsed < max(_HEDGE_MIN_S, _HEDGE_FACTOR * max(done_s)):
                continue
            if _cluster_busy():
                continue
            for k in pending:
                if len(tasks[k]) == 1:
                    items = await asyncio.to_thread(_own_bytes, [decoded[i] for i in groups[k]])
                    busy = progress[k].get("url")
                    tasks[k].append(send(items, groups[k], avoid=frozenset({busy} if busy else ())))
                    mon.flag("ocr_hedge")
                    logger.warning("OCR nhóm %d tệp chờ %.0f s (nhóm khác xong sau %.0f s) → gửi kèm máy khác",
                                   len(groups[k]), elapsed, max(done_s))
    finally:
        for group_tasks in tasks:
            for t in group_tasks:
                if t.done() and not t.cancelled():
                    t.exception()  # bản thua đã lỗi xong: đánh dấu đã đọc, khỏi log "never retrieved"
                t.cancel()
    return out


async def _post_groups(
    decoded: list[tuple[str, bytes | BinaryIO, str]],
    groups: list[list[int]],
    max_tokens: int | None,
    *,
    include_tokens: bool,
    pages: list[int],
) -> list[dict | None]:
    """Kết quả theo đúng thứ tự tệp; tệp OCR trả ``ok: false`` gửi lại chung một lần, thử máy dự phòng TRƯỚC: máy
    chính trả HTTP 200 mà trang lỗi (vLLM hỏng) thì không sang dự phòng ở lượt đầu. Nhóm hỏng (quá trần, mọi máy
    không với tới) KHÔNG gửi lại — quá trần là cụm đang xếp hàng, gửi lại chỉ nối thêm vào hàng.
    Chỉ khi mọi nhóm hỏng mới ném lỗi như gửi một request.
    """
    # Một trần cho mọi lượt: lúc cụm xếp hàng, request vài trang vẫn về được nếu chờ đủ; bỏ sớm thì mất trắng
    # thời gian đã chờ mà gateway vẫn làm tiếp phần bị bỏ.
    timeout_s = settings.ocr_tiengnoi_timeout_ms / 1000
    datas = await _gather_hedged(decoded, groups, max_tokens, include_tokens=include_tokens,
                                 timeout_s=timeout_s, pages=pages)
    if all(isinstance(data, BaseException) for data in datas):
        raise datas[0]
    results: list[dict | None] = [None] * len(decoded)
    served = frozenset(data.pop("_served", "") for data in datas if not isinstance(data, BaseException))
    for group, data in zip(groups, datas):
        if isinstance(data, BaseException):
            logger.warning("OCR nhóm %d tệp hỏng ở mọi máy: %r", len(group), data)
            continue
        for index, res in zip(group, data.get("results") or []):
            results[index] = res
    failed = [i for i, res in enumerate(results) if res is not None and res.get("ok") is False]
    if failed:
        mon.flag("ocr_retry")
        _rewind([decoded[i] for i in failed])
        try:
            data = await _post([decoded[i] for i in failed], max_tokens, include_tokens=include_tokens,
                               timeout_s=timeout_s, avoid=served)  # máy vừa trả trang lỗi thử sau cùng
        except Exception as e:  # noqa: BLE001 - giữ kết quả lần đầu
            logger.warning("OCR gửi lại %d tệp lỗi: %r", len(failed), e)
            return results
        for index, res in zip(failed, data.get("results") or []):
            if res and res.get("ok") is not False:
                results[index] = res
    return results


async def _ocr_per_file(
    files: list[dict],
    max_tokens: int | None = None,
    *,
    include_tokens: bool = False,
) -> list[dict]:
    """OCR các file (một request, hoặc vài nhóm song song khi nhiều trang) → [{name, type, text, error?}]
    khớp thứ tự input.

    max_tokens: None → dùng ocr_tiengnoi_max_tokens (classify, ngắn). Fill truyền giá trị cao hơn.
    """
    out = [{"name": f.get("name"), "type": f.get("type"), "text": ""} for f in files]
    if not files:
        return out
    with ExitStack() as stack:
        with mon.span("pre.decode", files=len(files)) as dec:
            decoded = [_open_input(f, stack) for f in files]
            dec.attrs["bytes"] = sum(len(d) for _n, d, _m in decoded if isinstance(d, (bytes, bytearray)))
            pages = [_page_count(f, d) for f, (_n, d, _m) in zip(files, decoded)]
            units = await asyncio.to_thread(_split_units, decoded, pages)
            # Có tệp bị cắt thì mỗi phần cần request riêng mới song song được → nới trần số request.
            groups = _page_groups([count for _i, count, _d in units], _MAX_PARTS if len(units) > len(files) else _MAX_GROUPS)
            dec.attrs["parts"] = len(units)
            dec.attrs["groups"] = len(groups)
        unit_results = await _post_groups(
            [d for _i, _c, d in units], groups, max_tokens,
            include_tokens=include_tokens, pages=[count for _i, count, _d in units],
        )
        results = [
            _merge_parts([(count, res) for (index, count, _d), res in zip(units, unit_results) if index == file_index])
            for file_index in range(len(files))
        ]
    with mon.span("ocr.split", files=len(files)) as split:
        pages: list[int | None] = []
        for i, o in enumerate(out):
            if results[i] is not None:
                res = results[i] or {}
                o["text"] = res.get("text") or ""
                if include_tokens:
                    o["tokens"] = _tokens(res)
                if res.get("ok") is False and res.get("error"):
                    o["error"] = str(res.get("error"))
                page_list = res.get("pages")
                pages.append(len(page_list) if isinstance(page_list, list) else res.get("page_count"))
            else:
                o["error"] = "thiếu kết quả từ OCR tiengnoi"
                pages.append(None)
        split.attrs["pages"] = pages
    return out


async def ocr_per_file(files: list[dict], max_tokens: int | None = None) -> list[dict]:
    return await _ocr_per_file(files, max_tokens)


async def ocr_tokens_per_file(files: list[dict], max_tokens: int | None = None) -> list[dict]:
    """OCR phục vụ rà soát; tận dụng token nếu response có, nếu không trả `tokens=[]`."""
    out = await _ocr_per_file(files, max_tokens, include_tokens=True)
    for item in out:
        item.setdefault("tokens", [])
    return out


def pdf_page_count(f: dict) -> int:
    """Số trang của một tệp OCR (PDF đọc thật; ảnh / tệp không mở được tính 1)."""
    try:
        with ExitStack() as stack:
            _name, data, _mime = _open_input(f, stack)
            return _page_count(f, data)
    except Exception:  # noqa: BLE001 - không đếm được thì coi như một trang (OCR như cũ)
        return 1


def join_pages(pages: list[dict], total: int) -> str:
    """Chữ nhiều trang theo đúng khuôn "Trang i/N" của gateway; ``total`` = số trang CẢ tệp."""
    return "\n\n".join(
        f"{_PAGE_HEADER.format(page=i + 1, total=total)}\n{page.get('text') or ''}" for i, page in enumerate(pages)
    )


async def ocr_page_range(f: dict, first: int, last: int, max_tokens: int | None) -> list[dict]:
    """OCR trang ``first``..``last`` (đếm từ 0, gồm ``last``) của MỘT PDF → đúng ``last - first + 1`` trang
    ``{ok, text}``; trang không đọc được mang ``ok: False``. Khoảng dài vẫn cắt phần gửi song song như cả tệp."""
    count = last - first + 1
    missing = [{"ok": False, "text": ""} for _ in range(count)]
    with ExitStack() as stack:
        name, data, _mime = _open_input(f, stack)
        raw = data if isinstance(data, (bytes, bytearray)) else await asyncio.to_thread(data.read)
        part = await asyncio.to_thread(_cut_pdf, bytes(raw), first, last)
    decoded = [(name, part, "application/pdf")]
    units = await asyncio.to_thread(_split_units, decoded, [count])
    groups = _page_groups([c for _i, c, _d in units], _MAX_PARTS if len(units) > 1 else _MAX_GROUPS)
    try:
        unit_results = await _post_groups([d for _i, _c, d in units], groups, max_tokens,
                                          include_tokens=False, pages=[c for _i, c, _d in units])
    except Exception as e:  # noqa: BLE001 - mọi máy đều hỏng: trả trang thiếu, người gọi tự quyết
        logger.warning("OCR khoảng trang %d–%d lỗi: %r", first + 1, last + 1, e)
        return missing
    merged = _merge_parts([(c, res) for (_i, c, _d), res in zip(units, unit_results)])
    got = (merged or {}).get("pages")
    if not isinstance(got, list) or len(got) != count:
        return missing
    return [{"ok": page.get("ok") is not False, "text": page.get("text") or ""} for page in got]
