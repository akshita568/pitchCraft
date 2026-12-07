import { useEffect, useState } from "react";
import {
  ArrowLeft,
  Bookmark,
  BookmarkCheck,
  Briefcase,
  Building2,
  ExternalLink,
  Globe2,
  GraduationCap,
  Info,
  Linkedin,
  Mail,
  MapPin,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  StickyNote,
  Trash2,
} from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiClient } from "../api/client";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorState } from "../components/ui/ErrorState";
import { MatchScoreBar } from "../components/ui/MatchScoreBar";
import { ProvenanceBadge } from "../components/ui/ProvenanceBadge";
import { CardListSkeleton } from "../components/ui/Skeleton";
import { useApp } from "../context/AppContext";
import type {
  ContactVerificationLevel,
  EmailDraft,
  FounderContactRecord,
  FounderRecord,
  ProvenanceLevel,
  ProviderDiscoveryOutcome,
} from "../types";
import { formatUtcTimestamp } from "../utils/outreachStatus";

function toProvenanceLevel(raw: string | undefined): ProvenanceLevel {
  const cleaned = (raw ?? "").trim().toLowerCase();
  if (cleaned === "verified") return "verified";
  if (cleaned === "publicly_listed" || cleaned === "publicly listed") return "publicly_listed";
  if (cleaned === "missing") return "missing";
  return "unverified";
}

const PITCH_TONES: EmailDraft["tone"][] = [
  "Concise Founder Note",
  "Project Hook",
  "Product Feedback",
];

const CONTACT_VERIFICATION_BADGE: Record<
  ContactVerificationLevel,
  { label: string; variant: "forest" | "amber" | "rose" | "outline" | "neutral" }
> = {
  provider_verified: { label: "Third-party provider verified", variant: "forest" },
  publicly_listed: { label: "Publicly listed (official source)", variant: "forest" },
  mx_checked: { label: "Domain MX checked", variant: "amber" },
  syntax_checked: { label: "Syntax checked", variant: "neutral" },
  unverified: { label: "Unverified", variant: "amber" },
  invalid: { label: "Invalid", variant: "rose" },
};

