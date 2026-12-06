import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type SyntheticEvent } from "react";
import { ApiError } from "../../api";
import Icon from "../../components/Icon";
import { Spinner } from "../../components/Status";
import { formatDateTime } from "../../format";
import { navigate } from "../../router";
import { agentApi, errorText, serviceDown, useAgentMe, type AgentRole, type FixTarget, type JobSummary, type RequestInfo } from "./api";
import JobDetail, { OutcomeTag, StatusTag } from "./JobDetail";

const LIST_POLL_MS = 4000;

type Filter = "all" | "running" | "approve" | "handoff" | "fixed" | "attention";

const FILTERS: { key: Filter; label: string; match: (job: JobSummary) => boolean }[] = [
  { key: "all", label: "Tất cả", match: () => true },
  { key: "running", label: "Đang chạy", match: (j) => j.status === "running" || j.status === "queued" },
  { key: "approve", label: "Chờ duyệt", match: (j) => j.status === "running" && (j.stage === "approve" || j.stage === "plan") },
  // Hộp feedback của dev: ca tester đã gửi, chưa ai nhận.
  { key: "handoff", label: "Chờ dev", match: (j) => j.status === "handoff" },
  { key: "fixed", label: "Đã sửa", match: (j) => j.outcome === "fixed" },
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

const GUIDE_CLOSED_KEY = "at_guide_closed";

/** Hướng dẫn chạy ngay trong form tạo ca, cho tester / người duyệt không phải mở tài liệu. Mở sẵn lần đầu; đóng thì nhớ trên
 * trình duyệt này. */
function RunGuide({ slots, role }: { slots: number; role: AgentRole }) {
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
          <b>Tuỳ chọn</b> (mặc định 2 lần chạy, 2 vòng sửa): <i>Số lần chạy</i> là số lần chạy lại giấy tờ để chấm, lần nào cũng OCR
          mới; <i>Số vòng sửa tối đa</i> là số lần hội đồng được sửa lại khi vòng trước chưa đạt. Lỗi chập chờn thì tăng số lần chạy,
          đổi lại ca lâu và tốn hơn.
        </li>
        <li>
          <b>Bấm Bắt đầu</b> rồi mở ca để theo dõi. Ca tự chạy: dựng khu làm việc, lấy chứng cứ, chạy lại, hội đồng họp, trọng tài quyết.
        </li>
        {role === "tester" ? (
          <>
            <li>
              <b>Gửi feedback cho dev</b>: trọng tài lập xong kế hoạch sửa thì ca dừng ở khung vàng. Đọc kế hoạch, ghi feedback (kế hoạch
              đúng hay sai chỗ nào, cần lưu ý gì) rồi bấm <i>Gửi feedback cho dev</i>. Tài khoản tester không cho agent sửa code; muốn
              trọng tài đổi kế hoạch thì ghi góp ý và bấm Lập lại. Quá 60 phút chưa gửi thì ca tự chuyển cho dev. Gửi rồi ca nhả luồng,
              không giữ chỗ của ca khác.
            </li>
            <li>
              <b>Theo dõi</b>: ca đã gửi nằm ở mục <i>Chờ dev</i>. Dev nhận thì agent sửa code, dev duyệt bản sửa rồi mới build và chạy
              kiểm; kết quả hiện lại ngay trong ca này. Ca kết thúc sớm (Bỏ qua do OCR, Chỉ báo cáo, Không tái hiện được) thì không cần gửi.
            </li>
          </>
        ) : (
          <>
            <li>
              <b>Duyệt hai lần</b>: kế hoạch sửa của trọng tài (Đồng ý / Lập lại theo góp ý / Dừng), rồi bản sửa đã qua test (có Đồng ý
              thì mới build backend thử và chạy lại để chấm). Mỗi khung chờ tối đa 60 phút, quá giờ ca tự dừng và hoàn tác. Ca cần duyệt
              có nút Duyệt ngay trong danh sách.
            </li>
            <li>
              <b>Nhận feedback của tester</b>: ca tester gửi nằm ở mục <i>Chờ dev</i> (bấm nút Feedback từ tester).
              Mở ca, đọc feedback và kế hoạch rồi bấm <i>Nhận feedback</i> ở cuối khung vàng: ca chạy tiếp từ đúng kế hoạch đó (không họp
              lại), agent sửa code vào backend, bạn duyệt bản sửa (sửa tay được trong khu làm việc trước khi Đồng ý) rồi mới build và chạy
              kiểm. Không sửa thì bấm Đóng ca.
            </li>
            <li>
              <b>Đọc kết quả</b>: Đã sửa (code nằm trong khu làm việc, chưa commit, có nút Hoàn tác), Bỏ qua do OCR, Chỉ báo cáo, Không
              tái hiện được, hoặc Cần người xem. Tab Kết quả điền cho thấy từng ô ở lượt gốc và ở từng lần chạy lại.
            </li>
          </>
        )}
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

function StartForm({ onCreated, onCancel, initialRequest, slots, role }: {
  onCreated: (id: string) => void; onCancel?: () => void; initialRequest?: string; slots: number; role: AgentRole;
}) {
  const [requestId, setRequestId] = useState(initialRequest ?? "");
  const [description, setDescription] = useState("");
  const [info, setInfo] = useState<RequestInfo | null>(null);
  const [lookupError, setLookupError] = useState("");
  const [looking, setLooking] = useState(false);
  // Mặc định 2 lần chạy, 2 vòng sửa (người dùng chốt 06/12/2026): ca nhanh hơn mà vẫn thấy lỗi có lặp lại; lỗi chập chờn
  // thì tăng lên ở Tuỳ chọn.
  const [runs, setRuns] = useState(2);
  const [maxRounds, setMaxRounds] = useState(2);
  const [reproduce, setReproduce] = useState(true);
  const [target, setTarget] = useState<FixTarget>("autofill");
  const [applicantName, setApplicantName] = useState("");
  const [applicantId, setApplicantId] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const looked = useRef("");

  const lookup = useCallback(async (raw: string) => {
    const id = raw.trim();
    if (!id || id === looked.current) return;
    looked.current = id;
    setLooking(true);
    setLookupError("");
    setInfo(null);
    try {
      const found = await agentApi.lookup(id);
      setInfo(found);
      // Lượt điền bằng trợ lý thì mặc định sửa cho trợ lý; trợ lý hiện chỉ chạy được ở chế độ Chỉ gọi backend.
      const troly = found.experience === "handfree";
      setTarget(troly ? "troly" : "autofill");
    } catch (reason) {
      setLookupError(errorText(reason));
    } finally {
      setLooking(false);
    }
  }, []);

  // Mở từ Monitor (Tái hiện lượt › Gửi Agent tự sửa): mã req có sẵn trên URL → tra luôn.
  useEffect(() => {
    if (initialRequest) void lookup(initialRequest);
  }, [initialRequest, lookup]);

  const pickTarget = (value: FixTarget) => {
    setTarget(value);
  };

  const ready = !!info && !info.missingFiles.length && description.trim().length >= 5 && !sending;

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
      });
      onCreated(job.id);
    } catch (reason) {
      setError(errorText(reason));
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
      <RunGuide slots={slots} role={role} />
      <div className="at-new__req">
        <label className="field">
          <span>Mã req</span>
          <input
            className="input mono"
            placeholder="req_…"
            autoComplete="off"
            spellCheck={false}
            value={requestId}
            onChange={(e) => { setRequestId(e.target.value); looked.current = ""; setInfo(null); setLookupError(""); }}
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
        <button className="btn btn--primary" type="submit" disabled={!ready}>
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
                  {job.outcome ? <OutcomeTag outcome={job.outcome} /> : <StatusTag status={job.status} stage={job.stage} role={role} />}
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

const AGENT_HOME = "/autotest/agent";
const openJob = (id: string) => navigate(`${AGENT_HOME}/${encodeURIComponent(id)}`);

/** Monitor › Auto test › Agent tự sửa. Ca đang mở nằm trên URL (/autotest/agent/<mã ca>) để gửi link cho người duyệt;
 * ?req=<mã req> mở sẵn form tạo ca với mã req đó; ?filter=handoff mở thẳng mục Chờ dev (nút Feedback từ tester ở thanh bên). */
export default function AgentPage({ jobId = null, initialRequest, initialFilter }: {
  jobId?: string | null; initialRequest?: string; initialFilter?: string | null;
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

  const refresh = useCallback(() => {
    agentApi.list().then((data) => {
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

  useEffect(() => {
    if (open) return;
    refresh();
    const timer = window.setInterval(refresh, LIST_POLL_MS);
    return () => window.clearInterval(timer);
  }, [open, refresh]);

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
            <span className={counts.handoff && role === "dev" ? "is-warn" : undefined}
                  title="Ca tester đã gửi feedback, chưa dev nào nhận; không giữ luồng chạy.">
              <b className="num">{counts.handoff}</b> chờ dev
            </span>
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
        <StartForm onCreated={openJob} initialRequest={initialRequest} slots={slots} role={role}
                   onCancel={jobs?.length ? () => { setShowForm(false); if (initialRequest) navigate(AGENT_HOME, { replace: true }); } : undefined} />
      ) : null}
      {jobs ? (
        <div className="at-list">
          <div className="seg at-filter" role="tablist" aria-label="Lọc ca">
            {FILTERS.map((f) => (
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
