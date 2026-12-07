import { useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout } from "./components/layout/Layout";
import { CardListSkeleton, StatCardSkeleton } from "./components/ui/Skeleton";
import { AppProvider, useApp } from "./context/AppContext";
import { AutomationPage } from "./pages/AutomationPage";
import { DashboardPage } from "./pages/DashboardPage";
import { FounderDetailPage } from "./pages/FounderDetailPage";
import { FoundersPage } from "./pages/FoundersPage";
import { OutreachPage } from "./pages/OutreachPage";
import { PitchesPage } from "./pages/PitchesPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SettingsPage } from "./pages/SettingsPage";
import { StartupDetailPage } from "./pages/StartupDetailPage";
import { WelcomeOnboardingPage } from "./pages/WelcomeOnboardingPage";

function HomeRoute() {
  const { profile, systemLoading } = useApp();

  if (systemLoading) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <StatCardSkeleton key={i} />
          ))}
        </div>
        <CardListSkeleton count={3} />
      </div>
    );
  }

  if (!profile.id) {
    return <WelcomeOnboardingPage />;
  }

  return <DashboardPage />;
}

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: "auto" });
  }, [pathname]);
  return null;
}

export function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <ScrollToTop />
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<HomeRoute />} />
            <Route path="/welcome" element={<WelcomeOnboardingPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/founders" element={<FoundersPage />} />
            <Route path="/founders/:id" element={<FounderDetailPage />} />
            <Route path="/pitches" element={<PitchesPage />} />
            <Route path="/drafts" element={<PitchesPage />} />
            <Route path="/outreach" element={<OutreachPage />} />
            <Route path="/automation" element={<AutomationPage />} />
            <Route path="/startups/:id" element={<StartupDetailPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppProvider>
  );
}

export default App;
