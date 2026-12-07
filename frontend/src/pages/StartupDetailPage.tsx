import {
  ArrowLeft,
  ArrowRight,
  Building2,
  ExternalLink,
  Globe2,
  MapPin,
  ShieldCheck,
} from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { MatchScoreBar } from "../components/ui/MatchScoreBar";
import { ProvenanceBadge } from "../components/ui/ProvenanceBadge";
import { useApp } from "../context/AppContext";
import type { ProvenanceLevel } from "../types";

function toProvenanceLevel(raw: string | undefined): ProvenanceLevel {
  const cleaned = (raw ?? "").trim().toLowerCase();
  if (cleaned === "verified") return "verified";
  if (cleaned === "publicly_listed" || cleaned === "publicly listed") return "publicly_listed";
  if (cleaned === "missing") return "missing";
  return "unverified";
}

export function StartupDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { startups, founders } = useApp();

  const startup = startups.find((s) => s.id === id);
  const startupFounders = founders.filter((f) => f.startupId === id);

  if (!startup) {
    return (
      <EmptyState
        icon={Building2}
        title="Startup not found"
        description="This startup entry could not be found in your workspace."
        action={
          <Button variant="outline" size="sm" onClick={() => navigate("/founders")}>
            Back to Discover Founders
          </Button>
        }
      />
    );
  }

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

      <Card className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl font-semibold tracking-tight text-charcoal-900">
                {startup.name}
              </h1>
              <Badge variant="outline">{startup.stage}</Badge>
              <ProvenanceBadge status={toProvenanceLevel(startup.provenanceStatus)} />
            </div>
            <div className="flex flex-wrap items-center gap-4 text-xs text-charcoal-500">
              <span>{startup.industry}</span>
              <span className="inline-flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5" />
                {startup.location}
              </span>
              {startup.websiteUrl && (
                <a
                  href={startup.websiteUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 font-medium text-forest-700 hover:underline"
                >
                  <Globe2 className="h-3.5 w-3.5" />
                  {startup.websiteLabel}
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          </div>

          {startup.sourceUrl && (
            <a
              href={startup.sourceUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-xl border border-border-subtle bg-ivory-50 px-3 py-2 text-xs font-medium text-charcoal-800 hover:bg-ivory-100"
            >
              <ShieldCheck className="h-3.5 w-3.5 text-forest-700" />
              Company source
              <ExternalLink className="h-3 w-3 text-charcoal-400" />
            </a>
          )}
        </div>

        <p className="text-sm leading-relaxed text-charcoal-700">{startup.description}</p>
        <p className="text-xs text-charcoal-400">
          Public information last checked on {startup.dateResearched || "—"}
        </p>
      </Card>

      <div className="space-y-3">
        <h2 className="text-base font-semibold text-charcoal-900">
          Founders at {startup.name} ({startupFounders.length})
        </h2>

        {startupFounders.length === 0 ? (
          <EmptyState
            icon={Building2}
            title="No founders listed for this startup"
            description="No founder records are currently linked."
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {startupFounders.map((founder) => (
              <Card key={founder.id} className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <Link
                      to={`/founders/${founder.id}`}
                      className="text-sm font-semibold text-charcoal-900 hover:text-forest-700"
                    >
                      {founder.fullName}
                    </Link>
                    <p className="text-xs text-charcoal-500">{founder.role}</p>
                  </div>
                  <Link
                    to={`/founders/${founder.id}`}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-forest-700 hover:underline"
                  >
                    View profile
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>

                {typeof founder.matchScore === "number" && (
                  <MatchScoreBar score={founder.matchScore} />
                )}

                <p className="text-xs leading-relaxed text-charcoal-600 line-clamp-2">
                  {founder.bio}
                </p>
              </Card>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
