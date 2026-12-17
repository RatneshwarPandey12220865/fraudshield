import { FlaskConical, Send } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ContributionChart, RiskBadge, RiskMeter } from "../charts/RiskCharts";
import { ErrorBox, PageHeader } from "../components/Feedback";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Input, Label, Select } from "../components/ui/input";
import { titleCase } from "../lib/utils";
import { api, errorMessage } from "../services/api";
import type { PredictResult } from "../types";

const CATEGORIES = ["grocery", "restaurants", "fuel", "utilities", "travel", "electronics", "fashion", "entertainment", "healthcare", "gift_cards", "crypto", "money_transfer", "gambling"];
const TYPES = ["online_payment", "pos", "atm_withdrawal", "transfer", "upi"];
const CHANNELS = ["web", "mobile", "pos_terminal", "atm"];

const PRESETS = {
  normal: { account_id: "DEMO-001", amount: "1200", merchant_category: "grocery", txn_type: "pos", channel: "pos_terminal", device_id: "phone-1", is_international: false, account_age_days: 900 },
  takeover: { account_id: "DEMO-001", amount: "75000", merchant_category: "crypto", txn_type: "online_payment", channel: "web", device_id: "unknown-laptop", is_international: true, account_age_days: 900 },
  newAccount: { account_id: "DEMO-NEW", amount: "75000", merchant_category: "money_transfer", txn_type: "transfer", channel: "mobile", device_id: "phone-x", is_international: false, account_age_days: 3 },
};

export function ScoreTester() {
  const navigate = useNavigate();
  const [form, setForm] = useState(PRESETS.takeover);
  const [result, setResult] = useState<PredictResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const body = () => ({ ...form, external_id: `UI-${crypto.randomUUID()}`, occurred_at: new Date().toISOString() });

  async function predict(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult((await api.post<PredictResult>("/predict", body())).data);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    setBusy(true);
    try {
      const { data } = await api.post<{ alert_id: number | null }>("/transactions", body());
      if (data.alert_id) navigate(`/alerts/${data.alert_id}`);
      else setError("Transaction stored and scored low risk – no alert raised.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Score tester" description="What-if scoring against the live model. 'Score' stores nothing; 'Submit' ingests a real transaction." />
      <div className="grid gap-6 xl:grid-cols-5">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Transaction</CardTitle>
            <CardDescription>
              Presets:{" "}
              {(Object.keys(PRESETS) as (keyof typeof PRESETS)[]).map((k) => (
                <button key={k} type="button" className="mr-2 text-brand-600 underline" onClick={() => setForm(PRESETS[k])}>
                  {titleCase(k)}
                </button>
              ))}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={predict} className="grid grid-cols-2 gap-3">
              <div>
                <Label>Account ID</Label>
                <Input value={form.account_id} onChange={(e) => setForm({ ...form, account_id: e.target.value })} required />
              </div>
              <div>
                <Label>Amount (₹)</Label>
                <Input type="number" min="0.01" step="0.01" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} required />
              </div>
              <div>
                <Label>Merchant category</Label>
                <Select value={form.merchant_category} onChange={(e) => setForm({ ...form, merchant_category: e.target.value })}>
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {titleCase(c)}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label>Type</Label>
                <Select value={form.txn_type} onChange={(e) => setForm({ ...form, txn_type: e.target.value })}>
                  {TYPES.map((c) => (
                    <option key={c} value={c}>
                      {titleCase(c)}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label>Channel</Label>
                <Select value={form.channel} onChange={(e) => setForm({ ...form, channel: e.target.value })}>
                  {CHANNELS.map((c) => (
                    <option key={c} value={c}>
                      {titleCase(c)}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label>Device ID</Label>
                <Input value={form.device_id} onChange={(e) => setForm({ ...form, device_id: e.target.value })} />
              </div>
              <div>
                <Label>Account age (days)</Label>
                <Input type="number" min={0} value={form.account_age_days} onChange={(e) => setForm({ ...form, account_age_days: Number(e.target.value) })} />
              </div>
              <label className="flex items-center gap-2 self-end pb-2 text-sm">
                <input type="checkbox" checked={form.is_international} onChange={(e) => setForm({ ...form, is_international: e.target.checked })} />
                International
              </label>
              <div className="col-span-2 flex gap-2">
                <Button type="submit" disabled={busy}>
                  <FlaskConical className="h-4 w-4" /> Score (what-if)
                </Button>
                <Button type="button" variant="outline" onClick={submit} disabled={busy}>
                  <Send className="h-4 w-4" /> Submit transaction
                </Button>
              </div>
              <div className="col-span-2">
                <ErrorBox message={error} />
              </div>
            </form>
          </CardContent>
        </Card>

        <div className="space-y-6 xl:col-span-3">
          {result ? (
            <>
              <Card>
                <CardContent className="grid gap-6 pt-5 md:grid-cols-2">
                  <div>
                    <RiskMeter score={result.risk_score} level={result.risk_level} />
                    <div className="mt-6 flex items-center gap-2 text-sm">
                      <RiskBadge level={result.risk_level} /> scored in {result.latency_ms.toFixed(0)} ms by {result.model_version}
                    </div>
                  </div>
                  <ul className="space-y-1 text-sm">
                    {result.reasons.map((r) => (
                      <li key={r}>• {r}</li>
                    ))}
                  </ul>
                </CardContent>
              </Card>
              {result.explanation && (
                <Card>
                  <CardHeader>
                    <CardTitle>Feature contributions</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ContributionChart explanation={result.explanation} />
                  </CardContent>
                </Card>
              )}
              <Card>
                <CardHeader>
                  <CardTitle>Computed features</CardTitle>
                  <CardDescription>Derived from this account's last 30 days of history – identical code to offline training.</CardDescription>
                </CardHeader>
                <CardContent className="grid grid-cols-2 gap-x-6 gap-y-1 text-xs md:grid-cols-3">
                  {Object.entries(result.features).map(([k, v]) => (
                    <div key={k} className="flex justify-between border-b border-slate-100 py-1">
                      <span className="text-slate-500">{k}</span>
                      <span className="font-mono">{String(v)}</span>
                    </div>
                  ))}
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="py-20 text-center text-sm text-slate-400">Choose a preset or fill the form, then click “Score”.</CardContent>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
