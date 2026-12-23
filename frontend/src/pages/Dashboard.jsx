import { ArrowRight, Bot, Building2, FileText, RefreshCw, UploadCloud } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Alert from "../components/common/Alert.jsx";
import Loading from "../components/common/Loading.jsx";
import DocumentList from "../components/documents/DocumentList.jsx";
import { getErrorMessage } from "../api/axios.js";
import { getDocuments } from "../api/documents.js";
import { getAssistant, getOrganization } from "../api/workspace.js";
import { useAuth } from "../context/AuthContext.jsx";

export default function Dashboard() {
  const { user } = useAuth();
  const [workspace, setWorkspace] = useState({ organization: null, assistant: null, documents: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    const results = await Promise.allSettled([getOrganization(), getAssistant(), getDocuments()]);
    setWorkspace({
      organization: results[0].status === "fulfilled" ? results[0].value.data : null,
      assistant: results[1].status === "fulfilled" ? results[1].value.data : null,
      documents: results[2].status === "fulfilled" ? results[2].value.data : [],
    });
    const failures = results.filter((result) => result.status === "rejected" && result.reason.response?.status !== 404);
    if (failures.length) setError(getErrorMessage(failures[0].reason, "Some workspace information could not be loaded."));
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);
  const recentDocuments = [...workspace.documents].sort((a, b) => new Date(b.created_at) - new Date(a.created_at)).slice(0, 5);

  return (
    <div className="page-stack">
      <div className="welcome-row">
        <div><span className="eyebrow">YOUR WORKSPACE</span><h2>Good to see you, {user?.name?.split(" ")[0] || "there"}.</h2><p>Here's what's happening with your knowledge base.</p></div>
        <Link className="button button-primary" to="/documents"><UploadCloud size={17} />Upload a document</Link>
      </div>
      {error && <Alert>{error}</Alert>}
      {loading ? <Loading label="Loading your workspace..." /> : (
        <>
          <div className="summary-grid">
            <section className="summary-card"><div className="summary-heading"><span className="summary-icon"><Building2 size={18} /></span><span>ORGANIZATION</span></div><strong>{workspace.organization?.name || "Not set up"}</strong><p>{workspace.organization?.industry || workspace.organization?.description || "Your organization details will appear here."}</p></section>
            <section className="summary-card"><div className="summary-heading"><span className="summary-icon"><Bot size={18} /></span><span>AI ASSISTANT</span></div><strong>{workspace.assistant?.name || "Not set up"}</strong><p>{workspace.assistant?.status ? `Status: ${workspace.assistant.status}` : "Your assistant will appear here."}</p><Link className="text-link" to="/assistant">View assistant <ArrowRight size={14} /></Link></section>
            <section className="summary-card"><div className="summary-heading"><span className="summary-icon"><FileText size={18} /></span><span>DOCUMENTS</span></div><strong>{workspace.documents.length}</strong><p>{workspace.documents.length === 1 ? "Document in your knowledge base" : "Documents in your knowledge base"}</p><Link className="text-link" to="/documents">Manage documents <ArrowRight size={14} /></Link></section>
          </div>
          <section className="content-card">
            <div className="card-header"><div><h3>Recent documents</h3><p>Your latest additions to the knowledge base.</p></div><div className="header-actions"><button className="button button-quiet" onClick={load} aria-label="Refresh dashboard"><RefreshCw size={15} />Refresh</button><Link className="text-link" to="/documents">View all <ArrowRight size={14} /></Link></div></div>
            <DocumentList documents={recentDocuments} />
          </section>
          {!workspace.organization && !workspace.assistant && <Alert type="info">Your organization or assistant details are not available yet. Contact your administrator if this is unexpected.</Alert>}
        </>
      )}
    </div>
  );
}
