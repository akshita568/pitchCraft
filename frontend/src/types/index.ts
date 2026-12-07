export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  database_ok: boolean;
}

export interface RuntimeConfigStatus {
  app_env: string;
  embedding_model_name: string;
  ollama_configured: boolean;
  ollama_reachable: boolean;
  ollama_model: string;
  ollama_error: string | null;
  smtp_configured: boolean;
  smtp_host: string | null;
  smtp_port: number;
  test_recipient_email: string | null;
  verified_test_emails: string[];
  simulated_mode_active: boolean;
  real_sending_enabled: boolean;
  test_only_enforcement: boolean;
  hunter_configured?: boolean;
  custom_enrichment_configured?: boolean;
  google_oauth_configured?: boolean;
  connected_email_account?: string | null;
  connected_email_provider?: string | null;
  real_send_rate_limit_per_hour?: number;
}

export interface ConnectedEmailAccount {
  id: number;
  provider: string;
  email: string;
  display_name: string;
  scopes: string[];
  status: string;
  token_expires_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
  revoked_at: string | null;
}

export interface EmailAccountStatusResponse {
  google_oauth_configured: boolean;
  active_account: ConnectedEmailAccount | null;
  accounts: ConnectedEmailAccount[];
  rate_limit_per_hour: number;
  min_interval_seconds: number;
  allowed_verification_statuses: string[];
}

export interface RealEmailSendResult {
  draft_id: number;
  provider: string;
  provider_message_id: string;
  sender_email: string;
  recipient_email: string;
  recipient_source_url: string | null;
  draft_status: DraftStatus;
  submitted_at: string;
  message: string;
}

export interface AutomationSettings {
  id: number;
  profile_id: number | null;
  discovery_enabled: boolean;
  preferred_industries: string[];
  preferred_locations: string[];
  startup_stages: string[];
  keywords: string[];
  min_match_score: number;
  max_founders_per_job: number;
  contact_enrichment_enabled: boolean;
  auto_draft_enabled: boolean;
  auto_followup_suggestions_enabled: boolean;
  suggested_followup_days: number;
  updated_at: string;
}

export interface AutomationSettingsUpdatePayload {
  profile_id?: number | null;
  discovery_enabled: boolean;
  preferred_industries: string[];
  preferred_locations: string[];
  startup_stages: string[];
  keywords: string[];
  min_match_score: number;
  max_founders_per_job: number;
  contact_enrichment_enabled: boolean;
  auto_draft_enabled: boolean;
  auto_followup_suggestions_enabled: boolean;
  suggested_followup_days: number;
}

export interface AutomationFailedTask {
  founder_id: number;
  founder_name: string;
  stage: string;
  error: string;
}

