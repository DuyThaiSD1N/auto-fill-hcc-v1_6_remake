from pathlib import Path

from app.channels.handfree.documents.mobile_page import render_mobile_page


def test_mobile_page_scans_many_pages_into_one_pdf_before_upload():
    html = render_mobile_page("HS-TEST-SCAN")

    assert 'id="scanBtn"' in html
    assert 'id="pdf" accept="application/pdf"' in html
    assert 'import("/static/mobile/handfree/scanner/index.js")' in html
    assert 's.src = "/static/mobile/handfree/vendor/pdf-lib.min.js"' in html
    assert "const pdfBlob = await imagesToPdf" in html
    assert 'const job = upload([pdf], ""' in html
    assert html.index("imagesToPdf(images.map") < html.index('upload([pdf], ""')
    # Nếu ghép/gửi lỗi phải giữ các trang để thử lại, không âm thầm gửi từng ảnh rời.
    assert html.index("scanner.clearImages();") > html.index("if (!ok)")
    assert "đính từng ảnh" not in html


def test_mobile_page_uses_new_runtime_capture_store_and_safe_fallbacks():
    html = render_mobile_page("HS-TEST-RUNTIME")

    assert 'mode: "auto"' in html
    assert 'performance: { warmup: true, adaptive: true }' in html
    assert 'tuning: { autoCapture: false }' in html
    assert 'scanner.on("modechange"' in html
    assert 'scanner.on("performance"' in html
    assert "scanner.getImages()" in html
    assert "scanner.removeImage(image.id)" in html
    assert "scanner.clearImages()" in html
    # Detect/crop là enhancement: không nhận được bốn góc vẫn phải chụp toàn bộ frame.
    assert 'scanMode === "scanic"' in html
    assert 'await scanner.switchMode("native")' in html
    assert html.index('await scanner.switchMode("native")') < html.index("res = await scanner.capture();", html.index('await scanner.switchMode("native")'))
    assert 'scanner.switchMode("auto").catch' in html
    assert "Chưa bắt được giấy tờ" not in html
    assert "let scanShots" not in html
    assert "isZaloIOS" in html
    assert 'id="zaloSafariGuide"' in html
    assert "Mở trang này bằng Safari để chụp giấy tờ" in html
    assert "Bấm dấu 3 chấm ở góc trên bên phải" in html
    assert "Mở bằng Safari" in html
    assert "navigator.maxTouchPoints" in html
    assert '$("zaloSafariGuide").style.display = "flex"' in html
    assert 'id="uploadWorkspace"' in html
    assert '$("uploadWorkspace").hidden = true' in html
    assert "flex-direction:row" in html
    assert "animation:zalo-blue-pulse" in html
    assert "animation:zalo-red-pulse" not in html
    assert "animation:safari-blue-pulse" in html
    assert "prefers-reduced-motion: reduce" in html
    workspace_start = html.index('id="uploadWorkspace"')
    workspace_end = html.index("</div>", html.index('id="pdf"', workspace_start))
    for element_id in ("docs", "gallery", "pdfBtn", "scanBtn", "finish"):
        assert workspace_start < html.index(f'id="{element_id}"') < workspace_end


def test_mobile_page_does_not_regress_to_zero_while_upload_is_in_flight():
    html = render_mobile_page("HS-TEST-UPLOAD-RACE")

    assert "let activeUploads = 0;" in html
    assert "let uploadGeneration = 0;" in html
    assert 'cache: "no-store"' in html
    assert "hadActiveUploads" in html
    assert "generationAtStart !== uploadGeneration" in html
    assert "Đang gửi và xử lý" in html
    assert "bỏ progress cũ" in html
    assert 'render(data.progress, { source: "complete" })' in html


