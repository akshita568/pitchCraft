import {
  ArrowRight,
  Bookmark,
  BookmarkCheck,
  Compass,
  Globe2,
  Linkedin,
  Mail,
  MapPin,
  Search,
  Sparkles,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorState } from "../components/ui/ErrorState";
import { MatchScoreBar } from "../components/ui/MatchScoreBar";
import { PageHeader } from "../components/ui/PageHeader";
import { ProvenanceBadge } from "../components/ui/ProvenanceBadge";
import { CardListSkeleton } from "../components/ui/Skeleton";
import { useApp } from "../context/AppContext";
import type { FounderRecord, ProvenanceLevel } from "../types";

function mapToProvenanceLevel(raw: string | undefined): ProvenanceLevel {
  const cleaned = (raw ?? "").trim().toLowerCase();
  if (cleaned === "verified") return "verified";
  if (cleaned === "publicly_listed" || cleaned === "publicly listed") return "publicly_listed";
  if (cleaned === "missing") return "missing";
  return "unverified";
}

function getContactSummary(founder: FounderRecord): {
  label: string;
  available: boolean;
} {
  if (founder.email) {
    return {
      label: `Email publicly listed (${founder.emailStatus || "listed"})`,
      available: true,
    };
  }
  if (founder.linkedinUrl) {
    return {
      label: "LinkedIn listed · Email not publicly listed",
      available: true,
    };
  }
  return {
    label: "No direct email or LinkedIn publicly listed",
    available: false,
  };
}

