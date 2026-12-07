import type {
  AutomationJob,
  AutomationSettings,
  AutomationSettingsUpdatePayload,
  BackendEmailDraftOut,
  BackendFounderContactOut,
  BackendFounderNoteOut,
  BackendFounderOut,
  BackendMatchResultOut,
  BackendOutreachRecordOut,
  BackendProfileOut,
  BackendStartupOut,
  ContactDiscoveryResult,
  DashboardStatsOut,
  DraftStatus,
  EducationItem,
  EmailAccountStatusResponse,
  EmailDraft,
  ExperienceItem,
  FounderContactRecord,
  FounderRecord,
  HealthResponse,
  OutreachRecord,
  ProjectItem,
  RealEmailSendResult,
  ResumeUploadApiResponse,
  RuntimeConfigStatus,
  StartupRecord,
  UserProfile,
} from "../types";
import { formatUtcTimestamp, normalizeStatusSlug } from "../utils/outreachStatus";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  const response = await fetch(url, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`;
    const contentType = response.headers.get("content-type") ?? "";
    if (contentType.includes("text/html")) {
      throw new ApiError(
        response.status,
        "Backend API endpoint returned HTML instead of JSON. Verify VITE_API_BASE_URL points to the FastAPI backend."
      );
    }
    try {
      const payload = (await response.json()) as { detail?: unknown };
      if (payload?.detail) {
        detail = typeof payload.detail === "string" ? payload.detail : JSON.stringify(payload.detail);
      }
    } catch {
      // Fallback to generic HTTP error when response is not JSON
    }
    throw new ApiError(response.status, detail);
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("text/html")) {
    throw new ApiError(
      502,
      "Backend API returned HTML instead of JSON. Check VITE_API_BASE_URL in your deployment settings."
    );
  }

  return (await response.json()) as T;
}

function mapExperienceList(raw: Array<Record<string, unknown>>, prefix: string): ExperienceItem[] {
  return (raw || []).map((item, idx) => ({
    id: `${prefix}-${idx}`,
    company: String(item.company ?? ""),
    role: String(item.role ?? ""),
    duration: String(item.duration ?? ""),
    location: String(item.location ?? ""),
    summary: String(item.summary ?? ""),
  }));
}

function mapEducationList(raw: Array<Record<string, unknown>>): EducationItem[] {
  return (raw || []).map((item, idx) => ({
    id: `edu-${idx}`,
    institution: String(item.institution ?? ""),
    degree: String(item.degree ?? ""),
    field: String(item.field ?? ""),
    period: String(item.period ?? ""),
    highlights: item.highlights ? String(item.highlights) : "",
  }));
}

function mapProjectList(raw: Array<Record<string, unknown>>): ProjectItem[] {
  return (raw || []).map((item, idx) => ({
    id: `proj-${idx}`,
    name: String(item.name ?? ""),
    description: String(item.description ?? ""),
    techStack: Array.isArray(item.tech_stack)
      ? item.tech_stack.map(String)
      : Array.isArray(item.techStack)
      ? item.techStack.map(String)
      : [],
    link: item.link ? String(item.link) : "",
  }));
}

export function mapBackendProfileToUi(
  raw: BackendProfileOut | ResumeUploadApiResponse["extracted"],
  profileId?: number
): UserProfile {
  return {
    id: profileId ?? ("id" in raw ? raw.id : undefined),
    fullName: raw.full_name ?? "",
    email: raw.email ?? "",
    phone: raw.phone ?? "",
    university: raw.university ?? "",
    degree: raw.degree ?? "",
    graduationYear: raw.graduation_year ?? "",
    summary: raw.career_goals ?? "",
    resumeFilename: raw.resume_filename ?? null,
    resumeText: raw.resume_text ?? null,
    sourceType: raw.resume_filename ? "pdf_upload" : "manual",
    education: mapEducationList(raw.education || []),
    skills: raw.skills ?? [],
    programmingLanguages: raw.programming_languages ?? [],
    frameworks: raw.frameworks ?? [],
    tools: raw.tools ?? [],
    experience: mapExperienceList(raw.experience || [], "exp"),
    internships: mapExperienceList(raw.internships || [], "int"),
    projects: mapProjectList(raw.projects || []),
    extracurriculars: raw.extracurriculars ?? [],
    interests: raw.interests ?? [],
    flaggedFields: raw.flagged_fields ?? [],
  };
}

export function mapUiProfileToBackendPayload(profile: UserProfile) {
  return {
    full_name: profile.fullName,
    email: profile.email,
    phone: profile.phone,
    university: profile.university,
    degree: profile.degree,
    graduation_year: profile.graduationYear,
    education: profile.education.map((e) => ({
      institution: e.institution,
      degree: e.degree,
      field: e.field,
      period: e.period,
      highlights: e.highlights ?? "",
    })),
    skills: profile.skills,
    programming_languages: profile.programmingLanguages,
    frameworks: profile.frameworks,
    tools: profile.tools,
    experience: profile.experience.map((e) => ({
      company: e.company,
      role: e.role,
      duration: e.duration,
      location: e.location,
      summary: e.summary,
    })),
    internships: profile.internships.map((e) => ({
      company: e.company,
      role: e.role,
      duration: e.duration,
      location: e.location,
      summary: e.summary,
    })),
    projects: profile.projects.map((p) => ({
      name: p.name,
      description: p.description,
      tech_stack: p.techStack,
      link: p.link ?? "",
    })),
    extracurriculars: profile.extracurriculars,
    interests: profile.interests,
    career_goals: profile.summary,
    flagged_fields: profile.flaggedFields,
    resume_filename: profile.resumeFilename,
    resume_text: profile.resumeText,
  };
}

function formatVerificationLabel(status: string, isDemo: boolean): StartupRecord["verificationStatus"] {
  if (isDemo) return "Illustrative Demo";
  if (status === "verified") return "Verified";
  if (status === "publicly_listed") return "Publicly Listed";
  if (status === "missing") return "Missing";
  return "Unverified";
}

function hostFromUrl(url: string | null): string {
  if (!url) return "No website listed";
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export function mapBackendStartupToUi(s: BackendStartupOut): StartupRecord {
  return {
    id: String(s.id),
    name: s.name,
    tagline: s.description,
    description: s.description,
    industry: s.industry,
    stage: s.stage || "Undisclosed",
    location: s.headquarters,
    websiteLabel: hostFromUrl(s.website),
    websiteUrl: s.website,
    sourceUrl: s.source_url,
    dateResearched: s.date_researched || s.created_at.slice(0, 10),
    provenanceStatus: s.provenance_status,
    focusAreas: [s.industry],
    founderCount: s.founder_count,
    foundersBrief: s.founders,
    isDemoData: s.is_demo,
    verificationStatus: formatVerificationLabel(s.provenance_status, s.is_demo),
    sources: [
      {
        label: s.source_url ? hostFromUrl(s.source_url) : "Public directory",
        sourceType: s.is_demo ? "demo_seed" : "public_directory",
        provenanceStatus: s.provenance_status,
        url: s.source_url,
        verifiedAt: s.date_researched || s.created_at.slice(0, 10),
        robotsChecked: true,
      },
    ],
  };
}

export function mapBackendContactToUi(c: BackendFounderContactOut): FounderContactRecord {
  return {
    id: String(c.id),
    founderId: String(c.founder_id),
    startupId: String(c.startup_id),
    email: c.email,
    sourceUrl: c.source_url,
    sourceType: c.source_type,
    dateDiscovered: c.date_discovered,
    verificationMethod: c.verification_method,
    verificationTimestamp: c.verification_timestamp,
    confidenceLevel: c.confidence_level,
    verificationStatus: c.verification_status,
    verificationNotes: c.verification_notes,
    isPrimary: c.is_primary,
    verifications: (c.verifications || []).map((v) => ({
      id: String(v.id),
      contactId: String(v.contact_id),
      verificationMethod: v.verification_method,
      verificationStatus: v.verification_status,
      confidenceLevel: v.confidence_level,
      details: v.details,
      mxHosts: v.mx_hosts || [],
      providerName: v.provider_name,
      verifiedAt: v.verified_at,
    })),
  };
}

export function mapBackendFounderToUi(f: BackendFounderOut): FounderRecord {
  const emailLabel =
    f.email_status === "verified"
      ? "Verified"
      : f.email_status === "publicly_listed"
      ? "Publicly listed"
      : "Contact not publicly listed";

  return {
    id: String(f.id),
    startupId: String(f.startup_id),
    startupName: f.startup?.name,
    startupIndustry: f.startup?.industry,
    startupStage: f.startup?.stage || "Undisclosed",
    startupDescription: f.startup?.description,
    startupWebsiteUrl: f.startup?.website ?? null,
    startupSourceUrl: f.startup?.source_url ?? null,
    dateResearched: f.startup?.date_researched ?? undefined,
    fullName: f.full_name,
    role: f.role,
    location: f.startup?.headquarters ?? "India",
    bio: f.biography,
    linkedinUrl: f.linkedin_url,
    education: (f.education || []).map(String),
    previousCompanies: (f.experience || []).map(String),
    achievements: (f.achievements || []).map(String),
    email: f.email,
    emailStatus: f.email_status,
    provenanceStatus: f.provenance_status,
    fieldProvenance: f.field_provenance || {},
    sourceUrl: f.source_url,
    contactVerification: emailLabel,
    matchScore: f.match ? Math.round(f.match.overall_score) : null,
    matchCategory: f.match ? f.match.match_category : null,
    matchBreakdown: f.match
      ? {
          technicalSkillOverlap: f.match.skills_score,
          industryProjectRelevance: f.match.industry_score,
          educationBackground: f.match.education_score,
          sharedInterestsExperiences: f.match.interests_score,
          careerGoalsRoleFit: f.match.career_fit_score,
        }
      : null,
    commonalities: f.match ? f.match.match_reasons : [],
    scoringMethod: f.match?.scoring_method,
    isShortlisted: Boolean(f.is_shortlisted),
    notes: (f.notes || []).map((n) => ({
      id: String(n.id),
      founderId: String(n.founder_id),
      content: n.content,
      createdAt: n.created_at,
    })),
    contacts: (f.contacts || []).map(mapBackendContactToUi),
    isDemoData: f.is_demo,
    sources: (f.sources || []).map((src) => ({
      label: src.claim_supported,
      sourceType: src.source_type,
      provenanceStatus: src.provenance_status,
      url: src.source_url,
      verifiedAt: src.last_verified_at.slice(0, 10),
      robotsChecked: true,
    })),
  };
}

export function mapBackendDraftToUi(d: BackendEmailDraftOut): EmailDraft {
  return {
    id: String(d.id),
    founderId: String(d.founder_id),
    founderName: d.founder?.full_name ?? `Founder #${d.founder_id}`,
    founderRole: d.founder?.role,
    founderLocation: d.founder?.startup?.headquarters,
    founderBio: d.founder?.biography,
    founderEmail: d.founder?.email ?? null,
    founderEmailStatus: d.founder?.email_status ?? "missing",
    startupId: d.founder ? String(d.founder.startup_id) : undefined,
    startupName: d.founder?.startup?.name ?? "Startup",
    startupIndustry: d.founder?.startup?.industry,
    startupWebsiteUrl: d.founder?.startup?.website ?? null,
    subject: d.subject,
    body: d.body,
    tone: d.tone || "Concise Founder Note",
    status: normalizeStatusSlug(d.status),
    generationMode: d.generation_method === "ollama" ? "ollama" : "template_fallback",
    modelName: d.generation_method === "ollama" ? "Local AI (Llama 3.2)" : "Smart Template",
    personalisationExplanation: d.personalisation_explanation || "",
    factsReferenced: d.facts_referenced ?? [],
    wordCount: d.word_count,
    matchScore: d.match_score,
    matchReasons: d.match_reasons ?? [],
    commonalitiesUsed: d.match_reasons?.length ? d.match_reasons : d.commonalities_used ?? [],
    notes: d.notes ?? "",
    testSentAt: d.test_sent_at ?? null,
    testDeliveryMode: d.test_delivery_mode ?? null,
    testRecipientUsed: d.test_recipient_used ?? null,
    lastSmtpResult: d.last_smtp_result ?? null,
    approvedAt: d.approved_at ?? null,
    providerUsed: d.provider_used ?? null,
    providerMessageId: d.provider_message_id ?? null,
    senderEmailUsed: d.sender_email_used ?? null,
    recipientEmailUsed: d.recipient_email_used ?? null,
    recipientSourceUrl: d.recipient_source_url ?? null,
    submittedAt: d.submitted_at ?? null,
    lastSendError: d.last_send_error ?? null,
    sendAttempts: d.send_attempts ?? 0,
    isFollowup: Boolean(d.is_followup),
    parentDraftId: d.parent_draft_id ?? null,
    suggestedFollowupAt: d.suggested_followup_at ?? null,
    followupStatus: d.followup_status ?? "none",
    createdAt: formatUtcTimestamp(d.created_at),
    updatedAt: formatUtcTimestamp(d.updated_at),
    isDemoData: d.founder?.is_demo ?? false,
  };
}

