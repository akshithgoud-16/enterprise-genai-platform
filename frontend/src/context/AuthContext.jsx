import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { getCurrentUser } from "../api/auth.js";
import api, { TOKEN_KEY } from "../api/axios.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sessionError, setSessionError] = useState("");

  const clearSession = useCallback(() => {
    window.localStorage.removeItem(TOKEN_KEY);
    setUser(null);
    setSessionError("");
  }, []);

  const setSession = useCallback((response) => {
    window.localStorage.setItem(TOKEN_KEY, response.access_token);
    setUser(response.user);
    setSessionError("");
  }, []);

  useEffect(() => {
    const handleUnauthorized = () => setUser(null);
    window.addEventListener("egp:unauthorized", handleUnauthorized);
    const token = window.localStorage.getItem(TOKEN_KEY);
    if (!token) {
      setLoading(false);
    } else {
      getCurrentUser()
        .then(({ data }) => setUser(data))
        .catch((error) => {
          if (error.response?.status === 401) {
            window.localStorage.removeItem(TOKEN_KEY);
          } else {
            setSessionError("We couldn't verify your session. Check your connection and try again.");
          }
          setUser(null);
        })
        .finally(() => setLoading(false));
    }
    return () => window.removeEventListener("egp:unauthorized", handleUnauthorized);
  }, []);

  const value = useMemo(
    () => ({ user, loading, sessionError, setSession, clearSession }),
    [user, loading, sessionError, setSession, clearSession],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider");
  return context;
}

export function logout() {
  window.localStorage.removeItem(TOKEN_KEY);
  delete api.defaults.headers.common.Authorization;
}
