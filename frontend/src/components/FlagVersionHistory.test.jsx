import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import api from "../api";
import FlagVersionHistory from "./FlagVersionHistory";

jest.mock("../api");

test("requires confirmation and refreshes history after rollback", async () => {
  const version = {
    version_id: 1, version: 1, changed_by: "admin@example.com",
    changed_at: "2026-12-27T09:00:00Z", snapshot: { enabled: true },
  };
  api.get.mockResolvedValueOnce({ data: [version] })
    .mockResolvedValueOnce({ data: [{ ...version, version_id: 2, version: 2 }, version] });
  api.post.mockResolvedValue({ data: { flag_id: 3, enabled: true } });
  const onRollback = jest.fn();

  render(<FlagVersionHistory flagId={3} onRollback={onRollback} />);
  fireEvent.click(await screen.findByRole("button", { name: "Roll back to version 1" }));
  expect(api.post).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(api.post).not.toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Roll back to version 1" }));
  fireEvent.click(screen.getByRole("button", { name: "Confirm rollback" }));
  await waitFor(() => expect(onRollback).toHaveBeenCalledWith({ flag_id: 3, enabled: true }));
  expect(api.post).toHaveBeenCalledWith("/flags/3/rollback/1");
  expect(await screen.findByText("Version 2")).toBeInTheDocument();
});
