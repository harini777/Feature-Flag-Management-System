import { useState } from "react";
import { Button, DataTable, EnvironmentLabel, Field, PageHeader, Select, StateMessage } from "../components/ConsoleUI";
import { useResource } from "../context/workspace";

const hourLabel = (hour) => `${String(hour).padStart(2, "0")}:00`;
const pairKey = (item) => JSON.stringify([item.environment_name, item.flag_key]);
const formatNumber = new Intl.NumberFormat();

export default function EvaluationAnalytics() {
  const { data, error, reload } = useResource("/evaluation-analytics");
  const [selected, setSelected] = useState("");
  const options = new Map(data?.map((item) => [pairKey(item), item]));
  const records = (data || []).filter((item) => !selected || selected === pairKey(item))
    .sort((left, right) => left.evaluation_hour - right.evaluation_hour
      || left.environment_name.localeCompare(right.environment_name));
  const counts = Array.from({ length: 24 }, () => 0);
  for (const record of records) counts[record.evaluation_hour] += record.evaluation_count;
  const total = counts.reduce((sum, count) => sum + count, 0);
  const max = Math.max(1, ...counts);
  const flags = new Set(records.map(pairKey)).size;

  return <div className="page-content">
    <PageHeader title="Evaluation analytics" description="Track today’s evaluation volume by flag and environment." />
    {error ? <StateMessage error title="Could not load analytics" description={error}><Button onClick={reload}>Retry</Button></StateMessage>
      : !data ? <StateMessage title="Loading analytics…" />
      : <section className="panel analytics-panel">
        <div className="panel-heading"><div><h2>Hourly activity</h2><p>Today · UTC</p></div>
          {options.size > 0 && <Field label="Flag and environment"><Select value={selected} onChange={(event) => setSelected(event.target.value)}>
            <option value="">All flags</option>
            {[...options].map(([key, item]) => <option key={key} value={key}>{item.flag_key} · {item.environment_name}</option>)}
          </Select></Field>}
        </div>
        {records.length ? <>
          <div className="analytics-summary">
            <div><strong>{formatNumber.format(total)}</strong><span>Evaluations</span></div>
            <div><strong>{formatNumber.format(flags)}</strong><span>Flags evaluated</span></div>
          </div>
          <div className="chart-area" role="img" aria-label={`Hourly evaluation totals in UTC. Peak ${max}. Exact counts follow in the table.`}>
            <div className="chart-bars" aria-hidden="true">
              {counts.map((count, hour) => <div key={hour} title={`${hourLabel(hour)} UTC · ${formatNumber.format(count)} evaluations`}>
                <span style={{ "--bar-height": `${count / max * 100}%` }} />
              </div>)}
            </div>
            <div className="chart-labels" aria-hidden="true"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>23:00</span></div>
          </div>
          <DataTable label="Hourly evaluation records" columns={["Hour (UTC)", "Flag key", "Environment", "Evaluations"]}>
            {records.map((record) => <tr key={JSON.stringify([pairKey(record), record.evaluation_date, record.evaluation_hour])}>
              <td>{hourLabel(record.evaluation_hour)}</td><td className="flag-key">{record.flag_key}</td>
              <td><EnvironmentLabel name={record.environment_name} /></td>
              <td>{formatNumber.format(record.evaluation_count)}</td>
            </tr>)}
          </DataTable>
        </> : <StateMessage title="No evaluations yet" description="Evaluation activity appears here after applications request a flag." />}
      </section>}
  </div>;
}
