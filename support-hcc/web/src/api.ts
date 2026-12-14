export interface Me {
  id: number;
  username: string;
  name?: string | null;
  role: "admin" | "staff";
  bugSync: boolean;
  healthTargets: number;
  vault: boolean;
  agentWebUrl: string;
}

export interface CategoryMeta {
  key: string;
  label: string;
  isBug: "yes" | "no" | "infra" | "unknown";
  hint: string;
}

export interface KnownRef {
  id: number;
  title: string;
  status: "open" | "fixed";
  reply: string;
}

export interface Group {
  fp: string;
  count: number;
  units?: number;
  first_at: string;
  last_at: string;
  kind: string;
  code?: string | null;
  category: string;
  categoryLabel: string;
  isBug: CategoryMeta["isBug"];
  hint: string;
  message: string;
  procedure?: string | null;
  procedure_label?: string | null;
  procedures?: number;
  servers?: string | null;
  experience?: string | null;
  verdict?: string | null;
  status: "open" | "doing" | "done";
  assignee?: string | null;
  note?: string | null;
  known_issue_id?: number | null;
  by_user?: string | null;
  verdict_at?: string | null;
  spike: boolean;
  knownIssue: KnownRef | null;
}

export interface GroupList {
  items: Group[];
  categories: { key: string; label: string; groups: number; n: number }[];
  incidents: number;
  groups: number;
  autoHandled: number;
}

export interface Incident {
  id: string;
  fp: string;
  at: string;
  source: string;
  kind: string;
  stage?: string | null;
  code?: string | null;
  message: string;
  category: string;
  procedure?: string | null;
  procedure_label?: string | null;
  unit_name?: string | null;
  username?: string | null;
  request_id?: string | null;
  conversation_id?: string | null;
  dossier_id?: string | null;
  experience?: string | null;
  server?: string | null;
  bundle_id?: string | null;
  extra: Record<string, unknown>;
}

export interface GroupDetail {
  group: Group;
  incidents: Incident[];
  units: { name: string | null; n: number; last_at: string }[];
  procedures: { key: string | null; label: string | null; n: number }[];
  suggestedMatch: string;
}

export interface SnapshotRow {
  bundle_id: string;
  at: string;
  trigger: string;
  conversation_id?: string | null;
  procedure?: string | null;
  unit_name?: string | null;
  url?: string | null;
  frames: number;
  screenshot?: string | null;
  bug_report_id?: string | null;
}

export interface BugReport {
  id: string;
  code: string;
  title: string;
  text: string;
  status: string;
  unit_name?: string | null;
  province?: string | null;
  reporter_name?: string | null;
  procedure_label?: string | null;
  dossier_id?: string | null;
  experience?: string | null;
  created_at: string;
  note?: string | null;
  image_count: number;
  category?: string | null;
  categoryLabel?: string;
  known_issue_id?: number | null;
  suggestion?: string | null;
  replyStatus?: string;
  replied_at?: string | null;
  replied_by?: string | null;
}

export interface Timeline {
  incidents: Incident[];
  snapshots: SnapshotRow[];
  bugReports: BugReport[];
  bundles: { id: string; type: string; request_id?: string; conversation_id?: string; created_at: string }[];
}

export interface SnapshotDetail {
  id: string;
  createdAt: string;
  procedure?: string;
  conversationId?: string;
  unit?: string;
  trigger: string;
  url?: string;
  page: Record<string, unknown>;
  extVersion?: string;
  kiosk?: boolean;
  frames: { n: number; url?: string; truncated?: boolean; sha256: string; size?: number }[];
  screenshots: string[];
  steplog: { t?: number; src?: string; level?: string; detail?: string; frame?: number }[];
}

export interface KnownIssue {
  id: number;
  title: string;
  match: string;
  procedure?: string | null;
  category?: string | null;
  reply: string;
  status: "open" | "fixed";
  auto_reply: number;
  created_by?: string;
  updated_at?: string;
}

export interface Alert {
  id: number;
  key: string;
  level: "critical" | "warning";
  message: string;
  at: string;
  resolved_at?: string | null;
}

export interface InfraSummary {
  targets: {
    name: string;
    url: string;
    uptime: number | null;
    last: { at: string; ok: number; ms: number; error?: string | null } | null;
    points: { at: string; ok: number; ms: number }[];
  }[];
  hosts: {
    host: string;
    stale: boolean;
    last: {
      at: string;
      cpu?: number | null;
      ram?: number | null;
      disk?: number | null;
      gpu?: number | null;
      gpu_mem?: number | null;
      load1?: number | null;
      label?: string;
      gpus?: { index: number; name: string; util: number; mem: number | null; temp?: number }[];
      containers?: { name: string; state: string; status?: string }[];
    };
    points: { at: string; cpu?: number | null; ram?: number | null; gpu?: number | null; gpu_mem?: number | null }[];
  }[];
  alerts: Alert[];
  recentAlerts: Alert[];
  scanner: Record<string, { ok: boolean; at: number; ms?: number; error?: string; result?: unknown }>;
}

export interface UserRow {
  id: number;
  username: string;
  name?: string | null;
  role: "admin" | "staff";
  active: number;
  created_at: string;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

export async function api<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const { json, ...rest } = init ?? {};
  const res = await fetch(path, {
    credentials: "same-origin",
    ...rest,
    headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...(rest.headers ?? {}) },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  if (res.status === 401 && !path.endsWith("/login")) onUnauthorized();
  if (!res.ok) {
    let msg = `Lỗi ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") msg = body.detail;
      else if (Array.isArray(body.detail)) msg = body.detail.map((d: { msg?: string }) => d.msg).join("; ");
    } catch {
      /* không phải JSON */
    }
    throw new ApiError(res.status, msg);
  }
  const ctype = res.headers.get("content-type") ?? "";
  return (ctype.includes("json") ? await res.json() : await res.text()) as T;
}

export function qs(params: Record<string, string | number | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}
