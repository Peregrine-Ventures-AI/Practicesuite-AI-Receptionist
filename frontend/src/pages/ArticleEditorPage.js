import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  ArrowLeft, FloppyDisk, PaperPlaneTilt, CheckCircle, XCircle, Archive,
  ClockCounterClockwise, Paperclip, DownloadSimple, Trash, Robot,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { MarkdownView } from "../components/MarkdownView";
import { KbStatusBadge } from "./KnowledgeBasePage";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from "../components/ui/dialog";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "../components/ui/alert-dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

const MANAGER_ROLES = ["super_admin", "practice_admin", "reception_manager"];
const ADMIN_ROLES = ["super_admin", "practice_admin"];
const inputCls = "h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none";
const labelCls = "mb-1 block text-xs font-medium uppercase tracking-[0.12em] text-zinc-500";
const selectCls = "h-9 w-full border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0 focus:border-zinc-400";
const actionBtn = "flex h-8 items-center gap-1.5 rounded-md border px-3 text-xs transition-colors duration-150";

export default function ArticleEditorPage() {
  const { id } = useParams();
  const isNew = !id;
  const { user } = useAuth();
  const navigate = useNavigate();
  const fileRef = useRef(null);

  const [article, setArticle] = useState(null);
  const [categories, setCategories] = useState([]);
  const [versions, setVersions] = useState([]);
  const [searchParams] = useSearchParams();
  const [form, setForm] = useState({ title: searchParams.get("title") || "", category_id: "none", body: "", tags: "", effective_date: "", internal_notes: "", ai_readable: true });
  const [saving, setSaving] = useState(false);
  const [viewVersion, setViewVersion] = useState(null);
  const [deleteOpen, setDeleteOpen] = useState(false);

  const canEdit = MANAGER_ROLES.includes(user.role);
  const isAdmin = ADMIN_ROLES.includes(user.role);
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  const load = useCallback(async () => {
    if (isNew) return;
    try {
      const { data } = await api.get(`/kb/articles/${id}`);
      setArticle(data);
      setForm({
        title: data.title, category_id: data.category_id || "none", body: data.body || "",
        tags: (data.tags || []).join(", "), effective_date: data.effective_date || "",
        internal_notes: data.internal_notes || "", ai_readable: data.ai_readable !== false,
      });
      api.get(`/kb/articles/${id}/versions`).then((r) => setVersions(r.data)).catch(() => {});
    } catch {
      toast.error("Article not found");
      navigate("/knowledge-base");
    }
  }, [id, isNew, navigate]);

  useEffect(() => {
    api.get("/kb/categories").then((r) => setCategories(r.data)).catch(() => {});
    load();
  }, [load]);

  const payload = () => ({
    title: form.title.trim(),
    category_id: form.category_id === "none" ? null : form.category_id,
    body: form.body,
    tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean),
    effective_date: form.effective_date || null,
    internal_notes: form.internal_notes.trim() || null,
    ai_readable: form.ai_readable,
  });

  const save = async () => {
    if (!form.title.trim()) return toast.error("Title is required");
    setSaving(true);
    try {
      if (isNew) {
        const { data } = await api.post("/kb/articles", payload());
        toast.success("Article created as draft");
        navigate(`/knowledge-base/${data.id}`, { replace: true });
      } else {
        const wasApproved = article.status === "approved";
        await api.put(`/kb/articles/${id}`, payload());
        toast.success(wasApproved ? "Saved — approval reset, article needs re-approval" : "Article saved");
        load();
      }
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const workflow = async (path, msg) => {
    try {
      await api.post(`/kb/articles/${id}/${path}`);
      toast.success(msg);
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Action failed");
    }
  };

  const restore = async (versionId) => {
    try {
      await api.post(`/kb/articles/${id}/versions/${versionId}/restore`);
      toast.success("Version restored as a new draft version");
      setViewVersion(null);
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Restore failed");
    }
  };

  const upload = async (file) => {
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      await api.post(`/kb/articles/${id}/attachments`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("Attachment uploaded");
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Upload failed");
    }
  };

  const download = async (att) => {
    try {
      const res = await api.get(`/kb/attachments/${att.id}/download`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = att.filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error("Download failed");
    }
  };

  const removeAttachment = async (attId) => {
    try {
      await api.delete(`/kb/articles/${id}/attachments/${attId}`);
      toast.success("Attachment removed");
      load();
    } catch {
      toast.error("Delete failed");
    }
  };

  const doDelete = async () => {
    try {
      await api.delete(`/kb/articles/${id}`);
      toast.success("Article deleted");
      navigate("/knowledge-base");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Delete failed");
    }
  };

  if (!isNew && !article) return <div className="px-8 py-8 text-sm text-zinc-500">Loading article…</div>;

  return (
    <div className="px-8 py-8" data-testid="article-editor-page">
      <button data-testid="kb-back-button" onClick={() => navigate("/knowledge-base")}
        className="flex items-center gap-1.5 text-xs text-zinc-500 transition-colors duration-150 hover:text-zinc-300">
        <ArrowLeft size={13} /> Knowledge Base
      </button>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h1 className="font-heading text-2xl font-medium tracking-tight">{isNew ? "New article" : article.title}</h1>
          {!isNew && <KbStatusBadge value={article.status} testId="article-status-badge" />}
          {!isNew && <span className="font-mono-data text-[10px] text-zinc-600">v{article.version}</span>}
        </div>
        {canEdit && (
          <div className="flex flex-wrap gap-2">
            {!isNew && article.status === "draft" && (
              <button data-testid="article-submit-button" onClick={() => workflow("submit", "Submitted for approval")}
                className={`${actionBtn} border-amber-400/30 text-amber-400 hover:bg-amber-400/10`}>
                <PaperPlaneTilt size={13} /> Submit for approval
              </button>
            )}
            {!isNew && article.status === "pending_approval" && isAdmin && (
              <>
                <button data-testid="article-approve-button" onClick={() => workflow("approve", "Article approved — now live for the AI")}
                  className={`${actionBtn} border-emerald-400/30 text-emerald-400 hover:bg-emerald-400/10`}>
                  <CheckCircle size={13} /> Approve
                </button>
                <button data-testid="article-reject-button" onClick={() => workflow("reject", "Rejected — back to draft")}
                  className={`${actionBtn} border-red-400/30 text-red-400 hover:bg-red-400/10`}>
                  <XCircle size={13} /> Reject
                </button>
              </>
            )}
            {!isNew && article.status === "approved" && isAdmin && (
              <button data-testid="article-archive-button" onClick={() => workflow("archive", "Article archived")}
                className={`${actionBtn} border-white/10 text-zinc-400 hover:bg-white/5`}>
                <Archive size={13} /> Archive
              </button>
            )}
            {!isNew && article.status === "archived" && isAdmin && (
              <button data-testid="article-unarchive-button" onClick={() => workflow("unarchive", "Restored to draft")}
                className={`${actionBtn} border-white/10 text-zinc-400 hover:bg-white/5`}>
                <ClockCounterClockwise size={13} /> Unarchive
              </button>
            )}
            {!isNew && isAdmin && (
              <button data-testid="article-delete-button" onClick={() => setDeleteOpen(true)}
                className={`${actionBtn} border-red-500/30 text-red-400 hover:bg-red-500/10`}>
                <Trash size={13} /> Delete
              </button>
            )}
            <button data-testid="article-save-button" onClick={save} disabled={saving}
              className="flex h-8 items-center gap-1.5 rounded-md bg-emerald-500 px-3 text-xs font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400 disabled:opacity-50">
              <FloppyDisk size={13} /> {saving ? "Saving…" : "Save"}
            </button>
          </div>
        )}
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1fr_320px]">
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelCls}>Title</label>
              <input data-testid="article-title-input" className={inputCls} value={form.title}
                onChange={(e) => set("title", e.target.value)} disabled={!canEdit} />
            </div>
            <div>
              <label className={labelCls}>Category</label>
              <Select value={form.category_id} onValueChange={(v) => set("category_id", v)} disabled={!canEdit}>
                <SelectTrigger data-testid="article-category-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  <SelectItem value="none">No category</SelectItem>
                  {categories.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className={labelCls}>Tags (comma-separated)</label>
              <input data-testid="article-tags-input" className={inputCls} value={form.tags}
                onChange={(e) => set("tags", e.target.value)} placeholder="pricing, fees" disabled={!canEdit} />
            </div>
            <div>
              <label className={labelCls}>Effective date (optional)</label>
              <input data-testid="article-effective-date-input" type="date" className={inputCls} value={form.effective_date}
                onChange={(e) => set("effective_date", e.target.value)} disabled={!canEdit} />
            </div>
          </div>

          <button data-testid="article-ai-readable-toggle" onClick={() => canEdit && set("ai_readable", !form.ai_readable)}
            className={`flex h-8 items-center gap-2 rounded-md border px-3 text-xs transition-colors duration-150 ${
              form.ai_readable ? "border-emerald-400/50 bg-emerald-400/10 text-emerald-400" : "border-white/10 text-zinc-500"
            }`}>
            <Robot size={13} /> {form.ai_readable ? "AI-readable — used on calls once approved" : "Hidden from the AI"}
          </button>

          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              <label className={labelCls}>Body (markdown)</label>
              <textarea
                data-testid="article-body-input"
                rows={20}
                className="w-full rounded-md border border-zinc-800 bg-zinc-900 p-3 font-mono-data text-xs leading-relaxed text-zinc-200 focus:border-zinc-400 focus:outline-none"
                value={form.body}
                onChange={(e) => set("body", e.target.value)}
                disabled={!canEdit}
              />
            </div>
            <div>
              <label className={labelCls}>Live preview</label>
              <div data-testid="article-preview" className="min-h-[420px] rounded-md border border-white/10 bg-[#141416] p-4">
                <MarkdownView>{form.body}</MarkdownView>
              </div>
            </div>
          </div>

          <div>
            <label className={labelCls}>Internal notes — never sent to the AI</label>
            <textarea data-testid="article-internal-notes-input" rows={3}
              className="w-full rounded-md border border-amber-400/20 bg-zinc-900 p-3 text-xs text-zinc-300 focus:border-amber-400/50 focus:outline-none"
              value={form.internal_notes} onChange={(e) => set("internal_notes", e.target.value)} disabled={!canEdit} />
          </div>
        </div>

        {/* Right rail */}
        <div className="space-y-5">
          {!isNew && (
            <div className="rounded-md border border-white/10 bg-[#141416] p-4" data-testid="article-attachments-panel">
              <div className="flex items-center justify-between">
                <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-500">Attachments</p>
                {canEdit && (
                  <>
                    <input ref={fileRef} type="file" accept=".pdf,.docx,.txt,.csv" className="hidden"
                      data-testid="article-file-input"
                      onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
                    <button data-testid="article-upload-button" onClick={() => fileRef.current?.click()}
                      className="flex h-7 items-center gap-1 rounded-md border border-white/10 px-2 text-[11px] text-zinc-300 transition-colors duration-150 hover:bg-white/5">
                      <Paperclip size={12} /> Upload
                    </button>
                  </>
                )}
              </div>
              <div className="mt-3 space-y-2">
                {(article.attachments || []).length === 0 ? (
                  <p className="font-mono-data text-[10px] text-zinc-600">// none — PDF, DOCX, TXT or CSV up to 10MB</p>
                ) : article.attachments.map((att) => (
                  <div key={att.id} className="rounded-md border border-white/5 bg-[#101012] px-3 py-2" data-testid={`attachment-${att.id}`}>
                    <div className="flex items-center justify-between gap-2">
                      <p className="truncate text-xs text-zinc-200">{att.filename}</p>
                      <div className="flex shrink-0 gap-1">
                        <button data-testid={`attachment-download-${att.id}`} onClick={() => download(att)}
                          className="flex h-6 w-6 items-center justify-center rounded text-zinc-400 transition-colors duration-150 hover:bg-white/10 hover:text-white"><DownloadSimple size={12} /></button>
                        {canEdit && (
                          <button data-testid={`attachment-delete-${att.id}`} onClick={() => removeAttachment(att.id)}
                            className="flex h-6 w-6 items-center justify-center rounded text-red-400/70 transition-colors duration-150 hover:bg-red-500/10 hover:text-red-400"><Trash size={12} /></button>
                        )}
                      </div>
                    </div>
                    <p className="mt-0.5 font-mono-data text-[9px] text-zinc-600">
                      {(att.size / 1024).toFixed(0)} KB · {att.extracted
                        ? <span className="text-emerald-400">text extracted — AI readable</span>
                        : <span className="text-amber-400/80">{att.extraction_note || "attachment only"}</span>}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {!isNew && (
            <div className="rounded-md border border-white/10 bg-[#141416] p-4" data-testid="article-versions-panel">
              <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-500">Version history</p>
              <div className="mt-3 space-y-1.5">
                {versions.length === 0 ? (
                  <p className="font-mono-data text-[10px] text-zinc-600">// no earlier versions yet</p>
                ) : versions.map((v) => (
                  <button key={v.id} data-testid={`version-row-${v.version}`} onClick={() => setViewVersion(v)}
                    className="flex w-full items-center justify-between rounded-md border border-white/5 px-3 py-2 text-left transition-colors duration-150 hover:bg-white/5">
                    <span className="font-mono-data text-xs text-zinc-300">v{v.version}</span>
                    <span className="text-[10px] text-zinc-500">
                      {v.edited_by_name || "—"} · {new Date(v.edited_at).toLocaleDateString("en-AU", { day: "numeric", month: "short" })}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {!isNew && (
            <div className="rounded-md border border-white/10 bg-[#141416] p-4 text-xs text-zinc-500">
              <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-500">Workflow</p>
              <p className="mt-2 leading-relaxed">
                draft → pending approval → <span className="text-emerald-400">approved</span>. Any edit to an approved article resets it to draft.
                Only approved, AI-readable, in-effect articles are injected into calls.
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Version view dialog */}
      <Dialog open={!!viewVersion} onOpenChange={(v) => !v && setViewVersion(null)}>
        <DialogContent className="max-h-[85vh] max-w-2xl overflow-y-auto border-white/10 bg-[#141416] text-zinc-200" data-testid="version-view-dialog">
          {viewVersion && (
            <>
              <DialogHeader>
                <DialogTitle className="font-heading text-lg font-medium tracking-tight">
                  v{viewVersion.version} — {viewVersion.title}
                </DialogTitle>
                <DialogDescription className="text-xs text-zinc-500">
                  Edited by {viewVersion.edited_by_name || "unknown"} on {new Date(viewVersion.edited_at).toLocaleString("en-AU")}
                </DialogDescription>
              </DialogHeader>
              <div className="rounded-md border border-white/5 bg-[#101012] p-4">
                <MarkdownView>{viewVersion.body}</MarkdownView>
              </div>
              {canEdit && (
                <div className="flex justify-end">
                  <button data-testid="version-restore-button" onClick={() => restore(viewVersion.id)}
                    className="flex h-8 items-center gap-1.5 rounded-md bg-zinc-50 px-3 text-xs font-medium text-zinc-950 transition-colors duration-150 hover:bg-white">
                    <ClockCounterClockwise size={13} /> Restore this version
                  </button>
                </div>
              )}
            </>
          )}
        </DialogContent>
      </Dialog>

      <AlertDialog open={deleteOpen} onOpenChange={setDeleteOpen}>
        <AlertDialogContent className="border-white/10 bg-[#141416] text-zinc-200">
          <AlertDialogHeader>
            <AlertDialogTitle className="font-heading">Delete this article?</AlertDialogTitle>
            <AlertDialogDescription className="text-zinc-500">
              The article, its versions and attachments are removed permanently. The AI will no longer see it.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel className="border-white/10 bg-transparent text-zinc-300 hover:bg-white/5 hover:text-white">Keep it</AlertDialogCancel>
            <AlertDialogAction data-testid="article-delete-confirm-button" onClick={doDelete} className="bg-red-500 text-white hover:bg-red-600">Delete</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
