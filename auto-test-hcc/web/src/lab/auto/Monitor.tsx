// Mục Giám sát (agents/monitor.py): dịch vụ agent đo backend trợ lý nhân dân, OCR, LLM, tải máy, GPU, hàng chờ vLLM mỗi 5 phút
// (chế độ demo: mỗi phút). Cảnh báo lặp 2 lần đo mới mở; chưa ai nhận thì chuyển bậc người trực.
import { useCallback, useEffect, useState } from "react";
import Icon from "../../components/Icon";
import { ErrorNotice, PageLoading } from "../../components/Status";
import { formatClock, formatDateTime } from "../../format";
import { onLinkClick } from "../../router";
import { agentApi, type MonitorAlert, type MonitorBrief, type MonitorSample, type MonitorView, type ServiceProbe } from "./api";

const POLL_MS = 30_000;
const BANNER_POLL_MS = 60_000;
const GROUP_LABEL: Record<ServiceProbe["group"], string> = { backend: "Backend", ocr: "OCR", llm: "LLM" };

function ago(iso: string | null): string {
  if (!iso) return "—";
  const min = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  return min < 1 ? "vừa xong" : min < 60 ? `${min} phút trước` : `${Math.floor(min / 60)} giờ ${min % 60} phút trước`;
}

/** Đường nhỏ một chuỗi số theo thời gian; điểm null (máy không trả lời) vẽ thành vạch đỏ ở đáy. Rê chuột xem từng điểm. */
function Spark({ points, unit, max: fixedMax, label }: {
  points: { at: string; value: number | null; bad?: boolean }[]; unit: string; max?: number; label: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 180;
  const H = 36;
  if (points.length < 2) return <span className="faint">chưa đủ số liệu</span>;
  const values = points.map((p) => p.value).filter((v): v is number => v != null);
  const max = fixedMax ?? Math.max(1, ...values) * 1.15;
  const step = W / (points.length - 1);
  const y = (v: number) => H - 3 - (Math.min(v, max) / max) * (H - 6);
  let d = "";
  points.forEach((p, i) => {
    if (p.value == null) return;
    d += `${d && points[i - 1]?.value != null ? "L" : "M"}${(i * step).toFixed(1)},${y(p.value).toFixed(1)}`;
  });
  const h = hover != null ? points[hover] : null;
  return (
    <span className="mon-spark">
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={label}
           onMouseLeave={() => setHover(null)}>
        <line x1="0" x2={W} y1={H - 3} y2={H - 3} className="mon-spark__base" />
        {points.map((p, i) => (p.bad ? <rect key={`b${i}`} x={i * step - 1.5} y={H - 6} width="3" height="6" rx="1" className="mon-spark__bad" /> : null))}
        <path d={d} className="mon-spark__line" />
        {h && h.value != null ? <circle cx={hover! * step} cy={y(h.value)} r="4" className="mon-spark__dot" /> : null}
        {points.map((_, i) => (
          <rect key={i} x={i * step - step / 2} y="0" width={Math.max(step, 4)} height={H} fill="transparent"
                onMouseEnter={() => setHover(i)} />
        ))}
      </svg>
      <span className="mon-spark__tip num" aria-live="polite">
        {h ? `${formatClock(h.at)} · ${h.value == null ? "không trả lời" : `${fmt(h.value)}${unit}`}` : " "}
      </span>
    </span>
  );
}

const fmt = (v: number) => (v >= 100 ? Math.round(v).toString() : v.toFixed(v >= 10 ? 0 : 1));

function StatusText({ s }: { s: ServiceProbe }) {
  if (!s.ok) return <span className="mon-st mon-st--down"><Icon name="alert" size={13} /> Không trả lời</span>;
  if (s.slow) return <span className="mon-st mon-st--warn"><Icon name="clock" size={13} /> Chậm</span>;
  return <span className="mon-st mon-st--ok"><Icon name="check" size={13} /> Bình thường</span>;
}

function AlertRow({ alert, oncall, onAck, busy }: {
  alert: MonitorAlert; oncall: string[]; onAck?: (id: string) => void; busy?: boolean;
}) {
  const down = alert.level === "down";
  return (
    <li className={`mon-alert mon-alert--${alert.closedAt ? "closed" : alert.level}`}>
      <span className="mon-alert__level">
        <Icon name={alert.closedAt ? "check" : "alert"} size={14} />
        {alert.closedAt ? "Đã hết" : down ? "Nghiêm trọng" : "Cảnh báo"}
      </span>
      <div className="mon-alert__body">
        <b>{alert.title}</b>
        {alert.detail ? <span className="faint"> — {alert.detail}</span> : null}
        <div className="mon-alert__meta faint">
          Mở lúc {formatDateTime(alert.openedAt)}{alert.closedAt ? ` · hết lúc ${formatClock(alert.closedAt)}` : ` · ${ago(alert.openedAt)}`}
          {alert.demo ? " · chế độ demo" : ""}
        </div>
      </div>
      <div className="mon-alert__who">
        {alert.ackBy ? (
          <span><Icon name="user" size={13} /> {alert.ackBy} đang xử lý</span>
        ) : alert.closedAt ? null : (
          <>
            <span title={oncall.join(" → ")}>
              Người trực: <b>{alert.who}</b>{oncall.length > 1 ? <span className="faint"> (bậc {alert.step + 1}/{oncall.length})</span> : null}
            </span>
            {onAck ? <button type="button" className="btn btn--sm" disabled={busy} onClick={() => onAck(alert.id)}>Tôi nhận xử lý</button> : null}
          </>
        )}
      </div>
    </li>
  );
}

function servicePoints(history: MonitorSample[], group: string, host: string) {
  return history.map((h) => {
    const s = h.services.find((x) => x.group === group && x.host === host);
    return { at: h.at, value: s && s.ok ? s.ms / 1000 : null, bad: !!s && !s.ok };
  });
}

export default function MonitorPage() {
  const [view, setView] = useState<MonitorView | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  const load = useCallback(() => agentApi.monitor().then((v) => { setView(v); setError(""); })
    .catch((e) => setError(e instanceof Error ? e.message : "Không tải được số liệu giám sát.")), []);
  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [load]);

  async function act(run: () => Promise<unknown>, done: string) {
    setBusy(true);
    try {
      await run();
      setNote(done);
      await load();
    } catch (e) {
      setNote(e instanceof Error ? e.message : "Chưa làm được. Thử lại sau.");
    } finally {
      setBusy(false);
    }
  }

  if (!view) return error ? <ErrorNotice message={error} onRetry={() => void load()} /> : <PageLoading label="Đang tải số liệu giám sát…" />;
  const latest = view.latest;
  const history = view.history;
  const services = latest?.services ?? [];
  const uptime = (group: string, host: string) => {
    const seen = history.map((h) => h.services.find((x) => x.group === group && x.host === host)).filter(Boolean) as ServiceProbe[];
    return seen.length ? Math.round((100 * seen.filter((s) => s.ok).length) / seen.length) : null;
  };
  const span = history.length > 1 ? Math.round((new Date(history[history.length - 1].at).getTime() - new Date(history[0].at).getTime()) / 3600000) : 0;

  return (
    <div className="mon">
      <div className="page-head">
        <h1>Giám sát hạ tầng</h1>
        <span className="page-head__meta">
          {view.running ? `Đo mỗi ${view.intervalS >= 120 ? `${view.intervalS / 60} phút` : `${view.intervalS} giây`}` : "Vòng đo nền đang tắt"}
          {" · "}lần đo cuối {ago(view.lastAt)}
        </span>
        <div className="page-head__actions">
          <div className="seg" role="group" aria-label="Chế độ giám sát"
               title="Chế độ demo: đo mỗi phút, báo ngay lần lỗi đầu, chuyển người trực nhanh gấp 3 (dùng khi trình diễn)">
            <button type="button" aria-pressed={!view.demo} disabled={busy} onClick={() => view.demo && void act(() => agentApi.monitorDemo(false), "Đã về chế độ thường.")}>Thường</button>
            <button type="button" aria-pressed={view.demo} disabled={busy} onClick={() => !view.demo && void act(() => agentApi.monitorDemo(true), "Đã bật chế độ demo: đo mỗi phút.")}>Demo</button>
          </div>
          <button type="button" className="btn btn--sm" disabled={busy}
                  onClick={() => void act(async () => { await agentApi.monitorCheck(); await new Promise((r) => window.setTimeout(r, 4000)); }, "Đã đo lại.")}>
            <Icon name="refresh" size={14} /> Đo ngay
          </button>
        </div>
      </div>

      {note ? <p className="mon-note" role="status">{note}</p> : null}
      {error ? <ErrorNotice message={error} onRetry={() => void load()} /> : null}
      {view.error ? <div className="notice notice--error"><Icon name="alert" size={14} /> Lần đo gần nhất lỗi: {view.error}</div> : null}
      {view.demo ? <div className="mon-demo"><Icon name="gauge" size={14} /> Đang ở chế độ demo: ưu tiên phát hiện sớm, nhớ tắt sau buổi trình diễn.</div> : null}

      <section className="panel">
        <div className="panel__head"><h2>Cảnh báo đang mở</h2><span className="faint">{view.open.length || "không có"}</span></div>
        <div className="panel__body">
          {view.open.length ? (
            <ul className="mon-alerts">
              {view.open.map((a) => <AlertRow key={a.id} alert={a} oncall={view.oncall} busy={busy}
                                              onAck={(id) => void act(() => agentApi.monitorAck(id), "Đã nhận xử lý: dừng chuyển bậc.")} />)}
            </ul>
          ) : <p className="faint">Mọi máy đang bình thường.</p>}
          <p className="mon-foot faint">
            Người trực theo thứ tự: {view.oncall.join(" → ") || "chưa cấu hình"} · chưa ai nhận thì chuyển bậc sau {view.escalateMin} phút ·{" "}
            {view.webhook ? "có gửi tin nhắn cảnh báo" : "chưa cấu hình kênh nhắn tin (MONITOR_WEBHOOK_URL), chỉ hiện trên web"}
          </p>
        </div>
      </section>

      <section className="panel">
        <div className="panel__head"><h2>Dịch vụ</h2><span className="faint">thời gian trả lời {span ? `${span} giờ qua` : "các lần đo gần đây"}</span></div>
        {services.length ? (
          <div className="table-wrap">
            <table className="grid mon-table">
              <thead><tr><th>Máy</th><th>Tình trạng</th><th className="right">Lần cuối</th><th>Thời gian trả lời (giây)</th><th className="right">Trả lời được</th></tr></thead>
              <tbody>
                {services.map((s) => {
                  const up = uptime(s.group, s.host);
                  return (
                    <tr key={`${s.group}|${s.host}`}>
                      <td><span className="cell-main">{GROUP_LABEL[s.group]} · {s.name}</span><span className="cell-sub mono">{s.host}</span></td>
                      <td><StatusText s={s} />{!s.ok && s.detail ? <span className="cell-sub" title={s.detail}>{s.detail}</span> : null}</td>
                      <td className="right num">{s.ok ? `${(s.ms / 1000).toFixed(1)} s` : "—"}</td>
                      <td><Spark points={servicePoints(history, s.group, s.host)} unit=" s" label={`Thời gian trả lời của ${s.name}`} /></td>
                      <td className="right num">{up == null ? "—" : `${up}%`}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : <div className="panel__body faint">Chưa có lần đo nào. Bấm “Đo ngay”.</div>}
      </section>

      <div className="mon-grid">
        <section className="panel">
          <div className="panel__head"><h2>Máy chủ</h2></div>
          <div className="panel__body">
            {latest?.host ? (
              <dl className="mon-metrics">
                <dt>CPU (load 5 phút)</dt>
                <dd><b className="num">{latest.host.load5}</b> <span className="faint">/ {latest.host.cores} nhân</span>
                  <Spark points={history.map((h) => ({ at: h.at, value: h.host?.load5 ?? null }))} unit="" label="Load 5 phút" /></dd>
                <dt>RAM</dt>
                <dd><b className="num">{latest.host.memPct ?? "—"}%</b>
                  <Spark points={history.map((h) => ({ at: h.at, value: h.host?.memPct ?? null }))} unit="%" max={100} label="RAM đã dùng" /></dd>
                <dt>Ổ đĩa</dt>
                <dd><b className="num">{latest.host.diskPct ?? "—"}%</b></dd>
              </dl>
            ) : <p className="faint">Không đo được: backend không chạy cùng máy với dịch vụ agent.</p>}
          </div>
        </section>

        <section className="panel">
          <div className="panel__head"><h2>GPU và hàng chờ LLM</h2></div>
          <div className="panel__body">
            {latest?.gpu.length ? (
              <dl className="mon-metrics">
                {latest.gpu.map((g) => (
                  <div key={g.index} className="mon-metrics__row">
                    <dt>GPU {g.index} <span className="faint">{g.name}</span></dt>
                    <dd><b className="num">{g.util}%</b> <span className="faint">tải · bộ nhớ {g.memPct ?? "—"}% · {g.temp}°C</span>
                      <Spark points={history.map((h) => ({ at: h.at, value: h.gpu.find((x) => x.index === g.index)?.util ?? null }))}
                             unit="%" max={100} label={`Tải GPU ${g.index}`} /></dd>
                  </div>
                ))}
              </dl>
            ) : null}
            {latest?.vllm.length ? (
              <dl className="mon-metrics">
                {latest.vllm.map((v) => (
                  <div key={v.name} className="mon-metrics__row">
                    <dt>{v.name}</dt>
                    <dd><b className="num">{v.waiting ?? 0}</b> <span className="faint">đang chờ · {v.running ?? 0} đang chạy{v.cachePct != null ? ` · KV cache ${v.cachePct}%` : ""}</span>
                      <Spark points={history.map((h) => ({ at: h.at, value: h.vllm.find((x) => x.name === v.name)?.waiting ?? null }))}
                             unit=" yêu cầu" label={`Hàng chờ ${v.name}`} /></dd>
                  </div>
                ))}
              </dl>
            ) : null}
            {!latest?.gpu.length && !latest?.vllm.length ? (
              <p className="faint">Không đọc được GPU (máy agent không có nvidia-smi) và máy LLM không mở /metrics.</p>
            ) : null}
          </div>
        </section>
      </div>

      {view.closed.length ? (
        <section className="panel">
          <div className="panel__head"><h2>Cảnh báo đã hết gần đây</h2></div>
          <div className="panel__body"><ul className="mon-alerts">{view.closed.map((a) => <AlertRow key={a.id} alert={a} oncall={view.oncall} />)}</ul></div>
        </section>
      ) : null}
    </div>
  );
}

/** Băng cảnh báo ở đầu mọi trang khi có cảnh báo mở (ẩn ở chính trang Giám sát). */
export function MonitorBanner({ hidden }: { hidden: boolean }) {
  const [brief, setBrief] = useState<MonitorBrief | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () => agentApi.monitorBrief().then((b) => { if (alive) setBrief(b); }).catch(() => undefined);
    void load();
    const timer = window.setInterval(load, BANNER_POLL_MS);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);
  const open = brief?.open ?? [];
  if (hidden || !open.length) return null;
  const down = open.some((a) => a.level === "down");
  const first = open.find((a) => a.level === "down") ?? open[0];
  return (
    <a className={`mon-banner mon-banner--${down ? "down" : "warn"}`} href="/monitor" onClick={(e) => onLinkClick(e, "/monitor")}>
      <Icon name="alert" size={15} />
      <span><b>{first.title}</b>{open.length > 1 ? ` và ${open.length - 1} cảnh báo khác` : ""}
        {first.ackBy ? ` · ${first.ackBy} đang xử lý` : ` · người trực: ${first.who}`}</span>
      <span className="mon-banner__go">Xem giám sát</span>
    </a>
  );
}
