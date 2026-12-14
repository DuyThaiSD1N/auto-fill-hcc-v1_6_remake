import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, setUnauthorizedHandler, type CategoryMeta, type Me } from "./api";
import { BugReportsPage } from "./pages/BugReports";
import { DossierPage } from "./pages/Dossier";
import { GroupPage } from "./pages/Group";
import { GroupsPage } from "./pages/Groups";
import { InfraPage } from "./pages/Infra";
import { KnownIssuesPage } from "./pages/KnownIssues";
import { UsersPage } from "./pages/Users";
import { ErrorBox, go, href, useRoute } from "./ui";
import "./styles.css";

function Login({ onDone }: { onDone: (me: Me) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      className="login"
      onSubmit={(e) => {
        e.preventDefault();
        setError(null);
        api("/api/login", { method: "POST", json: { username, password } })
          .then(() => api<Me>("/api/me"))
          .then(onDone)
          .catch((err: Error) => setError(err.message));
      }}
    >
      <h1>Support tự động</h1>
      <p className="muted">Trợ lý nhân dân — trang dành cho người trực hỗ trợ</p>
      <input autoFocus placeholder="Tên đăng nhập" value={username} onChange={(e) => setUsername(e.target.value)} />
      <input type="password" placeholder="Mật khẩu" value={password} onChange={(e) => setPassword(e.target.value)} />
      <ErrorBox error={error} />
      <button className="btn btn--primary">Đăng nhập</button>
    </form>
  );
}

const NAV = [
  ["/", "Sự cố"],
  ["/bao-loi", "Báo lỗi từ xã"],
  ["/loi-da-biet", "Lỗi đã biết"],
  ["/ha-tang", "Hạ tầng"],
] as const;

function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [categories, setCategories] = useState<CategoryMeta[]>([]);
  const route = useRoute();

  useEffect(() => {
    setUnauthorizedHandler(() => setMe(null));
    api<Me>("/api/me").then(setMe).catch(() => setMe(null));
  }, []);
  useEffect(() => {
    if (me) api<{ categories: CategoryMeta[] }>("/api/meta").then((m) => setCategories(m.categories)).catch(() => {});
  }, [me]);

  if (me === undefined) return null;
  if (me === null) return <Login onDone={setMe} />;

  const path = route.path;
  let page;
  if (path.startsWith("/nhom/")) page = <GroupPage fp={path.slice(6)} me={me} />;
  else if (path === "/ho-so") page = <DossierPage route={route} me={me} />;
  else if (path === "/bao-loi") page = <BugReportsPage route={route} />;
  else if (path === "/loi-da-biet") page = <KnownIssuesPage route={route} me={me} categories={categories} />;
  else if (path === "/ha-tang") page = <InfraPage />;
  else if (path === "/tai-khoan" && me.role === "admin") page = <UsersPage meId={me.id} />;
  else page = <GroupsPage route={route} />;

  const active = (p: string) => (p === "/" ? path === "/" || path.startsWith("/nhom/") || path === "/ho-so" : path === p);
  return (
    <div className="app">
      <header className="top">
        <a className="brand" href={href("/")}>Support <span>Trợ lý nhân dân</span></a>
        <nav>
          {NAV.map(([p, label]) => (
            <a key={p} href={href(p)} className={active(p) ? "is-on" : ""}>{label}</a>
          ))}
          {me.role === "admin" && <a href={href("/tai-khoan")} className={path === "/tai-khoan" ? "is-on" : ""}>Tài khoản</a>}
        </nav>
        <div className="top__me">
          {!me.vault && <span className="danger small" title="Không thấy index.sqlite ở SUPPORT_VAULT_DIR">chưa gắn kho</span>}
          <span>{me.name || me.username}</span>
          <button className="link-btn" onClick={() => void api("/api/logout", { method: "POST" }).then(() => { setMe(null); go("/"); })}>
            Đăng xuất
          </button>
        </div>
      </header>
      <main>{page}</main>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
