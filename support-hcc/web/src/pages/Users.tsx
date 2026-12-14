import { useState } from "react";
import { api, type UserRow } from "../api";
import { Badge, ErrorBox, fmtTime, useLoad } from "../ui";

export function UsersPage({ meId }: { meId: number }) {
  const list = useLoad<UserRow[]>(() => api("/api/users"), []);
  const [form, setForm] = useState({ username: "", name: "", role: "staff", password: "" });
  const [error, setError] = useState<string | null>(null);
  const audit = useLoad<{ at: string; username: string; action: string; target: string }[]>(() => api("/api/audit"), []);

  const run = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
      list.reload();
      audit.reload();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="page">
      <h1 className="head__title">Tài khoản</h1>
      <ErrorBox error={error ?? list.error} />
      <div className="cols">
        <section className="card">
          <table className="table">
            <thead><tr><th>Tên đăng nhập</th><th>Họ tên</th><th>Vai trò</th><th>Trạng thái</th><th /></tr></thead>
            <tbody>
              {list.data?.map((u) => (
                <tr key={u.id}>
                  <td className="mono">{u.username}</td>
                  <td>{u.name}</td>
                  <td><Badge tone={u.role === "admin" ? "violet" : "grey"}>{u.role === "admin" ? "Quản trị" : "Người trực"}</Badge></td>
                  <td>{u.active ? "đang dùng" : <span className="danger">đã khoá</span>}</td>
                  <td className="nowrap">
                    {u.id !== meId && (
                      <button className="link-btn" onClick={() => void run(() => api(`/api/users/${u.id}`, { method: "PATCH", json: { active: !u.active } }))}>
                        {u.active ? "khoá" : "mở khoá"}
                      </button>
                    )}
                    <button className="link-btn" onClick={() => {
                      const pw = window.prompt(`Mật khẩu mới cho ${u.username} (≥ 8 ký tự)`);
                      if (pw) void run(() => api(`/api/users/${u.id}`, { method: "PATCH", json: { password: pw } }));
                    }}>đổi mật khẩu</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="card form">
          <h2>Thêm tài khoản</h2>
          <label className="block">Tên đăng nhập<input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} /></label>
          <label className="block">Họ tên<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
          <label className="block">
            Vai trò
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              <option value="staff">Người trực</option>
              <option value="admin">Quản trị</option>
            </select>
          </label>
          <label className="block">Mật khẩu<input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
          <button className="btn btn--primary" onClick={() => void run(async () => {
            await api("/api/users", { method: "POST", json: form });
            setForm({ username: "", name: "", role: "staff", password: "" });
          })}>Tạo</button>
        </section>
      </div>
      <section className="card">
        <h2>Nhật ký</h2>
        <table className="table table--compact">
          <tbody>
            {audit.data?.map((a, i) => (
              <tr key={i}><td className="muted nowrap">{fmtTime(a.at)}</td><td>{a.username}</td><td>{a.action}</td><td className="mono small">{a.target}</td></tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
