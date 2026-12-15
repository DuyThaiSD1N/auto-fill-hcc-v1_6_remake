"""Gom chứng cứ của một req từ Mongo nguồn + thư mục upload thành một thư mục để agent đọc.

Nguồn là Mongo local (máy dev), hoặc Mongo production qua tài khoản chỉ đọc (AUTOTEST_SOURCE_*): ngay trên server,
hoặc từ máy local qua đường hầm SSH + lệnh đọc uploads bị giới hạn (remote.py, AUTOTEST_SOURCE_SSH).
Module này chỉ đọc nguồn, không bao giờ ghi.
"""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from pymongo import MongoClient
from pymongo.database import Database

import archive
import remote
import scoring
from config import BE, MAIN_BE, REPO, SOURCE_DB, SOURCE_MONGO_URI, SOURCE_UPLOADS, TEST_DB, TEST_MONGO_URI, backend_env


class CaseError(Exception):
    """Req không dùng được, có câu giải thích cho người dùng."""


def _from_uri(uri: str, name: str) -> Database:
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    return client[name] if name else client.get_default_database(default=backend_env().get("MONGO_DB", "autofill_hcc"))


def database() -> Database:
    """Mongo nguồn của req. Trên server, hoặc đọc từ xa qua SSH, là production: chỉ đọc."""
    try:
        remote.ensure_tunnel()  # đường hầm rớt giữa chừng thì mở lại; MongoClient tự nối lại cùng cổng
    except remote.RemoteError as reason:
        raise CaseError(str(reason)) from reason
    return _source_db()


@lru_cache(maxsize=1)
def _source_db() -> Database:
    if SOURCE_MONGO_URI:
        return _from_uri(SOURCE_MONGO_URI, SOURCE_DB)
    return _local_db()


@lru_cache(maxsize=1)
def _local_db() -> Database:
    """Mongo của backend local (theo .env của backend)."""
    env = backend_env()
    client = MongoClient(
        host="127.0.0.1",
        port=int(env.get("MONGO_PORT", "12004")),
        username=env.get("MONGO_USERNAME") or None,
        password=env.get("MONGO_PASSWORD") or None,
        authSource=env.get("MONGO_AUTH_SOURCE", "admin"),
        serverSelectionTimeoutMS=5000,
    )
    return client[env.get("MONGO_DB", "autofill_hcc")]


@lru_cache(maxsize=1)
def test_database() -> Database:
    """Mongo của backend chạy code đang sửa: xoá cache OCR và đọc trace lượt chạy lại ở đây, không đụng nguồn."""
    if TEST_MONGO_URI:
        return _from_uri(TEST_MONGO_URI, TEST_DB)
    # Mặc định là Mongo của backend local, KHÔNG bao giờ rơi về nguồn: nguồn có thể là production đọc từ xa.
    return _local_db()


def _plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, datetime):
        return value.isoformat()
    if value.__class__.__name__ == "ObjectId":
        return str(value)
    return value


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(_plain(data), ensure_ascii=False, indent=2), encoding="utf-8")


def _storage_dir() -> Path:
    if SOURCE_UPLOADS:
        return Path(SOURCE_UPLOADS)
    return BE / backend_env().get("STORAGE_DIR", "data/uploads")


def _missing_files(files: list[dict]) -> list[str]:
    """Tên các tệp gốc không còn: trên đĩa máy này, hoặc trên server khi đọc từ xa qua SSH."""
    paths = [f.get("path") for f in files if f.get("path")]
    if remote.enabled():
        try:
            gone = remote.missing(paths)
        except remote.RemoteError as reason:
            raise CaseError(str(reason)) from reason
    else:
        gone = {p for p in paths if not (_storage_dir() / p).is_file()}
    return [f.get("name") for f in files if not f.get("path") or f["path"] in gone]


def _copy_file(rel: str, target: Path) -> None:
    if remote.enabled():
        try:
            remote.fetch(rel, target)
        except remote.RemoteError as reason:
            raise CaseError(str(reason)) from reason
    else:
        shutil.copy2(_storage_dir() / rel, target)


def _code() -> Path:
    """Cây backend để tra registry / pipeline: khu làm việc (đúng bản production) nếu đã có. Chưa có (server mới cài: khu làm việc
    chỉ được clone khi ca đầu tiên chạy, mà tra mã req để tạo ca đầu tiên đã cần registry) thì bản clone đang cài (MAIN_BE)."""
    return BE if (BE / "app").is_dir() else MAIN_BE


