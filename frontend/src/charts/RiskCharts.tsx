import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge } from "../components/ui/badge";
import { cn, titleCase } from "../lib/utils";
import type { Explanation, RiskLevel } from "../types";

export const LEVEL_COLORS: Record<RiskLevel, string> = { low: "#10b981", medium: "#f59e0b", high: "#ef4444" };

export function RiskBadge({ level, score }: { level: RiskLevel; score?: number }) {
  const tone = level === "high" ? "red" : level === "medium" ? "yellow" : "green";
  return (
    <Badge tone={tone}>
      {score !== undefined && <b className="mr-1">{score}</b>}
      {level}
    </Badge>
  );
}

/** Horizontal 0-100 gauge with the calibrated medium/high thresholds marked. */
export function RiskMeter({ score, level, thresholds }: { score: number; level: RiskLevel; thresholds?: { medium: number; high: number } }) {
  return (
    <div>
      <div className="flex items-end justify-between">
        <span className="text-5xl font-bold tracking-tight" style={{ color: LEVEL_COLORS[level] }}>
          {score}
        </span>
        <span className="text-sm text-slate-500">/ 100 risk score</span>
      </div>
      <div className="relative mt-3 h-3 rounded-full bg-gradient-to-r from-emerald-400 via-amber-400 to-red-500">
        <div className="absolute -top-1 h-5 w-1.5 rounded bg-slate-900" style={{ left: `calc(${score}% - 3px)` }} />
        {thresholds && (
          <>
            <div className="absolute top-4 text-[10px] text-slate-500" style={{ left: `${thresholds.medium}%` }}>
              ▲{thresholds.medium}
            </div>
            <div className="absolute top-4 text-[10px] text-slate-500" style={{ left: `${thresholds.high}%` }}>
              ▲{thresholds.high}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

/** SHAP-style contribution chart: red bars push risk up, green bars pull it down. */
export function ContributionChart({ explanation }: { explanation: Explanation }) {
  const data = explanation.contributions.map((c) => ({
    name: `${titleCase(c.feature)} = ${typeof c.value === "number" ? Number(c.value.toFixed(2)) : c.value}`,
    value: c.contribution,
  }));
  return (
    <div>
      <div className="h-72">
        <ResponsiveContainer>
          <BarChart data={data} layout="vertical" margin={{ left: 10, right: 20 }}>
            <CartesianGrid strokeDasharray="3 3" horizontal={false} />
            <XAxis type="number" fontSize={11} />
            <YAxis type="category" dataKey="name" width={210} fontSize={11} />
            <Tooltip formatter={(v: number) => v.toFixed(4)} />
            <ReferenceLine x={0} stroke="#94a3b8" />
            <Bar dataKey="value" radius={3}>
              {data.map((d, i) => (
                <Cell key={i} fill={d.value > 0 ? "#ef4444" : "#10b981"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className={cn("mt-1 text-xs text-slate-500")}>
        Method: <b>{explanation.method.toUpperCase()}</b> · contributions in {explanation.output_space} space relative to a baseline of{" "}
        {explanation.base_value.toFixed(3)}. Explanations describe the model, not proof of fraud.
      </p>
    </div>
  );
}
