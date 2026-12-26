import { useState } from "react";
import { Button, DataTable, Field, Input, PageHeader, Select, StateMessage, formatDate } from "../components/ConsoleUI";
import { useResource } from "../context/workspace";

const actions = {
  CREATE: "Flag created", UPDATE: "Flag updated", DELETE: "Flag deleted", ROLLBACK: "Flag rollback",
  TARGETING_RULE_CREATE: "Targeting rule created", TARGETING_RULE_UPDATE: "Targeting rule updated",
  TARGETING_RULE_DELETE: "Targeting rule deleted", ENVIRONMENT_CREATE: "Environment created",
  ENVIRONMENT_UPDATE: "Environment updated", ENVIRONMENT_DELETE: "Environment deleted",
};

function ChangeDetails({ log }) {
  if (!log.previous_state && !log.new_state) return "—";
  return <details className="change-details">
    <summary>View change</summary>
    {log.previous_state && <div><strong>Previous state</strong><pre>{JSON.stringify(log.previous_state, null, 2)}</pre></div>}
    {log.new_state && <div><strong>New state</strong><pre>{JSON.stringify(log.new_state, null, 2)}</pre></div>}
  </details>;
}

export default function AuditLogs() {
  const { data, error, reload } = useResource("/audit-logs");
  const [query, setQuery] = useState("");
  const [action, setAction] = useState("");
  const [flag, setFlag] = useState("");
  const [environment, setEnvironment] = useState("");
  const search = query.trim().toLowerCase();
  const events = data?.filter((log) => (!action || action === log.action)
    && (!flag || flag === String(log.flag_id))
    && (!environment || environment === String(log.environment_id))
    && [log.action, actions[log.action], log.actor, log.flag_id, log.environment_id]
      .some((value) => String(value ?? "").toLowerCase().includes(search)));

  return <div className="page-content">
    <PageHeader title="Audit log" description="Review changes to flags, targeting rules, and environments." />
    {error ? <StateMessage error title="Could not load the audit log" description={error}><Button onClick={reload}>Retry</Button></StateMessage>
      : !data ? <StateMessage title="Loading audit events…" /> : <section className="panel">
        <div className="audit-filters">
          <Field label="Search"><Input type="search" value={query} onChange={(event) => setQuery(event.target.value)} /></Field>
          <Field label="Action"><Select value={action} onChange={(event) => setAction(event.target.value)}>
            <option value="">All actions</option>
            {Object.entries(actions).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select></Field>
          <Field label="Flag ID"><Input type="number" min="1" value={flag} onChange={(event) => setFlag(event.target.value)} /></Field>
          <Field label="Environment ID"><Input type="number" min="1" value={environment} onChange={(event) => setEnvironment(event.target.value)} /></Field>
        </div>
        {events.length ? <DataTable label="Audit events" columns={["Action", "Actor", "Flag", "Environment", "Change", "Time"]}>
          {events.map((log) => <tr key={log.audit_id}>
            <td><strong>{actions[log.action] || log.action}</strong></td><td>{log.actor}</td>
            <td>{log.flag_id ? `#${log.flag_id}` : "—"}</td><td>{log.environment_id ? `#${log.environment_id}` : "—"}</td>
            <td><ChangeDetails log={log} /></td><td className="date-cell">{formatDate(log.timestamp)}</td>
          </tr>)}
        </DataTable> : <StateMessage title={data.length ? "No matching events" : "No audit events yet"} />}
      </section>}
  </div>;
}
