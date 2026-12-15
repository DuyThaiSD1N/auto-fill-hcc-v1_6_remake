import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Icon from "../components/Icon";
import { ErrorNotice, PageLoading, Spinner } from "../components/Status";
import { match, navigate, onLinkClick, useLocation } from "../router";
import { LAB_AUTH_EXPIRED_EVENT, labSession, loginLab, validateLabSession, type LabUser } from "./api";
import AgentPage from "./auto/AutoTest";
import MonitorPage, { MonitorBanner } from "./auto/Monitor";
import { useAgentMe, type AgentMe, type WaitingJob } from "./auto/api";
import ConfigPage from "./tools/ConfigPage";
import LabRunPage from "./tools/LabRunPage";
import { LabRunResultPage, LabRunsPage } from "./tools/LabRunsPages";
import PickerPage from "./tools/PickerPage";
import SuitesPage from "./tools/SuitesPage";

// Web Auto test (12008) là một server riêng, không gắn vào Monitor (người dùng chốt 06/12/2026): ba mục Agent tự sửa, Xem lượt,
// Ca test; mỗi màn một đường dẫn để gửi link cho nhau.
const NAV = [
  { to: "/agent", label: "Agent tự sửa", icon: "wrench" as const, match: (p: string) => p === "/" || p.startsWith("/agent") },
  // Xem lượt = Tái hiện lượt + Nội dung trợ lý điền (cùng một màn, khác tab).
  { to: "/replay", label: "Xem lượt", icon: "play" as const, match: (p: string) => p.startsWith("/replay") || p.startsWith("/fill") },
  // Ca test = Bộ ca test + Lần chạy + Cấu hình ghi (tab ở đầu trang, CaTestTabs trong tools/parts.tsx).
  { to: "/suites", label: "Ca test", icon: "flask" as const,
    match: (p: string) => ["/suites", "/runs", "/config"].some((x) => p.startsWith(x)) },
  // Giám sát hạ tầng liên tục (agents/monitor.py): backend trợ lý nhân dân, OCR, LLM, GPU, hàng chờ vLLM + người trực.
  { to: "/monitor", label: "Giám sát", icon: "gauge" as const, match: (p: string) => p.startsWith("/monitor") },
];

// Số feedback tester gửi chưa dev nhận + ca đang chờ người bấm: tải lại mỗi 15 giây để thấy ngay mà không phải mở Agent tự sửa.
const INBOX_POLL_MS = 15_000;
const WAITING_LABEL: Record<WaitingJob["kind"], string> = {
  plan: "duyệt kế hoạch", approve: "duyệt bản sửa", hold: "lỗi, chờ bấm chạy lại",
};
const FEEDBACK_HOME = "/agent?filter=handoff";

const THEME_KEY = "hcc_monitor_theme";
// Thanh bên thu gọn chỉ còn biểu tượng (nút 3 gạch ở góc trên, 15/12/2026); nhớ trên trình duyệt này.
const SIDEBAR_KEY = "at_sidebar_mini";
const NARROW = "(max-width: 1023px)";

function useTheme() {
  const [theme, setTheme] = useState<string>(() => {
    try { return localStorage.getItem(THEME_KEY) || ""; } catch { return ""; }
  });
  useEffect(() => {
    const root = document.documentElement;
    if (theme) root.dataset.theme = theme; else delete root.dataset.theme;
    try {
      if (theme) localStorage.setItem(THEME_KEY, theme); else localStorage.removeItem(THEME_KEY);
    } catch { /* storage bị chặn → chỉ áp dụng trong phiên */ }
  }, [theme]);
  const dark = theme === "dark" || (!theme && window.matchMedia("(prefers-color-scheme: dark)").matches);
  return { dark, toggle: () => setTheme(dark ? "light" : "dark") };
}

function Brand() {
  return (
    <div className="brand">
      <span className="brand__mark" aria-hidden="true"><span /><span /><span /><span /></span>
      <span className="brand__words"><strong>Tự động kiểm thử</strong><span>Trợ lý nhân dân</span></span>
    </div>
  );
}

