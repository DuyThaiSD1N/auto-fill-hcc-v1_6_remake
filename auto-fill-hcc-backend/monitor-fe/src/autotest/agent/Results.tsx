import { Fragment, useEffect, useMemo, useState } from "react";
import CopyButton from "../../components/CopyButton";
import Icon from "../../components/Icon";
import AttachSimulation from "../../components/run/AttachSimulation";
import FormSimulation from "../../components/run/FormSimulation";
import Json from "../../components/run/Json";
import { Spinner } from "../../components/Status";
import { formatBytes, formatClock, formatDateTime, formatMs } from "../../format";
import type { SimStats } from "../../simulations/eform";
import {
  asRunDetail, consistency, loadScorer, runFields, runKey, scoreAttach,
  type AttachScore, type Batch, type Consistency, type DocFile, type DocSource, type LabRun, type RunOcr, type Scorer, type StepResult,
} from "./engine";

type Tab = "form" | "attach" | "docs" | "compare" | "json";

interface RunScore {
  form: SimStats | null;
  attach: AttachScore | null;
}

const STATUS_TEXT: Record<StepResult["status"], string> = { ok: "Xong", partial: "Có cảnh báo", error: "Lỗi" };

function avg(values: number[]): number | null {
  return values.length ? values.reduce((a, b) => a + b, 0) / values.length : null;
}

// Đã ở trong Monitor: mở trang Lượt xử lý cùng origin (tab mới để không mất bảng kết quả đang xem).
function monitorHref(requestId: string, kind: "autofill" | "attach"): string {
  return `/runs/${encodeURIComponent(requestId)}${kind === "attach" ? "?kind=attach" : ""}`;
}

function Dot({ status }: { status: StepResult["status"] }) {
  return <i className={`fix-dot fix-dot--${status}`} aria-label={STATUS_TEXT[status]} />;
}

function RunCell({ run, score, selected, onSelect }: { run: LabRun; score?: RunScore; selected: boolean; onSelect: () => void }) {
  const label = `Lần ${run.run + 1}`;
  if (run.status === "queued") return <span className="lab-cell lab-cell--idle faint">Chờ chạy</span>;
  if (run.status === "cancelled" && !run.fill) return <span className="lab-cell lab-cell--idle faint">Đã dừng</span>;
  const fill = run.fill;
  const attach = run.attach;
  return (
    <button type="button" className={`lab-cell${selected ? " is-selected" : ""}`} aria-pressed={selected} onClick={onSelect} aria-label={`Xem ${label}`}>
      {fill ? (
        <span className="lab-cell__line">
          <Dot status={fill.status} />
          <b>Điền</b>
          <span className="num">{formatMs(fill.ms)}</span>
        </span>
      ) : null}
      {fill && fill.status !== "error" && score?.form ? (
        <span className="lab-cell__line lab-cell__sub">
          <span className="num">{score.form.filled}/{score.form.cells} ô</span>
          <span className={score.form.red ? "ef-red num" : "num"}>{score.form.red} đỏ</span>
        </span>
      ) : null}
      {fill?.status === "error" ? <span className="lab-cell__line lab-cell__sub ef-red" title={fill.error}>{fill.error}</span> : null}
      {attach ? (
        <span className="lab-cell__line">
          <Dot status={attach.status} />
          <b>Đính</b>
          <span className="num">{formatMs(attach.ms)}</span>
        </span>
      ) : null}
      {score?.attach ? (
        <span className="lab-cell__line lab-cell__sub">
          <span className="num">{score.attach.items} mục</span>
          {score.attach.lost ? <span className="ef-red num">{score.attach.lost} lạc dòng</span> : null}
          {score.attach.unused ? <span className="ef-red num">{score.attach.unused} tệp sót</span> : null}
        </span>
      ) : null}
      {attach?.status === "error" ? <span className="lab-cell__line lab-cell__sub ef-red" title={attach.error}>{attach.error}</span> : null}
      {run.status === "running" ? <span className="lab-cell__line lab-cell__sub"><Spinner label={fill ? "Đang đính kèm" : "Đang điền"} /></span> : null}
      {run.status === "cancelled" ? <span className="lab-cell__line lab-cell__sub faint">Đã dừng giữa chừng</span> : null}
      {run.startedAt ? (
        <span className="lab-cell__line lab-cell__sub faint num" title={`Bắt đầu ${formatDateTime(run.startedAt)}`}>
          {formatClock(run.startedAt)}{run.finishedAt ? ` → ${formatClock(run.finishedAt)}` : ""}
        </span>
      ) : null}
    </button>
  );
}

