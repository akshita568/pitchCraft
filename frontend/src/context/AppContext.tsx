import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  apiClient,
  mapBackendProfileToUi,
  mergeMatchesIntoFounders,
} from "../api/client";
import type { ToastMessage, ToastTone } from "../components/ui/Toast";
import { EMPTY_PROFILE } from "../data/demoData";
import type {
  AutomationJob,
  AutomationSettings,
  AutomationSettingsUpdatePayload,
  DashboardStatsOut,
  DraftStatus,
  EmailAccountStatusResponse,
  EmailDraft,
  FounderRecord,
  OutreachRecord,
  RealEmailSendResult,
  RuntimeConfigStatus,
  StartupRecord,
  UserProfile,
} from "../types";

export interface WorkspacePreferences {
  defaultTone: EmailDraft["tone"];
  highlightProfileReviewPrompts: boolean;
}

const PREFS_STORAGE_KEY = "pitchcraft_workspace_preferences_v1";

const DEFAULT_PREFS: WorkspacePreferences = {
  defaultTone: "Concise Founder Note",
  highlightProfileReviewPrompts: true,
};

function readStoredPreferences(): WorkspacePreferences {
  try {
    const raw = window.localStorage.getItem(PREFS_STORAGE_KEY);
    if (!raw) return DEFAULT_PREFS;
    const parsed = JSON.parse(raw) as Partial<WorkspacePreferences>;
    return {
      defaultTone: parsed.defaultTone ?? DEFAULT_PREFS.defaultTone,
      highlightProfileReviewPrompts:
        parsed.highlightProfileReviewPrompts ?? DEFAULT_PREFS.highlightProfileReviewPrompts,
    };
  } catch {
    return DEFAULT_PREFS;
  }
}

