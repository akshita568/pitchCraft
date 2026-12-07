import { useCallback, useState } from "react";
import { Outlet } from "react-router-dom";
import { useApp } from "../../context/AppContext";
import { ToastViewport } from "../ui/Toast";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";

export function Layout() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const { toasts, dismissToast } = useApp();
  const handleCloseMenu = useCallback(() => setMobileMenuOpen(false), []);

  return (
    <div className="min-h-screen bg-ivory-50 text-charcoal-900">
      <Sidebar open={mobileMenuOpen} onClose={handleCloseMenu} />

      <div className="flex min-h-screen flex-col lg:pl-64">
        <TopBar onOpenMobileMenu={() => setMobileMenuOpen(true)} />
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet />
        </main>
      </div>

      <ToastViewport toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}