function StabilityCell({ cons, runs, attach }: { cons: Consistency | null; runs: number; attach: boolean }) {
  if (runs < 2) return <span className="faint">Chạy 1 lần — không so</span>;
  if (!cons || cons.runs.length < 2) return <span className="faint">Cần ≥ 2 lần điền xong</span>;
  const diff = cons.rows.length - cons.stable;
  return (
    <span className="lab-stab">
      <span className={diff ? "ef-red" : "lab-ok"}>
        <b className="num">{cons.stable}/{cons.rows.length}</b> field giống nhau ở {cons.runs.length} lần
      </span>
      {attach && cons.attachVariants ? (
        <span className={cons.attachVariants > 1 ? "ef-red" : "lab-ok"}>
          {cons.attachVariants > 1 ? `Đính kèm: ${cons.attachVariants} cách chia khác nhau` : "Đính kèm: mọi lần như nhau"}
        </span>
      ) : null}
    </span>
  );
}

function CompareTable({ cons, focus }: { cons: Consistency; focus: number }) {
  const unstable = cons.rows.filter((r) => !r.stable);
  const [onlyDiff, setOnlyDiff] = useState(unstable.length > 0);
  const rows = onlyDiff ? unstable : cons.rows;
  return (
    <div>
      <div className="lab-compare__bar">
        <span className="muted">
          {cons.runs.length} lần điền xong · <b className={unstable.length ? "ef-red" : "lab-ok"}>{unstable.length}</b> / {cons.rows.length} field có giá trị khác nhau giữa các lần
        </span>
        <label className="lab-check">
          <input type="checkbox" checked={onlyDiff} onChange={(e) => setOnlyDiff(e.target.checked)} /> Chỉ hiện field khác nhau
        </label>
      </div>
      {rows.length ? (
        <div className="table-wrap">
          <table className="mini-table lab-compare">
            <thead>
              <tr>
                <th>Field</th>
                {cons.runs.map((r) => <th key={r.run} className={r.run === focus ? "is-focus" : undefined}>Lần {r.run + 1}</th>)}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.key} className={row.stable ? undefined : "is-diff"}>
                  <td><span className="mono">{row.key}</span>{row.comp ? <small className="faint"> {row.comp}</small> : null}</td>
                  {row.values.map((v, i) => (
                    <td key={i} className={`${cons.runs[i].run === focus ? "is-focus" : ""}${!row.stable && (v ?? "") !== (row.values[0] ?? "") ? " is-odd" : ""}`}>
                      {v === null ? <span className="faint">(không trả)</span> : v === "" ? <span className="faint">(trống)</span> : v}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="lab-ok">Mọi field giống hệt nhau ở tất cả các lần.</p>}
    </div>
  );
}

function StepHead({ title, step, kind }: { title: string; step?: StepResult; kind: "autofill" | "attach" }) {
  if (!step) return null;
  const errors = Array.isArray(step.response?.errors) ? (step.response!.errors as string[]) : [];
  return (
    <div className="fix-step">
      <span className={`outcome outcome--${step.status === "partial" ? "partial" : step.status}`}><Dot status={step.status} /> {title}: {STATUS_TEXT[step.status]}</span>
      <span className="num muted">{formatMs(step.ms)}</span>
      {step.requestId ? (
        <>
          <span className="mono">{step.requestId}</span>
          <CopyButton text={step.requestId} label="Chép mã" />
          <a className="btn btn--sm" href={monitorHref(step.requestId, kind)} target="_blank" rel="noreferrer">Lượt xử lý <Icon name="external" size={13} /></a>
        </>
      ) : null}
      {step.error ? <span className="ef-red">{step.error}</span> : null}
      {errors.map((e) => <span key={e} className="ef-red fix-step__err">{e}</span>)}
    </div>
  );
}

// ---- tệp gốc + văn bản OCR của lần chạy ----------------------------------------------------------------------------

const errText = (reason: unknown) => (reason instanceof Error ? reason.message : String(reason));

function fileKind(file: DocFile): "pdf" | "image" | "other" {
  const type = file.type ?? "";
  if (type === "application/pdf" || /\.pdf$/i.test(file.name)) return "pdf";
  if (type.startsWith("image/") && !/heic|heif/i.test(type)) return "image";
  return "other";
}

const CACHE_TEXT: Record<string, string> = { miss: "OCR mới", hit: "Lấy từ cache", off: "Không dùng cache" };

/** Văn bản OCR; dịch vụ OCR ngăn trang bằng ký tự \f thì kẻ vạch "Trang i/N" như trên Monitor. */
function OcrText({ text }: { text: string }) {
  const pages = text.split("\f").map((p) => p.trim());
  while (pages.length > 1 && !pages[pages.length - 1]) pages.pop();
  if (pages.length < 2) return <pre className="lab-docs__ocr">{text}</pre>;
  return (
    <pre className="lab-docs__ocr">
      {pages.map((page, i) => (
        <Fragment key={i}>
          <span className="lab-docs__page">──── Trang {i + 1}/{pages.length} ────</span>{"\n"}{page}{i + 1 < pages.length ? "\n\n" : ""}
        </Fragment>
      ))}
    </pre>
  );
}

function FileViewer({ docs, file, onUrl }: { docs: DocSource; file: DocFile; onUrl: (url: string | null) => void }) {
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    let made: string | null = null;
    setUrl(null);
    setError("");
    onUrl(null);
    if (!file.available) return undefined;
    docs.blob(file.index)
      .then((blob) => {
        if (!alive) return;
        const typed = blob.type || !file.type ? blob : new Blob([blob], { type: file.type });
        made = URL.createObjectURL(typed);
        setUrl(made);
        onUrl(made);
      })
      .catch((reason) => { if (alive) setError(errText(reason)); });
    return () => {
      alive = false;
      if (made) URL.revokeObjectURL(made);
    };
    // onUrl là setState của cha, không đổi giữa các lần render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [docs, file.index, file.available, file.type]);

  if (!file.available) return <div className="lab-docs__empty faint">Ca không còn giữ tệp gốc này.</div>;
  if (error) return <div className="lab-docs__empty ef-red">{error}</div>;
  if (!url) return <div className="lab-docs__empty"><Spinner label="Đang tải tệp…" /></div>;
  const kind = fileKind(file);
  if (kind === "pdf") return <iframe className="lab-docs__frame" title={file.name} src={url} />;
  if (kind === "image") return <div className="lab-docs__image"><img src={url} alt={file.name} /></div>;
  return <div className="lab-docs__empty faint">Trình duyệt không xem trước được loại tệp này ({file.type ?? "không rõ"}). Bấm Tải tệp để mở.</div>;
}

function DocsView({ docs, phase, n, pick, setPick }: { docs: DocSource; phase: string; n: number; pick: number; setPick: (i: number) => void }) {
  const [files, setFiles] = useState<DocFile[] | null>(null);
  const [filesError, setFilesError] = useState("");
  const [ocr, setOcr] = useState<RunOcr | null>(null);
  const [ocrError, setOcrError] = useState("");
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    docs.files().then((list) => { if (alive) setFiles(list); }).catch((reason) => { if (alive) setFilesError(errText(reason)); });
    return () => { alive = false; };
  }, [docs]);
  useEffect(() => {
    let alive = true;
    setOcr(null);
    setOcrError("");
    docs.ocr(phase, n).then((data) => { if (alive) setOcr(data); }).catch((reason) => { if (alive) setOcrError(errText(reason)); });
    return () => { alive = false; };
  }, [docs, phase, n]);

  if (filesError) return <p className="ef-red">{filesError}</p>;
  if (!files) return <Spinner label="Đang tải danh sách tệp…" />;
  if (!files.length) return <p className="faint">Ca này không có tệp gốc.</p>;
  const index = Math.min(pick, files.length - 1);
  const file = files[index];
  const own = ocr?.files.find((f) => f.index === index);
  const text = own?.text ?? null;
  const combined = text === null && ocr?.text ? ocr.text : null;

  return (
    <div className="lab-docs">
      <ul className="lab-docs__list" aria-label="Tệp của ca">
        {files.map((f) => {
          const o = ocr?.files.find((x) => x.index === f.index);
          return (
            <li key={f.index}>
              <button type="button" className={f.index === index ? "is-selected" : undefined} aria-pressed={f.index === index} onClick={() => setPick(f.index)} title={f.name}>
                <span className="lab-docs__name">{f.name}</span>
                <small className="faint">
                  {[f.type === "application/pdf" ? "PDF" : f.type?.replace(/^image\//, "ảnh ") ?? null, formatBytes(f.size), f.pages ? `${f.pages} trang` : null].filter(Boolean).join(" · ")}
                </small>
                {ocr && o && !o.text && !ocr.text ? <small className="ef-red">Lần này không có OCR</small> : null}
                {o?.error ? <small className="ef-red">{o.error}</small> : null}
              </button>
            </li>
          );
        })}
      </ul>

      <div className="lab-docs__viewer">
        <FileViewer docs={docs} file={file} onUrl={setUrl} />
      </div>

      <div className="lab-docs__side">
        <div className="lab-docs__head">
          <span className="lab-docs__label">Tệp</span>
          {url ? <a className="btn btn--sm" href={url} download={file.name}><Icon name="download" size={13} /> Tải tệp</a> : null}
        </div>
        <dl className="lab-docs__meta">
          <dt>Tên</dt><dd>{file.name}</dd>
          <dt>Loại</dt><dd>{file.type ?? "—"}</dd>
          <dt>Dung lượng</dt><dd className="num">{formatBytes(file.size)}</dd>
          <dt>Số trang</dt><dd className="num">{file.pages ?? own?.pages ?? "—"}</dd>
          {file.sha256 ? <><dt>sha256</dt><dd className="mono lab-docs__hash">{file.sha256}</dd></> : null}
          {own?.cache ? <><dt>OCR lần này</dt><dd className={own.cache === "hit" ? "ef-red" : undefined}>{CACHE_TEXT[own.cache] ?? own.cache}{own.provider ? ` · ${own.provider}` : ""}{own.ms ? ` · ${formatMs(own.ms)}` : ""}</dd></> : null}
          {ocr?.requestId ? <><dt>Mã req</dt><dd className="mono">{ocr.requestId}</dd></> : null}
        </dl>

        <div className="lab-docs__head">
          <span className="lab-docs__label">Văn bản OCR{text ? <small className="faint num"> · {text.length.toLocaleString("vi-VN")} ký tự</small> : null}</span>
          {text || combined ? <CopyButton text={text ?? combined ?? ""} label="Chép" /> : null}
        </div>
        {ocrError ? <p className="ef-red">{ocrError}</p> : !ocr ? <Spinner label="Đang tải OCR…" /> : text ? <OcrText text={text} /> : combined ? (
          <>
            <p className="faint lab-docs__note">Không tách được theo từng tệp, hiện văn bản OCR gộp của cả lần chạy.</p>
            <OcrText text={combined} />
          </>
        ) : <p className="faint">Lần chạy này không ghi văn bản OCR của tệp này.</p>}
      </div>
    </div>
  );
}

function RunDetailView({ batch, run, cons, tab, setTab, docs, pick, setPick }: {
  batch: Batch; run: LabRun; cons: Consistency | null; tab: Tab; setTab: (t: Tab) => void;
  docs?: DocSource; pick: number; setPick: (i: number) => void;
}) {
  const hasAttach = batch.settings.attach;
  const detail = useMemo(() => asRunDetail(batch, run), [batch, run]);
  const phase = batch.sets[run.set]?.phase;
  const tabs: { key: Tab; label: string; show: boolean }[] = [
    { key: "form", label: "Mô phỏng form", show: batch.settings.fill },
    { key: "attach", label: "Mô phỏng đính kèm", show: hasAttach },
    { key: "docs", label: "Tệp & OCR", show: !!docs && !!phase },
    { key: "compare", label: `So sánh các lần của ${batch.sets[run.set]?.name ?? "bộ"}`, show: true },
    { key: "json", label: "Output máy chủ", show: true },
  ];
  return (
    <section className="lab-detail" aria-label="Chi tiết lượt">
      <div className="lab-detail__head">
        <h2>{batch.sets[run.set]?.name} · Lần {run.run + 1}</h2>
        <span className="faint">{(batch.sets[run.set]?.files ?? []).join(" · ")}</span>
      </div>
      {run.startedAt ? (
        <p className="muted num lab-detail__time">
          Bắt đầu {formatDateTime(run.startedAt)}
          {run.finishedAt ? <> · kết thúc {formatDateTime(run.finishedAt)} ({formatMs(new Date(run.finishedAt).getTime() - new Date(run.startedAt).getTime())})</> : null}
        </p>
      ) : null}
      <StepHead title="Điền" step={run.fill} kind="autofill" />
      <StepHead title="Đính kèm" step={run.attach} kind="attach" />
      <div className="tabs" role="tablist" aria-label="Chi tiết lượt">
        {tabs.filter((t) => t.show).map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}>{t.label}</button>
        ))}
      </div>
      {tab === "form" ? (
        run.fill && run.fill.status !== "error" ? <FormSimulation run={detail} /> : <p className="faint">Lượt này không có kết quả điền.</p>
      ) : null}
      {tab === "attach" ? (
        run.attach && run.attach.status !== "error" ? <AttachSimulation run={detail} /> : <p className="faint">Lượt này không có kế hoạch đính kèm.</p>
      ) : null}
      {tab === "docs" && docs && phase ? <DocsView docs={docs} phase={phase} n={run.run + 1} pick={pick} setPick={setPick} /> : null}
      {tab === "compare" ? (cons && cons.runs.length > 1 ? <CompareTable cons={cons} focus={run.run} /> : <p className="faint">Cần ít nhất 2 lần điền xong của bộ này để so.</p>) : null}
      {tab === "json" ? (
        <div className="layers">
          <div className="panel panel__body"><div className="section-title">Điền (fill)</div><Json value={run.fill?.response ?? run.fill?.error} tall empty="Không gọi điền" /></div>
          {hasAttach ? <div className="panel panel__body"><div className="section-title">Đính kèm (attach)</div><Json value={run.attach?.response ?? run.attach?.error} tall empty="Không gọi đính kèm" /></div> : null}
        </div>
      ) : null}
    </section>
  );
}

export default function Results({ batch, docs }: { batch: Batch; docs?: DocSource }) {
  const [scorer, setScorer] = useState<Scorer | null>(null);
  const [scorerError, setScorerError] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  // Tab (và tệp đang xem ở tab Tệp & OCR) giữ nguyên khi chuyển lượt → bấm lần lượt các ô để so cùng một góc nhìn.
  const [tab, setTab] = useState<Tab>(batch.settings.fill ? "form" : "attach");
  const [pick, setPick] = useState(0);

  useEffect(() => {
    let active = true;
    loadScorer(batch.procedure)
      .then((s) => { if (active) setScorer(s); })
      .catch((e) => { if (active) setScorerError(e instanceof Error ? e.message : String(e)); });
    return () => { active = false; };
  }, [batch.procedure]);

  const scores = useMemo(() => {
    const map = new Map<string, RunScore>();
    if (!scorer) return map;
    for (const run of batch.runs) {
      if (!run.fill && !run.attach) continue;
      map.set(runKey(run), {
        form: run.fill && run.fill.status !== "error" ? scorer.form(runFields(run)) : null,
        attach: scoreAttach(run, batch.sets[run.set]?.files.length ?? 0, scorer.components),
      });
    }
    return map;
  }, [batch, scorer]);

  const cons = useMemo(() => batch.sets.map((_, i) => consistency(batch, i)), [batch]);
  const runCount = Math.max(...batch.runs.map((r) => r.run + 1));

  // Tự mở lượt đầu tiên chạy xong để có cái xem ngay.
  const firstDone = batch.runs.find((r) => r.status === "done");
  useEffect(() => {
    if (!selected && firstDone) setSelected(runKey(firstDone));
  }, [selected, firstDone]);

  const done = batch.runs.filter((r) => r.status === "done");
  const fills = done.map((r) => r.fill).filter(Boolean) as StepResult[];
  const attaches = done.map((r) => r.attach).filter(Boolean) as StepResult[];
  const reds = done.map((r) => scores.get(runKey(r))?.form?.red).filter((n): n is number => typeof n === "number");
  const comparable = cons.filter((c): c is Consistency => !!c && c.runs.length > 1);
  const stable = comparable.reduce((n, c) => n + c.stable, 0);
  const total = comparable.reduce((n, c) => n + c.rows.length, 0);
  const failed = fills.filter((f) => f.status === "error").length + attaches.filter((a) => a.status === "error").length;
  const avgRed = avg(reds);
  const current = batch.runs.find((r) => runKey(r) === selected);

  return (
    <section className="lab-results" aria-label="Kết quả điền">
      <div className="kpis">
        <div className="kpi"><span>Lượt xong</span><b>{done.length}/{batch.runs.length}</b><small>{failed ? `${failed} lần gọi lỗi` : "không lần gọi nào lỗi"}</small></div>
        <div className="kpi"><span>Điền trung bình</span><b>{formatMs(avg(fills.filter((f) => f.status !== "error").map((f) => f.ms)))}</b><small>{fills.filter((f) => f.status === "partial").length} lượt có cảnh báo</small></div>
        <div className="kpi"><span>Đính kèm trung bình</span><b>{batch.settings.attach ? formatMs(avg(attaches.filter((a) => a.status !== "error").map((a) => a.ms))) : "—"}</b><small>{batch.settings.attach ? (batch.settings.split ? "có tách giấy tờ" : "không tách giấy tờ") : "thủ tục chỉ điền"}</small></div>
        <div className="kpi"><span>Ô đỏ trên cổng (TB)</span><b className={avgRed ? "ef-red" : undefined}>{avgRed === null ? "—" : avgRed.toLocaleString("vi-VN", { maximumFractionDigits: 1 })}</b><small>{scorerError ? "không nạp được mẫu form" : scorer ? "theo mô phỏng form" : "đang nạp mẫu form…"}</small></div>
        <div className="kpi"><span>Field ổn định giữa các lần</span><b className={total && stable < total ? "ef-red" : undefined}>{total ? `${Math.round((stable / total) * 100)}%` : "—"}</b><small>{total ? `${stable}/${total} field ở ${comparable.length} bộ` : "cần ≥ 2 lần mỗi bộ"}</small></div>
      </div>

      <div className="table-wrap lab-matrix-wrap">
        <table className="lab-matrix">
          <thead>
            <tr>
              <th>Đợt chạy</th>
              {Array.from({ length: runCount }, (_, i) => <th key={i}>Lần {i + 1}</th>)}
              <th>Giữa các lần</th>
            </tr>
          </thead>
          <tbody>
            {batch.sets.map((set, si) => (
              <tr key={si}>
                <th scope="row">
                  <span className="lab-matrix__set">{set.name}</span>
                  <small className="faint">{set.files.length} tệp</small>
                </th>
                {Array.from({ length: runCount }, (_, ri) => {
                  const run = batch.runs.find((r) => r.set === si && r.run === ri);
                  return (
                    <td key={ri}>
                      {run ? <RunCell run={run} score={scores.get(runKey(run))} selected={selected === runKey(run)} onSelect={() => setSelected(runKey(run))} /> : null}
                    </td>
                  );
                })}
                <td><StabilityCell cons={cons[si]} runs={runCount} attach={batch.settings.attach} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {current && current.status !== "queued" ? <RunDetailView key={runKey(current)} batch={batch} run={current} cons={cons[current.set]} tab={tab} setTab={setTab} docs={docs} pick={pick} setPick={setPick} /> : null}
    </section>
  );
}
