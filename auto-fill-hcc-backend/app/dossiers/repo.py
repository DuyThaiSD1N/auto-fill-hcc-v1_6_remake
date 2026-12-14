"""Vòng đời MỘT hồ sơ: bắt đầu — bấm nộp — đóng. Dùng chung Handfree + Auto Fill.

`_id` = khóa hồ sơ, CHUNG cho hai kênh (cùng giá trị với `traces.dossier_id`):
  - Handfree : conversation_id — một conversation = một hồ sơ (mọi lối "làm thủ tục khác"
    đều xoá phiên và tạo phiên mới);
  - Auto Fill: dossierId sinh trong `autofill_session_<tabId>` của extension.

Vì sao KHÔNG nhét vào `traces`:
  - trace được ghi lúc chạy pipeline, tức TRƯỚC khi công dân bấm nộp;
  - dashboard đang đếm "1 hồ sơ" bằng cách suy đoán tập tên file (traces/metadata.py) —
    thêm cột vào đó là trộn hai mô hình đếm.
Collection này là dữ liệu CỘNG THÊM: không đụng vào cách đếm cũ, deploy không vỡ báo cáo.

KHÔNG đặt TTL. `conversations` tự xoá sau 24h; nếu mốc thời gian nằm ở đó thì hôm sau
xem thống kê là mất sạch — đó chính là lý do tách ra đây.

`duration` cố ý KHÔNG lưu: tính lúc query từ started_at/submit_clicked_at để không bao giờ
lệch với hai mốc gốc.
"""
from datetime import datetime, timedelta, timezone

from pymongo.errors import DuplicateKeyError

from app.archive.config import archive_settings
from app.db.mongo import get_db
from app.dossiers.rating_card import level_label

# Auto Fill: khóa hồ sơ sống theo tab tới lúc nộp / đổi thủ tục / phiên mới / đóng tab — không có hạn. Tab nằm chờ
# (cổng treo, công dân về) rồi làm tiếp trên chính tab đó thì lượt mới dồn vào khóa cũ và "thời gian làm" cộng cả quãng
# chờ. Lượt điền / đính kèm tới sau quãng rảnh dài hơn mốc này → hồ sơ cũ kết thúc (làm dở), lượt này mở hồ sơ mới.
AUTOFILL_IDLE = timedelta(minutes=30)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> datetime:
    # Motor trả datetime naive (giá trị UTC).
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


async def _end_idle_autofill(dossier_id: str) -> None:
    """Hồ sơ Auto Fill chưa nộp mà rảnh quá AUTOFILL_IDLE: chuyển sang khóa lưu trữ `<khóa>~<mốc>` (đóng, lý do
    "idle"), kéo theo các lượt trace của nó, rồi xoá khóa gốc để lượt hiện tại mở hồ sơ mới trên cùng khóa client.

    Hồ sơ đã nộp không đụng: extension tự xoay khóa ở lượt sau lần nộp. Hai request song song cùng thấy hồ sơ rảnh thì
    bản sao trùng _id bị bỏ qua, lệnh xoá có điều kiện `updated_at` nên chỉ chạy một lần.
    """
    db = get_db()
    old = await db.dossiers.find_one({"_id": dossier_id, "experience": "autofill", "submit_clicked_at": None})
    last = old.get("updated_at") if old else None
    if not last or _now() - _utc(last) < AUTOFILL_IDLE:
        return
    archived_id = f"{dossier_id}~{int(_utc(last).timestamp())}"
    try:
        await db.dossiers.insert_one({**old, "_id": archived_id, "closed_at": _utc(last) + AUTOFILL_IDLE,
                                      "close_reason": "idle"})
    except DuplicateKeyError:
        pass
    await db.traces.update_many({"dossier_id": dossier_id, "created_at": {"$lte": last}},
                                {"$set": {"dossier_id": archived_id}})
    await db.dossiers.delete_one({"_id": dossier_id, "updated_at": last, "submit_clicked_at": None})


async def upsert_started(
    *,
    dossier_id: str,
    user_id: str,
    username: str | None,
    name: str | None,
    procedure: str | None,
    procedure_label: str | None,
    province: str | None,
    ward: str | None,
    started_at: datetime,
    experience: str = "handfree",
    applicant_name: str | None = None,
) -> None:
    """Ghi/cập nhật hồ sơ đang làm — idempotent, gọi được nhiều lần.

    Handfree gọi mỗi lượt chat; Auto Fill gọi ở mỗi lượt /process và /attachments/plan.

    `started_at` chỉ ghi LẦN ĐẦU ($setOnInsert) → đúng định nghĩa "mốc bắt đầu = lượt
    process/đính kèm đầu tiên"; các lượt sau chỉ cập nhật nhãn thủ tục/nơi làm.
    """
    if not dossier_id:
        return
    changes: dict = {
        "experience": experience,
        "user_id": user_id,
        "username": username,
        "name": name,
        "province": province,
        "ward": ward,
        "updated_at": _now(),
    }
    # Handfree đưa phiên về chọn thủ tục (nói "làm thủ tục khác", đổi thủ tục giữa chừng) thì procedure_key rỗng
    # nhưng hồ sơ đã có việc thật vẫn được sync → ghi đè None là hồ sơ đã nộp mất tên thủ tục.
    if procedure:
        changes["procedure"] = procedure
        changes["procedure_label"] = procedure_label
    # Tên công dân chỉ ghi khi trích được. Lượt đính kèm nhiều khi không đọc ra tên; ghi đè
    # vô điều kiện sẽ XOÁ mất tên mà lượt quét trước đã lấy đúng.
    if (applicant_name or "").strip():
        changes["applicant_name"] = applicant_name.strip()[:200]
        if archive_settings.enabled:
            changes["archive_pending"] = True
    if experience == "autofill":
        try:
            await _end_idle_autofill(dossier_id)
        except Exception:  # noqa: BLE001 — tách hồ sơ rảnh hỏng thì vẫn ghi lượt này như cũ
            pass
    try:
        await get_db().dossiers.update_one(
            {"_id": dossier_id},
            {"$setOnInsert": {"started_at": started_at, "created_at": _now()}, "$set": changes},
            upsert=True,
        )
    except Exception:  # noqa: BLE001 — ghi vết không được chặn luồng của công dân
        return


