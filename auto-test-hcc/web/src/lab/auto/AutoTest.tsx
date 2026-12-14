import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type SyntheticEvent } from "react";
import { ApiError } from "../../api";
import Icon from "../../components/Icon";
import { Spinner } from "../../components/Status";
import { formatDateTime } from "../../format";
import { navigate } from "../../router";
import {
  agentApi, errorText, serviceDown, useAgentMe, usePageVisible,
  type AgentRole, type FixTarget, type JobSummary, type OverrideState, type Preflight, type PreflightCheck, type RequestInfo,
} from "./api";
import JobDetail, { OutcomeTag, StatusTag } from "./JobDetail";

const LIST_POLL_MS = 4000;

type Filter = "all" | "running" | "approve" | "handoff" | "fixed" | "attention";

const FILTERS: { key: Filter; label: string; match: (job: JobSummary) => boolean }[] = [
  { key: "all", label: "Tất cả", match: () => true },
  { key: "running", label: "Đang chạy", match: (j) => j.status === "running" || j.status === "queued" },
  { key: "approve", label: "Chờ duyệt", match: (j) => j.status === "running" && (j.stage === "approve" || j.stage === "plan") },
  // Hộp feedback của dev: ca tester đã gửi, chưa ai nhận.
  { key: "handoff", label: "Chờ dev", match: (j) => j.status === "handoff" },
  { key: "fixed", label: "Đã sửa", match: (j) => j.outcome === "fixed" || j.outcome === "fixed_extension" },
  { key: "attention", label: "Cần xem", match: (j) => j.outcome === "need_human" || j.status === "failed" },
];

const isFilter = (value: string | null | undefined): value is Filter => FILTERS.some((f) => f.key === value);

const ROLE_LABEL: Record<AgentRole, string> = { dev: "Dev", tester: "Tester" };

const TARGETS: { value: FixTarget; label: string; hint: string }[] = [
  { value: "autofill", label: "Auto Fill", hint: "Sửa backend hoặc extension Auto Fill." },
  { value: "troly", label: "Trợ lý hồ sơ", hint: "Sửa backend, gồm kênh trợ lý; chạy thêm tests/handfree." },
];

function ServiceNotice({ message }: { message: string }) {
  return (
    <div className="notice notice--error" role="alert">
      <Icon name="alert" />
      <div>
        <strong>Chưa dùng được phần Agent tự sửa</strong>
        <span>{message}</span>
      </div>
    </div>
  );
}

function Choice<T extends string>({ label, value, options, onChange, disabled }: {
  label: string;
  value: T;
  options: { value: T; label: string; hint: string }[];
  onChange: (value: T) => void;
  disabled?: (value: T) => boolean;
}) {
  const current = options.find((o) => o.value === value);
  return (
    <div className="at-choice">
      {label ? <span className="at-choice__label">{label}</span> : null}
      <div className="seg at-seg" role="radiogroup" aria-label={label || options.map((o) => o.label).join(" / ")}>
        {options.map((o) => (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={o.value === value}
            aria-pressed={o.value === value}
            disabled={disabled?.(o.value)}
            onClick={() => onChange(o.value)}
          >
            {o.label}
          </button>
        ))}
      </div>
      {current ? <p className="at-choice__hint faint">{current.hint}</p> : null}
    </div>
  );
}

function LookupCard({ info, looking, error, onPick }: {
  info: RequestInfo | null; looking: boolean; error: string; onPick: (requestId: string) => void;
}) {
  if (looking) return <div className="at-lookup"><Spinner label="Đang tra req" /></div>;
  if (error) return <div className="at-lookup at-lookup--bad" role="alert">{error}</div>;
  if (!info) return <div className="at-lookup at-lookup--empty faint">Nhập mã req của lượt điền hoặc lượt đính kèm rồi rời ô để tra.</div>;
  const unit = [info.account.xa, info.account.tinh].filter(Boolean).join(", ");
  const attach = info.kind === "attach";
  const others = info.attachRuns || [];
  return (
    <div className="at-lookup" aria-live="polite">
      <div className="at-lookup__title">
        <strong>{info.label}</strong>
        <span className={`at-tag at-tag--${attach ? "warn" : "plain"}`}>{attach ? "Lượt đính kèm" : "Lượt điền"}</span>
        {info.thanhTra?.has ? (
          <span className="at-tag at-tag--plain" title="Sau lần điền đầu, một AI khác đọc lại giấy tờ và sửa ô khi có bằng chứng. Hội đồng sẽ xét cả bước này.">
            Có thanh tra{info.thanhTra.ran === "done" ? ` · đã sửa ${info.thanhTra.patched ?? 0} ô` : info.thanhTra.ran ? "" : " · lượt này không chạy"}
          </span>
        ) : null}
        <span className={`at-tag at-tag--${info.source === "archive" ? "plain" : "ok"}`}>
          {info.source === "archive" ? "Kho lưu trữ" : "Còn trên production"}
        </span>
      </div>
      <p className="at-lookup__meta faint">
        <span>{info.account.username}{unit ? ` · ${unit}` : ""}</span>
        <span>{info.files.length} tệp</span>
        {attach ? (
          <>
            <span>{info.fieldsCount ?? 0} mục đính kèm</span>
            <span>Tách giấy tờ: {info.splitDocuments === true ? "bật" : "tắt"}</span>
          </>
        ) : <span>{info.fieldsCount ?? 0} field</span>}
        {info.createdAt ? <span>{formatDateTime(info.createdAt)}</span> : null}
      </p>
      {!attach && others.length ? (
        <p className="at-lookup__related faint">
          Lỗi ở bước đính kèm thì test bằng mã đính kèm cùng hồ sơ:{" "}
          {others.map((run) => (
            <button key={run.requestId} type="button" className="at-linkbtn mono" onClick={() => onPick(run.requestId)}>
              {run.requestId}
            </button>
          ))}
        </p>
      ) : null}
      {info.missingFiles.length ? <p className="form-error">Thiếu {info.missingFiles.length} tệp gốc, không chạy lại được.</p> : null}
    </div>
  );
}

