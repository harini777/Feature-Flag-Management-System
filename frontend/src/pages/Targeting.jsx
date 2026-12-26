import { useState } from "react";
import api, { apiErrorMessage } from "../api";
import { Button, EditorDialog, ErrorMessage, Field, PageHeader, Select, StateMessage } from "../components/ConsoleUI";
import { RuleEditor } from "../components/FlagControls";
import { useConfirmation } from "../components/ConsoleLayout";
import RulesTable from "../components/RulesTable";
import { useWorkspace } from "../context/workspace";

export default function Targeting() {
  const { flags, environments, rules, error, reload } = useWorkspace();
  const [filter, setFilter] = useState("");
  const [editor, setEditor] = useState(null);
  const [choosingFlag, setChoosingFlag] = useState(false);
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const confirm = useConfirmation();
  const flagMap = new Map((flags || []).map((flag) => [flag.id, flag]));
  const environmentMap = new Map((environments || []).map((environment) => [environment.id, environment]));
  const activeFlag = flagMap.get(editor?.flagId);
  const activeEnvironment = environmentMap.get(activeFlag?.environment_id);
  const visibleRules = rules?.filter((rule) => !filter || String(rule.flag_id) === filter);
  const flagLabel = (flag) => `${flag.key} · ${environmentMap.get(flag.environment_id)?.name || "Unknown environment"}`;

  const remove = async (rule) => {
    const flag = flagMap.get(rule.flag_id);
    const environment = environmentMap.get(flag.environment_id);
    if (!await confirm({ title: "Delete targeting rule?", description: `Remove this rule from ${flag.key} in ${environment.name}.`,
      label: "Delete rule", danger: true })) return;
    setActionError("");
    setBusy(true);
    try { await api.delete(`/targeting-rules/${rule.id}`); reload(); }
    catch (err) { setActionError(apiErrorMessage(err, "Unable to delete the rule.")); }
    finally { setBusy(false); }
  };

  return <div className="page-content">
    <PageHeader title="Targeting" description="Review the rules that decide who can see each flag."
      actions={flags?.length > 0 && <Button variant="primary" icon="plus" onClick={() => {
        if (filter) setEditor({ flagId: Number(filter) });
        else setChoosingFlag(true);
      }}>Add rule</Button>} />
    <ErrorMessage>{actionError}</ErrorMessage>
    {error ? <StateMessage error title="Could not load targeting rules" description={error}><Button onClick={reload}>Retry</Button></StateMessage>
      : !rules ? <StateMessage title="Loading targeting rules…" />
      : <section className="panel">
        <div className="list-toolbar"><h2>Targeting rules</h2>
          <Field label="Filter by flag"><Select value={filter} onChange={(event) => setFilter(event.target.value)}>
            <option value="">All flags</option>
            {flags.map((flag) => <option key={flag.id} value={flag.id}>{flagLabel(flag)}</option>)}
          </Select></Field>
        </div>
        {visibleRules.length ? <RulesTable rules={visibleRules} flagMap={flagMap} environmentMap={environmentMap}
          onEdit={(rule) => setEditor({ rule, flagId: rule.flag_id })} onDelete={remove} busy={busy} />
          : <StateMessage title="No targeting rules" description="Add a rule to a flag to define its audience." />}
      </section>}
    {choosingFlag && <EditorDialog title="Choose a flag" submitLabel="Continue" onClose={() => setChoosingFlag(false)}
      onSave={(values) => setEditor({ flagId: Number(values.get("flag")) })}>
      <Field label="Flag"><Select name="flag" required defaultValue=""><option value="" disabled>Select a flag</option>
        {flags.map((flag) => <option key={flag.id} value={flag.id}>{flagLabel(flag)}</option>)}</Select></Field>
    </EditorDialog>}
    {activeFlag && activeEnvironment && <RuleEditor flag={activeFlag} environment={activeEnvironment}
      rule={editor.rule} hasRollout={rules.some((rule) => rule.flag_id === activeFlag.id && rule.attribute === "rollout_percentage")}
      onSaved={reload} onClose={() => setEditor(null)} />}
  </div>;
}
