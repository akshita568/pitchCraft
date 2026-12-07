import type { DraftStatus } from "../types";

export interface StatusMeta {
  value: DraftStatus;
  label: string;
  shortLabel: string;
  badgeVariant: "neutral" | "forest" | "amber" | "rose" | "outline";
  manualSelectable: boolean;
  helperText?: string;
}

export const OUTREACH_STAGE_ORDER: DraftStatus[] = [
  "draft",
  "needs_review",
  "approved",
  "sending",
  "submitted",
  "failed",
  "test_sent",
  "replied",
  "meeting_scheduled",
  "follow_up_due",
  "archived",
];

export const EMAIL_STATUS_META: Record<DraftStatus, StatusMeta> = {
  draft: {
    value: "draft",
    label: "Draft",
    shortLabel: "Draft",
    badgeVariant: "outline",
    manualSelectable: true,
    helperText: "Initial pitch saved locally for editing.",
  },
  needs_review: {
    value: "needs_review",
    label: "Needs review",
    shortLabel: "Needs review",
    badgeVariant: "amber",
    manualSelectable: true,
    helperText: "Waiting for your read-through before approval.",
  },
  ready_for_review: {
    value: "needs_review",
    label: "Needs review",
    shortLabel: "Needs review",
    badgeVariant: "amber",
    manualSelectable: false,
    helperText: "Waiting for your read-through before approval.",
  },
  approved: {
    value: "approved",
    label: "Approved",
    shortLabel: "Approved",
    badgeVariant: "forest",
    manualSelectable: true,
    helperText: "Reviewed and explicitly approved; ready for test or user-authorised delivery.",
  },
  sending: {
    value: "sending",
    label: "Sending",
    shortLabel: "Sending",
    badgeVariant: "amber",
    manualSelectable: false,
    helperText: "Currently being submitted through your connected email account.",
  },
  submitted: {
    value: "submitted",
    label: "Submitted (Accepted by provider)",
    shortLabel: "Submitted",
    badgeVariant: "forest",
    manualSelectable: false,
    helperText:
      "Submitted via your connected email account. Provider acceptance does not confirm recipient inbox delivery or opens.",
  },
  failed: {
    value: "failed",
    label: "Failed",
    shortLabel: "Failed",
    badgeVariant: "rose",
    manualSelectable: false,
    helperText: "Provider submission failed or timed out; inspect error details before retrying.",
  },
  test_sent: {
    value: "test_sent",
    label: "Test sent (SMTP test inbox)",
    shortLabel: "Test sent",
    badgeVariant: "neutral",
    manualSelectable: false,
    helperText: "Test email accepted by SMTP server for your configured test inbox only.",
  },
  sent: {
    value: "submitted",
    label: "Submitted",
    shortLabel: "Submitted",
    badgeVariant: "forest",
    manualSelectable: false,
    helperText: "Managed via OAuth provider send confirmation.",
  },
  replied: {
    value: "replied",
    label: "Replied",
    shortLabel: "Replied",
    badgeVariant: "forest",
    manualSelectable: true,
    helperText: "Manually logged after receiving a founder response.",
  },
  meeting_scheduled: {
    value: "meeting_scheduled",
    label: "Meeting scheduled",
    shortLabel: "Meeting scheduled",
    badgeVariant: "forest",
    manualSelectable: true,
    helperText: "Manually logged after scheduling a conversation.",
  },
  follow_up_due: {
    value: "follow_up_due",
    label: "Follow-up due",
    shortLabel: "Follow-up due",
    badgeVariant: "amber",
    manualSelectable: true,
    helperText: "Marked for a thoughtful follow-up message.",
  },
  archived: {
    value: "archived",
    label: "Archived",
    shortLabel: "Archived",
    badgeVariant: "neutral",
    manualSelectable: true,
    helperText: "Archived out of the active queue.",
  },
};

export function normalizeStatusSlug(raw: string | undefined | null): DraftStatus {
  const cleaned = (raw ?? "draft").trim().toLowerCase();
  if (cleaned === "reviewed" || cleaned === "ready_for_review") return "needs_review";
  if (cleaned in EMAIL_STATUS_META) return cleaned as DraftStatus;
  return "draft";
}

export function isAwaitingApproval(status: DraftStatus): boolean {
  const normalized = normalizeStatusSlug(status);
  return normalized === "needs_review";
}

export function formatUtcTimestamp(raw: string | null | undefined): string {
  if (!raw) return "—";
  const cleaned = raw.replace("T", " ").replace(/\.\d+/, "");
  return cleaned.slice(0, 16);
}