def test_upload_progress_revision_increases_with_server_update_time():
    from datetime import datetime, timedelta, timezone

    from app.upload_session.store import progress

    session = {
        "required_docs": [],
        "files": [],
        "complete": False,
        "updated_at": datetime(2026, 8, 24, 12, 30, tzinfo=timezone.utc),
    }
    before = progress(session)
    session["updated_at"] += timedelta(microseconds=1)
    after = progress(session)

    assert before["files_count"] == 0
    assert after["revision"] > before["revision"]


def test_mobile_scanner_static_assets_are_mounted_and_present():
    root = Path(__file__).parents[3]
    expected = (
        "app/channels/handfree/documents/static/scanner/index.js",
        "app/channels/handfree/documents/static/vendor/pdf-lib.min.js",
    )

    for relative_path in expected:
        path = root / relative_path
        assert path.is_file()
        assert path.stat().st_size > 0

    scanner_root = root / "app/channels/handfree/documents/static/scanner"
    bundle = (scanner_root / "index.js").read_text()
    assert "ScannerRuntime" in bundle
    assert "CaptureStore" in bundle
    assert list((scanner_root / "chunks").glob("scanic-mlDetector-*.js"))
    assert list((scanner_root / "chunks").glob("scanic-ort.wasm.min-*.js"))


def test_hai_trang_mobile_nen_bang_nen_tep_truoc_khi_gui():
    """Cả 2 trang điện thoại nén bằng /static/nen-tep.js (bản dùng chung với 2 extension): ảnh ~300 KB, PDF thay ảnh quét
    bên trong; ảnh scan nén từng trang trước khi gộp PDF; tên ảnh đổi đuôi khi đổi sang JPEG."""
    from app.upload_session.mobile_page import render_mobile_page as render_autofill

    for render in (render_mobile_page, render_autofill):
        html = render("HS-TEST-NEN")
        assert '<script src="/static/nen-tep.js"></script>' in html
        assert "async function nenTruocKhiGui(f, isPdf)" in html and "return NenTep.forUpload(f);" in html
        assert "NenTep.forUpload(blob, { giayTo: false })" in html
        assert "function compress(" not in html and "shrinkPdf" not in html
    hf = render_mobile_page("HS-TEST-NEN")
    assert 'fd.append("files", out, isPdf ? (f.name || "tai-lieu.pdf") : tenSauNen(f.name, out, "anh.jpg"));' in hf
    af = render_autofill("HS-TEST-NEN")
    # Tuần tự từng tệp (không Promise.all) để điện thoại ít RAM không treo trang.
    assert "for (const s of items) { if (!s.payload) s.payload = await nenTruocKhiGui(s.file, s.isPdf); }" in af


def test_nen_tep_giong_het_ban_trong_hai_extension():
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    ban_be = (root / "app/upload_session/static/nen-tep.js").read_bytes()
    for ext in ("tro-ly-nguoi-dan-extension", "auto-fill-hcc-extension"):
        ban = root.parent / ext / "lib/nenTep.js"
        if ban.exists():  # CI chỉ checkout repo BE
            assert ban.read_bytes() == ban_be, f"{ext}/lib/nenTep.js lệch bản BE"


def test_hai_trang_mobile_thu_scanic_goc_chinh_roi_du_phong_roi_moi_ve_local(monkeypatch):
    from app.config import settings
    from app.upload_session.mobile_page import render_mobile_page as render_autofill

    monkeypatch.setattr(settings, "scanic_enabled", True)
    monkeypatch.setattr(settings, "scanic_base_url", "https://chinh.test/")
    monkeypatch.setattr(settings, "scanic_base_url_fallback", "https://phong.test")
    for render in (render_mobile_page, render_autofill):
        html = render("HS-TEST-SCANIC")
        assert "const SCANIC_ON = true;" in html
        assert "const SCANIC_BASES = ['https://chinh.test', 'https://phong.test'];" in html
        assert "loadScanic(i + 1)" in html and "setTimeout(next, 6000)" in html
        assert 'apiUrl: base + "/api"' in html
        assert html.index("for (const base of bases)") < html.index("return openScanner();")

    # Dự phòng chỉ đi kèm gốc chính: để trống gốc chính vẫn là công tắc tắt scanic như cũ.
    monkeypatch.setattr(settings, "scanic_base_url", "")
    for render in (render_mobile_page, render_autofill):
        assert "const SCANIC_ON = false;" in render("HS-TEST-SCANIC")


