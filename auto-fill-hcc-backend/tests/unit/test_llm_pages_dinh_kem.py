import asyncio
import functools
import pathlib
import re

from app.attachments import llm_pages
from app.pipelines._shared.documents import dedupe_identical_files, page_head_tail
from app.procedures.registry import _ATTACH_PIPELINE
from app.services import ocr


def _ocr_text(total: int) -> str:
    return "\n\n".join(f"───── Trang {i}/{total} ─────\nnoi dung trang {i}" for i in range(1, total + 1))


def _kept(text: str) -> list[int]:
    return [int(n) for n in re.findall(r"Trang (\d+)/\d+", text)]


def test_tep_dai_giu_8_trang_dau_2_trang_cuoi():
    out = ocr.head_tail_pages(_ocr_text(25), 8, 2)
    assert _kept(out) == [1, 2, 3, 4, 5, 6, 7, 8, 24, 25]
    assert "lược bỏ trang 9–23" in out
    assert "noi dung trang 9\n" not in out and out.endswith("noi dung trang 25")


def test_tep_toi_da_10_trang_giu_nguyen_khong_trung_trang():
    for total in (1, 2, 9, 10):
        assert ocr.head_tail_pages(_ocr_text(total), 8, 2) == _ocr_text(total)
    assert _kept(ocr.head_tail_pages(_ocr_text(11), 8, 2)) == [1, 2, 3, 4, 5, 6, 7, 8, 10, 11]


def test_chi_cat_trong_khoi_llm_pages():
    url = "data:application/pdf;base64,AAAA"

    async def run():
        with ocr.preset_texts({url: _ocr_text(30)}):
            with ocr.llm_pages(8, 2):
                inside = await ocr.ocr_per_file([{"name": "a.pdf", "type": "application/pdf", "dataUrl": url}])
            outside = await ocr.ocr_per_file([{"name": "a.pdf", "type": "application/pdf", "dataUrl": url}])
        return inside[0]["text"], outside[0]["text"]

    inside, outside = asyncio.run(run())
    assert len(_kept(inside)) == 10
    assert outside == _ocr_text(30)


def test_pham_vi_ap_dung():
    planner = _ATTACH_PIPELINE["dang-ky-bien-dong-dat-dai-bac-ninh"]
    assert llm_pages.applies(planner, {})
    assert not llm_pages.applies(planner, {"splitDocuments": True})
    assert not llm_pages.applies(functools.partial(planner), {})
    assert not llm_pages.applies(_ATTACH_PIPELINE["chung-thuc-ban-sao"], {})


_SEGMENT_RE = re.compile(r"sourceSegments|pageIndexes|pageFrom|pageTo|tach_giay_to|declared_total"
                         r"|int\(match\.group\(2\)\)|representative_excerpt")
_DELEGATE_RE = re.compile(r"from app\.pipelines\.(\w+)\.attach[\w.]* import ([^\n(]+|\([^)]*\))")
_ROOT = pathlib.Path(__file__).resolve().parents[2] / "app" / "pipelines"


@functools.lru_cache(None)
def _cat_trang(package: str, seen: frozenset = frozenset()) -> bool:
    """Package (hoặc planner package khác nó ủy quyền) tự chia trang / tự chia hạn mức chữ cho mọi trang ở chế độ không tách."""
    if package in seen:
        return False
    for path in (_ROOT / package / "attach").rglob("*.py"):
        if "dinh_kem_tach" in path.parts or path.name == "prompt.py":
            continue
        text = path.read_text(encoding="utf-8")
        if _SEGMENT_RE.search(text):
            return True
        for other, names in _DELEGATE_RE.findall(text):
            if other != package and re.search(r"\bplan\w*\b|\bplanner\b", names) \
                    and _cat_trang(other, seen | {package}):
                return True
    return False


def test_package_tu_chia_trang_deu_duoc_giu_du_chu():
    thieu = sorted({fn.__module__.split(".")[2] for fn in _ATTACH_PIPELINE.values()
                    if fn.__module__.startswith("app.pipelines.") and _cat_trang(fn.__module__.split(".")[2])}
                   - llm_pages.FULL_PAGE_PACKAGES)
    assert thieu == [], f"Thêm vào llm_pages.FULL_PAGE_PACKAGES: {thieu}"


def test_cat_dau_cuoi_moi_trang_khi_chia_giay():
    page = "A" * 1000 + "B" * 5000 + "C" * 300
    out = page_head_tail(page)
    assert out == "A" * 1000 + " … " + "C" * 300
    assert page_head_tail("ngan") == "ngan"


def test_tep_trung_chi_gui_llm_mot_ban_va_van_chia_du():
    seen = []

    @dedupe_identical_files
    async def chia(pages_by_file, prompt):
        seen.append(sorted(pages_by_file))
        return [{"fileIndex": i, "pages": [1, 2], "documentName": prompt} for i in pages_by_file]

    pages = {0: ["p1", "p2"], 1: ["x"], 2: ["p1", "p2"]}
    docs = asyncio.run(chia(pages, "ten"))
    assert seen == [[0, 1]]
    assert sorted(d["fileIndex"] for d in docs) == [0, 1, 2]
    assert next(d for d in docs if d["fileIndex"] == 2) == {"fileIndex": 2, "pages": [1, 2], "documentName": "ten"}

    seen.clear()
    asyncio.run(chia({0: ["a"], 1: ["b"]}, "ten"))
    assert seen == [[0, 1]]
