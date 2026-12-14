import { useEffect, useMemo, useState } from "react";
import { api, qs, type Me, type SnapshotDetail, type Timeline } from "../api";
import { Badge, BUG_STATUS_LABEL, CATEGORY_TONE, Empty, ErrorBox, fmtTime, href, useLoad, type Route } from "../ui";
import { agentLink } from "./Group";

const TRIGGER: Record<string, string> = {
  step: "Đổi bước",
  fill: "Xong điền",
  attach: "Xong đính kèm",
  submit: "Bấm nộp",
  submitted: "Nộp thành công",
  error: "Lỗi",
  stuck: "Kẹt trang",
  toast: "Thông báo của cổng",
  bug_report: "Cán bộ báo lỗi",
};

function FrameView({ bundleId, n }: { bundleId: string; n: number }) {
  const [html, setHtml] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setHtml(null);
    api<string>(`/api/snapshots/${bundleId}/frames/${n}`)
      .then(setHtml)
      .catch((e: Error) => setError(e.message));
  }, [bundleId, n]);
  if (error) return <ErrorBox error={error} />;
  if (html === null) return <div className="muted">Đang tải DOM…</div>;
  // sandbox rỗng: không chạy script, không gửi form, không điều hướng trang cha.
  return <iframe className="frame" sandbox="" srcDoc={html} title={`frame ${n}`} referrerPolicy="no-referrer" />;
}

function SnapshotView({ bundleId }: { bundleId: string }) {
  const snap = useLoad<SnapshotDetail>(() => api(`/api/snapshots/${bundleId}`), [bundleId]);
  const [tab, setTab] = useState<string>("auto");
  const s = snap.data;
  if (snap.error) return <ErrorBox error={snap.error} />;
  if (!s) return <div className="muted">Đang tải bản chụp…</div>;
  const active = tab === "auto" ? (s.screenshots.length ? "shot" : s.frames.length ? "f0" : "log") : tab;
  return (
    <div className="snap">
      <div className="snap__meta">
        <Badge tone={s.trigger === "error" || s.trigger === "stuck" ? "red" : "blue"}>{TRIGGER[s.trigger] ?? s.trigger}</Badge>
        <span className="mono small">{s.url}</span>
        {s.extVersion && <span className="muted small">extension {s.extVersion}</span>}
        {s.kiosk && <Badge>kiosk</Badge>}
      </div>
      <div className="tabs">
        {s.screenshots.length > 0 && <button className={active === "shot" ? "is-on" : ""} onClick={() => setTab("shot")}>Ảnh màn hình</button>}
        {s.frames.map((f) => (
          <button key={f.n} className={active === `f${f.n}` ? "is-on" : ""} onClick={() => setTab(`f${f.n}`)}>
            DOM {f.n === 0 ? "trang" : `frame ${f.n}`}{f.truncated ? " (bị cắt)" : ""}
          </button>
        ))}
        <button className={active === "log" ? "is-on" : ""} onClick={() => setTab("log")}>Nhật ký ({s.steplog.length})</button>
        <button className={active === "page" ? "is-on" : ""} onClick={() => setTab("page")}>Trạng thái trang</button>
      </div>
      {active === "shot" && (
        <div className="shots">
          {s.screenshots.map((sha) => (
            <img key={sha} src={`/api/blobs/${s.id}/${sha}`} alt="ảnh màn hình" />
          ))}
        </div>
      )}
      {active.startsWith("f") && <FrameView bundleId={s.id} n={Number(active.slice(1))} />}
      {active === "log" && (
        <ol className="steplog">
          {s.steplog.map((st, i) => (
            <li key={i} className={st.level === "error" ? "is-err" : st.src === "toast" ? "is-toast" : ""}>
              <span className="muted small">{st.t ? new Date(st.t).toLocaleTimeString("vi-VN") : ""}</span>{" "}
              <b>{st.src}</b> {st.level && st.level !== "log" ? `[${st.level}]` : ""} {st.detail}
            </li>
          ))}
        </ol>
      )}
      {active === "page" && <pre className="json">{JSON.stringify(s.page, null, 2)}</pre>}
      {!s.screenshots.length && (
        <p className="muted small">
          Bản chụp này chưa có ảnh màn hình (extension chưa gửi tệp <code>screenshot</code>). DOM hiện bên trên dựng lại từ HTML
          đã lưu, CSS nạp từ cổng qua thẻ &lt;base&gt;.
        </p>
      )}
    </div>
  );
}

