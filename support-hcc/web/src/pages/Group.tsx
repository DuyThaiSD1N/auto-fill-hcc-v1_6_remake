import { useEffect, useState } from "react";
import { api, type GroupDetail, type Me } from "../api";
import {
  Badge, CATEGORY_TONE, CopyText, ErrorBox, STATUS_LABEL, VERDICT_LABEL, fmtTime, go, href, useLoad,
} from "../ui";

export function agentLink(me: Me, requestId: string, description: string): string | null {
  if (!me.agentWebUrl || !requestId) return null;
  const p = new URLSearchParams({ req: requestId, desc: description.slice(0, 3500) });
  return `${me.agentWebUrl}/agent?${p.toString()}`;
}

export function GroupPage({ fp, me }: { fp: string; me: Me }) {
  const detail = useLoad<GroupDetail>(() => api(`/api/groups/${fp}`), [fp]);
  const [note, setNote] = useState("");
  const [assignee, setAssignee] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const g = detail.data?.group;

  useEffect(() => {
    if (g) {
      setNote(g.note ?? "");
      setAssignee(g.assignee ?? "");
    }
  }, [g?.fp, g?.note, g?.assignee]);

  const save = async (changes: Record<string, unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await api(`/api/groups/${fp}/verdict`, { method: "POST", json: changes });
      detail.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (detail.error) return <ErrorBox error={detail.error} />;
  if (!detail.data || !g) return <div className="page muted">Đang tải…</div>;
  const d = detail.data;
  const firstReq = d.incidents.find((i) => i.request_id)?.request_id ?? "";
  const agentDesc = `[Support] ${g.categoryLabel}: ${g.message}\nGặp ${g.count} lần ở ${d.units.length} đơn vị, thủ tục ${g.procedure_label || g.procedure || "?"}.${g.note ? `\nGhi chú người trực: ${g.note}` : ""}`;
  const agent = agentLink(me, firstReq, agentDesc);

  return (
    <div className="page">
      <a className="back" href={href("/")}>← Sự cố</a>
      <div className="head">
        <div>
          <div className="head__tags">
            <Badge tone={CATEGORY_TONE[g.category]}>{g.categoryLabel}</Badge>
            {g.spike && <Badge tone="red">Lặp ở nhiều đơn vị trong 30 phút</Badge>}
            <Badge tone={g.status === "done" ? "green" : g.status === "doing" ? "amber" : "grey"}>{STATUS_LABEL[g.status]}</Badge>
            {g.code && <code>{g.code}</code>}
          </div>
          <h1 className="head__title">{g.message}</h1>
          <p className="muted">
            {g.count} lần · {d.units.length} đơn vị · {fmtTime(g.first_at)} → {fmtTime(g.last_at)} · loại {g.kind}
          </p>
        </div>
      </div>

      <div className="cols">
        <section className="card">
          <h2>Kết luận</h2>
          <p className="hint">{g.hint}</p>
          {g.knownIssue && (
            <div className="known">
              <b>Lỗi đã biết: {g.knownIssue.title}</b> {g.knownIssue.status === "fixed" && <Badge tone="green">đã sửa</Badge>}
              {g.knownIssue.reply && <p>Câu trả lời: {g.knownIssue.reply}</p>}
            </div>
          )}
          <div className="verdicts">
            {Object.entries(VERDICT_LABEL).map(([k, label]) => (
              <button
                key={k}
                disabled={busy}
                className={`btn ${g.verdict === k ? "btn--on" : ""} ${k === "bug" ? "btn--danger" : ""}`}
                onClick={() => void save({ verdict: k, status: g.status === "open" ? "doing" : g.status })}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="row">
            <label>
              Trạng thái
              <select value={g.status} disabled={busy} onChange={(e) => void save({ status: e.target.value })}>
                {Object.entries(STATUS_LABEL).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
            </label>
            <label>
              Người xử lý
              <input value={assignee} onChange={(e) => setAssignee(e.target.value)} placeholder="Minh / Đạt / Thiết…" />
            </label>
          </div>
          <label className="block">
            Ghi chú
            <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} />
          </label>
          <div className="row">
            <button className="btn btn--primary" disabled={busy} onClick={() => void save({ note, assignee })}>
              Lưu ghi chú
            </button>
            <a className="btn" href={href("/loi-da-biet", { fromFp: fp, match: d.suggestedMatch, title: g.message.slice(0, 120),
              category: g.category, procedure: d.procedures.length === 1 ? d.procedures[0].key : null })}>
              Lưu thành lỗi đã biết
            </a>
            {agent && (
              <a className="btn" href={agent} target="_blank" rel="noreferrer" title="Mở web Agent tự sửa, điền sẵn mã lượt + mô tả">
                Gửi Agent tự sửa
              </a>
            )}
          </div>
          {g.by_user && <p className="muted small">Kết luận gần nhất: {g.by_user} · {fmtTime(g.verdict_at)}</p>}
          <ErrorBox error={error} />
        </section>

        <section className="card">
          <h2>Nơi gặp</h2>
          <table className="table table--compact">
            <tbody>
              {d.units.map((u) => (
                <tr key={u.name ?? "-"}>
                  <td>{u.name || "—"}</td>
                  <td className="num">{u.n}</td>
                  <td className="muted nowrap">{fmtTime(u.last_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {d.procedures.length > 1 && (
            <>
              <h3>Thủ tục</h3>
              <ul className="plain">
                {d.procedures.map((p) => (
                  <li key={p.key ?? "-"}>{p.label || p.key || "—"} <span className="muted">({p.n})</span></li>
                ))}
              </ul>
            </>
          )}
        </section>
      </div>

      <section className="card">
        <h2>Các lần gặp ({d.incidents.length}{g.count > d.incidents.length ? ` / ${g.count}` : ""})</h2>
        <table className="table table--click">
          <thead>
            <tr>
              <th>Lúc</th>
              <th>Đơn vị</th>
              <th>Thủ tục</th>
              <th>Bước / máy</th>
              <th>Câu lỗi</th>
              <th>Mã lượt / phiên</th>
            </tr>
          </thead>
          <tbody>
            {d.incidents.map((i) => {
              const target = i.conversation_id
                ? { conversation_id: i.conversation_id }
                : i.request_id ? { request_id: i.request_id } : i.dossier_id ? { dossier_id: i.dossier_id } : null;
              return (
                <tr key={i.id} onClick={() => target && go("/ho-so", target)}>
                  <td className="nowrap">{fmtTime(i.at)}</td>
                  <td>{i.unit_name || "—"}</td>
                  <td className="muted">{i.procedure_label || i.procedure || "—"}</td>
                  <td className="muted">{[i.stage, i.server].filter(Boolean).join(" · ") || "—"}</td>
                  <td className="msg">{i.message}</td>
                  <td className="mono small" onClick={(e) => e.stopPropagation()}>
                    {i.request_id && <span>{i.request_id} <CopyText text={i.request_id} /></span>}
                    {i.conversation_id && <span className="muted"> {i.conversation_id.slice(0, 12)}…</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
    </div>
  );
}
