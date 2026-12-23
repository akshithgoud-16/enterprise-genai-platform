import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../../context/AuthContext.jsx";
import Alert from "../common/Alert.jsx";
import Loading from "../common/Loading.jsx";

export default function ProtectedRoute() {
  const { user, loading, sessionError } = useAuth();
  const location = useLocation();

  if (loading) return <Loading label="Restoring your session..." />;
  if (sessionError) {
    return (
      <div className="session-error">
        <Alert>{sessionError}</Alert>
        <button className="button button-secondary" onClick={() => window.location.reload()}>Try again</button>
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />;
  return <Outlet />;
}
