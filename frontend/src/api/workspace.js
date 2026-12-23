import api from "./axios.js";

export const getOrganization = () => api.get("/organizations/me");
export const getAssistant = () => api.get("/assistants/me");
