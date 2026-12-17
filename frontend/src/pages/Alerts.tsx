import { useState } from "react";
import { Link } from "react-router-dom";
import { RiskBadge } from "../charts/RiskCharts";
import { ErrorBox, PageHeader, Spinner } from "../components/Feedback";
import { Badge, toneFor } from "../components/ui/badge";
import { Card, CardContent } from "../components/ui/card";
import { Label, Select } from "../components/ui/input";
import { EmptyRow, Table, TBody, TD, TH, THead, TR } from "../components/ui/table";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime, formatMoney, titleCase } from "../lib/utils";
import { api } from "../services/api";
import type { Alert, Page } from "../types";

export function Alerts() {
  const [status, setStatus] = useState("open");
  const [level, setLevel] = useState("");
  const list = useAsync(() => {
    const params: Record<string, string | number> = { limit: 200 };
    if (status) params.status = status;
    if (level) params.risk_level = level;
    return api.get<Page<Alert>>("/alerts", { params }).then((r) => r.data);
  }, [status, level]);

  return (
    <>
      <PageHeader title="Fraud alerts" description="Transactions scored at or above the calibrated medium-risk threshold." />
      <Card>
        <CardContent className="pt-5">
          <div className="mb-4 grid max-w-md grid-cols-2 gap-3">
            <div>
              <Label>Status</Label>
              <Select value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="">Any</option>
                <option value="open">Open</option>
                <option value="acknowledged">Acknowledged</option>
                <option value="closed">Closed</option>
              </Select>
            </div>
            <div>
              <Label>Risk level</Label>
              <Select value={level} onChange={(e) => setLevel(e.target.value)}>
                <option value="">Any</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
              </Select>
            </div>
          </div>
          <ErrorBox message={list.error} />
          {list.loading && !list.data ? (
            <Spinner />
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>Alert</TH>
                  <TH>Risk</TH>
                  <TH>Account</TH>
                  <TH className="text-right">Amount</TH>
                  <TH>Top indicators</TH>
                  <TH>Case</TH>
                  <TH>Raised</TH>
                </TR>
              </THead>
              <TBody>
                {list.data?.items.length ? (
                  list.data.items.map((a) => (
                    <TR key={a.id}>
                      <TD>
                        <Link className="font-medium text-brand-600 hover:underline" to={`/alerts/${a.id}`}>
                          #{a.id}
                        </Link>
                      </TD>
                      <TD>
                        <RiskBadge level={a.risk_level} score={a.risk_score} />
                      </TD>
                      <TD className="font-mono text-xs">{a.transaction.account_id}</TD>
                      <TD className="text-right">{formatMoney(a.transaction.amount)}</TD>
                      <TD className="max-w-sm text-xs text-slate-600">{a.transaction.prediction?.reasons.slice(0, 2).join(" · ") || "—"}</TD>
                      <TD>{a.case && <Badge tone={toneFor(a.case.status)}>{titleCase(a.case.status)}</Badge>}</TD>
                      <TD className="whitespace-nowrap text-xs">{formatDateTime(a.created_at)}</TD>
                    </TR>
                  ))
                ) : (
                  <EmptyRow colSpan={7}>No alerts match these filters.</EmptyRow>
                )}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </>
  );
}