export interface AutomationJob {
  id: number;
  profile_id: number;
  status: "queued" | "running" | "completed" | "completed_with_errors" | "failed";
  progress_percent: number;
  current_step: string;
  search_criteria: Record<string, unknown>;
  founders_discovered: number;
  founders_matched: number;
  contacts_found: number;
  drafts_generated: number;
  failed_tasks_count: number;
  failed_tasks: AutomationFailedTask[];
  transparency_log: {
    searched?: {
      industries?: string[];
      locations?: string[];
      stages?: string[];
      keywords?: string[];
      min_match_score?: number;
      sources_checked?: string[];
    };
    found?: {
      founders_evaluated?: number;
      founders_matched_threshold?: number;
      contacts_found?: number;
      matched_founders?: Array<{
        founder_id: number;
        founder_name: string;
        startup_name: string;
        match_score: number;
        match_reasons: string[];
        missing_fields: string[];
        source_url: string | null;
        contacts_available: number;
      }>;
    };
    ai_generated?: {
      drafts_generated_count?: number;
      drafts?: Array<{
        draft_id: number;
        founder_id: number;
        founder_name: string;
        generation_method: string;
        status: string;
      }>;
      note?: string;
    };
    manual_verification_required?: Array<{
      founder_id: number;
      founder_name: string;
      startup_name: string;
      reason: string;
    }>;
    approval_required?: string;
  };
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DashboardStatsOut {
  profiles_count: number;
  startups_count: number;
  founders_count: number;
  shortlisted_count: number;
  matches_count: number;
  strong_matches_count: number;
  drafts_count: number;
  ready_for_review_count: number;
  needs_review_count: number;
  approved_count: number;
  submitted_count?: number;
  failed_count?: number;
  follow_up_due_count: number;
  test_emails_sent_count: number;
  simulated_tests_count: number;
  replied_count: number;
  meetings_scheduled_count: number;
  archived_count: number;
  outreach_events_count: number;
  demo_records_present: boolean;
}

export type ProvenanceLevel = "verified" | "publicly_listed" | "unverified" | "missing";
export type MatchCategory = "Strong" | "Good" | "Moderate";

export interface EducationItem {
  id: string;
  institution: string;
  degree: string;
  field: string;
  period: string;
  highlights?: string;
}

export interface ProjectItem {
  id: string;
  name: string;
  description: string;
  techStack: string[];
  link?: string;
}

export interface ExperienceItem {
  id: string;
  company: string;
  role: string;
  duration: string;
  location: string;
  summary: string;
}

export interface UserProfile {
  id?: number;
  fullName: string;
  email: string;
  phone: string;
  university: string;
  degree: string;
  graduationYear: string;
  summary: string;
  resumeFilename: string | null;
  resumeText: string | null;
  sourceType: "manual" | "pdf_upload";
  education: EducationItem[];
  skills: string[];
  programmingLanguages: string[];
  frameworks: string[];
  tools: string[];
  projects: ProjectItem[];
  experience: ExperienceItem[];
  internships: ExperienceItem[];
  extracurriculars: string[];
  interests: string[];
  flaggedFields: string[];
}

export interface BackendProfileOut {
  id: number;
  user_id: number | null;
  full_name: string;
  email: string;
  phone: string;
  university: string;
  degree: string;
  graduation_year: string;
  education: Array<Record<string, unknown>>;
  skills: string[];
  programming_languages: string[];
  frameworks: string[];
  tools: string[];
  experience: Array<Record<string, unknown>>;
  internships: Array<Record<string, unknown>>;
  projects: Array<Record<string, unknown>>;
  extracurriculars: string[];
  interests: string[];
  career_goals: string;
  flagged_fields: string[];
  resume_filename: string | null;
  resume_text: string | null;
  updated_at: string;
}

export interface ResumeUploadApiResponse {
  profile: BackendProfileOut | null;
  extracted: {
    full_name: string;
    email: string;
    phone: string;
    university: string;
    degree: string;
    graduation_year: string;
    education: Array<Record<string, unknown>>;
    skills: string[];
    programming_languages: string[];
    frameworks: string[];
    tools: string[];
    experience: Array<Record<string, unknown>>;
    internships: Array<Record<string, unknown>>;
    projects: Array<Record<string, unknown>>;
    extracurriculars: string[];
    interests: string[];
    career_goals: string;
    flagged_fields: string[];
    resume_filename: string;
    resume_text: string;
  };
  extracted_char_count: number;
  page_count: number;
  used_local_llm: boolean;
  flagged_fields: string[];
  parser_notes: string[];
}

export interface BackendFounderBriefOut {
  id: number;
  full_name: string;
  role: string;
  linkedin_url: string | null;
  email: string | null;
  email_status: string;
  provenance_status: string;
  source_url: string | null;
  is_demo: boolean;
}

export interface BackendStartupOut {
  id: number;
  name: string;
  website: string | null;
  industry: string;
  headquarters: string;
  description: string;
  stage: string;
  source_url: string | null;
  date_researched: string;
  provenance_status: string;
  is_demo: boolean;
  created_at: string;
  founder_count: number;
  founders: BackendFounderBriefOut[];
}

export interface BackendFounderSourceOut {
  id: number;
  founder_id: number;
  source_url: string | null;
  source_type: string;
  provenance_status: string;
  claim_supported: string;
  last_verified_at: string;
}

export interface BackendFounderNoteOut {
  id: number;
  founder_id: number;
  content: string;
  created_at: string;
}

export interface FounderNoteRecord {
  id: string;
  founderId: string;
  content: string;
  createdAt: string;
}

export type DraftStatus =
  | "draft"
  | "needs_review"
  | "ready_for_review"
  | "approved"
  | "sending"
  | "submitted"
  | "failed"
  | "test_sent"
  | "sent"
  | "replied"
  | "meeting_scheduled"
  | "follow_up_due"
  | "archived";

export interface BackendEmailDraftOut {
  id: number;
  profile_id: number;
  founder_id: number;
  subject: string;
  body: string;
  tone: EmailDraft["tone"];
  generation_method: string;
  personalisation_explanation: string;
  facts_referenced: string[];
  word_count: number;
  status: DraftStatus;
  notes?: string;
  test_sent_at?: string | null;
  test_delivery_mode?: "smtp" | "simulated" | null;
  test_recipient_used?: string | null;
  last_smtp_result?: string | null;
  approved_at?: string | null;
  provider_used?: string | null;
  provider_message_id?: string | null;
  sender_email_used?: string | null;
  recipient_email_used?: string | null;
  recipient_source_url?: string | null;
  submitted_at?: string | null;
  last_send_error?: string | null;
  send_attempts?: number;
  is_followup?: boolean;
  parent_draft_id?: number | null;
  suggested_followup_at?: string | null;
  followup_status?: string;
  created_at: string;
  updated_at: string;
  last_activity_at?: string | null;
  match_score: number | null;
  match_reasons: string[];
  commonalities_used: string[];
  founder: BackendFounderOut | null;
}

export interface BackendOutreachEventOut {
  id: number;
  draft_id: number;
  event_type: string;
  recipient_email: string | null;
  delivery_mode: string | null;
  provider?: string | null;
  provider_message_id?: string | null;
  smtp_result: string | null;
  notes: string | null;
  event_timestamp: string;
  draft_subject?: string | null;
  founder_name?: string | null;
  startup_name?: string | null;
  draft_status?: string | null;
}

export interface BackendOutreachRecordOut {
  id: number;
  draft_id: number;
  founder_id: number;
  founder_name: string;
  founder_role: string;
  startup_id: number;
  company_name: string;
  startup_industry: string;
  email_subject: string;
  email_status: DraftStatus;
  date_created: string;
  date_test_sent: string | null;
  date_submitted?: string | null;
  last_activity: string;
  test_delivery_mode: "smtp" | "simulated" | null;
  test_recipient_used: string | null;
  provider_used?: string | null;
  provider_message_id?: string | null;
  sender_email_used?: string | null;
  recipient_email_used?: string | null;
  last_send_error?: string | null;
  last_smtp_result: string | null;
  is_followup?: boolean;
  parent_draft_id?: number | null;
  suggested_followup_at?: string | null;
  followup_status?: string;
  notes: string;
  timeline: BackendOutreachEventOut[];
}

export interface BackendFounderOut {
  id: number;
  startup_id: number;
  full_name: string;
  role: string;
  linkedin_url: string | null;
  education: string[];
  experience: string[];
  achievements?: string[];
  biography: string;
  email: string | null;
  email_status: string;
  source_url: string | null;
  provenance_status: string;
  field_provenance: Record<string, string>;
  is_demo: boolean;
  is_shortlisted?: boolean;
  startup: {
    id: number;
    name: string;
    website: string | null;
    industry: string;
    headquarters: string;
    description: string;
    stage: string;
    source_url: string | null;
    date_researched: string;
    provenance_status: string;
    is_demo: boolean;
    created_at: string;
  } | null;
  sources?: BackendFounderSourceOut[];
  notes?: BackendFounderNoteOut[];
  contacts?: BackendFounderContactOut[];
  match?: BackendMatchResultOut | null;
}

export type ContactVerificationLevel =
  | "syntax_checked"
  | "mx_checked"
  | "provider_verified"
  | "publicly_listed"
  | "unverified"
  | "invalid";

export interface BackendContactVerificationRecordOut {
  id: number;
  contact_id: number;
  verification_method: string;
  verification_status: ContactVerificationLevel;
  confidence_level: number;
  details: string;
  mx_hosts: string[];
  provider_name: string | null;
  verified_at: string;
}

export interface BackendFounderContactOut {
  id: number;
  founder_id: number;
  startup_id: number;
  email: string;
  source_url: string | null;
  source_type: string;
  date_discovered: string;
  verification_method: string;
  verification_timestamp: string | null;
  confidence_level: number;
  verification_status: ContactVerificationLevel;
  verification_notes: string;
  is_primary: boolean;
  verifications: BackendContactVerificationRecordOut[];
}

export interface ContactVerificationRecord {
  id: string;
  contactId: string;
  verificationMethod: string;
  verificationStatus: ContactVerificationLevel;
  confidenceLevel: number;
  details: string;
  mxHosts: string[];
  providerName: string | null;
  verifiedAt: string;
}

export interface FounderContactRecord {
  id: string;
  founderId: string;
  startupId: string;
  email: string;
  sourceUrl: string | null;
  sourceType: string;
  dateDiscovered: string;
  verificationMethod: string;
  verificationTimestamp: string | null;
  confidenceLevel: number;
  verificationStatus: ContactVerificationLevel;
  verificationNotes: string;
  isPrimary: boolean;
  verifications: ContactVerificationRecord[];
}

export interface ProviderDiscoveryOutcome {
  providerId: string;
  providerName: string;
  status: string;
  message: string;
}

export interface ContactDiscoveryResult {
  founderId: string;
  startupId: string;
  discoveredCount: number;
  newlyCreatedCount: number;
  contacts: FounderContactRecord[];
  providerOutcomes: ProviderDiscoveryOutcome[];
  message: string;
}

export interface BackendMatchResultOut {
  id: number;
  profile_id: number;
  founder_id: number;
  overall_score: number;
  match_category: MatchCategory;
  skills_score: number;
  industry_score: number;
  education_score: number;
  interests_score: number;
  career_fit_score: number;
  match_reasons: string[];
  scoring_method: string;
  created_at: string;
  founder: BackendFounderOut | null;
}

export interface SourceCitation {
  label: string;
  sourceType: string;
  provenanceStatus: string;
  url: string | null;
  verifiedAt: string;
  robotsChecked: boolean;
}

export interface StartupRecord {
  id: string;
  name: string;
  tagline: string;
  description: string;
  industry: string;
  stage: string;
  location: string;
  websiteLabel: string;
  websiteUrl: string | null;
  sourceUrl: string | null;
  dateResearched: string;
  provenanceStatus: string;
  focusAreas: string[];
  founderCount: number;
  foundersBrief?: BackendFounderBriefOut[];
  isDemoData: boolean;
  verificationStatus: "Verified" | "Publicly Listed" | "Unverified" | "Missing" | "Illustrative Demo";
  sources: SourceCitation[];
}

export interface MatchBreakdown {
  technicalSkillOverlap: number;
  industryProjectRelevance: number;
  educationBackground: number;
  sharedInterestsExperiences: number;
  careerGoalsRoleFit: number;
}

export interface FounderRecord {
  id: string;
  startupId: string;
  startupName?: string;
  startupIndustry?: string;
  startupStage?: string;
  startupDescription?: string;
  startupWebsiteUrl?: string | null;
  startupSourceUrl?: string | null;
  dateResearched?: string;
  fullName: string;
  role: string;
  location: string;
  bio: string;
  linkedinUrl: string | null;
  education: string[];
  previousCompanies: string[];
  achievements?: string[];
  email: string | null;
  emailStatus: string;
  provenanceStatus: string;
  fieldProvenance: Record<string, string>;
  sourceUrl: string | null;
  contactVerification: string;
  matchScore: number | null;
  matchCategory: MatchCategory | null;
  matchBreakdown: MatchBreakdown | null;
  commonalities: string[];
  scoringMethod?: string;
  isShortlisted: boolean;
  notes?: FounderNoteRecord[];
  contacts?: FounderContactRecord[];
  isDemoData: boolean;
  sources: SourceCitation[];
}

export interface EmailDraft {
  id: string;
  founderId: string;
  founderName: string;
  founderRole?: string;
  founderLocation?: string;
  founderBio?: string;
  founderEmail?: string | null;
  founderEmailStatus?: string;
  startupId?: string;
  startupName: string;
  startupIndustry?: string;
  startupWebsiteUrl?: string | null;
  subject: string;
  body: string;
  tone: "Concise Founder Note" | "Project Hook" | "Product Feedback";
  status: DraftStatus;
  generationMode: "ollama" | "template_fallback";
  modelName: string;
  personalisationExplanation?: string;
  factsReferenced?: string[];
  wordCount?: number;
  matchScore?: number | null;
  matchReasons?: string[];
  commonalitiesUsed: string[];
  notes?: string;
  testSentAt?: string | null;
  testDeliveryMode?: "smtp" | "simulated" | null;
  testRecipientUsed?: string | null;
  lastSmtpResult?: string | null;
  approvedAt?: string | null;
  providerUsed?: string | null;
  providerMessageId?: string | null;
  senderEmailUsed?: string | null;
  recipientEmailUsed?: string | null;
  recipientSourceUrl?: string | null;
  submittedAt?: string | null;
  lastSendError?: string | null;
  sendAttempts?: number;
  isFollowup?: boolean;
  parentDraftId?: number | null;
  suggestedFollowupAt?: string | null;
  followupStatus?: string;
  createdAt: string;
  updatedAt: string;
  isDemoData: boolean;
}

export type OutreachStatus = DraftStatus;

export interface OutreachTimelineEvent {
  id: string;
  draftId: string;
  eventType: string;
  recipientEmail: string | null;
  deliveryMode: string | null;
  provider?: string | null;
  providerMessageId?: string | null;
  smtpResult: string | null;
  notes: string | null;
  eventTimestamp: string;
}

export interface OutreachRecord {
  id: string;
  draftId: string;
  founderId: string;
  contactName: string;
  founderRole?: string;
  startupName: string;
  startupIndustry: string;
  emailSubject: string;
  emailStatus: OutreachStatus;
  dateCreated: string;
  dateTestSent: string | null;
  dateSubmitted?: string | null;
  lastActivity: string;
  testDeliveryMode?: "smtp" | "simulated" | null;
  testRecipientUsed?: string | null;
  providerUsed?: string | null;
  providerMessageId?: string | null;
  senderEmailUsed?: string | null;
  recipientEmailUsed?: string | null;
  lastSendError?: string | null;
  lastSmtpResult?: string | null;
  isFollowup?: boolean;
  parentDraftId?: number | null;
  suggestedFollowupAt?: string | null;
  followupStatus?: string;
  notes: string;
  timeline: OutreachTimelineEvent[];
  isDemoData: boolean;
}
