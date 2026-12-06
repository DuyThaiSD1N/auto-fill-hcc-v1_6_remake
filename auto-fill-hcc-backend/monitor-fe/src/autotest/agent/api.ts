// API của dịch vụ agent (auto-test-hcc/agents/server.py), đi qua nginx ở /agent-api/.
import { useEffect, useState } from "react";
import { ApiError, monitorSession as agentSession } from "../../api";
import { apiBlob, apiRequest as request } from "../../api";
import type { Batch, DocFile, DocSource, LabRun, RunOcr } from "./engine";

export interface Opinion {
  role: string;
  label: string;
  cause?: string;
  confidence?: number;
  summary?: string;
  evidence?: string[];
  proposal?: string;
  codeRefs?: string[];
  fields?: string[];
  stance?: "agree" | "partly" | "disagree";
  rebuttal?: string;
  error?: string;
}

export interface Check {
  field: string;
  op: string;
  expected: string;
  why?: string;
}

export interface Plan {
  summary: string;
  files: string[];
  steps: string[];
  test: string;
}

export interface Decision {
  decision: "skip_ocr" | "fix_code" | "report_only";
  cause: string;
  reason: string;
  dissent?: string;
  plan?: Plan;
  acceptance?: Check[];
  risk?: string;
  /** Câu giải thích cho tester không biết code (trọng tài viết, không thuật ngữ, không tên file). */
  plain?: string;
  /** Thủ tục có thanh tra: vì sao xử lý ở lượt điền đầu hay ở thanh tra. */
  balance?: string;
}

/** Lớp thanh tra (điền đợt 2) của thủ tục: soát lại sau lượt điền đầu rồi ghi lại vài ô. */
export interface ThanhTraInfo {
  has: boolean;
  kind?: string | null;
  dir?: string | null;
  /** done / failed = lượt gốc có chạy thanh tra; null = lượt gốc không chạy. */
  ran?: string | null;
  reason?: string | null;
  patched?: number;
  outcomes?: Record<string, number>;
}

/** Kết quả thanh tra của một lần chạy lại. */
export interface SecondPassBrief {
  status: string;
  reason?: string | null;
  ms?: number;
  outcomes?: Record<string, number>;
  patched?: string[];
}

export interface Evaluation {
  rows: { check: Check; cells: { value: string | null; ok: boolean }[] }[];
  passed: number;
  total: number;
  allPass: boolean;
}

export interface RunBrief {
  n: number;
  status: "ok" | "partial" | "error";
  ms?: number;
  requestId?: string;
  error?: string;
  ocrFresh?: boolean | null;
  secondPass?: SecondPassBrief;
}

export interface Regression {
  field: string;
  before: string[];
  after: string[];
}

export interface FullTests {
  ok: boolean;
  new: string[];
  fixed: string[];
  broken: boolean;
  before: Counts;
  after: Counts;
}

export interface ExtensionTests {
  ok: boolean;
  new: string[];
  total: number;
  failed: number;
  failedBefore: number;
}

export interface Counts {
  failed: number;
  passed: number;
  skipped: number;
  errors: number;
}

export interface Round {
  n: number;
  opinions: Opinion[];
  reviews: Opinion[];
  debate: { skipped: boolean; reason?: string } | null;
  decision: Decision | null;
  /** Các kế hoạch trước mà người dùng yêu cầu trọng tài lập lại. */
  planHistory?: Decision[];
  /** Người dùng duyệt kế hoạch sửa (mỗi lần lập lại một mục); decision handoff = tester gửi feedback cho dev, claim = dev chọn
   * lúc nhận feedback. */
  planReviews?: (Omit<ApprovalResult, "decision"> & { decision: Verdict | "handoff"; revision: number; claim?: boolean })[];
  precheck?: Evaluation;
  fix: { summary: string; plain?: string; files?: string[]; patch?: string; repairs?: number; notes?: string } | null;
  tests: { pipeline?: { ok: boolean; skipped?: boolean; summary: string; files?: string[] }; full?: FullTests; extension?: ExtensionTests;
    regression?: RegressionTests } | null;
  approval?: ApprovalResult | null;
  deploy: { ok: boolean; step?: string | null; ps?: string; health?: string } | null;
  retest: { runs: RunBrief[]; total: number; phase?: string; evaluation?: Evaluation; regressions?: Regression[]; ocrFresh?: number } | null;
  /** kept: hết vòng mà chưa đạt, code của vòng này được để lại trong thư mục làm việc cho người xem. */
  result: { ok: boolean; reason?: string; kept?: boolean } | null;
}

