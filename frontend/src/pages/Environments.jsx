import { useState } from "react";
import { Link } from "react-router-dom";
import api, { apiErrorMessage } from "../api";
import { Button, DataTable, EditorDialog, EnvironmentLabel, ErrorMessage, Field, Input, PageHeader, StateMessage, TextArea, isProduction } from "../components/ConsoleUI";
import { useConfirmation } from "../components/ConsoleLayout";
import { useWorkspace } from "../context/workspace";

export default function Environments() {
  const { environments, flags, error, reload } = useWorkspace();
  const [editor, setEditor] = useState(null);
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const confirm = useConfirmation();
  const editing = editor && editor !== "create" ? editor : null;
  const count = (id) => flags?.filter(({ environment_id }) => environment_id === id).length || 0;

  const save = async (values) => {
    const name = values.get("name").trim();
    if (isProduction(name) || (editing && isProduction(editing.name))) {
      const accepted = await confirm({ title: "Confirm production change", description: editing
        ? `Update environment ${editing.name} to ${name}?` : `Create production environment ${name}?`, label: "Confirm change" });
      if (!accepted) return false;
    }
    const data = { name, description: values.get("description").trim() };
    if (editing) await api.put(`/environments/${editing.id}`, data);
    else await api.post("/environments", data);
    reload();
  };

  const remove = async (environment) => {
    if (!await confirm({ title: "Delete environment?", description: `Remove ${environment.name} and its ${count(environment.id)} flags.`,
      label: "Delete environment", danger: true })) return;
    setActionError("");
    setBusy(true);
    try { await api.delete(`/environments/${environment.id}`); reload(); }
    catch (err) { setActionError(apiErrorMessage(err, "Unable to delete the environment.")); }
    finally { setBusy(false); }
  };

  return <div className="page-content">
    <PageHeader title="Environments" description="Separate release controls by deployment environment."
      actions={<Button variant="primary" icon="plus" onClick={() => setEditor("create")}>Create environment</Button>} />
    <ErrorMessage>{actionError}</ErrorMessage>
    {error ? <StateMessage error title="Could not load environments" description={error}><Button onClick={reload}>Retry</Button></StateMessage>
      : !environments ? <StateMessage title="Loading environments…" />
      : !environments.length ? <StateMessage title="No environments yet" description="Create an environment to start managing flags." />
      : <section className="panel"><DataTable label="Environments" columns={["Name", "Description", "Flags", "Actions"]}>
        {environments.map((environment) => <tr key={environment.id}>
          <td><Link to={`/flags?environment=${environment.id}`}><EnvironmentLabel name={environment.name} /></Link></td>
          <td>{environment.description || "—"}</td><td>{count(environment.id)}</td>
          <td><div className="row-actions">
            <Button variant="quiet" onClick={() => setEditor(environment)} disabled={busy}>Edit</Button>
            <Button variant="quiet-danger" onClick={() => remove(environment)} disabled={busy}>Delete</Button>
          </div></td>
        </tr>)}
      </DataTable></section>}
    {editor && <EditorDialog title={editing ? "Edit environment" : "Create environment"} onClose={() => setEditor(null)}
      onSave={save} submitLabel={editing ? "Save changes" : "Create environment"}>
      <Field label="Name"><Input name="name" required maxLength={50} pattern="[^:]+" defaultValue={editing?.name}
        placeholder="Staging" /></Field>
      <Field label="Description"><TextArea name="description" maxLength={255} defaultValue={editing?.description ?? ""} /></Field>
    </EditorDialog>}
  </div>;
}