def pipeline_folder(procedure: str) -> str | None:
    """Folder pipeline của thủ tục, suy từ _PIPELINE trong registry (key không phải lúc nào cũng trùng folder)."""
    registry = (_code() / "app/procedures/registry.py").read_text(encoding="utf-8")
    entry = re.search(rf'^\s*"{re.escape(procedure)}":\s*(\w+),\s*$', registry, re.M)
    if entry:
        alias = re.escape(entry.group(1))
        source = re.search(rf"^from app\.pipelines\.([\w.]+?)\.process(?:\.\w+)* import \w+ as {alias}\s*$", registry, re.M)
        if source:
            return source.group(1)
    guess = procedure.replace("-", "_")
    return guess if (_code() / "app/pipelines" / guess).is_dir() else None


def _registry_block(registry: str, name: str) -> str | None:
    """Thân dict ``name = {...}`` mức đầu dòng của registry (tới dòng ``}`` đầu tiên sát lề), None nếu không thấy."""
    start = re.search(rf"^{re.escape(name)}\s*=\s*\{{\s*$", registry, re.M)
    if not start:
        return None
    end = re.search(r"^\}", registry[start.end():], re.M)
    return registry[start.end(): start.end() + end.start()] if end else None


def procedure_known(procedure: str, kind: str = "autofill") -> bool | None:
    """Backend thử (code production trong khu làm việc) có nhận thủ tục này không, xét như backend: có trong PROCEDURES và có
    pipeline của đúng loại lượt (điền: _PIPELINE, đính kèm: _ATTACH_PIPELINE); thiếu thì /api/v2/process trả UNKNOWN_PROCEDURE
    ở mọi lần chạy lại (ca 01/12/2026 hỏng sau 5 lần chạy). None = không kết luận được: không đọc được registry, hoặc key do
    registry sinh lúc chạy (mục "<key>-test" của iGate Lào Cai, chép từ mục gốc trong vòng lặp nên không có chữ trong file)."""
    try:
        registry = (_code() / "app/procedures/registry.py").read_text(encoding="utf-8")
    except OSError:
        return None
    block = _registry_block(registry, "_ATTACH_PIPELINE" if kind == "attach" else "_PIPELINE")
    if block is None:
        return None

    def listed(key: str) -> bool:
        return bool(re.search(rf'^\s*"key":\s*"{re.escape(key)}"\s*,', registry, re.M))

    if not listed(procedure):
        base = procedure.removesuffix("-test")
        return None if base != procedure and listed(base) else False
    return bool(re.search(rf'^\s*"{re.escape(procedure)}"\s*:', block, re.M))


def second_pass_kind(procedure: str) -> str | None:
    """Giá trị "secondPass" của thủ tục trong registry (True → "surveyjs", hoặc "legacy" / "formio" / "hkd"...).
    None = thủ tục không có lớp thanh tra (điền đợt 2)."""
    registry = (_code() / "app/procedures/registry.py").read_text(encoding="utf-8")
    start = re.search(rf'^\s*"key":\s*"{re.escape(procedure)}",\s*$', registry, re.M)
    if not start:
        return None
    following = re.search(r'^\s*"key":\s*"', registry[start.end():], re.M)
    block = registry[start.end(): start.end() + following.start()] if following else registry[start.end():]
    found = re.search(r'^\s*"secondPass":\s*(True|"(\w+)")', block, re.M)
    if not found:
        return None
    return found.group(2) or "surveyjs"


def _second_pass_record(request: dict | None) -> dict | None:
    """Kết quả thanh tra của lượt gốc (process_requests.second_pass do backend ghi sau khi lượt soát chạy nền xong)."""
    record = (request or {}).get("second_pass")
    return record if isinstance(record, dict) else None


def thanh_tra_info(procedure: str, pipeline: str | None, request: dict | None) -> dict:
    """Thủ tục có lớp thanh tra không, code nằm đâu, lượt gốc thanh tra đã chạy chưa và ghi lại bao nhiêu ô."""
    kind = second_pass_kind(procedure)
    code = _code()
    folder = code / "app/pipelines" / (pipeline or "").replace(".", "/") / "thanh_tra" if pipeline else None
    record = _second_pass_record(request)
    outcomes: dict[str, int] = {}
    for ruling in (record or {}).get("rulings") or []:
        if isinstance(ruling, dict) and ruling.get("outcome"):
            outcomes[ruling["outcome"]] = outcomes.get(ruling["outcome"], 0) + 1
    return {
        "has": kind is not None,
        "kind": kind,
        # Đường dẫn tính từ thư mục làm việc của agent (auto-fill-hcc-backend/...), kể cả khi tra trên bản clone.
        "dir": f"auto-fill-hcc-backend/{folder.relative_to(code).as_posix()}/" if folder and folder.is_dir() else None,
        # done / failed (lỗi hoặc quá giờ) / None = lượt gốc không chạy thanh tra (extension cũ, tài khoản ngoài thí điểm...)
        "ran": (record or {}).get("status"),
        "reason": (record or {}).get("reason"),
        "patched": len((record or {}).get("fields") or []) if record else 0,
        "outcomes": outcomes,
    }


