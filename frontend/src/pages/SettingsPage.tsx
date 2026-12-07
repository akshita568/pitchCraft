import { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Link2,
  MailCheck,
  RefreshCw,
  ShieldCheck,
  Sliders,
  Sparkles,
  Unlink2,
} from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { PageHeader } from "../components/ui/PageHeader";
import { useApp } from "../context/AppContext";
import type { EmailDraft } from "../types";
import { formatUtcTimestamp } from "../utils/outreachStatus";

const TONE_CHOICES: EmailDraft["tone"][] = [
  "Concise Founder Note",
  "Project Hook",
  "Product Feedback",
];

export function SettingsPage() {
  const {
    configStatus,
    emailAccountStatus,
    preferences,
    updatePreferences,
    refreshAll,
    refreshEmailAccountStatus,
    startGmailOAuth,
    disconnectEmailAccount,
    notify,
  } = useApp();
  const [searchParams, setSearchParams] = useSearchParams();
  const [connecting, setConnecting] = useState(false);
  const [checkingStatus, setCheckingStatus] = useState(false);
  const [disconnectTargetId, setDisconnectTargetId] = useState<number | null>(null);
  const [disconnecting, setDisconnecting] = useState(false);
  const [oauthBanner, setOauthBanner] = useState<{
    tone: "success" | "error";
    text: string;
  } | null>(null);

  useEffect(() => {
    const oauthState = searchParams.get("oauth");
    if (oauthState === "connected") {
      const email = searchParams.get("email") ?? "";
      setOauthBanner({
        tone: "success",
        text: email
          ? `Gmail account connected (${email}). You can now review and send approved pitches.`
          : "Gmail account connected cleanly.",
      });
      void refreshEmailAccountStatus();
      setSearchParams({});
    } else if (oauthState === "error") {
      const reason = searchParams.get("reason") ?? "Authorization did not complete.";
      setOauthBanner({
        tone: "error",
        text: `Gmail connection not completed: ${reason}`,
      });
      setSearchParams({});
    }
  }, [refreshEmailAccountStatus, searchParams, setSearchParams]);

  const activeAccount = emailAccountStatus?.active_account ?? null;

  const handleRefresh = async () => {
    setCheckingStatus(true);
    try {
      await Promise.all([refreshAll(), refreshEmailAccountStatus()]);
      notify("success", "Workspace & account status refreshed");
    } finally {
      setCheckingStatus(false);
    }
  };

  const handleConnectGmail = async () => {
    setConnecting(true);
    try {
      const authUrl = await startGmailOAuth();
      window.location.assign(authUrl);
    } catch (err) {
      notify(
        "error",
        "Cannot start Gmail OAuth",
        err instanceof Error
          ? err.message
          : "Ensure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are configured on the backend."
      );
      setConnecting(false);
    }
  };

  const confirmDisconnect = async () => {
    if (!disconnectTargetId) return;
    setDisconnecting(true);
    try {
      await disconnectEmailAccount(disconnectTargetId, true);
      setDisconnectTargetId(null);
    } finally {
      setDisconnecting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        subtitle="Connect your personal email account for authorised outreach, check safe test mode, and set writing defaults."
        actions={
          <Button
            type="button"
            variant="outline"
            size="sm"
            loading={checkingStatus}
            onClick={() => void handleRefresh()}
          >
            <RefreshCw className="h-4 w-4" />
            Check connection status
          </Button>
        }
      />

      {oauthBanner && (
        <div
          role="status"
          className={`flex items-start gap-2.5 rounded-xl border px-4 py-3 text-sm ${
            oauthBanner.tone === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-900"
              : "border-rose-200 bg-rose-50 text-rose-900"
          }`}
        >
          {oauthBanner.tone === "success" ? (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
          ) : (
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
          )}
          <span>{oauthBanner.text}</span>
        </div>
      )}

      {/* Email Account Connection (Gmail OAuth 2.0 + Extensible Outlook) */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Link2 className="h-4 w-4 text-forest-700" />
            <h2 className="text-base font-semibold text-charcoal-900">
              Connected email account (User-authorised outreach)
            </h2>
          </div>

          {activeAccount ? (
            <Badge variant={activeAccount.status === "connected" ? "forest" : "amber"}>
              {activeAccount.status === "connected" ? "Gmail connected" : "Needs reconnect"}
            </Badge>
          ) : (
            <Badge variant="neutral">Not connected</Badge>
          )}
        </div>

        <p className="text-xs leading-relaxed text-charcoal-600">
          Connect your Gmail account via Google OAuth 2.0 to send approved 1-to-1 founder emails
          from your own inbox. PitchCraft requests only send &amp; email-identity scopes, stores
          tokens encrypted at rest, never touches passwords, and never exposes tokens to the browser.
        </p>

        {activeAccount ? (
          <div className="rounded-xl border border-border-subtle bg-ivory-50 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-sm font-semibold text-charcoal-900">
                  {activeAccount.display_name
                    ? `${activeAccount.display_name} (${activeAccount.email})`
                    : activeAccount.email}
                </p>
                <p className="text-xs text-charcoal-500">
                  Provider: Gmail OAuth 2.0 · Scopes: {activeAccount.scopes.join(", ")}
                </p>
                {activeAccount.token_expires_at && (
                  <p className="text-[11px] text-charcoal-400">
                    Token refresh window: {formatUtcTimestamp(activeAccount.token_expires_at)}
                  </p>
                )}
              </div>

              <div className="flex flex-wrap gap-2">
                {activeAccount.status !== "connected" && (
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    loading={connecting}
                    disabled={!emailAccountStatus?.google_oauth_configured}
                    onClick={() => void handleConnectGmail()}
                  >
                    Reconnect Gmail
                  </Button>
                )}
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setDisconnectTargetId(activeAccount.id)}
                  className="text-rose-700 hover:bg-rose-50"
                >
                  <Unlink2 className="h-3.5 w-3.5" />
                  Disconnect &amp; revoke
                </Button>
              </div>
            </div>

            {activeAccount.last_error && (
              <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                {activeAccount.last_error}
              </p>
            )}
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border-subtle bg-ivory-50 p-4">
            <div className="space-y-1 text-xs">
              <p className="font-semibold text-charcoal-900">No outbound email account connected</p>
              <p className="text-charcoal-500">
                {emailAccountStatus?.google_oauth_configured
                  ? "Authorize Gmail via Google OAuth to enable explicit real founder sending."
                  : "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend .env to enable Gmail OAuth connection."}
              </p>
            </div>
            <Button
              type="button"
              variant="primary"
              size="sm"
              loading={connecting}
              disabled={!emailAccountStatus?.google_oauth_configured}
              onClick={() => void handleConnectGmail()}
            >
              <Link2 className="h-4 w-4" />
              Connect Gmail account
            </Button>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-4 text-[11px] text-charcoal-500">
          <span>
            Hourly send limit: <strong>{emailAccountStatus?.rate_limit_per_hour ?? 10}/hr</strong>
          </span>
          <span>
            Eligible recipients:{" "}
            <strong>
              {(emailAccountStatus?.allowed_verification_statuses ?? ["provider_verified", "publicly_listed"]).join(", ")}
            </strong>
          </span>
          <span>Outlook / Microsoft Graph: Architecture ready (upcoming)</span>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Safe Test Inbox (Explicitly Separated from Real OAuth Sending) */}
        <Card className="space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-forest-700" />
              <h2 className="text-base font-semibold text-charcoal-900">
                Test preview mode (Separate sandbox)
              </h2>
            </div>
            <Badge variant="forest">Test-only guardrail</Badge>
          </div>

          <p className="text-xs leading-relaxed text-charcoal-600">
            Test previews stay strictly isolated from real founder delivery and can only send to
            your configured test recipient inbox via SMTP or safe simulation.
          </p>

          <dl className="space-y-3 rounded-xl border border-border-subtle bg-ivory-50 p-4 text-xs">
            <div className="flex items-center justify-between gap-2">
              <dt className="text-charcoal-500">Configured test inbox</dt>
              <dd className="font-semibold text-charcoal-900">
                {configStatus?.test_recipient_email || "Not set (simulated mode)"}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-2">
              <dt className="text-charcoal-500">Test delivery mode</dt>
              <dd>
                {configStatus?.smtp_configured ? (
                  <Badge variant="forest">SMTP ready</Badge>
                ) : (
                  <Badge variant="amber">Local simulation preview</Badge>
                )}
              </dd>
            </div>
          </dl>
        </Card>

        {/* AI & Contact Discovery Readiness */}
        <Card className="space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-forest-700" />
              <h2 className="text-base font-semibold text-charcoal-900">
                AI writing &amp; discovery providers
              </h2>
            </div>
            {configStatus?.ollama_reachable ? (
              <Badge variant="forest">Local AI ready</Badge>
            ) : (
              <Badge variant="neutral">Structured fallback active</Badge>
            )}
          </div>

          <div className="rounded-xl border border-border-subtle bg-ivory-50 p-4 space-y-2 text-xs">
            <div className="flex items-center gap-2 font-medium text-charcoal-800">
              {configStatus?.ollama_reachable ? (
                <>
                  <CheckCircle2 className="h-4 w-4 text-forest-700" />
                  <span>Connected to local model ({configStatus.ollama_model})</span>
                </>
              ) : (
                <>
                  <MailCheck className="h-4 w-4 text-charcoal-500" />
                  <span>
                    Local model offline — grounded fallback templates keep pitch generation instant.
                  </span>
                </>
              )}
            </div>
          </div>

          <div className="space-y-2 border-t border-border-subtle pt-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 text-charcoal-600">
              <span>Official website &amp; DNS MX checks</span>
              <Badge variant="forest">Enabled</Badge>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 text-charcoal-600">
              <span>Hunter.io enrichment</span>
              <Badge variant={configStatus?.hunter_configured ? "forest" : "neutral"}>
                {configStatus?.hunter_configured ? "Configured" : "Optional (not configured)"}
              </Badge>
            </div>
          </div>
        </Card>
      </div>

      {/* Workspace Preferences */}
      <Card className="space-y-4">
        <div className="flex items-center gap-2">
          <Sliders className="h-4 w-4 text-forest-700" />
          <h2 className="text-base font-semibold text-charcoal-900">Workspace preferences</h2>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <label className="space-y-1.5">
            <span className="block text-xs font-medium text-charcoal-700">Default pitch angle</span>
            <select
              value={preferences.defaultTone}
              onChange={(e) => {
                updatePreferences({ defaultTone: e.target.value as EmailDraft["tone"] });
                notify("success", "Default pitch angle saved");
              }}
              className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm text-charcoal-900"
            >
              {TONE_CHOICES.map((choice) => (
                <option key={choice} value={choice}>
                  {choice}
                </option>
              ))}
            </select>
          </label>

          <div className="flex items-center justify-between rounded-xl border border-border-subtle bg-ivory-50 px-4 py-3">
            <div className="space-y-0.5 pr-4">
              <p className="text-xs font-semibold text-charcoal-900">
                Highlight missing resume details
              </p>
              <p className="text-[11px] text-charcoal-500">
                Show gentle confirmation prompts on My Profile after resume extraction.
              </p>
            </div>
            <input
              type="checkbox"
              checked={preferences.highlightProfileReviewPrompts}
              onChange={(e) => {
                updatePreferences({ highlightProfileReviewPrompts: e.target.checked });
                notify("success", "Preference updated");
              }}
              aria-label="Highlight missing resume details"
              className="h-4 w-4 rounded border-border-strong text-forest-700 focus:ring-forest-500"
            />
          </div>
        </div>
      </Card>

      <ConfirmDialog
        open={Boolean(disconnectTargetId)}
        title="Disconnect & revoke Gmail access?"
        description="This revokes your stored OAuth token with Google and wipes encrypted credentials from PitchCraft. You can reconnect anytime."
        confirmLabel="Disconnect & revoke"
        danger
        loading={disconnecting}
        onConfirm={() => void confirmDisconnect()}
        onCancel={() => setDisconnectTargetId(null)}
      />
    </div>
  );
}
