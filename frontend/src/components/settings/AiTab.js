import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatApiError } from "../../lib/api";
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "../ui/select";
import { Switch } from "../ui/switch";
import { Slider } from "../ui/slider";
import { inputCls, labelCls, selectCls, cardCls, saveBtnCls } from "./ProfileTab";

const PROVIDERS = [
  ["simulated", "Simulated (LLM) — active"],
  ["elevenlabs", "ElevenLabs — MOCKED / Not Connected"],
  ["retell", "Retell AI — MOCKED / Not Connected"],
];
const LANGUAGES = [["en-AU", "English (Australia)"], ["en-GB", "English (UK)"], ["en-US", "English (US)"]];

export const AiTab = () => {
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.get("/settings/ai").then((r) => setForm(r.data)).catch(() => {});
  }, []);

  if (!form) return <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// loading</p>;

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const setV = (key) => (v) => setForm((f) => ({ ...f, [key]: v }));

  const save = async () => {
    setSaving(true);
    try {
      const { data } = await api.put("/settings/ai", form);
      setForm(data);
      toast.success("AI settings saved — new simulated calls will use them immediately");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5" data-testid="settings-ai-tab">
      <div className={cardCls}>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className={labelCls}>AI receptionist name</label>
            <input data-testid="ai-name-input" className={inputCls} value={form.ai_name} onChange={set("ai_name")} />
          </div>
          <div>
            <label className={labelCls}>Voice provider</label>
            <Select value={form.voice_provider} onValueChange={setV("voice_provider")}>
              <SelectTrigger data-testid="ai-provider-select" className={selectCls}><SelectValue /></SelectTrigger>
              <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                {PROVIDERS.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          <div>
            <label className={labelCls}>Voice ID (provider-specific)</label>
            <input data-testid="ai-voice-input" className={inputCls} value={form.voice_id} onChange={set("voice_id")} placeholder="e.g. rachel" />
          </div>
          <div>
            <label className={labelCls}>Language / accent</label>
            <Select value={form.language} onValueChange={setV("language")}>
              <SelectTrigger data-testid="ai-language-select" className={selectCls}><SelectValue /></SelectTrigger>
              <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                {LANGUAGES.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          <div className="col-span-2">
            <label className={labelCls}>AI model (drives all LLM surfaces)</label>
            <Select value={`${form.llm_provider}::${form.llm_model}`}
              onValueChange={(v) => { const [p, m] = v.split("::"); setForm((f) => ({ ...f, llm_provider: p, llm_model: m })); }}>
              <SelectTrigger data-testid="ai-model-select" className={selectCls}><SelectValue /></SelectTrigger>
              <SelectContent className="max-h-72 border-white/10 bg-[#1C1C1F] text-zinc-200">
                <SelectGroup>
                  <SelectLabel className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-500">OpenAI</SelectLabel>
                  {(form.available_models?.openai || []).map((m) => (
                    <SelectItem key={m} value={`openai::${m}`}>{m}{m === "gpt-5.2" ? " (default)" : ""}</SelectItem>
                  ))}
                </SelectGroup>
                <SelectGroup>
                  <SelectLabel className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-500">Anthropic Claude</SelectLabel>
                  {(form.available_models?.anthropic || []).map((m) => (
                    <SelectItem key={m} value={`anthropic::${m}`}>{m}</SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
            <p className="mt-1.5 text-[11px] text-zinc-600" data-testid="ai-model-active-note">
              Active: <span className="font-mono-data text-emerald-400">{form.llm_provider}/{form.llm_model}</span>{" "}
              — connected via the Emergent LLM key. Used by call simulation, outbound campaign calls and WhatsApp reply suggestions.
            </p>
          </div>
        </div>
      </div>

      <div className={cardCls}>
        <div className="space-y-4">
          <div>
            <label className={labelCls}>Greeting script (fed to the live AI pipeline)</label>
            <textarea data-testid="ai-greeting-input" rows={2}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
              value={form.greeting} onChange={set("greeting")} />
          </div>
          <div>
            <label className={labelCls}>After-hours script</label>
            <textarea data-testid="ai-afterhours-input" rows={2}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
              value={form.after_hours_script} onChange={set("after_hours_script")}
              placeholder="Used when after-hours behaviour is set to script" />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className={labelCls}>Hold message</label>
              <input data-testid="ai-hold-input" className={inputCls} value={form.hold_message} onChange={set("hold_message")} />
            </div>
            <div>
              <label className={labelCls}>Transfer message</label>
              <input data-testid="ai-transfer-input" className={inputCls} value={form.transfer_message} onChange={set("transfer_message")} />
            </div>
          </div>
        </div>
      </div>

      <div className={cardCls}>
        <div className="grid grid-cols-3 gap-6">
          <div>
            <label className={labelCls}>Max call duration (min)</label>
            <input data-testid="ai-maxduration-input" type="number" min={1} max={120} className={inputCls}
              value={form.max_call_duration_minutes} onChange={set("max_call_duration_minutes")} />
          </div>
          <div className="flex items-center justify-between rounded-md border border-white/10 bg-[#101012] px-3 py-2">
            <span className="text-xs text-zinc-300">Call recording</span>
            <Switch data-testid="ai-recording-toggle" checked={form.call_recording_enabled}
              onCheckedChange={setV("call_recording_enabled")} className="data-[state=checked]:bg-emerald-500" />
          </div>
          <div className="flex items-center justify-between rounded-md border border-white/10 bg-[#101012] px-3 py-2">
            <span className="text-xs text-zinc-300">Transcripts</span>
            <Switch data-testid="ai-transcripts-toggle" checked={form.transcripts_enabled}
              onCheckedChange={setV("transcripts_enabled")} className="data-[state=checked]:bg-emerald-500" />
          </div>
        </div>
        <div className="mt-6 grid grid-cols-2 gap-8">
          <div>
            <label className={labelCls}>
              Confidence threshold — <span className="font-mono-data text-emerald-400">{Number(form.confidence_threshold).toFixed(2)}</span>
            </label>
            <Slider data-testid="ai-confidence-slider" value={[Number(form.confidence_threshold)]} min={0} max={1} step={0.05}
              onValueChange={([v]) => setV("confidence_threshold")(v)} className="mt-3" />
            <p className="mt-2 text-[11px] text-zinc-600">Calls below this confidence are flagged "low confidence — review" on the call page.</p>
          </div>
          <div>
            <label className={labelCls}>
              Escalation threshold — <span className="font-mono-data text-amber-400">{Number(form.escalation_threshold).toFixed(2)}</span>
            </label>
            <Slider data-testid="ai-escalation-slider" value={[Number(form.escalation_threshold)]} min={0} max={1} step={0.05}
              onValueChange={([v]) => setV("escalation_threshold")(v)} className="mt-3" />
            <p className="mt-2 text-[11px] text-zinc-600">Stored for voice providers that support live confidence-based escalation.</p>
          </div>
        </div>
      </div>

      <button data-testid="ai-save-button" onClick={save} disabled={saving} className={saveBtnCls}>
        {saving ? "Saving…" : "Save AI settings"}
      </button>
    </div>
  );
};
