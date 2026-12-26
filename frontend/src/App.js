import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import Landing from "./pages/landing";
import Access from "./pages/Access";
import Flags from "./pages/Flags";
import FlagDetail from "./pages/FlagDetail";
import Environments from "./pages/Environments";
import Targeting from "./pages/Targeting";
import AuditLogs from "./pages/AuditLogs";
import EvaluationAnalytics from "./pages/EvaluationAnalytics";
import Settings from "./pages/Settings";
import RequireSession from "./components/RequireSession";
import ConsoleLayout from "./components/ConsoleLayout";
import { ThemeProvider } from "./context/theme";

export default function App() {
  return <ThemeProvider>
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Access key="login" />} />
        <Route path="/register" element={<Access key="register" register />} />
        <Route element={<RequireSession />}>
          <Route element={<ConsoleLayout />}>
            <Route path="/dashboard" element={<Navigate to="/flags" replace />} />
            <Route path="/flags" element={<Flags />} />
            <Route path="/flags/:flagId" element={<FlagDetail />} />
            <Route path="/environments" element={<Environments />} />
            <Route path="/targeting" element={<Targeting />} />
            <Route path="/audit-logs" element={<AuditLogs />} />
            <Route path="/evaluation-analytics" element={<EvaluationAnalytics />} />
            <Route path="/settings" element={<Settings />} />
          </Route>
        </Route>
      </Routes>
    </BrowserRouter>
  </ThemeProvider>;
}