# Trần số sự kiện giữ lại, để mảng không phình vô hạn nếu ai đó bấm loạn. Chứng thực một bộ giấy làm nhiều bản lặp lượt
# tách tab trên cùng khóa hồ sơ (đã gặp 88 lần nộp trong một buổi) và thống kê đếm từng sự kiện là một hồ sơ → trần
# phải trên mức đó xa, không thì sự kiện cũ bị cắt khỏi số đếm.
_MAX_SUBMIT_EVENTS = 500

# Mốc dò chữ "nộp thành công" nói về CHÍNH lần bấm vừa rồi: màn kết quả hiện ngay sau cú bấm.
# Hồ sơ đã có mốc nộp trong khoảng này thì mốc dò chữ là trùng, không phải lần nộp thứ hai.
_TEXT_DEDUPE_WINDOW = timedelta(minutes=30)
# Extension gửi lại mốc nộp khi lần trước rớt (token hết hạn, mất mạng) kèm giờ bấm THẬT. Giờ
# client ngoài khoảng này là đồng hồ máy sai — dùng giờ server còn hơn ghi mốc vô nghĩa.
_CLIENT_TIME_PAST = timedelta(days=7)
_CLIENT_TIME_FUTURE = timedelta(minutes=5)
# Auto Fill bản cũ: content script bị nạp lại vào cùng trang (popup nạp lại khi trang chưa trả lời) thì mỗi lần nạp thêm
# một bộ nghe cú bấm → MỘT cú bấm tới thành nhiều sự kiện khác click_id, giờ bấm lệch nhau vài mili giây (cùng một lần
# phát sự kiện click). Cửa sổ giữ hẹp để chỉ gộp các bản sao đó: chứng thực tách nhiều tab nộp mỗi tab một cú bấm thật,
# phải chuyển tab rồi mới bấm — không làm kịp trong khoảng này.
_SAME_CLICK_WINDOW = timedelta(milliseconds=500)
# Cú bấm gửi lại sang hồ sơ kế tiếp tới trong vài chục giây; khoảng rộng hơn nhiều cho chắc, vẫn đủ hẹp cho index.
_CLICK_ELSEWHERE_WINDOW = timedelta(hours=6)
# Auto Fill tách N tab: mỗi tab nộp một lần nhưng tab nằm chờ lâu rồi mới nộp (hoặc cán bộ làm tay hồ sơ khác trên tab
# đó) thì "thời gian làm" kéo theo cả quãng chờ. Lần nộp cách mốc nộp cuối quá khoảng này vẫn ghi (vẫn là một hồ sơ)
# nhưng không dời mốc nộp cuối.
AUTOFILL_SUBMIT_GAP = timedelta(minutes=20)


