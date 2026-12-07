import { useEffect, useState } from "react";
import { UploadCloud } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ProfileReviewForm } from "../components/profile/ProfileReviewForm";
import { ResumeUploader } from "../components/profile/ResumeUploader";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { PageHeader } from "../components/ui/PageHeader";
import { useApp } from "../context/AppContext";
import type { UserProfile } from "../types";

export function ProfilePage() {
  const { profile, applyUploadedProfile, saveProfile, notify } = useApp();
  const [formState, setFormState] = useState<UserProfile>(profile);
  const [showUploader, setShowUploader] = useState(false);
  const [saving, setSaving] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const isOnboardingReview = searchParams.get("review") === "1";

  useEffect(() => {
    setFormState(profile);
  }, [profile]);

  const validate = (): string | null => {
    if (!formState.fullName.trim()) {
      return "Please enter your full name before saving your profile.";
    }
    if (
      formState.email.trim() &&
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(formState.email.trim())
    ) {
      return "Please enter a valid email address or leave it blank.";
    }
    return null;
  };

  const handleSave = async (redirectToFounders: boolean) => {
    const err = validate();
    if (err) {
      setValidationError(err);
      return;
    }
    setValidationError(null);
    setSaving(true);
    try {
      const cleaned: UserProfile = {
        ...formState,
        fullName: formState.fullName.trim(),
        email: formState.email.trim(),
        flaggedFields: [],
      };
      await saveProfile(cleaned, { recomputeMatches: true });
      notify(
        "success",
        "Profile saved",
        "Founder matches have been updated to reflect your profile."
      );
      if (redirectToFounders) {
        navigate("/founders");
      }
    } catch (e) {
      setValidationError(
        e instanceof Error ? e.message : "Could not save your profile right now."
      );
    } finally {
      setSaving(false);
    }
  };

  const handleResumeExtracted = async (uploaded: UserProfile) => {
    await applyUploadedProfile(uploaded);
    setFormState(uploaded);
    setShowUploader(false);
    notify(
      "success",
      "Resume updated",
      "Review any highlighted sections below, then save to refresh your matches."
    );
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={isOnboardingReview ? "Review your extracted profile" : "My Profile"}
        subtitle={
          isOnboardingReview
            ? "Check that your details look right, confirm any missing items, and head into founder discovery."
            : "Keep your skills, projects, and career goals up to date to sharpen your founder recommendations."
        }
        actions={
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setShowUploader((prev) => !prev)}
          >
            <UploadCloud className="h-4 w-4" />
            {showUploader ? "Hide resume uploader" : "Upload new resume"}
          </Button>
        }
      />

      {showUploader && (
        <Card className="p-5">
          <ResumeUploader
            compact
            headline="Replace or refresh from a new PDF resume"
            onExtracted={handleResumeExtracted}
          />
        </Card>
      )}

      <ProfileReviewForm
        formState={formState}
        onChange={setFormState}
        validationError={validationError}
        saving={saving}
        isOnboardingReview={isOnboardingReview}
        onSaveOnly={() => void handleSave(false)}
        onSaveAndDiscover={() => void handleSave(true)}
      />
    </div>
  );
}
