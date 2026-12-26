import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import api, { apiErrorMessage } from "../api";
import { Brand, Button, ErrorMessage, Field, Input, ThemePicker } from "../components/ConsoleUI";

export default function Access({ register = false }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  const submit = async (event) => {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const email = fields.get("email");
    const password = fields.get("password");
    setError("");
    setLoading(true);
    try {
      if (register) {
        await api.post("/auth/register", { name: fields.get("name"), email, password },
          { headers: { "X-Registration-Key": fields.get("registrationKey") } });
        navigate("/login", { replace: true, state: { registered: true } });
      } else {
        const { data } = await api.post("/auth/login", { email, password });
        localStorage.setItem("token", data.access_token);
        localStorage.setItem("user", JSON.stringify(data.user));
        const from = location.state?.from;
        navigate(from ? from.pathname + from.search + from.hash : "/flags", { replace: true });
      }
    } catch (err) {
      setError(apiErrorMessage(err, register ? "Unable to create the account." : "Unable to sign in."));
    } finally {
      setLoading(false);
    }
  };

  return <main className="access-screen">
    <div className="access-brand"><Brand /><ThemePicker /></div>
    <aside className="access-aside">
      <div className="access-mark" aria-hidden="true">
        {Array.from({ length: 16 }, (_, index) => <span key={index} />)}
      </div>
      <div><h2>Decide what goes live.</h2><p>Flags, targeting, and change history in one workspace.</p></div>
    </aside>
    <div className="access-main">
      <div className="access-form-wrap">
        <h1>{register ? "Create an account" : "Sign in"}</h1>
        <p>{register ? "Enter your workspace registration key to get started." : "Sign in to your FeatureFlow workspace."}</p>
        {location.state?.registered && !register && <p className="success-message" role="status">Account created. You can sign in now.</p>}
        <form className="form-stack" onSubmit={submit}>
          {register && <Field label="Name"><Input name="name" autoComplete="name" maxLength={100} required /></Field>}
          <Field label="Email"><Input name="email" type="email" autoComplete="username" required /></Field>
          <div className="password-field-group">
            <Field label="Password"><Input name="password" type={showPassword ? "text" : "password"}
              autoComplete={register ? "new-password" : "current-password"} minLength={register ? 8 : undefined}
              maxLength={256} required /></Field>
            <Button className="password-visibility" variant="quiet" icon={showPassword ? "eye-slash" : "eye"}
              aria-label={showPassword ? "Hide password" : "Show password"} onClick={() => setShowPassword(!showPassword)} />
          </div>
          {register && <Field label="Registration key"><Input name="registrationKey" autoComplete="off" type="password" required /></Field>}
          <ErrorMessage>{error}</ErrorMessage>
          <Button type="submit" variant="primary" disabled={loading}>
            {loading ? (register ? "Creating account…" : "Signing in…") : register ? "Create account" : "Login"}
          </Button>
        </form>
        <p className="access-alternate">{register ? "Already have an account? " : "Need an account? "}
          <Link to={register ? "/login" : "/register"}>{register ? "Sign in" : "Create account"}</Link>
        </p>
      </div>
    </div>
  </main>;
}
