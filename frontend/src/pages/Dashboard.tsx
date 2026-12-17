import { AlertOctagon, Gauge, IndianRupee, ListChecks } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { LEVEL_COLORS } from "../charts/RiskCharts";
import { ErrorBox, PageHeader, Spinner } from "../components/Feedback";
import { StatCard } from "../components/StatCard";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { useAsync } from "../hooks/useAsync";
import { formatMoney, titleCase } from "../lib/utils";
import { api } from "../services/api";
import type { RiskAnalytics, RiskLevel } from "../types";

export function Dashboard() {
  const { data, error, loading } = useAsync(() => api.get<RiskAnalytics>("/analytics/risk").then((r) => r.data));
  if (loading) return <Spinner />;
  if (!data) return <ErrorBox message={error} />;

  const levels = (Object.keys(data.by_level) as RiskLevel[]).map((k) => ({ name: titleCase(k), key: k, value: data.by_level[k] }));
  const outcomes = Object.entries(data.case_outcomes).map(([k, v]) => ({ name: titleCase(k), value: v }));

  return (
    <>
      <PageHeader title="Risk overview" description="Scores support human investigation; they are not automatic fraud verdicts." />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Transactions scored" value={data.total_transactions.toLocaleString()} icon={ListChecks} />
        <StatCard label="Open alerts" value={data.open_alerts} icon={AlertOctagon} tone={data.open_alerts ? "bad" : "good"} />
        <StatCard label="Amount under review" value={formatMoney(data.amount_at_risk)} icon={IndianRupee} tone="warn" />
        <StatCard label="Average risk score" value={data.avg_risk_score.toFixed(1)} icon={Gauge} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Alerts per day</CardTitle>
            <CardDescription>Medium and high risk alerts (last 30 days with activity)</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer>
              <BarChart data={data.alerts_per_day}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" fontSize={11} />
                <YAxis allowDecimals={false} fontSize={11} />
                <Tooltip />
                <Legend />
                <Bar dataKey="medium" stackId="a" fill={LEVEL_COLORS.medium} name="Medium" />
                <Bar dataKey="high" stackId="a" fill={LEVEL_COLORS.high} name="High" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Risk mix</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer>
              <PieChart>
                <Pie data={levels} dataKey="value" nameKey="name" innerRadius={55} outerRadius={90}>
                  {levels.map((l) => (
                    <Cell key={l.key} fill={LEVEL_COLORS[l.key]} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Score distribution</CardTitle>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer>
              <BarChart data={data.score_histogram}>
                <XAxis dataKey="bucket" fontSize={10} />
                <YAxis allowDecimals={false} fontSize={11} scale="sqrt" />
                <Tooltip />
                <Bar dataKey="count" fill="#6366f1" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Riskiest merchant categories</CardTitle>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer>
              <BarChart data={data.top_categories} layout="vertical">
                <XAxis type="number" domain={[0, 100]} fontSize={11} />
                <YAxis type="category" dataKey="category" width={110} fontSize={11} />
                <Tooltip />
                <Bar dataKey="avg_score" name="Avg score" fill="#f59e0b" radius={3} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Case outcomes</CardTitle>
            <CardDescription>Analyst decisions feed live precision monitoring</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {outcomes.length ? (
              outcomes.map((o) => (
                <div key={o.name} className="flex justify-between text-sm">
                  <span>{o.name}</span>
                  <b>{o.value}</b>
                </div>
              ))
            ) : (
              <p className="text-sm text-slate-400">No cases yet.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
