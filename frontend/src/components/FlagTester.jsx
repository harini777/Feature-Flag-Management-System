import { useRef, useState } from "react";
import api, { apiErrorMessage } from "../api";
import { Button, ErrorMessage, Field, Icon, Input } from "./ConsoleUI";

export default function FlagTester({ flag, environment }) {
  const [userId, setUserId] = useState("");
  const [groups, setGroups] = useState("");
  const [attributes, setAttributes] = useState([]);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const nextId = useRef(1);

  async function test(event) {
    event.preventDefault();
    setError("");
    if (attributes.some(({ key }) => ["user_id", "groups"].includes(key.trim()))) {
      setError("Use the dedicated fields for user ID and groups.");
      return;
    }
    const context = Object.fromEntries(attributes.filter(({ key }) => key.trim())
      .map(({ key, value }) => [key.trim(), value]));
    if (userId.trim()) context.user_id = userId.trim();
    if (groups.trim()) context.groups = groups.split(",").map((group) => group.trim()).filter(Boolean);
    setBusy(true);
    setResult(null);
    try {
      const { data } = await api.post("/evaluate/test", {
        flag_key: flag.key, environment_name: environment.name, user_context: context,
      });
      if (data.success) setResult(data);
      else setError(data.message || "Unable to evaluate this flag.");
    } catch (err) {
      setError(apiErrorMessage(err, "Unable to evaluate this flag."));
    } finally {
      setBusy(false);
    }
  }

  function updateAttribute(id, field, value) {
    setAttributes((items) => items.map((item) => item.id === id ? { ...item, [field]: value } : item));
  }

  return <section className="tester">
    <div className="panel-heading tester-heading">
      <div><h2>Who sees this?</h2>
        <p>Check a sample user. Tests leave analytics unchanged.</p>
      </div>
    </div>
    <div className="tester-body">
      <form className="tester-form form-stack" onSubmit={test}>
        <Field label="User ID"><Input value={userId} onChange={(event) => setUserId(event.target.value)} placeholder="customer-42" /></Field>
        <Field label="Groups"><Input value={groups} onChange={(event) => setGroups(event.target.value)} placeholder="beta, vip" /></Field>
        {attributes.map((item, index) => <div className="attribute-fields" key={item.id}>
          <Field label="Attribute"><Input required aria-label={`Attribute ${index + 1} name`} value={item.key}
            onChange={(event) => updateAttribute(item.id, "key", event.target.value)} placeholder="country" /></Field>
          <Field label="Value"><Input aria-label={`Attribute ${index + 1} value`} value={item.value}
            onChange={(event) => updateAttribute(item.id, "value", event.target.value)} placeholder="India" /></Field>
          <Button className="attribute-remove" variant="quiet" icon="xmark" aria-label={`Remove attribute ${index + 1}`}
            onClick={() => setAttributes((items) => items.filter(({ id }) => item.id !== id))} />
        </div>)}
        <Button className="add-attribute" variant="quiet" icon="plus"
          onClick={() => { const id = nextId.current++; setAttributes((items) => [...items, { id, key: "", value: "" }]); }}>Add attribute</Button>
        <ErrorMessage>{error}</ErrorMessage>
        <Button type="submit" icon="play" variant="primary" disabled={busy}>{busy ? "Evaluating…" : "Run test"}</Button>
      </form>
      <div className="tester-result" aria-live="polite">
        <div className="tester-result-label">Evaluation result</div>
        {result ? <>
          <div className={`result-visual ${result.enabled ? "result-on" : "result-off"}`}>
            <span className="result-glyph"><Icon name={result.enabled ? "check" : "minus"} /></span>
            <strong>{result.enabled ? "On" : "Off"}</strong>
          </div>
          <p>{result.message}</p>
        </> : <p className="tester-result-empty">{busy ? "Evaluating the sample user…" : "Run a test to see the decision and matching rule."}</p>}
      </div>
    </div>
  </section>;
}