export function mapBackendOutreachRecordToUi(r: BackendOutreachRecordOut): OutreachRecord {
  return {
    id: String(r.id),
    draftId: String(r.draft_id),
    founderId: String(r.founder_id),
    contactName: r.founder_name,
    founderRole: r.founder_role,
    startupName: r.company_name,
    startupIndustry: r.startup_industry,
    emailSubject: r.email_subject,
    emailStatus: normalizeStatusSlug(r.email_status),
    dateCreated: formatUtcTimestamp(r.date_created),
    dateTestSent: r.date_test_sent ? formatUtcTimestamp(r.date_test_sent) : null,
    dateSubmitted: r.date_submitted ? formatUtcTimestamp(r.date_submitted) : null,
    lastActivity: formatUtcTimestamp(r.last_activity),
    testDeliveryMode: r.test_delivery_mode ?? null,
    testRecipientUsed: r.test_recipient_used ?? null,
    providerUsed: r.provider_used ?? null,
    providerMessageId: r.provider_message_id ?? null,
    senderEmailUsed: r.sender_email_used ?? null,
    recipientEmailUsed: r.recipient_email_used ?? null,
    lastSendError: r.last_send_error ?? null,
    lastSmtpResult: r.last_smtp_result ?? null,
    isFollowup: Boolean(r.is_followup),
    parentDraftId: r.parent_draft_id ?? null,
    suggestedFollowupAt: r.suggested_followup_at ?? null,
    followupStatus: r.followup_status ?? "none",
    notes: r.notes || "",
    timeline: (r.timeline || []).map((ev) => ({
      id: String(ev.id),
      draftId: String(ev.draft_id),
      eventType: ev.event_type,
      recipientEmail: ev.recipient_email,
      deliveryMode: ev.delivery_mode,
      smtpResult: ev.smtp_result,
      notes: ev.notes,
      eventTimestamp: formatUtcTimestamp(ev.event_timestamp),
    })),
    isDemoData: false,
  };
}

