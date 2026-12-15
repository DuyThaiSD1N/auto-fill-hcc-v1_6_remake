// API của dịch vụ agent (auto-test-hcc/agents/server.py), đi qua nginx ở /agent-api/.
import { useEffect, useState } from "react";
import { ApiError } from "../../api";
import { labSession as agentSession, request, requestBlob, requestFresh } from "../api";
import type { Batch, DocFile, DocSource, LabRun, RunOcr } from "../engine";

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
  /** fix_extension (09/12/2026): backend đúng, extension điền / đính sai; không chấm được nên không có acceptance. */
  decision: "skip_ocr" | "fix_code" | "fix_extension" | "report_only";
  cause: string;
  reason: string;
  dissent?: string;
  plan?: Plan;
  acceptance?: Check[];
  risk?: string;
  /** Câu giải thích cho tester không biết code (trọng tài viết, không thuật ngữ, không tên file). */
  plain?: string;
  /** Từ 10/12/2026 trọng tài tách lời giải thích thành từng ý: lỗi gì / vì sao lỗi / xử lý thế nào và vì sao. Ca cũ chỉ có plain. */
  plainError?: string;
  plainCause?: string;
  plainFix?: string;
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
  /** Thời gian chờ backend của lần này (trace_steps.timing), cho lỗi chậm. */
  timing?: RunTiming;
  secondPass?: SecondPassBrief;
  screenshot?: string;
  portalWrites?: number;
  /** Cổng thật: từng bước bot làm trong lần chạy này (browser.PortalBot.step), kèm ảnh chụp cổng ở bước đó. */
  steps?: RunStep[];
}

export interface RunTiming {
  waitMs: number | null;
  groupsMs?: Record<string, number>;
  stepsMs?: { step: string; ms: number }[];
  llmCalls?: number;
  llmMs?: number;
}

/** Ô ảo của tiêu chí thời gian (scoring.TIME_FIELD): số giây người dùng chờ backend. */
export const TIME_FIELD = "thoi_gian_cho_giay";

export interface RunStep {
  /** Số thứ tự bước, đếm từ 1; ảnh ở run<n>_step<k>.png. */
  k: number;
  /** Mili giây tính từ lúc bắt đầu lần chạy. */
  ms: number;
  label: string;
  detail?: string;
  level?: "info" | "warn" | "error";
  url?: string;
  panel?: { status?: string; class?: string; details?: string[] } | null;
  shot?: string | null;
}

export interface FormGap {
  field: string;
  be: string;
  notFound: number;
  empty: number;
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
  fix: { summary: string; plain?: string; plainWhy?: string; files?: string[]; patch?: string; repairs?: number; notes?: string } | null;
  tests: { pipeline?: { ok: boolean; skipped?: boolean; summary: string; files?: string[] }; full?: FullTests; extension?: ExtensionTests;
    regression?: RegressionTests } | null;
  approval?: ApprovalResult | null;
  /** Cổng thật: người xem nhật ký từng bước kết luận đạt / chưa đạt thay cho máy chấm. */
  resultReview?: ApprovalResult | null;
  deploy: { ok: boolean; step?: string | null; ps?: string; health?: string } | null;
  retest: { runs: RunBrief[]; total: number; phase?: string; evaluation?: Evaluation; regressions?: Regression[]; ocrFresh?: number; formGaps?: FormGap[] } | null;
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
  /** Ca đang chờ người bấm (dịch vụ bản cũ không có). */
  waiting?: WaitingJob[];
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
  files?: string[];
  canRetry: boolean;
  timeoutMin: number;
  /** fix_extension: bản sửa extension. result: chạy kiểm trên cổng thật xong, người xem từng bước kết luận đạt / chưa đạt. */
  kind?: "fix_code" | "fix_extension" | "result";
  /** result: lượt chạy kiểm (round<n>) có nhật ký từng bước. */
  phase?: string;
  /** result: điều máy so được, chỉ để gợi ý. */
  hint?: { passed?: number | null; total?: number | null; allPass?: boolean | null; regressions?: string[] };
  /** result: vòng cuối thì "Chưa đạt" kết thúc ca, để lại code cho người xem. */
  lastRound?: boolean;
}

/** retry: chạy lại bước vừa lỗi; continue: đi tiếp (sau tạm dừng, hoặc bỏ qua lỗi như trước khi có nút). */
export type HoldAction = "retry" | "continue";

