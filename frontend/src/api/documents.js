import api from "./axios.js";

export const getDocuments = () => api.get("/documents");

export const uploadDocument = (file, onUploadProgress) => {
  const data = new FormData();
  data.append("file", file);
  return api.post("/documents/upload", data, { onUploadProgress });
};
