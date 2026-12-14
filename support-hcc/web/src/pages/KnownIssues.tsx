import { useState } from "react";
import { api, type CategoryMeta, type KnownIssue, type Me } from "../api";
import { Badge, Empty, ErrorBox, fmtTime, go, useLoad, type Route } from "../ui";

interface Draft {
  id?: number;
  title: string;
  match: string;
  procedure: string;
  category: string;
  reply: string;
  status: "open" | "fixed";
  auto_reply: boolean;
}

const EMPTY: Draft = { title: "", match: "", procedure: "", category: "", reply: "", status: "open", auto_reply: false };

export function KnownIssuesPage({ route, me, categories }: { route: Route; me: Me; categories: CategoryMeta[] }) {
  const list = useLoad<KnownIssue[]>(() => api("/api/known-issues"), []);
  const fromGroup = route.params.get("match");
  const [draft, setDraft] = useState<Draft | null>(
    fromGroup
      ? {
          ...EMPTY,
          title: route.params.get("title") ?? "",
          match: fromGroup,
          category: route.params.get("category") ?? "",
          procedure: route.params.get("procedure") ?? "",
        }
      : null,
  );
  const [error, setError] = useState<string | null>(null);
  const back = route.params.get("fromFp");

  const save = async () => {
    if (!draft) return;
    setError(null);
    try {
      const body = { ...draft, procedure: draft.procedure || null, category: draft.category || null };
      if (draft.id) await api(`/api/known-issues/${draft.id}`, { method: "PUT", json: body });
      else await api("/api/known-issues", { method: "POST", json: body });
      setDraft(null);
      list.reload();
      if (back) go(`/nhom/${back}`);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const remove = async (id: number) => {
    if (!window.confirm("Xoá lỗi đã biết này?")) return;
    await api(`/api/known-issues/${id}`, { method: "DELETE" }).catch((e: Error) => setError(e.message));
    list.reload();
  };

  const catLabel = (k?: string | null) => categories.find((c) => c.key === k)?.label ?? "—";

  return (
    <div className="page">
      <div className="head">
        <div>
          <h1 className="head__title">Lỗi đã biết</h1>
          <p className="muted">
            Mỗi mục khớp câu lỗi (regex trên chữ đã bỏ dấu, chữ thường). Nhóm sự cố và báo lỗi của xã khớp mục nào thì hiện câu trả
            lời của mục đó; bật <b>tự trả lời</b> thì báo lỗi mới khớp được trả lời ngay trên web thống kê, không cần người trực.
          </p>
        </div>
        {!draft && <button className="btn btn--primary" onClick={() => setDraft({ ...EMPTY })}>Thêm</button>}
      </div>

      {draft && (
        <section className="card form">
          <h2>{draft.id ? "Sửa" : "Thêm"} lỗi đã biết</h2>
          <label className="block">Tên<input value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} /></label>
          <label className="block">
            Mẫu khớp (regex, không dấu)
            <input className="mono" value={draft.match} onChange={(e) => setDraft({ ...draft, match: e.target.value })} />
          </label>
          <div className="row">
            <label>
              Nhóm
              <select value={draft.category} onChange={(e) => setDraft({ ...draft, category: e.target.value })}>
                <option value="">Mọi nhóm</option>
                {categories.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
              </select>
            </label>
            <label>
              Chỉ thủ tục (key)
              <input value={draft.procedure} onChange={(e) => setDraft({ ...draft, procedure: e.target.value })} placeholder="để trống = mọi thủ tục" />
            </label>
            <label>
              Trạng thái
              <select value={draft.status} onChange={(e) => setDraft({ ...draft, status: e.target.value as Draft["status"] })}>
                <option value="open">Đang có</option>
                <option value="fixed">Đã sửa</option>
              </select>
            </label>
          </div>
          <label className="block">
            Câu trả lời cho cán bộ / người dân
            <textarea rows={3} value={draft.reply} onChange={(e) => setDraft({ ...draft, reply: e.target.value })} />
          </label>
          <label className="check">
            <input type="checkbox" checked={draft.auto_reply} onChange={(e) => setDraft({ ...draft, auto_reply: e.target.checked })} />
            Tự trả lời báo lỗi mới khớp mẫu này (gửi lên web thống kê)
          </label>
          <ErrorBox error={error} />
          <div className="row">
            <button className="btn btn--primary" onClick={() => void save()}>Lưu</button>
            <button className="btn" onClick={() => { setDraft(null); if (back) go(`/nhom/${back}`); }}>Huỷ</button>
          </div>
        </section>
      )}

      <ErrorBox error={list.error} />
      {list.data && list.data.length === 0 && <Empty>Chưa có lỗi đã biết. Mở một nhóm sự cố rồi bấm “Lưu thành lỗi đã biết”.</Empty>}
      {list.data && list.data.length > 0 && (
        <table className="table">
          <thead>
            <tr><th>Tên</th><th>Mẫu</th><th>Nhóm</th><th>Câu trả lời</th><th>Trạng thái</th><th /></tr>
          </thead>
          <tbody>
            {list.data.map((i) => (
              <tr key={i.id}>
                <td><b>{i.title}</b>{i.procedure && <div className="muted small">{i.procedure}</div>}</td>
                <td className="mono small">{i.match}</td>
                <td className="muted">{catLabel(i.category)}</td>
                <td className="msg">{i.reply || <span className="muted">—</span>}</td>
                <td>
                  <Badge tone={i.status === "fixed" ? "green" : "amber"}>{i.status === "fixed" ? "Đã sửa" : "Đang có"}</Badge>
                  {i.auto_reply ? <Badge tone="blue">tự trả lời</Badge> : null}
                  <div className="muted small">{i.created_by} · {fmtTime(i.updated_at)}</div>
                </td>
                <td className="nowrap">
                  <button className="link-btn" onClick={() => setDraft({ ...EMPTY, ...i, procedure: i.procedure ?? "", category: i.category ?? "", auto_reply: !!i.auto_reply })}>sửa</button>
                  {me.role === "admin" && <button className="link-btn danger" onClick={() => void remove(i.id)}>xoá</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
