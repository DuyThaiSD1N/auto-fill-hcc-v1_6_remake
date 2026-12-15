"""Theo dõi trên Chrome: web cấp mã, extension bản clone gửi từng bước (server.watch_*)."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import server
from orchestrator import Job

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100


@pytest.fixture()
def client(tmp_path, monkeypatch):
    job = Job({"id": "at_2612140000ab", "status": "running", "requestId": "req_x", "rounds": []})
    job.dir = tmp_path / job.data["id"]
    job.dir.mkdir()
    monkeypatch.setitem(server.service.jobs, job.data["id"], job)
    monkeypatch.setattr(server.service, "refresh", lambda j, force=False: j)
    server.app.dependency_overrides[server.require_operator] = lambda: {"username": "sa", "role": "super_admin"}
    yield TestClient(server.app), job
    server.app.dependency_overrides.clear()


def _send(http, code, meta=None, shot=JPEG, frames=1):
    files = [("frame", (f"frame-{n}.html.gz", b"gz", "application/gzip")) for n in range(frames)]
    if shot is not None:
        files.append(("screenshot", ("screenshot.jpg", shot, "image/jpeg")))
    body = {"trigger": "step", "at": 1, "url": "https://dichvucong.gov.vn/p/hs?maHoSo=123&token=abc",
            "page": {"wizardStep": 2, "secret": "bo"}, "steplog": [{"t": 1, "src": "user", "detail": "điền giúp"}]}
    return http.post("/agent-api/watch/steps", headers={"X-Watch-Code": code},
                     data={"meta": json.dumps(meta or body), "conv": "c-1"}, files=files or None)


def test_cap_ma_roi_nhan_tung_buoc_kem_anh_bo_query(client):
    http, job = client
    code = http.post(f"/agent-api/jobs/{job.data['id']}/watch").json()["code"]
    assert code.startswith(job.data["id"] + ".")
    assert _send(http, code).json() == {"ok": True, "k": 1}
    assert _send(http, code, shot=None, frames=0).json()["k"] == 2
    view = http.get(f"/agent-api/jobs/{job.data['id']}/watch").json()
    assert view["active"] is True
    first, second = view["steps"]
    assert first["url"] == "https://dichvucong.gov.vn/p/hs"
    assert first["page"] == {"wizardStep": "2"}
    assert first["shot"] is True and first["frames"] == 1 and first["conv"] == "c-1"
    assert first["steplog"][0]["detail"] == "điền giúp"
    assert second["shot"] is False
    assert http.get(f"/agent-api/jobs/{job.data['id']}/watch/1/shot").content == JPEG
    assert http.get(f"/agent-api/jobs/{job.data['id']}/watch/2/shot").status_code == 404
    # Bí mật không nằm trên đĩa, chỉ có băm.
    assert code.split(".")[1] not in (job.dir / "watch" / "token.json").read_text(encoding="utf-8")


def test_ma_sai_ma_cu_ca_khong_co_deu_bi_tu_choi(client):
    http, job = client
    old = http.post(f"/agent-api/jobs/{job.data['id']}/watch").json()["code"]
    new = http.post(f"/agent-api/jobs/{job.data['id']}/watch").json()["code"]
    assert _send(http, old).status_code == 401
    assert _send(http, job.data["id"] + ".sai").status_code == 401
    assert _send(http, "at_khongco.abcdefghijklmnopqrstuvwxyz").status_code == 404
    assert _send(http, "").status_code == 404
    assert _send(http, new).status_code == 200


def test_anh_khong_phai_jpeg_hoac_qua_lon_bi_tu_choi(client, monkeypatch):
    http, job = client
    code = http.post(f"/agent-api/jobs/{job.data['id']}/watch").json()["code"]
    assert _send(http, code, shot=b"\x89PNG....").status_code == 422
    monkeypatch.setattr(server, "_WATCH_SHOT_MAX", 50)
    assert _send(http, code).status_code == 413
    assert http.get(f"/agent-api/jobs/{job.data['id']}/watch").json()["steps"] == []


# ---- Agent đọc nhật ký theo dõi (evidence.watch_bundle → <hồ sơ ca>/watch/, roles._watch_note) ----------------------------

def _step(folder, k, at, trigger="step", steplog=(), shot=True, frames=()):
    import gzip

    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"step{k}.json").write_text(json.dumps({
        "k": k, "trigger": trigger, "at": at, "url": "https://dichvucong.gov.vn/p/hs", "page": {"wizardStep": "3"},
        "steplog": list(steplog), "shot": shot, "frames": len(frames), "extVersion": "1.22.3",
    }, ensure_ascii=False), encoding="utf-8")
    if shot:
        (folder / f"step{k}.jpg").write_bytes(JPEG)
    for n, html in enumerate(frames):
        (folder / f"step{k}_frame{n}.html.gz").write_bytes(gzip.compress(html.encode("utf-8")))


def test_chep_nhat_ky_sang_ho_so_ca_bo_trung_va_tinh_khoang_lang(tmp_path):
    import evidence

    watch, case = tmp_path / "watch", tmp_path / "case"
    t0 = 1_765_700_000_000
    dinh = {"t": t0 + 1_000, "src": "sidebar", "action": "attach", "result": "ok"}
    # steplog của bước sau gửi lại cả thao tác của bước trước: gộp thì phải bỏ trùng.
    _step(watch, 1, t0 + 1_500, "attach", [dinh], frames=["<html>bước 1</html>"])
    _step(watch, 2, t0 + 96_000, "toast", [dinh, {"t": t0 + 95_000, "src": "toast", "detail": "Tải tệp lên thành công"}],
          shot=False)
    _step(watch, 10, t0 + 100_000, "error", [])  # sắp theo số bước, không theo tên tệp (step10 < step2 theo chữ)

    summary = evidence.watch_bundle(watch, case, 60)
    assert summary["steps"] == 3 and summary["problemSteps"] == [10]
    assert summary["durationS"] == 99.0  # tính từ thao tác đầu tiên (t0 + 1 giây)
    assert summary["longGaps"] == [{"fromStep": 1, "toStep": 2, "gapS": 94.5}]
    assert summary["longActionGaps"][0]["gapS"] == 94.0
    assert "Tải tệp lên thành công" in summary["longActionGaps"][0]["before"]

    digest = json.loads((case / "watch" / "watch.json").read_text(encoding="utf-8"))
    assert [s["k"] for s in digest["steps"]] == [1, 2, 10]
    assert len(digest["actions"]) == 2
    first = digest["steps"][0]
    assert first["shot"] == "watch/step1.jpg" and first["frames"] == ["watch/step1_frame0.html"]
    assert (case / "watch" / "step1.jpg").read_bytes() == JPEG
    assert (case / "watch" / "step1_frame0.html").read_text(encoding="utf-8") == "<html>bước 1</html>"
    assert digest["steps"][1]["shot"] is None

    # Chép lại khi có bước mới: bước cũ giữ nguyên, bước mới vào.
    _step(watch, 11, t0 + 101_000, "step", [])
    assert evidence.watch_bundle(watch, case, 60)["steps"] == 4
    assert evidence.watch_bundle(tmp_path / "khong-co", tmp_path / "case2", 60) is None


def test_brief_co_muc_nhat_ky_theo_doi_va_bat_luat_cham_phia_trinh_duyet():
    import roles

    assert roles._watch_note({}, "/hs") == []
    watch = {"steps": 3, "startedAt": "08:00", "endedAt": "08:02", "durationS": 100.0, "problemSteps": [10],
             "longActionGaps": [{"after": "sidebar · attach", "before": "toast · Tải tệp lên thành công", "gapS": 94.0}]}
    note = "\n".join(roles._watch_note({"watch": watch}, "/hs"))
    assert "/hs/watch/watch.json: 3 bước" in note and "/hs/watch/step<k>_frame<n>.html" in note
    assert "Bước lỗi / kẹt: 10" in note and "94.0 giây" in note and "DỮ LIỆU" in note
    timing = "\n".join(roles._timing_note({"description": "ô họ tên sai"}, {"timing": {"waitMs": 5_000}, "watch": watch}, "/hs"))
    assert "Lỗi CHẬM" in timing


def test_lay_ban_chup_trang_cua_ho_so_tu_kho_luu_tru(tmp_path, monkeypatch):
    """Extension bản chính gửi bản chụp HTML về backend → kho; agent lấy theo mã hội thoại / mã hồ sơ của req."""
    import gzip

    import archive
    import evidence

    t0 = 1_765_700_000_000
    request = {"request_id": "req_x", "options": {"conversation_id": "conv-1", "dossierId": "../bad"}}
    asked = []
    snaps = [
        {"bundleId": "b2", "createdAt": "2026-12-14T08:01:00Z", "seq": 2, "trigger": "toast",
         "frames": [{"n": 0, "sha256": "s2"}]},
        {"bundleId": "b1", "createdAt": "2026-12-14T08:00:00Z", "seq": 1, "trigger": "step",
         "frames": [{"n": 0, "sha256": "s1"}, {"n": 1, "sha256": "thieu"}]},
    ]
    records = {
        "b1": {"bundle": {"steplog": [{"t": t0, "src": "sidebar", "action": "fill"}],
                          "snapshot": {"at": t0, "trigger": "step", "url": "https://cong/a", "page": {"wizardStep": 1},
                                       "frames": [{"n": 0, "sha256": "s1"}, {"n": 1, "sha256": "thieu"}]}}},
        "b2": {"bundle": {"steplog": [], "snapshot": {"at": t0 + 90_000, "trigger": "toast", "frames": [{"n": 0, "sha256": "s2"}]}}},
    }

    def download(bundle_id, sha, target):
        if sha == "thieu":
            raise archive.ArchiveError("không có")
        body = f"<html>{bundle_id}</html>".encode()
        target.write_bytes(gzip.compress(body) if sha == "s1" else body)  # kho trả gz hoặc HTML trơn đều được

    monkeypatch.setattr(archive, "enabled", lambda: True)
    monkeypatch.setattr(archive, "get_dossier", lambda key: asked.append(key) or {"pageSnapshots": snaps})
    monkeypatch.setattr(archive, "get_record", lambda bundle_id: records[bundle_id])
    monkeypatch.setattr(archive, "download", download)
    monkeypatch.setattr(evidence, "_records", lambda rid: (request, None, None, None))

    watch, case = tmp_path / "watch", tmp_path / "case"
    assert evidence.fetch_page_snapshots("req_x", watch) == 2
    assert asked == ["conv-1"]  # mã hồ sơ sai khuôn không gửi lên kho
    first = json.loads((watch / "step1.json").read_text(encoding="utf-8"))
    assert first["bundleId"] == "b1" and first["frames"] == 1 and first["shot"] is False and first["at"] == t0
    assert evidence.fetch_page_snapshots("req_x", watch) == 0  # lấy lại không trùng

    summary = evidence.watch_bundle(watch, case, 60)
    assert summary["steps"] == 2 and summary["longGaps"][0]["gapS"] == 90.0
    assert (case / "watch" / "step1_frame0.html").read_text(encoding="utf-8") == "<html>b1</html>"
    assert (case / "watch" / "step2_frame0.html").read_text(encoding="utf-8") == "<html>b2</html>"

    monkeypatch.setattr(archive, "enabled", lambda: False)
    assert evidence.fetch_page_snapshots("req_x", tmp_path / "w2") == 0
