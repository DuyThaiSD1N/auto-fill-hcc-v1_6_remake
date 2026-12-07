import { useCallback, useEffect, useState, type FormEvent } from "react";
import Icon from "../components/Icon";
import { ErrorNotice, PageLoading, Spinner } from "../components/Status";
import { match, navigate, onLinkClick, useLocation } from "../router";
import { LAB_AUTH_EXPIRED_EVENT, labSession, loginLab, validateLabSession, type LabUser } from "./api";
import AgentPage from "./auto/AutoTest";
import { useAgentMe, type AgentMe } from "./auto/api";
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
];

// Số feedback tester gửi chưa dev nhận: tải lại mỗi 30 giây để dev thấy feedback mới mà không phải mở Agent tự sửa.
const INBOX_POLL_MS = 30_000;
const FEEDBACK_HOME = "/agent?filter=handoff";

const THEME_KEY = "hcc_monitor_theme";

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
                      initialFilter={query.get("filter")} />;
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
  return <ErrorNotice message="Không có trang này." />;
}

function Shell({ user, onLogout }: { user: LabUser; onLogout: () => void }) {
  const loc = useLocation();
  const { dark, toggle } = useTheme();
  const [navOpen, setNavOpen] = useState(false);
  // Vai trong Agent tự sửa (tester / dev) + số feedback chờ dev; máy không chia vai thì không hiện gì thêm.
  const me = useAgentMe(true, INBOX_POLL_MS);
  const roles = me?.split ? me : null;
  useEffect(() => setNavOpen(false), [loc.path]);

  return (
    <div className="shell" data-nav={navOpen ? "open" : "closed"}>
      <aside className="sidebar" aria-label="Điều hướng">
        <Brand />
        <nav className="nav">
          {NAV.map((item) => (
            <a key={item.to} href={item.to} aria-current={item.match(loc.path) ? "page" : undefined}
               onClick={(e) => onLinkClick(e, item.to)}>
              <Icon name={item.icon} size={16} /> {item.label}
            </a>
          ))}
        </nav>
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

      <main id="main-content" className="main" tabIndex={-1}><Routes /></main>
    </div>
  );
}
