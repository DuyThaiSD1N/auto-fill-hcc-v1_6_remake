import { useState } from "react";
import { api, qs, type BugReport } from "../api";
import { BUG_STATUS_LABEL, Badge, CATEGORY_TONE, Empty, ErrorBox, ago, fmtTime, go, href, useLoad, type Route } from "../ui";

interface ListResponse {
  items: BugReport[];
  enabled: boolean;
  lastSync: string | null;
  scanner?: { ok: boolean; error?: string } | null;
}

function ReplyForm({ bug, onDone }: { bug: BugReport; onDone: () => void }) {
  const [status, setStatus] = useState(bug.replyStatus || "doing");
  const [note, setNote] = useState(bug.note || bug.suggestion || "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const send = async () => {
    setBusy(true);
    setError(null);
    try {
      await api(`/api/bug-reports/${bug.id}/reply`, { method: "POST", json: { status, note } });
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="reply">
      <textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Câu trả lời cho cán bộ xã" />
      <div className="row">
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          {Object.entries(BUG_STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <button className="btn btn--primary" disabled={busy} onClick={() => void send()}>Gửi trả lời</button>
        <span className="muted small">Cán bộ thấy trạng thái + câu này trên web thống kê.</span>
      </div>
      <ErrorBox error={error} />
    </div>
  );
}

export function BugReportsPage({ route }: { route: Route }) {
  const status = route.params.get("status") ?? "new";
  const q = route.params.get("q") ?? "";
  const [text, setText] = useState(q);
  const [open, setOpen] = useState<string | null>(null);
  const [syncMsg, setSyncMsg] = useState<string | null>(null);
  const list = useLoad<ListResponse>(() => api(`/api/bug-reports${qs({ status, q })}`), [status, q], 60_000);

  const sync = async () => {
    setSyncMsg("Đang đồng bộ…");
    try {
      const r = await api<{ fetched: number; autoReplied: number }>("/api/bug-reports/sync", { method: "POST" });
      setSyncMsg(`Đã lấy ${r.fetched} báo lỗi, tự trả lời ${r.autoReplied}.`);
      list.reload();
    } catch (e) {
      setSyncMsg((e as Error).message);
    }
  };

  const d = list.data;
  return (
    <div className="page">
      <div className="head">
        <div>
          <h1 className="head__title">Báo lỗi từ xã</h1>
          <p className="muted">
            Lấy từ web thống kê. Mỗi báo lỗi được phân loại và gợi ý câu trả lời theo lỗi đã biết.
            {d?.lastSync && <> Đồng bộ lần cuối {ago(d.lastSync)}.</>}
          </p>
        </div>
        {d?.enabled && <button className="btn" onClick={() => void sync()}>Đồng bộ ngay</button>}
      </div>
      {d && !d.enabled && (
        <div className="error">Chưa cấu hình đồng bộ: đặt SUPPORT_BE_URL, SUPPORT_BE_USER, SUPPORT_BE_PASSWORD (tài khoản admin backend).</div>
      )}
      {d?.scanner && !d.scanner.ok && <div className="error">Lần đồng bộ nền gần nhất lỗi: {d.scanner.error}</div>}
      {syncMsg && <p className="muted">{syncMsg}</p>}
      <div className="toolbar">
        <div className="seg">
          {[["new", "Chưa xử lý"], ["doing", "Đang xử lý"], ["done", "Đã sửa"], ["ocr", "OCR"], ["notbug", "Không phải lỗi"], ["", "Tất cả"]].map(([k, v]) => (
            <button key={k} className={k === status ? "is-on" : ""} onClick={() => go("/bao-loi", { status: k, q })}>{v}</button>
          ))}
        </div>
        <form className="search" onSubmit={(e) => { e.preventDefault(); go("/bao-loi", { status, q: text.trim() }); }}>
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Mã lỗi, nội dung, đơn vị, thủ tục" />
        </form>
      </div>
      <ErrorBox error={list.error} />
      {d && d.items.length === 0 && <Empty>Không có báo lỗi.</Empty>}
      <div className="bugs">
        {d?.items.map((b) => (
          <article key={b.id} className="card bug">
            <header className="bug__head" onClick={() => setOpen(open === b.id ? null : b.id)}>
              <b className="mono">{b.code}</b>
              <Badge tone={b.status === "new" ? "red" : b.status === "done" ? "green" : "amber"}>{BUG_STATUS_LABEL[b.status] ?? b.status}</Badge>
              {b.category && <Badge tone={CATEGORY_TONE[b.category]}>{b.categoryLabel}</Badge>}
              {b.known_issue_id && <Badge tone="green">khớp lỗi đã biết</Badge>}
              <span className="bug__title">{b.title}</span>
              <span className="muted small nowrap">{b.unit_name} · {fmtTime(b.created_at)}</span>
            </header>
            {open === b.id && (
              <div className="bug__body">
                {b.text && <p className="pre">{b.text}</p>}
                <p className="muted small">
                  {b.procedure_label || "Không gắn hồ sơ"}{b.reporter_name && ` · người gửi ${b.reporter_name}`}{b.province && ` · ${b.province}`}
                  {b.dossier_id && <> · <a href={href("/ho-so", b.experience === "handfree" ? { conversation_id: b.dossier_id } : { dossier_id: b.dossier_id })}>xem hồ sơ</a></>}
                </p>
                {b.image_count > 0 && (
                  <div className="thumbs">
                    {Array.from({ length: b.image_count }, (_, i) => (
                      <a key={i} href={`/api/bug-reports/${b.id}/images/${i}`} target="_blank" rel="noreferrer">
                        <img src={`/api/bug-reports/${b.id}/images/${i}`} alt={`ảnh ${i + 1}`} loading="lazy" />
                      </a>
                    ))}
                  </div>
                )}
                {b.replied_at && <p className="small">Đã trả lời {fmtTime(b.replied_at)} ({b.replied_by}): {b.note}</p>}
                <ReplyForm bug={b} onDone={() => list.reload()} />
              </div>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
