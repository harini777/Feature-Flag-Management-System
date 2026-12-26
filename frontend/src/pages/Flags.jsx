import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button, DataTable, EnvironmentLabel, Icon, Input, PageHeader, Select, StateMessage, formatDate, isProduction } from "../components/ConsoleUI";
import { FlagEditor, FlagStatus, RolloutBar, rolloutSummary } from "../components/FlagControls";
import { findDefaultEnvironment, useFlagNotification, useWorkspace } from "../context/workspace";

export default function Flags() {
  const { flags, environments, rules, error, reload } = useWorkspace();
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [creating, setCreating] = useState(false);
  const notify = useFlagNotification();
  const environment = environments?.find(({ id }) => String(id) === params.get("environment"))
    || findDefaultEnvironment(environments)
    || environments?.find(({ name }) => !isProduction(name))
    || environments?.[0];

  const environmentFlags = flags?.filter((flag) => flag.environment_id === environment?.id) ?? [];
  const rulesByFlag = new Map();
  for (const rule of rules ?? []) {
    if (!rulesByFlag.has(rule.flag_id)) rulesByFlag.set(rule.flag_id, []);
    rulesByFlag.get(rule.flag_id).push(rule);
  }
  const summary = { on: 0, targeted: 0, off: 0 };
  for (const flag of environmentFlags) {
    const { kind } = rolloutSummary(flag, rulesByFlag.get(flag.id) || []);
    summary[kind === "partial" ? "targeted" : kind] += 1;
  }
  const filteredFlags = environmentFlags.filter((flag) =>
    (!status || (status === "enabled") === flag.enabled)
    && [flag.key, flag.description, flag.owner_team].some((value) => value?.toLowerCase().includes(query.trim().toLowerCase()))
  );

  return <div className="page-content flags-page">
    <PageHeader title="Feature flags" description="Control access and manage rollouts across environments."
      className="flags-heading" actions={environment &&
      <Button variant="primary" icon="plus" onClick={() => setCreating(true)}>Create flag</Button>} />
    {error ? <StateMessage error title="Could not load flags" description={error}><Button onClick={reload}>Retry</Button></StateMessage>
      : !flags ? <StateMessage title="Loading flags…" />
      : !environment ? <StateMessage title="Create your first environment" description="Flags belong to an environment.">
        <Button to="/environments" variant="primary">Manage environments</Button>
      </StateMessage> : <>
        <div className="environment-switcher">
          <div className="environment-tabs" aria-label="Environment">
            {environments.map((item) => <button type="button" key={item.id}
              className={environment.id === item.id ? "is-selected" : ""}
              aria-pressed={environment.id === item.id}
              onClick={() => setParams({ environment: String(item.id) })}>
              <EnvironmentLabel name={item.name} />
            </button>)}
          </div>
          <Link to="/environments" className="text-link environment-manage"><Icon name="layer-group" /> Manage environments</Link>
        </div>
        {isProduction(environment.name) && <div className="production-note"><Icon name="shield-halved" />
          <span><strong>Production environment.</strong> Changes require confirmation.</span>
        </div>}
        <dl className="release-summary" aria-label={`${environment.name} flag summary`}>
          <div><dt><span className="summary-dot summary-dot--on" />Open to all</dt><dd>{summary.on}</dd></div>
          <div><dt><span className="summary-dot summary-dot--targeted" />Targeted or rolling out</dt><dd>{summary.targeted}</dd></div>
          <div><dt><span className="summary-dot" />Disabled</dt><dd>{summary.off}</dd></div>
        </dl>
        <section className="panel flag-list-panel">
          <div className="list-toolbar">
            <div className="table-heading"><h2>{environment.name} flags</h2><span>{filteredFlags.length} shown</span></div>
            <div className="list-filters">
              <label className="search-control"><Icon name="magnifying-glass" />
                <Input type="search" aria-label="Search flags" placeholder="Search flags" value={query} onChange={(event) => setQuery(event.target.value)} />
              </label>
              <Select aria-label="Filter by status" value={status} onChange={(event) => setStatus(event.target.value)}>
                <option value="">All statuses</option><option value="enabled">Enabled</option><option value="disabled">Disabled</option>
              </Select>
            </div>
          </div>
          {filteredFlags.length ? <DataTable label="Feature flags" responsive columns={["Flag key", "Status", "Rollout", "Last changed"]}>
            {filteredFlags.map((flag) => <tr key={flag.id} role="row">
              <td role="cell"><Link className="flag-identity" to={`/flags/${flag.id}`}>
                <span className={`flag-row-icon ${flag.enabled ? "is-enabled" : ""}`}><Icon name="flag" /></span>
                <span><span className="flag-link flag-key">{flag.key}</span>
                  {flag.description && <small className="table-description">{flag.description}</small>}
                </span>
              </Link></td>
              <td role="cell"><FlagStatus enabled={flag.enabled} /></td>
              <td role="cell"><RolloutBar flag={flag} rules={rulesByFlag.get(flag.id) || []} /></td>
              <td role="cell" className="date-cell">{formatDate(flag.updated_at || flag.created_at)}</td>
            </tr>)}
          </DataTable> : <StateMessage title={query.trim() || status ? "No matching flags" : "No flags in this environment"}
            description={query.trim() || status ? "Try changing the search or status filter." : "Create a flag to control a feature release."}>
            {!query.trim() && !status && <Button icon="plus" onClick={() => setCreating(true)}>Create flag</Button>}
          </StateMessage>}
        </section>
      </>}
    {creating && environment && <FlagEditor environment={environment} onClose={() => setCreating(false)} onSaved={(flag) => {
      reload();
      void notify("Flag created", flag.key);
    }} />}
  </div>;
}
