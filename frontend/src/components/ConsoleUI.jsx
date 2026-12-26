import { cloneElement, useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { apiErrorMessage } from "../api";
import { useTheme } from "../context/theme";

export function Icon({ name, className = "" }) {
  return <i className={`fa-solid fa-${name} ${className}`} aria-hidden="true" />;
}

export function Brand({ to = "/" }) {
  return <Link to={to} className="brand"><span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>FeatureFlow</Link>;
}

export function Button({ children, variant = "secondary", icon, to, className = "", ...props }) {
  const classes = `button button--${variant} ${className}`;
  const content = <>{icon && <Icon name={icon} />}{children}</>;
  return to ? <Link to={to} className={classes} {...props}>{content}</Link> :
    <button type="button" className={classes} {...props}>{content}</button>;
}

export function Field({ label, children, className = "" }) {
  const generatedId = useId();
  const id = children.props.id || generatedId;
  return <div className={`field ${className}`}>
    {label && <label htmlFor={id}>{label}</label>}
    {cloneElement(children, { id })}
  </div>;
}

export function Input(props) {
  return <input {...props} className={`control ${props.className || ""}`} />;
}

export function Select({ children, ...props }) {
  return <select {...props} className={`control ${props.className || ""}`}>{children}</select>;
}

export function ThemeSelect(props) {
  const { preference, changePreference } = useTheme();
  return <Select {...props} value={preference} onChange={(event) => changePreference(event.target.value)}>
    <option value="system">System</option>
    <option value="light">Light</option>
    <option value="dark">Dark</option>
  </Select>;
}

export function ThemePicker() {
  return <div className="theme-picker">
    <Icon name="circle-half-stroke" />
    <ThemeSelect aria-label="Theme" />
  </div>;
}

export function TextArea(props) {
  return <textarea rows={3} {...props} className={`control ${props.className || ""}`} />;
}

export function PageHeader({ title, description, breadcrumb, actions, className = "" }) {
  return <header className={`page-header ${className}`}>
    <div>{breadcrumb && <div className="breadcrumb">{breadcrumb}</div>}<h1>{title}</h1>
      {description && <p>{description}</p>}
    </div>
    {actions && <div className="header-actions">{actions}</div>}
  </header>;
}

export function StateMessage({ title, description, children, error = false }) {
  return <div className="state-message" role={error ? "alert" : undefined}>
    <strong>{title}</strong>
    {description && <p>{description}</p>}
    {children}
  </div>;
}

export function ErrorMessage({ children }) {
  return children ? <p className="inline-error" role="alert">{children}</p> : null;
}

export function DataTable({ columns, children, label, responsive = false }) {
  return <div className="table-scroll" tabIndex={0} role="region" aria-label={label}>
    <table className="data-table" role={responsive ? "table" : undefined}>
      <thead role={responsive ? "rowgroup" : undefined}><tr role={responsive ? "row" : undefined}>
        {columns.map((column) => <th key={column} scope="col" role={responsive ? "columnheader" : undefined}>{column}</th>)}
      </tr></thead>
      <tbody role={responsive ? "rowgroup" : undefined}>{children}</tbody>
    </table>
  </div>;
}

export function Dialog({ title, description, onClose, children }) {
  const ref = useRef(null);
  const titleId = useId();
  useEffect(() => {
    const element = ref.current;
    if (element.showModal) {
      element.showModal();
      return () => { if (element.open) element.close(); };
    }
    element.setAttribute("open", "");
  }, []);
  return <dialog ref={ref} className="console-dialog" aria-labelledby={titleId}
    onCancel={(event) => { event.preventDefault(); onClose(); }}>
    <header className="dialog-header">
      <div><h2 id={titleId}>{title}</h2>{description && <p>{description}</p>}</div>
      <Button variant="quiet" icon="xmark" aria-label="Close dialog" onClick={onClose} />
    </header>
    {children}
  </dialog>;
}

export function EditorDialog({ title, description, onClose, onSave, children, submitLabel = "Save changes" }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (event) => {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      if (await onSave(values) !== false) onClose();
    } catch (err) {
      setError(apiErrorMessage(err, err.isAxiosError ? "Unable to save your changes." : err.message));
    } finally {
      setBusy(false);
    }
  };
  return <Dialog title={title} description={description} onClose={() => { if (!busy) onClose(); }}>
    <form onSubmit={submit}>
      <div className="dialog-body form-stack">{children}<ErrorMessage>{error}</ErrorMessage></div>
      <div className="dialog-actions">
        <Button onClick={onClose} disabled={busy}>Cancel</Button>
        <Button type="submit" variant="primary" disabled={busy}>{busy ? "Saving…" : submitLabel}</Button>
      </div>
    </form>
  </Dialog>;
}

export const isProduction = (name = "") => /^(prod|production)($|[\s_-])/i.test(name.trim());

export function EnvironmentLabel({ name }) {
  return <span className={`environment-label ${isProduction(name) ? "is-production" : ""}`}>
    <span aria-hidden="true" />{name}
  </span>;
}

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
export function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "—" : dateFormat.format(date);
}