_ARCHIVE_CACHE: dict[str, dict] = {}
# Loại lượt test được: điền form, và đính kèm (kế hoạch giấy nào vào dòng nào, chấm qua ô ảo của scoring.attach_fields).
KINDS = ("autofill", "attach")


def _scrubbed(request: dict | None) -> bool:
    """Backend đã archive lượt này: tệp gốc, OCR, fields, câu trả lời LLM không còn ở Mongo + đĩa."""
    return not request or bool(request.get("archived_at") and not request.get("fields"))


def _archived(request_id: str) -> dict | None:
    """Gói của lượt trong kho lưu trữ, dạng giống Mongo: request / trace / steps + ocrTexts, bundleId, formReview."""
    if request_id in _ARCHIVE_CACHE:
        return _ARCHIVE_CACHE[request_id]
    try:
        run = archive.get_run(request_id)
    except archive.ArchiveError as reason:
        raise CaseError(str(reason)) from reason
    if not run:
        return None
    runs = run.get("runs") or {}
    kind = next((k for k in KINDS if runs.get(k)), None)
    if not kind:
        kinds = ", ".join(runs) or "không rõ"
        raise CaseError(f"{request_id} trong kho lưu trữ là lượt {kinds}, không phải lượt điền hay đính kèm.")
    stored = runs[kind]
    requests = run.get("processRequests") or []
    found = {
        "request": requests[0] if requests else None,
        "trace": {"kind": kind, **(stored.get("trace") or {})},
        "steps": stored.get("steps") or {},
        "ocrTexts": run.get("ocrTexts") or {},
        "bundleId": run.get("bundleId"),
        "formReview": run.get("formReview"),
    }
    if len(_ARCHIVE_CACHE) > 20:
        _ARCHIVE_CACHE.clear()
    _ARCHIVE_CACHE[request_id] = found
    return found


def _records(request_id: str) -> tuple[dict | None, dict | None, dict | None, dict | None]:
    """(process_requests, traces, trace_steps, gói kho). Mongo nguồn trước; lượt đã archive thì đọc kho lưu trữ nếu có cấu hình."""
    db = database()
    request = db.process_requests.find_one({"request_id": request_id})
    trace = db.traces.find_one({"request_id": request_id})
    kind = (trace or {}).get("kind") or "autofill"
    steps = db.trace_steps.find_one({"_id": f"{request_id}:{kind}"}) or db.trace_steps.find_one({"request_id": request_id})
    if _scrubbed(request) and archive.enabled():
        found = _archived(request_id)
        if found and found["request"]:
            return found["request"], found["trace"], found["steps"], found
    return request, trace, steps, None


