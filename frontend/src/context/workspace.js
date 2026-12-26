import { useEffect, useState } from "react";
import api, { apiErrorMessage } from "../api";
import { useNotification } from "./NotificationContext";

const defaultEnvironmentKey = "defaultEnvironment";

export function findDefaultEnvironment(environments) {
  const saved = localStorage.getItem(defaultEnvironmentKey);
  if (!saved) return undefined;
  if (saved.startsWith("id:")) {
    return environments?.find(({ id }) => String(id) === saved.slice(3));
  }
  return environments?.find(({ name }) => name === saved);
}

export function saveDefaultEnvironment(id) {
  if (id) localStorage.setItem(defaultEnvironmentKey, `id:${id}`);
  else localStorage.removeItem(defaultEnvironmentKey);
}

export function useResource(path) {
  const [state, setState] = useState({ data: null, error: "" });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    api.get(path, { signal: controller.signal })
      .then(({ data }) => setState({ data: Array.isArray(data) ? data : [], error: "" }))
      .catch((error) => {
        if (!controller.signal.aborted) {
          setState({ data: null, error: apiErrorMessage(error, "Unable to load this page.") });
        }
      });
    return () => controller.abort();
  }, [path, revision]);
  return { ...state, reload: () => { setState({ data: null, error: "" }); setRevision((value) => value + 1); } };
}

const endpoints = ["/flags", "/environments", "/targeting-rules"];
export function useWorkspace() {
  const [state, setState] = useState({ flags: null, environments: null, rules: null, error: "" });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    Promise.all(endpoints.map((path) => api.get(path, { signal: controller.signal })))
      .then(([flags, environments, rules]) => setState({
        flags: flags.data, environments: environments.data, rules: rules.data, error: "",
      }))
      .catch((error) => {
        if (!controller.signal.aborted) {
          setState((previous) => ({ ...previous, error: apiErrorMessage(error, "Unable to load workspace data.") }));
        }
      });
    return () => controller.abort();
  }, [revision]);
  return {
    ...state,
    reload: () => { setState((previous) => ({ ...previous, error: "" })); setRevision((value) => value + 1); },
  };
}

export function useFlagNotification() {
  const { addNotification } = useNotification();
  return async (title, message) => {
    try {
      const { data } = await api.get("/notifications/preferences");
      if (data.flag_changes) addNotification({ title, message, type: "success" });
    } catch {
      // A preference lookup cannot undo a completed flag change.
    }
  };
}
