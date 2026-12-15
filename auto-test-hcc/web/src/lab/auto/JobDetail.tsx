import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import CopyButton from "../../components/CopyButton";
import Icon from "../../components/Icon";
import { ErrorNotice, PageLoading, Spinner } from "../../components/Status";
import { formatClock, formatDateTime, formatMs } from "../../format";
import { ApiError } from "../../api";
import { navigate } from "../../router";
import type { Batch } from "../engine";
import Results from "../Results";
import {
  agentApi, errorText, jobDocs, loadShot, loadStepShot, loadWatchShot, toBatch, useAgentMe, useNow, usePageVisible, TIME_FIELD,
  type AgentRole, type ApprovalResult, type Check, type Decision, type Evaluation, type ExtensionTests, type FormGap, type FullTests,
  type Hold, type HoldAction, type Job, type ServerStatus, type Opinion, type Outcome, type PendingApproval, type Round, type WatchStep, type WatchView, type RunBrief, type RequestInfo, type Verdict,
} from "./api";

const POLL_MS = 2000;

const STAGES: { key: string; label: string; visited: (job: Job) => boolean }[] = [
  { key: "collect", label: "Thu thập", visited: () => true },
  { key: "portal", label: "Mở cổng", visited: (j) => j.settings.mode === "portal" && !!j.reproduce },
  { key: "reproduce", label: "Chạy lại", visited: (j) => !!j.reproduce },
  { key: "meeting", label: "Họp", visited: (j) => j.rounds.length > 0 },
  { key: "arbiter", label: "Trọng tài", visited: (j) => j.rounds.some((r) => r.decision) },
  { key: "plan", label: "Duyệt kế hoạch", visited: (j) => j.rounds.some((r) => r.planReviews?.length) },
  // Ca của tester: gửi feedback cho dev ở bước duyệt kế hoạch, chờ dev nhận rồi mới sửa.
  { key: "handoff", label: "Chờ dev", visited: (j) => !!j.handoff },
  { key: "fix", label: "Sửa", visited: (j) => j.rounds.some((r) => r.fix) },
  { key: "test", label: "Test", visited: (j) => j.rounds.some((r) => r.tests) },
  { key: "approve", label: "Duyệt", visited: (j) => j.rounds.some((r) => r.approval) },
  { key: "deploy", label: "Build", visited: (j) => j.rounds.some((r) => r.deploy) },
  { key: "retest", label: "Chạy kiểm", visited: (j) => j.rounds.some((r) => r.retest) },
  // Cổng thật: người xem nhật ký từng bước kết luận thay máy chấm (14/12/2026).
  { key: "review", label: "Xem kết quả", visited: (j) => j.rounds.some((r) => r.resultReview) },
  { key: "report", label: "Kết luận", visited: (j) => !!j.report },
];

// Nhãn lời thường (14/12/2026 người dùng yêu cầu ít chữ, ai không biết code cũng hiểu): không mapper / LLM / OCR / extension.
const CAUSES: Record<string, string> = {
  ocr: "Máy đọc chữ sai",
  mapper: "Ghép vào ô sai",
  llm: "AI lấy sai thông tin",
  thanh_tra: "Thanh tra soát sai",
  catalog: "Sai danh mục, địa giới",
  feature: "Thủ tục chưa hỗ trợ",
  slow: "Chạy chậm",
  extension: "Điền lên cổng lỗi",
  input: "Giấy tờ thiếu thông tin",
  not_a_bug: "Không phải lỗi",
  unknown: "Chưa rõ",
};

const DECISIONS: Record<Decision["decision"], string> = {
  skip_ocr: "Không sửa: máy đọc chữ sai",
  fix_code: "Sửa code",
  fix_extension: "Sửa phần điền trên cổng (chưa thử)",
  report_only: "Không sửa, chỉ báo cáo",
};

const OUTCOMES: Record<Outcome, { label: string; tone: "ok" | "warn" | "bad" | "plain" }> = {
  fixed: { label: "Đã sửa", tone: "ok" },
  fixed_extension: { label: "Đã sửa, cần thử trên cổng", tone: "warn" },
  skipped_ocr: { label: "Bỏ qua: máy đọc chữ sai", tone: "warn" },
  report_only: { label: "Chỉ báo cáo", tone: "plain" },
  not_reproduced: { label: "Không tái hiện", tone: "plain" },
  need_human: { label: "Cần người xem", tone: "bad" },
  not_approved: { label: "Không được duyệt", tone: "warn" },
};

const OVERRIDE_LABELS: Record<string, string> = { submitterMode: "Lấy người nộp theo tờ khai", splitDocuments: "Tách giấy tờ" };

const STANCES: Record<NonNullable<Opinion["stance"]>, string> = { agree: "Đồng ý", partly: "Đồng ý một phần", disagree: "Phản đối" };

const OPS: Record<string, string> = {
  equals: "phải bằng",
  contains: "phải chứa",
  not_contains: "không được chứa",
  empty: "phải trống",
  not_empty: "không được trống",
  regex: "khớp mẫu",
  at_most: "tối đa",
};

/** Tên ô trong tiêu chí: ô thời gian chờ là ô ảo, gọi bằng lời. */
function fieldName(field: string): string {
  return field === TIME_FIELD ? "Thời gian chờ (giây)" : field;
}

const STATUS_LABEL: Record<Job["status"], string> = {
  queued: "Đang xếp hàng",
  running: "Đang chạy",
  done: "Xong",
  failed: "Lỗi",
  stopped: "Đã dừng",
  handoff: "Chờ dev nhận",
};

// ---- Lời giải thích cho tester không biết code -------------------------------------------------------------------

/** Các bước dữ liệu đi qua, nói bằng lời thường. `cause` = nguyên nhân hội đồng gán khi lỗi nằm ở bước đó. */
type Step = { key: string; label: string; hint: string; causes: string[] };

function dataPath(attach: boolean, thanhTra: boolean): Step[] {
  if (attach) {
    return [
      { key: "giay", label: "Giấy tờ", hint: "Ảnh / PDF tải lên", causes: ["input"] },
      { key: "ocr", label: "Đọc chữ", hint: "Máy đọc chữ trên ảnh", causes: ["ocr"] },
      { key: "ai", label: "AI nhận loại giấy", hint: "Trang nào là giấy gì", causes: ["llm"] },
      { key: "xep", label: "Xếp vào dòng", hint: "Chọn dòng cho từng giấy", causes: ["mapper", "catalog", "feature"] },
      { key: "cong", label: "Đính lên cổng", hint: "Tải tệp lên đúng dòng", causes: ["extension"] },
    ];
  }
  return [
    { key: "giay", label: "Giấy tờ", hint: "Ảnh / PDF tải lên", causes: ["input"] },
    { key: "ocr", label: "Đọc chữ", hint: "Máy đọc chữ trên ảnh", causes: ["ocr"] },
    { key: "ai", label: "AI lấy thông tin", hint: "Họ tên, ngày sinh…", causes: ["llm"] },
    { key: "ghep", label: "Ghép vào ô", hint: "Đưa thông tin vào từng ô", causes: ["mapper", "catalog", "feature"] },
    ...(thanhTra ? [{ key: "thanhtra", label: "Thanh tra soát lại", hint: "AI thứ hai đọc lại giấy", causes: ["thanh_tra"] }] : []),
    { key: "cong", label: "Điền lên cổng", hint: "Gõ vào form trên cổng", causes: ["extension"] },
  ];
}

const CAUSE_PLAIN: Record<string, string> = {
  ocr: "Máy đọc sai chữ trên giấy (ảnh mờ, chữ viết tay…).",
  llm: "Chữ đọc đúng, nhưng AI lấy sai hoặc sót thông tin.",
  mapper: "Thông tin đúng, nhưng bước ghép vào ô làm sai.",
  thanh_tra: "Bước soát lại (thanh tra) đổi ô thành sai, hoặc bắt trượt.",
  catalog: "Tên xã / tỉnh hoặc mục chọn không khớp danh sách của cổng.",
  feature: "Thủ tục này chưa hỗ trợ cài đặt đã bật.",
  slow: "Kết quả có thể đúng nhưng bắt người dùng chờ quá lâu.",
  extension: "Hệ thống tính đúng, nhưng cổng không nhận khi điền.",
  input: "Giấy tờ không có thông tin này.",
  not_a_bug: "Hệ thống làm đúng; cổng vốn như vậy.",
  unknown: "Chưa rõ lỗi ở bước nào.",
};

function stagePlain(stage: string, runs: number): string {
  const map: Record<string, string> = {
    collect: "Đang lấy giấy tờ của lượt bị lỗi.",
    reproduce: `Đang điền lại ${runs} lần xem lỗi có lặp lại không.`,
    meeting: "Các AI đang tìm lỗi nằm ở bước nào.",
    arbiter: "AI trọng tài đang quyết định có sửa không.",
    plan: "Chờ bạn duyệt kế hoạch sửa.",
    handoff: "Chờ dev nhận feedback.",
    fix: "AI đang sửa code.",
    test: "Đang chạy kiểm tra tự động.",
    approve: "Chờ bạn duyệt bản sửa.",
    deploy: "Đang dựng hệ thống thử.",
    retest: `Đang điền lại ${runs} lần với bản sửa.`,
  };
  return map[stage] ?? "Đang chạy.";
}

function outcomePlain(outcome: Outcome, runs: number): string {
  const map: Record<Outcome, string> = {
    fixed: `Điền lại ${runs} lần đều đúng. Chờ người phát triển gộp bản sửa.`,
    fixed_extension: "Đã qua kiểm tra tự động, chưa thử trên cổng. Nạp lại extension rồi điền thử.",
    skipped_ocr: "Không sửa code. Chụp / scan lại giấy rõ hơn rồi điền lại.",
    report_only: "Không sửa code. Cần thì người phát triển xem tiếp.",
    not_reproduced: "Điền lại nhiều lần đều đúng, không có gì để sửa.",
    need_human: "Sửa chưa đạt sau số vòng cho phép. Cần người phát triển xem.",
    not_approved: "Không được duyệt nên đã dừng, code giữ nguyên.",
  };
  return map[outcome];
}

/** Nguyên nhân để tô trên sơ đồ: trọng tài đã quyết thì theo trọng tài, chưa thì theo số đông hội đồng. */
function currentCause(job: Job): { cause: string; final: boolean } | null {
  const rounds = [...job.rounds].reverse();
  const decided = rounds.find((r) => r.decision)?.decision;
  if (decided) return { cause: decided.cause, final: true };
  const opinions = rounds.find((r) => r.opinions.length)?.opinions.filter((o) => o.cause && !o.error) ?? [];
  if (!opinions.length) return null;
  const count: Record<string, number> = {};
  for (const o of opinions) count[o.cause!] = (count[o.cause!] ?? 0) + 1;
  const [cause] = Object.entries(count).sort((a, b) => b[1] - a[1])[0];
  return { cause, final: false };
}

function DataPath({ steps, cause }: { steps: Step[]; cause: string | null }) {
  return (
    <ol className="at-path" aria-label="Đường đi của dữ liệu">
      {steps.map((step) => {
        const hit = !!cause && step.causes.includes(cause);
        return (
          <li key={step.key} className={`at-path__step${hit ? " is-hit" : ""}${step.key === "thanhtra" ? " is-tt" : ""}`}>
            <b>{step.label}</b>
            <small>{step.hint}</small>
            {hit ? <span className="at-path__flag">Lỗi ở đây</span> : null}
          </li>
        );
      })}
    </ol>
  );
}

function thanhTraOriginal(job: Job): string | null {
  const info = job.case.thanhTra;
  if (!info?.has) return null;
  if (info.ran === "done") {
    const changed = info.patched ?? 0;
    return changed ? `Lượt lỗi: thanh tra đã sửa ${changed} ô.` : "Lượt lỗi: thanh tra soát, không sửa ô nào.";
  }
  if (info.ran) return "Lượt lỗi: thanh tra chạy không xong.";
  return "Lượt lỗi: thanh tra không chạy, nên chạy lại cũng tắt.";
}

/** Lời giải thích dễ hiểu tách từng ý (người dùng yêu cầu 10/12/2026): lỗi gì / vì sao lỗi / xử lý thế nào, và với bản sửa:
 * đã sửa gì / vì sao sửa như vậy. Ca cũ chỉ có một câu plain gộp thì hiện câu đó thành dòng "Kết luận" như trước.
 * 14/12/2026: nhãn ngắn, mỗi ý chỉ hiện một chỗ (không lặp giữa khung Tóm tắt, khung duyệt và thẻ trọng tài). */
interface ExplainText {
  plain?: string;
  plainError?: string;
  plainCause?: string;
  plainFix?: string;
  fixPlain?: string;
  fixWhy?: string;
}
type ExplainRow = [label: string, text: string];

function fixLabelOf(decision?: string | null): string {
  return decision === "skip_ocr" || decision === "report_only" ? "Vì sao không sửa" : "Cách xử lý";
}

function explainRows(text: ExplainText | null | undefined, fixLabel = "Cách xử lý"): ExplainRow[] {
  if (!text) return [];
  const rows: ExplainRow[] = [];
  const add = (label: string, value?: string) => {
    if (value?.trim()) rows.push([label, value.trim()]);
  };
  add("Lỗi", text.plainError);
  add("Vì sao", text.plainCause);
  add(fixLabel, text.plainFix);
  if (!rows.length) add("Kết luận", text.plain);
  add("Đã sửa", text.fixPlain);
  add("Vì sao sửa vậy", text.fixWhy);
  return rows;
}

function fixExplain(fix: { plain?: string; plainWhy?: string } | null | undefined): ExplainText | null {
  return fix ? { fixPlain: fix.plain, fixWhy: fix.plainWhy } : null;
}

