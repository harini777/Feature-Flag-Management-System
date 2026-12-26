import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { apiErrorMessage, clearSession } from "../api";
import { Button, EditorDialog, ErrorMessage, Field, Input, PageHeader, Select, ThemeSelect } from "../components/ConsoleUI";
import { findDefaultEnvironment, saveDefaultEnvironment, useResource } from "../context/workspace";

export default function Settings() {
  const navigate = useNavigate();
  const user = JSON.parse(localStorage.getItem("user") || "{}") || {};
  const environments = useResource("/environments");
  const [selectedEnvironment, setSelectedEnvironment] = useState(null);
  const defaultEnvironment = selectedEnvironment ?? findDefaultEnvironment(environments.data)?.id ?? "";
  const [notifications, setNotifications] = useState(null);
  const [notificationError, setNotificationError] = useState("");
  const [savingPreference, setSavingPreference] = useState(false);
  const [changingPassword, setChangingPassword] = useState(false);
  const [message, setMessage] = useState("");
  const [showPasswords, setShowPasswords] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api.get("/notifications/preferences", { signal: controller.signal })
      .then(({ data }) => setNotifications(data.flag_changes))
      .catch((error) => {
        if (!controller.signal.aborted) setNotificationError(apiErrorMessage(error, "Unable to load notifications."));
      });
    return () => controller.abort();
  }, []);

  const updateNotifications = async () => {
    setSavingPreference(true);
    setNotificationError("");
    try {
      const { data } = await api.put("/notifications/preferences", { flag_changes: !notifications });
      setNotifications(data.flag_changes);
    } catch (err) { setNotificationError(apiErrorMessage(err, "Unable to save notification preferences.")); }
    finally { setSavingPreference(false); }
  };

  const changePassword = async (values) => {
    const replacement = values.get("newPassword");
    if (replacement !== values.get("confirmation")) throw new Error("Passwords do not match.");
    const { data } = await api.put("/auth/change-password", {
      current_password: values.get("currentPassword"), new_password: replacement,
    });
    localStorage.setItem("token", data.access_token);
    setMessage("Password changed.");
  };

  const signOut = async () => {
    setSigningOut(true);
    setSignOutError("");
    try {
      await api.post("/auth/logout");
      clearSession();
      navigate("/login", { replace: true });
    } catch (err) {
      if (err.response?.status === 401) {
        clearSession();
        navigate("/login", { replace: true });
      } else {
        setSignOutError(apiErrorMessage(err, "Could not sign out. Try again."));
      }
    } finally {
      setSigningOut(false);
    }
  };

  return <div className="page-content settings-content">
    <PageHeader title="Settings" description="Manage your account and workspace preferences." />
    <section className="panel"><div className="panel-heading"><h2>Account</h2></div>
      <div className="settings-rows">
        <div><span>Name</span><strong>{user.name || "—"}</strong></div>
        <div><span>Email</span><strong>{user.email || "—"}</strong></div>
      </div>
    </section>
    <section className="panel"><div className="panel-heading"><h2>Workspace preferences</h2></div>
      <div className="settings-fields form-grid">
        <Field label="Appearance"><ThemeSelect /></Field>
        <Field label="Default environment"><Select value={defaultEnvironment} disabled={!environments.data} onChange={(event) => {
          setSelectedEnvironment(event.target.value);
          saveDefaultEnvironment(event.target.value);
        }}>
          <option value="">Workspace default</option>
          {environments.data?.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
        </Select></Field>
        <ErrorMessage>{environments.error}</ErrorMessage>
      </div>
    </section>
    <section className="panel"><div className="panel-heading"><h2>Notifications</h2></div>
      <div className="settings-rows">
        <div><span>Flag changes</span><Button aria-pressed={notifications === true}
          aria-label={notifications ? "Disable flag change notifications" : "Enable flag change notifications"}
          onClick={updateNotifications} disabled={notifications === null || savingPreference}>
          {notifications === null ? "Loading…" : notifications ? "On" : "Off"}
        </Button></div>
        <ErrorMessage>{notificationError}</ErrorMessage>
      </div>
    </section>
    <section className="panel"><div className="panel-heading"><h2>Security</h2></div>
      <div className="settings-rows">
        <div><span>Password</span><Button onClick={() => { setMessage(""); setShowPasswords(false); setChangingPassword(true); }}>Change password</Button></div>
        {message && <p className="success-message" role="status">{message}</p>}
        <div><span>Current session</span><Button variant="quiet-danger" onClick={signOut} disabled={signingOut}>
          {signingOut ? "Signing out…" : "Sign out"}
        </Button></div>
        <ErrorMessage>{signOutError}</ErrorMessage>
      </div>
    </section>
    {changingPassword && <EditorDialog title="Change password" onClose={() => setChangingPassword(false)}
      onSave={changePassword} submitLabel="Change password">
      {[
        ["Current password", "currentPassword"], ["New password", "newPassword"], ["Confirm new password", "confirmation"],
      ].map(([label, name]) => <Field key={name} label={label}><Input name={name} type={showPasswords ? "text" : "password"}
        required minLength={name === "currentPassword" ? undefined : 8} maxLength={256}
        autoComplete={name === "currentPassword" ? "current-password" : "new-password"} /></Field>)}
      <label className="check-field"><input type="checkbox" checked={showPasswords}
        onChange={(event) => setShowPasswords(event.target.checked)} /> Show passwords</label>
    </EditorDialog>}
  </div>;
}
