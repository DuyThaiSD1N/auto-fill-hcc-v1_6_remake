import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

// ── định tuyến theo hash: #/duong-dan?khoa=gia-tri ───────────────────────────
export interface Route {
  path: string;
  params: URLSearchParams;
}

function parse(): Route {
  const raw = window.location.hash.replace(/^#/, "") || "/";
  const [path, query = ""] = raw.split("?");
  return { path: path || "/", params: new URLSearchParams(query) };
}

export function useRoute(): Route {
  const [route, setRoute] = useState(parse);
  useEffect(() => {
    const on = () => setRoute(parse());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

export function href(path: string, params?: Record<string, string | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params ?? {})) if (v) p.set(k, v);
  const s = p.toString();
  return `#${path}${s ? `?${s}` : ""}`;
}

export function go(path: string, params?: Record<string, string | null | undefined>) {
  window.location.hash = href(path, params).slice(1);
}

// ── tải dữ liệu ──────────────────────────────────────────────────────────────
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[], refreshMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const reload = useCallback(() => {
    setLoading(true);
    fnRef
      .current()
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    reload();
    if (!refreshMs) return;
    const t = window.setInterval(() => {
      if (document.visibilityState === "visible") reload();
    }, refreshMs);
    return () => window.clearInterval(t);
  }, [reload, refreshMs]);
  return { data, error, loading, reload, setData };
}

// ── định dạng ────────────────────────────────────────────────────────────────
const VN = "Asia/Ho_Chi_Minh";

export function fmtTime(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("vi-VN", { timeZone: VN, hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
}

export function ago(iso?: string | null): string {
  if (!iso) return "—";
  const ms = Date.now() - new Date(iso).getTime();
  if (Number.isNaN(ms)) return iso;
  const m = Math.round(ms / 60000);
  if (m < 1) return "vừa xong";
  if (m < 60) return `${m} phút trước`;
  const h = Math.round(m / 60);
  if (h < 48) return `${h} giờ trước`;
  return `${Math.round(h / 24)} ngày trước`;
}

export function pct(v?: number | null): string {
  return v === null || v === undefined ? "—" : `${Math.round(v)}%`;
}

export function sinceIso(range: string): string | null {
  const h = { "1h": 1, "6h": 6, "24h": 24, "3d": 72, "7d": 168 }[range];
  return h ? new Date(Date.now() - h * 3600_000).toISOString() : null;
}

// ── thành phần nhỏ ───────────────────────────────────────────────────────────
export const CATEGORY_TONE: Record<string, string> = {
  infra: "violet",
  network: "grey",
  session: "grey",
  quota: "grey",
  ocr: "amber",
  user: "grey",
  portal: "red",
  fill: "red",
  attach: "red",
  stuck: "red",
  extension: "red",
  pipeline: "red",
  unknown: "blue",
};

export const VERDICT_LABEL: Record<string, string> = {
  bug: "Lỗi thật",
  notbug: "Không phải lỗi",
  ocr: "Giấy tờ / OCR",
  infra: "Hạ tầng",
  portal: "Cổng đổi",
};

export const STATUS_LABEL: Record<string, string> = { open: "Chưa xử lý", doing: "Đang xử lý", done: "Xong" };

export const BUG_STATUS_LABEL: Record<string, string> = {
  new: "Chưa xử lý",
  doing: "Đang xử lý",
  done: "Đã sửa",
  ocr: "Lỗi OCR",
  notbug: "Không phải lỗi",
};

export function Badge({ tone = "grey", children, title }: { tone?: string; children: ReactNode; title?: string }) {
  return (
    <span className={`badge badge--${tone}`} title={title}>
      {children}
    </span>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function ErrorBox({ error }: { error: string | null }) {
  return error ? <div className="error">{error}</div> : null;
}

export function Spark({ values, max = 100, tone = "blue", height = 28 }: {
  values: (number | null | undefined)[];
  max?: number;
  tone?: string;
  height?: number;
}) {
  const pts = values.map((v, i) => [i, v ?? 0] as const);
  if (pts.length < 2) return <svg className="spark" height={height} />;
  const w = 160;
  const top = Math.max(max, ...pts.map((p) => p[1]));
  const d = pts
    .map(([i, v], k) => `${k ? "L" : "M"}${((i / (pts.length - 1)) * w).toFixed(1)},${(height - (v / top) * (height - 2) - 1).toFixed(1)}`)
    .join(" ");
  return (
    <svg className={`spark spark--${tone}`} viewBox={`0 0 ${w} ${height}`} height={height} preserveAspectRatio="none">
      <path d={d} />
    </svg>
  );
}

export function Meter({ label, value, limit }: { label: string; value?: number | null; limit: number }) {
  const v = value ?? null;
  const tone = v === null ? "grey" : v >= limit ? "red" : v >= limit * 0.8 ? "amber" : "green";
  return (
    <div className="meter">
      <span className="meter__label">{label}</span>
      <span className="meter__bar">
        <span className={`meter__fill meter__fill--${tone}`} style={{ width: `${Math.min(v ?? 0, 100)}%` }} />
      </span>
      <span className="meter__value">{pct(v)}</span>
    </div>
  );
}

export function CopyText({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="link-btn"
      title="Chép"
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => {
          setDone(true);
          window.setTimeout(() => setDone(false), 1200);
        });
      }}
    >
      {done ? "đã chép" : "chép"}
    </button>
  );
}
