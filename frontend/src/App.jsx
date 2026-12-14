import { lazy, Suspense, useCallback, useRef, useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate, Link } from "react-router-dom";
import LoginPage from "./LoginPage.jsx";
import SnakeIntro from "./components/SnakeIntro.jsx";
import { browserSession, introVariant, prefersReducedMotion, shouldPlayIntro } from "./lib/intro.js";
import { useAuth } from "./auth/AuthContext.jsx";
import AppShell from "./components/AppShell.jsx";
import AlertsPage from "./pages/AlertsPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import DataQualityPage from "./pages/DataQualityPage.jsx";
import FacilitiesPage from "./pages/FacilitiesPage.jsx";
import FacilityDetailPage from "./pages/FacilityDetailPage.jsx";
import ForecastPage from "./pages/ForecastPage.jsx";
import LocatorPage from "./pages/LocatorPage.jsx";
import RedistributionPage from "./pages/RedistributionPage.jsx";
import SmsSimulatorPage from "./pages/SmsSimulatorPage.jsx";

// Only loaded after sign-in, so the emergency page never downloads the map code.
const ArrivalPage = lazy(() => import("./pages/ArrivalPage.jsx"));

function RequireAuth({ children }) {
  const { user } = useAuth();
  const location = useLocation();
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return children;
}

function LoginRoute() {
  const { user, signIn, signUp } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  // Where to go once signed in: back to the page that needed auth, else the "you are here" globe.
  const dest = useRef("/app");
  if (user) return <Navigate to={dest.current} replace />;
  const onSubmit = async (mode, v) => {
    dest.current = location.state?.from || "/app/welcome";
    if (mode === "signup") await signUp(v.name, v.email, v.password);
    else await signIn(v.email, v.password);
    navigate(dest.current, { replace: true });
  };
  return <LoginPage onSubmit={onSubmit} />;
}

function NotFound() {
  return (
    <div className="not-found">
      <h1>Page not found</h1>
      <Link className="link" to="/find">Find antivenom</Link> · <Link className="link" to="/app">Control tower</Link>
    </div>
  );
}

export default function App() {
  const location = useLocation();
  // The snake greets everyone who opens the site (once per tab), on any page except /find.
  // Reduced-motion devices get the gentle variant instead of no snake at all.
  const [intro, setIntro] = useState(() =>
    shouldPlayIntro({ storage: browserSession(), path: location.pathname })
      ? introVariant(prefersReducedMotion())
      : null
  );
  const introDone = useCallback(() => {
    setIntro(null);
    // Hand focus to the sign-in form if that's where they are, unless they already moved focus.
    requestAnimationFrame(() => {
      const a = document.activeElement;
      if (!a || a === document.body || a.classList.contains("intro__skip")) document.getElementById("email")?.focus();
    });
  }, []);

  return (
    <>
      {/* While the intro covers the screen, the page behind it can't take focus or be read out. */}
      <div style={{ display: "contents" }} {...(intro ? { inert: "", "aria-hidden": "true" } : {})}>
        <AppRoutes />
      </div>
      {intro && <SnakeIntro variant={intro} onDone={introDone} />}
    </>
  );
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/login" replace />} />
      <Route path="/find" element={<LocatorPage />} />
      <Route path="/login" element={<LoginRoute />} />
      <Route
        path="/app/welcome"
        element={
          <RequireAuth>
            <Suspense fallback={<div className="arrival" />}>
              <ArrivalPage />
            </Suspense>
          </RequireAuth>
        }
      />
      <Route path="/app" element={<RequireAuth><AppShell /></RequireAuth>}>
        <Route index element={<DashboardPage />} />
        <Route path="facilities" element={<FacilitiesPage />} />
        <Route path="facilities/:id" element={<FacilityDetailPage />} />
        <Route path="redistribution" element={<RedistributionPage />} />
        <Route path="forecast" element={<ForecastPage />} />
        <Route path="alerts" element={<AlertsPage />} />
        <Route path="data-quality" element={<DataQualityPage />} />
        <Route path="sms" element={<SmsSimulatorPage />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