def client_clicked_at(epoch_ms: object, sent_ms: object = None) -> datetime:
    """Giờ bấm nộp do extension gửi (epoch ms) → datetime UTC; thiếu/lệch thì lấy giờ server.

    `sent_ms`: giờ máy lúc GỬI request (extension mới). Giờ bấm và giờ gửi đo trên cùng một
    đồng hồ máy quầy, nên quãng bấm→gửi đúng dù đồng hồ máy lệch: giờ bấm = giờ server − quãng đó.
    Máy quầy chậm/nhanh vài phút là chuyện thường (không bật đồng bộ giờ).
    """
    now = _now()
    try:
        at = datetime.fromtimestamp(float(epoch_ms) / 1000, tz=timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return now
    try:
        sent = datetime.fromtimestamp(float(sent_ms) / 1000, tz=timezone.utc) if sent_ms is not None else None
    except (TypeError, ValueError, OverflowError, OSError):
        sent = None
    if sent is not None and at <= sent:
        at = now - (sent - at)
    if at < now - _CLIENT_TIME_PAST or at > now + _CLIENT_TIME_FUTURE:
        return now
    return min(at, now)


async def click_recorded_elsewhere(click_id: object, dossier_id: str) -> bool:
    """Cú bấm (theo `click_id`) đã ghi vào sổ của một hồ sơ KHÁC.

    Extension báo một cú bấm qua hai đường (background + sidebar); đường sidebar có thể xếp hàng tới trễ, lúc sidebar
    đã sang hội thoại của hồ sơ kế tiếp → cùng cú bấm rơi vào hồ sơ mới. Giờ bấm không gác được vì quãng xếp hàng bị
    hiểu thành lệch đồng hồ máy quầy. Lọc theo khoảng `submit_clicked_at` để truy vấn đi index.
    """
    if not click_id or not dossier_id:
        return False
    try:
        found = await get_db().dossiers.find_one({
            "submit_clicked_at": {"$gte": _now() - _CLICK_ELSEWHERE_WINDOW},
            "submit_events.id": str(click_id)[:64],
            "_id": {"$ne": dossier_id},
        }, {"_id": 1})
    except Exception:  # noqa: BLE001 — không tra được thì giữ hành vi cũ
        return False
    return found is not None


async def settle_clicked_at(dossier_id: str, clicked_at: datetime) -> datetime:
    """Giờ bấm (extension cũ, không có giờ gửi) sớm hơn lượt điền/đính kèm cuối của CHÍNH hồ sơ → giờ server.

    Cú bấm nộp luôn đến sau lượt cuối, nên sớm hơn nghĩa là đồng hồ máy quầy chậm — không bù được
    vì không biết lệch bao nhiêu. Giờ server lúc nhận là gần đúng nhất (thường gửi ngay khi bấm).
    Lần gửi lại muộn của máy giờ đúng vẫn nằm sau lượt cuối → giữ nguyên.
    """
    try:
        last = await get_db().traces.find_one(
            {"dossier_id": dossier_id}, {"created_at": 1}, sort=[("created_at", -1)])
    except Exception:  # noqa: BLE001 — không đọc được trace thì giữ giờ máy như cũ
        return clicked_at
    last_at = (last or {}).get("created_at")
    if not isinstance(last_at, datetime):
        return clicked_at
    if last_at.tzinfo is None:
        last_at = last_at.replace(tzinfo=timezone.utc)
    return _now() if clicked_at < last_at else clicked_at


async def autofill_submit_quota(dossier_id: str) -> int:
    """Số lần nộp tối đa của hồ sơ Auto Fill = số hồ sơ trên cổng mà lượt đính kèm cuối tạo ra.

    Khóa sống theo tab tới lượt điền/đính kèm sau, nên tab còn giữ khóa mà cán bộ làm tay hồ sơ khác
    (không qua trợ lý) thì cú bấm nộp vẫn báo về khóa cũ. `dossier_ids` của trace đính kèm có đúng
    một mã cho mỗi hồ sơ (tách N tab → N); không có lượt đính kèm (chỉ điền) → 1 hồ sơ.

    Cộng thêm các lượt đính TÁCH TAB trước đó: tab gốc giữ nguyên khóa qua nhiều lượt tách (chứng thực một
    bộ giấy làm nhiều bản — mỗi lượt mở N tab mới = N hồ sơ mới trên cổng), chỉ lấy lượt cuối thì mọi cú bấm
    của lượt thứ hai trở đi bị bỏ. Lượt không tách đính lại vào chính hồ sơ đang mở nên không cộng.
    """
    traces = await get_db().traces.find(
        {"dossier_id": dossier_id, "kind": "attach"},
        {"dossier_ids": 1, "split": 1}, sort=[("created_at", -1)],
    ).to_list(None)
    if not traces:
        return 1
    last, earlier = traces[0], traces[1:]
    return max(len(last.get("dossier_ids") or []), 1) + sum(
        len(t.get("dossier_ids") or []) for t in earlier if t.get("split") is True)


async def add_submit_event(
    *,
    dossier_id: str,
    clicked_at: datetime,
    portal_host: str | None = None,
    portal_dossier_ref: str | None = None,
    owner_user_id: str | None = None,
    click_id: str | None = None,
    source: str | None = None,
    text_dedupe_window: bool = True,
    max_events: int | None = None,
    max_gap: timedelta | None = None,
) -> None:
    """Ghi MỘT lần bấm "Gửi hồ sơ" vào nhật ký của hồ sơ.

    Là LOG chứ không phải cờ: chứng thực bản sao tách nhiều tab dùng CHUNG một khóa hồ sơ và
    nộp N lần — số hồ sơ thực tế = số sự kiện ở đây. Bấm hụt (cổng báo thiếu giấy tờ) rồi bấm
    lại cũng thành 2 sự kiện; content script đã chặn bấm dồn trong 3 giây.

    `submit_clicked_at`/`submit_count` là bản rút gọn của mảng, giữ riêng để lọc theo khoảng
    ngày và sắp xếp bằng index — bới trong mảng thì không dùng được index.

    `click_id`: mã MỘT cú bấm do extension sinh. Cùng cú bấm có thể tới bằng hai đường
    (background + sidebar Handfree) hoặc được gửi lại sau khi tưởng rớt — lọc ngay trong
    điều kiện update để hai request đồng thời cũng không lọt thành hai sự kiện.
    `source="text"`: mốc suy từ chữ "nộp thành công" trên màn kết quả, bỏ nếu vừa có mốc.
    `text_dedupe_window=False`: bên gọi đã tự lọc THEO TAB. Chứng thực tách nhiều tab dùng chung
    một khóa hồ sơ — lọc theo cả hồ sơ thì chữ "thành công" của tab 2 (cú bấm tab 2 rớt) bị mốc
    bấm của tab 1 che mất, đếm thiếu một hồ sơ.
    `max_events`: đủ số sự kiện này thì bỏ cú bấm mới (không ghi, không dời mốc nộp) — xem
    `autofill_submit_quota`.
    `max_gap`: cú bấm cách mốc nộp cuối hơn khoảng này vẫn ghi sự kiện nhưng không dời `submit_clicked_at`.
    """
    if not dossier_id:
        return
    event: dict = {"at": clicked_at}
    if click_id:
        event["id"] = click_id
    if source:
        event["source"] = source
    if portal_host:
        event["host"] = portal_host
    if portal_dossier_ref:
        event["ref"] = portal_dossier_ref
    update: dict = {"updated_at": _now()}
    if not max_gap:
        update["submit_clicked_at"] = clicked_at
    if portal_host:
        update["portal_host"] = portal_host
    if portal_dossier_ref:
        update["portal_dossier_ref"] = portal_dossier_ref
        if archive_settings.enabled:
            update["archive_pending"] = True
    # Khóa do client sinh nên phải chốt CHỦ SỞ HỮU: không cho tài khoản này chấm mốc nộp lên
    # hồ sơ của tài khoản khác (dù chỉ là đoán trúng UUID). Không khớp → update_one không
    # chạm document nào, im lặng bỏ qua.
    query: dict = {"_id": dossier_id}
    if owner_user_id:
        query["user_id"] = owner_user_id
    if click_id:
        query["submit_events.id"] = {"$ne": click_id}
    if source != "text":
        query["submit_events"] = {"$not": {"$elemMatch": {
            "at": {"$gte": clicked_at - _SAME_CLICK_WINDOW, "$lte": clicked_at + _SAME_CLICK_WINDOW},
            "source": {"$ne": "text"},
        }}}
    if max_events:
        # Phần tử thứ max_events chưa có = mảng còn dưới hạn; nằm trong điều kiện update nên hai cú bấm
        # đồng thời không cùng lọt.
        query[f"submit_events.{max_events - 1}"] = {"$exists": False}
    if source == "text" and text_dedupe_window:
        query["$or"] = [
            {"submit_clicked_at": None},
            {"submit_clicked_at": {"$lt": clicked_at - _TEXT_DEDUPE_WINDOW}},
        ]
    try:
        res = await get_db().dossiers.update_one(query, {
            "$set": update,
            "$inc": {"submit_count": 1},
            "$push": {"submit_events": {"$each": [event], "$slice": -_MAX_SUBMIT_EVENTS}},
        })
        if max_gap and res.modified_count:
            await get_db().dossiers.update_one({"_id": dossier_id, "$or": [
                {"submit_clicked_at": None},
                {"submit_clicked_at": {"$gte": clicked_at - max_gap}},
            ]}, {"$set": {"submit_clicked_at": clicked_at}})
    except Exception:  # noqa: BLE001
        return


async def save_rating(
    *,
    dossier_id: str,
    level: int | None,
    level_label: str = "",
    reasons: list[str] | None = None,
    note: str = "",
    skipped: bool = False,
    at: datetime | None = None,
    owner_user_id: str | None = None,
) -> None:
    """Lưu phiếu đánh giá trải nghiệm của công dân vào hồ sơ (bền, không TTL như conversations).

    Ẩn danh: KHÔNG kèm định danh công dân — chỉ mức hài lòng + lý do chọn + ý kiến (nếu nói).
    Chỉ ghi cho hồ sơ ĐÃ có document (update_one không upsert, giống add_submit_event/mark_closed);
    hồ sơ chưa bắt đầu thì bỏ qua, không tạo document rác.

    GHI ĐÈ nguyên cụm `rating`: bước 1 (chọn mức) ghi phiếu chỉ có mức, bước 2 ghi lại đầy đủ
    kèm lý do/ý kiến. Bỏ dở bước 2 thì phiếu bước 1 vẫn còn — đó là lý do bước 1 phải ghi ngay
    chứ không gom lại chờ bấm "Gửi đánh giá".

    `owner_user_id` cho đường HTTP của Auto Fill: khóa hồ sơ do client sinh nên phải chốt chủ
    sở hữu, không cho tài khoản này ghi đè phiếu lên hồ sơ của tài khoản khác. Handfree không
    cần truyền — conversation đã thuộc về đúng tài khoản.
    """
    if not dossier_id:
        return
    rating = {
        "level": level,
        "level_label": level_label or "",
        "reasons": list(reasons or []),
        "note": note or "",
        "skipped": bool(skipped),
        "at": at or _now(),
    }
    query: dict = {"_id": dossier_id}
    if owner_user_id:
        query["user_id"] = owner_user_id
    update: dict = {"$set": {"rating": rating, "updated_at": _now()}}
    # Nhật ký rút gọn: chỉ mức (hoặc bỏ qua), và chỉ khi khác lần chấm trước — bước 2 gửi lại cùng mức kèm lý do
    # không thành sự kiện mới. Lý do / ý kiến đã nằm trong `rating`.
    event = {"type": "rating", "level": level, "skipped": bool(skipped), "at": rating["at"]}
    try:
        doc = await get_db().dossiers.find_one(query, {"rating": 1})
        if doc is None:
            return
        old = doc.get("rating") or {}
        if not old or old.get("level") != level or bool(old.get("skipped")) != bool(skipped):
            update["$push"] = {"events": event}
        await get_db().dossiers.update_one(query, update)
    except Exception:  # noqa: BLE001 — đánh giá không được phép làm hỏng luồng đăng xuất
        return


async def mark_closed(dossier_id: str, reason: str = "") -> None:
    """Hồ sơ kết thúc mà KHÔNG qua đường nộp: Handfree xoá phiên (🔄, rảnh 10 phút, về
    trang chủ DVC); Auto Fill đổi thủ tục / "Tạo phiên mới" / đăng xuất / đóng tab.

    Chỉ ghi cho hồ sơ ĐÃ bắt đầu; chưa có lượt process/đính kèm nào thì không có document.
    Hồ sơ đóng mà không có submit_clicked_at = làm dở.
    """
    if not dossier_id:
        return
    try:
        await get_db().dossiers.update_one(
            {"_id": dossier_id, "closed_at": {"$exists": False}},
            {"$set": {"closed_at": _now(), "close_reason": reason or "", "updated_at": _now()}},
        )
    except Exception:  # noqa: BLE001
        return


# dvc_rating: trợ lý handfree bấm đánh giá MỘT hồ sơ trên Cổng DVC quốc gia (chỉ mức, không mã hồ sơ — chat/dvc_rating.py).
EVENT_TYPES = ("logout_choice", "logout_timeout", "logout_manual", "logout_result", "dvc_rating")


async def add_event(dossier_id: str, event_type: str, data: dict | None = None, *,
                    owner_user_id: str | None = None) -> None:
    """Ghi một sự kiện vào nhật ký hồ sơ (`events`, chỉ thêm). Chỉ ghi cho hồ sơ ĐÃ có document; không chứa định
    danh công dân — loại sự kiện, lựa chọn, số đếm, tên miền cổng."""
    if not dossier_id or event_type not in EVENT_TYPES:
        return
    query: dict = {"_id": dossier_id}
    if owner_user_id:
        query["user_id"] = owner_user_id
    try:
        await get_db().dossiers.update_one(
            query, {"$push": {"events": {"type": event_type, **(data or {}), "at": _now()}}},
        )
    except Exception:  # noqa: BLE001 — nhật ký không được làm hỏng luồng đăng xuất
        return


# ── Đọc cho trang quản trị ────────────────────────────────────────────────────────────────
def _iso(value):
    """Chuỗi ISO có KÈM offset UTC.

    Driver không bật tz_aware nên Mongo trả datetime NAIVE (giá trị là UTC vì mọi chỗ ghi đều
    dùng datetime.now(timezone.utc)). Trả thẳng datetime naive ra API thì isoformat() không có
    offset, trình duyệt hiểu là giờ ĐỊA PHƯƠNG và hiển thị lệch 7 tiếng.

    Dùng replace() chứ KHÔNG dùng astimezone(): astimezone() coi naive là giờ máy chủ nên chỉ
    đúng khi máy chủ chạy UTC — dời máy chủ sang múi khác là sai âm thầm.
    """
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()
    return value


def _serialize_rating(rating) -> dict | None:
    """camelCase phiếu đánh giá cho FE/dashboard; None nếu hồ sơ chưa có đánh giá."""
    if not isinstance(rating, dict):
        return None
    return {
        "level": rating.get("level"),
        "levelLabel": rating.get("level_label") or "",
        "reasons": list(rating.get("reasons") or []),
        "note": rating.get("note") or "",
        "skipped": bool(rating.get("skipped")),
        "at": _iso(rating.get("at")),
    }


def _procedure_label(doc: dict) -> str | None:
    """Tên thủ tục lấy từ registry LÕI theo `procedure` (khóa), không dùng nhãn đã lưu.

    Kênh Handfree có `shortLabel` riêng cho card chọn thủ tục ("Chứng thực chữ ký"), ngắn hơn
    tên hành chính thật ("Chứng thực chữ ký trong các giấy tờ, văn bản (áp dụng cho cả...)").
    Báo cáo phải là tên THẬT.

    Tra lúc ĐỌC nên: (1) dòng đã lưu nhãn ngắn từ trước cũng hiện đúng, khỏi migrate;
    (2) đổi tên thủ tục trong registry là báo cáo đổi theo.
    Khóa không còn trong registry (thủ tục đã gỡ) thì rơi về nhãn đã lưu.
    """
    from app.procedures.registry import get_procedure

    proc = get_procedure(str(doc.get("procedure") or "")) or {}
    return proc.get("label") or doc.get("procedure_label")


def _serialize(doc: dict) -> dict:
    """camelCase cho FE, giống hợp đồng của /api/v1/traces."""
    events = doc.get("submit_events") or []
    started = doc.get("started_at")
    submitted = doc.get("submit_clicked_at")
    return {
        "id": doc.get("_id"),
        "experience": doc.get("experience"),
        "userId": doc.get("user_id"),
        "username": doc.get("username"),
        "name": doc.get("name"),
        "applicantName": None,
        "procedure": doc.get("procedure"),
        "procedureLabel": _procedure_label(doc),
        "province": doc.get("province"),
        "ward": doc.get("ward"),
        "startedAt": _iso(started),
        "submittedAt": _iso(submitted),
        # Số hồ sơ THỰC TẾ của lượt này: chứng thực tách nhiều tab dùng chung một khóa và nộp
        # nhiều lần, mỗi lần là một hồ sơ trên cổng.
        "submitCount": int(doc.get("submit_count") or 0),
        "submitEvents": [
            {"at": _iso(e.get("at")), "host": e.get("host"), "ref": None} for e in events
        ],
        "closedAt": _iso(doc.get("closed_at")),
        "closeReason": doc.get("close_reason") or "",
        # Phiếu đánh giá trải nghiệm (ẩn danh), CHUNG cho cả hai kênh — trang Hồ sơ hiện ở cột
        # "Đánh giá" và trong bảng chi tiết. Dashboard công báo chưa tổng hợp mức hài lòng.
        "rating": _serialize_rating(doc.get("rating")),
        "portalHost": doc.get("portal_host"),
        "portalDossierRef": None,
        # Tính lúc đọc, KHÔNG lưu — để không bao giờ lệch với hai mốc gốc.
        "durationMs": (
            int((submitted - started).total_seconds() * 1000)
            if started and submitted and submitted >= started else None
        ),
    }


def _build_query(
    *,
    user_id: str | None,
    procedure: str | None,
    experience: str | None,
    submitted: bool | None,
    date_from: datetime | None,
    date_to: datetime | None,
) -> dict:
    query: dict = {}
    if user_id:
        query["user_id"] = user_id
    if procedure:
        query["procedure"] = procedure
    if experience:
        query["experience"] = experience
    if submitted is True:
        query["submit_clicked_at"] = {"$ne": None}
    elif submitted is False:
        query["submit_clicked_at"] = None
    # Lọc theo lúc BẮT ĐẦU: hồ sơ làm dở không có mốc nộp, lọc theo mốc nộp là mất hẳn chúng
    # khỏi danh sách — mà "bao nhiêu hồ sơ bỏ dở" chính là thứ cần nhìn.
    if date_from or date_to:
        rng: dict = {}
        if date_from:
            rng["$gte"] = date_from
        if date_to:
            rng["$lte"] = date_to
        query["started_at"] = rng
    return query


async def list_dossiers(
    *,
    user_id: str | None = None,
    procedure: str | None = None,
    experience: str | None = None,
    submitted: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    skip: int = 0,
    limit: int = 20,
) -> dict:
    db = get_db()
    query = _build_query(
        user_id=user_id, procedure=procedure, experience=experience,
        submitted=submitted, date_from=date_from, date_to=date_to,
    )
    total = await db.dossiers.count_documents(query)
    # Danh sách không cần nhật ký sự kiện (chỉ màn chi tiết dùng) → bỏ cho nhẹ payload.
    cursor = (
        db.dossiers.find(query, {"submit_events": 0})
        .sort("started_at", -1)
        .skip(max(skip, 0))
        .limit(max(min(limit, 100), 1))
    )
    docs = await cursor.to_list(length=limit)
    return {"items": [_serialize(d) for d in docs], "total": total}


async def list_for_dashboard(
    *,
    user_ids: list[str],
    date_from: datetime,
    date_to: datetime,
    skip: int = 0,
    limit: int = 15,
    experience: str | None = "autofill",
    submitted: bool | None = None,
    max_limit: int = 100,
    procedures: list[str] | None = None,
) -> dict:
    """Nhật ký hồ sơ cho bảng thống kê: mỗi HỒ SƠ = 1 dòng, KHÔNG PII.

    `max_limit`: trần số dòng một lần lấy — 100 cho phân trang màn hình; file Excel truyền trần riêng.

    Khác `list_dossiers` (trang quản trị, kèm tên công dân): chỉ trả metadata tối thiểu và khoá
    theo TẬP user_id của phạm vi tài khoản đang xem — cùng lối với traces.list_dossier_log.

    Khác chính `list_dossier_log`: bên đó mỗi *lượt* điền/đính kèm là một dòng, nên một hồ sơ
    làm hai bước sẽ đếm thành hai. Ở đây một hồ sơ đúng một dòng, và có thêm mốc NỘP + phiếu
    đánh giá — hai thứ không tồn tại ở tầng trace.

    Lọc theo lúc BẮT ĐẦU, không theo lúc nộp: lọc theo mốc nộp là hồ sơ bỏ dở biến mất khỏi
    nhật ký, mà "bao nhiêu hồ sơ bỏ dở" mới là thứ cần nhìn.

    `submitted=True` lọc riêng hồ sơ ĐÃ HOÀN THÀNH (đã bấm nộp) — đúng tập mà thống kê đang
    đếm từ 15/9/2026, để cán bộ đối chiếu được con số trên KPI với từng dòng hồ sơ.
    """
    unique_ids = list(dict.fromkeys(str(value) for value in user_ids if value))
    if not unique_ids:
        return {"items": [], "total": 0}
    query: dict = {
        "user_id": {"$in": unique_ids},
        "started_at": {"$gte": date_from, "$lt": date_to},
    }
    if experience:
        query["experience"] = experience
    if submitted is True:
        query["submit_clicked_at"] = {"$ne": None}
    elif submitted is False:
        query["submit_clicked_at"] = None
    if procedures:
        query["procedure"] = {"$in": list(procedures)}
    db = get_db()
    total = await db.dossiers.count_documents(query)
    cursor = (
        db.dossiers.find(query, {
            "_id": 1, "user_id": 1, "procedure": 1, "procedure_label": 1,
            "started_at": 1, "submit_clicked_at": 1, "submit_count": 1, "rating": 1,
            "experience": 1,
        })
        .sort("started_at", -1)
        .skip(max(skip, 0))
        .limit(max(min(limit, max_limit), 1))
    )
    items = [
        {
            "dossierId": str(doc["_id"]),
            "userId": str(doc.get("user_id") or ""),
            "procedure": doc.get("procedure"),
            "procedureLabel": doc.get("procedure_label"),
            "startedAt": _iso(doc.get("started_at")),
            "submittedAt": _iso(doc.get("submit_clicked_at")),
            "submitCount": int(doc.get("submit_count") or 0),
            "rating": _serialize_rating(doc.get("rating")),
            # Hai trải nghiệm dùng chung collection này; nhật ký gộp cả hai nên phải nói rõ
            # từng dòng đến từ đâu.
            "experience": doc.get("experience") or "autofill",
        }
        async for doc in cursor
    ]
    return {"items": items, "total": total}


async def search_dossiers(
    *,
    q: str | None = None,
    user_id: str | None = None,
    procedure: str | None = None,
    experience: str | None = None,
    submitted: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    skip: int = 0,
    limit: int = 50,
) -> dict:
    """Danh sách hồ sơ cho web Monitor: như ``list_dossiers`` + tìm chứa chuỗi ``q`` trên mã hồ sơ,
    tên người làm thủ tục, tên đơn vị, tên thủ tục (không phân biệt hoa thường)."""
    import re

    query = _build_query(
        user_id=user_id, procedure=procedure, experience=experience,
        submitted=submitted, date_from=date_from, date_to=date_to,
    )
    text = (q or "").strip()
    if text:
        pattern = {"$regex": re.escape(text), "$options": "i"}
        match_text = {"$or": [
            {field: pattern}
            for field in ("_id", "name", "username", "procedure_label", "procedure")
        ]}
        query = {"$and": [query, match_text]} if query else match_text
    db = get_db()
    total = await db.dossiers.count_documents(query)
    cursor = (
        db.dossiers.find(query, {"submit_events": 0})
        .sort("started_at", -1)
        .skip(max(skip, 0))
        .limit(max(min(limit, 100), 1))
    )
    docs = await cursor.to_list(length=limit)
    return {"items": [_serialize(d) for d in docs], "total": total}


def _serialize_event(e: dict) -> dict:
    out = {**{k: v for k, v in e.items() if k != "at"}, "at": _iso(e.get("at"))}
    if e.get("type") == "rating":
        out["levelLabel"] = level_label(e.get("level"))
    return out


async def get_dossier(dossier_id: str) -> dict | None:
    doc = await get_db().dossiers.find_one({"_id": dossier_id})
    if not doc:
        return None
    # Nhật ký sự kiện chỉ trả ở trang chi tiết, không trả trong danh sách.
    return {**_serialize(doc), "events": [_serialize_event(e) for e in doc.get("events") or [] if isinstance(e, dict)]}


# ── Giữ nhịp mở hồ sơ trên cổng (Auto Fill, hàng chờ tách hồ sơ chứng thực) ──────────────────────────────────────
# Cổng tư pháp đá phiên VNeID (về màn "Chọn phương thức đăng nhập") khi một máy tạo hồ sơ dồn dập. Mỗi cặp (máy, cổng)
# có MỘT bản ghi `portal_pace`; extension xin lượt trước khi mở hồ sơ kế trong hàng chờ, bị đá thì báo về.
#   - Nhịp theo GCRA: hai lần mở cách nhau ít nhất `gap_s`, cho dồn tối đa PACE_BURST lần liền.
#   - Tự dò ngưỡng: PACE_DENSE_STEP lần mở SÁT nhịp liền không bị đá → rút khoảng cách 10%; bị đá → nhân đôi khoảng
#     cách + tạm dừng PACE_PAUSE_MIN phút (dài dần theo số lần bị đá liên tiếp trong một giờ).
# Máy (clientId) do extension tự sinh, không phải tài khoản: nhiều máy chung một tài khoản vẫn giữ nhịp riêng. Nhật ký
# `kicks` ghi số hồ sơ đã mở trong 10 / 60 phút + IP để sau này chỉnh ngưỡng, xét có cần trần chung theo điểm không.
PACE_GAP_START_S = 45.0
PACE_GAP_MIN_S = 15.0
PACE_GAP_MAX_S = 300.0
PACE_BURST = 2
PACE_DENSE_STEP = 10
PACE_SHRINK = 0.9
PACE_PAUSE_MIN = (3, 6, 12)
PACE_STRIKE_RESET = timedelta(hours=1)
# Một lần bị đá có thể tới nhiều báo cáo (tab tải lại, hai đường gửi) → trong khoảng này chỉ tính một lần.
PACE_KICK_DEDUPE = timedelta(seconds=90)
_PACE_OPENS_KEEP = 120
_PACE_KICKS_KEEP = 50


def pace_key(client_id: str, host: str) -> str:
    return f"{client_id}|{host}"


def _pace_gap(doc: dict) -> float:
    try:
        gap = float(doc.get("gap_s") or PACE_GAP_START_S)
    except (TypeError, ValueError):
        gap = PACE_GAP_START_S
    return min(PACE_GAP_MAX_S, max(PACE_GAP_MIN_S, gap))


def _pace_dt(value) -> datetime | None:
    return _utc(value) if isinstance(value, datetime) else None


def _ms(delta: timedelta) -> int:
    return max(0, int(delta.total_seconds() * 1000))


def pace_decide_acquire(doc: dict, now: datetime) -> tuple[dict, dict | None]:
    """Quyết định MỘT lần xin mở hồ sơ. Trả (kết quả cho extension, các trường cần $set — None nếu không cấp lượt)."""
    gap = _pace_gap(doc)
    paused_until = _pace_dt(doc.get("paused_until"))
    if paused_until and paused_until > now:
        return {"ok": False, "waitMs": _ms(paused_until - now), "reason": "paused", "gapS": gap}, None
    tat = _pace_dt(doc.get("tat")) or now
    tau = timedelta(seconds=(PACE_BURST - 1) * gap)
    if tat - now > tau:
        return {"ok": False, "waitMs": _ms(tat - tau - now), "reason": "gap", "gapS": gap}, None

    last_open = _pace_dt(doc.get("last_open_at"))
    dense = int(doc.get("dense") or 0)
    # Chỉ lần mở SÁT nhịp mới là bằng chứng nhịp hiện tại an toàn; máy rảnh mở thưa thì không rút khoảng cách.
    if last_open and now - last_open <= timedelta(seconds=2 * gap):
        dense += 1
    if dense >= PACE_DENSE_STEP:
        gap = max(PACE_GAP_MIN_S, round(gap * PACE_SHRINK, 1))
        dense = 0
    fields = {
        "gap_s": gap,
        "dense": dense,
        "tat": max(tat, now) + timedelta(seconds=gap),
        "last_open_at": now,
        "paused_until": None,
    }
    return {"ok": True, "waitMs": 0, "reason": "", "gapS": gap}, fields


def pace_decide_kick(doc: dict, now: datetime, *, ordinal: int | None = None) -> tuple[dict, dict | None]:
    """Máy vừa bị cổng đá phiên. Trả (kết quả, các trường cần $set kèm `_kick` để ghi nhật ký — None nếu trùng lần trước)."""
    gap = _pace_gap(doc)
    last_kick = _pace_dt(doc.get("last_kick_at"))
    if last_kick and now - last_kick < PACE_KICK_DEDUPE:
        paused_until = _pace_dt(doc.get("paused_until")) or now
        return {"ok": True, "duplicate": True, "waitMs": _ms(paused_until - now), "gapS": gap,
                "strikes": int(doc.get("strikes") or 0)}, None
    strikes = int(doc.get("strikes") or 0) + 1 if last_kick and now - last_kick < PACE_STRIKE_RESET else 1
    new_gap = min(PACE_GAP_MAX_S, gap * 2)
    pause = timedelta(minutes=PACE_PAUSE_MIN[min(strikes, len(PACE_PAUSE_MIN)) - 1])
    paused_until = now + pause
    opens = [t for t in (_pace_dt(x) for x in doc.get("opens") or []) if t]
    kick = {
        "at": now, "gap_before": gap, "gap_after": new_gap, "strikes": strikes,
        "opened_10m": sum(1 for t in opens if now - t <= timedelta(minutes=10)),
        "opened_60m": sum(1 for t in opens if now - t <= timedelta(minutes=60)),
        **({"ordinal": ordinal} if ordinal is not None else {}),
    }
    fields = {
        "gap_s": new_gap,
        "dense": 0,
        "strikes": strikes,
        "last_kick_at": now,
        "paused_until": paused_until,
        # Hết tạm dừng là mở được ngay một hồ sơ, rồi đi theo khoảng cách mới.
        "tat": paused_until,
        "_kick": kick,
    }
    return {"ok": True, "duplicate": False, "waitMs": _ms(pause), "gapS": new_gap, "strikes": strikes}, fields


async def _pace_apply(client_id: str, host: str, decide, meta: dict) -> dict:
    """Đọc — quyết định — ghi có điều kiện theo `v` (hai tab xin cùng lúc không lọt hai lượt). Tranh chấp quá nhiều thì
    cho chạy (thà nhanh một lượt còn hơn làm tắc quầy)."""
    coll = get_db().portal_pace
    key = pace_key(client_id, host)
    for _ in range(4):
        doc = await coll.find_one({"_id": key})
        if doc is None:
            try:
                await coll.insert_one({"_id": key, "v": 0, "client_id": client_id, "host": host,
                                       "gap_s": PACE_GAP_START_S, "created_at": _now()})
            except DuplicateKeyError:
                pass
            continue
        now = _now()
        result, fields = decide(doc, now)
        if fields is None:
            return result
        kick = fields.pop("_kick", None)
        update: dict = {"$set": {**fields, **meta, "updated_at": now}, "$inc": {"v": 1}}
        if kick is not None:
            update["$push"] = {"kicks": {"$each": [{**kick, **meta}], "$slice": -_PACE_KICKS_KEEP}}
        elif result.get("ok"):
            update["$push"] = {"opens": {"$each": [now], "$slice": -_PACE_OPENS_KEEP}}
        res = await coll.update_one({"_id": key, "v": doc.get("v", 0)}, update)
        if getattr(res, "matched_count", 1):
            return result
    return {"ok": True, "waitMs": 0, "reason": "contended", "gapS": PACE_GAP_START_S}


async def pace_acquire(client_id: str, host: str, *, user_id: str = "", ip: str = "") -> dict:
    return await _pace_apply(client_id, host, pace_decide_acquire, {"user_id": user_id, "ip": ip})


async def pace_kicked(client_id: str, host: str, *, user_id: str = "", ip: str = "",
                      ordinal: int | None = None) -> dict:
    return await _pace_apply(client_id, host, lambda doc, now: pace_decide_kick(doc, now, ordinal=ordinal),
                             {"user_id": user_id, "ip": ip})