function LoginPage({ onSuccess }: { onSuccess: (user: LabUser) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!username.trim() || !password) return;
    setLoading(true);
    setError("");
    try {
      onSuccess(await loginLab(username.trim(), password));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không đăng nhập được. Thử lại.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main id="main-content" className="login">
      <form className="login-card" onSubmit={submit}>
        <Brand />
        <p className="muted lab-login-hint">Đăng nhập bằng tài khoản super_admin của hệ thống Trợ lý nhân dân.</p>
        <label className="field">
          <span>Tên đăng nhập</span>
          <input className="input" autoComplete="username" autoFocus disabled={loading} value={username} onChange={(e) => setUsername(e.target.value)} />
        </label>
        <label className="field">
          <span>Mật khẩu</span>
          <span className="field__pw">
            <input className="input" autoComplete="current-password" disabled={loading} type={showPassword ? "text" : "password"}
                   value={password} onChange={(e) => setPassword(e.target.value)} />
            <button className="btn btn--icon btn--ghost" type="button" onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}>
              <Icon name={showPassword ? "eye-off" : "eye"} size={16} />
            </button>
          </span>
        </label>
        {error ? <div className="form-error" role="alert">{error}</div> : null}
        <button className="btn btn--primary" style={{ height: 38 }} type="submit" disabled={loading || !username.trim() || !password}>
          {loading ? <Spinner label="Đang đăng nhập" /> : "Đăng nhập"}
        </button>
      </form>
    </main>
  );
}

