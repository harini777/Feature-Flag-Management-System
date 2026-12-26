import { Link } from "react-router-dom";
import { Button, DataTable, EnvironmentLabel } from "./ConsoleUI";
import { ruleCondition, ruleName } from "./FlagControls";

export default function RulesTable({ rules, flagMap, environmentMap, onEdit, onDelete, busy = false }) {
  const columns = flagMap ? ["Rule", "Condition", "Flag", "Actions"] : ["Rule", "Condition", "Actions"];
  return <DataTable columns={columns} label="Targeting rules">
    {rules.map((rule) => {
      const flag = flagMap?.get(rule.flag_id);
      const environment = environmentMap?.get(flag?.environment_id);
      return <tr key={rule.id}>
        <td><strong>{ruleName(rule)}</strong></td>
        <td className="rule-condition">{ruleCondition(rule)}</td>
        {flagMap && <td>{flag && <Link className="flag-link flag-key" to={`/flags/${flag.id}`}>{flag.key}</Link>}
          {environment && <div className="table-description"><EnvironmentLabel name={environment.name} /></div>}</td>}
        <td><div className="row-actions">
          <Button variant="quiet" disabled={busy} onClick={() => onEdit(rule)}>Edit</Button>
          <Button variant="quiet-danger" disabled={busy} onClick={() => onDelete(rule)}>Delete</Button>
        </div></td>
      </tr>;
    })}
  </DataTable>;
}