const CHECK_ICON = { ok: "check", warn: "alert", bad: "x" } as const;

function CheckItem({ check }: { check: PreflightCheck }) {
  return (
    <li className={`at-pre__item is-${check.status}`}>
      <Icon name={CHECK_ICON[check.status]} size={13} />
      <span><b>{check.label}</b>{check.detail ? <span className="faint"> · {check.detail}</span> : null}</span>
    </li>
  );
}

/** Kiểm tra trước khi tạo ca (dịch vụ /preflight): mục đỏ chặn nút Bắt đầu, mục vàng chỉ nhắc; các mục đạt gộp lại một dòng. Dịch
 * vụ bản cũ chưa có /preflight thì không hiện gì và không chặn. */
function PreflightCard({ result, checking, onRetry }: { result: Preflight | null; checking: boolean; onRetry: () => void }) {
  if (checking && !result) return <div className="at-pre"><Spinner label="Đang kiểm tra máy chạy dịch vụ và req" /></div>;
  if (!result) return null;
  const problems = result.checks.filter((c) => c.status !== "ok");
  const passed = result.checks.filter((c) => c.status === "ok");
  const bad = problems.some((c) => c.status === "bad");
  return (
    <div className={`at-pre ${bad ? "is-bad" : problems.length ? "is-warn" : "is-ok"}`} aria-live="polite">
      <div className="at-pre__head">
        <b>{bad ? "Chưa chạy được: sửa các mục đỏ trước" : problems.length ? "Chạy được, có điều cần lưu ý" : "Sẵn sàng chạy"}</b>
        <button className="btn btn--sm btn--ghost" type="button" disabled={checking} onClick={onRetry}>
          {checking ? <Spinner label="Đang kiểm" /> : <><Icon name="refresh" size={13} /> Kiểm tra lại</>}
        </button>
      </div>
      {problems.length ? <ul className="at-pre__list">{problems.map((c) => <CheckItem key={c.key} check={c} />)}</ul> : null}
      {passed.length ? (
        <details className="at-pre__ok">
          <summary className="faint">{passed.length} mục đạt: {passed.map((c) => c.label).join(", ")}</summary>
          <ul className="at-pre__list">{passed.map((c) => <CheckItem key={c.key} check={c} />)}</ul>
        </details>
      ) : null}
    </div>
  );
}

const GUIDE_CLOSED_KEY = "at_guide_closed";

/** Hướng dẫn chạy ngay trong form tạo ca, người dùng không phải mở tài liệu. Một luồng chung cho mọi tài khoản (bỏ chia vai
 * tester / dev ngày 07/12/2026). Mở sẵn lần đầu; đóng thì nhớ trên trình duyệt này. */