def lookup(request_id: str) -> dict:
    """Tra nhanh để web báo ngay req có dùng được không, trước khi tốn tiền chạy agent."""
    db = database()
    request, trace, _steps, stored = _records(request_id)
    if not request and not trace:
        where = "Mongo nguồn và kho lưu trữ" if archive.enabled() else "Mongo nguồn"
        raise CaseError(f"Không thấy {request_id} trong {where}. Lượt chạy trên server khác chưa đọc được ở đây.")
    kind = (trace or {}).get("kind") or "autofill"
    if kind not in KINDS:
        raise CaseError(f"{request_id} là lượt {kind}, không phải lượt điền hay đính kèm.")
    if kind == "attach" and (((trace or {}).get("llm_output") or {}).get("extracted") or {}).get("clientAttachmentCase"):
        raise CaseError(f"{request_id} là lượt extension tự đính (không qua backend), không có kế hoạch nào để chạy lại.")
    if not request:
        raise CaseError(f"{request_id} có trace nhưng không có process_requests nên không biết tệp gốc.")
    if not stored and _scrubbed(request):
        # Worker archive của backend gửi lượt sang vault rồi xoá tệp gốc, OCR, fields, câu trả lời LLM khỏi Mongo + đĩa,
        # khoảng archive_after_minutes (mặc định 30) phút sau lượt cuối.
        raise CaseError(
            f"{request_id} đã được backend chuyển sang kho lưu trữ (vault): tệp gốc, OCR và kết quả điền không còn ở Mongo "
            "và đĩa nên không chạy lại được. Backend xoá khoảng 30 phút sau lượt cuối, hãy tạo ca ngay sau khi điền, hoặc "
            "khai kho lưu trữ (AUTOTEST_ARCHIVE_URL / _USER / _PASSWORD trong server.env) để đọc lượt cũ."
        )
    user = db.users.find_one({"_id": _object_id(request.get("user_id"))}, {"username": 1, "name": 1, "xa": 1, "tinh": 1})
    if not user:
        raise CaseError("Tài khoản của req không còn trong Mongo nguồn nên không chạy lại đúng xã/tỉnh được.")
    files = request.get("files") or []
    # Kho lưu trữ giữ tệp theo sha256: tệp nào không có sha thì không tải lại được.
    missing = [f.get("name") for f in files if not f.get("sha256")] if stored else _missing_files(files)
    context = _form_context(db, request) if kind == "autofill" else {}
    options = request.get("options") or {}
    plan = attach_plan(trace) if kind == "attach" else []
    pipeline = pipeline_folder(str(request.get("procedure")))
    return {
        "source": "archive" if stored else "mongo",
        "kind": kind,
        "requestId": request_id,
        "procedure": request.get("procedure"),
        "label": (trace or {}).get("procedure_label") or request.get("procedure"),
        "status": request.get("status"),
        "createdAt": _plain(request.get("created_at")),
        "fieldsCount": len(plan) if kind == "attach" else request.get("fields_count"),
        "experience": request.get("experience"),
        # Lượt đính kèm: cài đặt "Tách giấy tờ" lúc đó và số dòng extension đọc được trên cổng.
        "splitDocuments": options.get("splitDocuments") if kind == "attach" else None,
        # Cài đặt "Lấy người nộp theo tờ khai" của lượt gốc: form tạo ca cho bật / tắt khi chạy lại (replay.apply_overrides).
        "submitterMode": options.get("submitterMode") or None,
        "portalRows": len((options.get("attachmentContext") or {}).get("components") or []) if kind == "attach" else None,
        # Lượt điền: các lượt đính kèm cùng hồ sơ, để người dùng đưa đúng mã khi lỗi nằm ở bước đính kèm.
        "attachRuns": _related_attach(db, trace) if kind == "autofill" else [],
        "account": {
            "id": str(user["_id"]),
            "username": user.get("username"),
            "name": user.get("name"),
            "xa": user.get("xa"),
            "tinh": user.get("tinh"),
        },
        "files": [{"name": f.get("name"), "size": f.get("size")} for f in files],
        "missingFiles": missing,
        "pipeline": pipeline,
        # Lớp thanh tra (điền đợt 2): sau lượt điền đầu, AI khác đọc lại giấy tờ độc lập rồi ghi lại các ô có căn cứ.
        "thanhTra": thanh_tra_info(str(request.get("procedure")), pipeline, request) if kind == "autofill" else None,
        # Lượt trợ lý: ngữ cảnh nằm ở conversations (TTL 24h), hết hạn thì phải hỏi lại người dùng.
        "needsApplicant": kind == "autofill" and request.get("experience") == "handfree" and not context,
        "link": _procedure_link(str(request.get("procedure"))),
    }


def attach_plan(trace: dict | None) -> list[dict]:
    """Kế hoạch đính kèm backend đã trả (traces.llm_output.attachments): mục nào lấy trang nào của tệp nào, vào dòng nào."""
    plan = ((trace or {}).get("llm_output") or {}).get("attachments")
    return [item for item in plan if isinstance(item, dict)] if isinstance(plan, list) else []


def _related_attach(db: Database, trace: dict | None) -> list[dict]:
    """Lượt đính kèm cùng hồ sơ với lượt điền (trace giữ dossier_id kể cả khi đã archive)."""
    dossier = (trace or {}).get("dossier_id")
    if not dossier:
        return []
    try:
        found = db.traces.find({"kind": "attach", "dossier_id": dossier}, {"request_id": 1, "created_at": 1}).sort("created_at", 1).limit(10)
        return [{"requestId": t.get("request_id"), "createdAt": _plain(t.get("created_at"))} for t in found]
    except Exception:  # noqa: BLE001 — chỉ là gợi ý, không chặn việc tạo ca
        return []


def page_count(path: Path, mime: str | None) -> int | None:
    """Số trang của tệp gốc, để biết kế hoạch đính kèm có sót trang không. Ảnh tính 1 trang; không đọc được thì None."""
    name = path.name.lower()
    if (mime or "").startswith("image/") or name.endswith((".jpg", ".jpeg", ".png", ".heic", ".bmp", ".gif", ".webp")):
        return 1
    if not (name.endswith(".pdf") or mime == "application/pdf"):
        return None
    try:
        try:
            import pymupdf as fitz
        except ImportError:  # PyMuPDF bản cũ chỉ có tên fitz
            import fitz

        with fitz.open(path) as document:
            return document.page_count
    except Exception:  # noqa: BLE001 — thiếu PyMuPDF hoặc tệp hỏng: thử pypdf
        pass
    try:
        from pypdf import PdfReader

        return len(PdfReader(str(path)).pages)
    except Exception:  # noqa: BLE001
        return None