export function DossierPage({ route, me }: { route: Route; me: Me }) {
  const ids = {
    request_id: route.params.get("request_id"),
    conversation_id: route.params.get("conversation_id"),
    dossier_id: route.params.get("dossier_id"),
  };
  const tl = useLoad<Timeline>(() => api(`/api/timeline${qs(ids)}`), [ids.request_id, ids.conversation_id, ids.dossier_id]);
  const [picked, setPicked] = useState<string | null>(route.params.get("snap"));

  const events = useMemo(() => {
    const d = tl.data;
    if (!d) return [];
    return [
      ...d.incidents.map((i) => ({ at: i.at, type: "incident" as const, i })),
      ...d.snapshots.map((s) => ({ at: s.at, type: "snap" as const, s })),
      ...d.bugReports.map((b) => ({ at: b.created_at, type: "bug" as const, b })),
    ].sort((a, b) => (a.at < b.at ? -1 : 1));
  }, [tl.data]);

  useEffect(() => {
    if (!picked && tl.data?.snapshots.length) {
      const bad = tl.data.snapshots.find((s) => s.trigger === "error" || s.trigger === "stuck" || s.trigger === "bug_report");
      setPicked((bad ?? tl.data.snapshots[tl.data.snapshots.length - 1]).bundle_id);
    }
  }, [tl.data, picked]);

  const label = ids.conversation_id ? `Phiên ${ids.conversation_id}` : ids.request_id ? `Lượt ${ids.request_id}` : `Hồ sơ ${ids.dossier_id}`;
  const firstReq = tl.data?.incidents.find((i) => i.request_id)?.request_id ?? ids.request_id ?? "";
  const agent = agentLink(me, firstReq, `[Support] ${label}: ${tl.data?.incidents.map((i) => i.message).slice(0, 3).join(" | ") ?? ""}`);

  return (
    <div className="page">
      <a className="back" href={href("/")}>← Sự cố</a>
      <div className="head">
        <h1 className="head__title mono">{label}</h1>
        {agent && <a className="btn" href={agent} target="_blank" rel="noreferrer">Gửi Agent tự sửa</a>}
      </div>
      <ErrorBox error={tl.error} />
      {tl.data && events.length === 0 && <Empty>Không có sự cố, bản chụp hay báo lỗi nào gắn với mã này.</Empty>}
      <div className="split">
        <ol className="timeline">
          {events.map((e, k) => {
            if (e.type === "incident") {
              const i = e.i;
              return (
                <li key={`i${k}`} className="tl tl--err">
                  <span className="tl__at">{fmtTime(i.at)}</span>
                  <a href={href(`/nhom/${i.fp}`)}><Badge tone={CATEGORY_TONE[i.category]}>{i.kind}</Badge></a>
                  <span className="msg">{i.message}</span>
                  {i.server && <span className="muted small"> · máy {i.server}</span>}
                  {Array.isArray(i.extra?.notFound) && (
                    <div className="small muted">Ô không thấy: {(i.extra.notFound as string[]).join(", ")}</div>
                  )}
                </li>
              );
            }
            if (e.type === "snap") {
              const s = e.s;
              const bad = s.trigger === "error" || s.trigger === "stuck";
              return (
                <li key={`s${k}`} className={`tl tl--snap ${picked === s.bundle_id ? "is-picked" : ""} ${bad ? "tl--bad" : ""}`}
                    onClick={() => setPicked(s.bundle_id)}>
                  <span className="tl__at">{fmtTime(s.at)}</span>
                  <Badge tone={bad ? "red" : "blue"}>{TRIGGER[s.trigger] ?? s.trigger}</Badge>
                  <span className="mono small">{s.url}</span>
                  {s.screenshot && <span className="muted small"> · có ảnh</span>}
                </li>
              );
            }
            const b = e.b;
            return (
              <li key={`b${k}`} className="tl tl--bug">
                <span className="tl__at">{fmtTime(b.created_at)}</span>
                <a href={href("/bao-loi", { q: b.code })}><Badge tone="amber">Báo lỗi {b.code}</Badge></a>
                <span className="msg">{b.title}</span>
                <span className="muted small"> · {BUG_STATUS_LABEL[b.status] ?? b.status}</span>
              </li>
            );
          })}
        </ol>
        <div className="split__view">{picked ? <SnapshotView bundleId={picked} /> : <Empty>Chưa có bản chụp trang.</Empty>}</div>
      </div>
    </div>
  );
}
