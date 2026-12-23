import { FileText, RefreshCw, UploadCloud } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import Alert from "../components/common/Alert.jsx";
import Loading from "../components/common/Loading.jsx";
import DocumentList from "../components/documents/DocumentList.jsx";
import { getErrorMessage } from "../api/axios.js";
import { getDocuments, uploadDocument } from "../api/documents.js";

const allowedExtensions = [".pdf", ".docx", ".txt"];

function fileIsSupported(file) {
  return allowedExtensions.some((extension) => file.name.toLowerCase().endsWith(extension));
}

export default function Documents() {
  const inputRef = useRef(null);
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState("");
  const [uploadError, setUploadError] = useState("");
  const [notice, setNotice] = useState("");
  const [selectedFile, setSelectedFile] = useState(null);
  const [progress, setProgress] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);

  const loadDocuments = useCallback(async () => {
    setLoading(true);
    setListError("");
    try {
      const { data } = await getDocuments();
      setDocuments(data);
    } catch (error) {
      setListError(getErrorMessage(error, "Unable to load documents."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadDocuments(); }, [loadDocuments]);

  const chooseFile = (file) => {
    setUploadError("");
    setNotice("");
    setProgress(null);
    if (!file) return;
    if (!fileIsSupported(file)) {
      setSelectedFile(null);
      setUploadError("Choose a PDF, DOCX, or TXT file.");
      return;
    }
    setSelectedFile(file);
  };

  const handleUpload = async () => {
    if (!selectedFile || uploading) return;
    setUploading(true);
    setUploadError("");
    setNotice("");
    try {
      const { data } = await uploadDocument(selectedFile, (event) => {
        if (event.total) setProgress(Math.round((event.loaded * 100) / event.total));
      });
      setNotice(`${data.document.original_filename} uploaded. Its current status is ${data.document.status.replaceAll("_", " ")}.`);
      setSelectedFile(null);
      if (inputRef.current) inputRef.current.value = "";
      await loadDocuments();
    } catch (error) {
      setUploadError(getErrorMessage(error, "Upload failed. Please try again."));
    } finally {
      setUploading(false);
      setProgress(null);
    }
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setDragging(false);
    chooseFile(event.dataTransfer.files?.[0]);
  };

  return (
    <div className="page-stack">
      <div className="page-heading-row"><div><span className="eyebrow">KNOWLEDGE BASE</span><h2>Documents</h2><p>Manage the files your assistant can draw on.</p></div><button className="button button-quiet" onClick={loadDocuments} disabled={loading}><RefreshCw size={15} className={loading ? "spin-icon" : ""} />Refresh</button></div>
      <section className="content-card upload-card">
        <div className="card-header"><div><h3>Add a document</h3><p>Upload a source file to your assistant's knowledge base.</p></div></div>
        <div className={`drop-zone ${dragging ? "drop-zone-active" : ""}`} onDragOver={(event) => { event.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={handleDrop}>
          <div className="upload-icon"><UploadCloud size={22} /></div>
          <strong>Drag and drop your file here</strong>
          <p>PDF, DOCX, or TXT</p>
          <button type="button" className="button button-secondary" onClick={() => inputRef.current?.click()}>Browse files</button>
          <input ref={inputRef} type="file" accept=".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain" className="sr-only" onChange={(event) => chooseFile(event.target.files?.[0])} />
        </div>
        {selectedFile && <div className="selected-file"><span className="file-icon"><FileText size={17} /></span><div><strong>{selectedFile.name}</strong><span>{(selectedFile.size / 1024 / 1024).toFixed(2)} MB</span></div><button className="button button-primary button-small" disabled={uploading} onClick={handleUpload}>{uploading ? "Uploading..." : "Upload"}</button></div>}
        {progress !== null && <div className="progress-wrap" aria-label={`Upload progress ${progress}%`}><div className="progress-track"><div className="progress-fill" style={{ width: `${progress}%` }} /></div><span>{progress}%</span></div>}
        {uploadError && <Alert className="upload-message">{uploadError}</Alert>}
        {notice && <Alert type="success" className="upload-message">{notice}</Alert>}
      </section>
      <section className="content-card">
        <div className="card-header"><div><h3>All documents</h3><p>Uploaded files and their latest processing status.</p></div><span className="count-chip">{documents.length}</span></div>
        {loading ? <Loading label="Loading documents..." /> : listError ? <div className="inline-error"><Alert>{listError}</Alert><button className="button button-secondary" onClick={loadDocuments}>Try again</button></div> : <DocumentList documents={documents} />}
      </section>
    </div>
  );
}
