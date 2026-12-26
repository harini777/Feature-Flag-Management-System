import { useState } from "react";
import api from "../api";
import { EditorDialog, Field, Input, Select, TextArea, isProduction } from "./ConsoleUI";
import { useConfirmation } from "./ConsoleLayout";

export function rolloutSummary(flag, rules) {
  if (!flag.enabled) return { label: "Off", kind: "off", percentage: 0 };
  const rollout = rules.find((rule) => rule.attribute === "rollout_percentage");
  if (rollout) {
    const raw = String(rollout.value).trim();
    const value = /^[+-]?\d+$/.test(raw) ? Number(raw) : NaN;
    const percentage = value >= 0 && value <= 100 ? value : 0;
    return {
      label: percentage === 100 ? "On · 100%" : `${percentage}% rollout`,
      kind: percentage === 100 ? "on" : "partial",
      percentage,
    };
  }
  if (rules.length) return { label: "Targeted", kind: "targeted", percentage: null };
  return { label: "On", kind: "on", percentage: 100 };
}

export function RolloutBar({ flag, rules, large = false }) {
  const { label, kind, percentage } = rolloutSummary(flag, rules);
  return <div className={`rollout rollout--${kind} ${large ? "rollout--large" : ""}`}>
    <div className="rollout-segments" aria-hidden="true">
      {Array.from({ length: 20 }, (_, index) =>
        <span key={index} style={{ "--fill": percentage === null
          ? (index % 2 === 0 ? "100%" : "0%")
          : `${Math.min(100, Math.max(0, (percentage - index * 5) * 20))}%` }} />
      )}
    </div>
    <span className="rollout-label">{label}</span>
  </div>;
}

export function FlagStatus({ enabled }) {
  return <span className={`status-label ${enabled ? "status-on" : "status-off"}`}>
    <span aria-hidden="true" />{enabled ? "Enabled" : "Disabled"}
  </span>;
}

export function useProductionConfirmation() {
  const confirm = useConfirmation();
  return async (environmentName, description) => {
    if (!isProduction(environmentName)) return true;
    return confirm({ title: "Confirm production change", description: `${environmentName} · ${description}`, label: "Confirm change" });
  };
}

export function FlagEditor({ flag, environment, onClose, onSaved }) {
  const confirmProduction = useProductionConfirmation();
  const save = async (values) => {
    const key = values.get("key").trim();
    if (!await confirmProduction(environment.name, `${flag ? "Update" : "Create"} flag ${key}?`)) return false;
    const payload = {
      key, type: values.get("type"), enabled: values.has("enabled"),
      default_value: values.get("default_value") || null,
      owner_team: values.get("owner_team").trim() || null,
      description: values.get("description").trim() || null,
    };
    const response = flag ? await api.put(`/flags/${flag.id}`, payload)
      : await api.post("/flags", { ...payload, environment_id: environment.id });
    onSaved(response.data);
  };
  return <EditorDialog title={flag ? "Edit flag" : "Create flag"} description={environment.name}
    onClose={onClose} onSave={save} submitLabel={flag ? "Save changes" : "Create flag"}>
    <Field label="Flag key"><Input name="key" className="flag-key" required maxLength={100}
      pattern="[^:]+" defaultValue={flag?.key} placeholder="new_checkout" /></Field>
    <div className="form-grid">
      <Field label="Type"><Select name="type" defaultValue={flag?.type || "boolean"}>
        <option value="boolean">Boolean</option><option value="percentage">Percentage</option>
        {flag && !["boolean", "percentage"].includes(flag.type) && <option value={flag.type}>{flag.type}</option>}
      </Select></Field>
      <Field label="Default value"><Input name="default_value" maxLength={255} defaultValue={flag ? flag.default_value ?? "" : "false"} /></Field>
    </div>
    <Field label="Owner team"><Input name="owner_team" maxLength={100} defaultValue={flag?.owner_team ?? ""} /></Field>
    <Field label="Description"><TextArea name="description" defaultValue={flag?.description || ""} /></Field>
    <label className="check-field"><input type="checkbox" name="enabled" defaultChecked={flag?.enabled ?? false} /> Flag enabled</label>
  </EditorDialog>;
}

const operatorOptions = [
  ["=", "Equals"], ["!=", "Does not equal"], ["contains", "Contains"],
  ["starts_with", "Starts with"], ["ends_with", "Ends with"], ["in", "Is in"], ["not_in", "Is not in"],
];
const presets = ["user_id", "group_name", "rollout_percentage"];

export function RuleEditor({ flag, environment, rule, hasRollout, onClose, onSaved }) {
  const original = rule?.attribute || "user_id";
  const [kind, setKind] = useState(presets.includes(original) ? original : "custom");
  const confirmProduction = useProductionConfirmation();
  const save = async (values) => {
    if (!await confirmProduction(environment.name, `${rule ? "Edit" : "Add"} a targeting rule for ${flag.key}?`)) return false;
    const payload = {
      attribute: kind === "custom" ? values.get("attribute").trim() : kind,
      operator: kind === "rollout_percentage" ? "=" : values.get("operator"),
      value: values.get("value"),
    };
    if (rule) await api.put(`/targeting-rules/${rule.id}`, payload);
    else await api.post("/targeting-rules", { ...payload, flag_id: flag.id });
    onSaved();
  };
  return <EditorDialog title={rule ? "Edit targeting rule" : "Add targeting rule"}
    description={`${flag.key} · ${environment.name}`} onClose={onClose} onSave={save}
    submitLabel={rule ? "Save changes" : "Add rule"}>
    <Field label="Rule type"><Select value={kind} onChange={(event) => setKind(event.target.value)}>
      <option value="user_id">User ID</option><option value="group_name">Group</option>
      <option value="custom">Custom attribute</option>
      <option value="rollout_percentage" disabled={hasRollout && original !== "rollout_percentage"}>Percentage rollout</option>
    </Select></Field>
    {kind === "custom" && <Field label="Attribute name"><Input name="attribute" required maxLength={100}
      placeholder="country" defaultValue={original === "custom" || !presets.includes(original) ? original : ""} /></Field>}
    {kind !== "rollout_percentage" && <Field label="Operator"><Select name="operator" defaultValue={
      ["=", "==", "equals"].includes(rule?.operator) ? "=" : rule?.operator === "not_equals" ? "!=" : rule?.operator || "="
    }>
      {operatorOptions.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
    </Select></Field>}
    <Field label={kind === "rollout_percentage" ? "Rollout percentage" : "Value"}>
      <Input key={kind} name="value" required type={kind === "rollout_percentage" ? "number" : "text"}
        min={0} max={100} maxLength={255} defaultValue={rule && (kind === original || (!presets.includes(original) && kind === "custom")) ? rule.value : ""} />
    </Field>
  </EditorDialog>;
}

export function ruleName(rule) {
  return ({
    rollout_percentage: "Percentage rollout", user_id: "User ID", group_name: "Group",
  })[rule.attribute] || rule.attribute;
}

export function ruleCondition(rule) {
  return rule.attribute === "rollout_percentage" ? `${rule.value}%` :
    `${operatorOptions.find(([value]) => value === rule.operator)?.[1] || rule.operator} ${rule.value}`;
}