/** Ca đang được giữ (09/12/2026): bước gọi ra ngoài lỗi, thường do mất mạng (error), hoặc người dùng bấm Tạm dừng (pause).
 * Tiến trình chạy ca vẫn sống: code đang sửa, backend thử và kết quả đã có giữ nguyên, chờ bấm một nút. */
export interface Hold {
  id: string;
  kind: "error" | "pause";
  /** error: tên bước lỗi; pause: chỗ dừng, vd "trước bước Sửa code". */
  step: string;
  stage?: string;
  error?: string | null;
  options: { action: HoldAction; label: string }[];
  since: string;
  timeoutMin: number;
  /** Hết giờ không ai bấm thì tự chọn lựa chọn này; null = ca kết thúc vì lỗi đó (như trước khi có nút). */
  onTimeout: HoldAction | null;
  /** Người bấm Tạm dừng. */
  by?: string | null;
}

export interface FileRecord {
  path: string;
  created: boolean;
}

export interface RequestInfo {
  /** Có sau bước thu chứng cứ: thời gian người dùng chờ backend ở lượt gốc, ngưỡng chậm. */
  timing?: { waitMs: number | null; slow: boolean; thresholdS: number };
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
  /** Cài đặt "Lấy người nộp theo tờ khai" của lượt gốc ("owner_as_submitter" = bật). */
  submitterMode?: string | null;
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
  settings: {
    runs: number; maxRounds: number; reproduce: boolean; replayAccount: string; mode?: RunMode; target?: FixTarget;
    kind?: "autofill" | "attach"; replayOverrides?: ReplayOverrides; runner?: string | null; runnerMachine?: string | null;
  };
  /** Cổng thật: bot đang chờ người làm một việc trên cửa sổ bot (đăng nhập VNeID, bấm hộ tới tờ khai). */
  human: { message: string; button: string; since: string } | null;
  approval?: PendingApproval | null;
  planApproval?: PendingPlan | null;
  handoff?: Handoff | null;
  /** Ca đang giữ chờ bấm Chạy lại / Tiếp tục (status vẫn là running). */
  hold?: Hold | null;
  /** Đã bấm Tạm dừng, ca dừng khi xong bước đang chạy. */
  pauseRequest?: { by: string; at: string } | null;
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
  /** Ca sửa tiếp trong một hội thoại (14/12/2026): code cộng dồn bản sửa đạt của các ca trước. null = ca đầu. */
  thread?: ThreadInfo | null;
  /** Các ca cùng hội thoại, cũ trước (gồm cả ca này); [] = ca lẻ. */
  threadJobs?: ThreadJob[];
  /** Ca đã sửa tiếp ngay sau ca này (khi đó chỉ sửa tiếp được ở ca đó). */
  threadNext?: string | null;
  case: Partial<RequestInfo>;
  reproduce: { runs: RunBrief[]; total: number; ocrFresh?: number; formGaps?: FormGap[]; faithful?: boolean; coverage?: { original: number; matched: number }; table?: { field: string; original: string; runs: (string | null)[]; stable: boolean; dot1?: (string | null)[]; originalDot1?: string | null; beRuns?: (string | null)[] }[] } | null;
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
  report: { outcome: Outcome; headline: string; reason: string; finishedAt: string; plain?: string; plainError?: string;
    plainCause?: string; plainFix?: string; fixPlain?: string; fixWhy?: string } | null;
  cost: { usd: number; calls: number };
  events: { t: string; level: string; who: string | null; text: string }[];
  /** Mốc vào từng bước (cả lúc ca bắt đầu / chạy tiếp). Ca tạo trước 09/12/2026 không có. */
  stageLog?: { stage: string; at: string }[];
  /** Trung vị thời gian bước đang chạy ở các ca cũ; null = bước chờ người bấm hoặc chưa đủ mẫu. */
  stageEstimate?: { medianS: number; samples: number } | null;
}

/** Ca đang đứng chờ người bấm: duyệt kế hoạch, duyệt bản sửa, hoặc bước lỗi chờ chạy lại. */
export interface WaitingJob {
  id: string;
  requestId: string;
  label?: string | null;
  kind: "plan" | "approve" | "hold";
  since?: string | null;
  /** Hạn chót của khung chờ (quá giờ thì ca tự dừng / tự chọn); dịch vụ bản cũ không gửi. */
  deadline?: string | null;
}

/** Một mục kiểm tra trước khi tạo ca (server.preflight): bad = tạo ca sẽ bị chặn, warn = vẫn tạo được. */
export interface PreflightCheck {
  key: string;
  label: string;
  status: "ok" | "warn" | "bad";
  detail: string;
}