/** approve: build + chạy kiểm; retry: hoàn tác, vòng sau làm lại theo góp ý; reject: hoàn tác và kết thúc. */
export type Verdict = "approve" | "retry" | "reject";

export interface ApprovalResult {
  decision: Verdict;
  note?: string;
  by?: string;
  at?: string;
  timeout?: boolean;
}

/** Bản sửa đã qua test, đang chờ người duyệt trước khi build Docker và nạp extension. */
/** Trọng tài đã lập kế hoạch sửa, đang chờ người dùng xác nhận trước khi agent sửa code. */
export interface PendingPlan {
  round: number;
  revision: number;
  since: string;
  canRevise: boolean;
  timeoutMin: number;
  /** Ca do tester tạo: quá giờ thì tự chuyển cho dev thay vì dừng. */
  tester?: boolean;
}

/** Hai vai của Agent tự sửa (06/12/2026). Tester: tạo ca, đọc kế hoạch rồi gửi feedback cho dev. Dev: mọi quyền của tester, nhận
 * feedback, cho agent sửa code, duyệt bản sửa. */
export type AgentRole = "dev" | "tester";

export interface AgentMe {
  username?: string;
  name?: string | null;
  role: AgentRole;
  /** Máy chạy dịch vụ có chia vai không (AUTOTEST_DEVS / AUTOTEST_TESTERS); không chia thì ai cũng là dev. */
  split: boolean;
  /** Số ca tester đã gửi, chưa dev nào nhận. */
  inbox: number;
}

/** Tester gửi feedback cho dev ở khung duyệt kế hoạch; ca nhả luồng, chờ dev nhận. */
export interface Handoff {
  round: number;
  revision: number;
  note: string;
  by: string;
  at: string;
  /** Quá giờ tester chưa gửi nên ca tự chuyển cho dev. */
  auto?: boolean;
  canRevise: boolean;
  claim: { decision: Verdict; note?: string; by: string; at: string } | null;
}

export interface PendingApproval {
  round: number;
  since: string;
  files: string[];
  canRetry: boolean;
  timeoutMin: number;
}

export interface FileRecord {
  path: string;
  created: boolean;
}

export interface RequestInfo {
  requestId: string;
  procedure: string;
  label: string;
  status?: string;
  createdAt?: string;
  fieldsCount?: number;
  account: { username: string; name?: string; xa?: string | null; tinh?: string | null };
  files: { name: string; size?: number }[];
  missingFiles: string[];
  pipeline?: string | null;
  experience?: string;
  needsApplicant?: boolean;
  /** mongo: còn trên production; archive: production đã xoá, lấy từ kho lưu trữ. */
  source?: "mongo" | "archive";
  /** autofill: lượt điền; attach: lượt đính kèm (chấm kế hoạch giấy nào vào dòng nào). */
  kind?: "autofill" | "attach";
  /** Lượt đính kèm: cài đặt Tách giấy tờ lúc đó, số dòng đính kèm extension đọc trên cổng. */
  splitDocuments?: boolean | null;
  portalRows?: number | null;
  /** Lượt điền: các lượt đính kèm cùng hồ sơ. */
  attachRuns?: { requestId: string; createdAt?: string }[];
  /** Lượt điền của thủ tục có thanh tra; null với lượt đính kèm. */
  thanhTra?: ThanhTraInfo | null;
}

