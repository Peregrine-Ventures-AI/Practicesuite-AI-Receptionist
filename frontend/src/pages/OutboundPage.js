import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, PhoneOutgoing } from "@phosphor-icons/react";
import api from "../lib/api";
import { useAuth, MANAGER_ROLES } from "../context/AuthContext";
import { Chip } from "../components/CallBadges";
import {
  CampaignFormDialog, CampaignProgress, CampaignStatusChip, CAMPAIGN_TYPE_LABELS,
} from "../components/CampaignFormDialog";

export default function OutboundPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isManager = MANAGER_ROLES.includes(user.role);
  const [campaigns, setCampaigns] = useState(null);
  const [formOpen, setFormOpen] = useState(false);

  const load = useCallback(() => {
    api.get("/campaigns").then((r) => setCampaigns(r.data)).catch(() => setCampaigns([]));
  }, []);
  useEffect(() => { load(); }, [load]);

  return (
    <div className="px-8 py-8" data-testid="outbound-page">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-heading text-3xl font-medium tracking-tight">Outbound campaigns</h1>
          <p className="mt-1 text-sm text-zinc-500">
            AI-made reminder and follow-up calls. All calls run on the{" "}
            <span className="text-amber-400">SIMULATED</span> voice provider — no real phone calls are made.
          </p>
        </div>
        {isManager && (
          <button data-testid="outbound-new-campaign-button" onClick={() => setFormOpen(true)}
            className="flex h-9 items-center gap-2 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400">
            <Plus size={15} weight="bold" /> New campaign
          </button>
        )}
      </div>

      <div className="mt-6 space-y-3" data-testid="outbound-campaign-list">
        {campaigns === null ? (
          <p className="py-10 text-center font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// loading</p>
        ) : campaigns.length === 0 ? (
          <div className="rounded-md border border-dashed border-white/10 px-6 py-14 text-center">
            <PhoneOutgoing size={28} className="mx-auto text-zinc-700" />
            <p className="mt-3 text-sm text-zinc-500">No campaigns yet — create one to have the AI make outbound calls.</p>
          </div>
        ) : (
          campaigns.map((c) => (
            <button key={c.id} data-testid={`campaign-card-${c.id}`} onClick={() => navigate(`/outbound/${c.id}`)}
              className="block w-full rounded-md border border-white/10 bg-[#141416] px-5 py-4 text-left transition-colors duration-150 hover:border-white/25">
              <div className="flex flex-wrap items-center gap-3">
                <p className="font-heading text-base font-medium tracking-tight text-zinc-100">{c.name}</p>
                <Chip tone="zinc">{CAMPAIGN_TYPE_LABELS[c.campaign_type] || c.campaign_type}</Chip>
                <CampaignStatusChip value={c.status} testId={`campaign-status-${c.id}`} />
                <Chip tone={c.voice_provider === "simulated" ? "amber" : "red"}>
                  {c.voice_provider === "simulated" ? "simulated" : `${c.voice_provider} — mocked`}
                </Chip>
                <span className="ml-auto font-mono-data text-[10px] text-zinc-600">
                  updated {new Date(c.updated_at).toLocaleDateString("en-AU", { day: "numeric", month: "short" })}
                </span>
              </div>
              <div className="mt-3 max-w-2xl">
                <CampaignProgress campaign={c} testId={`campaign-progress-${c.id}`} />
              </div>
              {Object.keys(c.outcome_breakdown || {}).length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {Object.entries(c.outcome_breakdown).map(([k, v]) => (
                    <span key={k} className="rounded-sm border border-white/10 bg-white/5 px-1.5 py-0.5 font-mono-data text-[9px] uppercase tracking-[0.08em] text-zinc-400">
                      {k.replace(/_/g, " ")} × {v}
                    </span>
                  ))}
                </div>
              )}
            </button>
          ))
        )}
      </div>

      <CampaignFormDialog open={formOpen} onOpenChange={setFormOpen}
        onSaved={(c) => navigate(`/outbound/${c.id}`)} />
    </div>
  );
}
