import { Fragment, useMemo, useState } from "react";
import {
  Archive,
  CalendarClock,
  ChevronDown,
  ChevronUp,
  Clock,
  Info,
  MessageSquarePlus,
  Search,
  Send,
  Sparkles,
  XCircle,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorState } from "../components/ui/ErrorState";
import { PageHeader } from "../components/ui/PageHeader";
import { CardListSkeleton } from "../components/ui/Skeleton";
import { useApp } from "../context/AppContext";
import type { DraftStatus, OutreachRecord } from "../types";
import {
  EMAIL_STATUS_META,
  formatUtcTimestamp,
  normalizeStatusSlug,
  OUTREACH_STAGE_ORDER,
} from "../utils/outreachStatus";

export function OutreachPage() {
  const {
    outreach,
    systemLoading,
    systemError,
    refreshAll,
    updateOutreachStatus,
    addOutreachFollowUpNote,
    bulkOrganizeRecords,
    generateFollowup,
    dismissFollowup,
    notify,
  } = useApp();
  const navigate = useNavigate();

  const [query, setQuery] = useState("");
  const [stageFilter, setStageFilter] = useState<string>("all");
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [noteInputs, setNoteInputs] = useState<Record<string, string>>({});
  const [savingNoteId, setSavingNoteId] = useState<string | null>(null);
  const [archiveTarget, setArchiveTarget] = useState<OutreachRecord | null>(null);
  const [archiving, setArchiving] = useState(false);

  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [bulkArchiveConfirm, setBulkArchiveConfirm] = useState(false);
  const [bulkBusy, setBulkBusy] = useState(false);

  const [followupBusyId, setFollowupBusyId] = useState<string | null>(null);

  const stageCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const stage of OUTREACH_STAGE_ORDER) {
      counts[stage] = 0;
    }
    for (const rec of outreach) {
      const slug = normalizeStatusSlug(rec.emailStatus);
      counts[slug] = (counts[slug] ?? 0) + 1;
    }
    return counts;
  }, [outreach]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return outreach
      .filter((rec) => {
        const slug = normalizeStatusSlug(rec.emailStatus);
        if (stageFilter === "all") {
          if (slug === "archived") return false;
        } else if (slug !== stageFilter) {
          return false;
        }
        if (!q) return true;
        return [rec.contactName, rec.startupName, rec.emailSubject, rec.notes]
          .join(" ")
          .toLowerCase()
          .includes(q);
      })
      .sort((a, b) => b.lastActivity.localeCompare(a.lastActivity));
  }, [outreach, query, stageFilter]);

  const manualStageOptions = OUTREACH_STAGE_ORDER.filter(
    (s) => EMAIL_STATUS_META[s].manualSelectable
  );

  const toggleSelect = (draftId: number) => {
    setSelectedIds((prev) =>
      prev.includes(draftId) ? prev.filter((id) => id !== draftId) : [...prev, draftId]
    );
  };

  const toggleSelectAllVisible = () => {
    const visibleIds = filtered.map((r) => Number(r.draftId));
    const allSelected = visibleIds.length > 0 && visibleIds.every((id) => selectedIds.includes(id));
    setSelectedIds(allSelected ? [] : visibleIds);
  };

  const handleBulkAction = async (target: DraftStatus) => {
    if (selectedIds.length === 0) return;
    setBulkBusy(true);
    try {
      await bulkOrganizeRecords(selectedIds, target);
      setSelectedIds([]);
      setBulkArchiveConfirm(false);
    } catch (err) {
      notify(
        "error",
        "Bulk organization failed",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setBulkBusy(false);
    }
  };

  const handleStatusChange = async (rec: OutreachRecord, nextStatus: DraftStatus) => {
    if (nextStatus === "archived") {
      setArchiveTarget(rec);
      return;
    }
    try {
      await updateOutreachStatus(rec.draftId, { status: nextStatus });
    } catch (err) {
      notify(
        "error",
        "Could not update stage",
        err instanceof Error ? err.message : undefined
      );
    }
  };

  const handleAddNote = async (rec: OutreachRecord) => {
    const text = (noteInputs[rec.draftId] ?? "").trim();
    if (!text) return;
    setSavingNoteId(rec.draftId);
    try {
      await addOutreachFollowUpNote(rec.draftId, text);
      setNoteInputs((prev) => ({ ...prev, [rec.draftId]: "" }));
    } catch (err) {
      notify(
        "error",
        "Could not save note",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setSavingNoteId(null);
    }
  };

  const handleCreateFollowup = async (rec: OutreachRecord) => {
    setFollowupBusyId(rec.draftId);
    try {
      const created = await generateFollowup(rec.draftId);
      navigate(`/pitches?draftId=${created.id}`);
    } catch (err) {
      notify(
        "error",
        "Could not create follow-up",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setFollowupBusyId(null);
    }
  };

  const handleCancelFollowup = async (rec: OutreachRecord) => {
    setFollowupBusyId(rec.draftId);
    try {
      await dismissFollowup(rec.draftId);
    } catch (err) {
      notify(
        "error",
        "Could not cancel follow-up",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setFollowupBusyId(null);
    }
  };

  const confirmArchive = async () => {
    if (!archiveTarget) return;
    setArchiving(true);
    try {
      await updateOutreachStatus(archiveTarget.draftId, { status: "archived" });
      setArchiveTarget(null);
    } catch (err) {
      notify(
        "error",
        "Could not archive record",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setArchiving(false);
    }
  };

  if (systemError) {
    return (
      <ErrorState
        title="Could not load outreach workspace"
        description={systemError}
        onRetry={() => void refreshAll()}
      />
    );
  }

  if (systemLoading && outreach.length === 0) {
    return <CardListSkeleton count={4} />;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Outreach Workspace"
        subtitle="Organize pitches cleanly in bulk while ensuring every first contact and follow-up gets your individual review before sending."
        actions={
          <Button variant="outline" size="sm" onClick={() => navigate("/automation")}>
            <Sparkles className="h-4 w-4" />
            Outreach assistant
          </Button>
        }
      />

      <div className="flex items-start gap-2.5 rounded-xl border border-border-subtle bg-white px-4 py-3 text-xs leading-relaxed text-charcoal-600">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-forest-700" />
        <p>
          Bulk actions let you triage records (Needs review, Follow-up due, Archived),{" "}
          <strong>never approve or bulk-send</strong>.{" "}
          <strong>Submitted</strong> confirms mail-provider acceptance only; actual opens and
          replies are not automatically tracked.
        </p>
      </div>

      {/* Stage Filter Strip */}
      <Card className="space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 max-w-md">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-charcoal-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search founder, startup, subject, or notes..."
              aria-label="Search outreach records"
              className="h-9 w-full rounded-xl border border-border-subtle bg-ivory-50 pl-9 pr-3 text-sm text-charcoal-900 focus:border-forest-500 focus:bg-white focus:outline-none"
            />
          </div>
          <span className="text-xs text-charcoal-500">
            Showing <strong className="text-charcoal-900">{filtered.length}</strong> record
            {filtered.length === 1 ? "" : "s"}
          </span>
        </div>

        <div className="flex flex-wrap gap-2 border-t border-border-subtle pt-3">
          <button
            type="button"
            onClick={() => setStageFilter("all")}
            className={`rounded-full px-3 py-1 text-xs font-medium transition ${
              stageFilter === "all"
                ? "bg-forest-700 text-white"
                : "bg-ivory-100 text-charcoal-700 hover:bg-ivory-200"
            }`}
          >
            Active ({outreach.length - (stageCounts.archived ?? 0)})
          </button>

          {OUTREACH_STAGE_ORDER.map((stage) => {
            const meta = EMAIL_STATUS_META[stage];
            const displayLabel =
              stage === "approved"
                ? "Ready to send"
                : stage === "submitted"
                  ? "Sent"
                  : meta.shortLabel;
            return (
              <button
                key={stage}
                type="button"
                onClick={() => setStageFilter(stage)}
                className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                  stageFilter === stage
                    ? "bg-forest-700 text-white"
                    : "bg-ivory-100 text-charcoal-700 hover:bg-ivory-200"
                }`}
              >
                {displayLabel} ({stageCounts[stage] ?? 0})
              </button>
            );
          })}
        </div>

        {selectedIds.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-forest-200 bg-forest-50 px-4 py-2.5 text-xs">
            <span className="font-semibold text-forest-900">
              {selectedIds.length} selected for organization
            </span>
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                loading={bulkBusy}
                onClick={() => void handleBulkAction("needs_review")}
              >
                Mark Needs review
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                loading={bulkBusy}
                onClick={() => void handleBulkAction("follow_up_due")}
              >
                Mark Follow-up due
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                loading={bulkBusy}
                onClick={() => setBulkArchiveConfirm(true)}
              >
                Archive selected
              </Button>
            </div>
          </div>
        )}
      </Card>

      {filtered.length === 0 ? (
        <EmptyState
          icon={Send}
          title="No outreach records in this stage"
          description="Run the outreach assistant or open a founder profile to prepare a pitch."
          action={
            <Button size="sm" onClick={() => navigate("/pitches")}>
              Go to My Pitches
            </Button>
          }
        />
      ) : (
        <Card className="overflow-hidden p-0">
          <div className="hidden lg:block overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border-subtle bg-ivory-50 text-[11px] font-semibold uppercase tracking-wider text-charcoal-500">
                <tr>
                  <th className="w-9 px-3 py-3">
                    <input
                      type="checkbox"
                      aria-label="Select all visible rows"
                      checked={
                        filtered.length > 0 &&
                        filtered.every((r) => selectedIds.includes(Number(r.draftId)))
                      }
                      onChange={toggleSelectAllVisible}
                      className="h-3.5 w-3.5 rounded border-border-strong text-forest-700"
                    />
                  </th>
                  <th className="px-3 py-3">Founder</th>
                  <th className="px-3 py-3">Company</th>
                  <th className="px-3 py-3">Subject</th>
                  <th className="px-3 py-3">Stage</th>
                  <th className="px-3 py-3">Update stage</th>
                  <th className="px-3 py-3">Activity</th>
                  <th className="px-3 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {filtered.map((rec) => {
                  const slug = normalizeStatusSlug(rec.emailStatus);
                  const meta = EMAIL_STATUS_META[slug];
                  const isExpanded = expandedId === rec.id;
                  const draftNumericId = Number(rec.draftId);
                  const isChecked = selectedIds.includes(draftNumericId);

                  return (
                    <Fragment key={rec.id}>
                      <tr className="hover:bg-ivory-50/70 transition">
                        <td className="px-3 py-3">
                          <input
                            type="checkbox"
                            aria-label={`Select ${rec.contactName}`}
                            checked={isChecked}
                            onChange={() => toggleSelect(draftNumericId)}
                            className="h-3.5 w-3.5 rounded border-border-strong text-forest-700"
                          />
                        </td>
                        <td className="px-3 py-3">
                          <div className="flex flex-wrap items-center gap-1">
                            <Link
                              to={`/founders/${rec.founderId}`}
                              className="font-semibold text-charcoal-900 hover:text-forest-700"
                            >
                              {rec.contactName}
                            </Link>
                            {rec.isFollowup && <Badge variant="neutral">Follow-up</Badge>}
                          </div>
                          {rec.founderRole && (
                            <p className="text-[11px] text-charcoal-500 max-w-[140px] truncate">{rec.founderRole}</p>
                          )}
                        </td>
                        <td className="px-3 py-3 text-charcoal-700 max-w-[115px] truncate">{rec.startupName}</td>
                        <td className="px-3 py-3 max-w-[155px]">
                          <Link
                            to={`/pitches?draftId=${rec.draftId}`}
                            className="block truncate text-charcoal-800 hover:text-forest-700 hover:underline"
                          >
                            {rec.emailSubject}
                          </Link>
                        </td>
                        <td className="px-3 py-3 whitespace-nowrap">
                          <Badge variant={meta.badgeVariant}>
                            {slug === "approved" ? "Ready to send" : slug === "submitted" ? "Sent" : meta.shortLabel}
                          </Badge>
                        </td>
                        <td className="px-3 py-3">
                          <select
                            aria-label={`Change stage for ${rec.contactName}`}
                            value={slug}
                            onChange={(e) =>
                              void handleStatusChange(rec, e.target.value as DraftStatus)
                            }
                            className="h-8 max-w-[115px] rounded-lg border border-border-subtle bg-white px-2 text-xs text-charcoal-800"
                          >
                            {slug === "test_sent" && (
                              <option value="test_sent" disabled>
                                Test sent (Sandbox)
                              </option>
                            )}
                            {slug === "sending" && (
                              <option value="sending" disabled>
                                Sending...
                              </option>
                            )}
                            {slug === "submitted" && (
                              <option value="submitted" disabled>
                                Sent (Provider confirmed)
                              </option>
                            )}
                            {slug === "failed" && (
                              <option value="failed" disabled>
                                Failed (Open pitch to retry)
                              </option>
                            )}
                            {manualStageOptions.map((opt) => (
                              <option key={opt} value={opt}>
                                {EMAIL_STATUS_META[opt].shortLabel}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="px-3 py-3 text-charcoal-500 tabular-nums space-y-0.5 whitespace-nowrap">
                          <div>
                            {rec.dateSubmitted
                              ? `Sent ${formatUtcTimestamp(rec.dateSubmitted)}`
                              : rec.dateTestSent
                                ? `Tested ${formatUtcTimestamp(rec.dateTestSent)}`
                                : `Updated ${formatUtcTimestamp(rec.lastActivity)}`}
                          </div>
                          {rec.followupStatus === "suggested" && rec.suggestedFollowupAt && (
                            <div className="inline-flex items-center gap-1 text-[11px] font-medium text-forest-700">
                              <CalendarClock className="h-3 w-3" />
                              Follow-up suggested {formatUtcTimestamp(rec.suggestedFollowupAt).slice(0, 10)}
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-3 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-1.5">
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              onClick={() =>
                                setExpandedId(isExpanded ? null : rec.id)
                              }
                            >
                              {isExpanded ? (
                                <>
                                  <ChevronUp className="h-3.5 w-3.5" />
                                  Hide
                                </>
                              ) : (
                                <>
                                  <ChevronDown className="h-3.5 w-3.5" />
                                  Timeline
                                </>
                              )}
                            </Button>
                            {slug !== "archived" && (
                              <Button
                                type="button"
                                variant="ghost"
                                size="sm"
                                aria-label="Archive record"
                                onClick={() => setArchiveTarget(rec)}
                              >
                                <Archive className="h-3.5 w-3.5" />
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>

                      {isExpanded && (
                        <tr className="bg-ivory-50/70">
                          <td colSpan={8} className="px-6 py-4">
                            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                              <div className="space-y-2.5">
                                <p className="flex items-center gap-1.5 text-xs font-semibold text-charcoal-800">
                                  <Clock className="h-3.5 w-3.5 text-forest-700" />
                                  Activity timeline
                                </p>
                                {rec.timeline.length === 0 ? (
                                  <p className="text-xs text-charcoal-500">
                                    No timeline events recorded yet.
                                  </p>
                                ) : (
                                  <ul className="space-y-2">
                                    {rec.timeline.map((ev) => (
                                      <li
                                        key={ev.id}
                                        className="rounded-lg border border-border-subtle bg-white px-3 py-2 text-xs"
                                      >
                                        <div className="flex items-center justify-between gap-2">
                                          <span className="font-semibold text-charcoal-800 capitalize">
                                            {ev.eventType.replace(/_/g, " ")}
                                          </span>
                                          <span className="text-[11px] text-charcoal-400 tabular-nums">
                                            {formatUtcTimestamp(ev.eventTimestamp)}
                                          </span>
                                        </div>
                                        {ev.smtpResult && (
                                          <p className="mt-0.5 text-[11px] text-charcoal-600">
                                            {ev.smtpResult}
                                          </p>
                                        )}
                                        {ev.notes && ev.notes.trim() !== (ev.smtpResult ?? "").trim() && (
                                          <p className="mt-0.5 text-[11px] text-charcoal-600">
                                            {ev.notes}
                                          </p>
                                        )}
                                      </li>
                                    ))}
                                  </ul>
                                )}
                              </div>

                              <div className="space-y-3">
                                {rec.lastSendError && (
                                  <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
                                    <strong>Send error:</strong> {rec.lastSendError}{" "}
                                    <Link
                                      to={`/pitches?draftId=${rec.draftId}`}
                                      className="font-semibold underline ml-1"
                                    >
                                      Open editor to retry
                                    </Link>
                                  </div>
                                )}
                                {rec.providerMessageId && (
                                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
                                    <strong>Provider submission ID:</strong>{" "}
                                    <code className="font-mono">{rec.providerMessageId}</code>
                                    {rec.senderEmailUsed ? ` · From ${rec.senderEmailUsed}` : ""}
                                  </div>
                                )}

                                {/* Follow-up Assistant Controls */}
                                {(slug === "submitted" || slug === "follow_up_due") && !rec.isFollowup && (
                                  <div className="rounded-lg border border-border-subtle bg-white p-3 space-y-2 text-xs">
                                    <p className="flex items-center gap-1.5 font-semibold text-charcoal-900">
                                      <CalendarClock className="h-3.5 w-3.5 text-forest-700" />
                                      Follow-up assistance
                                    </p>
                                    {rec.followupStatus === "canceled" ? (
                                      <p className="text-charcoal-500">
                                        Follow-up canceled — no repeated follow-up will be generated.
                                      </p>
                                    ) : rec.followupStatus === "sent" ? (
                                      <p className="text-forest-800 font-medium">
                                        Follow-up submitted. Repeated follow-ups are blocked.
                                      </p>
                                    ) : rec.followupStatus === "draft_created" ? (
                                      <p className="text-charcoal-700">
                                        A follow-up draft already exists in Needs review.
                                      </p>
                                    ) : (
                                      <div className="space-y-2">
                                        <p className="text-charcoal-600">
                                          {rec.suggestedFollowupAt
                                            ? `Suggested follow-up date: ${formatUtcTimestamp(rec.suggestedFollowupAt).slice(0, 10)}. `
                                            : ""}
                                          Drafts always open in Needs review and require your explicit approval.
                                        </p>
                                        <div className="flex flex-wrap gap-2">
                                          <Button
                                            type="button"
                                            variant="primary"
                                            size="sm"
                                            loading={followupBusyId === rec.draftId}
                                            onClick={() => void handleCreateFollowup(rec)}
                                          >
                                            <Sparkles className="h-3.5 w-3.5" />
                                            Create follow-up draft
                                          </Button>
                                          <Button
                                            type="button"
                                            variant="outline"
                                            size="sm"
                                            loading={followupBusyId === rec.draftId}
                                            onClick={() => void handleCancelFollowup(rec)}
                                          >
                                            <XCircle className="h-3.5 w-3.5" />
                                            Cancel follow-up
                                          </Button>
                                        </div>
                                      </div>
                                    )}
                                  </div>
                                )}

                                <p className="flex items-center gap-1.5 text-xs font-semibold text-charcoal-800">
                                  <MessageSquarePlus className="h-3.5 w-3.5 text-forest-700" />
                                  Add follow-up note
                                </p>
                                <div className="flex gap-2">
                                  <input
                                    type="text"
                                    value={noteInputs[rec.draftId] ?? ""}
                                    onChange={(e) =>
                                      setNoteInputs((prev) => ({
                                        ...prev,
                                        [rec.draftId]: e.target.value,
                                      }))
                                    }
                                    placeholder="e.g., Follow up next Tuesday if no reply"
                                    className="h-9 flex-1 rounded-lg border border-border-subtle bg-white px-3 text-xs"
                                  />
                                  <Button
                                    type="button"
                                    variant="primary"
                                    size="sm"
                                    loading={savingNoteId === rec.draftId}
                                    disabled={!(noteInputs[rec.draftId] ?? "").trim()}
                                    onClick={() => void handleAddNote(rec)}
                                  >
                                    Save note
                                  </Button>
                                </div>
                                {rec.notes && (
                                  <div className="rounded-lg border border-border-subtle bg-white p-3 text-xs text-charcoal-700 whitespace-pre-wrap">
                                    {rec.notes}
                                  </div>
                                )}
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Mobile View */}
          <div className="divide-y divide-border-subtle lg:hidden">
            {filtered.map((rec) => {
              const slug = normalizeStatusSlug(rec.emailStatus);
              const meta = EMAIL_STATUS_META[slug];
              return (
                <div key={rec.id} className="p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <Link
                        to={`/founders/${rec.founderId}`}
                        className="text-sm font-semibold text-charcoal-900"
                      >
                        {rec.contactName}
                      </Link>
                      <p className="text-xs text-charcoal-500">{rec.startupName}</p>
                    </div>
                    <Badge variant={meta.badgeVariant}>{meta.shortLabel}</Badge>
                  </div>
                  <Link
                    to={`/pitches?draftId=${rec.draftId}`}
                    className="block text-xs font-medium text-forest-700 hover:underline"
                  >
                    {rec.emailSubject}
                  </Link>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] text-charcoal-500">
                      {formatUtcTimestamp(rec.lastActivity)}
                    </span>
                    <Link
                      to={`/pitches?draftId=${rec.draftId}`}
                      className="text-xs font-semibold text-forest-700 hover:underline"
                    >
                      Open pitch →
                    </Link>
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      )}

      <ConfirmDialog
        open={Boolean(archiveTarget)}
        title="Archive this outreach record?"
        description="It will move to your Archived stage filter and stay safely preserved in your workspace history."
        confirmLabel="Archive"
        loading={archiving}
        onConfirm={() => void confirmArchive()}
        onCancel={() => setArchiveTarget(null)}
      />

      <ConfirmDialog
        open={bulkArchiveConfirm}
        title={`Archive ${selectedIds.length} selected pitch(es)?`}
        description="Selected items move to Archived out of your active outreach workspace."
        confirmLabel="Archive selected"
        loading={bulkBusy}
        onConfirm={() => void handleBulkAction("archived")}
        onCancel={() => setBulkArchiveConfirm(false)}
      />
    </div>
  );
}
