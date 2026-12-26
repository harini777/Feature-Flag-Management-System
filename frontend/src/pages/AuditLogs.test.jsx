import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import api from "../api";
import AuditLogs from "./AuditLogs";

jest.mock("../api");

test("filters the audit log to targeting rule deletions", async () => {
  api.get.mockResolvedValue({
    data: [
      { audit_id: 1, action: "TARGETING_RULE_DELETE", actor: "system" },
      { audit_id: 2, action: "TARGETING_RULE_UPDATE", actor: "system" },
    ],
  });

  render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AuditLogs />
    </MemoryRouter>
  );

  await screen.findByRole("option", { name: "Targeting rule deleted" });
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "TARGETING_RULE_DELETE" } });
  expect(screen.getByRole("cell", { name: "Targeting rule deleted" })).toBeInTheDocument();
  expect(screen.queryByRole("cell", { name: "Targeting rule updated" })).not.toBeInTheDocument();
});
