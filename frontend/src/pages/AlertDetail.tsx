import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ContributionChart, RiskBadge, RiskMeter } from "../charts/RiskCharts";
import { ErrorBox, PageHeader, Spinner } from "../components/Feedback";
import { Badge, toneFor } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Label, Select, Textarea } from "../components/ui/input";
import { useAuth } from "../context/AuthContext";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime, formatMoney, titleCase } from "../lib/utils";
import { api, errorMessage } from "../services/api";
import type { Alert, CaseStatus, ModelVersion, User } from "../types";

const STATUSES: CaseStatus[] = ["open", "under_review", "confirmed_fraud", "false_positive", "closed"];

export function AlertDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const canEdit = user?.role !== "viewer";
  const alert = useAsync(() => api.get<Alert>(`/alerts/${id}`).then((r) => r.data), [id]);
  const users = useAsync(() => api.get<User[]>("/users").then((r) => r.data));
  const models = useAsync(() => api.get<ModelVersion[]>("/models").then((r) => r.data));
  const [status, setStatus] = useState<CaseStatus | "">("");
  const [assignee, setAssignee] = useState<string>("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  if (alert.loading) return <Spinner />;
  if (!alert.data) return <ErrorBox message={alert.error} />;
  const a = alert.data;
  const t = a.transaction;
  const p = t.prediction;
  const c = a.case;
  const thresholds = models.data?.find((m) => m.version === p?.model_version)?.thresholds;

  async function save() {
    if (!c) return;
    const body: Record<string, unknown> = {};
    if (status && status !== c.status) body.status = status;
    if (assignee !== "" && Number(assignee) !== c.assigned_to) body.assigned_to = assignee === "none" ? null : Number(assignee);
    if (note.trim()) body.note = note.trim();
    if (!Object.keys(body).length) return;
    setSaving(true);
    setError(null);
    try {
      await api.patch(`/cases/${c.id}`, body);
      setNote("");
      setStatus("");
      setAssignee("");
      void alert.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  const details: [string, string][] = [
    ["External ID", t.external_id],
    ["Account", t.account_id],
    ["Amount", formatMoney(t.amount)],
    ["Type", titleCase(t.txn_type)],
    ["Merchant category", titleCase(t.merchant_category)],
    ["Channel", titleCase(t.channel)],
    ["Device", t.device_id ?? "—"],
    ["International", t.is_international ? "Yes" : "No"],
    ["Account age", `${t.account_age_days} days`],
    ["Occurred", formatDateTime(t.occurred_at)],
  ];

  return (
    <>
      <Link to="/alerts" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-900">
        <ArrowLeft className="h-4 w-4" /> All alerts
      </Link>
      <PageHeader title={`Alert #${a.id}`} description={`Raised ${formatDateTime(a.created_at)} · model ${p?.model_version ?? "—"}`} actions={<RiskBadge level={a.risk_level} score={a.risk_score} />} />

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card>
            <CardContent className="grid gap-6 pt-5 md:grid-cols-2">
              {p && (
                <div>
                  <RiskMeter score={p.risk_score} level={p.risk_level} thresholds={thresholds} />
                  <p className="mt-6 text-xs text-slate-500">
                    Fraud probability {(p.probability * 100).toFixed(1)}% · anomaly score {p.anomaly_score.toFixed(2)} · scored in {p.latency_ms.toFixed(0)} ms
                  </p>
                </div>
              )}
              <div>
                <p className="mb-2 text-sm font-medium">Risk indicators</p>
                <ul className="space-y-1 text-sm text-slate-700">
                  {p?.reasons.length ? p.reasons.map((r) => <li key={r}>• {r}</li>) : <li className="text-slate-400">No rule-based indicators</li>}
                </ul>
              </div>
            </CardContent>
          </Card>

          {p?.explanation && (
            <Card>
              <CardHeader>
                <CardTitle>Why did the model score this transaction?</CardTitle>
              </CardHeader>
              <CardContent>
                <ContributionChart explanation={p.explanation} />
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle>Transaction</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm md:grid-cols-3">
                {details.map(([k, v]) => (
                  <div key={k}>
                    <dt className="text-xs text-slate-500">{k}</dt>
                    <dd className="font-medium">{v}</dd>
                  </div>
                ))}
              </dl>
            </CardContent>
          </Card>
        </div>

        {c && (
          <Card className="h-fit">
            <CardHeader>
              <CardTitle className="flex items-center justify-between">
                Case #{c.id} <Badge tone={toneFor(c.status)}>{titleCase(c.status)}</Badge>
              </CardTitle>
              <p className="text-sm text-slate-500">Assigned to {c.assignee?.full_name ?? "nobody"}</p>
            </CardHeader>
            <CardContent className="space-y-4">
              {canEdit && (
                <div className="space-y-3 rounded-lg bg-slate-50 p-3">
                  <div>
                    <Label>Status</Label>
                    <Select value={status || c.status} onChange={(e) => setStatus(e.target.value as CaseStatus)}>
                      {STATUSES.map((s) => (
                        <option key={s} value={s}>
                          {titleCase(s)}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <Label>Assignee</Label>
                    <Select value={assignee || (c.assigned_to ?? "none")} onChange={(e) => setAssignee(e.target.value)}>
                      <option value="none">Unassigned</option>
                      {users.data
                        ?.filter((u) => u.role !== "viewer")
                        .map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.full_name}
                          </option>
                        ))}
                    </Select>
                  </div>
                  <div>
                    <Label>Investigation note</Label>
                    <Textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Called customer, payment not recognised" />
                  </div>
                  <ErrorBox message={error} />
                  <Button className="w-full" onClick={save} disabled={saving}>
                    {saving ? "Saving…" : "Update case"}
                  </Button>
                </div>
              )}
              <div>
                <p className="mb-2 text-sm font-medium">History</p>
                <ol className="relative space-y-3 border-l border-slate-200 pl-4">
                  {[...c.history].reverse().map((h, i) => (
                    <li key={i} className="text-sm">
                      <span className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full border-2 border-white bg-brand-500" />
                      <p className="font-medium">{titleCase(h.event)}</p>
                      <p className="text-slate-600">{h.detail}</p>
                      <p className="text-xs text-slate-400">
                        {formatDateTime(h.at)} · {h.by ? users.data?.find((u) => u.id === h.by)?.full_name ?? `user ${h.by}` : "system"}
                      </p>
                    </li>
                  ))}
                </ol>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </>
  );
}
