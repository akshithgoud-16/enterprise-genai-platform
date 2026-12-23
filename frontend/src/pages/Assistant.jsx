import { Bot, Building2, CircleHelp, Info } from "lucide-react";
import { useEffect, useState } from "react";
import Alert from "../components/common/Alert.jsx";
import Loading from "../components/common/Loading.jsx";
import { getErrorMessage } from "../api/axios.js";
import { getAssistant, getOrganization } from "../api/workspace.js";

export default function Assistant() {
  const [assistant, setAssistant] = useState(null);
  const [organization, setOrganization] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.allSettled([getAssistant(), getOrganization()]).then((results) => {
      if (results[0].status === "fulfilled") setAssistant(results[0].value.data);
      else if (results[0].reason.response?.status !== 404) setError(getErrorMessage(results[0].reason));
      if (results[1].status === "fulfilled") setOrganization(results[1].value.data);
      else if (results[1].reason.response?.status !== 404) setError(getErrorMessage(results[1].reason));
      setLoading(false);
    });
  }, []);

  return (
    <div className="page-stack">
      <div className="page-heading-row"><div><span className="eyebrow">YOUR AI</span><h2>AI Assistant</h2><p>Configuration and workspace information for your assistant.</p></div></div>
      {error && <Alert>{error}</Alert>}
      {loading ? <Loading label="Loading assistant..." /> : assistant ? (
        <>
          <section className="assistant-hero"><div className="assistant-hero-icon"><Bot size={24} /></div><div><span className="eyebrow">ASSISTANT</span><h3>{assistant.name}</h3><p>{assistant.welcome_message}</p></div><span className={`status-pill status-${assistant.status}`}>{assistant.status}</span></section>
          <section className="content-card"><div className="card-header"><div><h3>Configuration</h3><p>Current settings provided by your workspace.</p></div></div><div className="details-grid"><div className="detail-item"><span>Assistant ID</span><strong>{assistant.id}</strong></div><div className="detail-item"><span>Organization</span><strong><Building2 size={15} />{organization?.name || "Not available"}</strong></div><div className="detail-item"><span>Status</span><strong>{assistant.status}</strong></div></div>{assistant.system_prompt && <div className="prompt-box"><span>System prompt</span><p>{assistant.system_prompt}</p></div>}</section>
          <Alert type="info"><span className="alert-inline"><Info size={15} /> Chat and embedding are not available yet. This page displays configuration only; it does not simulate assistant responses.</span></Alert>
        </>
      ) : <div className="content-card"><div className="empty-state"><div className="empty-icon"><CircleHelp size={22} /></div><h3>No assistant found</h3><p>An assistant has not been configured for this organization yet.</p></div></div>}
    </div>
  );
}
