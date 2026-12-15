import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode, type SyntheticEvent } from "react";
import { ApiError } from "../../api";
import Icon from "../../components/Icon";
import { Spinner } from "../../components/Status";
import { formatDateTime } from "../../format";
import { navigate } from "../../router";
import {
  agentApi, errorText, serviceDown, useAgentMe, usePageVisible,
  type AgentRole, type FixTarget, type JobSummary, type OverrideState, type Preflight, type PreflightCheck, type RequestInfo,
  type ServerStatus,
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
  { value: "troly", label: "Trợ lý hồ sơ", hint: "Sửa backend, gồm kênh trợ lý; chạy thêm tests/handfree. Chỉ chạy kiểu gọi backend." },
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
            {info.portalRows ? <span>{info.portalRows} dòng trên cổng</span> : null}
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
          <b>Tuỳ chọn</b> (mặc định 2 lần chạy, 2 vòng sửa): <i>Số lần chạy kiểm</i> là số lần chạy lại giấy tờ SAU KHI SỬA để chấm,
          lần nào cũng OCR mới (trước khi họp không chạy lại: hội đồng dựa vào lượt gốc và nhật ký theo dõi trên Chrome); <i>Số vòng sửa tối đa</i> là số lần hội đồng được sửa lại khi vòng trước chưa đạt. Lỗi chập chờn thì tăng số lần chạy,
          đổi lại ca lâu và tốn hơn.
        </li>
        <li>
          <b>Bấm Bắt đầu</b> rồi mở ca để theo dõi. Ca tự chạy: dựng khu làm việc, lấy chứng cứ, hội đồng họp, trọng tài quyết.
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

function StartForm({ onCreated, onCancel, initialRequest, initialDescription, slots, role, prefill }: {
  onCreated: (id: string) => void; onCancel?: () => void; initialRequest?: string; initialDescription?: string; slots: number;
  role: AgentRole;
  /** Ô trò chuyện bên dưới nhận được mã req (+ mô tả): điền vào form và tra luôn, giữ các tuỳ chọn đã chọn. */
  prefill?: { requestId: string; description: string; n: number } | null;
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
  // Không chạy lại trước khi họp (người dùng chốt 14/12/2026): đã có nhật ký theo dõi trên Chrome; chỉ chạy kiểm sau khi sửa.
  const reproduce = false;
  // Chạy lại luôn bằng cách gọi backend thử; phần trên cổng cán bộ tự làm trên Chrome của mình (extension bản theo dõi).
  const mode = "api" as const;
  const [target, setTarget] = useState<FixTarget>("autofill");
  // Cài đặt khi chạy lại (09/12/2026): vd bật "Lấy người nộp theo tờ khai" để agent thêm hỗ trợ cho thủ tục chưa có.
  const [submitter, setSubmitter] = useState<OverrideState>("keep");
  const [split, setSplit] = useState<OverrideState>("keep");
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

  useEffect(() => {
    if (!prefill) return;
    setRequestId(prefill.requestId);
    if (prefill.description) setDescription(prefill.description);
    void lookup(prefill.requestId);
  }, [prefill, lookup]);

  const pickTarget = (value: FixTarget) => {
    setTarget(value);
  };

  const blocked = pre?.ok === false;
  const ready = !!info && !info.missingFiles.length && description.trim().length >= 5 && !sending && !blocked && !checking;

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
        mode,
        target,
        replayOverrides: {
          submitterMode: submitter,
          ...(info.kind === "attach" ? { splitDocuments: split } : {}),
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
    <form id="at-new-form" className="panel at-new" onSubmit={submit}>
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
          <p className="faint">
            Mặc định giữ như lượt gốc. Đổi khi lỗi là thủ tục chưa hỗ trợ một cài đặt: lần chạy lại bật cài đặt đó để máy chấm được.
          </p>
        </fieldset>
      ) : null}
      <p className="faint at-mode-note">
        Chạy lại bằng cách gọi backend thử với giấy tờ của req (OCR mới mỗi lần), không mở cổng, không cần VNeID. Phần trên cổng
        anh tự làm trên Chrome của mình: bật extension bản theo dõi, cấp mã theo dõi trong ca, mọi bước gửi về khung hội thoại.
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
        <summary>Tuỳ chọn <span className="faint">· chạy kiểm {runs} lần sau khi sửa · tối đa {maxRounds} vòng sửa</span></summary>
        <div className="at-new__opts">
          <label className="field">
            <span>Số lần chạy kiểm sau khi sửa</span>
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

/** Ca đang đứng chờ chính người đang xem bấm: duyệt kế hoạch / bản sửa / kết quả trên cổng, ca giữ, feedback chờ dev nhận. */
function needsMe(job: JobSummary, role: AgentRole): boolean {
  if (job.status === "handoff") return role === "dev";
  if (job.status !== "running") return false;
  if (job.hold) return true;
  return job.stage === "plan" || ((job.stage === "approve" || job.stage === "review") && role === "dev");
}

function shortWhen(iso: string): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  const now = new Date();
  const sameDay = at.toDateString() === now.toDateString();
  return sameDay
    ? at.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })
    : at.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" });
}

