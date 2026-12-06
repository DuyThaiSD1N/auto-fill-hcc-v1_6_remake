"""Thủ tục nào cho extension gửi BẢN NÉN ở bước đính kèm (cờ `attachCompress` trong danh mục thủ tục).

Bước đính chỉ cần tệp để OCR + phân loại; tệp đính lên cổng vẫn là bản gốc ở máy quầy. Gửi bản nén (cùng bản đã
gửi ở bước điền) thì không phải tải lại hàng chục MB qua mạng xã chậm, và BE trúng tệp đã lưu + cache OCR.

Không bật cho planner đọc DUNG LƯỢNG hay BYTES của tệp nhận được: chia dòng / ô dự phòng theo trần dung lượng cổng,
tự nén thay tệp (`replaceFiles`) — bản nén làm các phép đó sai lệch so với tệp gốc sẽ đính lên cổng. Nhận diện bằng
cách quét mã nguồn gói `attach/` của thủ tục, rồi theo dây import sang mã đính kèm / `_shared` khác: import cả
module thì quét cả module, import tên hàm thì chỉ quét hàm đó và các hàm cùng module nó gọi. Mẫu quét cố ý rộng: bắt
nhầm chỉ khiến thủ tục đó gửi bản gốc như trước.
"""

import ast
import inspect
import pathlib
import re
from functools import lru_cache
from typing import Callable

_PIPELINES = pathlib.Path(__file__).resolve().parent.parent / "pipelines"
# `_pdf_bytes(` không tính: các khung "tách giấy theo trang" cắt PDF chỉ để phân loại rồi trỏ kế hoạch về tệp gốc bằng
# sourceSegments (extension cắt trang trên bản gốc); bản nén giữ nguyên số trang. `replaceFiles` chỉ tính khi planner
# GÁN khoá này (tự nén thay tệp), không tính dòng xoá khoá (`result.pop("replaceFiles", None)`).
_READS_SIZE_RE = re.compile(
    r"_size\(|(?<!_pdf)_bytes\(|def size\(|[\"']replaceFiles[\"']\s*(?::|\]\s*=)|SHRINK|_BYTES|\d\s*\*\s*1024"
    r"|\bMB\b|\bMb\b|dung lượng|len\(_decode|len\((?:base64\.)?b64decode|\.size\b|bytes_per"
)
_WHOLE = "*"  # quét cả module


def _attach_dir(plan: Callable) -> pathlib.Path | None:
    path = pathlib.Path(inspect.getsourcefile(inspect.unwrap(plan)) or "").resolve()
    for parent in (path, *path.parents):
        if parent.name == "attach":
            return parent
    return None


def _source_file(base: pathlib.Path) -> pathlib.Path | None:
    for candidate in (base.with_suffix(".py"), base / "__init__.py"):
        if candidate.is_file():
            return candidate.resolve()
    return None


def _import_targets(file: pathlib.Path, node: ast.ImportFrom) -> dict[str, tuple[pathlib.Path, str]]:
    """Tên cục bộ → (tệp nguồn, tên gốc trong tệp đó | _WHOLE khi tên là module con)."""
    if node.level:
        base = file.parent
        for _ in range(node.level - 1):
            base = base.parent
        base = base.joinpath(*(node.module or "").split(".")) if node.module else base
    elif (node.module or "").startswith("app.pipelines."):
        base = _PIPELINES.joinpath(*node.module.split(".")[2:])
    else:
        return {}
    out = {}
    for alias in node.names:
        sub = _source_file(base / alias.name)
        if sub:
            out[alias.asname or alias.name] = (sub, _WHOLE)
        elif (module := _source_file(base)) is not None:
            out[alias.asname or alias.name] = (module, alias.name)
    # Chỉ theo dây sang mã đính kèm / dùng chung; mapper, prompt trích xuất không đụng tệp ở bước đính.
    return {k: v for k, v in out.items() if "attach" in v[0].parts or "_shared" in v[0].parts}


class _Module:
    """Một tệp nguồn đã phân tích sẵn: import, mã nguồn và các tên mà từng định nghĩa cấp module dùng tới."""

    def __init__(self, file: pathlib.Path) -> None:
        self.text = file.read_text(encoding="utf-8")
        tree = ast.parse(self.text)
        lines = self.text.splitlines()
        self.imports: dict[str, tuple[pathlib.Path, str]] = {}
        self.source: dict[str, str] = {}
        self.uses: dict[str, set[str]] = {}
        for node in tree.body:
            names = []
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names = [node.name]
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names = [t.id for t in targets if isinstance(t, ast.Name)]
            used = set()
            for child in ast.walk(node):
                if isinstance(child, ast.Name):
                    used.add(child.id)
                elif isinstance(child, ast.ImportFrom):
                    self.imports.update(_import_targets(file, child))
            for name in names:
                self.source[name] = "\n".join(lines[node.lineno - 1:node.end_lineno])
                self.uses[name] = used


@lru_cache(maxsize=None)
def _parsed(file: pathlib.Path) -> _Module:
    return _Module(file)


_RESULT: dict[tuple[pathlib.Path, str], bool] = {}


def _reads_size(file: pathlib.Path, name: str, seen: set[tuple[pathlib.Path, str]]) -> bool:
    if (file, name) in _RESULT:
        return _RESULT[(file, name)]
    if (file, name) in seen or (file, _WHOLE) in seen:
        return False
    seen.add((file, name))
    _RESULT[(file, name)] = result = _scan(file, name, seen)
    return result


def _scan(file: pathlib.Path, name: str, seen: set[tuple[pathlib.Path, str]]) -> bool:
    module = _parsed(file)
    if name == _WHOLE:
        if _READS_SIZE_RE.search(module.text):
            return True
        follow = module.imports.values()
    else:
        # Hàm / hằng được import + mọi tên cùng module mà chúng dùng tới.
        used, todo = set(), [name]
        while todo:
            current = todo.pop()
            if current in used or current not in module.source:
                continue
            used.add(current)
            if _READS_SIZE_RE.search(module.source[current]):
                return True
            todo += module.uses[current]
        used |= {n for current in used for n in module.uses[current]}
        follow = [target for local, target in module.imports.items() if local in used]
    return any(_reads_size(source, original, seen) for source, original in follow)


@lru_cache(maxsize=None)
def allows_compressed_upload(plan: Callable) -> bool:
    # Lớp bọc tự nén tệp vượt trần cổng (vd. lao_cai_nen_tep) đọc dung lượng tệp gốc → phải nhận bản gốc.
    if getattr(plan, "reads_file_size", False):
        return False
    attach = _attach_dir(plan)
    if attach is None:
        return False
    seen: set[tuple[pathlib.Path, str]] = set()
    try:
        return not any(_reads_size(f.resolve(), _WHOLE, seen) for f in sorted(attach.rglob("*.py")))
    except (OSError, SyntaxError, ValueError):
        # Không đọc được mã nguồn → gửi bản gốc như cũ; không được làm hỏng danh mục thủ tục.
        return False
