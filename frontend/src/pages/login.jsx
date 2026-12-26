import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import api, { apiErrorMessage } from "../api";
import "./login.css";

function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const navigate = useNavigate();
  const location = useLocation();

  const handleSubmit = async (e) => {
    e.preventDefault();

    setError("");

    if (!email || !password) {
      setError("Please enter both email and password");
      return;
    }

    setLoading(true);

    try {
      const { data } = await api.post("/auth/login", { email, password });
      localStorage.setItem("token", data.access_token);
      localStorage.setItem("user", JSON.stringify(data.user));

      const from = location.state?.from;
      const destination = from ? from.pathname + from.search + from.hash : "/dashboard";
      navigate(destination, { replace: true });
    } catch (error) {
      setError(apiErrorMessage(error, "Unable to sign in"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-container">

      {/* Background effects */}
      <div className="login-grid"></div>

      <div className="login-glow login-glow-one"></div>

      <div className="login-glow login-glow-two"></div>


      {/* Login Form */}
      <form
        className="login-form"
        onSubmit={handleSubmit}
      >

        {/* Logo */}
        <div className="login-icon">
          ⚡
        </div>


        {/* Title */}
        <h2 className="login-title">
          FeatureFlow
        </h2>


        <p className="login-subtitle">
          Sign in to manage your feature flags
        </p>


        {/* Error */}
        {error && (
          <p className="login-error">
            {error}
          </p>
        )}


        {/* =========================
            EMAIL
        ========================= */}

        <div className="input-group">

          <label htmlFor="email">
            Email
          </label>

          <input
            id="email"
            type="email"
            placeholder="Enter your email"
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              setError("");
            }}
            required
          />

        </div>


        {/* =========================
            PASSWORD
        ========================= */}

        <div className="input-group">

          <label htmlFor="password">
            Password
          </label>

          <div className="password-input-wrapper">

            <input
              id="password"
              type={
                showPassword
                  ? "text"
                  : "password"
              }
              placeholder="Enter your password"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                setError("");
              }}
              required
            />

            <button
              type="button"
              className="password-toggle"
              onClick={() =>
                setShowPassword(
                  (previous) => !previous
                )
              }
              aria-label={
                showPassword
                  ? "Hide password"
                  : "Show password"
              }
            >
              {showPassword ? "◉" : "◌"}
            </button>

          </div>

        </div>


        {/* =========================
            LOGIN BUTTON
        ========================= */}

        <button
          type="submit"
          className="login-button"
          disabled={loading}
        >
          {loading
            ? "Signing in..."
            : "Login"}
        </button>


        {/* =========================
            REGISTER
        ========================= */}

        <p className="login-footer">

          Don't have an account?{" "}

          <span
            onClick={() =>
              navigate("/register")
            }
          >
            Register
          </span>

        </p>

      </form>

    </div>
  );
}

export default Login;