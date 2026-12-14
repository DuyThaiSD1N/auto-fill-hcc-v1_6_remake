import { useState } from "react";
import { api, type InfraSummary } from "../api";
import { Badge, Empty, ErrorBox, Meter, Spark, ago, fmtTime, useLoad } from "../ui";

const JOBS: Record<string, string> = {
  ingest: "Quét kho",
  spikes: "Dò lỗi lặp",
  bugs: "Đồng bộ báo lỗi",
  health: "Gọi /healthz",
  stale: "Máy mất liên lạc",
  prune: "Dọn dữ liệu cũ",
};

export function InfraPage() {
  const [hours, setHours] = useState(6);
  const info = useLoad<InfraSummary>(() => api(`/api/infra?hours=${hours}`), [hours], 20_000);
  const d = info.data;
  return (
    <div className="page">
      <div className="head">
        <div>
          <h1 className="head__title">Hạ tầng</h1>
          <p className="muted">
            /healthz của từng máy chủ (SUPPORT_HEALTH_TARGETS) và số liệu CPU / RAM / GPU / container do
            <code> agent/report_metrics.py</code> gửi lên. Ngưỡng vượt hoặc máy im lặng thì mở cảnh báo (và báo Telegram nếu có cấu hình).
          </p>
        </div>
        <div className="seg">
          {[1, 6, 24, 72].map((h) => (
            <button key={h} className={h === hours ? "is-on" : ""} onClick={() => setHours(h)}>{h} giờ</button>
          ))}
        </div>
      </div>
      <ErrorBox error={info.error} />
      {d && (
        <>
          <section className="card">
            <h2>Cảnh báo đang mở ({d.alerts.length})</h2>
            {d.alerts.length === 0 ? (
              <p className="ok-line">Không có cảnh báo.</p>
            ) : (
              <ul className="alerts">
                {d.alerts.map((a) => (
                  <li key={a.id} className={`alert alert--${a.level}`}>
                    <b>{a.level === "critical" ? "Nghiêm trọng" : "Cảnh báo"}</b> {a.message}
                    <span className="muted small"> · {ago(a.at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <h2 className="section">Máy chủ</h2>
          {d.targets.length === 0 && <Empty>Chưa cấu hình SUPPORT_HEALTH_TARGETS (vd <code>asrock=https://…/healthz,laichau=http://…/healthz</code>).</Empty>}
          <div className="grid">
            {d.targets.map((t) => (
              <div key={t.name} className={`card tile ${t.last && !t.last.ok ? "tile--bad" : ""}`}>
                <div className="tile__head">
                  <b>{t.name}</b>
                  {t.last ? <Badge tone={t.last.ok ? "green" : "red"}>{t.last.ok ? `${t.last.ms} ms` : "không trả lời"}</Badge> : <Badge>chưa gọi</Badge>}
                </div>
                <div className="muted small mono">{t.url}</div>
                <Spark values={t.points.map((p) => (p.ok ? p.ms : null))} max={2000} tone={t.last?.ok ? "green" : "red"} />
                <div className="small muted">
                  Sống {t.uptime ?? "—"}% trong {hours} giờ{t.last?.error && <> · <span className="danger">{t.last.error}</span></>}
                </div>
              </div>
            ))}
          </div>

          <h2 className="section">Tải máy</h2>
          {d.hosts.length === 0 && <Empty>Chưa máy nào gửi số liệu. Chạy agent/report_metrics.py trên từng máy (xem README).</Empty>}
          <div className="grid">
            {d.hosts.map((h) => (
              <div key={h.host} className={`card tile ${h.stale ? "tile--bad" : ""}`}>
                <div className="tile__head">
                  <b>{h.host}</b>
                  {h.last.label && <span className="muted small">{h.last.label}</span>}
                  {h.stale ? <Badge tone="red">mất liên lạc</Badge> : <span className="muted small">{ago(h.last.at)}</span>}
                </div>
                <Meter label="CPU" value={h.last.cpu} limit={90} />
                <Meter label="RAM" value={h.last.ram} limit={90} />
                <Meter label="Đĩa" value={h.last.disk} limit={90} />
                {h.last.gpu !== null && h.last.gpu !== undefined && <Meter label="GPU" value={h.last.gpu} limit={97} />}
                {h.last.gpu_mem !== null && h.last.gpu_mem !== undefined && <Meter label="VRAM" value={h.last.gpu_mem} limit={95} />}
                <Spark values={h.points.map((p) => p.cpu)} tone="blue" />
                {h.points.some((p) => p.gpu !== null && p.gpu !== undefined) && <Spark values={h.points.map((p) => p.gpu)} tone="violet" />}
                {h.last.gpus && h.last.gpus.length > 1 && (
                  <div className="small muted">{h.last.gpus.map((g) => `GPU${g.index} ${Math.round(g.util)}% / ${g.mem ?? "—"}%`).join(" · ")}</div>
                )}
                {h.last.containers && h.last.containers.length > 0 && (
                  <ul className="containers">
                    {h.last.containers.map((c) => (
                      <li key={c.name} className={c.state === "running" ? "" : "danger"} title={c.status}>
                        {c.state === "running" ? "●" : "○"} {c.name}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>

          <div className="cols">
            <section className="card">
              <h2>Cảnh báo gần đây</h2>
              <ul className="plain small">
                {d.recentAlerts.map((a) => (
                  <li key={a.id}>
                    <span className="muted">{fmtTime(a.at)}</span> {a.message}{" "}
                    {a.resolved_at ? <Badge tone="green">đã ổn {fmtTime(a.resolved_at)}</Badge> : <Badge tone="red">đang mở</Badge>}
                  </li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h2>Việc nền của web support</h2>
              <table className="table table--compact">
                <tbody>
                  {Object.entries(d.scanner).map(([k, v]) => (
                    <tr key={k}>
                      <td>{JOBS[k] ?? k}</td>
                      <td>{v.ok ? <Badge tone="green">ổn</Badge> : <Badge tone="red">lỗi</Badge>}</td>
                      <td className="muted small">{ago(new Date(v.at * 1000).toISOString())}{v.ms !== undefined && ` · ${v.ms} ms`}</td>
                      <td className="small">{v.error ?? (typeof v.result === "number" ? `${v.result}` : "")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