/** Bộ ca hồi quy (auto-test-hcc/regression/cases) phát lại trên bản sửa, so với trước khi sửa. */
export interface RegressionTests {
  ok: boolean;
  new: string[];
  errors: Record<string, string>;
  fixed: string[];
  total: number;
  passed: number;
  broken: boolean;
}

/** Một repo thật bị sửa: nhánh agent/<mã ca> dựng trên tag release, link mở PR. */
export interface PushResult {
  component: string;
  branch: string;
  ref?: string;
  base: string;
  remote: string;
  files: string[];
  commit?: string;
  compare?: string | null;
  drift?: string[];
  error?: string;
}

export interface Job {
  id: string;
  requestId: string;
  description: string;
  createdAt: string;
  createdBy: string;
  createdByRole?: AgentRole;
  settings: { runs: number; maxRounds: number; reproduce: boolean; replayAccount: string; mode?: RunMode; target?: FixTarget; kind?: "autofill" | "attach" };
  approval?: PendingApproval | null;
  planApproval?: PendingPlan | null;
  handoff?: Handoff | null;
  /** handoff: tester đã gửi feedback, ca không chạy gì, chờ dev nhận. */
  status: "queued" | "running" | "done" | "failed" | "stopped" | "handoff";
  stage: string;
  outcome: Outcome | null;
  error: string | null;
  /** Luồng chạy song song đã nhận ca (0 = luồng 1); chưa có khi còn xếp hàng. */
  slot?: number | null;
  /** Thứ tự trong hàng đợi khi đủ ca chạy cùng lúc (1 = chạy kế tiếp). */
  queuePos?: number;
  warnings: string[];
  case: Partial<RequestInfo>;
  reproduce: { runs: RunBrief[]; total: number; ocrFresh?: number; faithful?: boolean; coverage?: { original: number; matched: number }; table?: { field: string; original: string; runs: (string | null)[]; stable: boolean; dot1?: (string | null)[]; originalDot1?: string | null }[] } | null;
  rounds: Round[];
  /** unverified: code của vòng chưa đạt, để lại cho người xem (Cần người xem), chưa build lên Docker. */
  fix: {
    files: FileRecord[]; patch: string; summary?: string; reverted: boolean; reverting?: boolean; revertedFiles?: string[]; keptFiles?: string[];
    unverified?: boolean; round?: number;
    /** Server: bản sửa đạt đã commit lên nhánh riêng của ca trên GitHub. */
    git?: { branch: string; commit: string; base: string; remote: string; drift: string[] };
    pushes?: PushResult[];
    superseded?: boolean;
  } | null;
  /** Khu làm việc: tag release đang chạy production của từng repo mà ca này sửa trên đó. */
  workspace?: Record<string, { ref: string; commit: string; url: string; base: string }>;
  regression?: { saved: boolean; path?: string; catchesOldBug?: boolean; reason?: string };
  report: { outcome: Outcome; headline: string; reason: string; finishedAt: string; plain?: string } | null;
  cost: { usd: number; calls: number };
  events: { t: string; level: string; who: string | null; text: string }[];
}

/** Chỉ còn chạy lại qua backend: bỏ Chromium / cổng thật ngày 18/11/2026. Job cũ có thể còn "portal". */
export type RunMode = "portal" | "api";

/** Sửa cho Auto Fill (extension Auto Fill) hay trợ lý hồ sơ (kênh handfree của backend). */
export type FixTarget = "autofill" | "troly";

export type Outcome = "fixed" | "skipped_ocr" | "report_only" | "not_reproduced" | "need_human" | "not_approved";

export interface JobSummary {
  id: string;
  requestId: string;
  label?: string;
  description: string;
  status: Job["status"];
  stage: string;
  outcome: Outcome | null;
  createdAt: string;
  createdBy?: string;
  createdByRole?: AgentRole;
  handoff?: { by: string; at: string; auto?: boolean; claimedBy?: string | null } | null;
  rounds: number;
  cost: { usd: number; calls: number };
  slot?: number | null;
  queuePos?: number;
}

