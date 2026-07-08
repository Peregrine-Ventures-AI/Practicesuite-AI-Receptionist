import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft, Play, Pause, Prohibit, Trash, PencilSimple, ArrowSquareOut, Robot,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import { useAuth, MANAGER_ROLES } from "../context/AuthContext";
import { Chip, OutcomeBadge, fmtDateTime } from "../components/CallBadges";
import {
  CampaignFormDialog, CampaignProgress, CampaignStatusChip, CAMPAIGN_TYPE_LABELS, PROVIDER_LABELS,
} from "../components/CampaignFormDialog";

const TARGET_STATUS_TONE = { pending: "dim", retry_pending: "amber", called: "emerald" };
const thCls = "px-4 py-2.5 text-left text-[10px] font-medium uppercase tracking-[0.15em] text-zinc-600";

const ModeChip = ({ mode }) =>
  mode === "llm" ? (
    <span className="inline-flex items-center gap-1 rounded-sm border border-emerald-400/30 bg-emerald-400/5 px-1.5 py-0.5 font-mono-data text-[9px] uppercase tracking-[0.08em] text-emerald-400">
      <Robot size={10} /> LLM
    </span>
  ) : mode === "template" ? (
    <span className="rounded-sm border border-white/15 bg-white/5 px-1.5 py-0.5 font-mono-data text-[9px] uppercase tracking-[0.08em] text-zinc-400">templated</span>
  ) : (
    <span className="text-zinc-700">—</span>
  );

