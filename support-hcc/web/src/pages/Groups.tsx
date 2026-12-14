import { useState } from "react";
import { api, qs, type Alert, type GroupList } from "../api";
import {
  Badge, CATEGORY_TONE, Empty, ErrorBox, STATUS_LABEL, VERDICT_LABEL, ago, go, href, sinceIso, useLoad, type Route,
} from "../ui";

const RANGES = [
  ["1h", "1 giờ"],
  ["6h", "6 giờ"],
  ["24h", "24 giờ"],
  ["3d", "3 ngày"],
  ["7d", "7 ngày"],
] as const;

export function GroupsPage({ route }: { route: Route }) {
  const p = route.params;
  const range = p.get("range") || "24h";
  const category = p.get("category") || "";
  const status = p.get("status") ?? "open";
  const verdict = p.get("verdict") || "";
  const [q, setQ] = useState(p.get("q") || "");

  const set = (k: string, v: string | null) => {
    const next: Record<string, string | null> = { range, category, status, verdict, q: p.get("q") };
    next[k] = v;
    go("/", next);
  };

  const list = useLoad<GroupList>(
    () => api(`/api/groups${qs({ since: sinceIso(range), category, status, verdict, q: p.get("q") })}`),
    [range, category, status, verdict, p.get("q")],
    30_000,
  );
  const alerts = useLoad<Alert[]>(
    () => api<{ alerts: Alert[] }>("/api/infra?hours=1").then((d) => d.alerts),
    [],
    30_000,
  );
  const d = list.data;
  const rate = d && d.groups ? Math.round((100 * d.autoHandled) / d.groups) : null;

  return (
    <div className="page">
      {alerts.data && alerts.data.length > 0 && (
        <a className="alert-strip" href={href("/ha-tang")}>
          <b>{alerts.data.length} cảnh báo đang mở</b>
          <span>{alerts.data.slice(0, 3).map((a) => a.message).join(" · ")}</span>
        </a>
      )}

      <div className="kpis">
        <div className="kpi">
          <span className="kpi__n">{d?.incidents ?? "—"}</span>
          <span className="kpi__l">sự cố trong {RANGES.find((r) => r[0] === range)?.[1]}</span>
        </div>
        <div className="kpi">
          <span className="kpi__n">{d?.groups ?? "—"}</span>
          <span className="kpi__l">nhóm lỗi (gom theo dấu vân tay)</span>
        </div>
        <div className="kpi">
          <span className="kpi__n">{rate === null ? "—" : `${rate}%`}</span>
          <span className="kpi__l">nhóm đã có hướng xử lý (lỗi đã biết / không phải lỗi / đã kết luận)</span>
        </div>
        <div className="kpi">
          <span className="kpi__n">{d?.items.filter((g) => g.spike).length ?? "—"}</span>
          <span className="kpi__l">nhóm lặp ở nhiều đơn vị cùng lúc</span>
        </div>
      </div>

      <div className="toolbar">
        <div className="seg">
          {RANGES.map(([k, label]) => (
            <button key={k} className={k === range ? "is-on" : ""} onClick={() => set("range", k)}>
              {label}
            </button>
          ))}
        </div>
        <div className="seg">
          {[["open", "Chưa xong"], ["doing", "Đang xử lý"], ["done", "Xong"], ["", "Tất cả"]].map(([k, label]) => (
            <button key={k} className={k === status ? "is-on" : ""} onClick={() => set("status", k)}>
              {label}
            </button>
          ))}
        </div>
        <select value={verdict} onChange={(e) => set("verdict", e.target.value)}>
          <option value="">Mọi kết luận</option>
          <option value="none">Chưa kết luận</option>
          {Object.entries(VERDICT_LABEL).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </select>
        <form
          className="search"
          onSubmit={(e) => {
            e.preventDefault();
            set("q", q.trim() || null);
          }}
        >
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Câu lỗi, đơn vị, thủ tục, mã req_… / phiên" />
        </form>
      </div>

      {d && d.categories.length > 0 && (
        <div className="chips">
          <button className={!category ? "chip is-on" : "chip"} onClick={() => set("category", null)}>
            Tất cả nhóm
          </button>
          {d.categories.map((c) => (
            <button
              key={c.key}
              className={`chip chip--${CATEGORY_TONE[c.key] ?? "grey"} ${c.key === category ? "is-on" : ""}`}
              onClick={() => set("category", c.key === category ? null : c.key)}
            >
              {c.label} <b>{c.groups}</b>
              <small>/{c.n}</small>
            </button>
          ))}
        </div>
      )}

      <ErrorBox error={list.error} />
      {d && d.items.length === 0 && <Empty>Không có sự cố nào trong khoảng này.</Empty>}
      {d && d.items.length > 0 && (
        <table className="table table--click">
          <thead>
            <tr>
              <th className="num">Lần</th>
              <th className="num">Đơn vị</th>
              <th>Nhóm</th>
              <th>Câu lỗi</th>
              <th>Thủ tục</th>
              <th>Gần nhất</th>
              <th>Xử lý</th>
            </tr>
          </thead>
          <tbody>
            {d.items.map((g) => (
              <tr key={g.fp} onClick={() => go(`/nhom/${g.fp}`)}>
                <td className="num"><b>{g.count}</b></td>
                <td className="num">{g.units}</td>
                <td>
                  <Badge tone={CATEGORY_TONE[g.category]}>{g.categoryLabel}</Badge>
                  {g.spike && <Badge tone="red" title="Cùng lỗi ở nhiều đơn vị trong 30 phút">nhiều nơi</Badge>}
                </td>
                <td className="msg">
                  <span>{g.message}</span>
                  {g.servers && <small className="muted"> · máy {g.servers}</small>}
                </td>
                <td className="muted">{g.procedures && g.procedures > 1 ? `${g.procedures} thủ tục` : g.procedure_label || g.procedure || "—"}</td>
                <td className="muted nowrap" title={g.last_at}>{ago(g.last_at)}</td>
                <td>
                  {g.knownIssue && <Badge tone="green" title={g.knownIssue.reply}>Đã biết: {g.knownIssue.title}</Badge>}
                  {g.verdict && <Badge tone="blue">{VERDICT_LABEL[g.verdict]}</Badge>}
                  {g.status !== "open" && <Badge tone={g.status === "done" ? "green" : "amber"}>{STATUS_LABEL[g.status]}</Badge>}
                  {!g.knownIssue && !g.verdict && g.isBug === "no" && <Badge tone="grey">tự trả lời được</Badge>}
                  {g.assignee && <small className="muted"> {g.assignee}</small>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
