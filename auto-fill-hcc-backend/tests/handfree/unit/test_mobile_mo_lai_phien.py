"""Trang điện thoại handfree: phiên đã chốt rồi được cán bộ mở lại ("Điều chỉnh giấy tờ") thì phải gửi thêm được.

Trang cũ chỉ khoá nút khi progress.complete, không bao giờ mở lại; quét lại QR cũ trên iPhone chỉ đưa tab cũ lên trước.
Chạy THẬT script của trang bằng node với DOM/fetch giả (js/mobile_mo_lai_phien_harness.js).
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.channels.handfree.documents.mobile_page import render_mobile_page

HARNESS = Path(__file__).parent / "js" / "mobile_mo_lai_phien_harness.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="cần node để chạy script trang điện thoại")


def test_phien_mo_lai_thi_mo_khoa_nut_khi_tab_hien_lai(tmp_path):
    html = render_mobile_page("HS-MOLAI01")
    js = tmp_path / "page.js"
    js.write_text(html[html.index("<script>") + 8:html.rindex("</script>")], encoding="utf-8")
    out = subprocess.run(["node", str(HARNESS), str(js)], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert all(res["locked"].values()), "phiên đã chốt → khoá nút như cũ"
    assert not any(res["reopened"].values()), "phiên mở lại → bật lại nút để gửi thêm giấy"
    assert res["stat"].startswith("Đã nhận 1 tệp")