function RunGuide({ slots }: { slots: number }) {
  const [open] = useState(() => {
    try {
      return window.localStorage.getItem(GUIDE_CLOSED_KEY) !== "1";
    } catch {
      return true;
    }
  });
  const remember = (event: SyntheticEvent<HTMLDetailsElement>) => {
    try {
      window.localStorage.setItem(GUIDE_CLOSED_KEY, event.currentTarget.open ? "0" : "1");
    } catch {
      /* trình duyệt chặn lưu thì thôi, lần sau lại mở sẵn */
    }
  };
  return (
    <details className="at-guide" open={open} onToggle={remember}>
      <summary><Icon name="document" size={14} /> Hướng dẫn chạy</summary>
      <ol className="at-guide__steps">
        <li>
          <b>Nhập mã req</b> của lượt bị lỗi (lượt điền hoặc lượt đính kèm), bấm Enter hoặc rời ô để tra. Thẻ bên cạnh hiện thủ tục,
          tài khoản, số tệp; thiếu tệp gốc thì không chạy được. Lỗi ở bước đính kèm thì bấm mã đính kèm cùng hồ sơ hiện dưới thẻ.
        </li>
        <li>
          <b>Ghi lỗi người dùng báo</b>: ô nào sai, đúng ra phải là gì, theo giấy nào. Càng cụ thể hội đồng càng tìm đúng chỗ.
        </li>
        <li>
          <b>Chọn Sửa cho</b> Auto Fill hay Trợ lý hồ sơ. Web tự chọn theo req, thường không phải đổi.
        </li>
        <li>
          <b>Cài đặt khi chạy lại</b>: mặc định giữ như lượt gốc. Lỗi là thủ tục chưa hỗ trợ một cài đặt (Lấy người nộp theo tờ khai,
          Tách giấy tờ) mà lượt gốc lại tắt thì bật ở đây, để AI thêm hỗ trợ rồi chấm trên lần chạy lại có bật.
        </li>
        <li>
          <b>Tuỳ chọn</b> (mặc định 2 lần chạy, 2 vòng sửa): <i>Số lần chạy</i> là số lần chạy lại giấy tờ để chấm, lần nào cũng OCR
          mới; <i>Số vòng sửa tối đa</i> là số lần hội đồng được sửa lại khi vòng trước chưa đạt. Lỗi chập chờn thì tăng số lần chạy,
          đổi lại ca lâu và tốn hơn.
        </li>
        <li>
          <b>Bấm Bắt đầu</b> rồi mở ca để theo dõi. Ca tự chạy: dựng khu làm việc, lấy chứng cứ, chạy lại, hội đồng họp, trọng tài quyết.
        </li>
        <li>
          <b>Duyệt kế hoạch</b>: trọng tài lập xong kế hoạch sửa thì ca dừng ở khung vàng. Đọc kế hoạch rồi chọn <i>Đồng ý</i> (AI
          bắt đầu sửa code), <i>Lập lại theo góp ý</i> (ghi góp ý, trọng tài lập kế hoạch mới, tối đa 3 lần mỗi vòng) hoặc <i>Dừng</i>.
        </li>
        <li>
          <b>Duyệt bản sửa</b>: AI sửa xong và test tự động đã qua thì ca dừng ở khung vàng thứ hai, code chưa build. Đọc bản sửa rồi
          chọn <i>Đồng ý</i> (build backend thử và chạy lại để chấm), <i>Làm lại theo góp ý</i> hoặc <i>Dừng</i>. Muốn sửa tay thì sửa file
          trong khu làm việc trước khi bấm Đồng ý. Mỗi khung chờ tối đa 60 phút, quá giờ ca tự dừng và hoàn tác. Ca cần duyệt có nút
          Duyệt ngay trong danh sách.
        </li>
        <li>
          <b>Đọc kết quả</b>: <i>Đã sửa</i> (chạy lại đạt hết; bản sửa được đẩy lên nhánh <span className="mono">agent/&lt;mã ca&gt;</span>
          trên GitHub, mục Bàn giao có link Mở PR; không dùng thì bấm Hoàn tác bản sửa), <i>Bỏ qua do OCR</i>, <i>Chỉ báo cáo</i>,
          <i> Không tái hiện được</i>, hoặc <i>Cần người xem</i> (hết vòng chưa đạt, code vòng gần nhất để lại trong khu làm việc, chưa
          build). Tab Kết quả điền cho thấy từng ô ở lượt gốc và ở từng lần chạy lại.
        </li>
        <li>
          <b>Sửa extension</b>: backend trả đúng mà extension điền / đính sai thì AI sửa extension (kèm test), qua duyệt là xong với kết
          quả <i>Đã sửa extension, cần thử trên cổng</i>: không build, không chạy lại vì lần chạy lại không chạy extension. Nạp lại
          extension từ khu làm việc hoặc nhánh đã đẩy rồi thử tay req đó. Lỗi cần người dùng (OCR đọc sai, giấy mờ / thiếu, bật sai
          cài đặt) vẫn bỏ qua và báo cáo, AI không sửa code.
        </li>
      </ol>
      <p className="at-guide__note">
        <b>Chạy nhiều ca cùng lúc:</b>{" "}
        {slots > 1
          ? `dịch vụ chạy song song tối đa ${slots} ca, mỗi ca một khu làm việc và một backend thử riêng nên không đụng nhau. Tạo thêm khi đã đủ ${slots} ca thì ca mới xếp hàng (hiện "thứ 1, 2…") và tự chạy khi có ca xong.`
          : "dịch vụ đang chạy một ca một lúc, ca tạo thêm sẽ xếp hàng và tự chạy khi ca trước xong."}{" "}
        Ca đang chờ duyệt vẫn giữ chỗ của nó, nên duyệt sớm để ca sau được chạy. Mỗi req chỉ chạy một ca một lúc; ca đang xếp hàng
        bấm Dừng là bỏ luôn.
      </p>
    </details>
  );
}

