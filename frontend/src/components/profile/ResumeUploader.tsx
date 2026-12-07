import { useRef, useState, type ChangeEvent, type DragEvent } from "react";
import { AlertCircle, CheckCircle2, FileText, Lock, UploadCloud } from "lucide-react";
import { ApiError, apiClient, mapBackendProfileToUi } from "../../api/client";
import type { UserProfile } from "../../types";
import { Button } from "../ui/Button";

interface ResumeUploaderProps {
  onExtracted: (profile: UserProfile) => void | Promise<void>;
  compact?: boolean;
  headline?: string;
}

const MAX_BYTES = 5 * 1024 * 1024;

export function ResumeUploader({
  onExtracted,
  compact = false,
  headline,
}: ResumeUploaderProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [stageText, setStageText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [selectedFileName, setSelectedFileName] = useState<string | null>(null);

  const handleFile = async (file: File) => {
    setError(null);

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Please upload a PDF file (.pdf). Other formats aren't supported yet.");
      return;
    }
    if (file.size === 0) {
      setError("That file appears to be empty. Please choose a valid PDF resume.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("This PDF is over 5 MB. Please upload a smaller file (under 5 MB).");
      return;
    }

    setSelectedFileName(file.name);
    setUploading(true);
    setProgress(12);
    setStageText("Uploading your resume...");

    try {
      const response = await apiClient.uploadResumeWithProgress(
        file,
        true,
        (pct) => {
          const capped = Math.min(pct, 75);
          setProgress(capped);
          setStageText(
            pct < 65
              ? "Uploading your resume..."
              : "Reading sections, skills, and experience..."
          );
        }
      );

      setProgress(92);
      setStageText("Preparing your editable profile...");
      const mapped = mapBackendProfileToUi(
        response.profile ?? response.extracted,
        response.profile?.id
      );
      await onExtracted(mapped);
      setProgress(100);
      setStageText("Resume extracted!");
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
            ? err.message
            : "We couldn't extract text from that PDF. Please try another file or enter details manually.";
      setError(message);
    } finally {
      setUploading(false);
      if (inputRef.current) {
        inputRef.current.value = "";
      }
    }
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (uploading) return;
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) {
      void handleFile(dropped);
    }
  };

  const onInputChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      void handleFile(file);
    }
  };

  return (
    <div className="space-y-4">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!uploading) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`relative rounded-2xl border-2 border-dashed transition-all ${
          compact ? "p-6" : "px-6 py-10 sm:px-10 sm:py-12"
        } text-center ${
          dragging
            ? "border-forest-600 bg-forest-50/70"
            : "border-border-strong bg-white hover:border-forest-500/70 hover:bg-ivory-50/60"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,application/pdf"
          onChange={onInputChange}
          aria-label="Upload PDF resume"
          className="sr-only"
          disabled={uploading}
        />

        <div className="mx-auto flex max-w-md flex-col items-center space-y-4">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-forest-50 text-forest-700 ring-1 ring-forest-100">
            {uploading ? (
              <FileText className="h-6 w-6 animate-pulse" />
            ) : (
              <UploadCloud className="h-6 w-6" />
            )}
          </div>

          <div className="space-y-1.5">
            <p className="text-base font-semibold text-charcoal-900">
              {headline ?? (uploading ? stageText : "Drop your PDF resume here")}
            </p>
            <p className="text-sm text-charcoal-500">
              {selectedFileName && uploading
                ? `Processing ${selectedFileName}`
                : "PDF only, up to 5 MB. Extraction starts automatically."}
            </p>
          </div>

          {uploading ? (
            <div className="w-full max-w-xs space-y-2 pt-1">
              <div className="h-2 w-full overflow-hidden rounded-full bg-ivory-200">
                <div
                  className="h-full rounded-full bg-forest-600 transition-all duration-300"
                  style={{ width: `${progress}%` }}
                />
              </div>
              <p className="text-xs font-medium text-forest-800">
                {progress}% · {stageText}
              </p>
            </div>
          ) : (
            <div className="pt-1">
              <Button
                type="button"
                variant="primary"
                size={compact ? "md" : "lg"}
                onClick={() => inputRef.current?.click()}
              >
                <UploadCloud className="h-4 w-4" />
                Choose PDF file
              </Button>
            </div>
          )}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50/70 px-4 py-3 text-sm text-rose-800"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
          <span>{error}</span>
        </div>
      )}

      {!uploading && !error && progress === 100 && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-sm text-emerald-800">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
          <span>Resume extracted. Opening your profile for a quick review...</span>
        </div>
      )}

      <div className="flex items-start gap-2.5 rounded-xl border border-border-subtle bg-ivory-50 px-4 py-3 text-xs leading-relaxed text-charcoal-600">
        <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-forest-700" />
        <p>
          <span className="font-semibold text-charcoal-800">Private to your workspace:</span>{" "}
          Your resume is stored locally in your workspace database solely to match you with
          relevant founders and draft personalised emails. Nothing is ever shared externally or
          sent without your review.
        </p>
      </div>
    </div>
  );
}
