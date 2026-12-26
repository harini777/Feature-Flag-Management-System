import { useEffect, useState } from "react";
import api, { apiErrorMessage } from "../api";
import { Button, formatDate, isProduction } from "./ConsoleUI";

export default function FlagVersionHistory({ flagId, onRollback, environmentName }) {
  const [versions, setVersions] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [rollbackError, setRollbackError] = useState("");
  const [target, setTarget] = useState(null);
  const [saving, setSaving] = useState(false);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    api.get(`/flags/${flagId}/versions`, { signal: controller.signal })
      .then(({ data }) => setVersions(data))
      .catch((error) => {
        if (!controller.signal.aborted) {
          setLoadError(apiErrorMessage(error, "Unable to load version history."));
        }
      });
    return () => controller.abort();
  }, [flagId, refresh]);

  const confirmRollback = async () => {
    setSaving(true);
    setRollbackError("");
    try {
      const { data } = await api.post(`/flags/${flagId}/rollback/${target}`);
      onRollback(data);
      setTarget(null);
      setVersions(null);
      setRefresh((value) => value + 1);
    } catch (error) {
      setRollbackError(apiErrorMessage(error, "Unable to roll back this flag."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="panel version-panel">
      <div className="panel-heading"><h2>Version history</h2></div>
      <div className="version-body">
        {loadError && <p role="alert">{loadError}</p>}
        {!loadError && versions === null && <p role="status">Loading versions…</p>}
        {versions?.length === 0 && <p>No versions recorded.</p>}
        {versions?.length > 0 && (
          <ul className="flag-version-list">
            {versions.map((version) => (
              <li key={version.version_id}>
                <strong>Version {version.version}</strong>
                <p>{version.changed_by} · {formatDate(version.changed_at)}</p>
                {version.snapshot ? (
                  <Button disabled={saving || target !== null} onClick={() => setTarget(version.version)}>
                    Roll back to version {version.version}
                  </Button>
                ) : <p>Snapshot unavailable</p>}
              </li>
            ))}
          </ul>
        )}
        {target !== null && (
          <div className="flag-rollback-confirmation" role="group" aria-label="Confirm rollback">
            <p>Restore the flag and its targeting rules to version {target}{isProduction(environmentName) ? ` in ${environmentName}` : ""}?</p>
            {rollbackError && <p role="alert">{rollbackError}</p>}
            <Button variant="primary" disabled={saving} onClick={confirmRollback}>
              {saving ? "Restoring…" : "Confirm rollback"}
            </Button>
            <Button disabled={saving} onClick={() => {
              setTarget(null);
              setRollbackError("");
            }}>
              Cancel
            </Button>
          </div>
        )}
      </div>
    </section>
  );
}
