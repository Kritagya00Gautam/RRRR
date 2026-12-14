import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { MODE, useBackendInfo } from "../api/client.js";
import { useAuth } from "../auth/AuthContext.jsx";
import { Stripes } from "./ui.jsx";

const NAV = [
  ["/app", "Control tower", true],
  ["/app/facilities", "Facilities"],
  ["/app/redistribution", "Redistribution"],
  ["/app/forecast", "Forecast & atlas"],
  ["/app/alerts", "Alerts"],
  ["/app/data-quality", "Data quality"],
  ["/app/sms", "SMS simulator"],
];

export default function AppShell() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const info = useBackendInfo();

  return (
    <div className="shell">
      <aside className="sidebar">
        <a className="logo" href="/app" onClick={(e) => { e.preventDefault(); navigate("/app"); }}>
          BISH
        </a>
        <nav className="nav" aria-label="Main">
          {NAV.map(([to, label, end]) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => `nav__link ${isActive ? "is-active" : ""}`}>
              {label}
            </NavLink>
          ))}
          <NavLink to="/find" className="nav__link nav__link--public">
            Public locator ↗
          </NavLink>
        </nav>
        <div className="sidebar__foot">
          <div className="user">
            <span className="user__name">{user?.name}</span>
            <span className="user__role">{user?.role?.replace("_", " ")}</span>
          </div>
          <button className="btn btn--ghost-light" onClick={() => { signOut(); navigate("/login"); }}>
            Sign out
          </button>
        </div>
        <Stripes className="sidebar__stripes" />
      </aside>

      <div className="main">
        {MODE === "demo" && (
          <div className="demo-banner" role="note">
            <strong>Offline demo.</strong> Data is SIMULATED in your browser. Set <code>VITE_USE_API=1</code> to use the
            FastAPI backend.
          </div>
        )}
        {MODE === "live" && info?.unreachable && (
          <div className="demo-banner demo-banner--bad" role="alert">
            <strong>Backend unreachable.</strong> Start it with <code>uvicorn bish_api.main:app</code> on port 8000.
          </div>
        )}
        {MODE === "live" && info?.demo && !info?.unreachable && (
          <div className="demo-banner" role="note">
            <strong>Connected to Bish API (demo mode).</strong> Stock is SIMULATED and labelled; forecast status:{" "}
            {info.forecast}.
          </div>
        )}
        <main className="content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