def _procedure_link(procedure: str) -> str | None:
    links = json.loads((_code() / "app/procedures/data/ke_khai_links.json").read_text(encoding="utf-8")).get("links", [])
    return next((item.get("url") for item in links if item.get("key") == procedure), None)


def _form_context(db: Database, request: dict) -> dict:
    """formContext của lượt. Auto Fill gửi kèm options; trợ lý đọc từ conversations lúc chạy, không lưu lại."""
    options = request.get("options") or {}
    if options.get("formContext"):
        return dict(options["formContext"])
    conversation = db.conversations.find_one({"_id": options.get("conversation_id")}, {"form_context": 1, "eform_running": 1})
    if not conversation:
        return {}
    context = dict(conversation.get("form_context") or {})
    if isinstance(conversation.get("eform_running"), dict):
        context.update(conversation["eform_running"])
    return context


def _object_id(value: Any) -> Any:
    from bson import ObjectId

    try:
        return ObjectId(str(value))
    except Exception:  # noqa: BLE001 — user_id cũ không phải ObjectId thì tra thẳng
        return value


def _ocr_text(db: Database, request: dict, trace: dict | None, steps: dict | None, stored: dict | None = None) -> str:
    """Text OCR đủ theo từng tệp nếu có, không thì lấy bản gộp trong trace (có thể đã bị cắt)."""
    parts = []
    for ref in (steps or {}).get("ocr") or []:
        if stored is not None:
            doc = {"text": (stored.get("ocrTexts") or {}).get(ref.get("sha256"))}
        else:
            doc = db.ocr_texts.find_one({"_id": ref.get("sha256")}) if ref.get("sha256") else None
        text = (doc or {}).get("text") or ref.get("text")
        if text:
            parts.append(f"===== {ref.get('name')} =====\n{text}")
    return "\n\n".join(parts) or (trace or {}).get("ocr_text") or ""