const SUBMITTER_OWNER = "owner_as_submitter";

// Khoá options khác khi chạy lại: mỗi dòng "khoá=giá trị". Phải khớp _OPTION_KEY / OPTION_LOCKED / _DROP_OPTIONS ở agents.
const OPTION_KEY = /^[A-Za-z][A-Za-z0-9_]{0,60}$/;
const OPTION_BLOCKED = new Set([
  "labRun", "formContext", "dossierId", "sessionId", "conversation_id", "upload_session_id", "consent_id", "channel",
  "submitterMode", "splitDocuments",
]);
type OptionValue = boolean | number | string | null;

/** Đọc ô "Khoá options khác": true / false → bool, số → số, trống hoặc null → bỏ khoá, còn lại là chuỗi (bỏ ngoặc kép). */
export function parseExtraOptions(text: string): { value: Record<string, OptionValue>; error: string } {
  const value: Record<string, OptionValue> = {};
  const lines = text.split(/\r?\n/).map((line) => line.trim()).filter((line) => line && !line.startsWith("#"));
  for (const line of lines) {
    const at = line.indexOf("=");
    if (at < 1) return { value, error: `Dòng "${line}" thiếu dấu =` };
    const key = line.slice(0, at).trim();
    const raw = line.slice(at + 1).trim();
    if (!OPTION_KEY.test(key)) return { value, error: `Tên khoá không hợp lệ: ${key}` };
    if (OPTION_BLOCKED.has(key)) return { value, error: `Khoá ${key} không đổi ở đây` };
    if (raw === "" || raw === "null") value[key] = null;
    else if (raw === "true" || raw === "false") value[key] = raw === "true";
    else if (/^-?\d+(\.\d+)?$/.test(raw)) value[key] = Number(raw);
    else value[key] = raw.replace(/^"(.*)"$/, "$1").slice(0, 300);
  }
  if (Object.keys(value).length > 20) return { value, error: "Tối đa 20 khoá" };
  return { value, error: "" };
}

/** Một cài đặt bật / tắt khi chạy lại, kèm trạng thái của lượt gốc để người tạo ca biết đang đổi gì. */
function OverrideSelect({ label, hint, original, value, onChange }: {
  label: string; hint: string; original: boolean; value: OverrideState; onChange: (value: OverrideState) => void;
}) {
  const was = original ? "bật" : "tắt";
  return (
    <label className="field" title={hint}>
      <span>{label}</span>
      <select className="input" value={value} onChange={(e) => onChange(e.target.value as OverrideState)}>
        <option value="keep">Như lượt gốc ({was})</option>
        <option value="on" disabled={original}>Bật khi chạy lại</option>
        <option value="off" disabled={!original}>Tắt khi chạy lại</option>
      </select>
    </label>
  );
}