export function FounderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const {
    profile,
    founders,
    preferences,
    toggleFounderShortlist,
    createDraftForFounder,
    addFounderNote,
    removeFounderNote,
    notify,
  } = useApp();

  const [detail, setDetail] = useState<FounderRecord | null>(() =>
    founders.find((f) => f.id === id) ?? null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingShortlist, setSavingShortlist] = useState(false);

  const [tone, setTone] = useState<EmailDraft["tone"]>(preferences.defaultTone);
  const [generatingPitch, setGeneratingPitch] = useState(false);

  const [noteInput, setNoteInput] = useState("");
  const [savingNote, setSavingNote] = useState(false);
  const [noteToDelete, setNoteToDelete] = useState<string | null>(null);
  const [deletingNote, setDeletingNote] = useState(false);

  const [discoveringContacts, setDiscoveringContacts] = useState(false);
  const [verifyingContactId, setVerifyingContactId] = useState<string | null>(null);
  const [discoveryMessage, setDiscoveryMessage] = useState<string | null>(null);
  const [providerOutcomes, setProviderOutcomes] = useState<ProviderDiscoveryOutcome[]>([]);

  const loadDetail = async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.getFounder(
        id,
        profile.id ? Number(profile.id) : undefined
      );
      setDetail(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load founder profile.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadDetail();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, profile.id]);

  const handleShortlist = async () => {
    if (!detail) return;
    setSavingShortlist(true);
    try {
      const next = await toggleFounderShortlist(detail.id);
      setDetail((prev) => (prev ? { ...prev, isShortlisted: next } : prev));
    } catch (err) {
      notify(
        "error",
        "Could not save founder",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setSavingShortlist(false);
    }
  };

  const handleGeneratePitch = async () => {
    if (!detail) return;
    if (!profile.id) {
      notify(
        "warning",
        "Profile required",
        "Save your resume profile first so PitchCraft can personalise this email."
      );
      navigate("/");
      return;
    }
    setGeneratingPitch(true);
    try {
      const created = await createDraftForFounder(detail.id, tone);
      navigate(`/pitches?draftId=${created.id}`);
    } catch (err) {
      notify(
        "error",
        "Could not generate pitch",
        err instanceof Error ? err.message : "Please try again."
      );
    } finally {
      setGeneratingPitch(false);
    }
  };

  const handleAddNote = async () => {
    if (!detail || !noteInput.trim()) return;
    setSavingNote(true);
    try {
      await addFounderNote(detail.id, noteInput.trim());
      setNoteInput("");
      await loadDetail();
    } catch (err) {
      notify(
        "error",
        "Could not save note",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setSavingNote(false);
    }
  };

  const confirmDeleteNote = async () => {
    if (!detail || !noteToDelete) return;
    setDeletingNote(true);
    try {
      await removeFounderNote(detail.id, noteToDelete);
      setNoteToDelete(null);
      await loadDetail();
    } catch (err) {
      notify(
        "error",
        "Could not delete note",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setDeletingNote(false);
    }
  };

  const handleDiscoverContacts = async () => {
    if (!detail) return;
    setDiscoveringContacts(true);
    try {
      const res = await apiClient.discoverFounderContacts(detail.id);
      setDiscoveryMessage(res.message);
      setProviderOutcomes(res.providerOutcomes);
      await loadDetail();
      notify(
        res.contacts.length > 0 ? "success" : "info",
        res.contacts.length > 0 ? "Contact discovery finished" : "No public email found",
        res.message
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Contact discovery failed.";
      setDiscoveryMessage(msg);
      notify("error", "Contact discovery error", msg);
    } finally {
      setDiscoveringContacts(false);
    }
  };

  const handleRetryVerification = async (contact: FounderContactRecord) => {
    if (!detail) return;
    setVerifyingContactId(contact.id);
    try {
      const updated = await apiClient.verifyFounderContact(detail.id, contact.id);
      await loadDetail();
      notify(
        "success",
        "Verification updated",
        `${updated.email}: ${CONTACT_VERIFICATION_BADGE[updated.verificationStatus]?.label ?? updated.verificationStatus}`
      );
    } catch (err) {
      notify(
        "error",
        "Verification failed",
        err instanceof Error ? err.message : "Could not complete verification."
      );
    } finally {
      setVerifyingContactId(null);
    }
  };

  if (loading && !detail) {
    return <CardListSkeleton count={3} />;
  }

  if (error && !detail) {
    return (
      <ErrorState
        title="Founder details unavailable"
        description={error}
        onRetry={() => void loadDetail()}
      />
    );
  }

  if (!detail) {
    return (
      <EmptyState
        icon={Building2}
        title="Founder not found"
        description="This founder record could not be located."
        action={
          <Button variant="outline" size="sm" onClick={() => navigate("/founders")}>
            Back to Discover Founders
          </Button>
        }
      />
    );
  }

  const emailProvenance: ProvenanceLevel = detail.email
    ? detail.emailStatus.toLowerCase().includes("verified")
      ? "verified"
      : "publicly_listed"
    : "missing";

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/founders"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-charcoal-500 hover:text-charcoal-900"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Discover Founders
        </Link>
      </div>

      {/* Founder Header Card */}
      <Card className="space-y-5">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl font-semibold tracking-tight text-charcoal-900">
                {detail.fullName}
              </h1>
              <ProvenanceBadge status={toProvenanceLevel(detail.provenanceStatus)} />
            </div>

            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-charcoal-600">
              <span className="font-medium text-charcoal-800">{detail.role}</span>
              <span>at</span>
              <Link
                to={`/startups/${detail.startupId}`}
                className="font-semibold text-forest-700 hover:underline"
              >
                {detail.startupName}
              </Link>
              {detail.location && (
                <span className="inline-flex items-center gap-1 text-xs text-charcoal-500">
                  <MapPin className="h-3.5 w-3.5" />
                  {detail.location}
                </span>
              )}
            </div>

            {/* Public contact clarity row */}
            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              {detail.linkedinUrl ? (
                <a
                  href={detail.linkedinUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-border-subtle bg-ivory-50 px-3 py-1.5 text-xs font-medium text-charcoal-800 hover:bg-ivory-100"
                >
                  <Linkedin className="h-3.5 w-3.5 text-forest-700" />
                  Open LinkedIn
                  <ExternalLink className="h-3 w-3 text-charcoal-400" />
                </a>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-lg border border-border-subtle bg-ivory-50 px-3 py-1.5 text-xs text-charcoal-500">
                  <Linkedin className="h-3.5 w-3.5" />
                  LinkedIn not listed
                </span>
              )}

              {detail.startupWebsiteUrl && (
                <a
                  href={detail.startupWebsiteUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-border-subtle bg-ivory-50 px-3 py-1.5 text-xs font-medium text-charcoal-800 hover:bg-ivory-100"
                >
                  <Globe2 className="h-3.5 w-3.5 text-forest-700" />
                  Company website
                  <ExternalLink className="h-3 w-3 text-charcoal-400" />
                </a>
              )}

              <div className="inline-flex items-center gap-2 rounded-lg border border-border-subtle bg-ivory-50 px-3 py-1.5 text-xs">
                <Mail className="h-3.5 w-3.5 text-forest-700" />
                <span className="font-medium text-charcoal-800">
                  {detail.email ?? "Email not publicly listed"}
                </span>
                <ProvenanceBadge status={emailProvenance} />
              </div>
            </div>
          </div>

          {/* Primary Actions */}
          <div className="flex flex-col gap-3 rounded-xl border border-border-subtle bg-ivory-50 p-4 lg:w-80 shrink-0">
            <div className="space-y-1.5">
              <label
                htmlFor="pitch-tone-select"
                className="block text-xs font-medium text-charcoal-700"
              >
                Pitch angle
              </label>
              <select
                id="pitch-tone-select"
                value={tone}
                onChange={(e) => setTone(e.target.value as EmailDraft["tone"])}
                className="h-9 w-full rounded-lg border border-border-subtle bg-white px-2.5 text-xs font-medium text-charcoal-900 focus:border-forest-500 focus:outline-none"
              >
                {PITCH_TONES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>

            <Button
              type="button"
              variant="primary"
              loading={generatingPitch}
              onClick={() => void handleGeneratePitch()}
              className="w-full"
            >
              <Sparkles className="h-4 w-4" />
              Create personalised pitch
            </Button>

            <Button
              type="button"
              variant="outline"
              loading={savingShortlist}
              onClick={() => void handleShortlist()}
              className="w-full"
            >
              {detail.isShortlisted ? (
                <>
                  <BookmarkCheck className="h-4 w-4 text-forest-700" />
                  Saved founder
                </>
              ) : (
                <>
                  <Bookmark className="h-4 w-4" />
                  Save founder
                </>
              )}
            </Button>
          </div>
        </div>
      </Card>

      {/* Contact Information & Verification Section */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-charcoal-900">
              Contact information &amp; verification
            </h2>
            <p className="text-xs text-charcoal-500">
              Public contact discovery respects robots.txt and never fabricates email addresses.
            </p>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            loading={discoveringContacts}
            onClick={() => void handleDiscoverContacts()}
          >
            <Search className="h-3.5 w-3.5" />
            Discover contacts
          </Button>
        </div>

        {discoveryMessage && (
          <div className="rounded-xl border border-border-subtle bg-ivory-50 px-3.5 py-2.5 text-xs text-charcoal-700 space-y-1.5">
            <p className="font-medium text-charcoal-900">{discoveryMessage}</p>
            {providerOutcomes.length > 0 && (
              <ul className="space-y-1 text-[11px] text-charcoal-600">
                {providerOutcomes.map((po) => (
                  <li key={po.providerId}>
                    <strong>{po.providerName}:</strong> {po.message}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {(!detail.contacts || detail.contacts.length === 0) && !detail.email ? (
          <div className="flex items-start gap-2.5 rounded-xl border border-border-subtle bg-ivory-50 p-4 text-xs text-charcoal-600">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-charcoal-400" />
            <div>
              <p className="font-semibold text-charcoal-800">
                No publicly available email found
              </p>
              <p className="mt-0.5 leading-relaxed">
                Run <strong>Discover contacts</strong> above to inspect permitted official
                company pages or optional configured enrichment providers. LinkedIn is never scraped.
              </p>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            {(detail.contacts && detail.contacts.length > 0
              ? detail.contacts
              : detail.email
                ? [
                    {
                      id: "legacy",
                      founderId: detail.id,
                      startupId: detail.startupId,
                      email: detail.email,
                      sourceUrl: detail.sourceUrl,
                      sourceType: "curated_directory",
                      dateDiscovered: detail.dateResearched ?? "",
                      verificationMethod: "official_source_listing",
                      verificationTimestamp: detail.dateResearched ?? null,
                      confidenceLevel: 70,
                      verificationStatus: "publicly_listed" as ContactVerificationLevel,
                      verificationNotes: "Listed on public source directory.",
                      isPrimary: true,
                      verifications: [],
                    },
                  ]
                : []
            ).map((contact) => {
              const badgeMeta =
                CONTACT_VERIFICATION_BADGE[contact.verificationStatus] ??
                CONTACT_VERIFICATION_BADGE.unverified;
              return (
                <div
                  key={contact.id}
                  className="rounded-xl border border-border-subtle bg-ivory-50/70 p-4 space-y-3"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-charcoal-900">
                          {contact.email}
                        </span>
                        <Badge variant={badgeMeta.variant}>{badgeMeta.label}</Badge>
                        <span className="text-[11px] font-medium text-charcoal-500 tabular-nums">
                          {Math.round(contact.confidenceLevel)}% confidence
                        </span>
                      </div>
                      <p className="text-xs text-charcoal-600">
                        {contact.verificationNotes ||
                          "Verification notes unavailable for this record."}
                      </p>
                    </div>

                    {contact.id !== "legacy" && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        loading={verifyingContactId === contact.id}
                        onClick={() => void handleRetryVerification(contact)}
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Retry verification
                      </Button>
                    )}
                  </div>

                  <dl className="grid grid-cols-1 gap-2 border-t border-border-subtle pt-2.5 text-[11px] text-charcoal-600 sm:grid-cols-3">
                    <div>
                      <dt className="text-charcoal-400">Source</dt>
                      <dd className="font-medium text-charcoal-800 truncate">
                        {contact.sourceUrl ? (
                          <a
                            href={contact.sourceUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-forest-700 hover:underline"
                          >
                            {contact.sourceType.replace(/_/g, " ")}
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        ) : (
                          contact.sourceType.replace(/_/g, " ")
                        )}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-charcoal-400">Verification method</dt>
                      <dd className="font-medium text-charcoal-800">
                        {contact.verificationMethod.replace(/_/g, " ")}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-charcoal-400">Last verification</dt>
                      <dd className="font-medium text-charcoal-800 tabular-nums">
                        {formatUtcTimestamp(contact.verificationTimestamp)}
                      </dd>
                    </div>
                  </dl>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      {/* Match Analysis */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-charcoal-900">
              Why {detail.fullName.split(" ")[0]} matches your profile
            </h2>
            <p className="text-xs text-charcoal-500">
              Scored transparently across skills, startup domain, academic context, and goals.
            </p>
          </div>
          {detail.matchCategory && <Badge variant="forest">{detail.matchCategory} fit</Badge>}
        </div>

        {typeof detail.matchScore === "number" && detail.matchBreakdown ? (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="space-y-3">
              <MatchScoreBar score={detail.matchScore} label="Overall match" />
              <div className="grid grid-cols-1 gap-2.5 pt-2 sm:grid-cols-2">
                <MatchScoreBar
                  score={detail.matchBreakdown.technicalSkillOverlap}
                  label="Technical skills"
                />
                <MatchScoreBar
                  score={detail.matchBreakdown.industryProjectRelevance}
                  label="Industry & projects"
                />
                <MatchScoreBar
                  score={detail.matchBreakdown.sharedInterestsExperiences}
                  label="Shared interests"
                />
                <MatchScoreBar
                  score={detail.matchBreakdown.careerGoalsRoleFit}
                  label="Career alignment"
                />
              </div>
            </div>

            <div className="rounded-xl border border-border-subtle bg-ivory-50 p-4 space-y-2.5">
              <p className="text-xs font-semibold text-charcoal-800">
                Key overlap highlights
              </p>
              {detail.commonalities.length === 0 ? (
                <p className="text-xs text-charcoal-500">
                  Save your skills and interests on My Profile to generate specific reasons.
                </p>
              ) : (
                <ul className="space-y-2">
                  {detail.commonalities.map((reason) => (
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
          </div>
        ) : (
          <p className="text-xs text-charcoal-500">
            Save your resume or profile details to see a full match breakdown for this founder.
          </p>
        )}
      </Card>

      {/* Background & Startup Details */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="space-y-4">
          <div className="flex items-center gap-2">
            <Briefcase className="h-4 w-4 text-forest-700" />
            <h2 className="text-base font-semibold text-charcoal-900">
              Founder background
            </h2>
          </div>

          <p className="text-sm leading-relaxed text-charcoal-700">
            {detail.bio || "No public biography listed."}
          </p>

          <div className="space-y-2">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-charcoal-800">
              <GraduationCap className="h-3.5 w-3.5 text-forest-700" />
              Education
            </h3>
            {detail.education.length === 0 ? (
              <p className="text-xs text-charcoal-500">Not publicly listed.</p>
            ) : (
              <ul className="space-y-1 text-xs text-charcoal-700">
                {detail.education.map((edu) => (
                  <li key={edu}>• {edu}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="space-y-2">
            <h3 className="text-xs font-semibold text-charcoal-800">
              Previous companies &amp; experience
            </h3>
            {detail.previousCompanies.length === 0 ? (
              <p className="text-xs text-charcoal-500">Not publicly listed.</p>
            ) : (
              <ul className="space-y-1 text-xs text-charcoal-700">
                {detail.previousCompanies.map((exp) => (
                  <li key={exp}>• {exp}</li>
                ))}
              </ul>
            )}
          </div>

          {detail.achievements && detail.achievements.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold text-charcoal-800">
                Sourced highlights
              </h3>
              <ul className="space-y-1 text-xs text-charcoal-700">
                {detail.achievements.map((ach) => (
                  <li key={ach}>• {ach}</li>
                ))}
              </ul>
            </div>
          )}
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-forest-700" />
              <h2 className="text-base font-semibold text-charcoal-900">
                Startup overview
              </h2>
            </div>
            {detail.startupStage && <Badge variant="outline">{detail.startupStage}</Badge>}
          </div>

          <p className="text-sm leading-relaxed text-charcoal-700">
            {detail.startupDescription || "No startup description available."}
          </p>

          <dl className="grid grid-cols-2 gap-3 rounded-xl border border-border-subtle bg-ivory-50 p-3.5 text-xs">
            <div>
              <dt className="text-charcoal-500">Industry</dt>
              <dd className="font-semibold text-charcoal-900">
                {detail.startupIndustry || "—"}
              </dd>
            </div>
            <div>
              <dt className="text-charcoal-500">Headquarters</dt>
              <dd className="font-semibold text-charcoal-900">
                {detail.location || "—"}
              </dd>
            </div>
            <div>
              <dt className="text-charcoal-500">Official website</dt>
              <dd>
                {detail.startupWebsiteUrl ? (
                  <a
                    href={detail.startupWebsiteUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 font-semibold text-forest-700 hover:underline"
                  >
                    Visit site
                    <ExternalLink className="h-3 w-3" />
                  </a>
                ) : (
                  <span className="text-charcoal-500">Not listed</span>
                )}
              </dd>
            </div>
            <div>
              <dt className="text-charcoal-500">Last checked</dt>
              <dd className="font-semibold text-charcoal-900">
                {detail.dateResearched || "—"}
              </dd>
            </div>
          </dl>

          <div className="space-y-2.5 pt-1">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-charcoal-800">
              <ShieldCheck className="h-3.5 w-3.5 text-forest-700" />
              Public verification sources
            </div>

            {detail.sources.length === 0 ? (
              <p className="text-xs text-charcoal-500">
                No external source citations attached to this record.
              </p>
            ) : (
              <div className="space-y-2">
                {detail.sources.map((src, idx) => (
                  <div
                    key={`${src.label}-${idx}`}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border-subtle bg-white px-3 py-2 text-xs"
                  >
                    <div className="min-w-0">
                      <p className="font-medium text-charcoal-800 truncate">{src.label}</p>
                      <p className="text-[11px] text-charcoal-400">
                        Checked {formatUtcTimestamp(src.verifiedAt)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <ProvenanceBadge status={toProvenanceLevel(src.provenanceStatus)} />
                      {src.url && (
                        <a
                          href={src.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 font-medium text-forest-700 hover:underline"
                        >
                          Source
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>
      </div>

      {/* Private Research Notes */}
      <Card className="space-y-4">
        <div className="flex items-center gap-2">
          <StickyNote className="h-4 w-4 text-forest-700" />
          <h2 className="text-base font-semibold text-charcoal-900">
            Your research notes
          </h2>
        </div>

        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={noteInput}
            onChange={(e) => setNoteInput(e.target.value)}
            placeholder="Jot down product ideas, mutual connections, or talking points..."
            className="h-10 flex-1 rounded-xl border border-border-subtle bg-ivory-50 px-3 text-sm text-charcoal-900 focus:border-forest-500 focus:bg-white focus:outline-none"
          />
          <Button
            type="button"
            variant="outline"
            loading={savingNote}
            disabled={!noteInput.trim()}
            onClick={() => void handleAddNote()}
          >
            <Plus className="h-4 w-4" />
            Save note
          </Button>
        </div>

        {!detail.notes || detail.notes.length === 0 ? (
          <p className="text-xs text-charcoal-500">
            No personal notes yet. Notes remain private to your workspace.
          </p>
        ) : (
          <div className="space-y-2">
            {detail.notes.map((note) => (
              <div
                key={note.id}
                className="flex items-start justify-between gap-3 rounded-xl border border-border-subtle bg-ivory-50 px-3.5 py-2.5"
              >
                <div className="space-y-0.5">
                  <p className="text-sm text-charcoal-800">{note.content}</p>
                  <p className="text-[11px] text-charcoal-400">
                    {formatUtcTimestamp(note.createdAt)}
                  </p>
                </div>
                <button
                  type="button"
                  aria-label="Delete note"
                  onClick={() => setNoteToDelete(note.id)}
                  className="text-charcoal-400 hover:text-rose-600"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </Card>

      <ConfirmDialog
        open={Boolean(noteToDelete)}
        title="Delete research note?"
        description="This note will be removed permanently from your workspace."
        confirmLabel="Delete note"
        danger
        loading={deletingNote}
        onConfirm={() => void confirmDeleteNote()}
        onCancel={() => setNoteToDelete(null)}
      />
    </div>
  );
}
