import { Building2, ChevronDown, Menu, LogOut, UserRound } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext.jsx";
import { logout } from "../../context/AuthContext.jsx";
import { getOrganization } from "../../api/workspace.js";
import { useEffect } from "react";

export default function Topbar({ title, onMenu }) {
  const { user, clearSession } = useAuth();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [organizationName, setOrganizationName] = useState("");

  useEffect(() => {
    let active = true;
    getOrganization()
      .then(({ data }) => { if (active) setOrganizationName(data.name); })
      .catch(() => { if (active) setOrganizationName(""); });
    return () => { active = false; };
  }, []);

  const handleLogout = () => {
    logout();
    clearSession();
    navigate("/login", { replace: true });
  };

  return (
    <header className="topbar">
      <div className="topbar-left">
        <button className="icon-button mobile-menu" onClick={onMenu} aria-label="Open navigation"><Menu size={20} /></button>
        <h1>{title}</h1>
      </div>
      <div className="topbar-right">
        <div className="organization-chip"><Building2 size={15} /><span>{organizationName || "Your workspace"}</span></div>
        <div className="profile-wrap">
          <button className="profile-button" onClick={() => setMenuOpen((open) => !open)} aria-expanded={menuOpen} aria-label="Open profile menu">
            <span className="avatar">{(user?.name || user?.email || "U").slice(0, 1).toUpperCase()}</span>
            <span className="profile-name">{user?.name || user?.email}</span>
            <ChevronDown size={15} />
          </button>
          {menuOpen && (
            <div className="profile-menu">
              <div className="profile-menu-user"><UserRound size={16} /><span>{user?.email}</span></div>
              <button onClick={handleLogout}><LogOut size={16} />Log out</button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