export interface Preflight {
  ok: boolean;
  checks: PreflightCheck[];
  checkedAt: string;
}

/** Một máy của hệ thống trợ lý nhân dân dịch vụ agent vừa gọi thử (backend /healthz, OCR một ảnh nhỏ, LLM một câu ngắn). */
export interface ServiceProbe {
  group: "backend" | "ocr" | "llm";
  name: string;
  host: string;
  ok: boolean;
  ms: number;
  /** Phiên bản backend, tên model LLM, hoặc lỗi khi không trả lời. */
  detail: string;
  slow: boolean;
}

/** Tình trạng hệ thống trợ lý nhân dân (server.server_status): ô trò chuyện hỏi "server có lag không". */
export interface ServerStatus {
  ok: boolean;
  /** Máy trả lời quá ngưỡng: backend 2 giây, OCR 15 giây, LLM 10 giây. */
  slow: string[];
  services: ServiceProbe[];
  /** Nhóm chưa khai địa chỉ trong .env backend ("OCR", "LLM"). */
  missing: string[];
  tookMs: number;
  checkedAt: string;
}

/** Mục Giám sát (agents/monitor.py): một lần đo + cảnh báo + người trực. */
export interface MonitorSample {
  at: string;
  services: ServiceProbe[];
  host: { load1: number; load5: number; cores: number; memPct: number | null; diskPct: number | null } | null;
  gpu: { index: number; name: string; util: number; memPct: number | null; temp: number }[];
  vllm: { name: string; running: number | null; waiting: number | null; cachePct: number | null }[];
}

export interface MonitorAlert {
  id: string;
  key: string;
  group: string;
  level: "down" | "warn";
  title: string;
  detail: string;
  openedAt: string;
  lastAt: string;
  closedAt: string | null;
  ackBy: string | null;
  ackAt: string | null;
  /** Bậc người trực hiện tại (0 = người đầu danh sách). */
  step: number;
  who: string;
  demo: boolean;
}

export interface MonitorBrief {
  demo: boolean;
  open: MonitorAlert[];
  lastAt: string | null;
  running: boolean;
}

export interface MonitorView extends MonitorBrief {
  intervalS: number;
  latest: MonitorSample | null;
  history: MonitorSample[];
  closed: MonitorAlert[];
  oncall: string[];
  escalateMin: number;
  webhook: boolean;
  error: string;
}

export type JobList = { items: JobSummary[]; busy: string | null; slots?: number; running?: string[]; waiting?: number };

/** api = chỉ gọi backend thử; portal = bot chạy cùng extension trên cổng thật, theo dõi từng bước (bật lại 14/12/2026). */
export type RunMode = "portal" | "api";

/** Sửa cho Auto Fill (extension Auto Fill) hay trợ lý hồ sơ (kênh handfree của backend). */
export type FixTarget = "autofill" | "troly";

export type Outcome =
  | "fixed" | "fixed_extension" | "skipped_ocr" | "report_only" | "not_reproduced" | "need_human" | "not_approved";

/** Bật / tắt cài đặt khi chạy lại so với lượt gốc; khoá vắng = giữ như lượt gốc. */
export type OverrideState = "keep" | "on" | "off";
export interface ReplayOverrides {
  submitterMode?: OverrideState;
  splitDocuments?: OverrideState;
  /** Khoá options khác của lượt gốc: null = bỏ khoá. */
  options?: Record<string, boolean | number | string | null>;
}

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
  hold?: Hold["kind"] | null;
  /** Mã ca đầu hội thoại; null = ca đầu / ca lẻ. */
  thread?: string | null;
}

export interface ThreadNote {
  id: string;
  requestId: string;
  description: string;
  outcome: Outcome | null;
  fixed: boolean;
  summary: string;
  files: string[];
}

export interface ThreadInfo {
  id: string;
  prev: string;
  index: number;
  base: string[];
  notes: ThreadNote[];
}

export interface ThreadJob {
  id: string;
  requestId: string;
  label?: string | null;
  description: string;
  status: Job["status"];
  outcome: Outcome | null;
  createdAt: string;
  fixed: boolean;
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
  replayOverrides?: ReplayOverrides;
  /** Cổng thật: Chromium chạy trên máy người dùng qua trình chạy bot. Không gửi = trên máy chạy dịch vụ. */
  runnerId?: string;
}

