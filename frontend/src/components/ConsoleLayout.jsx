import { createContext, useContext, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Brand, Button, Dialog, Icon, ThemePicker, formatDate } from "./ConsoleUI";
import { useNotification } from "../context/NotificationContext";

const ConfirmationContext = createContext(null);
export const useConfirmation = () => useContext(ConfirmationContext);

const navigation = [
  { label: "Release", links: [
    ["/flags", "Flags", "sliders"],
    ["/environments", "Environments", "layer-group"],
    ["/targeting", "Targeting", "bullseye"],
  ] },
  { label: "Workspace", links: [
    ["/evaluation-analytics", "Analytics", "chart-simple"],
    ["/audit-logs", "Audit log", "clock-rotate-left"],
    ["/settings", "Settings", "gear"],
  ] },
];

export default function ConsoleLayout() {
  const [confirmation, setConfirmation] = useState(null);
  const [menuPath, setMenuPath] = useState(null);
  const [showNotifications, setShowNotifications] = useState(false);
  const { notificationHistory, clearHistory } = useNotification();
  const location = useLocation();
  const menuOpen = menuPath === location.key;
  const pending = useRef(null);
  const storedUser = JSON.parse(localStorage.getItem("user") || "{}") || {};
  const section = navigation.find(({ links }) =>
    links.some(([path]) => location.pathname === path || location.pathname.startsWith(`${path}/`)));
  const active = section?.links.find(([path]) =>
    location.pathname === path || location.pathname.startsWith(`${path}/`));

  function confirm(options) {
    return new Promise((resolve) => {
      pending.current = resolve;
      setConfirmation(options);
    });
  }

  function finish(result) {
    const resolve = pending.current;
    pending.current = null;
    setConfirmation(null);
    resolve?.(result);
  }

  return <ConfirmationContext.Provider value={confirm}>
    <div className="console-shell">
      <a className="skip-link" href="#workspace-main">Skip to content</a>
      <aside className="console-sidebar">
        <div className="sidebar-heading">
          <Brand to="/flags" />
          <Button className="mobile-menu" variant="quiet" icon={menuOpen ? "xmark" : "bars"}
            aria-label={menuOpen ? "Close navigation" : "Open navigation"} aria-expanded={menuOpen}
            aria-controls="workspace-navigation" onClick={() => setMenuPath(menuOpen ? null : location.key)} />
        </div>
        <nav id="workspace-navigation" className={`console-nav ${menuOpen ? "is-open" : ""}`} aria-label="Workspace">
          {navigation.map(({ label, links }) => <div key={label} className="nav-group">
            <div className="nav-label">{label}</div>
            {links.map(([to, name, icon]) => <NavLink key={to} to={to} onClick={() => setMenuPath(null)}>
              <Icon name={icon} />{name}
            </NavLink>)}
          </div>)}
        </nav>
        <div className="sidebar-footer">
          <NavLink to="/settings" className="account-link" aria-label="Account settings">
            <span className="account-avatar" aria-hidden="true">{storedUser.name?.charAt(0).toUpperCase() || <Icon name="user" />}</span>
            <span className="account-name">{storedUser.name || "Account"}<small>{storedUser.email}</small></span>
          </NavLink>
        </div>
      </aside>
      <div className="workspace">
        <div className="workspace-toolbar">
          {active && <div className="workspace-location">
            <span>{section.label}</span><span aria-hidden="true">/</span><strong>{active[1]}</strong>
          </div>}
          <div className="workspace-tools">
            <ThemePicker />
            <Button className="workspace-notifications" variant="quiet" icon="bell" aria-label="Notifications"
              onClick={() => setShowNotifications(true)}>{notificationHistory.length > 0 && <span>{notificationHistory.length}</span>}</Button>
          </div>
        </div>
        <main id="workspace-main" className="workspace-main" tabIndex={-1}><Outlet /></main>
      </div>
    </div>
    {confirmation && <Dialog title={confirmation.title} description={confirmation.description} onClose={() => finish(false)}>
      <div className="dialog-actions">
        <Button autoFocus onClick={() => finish(false)}>Cancel</Button>
        <Button variant={confirmation.danger ? "danger" : "primary"} onClick={() => finish(true)}>
          {confirmation.label || "Confirm"}
        </Button>
      </div>
    </Dialog>}
    {showNotifications && <Dialog title="Notifications" onClose={() => setShowNotifications(false)}>
      <div className="dialog-body notification-list">
        {notificationHistory.length === 0 ? <p>No notifications yet.</p> : notificationHistory.map((item) =>
          <div key={item.id}><strong>{item.title}</strong><p>{item.message}</p><small>{formatDate(item.timestamp)}</small></div>
        )}
      </div>
      {notificationHistory.length > 0 && <div className="dialog-actions"><Button onClick={clearHistory}>Clear history</Button></div>}
    </Dialog>}
  </ConfirmationContext.Provider>;
}
