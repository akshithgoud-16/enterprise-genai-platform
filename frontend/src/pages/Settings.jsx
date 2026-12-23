import { Building2, Mail, UserRound, Globe2, BriefcaseBusiness } from "lucide-react";
import { useEffect, useState } from "react";
import Alert from "../components/common/Alert.jsx";
import Loading from "../components/common/Loading.jsx";
import { getErrorMessage } from "../api/axios.js";
import { getOrganization } from "../api/workspace.js";
import { useAuth } from "../context/AuthContext.jsx";

export default function Settings() {
  const { user } = useAuth();
  const [organization, setOrganization] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    getOrganization()
      .then(({ data }) => setOrganization(data))
      .catch((requestError) => {
        if (requestError.response?.status !== 404) setError(getErrorMessage(requestError, "Unable to load organization."));
      })
      .finally(() => setLoading(false));
  }, []);

  const fields = [
    { label: "Name", value: user?.name || "Not provided", icon: UserRound },
    { label: "Email address", value: user?.email || "Not available", icon: Mail },
    { label: "Organization", value: organization?.name || "Not set up", icon: Building2 },
    { label: "Industry", value: organization?.industry || "Not provided", icon: BriefcaseBusiness },
    { label: "Website", value: organization?.company_website || "Not provided", icon: Globe2 },
  ];

  return (
    <div className="page-stack">
      <div className="page-heading-row"><div><span className="eyebrow">PREFERENCES</span><h2>Settings</h2><p>Your account and organization information.</p></div></div>
      {error && <Alert>{error}</Alert>}
      {loading ? <Loading label="Loading settings..." /> : (
        <section className="content-card settings-card">
          <div className="card-header"><div><h3>Profile & organization</h3><p>Details associated with your account.</p></div><span className="read-only-label">READ ONLY</span></div>
          <div className="settings-list">{fields.map(({ label, value, icon: Icon }) => <div className="settings-row" key={label}><div className="settings-label"><span className="summary-icon"><Icon size={17} /></span><span>{label}</span></div><strong>{value}</strong></div>)}</div>
          <div className="settings-note">Profile and organization editing is not available in this settings view.</div>
        </section>
      )}
    </div>
  );
}
