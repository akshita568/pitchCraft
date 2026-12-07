import { ArrowRight, CheckCircle2, Compass, MailCheck, Sparkles } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { ResumeUploader } from "../components/profile/ResumeUploader";
import { Card } from "../components/ui/Card";
import { useApp } from "../context/AppContext";
import type { UserProfile } from "../types";

export function WelcomeOnboardingPage() {
  const { applyUploadedProfile, notify } = useApp();
  const navigate = useNavigate();

  const handleExtracted = async (uploaded: UserProfile) => {
    await applyUploadedProfile(uploaded);
    notify(
      "success",
      "Resume extracted",
      "Review your parsed profile below and save to unlock founder recommendations."
    );
    navigate("/profile?review=1");
  };

  return (
    <div className="mx-auto max-w-3xl py-4 sm:py-8">
      <div className="space-y-8">
        {/* Progress ribbon */}
        <div className="flex flex-wrap items-center justify-center gap-3 text-xs font-medium text-charcoal-500">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-forest-50 px-3 py-1 text-forest-800 ring-1 ring-forest-200">
            <span className="flex h-4 w-4 items-center justify-center rounded-full bg-forest-700 text-[10px] font-bold text-white">
              1
            </span>
            Upload resume
          </span>
          <ArrowRight className="h-3.5 w-3.5 text-charcoal-300" />
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1 ring-1 ring-border-subtle">
            <span className="flex h-4 w-4 items-center justify-center rounded-full bg-ivory-200 text-[10px] font-semibold text-charcoal-600">
              2
            </span>
            Confirm profile
          </span>
          <ArrowRight className="h-3.5 w-3.5 text-charcoal-300" />
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1 ring-1 ring-border-subtle">
            <span className="flex h-4 w-4 items-center justify-center rounded-full bg-ivory-200 text-[10px] font-semibold text-charcoal-600">
              3
            </span>
            Discover matching founders
          </span>
        </div>

        {/* Hero copy */}
        <div className="space-y-3 text-center">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-forest-100 bg-forest-50 px-3 py-1 text-xs font-medium text-forest-800">
            <Sparkles className="h-3.5 w-3.5" />
            Built for students & early-career builders
          </div>
          <h1 className="text-3xl font-semibold tracking-tight text-charcoal-900 sm:text-4xl">
            Your next opportunity starts here.
          </h1>
          <p className="mx-auto max-w-xl text-sm leading-relaxed text-charcoal-600 sm:text-base">
            Upload your resume and let PitchCraft help you discover founders and startups that
            align with your skills and interests.
          </p>
        </div>

        {/* Main upload card */}
        <Card className="p-6 sm:p-8 shadow-elevated">
          <ResumeUploader onExtracted={handleExtracted} />

          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-border-subtle pt-4 text-xs text-charcoal-500">
            <span>Prefer to type it yourself?</span>
            <button
              type="button"
              onClick={() => navigate("/profile?review=1")}
              className="inline-flex items-center gap-1 font-medium text-forest-700 hover:text-forest-800 hover:underline"
            >
              Fill in your profile manually
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </Card>

        {/* How it works clarity cards */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-border-subtle bg-white p-4 space-y-1.5">
            <CheckCircle2 className="h-4 w-4 text-forest-700" />
            <p className="text-sm font-semibold text-charcoal-900">Clean profile review</p>
            <p className="text-xs leading-relaxed text-charcoal-500">
              Edit extracted skills, projects, internships, and career goals before matching runs.
            </p>
          </div>
          <div className="rounded-xl border border-border-subtle bg-white p-4 space-y-1.5">
            <Compass className="h-4 w-4 text-forest-700" />
            <p className="text-sm font-semibold text-charcoal-900">Transparent founder matches</p>
            <p className="text-xs leading-relaxed text-charcoal-500">
              See exact skill and domain overlaps along with verified public company sources.
            </p>
          </div>
          <div className="rounded-xl border border-border-subtle bg-white p-4 space-y-1.5">
            <MailCheck className="h-4 w-4 text-forest-700" />
            <p className="text-sm font-semibold text-charcoal-900">Review-first outreach</p>
            <p className="text-xs leading-relaxed text-charcoal-500">
              Generate tailored cold emails, refine every word, and test safely before sending.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