function StartForm({ onCreated, onCancel, initialRequest, initialDescription, slots, role }: {
  onCreated: (id: string) => void; onCancel?: () => void; initialRequest?: string; initialDescription?: string; slots: number;
  role: AgentRole;
}) {
  const [requestId, setRequestId] = useState(initialRequest ?? "");
  // Mở từ web support (nút Gửi Agent tự sửa): mô tả lỗi có sẵn trên URL (?desc=), người tạo ca vẫn sửa lại được.
  const [description, setDescription] = useState(initialDescription ?? "");
  const [info, setInfo] = useState<RequestInfo | null>(null);
  const [lookupError, setLookupError] = useState("");
  const [looking, setLooking] = useState(false);
  // Mặc định 2 lần chạy, 2 vòng sửa (người dùng chốt 06/12/2026): ca nhanh hơn mà vẫn thấy lỗi có lặp lại; lỗi chập chờn
  // thì tăng lên ở Tuỳ chọn.
  const [runs, setRuns] = useState(2);
  const [maxRounds, setMaxRounds] = useState(2);
  const [reproduce, setReproduce] = useState(true);
  const [target, setTarget] = useState<FixTarget>("autofill");
  // Cài đặt khi chạy lại (09/12/2026): vd bật "Lấy người nộp theo tờ khai" để agent thêm hỗ trợ cho thủ tục chưa có.
  const [submitter, setSubmitter] = useState<OverrideState>("keep");
  const [split, setSplit] = useState<OverrideState>("keep");
  const [extraOptions, setExtraOptions] = useState("");
  const extra = useMemo(() => parseExtraOptions(extraOptions), [extraOptions]);
  const [applicantName, setApplicantName] = useState("");
  const [applicantId, setApplicantId] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const looked = useRef("");
  const [pre, setPre] = useState<Preflight | null>(null);
  const [checking, setChecking] = useState(false);
  const preFor = useRef("");

  // Kiểm tra trước khi chạy: hỏi sau khi tra req xong. Chỉ giữ kết quả của req đang nhập (gõ req khác giữa chừng thì bỏ).
  const runPreflight = useCallback(async (id: string) => {
    preFor.current = id;
    setChecking(true);
    try {
      const result = await agentApi.preflight(id);
      if (preFor.current === id) setPre(result);
    } catch {
      if (preFor.current === id) setPre(null);  // dịch vụ bản cũ chưa có /preflight: không chặn, lúc tạo ca dịch vụ vẫn tự kiểm
    } finally {
      if (preFor.current === id) setChecking(false);
    }
  }, []);

  const lookup = useCallback(async (raw: string) => {
    const id = raw.trim();
    if (!id || id === looked.current) return;
    looked.current = id;
    setLooking(true);
    setLookupError("");
    setInfo(null);
    setPre(null);
    setSubmitter("keep");
    setSplit("keep");
    preFor.current = "";
    try {
      const found = await agentApi.lookup(id);
      setInfo(found);
      // Lượt điền bằng trợ lý thì mặc định sửa cho trợ lý; trợ lý hiện chỉ chạy được ở chế độ Chỉ gọi backend.
      const troly = found.experience === "handfree";
      setTarget(troly ? "troly" : "autofill");
      void runPreflight(found.requestId);
    } catch (reason) {
      setLookupError(errorText(reason));
    } finally {
      setLooking(false);
    }
  }, [runPreflight]);

  // Mở từ Xem lượt › Gửi Agent tự sửa: mã req có sẵn trên URL → tra luôn.
  useEffect(() => {
    if (initialRequest) void lookup(initialRequest);
  }, [initialRequest, lookup]);

  const pickTarget = (value: FixTarget) => {
    setTarget(value);
  };

  const blocked = pre?.ok === false;
  const ready = !!info && !info.missingFiles.length && description.trim().length >= 5 && !sending && !blocked && !checking
    && !extra.error;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || !info) return;
    setSending(true);
    setError("");
    try {
      const job = await agentApi.create({
        requestId: info.requestId,
        description: description.trim(),
        runs,
        maxRounds,
        reproduce,
        applicant: { applicantFullname: applicantName, applicantIdentityNumber: applicantId, applicantBirthday: "" },
        mode: "api",
        target,
        replayOverrides: {
          submitterMode: submitter,
          ...(info.kind === "attach" ? { splitDocuments: split } : {}),
          ...(Object.keys(extra.value).length ? { options: extra.value } : {}),
        },
      });
      onCreated(job.id);
    } catch (reason) {
      setError(errorText(reason));
      // Máy có thể vừa đổi trạng thái từ lúc kiểm (Docker tắt, có ca cùng req): kiểm lại để khung trên hiện đúng mục hỏng.
      void runPreflight(info.requestId);
    } finally {
      setSending(false);
    }
  }

  return (
    <form className="panel at-new" onSubmit={submit}>
      <div className="at-new__head">
        <h2>Tạo ca mới</h2>
        <p className="faint">
          {role === "tester"
            ? "Hội đồng agent đọc lượt điền, tìm nguyên nhân và lập kế hoạch sửa; bạn đọc kế hoạch rồi gửi feedback cho dev sửa."
            : "Hội đồng agent đọc lượt điền, tìm nguyên nhân; lỗi code thì sửa, chờ bạn duyệt rồi chạy lại để kiểm."}
        </p>
      </div>
      <RunGuide slots={slots} />
      <div className="at-new__req">
        <label className="field">
          <span>Mã req</span>
          <input
            className="input mono"
            placeholder="req_…"
            autoComplete="off"
            spellCheck={false}
            value={requestId}
            onChange={(e) => {
              setRequestId(e.target.value); looked.current = ""; setInfo(null); setLookupError(""); setPre(null); preFor.current = "";
              setChecking(false);
            }}
            onBlur={(e) => void lookup(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void lookup(requestId); } }}
          />
        </label>
        <LookupCard
          info={info}
          looking={looking}
          error={lookupError}
          onPick={(id) => { setRequestId(id); looked.current = ""; void lookup(id); }}
        />
      </div>
      {info ? <PreflightCard result={pre} checking={checking} onRetry={() => void runPreflight(info.requestId)} /> : null}
      <label className="field">
        <span>Lỗi người dùng báo</span>
        <textarea
          className="input at-textarea"
          rows={3}
          placeholder={info?.kind === "attach"
            ? "Giấy nào vào sai dòng và đúng ra phải vào dòng nào. Ví dụ: CCCD hai mặt bị tách làm hai mục, phải chung một mục ở dòng Giấy tờ tùy thân."
            : "Ô nào sai và đúng ra phải thế nào. Ví dụ: ô giới tính bị trống trong khi giấy khai sinh ghi Nữ."}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </label>
      <div className="at-new__choices">
        <Choice label="Sửa cho" value={target} options={TARGETS} onChange={pickTarget} />
      </div>
      {info ? (
        <fieldset className="at-overrides">
          <legend>Cài đặt khi chạy lại</legend>
          <div className="at-overrides__grid">
            <OverrideSelect
              label="Lấy người nộp theo tờ khai"
              hint="Bật khi lỗi là thủ tục chưa hỗ trợ cài đặt này: agent thêm hỗ trợ rồi chấm trên lần chạy lại có bật."
              original={info.submitterMode === SUBMITTER_OWNER}
              value={submitter}
              onChange={setSubmitter}
            />
            {info.kind === "attach" ? (
              <OverrideSelect
                label="Tách giấy tờ"
                hint="Bật khi lỗi nằm ở chế độ tách giấy tờ mà lượt gốc lại tắt cài đặt này."
                original={info.splitDocuments === true}
                value={split}
                onChange={setSplit}
              />
            ) : null}
          </div>
          <label className="field">
            <span>Khoá options khác</span>
            <textarea
              className="input at-textarea mono"
              rows={2}
              spellCheck={false}
              placeholder={"Mỗi dòng một khoá, vd:\nagencySoChoice=so\nsplitMode=false\nkhoaCu=   (để trống = bỏ khoá)"}
              value={extraOptions}
              onChange={(e) => setExtraOptions(e.target.value)}
            />
          </label>
          {extra.error ? <p className="form-error">{extra.error}</p> : null}
          <p className="faint">
            Mặc định giữ như lượt gốc. Đổi khi lỗi là thủ tục chưa hỗ trợ một cài đặt: lần chạy lại bật cài đặt đó để máy chấm được.
            Cài đặt khác của extension (khoá trong <span className="mono">options</span> gửi lên backend) đặt ở ô Khoá options khác.
          </p>
        </fieldset>
      ) : null}
      <p className="faint at-mode-note">
        Chạy lại bằng cách gọi backend thử với giấy tờ của req (OCR mới mỗi lần), không mở cổng, không cần VNeID. Kết quả xem ở tab
        Kết quả điền: trường nào nhận giá trị gì, mô phỏng trên form của thủ tục như web trace.
      </p>
      {info?.needsApplicant ? (
        <fieldset className="at-applicant">
          <legend>Mốc người nộp</legend>
          <p className="faint">Ngữ cảnh của lượt trợ lý đã hết hạn. Thiếu mốc người nộp thì nhiều thủ tục không phân được vai.</p>
          <div className="at-applicant__grid">
            <label className="field">
              <span>Họ tên người nộp</span>
              <input className="input" autoComplete="off" value={applicantName} onChange={(e) => setApplicantName(e.target.value)} />
            </label>
            <label className="field">
              <span>Số định danh</span>
              <input className="input mono" autoComplete="off" inputMode="numeric" value={applicantId} onChange={(e) => setApplicantId(e.target.value)} />
            </label>
          </div>
        </fieldset>
      ) : null}
      <details className="at-new__more">
        <summary>Tuỳ chọn <span className="faint">· chạy {runs} lần · tối đa {maxRounds} vòng sửa{reproduce ? " · chạy lại trước khi họp" : ""}</span></summary>
        <div className="at-new__opts">
          <label className="field">
            <span>Số lần chạy</span>
            <select className="input" value={runs} onChange={(e) => setRuns(Number(e.target.value))}>
              {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          <label className="field">
            <span>Số vòng sửa tối đa</span>
            <select className="input" value={maxRounds} onChange={(e) => setMaxRounds(Number(e.target.value))}>
              {[1, 2, 3].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          <label className="lab-check">
            <input type="checkbox" checked={reproduce} onChange={(e) => setReproduce(e.target.checked)} />
            Chạy lại {runs} lần trước khi họp, để biết lỗi có lặp lại không
          </label>
        </div>
      </details>
      {error ? <div className="form-error" role="alert">{error}</div> : null}
      <div className="at-new__foot">
        <p className="faint">Chạy lại bằng tài khoản test cùng xã, tỉnh với req, dịch vụ tự dựng.</p>
        {onCancel ? <button className="btn" type="button" onClick={onCancel}>Đóng</button> : null}
        <button className="btn btn--primary" type="submit" disabled={!ready}
                title={blocked ? "Còn mục kiểm tra màu đỏ ở trên" : checking ? "Đang kiểm tra máy chạy dịch vụ" : undefined}>
          {sending ? <Spinner label="Đang tạo" /> : <><Icon name="play" size={14} /> Bắt đầu</>}
        </button>
      </div>
    </form>
  );
}

