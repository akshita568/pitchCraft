import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Eye,
  Info,
  Play,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldCheck,
  Sliders,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { PageHeader } from "../components/ui/PageHeader";
import { useApp } from "../context/AppContext";
import type { AutomationJob, AutomationSettingsUpdatePayload } from "../types";
import { formatUtcTimestamp } from "../utils/outreachStatus";

const STAGE_CHOICES = ["Pre-Seed", "Seed", "Series A", "Series B+"];

function parseCommaList(raw: string): string[] {
  return raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function getJobStatusVariant(
  status: AutomationJob["status"]
): "forest" | "amber" | "rose" | "neutral" {
  if (status === "completed") return "forest";
  if (status === "completed_with_errors" || status === "queued" || status === "running") {
    return "amber";
  }
  if (status === "failed") return "rose";
  return "neutral";
}

export function AutomationPage() {
  const {
    profile,
    automationSettings,
    automationJobs,
    saveAutomationSettings,
    startAutomationRun,
    retryAutomationRun,
    refreshAutomation,
    notify,
  } = useApp();

  const [discoveryEnabled, setDiscoveryEnabled] = useState(true);
  const [industriesInput, setIndustriesInput] = useState("");
  const [locationsInput, setLocationsInput] = useState("");
  const [stages, setStages] = useState<string[]>([]);
  const [keywordsInput, setKeywordsInput] = useState("");
  const [minMatchScore, setMinMatchScore] = useState(55);
  const [maxFoundersPerJob, setMaxFoundersPerJob] = useState(10);
  const [enrichmentEnabled, setEnrichmentEnabled] = useState(true);
  const [autoDraftEnabled, setAutoDraftEnabled] = useState(true);
  const [autoFollowupEnabled, setAutoFollowupEnabled] = useState(true);
  const [followupDays, setFollowupDays] = useState(4);

  const [savingSettings, setSavingSettings] = useState(false);
  const [startingJob, setStartingJob] = useState(false);
  const [retryingJobId, setRetryingJobId] = useState<number | null>(null);
  const [selectedJobId, setSelectedJobId] = useState<number | null>(null);

  useEffect(() => {
    if (!automationSettings) return;
    setDiscoveryEnabled(automationSettings.discovery_enabled);
    setIndustriesInput(automationSettings.preferred_industries.join(", "));
    setLocationsInput(automationSettings.preferred_locations.join(", "));
    setStages(automationSettings.startup_stages);
    setKeywordsInput(automationSettings.keywords.join(", "));
    setMinMatchScore(automationSettings.min_match_score);
    setMaxFoundersPerJob(automationSettings.max_founders_per_job);
    setEnrichmentEnabled(automationSettings.contact_enrichment_enabled);
    setAutoDraftEnabled(automationSettings.auto_draft_enabled);
    setAutoFollowupEnabled(automationSettings.auto_followup_suggestions_enabled);
    setFollowupDays(automationSettings.suggested_followup_days);
  }, [automationSettings]);

  const activeJob = useMemo(() => {
    if (selectedJobId) {
      return automationJobs.find((j) => j.id === selectedJobId) ?? automationJobs[0] ?? null;
    }
    return automationJobs[0] ?? null;
  }, [automationJobs, selectedJobId]);

  const isAnyRunning = automationJobs.some(
    (j) => j.status === "queued" || j.status === "running"
  );

  const handleSaveSettings = async () => {
    setSavingSettings(true);
    try {
      const payload: AutomationSettingsUpdatePayload = {
        profile_id: profile.id ? Number(profile.id) : null,
        discovery_enabled: discoveryEnabled,
        preferred_industries: parseCommaList(industriesInput),
        preferred_locations: parseCommaList(locationsInput),
        startup_stages: stages,
        keywords: parseCommaList(keywordsInput),
        min_match_score: Math.max(0, Math.min(100, Number(minMatchScore) || 0)),
        max_founders_per_job: Math.max(1, Math.min(50, Number(maxFoundersPerJob) || 10)),
        contact_enrichment_enabled: enrichmentEnabled,
        auto_draft_enabled: autoDraftEnabled,
        auto_followup_suggestions_enabled: autoFollowupEnabled,
        suggested_followup_days: Math.max(1, Math.min(30, Number(followupDays) || 4)),
      };
      await saveAutomationSettings(payload);
    } catch (err) {
      notify(
        "error",
        "Could not save automation settings",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setSavingSettings(false);
    }
  };

  const handleRunAssistant = async () => {
    setStartingJob(true);
    try {
      const created = await startAutomationRun();
      setSelectedJobId(created.id);
    } catch (err) {
      notify(
        "error",
        "Could not start outreach assistant",
        err instanceof Error ? err.message : "Make sure your profile is saved first."
      );
    } finally {
      setStartingJob(false);
    }
  };

  const handleRetryJob = async (jobId: number) => {
    setRetryingJobId(jobId);
    try {
      const retried = await retryAutomationRun(jobId);
      setSelectedJobId(retried.id);
    } catch (err) {
      notify(
        "error",
        "Retry failed",
        err instanceof Error ? err.message : undefined
      );
    } finally {
      setRetryingJobId(null);
    }
  };

  const toggleStage = (st: string) => {
    setStages((prev) =>
      prev.includes(st) ? prev.filter((item) => item !== st) : [...prev, st]
    );
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Outreach Assistant & Automation"
        subtitle="Discover matching founders, verify permitted public contacts, and prepare tailored drafts in the background while keeping you in full control."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void refreshAutomation()}
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              loading={startingJob || isAnyRunning}
              disabled={!profile.id}
              onClick={() => void handleRunAssistant()}
            >
              <Play className="h-4 w-4" />
              {isAnyRunning ? "Assistant running..." : "Run outreach assistant"}
            </Button>
          </div>
        }
      />

      {!profile.id && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          <span>
            Save your resume or profile first so the assistant can match startups to your skills.
          </span>
          <Link to="/" className="font-semibold underline">
            Upload resume
          </Link>
        </div>
      )}

      {/* Honest Human-in-the-loop Notice */}
      <div className="flex items-start gap-2.5 rounded-xl border border-forest-200 bg-forest-50/70 px-4 py-3 text-xs leading-relaxed text-forest-950">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-forest-700" />
        <p>
          <strong>Human-in-the-loop guarantee:</strong> Background runs prepare research, check
          permitted public contacts, and generate grounded pitches directly in{" "}
          <strong>Needs review</strong>. PitchCraft never approves or sends emails automatically.
        </p>
      </div>

      {/* Live / Selected Job Progress & Transparency */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-forest-700" />
              <h2 className="text-base font-semibold text-charcoal-900">
                {activeJob ? `Assistant run #${activeJob.id}` : "Latest assistant run"}
              </h2>
            </div>

            {activeJob && (
              <div className="flex items-center gap-2">
                <Badge variant={getJobStatusVariant(activeJob.status)}>
                  {activeJob.current_step}
                </Badge>
                {(activeJob.status === "failed" ||
                  activeJob.status === "completed_with_errors") && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    loading={retryingJobId === activeJob.id}
                    onClick={() => void handleRetryJob(activeJob.id)}
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Retry job
                  </Button>
                )}
              </div>
            )}
          </div>

          {!activeJob ? (
            <EmptyState
              icon={Sparkles}
              title="No assistant runs yet"
              description="Configure your criteria below and click Run outreach assistant to discover founders and prepare draft pitches."
            />
          ) : (
            <div className="space-y-5">
              {/* Progress Bar */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-charcoal-700">
                    Step: {activeJob.current_step}
                  </span>
                  <span className="font-semibold text-charcoal-900 tabular-nums">
                    {activeJob.progress_percent}%
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-ivory-200">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${
                      activeJob.status === "failed" ? "bg-rose-500" : "bg-forest-600"
                    }`}
                    style={{ width: `${activeJob.progress_percent}%` }}
                  />
                </div>
              </div>

              {/* 5 Counters */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                {[
                  { label: "Discovered", val: activeJob.founders_discovered },
                  { label: "Matched", val: activeJob.founders_matched },
                  { label: "Contacts found", val: activeJob.contacts_found },
                  { label: "Drafts created", val: activeJob.drafts_generated },
                  { label: "Failed tasks", val: activeJob.failed_tasks_count },
                ].map((stat) => (
                  <div
                    key={stat.label}
                    className="rounded-xl border border-border-subtle bg-ivory-50 p-3"
                  >
                    <p className="text-[11px] text-charcoal-500">{stat.label}</p>
                    <p className="mt-1 text-lg font-semibold text-charcoal-900 tabular-nums">
                      {stat.val}
                    </p>
                  </div>
                ))}
              </div>

              {activeJob.error_message && (
                <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
                  <span>{activeJob.error_message}</span>
                </div>
              )}

              {activeJob.failed_tasks.length > 0 && (
                <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 space-y-2 text-xs">
                  <p className="font-semibold text-amber-950">
                    Task warnings ({activeJob.failed_tasks.length})
                  </p>
                  <ul className="space-y-1 text-amber-900">
                    {activeJob.failed_tasks.map((t, i) => (
                      <li key={`${t.founder_id}-${i}`}>
                        <strong>{t.founder_name}</strong> ({t.stage}): {t.error}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Transparency Report */}
              {activeJob.transparency_log?.searched && (
                <div className="space-y-4 border-t border-border-subtle pt-4">
                  <div className="flex items-center gap-2">
                    <Eye className="h-4 w-4 text-forest-700" />
                    <h3 className="text-sm font-semibold text-charcoal-900">
                      Run transparency log
                    </h3>
                  </div>

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 text-xs">
                    <div className="rounded-xl border border-border-subtle bg-ivory-50 p-3.5 space-y-1.5">
                      <p className="font-semibold text-charcoal-900">What was searched</p>
                      <p className="text-charcoal-600">
                        Industries:{" "}
                        {(activeJob.transparency_log.searched.industries ?? []).join(", ")}
                      </p>
                      <p className="text-charcoal-600">
                        Locations:{" "}
                        {(activeJob.transparency_log.searched.locations ?? []).join(", ")}
                      </p>
                      <p className="text-charcoal-600">
                        Min score:{" "}
                        {activeJob.transparency_log.searched.min_match_score ?? 55}%
                      </p>
                      <p className="text-[11px] text-charcoal-500">
                        Sources:{" "}
                        {(activeJob.transparency_log.searched.sources_checked ?? []).join(" · ")}
                      </p>
                    </div>

                    <div className="rounded-xl border border-border-subtle bg-ivory-50 p-3.5 space-y-1.5">
                      <p className="font-semibold text-charcoal-900">
                        What AI generated &amp; what requires approval
                      </p>
                      <p className="text-charcoal-700">
                        Generated{" "}
                        <strong>
                          {activeJob.transparency_log.ai_generated?.drafts_generated_count ?? 0}
                        </strong>{" "}
                        draft pitch(es) using profile &amp; verified startup facts only.
                      </p>
                      <p className="text-[11px] text-charcoal-600">
                        {activeJob.transparency_log.approval_required}
                      </p>
                      <div className="pt-1">
                        <Link
                          to="/outreach"
                          className="font-semibold text-forest-700 hover:underline"
                        >
                          Review queue in Outreach Tracker →
                        </Link>
                      </div>
                    </div>
                  </div>

                  {activeJob.transparency_log.manual_verification_required &&
                    activeJob.transparency_log.manual_verification_required.length > 0 && (
                      <div className="rounded-xl border border-border-subtle bg-white p-3.5 space-y-2 text-xs">
                        <p className="flex items-center gap-1.5 font-semibold text-charcoal-900">
                          <Info className="h-3.5 w-3.5 text-amber-600" />
                          Contacts requiring manual verification (
                          {activeJob.transparency_log.manual_verification_required.length})
                        </p>
                        <ul className="space-y-1 text-charcoal-600">
                          {activeJob.transparency_log.manual_verification_required
                            .slice(0, 5)
                            .map((item) => (
                              <li key={item.founder_id}>
                                <Link
                                  to={`/founders/${item.founder_id}`}
                                  className="font-medium text-forest-700 hover:underline"
                                >
                                  {item.founder_name} ({item.startup_name})
                                </Link>{" "}
                                — {item.reason}
                              </li>
                            ))}
                        </ul>
                      </div>
                    )}
                </div>
              )}
            </div>
          )}
        </Card>

        {/* Recent Jobs List */}
        <Card className="space-y-4">
          <h2 className="text-sm font-semibold text-charcoal-900">Recent assistant runs</h2>
          {automationJobs.length === 0 ? (
            <p className="text-xs text-charcoal-500">
              No previous background runs recorded yet.
            </p>
          ) : (
            <div className="space-y-2.5">
              {automationJobs.slice(0, 6).map((job) => (
                <button
                  key={job.id}
                  type="button"
                  onClick={() => setSelectedJobId(job.id)}
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    activeJob?.id === job.id
                      ? "border-forest-500 bg-forest-50/50"
                      : "border-border-subtle bg-ivory-50 hover:bg-ivory-100"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-charcoal-900">
                      Run #{job.id}
                    </span>
                    <Badge variant={getJobStatusVariant(job.status)}>{job.status}</Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-charcoal-500">
                    {job.founders_matched} matched · {job.contacts_found} contacts ·{" "}
                    {job.drafts_generated} drafts
                  </p>
                  <p className="mt-0.5 text-[11px] text-charcoal-400 tabular-nums">
                    {formatUtcTimestamp(job.created_at)}
                  </p>
                </button>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Automation Controls Form */}
      <Card className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-forest-700" />
            <div>
              <h2 className="text-base font-semibold text-charcoal-900">
                Automation controls
              </h2>
              <p className="text-xs text-charcoal-500">
                Fine-tune discovery scope, quality thresholds, enrichment, and follow-up suggestions.
              </p>
            </div>
          </div>

          <Button
            type="button"
            variant="primary"
            size="sm"
            loading={savingSettings}
            onClick={() => void handleSaveSettings()}
          >
            <Save className="h-4 w-4" />
            Save automation settings
          </Button>
        </div>

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div className="space-y-4">
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-charcoal-700">
                Preferred industries (comma separated, blank = all)
              </span>
              <input
                type="text"
                value={industriesInput}
                onChange={(e) => setIndustriesInput(e.target.value)}
                placeholder="e.g., Developer Tools, FinTech, AI Infrastructure"
                className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-charcoal-700">
                Preferred locations (comma separated, blank = all Indian hubs)
              </span>
              <input
                type="text"
                value={locationsInput}
                onChange={(e) => setLocationsInput(e.target.value)}
                placeholder="e.g., Bengaluru, Mumbai, Delhi NCR"
                className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-charcoal-700">
                Additional search keywords
              </span>
              <input
                type="text"
                value={keywordsInput}
                onChange={(e) => setKeywordsInput(e.target.value)}
                placeholder="e.g., FastAPI, payments, agents, developer APIs"
                className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm"
              />
            </label>

            <div className="space-y-1.5">
              <span className="block text-xs font-medium text-charcoal-700">
                Startup stages (none selected = all)
              </span>
              <div className="flex flex-wrap gap-2">
                {STAGE_CHOICES.map((st) => {
                  const active = stages.includes(st);
                  return (
                    <button
                      key={st}
                      type="button"
                      onClick={() => toggleStage(st)}
                      className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                        active
                          ? "bg-forest-700 text-white"
                          : "border border-border-subtle bg-white text-charcoal-700 hover:bg-ivory-100"
                      }`}
                    >
                      {st}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block space-y-1.5">
                <span className="text-xs font-medium text-charcoal-700">
                  Minimum match score (%)
                </span>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={minMatchScore}
                  onChange={(e) => setMinMatchScore(Number(e.target.value))}
                  className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm"
                />
              </label>

              <label className="block space-y-1.5">
                <span className="text-xs font-medium text-charcoal-700">
                  Max founders per job (1–50)
                </span>
                <input
                  type="number"
                  min={1}
                  max={50}
                  value={maxFoundersPerJob}
                  onChange={(e) => setMaxFoundersPerJob(Number(e.target.value))}
                  className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm"
                />
              </label>
            </div>

            <div className="space-y-2.5">
              {[
                {
                  checked: discoveryEnabled,
                  onChange: setDiscoveryEnabled,
                  title: "Enable founder & startup discovery",
                  desc: "Search permitted public startup directory & keywords before matching.",
                },
                {
                  checked: enrichmentEnabled,
                  onChange: setEnrichmentEnabled,
                  title: "Enable permitted contact enrichment",
                  desc: "Inspect official public pages and configured providers without guessing emails.",
                },
                {
                  checked: autoDraftEnabled,
                  onChange: setAutoDraftEnabled,
                  title: "Enable automatic draft generation",
                  desc: "Prepare grounded pitches in Needs review (never sent without your approval).",
                },
                {
                  checked: autoFollowupEnabled,
                  onChange: setAutoFollowupEnabled,
                  title: "Suggest follow-up dates after sending",
                  desc: `Suggests a polite follow-up reminder ${followupDays} day(s) after a submitted email.`,
                },
              ].map((toggle) => (
                <label
                  key={toggle.title}
                  className="flex items-center justify-between gap-3 rounded-xl border border-border-subtle bg-ivory-50 px-4 py-2.5 cursor-pointer"
                >
                  <div>
                    <p className="text-xs font-semibold text-charcoal-900">{toggle.title}</p>
                    <p className="text-[11px] text-charcoal-500">{toggle.desc}</p>
                  </div>
                  <input
                    type="checkbox"
                    checked={toggle.checked}
                    onChange={(e) => toggle.onChange(e.target.checked)}
                    className="h-4 w-4 rounded border-border-strong text-forest-700"
                  />
                </label>
              ))}
            </div>

            {autoFollowupEnabled && (
              <label className="block space-y-1.5">
                <span className="text-xs font-medium text-charcoal-700">
                  Days after send to suggest follow-up
                </span>
                <input
                  type="number"
                  min={1}
                  max={30}
                  value={followupDays}
                  onChange={(e) => setFollowupDays(Number(e.target.value))}
                  className="h-9 w-32 rounded-xl border border-border-subtle bg-white px-3 text-sm"
                />
              </label>
            )}
          </div>
        </div>
      </Card>
    </div>
  );
}