def collect(request_id: str, case_dir: Path) -> dict:
    info = lookup(request_id)
    if info["missingFiles"]:
        raise CaseError(f"Tệp gốc không còn trên đĩa nên không chạy lại được: {', '.join(map(str, info['missingFiles']))}")
    if not info["files"]:
        raise CaseError("Req không có tệp nào để chạy lại.")

    db = database()
    request, trace, steps, bundle = _records(request_id)

    case_dir.mkdir(parents=True, exist_ok=True)
    files_dir = case_dir / "files"
    files_dir.mkdir(exist_ok=True)
    stored = []
    for index, item in enumerate(request.get("files") or []):
        target = files_dir / Path(item["path"]).name
        if bundle is not None:
            try:
                archive.download(bundle["bundleId"], item["sha256"], target)
            except archive.ArchiveError as reason:
                raise CaseError(str(reason)) from reason
        else:
            _copy_file(item["path"], target)
        stored.append({
            "index": index,
            "name": item.get("name"),
            "type": item.get("type"),
            "role": item.get("role"),
            "size": item.get("size"),
            "sha256": item.get("sha256"),
            "path": target.relative_to(REPO).as_posix(),
        })

    (case_dir / "ocr.txt").write_text(_ocr_text(db, request, trace, steps, bundle), encoding="utf-8")
    fields = request.get("fields") or []
    extra: dict = {}
    if info["kind"] == "attach":
        # Lượt đính kèm không có field: kế hoạch được quy thành ô ảo (scoring.attach_fields) để chấm như lượt điền.
        plan = attach_plan(trace)
        counts = [page_count(REPO / item["path"], item.get("type")) for item in stored]
        fields = scoring.attach_fields(plan, counts, (trace or {}).get("errors"))
        options = request.get("options") or {}
        _write_json(case_dir / "attach_plan.json", {
            "plan": plan,
            "files": [{"so": f"#{i + 1}", "name": item["name"], "pages": counts[i]} for i, item in enumerate(stored)],
            "splitDocuments": options.get("splitDocuments"),
            "splitMode": options.get("splitMode"),
            "portalRows": (options.get("attachmentContext") or {}).get("components") or [],
        })
        extra = {"plan": plan, "pageCounts": counts}
    record = _second_pass_record(request) if (info.get("thanhTra") or {}).get("has") else None
    if record:
        # Thủ tục có thanh tra: fields.json là giá trị CUỐI lên form (lượt điền đầu + bản vá đợt 2), fields_dot1.json là
        # lượt điền đầu, second_pass.json là bản vá + biên bản từng vụ (thanh tra đề xuất gì, toà xử ra sao).
        _write_json(case_dir / "second_pass.json", {
            "status": record.get("status"), "reason": record.get("reason"), "ms": record.get("ms"),
            "patch": record.get("fields") or [], "rulings": record.get("rulings") or [], "timing": record.get("timing") or {},
        })
        _write_json(case_dir / "fields_dot1.json", fields)
        extra["firstPassFields"] = fields
        if record.get("status") == "done":
            fields = scoring.merge_patch(fields, record.get("fields"))
    _write_json(case_dir / "fields.json", fields)
    _write_json(case_dir / "llm_output.json", (trace or {}).get("llm_output") or {})
    calls = (steps or {}).get("llm") or []
    (case_dir / "llm_raw.txt").write_text(
        "\n\n".join(f"===== lần gọi {c.get('n')} · {c.get('purpose')} =====\n{c.get('raw') or ''}" for c in calls),
        encoding="utf-8",
    )
    _write_json(case_dir / "outputs.json", (steps or {}).get("outputs") or {})
    # Lỗi chậm (14/12/2026): thời gian lượt gốc theo từng nhóm / bước / lần gọi AI / tệp OCR, kèm cỡ tệp để thấy tệp nào nặng.
    timing = scoring.timing_brief(steps)
    _write_json(case_dir / "timing.json", {
        **timing,
        "files": [{"so": f"#{i + 1}", "name": item["name"], "type": item.get("type"), "size": item.get("size")}
                  for i, item in enumerate(stored)],
    })
    if bundle is not None:
        # Kho giữ bảng đối chiếu form (rows: be / fill / final từng ô) thay cho form_snapshots đã bị xoá khỏi Mongo.
        _write_json(case_dir / "form_report.json", {"report": (trace or {}).get("report"), "formReview": bundle.get("formReview")})
    else:
        snapshots = list(db.form_snapshots.find({"bundle.request_id": request_id}).limit(20))
        _write_json(case_dir / "form_report.json", {"report": (trace or {}).get("report"), "snapshots": snapshots})
    _write_json(case_dir / "case.json", {
        **info,
        "errors": (trace or {}).get("errors") or [],
        "extracted": request.get("extracted"),
        "options": request.get("options") or {},
    })

    options = _plain(request.get("options") or {})
    context = _form_context(db, request) if info["kind"] == "autofill" else {}
    if context:
        options["formContext"] = _plain(context)
    return {
        **info,
        **_plain(extra),
        "options": options,
        "storedFiles": stored,
        "fields": _plain(fields),
        "timing": {"waitMs": timing["waitMs"], "slow": timing["slow"], "thresholdS": timing["thresholdS"]},
        "caseDir": case_dir.relative_to(REPO).as_posix(),
    }



# ---- Nhật ký theo dõi trên Chrome (14/12/2026) -------------------------------------------------------------------------
# Cán bộ tự làm trên cổng thật bằng extension trợ lý bản theo dõi (tro-ly-nguoi-dan-extension-theo-doi/); server nhận từng bước
# vào runs/<ca>/watch/ (server.py, POST /agent-api/watch/steps). Thư mục job nằm ngoài cây agent đọc được, nên mỗi lần dựng
# brief chép sang <hồ sơ ca>/watch/: watch.json (các bước + thao tác gộp theo thời gian + khoảng lặng), ảnh, bản chụp HTML.

_WATCH_FRAME_CHARS = 400_000


def _iso(ms: Any) -> str | None:
    if not isinstance(ms, (int, float)):
        return None
    return datetime.fromtimestamp(ms / 1000).isoformat(timespec="seconds")


def _label(action: dict) -> str:
    return " · ".join(str(action[k]) for k in ("src", "action", "detail", "result") if action.get(k))[:160]


