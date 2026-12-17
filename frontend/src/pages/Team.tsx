import { useState } from "react";
import { ErrorBox, PageHeader } from "../components/Feedback";
import { Card, CardContent } from "../components/ui/card";
import { Select } from "../components/ui/input";
import { Table, TBody, TD, TH, THead, TR } from "../components/ui/table";
import { useAuth } from "../context/AuthContext";
import { useAsync } from "../hooks/useAsync";
import { api, errorMessage } from "../services/api";
import type { Role, User } from "../types";

export function Team() {
  const { user: me } = useAuth();
  const users = useAsync(() => api.get<User[]>("/users").then((r) => r.data));
  const [error, setError] = useState<string | null>(null);

  async function setRole(id: number, role: Role) {
    try {
      await api.patch(`/users/${id}/role`, { role });
      void users.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <>
      <PageHeader title="Team" description="New sign-ups are read-only viewers until promoted." />
      <ErrorBox message={error} />
      <Card className="mt-4">
        <CardContent className="pt-5">
          <Table>
            <THead>
              <TR>
                <TH>Name</TH>
                <TH>Email</TH>
                <TH>Role</TH>
              </TR>
            </THead>
            <TBody>
              {users.data?.map((u) => (
                <TR key={u.id}>
                  <TD className="font-medium">{u.full_name}</TD>
                  <TD>{u.email}</TD>
                  <TD>
                    <Select className="w-40" value={u.role} disabled={u.id === me?.id} onChange={(e) => setRole(u.id, e.target.value as Role)}>
                      <option value="viewer">Viewer</option>
                      <option value="analyst">Analyst</option>
                      <option value="admin">Admin</option>
                    </Select>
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