/** Một máy chạy Chromium của bot (runner/bot_runner.py). token chỉ có khi vừa tạo. */
export interface RunnerInfo {
  id: string;
  createdBy: string;
  createdAt: string | null;
  expiresAt: string | null;
  connected: boolean;
  machine?: string | null;
  chromium?: string | null;
  connectedAt?: string | null;
  lastSeen?: string | null;
  token?: string;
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
  health: () => request<{ ok: boolean; claude: boolean; busy: string | null; queued: number; server?: boolean; vnc?: boolean; git?: boolean; slots?: number; running?: string[]; runners?: number }>("/agent-api/health"),
  /** Đặt cookie vé (HttpOnly) cho /vnc/ rồi trả đường dẫn noVNC. */
  vncTicket: () => request<{ url: string }>("/agent-api/vnc-ticket", { method: "POST" }),
  lookup: (id: string) => request<RequestInfo>(`/agent-api/requests/${encodeURIComponent(id)}`),
  list: () => request<JobList>("/agent-api/jobs"),
  get: (id: string) => request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}`),
  /** Thăm dò kèm ETag: null = không đổi từ lần trước (304). */
  listPoll: (etag: string | null) => requestFresh<JobList>("/agent-api/jobs", etag),
  poll: (id: string, etag: string | null) => requestFresh<Job>(`/agent-api/jobs/${encodeURIComponent(id)}`, etag),
  /** Kiểm tra máy chạy dịch vụ + req trước khi tạo ca. */
  preflight: (requestId: string) => request<Preflight>(`/agent-api/preflight?requestId=${encodeURIComponent(requestId)}`),
  serverStatus: () => request<ServerStatus>("/agent-api/server-status"),
  monitor: () => request<MonitorView>("/agent-api/monitor"),
  monitorBrief: () => request<MonitorBrief>("/agent-api/monitor?brief=1"),
  monitorDemo: (on: boolean) => request<MonitorView>("/agent-api/monitor/demo", json({ on })),
  monitorCheck: () => request<{ ok: boolean }>("/agent-api/monitor/check", { method: "POST" }),
  monitorAck: (id: string) => request<MonitorView>(`/agent-api/monitor/alerts/${encodeURIComponent(id)}/ack`, { method: "POST" }),
  runs: (id: string) => request<{ phases: Phase[] }>(`/agent-api/jobs/${encodeURIComponent(id)}/runs`),
  create: (body: NewJob) => request<Job>("/agent-api/jobs", json(body)),
  stop: (id: string) => request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/stop`, { method: "POST" }),
  /** Tạm dừng: ca dừng ở chỗ an toàn kế tiếp, giữ nguyên mọi thứ, chờ Tiếp tục. */
  pause: (id: string) => request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/pause`, { method: "POST" }),
  /** Bấm một lựa chọn của lần giữ ca đang hiện (holdId); không holdId + continue = huỷ lệnh tạm dừng khi ca chưa kịp dừng. */
  resume: (id: string, body: { holdId?: string; action: HoldAction }) =>
    request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/resume`, json(body)),
  revert: (id: string) => request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/revert`, { method: "POST" }),
  /** Sửa tiếp req khác trong hội thoại của ca này: ca mới giữ cài đặt, code cộng dồn bản sửa đạt của các ca trước. */
  next: (id: string, body: { requestId: string; description: string }) =>
    request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/next`, json(body)),
  /** Patch gộp bản sửa đạt của cả hội thoại tới ca này, so với bản release. */
  threadPatch: async (id: string) => (await requestBlob(`/agent-api/jobs/${encodeURIComponent(id)}/thread-patch`)).text(),
  ready: (id: string) => request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/ready`, { method: "POST" }),
  /** Theo dõi trên Chrome: cấp (lại) mã cho bản clone trợ lý; cấp lại thì mã cũ hết hiệu lực. */
  watchCode: (id: string) => request<{ code: string; createdAt: string }>(`/agent-api/jobs/${encodeURIComponent(id)}/watch`, { method: "POST" }),
  watch: (id: string) => request<WatchView>(`/agent-api/jobs/${encodeURIComponent(id)}/watch`),
  /** decision handoff = tester gửi feedback (note) cho dev. */
  plan: (id: string, body: { round: number; revision: number; decision: Verdict | "handoff"; note: string }) =>
    request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/plan`, json(body)),
  approve: (id: string, body: { round: number; decision: Verdict; note: string }) =>
    request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/approval`, json(body)),
  /** Dev nhận feedback tester gửi: approve = cho agent sửa theo kế hoạch, retry = trọng tài lập lại, reject = đóng ca. */
  claim: (id: string, body: { decision: Verdict; note: string }) =>
    request<Job>(`/agent-api/jobs/${encodeURIComponent(id)}/claim`, json(body)),
  createRunner: () => request<RunnerInfo>("/agent-api/runners", { method: "POST" }),
  runner: (id: string) => request<RunnerInfo>(`/agent-api/runners/${encodeURIComponent(id)}`),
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

/** Tab đang hiện trên màn hình. Thăm dò ca / danh sách tạm nghỉ khi tab ẩn (mở nhiều tab là nhân số lần hỏi dịch vụ); hiện lại thì
 * trang tự tải ngay. Hỏi vai + ca chờ người (thanh bên) vẫn chạy khi ẩn vì nó báo trình duyệt. */
export function usePageVisible(): boolean {
  const [visible, setVisible] = useState(() => typeof document === "undefined" || document.visibilityState !== "hidden");
  useEffect(() => {
    const update = () => setVisible(document.visibilityState !== "hidden");
    document.addEventListener("visibilitychange", update);
    return () => document.removeEventListener("visibilitychange", update);
  }, []);
  return visible;
}

/** Giờ hiện tại, tự cập nhật mỗi ``everyMs`` khi ``active``: đồng hồ "bước này đã bao lâu", "còn bao nhiêu phút" chạy tiếp cả khi
 * dữ liệu ca không đổi (thăm dò trả 304 nên trang không dựng lại). Chỉ component nhỏ dùng, kẻo cả trang dựng lại mỗi giây. */
export function useNow(everyMs: number, active = true): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), everyMs);
    return () => window.clearInterval(timer);
  }, [everyMs, active]);
  return now;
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
    blob: (index) => once(`blob:${index}`, () => requestBlob(`${base}/files/${index}`)),
    ocr: (phase, n) => once(`ocr:${phase}:${n}`, () => request<RunOcr>(`${base}/runs/${encodeURIComponent(phase)}/${n}/ocr`)),
  };
}

/** Ảnh cần Bearer token nên không gắn thẳng vào <img src>. */
export async function loadShot(id: string, phase: string, n: number): Promise<string> {
  const response = await fetch(`/agent-api/jobs/${encodeURIComponent(id)}/shots/${phase}/${n}`, {
    headers: { Authorization: `Bearer ${agentSession.access}` },
  });
  if (!response.ok) throw new ApiError(response.status, "Không tải được ảnh.");
  return URL.createObjectURL(await response.blob());
}

/** Theo dõi trên Chrome (14/12/2026): bước extension bản clone trợ lý gửi về ca. */
export interface WatchStep {
  k: number;
  trigger: "step" | "fill" | "attach" | "submit" | "error" | "stuck" | "toast" | "submitted" | "bug_report" | "chat";
  /** Mốc giờ trên máy làm (ms). */
  at?: number | null;
  receivedAt: string;
  url: string;
  page: Record<string, string>;
  steplog: { t?: number; src?: string; action?: string; detail?: string; result?: string; frame?: string }[];
  conv?: string;
  extVersion?: string;
  shot: boolean;
  frames: number;
}

export interface WatchView {
  active: boolean;
  createdAt?: string | null;
  steps: WatchStep[];
}

export async function loadWatchShot(id: string, k: number): Promise<string> {
  const response = await fetch(`/agent-api/jobs/${encodeURIComponent(id)}/watch/${k}/shot`, {
    headers: { Authorization: `Bearer ${agentSession.access}` },
  });
  if (!response.ok) throw new ApiError(response.status, "Không tải được ảnh.");
  return URL.createObjectURL(await response.blob());
}

/** Ảnh cổng ở một bước của một lần chạy trên cổng thật. */
export async function loadStepShot(id: string, phase: string, n: number, k: number): Promise<string> {
  const response = await fetch(`/agent-api/jobs/${encodeURIComponent(id)}/steps/${phase}/${n}/${k}`, {
    headers: { Authorization: `Bearer ${agentSession.access}` },
  });
  if (!response.ok) throw new ApiError(response.status, "Không tải được ảnh.");
  return URL.createObjectURL(await response.blob());
}

/** nginx trả 502/504 khi dịch vụ trên máy host chưa bật. */
export function serviceDown(reason: unknown): boolean {
  return reason instanceof ApiError && (reason.status === 502 || reason.status === 504);
}

export function errorText(reason: unknown): string {
  if (serviceDown(reason)) return "Dịch vụ agent chưa chạy. Máy local: python auto-test-hcc/agents/server.py · server: sudo systemctl start autotest-agent";
  return reason instanceof Error ? reason.message : String(reason);
}

function phaseName(phase: string): string {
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