function initialsOf(text: string): string {
  const words = text.replace(/\([^)]*\)/g, " ").split(/\s+/).filter((w) => /^[\p{L}]/u.test(w));
  return (words.slice(0, 2).map((w) => w[0]).join("") || "?").toUpperCase();
}

/** Một dòng hộp thư = một hội thoại: ca mới nhất của nó, kèm mã các ca (cũ → mới) và chữ để tìm. */
type InboxItem = JobSummary & { threadIds: string[]; threadText: string };

/** Hội thoại sửa tiếp (14/12/2026): các ca cùng hội thoại gộp thành một dòng, hiện ca mới nhất. */
function collapseThreads(jobs: JobSummary[]): InboxItem[] {
  const groups = new Map<string, JobSummary[]>();
  for (const job of jobs) {
    const key = job.thread || job.id;
    groups.set(key, [...(groups.get(key) ?? []), job]);
  }
  const items = [...groups.values()].map((rows) => {
    const sorted = [...rows].sort((a, b) => a.createdAt.localeCompare(b.createdAt));
    const latest = sorted[sorted.length - 1];
    return {
      ...latest,
      threadIds: sorted.map((row) => row.id),
      threadText: sorted.map((row) => `${row.label ?? ""} ${row.requestId} ${row.description} ${row.createdBy ?? ""}`).join(" "),
    };
  });
  return items.sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

/** Hộp thư phản ánh (14/12/2026, người dùng chốt giao diện kiểu trợ lý phản hồi khách hàng): mỗi hội thoại một dòng. */
function Inbox({ jobs, open, role, onOpen }: { jobs: InboxItem[]; open: string | null; role: AgentRole; onOpen: (id: string) => void }) {
  if (!jobs.length) return <p className="faint at-empty">Không có phản ánh nào ở mục này.</p>;
  return (
    <ul className="at-inbox__list">
      {jobs.map((job) => {
        const name = job.label || job.requestId;
        const mine = needsMe(job, role);
        const isOpen = !!open && job.threadIds.includes(open);
        return (
          <li key={job.id}>
            <button type="button" className={`at-inbox__item${isOpen ? " is-open" : ""}${mine ? " is-needs" : ""}`}
                    aria-current={isOpen ? "true" : undefined} onClick={() => onOpen(job.id)}>
              <span className="at-inbox__ava" aria-hidden="true">{initialsOf(name)}</span>
              <span className="at-inbox__main">
                <span className="at-inbox__top">
                  <b className="at-clip" title={name}>{name}</b>
                  <span className="faint num at-nowrap" title={formatDateTime(job.createdAt)}>{shortWhen(job.createdAt)}</span>
                </span>
                <span className="at-inbox__desc">{job.description}</span>
                <span className="at-inbox__foot">
                  {job.outcome ? <OutcomeTag outcome={job.outcome} /> : <StatusTag status={job.status} stage={job.stage} role={role} hold={job.hold} />}
                  {job.status === "queued" && job.queuePos ? <span className="faint at-nowrap">thứ {job.queuePos}</span> : null}
                  {job.threadIds.length > 1 ? <span className="at-inbox__thread num" title="Hội thoại sửa tiếp nhiều req">{job.threadIds.length} ca</span> : null}
                  {mine ? <span className="at-inbox__dot">Cần anh xử lý</span> : null}
                </span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** Khung bên phải khi tạo phản ánh mới: trợ lý chào, hỏi mã hồ sơ + mô tả lỗi, form tạo ca nằm trong thẻ của trợ lý. Bên dưới có ô
 * trò chuyện (15/12/2026): hỏi tình trạng máy chủ (lag, backend thử, Docker, ca đang chạy), dán mã req để điền sẵn thẻ tạo ca; trả
 * lời xong trợ lý hỏi lại làm gì tiếp. Trả lời theo luật, không gọi agent (không tốn lượt Claude). */
type ChatMsg = { id: number; who: "user" | "bot"; body: ReactNode; actions?: boolean };
type ChatAction = "status" | "fix" | "running";

const CHAT_ACTIONS: { key: ChatAction; label: string; icon: "refresh" | "plus" | "play" }[] = [
  { key: "status", label: "Kiểm tra server", icon: "refresh" },
  { key: "fix", label: "Sửa một req", icon: "plus" },
  { key: "running", label: "Xem ca đang chạy", icon: "play" },
];

const REQ_RE = /\breq_[a-z0-9]{6,}\b/i;
const fold = (text: string) => text.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/gi, "d").toLowerCase();

function chatIntent(text: string): ChatAction | "hello" | "help" | null {
  const t = fold(text);
  if (/\b(server|may chu|lag|cham|treo|tinh trang|suc khoe|health|backend|docker|cpu|ram|song khong|on khong|kiem tra)\b/.test(t)) return "status";
  if (/\b(dang chay|xep hang|hang cho|bao nhieu ca|luong)\b/.test(t)) return "running";
  if (/\b(sua|loi|req|ho so|tao ca|phan anh)\b/.test(t)) return "fix";
  if (/\b(chao|hello|hi|alo)\b/.test(t)) return "hello";
  if (/\b(giup|huong dan|lam duoc gi|help)\b/.test(t)) return "help";
  return null;
}

function StatusReply({ status, ms }: { status: ServerStatus; ms: number }) {
  const problems = status.checks.filter((c) => c.status !== "ok");
  const bad = !status.ok;
  const head = bad ? "Máy chủ đang có lỗi, chưa tạo ca được." : status.slow.length ? "Máy chủ đang chậm." : "Máy chủ bình thường, không thấy lag.";
  return (
    <>
      <p><b className={bad ? "is-bad" : status.slow.length ? "is-warn" : "is-ok"}>{head}</b></p>
      {status.slow.length ? <ul className="at-chat__list">{status.slow.map((note) => <li key={note}>{note}</li>)}</ul> : null}
      <ul className="at-chat__list">
        {status.backends.map((b) => (
          <li key={b.url}>
            {b.name}: {b.ok ? <span className={b.ms > 2000 ? "is-warn" : undefined}>trả lời sau <b className="num">{b.ms}</b> ms</span>
              : <span className="is-bad">không trả lời{b.detail ? ` (${b.detail})` : ""}</span>}
          </li>
        ))}
        {status.load ? <li>Tải CPU: <b className="num">{status.load.one}</b> / {status.load.five} / {status.load.fifteen} (1 / 5 / 15 phút, {status.load.cpus} nhân)</li> : null}
        {status.memory ? <li>RAM: đã dùng <b className="num">{status.memory.usedPct}%</b>, còn {status.memory.freeGb}/{status.memory.totalGb} GB</li> : null}
        <li>Ca: <b className="num">{status.running.length}/{status.slots}</b> luồng đang có ca, {status.queued} ca xếp hàng</li>
      </ul>
      {problems.length ? <ul className="at-pre__list">{problems.map((c) => <CheckItem key={c.key} check={c} />)}</ul> : null}
      <p className="faint">Dịch vụ agent trả lời sau {ms} ms (tính cả kiểm tra) · {formatDateTime(status.checkedAt)}</p>
    </>
  );
}

function NewConversation({ children, onPrefill, onShowRunning }: {
  children: ReactNode; onPrefill: (requestId: string, description: string) => void; onShowRunning: () => void;
}) {
  const [msgs, setMsgs] = useState<ChatMsg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [checked, setChecked] = useState(false);
  const nextId = useRef(1);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  const push = useCallback((msg: Omit<ChatMsg, "id">) => setMsgs((list) => [...list, { ...msg, id: nextId.current++ }]), []);
  useEffect(() => { if (msgs.length) end.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [msgs.length, busy]);

  const checkServer = useCallback(async () => {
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
          ? <p>Dịch vụ agent đang chạy bản cũ, chưa có mục kiểm tra máy chủ. Khởi động lại dịch vụ bằng code mới rồi hỏi lại em.</p>
          : <p><b className="is-bad">Không hỏi được dịch vụ agent</b> sau {Math.round(performance.now() - started)} ms: {errorText(reason)}</p>,
      });
    } finally {
      setBusy(false);
    }
  }, [push]);

  const act = useCallback((action: ChatAction | "hello" | "help" | null, raw = "") => {
    const req = raw.match(REQ_RE)?.[0];
    if (req) {
      const description = raw.replace(req, "").replace(/^[\s,:;.\-–]+|[\s,:;.\-–]+$/g, "");
      onPrefill(req, description);
      document.getElementById("at-new-form")?.scrollIntoView({ block: "start", behavior: "smooth" });
      push({
        who: "bot", actions: true,
        body: <p>Em đã điền <b className="mono">{req}</b>{description ? " và mô tả lỗi" : ""} vào thẻ <b>Tạo ca mới</b> ở trên, thẻ đang tra req và kiểm tra
          máy. {description ? "Anh xem lại rồi bấm Bắt đầu." : "Anh ghi thêm mô tả lỗi rồi bấm Bắt đầu."}</p>,
      });
      return;
    }
    if (action === "status") { void checkServer(); return; }
    if (action === "running") {
      onShowRunning();
      push({ who: "bot", actions: true, body: <p>Em đã lọc hộp thư bên trái sang mục <b>Đang chạy</b>. Bấm vào một ca để xem trợ lý đang làm tới đâu.</p> });
      return;
    }
    if (action === "fix") {
      push({ who: "bot", body: <p>Anh dán <b>mã req</b> kèm mô tả lỗi vào ô dưới đây, vd "req_… ô ngày cấp CCCD bị trống", em điền sẵn vào thẻ Tạo ca mới.</p> });
      input.current?.focus();
      return;
    }
    push({
      who: "bot", actions: true,
      body: <p>{action === "hello" ? "Chào anh. " : action === "help" ? "" : "Em chưa hiểu ý anh. "}Em làm được: kiểm tra máy chủ có lag không (backend
        chính, backend thử, CPU, RAM, Docker, ca đang chạy), điền sẵn thẻ tạo ca khi anh dán mã req, mở danh sách ca đang chạy. Anh muốn làm gì?</p>,
    });
  }, [checkServer, onPrefill, onShowRunning, push]);

  const send = () => {
    const value = text.trim();
    if (!value || busy) return;
    push({ who: "user", body: <p>{value}</p> });
    setText("");
    act(chatIntent(value), value);
  };
  const pick = (action: ChatAction) => {
    if (busy) return;
    push({ who: "user", body: <p>{CHAT_ACTIONS.find((a) => a.key === action)!.label}</p> });
    act(action);
  };
  const lastBot = [...msgs].reverse().find((m) => m.who === "bot");

  return (
    <>
      <div className="at-newchat">
        <div className="at-msg at-msg--bot">
          <span className="at-msg__ava" aria-hidden="true">AI</span>
          <div className="at-msg__col">
            <div className="at-msg__meta"><b>Trợ lý sửa lỗi</b></div>
            <div className="at-msg__bubble">
              <p>Chào anh. Gửi giúp em <b>mã hồ sơ (req)</b> bị lỗi và <b>mô tả lỗi</b> như người dùng báo, vd "ô ngày cấp CCCD bị trống".</p>
              <p className="faint">Em sẽ điền lại hồ sơ đó vài lần, tìm lỗi nằm ở đâu, đề xuất cách sửa để anh duyệt, rồi báo lại kết quả. Cần kiểm tra
                máy chủ trước thì hỏi em ở ô dưới cùng.</p>
            </div>
          </div>
        </div>
        <div className="at-msg at-msg--bot at-msg--card">
          <span className="at-msg__ava" aria-hidden="true">AI</span>
          <div className="at-msg__col">{children}</div>
        </div>
        {msgs.map((m) => (
          <div key={m.id} className={`at-msg at-msg--${m.who}`}>
            <span className="at-msg__ava" aria-hidden="true">{m.who === "bot" ? "AI" : "Tôi"}</span>
            <div className="at-msg__col">
              <div className={`at-msg__bubble${m.who === "user" ? " is-mine" : ""}`}>{m.body}</div>
              {m.actions && m === lastBot && !busy ? (
                <div className="at-chat__actions" role="group" aria-label="Làm gì tiếp">
                  <span className="faint">Anh muốn làm gì tiếp?</span>
                  {CHAT_ACTIONS.map((a) => (
                    <button key={a.key} type="button" className="btn btn--sm" onClick={() => pick(a.key)}>
                      <Icon name={a.icon} size={13} /> {a.key === "status" && checked ? "Kiểm tra lại server" : a.label}
                    </button>
                  ))}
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
      </div>
      <div className="at-composer at-newchat__composer">
        <div className="at-composer__stack">
          {msgs.length ? null : (
            <div className="at-chat__actions">
              {CHAT_ACTIONS.map((a) => (
                <button key={a.key} type="button" className="btn btn--sm btn--ghost" disabled={busy} onClick={() => pick(a.key)}>
                  <Icon name={a.icon} size={13} /> {a.label}
                </button>
              ))}
            </div>
          )}
          <textarea ref={input} className="input at-composer__input" rows={1} maxLength={2000}
                    placeholder="Hỏi trợ lý: server có lag không? · hoặc dán req_… kèm mô tả lỗi (Enter để gửi, Shift+Enter xuống dòng)"
                    value={text} onChange={(event) => setText(event.target.value)}
                    onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(); } }} />
        </div>
        <button className="btn btn--primary at-composer__send" type="button" disabled={!text.trim() || busy} onClick={send}>
          <Icon name="chevron-right" size={14} /> Gửi
        </button>
      </div>
    </>
  );
}

const AGENT_HOME = "/agent";
const openJob = (id: string) => navigate(`${AGENT_HOME}/${encodeURIComponent(id)}`);

/** Web Auto test (12008) › Agent tự sửa. Ca đang mở nằm trên URL (/agent/<mã ca>) để gửi link cho người duyệt;
 * ?req=<mã req> mở sẵn form tạo ca với mã req đó; ?filter=handoff mở thẳng mục Chờ dev (nút Feedback từ tester ở thanh bên).
 * 14/12/2026: bố cục hộp thư (trái) + hội thoại (phải). */
export default function AgentPage({ jobId = null, initialRequest, initialDescription, initialFilter }: {
  jobId?: string | null; initialRequest?: string; initialDescription?: string; initialFilter?: string | null;
}) {
  const open = jobId;
  const [jobs, setJobs] = useState<JobSummary[] | null>(null);
  const [listError, setListError] = useState("");
  const [blocked, setBlocked] = useState(false);
  const [showForm, setShowForm] = useState<boolean | null>(initialRequest ? true : initialFilter ? false : null);
  const [filter, setFilter] = useState<Filter>(isFilter(initialFilter) ? initialFilter : "all");
  const [search, setSearch] = useState("");
  const me = useAgentMe();
  const role: AgentRole = me?.role ?? "dev";
  // Chạy song song: số luồng của dịch vụ (ca chạy cùng lúc tối đa) và số luồng đang có ca.
  const [slots, setSlots] = useState(1);
  const [busySlots, setBusySlots] = useState(0);
  const [prefill, setPrefill] = useState<{ requestId: string; description: string; n: number } | null>(null);
  const onPrefill = useCallback((requestId: string, description: string) => setPrefill((p) => ({ requestId, description, n: (p?.n ?? 0) + 1 })), []);
  const onShowRunning = useCallback(() => { setFilter("running"); setSearch(""); }, []);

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

  // Hộp thư luôn cập nhật, kể cả khi đang mở một hội thoại. Tab ẩn thì nghỉ thăm dò, mở lại tab thì tải ngay.
  const visible = usePageVisible();
  useEffect(() => {
    if (!visible) return;
    refresh();
    const timer = window.setInterval(refresh, LIST_POLL_MS);
    return () => window.clearInterval(timer);
  }, [visible, refresh]);

  const items = useMemo(() => collapseThreads(jobs ?? []), [jobs]);
  const counts = useMemo(() => {
    const all = items;
    return Object.fromEntries(FILTERS.map((f) => [f.key, all.filter(f.match).length])) as Record<Filter, number>;
  }, [items]);
  const waitingMe = useMemo(() => items.filter((j) => needsMe(j, role)).length, [items, role]);
  const shown = useMemo(() => {
    const words = search.trim().toLowerCase();
    return items.filter(FILTERS.find((f) => f.key === filter)!.match).filter((j) => !words || j.threadText.toLowerCase().includes(words));
  }, [items, filter, search]);

  const startNew = () => {
    setShowForm(true);
    if (open) navigate(AGENT_HOME);
  };
  const composing = !open && !blocked && !!showForm;

  return (
    <section className={`at at-desk${open || composing ? " has-open" : ""}`} aria-label="Agent tự sửa">
      <aside className="at-inbox" aria-label="Hộp thư phản ánh">
        <header className="at-inbox__head">
          <div className="at-inbox__title">
            <h1>Phản ánh lỗi</h1>
            {blocked ? null : (
              <button className="btn btn--sm btn--primary" type="button" onClick={startNew}>
                <Icon name="plus" size={14} /> Phản ánh mới
              </button>
            )}
          </div>
          <p className="faint at-inbox__stats">
            <span className={waitingMe ? "is-warn" : undefined}><b className="num">{waitingMe}</b> chờ anh</span>
            <span><b className="num">{counts.running}</b> đang xử lý</span>
            <span title="Mỗi ca chạy trong một khu làm việc và một backend thử riêng; đủ chỗ thì ca mới xếp hàng.">
              <b className="num">{busySlots}/{slots}</b> luồng
            </span>
          </p>
          {me?.split ? (
            <p className="faint at-role-line">Vai <span className={`at-role at-role--${role}`}>{ROLE_LABEL[role]}</span></p>
          ) : null}
          <input className="input at-inbox__search" type="search" placeholder="Tìm theo thủ tục, mã req, nội dung…"
                 value={search} onChange={(event) => setSearch(event.target.value)} aria-label="Tìm phản ánh" />
          <div className="at-inbox__filters" role="tablist" aria-label="Lọc phản ánh">
            {FILTERS.filter((f) => f.key !== "handoff" || me?.split || counts.handoff).map((f) => (
              <button key={f.key} type="button" role="tab" aria-selected={filter === f.key} onClick={() => setFilter(f.key)}>
                {f.label} <span className="num">{counts[f.key]}</span>
              </button>
            ))}
          </div>
        </header>
        {jobs ? <Inbox jobs={shown} open={open} role={role} onOpen={openJob} /> : listError ? null : <p className="faint at-empty"><Spinner label="Đang tải…" /></p>}
      </aside>
      <div className="at-desk__pane">
        {listError ? <ServiceNotice message={listError} /> : null}
        {open ? (
          <JobDetail id={open} onBack={() => navigate(AGENT_HOME)} />
        ) : composing ? (
          <NewConversation onPrefill={onPrefill} onShowRunning={onShowRunning}>
            <StartForm onCreated={(id) => { setShowForm(false); setPrefill(null); openJob(id); }} initialRequest={initialRequest}
                       initialDescription={initialDescription} slots={slots} role={role} prefill={prefill}
                       onCancel={jobs?.length ? () => { setShowForm(false); if (initialRequest) navigate(AGENT_HOME, { replace: true }); } : undefined} />
          </NewConversation>
        ) : blocked ? null : (
          <div className="at-desk__empty">
            <p><b>Chọn một phản ánh bên trái</b> để xem trợ lý đang xử lý tới đâu.</p>
            <p className="faint">Hoặc bấm "Phản ánh mới" để gửi lỗi người dùng báo.</p>
          </div>
        )}
      </div>
    </section>
  );
}