def watch_digest(steps: list[dict], slow_s: int) -> dict:
    """Gộp các bước theo dõi thành dòng thời gian cho agent: mỗi bước cách bước trước bao lâu, các thao tác (steplog gửi kèm
    từng bước trùng nhau giữa hai bước liền kề → bỏ trùng), khoảng lặng quá ngưỡng chậm, các bước lỗi / kẹt."""
    # Theo thời gian rồi theo số bước: bản chụp lấy từ kho (page_snapshots) và bước extension gửi thẳng nằm chung thư mục.
    steps = sorted((s for s in steps if isinstance(s, dict)),
                   key=lambda s: (s["at"] if isinstance(s.get("at"), (int, float)) else 0, int(s.get("k") or 0)))
    seen: set[tuple] = set()
    actions: list[dict] = []
    for step in steps:
        for item in step.get("steplog") or []:
            if not isinstance(item, dict):
                continue
            key = (item.get("t"), item.get("src"), item.get("action"), item.get("detail"), item.get("result"))
            if key in seen:
                continue
            seen.add(key)
            actions.append({**item, "step": step.get("k")})
    actions.sort(key=lambda a: a.get("t") if isinstance(a.get("t"), (int, float)) else 0)
    times = [s["at"] for s in steps if isinstance(s.get("at"), (int, float))]
    times += [a["t"] for a in actions if isinstance(a.get("t"), (int, float))]
    start = min(times) if times else None
    last = max(times) if times else None

    def since(ms: Any) -> float | None:
        return round((ms - start) / 1000, 1) if isinstance(ms, (int, float)) and start is not None else None

    previous = None
    for item in actions:
        t = item.get("t")
        item["sinceStartS"] = since(t)
        item["gapS"] = round((t - previous) / 1000, 1) if isinstance(t, (int, float)) and previous is not None else None
        if isinstance(t, (int, float)):
            item["at"] = _iso(t)
            previous = t
        item.pop("t", None)
    out_steps = []
    previous = None
    gaps = []
    for step in steps:
        at = step.get("at")
        gap = round((at - previous) / 1000, 1) if isinstance(at, (int, float)) and previous is not None else None
        if gap is not None and gap > slow_s:
            gaps.append({"fromStep": out_steps[-1]["k"] if out_steps else None, "toStep": step.get("k"), "gapS": gap})
        if isinstance(at, (int, float)):
            previous = at
        k = step.get("k")
        out_steps.append({
            "k": k, "trigger": step.get("trigger"), "at": _iso(at), "sinceStartS": since(at), "gapS": gap,
            "url": step.get("url"), "page": step.get("page") or {}, "extVersion": step.get("extVersion"),
            "shot": f"watch/step{k}.jpg" if step.get("shot") else None,
            "frames": [f"watch/step{k}_frame{n}.html" for n in range(int(step.get("frames") or 0))],
        })
    triggers: dict[str, int] = {}
    for step in out_steps:
        triggers[str(step["trigger"])] = triggers.get(str(step["trigger"]), 0) + 1
    return {
        "thresholdS": slow_s,
        "summary": {
            "steps": len(out_steps),
            "startedAt": _iso(start),
            "endedAt": _iso(last),
            "durationS": since(last),
            "triggers": triggers,
            "longGaps": gaps,
            # Thao tác cách thao tác trước quá ngưỡng: thường là chờ cổng / chờ extension đính xong (lỗi chậm phía trình duyệt).
            "longActionGaps": [
                {"after": _label(actions[i - 1]), "before": _label(actions[i]), "at": actions[i].get("at"), "gapS": actions[i]["gapS"]}
                for i in range(1, len(actions)) if (actions[i].get("gapS") or 0) > slow_s
            ],
            "problemSteps": [s["k"] for s in out_steps if s["trigger"] in ("error", "stuck")],
        },
        "steps": out_steps,
        "actions": actions,
    }


_KEY = re.compile(r"^[A-Za-z0-9-]{4,80}$")