def _doan_nen(html: str, toi_da_ms: int | None = None) -> str:
    """Đoạn JS nén của trang (hạn giờ + nén tệp + hàng nén trang), tuỳ chọn rút ngắn hạn giờ để test chạy nhanh."""
    start = html.index("const NEN_TOI_DA_MS = 8000;")
    end = html.index("const pdfDaNen = new WeakSet();") + len("const pdfDaNen = new WeakSet();")
    doan = html[start:end]
    return doan if toi_da_ms is None else doan.replace("const NEN_TOI_DA_MS = 8000;", f"const NEN_TOI_DA_MS = {toi_da_ms};")


def _chay_hang_nen(html: str) -> dict:
    """Chạy đúng đoạn hàng nén của trang trong node với NenTep giả (ghi lại thứ tự bắt đầu/kết thúc)."""
    import json
    import subprocess

    script = """
const log = [];
const NenTep = { forUpload: async (b) => {
  log.push("bat-dau:" + b.ten);
  await new Promise((r) => setTimeout(r, 20));
  log.push("xong:" + b.ten);
  if (b.ten === "loi") throw new Error("hong");
  return { ten: b.ten + "-nen" };
} };
""" + _doan_nen(html) + """
(async () => {
  const a = { ten: "a" }, b = { ten: "b" }, loi = { ten: "loi" };
  nenTrang(a); nenTrang(b); nenTrang(loi);
  const kq = await Promise.all([nenTrang(a), nenTrang(b), nenTrang(loi)]);
  console.log(JSON.stringify({ log, kq: kq.map((x) => x.ten) }));
})();
"""
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_hai_trang_mobile_nen_tung_trang_ngay_luc_chup_xep_hang_mot_trang_mot_luc():
    """Trang scan nén ngay lúc có ảnh (không dồn tới lúc bấm Xong), một trang một lúc, mỗi ảnh một lần; nén lỗi thì
    dùng ảnh gốc. PDF trang tự ghép từ ảnh đã nén thì không nén lại."""
    from app.upload_session.mobile_page import render_mobile_page as render_autofill

    for render in (render_mobile_page, render_autofill):
        html = render("HS-TEST-HANG-NEN")
        kq = _chay_hang_nen(html)
        assert kq["log"] == ["bat-dau:a", "xong:a", "bat-dau:b", "xong:b", "bat-dau:loi", "xong:loi"]
        assert kq["kq"] == ["a-nen", "b-nen", "loi"]
        assert "nenTrang(e.blob)" in html, "ảnh làm nét của Scanic về là nén luôn"
        assert "[blobs] = await Promise.all([Promise.all(blobs.map(nenTrang)), loadPdfLib()]);" in html
        assert 'if (typeof NenTep === "undefined" || pdfDaNen.has(f)) return f;' in html
        assert html.count("pdfDaNen.add(pdf);") == 2


def test_hai_trang_mobile_nen_qua_han_thi_gui_ban_goc_va_hang_nen_di_tiep():
    """Điện thoại yếu nén một ảnh mất cả phút: quá hạn thì dùng bản gốc, trang sau trong hàng vẫn được nén."""
    import json
    import subprocess

    from app.upload_session.mobile_page import render_mobile_page as render_autofill

    for render in (render_mobile_page, render_autofill):
        html = render("HS-TEST-NEN-HAN")
        script = """
const loadPdfLib = async () => {};
const NenTep = { forUpload: (b) => b.ten.startsWith("treo") ? new Promise(() => {}) : Promise.resolve({ ten: b.ten + "-nen" }) };
""" + _doan_nen(html, 50) + """
(async () => {
  const treo = { ten: "treo" }, sau = { ten: "sau" }, tep = { ten: "treo-tep" }, nhanh = { ten: "nhanh" };
  const trang = await Promise.all([nenTrang(treo), nenTrang(sau)]);
  const tepRa = await Promise.all([nenTruocKhiGui(tep, false), nenTruocKhiGui(nhanh, true)]);
  console.log(JSON.stringify({
    trang: trang.map((x) => x.ten), tep: tepRa.map((x) => x.ten),
    quaHan: [treo, sau, tep, nhanh].map((x) => nenQuaHan.has(x)),
  }));
})();
"""
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=20)
        assert out.returncode == 0, out.stderr
        kq = json.loads(out.stdout)
        assert kq["trang"] == ["treo", "sau-nen"]
        assert kq["tep"] == ["treo-tep", "nhanh-nen"]
        assert kq["quaHan"] == [True, False, True, False]