export function mergeMatchesIntoFounders(
  founders: FounderRecord[],
  matches: BackendMatchResultOut[]
): FounderRecord[] {
  if (!matches.length) return founders;
  const matchMap = new Map(matches.map((m) => [String(m.founder_id), m]));

  const merged = founders.map((f) => {
    const m = matchMap.get(f.id);
    if (!m) return f;
    return {
      ...f,
      matchScore: Math.round(m.overall_score),
      matchCategory: m.match_category,
      matchBreakdown: {
        technicalSkillOverlap: m.skills_score,
        industryProjectRelevance: m.industry_score,
        educationBackground: m.education_score,
        sharedInterestsExperiences: m.interests_score,
        careerGoalsRoleFit: m.career_fit_score,
      },
      commonalities: m.match_reasons,
      scoringMethod: m.scoring_method,
    };
  });

  return merged.sort((a, b) => (b.matchScore ?? -1) - (a.matchScore ?? -1));
}

export const apiClient = {
  getHealth: () => request<HealthResponse>("/api/health"),
  getConfigStatus: () => request<RuntimeConfigStatus>("/api/config/status"),
  getDashboardStats: () => request<DashboardStatsOut>("/api/dashboard/stats"),

  generateMatches: (profileId: number) =>
    request<BackendMatchResultOut[]>("/api/matching/generate", {
      method: "POST",
      body: JSON.stringify({ profile_id: profileId }),
    }),

  getMatchingResults: (profileId?: number) => {
    const qs = profileId ? `?profile_id=${profileId}` : "";
    return request<BackendMatchResultOut[]>(`/api/matching/results${qs}`);
  },

  getLatestProfile: async (): Promise<BackendProfileOut | null> => {
    try {
      return await request<BackendProfileOut>("/api/profiles/latest");
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        return null;
      }
      throw err;
    }
  },

  createProfile: (profile: UserProfile) =>
    request<BackendProfileOut>("/api/profiles", {
      method: "POST",
      body: JSON.stringify(mapUiProfileToBackendPayload(profile)),
    }),

  updateProfile: (profileId: number, profile: UserProfile) =>
    request<BackendProfileOut>(`/api/profiles/${profileId}`, {
      method: "PUT",
      body: JSON.stringify(mapUiProfileToBackendPayload(profile)),
    }),

  listStartups: async (params?: {
    q?: string;
    industry?: string;
    location?: string;
    provenance_status?: string;
  }): Promise<StartupRecord[]> => {
    const query = new URLSearchParams();
    if (params?.q) query.set("q", params.q);
    if (params?.industry && params.industry !== "All") query.set("industry", params.industry);
    if (params?.location && params.location !== "All") query.set("location", params.location);
    if (params?.provenance_status && params.provenance_status !== "All") {
      query.set("provenance_status", params.provenance_status);
    }
    const qs = query.toString();
    const rows = await request<BackendStartupOut[]>(`/api/startups${qs ? `?${qs}` : ""}`);
    return rows.map(mapBackendStartupToUi);
  },

  getStartup: async (id: string | number): Promise<StartupRecord> => {
    const row = await request<BackendStartupOut>(`/api/startups/${id}`);
    return mapBackendStartupToUi(row);
  },

  listFounders: async (params?: {
    q?: string;
    industry?: string;
    location?: string;
  }): Promise<FounderRecord[]> => {
    const query = new URLSearchParams();
    if (params?.q) query.set("q", params.q);
    if (params?.industry && params.industry !== "All") query.set("industry", params.industry);
    if (params?.location && params.location !== "All") query.set("location", params.location);
    const qs = query.toString();
    const rows = await request<BackendFounderOut[]>(`/api/founders${qs ? `?${qs}` : ""}`);
    return rows.map(mapBackendFounderToUi);
  },

  getFounder: async (id: string | number, profileId?: number): Promise<FounderRecord> => {
    const qs = profileId ? `?profile_id=${profileId}` : "";
    const row = await request<BackendFounderOut>(`/api/founders/${id}${qs}`);
    return mapBackendFounderToUi(row);
  },

  toggleShortlist: (founderId: string | number, shortlist: boolean, profileId?: number) => {
    const qs = profileId && shortlist ? `?profile_id=${profileId}` : "";
    return request<{ founder_id: number; is_shortlisted: boolean; shortlisted_at: string | null }>(
      `/api/founders/${founderId}/shortlist${qs}`,
      { method: shortlist ? "POST" : "DELETE" }
    );
  },

  addFounderNote: (founderId: string | number, content: string) =>
    request<BackendFounderNoteOut>(`/api/founders/${founderId}/notes`, {
      method: "POST",
      body: JSON.stringify({ content }),
    }),

  deleteFounderNote: async (founderId: string | number, noteId: string | number): Promise<void> => {
    const url = `${API_BASE_URL}/api/founders/${founderId}/notes/${noteId}`;
    const resp = await fetch(url, { method: "DELETE" });
    if (!resp.ok) {
      throw new ApiError(resp.status, `Failed to delete note (${resp.status})`);
    }
  },

  listEmailDrafts: async (profileId?: number): Promise<EmailDraft[]> => {
    const qs = profileId ? `?profile_id=${profileId}` : "";
    const rows = await request<BackendEmailDraftOut[]>(`/api/emails${qs}`);
    return rows.map(mapBackendDraftToUi);
  },

  generateEmailDraft: async (
    profileId: number,
    founderId: number,
    tone: EmailDraft["tone"]
  ): Promise<EmailDraft> => {
    const row = await request<BackendEmailDraftOut>("/api/emails/generate", {
      method: "POST",
      body: JSON.stringify({
        profile_id: profileId,
        founder_id: founderId,
        tone,
        prefer_ollama: true,
      }),
    });
    return mapBackendDraftToUi(row);
  },

  regenerateEmailDraft: async (
    draftId: string | number,
    tone: EmailDraft["tone"]
  ): Promise<EmailDraft> => {
    const row = await request<BackendEmailDraftOut>(`/api/emails/${draftId}/regenerate`, {
      method: "POST",
      body: JSON.stringify({ tone, prefer_ollama: true }),
    });
    return mapBackendDraftToUi(row);
  },

  updateEmailDraft: async (
    draftId: string | number,
    patch: { subject?: string; body?: string; tone?: EmailDraft["tone"]; status?: string; notes?: string }
  ): Promise<EmailDraft> => {
    const row = await request<BackendEmailDraftOut>(`/api/emails/${draftId}`, {
      method: "PUT",
      body: JSON.stringify(patch),
    });
    return mapBackendDraftToUi(row);
  },

  deleteEmailDraft: async (draftId: string | number): Promise<void> => {
    const url = `${API_BASE_URL}/api/emails/${draftId}`;
    const resp = await fetch(url, { method: "DELETE" });
    if (!resp.ok) {
      throw new ApiError(resp.status, `Failed to delete draft (${resp.status})`);
    }
  },

  sendTestEmail: (draftId: string | number) =>
    request<{
      draft_id: number;
      recipient_email: string;
      smtp_host: string;
      delivery_mode: "smtp" | "simulated";
      status: "sent" | "simulated";
      smtp_result: string;
      draft_status: DraftStatus;
      message: string;
      sent_at: string;
    }>(`/api/emails/${draftId}/send-test`, {
      method: "POST",
      body: JSON.stringify({}),
    }),

  listOutreachRecords: async (params?: {
    status?: string;
    q?: string;
    include_archived?: boolean;
  }): Promise<OutreachRecord[]> => {
    const query = new URLSearchParams();
    if (params?.status && params.status !== "all") query.set("status", params.status);
    if (params?.q) query.set("q", params.q);
    if (params?.include_archived !== undefined) {
      query.set("include_archived", String(params.include_archived));
    }
    const qs = query.toString();
    const rows = await request<BackendOutreachRecordOut[]>(
      `/api/outreach/records${qs ? `?${qs}` : ""}`
    );
    return rows.map(mapBackendOutreachRecordToUi);
  },

  updateOutreachRecord: async (
    draftId: string | number,
    patch: { email_status?: DraftStatus; notes?: string }
  ): Promise<OutreachRecord> => {
    const row = await request<BackendOutreachRecordOut>(`/api/outreach/records/${draftId}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    });
    return mapBackendOutreachRecordToUi(row);
  },

  addOutreachFollowUpNote: async (
    draftId: string | number,
    note: string
  ): Promise<OutreachRecord> => {
    const row = await request<BackendOutreachRecordOut>(`/api/outreach/records/${draftId}/notes`, {
      method: "POST",
      body: JSON.stringify({ note }),
    });
    return mapBackendOutreachRecordToUi(row);
  },

  uploadResumeWithProgress: (
    file: File,
    autoSave: boolean,
    onUploadProgress: (percent: number) => void
  ): Promise<ResumeUploadApiResponse> =>
    new Promise((resolve, reject) => {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("auto_save", String(autoSave));

      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_BASE_URL}/api/profiles/upload-resume`);

      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && event.total > 0) {
          onUploadProgress(Math.round((event.loaded / event.total) * 100));
        }
      };

      xhr.onload = () => {
        if (xhr.status === 413) {
          reject(new ApiError(413, "This PDF exceeds the maximum allowed upload size (5 MB)."));
          return;
        }
        let parsed: { detail?: unknown } | null = null;
        try {
          parsed = JSON.parse(xhr.responseText) as { detail?: unknown };
        } catch {
          parsed = null;
        }
        if (xhr.status >= 200 && xhr.status < 300 && parsed) {
          resolve(parsed as unknown as ResumeUploadApiResponse);
          return;
        }
        const fallbackText =
          xhr.responseText && xhr.responseText.length < 300 ? xhr.responseText.trim() : "";
        const detail =
          typeof parsed?.detail === "string"
            ? parsed.detail
            : parsed?.detail
              ? JSON.stringify(parsed.detail)
              : fallbackText || `Upload failed with status ${xhr.status || 500}`;
        reject(new ApiError(xhr.status || 500, detail));
      };

      xhr.onerror = () => {
        reject(new ApiError(0, "Network error while uploading resume. Check backend connectivity."));
      };
      xhr.onabort = () => {
        reject(new ApiError(0, "Resume upload was canceled."));
      };
      xhr.ontimeout = () => {
        reject(new ApiError(408, "Resume upload timed out. Please try again."));
      };

      xhr.send(formData);
    }),

  discoverFounderContacts: async (founderId: string | number): Promise<ContactDiscoveryResult> => {
    const raw = await request<{
      founder_id: number;
      startup_id: number;
      discovered_count: number;
      newly_created_count: number;
      contacts: BackendFounderContactOut[];
      provider_outcomes: Array<{
        provider_id: string;
        provider_name: string;
        status: string;
        message: string;
      }>;
      message: string;
    }>(`/api/founders/${founderId}/discover-contacts`, {
      method: "POST",
      body: JSON.stringify({}),
    });

    return {
      founderId: String(raw.founder_id),
      startupId: String(raw.startup_id),
      discoveredCount: raw.discovered_count,
      newlyCreatedCount: raw.newly_created_count,
      contacts: raw.contacts.map(mapBackendContactToUi),
      providerOutcomes: raw.provider_outcomes.map((p) => ({
        providerId: p.provider_id,
        providerName: p.provider_name,
        status: p.status,
        message: p.message,
      })),
      message: raw.message,
    };
  },

  verifyFounderContact: async (
    founderId: string | number,
    contactId: string | number
  ): Promise<FounderContactRecord> => {
    const row = await request<BackendFounderContactOut>(
      `/api/founders/${founderId}/contacts/${contactId}/verify`,
      { method: "POST", body: JSON.stringify({}) }
    );
    return mapBackendContactToUi(row);
  },

  getEmailAccountStatus: () =>
    request<EmailAccountStatusResponse>("/api/email-accounts/status"),

  startGmailConnectUrl: () =>
    request<{ provider: string; authorization_url: string; scopes: string[] }>(
      "/api/email-accounts/gmail/connect-url",
      { method: "POST", body: JSON.stringify({}) }
    ),

  disconnectEmailAccount: (accountId: number, revokeRemote = true) =>
    request<{ message: string; revoked_remote: boolean }>(
      `/api/email-accounts/${accountId}/disconnect`,
      {
        method: "POST",
        body: JSON.stringify({ revoke_remote: revokeRemote }),
      }
    ),

  approveEmailDraft: async (draftId: string | number): Promise<EmailDraft> => {
    const row = await request<BackendEmailDraftOut>(`/api/emails/${draftId}/approve`, {
      method: "POST",
      body: JSON.stringify({ confirm_approve: true }),
    });
    return mapBackendDraftToUi(row);
  },

  sendRealEmailDraft: (
    draftId: string | number,
    options: { confirmSend: boolean; confirmAmbiguousRetry?: boolean }
  ) =>
    request<RealEmailSendResult>(`/api/emails/${draftId}/send`, {
      method: "POST",
      body: JSON.stringify({
        confirm_send: options.confirmSend,
        confirm_ambiguous_retry: Boolean(options.confirmAmbiguousRetry),
      }),
    }),

  retryFailedEmailDraft: (
    draftId: string | number,
    options: { confirmSend: boolean; confirmAmbiguousRetry?: boolean }
  ) =>
    request<RealEmailSendResult>(`/api/emails/${draftId}/retry`, {
      method: "POST",
      body: JSON.stringify({
        confirm_send: options.confirmSend,
        confirm_ambiguous_retry: Boolean(options.confirmAmbiguousRetry),
      }),
    }),

  generateFollowupDraft: async (draftId: string | number): Promise<EmailDraft> => {
    const row = await request<BackendEmailDraftOut>(`/api/emails/${draftId}/followup/generate`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    return mapBackendDraftToUi(row);
  },

  cancelSuggestedFollowup: async (draftId: string | number): Promise<EmailDraft> => {
    const row = await request<BackendEmailDraftOut>(`/api/emails/${draftId}/followup/cancel`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    return mapBackendDraftToUi(row);
  },

  bulkOrganizeOutreach: (draftIds: number[], emailStatus: DraftStatus) =>
    request<{ updated_count: number; draft_ids: number[]; email_status: string }>(
      "/api/outreach/bulk-status",
      {
        method: "POST",
        body: JSON.stringify({ draft_ids: draftIds, email_status: emailStatus }),
      }
    ),

  getAutomationSettings: (profileId?: number) =>
    request<AutomationSettings>(
      `/api/automation/settings${profileId ? `?profile_id=${profileId}` : ""}`
    ),

  updateAutomationSettings: (payload: AutomationSettingsUpdatePayload) =>
    request<AutomationSettings>("/api/automation/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  startAutomationJob: (profileId?: number) =>
    request<AutomationJob>("/api/automation/jobs", {
      method: "POST",
      body: JSON.stringify(profileId ? { profile_id: profileId } : {}),
    }),

  listAutomationJobs: () => request<AutomationJob[]>("/api/automation/jobs"),

  getAutomationJob: (jobId: number) =>
    request<AutomationJob>(`/api/automation/jobs/${jobId}`),

  retryAutomationJob: (jobId: number) =>
    request<AutomationJob>(`/api/automation/jobs/${jobId}/retry`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
};
