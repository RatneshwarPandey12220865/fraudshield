import { Radio } from "lucide-react";
import { useEffect } from "react";
import { Link } from "react-router-dom";
import { RiskBadge } from "../charts/RiskCharts";
import { PageHeader } from "../components/Feedback";
import { Badge } from "../components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { EmptyRow, Table, TBody, TD, TH, THead, TR } from "../components/ui/table";
import { useAlertStream } from "../hooks/useAlertStream";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime, formatMoney, titleCase } from "../lib/utils";
import { api } from "../services/api";
import type { Page, Transaction } from "../types";

export function LiveMonitor() {
  const { alerts, connected } = useAlertStream();
  const txns = useAsync(() => api.get<Page<Transaction>>("/transactions", { params: { limit: 25 } }).then((r) => r.data));
  const reload = txns.reload;

  useEffect(() => {
    const t = setInterval(() => void reload(), 5000);
    return () => clearInterval(t);
  }, [reload]);

  return (
    <>
      <PageHeader
        title="Live monitor"
        description="Alerts are pushed over WebSockets the moment a transaction is scored."
        actions={
          <Badge tone={connected ? "green" : "red"} className="gap-1 px-3 py-1">
            <Radio className="h-3 w-3" /> {connected ? "Live" : "Reconnecting…"}
          </Badge>
        }
      />
      <div className="grid gap-6 xl:grid-cols-5">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Alert feed</CardTitle>
          </CardHeader>
          <CardContent className="max-h-[70vh] space-y-2 overflow-y-auto">
            {alerts.length === 0 && (
              <p className="py-10 text-center text-sm text-slate-400">
                Waiting for alerts… run <code className="rounded bg-slate-100 px-1">python scripts/simulate_stream.py</code> to generate traffic.
              </p>
            )}
            {alerts.map((a) => (
              <Link key={a.id} to={`/alerts/${a.id}`} className="flash-in block rounded-lg border border-slate-200 p-3 hover:border-brand-500">
                <div className="flex items-center justify-between">
                  <span className="font-medium">
                    {a.account_id} · {formatMoney(a.amount)}
                  </span>
                  <RiskBadge level={a.risk_level} score={a.risk_score} />
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {titleCase(a.merchant_category)} · {formatDateTime(a.created_at)}
                </p>
                {a.reasons.length > 0 && <p className="mt-1 text-xs text-slate-600">{a.reasons.join(" · ")}</p>}
              </Link>
            ))}
          </CardContent>
        </Card>

        <Card className="xl:col-span-3">
          <CardHeader>
            <CardTitle>Latest transactions</CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <THead>
                <TR>
                  <TH>Time</TH>
                  <TH>Account</TH>
                  <TH>Category</TH>
                  <TH className="text-right">Amount</TH>
                  <TH>Risk</TH>
                  <TH className="text-right">Latency</TH>
                </TR>
              </THead>
              <TBody>
                {txns.data?.items.length ? (
                  txns.data.items.map((t) => (
                    <TR key={t.id}>
                      <TD className="whitespace-nowrap text-xs">{formatDateTime(t.occurred_at)}</TD>
                      <TD className="font-mono text-xs">{t.account_id}</TD>
                      <TD>{titleCase(t.merchant_category)}</TD>
                      <TD className="text-right">{formatMoney(t.amount)}</TD>
                      <TD>{t.prediction && <RiskBadge level={t.prediction.risk_level} score={t.prediction.risk_score} />}</TD>
                      <TD className="text-right text-xs text-slate-500">{t.prediction?.latency_ms.toFixed(0)} ms</TD>
                    </TR>
                  ))
                ) : (
                  <EmptyRow colSpan={6}>No transactions yet.</EmptyRow>
                )}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
