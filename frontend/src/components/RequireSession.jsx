import { useEffect, useState } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";

import api from "../api";
import { NotificationProvider } from "../context/NotificationContext";

export default function RequireSession() {
  const location = useLocation();
  const [session, setSession] = useState("checking");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const token = localStorage.getItem("token");
    if (!token) {
      setSession("signedOut");
      return;
    }

    const controller = new AbortController();
    const expire = () => setSession("signedOut");
    const onStorage = (event) => {
      if (event.key === "token") {
        setSession("checking");
        setAttempt((count) => count + 1);
      }
    };
    window.addEventListener("featureflow:session-expired", expire);
    window.addEventListener("storage", onStorage);
    api.get("/auth/me", { signal: controller.signal })
      .then(({ data }) => {
        if (localStorage.getItem("token") === token) {
          localStorage.setItem("user", JSON.stringify(data));
          setSession("signedIn");
        }
      })
      .catch((error) => {
        if (!controller.signal.aborted && localStorage.getItem("token") === token) {
          setSession(error.response?.status === 401 ? "signedOut" : "unavailable");
        }
      });

    return () => {
      controller.abort();
      window.removeEventListener("featureflow:session-expired", expire);
      window.removeEventListener("storage", onStorage);
    };
  }, [attempt]);

  if (session === "signedOut" || !localStorage.getItem("token")) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }
  if (session === "unavailable") {
    return (
      <div role="alert">
        Could not verify your session.
        <button onClick={() => {
          setSession("checking");
          setAttempt((count) => count + 1);
        }}>
          Retry
        </button>
      </div>
    );
  }
  if (session === "checking") {
    return <p role="status">Checking your session…</p>;
  }
  return <NotificationProvider><Outlet /></NotificationProvider>;
}
