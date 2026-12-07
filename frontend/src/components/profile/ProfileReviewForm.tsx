import { useState, type KeyboardEvent } from "react";
import {
  AlertTriangle,
  Award,
  Briefcase,
  CheckCircle2,
  Code2,
  Compass,
  FolderGit2,
  GraduationCap,
  Heart,
  Plus,
  Sparkles,
  Trash2,
  User,
  X,
} from "lucide-react";
import type { EducationItem, ExperienceItem, ProjectItem, UserProfile } from "../../types";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { EmptyState } from "../ui/EmptyState";

interface TagEditorProps {
  title: string;
  placeholder: string;
  items: string[];
  onAdd: (value: string) => void;
  onRemove: (value: string) => void;
  needsConfirmation?: boolean;
}

function TagEditor({
  title,
  placeholder,
  items,
  onAdd,
  onRemove,
  needsConfirmation = false,
}: TagEditorProps) {
  const [draft, setDraft] = useState("");

  const commit = () => {
    const trimmed = draft.trim();
    if (!trimmed) return;
    onAdd(trimmed);
    setDraft("");
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      commit();
    }
  };

  return (
    <div
      className={`rounded-xl border p-4 space-y-3 ${
        needsConfirmation
          ? "border-amber-200 bg-amber-50/35"
          : "border-border-subtle bg-ivory-50/70"
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-charcoal-800">{title}</span>
        {needsConfirmation && <Badge variant="amber">Needs confirmation</Badge>}
      </div>

      <div className="flex flex-wrap gap-1.5 min-h-[28px]">
        {items.length === 0 ? (
          <span className="text-xs text-charcoal-400">None added yet</span>
        ) : (
          items.map((item) => (
            <span
              key={item}
              className="inline-flex items-center gap-1 rounded-full border border-border-subtle bg-white px-2.5 py-0.5 text-xs font-medium text-charcoal-800"
            >
              {item}
              <button
                type="button"
                aria-label={`Remove ${item}`}
                onClick={() => onRemove(item)}
                className="text-charcoal-400 hover:text-rose-600"
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))
        )}
      </div>

      <div className="flex gap-2">
        <input
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={placeholder}
          className="h-9 flex-1 rounded-lg border border-border-subtle bg-white px-3 text-xs text-charcoal-900 placeholder:text-charcoal-400 focus:border-forest-500 focus:outline-none focus:ring-2 focus:ring-forest-500/15"
        />
        <Button type="button" variant="outline" size="sm" onClick={commit}>
          <Plus className="h-3.5 w-3.5" />
          Add
        </Button>
      </div>
    </div>
  );
}

interface ProfileReviewFormProps {
  formState: UserProfile;
  onChange: React.Dispatch<React.SetStateAction<UserProfile>>;
  validationError: string | null;
  saving: boolean;
  isOnboardingReview: boolean;
  onSaveOnly: () => void;
  onSaveAndDiscover: () => void;
}

export function ProfileReviewForm({
  formState,
  onChange,
  validationError,
  saving,
  isOnboardingReview,
  onSaveOnly,
  onSaveAndDiscover,
}: ProfileReviewFormProps) {
  const flaggedSet = new Set(formState.flaggedFields);

  const addTag = (
    field:
      | "skills"
      | "programmingLanguages"
      | "frameworks"
      | "tools"
      | "extracurriculars"
      | "interests",
    raw: string
  ) => {
    const cleaned = raw.trim();
    if (!cleaned) return;
    onChange((prev) => {
      if (prev[field].some((item) => item.toLowerCase() === cleaned.toLowerCase())) {
        return prev;
      }
      return {
        ...prev,
        [field]: [...prev[field], cleaned],
        flaggedFields: prev.flaggedFields.filter((f) => f !== field),
      };
    });
  };

  const removeTag = (
    field:
      | "skills"
      | "programmingLanguages"
      | "frameworks"
      | "tools"
      | "extracurriculars"
      | "interests",
    value: string
  ) => {
    onChange((prev) => ({
      ...prev,
      [field]: prev[field].filter((item) => item !== value),
    }));
  };

  const addEducation = () => {
    const entry: EducationItem = {
      id: `edu-${Date.now()}`,
      institution: "",
      degree: "",
      field: "",
      period: "",
      highlights: "",
    };
    onChange((prev) => ({
      ...prev,
      education: [...prev.education, entry],
      flaggedFields: prev.flaggedFields.filter((f) => f !== "education"),
    }));
  };

  const addExperience = (kind: "experience" | "internships") => {
    const entry: ExperienceItem = {
      id: `${kind}-${Date.now()}`,
      company: "",
      role: "",
      duration: "",
      location: "",
      summary: "",
    };
    onChange((prev) => ({
      ...prev,
      [kind]: [...prev[kind], entry],
    }));
  };

  const addProject = () => {
    const entry: ProjectItem = {
      id: `proj-${Date.now()}`,
      name: "",
      description: "",
      techStack: [],
      link: "",
    };
    onChange((prev) => ({
      ...prev,
      projects: [...prev.projects, entry],
      flaggedFields: prev.flaggedFields.filter((f) => f !== "projects"),
    }));
  };

  return (
    <div className="space-y-6">
      {formState.flaggedFields.length > 0 && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50/80 px-4 py-3.5 text-sm text-amber-900">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <div className="space-y-1">
            <p className="font-semibold">A few fields need a quick look</p>
            <p className="text-xs leading-relaxed text-amber-800">
              We highlighted sections where your resume didn&apos;t list details clearly (
              {formState.flaggedFields.join(", ")}). Confirm or fill them in to improve your
              founder match quality.
            </p>
          </div>
        </div>
      )}

      {validationError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {validationError}
        </div>
      )}

      {/* Personal Information */}
      <Card className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <User className="h-4 w-4 text-forest-700" />
            <h2 className="text-sm font-semibold text-charcoal-900">Personal information</h2>
          </div>
          {formState.sourceType === "pdf_upload" ? (
            <Badge variant="forest">
              Extracted from {formState.resumeFilename ?? "resume PDF"}
            </Badge>
          ) : (
            <Badge variant="neutral">Manual profile</Badge>
          )}
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <label className="space-y-1.5">
            <span className="flex items-center justify-between text-xs font-medium text-charcoal-700">
              <span>Full name *</span>
              {flaggedSet.has("full_name") && <Badge variant="amber">Confirm</Badge>}
            </span>
            <input
              type="text"
              value={formState.fullName}
              onChange={(e) =>
                onChange((prev) => ({
                  ...prev,
                  fullName: e.target.value,
                  flaggedFields: prev.flaggedFields.filter((f) => f !== "full_name"),
                }))
              }
              placeholder="e.g., Riya Kulkarni"
              className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm text-charcoal-900 focus:border-forest-500 focus:outline-none focus:ring-2 focus:ring-forest-500/15"
            />
          </label>

          <label className="space-y-1.5">
            <span className="flex items-center justify-between text-xs font-medium text-charcoal-700">
              <span>Email address</span>
              {flaggedSet.has("email") && <Badge variant="amber">Missing</Badge>}
            </span>
            <input
              type="email"
              value={formState.email}
              onChange={(e) =>
                onChange((prev) => ({
                  ...prev,
                  email: e.target.value,
                  flaggedFields: prev.flaggedFields.filter((f) => f !== "email"),
                }))
              }
              placeholder="riya@university.edu"
              className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm text-charcoal-900 focus:border-forest-500 focus:outline-none focus:ring-2 focus:ring-forest-500/15"
            />
          </label>

          <label className="space-y-1.5">
            <span className="text-xs font-medium text-charcoal-700">Phone number</span>
            <input
              type="text"
              value={formState.phone}
              onChange={(e) =>
                onChange((prev) => ({ ...prev, phone: e.target.value }))
              }
              placeholder="+91 98..."
              className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm text-charcoal-900 focus:border-forest-500 focus:outline-none focus:ring-2 focus:ring-forest-500/15"
            />
          </label>

          <label className="space-y-1.5">
            <span className="text-xs font-medium text-charcoal-700">
              College or university
            </span>
            <input
              type="text"
              value={formState.university}
              onChange={(e) =>
                onChange((prev) => ({ ...prev, university: e.target.value }))
              }
              placeholder="e.g., NIT Surathkal"
              className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm text-charcoal-900 focus:border-forest-500 focus:outline-none focus:ring-2 focus:ring-forest-500/15"
            />
          </label>

          <label className="space-y-1.5">
            <span className="text-xs font-medium text-charcoal-700">Primary degree</span>
            <input
              type="text"
              value={formState.degree}
              onChange={(e) =>
                onChange((prev) => ({ ...prev, degree: e.target.value }))
              }
              placeholder="e.g., B.Tech Computer Science"
              className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm text-charcoal-900 focus:border-forest-500 focus:outline-none focus:ring-2 focus:ring-forest-500/15"
            />
          </label>

          <label className="space-y-1.5">
            <span className="text-xs font-medium text-charcoal-700">Graduation year</span>
            <input
              type="text"
              value={formState.graduationYear}
              onChange={(e) =>
                onChange((prev) => ({ ...prev, graduationYear: e.target.value }))
              }
              placeholder="e.g., 2026"
              className="h-10 w-full rounded-xl border border-border-subtle bg-white px-3 text-sm text-charcoal-900 focus:border-forest-500 focus:outline-none focus:ring-2 focus:ring-forest-500/15"
            />
          </label>
        </div>
      </Card>

      {/* Education */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <GraduationCap className="h-4 w-4 text-forest-700" />
            <h2 className="text-sm font-semibold text-charcoal-900">Education history</h2>
            {flaggedSet.has("education") && <Badge variant="amber">Needs confirmation</Badge>}
          </div>
          <Button type="button" variant="outline" size="sm" onClick={addEducation}>
            <Plus className="h-3.5 w-3.5" />
            Add education
          </Button>
        </div>

        {formState.education.length === 0 ? (
          <EmptyState
            icon={GraduationCap}
            title="No education entries added yet"
            description="Add your degree, college, and years so founders have full academic context."
          />
        ) : (
          <div className="space-y-3">
            {formState.education.map((edu) => (
              <div
                key={edu.id}
                className="rounded-xl border border-border-subtle bg-ivory-50 p-3.5 space-y-3"
              >
                <div className="flex justify-end">
                  <button
                    type="button"
                    aria-label="Remove education entry"
                    onClick={() =>
                      onChange((prev) => ({
                        ...prev,
                        education: prev.education.filter((item) => item.id !== edu.id),
                      }))
                    }
                    className="text-charcoal-400 hover:text-rose-600"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <input
                    type="text"
                    value={edu.degree}
                    onChange={(e) =>
                      onChange((prev) => ({
                        ...prev,
                        education: prev.education.map((item) =>
                          item.id === edu.id ? { ...item, degree: e.target.value } : item
                        ),
                      }))
                    }
                    placeholder="Degree (e.g., B.Tech CSE)"
                    className="h-9 rounded-lg border border-border-subtle bg-white px-3 text-sm"
                  />
                  <input
                    type="text"
                    value={edu.institution}
                    onChange={(e) =>
                      onChange((prev) => ({
                        ...prev,
                        education: prev.education.map((item) =>
                          item.id === edu.id ? { ...item, institution: e.target.value } : item
                        ),
                      }))
                    }
                    placeholder="Institution"
                    className="h-9 rounded-lg border border-border-subtle bg-white px-3 text-sm"
                  />
                  <input
                    type="text"
                    value={edu.period}
                    onChange={(e) =>
                      onChange((prev) => ({
                        ...prev,
                        education: prev.education.map((item) =>
                          item.id === edu.id ? { ...item, period: e.target.value } : item
                        ),
                      }))
                    }
                    placeholder="Years (e.g., 2022–2026)"
                    className="h-9 rounded-lg border border-border-subtle bg-white px-3 text-sm"
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Technical Skills */}
      <Card className="space-y-4">
        <div className="flex items-center gap-2">
          <Code2 className="h-4 w-4 text-forest-700" />
          <h2 className="text-sm font-semibold text-charcoal-900">Technical skills</h2>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <TagEditor
            title="Programming languages"
            placeholder="e.g., Python, TypeScript, Go"
            items={formState.programmingLanguages}
            onAdd={(v) => addTag("programmingLanguages", v)}
            onRemove={(v) => removeTag("programmingLanguages", v)}
          />
          <TagEditor
            title="Frameworks & libraries"
            placeholder="e.g., React, FastAPI, PyTorch"
            items={formState.frameworks}
            onAdd={(v) => addTag("frameworks", v)}
            onRemove={(v) => removeTag("frameworks", v)}
          />
          <TagEditor
            title="Tools & platforms"
            placeholder="e.g., PostgreSQL, Docker, AWS"
            items={formState.tools}
            onAdd={(v) => addTag("tools", v)}
            onRemove={(v) => removeTag("tools", v)}
          />
          <TagEditor
            title="Core skills & focus areas"
            placeholder="e.g., Backend APIs, Data Pipelines, UI Design"
            items={formState.skills}
            onAdd={(v) => addTag("skills", v)}
            onRemove={(v) => removeTag("skills", v)}
            needsConfirmation={flaggedSet.has("skills")}
          />
        </div>
      </Card>

      {/* Work Experience & Internships */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {(
          [
            {
              key: "experience",
              title: "Work experience",
              emptyTitle: "No full-time roles added",
              emptyDesc: "Students and recent grads can leave this blank or add part-time work.",
            },
            {
              key: "internships",
              title: "Internships",
              emptyTitle: "No internships added",
              emptyDesc: "Add internships or summer fellowships you've completed.",
            },
          ] as const
        ).map(({ key, title, emptyTitle, emptyDesc }) => (
          <Card key={key} className="space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Briefcase className="h-4 w-4 text-forest-700" />
                <h2 className="text-sm font-semibold text-charcoal-900">{title}</h2>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => addExperience(key)}
              >
                <Plus className="h-3.5 w-3.5" />
                Add
              </Button>
            </div>

            {formState[key].length === 0 ? (
              <EmptyState icon={Briefcase} title={emptyTitle} description={emptyDesc} />
            ) : (
              <div className="space-y-3">
                {formState[key].map((exp) => (
                  <div
                    key={exp.id}
                    className="rounded-xl border border-border-subtle bg-ivory-50 p-3.5 space-y-2.5"
                  >
                    <div className="flex justify-end">
                      <button
                        type="button"
                        aria-label={`Remove ${title} entry`}
                        onClick={() =>
                          onChange((prev) => ({
                            ...prev,
                            [key]: prev[key].filter((item) => item.id !== exp.id),
                          }))
                        }
                        className="text-charcoal-400 hover:text-rose-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <input
                        type="text"
                        value={exp.role}
                        onChange={(e) =>
                          onChange((prev) => ({
                            ...prev,
                            [key]: prev[key].map((item) =>
                              item.id === exp.id ? { ...item, role: e.target.value } : item
                            ),
                          }))
                        }
                        placeholder="Role title"
                        className="h-9 rounded-lg border border-border-subtle bg-white px-3 text-sm"
                      />
                      <input
                        type="text"
                        value={exp.company}
                        onChange={(e) =>
                          onChange((prev) => ({
                            ...prev,
                            [key]: prev[key].map((item) =>
                              item.id === exp.id ? { ...item, company: e.target.value } : item
                            ),
                          }))
                        }
                        placeholder="Company or team"
                        className="h-9 rounded-lg border border-border-subtle bg-white px-3 text-sm"
                      />
                    </div>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <input
                        type="text"
                        value={exp.duration}
                        onChange={(e) =>
                          onChange((prev) => ({
                            ...prev,
                            [key]: prev[key].map((item) =>
                              item.id === exp.id ? { ...item, duration: e.target.value } : item
                            ),
                          }))
                        }
                        placeholder="Duration (e.g., May–Jul 2025)"
                        className="h-9 rounded-lg border border-border-subtle bg-white px-3 text-sm"
                      />
                      <input
                        type="text"
                        value={exp.location}
                        onChange={(e) =>
                          onChange((prev) => ({
                            ...prev,
                            [key]: prev[key].map((item) =>
                              item.id === exp.id ? { ...item, location: e.target.value } : item
                            ),
                          }))
                        }
                        placeholder="Location (optional)"
                        className="h-9 rounded-lg border border-border-subtle bg-white px-3 text-sm"
                      />
                    </div>
                    <textarea
                      rows={2}
                      value={exp.summary}
                      onChange={(e) =>
                        onChange((prev) => ({
                          ...prev,
                          [key]: prev[key].map((item) =>
                            item.id === exp.id ? { ...item, summary: e.target.value } : item
                          ),
                        }))
                      }
                      placeholder="Key outcomes or what you built"
                      className="w-full rounded-lg border border-border-subtle bg-white p-2.5 text-sm"
                    />
                  </div>
                ))}
              </div>
            )}
          </Card>
        ))}
      </div>

      {/* Projects */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FolderGit2 className="h-4 w-4 text-forest-700" />
            <h2 className="text-sm font-semibold text-charcoal-900">Projects</h2>
            {flaggedSet.has("projects") && <Badge variant="amber">Needs confirmation</Badge>}
          </div>
          <Button type="button" variant="outline" size="sm" onClick={addProject}>
            <Plus className="h-3.5 w-3.5" />
            Add project
          </Button>
        </div>

        {formState.projects.length === 0 ? (
          <EmptyState
            icon={FolderGit2}
            title="No projects listed yet"
            description="Adding 1–2 notable projects gives founders a concrete reason to reply."
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {formState.projects.map((proj) => (
              <div
                key={proj.id}
                className="rounded-xl border border-border-subtle bg-ivory-50 p-3.5 space-y-2.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <input
                    type="text"
                    value={proj.name}
                    onChange={(e) =>
                      onChange((prev) => ({
                        ...prev,
                        projects: prev.projects.map((item) =>
                          item.id === proj.id ? { ...item, name: e.target.value } : item
                        ),
                      }))
                    }
                    placeholder="Project name"
                    className="h-9 flex-1 rounded-lg border border-border-subtle bg-white px-3 text-sm font-medium"
                  />
                  <button
                    type="button"
                    aria-label="Remove project"
                    onClick={() =>
                      onChange((prev) => ({
                        ...prev,
                        projects: prev.projects.filter((item) => item.id !== proj.id),
                      }))
                    }
                    className="text-charcoal-400 hover:text-rose-600"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
                <textarea
                  rows={2}
                  value={proj.description}
                  onChange={(e) =>
                    onChange((prev) => ({
                      ...prev,
                      projects: prev.projects.map((item) =>
                        item.id === proj.id
                          ? { ...item, description: e.target.value }
                          : item
                      ),
                    }))
                  }
                  placeholder="What problem does it solve and what did you build?"
                  className="w-full rounded-lg border border-border-subtle bg-white p-2.5 text-sm"
                />
                <input
                  type="text"
                  value={proj.techStack.join(", ")}
                  onChange={(e) =>
                    onChange((prev) => ({
                      ...prev,
                      projects: prev.projects.map((item) =>
                        item.id === proj.id
                          ? {
                              ...item,
                              techStack: e.target.value
                                .split(",")
                                .map((s) => s.trim())
                                .filter(Boolean),
                            }
                          : item
                      ),
                    }))
                  }
                  placeholder="Tech stack (comma separated)"
                  className="h-9 w-full rounded-lg border border-border-subtle bg-white px-3 text-xs"
                />
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Extracurriculars, Interests & Career Goals */}
      <Card className="space-y-5">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-forest-700" />
          <h2 className="text-sm font-semibold text-charcoal-900">
            Extracurricular activities, interests & career goals
          </h2>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <TagEditor
            title="Extracurricular activities"
            placeholder="e.g., Hackathon Organizer, Robotics Club"
            items={formState.extracurriculars}
            onAdd={(v) => addTag("extracurriculars", v)}
            onRemove={(v) => removeTag("extracurriculars", v)}
          />
          <TagEditor
            title="Startup interests & industries"
            placeholder="e.g., FinTech, Developer Tools, Climate Tech"
            items={formState.interests}
            onAdd={(v) => addTag("interests", v)}
            onRemove={(v) => removeTag("interests", v)}
            needsConfirmation={flaggedSet.has("interests")}
          />
        </div>

        <label className="block space-y-1.5">
          <span className="flex items-center justify-between text-xs font-medium text-charcoal-700">
            <span className="inline-flex items-center gap-1.5">
              <Heart className="h-3.5 w-3.5 text-forest-700" />
              Career goals & what you&apos;re looking for
            </span>
            {flaggedSet.has("career_goals") && <Badge variant="amber">Needs confirmation</Badge>}
          </span>
          <textarea
            rows={3}
            value={formState.summary}
            onChange={(e) =>
              onChange((prev) => ({
                ...prev,
                summary: e.target.value,
                flaggedFields: prev.flaggedFields.filter((f) => f !== "career_goals"),
              }))
            }
            placeholder="What kind of team, stage, or mission are you hoping to join next?"
            className="w-full rounded-xl border border-border-subtle bg-white p-3 text-sm text-charcoal-900 focus:border-forest-500 focus:outline-none focus:ring-2 focus:ring-forest-500/15"
          />
        </label>
      </Card>

      {/* Sticky action footer */}
      <div className="sticky bottom-4 z-10 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border-subtle bg-white/95 px-5 py-4 shadow-elevated backdrop-blur">
        <div className="flex items-center gap-2 text-xs text-charcoal-600">
          <Award className="h-4 w-4 text-forest-700" />
          <span>Saving updates your founder match ranking automatically.</span>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Button type="button" variant="outline" loading={saving} onClick={onSaveOnly}>
            <CheckCircle2 className="h-4 w-4" />
            Save profile
          </Button>
          <Button
            type="button"
            variant="primary"
            loading={saving}
            onClick={onSaveAndDiscover}
          >
            <Compass className="h-4 w-4" />
            {isOnboardingReview ? "Confirm & Discover Founders" : "Save & View Matches"}
          </Button>
        </div>
      </div>
    </div>
  );
}