export default function LabApp() {
  const [auth, setAuth] = useState<"checking" | "signed-out" | "signed-in">("checking");
  const [user, setUser] = useState<LabUser | null>(labSession.user);

  const signOut = useCallback(() => {
    labSession.clear();
    setUser(null);
    setAuth("signed-out");
  }, []);

  useEffect(() => {
    let active = true;
    validateLabSession().then((u) => {
      if (!active) return;
      setUser(u);
      setAuth(u ? "signed-in" : "signed-out");
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    window.addEventListener(LAB_AUTH_EXPIRED_EVENT, signOut);
    return () => window.removeEventListener(LAB_AUTH_EXPIRED_EVENT, signOut);
  }, [signOut]);

  if (auth === "checking") return <PageLoading label="Đang kiểm tra phiên…" />;
  if (auth === "signed-out" || !user) return <LoginPage onSuccess={(u) => { setUser(u); setAuth("signed-in"); }} />;
  return <Shell user={user} onLogout={signOut} />;
}

/** Cuối thanh bên trái: dev có nút mở hộp feedback tester gửi; tester thấy vai của mình. */
function AgentRoleBox({ me, current }: { me: AgentMe; current: boolean }) {
  if (me.role === "dev") {
    return (
      <a className={`nav-feedback${me.inbox ? " has-new" : ""}`} href={FEEDBACK_HOME} aria-current={current ? "page" : undefined}
         onClick={(e) => onLinkClick(e, FEEDBACK_HOME)}
         title="Ca tester đã gửi feedback, chưa dev nào nhận. Mở ca rồi bấm Nhận feedback để agent sửa code.">
        <Icon name="document" size={16} />
        <span className="nav-feedback__text">
          <b>Feedback từ tester</b>
          <small>{me.inbox ? `${me.inbox} ca chờ dev nhận` : "Chưa có ca nào chờ nhận"}</small>
        </span>
        {me.inbox ? <span className="nav-feedback__n num">{me.inbox}</span> : null}
      </a>
    );
  }
  return (
    <div className="nav-feedback nav-feedback--tester">
      <Icon name="user" size={16} />
      <span className="nav-feedback__text">
        <b>Vai: Tester</b>
        <small>Tạo ca, đọc kế hoạch rồi gửi feedback cho dev</small>
      </span>
    </div>
  );
}

const canNotify = typeof window !== "undefined" && "Notification" in window;

/** Ca đang chờ người bấm: số đếm trên tiêu đề tab, và thông báo trình duyệt (nếu đã cho phép) khi có ca MỚI phải bấm — ca quá giờ
 * không ai bấm thì tự dừng hoặc hỏng (08/11/2026: "Quá 30 phút không thấy bấm tiếp"). Ca đã chờ sẵn lúc mở trang không báo lại. */
// Nhắc lại một lần khi khung chờ còn từng này phút (quá giờ thì ca tự dừng, hoàn tác).
const REMIND_MIN = 10;

/** Số phút còn lại tới hạn chót của ca chờ (null nếu dịch vụ bản cũ không gửi hạn chót). */
function minutesLeft(item: WaitingJob, nowMs = Date.now()): number | null {
  if (!item.deadline) return null;
  const left = (new Date(item.deadline).getTime() - nowMs) / 60_000;
  return Number.isFinite(left) ? left : null;
}

function notifyWaiting(title: string, item: WaitingJob) {
  const note = new Notification(title, {
    body: `${item.label ?? "Agent tự sửa"} · ${item.requestId}`, tag: `${item.id}:${item.kind}`, renotify: true,
  } as NotificationOptions);
  note.onclick = () => {
    window.focus();
    navigate(`/agent/${encodeURIComponent(item.id)}`);
    note.close();
  };
}

/** Ca đang chờ người bấm: số đếm trên tiêu đề tab, và thông báo trình duyệt (nếu đã cho phép) khi có ca MỚI phải bấm — ca quá giờ
 * không ai bấm thì tự dừng hoặc hỏng (08/11/2026: "Quá 30 phút không thấy bấm tiếp"). Ca đã chờ sẵn lúc mở trang không báo lại,
 * nhưng còn dưới REMIND_MIN phút thì nhắc thêm một lần (kể cả ca có từ trước khi mở trang). */
function useWaitingAlert(waiting: WaitingJob[] | undefined) {
  const seen = useRef<Set<string> | null>(null);
  const reminded = useRef<Set<string>>(new Set());
  const baseTitle = useRef(document.title);
  useEffect(() => {
    if (!waiting) return;
    const key = (item: WaitingJob) => `${item.id}:${item.kind}:${item.since ?? ""}`;
    const fresh = seen.current ? waiting.filter((item) => !seen.current?.has(key(item))) : [];
    seen.current = new Set(waiting.map(key));
    const urgent = waiting.filter((item) => {
      const left = minutesLeft(item);
      return left !== null && left > 0 && left <= REMIND_MIN && !reminded.current.has(key(item));
    });
    const prefix = urgent.length || waiting.some((item) => (minutesLeft(item) ?? Infinity) <= REMIND_MIN) ? "⚠ " : "";
    document.title = waiting.length ? `${prefix}(${waiting.length}) ${baseTitle.current}` : baseTitle.current;
    if (!canNotify || Notification.permission !== "granted") return;
    for (const item of fresh) notifyWaiting(`Ca chờ bạn ${WAITING_LABEL[item.kind]}`, item);
    for (const item of urgent) {
      reminded.current.add(key(item));
      notifyWaiting(`Còn ${Math.max(1, Math.round(minutesLeft(item) ?? 0))} phút: ca chờ bạn ${WAITING_LABEL[item.kind]}`, item);
    }
  }, [waiting]);
  useEffect(() => () => { document.title = baseTitle.current; }, []);
}

/** Thanh bên: các ca đang chờ người bấm, mở thẳng ca chờ lâu nhất; nút bật thông báo trình duyệt. */
function WaitingBox({ waiting }: { waiting: WaitingJob[] }) {
  const [permission, setPermission] = useState(canNotify ? Notification.permission : "denied");
  const first = waiting[0];
  const href = first ? `/agent/${encodeURIComponent(first.id)}` : "";
  const kinds = [...new Set(waiting.map((item) => WAITING_LABEL[item.kind]))].join(", ");
  // Hạn chót gần nhất trong các ca đang chờ (khung duyệt chờ 60 phút, lỗi chờ chạy lại 120 phút nên ca chờ lâu nhất chưa chắc sát hạn).
  const lefts = waiting.map((item) => minutesLeft(item)).filter((value): value is number => value !== null);
  const left = lefts.length ? Math.min(...lefts) : null;
  const leftText = (item: WaitingJob) => {
    const value = minutesLeft(item);
    return value === null ? "" : value <= 0 ? " (đã tới hạn)" : ` (còn ${Math.max(1, Math.round(value))} phút)`;
  };
  return (
    <>
      {first ? (
        <a className="nav-feedback has-new" href={href} onClick={(e) => onLinkClick(e, href)}
           title={waiting.map((item) => `${item.label ?? item.requestId}: ${WAITING_LABEL[item.kind]}${leftText(item)}`).join("\n")}>
          <Icon name="alert" size={16} />
          <span className="nav-feedback__text">
            <b>Ca chờ bạn bấm</b>
            <small>{waiting.length > 1 ? `${waiting.length} ca: ${kinds}` : `${first.label ?? first.requestId}: ${kinds}`}</small>
            {left !== null ? (
              <small className={left <= REMIND_MIN ? "nav-feedback__late" : undefined}>
                {left <= 0 ? "Có ca đã tới hạn" : `${waiting.length > 1 ? "Sát hạn nhất còn" : "Còn"} ${Math.max(1, Math.round(left))} phút`}
              </small>
            ) : null}
          </span>
          <span className="nav-feedback__n num">{waiting.length}</span>
        </a>
      ) : null}
      {permission === "default" ? (
        <button className="btn btn--sm btn--ghost nav-notify" type="button"
                title="Báo trên máy khi có ca cần duyệt hoặc bị lỗi, kể cả khi đang mở tab khác"
                onClick={() => void Notification.requestPermission().then(setPermission)}>
          <Icon name="alert" size={14} /> Bật thông báo khi ca chờ duyệt
        </button>
      ) : null}
    </>
  );
}

/** Tìm nhanh: mã hỗ trợ req_… → mở màn Xem lượt của lượt đó. */
function QuickSearch() {
  const [text, setText] = useState("");
  const [error, setError] = useState(false);
  function submit(event: FormEvent) {
    event.preventDefault();
    const q = text.trim();
    if (!q) return;
    if (!/^req_[a-z0-9]+$/i.test(q)) {
      setError(true);
      return;
    }
    navigate(`/replay/${encodeURIComponent(q)}`);
    setText("");
  }
  return (
    <form className="quick-search" role="search" onSubmit={submit}>
      <Icon name="search" size={16} />
      <input aria-label="Xem lượt theo mã hỗ trợ" aria-invalid={error || undefined}
             placeholder="Mã hỗ trợ req_… → xem lượt" value={text}
             onChange={(e) => { setText(e.target.value); setError(false); }} />
    </form>
  );
}

function Routes() {
  const { path, query } = useLocation();
  let params: Record<string, string> | null;
  if (path === "/" || path === "/agent") {
    return <AgentPage key={`${query.get("req") ?? ""}|${query.get("filter") ?? ""}`} initialRequest={query.get("req") ?? undefined}
                      initialDescription={query.get("desc") ?? undefined} initialFilter={query.get("filter")} />;
  }
  if ((params = match("/agent/:job", path))) return <AgentPage key={params.job} jobId={params.job} />;
  if (path === "/replay") return <PickerPage target="replay" />;
  if (path === "/fill") return <PickerPage target="fill" />;
  if ((params = match("/replay/:id", path))) {
    const tab = query.get("tab");
    return <LabRunPage key={params.id} requestId={params.id} view={tab === "files" || tab === "raw" ? tab : "flow"} />;
  }
  if ((params = match("/fill/:id", path))) return <LabRunPage key={params.id} requestId={params.id} view="fill" />;
  if (path === "/suites") return <SuitesPage />;
  if (path === "/runs") return <LabRunsPage />;
  if ((params = match("/runs/:no", path)) && /^\d+$/.test(params.no)) return <LabRunResultPage key={params.no} no={Number(params.no)} />;
  if (path === "/config") return <ConfigPage />;
  if (path === "/monitor") return <MonitorPage />;
  return <ErrorNotice message="Không có trang này." />;
}

function Shell({ user, onLogout }: { user: LabUser; onLogout: () => void }) {
  const loc = useLocation();
  const { dark, toggle } = useTheme();
  const [navOpen, setNavOpen] = useState(false);
  // Vai trong Agent tự sửa (tester / dev) + số feedback chờ dev; máy không chia vai thì không hiện gì thêm.
  const me = useAgentMe(true, INBOX_POLL_MS);
  const roles = me?.split ? me : null;
  useWaitingAlert(me?.waiting);
  useEffect(() => setNavOpen(false), [loc.path]);
  const [mini, setMini] = useState(() => {
    try { return localStorage.getItem(SIDEBAR_KEY) === "1"; } catch { return false; }
  });
  useEffect(() => {
    try { if (mini) localStorage.setItem(SIDEBAR_KEY, "1"); else localStorage.removeItem(SIDEBAR_KEY); } catch { /* storage bị chặn */ }
  }, [mini]);
  // Màn hẹp: thanh bên là ngăn kéo (nút menu ở thanh trên mở), nút 3 gạch trong ngăn kéo thì đóng ngăn kéo.
  const toggleSide = () => {
    if (window.matchMedia(NARROW).matches) setNavOpen(false); else setMini((v) => !v);
  };
  const waitingCount = me?.waiting?.length ?? 0;

  return (
    <div className="shell" data-nav={navOpen ? "open" : "closed"} data-side={mini ? "mini" : "full"}>
      <aside className="sidebar" aria-label="Điều hướng">
        <div className="sidebar__head">
          <button className="btn btn--icon btn--ghost sidebar__toggle" type="button" onClick={toggleSide}
                  aria-label={mini ? "Mở rộng thanh bên" : "Thu gọn thanh bên"} aria-expanded={!mini}
                  title={mini ? "Mở rộng thanh bên" : "Thu gọn thanh bên"}>
            <Icon name="menu" size={18} />
          </button>
          <Brand />
        </div>
        <nav className="nav">
          {NAV.map((item) => (
            <a key={item.to} href={item.to} aria-current={item.match(loc.path) ? "page" : undefined}
               title={mini ? item.label : undefined} onClick={(e) => onLinkClick(e, item.to)}>
              <Icon name={item.icon} size={16} /> <span className="nav__label">{item.label}</span>
              {mini && item.to === "/agent" && waitingCount ? <span className="nav__dot num" aria-label={`${waitingCount} ca chờ bấm`}>{waitingCount}</span> : null}
            </a>
          ))}
        </nav>
        {me ? <WaitingBox waiting={me.waiting ?? []} /> : null}
        {roles ? <AgentRoleBox me={roles} current={loc.path === "/agent" && loc.query.get("filter") === "handoff"} /> : null}
      </aside>

      <header className="topbar">
        <button className="btn btn--icon btn--ghost topbar__menu" type="button" aria-label="Mở menu"
                onClick={() => setNavOpen((v) => !v)}>
          <Icon name="menu" />
        </button>
        <QuickSearch />
        <div className="topbar__right">
          <button className="btn btn--icon btn--ghost" type="button" onClick={toggle}
                  aria-label={dark ? "Chuyển giao diện sáng" : "Chuyển giao diện tối"}>
            <Icon name={dark ? "sun" : "moon"} size={16} />
          </button>
          <span className="account" title={user.username}>{user.name || user.username}</span>
          {roles ? <span className={`at-role at-role--${roles.role}`}>{roles.role === "dev" ? "Dev" : "Tester"}</span> : null}
          <button className="btn btn--icon btn--ghost" type="button" onClick={onLogout} aria-label="Đăng xuất">
            <Icon name="logout" size={16} />
          </button>
        </div>
      </header>

      <main id="main-content" className="main" tabIndex={-1}>
        <MonitorBanner hidden={loc.path.startsWith("/monitor")} />
        <Routes />
      </main>
    </div>
  );
}
