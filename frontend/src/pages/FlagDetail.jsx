import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api, { apiErrorMessage } from "../api";
import { Button, EnvironmentLabel, ErrorMessage, Icon, PageHeader, StateMessage, formatDate, isProduction } from "../components/ConsoleUI";
import { FlagEditor, FlagStatus, RolloutBar, RuleEditor, useProductionConfirmation } from "../components/FlagControls";
import { useConfirmation } from "../components/ConsoleLayout";
import FlagTester from "../components/FlagTester";
import FlagVersionHistory from "../components/FlagVersionHistory";
import RulesTable from "../components/RulesTable";
import { useFlagNotification, useWorkspace } from "../context/workspace";

export default function FlagDetail() {
  const { flagId } = useParams();
  return <FlagDetailContent key={flagId} flagId={Number(flagId)} />;
}

function FlagDetailContent({ flagId }) {
  const workspace = useWorkspace();
  const { flags, environments, rules, error, reload } = workspace;
  const [editor, setEditor] = useState(null);
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [testerRevision, setTesterRevision] = useState(0);
  const navigate = useNavigate();
  const confirm = useConfirmation();
  const confirmProduction = useProductionConfirmation();
  const notify = useFlagNotification();
  const flag = flags?.find(({ id }) => id === flagId);
  const environment = environments?.find(({ id }) => id === flag?.environment_id);
  const flagRules = rules?.filter(({ flag_id }) => flag_id === flagId) ?? [];
  const back = environment ? `/flags?environment=${environment.id}` : "/flags";

  const updated = (title) => {
    reload();
    setRevision((value) => value + 1);
    setTesterRevision((value) => value + 1);
    void notify(title, flag.key);
  };

  const perform = async (run, fallback) => {
    setActionError("");
    setBusy(true);
    try { await run(); } catch (err) { setActionError(apiErrorMessage(err, fallback)); }
    finally { setBusy(false); }
  };

  const toggle = async () => {
    const label = flag.enabled ? "Disable flag" : "Enable flag";
    if (!await confirmProduction(environment.name, `${label} ${flag.key}?`)) return;
    await perform(async () => {
      await api.put(`/flags/${flag.id}`, { enabled: !flag.enabled });
      updated(flag.enabled ? "Flag disabled" : "Flag enabled");
    }, "Unable to update the flag.");
  };

  const remove = async (rule) => {
    if (!await confirm({
      title: rule ? "Delete targeting rule?" : "Delete flag?",
      description: rule
        ? `Remove this rule from ${flag.key} in ${environment.name}.`
        : `Remove ${flag.key} and its rules and versions from ${environment.name}.`,
      label: rule ? "Delete rule" : "Delete flag", danger: true,
    })) return;
    await perform(async () => {
      await api.delete(rule ? `/targeting-rules/${rule.id}` : `/flags/${flag.id}`);
      if (rule) updated("Targeting rule deleted");
      else { void notify("Flag deleted", flag.key); navigate(back); }
    }, "Unable to delete.");
  };

  if (!flag || !environment) return <div className="page-content">
    <PageHeader title="Flag details" breadcrumb={<Link to="/flags">Feature flags</Link>} />
    <StateMessage error={Boolean(error)} title={error ? "Could not load flag" : flags ? "Flag not found" : "Loading flag…"}
      description={error}>{error && <Button onClick={reload}>Retry</Button>}</StateMessage>
  </div>;

  return <div className="page-content flag-detail">
    <PageHeader title={<span className="flag-key">{flag.key}</span>} description={flag.description}
      breadcrumb={<><Link to={back}>Feature flags</Link><span aria-hidden="true">/</span><EnvironmentLabel name={environment.name} /></>}
      actions={<>
        <Button onClick={toggle} disabled={busy} icon="power-off">{flag.enabled ? "Disable" : "Enable"}</Button>
        <Button variant="primary" icon="pen" onClick={() => setEditor("flag")} disabled={busy}>Edit flag</Button>
      </>} />
    {isProduction(environment.name) && <div className="production-note"><Icon name="shield-halved" />
      <span><strong>Production environment.</strong> Changes require confirmation.</span>
    </div>}
    <ErrorMessage>{actionError || error}</ErrorMessage>
    <div className="detail-grid">
      <section className="panel flag-summary">
        <div className="panel-heading"><div><h2>Rollout</h2><p>How this flag is delivered in {environment.name}.</p></div>
          <FlagStatus enabled={flag.enabled} /></div>
        <div className="summary-body">
          <RolloutBar flag={flag} rules={flagRules} large />
          <dl><div><dt>Type</dt><dd>{flag.type}</dd></div>
            <div><dt>Default value</dt><dd>{flag.default_value ?? "—"}</dd></div>
            <div><dt>Owner</dt><dd>{flag.owner_team || "—"}</dd></div>
            <div><dt>Last changed</dt><dd>{formatDate(flag.updated_at || flag.created_at)}</dd></div></dl>
        </div>
      </section>
      <FlagTester key={testerRevision} flag={flag} environment={environment} />
    </div>
    <section className="panel detail-section">
      <div className="panel-heading"><div><h2>Targeting rules</h2><p>Matching users can qualify before the percentage rollout.</p></div>
        <Button icon="plus" onClick={() => setEditor("rule")} disabled={busy}>Add rule</Button></div>
      {flagRules.length > 0 ? <RulesTable rules={flagRules} onEdit={setEditor} onDelete={remove} busy={busy} />
        : <StateMessage title="No targeting rules" description={flag.enabled ? "This flag is enabled for all requests." : "Add a rule to target a specific audience when enabled."} />}
    </section>
    <FlagVersionHistory key={revision} flagId={flag.id} environmentName={environment.name}
      onRollback={() => {
        setTesterRevision((value) => value + 1);
        reload();
        void notify("Flag rolled back", flag.key);
      }} />
    <div className="detail-footer"><Button variant="quiet-danger" icon="trash" onClick={() => remove()} disabled={busy}>Delete flag</Button></div>

    {editor === "flag" && <FlagEditor flag={flag} environment={environment} onClose={() => setEditor(null)}
      onSaved={() => updated("Flag updated")} />}
    {editor && editor !== "flag" && <RuleEditor flag={flag} environment={environment}
      rule={typeof editor === "object" ? editor : undefined} onClose={() => setEditor(null)}
      hasRollout={flagRules.some((rule) => rule.attribute === "rollout_percentage")}
      onSaved={() => updated("Targeting rules updated")} />}
  </div>;
}
