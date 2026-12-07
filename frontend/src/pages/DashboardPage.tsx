import {
  ArrowRight,
  Bookmark,
  CheckCircle2,
  Compass,
  FileEdit,
  MailCheck,
  Send,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorState } from "../components/ui/ErrorState";
import { MatchScoreBar } from "../components/ui/MatchScoreBar";
import { PageHeader } from "../components/ui/PageHeader";
import { StatCardSkeleton } from "../components/ui/Skeleton";
import { Tooltip } from "../components/ui/Tooltip";
import { useApp } from "../context/AppContext";
import { EMAIL_STATUS_META, formatUtcTimestamp, normalizeStatusSlug } from "../utils/outreachStatus";

function CompanyBadge({ name, website }: { name?: string; website?: string | null }) {
  const initial = (name ?? "S").trim().charAt(0).toUpperCase() || "S";
  const host = website
    ? website.replace(/^https?:\/\//i, "").replace(/^www\./i, "").split("/")[0]
    : null;
  return (
    <div className="flex items-center gap-2">
      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-forest-50 text-xs font-semibold text-forest-800 ring-1 ring-forest-200">
        {initial}
      </span>
      {host && <span className="text-xs text-charcoal-500">{host}</span>}
    </div>
  );
}

export function DashboardPage() {
  const {
    profile,
    founders,
    drafts,
    outreach,
    dashboardStats,
    systemLoading,
    systemError,
    refreshAll,
    toggleFounderShortlist,
  } = useApp();
  const navigate = useNavigate();

  const relevantFounders = useMemo(() => {
    const matched = founders
      .filter((f) => typeof f.matchScore === "number")
      .sort((a, b) => (b.matchScore ?? 0) - (a.matchScore ?? 0));
    if (matched.length > 0) return matched;
    return founders;
  }, [founders]);

  const topFounders = useMemo(() => relevantFounders.slice(0, 3), [relevantFounders]);

  const recentActivity = useMemo(
    () =>
      [...outreach]
        .sort((a, b) => b.lastActivity.localeCompare(a.lastActivity))
        .slice(0, 5),
    [outreach]
  );

  const metrics = useMemo(() => {
    const relevantCount =
      dashboardStats?.strong_matches_count && dashboardStats.strong_matches_count > 0
        ? dashboardStats.strong_matches_count
        : (dashboardStats?.matches_count ?? relevantFounders.length);
    const savedCount =
      dashboardStats?.shortlisted_count ?? founders.filter((f) => f.isShortlisted).length;
    const draftsCount = dashboardStats?.drafts_count ?? drafts.length;
    const awaitingApprovalCount =
      dashboardStats?.needs_review_count ??
      drafts.filter((d) => {
        const slug = normalizeStatusSlug(d.status);
        return slug === "draft" || slug === "needs_review";
      }).length;
    const sentEmailsCount =
      (dashboardStats?.submitted_count ?? 0) > 0
        ? (dashboardStats?.submitted_count ?? 0)
        : (dashboardStats?.test_emails_sent_count ?? 0);

    return [
      {
        label: "Relevant founders",
        value: relevantCount,
        caption: `${dashboardStats?.startups_count ?? 0} startups explored`,
        tooltip:
          "Founders ranked against your saved skills, projects, and startup interests.",
        icon: Compass,
        to: "/founders",
      },
      {
        label: "Saved founders",
        value: savedCount,
        caption: "Shortlisted to reach out",
        tooltip: "Founders you bookmarked while browsing discovery results.",
        icon: Bookmark,
        to: "/founders?saved=1",
      },
      {
        label: "Draft pitches",
        value: draftsCount,
        caption: "Tailored outreach emails",
        tooltip: "Total personalised pitch drafts stored in your workspace.",
        icon: FileEdit,
        to: "/pitches",
      },
      {
        label: "Awaiting approval",
        value: awaitingApprovalCount,
        caption: "Ready for your review",
        tooltip: "Drafts marked as Needs review before you approve or send.",
        icon: UserCheck,
        to: "/pitches?status=needs_review",
      },
      {
        label:
          (dashboardStats?.submitted_count ?? 0) > 0
            ? "Submitted emails"
            : "Sent test emails",
        value: sentEmailsCount,
        caption:
          (dashboardStats?.submitted_count ?? 0) > 0
            ? "Accepted by Gmail API"
            : "Test emails accepted",
        tooltip:
          "Emails confirmed as accepted by your connected provider or SMTP test server. Inbox placement is not tracked.",
        icon: MailCheck,
        to: "/outreach",
      },
    ];
  }, [dashboardStats, drafts, founders, relevantFounders.length]);

  const nextActions = useMemo(() => {
    const actions: Array<{
      title: string;
      description: string;
      cta: string;
      to: string;
    }> = [];

    if (profile.flaggedFields.length > 0) {
      actions.push({
        title: "Confirm flagged resume details",
        description: `${profile.flaggedFields.length} section(s) from your resume need a quick check to improve matching.`,
        cta: "Review profile",
        to: "/profile?review=1",
      });
    }

    const pendingReview = drafts.filter((d) => {
      const slug = normalizeStatusSlug(d.status);
      return slug === "draft" || slug === "needs_review";
    });
    if (pendingReview.length > 0) {
      actions.push({
        title: `Review ${pendingReview.length} pending pitch${pendingReview.length > 1 ? "es" : ""}`,
        description: "Approve or refine your tailored email drafts before testing them.",
        cta: "Open My Pitches",
        to: `/pitches?draftId=${pendingReview[0].id}`,
      });
    }

    const saved = founders.filter((f) => f.isShortlisted);
    if (saved.length > 0 && drafts.length === 0) {
      actions.push({
        title: "Create a pitch for a saved founder",
        description: `You have ${saved.length} saved founder${saved.length > 1 ? "s" : ""}. Turn one into a personalised cold email.`,
        cta: "View founder",
        to: `/founders/${saved[0].id}`,
      });
    }

    actions.push({
      title: "Explore matching startup founders",
      description:
        "Filter curated founders by industry, location, stage, and match strength.",
      cta: "Discover Founders",
      to: "/founders",
    });

    return actions.slice(0, 3);
  }, [drafts, founders, profile.flaggedFields.length]);

  if (systemError) {
    return (
      <ErrorState
        title="Could not load PitchCraft overview"
        description={systemError}
        onRetry={() => void refreshAll()}
      />
    );
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title={`Welcome back${profile.fullName ? `, ${profile.fullName.split(" ")[0]}` : ""}`}
        subtitle="Here is a live summary of your founder matches, saved shortlist, pitch drafts, and safe outreach progress."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={() => navigate("/profile")}>
              Edit profile
            </Button>
            <Button variant="outline" size="sm" onClick={() => navigate("/automation")}>
              <Sparkles className="h-4 w-4" />
              Outreach assistant
            </Button>
            <Button variant="primary" size="sm" onClick={() => navigate("/founders")}>
              <Compass className="h-4 w-4" />
              Discover Founders
            </Button>
          </div>
        }
      />

      {/* 5 real backend metrics */}
      <section aria-label="Workspace metrics">
        {systemLoading ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {Array.from({ length: 5 }).map((_, idx) => (
              <StatCardSkeleton key={idx} />
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {metrics.map((metric) => {
              const Icon = metric.icon;
              return (
                <Link key={metric.label} to={metric.to} className="group block">
                  <Card className="h-full space-y-2.5 transition group-hover:border-forest-500/40 group-hover:shadow-elevated">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-charcoal-600">
                        {metric.label}
                        <Tooltip label={metric.tooltip} />
                      </span>
                      <Icon className="h-4 w-4 shrink-0 text-forest-700" />
                    </div>
                    <p className="text-2xl font-semibold tracking-tight text-charcoal-900 tabular-nums">
                      {metric.value}
                    </p>
                    <p className="text-xs text-charcoal-500">{metric.caption}</p>
                  </Card>
                </Link>
              );
            })}
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Recent Outreach Activity */}
        <Card className="lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-charcoal-900">
                Recent outreach activity
              </h2>
              <p className="text-xs text-charcoal-500">
                Latest status updates across your drafts and test dispatches.
              </p>
            </div>
            <Link
              to="/outreach"
              className="inline-flex items-center gap-1 text-xs font-medium text-forest-700 hover:underline"
            >
              Open tracker
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {recentActivity.length === 0 ? (
            <EmptyState
              icon={Send}
              title="No outreach activity yet"
              description="Open a recommended founder and generate your first personalised pitch to start tracking here."
              action={
                <Button size="sm" onClick={() => navigate("/founders")}>
                  Browse matching founders
                </Button>
              }
            />
          ) : (
            <div className="divide-y divide-border-subtle">
              {recentActivity.map((item) => {
                const slug = normalizeStatusSlug(item.emailStatus);
                const meta = EMAIL_STATUS_META[slug];
                return (
                  <div
                    key={item.id}
                    className="flex flex-col gap-2 py-3.5 first:pt-1 last:pb-1 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          to={`/pitches?draftId=${item.draftId}`}
                          className="text-sm font-semibold text-charcoal-900 hover:text-forest-700 truncate"
                        >
                          {item.contactName}
                        </Link>
                        <span className="text-xs text-charcoal-500">
                          · {item.startupName}
                        </span>
                      </div>
                      <p className="text-xs text-charcoal-600 truncate">
                        {item.emailSubject}
                      </p>
                    </div>

                    <div className="flex items-center gap-3 shrink-0">
                      <Badge variant={meta.badgeVariant}>{meta.shortLabel}</Badge>
                      <span className="text-[11px] text-charcoal-400 tabular-nums">
                        {formatUtcTimestamp(item.lastActivity)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Card>

        {/* Suggested Next Actions */}
        <Card className="space-y-4">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-forest-700" />
            <h2 className="text-base font-semibold text-charcoal-900">
              Suggested next steps
            </h2>
          </div>

          <div className="space-y-3">
            {nextActions.map((action) => (
              <div
                key={action.title}
                className="rounded-xl border border-border-subtle bg-ivory-50 p-3.5 space-y-2"
              >
                <div className="flex items-start gap-2">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-forest-700" />
                  <div className="space-y-1">
                    <p className="text-xs font-semibold text-charcoal-900">
                      {action.title}
                    </p>
                    <p className="text-xs leading-relaxed text-charcoal-500">
                      {action.description}
                    </p>
                  </div>
                </div>
                <div className="pl-6">
                  <Link
                    to={action.to}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-forest-700 hover:underline"
                  >
                    {action.cta}
                    <ArrowRight className="h-3 w-3" />
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Top Founder Recommendations Preview */}
      <section className="space-y-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-charcoal-900">
              Top matching founders
            </h2>
            <p className="text-xs text-charcoal-500">
              Ranked using your saved technical skills, projects, and domain interests.
            </p>
          </div>
          <Link
            to="/founders"
            className="inline-flex items-center gap-1 text-xs font-medium text-forest-700 hover:underline"
          >
            See all founders
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {topFounders.length === 0 ? (
          <EmptyState
            icon={Compass}
            title="No founder recommendations yet"
            description="Make sure your profile is saved so PitchCraft can score relevant founders."
            action={
              <Button size="sm" onClick={() => navigate("/profile")}>
                Complete my profile
              </Button>
            }
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {topFounders.map((founder) => (
              <Card key={founder.id} className="flex flex-col justify-between space-y-4">
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <CompanyBadge
                      name={founder.startupName}
                      website={founder.startupWebsiteUrl}
                    />
                    <button
                      type="button"
                      onClick={() => void toggleFounderShortlist(founder.id)}
                      aria-label={
                        founder.isShortlisted ? "Remove saved founder" : "Save founder"
                      }
                      className={`rounded-lg border px-2 py-1 text-xs font-medium transition ${
                        founder.isShortlisted
                          ? "border-forest-200 bg-forest-50 text-forest-800"
                          : "border-border-subtle bg-white text-charcoal-600 hover:bg-ivory-100"
                      }`}
                    >
                      {founder.isShortlisted ? "Saved" : "Save"}
                    </button>
                  </div>

                  <div>
                    <Link
                      to={`/founders/${founder.id}`}
                      className="text-sm font-semibold text-charcoal-900 hover:text-forest-700"
                    >
                      {founder.fullName}
                    </Link>
                    <p className="text-xs text-charcoal-500">
                      {founder.role} · {founder.startupName}
                    </p>
                  </div>

                  {typeof founder.matchScore === "number" && (
                    <MatchScoreBar score={founder.matchScore} />
                  )}

                  {founder.commonalities.length > 0 && (
                    <p className="text-xs leading-relaxed text-charcoal-600 line-clamp-2">
                      {founder.commonalities[0]}
                    </p>
                  )}
                </div>

                <Link
                  to={`/founders/${founder.id}`}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-forest-700 hover:underline"
                >
                  View founder &amp; pitch
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </Card>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