export interface NewJob {
  requestId: string;
  description: string;
  /** Bỏ trống (web không gửi): dịch vụ tự dựng tài khoản test cùng xã, tỉnh với tài khoản đã điền req. */
  replayUsername?: string;
  replayPassword?: string;
  runs: number;
  maxRounds: number;
  reproduce: boolean;
  applicant?: { applicantFullname: string; applicantIdentityNumber: string; applicantBirthday: string };
  mode: RunMode;
  target: FixTarget;
}

interface Phase {
  phase: string;
  runs: (RunBrief & { startedAt?: string; response?: Record<string, unknown> })[];
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const agentApi = {
  health: () => request<{ ok: boolean; claude: boolean; busy: string | null; queued: number; server?: boolean; git?: boolean; slots?: number; running?: string[] }>("/agent-api/health"),
  lookup: (id: string) => request<RequestInfo>(`/agent-api/requests/${encodeURIComponent(id)}`),
  list: () => request<{ items: JobSummary[]; busy: string | null; slots?: number; running?: string[]; waiting?: number }>("/agent-api/jobs"),
  get: (id: string) => request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}`),
  runs: (id: string) => request<{ phases: Phase[] }>(`/agent-api/jobs/${encodeURIComponent(id)}/runs`),
  create: (body: NewJob) => request<Job>("/agent-api/jobs", json(body)),
  stop: (id: string) => request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/stop`, { method: "POST" }),
  revert: (id: string) => request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/revert`, { method: "POST" }),
  ready: (id: string) => request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/ready`, { method: "POST" }),
  /** decision handoff = tester gửi feedback (note) cho dev. */
  plan: (id: string, body: { round: number; revision: number; decision: Verdict | "handoff"; note: string }) =>
    request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/plan`, json(body)),
  approve: (id: string, body: { round: number; decision: Verdict; note: string }) =>
    request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/approval`, json(body)),
  /** Dev nhận feedback tester gửi: approve = cho agent sửa theo kế hoạch, retry = trọng tài lập lại, reject = đóng ca. */
  claim: (id: string, body: { decision: Verdict; note: string }) =>
    request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/claim`, json(body)),
};

// Gắn với access token: đăng xuất rồi đăng nhập tài khoản khác trên cùng trang (web một trang, không tải lại) thì phải hỏi lại,
// không được dùng vai của tài khoản trước (lỗi gặp 06/12/2026: đăng nhập tester vẫn hiện Dev).
let meCache: { token: string | null; value: Promise<AgentMe> } | null = null;

/** Hỏi vai bằng fetch riêng, KHÔNG qua request(): thanh bên hỏi mỗi 30 giây ở mọi trang, mà 401 của request() là đăng xuất
 * khỏi web. Dịch vụ agent kiểm token với backend khác (cấu hình lệch) thì chỉ là không thấy vai, không được đá người dùng ra. */
async function fetchMe(): Promise<AgentMe> {
  const headers = new Headers({ Accept: "application/json" });
  if (agentSession.access) headers.set("Authorization", `Bearer ${agentSession.access}`);
  const response = await fetch("/agent-api/me", { headers });
  // Dịch vụ bản cũ chưa có /agent-api/me → dev, như trước khi chia vai.
  if (response.status === 404) return { role: "dev", split: false, inbox: 0 };
  if (!response.ok) throw new ApiError(response.status, `Không lấy được vai (HTTP ${response.status}).`);
  return (await response.json()) as AgentMe;
}

/** Vai của tài khoản đang đăng nhập (lưu tạm theo phiên đăng nhập; fresh = hỏi lại). */
export function agentMe(fresh = false): Promise<AgentMe> {
  const token = agentSession.access;
  if (!meCache || fresh || meCache.token !== token) {
    const loading = fetchMe().catch((reason: unknown): AgentMe => {
      if (meCache?.value === loading) meCache = null;
      throw reason;
    });
    meCache = { token, value: loading };
  }
  return meCache.value;
}

/** Vai + số feedback chờ nhận; pollMs > 0 thì tải lại định kỳ (thanh bên trái hiện số feedback mới). */
export function useAgentMe(enabled = true, pollMs = 0): AgentMe | null {
  const [me, setMe] = useState<AgentMe | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const load = (fresh: boolean) => agentMe(fresh).then((value) => { if (alive) setMe(value); }).catch(() => undefined);
    void load(false);
    const timer = pollMs > 0 ? window.setInterval(() => void load(true), pollMs) : 0;
    return () => {
      alive = false;
      if (timer) window.clearInterval(timer);
    };
  }, [enabled, pollMs]);
  return me;
}

/** Tệp gốc của ca + OCR từng lần chạy cho tab "Tệp & OCR". Lỗi thì quên để lần sau thử lại. */
export function jobDocs(jobId: string): DocSource {
  const base = `/agent-api/jobs/${encodeURIComponent(jobId)}`;
  const cache = new Map<string, Promise<unknown>>();
  function once<T>(key: string, make: () => Promise<T>): Promise<T> {
    let hit = cache.get(key) as Promise<T> | undefined;
    if (!hit) {
      hit = make();
      hit.catch(() => cache.delete(key));
      cache.set(key, hit);
    }
    return hit;
  }
  return {
    files: () => once("files", () => request<{ files: DocFile[] }>(`${base}/files`).then((d) => d.files)),
    blob: (index) => once(`blob:${index}`, () => apiBlob(`${base}/files/${index}`)),
    ocr: (phase, n) => once(`ocr:${phase}:${n}`, () => request<RunOcr>(`${base}/runs/${encodeURIComponent(phase)}/${n}/ocr`)),
  };
}

/** Ảnh cần Bearer token nên không gắn thẳng vào <img src>. */
/** nginx trả 502/504 khi dịch vụ trên máy host chưa bật. */
export function serviceDown(reason: unknown): boolean {
  return reason instanceof ApiError && (reason.status === 502 || reason.status === 504);
}

export function errorText(reason: unknown): string {
  if (serviceDown(reason)) return "Dịch vụ agent chưa chạy. Máy local: python auto-test-hcc/agents/server.py · server: sudo systemctl start autotest-agent";
  return reason instanceof Error ? reason.message : String(reason);
}

function phaseName(phase: string): string {
  if (phase === "original") return "Lượt gốc (req)";
  if (phase === "reproduce") return "Trước khi sửa";
  const round = /^round(\d+)$/.exec(phase);
  return round ? `Sau sửa, vòng ${round[1]}` : phase;
}

/** Đổi kết quả chạy lại sang Batch để dùng lại nguyên màn Results của web Kiểm thử. */
export function toBatch(job: Job, phases: Phase[]): Batch {
  const files = (job.case.files ?? []).map((f) => f.name);
  const attach = job.settings.kind === "attach";
  const runs: LabRun[] = phases.flatMap((phase, set) => phase.runs.map((r) => ({
    set,
    run: r.n - 1,
    status: "done" as const,
    startedAt: r.startedAt,
    // Lượt đính kèm: kết quả nằm ở bước đính kèm để tab Mô phỏng đính kèm dựng bảng thành phần hồ sơ.
    [attach ? "attach" : "fill"]: { status: r.status, ms: r.ms ?? 0, requestId: r.requestId, response: r.response, error: r.error },
  })));
  return {
    version: 1,
    id: `${job.id}:${phases.map((p) => `${p.phase}-${p.runs.length}`).join(",")}`,
    procedure: job.case.procedure ?? "",
    label: job.case.label ?? job.requestId,
    account: job.settings.replayAccount,
    createdAt: job.createdAt,
    settings: { fill: !attach, attach, split: false, variant: "" },
    sets: phases.map((p) => ({ name: phaseName(p.phase), files, phase: p.phase })),
    runs,
  };
}
