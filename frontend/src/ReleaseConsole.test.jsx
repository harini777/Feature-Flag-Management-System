import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import api, { clearSession } from "./api";
import App from "./App";

afterEach(() => {
  cleanup();
  clearSession();
  localStorage.removeItem("defaultEnvironment");
  window.history.replaceState({}, "", "/");
});

test("searches flags, tests a production flag, and requires confirmation before writes", async () => {
  const original = api.defaults.adapter;
  const flag = {
    id: 1, flag_id: 1, key: "priority_support", environment_id: 1,
    enabled: true, type: "boolean", default_value: "false", updated_at: "2026-12-27T08:00:00Z",
  };
  const sandboxFlag = { ...flag, id: 2, flag_id: 2, key: "sandbox_checkout", environment_id: 2 };
  const rule = { id: 1, flag_id: 1, attribute: "rollout_percentage", value: "25", operator: "=" };
  const requests = [];
  api.defaults.adapter = async (config) => {
    const params = config.data ? JSON.parse(config.data) : null;
    requests.push([config.method, config.url, params]);
    if (config.method === "put" && config.url === "/flags/1") Object.assign(flag, params);
    if (config.method === "post" && config.url === "/flags/1/rollback/1") flag.enabled = true;
    const data = {
      "/auth/me": { name: "Test Operator", email: "operator@example.com" },
      "/flags": [flag, sandboxFlag],
      "/environments": [{ id: 1, name: "Production" }, { id: 2, name: "Staging" }],
      "/targeting-rules": [rule],
      "/flags/1/versions": [{ version_id: 1, version: 1, snapshot: { enabled: true } }],
      "/flags/1/rollback/1": flag,
      "/notifications/preferences": { flag_changes: false },
      "/evaluate/test": { success: true, enabled: true, message: "Matched percentage rollout" },
    }[config.url];
    return { data, status: 200, statusText: "OK", config };
  };

  localStorage.setItem("token", "test-token");
  window.history.pushState({}, "", "/flags");
  try {
    render(<App />);
    const search = await screen.findByRole("searchbox", { name: "Search flags" });
    fireEvent.change(search, { target: { value: "unknown" } });
    expect(screen.getByText("No matching flags")).toBeInTheDocument();
    fireEvent.change(search, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Production" }));
    expect(screen.getByText("25% rollout")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "priority_support" }));

    fireEvent.change(await screen.findByLabelText("User ID"), { target: { value: "user-42" } });
    fireEvent.click(screen.getByRole("button", { name: "Run test" }));
    expect(await screen.findByText("Matched percentage rollout")).toBeInTheDocument();
    expect(requests).toContainEqual(["post", "/evaluate/test", {
      flag_key: "priority_support", environment_name: "Production", user_context: { user_id: "user-42" },
    }]);

    fireEvent.click(screen.getByRole("button", { name: "Disable" }));
    let dialog = screen.getByRole("dialog", { name: "Confirm production change" });
    expect(requests.filter(([method]) => method === "put")).toHaveLength(0);
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(requests.filter(([method]) => method === "put")).toHaveLength(0);

    fireEvent.click(screen.getByRole("button", { name: "Disable" }));
    dialog = screen.getByRole("dialog", { name: "Confirm production change" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm change" }));
    expect(await screen.findByRole("button", { name: "Enable" })).toBeInTheDocument();
    expect(requests).toContainEqual(["put", "/flags/1", { enabled: false }]);

    fireEvent.click(screen.getByRole("button", { name: "Run test" }));
    expect(await screen.findByText("Matched percentage rollout")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Roll back to version 1" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm rollback" }));
    expect(await screen.findByText("Run a test to see the decision and matching rule.")).toBeInTheDocument();
    expect(screen.queryByText("Matched percentage rollout")).not.toBeInTheDocument();
  } finally {
    api.defaults.adapter = original;
  }
});