function ExplainItems({ rows }: { rows: ExplainRow[] }) {
  return <>{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</>;
}

function Explain({ rows }: { rows: ExplainRow[] }) {
  return rows.length ? <dl className="at-plain__list at-explain"><ExplainItems rows={rows} /></dl> : null;
}

/** Khung đầu trang cho tester: lỗi ở bước nào, hệ thống đang / đã làm gì, bạn cần làm gì. Không thuật ngữ, không tên file. */
function PlainSummary({ job, role }: { job: Job; role: AgentRole }) {
  const attach = job.settings.kind === "attach";
  const thanhTra = !attach && !!job.case.thanhTra?.has;
  const picked = currentCause(job);
  const decision = [...job.rounds].reverse().find((r) => r.decision)?.decision ?? null;
  const running = job.status === "queued" || job.status === "running";
  const lastRound = job.rounds[job.rounds.length - 1];
  const before = job.rounds.find((r) => r.precheck)?.precheck;
  const after = [...job.rounds].reverse().find((r) => r.retest?.evaluation)?.retest?.evaluation;
  const skipped = job.report?.outcome === "skipped_ocr" || job.report?.outcome === "report_only";
  const fixLabel = skipped ? "Vì sao không sửa" : fixLabelOf(decision?.decision);
  // Khung duyệt kế hoạch / feedback ngay bên dưới đã hiện đủ lời giải thích: không lặp lại ở đây. Bản sửa đang chờ duyệt thì
  // khung duyệt bản sửa hiện "đã sửa / vì sao sửa vậy".
  const boxShows = (!!job.planApproval && running) || job.status === "handoff";
  const explained = boxShows ? [] : explainRows(job.report ?? decision, fixLabel);
  // Đã có câu "Vì sao" của trọng tài thì sơ đồ (ô "Lỗi ở đây") + câu đó là đủ, bỏ dòng giải thích chung theo loại lỗi.
  const showWhere = !explained.some(([label]) => label === "Vì sao") && !boxShows;
  const dev = role === "dev";
  let next = "";
  if (job.hold && running) {
    next = job.hold.kind === "pause"
      ? "Đang tạm dừng. Bấm Tiếp tục ở khung vàng bên dưới."
      : codeCrash(job.hold.error)
        ? `Bước "${job.hold.step}" lỗi vì code backend (${codeCrash(job.hold.error)}), không phải mất mạng: chạy lại vẫn lỗi y vậy cho tới khi sửa code.`
        : `Bước "${job.hold.step}" lỗi, thường do mất mạng. Kiểm tra mạng rồi bấm ${job.hold.options[0]?.label ?? "Chạy lại"} ở khung vàng.`;
  } else if (job.status === "handoff") {
    next = dev ? "Đọc feedback ở khung vàng rồi bấm Nhận feedback." : "Đã gửi dev. Chờ dev bấm Nhận feedback.";
  } else if (job.planApproval && running) {
    next = dev ? "Đọc kế hoạch ở khung vàng rồi chọn Đồng ý, Lập lại hoặc Dừng." : "Đọc kế hoạch ở khung vàng, ghi feedback rồi gửi dev.";
  } else if (job.approval && running) {
    next = dev ? "Đọc bản sửa ở khung vàng rồi chọn Đồng ý, Làm lại hoặc Dừng." : "AI đã sửa xong, chờ dev duyệt.";
  } else if (running) next = stagePlain(job.stage, job.settings.runs);
  else if (job.outcome) next = outcomePlain(job.outcome, job.settings.runs);
  else if (job.status === "failed") next = "Ca dừng vì lỗi hệ thống. Báo người phát triển kèm mã ca.";
  else if (job.status === "stopped") next = "Đã dừng, mọi thay đổi đã hoàn tác.";
  return (
    <section className="at-plain" aria-label="Tóm tắt dễ hiểu">
      <h2 className="at-plain__title">Tóm tắt dễ hiểu</h2>
      <DataPath steps={dataPath(attach, thanhTra)} cause={picked?.cause ?? null} />
      <dl className="at-plain__list">
        {showWhere ? (
          <div>
            <dt>Lỗi ở đâu</dt>
            <dd>
              {picked ? (
                <>
                  {!picked.final ? <span className="faint">Đang nghiêng về: </span> : null}
                  {CAUSE_PLAIN[picked.cause] ?? CAUSES[picked.cause] ?? picked.cause}
                </>
              ) : <span className="faint">Chưa phân tích xong.</span>}
            </dd>
          </div>
        ) : null}
        <ExplainItems rows={explained} />
        {thanhTra ? (
          <div>
            <dt>Thanh tra</dt>
            <dd>
              AI thứ hai đọc lại giấy sau khi điền, chỉ sửa ô khi có bằng chứng. {thanhTraOriginal(job)}
              {decision?.balance && !boxShows ? <span className="at-plain__balance">{decision.balance}</span> : null}
            </dd>
          </div>
        ) : null}
        {before || after ? (
          <div>
            <dt>Điền thử</dt>
            <dd>
              {before ? <span>Trước sửa: đúng <b>{before.passed}/{before.total}</b> lần. </span> : null}
              {after ? <span>Sau sửa: đúng <b className={after.allPass ? "lab-ok" : "ef-red"}>{after.passed}/{after.total}</b> lần.</span> : null}
            </dd>
          </div>
        ) : null}
        {next ? (
          <div>
            <dt>{running || job.status === "handoff" ? "Đang làm" : "Tiếp theo"}</dt>
            <dd>{next}</dd>
          </div>
        ) : null}
      </dl>
      {lastRound?.decision?.acceptance?.length && !after ? (
        <details className="at-more">
          <summary>Máy sẽ kiểm gì sau khi sửa ({lastRound.decision.acceptance.length})</summary>
          <ul>{lastRound.decision.acceptance.map((c, i) => <li key={i}>{c.why || `${fieldName(c.field)} ${checkText(c)}`}</li>)}</ul>
        </details>
      ) : null}
      <details className="at-more">
        <summary>Giải thích từ ngữ</summary>
        <ul className="at-glossary">
          <li><b>Đọc chữ (OCR)</b>: máy đọc chữ trên ảnh thành văn bản.</li>
          <li><b>AI lấy thông tin</b>: AI tìm họ tên, ngày sinh… trong văn bản đó.</li>
          <li><b>Ghép vào ô (mapper)</b>: code đưa thông tin vào đúng ô, vd tách ngày, chọn đúng xã.</li>
          {thanhTra ? <li><b>Thanh tra</b>: AI thứ hai đọc lại giấy độc lập; chỉ sửa ô khi có bằng chứng trên giấy.</li> : null}
          <li><b>Hội đồng</b>: vài AI phân tích rồi phản biện nhau; <b>trọng tài</b> quyết định cuối.</li>
          <li><b>Chạy lại {job.settings.runs} lần</b>: điền lại bằng đúng giấy tờ đó xem lỗi có lặp lại.</li>
          <li><b>Tiêu chí</b>: điều máy tự kiểm, vd "ô ngày sinh phải bằng 01/02/1990". Đạt mọi lần mới tính là sửa được.</li>
        </ul>
      </details>
    </section>
  );
}

/** Chế độ dễ hiểu: phần kỹ thuật thu gọn vào một mục mở được; chế độ đầy đủ: hiện như cũ. */
function Tech({ simple, label, children }: { simple: boolean; label: string; children: ReactNode }) {
  if (!simple) return <>{children}</>;
  return (
    <details className="at-more at-tech">
      <summary>{label}</summary>
      <div className="at-tech__body">{children}</div>
    </details>
  );
}

type View = "simple" | "full";
const VIEW_KEY = "autotest.agent.view";

function useView(): [View, (view: View) => void] {
  const [view, setView] = useState<View>(() => {
    try {
      return window.localStorage.getItem(VIEW_KEY) === "full" ? "full" : "simple";
    } catch {
      return "simple";
    }
  });
  const change = useCallback((next: View) => {
    setView(next);
    try {
      window.localStorage.setItem(VIEW_KEY, next);
    } catch {
      /* trình duyệt chặn lưu: chỉ giữ trong phiên */
    }
  }, []);
  return [view, change];
}

export function OutcomeTag({ outcome }: { outcome: Outcome }) {
  const item = OUTCOMES[outcome];
  return <span className={`at-tag at-tag--${item.tone}`}>{item.label}</span>;
}

export function StatusTag({ status, stage, role = "dev", hold = null }: {
  status: Job["status"]; stage: string; role?: AgentRole; hold?: Hold["kind"] | null;
}) {
  if (status === "handoff") return <span className="at-tag at-tag--warn">Chờ dev nhận</span>;
  if (status === "running" && hold === "error") return <span className="at-tag at-tag--bad">Lỗi, chờ bấm chạy lại</span>;
  if (status === "running" && hold === "pause") return <span className="at-tag at-tag--warn">Tạm dừng</span>;
  if (status === "running" && stage === "approve") {
    return <span className="at-tag at-tag--warn">{role === "dev" ? "Chờ bạn duyệt bản sửa" : "Chờ dev duyệt bản sửa"}</span>;
  }
  if (status === "running" && stage === "plan") return <span className="at-tag at-tag--warn">Chờ bạn duyệt kế hoạch</span>;
  const tone = status === "failed" ? "bad" : "plain";
  const name = STAGES.find((s) => s.key === stage)?.label;
  return <span className={`at-tag at-tag--${tone}`}>{STATUS_LABEL[status]}{status === "running" && name ? `: ${name}` : ""}</span>;
}

// Bước của orchestrator không có ô riêng trên dải bước: gộp vào ô đứng cùng chỗ.
const STAGE_ALIAS: Record<string, string> = { workspace: "collect" };
// Bước đứng chờ người bấm: tô màu khác và cộng riêng, để thấy ca chậm vì máy hay vì chờ người.
const WAIT_STAGES = new Set(["plan", "approve", "handoff", "review"]);

const isLive = (job: Job) => job.status === "running" || job.status === "queued" || job.status === "handoff";

/** Số giây đã ở từng ô của dải bước, cộng từ job.stageLog (mốc vào từng bước); bước cuối tính tới giờ hiện tại nếu ca còn chạy, tới
 * lúc kết thúc nếu đã xong. Ca tạo trước 09/12/2026 không có stageLog → rỗng. Thời gian giữ ca (lỗi chờ chạy lại, tạm dừng) tính vào
 * bước đang đứng. */
function stageSeconds(job: Job, nowMs: number): Record<string, number> {
  const log = job.stageLog ?? [];
  const out: Record<string, number> = {};
  if (!log.length) return out;
  const endIso = job.report?.finishedAt ?? job.events[job.events.length - 1]?.t ?? log[log.length - 1].at;
  const endMs = isLive(job) ? nowMs : new Date(endIso).getTime();
  log.forEach((entry, i) => {
    const start = new Date(entry.at).getTime();
    const stop = i + 1 < log.length ? new Date(log[i + 1].at).getTime() : endMs;
    const key = STAGE_ALIAS[entry.stage] ?? entry.stage;
    if (Number.isFinite(start) && Number.isFinite(stop) && stop > start) out[key] = (out[key] ?? 0) + (stop - start) / 1000;
  });
  return out;
}

/** Giây → "45 s" / "12 ph" / "1 g 05 ph": đủ gọn để nằm dưới tên bước. */
function shortDuration(seconds: number): string {
  if (seconds < 60) return `${Math.max(1, Math.round(seconds))} s`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} ph`;
  return `${Math.floor(minutes / 60)} g ${String(minutes % 60).padStart(2, "0")} ph`;
}

function StageRail({ job }: { job: Job }) {
  const live = isLive(job);
  // Ca còn chạy: thời gian bước hiện tại tự tăng (5 giây một nhịp là đủ, hiển thị theo phút).
  const nowMs = useNow(5000, live && !!job.stageLog?.length);
  const seconds = stageSeconds(job, nowMs);
  // Bước Chờ dev chỉ có ở ca của tester (hoặc ca đã từng gửi dev); bước Mở cổng chỉ có ở ca chạy trên cổng thật.
  const relevant = STAGES.filter((s) => (s.key !== "handoff" || !!job.handoff || job.createdByRole === "tester")
    && (s.key !== "portal" || job.settings.mode === "portal"));
  // Ca đã xong: chỉ giữ các bước đã đi qua (ca Chỉ báo cáo không hiện Sửa / Test / Duyệt / Build rỗng).
  const stages = live ? relevant : relevant.filter((s) => s.visited(job) || s.key === job.stage);
  const index = stages.findIndex((s) => s.key === (STAGE_ALIAS[job.stage] ?? job.stage));
  let machine = 0;
  let people = 0;
  for (const [key, value] of Object.entries(seconds)) {
    if (WAIT_STAGES.has(key)) people += value; else if (key !== "report") machine += value;
  }
  return (
    <div className="at-rail-wrap">
      <ol className="at-rail" aria-label="Tiến trình">
        {stages.map((stage, i) => {
          const now = live && i === index;
          const state = now ? "now" : stage.visited(job) && (i < index || !live) ? "done" : i < index ? "skip" : "todo";
          const spent = seconds[stage.key];
          const wait = WAIT_STAGES.has(stage.key);
          return (
            <li key={stage.key} className={`at-rail__item is-${state}${wait ? " is-wait" : ""}`} aria-current={now ? "step" : undefined}>
              <span className="at-rail__dot">{state === "done" ? <Icon name="check" size={11} /> : null}</span>
              <span className="at-rail__text">
                {stage.label}
                {spent && stage.key !== "report" ? (
                  <small className="at-rail__time num" title={wait ? "Thời gian chờ người bấm" : "Thời gian máy chạy bước này"}>
                    {shortDuration(spent)}
                  </small>
                ) : null}
              </span>
            </li>
          );
        })}
      </ol>
      {machine + people >= 1 ? (
        <p className="at-rail__sum faint num">
          Máy chạy {shortDuration(machine)}
          {people >= 1 ? <> · <span className="at-rail__sum-wait">chờ người bấm {shortDuration(people)}</span></> : null}
          {live ? " (đến giờ)" : ""}
        </p>
      ) : null}
    </div>
  );
}

/** Dòng "bước này đã bao lâu" dưới dòng trạng thái: tự đếm mỗi giây (component riêng để cả trang không dựng lại mỗi giây). */
function LiveTiming({ job }: { job: Job }) {
  const nowMs = useNow(1000);
  const timing = stageTiming(job, nowMs);
  if (!timing) return null;
  return (
    <span className={`at-live__time num${timing.slow ? " is-slow" : ""}`}>
      {timing.text}{timing.slow ? " · lâu hơn thường lệ, xem tab Nhật ký" : ""}
    </span>
  );
}

/** "còn 23 phút" tới hạn chót của khung chờ, đổi màu khi còn dưới 10 phút. */
function Countdown({ deadline }: { deadline: string }) {
  const nowMs = useNow(15_000);
  const left = Math.round((new Date(deadline).getTime() - nowMs) / 60_000);
  if (!Number.isFinite(left)) return null;
  if (left <= 0) return <b className="at-countdown is-late">đã tới hạn</b>;
  return <b className={`at-countdown num${left <= 10 ? " is-late" : ""}`}>còn {left < 1 ? "dưới 1" : left} phút</b>;
}

/** Bước đang chạy đã bao lâu, so với thường lệ (trung vị các ca cũ), kèm số lần chạy lại đã xong — để người xem biết ca vẫn đang
 * chạy chứ không treo. Các bước chờ người bấm đã có hạn chót riêng trong khung duyệt nên không cần. */
function stageTiming(job: Job, nowMs: number): { text: string; slow: boolean } | null {
  const entry = job.stageLog?.[job.stageLog.length - 1];
  if (!entry || entry.stage !== job.stage) return null;
  const seconds = Math.max(0, Math.round((nowMs - new Date(entry.at).getTime()) / 1000));
  const parts = [`bước này ${formatMs(seconds * 1000)}`];
  const median = job.stageEstimate?.medianS;
  if (median) parts.push(`thường ~${formatMs(median * 1000)}`);
  const live = job.stage === "reproduce" ? job.reproduce : job.stage === "retest" ? job.rounds[job.rounds.length - 1]?.retest : null;
  if (live?.total) parts.push(`đã chạy ${live.runs.length}/${live.total} lần`);
  return { text: parts.join(" · "), slow: !!median && seconds > median * 2 + 60 };
}

/** Đường dẫn dài → hai đoạn cuối (thư mục + tên file), đủ nhận ra mà không tràn dòng; đường dẫn đầy đủ nằm ở title. */
function shortPath(path: string): string {
  const parts = path.split("/");
  return parts.length > 2 ? `…/${parts.slice(-2).join("/")}` : path;
}

/** Phạm vi sửa: các file sẽ đụng + rủi ro, luôn hiện (cả ở chế độ Dễ hiểu) để người duyệt quyết nhanh mà không phải mở phần kỹ
 * thuật. */
function PlanScope({ decision }: { decision: Decision }) {
  const files = decision.plan?.files ?? [];
  if (!files.length && !decision.risk) return null;
  return (
    <div className="at-scope">
      {files.length ? (
        <div>
          <b>Sẽ sửa {files.length} file</b>
          <ul className="at-scope__files">
            {files.map((file) => <li key={file} className="mono" title={file}>{shortPath(file)}</li>)}
          </ul>
        </div>
      ) : null}
      {decision.risk ? <p className="muted"><b>Rủi ro:</b> {decision.risk}</p> : null}
    </div>
  );
}

/** Nội dung kế hoạch của trọng tài: dùng chung cho khung duyệt kế hoạch và khung feedback gửi dev. */
function PlanDetails({ decision, simple }: { decision: Decision; simple: boolean }) {
  return (
    <div className="at-plan-box__body">
      <p className="at-plan-box__cause">
        <span className="at-tag at-tag--plain">{CAUSES[decision.cause] ?? decision.cause}</span>
      </p>
      <Explain rows={explainRows(decision, fixLabelOf(decision.decision))} />
      <PlanScope decision={decision} />
      {decision.balance ? <p className="muted"><b>Thanh tra:</b> {decision.balance}</p> : null}
      {decision.acceptance?.length ? (
        <div>
          <b>Máy sẽ tự kiểm sau khi sửa</b>
          <ul className="at-plan-box__checks">
            {decision.acceptance.map((c, i) => (
              simple && c.why
                ? <li key={i}>{c.why} <span className="faint mono">({fieldName(c.field)} {checkText(c)})</span></li>
                : <li key={i}><span className="mono">{fieldName(c.field)}</span> {OPS[c.op] ?? c.op} {c.expected ? <b>{c.expected}</b> : null}{c.why ? <span className="faint"> · {c.why}</span> : null}</li>
            ))}
          </ul>
        </div>
      ) : null}
      <Tech simple={simple} label="Chi tiết kỹ thuật của kế hoạch">
        <Clamp text={decision.reason} />
        {decision.plan ? (
          <div className="at-plan">
            <b>Kế hoạch:</b> {decision.plan.summary}
            <ol>{decision.plan.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
            {decision.plan.test ? <p className="muted"><b>Test:</b> {decision.plan.test}</p> : null}
          </div>
        ) : null}
      </Tech>
    </div>
  );
}

/** Server không có màn hình: cửa sổ bot nằm trong màn hình ảo, mở qua noVNC ở tab mới (cần vé super_admin). */
async function openBotScreen(onError: (text: string) => void) {
  const tab = window.open("about:blank", "autotest-bot");
  try {
    const { url } = await agentApi.vncTicket();
    if (tab) tab.location.href = url;
    else window.location.assign(url);
  } catch (reason) {
    tab?.close();
    onError(errorText(reason));
  }
}

const WATCH_TRIGGER: Record<WatchStep["trigger"], string> = {
  step: "Sang bước mới của cổng",
  fill: "Điền xong",
  attach: "Đính kèm xong",
  submit: "Bấm nộp",
  submitted: "Cổng báo nộp thành công",
  error: "Có lỗi",
  stuck: "Đứng yên quá 90 giây",
  toast: "Cổng hiện thông báo",
  bug_report: "Báo lỗi",
  chat: "Người dùng nói / gõ",
};

/** Theo dõi trên Chrome (người dùng chốt 14/12/2026): cán bộ tự làm trên Chrome với bản clone trợ lý
 * (tro-ly-nguoi-dan-extension-theo-doi) hoặc bản clone Auto Fill (auto-fill-hcc-extension-theo-doi), extension gửi từng bước kèm ảnh về đây. Web cấp mã, cán bộ dán vào Cài đặt của clone. */
function WatchPanel({ job }: { job: Job }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<WatchView | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const visible = usePageVisible();

  const load = useCallback(() => {
    agentApi.watch(job.id).then(setData, (reason) => setError(errorText(reason)));
  }, [job.id]);

  useEffect(() => {
    if (!open || !visible) return;
    load();
    const timer = window.setInterval(load, 5000);
    return () => window.clearInterval(timer);
  }, [open, visible, load]);

  const issue = () => {
    if (data?.active && !window.confirm("Cấp mã mới thì mã đang dán trên Chrome hết hiệu lực. Tiếp tục?")) return;
    setBusy(true);
    setError("");
    agentApi.watchCode(job.id)
      .then((r) => { setCode(r.code); load(); }, (reason) => setError(errorText(reason)))
      .finally(() => setBusy(false));
  };

  const steps = data?.steps ?? [];
  return (
    <details className="at-watch" open={open} onToggle={(event) => setOpen((event.target as HTMLDetailsElement).open)}>
      <summary>
        <b>Theo dõi trên Chrome</b>
        <span className="faint"> · bạn tự làm trên dichvucong, extension bản clone gửi từng bước về đây{steps.length ? ` · ${steps.length} bước` : ""}</span>
      </summary>
      <ol className="at-watch__how faint">
        <li>Chrome (hoặc Edge, Cốc Cốc): tắt extension bản chính, bật bản theo dõi (Tải tiện ích đã giải nén) — trợ lý: thư mục <span className="mono">tro-ly-nguoi-dan-extension-theo-doi</span>; Auto Fill: thư mục <span className="mono">auto-fill-hcc-extension-theo-doi</span>.</li>
        <li>Bấm "Cấp mã theo dõi", chép mã, dán vào Cài đặt → "Theo dõi ca sửa" của extension (Auto Fill: nút ⚙ trên panel) rồi bật công tắc.</li>
        <li>Làm hồ sơ như bình thường. Mỗi bước (sang trang, điền, đính, lỗi, câu nói…) hiện dưới đây kèm ảnh.</li>
      </ol>
      <div className="at-watch__code">
        <button className="btn btn--sm" type="button" disabled={busy} onClick={issue}>
          {data?.active ? "Cấp lại mã theo dõi" : "Cấp mã theo dõi"}
        </button>
        {code ? <><span className="mono at-watch__value">{code}</span><CopyButton text={code} /></> : null}
        {!code && data?.active ? <span className="faint">Đã cấp mã lúc {formatClock(data.createdAt ?? "")}. Mã chỉ hiện một lần, mất thì cấp lại.</span> : null}
      </div>
      {error ? <p className="form-error">{error}</p> : null}
      {open && !steps.length ? <p className="faint">Chưa nhận bước nào.</p> : null}
      {steps.length ? (
        <ol className="at-steps__list">
          {[...steps].reverse().map((s) => <WatchRow key={s.k} job={job} step={s} />)}
        </ol>
      ) : null}
    </details>
  );
}

function WatchRow({ job, step }: { job: Job; step: WatchStep }) {
  const [url, setUrl] = useState("");
  const [shown, setShown] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!shown) return;
    let alive = true;
    let made = "";
    loadWatchShot(job.id, step.k)
      .then((u) => { made = u; if (alive) setUrl(u); else URL.revokeObjectURL(u); })
      .catch((reason) => { if (alive) setError(errorText(reason)); });
    return () => { alive = false; if (made) URL.revokeObjectURL(made); setUrl(""); };
  }, [job.id, step.k, shown]);

  const level = step.trigger === "error" || step.trigger === "stuck" ? "error" : step.trigger === "toast" ? "warn" : "info";
  const lines = step.steplog.slice(-6);
  const page = Object.entries(step.page).map(([k, v]) => `${k}: ${v}`).join(" · ");
  return (
    <li className={`at-step is-${level}`}>
      <span className="num faint">#{step.k}</span>
      <div>
        <b>{WATCH_TRIGGER[step.trigger] ?? step.trigger}</b>
        <span className="faint"> · {formatClock(step.at ? new Date(step.at).toISOString() : step.receivedAt)}</span>
        {page ? <div className="faint">{page}</div> : null}
        {lines.map((l, i) => (
          <div key={i} className="faint">
            {l.src === "user" ? "Người dùng: " : l.src === "toast" ? "Cổng: " : l.action ? `${l.action}: ` : ""}{l.detail || l.result || ""}
          </div>
        ))}
        {step.url ? <div className="mono faint at-step__url">{step.url}</div> : null}
      </div>
      {step.shot ? (
        <button type="button" className="btn btn--sm" aria-pressed={shown} onClick={() => setShown(!shown)}>Ảnh</button>
      ) : <span />}
      {shown && url ? <img className="at-shot at-step__shot" src={url} alt={`Màn hình ở bước ${step.k}`} /> : null}
      {shown && error ? <p className="form-error at-step__shot">{error}</p> : null}
    </li>
  );
}

function HumanWait({ job, onReady, busy, vnc, onError }: { job: Job; onReady: () => void; busy: boolean; vnc: boolean; onError: (text: string) => void }) {
  if (!job.human) return null;
  return (
    <div className="at-human" role="alert">
      <div>
        <strong>Đang chờ bạn</strong>
        <p>{job.human.message}</p>
        <p className="faint">
          {vnc
            ? "Cửa sổ Chromium nằm trên server: bấm Mở màn hình bot để đăng nhập VNeID và thao tác. Bot không nộp hồ sơ."
            : "Cửa sổ Chromium nằm trên máy đang chạy dịch vụ agent. Bot không nộp hồ sơ."}
        </p>
      </div>
      {vnc ? (
        <button className="btn" type="button" onClick={() => void openBotScreen(onError)}>Mở màn hình bot</button>
      ) : null}
      <button className="btn btn--primary" type="button" disabled={busy} onClick={onReady}>{job.human.button}</button>
    </div>
  );
}

/** Trọng tài chọn sửa code: dừng lại để người dùng đọc kế hoạch. Dev đồng ý thì agent mới sửa; tester không cho sửa mà gửi
 * feedback cho dev (ca nhả luồng, chờ dev nhận). */
function PlanBox({ job, role, canReject, busy, simple, onDecide }: {
  job: Job; role: AgentRole; canReject: boolean; busy: boolean; simple: boolean; onDecide: (decision: Verdict | "handoff", note: string) => void;
}) {
  const [note, setNote, shared] = useNote();
  const pending = job.planApproval;
  if (!pending || job.status !== "running") return null;
  const decision = job.rounds.find((r) => r.n === pending.round)?.decision;
  if (!decision) return null;
  const deadline = new Date(new Date(pending.since).getTime() + pending.timeoutMin * 60_000).toISOString();
  const text = note.trim();
  const dev = role === "dev";
  return (
    <section className="at-approve at-plan-box" role="alert" aria-label="Duyệt kế hoạch sửa">
      <div>
        <strong>Chờ bạn duyệt kế hoạch sửa vòng {pending.round}{pending.revision > 1 ? ` · bản lập lại lần ${pending.revision - 1}` : ""}</strong>
        {dev ? (
          <p>
            Chưa đổi code nào. Bạn đồng ý thì AI mới sửa.
            {decision.decision === "fix_extension" ? " Bản sửa này máy không thử được trên cổng: bạn tự thử sau khi duyệt." : null}
          </p>
        ) : (
          <p>Chưa đổi code nào. Ghi feedback rồi gửi dev; dev nhận thì AI mới sửa.</p>
        )}
        <p className="faint">
          <Countdown deadline={deadline} /> · quá {formatClock(deadline)} {pending.tester ? "chưa ai gửi thì ca tự chuyển cho dev." : "không ai duyệt thì ca tự dừng."}
        </p>
      </div>
      <PlanDetails decision={decision} simple={simple} />
      <div className="at-decide-bar">
      {shared ? <p className="faint at-note-hint">Ghi góp ý ở ô trả lời bên dưới.</p> : (<label className="field">
        <span>{dev ? "Góp ý cho trọng tài (bắt buộc khi yêu cầu lập lại)" : "Feedback cho dev (bắt buộc khi gửi), hoặc góp ý khi yêu cầu lập lại"}</span>
        <textarea
          className="input at-textarea"
          rows={dev ? 2 : 3}
          maxLength={3000}
          placeholder={dev
            ? "Ví dụ: chỉ sửa mapper của thủ tục này, không đụng engine điền chung"
            : "Ví dụ: kế hoạch đúng, giấy khai sinh ghi Nữ; lưu ý tài khoản Phường X còn lỗi tương tự ở ô nơi sinh"}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </label>)}
      <div className="at-approve__actions">
        {dev ? (
          <button className="btn btn--primary" type="button" disabled={busy} onClick={() => onDecide("approve", text)}>
            <Icon name="check" size={14} /> Đồng ý kế hoạch vòng {pending.round}, cho sửa
          </button>
        ) : (
          <button className="btn btn--primary" type="button" disabled={busy || !text} title={!text ? "Ghi feedback trước" : undefined}
                  onClick={() => onDecide("handoff", text)}>
            <Icon name="chevron-right" size={14} /> Gửi feedback cho dev
          </button>
        )}
        <button
          className="btn"
          type="button"
          disabled={busy || !pending.canRevise || !text}
          title={!pending.canRevise ? "Đã hết lượt lập lại trong vòng này" : !text ? "Ghi góp ý trước" : undefined}
          onClick={() => onDecide("retry", text)}
        >
          <Icon name="refresh" size={14} /> Lập lại kế hoạch theo góp ý
        </button>
        {canReject ? (
          <button
            className="btn"
            type="button"
            disabled={busy}
            onClick={() => { if (window.confirm("Không sửa theo kế hoạch này và dừng ca?")) onDecide("reject", text); }}
          >
            <Icon name="x" size={14} /> Không sửa, dừng
          </button>
        ) : null}
      </div>
      </div>
    </section>
  );
}

/** Ca tester đã gửi feedback: ca nhả luồng, không chạy gì. Dev đọc feedback + kế hoạch rồi bấm Nhận ở cuối khung để ca chạy tiếp
 * (agent sửa → test → dev duyệt bản sửa → build → chạy kiểm), hoặc đóng ca. */
function HandoffBox({ job, role, busy, simple, onClaim }: {
  job: Job; role: AgentRole; busy: boolean; simple: boolean; onClaim: (decision: Verdict, note: string) => void;
}) {
  const [note, setNote, shared] = useNote();
  const handoff = job.handoff;
  if (job.status !== "handoff" || !handoff) return null;
  const decision = job.rounds.find((r) => r.n === handoff.round)?.decision;
  const text = note.trim();
  const dev = role === "dev";
  return (
    <section className="at-approve at-plan-box at-handoff" role="alert" aria-label="Feedback của tester">
      <div>
        <strong>{dev ? `Feedback tester gửi, chờ dev nhận · vòng ${handoff.round}` : `Đã gửi cho dev, chờ dev nhận · vòng ${handoff.round}`}</strong>
        <p>
          {handoff.auto
            ? "Quá giờ tester chưa gửi nên ca tự chuyển cho dev. "
            : <>{handoff.by ? <b>{handoff.by}</b> : "Tester"} gửi lúc {formatDateTime(handoff.at)}. </>}
          Ca đã nhả luồng chạy, chưa có dòng code nào bị đổi.
        </p>
      </div>
      {handoff.note ? (
        <div className="at-handoff__note">
          <span className="faint">Feedback của tester</span>
          <blockquote className="at-quote">{handoff.note}</blockquote>
        </div>
      ) : null}
      {decision ? <PlanDetails decision={decision} simple={simple} /> : null}
      {dev ? (
        <div className="at-decide-bar">
          {shared ? <p className="faint at-note-hint">Ghi góp ý ở ô trả lời bên dưới.</p> : (<label className="field">
            <span>Ghi chú của dev (bắt buộc khi yêu cầu lập lại kế hoạch)</span>
            <textarea
              className="input at-textarea"
              rows={2}
              maxLength={3000}
              placeholder="Ví dụ: làm theo feedback, chỉ sửa mapper của thủ tục này"
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </label>)}
          <div className="at-approve__actions">
            <button className="btn btn--primary" type="button" disabled={busy} onClick={() => onClaim("approve", text)}>
              <Icon name="check" size={14} /> Nhận feedback, cho agent sửa theo kế hoạch
            </button>
            <button
              className="btn"
              type="button"
              disabled={busy || !handoff.canRevise || !text}
              title={!handoff.canRevise ? "Đã hết lượt lập lại trong vòng này" : !text ? "Ghi góp ý trước" : undefined}
              onClick={() => onClaim("retry", text)}
            >
              <Icon name="refresh" size={14} /> Nhận, yêu cầu trọng tài lập lại kế hoạch
            </button>
            <button
              className="btn"
              type="button"
              disabled={busy}
              onClick={() => { if (window.confirm("Không sửa theo feedback này và đóng ca?")) onClaim("reject", text); }}
            >
              <Icon name="x" size={14} /> Không sửa, đóng ca
            </button>
          </div>
          <p className="faint">Nhận thì AI sửa code; bạn duyệt bản sửa rồi mới build và chạy kiểm.</p>
        </div>
      ) : (
        <p className="faint">Dev nhận thì AI mới sửa code.</p>
      )}
    </section>
  );
}

/** Bản sửa đã qua test nhưng chưa build, chưa nạp extension: phải có người đọc patch và bấm một trong ba nút. Chỉ dev duyệt;
 * tester chỉ xem. */
function ApprovalBox({ job, role, busy, simple, onDecide }: {
  job: Job; role: AgentRole; busy: boolean; simple: boolean; onDecide: (decision: Verdict, note: string) => void;
}) {
  const [note, setNote, shared] = useNote();
  const pending = job.approval;
  if (!pending || job.status !== "running") return null;
  if (pending.kind === "result") return <ResultReviewBox job={job} pending={pending} busy={busy} onDecide={onDecide} />;
  const round = job.rounds.find((r) => r.n === pending.round);
  const deadline = new Date(new Date(pending.since).getTime() + pending.timeoutMin * 60_000).toISOString();
  const text = note.trim();
  const ext = pending.kind === "fix_extension";
  const next = ext
    ? "ca kết thúc, giữ bản sửa; bạn tự nạp extension thử trên cổng"
    : `máy build rồi điền lại ${job.settings.runs} lần để chấm`;
  if (role !== "dev") {
    return (
      <section className="at-approve" role="status" aria-label="Chờ dev duyệt bản sửa">
        <div>
          <strong>Chờ dev duyệt bản sửa{job.rounds.length > 1 ? ` vòng ${pending.round}` : ""}</strong>
          <p>AI đã sửa, kiểm tra tự động đã qua. Dev đồng ý thì {next}.</p>
        </div>
        <Explain rows={explainRows(fixExplain(round?.fix))} />
        {round ? <ChecksLine round={round} /> : null}
      </section>
    );
  }
  return (
    <section className="at-approve" role="alert" aria-label="Duyệt bản sửa">
      <div>
        <strong>Chờ bạn duyệt bản sửa{job.rounds.length > 1 ? ` vòng ${pending.round}` : ""}</strong>
        <p>AI đã sửa, kiểm tra tự động đã qua. Chưa build, chưa nạp extension. Bạn đồng ý thì {next}.</p>
        <p className="faint"><Countdown deadline={deadline} /> · quá {formatClock(deadline)} không ai duyệt thì tự hoàn tác.</p>
        <details className="at-more">
          <summary>Muốn sửa tay trước khi duyệt?</summary>
          <p className="faint">
            Sửa thẳng file trong khu làm việc luồng {(job.slot ?? 0) + 1} trên máy chạy dịch vụ (mặc định
            <span className="mono"> {workspacePath(job.slot)}</span>) rồi bấm Đồng ý: máy build đúng nội dung trên đĩa.
          </p>
        </details>
      </div>
      <Explain rows={explainRows(fixExplain(round?.fix))} />
      {round ? <ChecksLine round={round} /> : null}
      {/* Bản sửa luôn hiện theo từng file (cả ở chế độ Dễ hiểu): đây chính là thứ người duyệt phải đọc. */}
      {round?.fix?.patch ? <PatchFiles patch={round.fix.patch} openSmall /> : <p className="mono at-refs">{(pending.files ?? []).join("  ")}</p>}
      <Tech simple={simple} label="Chi tiết kỹ thuật: tóm tắt của agent, từng bộ test">
        {round?.fix?.summary ? <p className="at-approve__summary">{round.fix.summary}</p> : null}
        {round ? <Checks round={round} /> : null}
      </Tech>
      <div className="at-decide-bar">
      {shared ? <p className="faint at-note-hint">Ghi góp ý ở ô trả lời bên dưới.</p> : (<label className="field">
        <span>Góp ý cho hội đồng (bắt buộc khi chọn làm lại)</span>
        <textarea
          className="input at-textarea"
          rows={3}
          maxLength={3000}
          placeholder="Ví dụ: đừng sửa engine điền chung, khoanh theo riêng thủ tục này"
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </label>)}
      <div className="at-approve__actions">
        <button className="btn btn--primary" type="button" disabled={busy} onClick={() => onDecide("approve", text)}>
          <Icon name="check" size={14} /> {ext ? "Đồng ý, giữ bản sửa extension" : "Đồng ý, build và chạy kiểm"}
        </button>
        <button
          className="btn"
          type="button"
          disabled={busy || !pending.canRetry || !text}
          title={!pending.canRetry ? "Đây là vòng cuối" : !text ? "Ghi góp ý trước" : undefined}
          onClick={() => onDecide("retry", text)}
        >
          <Icon name="refresh" size={14} /> Không đồng ý, làm lại theo góp ý
        </button>
        <button
          className="btn"
          type="button"
          disabled={busy}
          onClick={() => { if (window.confirm("Hoàn tác bản sửa này và kết thúc job?")) onDecide("reject", text); }}
        >
          <Icon name="x" size={14} /> Không đồng ý, dừng
        </button>
      </div>
      </div>
      {!pending.canRetry ? <p className="faint">Đây là vòng cuối nên không còn lượt làm lại.</p> : null}
    </section>
  );
}

/** Cổng thật (người dùng chốt 14/12/2026): bot chạy kiểm cùng extension trên cổng, ghi từng bước kèm ảnh; máy không tự chấm. Người
 * xem từng bước rồi kết luận. Điều máy so được (tiêu chí, field đổi giá trị) chỉ là gợi ý. */
function ResultReviewBox({ job, pending, busy, onDecide }: {
  job: Job; pending: PendingApproval; busy: boolean; onDecide: (decision: Verdict, note: string) => void;
}) {
  const [note, setNote, shared] = useNote();
  const text = note.trim();
  const round = job.rounds.find((r) => r.n === pending.round);
  const runs = round?.retest?.runs ?? [];
  const phase = pending.phase ?? round?.retest?.phase ?? `round${pending.round}`;
  const hint = pending.hint ?? {};
  const deadline = new Date(new Date(pending.since).getTime() + pending.timeoutMin * 60_000).toISOString();
  return (
    <section className="at-approve" role="alert" aria-label="Xem kết quả chạy kiểm trên cổng">
      <div>
        <strong>Xem kết quả chạy kiểm trên cổng{job.rounds.length > 1 ? ` vòng ${pending.round}` : ""}</strong>
        <p>Bot đã điền lại {runs.length || job.settings.runs} lần trên cổng thật với bản sửa. Xem từng bước bên dưới rồi kết luận.</p>
        <p className="faint">
          Gợi ý của máy: {hint.total ? `tiêu chí đạt ${hint.passed ?? 0}/${hint.total} lần` : "không có tiêu chí so được"}
          {hint.regressions?.length ? ` · ô đổi giá trị ngoài dự kiến: ${hint.regressions.join(", ")}` : ""}.
        </p>
        <p className="faint"><Countdown deadline={deadline} /> · quá {formatClock(deadline)} không ai xem thì hoàn tác và dừng.</p>
      </div>
      {runs.map((run) => <StepTimeline key={run.n} job={job} phase={phase} run={run} open={runs.length === 1} />)}
      <div className="at-decide-bar">
        {shared ? <p className="faint at-note-hint">Ghi góp ý ở ô trả lời bên dưới.</p> : (<label className="field">
          <span>Ghi chú (bắt buộc khi chọn chưa đạt)</span>
          <textarea
            className="input at-textarea"
            rows={3}
            maxLength={3000}
            placeholder="Ví dụ: lần 2 ô ngày cấp vẫn trống, bước Tải giấy tờ báo lỗi"
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
        </label>)}
        <div className="at-approve__actions">
          <button className="btn btn--primary" type="button" disabled={busy} onClick={() => onDecide("approve", text)}>
            <Icon name="check" size={14} /> Đạt, giữ bản sửa
          </button>
          <button
            className="btn"
            type="button"
            disabled={busy || !text}
            title={!text ? "Ghi chỗ còn sai trước" : undefined}
            onClick={() => onDecide("retry", text)}
          >
            <Icon name="refresh" size={14} /> {pending.lastRound ? "Chưa đạt, kết thúc và để lại code" : "Chưa đạt, làm lại theo ghi chú"}
          </button>
          <button
            className="btn"
            type="button"
            disabled={busy}
            onClick={() => { if (window.confirm("Hoàn tác bản sửa này và kết thúc job?")) onDecide("reject", text); }}
          >
            <Icon name="x" size={14} /> Chưa đạt, hoàn tác và dừng
          </button>
        </div>
      </div>
      {pending.lastRound ? <p className="faint">Đây là vòng cuối: chọn chưa đạt thì ca kết thúc ở Cần người xem, code của vòng này để lại.</p> : null}
    </section>
  );
}

/** Dòng thời gian từng bước bot làm trong một lần chạy trên cổng thật; bấm một bước để xem ảnh cổng lúc đó. */
function StepTimeline({ job, phase, run, open = false }: { job: Job; phase: string; run: RunBrief; open?: boolean }) {
  const [shown, setShown] = useState<number | null>(null);
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const steps = run.steps ?? [];

  useEffect(() => {
    if (shown === null) return;
    let alive = true;
    let made = "";
    setError("");
    loadStepShot(job.id, phase, run.n, shown)
      .then((u) => { made = u; if (alive) setUrl(u); else URL.revokeObjectURL(u); })
      .catch((reason) => { if (alive) setError(errorText(reason)); });
    return () => { alive = false; if (made) URL.revokeObjectURL(made); setUrl(""); };
  }, [job.id, phase, run.n, shown]);

  if (!steps.length) return null;
  const bad = steps.some((s) => s.level === "error") || run.status === "error";
  return (
    <details className="at-steps" open={open}>
      <summary>
        Lần {run.n}: {steps.length} bước{run.ms ? ` · ${Math.round(run.ms / 1000)} giây` : ""}
        {bad ? <b className="ef-red"> · có lỗi</b> : null}
      </summary>
      <ol className="at-steps__list">
        {steps.map((s) => (
          <li key={s.k} className={`at-step is-${s.level ?? "info"}`}>
            <span className="num faint">{(s.ms / 1000).toFixed(1)}s</span>
            <div>
              <b>{s.label}</b>
              {s.detail ? <span className="faint"> · {s.detail}</span> : null}
              {s.panel?.status ? <div className="faint">Panel: {s.panel.status}</div> : null}
              {s.panel?.details?.length ? <div className="faint">{s.panel.details.join(" · ")}</div> : null}
              {s.url ? <div className="mono faint at-step__url">{s.url}</div> : null}
            </div>
            {s.shot ? (
              <button type="button" className="btn btn--sm" aria-pressed={shown === s.k} onClick={() => setShown(shown === s.k ? null : s.k)}>
                Ảnh
              </button>
            ) : <span />}
            {shown === s.k && url ? <img className="at-shot at-step__shot" src={url} alt={`Cổng ở bước ${s.k} lần ${run.n}`} /> : null}
            {shown === s.k && error ? <p className="form-error at-step__shot">{error}</p> : null}
          </li>
        ))}
      </ol>
    </details>
  );
}

const VERDICT_LABEL: Record<Verdict, string> = {
  approve: "Người duyệt đồng ý",
  retry: "Người duyệt không đồng ý, cho làm lại",
  reject: "Người duyệt không đồng ý, dừng",
};

function ApprovalNote({ approval }: { approval: ApprovalResult }) {
  const label = approval.timeout ? "Hết giờ, không ai duyệt" : VERDICT_LABEL[approval.decision];
  return (
    <p className={`at-verdict is-${approval.decision}`}>
      <b>{label}</b>
      {approval.by ? <span className="faint"> · {approval.by}</span> : null}
      {approval.at ? <span className="faint num"> · {formatClock(approval.at)}</span> : null}
      {approval.note && !approval.timeout ? <span>: {approval.note}</span> : null}
    </p>
  );
}

/** Khu làm việc của luồng chạy ca trên máy dịch vụ (mặc định; AUTOTEST_WORKSPACE_DIR đổi được). */
function workspacePath(slot: number | null | undefined): string {
  return `~/.autotest-hcc/${slot ? `workspace-${slot + 1}` : "workspace"}`;
}

/** Tải một đoạn chữ về máy (patch có sẵn trong dữ liệu ca, không cần gọi dịch vụ). */
function downloadText(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/x-diff;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Lỗi khởi động do code (thiếu thư viện, sai cú pháp…) mà dịch vụ lấy từ log backend thử: trả tên lỗi, không phải thì rỗng. */
function codeCrash(error?: string | null): string {
  return error?.match(/\b(ModuleNotFoundError|ImportError|SyntaxError|IndentationError|NameError|AttributeError)\b/)?.[1] ?? "";
}

/** Ca đang giữ: bước gọi ra ngoài lỗi (thường do mất mạng) hoặc người dùng bấm Tạm dừng. Tiến trình chạy ca vẫn sống, mọi thứ đã
 * làm giữ nguyên; bấm một nút thì ca chạy tiếp từ đúng chỗ đó. Muốn bỏ hẳn thì bấm Dừng và hoàn tác ở đầu trang. */
function HoldBox({ job, canAct, busy, onPick }: { job: Job; canAct: boolean; busy: boolean; onPick: (action: HoldAction) => void }) {
  const hold = job.hold;
  if (!hold || job.status !== "running") return null;
  const pause = hold.kind === "pause";
  const deadline = new Date(new Date(hold.since).getTime() + hold.timeoutMin * 60_000).toISOString();
  const fallback = hold.onTimeout ? hold.options.find((o) => o.action === hold.onTimeout)?.label : null;
  const luong = (job.slot ?? 0) + 1;
  return (
    <section className="at-approve" role="alert" aria-label={pause ? "Ca đang tạm dừng" : "Bước lỗi, chờ chạy lại"}>
      <div>
        <strong>{pause ? "Ca đang tạm dừng" : `${hold.step} bị lỗi, ca đang giữ nguyên chờ bạn`}</strong>
        <p>
          {pause
            ? `Tạm dừng ${hold.step}${hold.by ? ` theo yêu cầu của ${hold.by}` : ""} lúc ${formatClock(hold.since)}.`
            : codeCrash(hold.error)
              ? "Backend thử chết ngay lúc khởi động vì lỗi code (không phải mất mạng). Chạy lại vẫn lỗi y vậy cho tới khi code backend được sửa."
              : "Thường do mất mạng. Kiểm tra mạng rồi bấm chạy lại."}
        </p>
        {hold.error ? <p className="mono at-refs">{hold.error}</p> : null}
        <p className="faint">
          Mọi thứ đã làm vẫn giữ nguyên; ca vẫn chiếm luồng {luong}. Muốn bỏ hẳn thì bấm Dừng và hoàn tác ở đầu trang.
        </p>
        <p className="faint">
          <Countdown deadline={deadline} /> · quá {formatClock(deadline)} không ai bấm thì {fallback ? `tự chọn "${fallback}"` : "ca kết thúc vì lỗi này, mọi thay đổi được hoàn tác"}.
        </p>
      </div>
      {canAct ? (
        <div className="at-approve__actions">
          {hold.options.map((option, index) => (
            <button
              key={option.action}
              className={index === 0 ? "btn btn--primary" : "btn"}
              type="button"
              disabled={busy}
              onClick={() => onPick(option.action)}
            >
              <Icon name={option.action === "retry" ? "refresh" : "play"} size={14} /> {option.label}
            </button>
          ))}
        </div>
      ) : <p className="faint">Chỉ dev hoặc người tạo ca bấm được.</p>}
    </section>
  );
}

function Banner({ job, simple }: { job: Job; simple: boolean }) {
  if (job.report) {
    const tone = OUTCOMES[job.report.outcome].tone;
    // Lời giải thích dễ hiểu đã nằm ở khung Tóm tắt phía trên: banner chỉ còn tiêu đề, lý do kỹ thuật thu gọn.
    const plain = explainRows(job.report).length > 0;
    return (
      <div className={`at-banner at-banner--${tone}`}>
        <strong>{job.report.headline}</strong>
        {plain && simple ? (
          <details className="at-more"><summary>Lý do kỹ thuật</summary><p>{job.report.reason}</p></details>
        ) : <p className={plain ? "muted" : undefined}>{job.report.reason}</p>}
      </div>
    );
  }
  if (job.status === "failed") {
    return <div className="at-banner at-banner--bad"><strong>Job dừng vì lỗi</strong><p>{job.error}</p></div>;
  }
  if (job.status === "stopped") {
    return <div className="at-banner at-banner--plain"><strong>Đã dừng</strong><p>Mọi thay đổi của job này đã được hoàn tác.</p></div>;
  }
  return null;
}

/** Đoạn chữ dài: thu gọn còn vài dòng, có nút xem thêm. */
function Clamp({ text, className }: { text: string; className?: string }) {
  const [open, setOpen] = useState(false);
  const long = text.length > 280;
  return (
    <div className={className}>
      <p className={long && !open ? "at-clamp" : undefined}>{text}</p>
      {long ? (
        <button className="at-more-btn" type="button" onClick={() => setOpen((v) => !v)}>{open ? "Thu gọn" : "Xem thêm"}</button>
      ) : null}
    </div>
  );
}

function OpinionCard({ item }: { item: Opinion }) {
  if (item.error) {
    return (
      <article className="at-card">
        <header className="at-card__head"><strong>{item.label}</strong><span className="at-tag at-tag--bad">Không trả lời được</span></header>
        <p className="faint">{item.error}</p>
      </article>
    );
  }
  return (
    <article className="at-card">
      <header className="at-card__head">
        <strong>{item.label}</strong>
        <span className="at-tag at-tag--plain">{CAUSES[item.cause ?? "unknown"] ?? item.cause}</span>
        {item.stance ? <span className={`at-tag at-tag--${item.stance === "agree" ? "ok" : item.stance === "disagree" ? "bad" : "warn"}`}>{STANCES[item.stance]}</span> : null}
        {typeof item.confidence === "number" ? (
          <span className="at-conf" title={`Độ tin cậy ${item.confidence}%`}>
            <span className="at-conf__bar"><span style={{ width: `${Math.max(0, Math.min(100, item.confidence))}%` }} /></span>
            <span className="num faint">{item.confidence}%</span>
          </span>
        ) : null}
      </header>
      {item.summary ? <Clamp text={item.summary} /> : null}
      {item.rebuttal ? <Clamp className="at-rebuttal" text={item.rebuttal} /> : null}
      {item.evidence?.length ? (
        <details className="at-more">
          <summary>Bằng chứng ({item.evidence.length})</summary>
          <ul>{item.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul>
          {item.codeRefs?.length ? <p className="mono at-refs">{item.codeRefs.join("  ")}</p> : null}
        </details>
      ) : null}
      {item.proposal ? (
        <details className="at-more">
          <summary>Đề xuất</summary>
          <p className="muted at-proposal">{item.proposal}</p>
        </details>
      ) : null}
    </article>
  );
}

function Gaps({ gaps }: { gaps?: FormGap[] }) {
  if (!gaps?.length) return null;
  return (
    <div className="at-regress">
      <b className="ef-red">Backend có giá trị nhưng form không nhận</b>
      <ul>
        {gaps.map((g) => (
          <li key={g.field}>
            <span className="mono">{g.field}</span>: {g.be}
            <span className="faint"> ({g.notFound ? `không thấy ô ${g.notFound} lần` : `ô trống ${g.empty} lần`})</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Shots({ job, phase, runs }: { job: Job; phase: string; runs: RunBrief[] }) {
  const [open, setOpen] = useState<number | null>(null);
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const list = runs.filter((r) => r.screenshot);

  useEffect(() => {
    if (open === null) return;
    let alive = true;
    let made = "";
    setError("");
    loadShot(job.id, phase, open)
      .then((u) => { made = u; if (alive) setUrl(u); else URL.revokeObjectURL(u); })
      .catch((reason) => { if (alive) setError(errorText(reason)); });
    return () => { alive = false; if (made) URL.revokeObjectURL(made); setUrl(""); };
  }, [job.id, phase, open]);

  if (!list.length) return null;
  return (
    <div className="at-shots">
      <span className="muted">Ảnh cổng sau khi điền:</span>
      {list.map((r) => (
        <button key={r.n} type="button" className="btn btn--sm" aria-pressed={open === r.n} onClick={() => setOpen(open === r.n ? null : r.n)}>Lần {r.n}</button>
      ))}
      {error ? <p className="form-error">{error}</p> : null}
      {open !== null && url ? <img className="at-shot" src={url} alt={`Cổng sau khi điền lần ${open}`} /> : null}
    </div>
  );
}

function checkText(check: Check): string {
  const needsValue = !["empty", "not_empty"].includes(check.op);
  return `${OPS[check.op] ?? check.op}${needsValue ? ` "${check.expected}"` : ""}`;
}

function CheckMatrix({ evaluation, caption, simple = false }: { evaluation: Evaluation; caption: string; simple?: boolean }) {
  const count = evaluation.total;
  return (
    <div className="table-wrap">
      <table className="mini-table at-matrix">
        <caption>{caption}: <b className={evaluation.allPass ? "lab-ok" : "ef-red"}>đạt {evaluation.passed}/{count} lần</b></caption>
        <thead>
          <tr>
            <th>Tiêu chí</th>
            {Array.from({ length: count }, (_, i) => <th key={i}>Lần {i + 1}</th>)}
          </tr>
        </thead>
        <tbody>
          {evaluation.rows.map((row, r) => (
            <tr key={r}>
              <td>
                {simple && row.check.why ? <>{row.check.why}<br /></> : null}
                <span className="mono">{fieldName(row.check.field)}</span> <small className="faint">{checkText(row.check)}</small>
              </td>
              {row.cells.map((cell, c) => (
                <td key={c} className={cell.ok ? "at-pass" : "at-fail"}>
                  {cell.value === null ? "lượt lỗi" : cell.value === "" ? <span className="faint">(trống)</span> : cell.value}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** `summarized`: lời giải thích của quyết định này đã hiện ở khung Tóm tắt, chế độ Dễ hiểu không lặp lại. */
function DecisionCard({ decision, shownAbove, simple = false, summarized = false }: {
  decision: Decision; shownAbove?: boolean; simple?: boolean; summarized?: boolean;
}) {
  const hideText = simple && summarized;
  return (
    <article className="at-card at-card--arbiter">
      <header className="at-card__head">
        <strong>Trọng tài</strong>
        <span className="at-tag at-tag--plain">{CAUSES[decision.cause] ?? decision.cause}</span>
        <span className={`at-tag at-tag--${decision.decision === "fix_code" ? "ok" : decision.decision === "skip_ocr" ? "warn" : "plain"}`}>{DECISIONS[decision.decision]}</span>
      </header>
      {hideText ? <p className="faint">Lời giải thích: xem khung Tóm tắt ở trên.</p> : <Explain rows={explainRows(decision, fixLabelOf(decision.decision))} />}
      {decision.balance && !hideText ? <p className="muted"><b>Thanh tra:</b> {decision.balance}</p> : null}
      <Tech simple={simple && !!decision.plain} label="Lý do và kế hoạch chi tiết (kỹ thuật)">
        {shownAbove ? <p className="faint">Lý do: xem khung kết luận ở trên.</p> : <Clamp text={decision.reason} />}
        {decision.dissent ? <p className="muted"><b>Ý kiến bị bác:</b> {decision.dissent}</p> : null}
        {decision.plan ? (
          <div className="at-plan">
            <b>Kế hoạch sửa:</b> {decision.plan.summary}
            <ol>{decision.plan.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
            {decision.plan.files.length ? <p className="mono at-refs">{decision.plan.files.join("  ")}</p> : null}
            {decision.plan.test ? <p className="muted"><b>Test:</b> {decision.plan.test}</p> : null}
          </div>
        ) : null}
        {decision.risk ? <p className="muted"><b>Rủi ro:</b> {decision.risk}</p> : null}
      </Tech>
    </article>
  );
}

interface PatchFile {
  path: string;
  lines: string[];
  added: number;
  removed: number;
  created: boolean;
}

/** Tách patch (codeguard.make_patch: unified diff "--- a/x" / "+++ b/x" nối nhau) theo từng file, đếm dòng thêm / bớt. */
function splitPatch(patch: string): PatchFile[] {
  const lines = patch.replace(/\n$/, "").split("\n");
  const files: PatchFile[] = [];
  let current: PatchFile | null = null;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith("--- ") && lines[i + 1]?.startsWith("+++ ")) {
      current = { path: lines[i + 1].slice(4).trim().replace(/^b\//, ""), lines: [], added: 0, removed: 0, created: false };
      files.push(current);
      i += 1;
      continue;
    }
    if (!current) continue;
    if (!current.lines.length && line.startsWith("@@ -0,0 ")) current.created = true;
    current.lines.push(line);
    if (line.startsWith("+")) current.added += 1;
    else if (line.startsWith("-")) current.removed += 1;
  }
  return files;
}

function DiffLines({ lines }: { lines: string[] }) {
  return (
    <pre className="at-patch">
      {lines.map((line, i) => (
        <span key={i} className={line.startsWith("+") ? "is-add" : line.startsWith("-") ? "is-del" : line.startsWith("@@") ? "is-hunk" : undefined}>{line}{"\n"}</span>
      ))}
    </pre>
  );
}

// File đổi ít dòng thì mở sẵn ở khung duyệt; file dài để người duyệt tự mở.
const OPEN_DIFF_LINES = 80;

/** Patch theo từng file: tên file + số dòng thêm / bớt luôn thấy, nội dung từng file mở / đóng riêng. */
function PatchFiles({ patch, openSmall = false }: { patch: string; openSmall?: boolean }) {
  const files = useMemo(() => splitPatch(patch), [patch]);
  if (!files.length) {
    return (
      <div className="at-pfiles">
        <div className="at-patch__bar"><CopyButton text={patch} label="Chép patch" /></div>
        <DiffLines lines={patch.split("\n")} />
      </div>
    );
  }
  const added = files.reduce((sum, f) => sum + f.added, 0);
  const removed = files.reduce((sum, f) => sum + f.removed, 0);
  return (
    <div className="at-pfiles">
      <div className="at-pfiles__head">
        <b>{files.length} file đã sửa</b>
        <span className="num"><span className="is-add">+{added}</span> <span className="is-del">−{removed}</span></span>
        <CopyButton text={patch} label="Chép patch" />
      </div>
      {files.map((file) => (
        <details key={file.path} className="at-pfile" open={openSmall && file.added + file.removed <= OPEN_DIFF_LINES}>
          <summary>
            <span className="mono at-pfile__path" title={file.path}>{shortPath(file.path)}</span>
            {file.created ? <span className="at-tag at-tag--plain">file mới</span> : null}
            {/(^|\/)tests?\//.test(file.path) ? <span className="at-tag at-tag--plain">test</span> : null}
            <span className="num at-pfile__n"><span className="is-add">+{file.added}</span> <span className="is-del">−{file.removed}</span></span>
          </summary>
          <DiffLines lines={file.lines} />
        </details>
      ))}
    </div>
  );
}

function Patch({ patch, open = true }: { patch: string; open?: boolean }) {
  return (
    <details className="at-more" open={open}>
      <summary>Patch</summary>
      <PatchFiles patch={patch} openSmall />
    </details>
  );
}

function RunDots({ runs, total }: { runs: RunBrief[]; total: number }) {
  return (
    <span className="at-dots" aria-label={`${runs.length}/${total} lần xong`}>
      {Array.from({ length: total }, (_, i) => {
        const run = runs.find((r) => r.n === i + 1);
        const tt = run?.secondPass;
        const note = tt ? (tt.status === "done" ? ` · thanh tra sửa ${tt.patched?.length ?? 0} ô` : tt.status === "none" ? "" : " · thanh tra không xong") : "";
        return <i key={i} className={run ? (run.status === "error" ? "is-bad" : "is-ok") : ""} title={run?.error ?? `Lần ${i + 1}${note}`} />;
      })}
    </span>
  );
}

function ExtensionCheck({ name, result }: { name: string; result: ExtensionTests }) {
  return (
    <li className={result.ok ? "" : "is-bad"}>
      <b>{name}</b> {result.failed}/{result.total} file đỏ
      <span className="faint"> (trước khi sửa: {result.failedBefore} đỏ)</span>
      {result.new.length ? <ul>{result.new.map((t) => <li key={t} className="mono">{t}</li>)}</ul> : <span className="faint"> · không có file mới đỏ</span>}
    </li>
  );
}

function SuiteCheck({ name, result }: { name: string; result: FullTests }) {
  return (
    <li className={result.ok ? "" : "is-bad"}>
      <b>{name}</b> {result.after.failed} failed, {result.after.passed} passed, {result.after.errors} errors
      <span className="faint"> (trước khi sửa: {result.before.failed} failed, {result.before.passed} passed)</span>
      {result.new.length ? <ul>{result.new.map((t) => <li key={t} className="mono">{t}</li>)}</ul> : <span className="faint"> · không có test mới đỏ</span>}
    </li>
  );
}

function Checks({ round }: { round: Pick<Round, "tests" | "deploy"> & { tests: (Round["tests"] & { troly?: ExtensionTests; handfree?: FullTests }) | null } }) {
  const { tests, deploy } = round;
  const full = tests?.full;
  const extension = tests?.extension;
  if (!tests && !deploy) return null;
  return (
    <ul className="at-checks">
      {extension ? <ExtensionCheck name="Test extension Auto Fill" result={extension} /> : null}
      {tests?.troly ? <ExtensionCheck name="Test extension trợ lý" result={tests.troly} /> : null}
      {tests?.pipeline ? (
        <li className={tests.pipeline.ok || tests.pipeline.skipped ? "" : "is-bad"}>
          <b>Test pipeline</b> {tests.pipeline.summary}
          {tests.pipeline.files?.length ? <span className="mono faint"> {tests.pipeline.files.join(" ")}</span> : null}
        </li>
      ) : null}
      {full ? <SuiteCheck name="Toàn bộ test" result={full} /> : null}
      {tests?.handfree ? <SuiteCheck name="Test trợ lý (tests/handfree)" result={tests.handfree} /> : null}
      {tests?.regression ? (
        <li className={tests.regression.ok ? "" : "is-bad"}>
          <b>Ca hồi quy</b> {tests.regression.broken ? "trình phát lại sập" : `${tests.regression.passed}/${tests.regression.total} đạt`}
          {tests.regression.new.length ? <span> · mới trượt: {tests.regression.new.join(", ")}</span> : null}
          {tests.regression.fixed.length ? <span className="faint"> · nay đạt: {tests.regression.fixed.join(", ")}</span> : null}
        </li>
      ) : null}
      {deploy ? (
        <li className={deploy.ok ? "" : "is-bad"}>
          <b>Docker</b> {deploy.ok ? (deploy.ps || "đã Up") : `lỗi ở bước ${deploy.step}`}
          {deploy.health ? <span className="mono faint"> {deploy.health}</span> : null}
        </li>
      ) : null}
    </ul>
  );
}

/** Một dòng cho tester: test tự động và dựng hệ thống thử có ổn không; chi tiết từng bộ test ở phần kỹ thuật. */
function ChecksLine({ round }: { round: Pick<Round, "tests" | "deploy"> }) {
  const tests = round.tests as (Round["tests"] & { troly?: ExtensionTests; handfree?: FullTests }) | null;
  if (!tests && !round.deploy) return null;
  const parts: { name: string; ok: boolean }[] = [];
  if (tests?.pipeline) parts.push({ name: "test của thủ tục", ok: tests.pipeline.ok || !!tests.pipeline.skipped });
  if (tests?.full) parts.push({ name: "toàn bộ test", ok: tests.full.ok });
  if (tests?.extension) parts.push({ name: "test extension", ok: tests.extension.ok });
  if (tests?.troly) parts.push({ name: "test extension trợ lý", ok: tests.troly.ok });
  if (tests?.handfree) parts.push({ name: "test trợ lý", ok: tests.handfree.ok });
  if (tests?.regression) parts.push({ name: "các ca lỗi cũ đã sửa", ok: tests.regression.ok });
  if (round.deploy) parts.push({ name: "dựng hệ thống thử", ok: round.deploy.ok });
  const bad = parts.filter((p) => !p.ok);
  return (
    <p className={`at-checkline ${bad.length ? "is-bad" : "is-ok"}`} title={parts.map((p) => `${p.ok ? "✓" : "✗"} ${p.name}`).join("\n")}>
      <Icon name={bad.length ? "alert" : "check"} size={14} />
      {bad.length
        ? <span>Kiểm tra tự động chưa qua: {bad.map((p) => p.name).join(", ")}.</span>
        : <span>Kiểm tra tự động: đều qua, không làm hỏng chỗ khác.</span>}
    </p>
  );
}

function planReviewLabel(r: NonNullable<Round["planReviews"]>[number]): string {
  if (r.decision === "handoff") return r.timeout ? "Hết giờ tester chưa gửi, ca tự chuyển cho dev" : "Gửi feedback cho dev";
  if (r.claim) {
    if (r.decision === "approve") return "Dev nhận feedback, cho agent sửa";
    if (r.decision === "retry") return "Dev nhận feedback, yêu cầu lập lại kế hoạch";
    return "Dev không nhận sửa, đóng ca";
  }
  if (r.timeout) return "Hết giờ, không ai duyệt kế hoạch";
  return r.decision === "approve" ? "Đồng ý kế hoạch" : r.decision === "retry" ? "Yêu cầu lập lại kế hoạch" : "Không đồng ý kế hoạch";
}

function RoundView({ job, round, single, simple }: { job: Job; round: Round; single: boolean; simple: boolean }) {
  const retest = round.retest;
  const council = round.opinions.length + round.reviews.length;
  // Chế độ Dễ hiểu: lời giải thích đã hiện ở chỗ khác thì thẻ trong vòng không lặp lại.
  const lastDecision = [...job.rounds].reverse().find((r) => r.decision)?.decision;
  const decisionSummarized = !!round.decision && round.decision === lastDecision && explainRows(job.report ?? lastDecision).length > 0;
  const isLast = job.rounds[job.rounds.length - 1]?.n === round.n;
  const fixSummarized = (isLast && !!job.report?.fixPlain) || job.approval?.round === round.n;
  return (
    <section className="at-round" aria-label={`Vòng ${round.n}`}>
      {single ? null : <h2 className="at-round__title">Vòng {round.n}</h2>}
      <Tech simple={simple} label={`Ý kiến chi tiết của hội đồng (${council})`}>
        {round.opinions.length ? (
          <div>
            <h3 className="section-title">Ý kiến độc lập</h3>
            <div className="at-cards">{round.opinions.map((o) => <OpinionCard key={o.role} item={o} />)}</div>
          </div>
        ) : null}
        {round.debate?.skipped ? <p className="faint">{round.debate.reason}</p> : null}
        {round.reviews.length ? (
          <div>
            <h3 className="section-title">Phản biện</h3>
            <div className="at-cards">{round.reviews.map((o) => <OpinionCard key={o.role} item={o} />)}</div>
          </div>
        ) : null}
      </Tech>
      {round.planHistory?.length ? (
        <details className="at-more">
          <summary>{round.planHistory.length} kế hoạch trước đã được yêu cầu lập lại</summary>
          {round.planHistory.map((d, i) => <DecisionCard key={i} decision={d} simple={simple} />)}
        </details>
      ) : null}
      {round.decision && job.planApproval?.round !== round.n && !(job.status === "handoff" && job.handoff?.round === round.n) ? (
        <DecisionCard decision={round.decision} simple={simple} summarized={decisionSummarized}
                      shownAbove={!!job.report && job.report.reason === round.decision.reason} />
      ) : null}
      {round.planReviews?.map((r, i) => (
        <p key={`${r.revision}-${i}`} className={`at-verdict is-${r.decision}`}>
          <b>{planReviewLabel(r)}</b>
          {r.by ? <span className="faint"> · {r.by}</span> : null}
          {r.at ? <span className="faint num"> · {formatClock(r.at)}</span> : null}
          {r.note ? <span>: {r.note}</span> : null}
        </p>
      ))}
      {round.precheck ? <CheckMatrix evaluation={round.precheck} simple={simple} caption="Tiêu chí trên code trước khi sửa" /> : null}
      {round.fix ? (
        <article className="at-card">
          <header className="at-card__head">
            <strong>Sửa code</strong>
            {round.fix.repairs ? <span className="at-tag at-tag--warn">Vá lại {round.fix.repairs} lần</span> : null}
          </header>
          {simple && fixSummarized ? null : <Explain rows={explainRows(fixExplain(round.fix))} />}
          <Tech simple={simple} label="Chi tiết kỹ thuật của bản sửa">
            <p>{round.fix.summary}</p>
            {round.fix.notes ? <p className="muted">{round.fix.notes}</p> : null}
            {round.fix.patch ? <Patch patch={round.fix.patch} open={!simple} /> : null}
          </Tech>
        </article>
      ) : null}
      {simple ? <ChecksLine round={round} /> : null}
      <Tech simple={simple} label="Chi tiết từng bộ test">
        <Checks round={round} />
      </Tech>
      {round.approval ? <ApprovalNote approval={round.approval} /> : null}
      {retest ? (
        <div className="at-retest">
          <h3 className="section-title">Chạy lại với bản sửa <RunDots runs={retest.runs} total={retest.total} /></h3>
          {retest.evaluation ? <CheckMatrix evaluation={retest.evaluation} simple={simple} caption="Tiêu chí sau khi sửa" /> : null}
          <Gaps gaps={retest.formGaps} />
          {retest.phase ? <Shots job={job} phase={retest.phase} runs={retest.runs} /> : null}
          {retest.phase && job.approval?.kind !== "result" ? retest.runs.map((run) => (
            <StepTimeline key={run.n} job={job} phase={retest.phase as string} run={run} />
          )) : null}
          {round.resultReview ? <p className="faint">Kết luận trên cổng:</p> : null}
          {round.resultReview ? <ApprovalNote approval={round.resultReview} /> : null}
          {retest.regressions?.length ? (
            <div className="at-regress">
              <b className="ef-red">Field đổi giá trị ngoài dự kiến</b>
              <ul>
                {retest.regressions.map((r) => (
                  <li key={r.field}><span className="mono">{r.field}</span>: {r.before.join(" / ") || "(trống)"} → {r.after.join(" / ") || "(trống)"}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}
      {round.result && !round.result.ok ? (
        <p className="at-failed">
          <b>{round.result.kept ? "Vòng này không đạt. Code của vòng này được để lại cho người xem." : "Vòng này không đạt, đã hoàn tác."}</b>
          {" "}{round.result.reason}
        </p>
      ) : null}
    </section>
  );
}

function FieldsTab({ job }: { job: Job }) {
  const [batch, setBatch] = useState<Batch | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    setError("");
    agentApi.runs(job.id).then((data) => setBatch(data.phases.length ? toBatch(job, data.phases) : null)).catch((reason) => setError(errorText(reason)));
    // job đổi mỗi 2 giây khi đang chạy; chỉ tải lại khi có lượt mới.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job.id, job.rounds.length, job.reproduce?.runs.length, job.status]);
  useEffect(load, [load]);
  const docs = useMemo(() => jobDocs(job.id), [job.id]);
  if (error) return <ErrorNotice message={error} onRetry={load} />;
  if (!batch) return <p className="faint">Chưa có lần chạy lại nào xong.</p>;
  return <Results key={batch.id} batch={batch} docs={docs} />;
}

function LogTab({ job }: { job: Job }) {
  return (
    <ol className="at-log">
      {[...job.events].reverse().map((event, i) => (
        <li key={i} className={`is-${event.level}`}>
          <time className="num faint">{formatClock(event.t)}</time>
          {event.who ? <b>{event.who}</b> : null}
          <span>{event.text}</span>
        </li>
      ))}
    </ol>
  );
}

type Tab = "flow" | "fields" | "log";

// ---- Hội thoại (14/12/2026, người dùng chốt: giao diện kiểu trợ lý phản hồi khách hàng — hộp thư + hội thoại) ----------
// Mỗi ca là một cuộc hội thoại: phản ánh của người báo lỗi là tin đầu, trợ lý báo từng bước bằng lời thường, quyết định của
// người duyệt là tin của người đó, thẻ cần bấm (duyệt kế hoạch, duyệt bản sửa, xem kết quả, giữ ca) nằm cuối luồng, góp ý gõ ở
// ô trả lời phía dưới. Phần kỹ thuật thu vào "Xem chi tiết" của từng tin; chế độ "Kỹ thuật" vẫn là trang cũ đầy đủ.

/** Ô trả lời của hội thoại dùng chung cho thẻ đang chờ: thẻ không vẽ ô ghi chú riêng. Ngoài hội thoại thì mỗi thẻ giữ ô riêng. */
const NoteCtx = createContext<[string, (value: string) => void] | null>(null);

function useNote(): [string, (value: string) => void, boolean] {
  const shared = useContext(NoteCtx);
  const local = useState("");
  return shared ? [shared[0], shared[1], true] : [local[0], local[1], false];
}

type Layout = "chat" | "tech";
const LAYOUT_KEY = "autotest.agent.layout";

function useLayout(): [Layout, (layout: Layout) => void] {
  const [layout, setLayout] = useState<Layout>(() => {
    try {
      return window.localStorage.getItem(LAYOUT_KEY) === "tech" ? "tech" : "chat";
    } catch {
      return "chat";
    }
  });
  const change = useCallback((next: Layout) => {
    setLayout(next);
    try {
      window.localStorage.setItem(LAYOUT_KEY, next);
    } catch {
      /* chỉ giữ trong phiên */
    }
  }, []);
  return [layout, change];
}

type Who = "user" | "bot" | "person" | "system";

interface ChatMsg {
  key: string;
  who: Who;
  name?: string | null;
  at?: string | null;
  tone?: "ok" | "warn" | "bad";
  body: ReactNode;
  more?: ReactNode;
  moreLabel?: string;
}

/** Mốc vào bước `stage` lần thứ `nth` (stageLog); ca cũ không có thì không hiện giờ. */
function stageAt(job: Job, stage: string, nth = 0): string | null {
  return (job.stageLog ?? []).filter((s) => s.stage === stage)[nth]?.at ?? null;
}

function initials(name?: string | null): string {
  const parts = String(name || "").trim().split(/[\s._@-]+/).filter(Boolean);
  return (parts.length ? parts.map((p) => p[0]).join("").slice(-2) : "?").toUpperCase();
}

function Bubble({ msg }: { msg: ChatMsg }) {
  const mine = msg.who === "user" || msg.who === "person";
  const name = msg.name || (msg.who === "bot" ? "Trợ lý sửa lỗi" : msg.who === "system" ? "Hệ thống" : "Người duyệt");
  return (
    <div className={`at-msg at-msg--${msg.who}${msg.tone ? ` is-${msg.tone}` : ""}`}>
      <span className="at-msg__ava" aria-hidden="true">{msg.who === "bot" ? "AI" : msg.who === "system" ? "!" : initials(name)}</span>
      <div className="at-msg__col">
        <div className="at-msg__meta">
          <b>{name}</b>
          {msg.at ? <span className="faint num"> · {formatClock(msg.at)}</span> : null}
        </div>
        <div className={`at-msg__bubble${mine ? " is-mine" : ""}`}>
          {msg.body}
          {msg.more ? (
            <details className="at-msg__more">
              <summary>{msg.moreLabel ?? "Xem chi tiết"}</summary>
              <div className="at-msg__more-body">{msg.more}</div>
            </details>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function hasRunDetail(runs: RunBrief[], gaps?: FormGap[]): boolean {
  return !!gaps?.length || runs.some((r) => r.screenshot || r.steps?.length);
}

function RunDetail({ job, phase, runs, gaps }: { job: Job; phase: string; runs: RunBrief[]; gaps?: FormGap[] }) {
  return (
    <>
      <Gaps gaps={gaps} />
      <Shots job={job} phase={phase} runs={runs} />
      {runs.map((run) => <StepTimeline key={run.n} job={job} phase={phase} run={run} />)}
    </>
  );
}

/** Dựng luồng tin từ dữ liệu ca (không thêm dữ liệu mới ở dịch vụ). */
const seconds = (ms: number) => Math.round(ms / 100) / 10;

/** Thời gian người dùng chờ backend: lượt gốc + từng lần chạy lại, số quá ngưỡng tô đỏ (lỗi chậm, ngưỡng 60 giây). */
function WaitLine({ original, runs }: { original?: RequestInfo["timing"]; runs: RunBrief[] }) {
  const limit = original?.thresholdS ?? 60;
  const each = runs.filter((r) => r.status !== "error")
    .map((r) => ({ n: r.n, ms: r.timing?.waitMs ?? r.ms ?? null }))
    .filter((r): r is { n: number; ms: number } => typeof r.ms === "number");
  if (original?.waitMs == null && !each.length) return null;
  const slow = (ms: number) => ms > limit * 1000;
  return (
    <p className="faint">
      Thời gian chờ:{" "}
      {original?.waitMs != null ? (
        <>lượt gốc <b className={slow(original.waitMs) ? "ef-red" : undefined}>{seconds(original.waitMs)} giây</b>{each.length ? " · " : ""}</>
      ) : null}
      {each.length ? (
        <>
          chạy lại{" "}
          {each.map((r, i) => (
            <span key={r.n}>{i ? ", " : ""}<b className={slow(r.ms) ? "ef-red" : undefined}>{seconds(r.ms)}</b></span>
          ))}{" "}giây
        </>
      ) : null}
      {" "}(chậm khi quá {limit} giây)
    </p>
  );
}

function chatThread(job: Job): ChatMsg[] {
  const msgs: ChatMsg[] = [];
  const runs = job.settings.runs;
  const attach = job.settings.kind === "attach";
  const verb = attach ? "đính" : "điền";
  const account = job.case.account;
  const running = job.status === "queued" || job.status === "running";
  const many = job.rounds.length > 1;

  msgs.push({
    key: "ask", who: "user", name: job.createdBy || "Người báo lỗi", at: job.createdAt,
    body: (
      <>
        <p className="at-msg__text">{job.description}</p>
        <div className="at-msg__chips">
          <span className="mono">{job.requestId}</span>
          {job.case.label ? <span>{job.case.label}</span> : null}
          {account ? <span>{account.username}{account.xa ? ` · ${account.xa}` : ""}{account.tinh ? `, ${account.tinh}` : ""}</span> : null}
          <span>{job.settings.target === "troly" ? "Trợ lý hồ sơ" : "Auto Fill"} · {attach ? "đính kèm" : "điền tờ khai"}</span>
        </div>
      </>
    ),
  });
  msgs.push({
    key: "ack", who: "bot", at: job.stageLog?.[0]?.at ?? null,
    body: job.settings.reproduce
      ? <p>Đã nhận phản ánh. Em lấy giấy tờ của hồ sơ này rồi {verb} lại {runs} lần để xem lỗi có lặp lại không.</p>
      : <p>Đã nhận phản ánh. Em đọc hồ sơ và nhật ký theo dõi trên Chrome để tìm lỗi; sửa xong em {verb} lại {runs} lần để kiểm.</p>,
  });

  const rep = job.reproduce;
  if (rep) {
    const bad = rep.runs.filter((r) => r.status === "error").length;
    msgs.push({
      key: "rep", who: "bot", at: stageAt(job, "reproduce"),
      body: (
        <>
          <p>{verb[0].toUpperCase() + verb.slice(1)} lại {rep.total} lần với code hiện tại <RunDots runs={rep.runs} total={rep.total} /></p>
          {bad ? <p className="ef-red">{bad} lần chạy lỗi giữa chừng.</p> : null}
          <WaitLine original={job.case.timing} runs={rep.runs} />
          {rep.coverage ? (
            <p className={rep.faithful === false ? "ef-red" : "faint"}>
              Ra {rep.coverage.matched}/{rep.coverage.original} {attach ? "ô đính kèm" : "ô"} của lượt gốc.
            </p>
          ) : null}
        </>
      ),
      more: hasRunDetail(rep.runs, rep.formGaps) ? <RunDetail job={job} phase="reproduce" runs={rep.runs} gaps={rep.formGaps} /> : undefined,
      moreLabel: "Xem từng lần chạy",
    });
  }

  for (const round of job.rounds) {
    const nth = round.n - 1;
    const tag = many ? `Vòng ${round.n}. ` : "";
    const waitingHere = (running && job.planApproval?.round === round.n) || (job.status === "handoff" && job.handoff?.round === round.n);
    const council = [...round.opinions, ...round.reviews];
    if (council.length) {
      const counted: Record<string, number> = {};
      for (const o of round.opinions) if (o.cause && !o.error) counted[o.cause] = (counted[o.cause] ?? 0) + 1;
      const top = Object.entries(counted).sort((a, b) => b[1] - a[1])[0];
      msgs.push({
        key: `m${round.n}`, who: "bot", at: stageAt(job, "meeting", nth),
        body: (
          <p>
            {tag}{round.opinions.length} AI đã phân tích{round.reviews.length ? " rồi phản biện nhau" : ""}.
            {top ? <> Đa số cho rằng: <b>{CAUSE_PLAIN[top[0]] ?? CAUSES[top[0]] ?? top[0]}</b></> : null}
          </p>
        ),
        more: (
          <>
            <div className="at-cards">{council.map((o, i) => <OpinionCard key={`${o.role}-${i}`} item={o} />)}</div>
            {round.debate?.skipped ? <p className="faint">{round.debate.reason}</p> : null}
          </>
        ),
        moreLabel: "Xem ý kiến từng AI",
      });
    }
    if (round.decision && !waitingHere) {
      const d = round.decision;
      msgs.push({
        key: `d${round.n}`, who: "bot", at: stageAt(job, "arbiter", nth),
        body: (
          <>
            <p><b>{tag}Kết luận: {DECISIONS[d.decision]}</b></p>
            <Explain rows={explainRows(d, fixLabelOf(d.decision))} />
            {round.precheck ? <p className="faint">Code hiện tại đúng {round.precheck.passed}/{round.precheck.total} lần theo tiêu chí kiểm.</p> : null}
          </>
        ),
        more: (
          <>
            <DecisionCard decision={d} simple={false} />
            {round.planHistory?.length ? <p className="faint">{round.planHistory.length} kế hoạch trước đã được yêu cầu lập lại.</p> : null}
            {round.precheck ? <CheckMatrix evaluation={round.precheck} caption="Tiêu chí trên code trước khi sửa" /> : null}
          </>
        ),
        moreLabel: "Xem kế hoạch kỹ thuật",
      });
    }
    round.planReviews?.forEach((r, i) => {
      msgs.push({
        key: `pr${round.n}-${i}`, who: r.timeout ? "system" : "person", name: r.by, at: r.at,
        body: <p><b>{planReviewLabel(r)}</b>{r.note ? <>: {r.note}</> : null}</p>,
      });
    });
    if (round.fix) {
      const files = round.fix.files?.length ?? 0;
      msgs.push({
        key: `f${round.n}`, who: "bot", at: stageAt(job, "fix", nth),
        body: (
          <>
            <p>{tag}Em đã sửa xong{files ? ` (${files} tệp)` : ""}{round.fix.repairs ? `, vá thêm ${round.fix.repairs} lần sau khi test đỏ` : ""}.</p>
            <Explain rows={explainRows(fixExplain(round.fix))} />
          </>
        ),
        more: round.fix.patch ? (
          <>
            {round.fix.summary ? <p className="muted">{round.fix.summary}</p> : null}
            <PatchFiles patch={round.fix.patch} />
          </>
        ) : undefined,
        moreLabel: "Xem bản sửa",
      });
    }
    if (round.tests) {
      msgs.push({
        key: `t${round.n}`, who: "bot", at: stageAt(job, "test", nth),
        body: <ChecksLine round={round} />, more: <Checks round={round} />, moreLabel: "Xem từng bộ test",
      });
    }
    if (round.approval) {
      msgs.push({
        key: `a${round.n}`, who: round.approval.timeout ? "system" : "person", name: round.approval.by, at: round.approval.at,
        body: (
          <p>
            <b>{round.approval.timeout ? "Hết giờ, không ai duyệt bản sửa" : VERDICT_LABEL[round.approval.decision]}</b>
            {round.approval.note ? <>: {round.approval.note}</> : null}
          </p>
        ),
      });
    }
    if (round.deploy) {
      msgs.push({
        key: `dp${round.n}`, who: "bot", tone: round.deploy.ok ? undefined : "bad", at: stageAt(job, "deploy", nth),
        body: <p>{round.deploy.ok ? "Đã dựng hệ thống thử với bản sửa." : `Dựng hệ thống thử lỗi${round.deploy.step ? ` ở bước ${round.deploy.step}` : ""}.`}</p>,
      });
    }
    const retest = round.retest;
    if (retest) {
      const ev = retest.evaluation;
      msgs.push({
        key: `r${round.n}`, who: "bot", tone: ev ? (ev.allPass ? "ok" : "bad") : undefined, at: stageAt(job, "retest", nth),
        body: (
          <>
            <p>{tag}{verb[0].toUpperCase() + verb.slice(1)} lại {retest.total} lần với bản sửa <RunDots runs={retest.runs} total={retest.total} /></p>
            {ev ? <p>Theo tiêu chí: đúng <b className={ev.allPass ? "lab-ok" : "ef-red"}>{ev.passed}/{ev.total}</b> lần.</p> : null}
            <WaitLine original={job.case.timing} runs={retest.runs} />
            {retest.regressions?.length ? (
              <p className="ef-red">Ô đổi giá trị ngoài dự kiến: {retest.regressions.map((r) => r.field).join(", ")}</p>
            ) : null}
          </>
        ),
        more: ev || hasRunDetail(retest.runs, retest.formGaps) ? (
          <>
            {ev ? <CheckMatrix evaluation={ev} caption="Tiêu chí sau khi sửa" /> : null}
            {retest.phase ? <RunDetail job={job} phase={retest.phase} runs={retest.runs} gaps={retest.formGaps} /> : null}
          </>
        ) : undefined,
        moreLabel: "Xem kết quả từng lần",
      });
    }
    if (round.resultReview) {
      msgs.push({
        key: `rv${round.n}`, who: round.resultReview.timeout ? "system" : "person", name: round.resultReview.by, at: round.resultReview.at,
        body: (
          <p>
            <b>{round.resultReview.timeout ? "Hết giờ, không ai xem kết quả trên cổng" : `Kết luận trên cổng: ${VERDICT_LABEL[round.resultReview.decision].toLowerCase()}`}</b>
            {round.resultReview.note ? <>: {round.resultReview.note}</> : null}
          </p>
        ),
      });
    }
    if (round.result && !round.result.ok && round.result.reason) {
      msgs.push({
        key: `x${round.n}`, who: "bot", tone: "warn",
        body: <p>{tag}Chưa đạt: {round.result.reason}{round.result.kept ? " Code của vòng này được để lại để anh xem." : ""}</p>,
      });
    }
  }

  if (job.handoff && job.status !== "handoff") {
    msgs.push({
      key: "handoff", who: job.handoff.auto ? "system" : "person", name: job.handoff.by, at: job.handoff.at,
      body: <p><b>Feedback cho dev</b>{job.handoff.note ? <>: {job.handoff.note}</> : " (quá giờ, ca tự chuyển dev)"}</p>,
    });
  }

  if (job.report) {
    const tone = OUTCOMES[job.report.outcome]?.tone;
    msgs.push({
      key: "end", who: "bot", at: job.report.finishedAt, tone: tone === "ok" || tone === "warn" || tone === "bad" ? tone : undefined,
      body: (
        <>
          <p><OutcomeTag outcome={job.report.outcome} /> {outcomePlain(job.report.outcome, runs)}</p>
          {job.report.fixPlain || job.report.fixWhy ? <Explain rows={explainRows({ fixPlain: job.report.fixPlain, fixWhy: job.report.fixWhy })} /> : null}
        </>
      ),
      more: job.report.reason ? <p className="muted">{job.report.reason}</p> : undefined,
      moreLabel: "Lý do chi tiết",
    });
  } else if (job.status === "failed") {
    msgs.push({ key: "end", who: "system", tone: "bad", body: <p>Ca dừng vì lỗi hệ thống{job.error ? `: ${job.error}` : "."} Báo người phát triển kèm mã ca.</p> });
  } else if (job.status === "stopped") {
    msgs.push({ key: "end", who: "system", body: <p>Ca đã dừng, mọi thay đổi đã hoàn tác.</p> });
  }

  const fix = job.fix;
  if (fix?.reverted) {
    msgs.push({ key: "fix", who: "system", body: <p>Bản sửa đã được hoàn tác{fix.keptFiles?.length ? `; giữ nguyên ${fix.keptFiles.join(", ")} vì đã bị sửa tiếp` : ""}.</p> });
  } else if (fix && !fix.reverting && !running) {
    const where = `khu làm việc luồng ${(job.slot ?? 0) + 1}`;
    msgs.push({
      key: "fix", who: "bot", tone: fix.unverified ? "warn" : undefined,
      body: fix.unverified ? (
        <p>Code vòng {fix.round} chưa đạt nhưng được để lại ở {where} cho anh xem, chưa build. Không dùng thì bấm Hoàn tác bản sửa.</p>
      ) : fix.pushes?.length ? (
        <>
          <p>Bản sửa đã đẩy lên nhánh riêng của ca:</p>
          <ul className="at-msg__list">
            {fix.pushes.map((p) => (
              <li key={p.component}>
                <b>{p.component}</b>{" "}
                {p.error ? <span className="ef-red">không đẩy được: {p.error}</span>
                  : p.compare ? <a href={p.compare} target="_blank" rel="noreferrer">Mở PR vào {p.base}</a>
                  : <code>{p.branch}</code>}
              </li>
            ))}
          </ul>
        </>
      ) : fix.git ? (
        <p>Bản sửa đã commit lên nhánh <code>{fix.git.branch}</code>, main không đổi.</p>
      ) : (
        <p>Bản sửa đang nằm ở {job.workspace ? where : "thư mục làm việc"} ({fix.files.map((f) => f.path).join(", ")}). Bấm Tải patch để giữ.</p>
      ),
    });
  }
  if (job.warnings.length) {
    msgs.push({
      key: "warn", who: "system", tone: "warn",
      body: <p>{job.warnings.length === 1 ? job.warnings[0] : `${job.warnings.length} cảnh báo trong lúc chạy.`}</p>,
      more: job.warnings.length > 1 ? <ul className="at-msg__list">{job.warnings.map((w) => <li key={w}>{w}</li>)}</ul> : undefined,
      moreLabel: "Xem cảnh báo",
    });
  }
  return msgs;
}

interface SendAction {
  label: string;
  /** Lý do không gửi được (vd hết lượt làm lại); null = gửi được khi có chữ. */
  blocked: string | null;
  run: (note: string) => Promise<Job>;
}

/** Nút gửi của ô trả lời: gửi góp ý cho thẻ đang chờ (lập lại kế hoạch / làm lại bản sửa / chưa đạt trên cổng / feedback cho dev). */
function sendActionOf(job: Job, role: AgentRole): SendAction | null {
  const running = job.status === "running";
  const dev = role === "dev";
  const plan = job.planApproval;
  if (running && plan) {
    if (!dev) {
      return { label: "Gửi feedback cho dev", blocked: null,
        run: async (note) => ({ ...(await agentApi.plan(job.id, { round: plan.round, revision: plan.revision, decision: "handoff", note })), planApproval: null }) };
    }
    return { label: "Gửi góp ý, lập lại kế hoạch", blocked: plan.canRevise ? null : "Đã hết lượt lập lại trong vòng này",
      run: async (note) => ({ ...(await agentApi.plan(job.id, { round: plan.round, revision: plan.revision, decision: "retry", note })), planApproval: null }) };
  }
  if (job.status === "handoff" && job.handoff && dev) {
    return { label: "Nhận, lập lại kế hoạch theo ghi chú", blocked: job.handoff.canRevise ? null : "Đã hết lượt lập lại trong vòng này",
      run: (note) => agentApi.claim(job.id, { decision: "retry", note }) };
  }
  const approval = job.approval;
  if (running && approval && dev) {
    const result = approval.kind === "result";
    return {
      label: result ? (approval.lastRound ? "Chưa đạt, kết thúc và để lại code" : "Chưa đạt, làm lại theo ghi chú") : "Không đồng ý, làm lại theo góp ý",
      blocked: result || approval.canRetry ? null : "Đây là vòng cuối",
      run: async (note) => ({ ...(await agentApi.approve(job.id, { round: approval.round, decision: "retry", note })), approval: null }),
    };
  }
  return null;
}

const openAgentJob = (id: string) => navigate(`/agent/${encodeURIComponent(id)}`);

/** Các ca cùng hội thoại (sửa tiếp, 14/12/2026): bấm để mở ca trước / sau; code của ca sau cộng dồn bản sửa đạt của ca trước. */
function ThreadBar({ job }: { job: Job }) {
  const rows = job.threadJobs ?? [];
  if (rows.length < 2) return null;
  const at = rows.findIndex((row) => row.id === job.id);
  return (
    <details className="at-threadbar" open={rows.length <= 4}>
      <summary>
        <Icon name="list" size={14} /> Hội thoại gồm <b className="num">{rows.length}</b> ca · đang xem ca thứ <b className="num">{at + 1}</b>
        <span className="faint"> · code cộng dồn bản sửa đạt của các ca trước</span>
      </summary>
      <ol className="at-threadbar__list">
        {rows.map((row) => (
          <li key={row.id} className={row.id === job.id ? "is-current" : undefined}>
            {row.id === job.id ? <b className="at-clip">{row.label || row.requestId}</b> : (
              <button type="button" className="at-link at-clip" onClick={() => openAgentJob(row.id)}>{row.label || row.requestId}</button>
            )}
            <span className="mono faint">{row.requestId}</span>
            {row.outcome ? <OutcomeTag outcome={row.outcome} /> : <StatusTag status={row.status} stage="" role="dev" />}
            {row.fixed ? <span className="at-threadbar__fixed">đã cộng dồn bản sửa</span> : null}
            <span className="faint at-threadbar__desc">{row.description}</span>
          </li>
        ))}
      </ol>
    </details>
  );
}

/** Ca đã xong: thẻ sửa tiếp một req khác ngay trong hội thoại này (trợ lý hiện khi anh bảo sửa req ở ô trò chuyện). Ca mới giữ cài
 * đặt của ca này, code cộng dồn bản sửa đạt. */
function NextForm({ job, initialRequest = "", initialDescription = "" }: { job: Job; initialRequest?: string; initialDescription?: string }) {
  const [requestId, setRequestId] = useState(initialRequest);
  const [text, setText] = useState(initialDescription);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const req = requestId.trim();
  const words = text.trim();
  const problem = !req ? "Nhập mã req" : !/^[A-Za-z0-9_-]{4,64}$/.test(req) ? "Mã req không hợp lệ"
    : words.length < 5 ? "Mô tả lỗi ít nhất 5 ký tự" : null;
  const kept = job.fix && !job.fix.reverted && !job.fix.unverified;
  const send = async () => {
    if (problem || busy) return;
    setBusy(true);
    setError("");
    try {
      const created = await agentApi.next(job.id, { requestId: req, description: words });
      openAgentJob(created.id);
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="panel at-nextform">
      <p className="at-nextform__title"><b>Sửa tiếp req khác</b></p>
      <p className="faint at-composer__note">
        Ca mới nằm trong hội thoại này{kept ? ", code bắt đầu từ bản sửa đạt của ca này (cộng dồn)." : "."}
      </p>
      <input className="input mono" placeholder="Mã req, vd req_..." value={requestId} maxLength={64} autoFocus={!initialRequest}
             onChange={(event) => setRequestId(event.target.value)} aria-label="Mã req sửa tiếp" />
      <textarea className="input" rows={2} maxLength={4000} placeholder="Mô tả lỗi của req này… (Ctrl+Enter để gửi)"
                value={text} onChange={(event) => setText(event.target.value)} aria-label="Mô tả lỗi" autoFocus={!!initialRequest}
                onKeyDown={(event) => { if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); void send(); } }} />
      {error ? <p className="form-error" role="alert">{error}</p> : null}
      <div className="at-nextform__foot">
        <button className="btn btn--primary" type="button" disabled={!!problem || busy} title={problem ?? undefined} onClick={() => void send()}>
          {busy ? <Spinner label="Đang tạo" /> : <><Icon name="chevron-right" size={14} /> Sửa tiếp</>}
        </button>
      </div>
    </div>
  );
}

// ---- ô trò chuyện tự do của trợ lý (15/12/2026) ----------------------------------------------------------------------------
// Ở khung Phản ánh mới và ở hội thoại đã xong: hỏi tình trạng máy chủ (lag, backend, Docker, ca đang chạy), bảo sửa req thì trợ lý
// hiện thẻ form sửa req; trả lời xong hỏi lại làm gì tiếp. Trả lời theo luật, không gọi agent (không tốn lượt Claude).

type AssistantMsg = { id: number; who: "user" | "bot"; body: ReactNode; actions?: boolean; card?: boolean };
type AssistantAction = "status" | "fix" | "running";
/** Trả lời của nơi dùng khi người dùng muốn sửa req: body = nội dung tin, card = vẽ như thẻ (form), focus = trả con trỏ về ô chat. */
export type FixReply = { body: ReactNode; card?: boolean; actions?: boolean; focus?: boolean };

const ASSISTANT_ACTIONS: { key: AssistantAction; label: string; icon: "refresh" | "plus" | "play" }[] = [
  { key: "status", label: "Kiểm tra server", icon: "refresh" },
  { key: "fix", label: "Sửa một req", icon: "plus" },
  { key: "running", label: "Xem ca đang chạy", icon: "play" },
];

const REQ_RE = /\breq_[a-z0-9]{6,}\b/i;
const fold = (text: string) => text.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/gi, "d").toLowerCase();

function assistantIntent(text: string): AssistantAction | "hello" | "help" | null {
  const t = fold(text);
  if (REQ_RE.test(text)) return "fix";
  if (/\b(server|may chu|lag|cham|treo|tinh trang|suc khoe|health|backend|ocr|llm|model|song khong|on khong|kiem tra|check)\b/.test(t)) return "status";
  if (/\b(dang chay|xep hang|hang cho|bao nhieu ca|luong)\b/.test(t)) return "running";
  if (/\b(sua|loi|req|ho so|tao ca|phan anh|fix)\b/.test(t)) return "fix";
  if (/\b(chao|hello|hi|alo)\b/.test(t)) return "hello";
  if (/\b(giup|huong dan|lam duoc gi|help)\b/.test(t)) return "help";
  return null;
}

const SERVICE_GROUPS = [["backend", "Backend"], ["ocr", "OCR"], ["llm", "LLM"]] as const;
const probeSeconds = (ms: number) => `${(ms / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} giây`;

function StatusReply({ status, ms }: { status: ServerStatus; ms: number }) {
  const down = status.services.filter((s) => !s.ok).length;
  const head = down ? `Hệ thống trợ lý nhân dân có ${down} máy không trả lời.`
    : status.slow.length ? "Hệ thống trợ lý nhân dân đang chậm." : "Hệ thống trợ lý nhân dân bình thường, không thấy lag.";
  return (
    <>
      <p><b className={down ? "is-bad" : status.slow.length ? "is-warn" : "is-ok"}>{head}</b></p>
      {status.slow.length ? <ul className="at-chat__list">{status.slow.map((note) => <li key={note}>{note}</li>)}</ul> : null}
      {SERVICE_GROUPS.map(([group, label]) => {
        const items = status.services.filter((s) => s.group === group);
        if (!items.length) return status.missing.includes(label) ? <p key={group} className="faint">{label}: chưa cấu hình địa chỉ trong .env backend.</p> : null;
        return (
          <div key={group}>
            <p><b>{label}</b></p>
            <ul className="at-chat__list">
              {items.map((s) => (
                <li key={`${s.name}-${s.host}`}>
                  {s.name} <span className="faint">({s.host})</span>:{" "}
                  {s.ok ? <span className={s.slow ? "is-warn" : undefined}>trả lời sau <b className="num">{probeSeconds(s.ms)}</b>{s.slow ? ", chậm" : ""}{s.detail ? ` · ${s.detail}` : ""}</span>
                    : <span className="is-bad">không trả lời sau {probeSeconds(s.ms)}{s.detail ? ` (${s.detail})` : ""}</span>}
                </li>
              ))}
            </ul>
          </div>
        );
      })}
      <p className="faint">Kiểm tra mất {probeSeconds(status.tookMs)} (cả đường về {probeSeconds(ms)}) · {formatDateTime(status.checkedAt)}</p>
    </>
  );
}

/** Ô trò chuyện tự do: trả về các tin (đặt cuối luồng hội thoại) và ô soạn (đặt ở đáy khung). */
export function useAssistantChat({ onFix, onShowRunning, composerClass = "" }: {
  onFix: (requestId: string, description: string) => FixReply; onShowRunning?: () => void; composerClass?: string;
}): { messages: ReactNode; composer: ReactNode } {
  const [msgs, setMsgs] = useState<AssistantMsg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [checked, setChecked] = useState(false);
  const nextId = useRef(1);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  const push = useCallback((msg: Omit<AssistantMsg, "id">) => setMsgs((list) => [...list, { ...msg, id: nextId.current++ }]), []);
  useEffect(() => { if (msgs.length) end.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [msgs.length, busy]);

  const checkServer = async () => {
    setBusy(true);
    setChecked(true);
    const started = performance.now();
    try {
      const status = await agentApi.serverStatus();
      push({ who: "bot", body: <StatusReply status={status} ms={Math.round(performance.now() - started)} />, actions: true });
    } catch (reason) {
      const old = reason instanceof ApiError && reason.status === 404;
      push({
        who: "bot", actions: true,
        body: old
          ? <p>Dịch vụ agent đang chạy bản cũ, chưa có mục kiểm tra hệ thống trợ lý nhân dân. Khởi động lại dịch vụ bằng code mới rồi hỏi lại em.</p>
          : <p><b className="is-bad">Không hỏi được dịch vụ agent</b> sau {Math.round(performance.now() - started)} ms: {errorText(reason)}</p>,
      });
    } finally {
      setBusy(false);
    }
  };

  const act = (action: AssistantAction | "hello" | "help" | null, raw = "") => {
    if (action === "fix") {
      const req = raw.match(REQ_RE)?.[0] ?? "";
      const description = req ? raw.replace(req, "").replace(/^[\s,:;.\-–]+|[\s,:;.\-–]+$/g, "") : "";
      const reply = onFix(req, description);
      push({ who: "bot", body: reply.body, card: reply.card, actions: reply.actions });
      if (reply.focus) input.current?.focus();
      return;
    }
    if (action === "status") { void checkServer(); return; }
    if (action === "running" && onShowRunning) {
      onShowRunning();
      push({ who: "bot", actions: true, body: <p>Em đã lọc hộp thư bên trái sang mục <b>Đang chạy</b>. Bấm vào một ca để xem trợ lý đang làm tới đâu.</p> });
      return;
    }
    push({
      who: "bot", actions: true,
      body: <p>{action === "hello" ? "Chào anh. " : action === "help" ? "" : "Em chưa hiểu ý anh. "}Em làm được: kiểm tra hệ thống trợ lý nhân dân có lag
        không (backend trợ lý nhân dân, các máy OCR, các máy LLM), sửa một req (dán mã req kèm mô tả lỗi), mở danh sách ca đang chạy. Anh muốn làm gì?</p>,
    });
  };

  const send = () => {
    const value = text.trim();
    if (!value || busy) return;
    push({ who: "user", body: <p>{value}</p> });
    setText("");
    act(assistantIntent(value), value);
  };
  const pick = (action: AssistantAction) => {
    if (busy) return;
    push({ who: "user", body: <p>{ASSISTANT_ACTIONS.find((a) => a.key === action)!.label}</p> });
    act(action);
  };
  const choices = ASSISTANT_ACTIONS.filter((a) => a.key !== "running" || onShowRunning);
  const lastBot = [...msgs].reverse().find((m) => m.who === "bot");
  const chips = (ghost: boolean) => choices.map((a) => (
    <button key={a.key} type="button" className={`btn btn--sm${ghost ? " btn--ghost" : ""}`} disabled={busy} onClick={() => pick(a.key)}>
      <Icon name={a.icon} size={13} /> {a.key === "status" && checked ? "Kiểm tra lại server" : a.label}
    </button>
  ));

  const messages = (
    <>
      {msgs.map((m) => (
        <div key={m.id} className={`at-msg at-msg--${m.who}${m.card ? " at-msg--card" : ""}`}>
          <span className="at-msg__ava" aria-hidden="true">{m.who === "bot" ? "AI" : "Tôi"}</span>
          <div className="at-msg__col">
            {m.card ? m.body : <div className={`at-msg__bubble${m.who === "user" ? " is-mine" : ""}`}>{m.body}</div>}
            {m.actions && m === lastBot && !busy ? (
              <div className="at-chat__actions" role="group" aria-label="Làm gì tiếp">
                <span className="faint">Anh muốn làm gì tiếp?</span>
                {chips(false)}
              </div>
            ) : null}
          </div>
        </div>
      ))}
      {busy ? (
        <div className="at-msg at-msg--bot at-msg--typing">
          <span className="at-msg__ava" aria-hidden="true">AI</span>
          <div className="at-msg__col"><div className="at-msg__bubble"><p><span className="at-typing" aria-hidden="true"><i /><i /><i /></span>
            Đang kiểm tra máy chủ…</p></div></div>
        </div>
      ) : null}
      <div ref={end} />
    </>
  );
  const composer = (
    <div className={`at-composer ${composerClass}`.trim()}>
      <div className="at-composer__stack">
        {msgs.length ? null : <div className="at-chat__actions">{chips(true)}</div>}
        <textarea ref={input} className="input at-composer__input" rows={1} maxLength={2000}
                  placeholder="Hỏi trợ lý: server có lag không? · hoặc dán req_… kèm mô tả lỗi (Enter để gửi, Shift+Enter xuống dòng)"
                  value={text} onChange={(event) => setText(event.target.value)}
                  onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(); } }} />
      </div>
      <button className="btn btn--primary at-composer__send" type="button" disabled={!text.trim() || busy} onClick={send}>
        <Icon name="chevron-right" size={14} /> Gửi
      </button>
    </div>
  );
  return { messages, composer };
}

function Composer({ job, role, busy, note, setNote, onSend }: {
  job: Job; role: AgentRole; busy: boolean; note: string; setNote: (value: string) => void; onSend: (action: SendAction) => void;
}) {
  const action = sendActionOf(job, role);
  const text = note.trim();
  const live = job.status === "queued" || job.status === "running" || job.status === "handoff";
  const placeholder = action
    ? "Ghi góp ý cho trợ lý… (Ctrl+Enter để gửi)"
    : live ? "Trợ lý đang xử lý, sẽ hỏi anh khi cần duyệt." : "Ca đã kết thúc.";
  const send = () => { if (action && text && !action.blocked && !busy) onSend(action); };
  return (
    <div className="at-composer">
      <textarea
        className="input at-composer__input"
        rows={2}
        maxLength={3000}
        disabled={!action}
        placeholder={placeholder}
        value={action ? note : ""}
        onChange={(event) => setNote(event.target.value)}
        onKeyDown={(event) => { if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); send(); } }}
      />
      <button
        className="btn btn--primary at-composer__send"
        type="button"
        disabled={!action || !text || !!action.blocked || busy}
        title={action?.blocked ?? (!text ? "Ghi góp ý trước" : undefined)}
        onClick={send}
      >
        <Icon name="chevron-right" size={14} /> {action ? action.label : "Gửi"}
      </button>
    </div>
  );
}

function ChatView({ job, role, me, acting, vnc, act, setError, onShowRunning }: {
  job: Job; role: AgentRole; me: { username?: string } | null; acting: boolean; vnc: boolean;
  act: (run: () => Promise<Job>) => Promise<void>; setError: (text: string) => void; onShowRunning?: () => void;
}) {
  // Ca đã xong (không còn việc chờ người, không đang chạy / hoàn tác): ô trò chuyện tự do thay ô góp ý; bảo sửa req thì trợ lý hiện
  // thẻ form sửa tiếp req khác trong hội thoại (15/12/2026).
  const ended = !sendActionOf(job, role) && !["queued", "running", "handoff"].includes(job.status) && !job.fix?.reverting;
  const chat = useAssistantChat({
    onShowRunning,
    onFix: (requestId, description) => {
      const next = job.threadNext;
      if (next) {
        return { actions: true, body: <><p>Hội thoại này đã sửa tiếp ở ca sau, sửa req khác ở ca đó.</p>
          <p><button className="btn btn--sm btn--primary" type="button" onClick={() => openAgentJob(next)}>Mở ca sửa tiếp <Icon name="chevron-right" size={13} /></button></p></> };
      }
      return { card: true, body: <NextForm job={job} initialRequest={requestId} initialDescription={description} /> };
    },
  });
  const [note, setNote] = useState("");
  const thread = useMemo(() => chatThread(job), [job]);
  const scroller = useRef<HTMLDivElement | null>(null);
  const running = job.status === "queued" || job.status === "running";
  const dev = role === "dev";
  const mine = !!me?.username && job.createdBy === me.username;
  const canStop = running && (dev || (mine && !job.handoff?.claim));
  const lastEvent = job.events[job.events.length - 1];
  const waiting = !!job.hold || !!job.human || !!job.planApproval || !!job.approval || job.status === "handoff";
  // Thẻ đang chờ đổi (vòng / lần lập lại / loại thẻ) thì xoá góp ý cũ.
  const pendingKey = `${job.planApproval?.round}-${job.planApproval?.revision}-${job.approval?.round}-${job.approval?.kind}-${job.status}`;
  useEffect(() => { setNote(""); }, [pendingKey]);
  // Tin mới tới thì cuộn xuống cuối như khung chat; người đang kéo lên đọc thì không giật.
  const count = thread.length + (waiting ? 1 : 0);
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    if (el.scrollHeight - el.scrollTop - el.clientHeight < 240) el.scrollTop = el.scrollHeight;
  }, [count]);
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [job.id]);

  const card = (key: string, body: ReactNode) => (
    <div key={key} className="at-msg at-msg--bot at-msg--card">
      <span className="at-msg__ava" aria-hidden="true">AI</span>
      <div className="at-msg__col">{body}</div>
    </div>
  );

  return (
    <NoteCtx.Provider value={[note, setNote]}>
      <div className="at-chat">
        <div className="at-chat__thread" ref={scroller} aria-live="polite">
          <ThreadBar job={job} />
          <WatchPanel job={job} />
          {thread.map((msg) => <Bubble key={msg.key} msg={msg} />)}
          {job.hold && running ? card("hold", (
            <HoldBox key={job.hold.id} job={job} canAct={canStop} busy={acting}
              onPick={(action) => void act(async () => ({ ...(await agentApi.resume(job.id, { holdId: job.hold?.id ?? "", action })), hold: null }))} />
          )) : null}
          {job.human ? card("human", (
            <HumanWait job={job} busy={acting} vnc={vnc} onError={setError}
              onReady={() => void act(async () => ({ ...(await agentApi.ready(job.id)), human: null }))} />
          )) : null}
          {job.planApproval && job.status === "running" ? card("plan", (
            <PlanBox key={`plan-${job.planApproval.round}-${job.planApproval.revision}`} job={job} role={role} canReject={dev || mine} busy={acting} simple
              onDecide={(decision, text) => void act(async () => ({
                ...(await agentApi.plan(job.id, { round: job.planApproval?.round ?? 0, revision: job.planApproval?.revision ?? 0, decision, note: text })),
                planApproval: null,
              }))} />
          )) : null}
          {job.status === "handoff" ? card("handoff", (
            <HandoffBox key={`handoff-${job.handoff?.round ?? 0}`} job={job} role={role} busy={acting} simple
              onClaim={(decision, text) => void act(() => agentApi.claim(job.id, { decision, note: text }))} />
          )) : null}
          {job.approval && job.status === "running" ? card("approve", (
            <ApprovalBox key={`${job.approval.round}-${job.approval.kind}`} job={job} role={role} busy={acting} simple
              onDecide={(decision, text) => void act(async () => ({
                ...(await agentApi.approve(job.id, { round: job.approval?.round ?? 0, decision, note: text })),
                approval: null,
              }))} />
          )) : null}
          {running && !waiting ? (
            <div className="at-msg at-msg--bot at-msg--typing">
              <span className="at-msg__ava" aria-hidden="true">AI</span>
              <div className="at-msg__col">
                <div className="at-msg__bubble">
                  <p>
                    <span className="at-typing" aria-hidden="true"><i /><i /><i /></span>
                    {job.status === "queued"
                      ? (job.queuePos ? `Đang xếp hàng thứ ${job.queuePos}, có ca xong là tới lượt.` : "Đang chờ một luồng rảnh.")
                      : `${job.pauseRequest ? "Sẽ tạm dừng khi xong bước này. " : ""}${stagePlain(job.stage, job.settings.runs)}`}
                  </p>
                  {job.status === "running" && lastEvent ? <p className="faint at-msg__event">{lastEvent.who ? `${lastEvent.who}: ` : ""}{lastEvent.text}</p> : null}
                  {job.status === "running" ? <LiveTiming job={job} /> : null}
                </div>
              </div>
            </div>
          ) : null}
          {ended ? chat.messages : null}
        </div>
        {ended ? chat.composer : (
          <Composer job={job} role={role} busy={acting} note={note} setNote={setNote}
            onSend={(action) => void act(() => action.run(note.trim()))} />
        )}
      </div>
    </NoteCtx.Provider>
  );
}

export default function JobDetail({ id, onBack, onShowRunning }: { id: string; onBack: () => void; onShowRunning?: () => void }) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<Tab>("flow");
  const [acting, setActing] = useState(false);
  const [view, setView] = useView();
  const [layout, setLayout] = useLayout();
  const simple = view === "simple";
  const me = useAgentMe();
  // Dịch vụ bản cũ (chưa chia vai) hoặc chưa tải xong: như trước, mọi nút hiện (dịch vụ vẫn tự chặn theo vai).
  const role = me?.role ?? "dev";
  const [vnc, setVnc] = useState(false);
  const menuRef = useRef<HTMLDetailsElement>(null);

  // Menu "Thêm thao tác": bấm ra ngoài thì đóng.
  useEffect(() => {
    const close = (event: MouseEvent) => {
      const menu = menuRef.current;
      if (menu?.open && !menu.contains(event.target as Node)) menu.open = false;
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  useEffect(() => {
    agentApi.health().then((h) => setVnc(!!h.vnc)).catch(() => setVnc(false));
  }, []);

  // ETag của bản đang hiện: dịch vụ trả 304 khi ca không đổi → giữ nguyên, không tải lại cả job.json, không dựng lại trang.
  const etag = useRef<string | null>(null);
  const refresh = useCallback(() => {
    agentApi.poll(id, etag.current).then((fresh) => {
      setError("");
      if (!fresh) return;
      etag.current = fresh.etag;
      setJob(fresh.data);
    }).catch((reason) => setError(errorText(reason)));
  }, [id]);

  useEffect(() => {
    etag.current = null;
    refresh();
  }, [refresh]);

  // Ca chờ dev nhận vẫn thăm dò để thấy lúc có dev nhận (tester đang mở trang). Tab ẩn thì nghỉ, hiện lại thì tải ngay.
  const live = !job || job.status === "queued" || job.status === "running" || job.status === "handoff" || !!job.fix?.reverting;
  const visible = usePageVisible();
  const wasHidden = useRef(false);
  useEffect(() => {
    if (!visible) {
      wasHidden.current = true;
      return;
    }
    if (wasHidden.current) {
      wasHidden.current = false;
      refresh();
    }
    if (!live) return;
    const timer = window.setInterval(refresh, POLL_MS);
    return () => window.clearInterval(timer);
  }, [live, visible, refresh]);

  const lastEvent = useMemo(() => job?.events[job.events.length - 1], [job]);

  async function act(run: () => Promise<Job>) {
    setActing(true);
    try {
      setJob(await run());
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setActing(false);
    }
  }

  if (!job) return error ? <ErrorNotice message={error} onRetry={refresh} /> : <PageLoading label="Đang tải job…" />;

  const running = job.status === "queued" || job.status === "running";
  const showTiming = job.status === "running" && !job.approval && !job.planApproval;
  const dev = role === "dev";
  // Tester chỉ dừng được ca mình tạo khi dev chưa nhận (dịch vụ chặn y như vậy).
  const mine = !!me?.username && job.createdBy === me.username;
  const canStop = running && (dev || (mine && !job.handoff?.claim));
  // Tạm dừng khi ca đang thật sự chạy: không lúc đang chờ duyệt (không có gì chạy), không lúc đang giữ.
  const canPause = canStop && job.status === "running" && !job.hold && !job.pauseRequest && !job.approval && !job.planApproval;
  const account = job.case.account;
  const menu: { key: string; label: ReactNode; title: string; run: () => void; disabled?: boolean; danger?: boolean }[] = [];
  if (job.fix?.patch && !job.fix.reverted) {
    menu.push({ key: "patch", label: <><Icon name="download" size={14} /> Tải patch</>, title: "Giữ bản sửa về máy, áp lại bằng git apply khi khu làm việc đã bị dọn",
      run: () => downloadText(`${job.id}.patch`, job.fix?.patch ?? "") });
  }
  if ((job.threadJobs?.length ?? 0) > 1) {
    menu.push({ key: "thread", label: <><Icon name="download" size={14} /> Tải patch gộp cả hội thoại</>,
      title: "Bản sửa đạt của cả hội thoại tới ca này, so với bản release; áp bằng git apply",
      run: () => { agentApi.threadPatch(job.id).then((text) => downloadText(`${job.thread?.id ?? job.id}-hoi-thoai.patch`, text)).catch((reason) => setError(errorText(reason))); } });
  }
  // Bản sửa đạt đã cộng dồn sang ca sửa tiếp thì không gỡ riêng ở ca này (dịch vụ chặn, 14/12/2026).
  if (dev && job.fix && !job.fix.reverted && !(job.threadNext && !job.fix.unverified)) {
    menu.push({ key: "revert", danger: true, disabled: acting || !!job.fix.reverting, title: "Gỡ bản sửa khỏi khu làm việc rồi build lại backend thử",
      label: job.fix.reverting ? <Spinner label="Đang hoàn tác" /> : <><Icon name="refresh" size={14} /> Hoàn tác bản sửa</>,
      run: () => { if (window.confirm("Hoàn tác bản sửa này và build lại backend?")) void act(() => agentApi.revert(job.id)); } });
  }
  const tabs: { key: Tab; label: string }[] = [
    { key: "flow", label: "Diễn biến" },
    { key: "fields", label: "Kết quả điền" },
    { key: "log", label: "Nhật ký" },
  ];

  return (
    <div className="at-job">
      <div className="page-head">
        <button className="btn btn--sm" type="button" onClick={onBack}><Icon name="arrow-left" size={14} /> Trở lại</button>
        <h1>{job.case.label ?? job.requestId}</h1>
        {job.outcome ? <OutcomeTag outcome={job.outcome} /> : <StatusTag status={job.status} stage={job.stage} role={role} hold={job.hold?.kind} />}
        <span className="mono faint">{job.requestId}</span>
        <CopyButton text={job.requestId} label="Chép mã" />
        <div className="page-head__actions">
          <div className="at-layout seg" role="group" aria-label="Kiểu xem ca">
            <button type="button" aria-pressed={layout === "chat"} onClick={() => setLayout("chat")}>Hội thoại</button>
            <button type="button" aria-pressed={layout === "tech"} onClick={() => setLayout("tech")}>Kỹ thuật</button>
          </div>
          {canPause ? (
            <button
              className="btn btn--sm"
              type="button"
              disabled={acting}
              title="Ca dừng khi xong bước đang chạy, giữ nguyên code, backend thử và kết quả đã có; bấm Tiếp tục để chạy tiếp"
              onClick={() => void act(() => agentApi.pause(job.id))}
            >
              <Icon name="pause" size={14} /> Tạm dừng
            </button>
          ) : null}
          {canStop && job.pauseRequest && !job.hold ? (
            <button className="btn btn--sm" type="button" disabled={acting} onClick={() => void act(() => agentApi.resume(job.id, { action: "continue" }))}>
              <Icon name="play" size={14} /> Huỷ tạm dừng
            </button>
          ) : null}
          {canStop ? (
            <button className="btn btn--sm" type="button" disabled={acting} onClick={() => void act(() => agentApi.stop(job.id))}>
              <Icon name="x" size={14} /> Dừng và hoàn tác
            </button>
          ) : null}
          {/* Việc ít dùng gom vào một menu cho đầu trang đỡ rối. */}
          {menu.length ? (
            <details className="at-menu" ref={menuRef}>
              <summary className="btn btn--sm btn--icon" title="Thêm thao tác" aria-label="Thêm thao tác"><Icon name="more" size={16} /></summary>
              <div className="at-menu__list" role="menu">
                {menu.map((item) => (
                  <button
                    key={item.key}
                    type="button"
                    role="menuitem"
                    title={item.title}
                    disabled={item.disabled}
                    className={item.danger ? "is-danger" : undefined}
                    onClick={() => { if (menuRef.current) menuRef.current.open = false; item.run(); }}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </details>
          ) : null}
        </div>
      </div>

      {layout === "chat" ? (
        <>
          {error ? <p className="form-error" role="alert">{error}</p> : null}
          <ChatView job={job} role={role} me={me} acting={acting} vnc={vnc} act={act} setError={setError} onShowRunning={onShowRunning} />
        </>
      ) : (
      <>
      <div className="at-meta faint">
        {account ? <span>{account.username}{account.xa ? ` · ${account.xa}` : ""}{account.tinh ? `, ${account.tinh}` : ""}</span> : null}
        <span>Sửa cho {job.settings.target === "troly" ? "Trợ lý hồ sơ" : "Auto Fill"}</span>
        <span>{job.settings.kind === "attach" ? "Lượt đính kèm" : "Lượt điền"}</span>
        {job.case.thanhTra?.has ? <span>Có thanh tra soát lại</span> : null}
        <span>{job.settings.mode === "portal" ? (job.settings.runner ? `Cổng thật · Chromium trên máy ${job.settings.runnerMachine || "người dùng"}` : "Cổng thật · Chromium trên máy dịch vụ") : "Chỉ gọi backend"}</span>
        <span>Chạy lại bằng {job.settings.replayAccount}</span>
        {Object.entries(job.settings.replayOverrides ?? {}).map(([key, state]) => (
          <span key={key} title="Cài đặt khi chạy lại do người tạo ca đổi so với lượt gốc">
            {OVERRIDE_LABELS[key] ?? key}: {state === "on" ? "bật" : "tắt"} khi chạy lại
          </span>
        ))}
        {job.createdBy ? <span>Tạo bởi {job.createdBy}{job.createdByRole === "tester" ? " (tester)" : ""}</span> : null}
        {job.slot != null ? <span title="Chạy song song: mỗi luồng một khu làm việc và một backend thử riêng">Luồng {job.slot + 1}</span> : null}
        {job.workspace?.["auto-fill-hcc-backend"] ? <span className="mono">BE {job.workspace["auto-fill-hcc-backend"].ref}</span> : null}
        <span>Bắt đầu {formatDateTime(job.createdAt)}</span>
        <span className="num">{job.cost.calls} lượt agent</span>
      </div>

      <blockquote className="at-quote">{job.description}</blockquote>
      <div className="at-viewbar">
        <div className="seg" role="group" aria-label="Mức chi tiết" title={simple ? "Phần kỹ thuật đã thu gọn" : "Hiện đủ ý kiến, file, test, patch"}>
          <button type="button" aria-pressed={simple} onClick={() => setView("simple")}>Gọn</button>
          <button type="button" aria-pressed={!simple} onClick={() => setView("full")}>Đầy đủ</button>
        </div>
      </div>
      <StageRail job={job} />
      {running && !job.hold ? (
        <p className="at-live" aria-live="polite">
          <Spinner label={job.status === "queued"
            ? (job.queuePos ? `Đang xếp hàng thứ ${job.queuePos}: đủ ca chạy cùng lúc, có ca xong là tới lượt` : "Đang chờ một luồng rảnh")
            : `${job.pauseRequest ? "Sẽ tạm dừng khi xong bước đang chạy · " : ""}${
              lastEvent ? `${lastEvent.who ? `${lastEvent.who}: ` : ""}${lastEvent.text}` : "Đang chạy"}`} />
          {showTiming ? <LiveTiming job={job} /> : null}
        </p>
      ) : null}
      <PlainSummary job={job} role={role} />
      <HoldBox
        key={job.hold?.id ?? "no-hold"}
        job={job}
        canAct={canStop}
        busy={acting}
        onPick={(action) => void act(async () => ({
          ...(await agentApi.resume(job.id, { holdId: job.hold?.id ?? "", action })),
          hold: null,
        }))}
      />
      {/* Dịch vụ gỡ trạng thái chờ ở nhịp sau: ẩn ngay kẻo người dùng bấm lần nữa khi tưởng chưa nhận. */}
      <HumanWait job={job} busy={acting} vnc={vnc} onError={setError} onReady={() => void act(async () => ({ ...(await agentApi.ready(job.id)), human: null }))} />
      <WatchPanel job={job} />
      <PlanBox
        key={`plan-${job.planApproval?.round ?? 0}-${job.planApproval?.revision ?? 0}`}
        job={job}
        role={role}
        canReject={dev || mine}
        busy={acting}
        simple={simple}
        onDecide={(decision, note) => void act(async () => ({
          ...(await agentApi.plan(job.id, { round: job.planApproval?.round ?? 0, revision: job.planApproval?.revision ?? 0, decision, note })),
          planApproval: null,
        }))}
      />
      <HandoffBox
        key={`handoff-${job.handoff?.round ?? 0}-${job.handoff?.revision ?? 0}`}
        job={job}
        role={role}
        busy={acting}
        simple={simple}
        onClaim={(decision, note) => void act(() => agentApi.claim(job.id, { decision, note }))}
      />
      <ApprovalBox
        key={job.approval?.round ?? 0}
        job={job}
        role={role}
        busy={acting}
        simple={simple}
        onDecide={(decision, note) => void act(async () => ({
          ...(await agentApi.approve(job.id, { round: job.approval?.round ?? 0, decision, note })),
          approval: null,
        }))}
      />
      {job.handoff && job.status !== "handoff" ? (
        <p className="at-verdict is-handoff at-handoff__trail">
          <b>Feedback của tester{job.handoff.by ? ` ${job.handoff.by}` : ""}</b>
          {job.handoff.note ? <span>: {job.handoff.note}</span> : <span className="faint">: (quá giờ, ca tự chuyển dev)</span>}
          {job.handoff.claim ? <span className="faint"> · dev {job.handoff.claim.by} nhận lúc {formatClock(job.handoff.claim.at)}</span> : null}
        </p>
      ) : null}
      <Banner job={job} simple={simple} />
      {job.fix?.reverted ? (
        <div className="at-banner at-banner--plain">
          <strong>Bản sửa đã được hoàn tác</strong>
          {job.fix.keptFiles?.length ? <p>Giữ nguyên vì đã bị sửa tiếp sau đó: {job.fix.keptFiles.join(", ")}</p> : null}
        </div>
      ) : null}
      {job.fix && !job.fix.reverted && !job.fix.reverting ? (
        job.fix.unverified ? (
          <p className="at-warn">
            <Icon name="alert" size={14} /> Code của vòng {job.fix.round} CHƯA ĐẠT khi kiểm, được để lại trong thư mục làm việc để bạn xem tiếp, chưa build
            lên Docker: {job.fix.files.map((f) => f.path).join(", ")}. Không dùng thì bấm Hoàn tác bản sửa.
            {job.workspace ? (
              <> Code nằm ở khu làm việc luồng {(job.slot ?? 0) + 1} (<span className="mono">{workspacePath(job.slot)}</span>); ca sau chạy trên luồng
              này sẽ dọn nó (phần còn lại cất vào <span className="mono">workspace-left.patch</span> của ca này), nên bấm Tải patch nếu muốn giữ.</>
            ) : null}
          </p>
        ) : (
          job.fix.pushes?.length ? (
            <div className="at-deliver">
              <strong>Bàn giao</strong>
              <p className="faint">Bản sửa nằm trên nhánh riêng của ca, dựng trên tag đang chạy production; main không đổi.</p>
              <ul>
                {job.fix.pushes.map((p) => (
                  <li key={p.component}>
                    <b>{p.component}</b> {p.error ? <span className="is-bad">không đẩy được: {p.error}</span> : (
                      <>
                        nhánh <code>{p.branch}</code> trên {p.ref ?? "?"}{" "}
                        {p.compare ? <a href={p.compare} target="_blank" rel="noreferrer">Mở PR vào {p.base}</a> : <span className="mono faint">{p.remote}</span>}
                      </>
                    )}
                  </li>
                ))}
              </ul>
              {job.fix.pushes.some((p) => p.error) ? (
                <p className="faint">
                  Phần không đẩy được vẫn nằm ở khu làm việc luồng {(job.slot ?? 0) + 1} (<span className="mono">{workspacePath(job.slot)}</span>)
                  và tệp fix.patch của ca, tới khi ca sau chạy trên luồng này. Bấm Tải patch để giữ rồi áp bằng <span className="mono">git apply</span>.
                </p>
              ) : null}
            </div>
          ) : job.fix.git ? (
            <p className="muted at-note">
              Bản sửa đã commit lên nhánh <code>{job.fix.git.branch}</code> ({job.fix.git.commit.slice(0, 10)}) trên GitHub, main không đổi. Mở PR từ
              nhánh này nếu muốn gộp: {job.fix.files.map((f) => f.path).join(", ")}.
            </p>
          ) : (
            job.workspace ? (
              <p className="muted at-note">
                Bản sửa chưa được đẩy lên GitHub: {job.fix.files.map((f) => f.path).join(", ")}. Nó đang nằm ở khu làm việc luồng{" "}
                {(job.slot ?? 0) + 1} (<span className="mono">{workspacePath(job.slot)}</span>) và tệp fix.patch của ca, KHÔNG nằm trong repo
                bạn đang làm. Ca sau chạy trên luồng này sẽ dọn khu làm việc (phần còn lại cất vào{" "}
                <span className="mono">workspace-left.patch</span>), nên bấm Tải patch để giữ rồi áp bằng <span className="mono">git apply</span>.
              </p>
            ) : (
              <p className="muted at-note">Bản sửa đang nằm trong thư mục làm việc và chưa commit: {job.fix.files.map((f) => f.path).join(", ")}. Hãy xem lại rồi tự commit.</p>
            )
          )
        )
      ) : null}
      {job.regression ? (
        job.regression.saved ? (
          <p className="muted at-note">
            Đã lưu ca hồi quy <code>{job.regression.path}</code>
            {job.regression.catchesOldBug ? ": trượt trên code production, đạt trên bản sửa." : ": chưa bắt được lỗi cũ (code production phát lại cũng đạt)."}
            {" "}Dữ liệu đã ẩn danh, soát lại rồi mới commit.
          </p>
        ) : <p className="muted at-note">Không lưu ca hồi quy: {job.regression.reason}</p>
      ) : null}
      {job.warnings.length > 2 ? (
        <details className="at-warns">
          <summary><Icon name="alert" size={14} /> {job.warnings.length} cảnh báo</summary>
          {job.warnings.map((w) => <p key={w} className="at-warn">{w}</p>)}
        </details>
      ) : job.warnings.map((w) => <p key={w} className="at-warn"><Icon name="alert" size={14} /> {w}</p>)}
      {error ? <p className="form-error" role="alert">{error}</p> : null}

      <div className="tabs" role="tablist" aria-label="Chi tiết job">
        {tabs.map((t) => <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}>{t.label}</button>)}
      </div>
      {tab === "flow" ? (
        <div className="at-flow">
          {job.reproduce ? (
            <p className="muted">
              Chạy lại với code hiện tại <RunDots runs={job.reproduce.runs} total={job.reproduce.total} />
              {typeof job.reproduce.ocrFresh === "number" ? <span className="faint"> {job.reproduce.ocrFresh}/{job.reproduce.total} lần xác nhận OCR mới</span> : null}
              {job.reproduce.coverage ? <span className={job.reproduce.faithful === false ? "ef-red" : "faint"}> · ra {job.reproduce.coverage.matched}/{job.reproduce.coverage.original} {job.settings.kind === "attach" ? "ô đính kèm" : "field"} của lượt gốc</span> : null}
            </p>
          ) : null}
          {job.reproduce ? <Gaps gaps={job.reproduce.formGaps} /> : null}
          {job.reproduce ? <Shots job={job} phase="reproduce" runs={job.reproduce.runs} /> : null}
          {job.reproduce ? job.reproduce.runs.map((run) => <StepTimeline key={run.n} job={job} phase="reproduce" run={run} />) : null}
          {job.rounds.map((round) => <RoundView key={round.n} job={job} round={round} single={job.rounds.length === 1} simple={simple} />)}
        </div>
      ) : null}
      {tab === "fields" ? <FieldsTab job={job} /> : null}
      {tab === "log" ? <LogTab job={job} /> : null}
      </>
      )}
    </div>
  );
}
