"""Dựng kho GIẢ (dữ liệu bịa) để chạy thử giao diện local: python scripts/dev_vault.py vault-dev"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.conftest import FakeVault, gz, request_bundle  # noqa: E402

root = Path(sys.argv[1] if len(sys.argv) > 1 else "vault-dev")
if (root / "index.sqlite").exists():
    sys.exit(f"{root} đã có kho, xoá trước nếu muốn dựng lại")
v = FakeVault(root)
units = ["Xã Thử Một", "Xã Thử Hai", "Phường Thử Ba", "Xã Thử Bốn"]
for i, unit in enumerate(units):
    v.add(request_bundle(f"req_dev{i}", unit=unit, status="error", errors=[f"LLM timeout sau {30 + i}s"]), minutes_ago=5 + i)
v.add(request_bundle("req_devnf", unit=units[0], not_found=["nksHoTen", "nksNgaySinh"]), minutes_ago=40)
v.add(request_bundle("req_devko", unit=units[1], status="error", procedure="khai-tu",
                     errors=["KeyError: 'ngay_mat'"]), minutes_ago=90)
frame = v.blob(gz('<!DOCTYPE html><html><head><style>body{font-family:sans-serif;padding:20px}'
                  'label{display:block;margin-top:10px}</style></head><body><h2>Tờ khai đăng ký khai sinh (bản chụp giả)</h2>'
                  '<label>Họ tên <input value="Nguyễn Văn Thử"></label><label>Ngày sinh <input value=""></label>'
                  '<script>alert(1)</script></body></html>'))
v.add({"v": 1, "type": "page_snapshot", "id": "snapdev1", "conversation_id": "conv_dev1", "dossier_id": "conv_dev1",
       "procedure": "khai-sinh", "experience": "handfree", "unit": {"name": units[2]},
       "snapshot": {"seq": 2, "trigger": "error", "at": 1765700000000, "url": "https://dichvucong.gov.vn/p/demo",
                    "page": {"wizardStep": 2, "formKind": "eform"}, "extVersion": "1.22.3",
                    "frames": [{"n": 0, "url": "https://dichvucong.gov.vn/p/demo", "sha256": frame, "size": 1}]},
       "steplog": [{"t": 1765700000000, "src": "fill", "detail": "điền 12 ô"},
                   {"t": 1765700001000, "src": "console", "level": "error", "detail": "Không tìm thấy ô nksNgaySinh"}],
       "files": [{"sha256": frame, "role": "page_frame"}]}, minutes_ago=12)
v.add({"v": 1, "type": "conversation", "id": "conv_dev1", "conversation_id": "conv_dev1", "procedure": "khai-sinh",
       "unit": {"name": units[2]}, "turns": [{"kind": "client", "type": "js_error", "detail": "TypeError: a is undefined"}]},
      minutes_ago=11)
print(f"đã dựng kho giả ở {root}")
