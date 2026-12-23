import api from "./axios.js";

export const register = (payload) => api.post("/auth/register", payload);

export const login = (email, password) =>
  api.post(
    "/auth/login",
    new URLSearchParams({ username: email, password }),
    { headers: { "Content-Type": "application/x-www-form-urlencoded" } },
  );

export const getCurrentUser = () => api.get("/auth/me");
