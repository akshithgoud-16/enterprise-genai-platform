import { ArrowRight, Bot, LockKeyhole, Mail } from "lucide-react";
import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import Alert from "../components/common/Alert.jsx";
import { login } from "../api/auth.js";
import { getErrorMessage } from "../api/axios.js";
import { useAuth } from "../context/AuthContext.jsx";

export default function Login() {
  const { user, loading, setSession } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (!loading && user) return <Navigate to="/" replace />;

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const { data } = await login(email.trim(), password);
      setSession(data);
      navigate(location.state?.from?.pathname || "/", { replace: true });
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Unable to sign in."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-page">
      <section className="auth-panel">
        <Link to="/login" className="auth-brand"><span className="brand-mark"><Bot size={19} /></span>northstar<span className="brand-period">.</span></Link>
        <div className="auth-content">
          <span className="eyebrow">WELCOME BACK</span>
          <h1>Sign in to your workspace</h1>
          <p className="auth-subtitle">Your company knowledge, ready when you are.</p>
          {error && <Alert>{error}</Alert>}
          <form onSubmit={handleSubmit} className="auth-form">
            <label htmlFor="email">Email address</label>
            <div className="input-wrap"><Mail size={17} /><input id="email" type="email" autoComplete="email" placeholder="you@company.com" value={email} onChange={(event) => setEmail(event.target.value)} required /></div>
            <label htmlFor="password">Password</label>
            <div className="input-wrap"><LockKeyhole size={17} /><input id="password" type="password" autoComplete="current-password" placeholder="Enter your password" value={password} onChange={(event) => setPassword(event.target.value)} required /></div>
            <button type="submit" className="button button-primary auth-submit" disabled={submitting}>{submitting ? "Signing in..." : "Sign in"}{!submitting && <ArrowRight size={17} />}</button>
          </form>
          <p className="auth-switch">New to Northstar? <Link to="/register">Create an account</Link></p>
        </div>
        <p className="auth-footer">A smarter way to know your business.</p>
      </section>
      <aside className="auth-aside"><div className="aside-orbit aside-orbit-one" /><div className="aside-orbit aside-orbit-two" /><div className="aside-copy"><span className="aside-kicker"><span className="online-dot" />YOUR KNOWLEDGE, CONNECTED</span><h2>Make company knowledge work for everyone.</h2><p>Bring your documents together and give your team a trusted place to find answers.</p><div className="aside-card"><div className="aside-card-icon"><Bot size={19} /></div><div><strong>Your AI assistant</strong><span>Grounded in your company documents</span></div><span className="aside-card-status">Ready</span></div></div></aside>
    </div>
  );
}
