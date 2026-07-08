import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { DownloadSimple, Plus } from "@phosphor-icons/react";
import {
  ResponsiveContainer, BarChart, Bar, LineChart, Line, PieChart, Pie, Cell,
  XAxis, YAxis, Tooltip, Legend, CartesianGrid,
} from "recharts";
import api from "../lib/api";
import { Chip, OutcomeBadge, fmtDateTime } from "../components/CallBadges";

const EMERALD = "#34D399", AMBER = "#F59E0B", ZINC = "#71717A", SKY = "#38BDF8", ROSE = "#FB7185", VIOLET = "#A78BFA";
const PIE_COLORS = [EMERALD, AMBER, SKY, ROSE, VIOLET, ZINC, "#FBBF24", "#4ADE80", "#F472B6", "#818CF8"];

const tooltipStyle = {
  backgroundColor: "#1C1C1F", border: "1px solid rgba(255,255,255,0.1)",
  borderRadius: 6, fontSize: 11, color: "#E4E4E7",
};
const axisStyle = { fontSize: 10, fill: "#71717A" };
const cardCls = "rounded-md border border-white/10 bg-[#141416] p-5";
const cardTitle = "font-mono-data text-[10px] uppercase tracking-[0.18em] text-zinc-500";

const fmtDur = (s) => (s >= 60 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${s}s`);
const shortDate = (d) => d?.slice(5);

const Tile = ({ label, value, sub, testId }) => (
  <div className={cardCls} data-testid={testId}>
    <p className={cardTitle}>{label}</p>
    <p className="mt-2 font-heading text-2xl font-medium tracking-tight text-zinc-100">{value}</p>
    {sub && <p className="mt-1 text-[11px] text-zinc-600">{sub}</p>}
  </div>
);

const csvSection = (title, headers, rows) =>
  [`# ${title}`, headers.join(","), ...rows.map((r) => r.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")), ""];

export default function ReportsPage() {
  const navigate = useNavigate();
  const [days, setDays] = useState(30);
  const [data, setData] = useState(null);

  useEffect(() => {
    setData(null);
    api.get("/reports/summary", { params: { days } }).then((r) => setData(r.data)).catch(() => {});
  }, [days]);

  const exportCsv = () => {
    const t = data.totals;
    const lines = [
      ...csvSection("Totals", ["metric", "value"], Object.entries(t)),
      ...csvSection("Calls by day", ["date", "inbound", "outbound", "total"],
        data.calls_by_day.map((r) => [r.date, r.inbound, r.outbound, r.total])),
      ...csvSection("Calls by category", ["category", "count"],
        data.calls_by_category.map((r) => [r.category, r.count])),
      ...csvSection("Outcomes", ["outcome", "count"], data.outcomes.map((r) => [r.outcome, r.count])),
      ...csvSection("Appointments by day", ["date", "count"], data.appointments_by_day.map((r) => [r.date, r.count])),
      ...csvSection("New leads by day", ["date", "count"], data.leads_by_day.map((r) => [r.date, r.count])),
      ...csvSection("Campaign results", ["campaign", "type", "status", "targets", "outcomes"],
        data.campaign_results.map((c) => [c.name, c.campaign_type, c.status, c.total_targets,
          Object.entries(c.outcomes).map(([k, v]) => `${k}:${v}`).join("; ")])),
      ...csvSection("Payment reminder outcomes", ["outcome", "count"],
        data.payment_reminder_outcomes.map((r) => [r.outcome, r.count])),
      ...csvSection("Staff workload", ["staff", "role", "open_tasks", "assigned_calls"],
        data.staff_workload.map((s) => [s.name, s.role, s.open_tasks, s.assigned_calls])),
      ...csvSection("Knowledge base gaps", ["topic", "count", "last_seen"],
        data.kb_gaps.map((g) => [g.topic, g.count, g.last_seen])),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `practice-suite-report-${days}d.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  if (!data) {
    return <p className="px-8 py-16 text-center font-mono-data text-[10px] uppercase tracking-[0.2em] text-zinc-600">// loading report</p>;
  }
  const t = data.totals;

  return (
    <div className="px-8 py-8" data-testid="reports-page">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-heading text-3xl font-medium tracking-tight">Reports & Analytics</h1>
          <p className="mt-1 text-sm text-zinc-500">Computed live from your calls, tasks, appointments and campaigns.</p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex gap-1 rounded-md border border-white/10 p-0.5">
            {[7, 30, 90].map((d) => (
              <button key={d} data-testid={`reports-range-${d}`} onClick={() => setDays(d)}
                className={`h-7 rounded px-3 text-xs transition-colors duration-150 ${days === d ? "bg-white/10 text-white" : "text-zinc-500 hover:text-zinc-300"}`}>
                {d}d
              </button>
            ))}
          </div>
          <button data-testid="reports-export-csv" onClick={exportCsv}
            className="flex h-8 items-center gap-1.5 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5">
            <DownloadSimple size={13} /> Export CSV
          </button>
        </div>
      </div>

      {/* Tiles */}
      <div className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4" data-testid="reports-tiles">
        <Tile testId="tile-calls" label="Calls" value={t.calls} sub={`${t.inbound} in · ${t.outbound} out · ${t.missed} missed`} />
        <Tile testId="tile-resolution" label="AI resolution rate" value={`${t.ai_resolution_rate}%`} sub="resolved + booked without a human" />
        <Tile testId="tile-human" label="Human intervention" value={`${t.human_intervention_rate}%`} sub="escalated or message taken" />
        <Tile testId="tile-duration" label="Avg call duration" value={fmtDur(t.avg_duration_seconds)} sub={`avg confidence ${t.avg_confidence}`} />
        <Tile testId="tile-appointments" label="Appointments booked" value={t.appointments_booked} />
        <Tile testId="tile-leads" label="New leads" value={t.new_leads} />
        <Tile testId="tile-unresolved" label="Unresolved calls" value={t.unresolved} sub="escalated / callback requested" />
        <Tile testId="tile-gaps" label="Knowledge gaps" value={data.kb_gaps.length} sub="questions the AI couldn't answer" />
      </div>

      {/* Calls by day + outcomes */}
      <div className="mt-6 grid grid-cols-1 gap-4 xl:grid-cols-3">
        <div className={`${cardCls} xl:col-span-2`} data-testid="chart-calls-by-day">
          <p className={cardTitle}>Calls by day — inbound vs outbound</p>
          <div className="mt-4 h-64">
            <ResponsiveContainer>
              <BarChart data={data.calls_by_day}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                <XAxis dataKey="date" tickFormatter={shortDate} tick={axisStyle} interval="preserveStartEnd" />
                <YAxis tick={axisStyle} allowDecimals={false} width={28} />
                <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="inbound" stackId="a" fill={EMERALD} radius={[0, 0, 0, 0]} />
                <Bar dataKey="outbound" stackId="a" fill={AMBER} radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className={cardCls} data-testid="chart-outcomes">
          <p className={cardTitle}>Call outcomes</p>
          <div className="mt-4 h-64">
            <ResponsiveContainer>
              <PieChart>
                <Pie data={data.outcomes} dataKey="count" nameKey="outcome" innerRadius={50} outerRadius={80} paddingAngle={2}>
                  {data.outcomes.map((_, i) => <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} stroke="none" />)}
                </Pie>
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: 10 }} formatter={(v) => v.replace(/_/g, " ")} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Categories + appointments + leads */}
      <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
        <div className={cardCls} data-testid="chart-categories">
          <p className={cardTitle}>Most common call categories</p>
          <div className="mt-4 h-64">
            <ResponsiveContainer>
              <BarChart data={data.calls_by_category.slice(0, 8)} layout="vertical" margin={{ left: 40 }}>
                <XAxis type="number" tick={axisStyle} allowDecimals={false} />
                <YAxis type="category" dataKey="category" width={120} tick={{ ...axisStyle, fontSize: 9 }}
                  tickFormatter={(v) => v.replace(/_/g, " ")} />
                <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                <Bar dataKey="count" fill={SKY} radius={[0, 2, 2, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className={cardCls} data-testid="chart-appointments">
          <p className={cardTitle}>Appointments booked over time</p>
          <div className="mt-4 h-64">
            <ResponsiveContainer>
              <LineChart data={data.appointments_by_day}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                <XAxis dataKey="date" tickFormatter={shortDate} tick={axisStyle} interval="preserveStartEnd" />
                <YAxis tick={axisStyle} allowDecimals={false} width={28} />
                <Tooltip contentStyle={tooltipStyle} />
                <Line type="monotone" dataKey="count" stroke={EMERALD} strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className={cardCls} data-testid="chart-leads">
          <p className={cardTitle}>New leads generated</p>
          <div className="mt-4 h-64">
            <ResponsiveContainer>
              <LineChart data={data.leads_by_day}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                <XAxis dataKey="date" tickFormatter={shortDate} tick={axisStyle} interval="preserveStartEnd" />
                <YAxis tick={axisStyle} allowDecimals={false} width={28} />
                <Tooltip contentStyle={tooltipStyle} />
                <Line type="monotone" dataKey="count" stroke={VIOLET} strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Campaigns + payment outcomes + workload */}
      <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
        <div className={`${cardCls} xl:col-span-2`} data-testid="reports-campaign-results">
          <p className={cardTitle}>Outbound campaign results</p>
          <div className="mt-3 space-y-2.5">
            {data.campaign_results.length === 0 && <p className="text-xs text-zinc-600">No campaigns in range.</p>}
            {data.campaign_results.map((c) => (
              <div key={c.id} className="rounded-md border border-white/10 bg-[#101012] px-3.5 py-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm text-zinc-200">{c.name}</p>
                  <Chip tone="zinc">{c.campaign_type.replace(/_/g, " ")}</Chip>
                  <Chip tone={c.status === "completed" ? "emerald" : "amber"}>{c.status}</Chip>
                  <span className="ml-auto font-mono-data text-[10px] text-zinc-600">{c.total_targets} targets</span>
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {Object.entries(c.outcomes).map(([k, v]) => (
                    <span key={k} className="rounded-sm border border-white/10 bg-white/5 px-1.5 py-0.5 font-mono-data text-[9px] uppercase tracking-[0.08em] text-zinc-400">
                      {k.replace(/_/g, " ")} × {v}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <p className={`${cardTitle} mt-5`}>Payment reminder outcomes</p>
          <div className="mt-3 h-40" data-testid="chart-payment-outcomes">
            <ResponsiveContainer>
              <BarChart data={data.payment_reminder_outcomes}>
                <XAxis dataKey="outcome" tick={{ ...axisStyle, fontSize: 9 }} tickFormatter={(v) => v.replace(/_/g, " ")} />
                <YAxis tick={axisStyle} allowDecimals={false} width={24} />
                <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                <Bar dataKey="count" fill={AMBER} radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className={cardCls} data-testid="chart-workload">
          <p className={cardTitle}>Staff workload</p>
          <div className="mt-4 h-72">
            <ResponsiveContainer>
              <BarChart data={data.staff_workload} layout="vertical" margin={{ left: 30 }}>
                <XAxis type="number" tick={axisStyle} allowDecimals={false} />
                <YAxis type="category" dataKey="name" width={90} tick={{ ...axisStyle, fontSize: 9 }} />
                <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                <Legend wrapperStyle={{ fontSize: 10 }} />
                <Bar dataKey="open_tasks" name="open tasks" fill={EMERALD} radius={[0, 2, 2, 0]} />
                <Bar dataKey="assigned_calls" name="assigned calls" fill={ZINC} radius={[0, 2, 2, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* KB gaps */}
      <div className={`${cardCls} mt-4`} data-testid="reports-kb-gaps">
        <p className={cardTitle}>Knowledge base gaps — questions the AI couldn't answer</p>
        <div className="mt-3 space-y-2">
          {data.kb_gaps.length === 0 && <p className="text-xs text-zinc-600">No gaps recorded in this range — the AI answered everything from the KB.</p>}
          {data.kb_gaps.map((g) => (
            <div key={g.topic} className="flex flex-wrap items-center gap-3 rounded-md border border-white/10 bg-[#101012] px-3.5 py-2.5"
              data-testid={`kb-gap-row-${g.topic.slice(0, 20).replace(/[^a-zA-Z0-9]+/g, "-").toLowerCase()}`}>
              <p className="text-sm text-zinc-200">{g.topic}</p>
              <Chip tone="amber">{g.count}×</Chip>
              <span className="font-mono-data text-[10px] text-zinc-600">last {fmtDateTime(g.last_seen)}</span>
              <button data-testid="kb-gap-create-article"
                onClick={() => navigate(`/knowledge-base/new?title=${encodeURIComponent(g.topic)}`)}
                className="ml-auto flex h-7 items-center gap-1 rounded-md border border-emerald-400/30 px-2.5 text-[11px] text-emerald-400 transition-colors duration-150 hover:bg-emerald-400/10">
                <Plus size={11} /> Create KB article
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
