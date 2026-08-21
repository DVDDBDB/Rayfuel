import { createContext, useContext, useEffect, useState, useCallback } from "react";
import { api, formatApiError } from "@/lib/api";

const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  // null = checking, false = anonymous, object = logged-in
  const [user, setUser] = useState(null);

  const fetchMe = useCallback(async () => {
    const token = localStorage.getItem("ft_token");
    if (!token) {
      setUser(false);
      return;
    }
    try {
      const { data } = await api.get("/auth/me");
      setUser(data);
    } catch {
      localStorage.removeItem("ft_token");
      setUser(false);
    }
  }, []);

  useEffect(() => {
    fetchMe();
  }, [fetchMe]);

  const login = async (email, password) => {
    const { data } = await api.post("/auth/login", { email, password });
    if (data.mfa_required) return data;
    localStorage.setItem("ft_token", data.token);
    setUser(data.user);
    return data.user;
  };

  const mfaVerify = async (tmp_token, code) => {
    const { data } = await api.post("/auth/mfa/verify", { tmp_token, code });
    localStorage.setItem("ft_token", data.token);
    setUser(data.user);
    return data.user;
  };

  const register = async (name, email, password) => {
    const { data } = await api.post("/auth/register", { name, email, password });
    if (data.token) {
      localStorage.setItem("ft_token", data.token);
      setUser(data.user);
    }
    return data;
  };

  const signup = async (payload) => {
    const { data } = await api.post("/auth/signup", payload);
    localStorage.setItem("ft_token", data.token);
    setUser(data.user);
    return data;
  };

  const acceptInvite = async (payload) => {
    const { data } = await api.post("/invitations/accept", payload);
    localStorage.setItem("ft_token", data.token);
    setUser(data.user);
    return data;
  };

  const logout = async () => {
    try {
      await api.post("/auth/logout");
    } catch (e) {
      /* ignore */
    }
    localStorage.removeItem("ft_token");
    setUser(false);
  };

  return (
    <AuthCtx.Provider value={{ user, login, mfaVerify, register, signup, acceptInvite, logout, formatApiError }}>
      {children}
    </AuthCtx.Provider>
  );
}

export function useAuth() {
  return useContext(AuthCtx);
}
