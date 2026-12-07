import { useEffect, useRef } from "react";
import {
  Compass,
  LayoutDashboard,
  Mail,
  Send,
  Settings,
  ShieldCheck,
  Sparkles,
  UserCheck,
  X,
} from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";
import { useApp } from "../../context/AppContext";
import { normalizeStatusSlug } from "../../utils/outreachStatus";

interface SidebarProps {
  open: boolean;
  onClose: () => void;
}

export function PitchCraftLogo() {
  return (
    <div className="flex items-center gap-2.5">
      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-forest-700 text-white shadow-sm">
        <svg
          width="17"
          height="17"
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M4 18L10.5 6L15 13.5L20 6"
            stroke="currentColor"
            strokeWidth="2.3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="20" cy="6" r="2.2" fill="currentColor" />
        </svg>
      </div>
      <div>
        <span className="block text-sm font-semibold tracking-tight text-charcoal-900">
          PitchCraft
        </span>
        <span className="block text-[11px] text-charcoal-500">
          Founder outreach workspace
        </span>
      </div>
    </div>
  );
}

export function Sidebar({ open, onClose }: SidebarProps) {
  const { pathname } = useLocation();
  const prevPathRef = useRef(pathname);
  const { drafts, outreach, profile, emailAccountStatus } = useApp();
  const connectedEmail = emailAccountStatus?.active_account?.email ?? null;

  useEffect(() => {
    if (prevPathRef.current !== pathname) {
      prevPathRef.current = pathname;
      onClose();
    }
  }, [pathname, onClose]);

  const reviewCount = drafts.filter((d) => {
    const slug = normalizeStatusSlug(d.status);
    return slug === "draft" || slug === "needs_review";
  }).length;

  const activeOutreachCount = outreach.filter((o) => {
    const slug = normalizeStatusSlug(o.emailStatus);
    return slug !== "archived";
  }).length;

  const navItems = [
    {
      label: "Overview",
      to: "/",
      icon: LayoutDashboard,
      isActive: pathname === "/" || pathname === "/welcome",
      badge: null as number | null,
    },
    {
      label: "Discover Founders",
      to: "/founders",
      icon: Compass,
      isActive: pathname.startsWith("/founders") || pathname.startsWith("/startups"),
      badge: null as number | null,
    },
    {
      label: "My Pitches",
      to: "/pitches",
      icon: Mail,
      isActive: pathname.startsWith("/pitches") || pathname.startsWith("/drafts"),
      badge: reviewCount > 0 ? reviewCount : null,
    },
    {
      label: "Outreach Tracker",
      to: "/outreach",
      icon: Send,
      isActive: pathname.startsWith("/outreach"),
      badge: activeOutreachCount > 0 ? activeOutreachCount : null,
    },
    {
      label: "Automation",
      to: "/automation",
      icon: Sparkles,
      isActive: pathname.startsWith("/automation"),
      badge: null as number | null,
    },
    {
      label: "My Profile",
      to: "/profile",
      icon: UserCheck,
      isActive: pathname.startsWith("/profile"),
      badge: profile.flaggedFields.length > 0 ? profile.flaggedFields.length : null,
    },
    {
      label: "Settings",
      to: "/settings",
      icon: Settings,
      isActive: pathname.startsWith("/settings"),
      badge: null as number | null,
    },
  ];

  const navContent = (
    <div className="flex h-full flex-col justify-between px-3 py-5">
      <div className="space-y-6">
        <div className="flex items-center justify-between px-2">
          <NavLink to="/" onClick={onClose} className="focus:outline-none">
            <PitchCraftLogo />
          </NavLink>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-charcoal-500 hover:bg-ivory-200 lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav aria-label="Main navigation" className="space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={onClose}
                className={`group flex items-center justify-between rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
                  item.isActive
                    ? "bg-forest-50 text-forest-800 shadow-[inset_0_0_0_1px_rgba(29,92,67,0.12)]"
                    : "text-charcoal-600 hover:bg-ivory-100 hover:text-charcoal-900"
                }`}
              >
                <span className="flex items-center gap-3">
                  <Icon
                    className={`h-4 w-4 shrink-0 transition-colors ${
                      item.isActive
                        ? "text-forest-700"
                        : "text-charcoal-400 group-hover:text-charcoal-700"
                    }`}
                  />
                  <span>{item.label}</span>
                </span>
                {item.badge !== null && (
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
                      item.isActive
                        ? "bg-forest-700 text-white"
                        : "bg-ivory-200 text-charcoal-700"
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>
      </div>

      <div className="rounded-xl border border-border-subtle bg-ivory-50 p-3.5">
        <div className="flex items-start gap-2.5">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-forest-700" />
          <div className="space-y-1">
            <p className="text-xs font-semibold text-charcoal-900">
              {connectedEmail ? "OAuth outreach ready" : "Approval-first outreach"}
            </p>
            <p className="text-[11px] leading-relaxed text-charcoal-500">
              {connectedEmail
                ? `Sending authorised via ${connectedEmail}. Explicit approval is required for every pitch.`
                : "Connect Gmail in Settings for verified 1-to-1 outreach, or use safe test previews."}
            </p>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:block lg:w-64 lg:border-r lg:border-border-subtle lg:bg-white">
        {navContent}
      </aside>

      {open && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-charcoal-900/35 backdrop-blur-xs"
            onClick={onClose}
            aria-hidden="true"
          />
          <aside className="relative z-10 h-full w-72 border-r border-border-subtle bg-white shadow-elevated">
            {navContent}
          </aside>
        </div>
      )}
    </>
  );
}
