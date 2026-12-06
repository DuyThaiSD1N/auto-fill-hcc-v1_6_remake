"""Cổng Lào Cai (dichvucong.laocai.gov.vn, cả bản thử) chặn tệp trên 6 MB.

Tệp vượt được vẽ lại thành PDF ảnh JPEG theo thang nén của ``cai_chinh_dvc_moi`` cho tới khi lọt ``_TARGET_BYTES``;
planner lập kế hoạch trên bản nén (nên không loại tệp), kết quả trả bản nén ở ``replaceFiles`` (khoá = fileIndex) để
extension đính thay bản gốc — cùng contract với thủ tục Lai Châu. Nén hết thang vẫn vượt thì giữ bản gốc → planner tự
loại kèm cảnh báo như trước. Bản nén giữ nguyên số trang nên ``sourceSegments`` (tách trang) vẫn đúng.
"""

import asyncio
import base64
import functools
from pathlib import Path

from app.pipelines.cai_chinh_dvc_moi.attach.dinh_kem_khong_tach.planner import shrink_file

_MAX_FILE_BYTES = 6 * 1024 * 1024
# Đích nén: dưới 6 MB của cổng, chừa biên cho cả cách tính 6.000.000 lẫn 6 MiB.
_TARGET_BYTES = 5_800_000


def _size(data_url: str) -> int:
    payload = data_url.split(",", 1)[1] if "," in data_url else data_url
    return max(0, (len(payload) * 3) // 4 - payload[-2:].count("="))


async def _shrink_oversized(files: list, errors: list[str]) -> dict[str, dict]:
    done: dict[str, tuple[bytes, str] | None] = {}
    replaced: dict[str, dict] = {}
    for index, file in enumerate(files):
        data_url = str(file.dataUrl or "")
        original = _size(data_url)
        if original <= _MAX_FILE_BYTES:
            continue
        if data_url not in done:  # tệp trùng nội dung chỉ nén một lần
            try:
                raw = base64.b64decode(data_url.split(",", 1)[1] if "," in data_url else data_url)
                done[data_url] = await asyncio.to_thread(shrink_file, raw, _TARGET_BYTES)
            except Exception as exc:  # noqa: BLE001 — nén hỏng thì giữ bản gốc, planner loại kèm cảnh báo
                errors.append(f"Không nén được tệp '{file.name}': {exc}")
                done[data_url] = None
        result = done[data_url]
        if not result or len(result[0]) > _MAX_FILE_BYTES:
            continue
        out, level = result
        replaced[str(index)] = {
            "name": f"{Path(str(file.name or '')).stem or 'tai-lieu'}.pdf",
            "type": "application/pdf",
            "dataUrl": "data:application/pdf;base64," + base64.b64encode(out).decode(),
            "originalBytes": original,
            "bytes": len(out),
            "level": level,
        }
    return replaced


def nen_tep_qua_6mb(plan):
    """Bọc ``plan`` của thủ tục Lào Cai: nén tệp vượt 6 MB trước khi planner chạy."""

    @functools.wraps(plan)
    async def wrapped(files, options=None, session=None):
        errors: list[str] = []
        replaced = await _shrink_oversized(files, errors)
        if replaced:
            files = [
                file.model_copy(update={k: replaced[str(i)][k] for k in ("name", "type", "dataUrl")})
                if str(i) in replaced else file
                for i, file in enumerate(files)
            ]
        result = await plan(files, options, session)
        if not isinstance(result, dict):
            return result
        if replaced:
            result["replaceFiles"] = {**(result.get("replaceFiles") or {}), **replaced}
            extracted = result.get("extracted")
            if isinstance(extracted, dict):
                extracted["shrunk"] = [
                    {"fileIndex": int(i), "name": r["name"], "originalBytes": r["originalBytes"],
                     "bytes": r["bytes"], "level": r["level"]}
                    for i, r in replaced.items()
                ]
        if errors:
            result["errors"] = [*(result.get("errors") or []), *errors]
        return result

    wrapped.reads_file_size = True
    return wrapped
