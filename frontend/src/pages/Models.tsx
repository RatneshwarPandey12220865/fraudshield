import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { ErrorBox, PageHeader, Spinner } from "../components/Feedback";
import { StatCard } from "../components/StatCard";
import { Badge, toneFor } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { EmptyRow, Table, TBody, TD, TH, THead, TR } from "../components/ui/table";
import { useAuth } from "../context/AuthContext";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime, titleCase } from "../lib/utils";
import { api, errorMessage } from "../services/api";
import type { ModelMetrics } from "../types";

const pct = (v: unknown) => (typeof v === "number" ? `${(v * 100).toFixed(1)}%` : "—");

export function Models() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const m = useAsync(() => api.get<ModelMetrics>("/models/metrics").then((r) => r.data));
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function retrain() {
    try {
      await api.post("/models/retrain");
      setMessage("Retraining started in the background. Refresh in ~30 seconds to see the new version.");
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function activate(id: number) {
    try {
      await api.post(`/models/${id}/activate`);
      void m.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (m.loading) return <Spinner />;
  if (!m.data) return <ErrorBox message={m.error} />;
  const { active, live, drift, versions } = m.data;
  const metrics = active?.metrics ?? {};

  return (
    <>
      <PageHeader
        title="Model monitoring"
        description={active ? `Active: ${active.version} (${titleCase(active.algorithm)}) · trained ${formatDateTime(active.trained_at)}` : "No active model"}
        actions={
          isAdmin && (
            <Button onClick={retrain}>
              <RefreshCw className="h-4 w-4" /> Retrain
            </Button>
          )
        }
      />
      {message && <div className="mb-4 rounded-md bg-blue-50 p-3 text-sm text-blue-800">{message}</div>}
      <ErrorBox message={error} />

      <h2 className="mb-3 mt-2 text-sm font-semibold uppercase tracking-wide text-slate-500">Offline (held-out test set)</h2>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Precision" value={pct(metrics.precision)} hint="of alerts that are fraud" />
        <StatCard label="Recall" value={pct(metrics.recall)} hint="of fraud that is alerted" />
        <StatCard label="F1-score" value={pct(metrics.f1)} />
        <StatCard label="PR-AUC" value={pct(metrics.pr_auc)} />
        <StatCard label="False positive rate" value={pct(metrics.false_positive_rate)} />
      </div>

      <h2 className="mb-3 mt-6 text-sm font-semibold uppercase tracking-wide text-slate-500">Live (from analyst decisions)</h2>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Transactions scored" value={String(live.transactions_scored ?? 0)} />
        <StatCard label="Alert rate" value={pct(live.alert_rate)} />
        <StatCard label="Alert precision" value={pct(live.alert_precision)} hint={`${live.reviewed_alerts ?? 0} reviewed alerts`} />
        <StatCard label="False positives" value={String(live.false_positives ?? 0)} tone="warn" />
        <StatCard label="Avg latency" value={`${Number(live.avg_latency_ms ?? 0).toFixed(0)} ms`} hint={`max ${Number(live.max_latency_ms ?? 0).toFixed(0)} ms`} />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Model comparison</CardTitle>
            <CardDescription>Best validation PR-AUC is promoted. Thresholds: medium ≥ {active?.thresholds.medium}, high ≥ {active?.thresholds.high}</CardDescription>
          </CardHeader>
          <CardContent>
            <Table>
              <THead>
                <TR>
                  <TH>Algorithm</TH>
                  <TH>Metrics</TH>
                </TR>
              </THead>
              <TBody>
                {Object.entries(active?.comparison ?? {}).map(([name, scores]) => (
                  <TR key={name}>
                    <TD className="font-medium">
                      {titleCase(name)} {name === active?.algorithm && <Badge tone="green">selected</Badge>}
                    </TD>
                    <TD className="font-mono text-xs">
                      {Object.entries(scores)
                        .map(([k, v]) => `${k}=${v}`)
                        .join("  ")}
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              Feature drift (PSI) <Badge tone={drift.status === "stable" ? "green" : drift.status === "significant" ? "red" : "yellow"}>{titleCase(drift.status)}</Badge>
            </CardTitle>
            <CardDescription>
              Last {drift.window_days ?? 7} days vs training data · {drift.samples ?? 0} samples · PSI &lt; 0.1 stable, &gt; 0.25 significant
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Table>
              <THead>
                <TR>
                  <TH>Feature</TH>
                  <TH className="text-right">PSI</TH>
                  <TH>Status</TH>
                </TR>
              </THead>
              <TBody>
                {Object.keys(drift.features).length ? (
                  Object.entries(drift.features).map(([f, d]) => (
                    <TR key={f}>
                      <TD>{f}</TD>
                      <TD className="text-right font-mono">{d.psi.toFixed(3)}</TD>
                      <TD>
                        <Badge tone={d.status === "stable" ? "green" : d.status === "significant" ? "red" : "yellow"}>{d.status}</Badge>
                      </TD>
                    </TR>
                  ))
                ) : (
                  <EmptyRow colSpan={3}>Needs at least 50 recent transactions.</EmptyRow>
                )}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>Model versions</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <THead>
              <TR>
                <TH>Version</TH>
                <TH>Algorithm</TH>
                <TH className="text-right">Rows</TH>
                <TH className="text-right">PR-AUC</TH>
                <TH>Trained</TH>
                <TH />
              </TR>
            </THead>
            <TBody>
              {versions.map((v) => (
                <TR key={v.id}>
                  <TD className="font-mono text-xs">{v.version}</TD>
                  <TD>{titleCase(v.algorithm)}</TD>
                  <TD className="text-right">{v.training_rows.toLocaleString()}</TD>
                  <TD className="text-right">{pct(v.metrics.pr_auc)}</TD>
                  <TD className="text-xs">{formatDateTime(v.trained_at)}</TD>
                  <TD>
                    {v.is_active ? (
                      <Badge tone={toneFor("active")}>active</Badge>
                    ) : (
                      isAdmin && (
                        <Button size="sm" variant="outline" onClick={() => activate(v.id)}>
                          Activate
                        </Button>
                      )
                    )}
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </CardContent>
      </Card>
    </>
  );
}
