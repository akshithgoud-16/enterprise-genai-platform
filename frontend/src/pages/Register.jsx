import { ArrowRight, Bot, LockKeyhole, Mail, UserRound } from "lucide-react";
import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import Alert from "../components/common/Alert.jsx";
import { register } from "../api/auth.js";
import { getErrorMessage } from "../api/axios.js";
import { useAuth } from "../context/AuthContext.jsx";

export default function Register() {
  const { user, loading, setSession } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "", confirmPassword: "" });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (!loading && user) return <Navigate to="/" replace />;

  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }));
  const handleSubmit = async (event) => {
    event.preventDefault();
    setError("");
    if (form.name.trim().length === 0) return setError("Enter your name.");
    if (form.password.length < 12) return setError("Password must be at least 12 characters.");
    if (form.password.length > 128) return setError("Password must be no more than 128 characters.");
    if (form.password !== form.confirmPassword) return setError("Passwords do not match.");
    setSubmitting(true);
    try {
      const { data } = await register({ name: form.name.trim(), email: form.email.trim(), password: form.password });
      setSession(data);
      navigate("/", { replace: true });
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Unable to create your account."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-page">
      <section className="auth-panel">
        <Link to="/register" className="auth-brand"><span className="brand-mark"><Bot size={19} /></span>northstar<span className="brand-period">.</span></Link>
        <div className="auth-content">
          <span className="eyebrow">GET STARTED</span>
          <h1>Create your workspace</h1>
          <p className="auth-subtitle">Set up a home for your team's knowledge.</p>
          {error && <Alert>{error}</Alert>}
          <form onSubmit={handleSubmit} className="auth-form">
            <label htmlFor="name">Your name</label>
            <div className="input-wrap"><UserRound size={17} /><input id="name" autoComplete="name" placeholder="Alex Morgan" value={form.name} onChange={update("name")} required maxLength={150} /></div>
            <label htmlFor="email">Work email</label>
            <div className="input-wrap"><Mail size={17} /><input id="email" type="email" autoComplete="email" placeholder="you@company.com" value={form.email} onChange={update("email")} required /></div>
            <label htmlFor="password">Password</label>
            <div className="input-wrap"><LockKeyhole size={17} /><input id="password" type="password" autoComplete="new-password" placeholder="At least 12 characters" value={form.password} onChange={update("password")} required minLength={12} maxLength={128} /></div>
            <label htmlFor="confirmPassword">Confirm password</label>
            <div className="input-wrap"><LockKeyhole size={17} /><input id="confirmPassword" type="password" autoComplete="new-password" placeholder="Re-enter your password" value={form.confirmPassword} onChange={update("confirmPassword")} required /></div>
            <button type="submit" className="button button-primary auth-submit" disabled={submitting}>{submitting ? "Creating workspace..." : "Create account"}{!submitting && <ArrowRight size={17} />}</button>
          </form>
          <p className="auth-switch">Already have an account? <Link to="/login">Sign in</Link></p>
        </div>
        <p className="auth-footer">A smarter way to know your business.</p>
      </section>
      <aside className="auth-aside"><div className="aside-orbit aside-orbit-one" /><div className="aside-orbit aside-orbit-two" /><div className="aside-copy"><span className="aside-kicker"><span className="online-dot" />A CLEARER WAY TO WORK</span><h2>Let your team's best knowledge travel further.</h2><p>Start with the documents you already have. Build a more helpful workspace, one source at a time.</p><div className="aside-card"><div className="aside-card-icon"><Bot size={19} /></div><div><strong>Your workspace starts here</strong><span>Your assistant is created automatically</span></div><span className="aside-card-status">Simple</span></div></div></aside>
    </div>
  );
}
