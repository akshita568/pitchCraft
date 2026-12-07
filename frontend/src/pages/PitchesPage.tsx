import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Archive,
  ArrowLeft,
  CheckCircle2,
  Compass,
  FileEdit,
  FlaskConical,
  Link2,
  Mail,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  Send,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { EmptyState } from "../components/ui/EmptyState";
import { PageHeader } from "../components/ui/PageHeader";
import { ProvenanceBadge } from "../components/ui/ProvenanceBadge";
import { CardListSkeleton } from "../components/ui/Skeleton";
import { useApp } from "../context/AppContext";
import type { EmailDraft, ProvenanceLevel, RealEmailSendResult } from "../types";
import {
  EMAIL_STATUS_META,
  formatUtcTimestamp,
  normalizeStatusSlug,
} from "../utils/outreachStatus";

const TONE_OPTIONS: EmailDraft["tone"][] = [
  "Concise Founder Note",
  "Project Hook",
  "Product Feedback",
];

function getRecipientVerificationInfo(
  draft: EmailDraft,
  allowedList: string[]
): {
  status: ProvenanceLevel;
  label: string;
  eligibleForRealSend: boolean;
} {
  if (!draft.founderEmail) {
    return { status: "missing", label: "Not listed", eligibleForRealSend: false };
  }
  const st = (draft.founderEmailStatus ?? "").trim().toLowerCase();
  const allowed = new Set(allowedList.map((s) => s.toLowerCase()));
  const eligible = allowed.has(st) || st === "verified";

  if (st === "provider_verified" || st === "verified") {
    return { status: "verified", label: "Provider verified", eligibleForRealSend: true };
  }
  if (st === "publicly_listed") {
    return { status: "publicly_listed", label: "Publicly listed", eligibleForRealSend: true };
  }
  if (st === "invalid") {
    return { status: "missing", label: "Invalid address", eligibleForRealSend: false };
  }
  return {
    status: "unverified",
    label: st ? st.replace(/_/g, " ") : "Unverified",
    eligibleForRealSend: eligible,
  };
}

function countWords(text: string): number {
  return text.trim().split(/\s+/).filter(Boolean).length;
}

