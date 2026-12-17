import { useState } from "react";
import { Link } from "react-router-dom";
import { ErrorBox, PageHeader, Spinner } from "../components/Feedback";
import { Badge, toneFor } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import { Select } from "../components/ui/input";
import { EmptyRow, Table, TBody, TD, TH, THead, TR } from "../components/ui/table";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime, titleCase } from "../lib/utils";
import { api } from "../services/api";
import type { InvestigationCase, Page } from "../types";

export function Cases() {
  const [mine, setMine] = useState(false);
  const [status, setStatus] = useState("");
  const list = useAsync(() => {
    const params: Record<string, string | number | boolean> = { limit: 200, mine };
    if (status) params.status = status;
    return api.get<Page<InvestigationCase>>("/cases", { params }).then((r) => r.data);
  }, [mine, status]);

  return (
    <>
      <PageHeader
        title="Investigation cases"
        actions={
          <div className="flex gap-2">
            <Button variant={mine ? "default" : "outline"} onClick={() => setMine(!mine)}>
              {mine ? "Showing my cases" : "My cases only"}
            </Button>
            <Select className="w-48" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">Any status</option>
              {["open", "under_review", "confirmed_fraud", "false_positive", "closed"].map((s) => (
                <option key={s} value={s}>
                  {titleCase(s)}
                </option>
              ))}
            </Select>
          </div>
        }
      />
      <Card>
        <CardContent className="pt-5">
          <ErrorBox message={list.error} />
          {list.loading && !list.data ? (
            <Spinner />
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>Case</TH>
                  <TH>Priority</TH>
                  <TH>Status</TH>
                  <TH>Assignee</TH>
                  <TH>Last update</TH>
                  <TH>Latest event</TH>
                </TR>
              </THead>
              <TBody>
                {list.data?.items.length ? (
                  list.data.items.map((c) => (
                    <TR key={c.id}>
                      <TD>
                        <Link to={`/alerts/${c.alert_id}`} className="font-medium text-brand-600 hover:underline">
                          #{c.id} (alert #{c.alert_id})
                        </Link>
                      </TD>
                      <TD>
                        <Badge tone={toneFor(c.priority)}>{c.priority}</Badge>
                      </TD>
                      <TD>
                        <Badge tone={toneFor(c.status)}>{titleCase(c.status)}</Badge>
                      </TD>
                      <TD>{c.assignee?.full_name ?? <span className="text-slate-400">Unassigned</span>}</TD>
                      <TD className="whitespace-nowrap text-xs">{formatDateTime(c.updated_at)}</TD>
                      <TD className="max-w-xs truncate text-xs text-slate-600">{c.history.at(-1)?.detail}</TD>
                    </TR>
                  ))
                ) : (
                  <EmptyRow colSpan={6}>No cases.</EmptyRow>
                )}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </>
  );
}