def test_handfree_ghi_tep_va_trang_bo_nen_vi_qua_han():
    import json

    from app.channels.handfree.documents.router import _scan_timing

    html = render_mobile_page("HS-TEST-BO-NEN")
    assert "bo_nen: nenQuaHan.has(f) ? 1 : undefined" in html
    assert html.count("trang_bo_nen") == 2
    out = _scan_timing(json.dumps({"nguon": "scan", "trang_bo_nen": 2, "tep": [{"nen_ms": 8001, "bo_nen": 1}]}))
    assert out["trang_bo_nen"] == 2 and out["tep"] == [{"nen_ms": 8001, "bo_nen": 1}]


def test_handfree_gui_kem_thoi_gian_xu_ly_anh_cua_luot_scan():
    html = render_mobile_page("HS-TEST-TIMING")
    assert 'fd.set("scan_timing", JSON.stringify({ ...soDo, lan_gui: attempt, truoc_gui_ms: Date.now() - t0 }));' in html
    assert '...(scanTiming || {}), nguon: scanTiming ? "scan" : nguon, tep,' in html
    assert 'bo_quet: "scanic"' in html and 'bo_quet: "local"' in html
    for nguon in ("camera", "thu_vien", "pdf"):
        assert f'null, "{nguon}"))' in html


def test_router_chi_giu_so_do_thoi_gian():
    from app.channels.handfree.documents.router import _scan_timing

    assert _scan_timing('{"bo_quet":"scanic","so_trang":15,"cho_lam_net_ms":800,"nen_ghep_ms":1200.7,"x":"y"}') == {
        "bo_quet": "scanic", "so_trang": 15, "cho_lam_net_ms": 800, "nen_ghep_ms": 1200,
    }
    for raw in ("", "khong-phai-json", "[1]", '{"so_trang": -1, "bo_quet": "khac"}', '{"so_trang": true}', None):
        assert _scan_timing(raw) is None


def test_router_giu_so_do_nen_va_agent_phia_may_gui():
    import json

    from app.channels.handfree.documents.router import _scan_timing

    raw = json.dumps({
        "nguon": "scan", "nen_ms": 5400.4, "truoc_gui_ms": 6100, "lan_gui": 2, "cho_agent_ms": 900,
        "lay_tep_ms": 120, "tu_luc_co_tep_ms": 7000, "cpu": 4, "ram_mb": 4096, "ten": "khong-giu",
        "tep": [{"nen_ms": 5400, "kb_goc": 23000, "kb_nen": 3700, "ten": "x"}, "khong-phai-dict"] + [{"nen_ms": 1}] * 30,
    })
    out = _scan_timing(raw)
    assert out["nguon"] == "scan" and out["nen_ms"] == 5400 and out["lan_gui"] == 2 and out["ram_mb"] == 4096
    assert "ten" not in out
    assert out["tep"][0] == {"nen_ms": 5400, "kb_goc": 23000, "kb_nen": 3700}
    assert len(out["tep"]) == 19, "tối đa 20 phần tử đầu, bỏ phần tử không phải dict"
    assert _scan_timing('{"nguon": "la", "tep": [{"x": 1}]}') is None