export function PitchesPage() {
  const {
    drafts,
    founders,
    configStatus,
    emailAccountStatus,
    systemLoading,
    createDraftForFounder,
    updateDraft,
    regenerateDraft,
    deleteDraft,
    approveDraft,
    sendRealDraftEmail,
    retryFailedDraftEmail,
    sendTestDraftEmail,
    notify,
  } = useApp();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const selectedId = searchParams.get("draftId");
  const initialStatusFilter = searchParams.get("status") ?? "all";

  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>(initialStatusFilter);
  const [sortBy, setSortBy] = useState<"updated" | "created" | "founder">("updated");

  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [tone, setTone] = useState<EmailDraft["tone"]>("Concise Founder Note");

  const [saving, setSaving] = useState(false);
  const [approving, setApproving] = useState(false);
  const [regeneratingId, setRegeneratingId] = useState<string | null>(null);
  const [sendingReal, setSendingReal] = useState(false);
  const [confirmRealSendOpen, setConfirmRealSendOpen] = useState(false);
  const [realSendResult, setRealSendResult] = useState<RealEmailSendResult | null>(null);
  const [realSendError, setRealSendError] = useState<string | null>(null);

  const [sendingTest, setSendingTest] = useState(false);
  const [lastTestResult, setLastTestResult] = useState<{
    deliveryMode: "smtp" | "simulated";
    recipientEmail: string;
    message: string;
  } | null>(null);

  const [archiveTarget, setArchiveTarget] = useState<EmailDraft | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<EmailDraft | null>(null);
  const [confirmBusy, setConfirmBusy] = useState(false);

  const [newFounderId, setNewFounderId] = useState("");
  const [creatingNew, setCreatingNew] = useState(false);

  const selectedDraft = useMemo(
    () => (selectedId ? drafts.find((d) => d.id === selectedId) ?? null : null),
    [drafts, selectedId]
  );

  useEffect(() => {
    if (selectedDraft) {
      setSubject(selectedDraft.subject);
      setBody(selectedDraft.body);
      setTone(selectedDraft.tone);
      setLastTestResult(null);
      setRealSendResult(null);
      setRealSendError(null);
    }
  }, [selectedDraft?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const filteredDrafts = useMemo(() => {
    const q = query.trim().toLowerCase();
    return drafts
      .filter((d) => {
        const slug = normalizeStatusSlug(d.status);
        if (statusFilter === "all") {
          if (slug === "archived") return false;
        } else if (slug !== statusFilter) {
          return false;
        }
        if (!q) return true;
        return [d.founderName, d.startupName, d.subject, d.body]
          .join(" ")
          .toLowerCase()
          .includes(q);
      })
      .sort((a, b) => {
        if (sortBy === "founder") return a.founderName.localeCompare(b.founderName);
        if (sortBy === "created") return b.createdAt.localeCompare(a.createdAt);
        return b.updatedAt.localeCompare(a.updatedAt);
      });
  }, [drafts, query, sortBy, statusFilter]);

  const openDraft = (draftId: string) => {
    setSearchParams({ draftId });
  };

  const closeEditor = () => {
    setSearchParams({});
  };

  const handleSave = async (nextStatus?: "draft" | "needs_review") => {
    if (!selectedDraft) return;
    if (!subject.trim() || !body.trim()) {
      notify("warning", "Subject and message body cannot be empty");
      return;
    }
    setSaving(true);
    try {
      await updateDraft(selectedDraft.id, {
        subject: subject.trim(),
        body: body.trim(),
        ...(nextStatus ? { status: nextStatus } : {}),
      });
      notify(
        "success",
        nextStatus === "needs_review" ? "Marked Needs review" : "Pitch edits saved"
      );
    } catch (err) {
      notify(
        "error",
        "Could not save changes",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setSaving(false);
    }
  };

  const handleApprove = async () => {
    if (!selectedDraft) return;
    if (!subject.trim() || !body.trim()) {
      notify("warning", "Subject and message body cannot be empty");
      return;
    }
    setApproving(true);
    try {
      if (subject.trim() !== selectedDraft.subject || body.trim() !== selectedDraft.body) {
        await updateDraft(selectedDraft.id, {
          subject: subject.trim(),
          body: body.trim(),
        });
      }
      await approveDraft(selectedDraft.id);
    } catch (err) {
      notify(
        "error",
        "Could not approve pitch",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setApproving(false);
    }
  };

  const executeRealSend = async () => {
    if (!selectedDraft) return;
    setSendingReal(true);
    setRealSendError(null);
    try {
      const isRetry = normalizeStatusSlug(selectedDraft.status) === "failed";
      const isAmbiguous = Boolean(
        selectedDraft.lastSendError &&
          selectedDraft.lastSendError.toLowerCase().includes("ambiguous")
      );
      const res = isRetry
        ? await retryFailedDraftEmail(selectedDraft.id, { confirmAmbiguousRetry: isAmbiguous })
        : await sendRealDraftEmail(selectedDraft.id);
      setRealSendResult(res);
      setConfirmRealSendOpen(false);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Sending failed.";
      setRealSendError(msg);
      setConfirmRealSendOpen(false);
      notify("error", "Email send error", msg);
    } finally {
      setSendingReal(false);
    }
  };

  const handleRegenerate = async (draft: EmailDraft, requestedTone: EmailDraft["tone"]) => {
    setRegeneratingId(draft.id);
    try {
      const updated = await regenerateDraft(draft.id, requestedTone);
      if (selectedDraft?.id === draft.id) {
        setSubject(updated.subject);
        setBody(updated.body);
        setTone(updated.tone);
      }
    } catch (err) {
      notify(
        "error",
        "Could not regenerate pitch",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setRegeneratingId(null);
    }
  };

  const handleTestSend = async () => {
    if (!selectedDraft) return;
    setSendingTest(true);
    try {
      if (subject.trim() !== selectedDraft.subject || body.trim() !== selectedDraft.body) {
        await updateDraft(selectedDraft.id, {
          subject: subject.trim(),
          body: body.trim(),
        });
      }
      const res = await sendTestDraftEmail(selectedDraft.id);
      setLastTestResult({
        deliveryMode: res.deliveryMode,
        recipientEmail: res.recipientEmail,
        message: res.message,
      });
    } catch (err) {
      notify(
        "error",
        "Test send failed",
        err instanceof Error ? err.message : "Could not dispatch test email."
      );
    } finally {
      setSendingTest(false);
    }
  };

  const confirmArchive = async () => {
    if (!archiveTarget) return;
    setConfirmBusy(true);
    try {
      await updateDraft(archiveTarget.id, { status: "archived" });
      notify("info", "Pitch archived");
      if (selectedDraft?.id === archiveTarget.id) {
        closeEditor();
      }
      setArchiveTarget(null);
    } finally {
      setConfirmBusy(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setConfirmBusy(true);
    try {
      await deleteDraft(deleteTarget.id);
      if (selectedDraft?.id === deleteTarget.id) {
        closeEditor();
      }
      setDeleteTarget(null);
    } finally {
      setConfirmBusy(false);
    }
  };

  const handleQuickCreate = async () => {
    if (!newFounderId) return;
    setCreatingNew(true);
    try {
      const created = await createDraftForFounder(newFounderId, "Concise Founder Note");
      setNewFounderId("");
      openDraft(created.id);
    } catch (err) {
      notify(
        "error",
        "Could not create pitch",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setCreatingNew(false);
    }
  };

  if (systemLoading && drafts.length === 0) {
    return <CardListSkeleton count={4} />;
  }

  // Focused Pitch Review & Delivery Interface
  if (selectedDraft) {
    const statusSlug = normalizeStatusSlug(selectedDraft.status);
    const statusMeta = EMAIL_STATUS_META[statusSlug];
    const allowedStatuses = emailAccountStatus?.allowed_verification_statuses ?? [
      "provider_verified",
      "publicly_listed",
    ];
    const recipientInfo = getRecipientVerificationInfo(selectedDraft, allowedStatuses);
    const activeAccount = emailAccountStatus?.active_account ?? null;
    const isAccountConnected = Boolean(activeAccount && activeAccount.status === "connected");
    const hasUnsavedEdits =
      subject.trim() !== selectedDraft.subject || body.trim() !== selectedDraft.body;
    const isSubmitted = statusSlug === "submitted";
    const isSending = statusSlug === "sending" || sendingReal;
    const isFailed = statusSlug === "failed";
    const isApproved = statusSlug === "approved" && Boolean(selectedDraft.approvedAt) && !hasUnsavedEdits;

    const sendBlocker = isSubmitted
      ? `Already submitted via ${selectedDraft.providerUsed ?? "Gmail"} (ID: ${selectedDraft.providerMessageId ?? "recorded"}). Duplicate sends are blocked.`
      : !isAccountConnected
        ? "Connect your Gmail account in Settings before sending real founder emails."
        : !recipientInfo.eligibleForRealSend
          ? `Recipient contact (${recipientInfo.label}) must be provider-verified or publicly listed on an official source before real sending.`
          : !isApproved && !isFailed
            ? hasUnsavedEdits
              ? "Save & Approve your edited message before sending."
              : "Click Approve pitch to confirm you are ready to send."
            : null;

    const words = countWords(body);

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={closeEditor}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-charcoal-600 hover:text-charcoal-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to My Pitches
          </button>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setArchiveTarget(selectedDraft)}
            >
              <Archive className="h-3.5 w-3.5" />
              Archive
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setDeleteTarget(selectedDraft)}
              className="text-rose-700 hover:bg-rose-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Delete
            </Button>
          </div>
        </div>

        <PageHeader
          title={selectedDraft.isFollowup ? `Follow-up to ${selectedDraft.founderName}` : `Pitch to ${selectedDraft.founderName}`}
          subtitle={`${selectedDraft.founderRole ? `${selectedDraft.founderRole} · ` : ""}${selectedDraft.startupName}`}
          actions={
            <div className="flex flex-wrap items-center gap-2">
              {selectedDraft.isFollowup && <Badge variant="neutral">Follow-up pitch</Badge>}
              <Badge variant={statusMeta.badgeVariant}>{statusMeta.label}</Badge>
            </div>
          }
        />

        {/* Submission Success Feedback */}
        {(realSendResult || isSubmitted) && (
          <div
            role="status"
            className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3.5 text-sm text-emerald-900 space-y-1"
          >
            <p className="font-semibold">
              Submitted via {(realSendResult?.provider ?? selectedDraft.providerUsed ?? "gmail").toUpperCase()}
              {" "}to {realSendResult?.recipient_email ?? selectedDraft.recipientEmailUsed}
            </p>
            <p className="text-xs opacity-90">
              Provider message ID:{" "}
              <code className="font-mono">
                {realSendResult?.provider_message_id ?? selectedDraft.providerMessageId ?? "—"}
              </code>{" "}
              · Accepted {formatUtcTimestamp(realSendResult?.submitted_at ?? selectedDraft.submittedAt)}.{" "}
              Provider acceptance does not guarantee recipient inbox placement or opens.
            </p>
          </div>
        )}

        {/* Failure / Error Details Feedback */}
        {(realSendError || (isFailed && selectedDraft.lastSendError)) && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3.5 text-sm text-rose-900"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            <div className="space-y-1">
              <p className="font-semibold">Email submission did not complete</p>
              <p className="text-xs leading-relaxed">
                {realSendError ?? selectedDraft.lastSendError}
              </p>
            </div>
          </div>
        )}

        {lastTestResult && (
          <div
            role="status"
            className={`rounded-xl border px-4 py-3 text-xs ${
              lastTestResult.deliveryMode === "smtp"
                ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                : "border-amber-200 bg-amber-50 text-amber-900"
            }`}
          >
            <strong>Test preview ({lastTestResult.recipientEmail}):</strong> {lastTestResult.message}
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Email Composer */}
          <Card className="lg:col-span-2 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <FileEdit className="h-4 w-4 text-forest-700" />
                <h2 className="text-sm font-semibold text-charcoal-900">
                  Review &amp; approve email
                </h2>
              </div>

              {!isSubmitted && (
                <div className="flex items-center gap-2">
                  <select
                    aria-label="Email tone"
                    value={tone}
                    onChange={(e) => setTone(e.target.value as EmailDraft["tone"])}
                    className="h-8 rounded-lg border border-border-subtle bg-white px-2.5 text-xs text-charcoal-800"
                  >
                    {TONE_OPTIONS.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    loading={regeneratingId === selectedDraft.id}
                    onClick={() => void handleRegenerate(selectedDraft, tone)}
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Regenerate
                  </Button>
                </div>
              )}
            </div>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-charcoal-700">Subject line</span>
              <input
                type="text"
                value={subject}
                disabled={isSubmitted}
                onChange={(e) => setSubject(e.target.value)}
                className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm font-medium text-charcoal-900 focus:border-forest-500 focus:outline-none focus:ring-2 focus:ring-forest-500/15 disabled:bg-ivory-100"
              />
            </label>

            <label className="block space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-charcoal-700">Message body</span>
                <span
                  className={`text-xs font-medium tabular-nums ${
                    words >= 75 && words <= 135 ? "text-forest-700" : "text-amber-700"
                  }`}
                >
                  {words} words (sweet spot: 80–130)
                </span>
              </div>
              <textarea
                rows={10}
                value={body}
                disabled={isSubmitted}
                onChange={(e) => setBody(e.target.value)}
                className="w-full rounded-xl border border-border-subtle bg-white p-3.5 text-sm leading-relaxed text-charcoal-900 focus:border-forest-500 focus:outline-none focus:ring-2 focus:ring-forest-500/15 disabled:bg-ivory-100"
              />
            </label>

            {sendBlocker && !isSubmitted && (
              <p className="rounded-xl border border-border-subtle bg-ivory-50 px-3.5 py-2.5 text-xs text-charcoal-600">
                {sendBlocker}
              </p>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border-subtle pt-4">
              <div className="flex flex-wrap gap-2">
                {!isSubmitted && (
                  <>
                    <Button
                      type="button"
                      variant="outline"
                      loading={saving}
                      onClick={() => void handleSave()}
                    >
                      <Save className="h-4 w-4" />
                      Save draft
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      loading={saving}
                      onClick={() => void handleSave("needs_review")}
                    >
                      Needs review
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      loading={approving}
                      onClick={() => void handleApprove()}
                      className={
                        isApproved
                          ? "bg-forest-100 text-forest-900 border-forest-300"
                          : undefined
                      }
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      {isApproved ? "Approved" : "Approve pitch"}
                    </Button>
                  </>
                )}
              </div>

              {!isSubmitted && (
                <Button
                  type="button"
                  variant="primary"
                  loading={isSending}
                  disabled={Boolean(sendBlocker)}
                  onClick={() => setConfirmRealSendOpen(true)}
                >
                  {isFailed ? (
                    <>
                      <RotateCcw className="h-4 w-4" />
                      Retry send
                    </>
                  ) : (
                    <>
                      <Send className="h-4 w-4" />
                      Send email
                    </>
                  )}
                </Button>
              )}
            </div>
          </Card>

          {/* Context, Recipient Verification, Sender Account & Separate Test Send */}
          <div className="space-y-4">
            <Card className="space-y-3">
              <div className="flex items-center gap-2">
                <Mail className="h-4 w-4 text-forest-700" />
                <h2 className="text-sm font-semibold text-charcoal-900">
                  Recipient &amp; verification
                </h2>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-charcoal-900 truncate">
                  {selectedDraft.founderEmail ?? "No public email listed"}
                </span>
                <ProvenanceBadge status={recipientInfo.status} />
              </div>

              <p className="text-[11px] text-charcoal-500">
                Verification status: <strong>{recipientInfo.label}</strong>
              </p>

              <Link
                to={`/founders/${selectedDraft.founderId}`}
                className="inline-block text-xs font-medium text-forest-700 hover:underline"
              >
                Inspect contact sources on founder profile
              </Link>
            </Card>

            <Card className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Link2 className="h-4 w-4 text-forest-700" />
                  <h2 className="text-sm font-semibold text-charcoal-900">
                    Connected sender account
                  </h2>
                </div>
                <Badge variant={isAccountConnected ? "forest" : "neutral"}>
                  {isAccountConnected ? "Connected" : "Not connected"}
                </Badge>
              </div>

              {activeAccount ? (
                <div className="text-xs text-charcoal-700 space-y-1">
                  <p className="font-semibold text-charcoal-900">{activeAccount.email}</p>
                  <p className="text-[11px] text-charcoal-500">
                    Via {activeAccount.provider.toUpperCase()} OAuth 2.0 (encrypted at rest)
                  </p>
                </div>
              ) : (
                <div className="space-y-2 text-xs text-charcoal-600">
                  <p>Connect your Gmail account in Settings to authorise real sending.</p>
                  <Link
                    to="/settings"
                    className="inline-flex items-center gap-1 font-semibold text-forest-700 hover:underline"
                  >
                    Connect account in Settings
                  </Link>
                </div>
              )}
            </Card>

            <Card className="space-y-3">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-forest-700" />
                <h2 className="text-sm font-semibold text-charcoal-900">Why this pitch works</h2>
              </div>

              <p className="text-xs leading-relaxed text-charcoal-600">
                {selectedDraft.personalisationExplanation ||
                  "Tailored using your profile overlaps and verified startup context."}
              </p>

              {selectedDraft.factsReferenced && selectedDraft.factsReferenced.length > 0 && (
                <ul className="space-y-1 pt-1">
                  {selectedDraft.factsReferenced.map((fact) => (
                    <li key={fact} className="text-xs text-charcoal-700">
                      • {fact}
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            {/* Separate Test-Only Sandbox Preview */}
            <Card className="space-y-3 border-border-subtle bg-ivory-50">
              <div className="flex items-center gap-2">
                <FlaskConical className="h-4 w-4 text-forest-700" />
                <h2 className="text-sm font-semibold text-charcoal-900">
                  Test preview (Safe sandbox)
                </h2>
              </div>
              <p className="text-xs leading-relaxed text-charcoal-600">
                Send a preview only to your configured test inbox (
                <strong className="text-charcoal-900">
                  {configStatus?.test_recipient_email || "Simulation mode"}
                </strong>
                ). Real founders never receive test emails.
              </p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                loading={sendingTest}
                onClick={() => void handleTestSend()}
                className="w-full"
              >
                <FlaskConical className="h-3.5 w-3.5" />
                Send test preview
              </Button>
            </Card>
          </div>
        </div>

        {/* Final Explicit Send Confirmation Modal */}
        <ConfirmDialog
          open={confirmRealSendOpen}
          title={isFailed ? "Confirm retry send to founder?" : "Confirm real email send?"}
          description={`From: ${activeAccount?.email ?? "Connected Gmail"}\nTo: ${selectedDraft.founderEmail ?? ""} (${selectedDraft.founderName} · ${selectedDraft.startupName})\nSubject: ${subject.trim()}\n\nThis submits a real 1-to-1 email through your connected Gmail account (including a polite reply opt-out line). Provider acceptance does not track inbox opens.`}
          confirmLabel={isFailed ? "Confirm & retry send" : "Confirm & send email"}
          loading={sendingReal}
          onConfirm={() => void executeRealSend()}
          onCancel={() => setConfirmRealSendOpen(false)}
        />

        <ConfirmDialog
          open={Boolean(archiveTarget)}
          title="Archive this pitch?"
          description="Archived pitches move out of your active queue. You can still view them anytime using the Archived filter."
          confirmLabel="Archive pitch"
          loading={confirmBusy}
          onConfirm={() => void confirmArchive()}
          onCancel={() => setArchiveTarget(null)}
        />
        <ConfirmDialog
          open={Boolean(deleteTarget)}
          title="Delete this pitch permanently?"
          description="This draft and its outreach history will be deleted permanently."
          confirmLabel="Delete permanently"
          danger
          loading={confirmBusy}
          onConfirm={() => void confirmDelete()}
          onCancel={() => setDeleteTarget(null)}
        />
      </div>
    );
  }

  // Organized Pitches List / Table View
  return (
    <div className="space-y-6">
      <PageHeader
        title="My Pitches"
        subtitle="Draft, edit, explicitly approve, test, and send verified 1-to-1 founder pitches from your connected email."
        actions={
          founders.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Choose founder to pitch"
                value={newFounderId}
                onChange={(e) => setNewFounderId(e.target.value)}
                className="h-9 max-w-[220px] rounded-xl border border-border-subtle bg-white px-3 text-xs text-charcoal-800"
              >
                <option value="">New pitch for founder...</option>
                {founders.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.fullName} ({f.startupName})
                  </option>
                ))}
              </select>
              <Button
                type="button"
                variant="primary"
                size="sm"
                loading={creatingNew}
                disabled={!newFounderId}
                onClick={() => void handleQuickCreate()}
              >
                <Sparkles className="h-3.5 w-3.5" />
                Create pitch
              </Button>
            </div>
          )
        }
      />

      <Card className="space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 max-w-md">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-charcoal-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by founder, company, or subject..."
              aria-label="Search pitches"
              className="h-9 w-full rounded-xl border border-border-subtle bg-ivory-50 pl-9 pr-3 text-sm text-charcoal-900 focus:border-forest-500 focus:bg-white focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-2 text-xs">
            <span className="text-charcoal-500">Sort by:</span>
            <select
              aria-label="Sort pitches"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as "updated" | "created" | "founder")}
              className="h-9 rounded-xl border border-border-subtle bg-white px-2.5 text-xs font-medium text-charcoal-800"
            >
              <option value="updated">Last updated</option>
              <option value="created">Date created</option>
              <option value="founder">Founder name</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap gap-2 border-t border-border-subtle pt-3">
          {[
            { id: "all", label: "Active" },
            { id: "draft", label: "Draft" },
            { id: "needs_review", label: "Needs review" },
            { id: "approved", label: "Approved" },
            { id: "sending", label: "Sending" },
            { id: "submitted", label: "Submitted" },
            { id: "failed", label: "Failed" },
            { id: "test_sent", label: "Test sent" },
            { id: "archived", label: "Archived" },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setStatusFilter(tab.id)}
              className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                statusFilter === tab.id
                  ? "bg-forest-700 text-white"
                  : "bg-ivory-100 text-charcoal-700 hover:bg-ivory-200"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </Card>

      {filteredDrafts.length === 0 ? (
        <EmptyState
          icon={Mail}
          title="No pitches in this view"
          description="Pick a founder from Discover Founders to generate a concise, tailored email draft."
          action={
            <Button size="sm" onClick={() => navigate("/founders")}>
              <Compass className="h-4 w-4" />
              Discover Founders
            </Button>
          }
        />
      ) : (
        <Card className="overflow-hidden p-0">
          <div className="hidden lg:block overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border-subtle bg-ivory-50 text-[11px] font-semibold uppercase tracking-wider text-charcoal-500">
                <tr>
                  <th className="px-3 py-3">Founder</th>
                  <th className="px-3 py-3">Company</th>
                  <th className="px-3 py-3">Email subject</th>
                  <th className="px-3 py-3">Contact</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-3 py-3">Timeline</th>
                  <th className="px-3 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {filteredDrafts.map((draft) => {
                  const slug = normalizeStatusSlug(draft.status);
                  const meta = EMAIL_STATUS_META[slug];
                  const allowedStatuses = emailAccountStatus?.allowed_verification_statuses ?? [
                    "provider_verified",
                    "publicly_listed",
                  ];
                  const recipient = getRecipientVerificationInfo(draft, allowedStatuses);

                  return (
                    <tr key={draft.id} className="hover:bg-ivory-50/70 transition">
                      <td className="px-3 py-3 font-semibold text-charcoal-900">
                        <button
                          type="button"
                          onClick={() => openDraft(draft.id)}
                          className="text-left hover:text-forest-700 hover:underline"
                        >
                          {draft.founderName}
                        </button>
                      </td>
                      <td className="px-3 py-3 text-charcoal-700 max-w-[130px] truncate">{draft.startupName}</td>
                      <td className="px-3 py-3 max-w-[190px]">
                        <button
                          type="button"
                          onClick={() => openDraft(draft.id)}
                          className="block w-full truncate text-left text-charcoal-800 hover:text-forest-700"
                        >
                          {draft.subject}
                        </button>
                      </td>
                      <td className="px-3 py-3 whitespace-nowrap">
                        <ProvenanceBadge status={recipient.status} />
                      </td>
                      <td className="px-3 py-3 whitespace-nowrap">
                        <Badge variant={meta.badgeVariant}>{meta.shortLabel}</Badge>
                      </td>
                      <td className="px-3 py-3 text-charcoal-500 tabular-nums whitespace-nowrap">
                        <div>{formatUtcTimestamp(draft.updatedAt)}</div>
                        <div className="text-[11px] text-charcoal-400">
                          Created {formatUtcTimestamp(draft.createdAt).slice(0, 10)}
                        </div>
                      </td>
                      <td className="px-3 py-3 whitespace-nowrap">
                        <div className="flex items-center justify-end gap-1">
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => openDraft(draft.id)}
                          >
                            {slug === "submitted" ? "View" : "Review"}
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            aria-label="Archive pitch"
                            onClick={() => setArchiveTarget(draft)}
                          >
                            <Archive className="h-3.5 w-3.5" />
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            aria-label="Delete pitch"
                            onClick={() => setDeleteTarget(draft)}
                            className="text-rose-600 hover:bg-rose-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="divide-y divide-border-subtle lg:hidden">
            {filteredDrafts.map((draft) => {
              const slug = normalizeStatusSlug(draft.status);
              const meta = EMAIL_STATUS_META[slug];
              return (
                <div key={draft.id} className="p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-sm font-semibold text-charcoal-900">
                        {draft.founderName}
                      </p>
                      <p className="text-xs text-charcoal-500">{draft.startupName}</p>
                    </div>
                    <Badge variant={meta.badgeVariant}>{meta.shortLabel}</Badge>
                  </div>
                  <p className="text-xs font-medium text-charcoal-800">{draft.subject}</p>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      onClick={() => openDraft(draft.id)}
                    >
                      Open
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setArchiveTarget(draft)}
                    >
                      Archive
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      )}

      <ConfirmDialog
        open={Boolean(archiveTarget)}
        title="Archive this pitch?"
        description="Archived pitches move out of your active queue. You can still view them anytime using the Archived filter."
        confirmLabel="Archive pitch"
        loading={confirmBusy}
        onConfirm={() => void confirmArchive()}
        onCancel={() => setArchiveTarget(null)}
      />
      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete this pitch permanently?"
        description="This draft and its outreach history will be deleted permanently."
        confirmLabel="Delete permanently"
        danger
        loading={confirmBusy}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
