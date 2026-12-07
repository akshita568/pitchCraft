import { useState, type FormEvent } from "react";
import { Menu, Search, Sparkles, User } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import { useApp } from "../../context/AppContext";
import { PitchCraftLogo } from "./Sidebar";

interface TopBarProps {
  onOpenMobileMenu: () => void;
}

export function TopBar({ onOpenMobileMenu }: TopBarProps) {
  const { profile, isRecomputingMatches } = useApp();
  const [query, setQuery] = useState("");
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const hasProfile = Boolean(profile.id);
  const showQuickSearch = hasProfile || pathname !== "/";

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) {
      navigate("/founders");
      return;
    }
    navigate(`/founders?q=${encodeURIComponent(trimmed)}`);
  };

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-border-subtle bg-white/95 px-4 backdrop-blur sm:px-6 lg:px-8">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-border-subtle text-charcoal-700 hover:bg-ivory-100 lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="lg:hidden">
          <PitchCraftLogo />
        </div>

        {showQuickSearch && (
          <form
            onSubmit={handleSearch}
            className="hidden sm:flex sm:w-80 md:w-96 items-center relative"
          >
            <Search className="pointer-events-none absolute left-3 h-4 w-4 text-charcoal-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search founders, startups, or industries..."
              aria-label="Search founders, startups, or industries"
              className="h-9 w-full rounded-xl border border-border-subtle bg-ivory-50 pl-9 pr-3 text-sm text-charcoal-800 placeholder:text-charcoal-400 transition focus:border-forest-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-forest-500/15"
            />
          </form>
        )}
      </div>

      <div className="flex items-center gap-2.5">
        {isRecomputingMatches && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-forest-100 bg-forest-50 px-3 py-1 text-xs font-medium text-forest-800">
            <Sparkles className="h-3.5 w-3.5 animate-pulse" />
            Updating matches...
          </span>
        )}

        <button
          type="button"
          onClick={() => navigate("/profile")}
          className="inline-flex items-center gap-2 rounded-xl border border-border-subtle bg-ivory-50 px-3 py-1.5 text-xs font-medium text-charcoal-800 transition hover:bg-ivory-100"
        >
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-forest-700 text-[11px] font-semibold text-white">
            {profile.fullName ? (
              profile.fullName
                .split(" ")
                .slice(0, 2)
                .map((part) => part[0]?.toUpperCase() ?? "")
                .join("")
            ) : (
              <User className="h-3.5 w-3.5" />
            )}
          </span>
          <span className="hidden sm:inline max-w-[140px] truncate">
            {profile.fullName || "Upload resume"}
          </span>
        </button>
      </div>
    </header>
  );
}