interface AppContextValue {
  profile: UserProfile;
  startups: StartupRecord[];
  founders: FounderRecord[];
  drafts: EmailDraft[];
  outreach: OutreachRecord[];
  dashboardStats: DashboardStatsOut | null;
  configStatus: RuntimeConfigStatus | null;
  emailAccountStatus: EmailAccountStatusResponse | null;
  automationSettings: AutomationSettings | null;
  automationJobs: AutomationJob[];
  systemLoading: boolean;
  systemError: string | null;
  isRecomputingMatches: boolean;
  preferences: WorkspacePreferences;
  updatePreferences: (patch: Partial<WorkspacePreferences>) => void;
  toasts: ToastMessage[];
  notify: (tone: ToastTone, title: string, description?: string) => void;
  dismissToast: (id: string) => void;
  refreshAll: () => Promise<void>;
  refreshDashboardStats: () => Promise<void>;
  refreshEmailAccountStatus: () => Promise<void>;
  startGmailOAuth: () => Promise<string>;
  disconnectEmailAccount: (accountId: number, revokeRemote?: boolean) => Promise<void>;
  approveDraft: (draftId: string) => Promise<EmailDraft>;
  sendRealDraftEmail: (
    draftId: string,
    options?: { confirmAmbiguousRetry?: boolean }
  ) => Promise<RealEmailSendResult>;
  retryFailedDraftEmail: (
    draftId: string,
    options?: { confirmAmbiguousRetry?: boolean }
  ) => Promise<RealEmailSendResult>;
  generateFollowup: (draftId: string) => Promise<EmailDraft>;
  dismissFollowup: (draftId: string) => Promise<EmailDraft>;
  bulkOrganizeRecords: (draftIds: number[], status: DraftStatus) => Promise<void>;
  refreshAutomation: () => Promise<void>;
  saveAutomationSettings: (payload: AutomationSettingsUpdatePayload) => Promise<AutomationSettings>;
  startAutomationRun: () => Promise<AutomationJob>;
  retryAutomationRun: (jobId: number) => Promise<AutomationJob>;
  applyUploadedProfile: (uploaded: UserProfile) => Promise<void>;
  saveProfile: (
    updated: UserProfile,
    options?: { recomputeMatches?: boolean }
  ) => Promise<UserProfile>;
  toggleFounderShortlist: (founderId: string) => Promise<boolean>;
  addFounderNote: (founderId: string, content: string) => Promise<void>;
  removeFounderNote: (founderId: string, noteId: string) => Promise<void>;
  createDraftForFounder: (founderId: string, tone: EmailDraft["tone"]) => Promise<EmailDraft>;
  updateDraft: (
    draftId: string,
    patch: { subject?: string; body?: string; status?: DraftStatus }
  ) => Promise<EmailDraft>;
  regenerateDraft: (draftId: string, tone: EmailDraft["tone"]) => Promise<EmailDraft>;
  deleteDraft: (draftId: string) => Promise<void>;
  sendTestDraftEmail: (draftId: string) => Promise<{
    recipientEmail: string;
    deliveryMode: "smtp" | "simulated";
    smtpResult: string;
    message: string;
    draftStatus: DraftStatus;
    sentAt: string | null;
  }>;
  updateOutreachStatus: (
    draftId: string,
    patch: { status?: DraftStatus; notes?: string }
  ) => Promise<void>;
  addOutreachFollowUpNote: (draftId: string, note: string) => Promise<void>;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [profile, setProfile] = useState<UserProfile>(EMPTY_PROFILE);
  const [startups, setStartups] = useState<StartupRecord[]>([]);
  const [founders, setFounders] = useState<FounderRecord[]>([]);
  const [drafts, setDrafts] = useState<EmailDraft[]>([]);
  const [outreach, setOutreach] = useState<OutreachRecord[]>([]);
  const [dashboardStats, setDashboardStats] = useState<DashboardStatsOut | null>(null);
  const [configStatus, setConfigStatus] = useState<RuntimeConfigStatus | null>(null);
  const [emailAccountStatus, setEmailAccountStatus] =
    useState<EmailAccountStatusResponse | null>(null);
  const [automationSettings, setAutomationSettings] =
    useState<AutomationSettings | null>(null);
  const [automationJobs, setAutomationJobs] = useState<AutomationJob[]>([]);
  const [systemLoading, setSystemLoading] = useState(true);
  const [systemError, setSystemError] = useState<string | null>(null);
  const [isRecomputingMatches, setIsRecomputingMatches] = useState(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [preferences, setPreferences] = useState<WorkspacePreferences>(readStoredPreferences);
  const inFlightMatchesRef = useRef<Map<number, Promise<Awaited<ReturnType<typeof apiClient.generateMatches>>>>>(new Map());

  const runGenerateMatchesOnce = useCallback((profileId: number) => {
    const existing = inFlightMatchesRef.current.get(profileId);
    if (existing) return existing;
    const promise = apiClient.generateMatches(profileId).finally(() => {
      inFlightMatchesRef.current.delete(profileId);
    });
    inFlightMatchesRef.current.set(profileId, promise);
    return promise;
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback(
    (tone: ToastTone, title: string, description?: string) => {
      const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { id, tone, title, description }]);
      window.setTimeout(() => {
        dismissToast(id);
      }, 4800);
    },
    [dismissToast]
  );

  const updatePreferences = useCallback((patch: Partial<WorkspacePreferences>) => {
    setPreferences((prev) => {
      const next = { ...prev, ...patch };
      try {
        window.localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage quota errors
      }
      return next;
    });
  }, []);

  const refreshDashboardStats = useCallback(async () => {
    try {
      const stats = await apiClient.getDashboardStats();
      setDashboardStats(stats);
    } catch (err) {
      notify(
        "warning",
        "Could not refresh metrics",
        err instanceof Error ? err.message : undefined
      );
    }
  }, [notify]);

  const refreshEmailAccountStatus = useCallback(async () => {
    try {
      const [acctStatus, cfg] = await Promise.all([
        apiClient.getEmailAccountStatus(),
        apiClient.getConfigStatus(),
      ]);
      setEmailAccountStatus(acctStatus);
      setConfigStatus(cfg);
    } catch (err) {
      notify(
        "warning",
        "Could not refresh connection status",
        err instanceof Error ? err.message : undefined
      );
    }
  }, [notify]);

  const syncWorkspaceState = useCallback(async () => {
    setSystemLoading(true);
    setSystemError(null);
    try {
      const [startupList, founderList] = await Promise.all([
        apiClient.listStartups(),
        apiClient.listFounders(),
      ]);
      setStartups(startupList);
      setFounders(founderList);

      const [cfgResult, acctResult, autoCfgResult, autoJobsResult, profileResult] =
        await Promise.allSettled([
          apiClient.getConfigStatus(),
          apiClient.getEmailAccountStatus(),
          apiClient.getAutomationSettings(),
          apiClient.listAutomationJobs(),
          apiClient.getLatestProfile(),
        ]);

      if (cfgResult.status === "fulfilled") setConfigStatus(cfgResult.value);
      if (acctResult.status === "fulfilled") setEmailAccountStatus(acctResult.value);
      if (autoCfgResult.status === "fulfilled") setAutomationSettings(autoCfgResult.value);
      if (autoJobsResult.status === "fulfilled") setAutomationJobs(autoJobsResult.value);

      let activeProfile: UserProfile = EMPTY_PROFILE;
      if (profileResult.status === "fulfilled" && profileResult.value) {
        activeProfile = mapBackendProfileToUi(profileResult.value, profileResult.value.id);
      }
      setProfile(activeProfile);

      if (activeProfile.id) {
        const numericId = Number(activeProfile.id);
        try {
          let matches = await apiClient.getMatchingResults(numericId);
          if (matches.length === 0 && founderList.length > 0) {
            matches = await runGenerateMatchesOnce(numericId);
          }
          setFounders(mergeMatchesIntoFounders(founderList, matches));
        } catch (matchErr) {
          notify(
            "warning",
            "Loaded founders; match scores pending",
            matchErr instanceof Error ? matchErr.message : undefined
          );
        }

        const [draftsRes, outreachRes, statsRes] = await Promise.allSettled([
          apiClient.listEmailDrafts(numericId),
          apiClient.listOutreachRecords({ include_archived: true }),
          apiClient.getDashboardStats(),
        ]);
        if (draftsRes.status === "fulfilled") setDrafts(draftsRes.value);
        if (outreachRes.status === "fulfilled") setOutreach(outreachRes.value);
        if (statsRes.status === "fulfilled") setDashboardStats(statsRes.value);
      } else {
        const [draftsRes, outreachRes, statsRes] = await Promise.allSettled([
          apiClient.listEmailDrafts(),
          apiClient.listOutreachRecords({ include_archived: true }),
          apiClient.getDashboardStats(),
        ]);
        if (draftsRes.status === "fulfilled") setDrafts(draftsRes.value);
        if (outreachRes.status === "fulfilled") setOutreach(outreachRes.value);
        if (statsRes.status === "fulfilled") setDashboardStats(statsRes.value);
      }
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Unable to connect to PitchCraft backend services.";
      setSystemError(message);
    } finally {
      setSystemLoading(false);
    }
  }, [notify, runGenerateMatchesOnce]);

  useEffect(() => {
    void syncWorkspaceState();
  }, [syncWorkspaceState]);

  const refreshMatchesAndStats = useCallback(async (profileId: number) => {
    setIsRecomputingMatches(true);
    try {
      const [matches, founderList, stats] = await Promise.all([
        runGenerateMatchesOnce(profileId),
        apiClient.listFounders(),
        apiClient.getDashboardStats().catch(() => null),
      ]);
      setFounders(mergeMatchesIntoFounders(founderList, matches));
      if (stats) setDashboardStats(stats);
    } finally {
      setIsRecomputingMatches(false);
    }
  }, [runGenerateMatchesOnce]);

  const applyUploadedProfile = useCallback(
    async (uploaded: UserProfile) => {
      setProfile(uploaded);
      if (uploaded.id) {
        try {
          await refreshMatchesAndStats(Number(uploaded.id));
        } catch (err) {
          notify(
            "warning",
            "Profile saved, match refresh pending",
            err instanceof Error ? err.message : undefined
          );
        }
      }
    },
    [notify, refreshMatchesAndStats]
  );

  const saveProfile = useCallback(
    async (updated: UserProfile, options?: { recomputeMatches?: boolean }) => {
      const rawSaved = updated.id
        ? await apiClient.updateProfile(Number(updated.id), updated)
        : await apiClient.createProfile(updated);
      const saved = mapBackendProfileToUi(rawSaved, rawSaved.id);
      setProfile(saved);

      if ((options?.recomputeMatches ?? true) && saved.id) {
        await refreshMatchesAndStats(Number(saved.id));
      } else {
        await refreshDashboardStats();
      }
      return saved;
    },
    [refreshDashboardStats, refreshMatchesAndStats]
  );

  const toggleFounderShortlist = useCallback(
    async (founderId: string) => {
      const current = founders.find((f) => f.id === founderId);
      const nextShortlisted = !(current?.isShortlisted ?? false);
      const numericProfileId = profile.id ? Number(profile.id) : undefined;
      await apiClient.toggleShortlist(Number(founderId), nextShortlisted, numericProfileId);

      setFounders((prev) =>
        prev.map((f) =>
          f.id === founderId ? { ...f, isShortlisted: nextShortlisted } : f
        )
      );
      await refreshDashboardStats();
      notify(
        "success",
        nextShortlisted ? "Founder saved" : "Removed from saved founders",
        current ? `${current.fullName} · ${current.startupName ?? ""}` : undefined
      );
      return nextShortlisted;
    },
    [founders, notify, profile.id, refreshDashboardStats]
  );

  const addFounderNote = useCallback(
    async (founderId: string, content: string) => {
      const trimmed = content.trim();
      if (!trimmed) return;
      await apiClient.addFounderNote(Number(founderId), trimmed);
      await refreshDashboardStats();
      notify("success", "Note saved");
    },
    [notify, refreshDashboardStats]
  );

  const removeFounderNote = useCallback(
    async (founderId: string, noteId: string) => {
      await apiClient.deleteFounderNote(Number(founderId), Number(noteId));
      notify("info", "Note deleted");
    },
    [notify]
  );

  const refreshDraftsOutreachAndStats = useCallback(async () => {
    const numericProfileId = profile.id ? Number(profile.id) : undefined;
    const [draftList, outreachList, stats] = await Promise.all([
      apiClient.listEmailDrafts(numericProfileId),
      apiClient.listOutreachRecords({ include_archived: true }),
      apiClient.getDashboardStats(),
    ]);
    setDrafts(draftList);
    setOutreach(outreachList);
    setDashboardStats(stats);
  }, [profile.id]);

  const createDraftForFounder = useCallback(
    async (founderId: string, tone: EmailDraft["tone"]) => {
      const numericProfileId = Number(profile.id);
      if (!numericProfileId) {
        throw new Error("Save your profile first so PitchCraft can personalise your pitch.");
      }
      const created = await apiClient.generateEmailDraft(
        numericProfileId,
        Number(founderId),
        tone
      );
      await refreshDraftsOutreachAndStats();
      notify("success", "Pitch draft generated", `${created.founderName} · ${created.startupName}`);
      return created;
    },
    [notify, profile.id, refreshDraftsOutreachAndStats]
  );

  const updateDraft = useCallback(
    async (
      draftId: string,
      patch: { subject?: string; body?: string; status?: DraftStatus }
    ) => {
      const updated = await apiClient.updateEmailDraft(Number(draftId), patch);
      setDrafts((prev) => prev.map((d) => (d.id === draftId ? updated : d)));
      const [outreachList, stats] = await Promise.all([
        apiClient.listOutreachRecords({ include_archived: true }),
        apiClient.getDashboardStats(),
      ]);
      setOutreach(outreachList);
      setDashboardStats(stats);
      return updated;
    },
    []
  );

  const regenerateDraft = useCallback(
    async (draftId: string, tone: EmailDraft["tone"]) => {
      const updated = await apiClient.regenerateEmailDraft(Number(draftId), tone);
      setDrafts((prev) => prev.map((d) => (d.id === draftId ? updated : d)));
      const [outreachList, stats] = await Promise.all([
        apiClient.listOutreachRecords({ include_archived: true }),
        apiClient.getDashboardStats(),
      ]);
      setOutreach(outreachList);
      setDashboardStats(stats);
      notify("success", "Pitch regenerated");
      return updated;
    },
    [notify]
  );

  const deleteDraft = useCallback(
    async (draftId: string) => {
      await apiClient.deleteEmailDraft(Number(draftId));
      setDrafts((prev) => prev.filter((d) => d.id !== draftId));
      setOutreach((prev) => prev.filter((o) => o.draftId !== draftId));
      await refreshDashboardStats();
      notify("info", "Pitch deleted");
    },
    [notify, refreshDashboardStats]
  );

  const sendTestDraftEmail = useCallback(
    async (draftId: string) => {
      const result = await apiClient.sendTestEmail(Number(draftId));
      await refreshDraftsOutreachAndStats();
      if (result.delivery_mode === "smtp") {
        notify(
          "success",
          "Test email accepted by mail server",
          `Sent to configured test inbox (${result.recipient_email}).`
        );
      } else {
        notify(
          "info",
          "Simulated preview recorded",
          "SMTP credentials are not configured, so no email left the server."
        );
      }
      return {
        recipientEmail: result.recipient_email,
        deliveryMode: result.delivery_mode,
        smtpResult: result.smtp_result,
        message: result.message,
        draftStatus: result.draft_status,
        sentAt: result.sent_at,
      };
    },
    [notify, refreshDraftsOutreachAndStats]
  );

  const startGmailOAuth = useCallback(async () => {
    const res = await apiClient.startGmailConnectUrl();
    return res.authorization_url;
  }, []);

  const disconnectEmailAccount = useCallback(
    async (accountId: number, revokeRemote = true) => {
      const res = await apiClient.disconnectEmailAccount(accountId, revokeRemote);
      await refreshEmailAccountStatus();
      notify("info", "Email account disconnected", res.message);
    },
    [notify, refreshEmailAccountStatus]
  );

  const approveDraft = useCallback(
    async (draftId: string) => {
      const updated = await apiClient.approveEmailDraft(draftId);
      setDrafts((prev) => prev.map((d) => (d.id === draftId ? updated : d)));
      await refreshDraftsOutreachAndStats();
      notify("success", "Pitch approved", "Ready for final confirmation and sending.");
      return updated;
    },
    [notify, refreshDraftsOutreachAndStats]
  );

  const sendRealDraftEmail = useCallback(
    async (draftId: string, options?: { confirmAmbiguousRetry?: boolean }) => {
      try {
        const res = await apiClient.sendRealEmailDraft(draftId, {
          confirmSend: true,
          confirmAmbiguousRetry: options?.confirmAmbiguousRetry,
        });
        await refreshDraftsOutreachAndStats();
        notify(
          "success",
          "Email submitted via Gmail",
          `Message ID: ${res.provider_message_id}. Provider accepted for delivery to ${res.recipient_email}.`
        );
        return res;
      } catch (err) {
        await refreshDraftsOutreachAndStats();
        throw err;
      }
    },
    [notify, refreshDraftsOutreachAndStats]
  );

  const retryFailedDraftEmail = useCallback(
    async (draftId: string, options?: { confirmAmbiguousRetry?: boolean }) => {
      try {
        const res = await apiClient.retryFailedEmailDraft(draftId, {
          confirmSend: true,
          confirmAmbiguousRetry: options?.confirmAmbiguousRetry,
        });
        await refreshDraftsOutreachAndStats();
        notify(
          "success",
          "Retry succeeded — submitted via Gmail",
          `Message ID: ${res.provider_message_id}.`
        );
        return res;
      } catch (err) {
        await refreshDraftsOutreachAndStats();
        throw err;
      }
    },
    [notify, refreshDraftsOutreachAndStats]
  );

  const generateFollowup = useCallback(
    async (draftId: string) => {
      const created = await apiClient.generateFollowupDraft(draftId);
      await refreshDraftsOutreachAndStats();
      notify(
        "success",
        "Follow-up draft ready for review",
        "Check Needs review before approving or sending."
      );
      return created;
    },
    [notify, refreshDraftsOutreachAndStats]
  );

  const dismissFollowup = useCallback(
    async (draftId: string) => {
      const updated = await apiClient.cancelSuggestedFollowup(draftId);
      await refreshDraftsOutreachAndStats();
      notify("info", "Suggested follow-up canceled");
      return updated;
    },
    [notify, refreshDraftsOutreachAndStats]
  );

  const bulkOrganizeRecords = useCallback(
    async (draftIds: number[], status: DraftStatus) => {
      const res = await apiClient.bulkOrganizeOutreach(draftIds, status);
      await refreshDraftsOutreachAndStats();
      notify("success", `Organized ${res.updated_count} pitch(es)`);
    },
    [notify, refreshDraftsOutreachAndStats]
  );

  const refreshAutomation = useCallback(async () => {
    const [cfg, jobs] = await Promise.all([
      apiClient.getAutomationSettings(profile.id ? Number(profile.id) : undefined).catch(() => null),
      apiClient.listAutomationJobs().catch(() => []),
    ]);
    if (cfg) setAutomationSettings(cfg);
    setAutomationJobs(jobs);
  }, [profile.id]);

  const saveAutomationSettings = useCallback(
    async (payload: AutomationSettingsUpdatePayload) => {
      const saved = await apiClient.updateAutomationSettings({
        ...payload,
        profile_id: profile.id ? Number(profile.id) : payload.profile_id,
      });
      setAutomationSettings(saved);
      notify("success", "Automation settings saved");
      return saved;
    },
    [notify, profile.id]
  );

  const startAutomationRun = useCallback(async () => {
    const job = await apiClient.startAutomationJob(
      profile.id ? Number(profile.id) : undefined
    );
    setAutomationJobs((prev) => [job, ...prev.filter((j) => j.id !== job.id)]);
    notify("info", "Outreach assistant started", "Discovering founders & preparing pitches...");
    return job;
  }, [notify, profile.id]);

  const retryAutomationRun = useCallback(
    async (jobId: number) => {
      const job = await apiClient.retryAutomationJob(jobId);
      setAutomationJobs((prev) => [job, ...prev.filter((j) => j.id !== job.id)]);
      notify("info", "Re-running automation job", `Job #${job.id} queued cleanly.`);
      return job;
    },
    [notify]
  );

  useEffect(() => {
    const hasActiveJob = automationJobs.some(
      (j) => j.status === "queued" || j.status === "running"
    );
    if (!hasActiveJob) return;

    const timer = window.setInterval(() => {
      void (async () => {
        const jobs = await apiClient.listAutomationJobs().catch(() => null);
        if (!jobs) return;
        setAutomationJobs(jobs);
        const stillRunning = jobs.some(
          (j) => j.status === "queued" || j.status === "running"
        );
        if (!stillRunning) {
          await syncWorkspaceState();
        }
      })();
    }, 1200);

    return () => window.clearInterval(timer);
  }, [automationJobs, syncWorkspaceState]);

  const updateOutreachStatus = useCallback(
    async (draftId: string, patch: { status?: DraftStatus; notes?: string }) => {
      await apiClient.updateOutreachRecord(Number(draftId), {
        email_status: patch.status,
        notes: patch.notes,
      });
      await refreshDraftsOutreachAndStats();
      notify("success", "Outreach status updated");
    },
    [notify, refreshDraftsOutreachAndStats]
  );

  const addOutreachFollowUpNote = useCallback(
    async (draftId: string, note: string) => {
      await apiClient.addOutreachFollowUpNote(Number(draftId), note);
      await refreshDraftsOutreachAndStats();
      notify("success", "Follow-up note added");
    },
    [notify, refreshDraftsOutreachAndStats]
  );

  return (
    <AppContext.Provider
      value={{
        profile,
        startups,
        founders,
        drafts,
        outreach,
        dashboardStats,
        configStatus,
        emailAccountStatus,
        automationSettings,
        automationJobs,
        systemLoading,
        systemError,
        isRecomputingMatches,
        preferences,
        updatePreferences,
        toasts,
        notify,
        dismissToast,
        refreshAll: syncWorkspaceState,
        refreshDashboardStats,
        refreshEmailAccountStatus,
        startGmailOAuth,
        disconnectEmailAccount,
        approveDraft,
        sendRealDraftEmail,
        retryFailedDraftEmail,
        generateFollowup,
        dismissFollowup,
        bulkOrganizeRecords,
        refreshAutomation,
        saveAutomationSettings,
        startAutomationRun,
        retryAutomationRun,
        applyUploadedProfile,
        saveProfile,
        toggleFounderShortlist,
        addFounderNote,
        removeFounderNote,
        createDraftForFounder,
        updateDraft,
        regenerateDraft,
        deleteDraft,
        sendTestDraftEmail,
        updateOutreachStatus,
        addOutreachFollowUpNote,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useApp must be used inside AppProvider");
  }
  return ctx;
}