function StartupIdentityBadge({
  startupName,
  websiteUrl,
}: {
  startupName?: string;
  websiteUrl?: string | null;
}) {
  const initial = (startupName ?? "S").trim().charAt(0).toUpperCase() || "S";
  const host = websiteUrl
    ? websiteUrl.replace(/^https?:\/\//i, "").replace(/^www\./i, "").split("/")[0]
    : null;

  return (
    <div className="flex items-center gap-2.5">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-forest-50 text-sm font-semibold text-forest-800 ring-1 ring-forest-200">
        {initial}
      </div>
      <div className="min-w-0">
        <p className="text-xs font-semibold text-charcoal-800 truncate">
          {startupName ?? "Startup"}
        </p>
        {host && (
          <p className="inline-flex items-center gap-1 text-[11px] text-charcoal-500 truncate">
            <Globe2 className="h-3 w-3 shrink-0" />
            {host}
          </p>
        )}
      </div>
    </div>
  );
}

export function FoundersPage() {
  const {
    profile,
    founders,
    systemLoading,
    systemError,
    refreshAll,
    toggleFounderShortlist,
    notify,
  } = useApp();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const [query, setQuery] = useState(searchParams.get("q") ?? "");
  const [industry, setIndustry] = useState("All");
  const [location, setLocation] = useState("All");
  const [stage, setStage] = useState("All");
  const [matchStrength, setMatchStrength] = useState<"all" | "strong" | "good" | "other">(
    "all"
  );
  const [savedOnly, setSavedOnly] = useState(searchParams.get("saved") === "1");
  const [pendingShortlistId, setPendingShortlistId] = useState<string | null>(null);

  useEffect(() => {
    setQuery(searchParams.get("q") ?? "");
    if (searchParams.get("saved") === "1") {
      setSavedOnly(true);
    }
  }, [searchParams]);

  const industries = useMemo(
    () => [
      "All",
      ...Array.from(
        new Set(founders.map((f) => f.startupIndustry).filter(Boolean) as string[])
      ).sort(),
    ],
    [founders]
  );

  const locations = useMemo(
    () => [
      "All",
      ...Array.from(new Set(founders.map((f) => f.location).filter(Boolean))).sort(),
    ],
    [founders]
  );

  const stages = useMemo(
    () => [
      "All",
      ...Array.from(
        new Set(founders.map((f) => f.startupStage).filter(Boolean) as string[])
      ).sort(),
    ],
    [founders]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return founders
      .filter((founder) => {
        if (savedOnly && !founder.isShortlisted) return false;
        if (industry !== "All" && founder.startupIndustry !== industry) return false;
        if (location !== "All" && founder.location !== location) return false;
        if (stage !== "All" && founder.startupStage !== stage) return false;

        if (matchStrength !== "all") {
          const score = founder.matchScore ?? 0;
          if (matchStrength === "strong" && score < 75) return false;
          if (matchStrength === "good" && (score < 50 || score >= 75)) return false;
          if (matchStrength === "other" && score >= 50) return false;
        }

        if (!q) return true;
        const haystack = [
          founder.fullName,
          founder.role,
          founder.startupName,
          founder.startupIndustry,
          founder.location,
          founder.bio,
          ...founder.commonalities,
        ]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        return haystack.includes(q);
      })
      .sort((a, b) => (b.matchScore ?? -1) - (a.matchScore ?? -1));
  }, [founders, industry, location, matchStrength, query, savedOnly, stage]);

  const hasActiveFilters =
    Boolean(query.trim()) ||
    industry !== "All" ||
    location !== "All" ||
    stage !== "All" ||
    matchStrength !== "all" ||
    savedOnly;

  const resetFilters = () => {
    setQuery("");
    setIndustry("All");
    setLocation("All");
    setStage("All");
    setMatchStrength("all");
    setSavedOnly(false);
    setSearchParams({});
  };

  const handleToggleSave = async (founderId: string) => {
    setPendingShortlistId(founderId);
    try {
      await toggleFounderShortlist(founderId);
    } catch (err) {
      notify(
        "error",
        "Could not update saved founder",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setPendingShortlistId(null);
    }
  };

  if (systemError) {
    return (
      <ErrorState
        title="Could not load founders"
        description={systemError}
        onRetry={() => void refreshAll()}
      />
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Discover Founders"
        subtitle="Explore verified founders ranked by how well their startup and background fit your profile."
        actions={
          !profile.id ? (
            <Button variant="primary" size="sm" onClick={() => navigate("/")}>
              Upload resume for personal ranking
            </Button>
          ) : (
            <Button
              variant={savedOnly ? "primary" : "outline"}
              size="sm"
              onClick={() => setSavedOnly((prev) => !prev)}
            >
              <BookmarkCheck className="h-4 w-4" />
              Saved only ({founders.filter((f) => f.isShortlisted).length})
            </Button>
          )
        }
      />

      {!profile.id && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-forest-200 bg-forest-50 px-4 py-3 text-xs text-forest-900">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-forest-700" />
            <span>
              Upload your resume or save a profile to unlock personalised match scores and reasons.
            </span>
          </div>
          <Link to="/" className="font-semibold text-forest-800 underline">
            Get started
          </Link>
        </div>
      )}

      {/* Search & Filters */}
      <Card className="space-y-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-charcoal-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search founder, startup, or keyword..."
              aria-label="Search founders"
              className="h-10 w-full rounded-xl border border-border-subtle bg-ivory-50 pl-9 pr-3 text-sm text-charcoal-900 placeholder:text-charcoal-400 focus:border-forest-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-forest-500/15"
            />
          </div>

          <select
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            aria-label="Filter by industry"
            className="h-10 rounded-xl border border-border-subtle bg-white px-3 text-sm text-charcoal-800 focus:border-forest-500 focus:outline-none"
          >
            {industries.map((ind) => (
              <option key={ind} value={ind}>
                {ind === "All" ? "All industries" : ind}
              </option>
            ))}
          </select>

          <select
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            aria-label="Filter by location"
            className="h-10 rounded-xl border border-border-subtle bg-white px-3 text-sm text-charcoal-800 focus:border-forest-500 focus:outline-none"
          >
            {locations.map((loc) => (
              <option key={loc} value={loc}>
                {loc === "All" ? "All locations" : loc}
              </option>
            ))}
          </select>

          <select
            value={stage}
            onChange={(e) => setStage(e.target.value)}
            aria-label="Filter by startup stage"
            className="h-10 rounded-xl border border-border-subtle bg-white px-3 text-sm text-charcoal-800 focus:border-forest-500 focus:outline-none"
          >
            {stages.map((st) => (
              <option key={st} value={st}>
                {st === "All" ? "All stages" : st}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border-subtle pt-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-charcoal-500">Match strength:</span>
            {(
              [
                { id: "all", label: "All" },
                { id: "strong", label: "Strong (75%+)" },
                { id: "good", label: "Good (50%+)" },
                { id: "other", label: "Exploratory (<50%)" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setMatchStrength(opt.id)}
                className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                  matchStrength === opt.id
                    ? "bg-forest-700 text-white"
                    : "bg-ivory-100 text-charcoal-700 hover:bg-ivory-200"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-3 text-xs text-charcoal-500">
            <span>
              Showing <strong className="text-charcoal-900">{filtered.length}</strong> of{" "}
              {founders.length} founders
            </span>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={resetFilters}
                className="font-medium text-forest-700 hover:underline"
              >
                Reset filters
              </button>
            )}
          </div>
        </div>
      </Card>

      {/* Results grid */}
      {systemLoading ? (
        <CardListSkeleton count={4} />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={Compass}
          title="No founders match these filters"
          description="Try widening your industry, location, or match threshold to see more founders."
          action={
            hasActiveFilters ? (
              <Button variant="outline" size="sm" onClick={resetFilters}>
                Clear filters
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {filtered.map((founder) => {
            const contact = getContactSummary(founder);
            const provenance = mapToProvenanceLevel(founder.provenanceStatus);

            return (
              <Card
                key={founder.id}
                className="flex flex-col justify-between space-y-4 transition hover:border-border-strong hover:shadow-elevated"
              >
                <div className="space-y-4">
                  {/* Top row: Startup identity & Save */}
                  <div className="flex items-start justify-between gap-3">
                    <StartupIdentityBadge
                      startupName={founder.startupName}
                      websiteUrl={founder.startupWebsiteUrl}
                    />
                    <Button
                      type="button"
                      variant={founder.isShortlisted ? "primary" : "outline"}
                      size="sm"
                      loading={pendingShortlistId === founder.id}
                      onClick={() => void handleToggleSave(founder.id)}
                    >
                      {founder.isShortlisted ? (
                        <>
                          <BookmarkCheck className="h-3.5 w-3.5" />
                          Saved
                        </>
                      ) : (
                        <>
                          <Bookmark className="h-3.5 w-3.5" />
                          Save founder
                        </>
                      )}
                    </Button>
                  </div>

                  {/* Founder title & metadata */}
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <Link
                        to={`/founders/${founder.id}`}
                        className="text-base font-semibold text-charcoal-900 hover:text-forest-700"
                      >
                        {founder.fullName}
                      </Link>
                      {founder.startupStage && (
                        <Badge variant="outline">{founder.startupStage}</Badge>
                      )}
                    </div>
                    <p className="text-xs font-medium text-charcoal-600">{founder.role}</p>

                    <div className="flex flex-wrap items-center gap-3 pt-0.5 text-xs text-charcoal-500">
                      {founder.startupIndustry && <span>{founder.startupIndustry}</span>}
                      {founder.location && (
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3 w-3" />
                          {founder.location}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Match score & top 2-3 reasons */}
                  {typeof founder.matchScore === "number" && (
                    <div className="rounded-xl border border-border-subtle bg-ivory-50/80 p-3.5 space-y-2.5">
                      <MatchScoreBar score={founder.matchScore} label="Profile alignment" />
                      {founder.commonalities.length > 0 && (
                        <ul className="space-y-1">
                          {founder.commonalities.slice(0, 3).map((reason) => (
                            <li
                              key={reason}
                              className="flex items-start gap-2 text-xs leading-relaxed text-charcoal-700"
                            >
                              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-forest-600" />
                              <span>{reason}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}

                  {/* Contact & Verification status */}
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span
                      className={`inline-flex items-center gap-1.5 ${
                        contact.available ? "text-charcoal-700" : "text-charcoal-500"
                      }`}
                    >
                      {founder.email ? (
                        <Mail className="h-3.5 w-3.5 text-forest-700" />
                      ) : (
                        <Linkedin className="h-3.5 w-3.5 text-charcoal-500" />
                      )}
                      <span>{contact.label}</span>
                    </span>
                    <ProvenanceBadge status={provenance} prefix="Data" />
                  </div>
                </div>

                {/* Actions */}
                <div className="flex items-center justify-between border-t border-border-subtle pt-3">
                  {founder.startupId ? (
                    <Link
                      to={`/startups/${founder.startupId}`}
                      className="text-xs font-medium text-charcoal-500 hover:text-charcoal-800 hover:underline"
                    >
                      Startup profile
                    </Link>
                  ) : (
                    <span />
                  )}
                  <Link
                    to={`/founders/${founder.id}`}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-forest-700 hover:text-forest-800 hover:underline"
                  >
                    View details
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