def _ms(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000
        except ValueError:
            return None
    return None


def fetch_page_snapshots(request_id: str, watch_dir: Path, limit: int = 80) -> int:
    """Bản chụp HTML trang cổng từng bước (extension trợ lý / Auto Fill bản chính gửi backend production, backend chuyển sang kho
    lưu trữ) của hồ sơ chứa req → ghi vào ``watch_dir`` đúng định dạng nhật ký theo dõi (step<k>.json + step<k>_frame<n>.html.gz)
    để ``watch_bundle`` dựng dòng thời gian. Không có ảnh màn hình. Gọi lại nhiều lần được: bản chụp đã lấy (theo bundleId) bỏ qua.
    Trả số bước mới ghi thêm."""
    import gzip

    if not archive.enabled():
        return 0
    request = _records(request_id)[0] or {}
    options = request.get("options") or {}
    keys = [str(options[k]) for k in ("conversation_id", "dossierId") if options.get(k)]
    keys = [k for k in dict.fromkeys(keys) if _KEY.match(k)]
    if not keys:
        return 0
    snapshots: dict[str, dict] = {}
    for key in keys:
        try:
            dossier = archive.get_dossier(key) or {}
        except archive.ArchiveError as reason:
            raise CaseError(str(reason)) from reason
        for item in dossier.get("pageSnapshots") or []:
            if isinstance(item, dict) and item.get("bundleId"):
                snapshots.setdefault(str(item["bundleId"]), item)
    if not snapshots:
        return 0
    watch_dir.mkdir(parents=True, exist_ok=True)
    have = set()
    for path in watch_dir.glob("step*.json"):
        try:
            have.add(json.loads(path.read_text(encoding="utf-8")).get("bundleId"))
        except (OSError, ValueError):
            continue
    ordered = sorted(snapshots.values(), key=lambda s: (str(s.get("createdAt") or ""), int(s.get("seq") or 0)))[-limit:]
    added = 0
    for item in ordered:
        bundle_id = str(item["bundleId"])
        if bundle_id in have:
            continue
        try:
            bundle = (archive.get_record(bundle_id) or {}).get("bundle") or {}
        except archive.ArchiveError:
            continue
        snapshot = bundle.get("snapshot") or {}
        k = len(list(watch_dir.glob("step*.json"))) + 1
        while True:
            try:  # giữ chỗ số bước trước: dịch vụ có thể đang nhận bước của bản theo dõi trên Chrome vào cùng thư mục
                with (watch_dir / f"step{k}.json").open("x", encoding="utf-8") as handle:
                    handle.write("{}")
                break
            except FileExistsError:
                k += 1
        frames = 0
        for frame in sorted(snapshot.get("frames") or item.get("frames") or [], key=lambda f: int(f.get("n") or 0)):
            sha = frame.get("sha256") if isinstance(frame, dict) else None
            if not sha:
                continue
            out = watch_dir / f"step{k}_frame{frames}.html.gz"
            try:
                archive.download(bundle_id, sha, out)
            except archive.ArchiveError:
                continue
            raw = out.read_bytes()
            if raw[:2] != b"\x1f\x8b":
                out.write_bytes(gzip.compress(raw))
            frames += 1
        step = {
            "k": k, "source": "page_snapshot", "bundleId": bundle_id,
            "trigger": snapshot.get("trigger") or item.get("trigger"),
            "at": _ms(snapshot.get("at")) or _ms(item.get("createdAt")),
            "receivedAt": item.get("createdAt"), "url": snapshot.get("url") or item.get("url"),
            "page": snapshot.get("page") or item.get("page") or {},
            "steplog": [s for s in bundle.get("steplog") or [] if isinstance(s, dict)][-80:],
            "conv": bundle.get("conversation_id"), "extVersion": snapshot.get("extVersion") or item.get("extVersion"),
            "shot": False, "frames": frames,
        }
        _write_json(watch_dir / f"step{k}.json", step)
        have.add(bundle_id)
        added += 1
    return added


def watch_bundle(watch_dir: Path, case_dir: Path, slow_s: int) -> dict | None:
    """Chép nhật ký theo dõi của ca sang hồ sơ ca cho agent đọc; trả phần tóm tắt cho brief, None = ca chưa có bước nào.
    Gọi lại nhiều lần được: chỉ chép ảnh / bản chụp chưa có, watch.json ghi lại mỗi lần."""
    import gzip

    steps = []
    for path in sorted(watch_dir.glob("step*.json")) if watch_dir.is_dir() else []:
        try:
            step = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(step, dict) and step.get("k"):  # {} = chỗ giữ số bước đang ghi dở
            steps.append(step)
    if not steps:
        return None
    digest = watch_digest(steps, slow_s)
    target = case_dir / "watch"
    target.mkdir(parents=True, exist_ok=True)
    for step in digest["steps"]:
        k = step["k"]
        shot = watch_dir / f"step{k}.jpg"
        if step["shot"] and shot.is_file() and not (target / f"step{k}.jpg").exists():
            shutil.copy2(shot, target / f"step{k}.jpg")
        kept = []
        for n, rel in enumerate(step["frames"]):
            out = target / Path(rel).name
            if not out.exists():
                try:
                    html = gzip.decompress((watch_dir / f"step{k}_frame{n}.html.gz").read_bytes()).decode("utf-8", "replace")
                except (OSError, EOFError, gzip.BadGzipFile):
                    continue
                if len(html) > _WATCH_FRAME_CHARS:
                    html = html[:_WATCH_FRAME_CHARS] + "\n<!-- đã cắt: bản chụp dài hơn " + str(_WATCH_FRAME_CHARS) + " ký tự -->"
                out.write_text(html, encoding="utf-8")
            kept.append(rel)
        step["frames"] = kept
        if step["shot"] and not (target / f"step{k}.jpg").exists():
            step["shot"] = None
    _write_json(target / "watch.json", digest)
    return digest["summary"]
