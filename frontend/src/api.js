import axios from "axios";

const api = axios.create({ baseURL: process.env.REACT_APP_API_URL || "http://localhost:8000" });

export function clearSession() {
  localStorage.removeItem("token");
  localStorage.removeItem("user");
}

export function apiErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail;
  return typeof detail === "string" ? detail : detail?.[0]?.msg || fallback;
}

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");
  const publicAuthRequest = ["/auth/login", "/auth/register"].includes(config.url);
  if (token && !publicAuthRequest && config.url?.startsWith("/") && !config.url.startsWith("//")) {
    config.headers.set("Authorization", `Bearer ${token}`);
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const token = localStorage.getItem("token");
    if (
      error.response?.status === 401 && token &&
      error.config?.headers?.get("Authorization") === `Bearer ${token}`
    ) {
      clearSession();
      window.dispatchEvent(new Event("featureflow:session-expired"));
    }
    if (error.config) {
      error.config.headers?.delete("Authorization");
      error.config.headers?.delete("X-Registration-Key");
      if (error.config.url?.startsWith("/auth/")) {
        delete error.config.data;
      }
    }
    return Promise.reject(error);
  }
);

export default api;