function JobList({ jobs, onOpen, role }: { jobs: JobSummary[]; onOpen: (id: string) => void; role: AgentRole }) {
  if (!jobs.length) return <p className="faint at-empty">Không có ca nào ở mục này.</p>;
  return (
    <div className="table-wrap panel">
      <table className="mini-table at-jobs">
        <thead>
          <tr>
            <th>Thủ tục</th>
            <th className="at-col-desc">Lỗi người dùng báo</th>
            <th>Kết quả</th>
            <th className="at-num at-col-rounds">Vòng</th>
            <th className="at-col-time">Lúc</th>
          </tr>
        </thead>
        <tbody>
          {jobs.map((job) => (
            <tr key={job.id} className="at-jobs__row" onClick={() => onOpen(job.id)}>
              <td className="at-jobs__main">
                <button className="at-link" type="button" onClick={(e) => { e.stopPropagation(); onOpen(job.id); }}>{job.label}</button>
                <span className="mono faint">{job.requestId}<span className="at-jobs__time"> · {formatDateTime(job.createdAt)}</span></span>
              </td>
              <td className="at-clip at-col-desc" title={job.description}>{job.description}</td>
              <td>
                <span className="at-jobs__state">
                  {job.outcome ? <OutcomeTag outcome={job.outcome} /> : <StatusTag status={job.status} stage={job.stage} role={role} hold={job.hold} />}
                  {job.status === "queued" && job.queuePos ? <span className="faint at-nowrap">thứ {job.queuePos}</span> : null}
                  {job.status === "handoff" && job.handoff?.by ? <span className="faint at-nowrap">từ {job.handoff.by}</span> : null}
                  {job.status === "handoff" && role === "dev" ? (
                    <button className="btn btn--sm btn--primary" type="button" onClick={(e) => { e.stopPropagation(); onOpen(job.id); }}>Nhận</button>
                  ) : null}
                  {job.status === "running" && (job.stage === "plan" || (job.stage === "approve" && role === "dev")) ? (
                    <button className="btn btn--sm btn--primary" type="button" onClick={(e) => { e.stopPropagation(); onOpen(job.id); }}>
                      {job.stage === "plan" && role !== "dev" ? "Xem kế hoạch" : "Duyệt"}
                    </button>
                  ) : null}
                </span>
              </td>
              <td className="at-num num at-col-rounds">{job.rounds || "–"}</td>
              <td className="num faint at-nowrap at-col-time">{formatDateTime(job.createdAt)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const AGENT_HOME = "/agent";
const openJob = (id: string) => navigate(`${AGENT_HOME}/${encodeURIComponent(id)}`);

/** Web Auto test (12008) › Agent tự sửa. Ca đang mở nằm trên URL (/agent/<mã ca>) để gửi link cho người duyệt;
 * ?req=<mã req> mở sẵn form tạo ca với mã req đó; ?filter=handoff mở thẳng mục Chờ dev (nút Feedback từ tester ở thanh bên). */
export default function AgentPage({ jobId = null, initialRequest, initialDescription, initialFilter }: {
  jobId?: string | null; initialRequest?: string; initialDescription?: string; initialFilter?: string | null;
}) {
  const open = jobId;
  const [jobs, setJobs] = useState<JobSummary[] | null>(null);
  const [listError, setListError] = useState("");
  const [blocked, setBlocked] = useState(false);
  const [showForm, setShowForm] = useState<boolean | null>(initialRequest ? true : initialFilter ? false : null);
  const [filter, setFilter] = useState<Filter>(isFilter(initialFilter) ? initialFilter : "all");
  const me = useAgentMe();
  const role: AgentRole = me?.role ?? "dev";
  // Chạy song song: số luồng của dịch vụ (ca chạy cùng lúc tối đa) và số luồng đang có ca.
  const [slots, setSlots] = useState(1);
  const [busySlots, setBusySlots] = useState(0);

  const etag = useRef<string | null>(null);
  const refresh = useCallback(() => {
    agentApi.listPoll(etag.current).then((fresh) => {
      if (!fresh) {
        // 304: danh sách không đổi, giữ nguyên (lỗi trước đó, nếu có, đã hết).
        setListError("");
        setBlocked(false);
        return;
      }
      etag.current = fresh.etag;
      const data = fresh.data;
      setJobs(data.items);
      setSlots(data.slots ?? 1);
      setBusySlots(data.running?.length ?? (data.busy ? 1 : 0));
      setListError("");
      setBlocked(false);
      // Lần đầu: chưa có ca nào thì mở sẵn form.
      setShowForm((current) => current ?? !data.items.length);
    }).catch((reason) => {
      // Dịch vụ tắt hoặc tài khoản không đủ quyền: có form cũng không gửi được. Lỗi thoáng qua thì giữ form, kẻo mất chữ đang gõ.
      setBlocked(serviceDown(reason) || (reason instanceof ApiError && reason.status === 403));
      setListError(errorText(reason));
    });
  }, []);

  // Tab ẩn thì nghỉ thăm dò; mở lại tab (hoặc quay về từ trang ca) thì tải ngay.
  const visible = usePageVisible();
  useEffect(() => {
    if (open || !visible) return;
    refresh();
    const timer = window.setInterval(refresh, LIST_POLL_MS);
    return () => window.clearInterval(timer);
  }, [open, visible, refresh]);

  const counts = useMemo(() => {
    const all = jobs ?? [];
    return Object.fromEntries(FILTERS.map((f) => [f.key, all.filter(f.match).length])) as Record<Filter, number>;
  }, [jobs]);
  const shown = useMemo(() => (jobs ?? []).filter(FILTERS.find((f) => f.key === filter)!.match), [jobs, filter]);

  if (open) {
    return <section className="at" aria-label="Agent tự sửa"><JobDetail id={open} onBack={() => navigate(AGENT_HOME)} /></section>;
  }

  return (
    <section className="at" aria-label="Agent tự sửa">
      <header className="at-head">
        <div className="at-head__title">
          <h1>Ca kiểm thử</h1>
          <div className="at-stats">
            <span><b className="num">{counts.running}</b> đang chạy</span>
            <span className={counts.approve ? "is-warn" : undefined}><b className="num">{counts.approve}</b> chờ duyệt</span>
            {me?.split || counts.handoff ? (
              <span className={counts.handoff && role === "dev" ? "is-warn" : undefined}
                    title="Ca tester đã gửi feedback, chưa dev nào nhận; không giữ luồng chạy.">
                <b className="num">{counts.handoff}</b> chờ dev
              </span>
            ) : null}
            <span><b className="num">{counts.fixed}</b> đã sửa</span>
            <span title="Mỗi ca chạy trong một khu làm việc và một backend thử riêng; đủ chỗ thì ca mới xếp hàng.">
              <b className="num">{busySlots}/{slots}</b> luồng đang dùng
            </span>
          </div>
          {me?.split ? (
            <p className="faint at-role-line">
              Bạn đăng nhập với vai <span className={`at-role at-role--${role}`}>{ROLE_LABEL[role]}</span>
              {role === "tester"
                ? " · tạo ca, đọc kế hoạch của trọng tài rồi gửi feedback cho dev; agent chỉ sửa code khi dev nhận."
                : " · nhận feedback của tester, cho agent sửa code, duyệt bản sửa."}
            </p>
          ) : null}
        </div>
        <div className="at-head__actions">
          {role === "dev" && counts.handoff ? (
            <button className="btn" type="button" aria-pressed={filter === "handoff"} onClick={() => setFilter("handoff")}
                    title="Ca tester đã gửi feedback, chưa dev nào nhận">
              <Icon name="document" size={14} /> Feedback từ tester <span className="at-count num">{counts.handoff}</span>
            </button>
          ) : null}
          {blocked || showForm ? null : (
            <button className="btn btn--primary" type="button" onClick={() => setShowForm(true)}>
              <Icon name="plus" size={14} /> Tạo ca mới
            </button>
          )}
        </div>
      </header>
      {listError ? <ServiceNotice message={listError} /> : null}
      {!blocked && showForm ? (
        <StartForm onCreated={openJob} initialRequest={initialRequest} initialDescription={initialDescription} slots={slots} role={role}
                   onCancel={jobs?.length ? () => { setShowForm(false); if (initialRequest) navigate(AGENT_HOME, { replace: true }); } : undefined} />
      ) : null}
      {jobs ? (
        <div className="at-list">
          <div className="seg at-filter" role="tablist" aria-label="Lọc ca">
            {FILTERS.filter((f) => f.key !== "handoff" || me?.split || counts.handoff).map((f) => (
              <button key={f.key} type="button" role="tab" aria-selected={filter === f.key} onClick={() => setFilter(f.key)}>
                {f.label} <span className="at-filter__n num">{counts[f.key]}</span>
              </button>
            ))}
          </div>
          <JobList jobs={shown} onOpen={openJob} role={role} />
        </div>
      ) : null}
    </section>
  );
}