export default function CampaignDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const isManager = MANAGER_ROLES.includes(user.role);

  const [campaign, setCampaign] = useState(null);
  const [running, setRunning] = useState(false);
  const [batchResult, setBatchResult] = useState(null);
  const [editOpen, setEditOpen] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const pollRef = useRef(null);

  const load = useCallback(() => {
    api.get(`/campaigns/${id}`).then((r) => setCampaign(r.data)).catch(() => navigate("/outbound"));
  }, [id, navigate]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => () => clearInterval(pollRef.current), []);

  const act = async (action, okMsg) => {
    try {
      const { data } = await api.post(`/campaigns/${id}/${action}`);
      setCampaign(data);
      toast.success(okMsg);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Action failed");
    }
  };

  const runBatch = async () => {
    setRunning(true);
    setBatchResult(null);
    // live progress: poll while the batch request is in flight
    pollRef.current = setInterval(() => {
      api.get(`/campaigns/${id}`).then((r) => setCampaign(r.data)).catch(() => {});
    }, 2000);
    try {
      const { data } = await api.post(`/campaigns/${id}/run`);
      const { batch_result, ...rest } = data;
      setCampaign(rest);
      setBatchResult(batch_result);
      const llm = batch_result.processed.filter((p) => p.generation_mode === "llm").length;
      toast.success(`Batch complete: ${batch_result.processed.length} call(s) made (${llm} live LLM), ${batch_result.remaining} remaining`);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Batch run failed");
      load();
    } finally {
      clearInterval(pollRef.current);
      setRunning(false);
    }
  };

  const remove = async () => {
    try {
      await api.delete(`/campaigns/${id}`);
      toast.success("Campaign deleted");
      navigate("/outbound");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Delete failed");
      setConfirmDelete(false);
    }
  };

  if (!campaign) {
    return <p className="px-8 py-16 text-center font-mono-data text-[10px] uppercase tracking-[0.2em] text-zinc-600">// loading</p>;
  }

  const canRun = !["completed", "cancelled"].includes(campaign.status);
  const pendingCount = (campaign.pending || 0) + (campaign.retry_pending || 0);

  return (
    <div className="px-8 py-8" data-testid="campaign-detail-page">
      <Link to="/outbound" data-testid="campaign-back-link"
        className="inline-flex items-center gap-1.5 text-xs text-zinc-500 transition-colors duration-150 hover:text-zinc-300">
        <ArrowLeft size={13} /> All campaigns
      </Link>

      <div className="mt-3 flex flex-wrap items-center gap-3">
        <h1 className="font-heading text-2xl font-medium tracking-tight" data-testid="campaign-detail-name">{campaign.name}</h1>
        <Chip tone="zinc">{CAMPAIGN_TYPE_LABELS[campaign.campaign_type] || campaign.campaign_type}</Chip>
        <CampaignStatusChip value={campaign.status} testId="campaign-detail-status" />
        <Chip tone={campaign.voice_provider === "simulated" ? "amber" : "red"}>
          {campaign.voice_provider === "simulated" ? "SIMULATED provider" : `${campaign.voice_provider} — MOCKED / not connected`}
        </Chip>
        {isManager && (
          <div className="ml-auto flex flex-wrap gap-2">
            {canRun && (
              <button data-testid="campaign-run-batch-button" onClick={runBatch} disabled={running || pendingCount === 0}
                className="flex h-9 items-center gap-2 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400 disabled:opacity-50">
                <Play size={14} weight="bold" /> {running ? "Batch running…" : campaign.called > 0 ? "Run next batch (5)" : "Run batch (5)"}
              </button>
            )}
            {campaign.status === "running" && !running && (
              <button data-testid="campaign-pause-button" onClick={() => act("pause", "Campaign paused")}
                className="flex h-9 items-center gap-1.5 rounded-md border border-white/10 px-3 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5">
                <Pause size={14} /> Pause
              </button>
            )}
            {campaign.status === "draft" && (
              <button data-testid="campaign-edit-button" onClick={() => setEditOpen(true)}
                className="flex h-9 items-center gap-1.5 rounded-md border border-white/10 px-3 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5">
                <PencilSimple size={14} /> Edit
              </button>
            )}
            {canRun && (
              <button data-testid="campaign-cancel-button" onClick={() => act("cancel", "Campaign cancelled")}
                className="flex h-9 items-center gap-1.5 rounded-md border border-amber-400/30 px-3 text-sm text-amber-400 transition-colors duration-150 hover:bg-amber-400/10">
                <Prohibit size={14} /> Cancel
              </button>
            )}
            {campaign.status !== "running" && (
              <button data-testid="campaign-delete-button" onClick={() => (confirmDelete ? remove() : setConfirmDelete(true))}
                className="flex h-9 items-center gap-1.5 rounded-md border border-red-400/30 px-3 text-sm text-red-400 transition-colors duration-150 hover:bg-red-400/10">
                <Trash size={14} /> {confirmDelete ? "Confirm delete?" : "Delete"}
              </button>
            )}
          </div>
        )}
      </div>

      <p className="mt-2 font-mono-data text-[10px] uppercase tracking-[0.12em] text-zinc-600">
        follow-up → {campaign.follow_up_assignee_name || "auto-routed"} · max {campaign.max_attempts} attempts ·
        retry after {campaign.retry_interval_minutes} min · fallback: {campaign.fallback_channel === "none" ? "none" : `${campaign.fallback_channel} (mocked)`}
        {campaign.schedule_at && ` · scheduled ${fmtDateTime(campaign.schedule_at)} (manual trigger this phase)`}
      </p>

      {/* Prominent progress */}
      <div className={`mt-5 rounded-md border px-5 py-4 transition-colors duration-300 ${running ? "border-emerald-400/40 bg-emerald-400/5" : "border-white/10 bg-[#141416]"}`}
        data-testid="campaign-progress-card">
        {running && (
          <div className="mb-3 flex items-center gap-2.5" data-testid="campaign-batch-running-banner">
            <span className="relative flex h-2.5 w-2.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
              <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400" />
            </span>
            <p className="font-mono-data text-[11px] uppercase tracking-[0.18em] text-emerald-400">
              // batch in progress — the AI is making calls (up to 3 live LLM, rest templated)
            </p>
          </div>
        )}
        <CampaignProgress campaign={campaign} big testId="campaign-detail-progress" />
        {campaign.script_text && (
          <p className="mt-3 border-l-2 border-white/10 pl-3 text-xs italic leading-relaxed text-zinc-500">
            “{campaign.script_text}”
          </p>
        )}
      </div>

      {/* Batch result */}
      {batchResult && (
        <div className="mt-4 rounded-md border border-emerald-400/25 bg-emerald-400/5 px-5 py-4" data-testid="campaign-batch-result">
          <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-emerald-400">Last batch result</p>
          <div className="mt-2 space-y-1.5">
            {batchResult.processed.map((p) => (
              <div key={p.call_id} className="flex flex-wrap items-center gap-2 text-sm" data-testid={`batch-result-row-${p.contact_id}`}>
                <span className="text-zinc-200">{p.contact_name}</span>
                <OutcomeBadge value={p.outcome} />
                <ModeChip mode={p.generation_mode} />
                {p.task_created && <Chip tone="amber">follow-up task created</Chip>}
                <Link to={`/calls/${p.call_id}`} className="ml-auto inline-flex items-center gap-1 text-xs text-emerald-400 transition-colors duration-150 hover:text-emerald-300">
                  <ArrowSquareOut size={12} /> transcript
                </Link>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Targets table */}
      <div className="mt-6 overflow-x-auto rounded-md border border-white/10 bg-[#141416]" data-testid="campaign-targets-table">
        <table className="w-full min-w-[900px] text-sm">
          <thead>
            <tr className="border-b border-white/10">
              <th className={thCls}>Contact</th><th className={thCls}>Phone</th><th className={thCls}>Attempts</th>
              <th className={thCls}>Status</th><th className={thCls}>Last outcome</th><th className={thCls}>Mode</th>
              <th className={thCls}>Last attempt</th><th className={thCls}>Call</th>
            </tr>
          </thead>
          <tbody>
            {(campaign.targets || []).map((t) => (
              <tr key={t.contact_id} data-testid={`campaign-target-${t.contact_id}`} className="border-b border-white/5">
                <td className="px-4 py-2.5">
                  <Link to={`/contacts/${t.contact_id}`} className="text-zinc-200 transition-colors duration-150 hover:text-emerald-400">
                    {t.contact_name}
                  </Link>
                </td>
                <td className="px-4 py-2.5 font-mono-data text-xs text-zinc-500">{t.phone || "—"}</td>
                <td className="px-4 py-2.5 font-mono-data text-xs text-zinc-400">{t.attempts}/{campaign.max_attempts}</td>
                <td className="px-4 py-2.5">
                  <Chip tone={TARGET_STATUS_TONE[t.status] || "zinc"}>{t.status.replace(/_/g, " ")}</Chip>
                  {t.status === "retry_pending" && t.next_retry_at && (
                    <p className="mt-1 font-mono-data text-[9px] text-zinc-600">retry ~{fmtDateTime(t.next_retry_at)}</p>
                  )}
                </td>
                <td className="px-4 py-2.5">{t.last_outcome ? <OutcomeBadge value={t.last_outcome} /> : <span className="text-zinc-700">—</span>}</td>
                <td className="px-4 py-2.5"><ModeChip mode={t.generation_mode} /></td>
                <td className="px-4 py-2.5 font-mono-data text-[10px] text-zinc-500">{t.last_attempt_at ? fmtDateTime(t.last_attempt_at) : "—"}</td>
                <td className="px-4 py-2.5">
                  {t.last_call_id ? (
                    <Link to={`/calls/${t.last_call_id}`} data-testid={`campaign-target-call-link-${t.contact_id}`}
                      className="inline-flex items-center gap-1 text-xs text-emerald-400 transition-colors duration-150 hover:text-emerald-300">
                      <ArrowSquareOut size={12} /> view
                    </Link>
                  ) : <span className="text-zinc-700">—</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="mt-3 text-[11px] text-zinc-600">
        Batches process 5 targets at a time. Up to 3 calls per batch are generated live by the LLM; the rest use templated variations.
        No-answer and voicemail targets are retried automatically on the next batch while attempts remain.
      </p>

      <CampaignFormDialog open={editOpen} onOpenChange={setEditOpen} campaign={campaign} onSaved={() => load()} />
    </div>
  );
}
