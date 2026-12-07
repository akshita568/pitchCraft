"""PDF resume extraction and structured section parsing using PyMuPDF.

All extracted values are strictly grounded in the uploaded PDF text.
Uncertain or absent fields are left blank and flagged in `flagged_fields`
for user review rather than guessed or fabricated.
"""

from dataclasses import dataclass, field
import json
import logging
from pathlib import Path
import re
from typing import Any, Dict, List

import httpx
import pymupdf

from app.config import Settings

logger = logging.getLogger(__name__)

SECTION_PATTERNS: Dict[str, re.Pattern[str]] = {
    "education": re.compile(r"^(education|academic background|academics|qualifications|educational qualifications)\b", re.I),
    "skills": re.compile(r"^(skills|technical skills|core competencies|tech stack|technologies|programming languages|languages\s*&\s*frameworks|technical proficiency|core skills|key skills)\b", re.I),
    "experience": re.compile(r"^(experience|work experience|work history|employment|professional experience|relevant experience|research experience|career history)\b", re.I),
    "internships": re.compile(r"^(internships?|industrial training|summer internships?)\b", re.I),
    "projects": re.compile(r"^(projects|key projects|personal projects|selected projects|academic projects|technical projects|notable projects|software projects)\b", re.I),
    "extracurriculars": re.compile(
        r"^(extracurriculars?|extracurricular activities|extra[\-\s]?curriculars?|co[\-\s]?curricular|leadership|activities|volunteering|achievements|honors?\s*(?:&|and)?\s*awards?)\b",
        re.I,
    ),
    "interests": re.compile(r"^(interests|focus areas|domains|research interests|hobbies)\b", re.I),
    "career_goals": re.compile(r"^(summary|professional summary|career summary|executive summary|objective|career objective|career goals|about|profile)\b", re.I),
    "__other__": re.compile(r"^(certifications?|licenses?|publications?|references|relevant coursework|coursework|languages)\b", re.I),
}

HEADER_SKIP_TITLES = {"resume", "curriculum vitae", "cv", "biodata", "profile"}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s\-]?)?(?:\(?\d{3,5}\)?[\s\-]?)?\d{5,10}")
YEAR_RE = re.compile(r"\b(19[89]\d|20[0-3]\d)\b")
DEGREE_RE = re.compile(
    r"\b(B\.?\s?Tech|B\.?\s?E\.?|M\.?\s?Tech|M\.?\s?E\.?|B\.?\s?Sc|M\.?\s?Sc|BCA|MCA|MBA|BBA|Ph\.?\s?D|Bachelor(?:'s)?|Master(?:'s)?)\b",
    re.I,
)
UNIVERSITY_HINT_RE = re.compile(
    r"(university|institute|college|iit|nit|iiit|bits|school of|academy|polytechnic)",
    re.I,
)

PROGRAMMING_LANGUAGES = [
    "Python", "TypeScript", "JavaScript", "Java", "C++", "C#", "C", "Go", "Rust",
    "Kotlin", "Swift", "SQL", "Ruby", "PHP", "Scala", "R", "Dart", "Bash",
]
FRAMEWORKS = [
    "FastAPI", "Django", "Flask", "React", "Next.js", "Node.js", "Express",
    "Spring Boot", "Angular", "Vue", "Svelte", "Tailwind CSS", "SQLAlchemy",
    "PyTorch", "TensorFlow", "Sentence Transformers", "LangChain", "Flutter",
]
TOOLS = [
    "PostgreSQL", "SQLite", "MySQL", "MongoDB", "Redis", "Docker", "Kubernetes",
    "AWS", "GCP", "Azure", "Git", "GitHub Actions", "Linux", "Kafka", "GraphQL",
    "PyMuPDF", "Vite", "Figma", "Postman", "Terraform", "DuckDB",
]


@dataclass
class ParsedResume:
    """Structured fields extracted from an uploaded PDF resume."""

    full_name: str = ""
    email: str = ""
    phone: str = ""
    university: str = ""
    degree: str = ""
    graduation_year: str = ""
    education: List[Dict[str, str]] = field(default_factory=list)
    skills: List[str] = field(default_factory=list)
    programming_languages: List[str] = field(default_factory=list)
    frameworks: List[str] = field(default_factory=list)
    tools: List[str] = field(default_factory=list)
    experience: List[Dict[str, str]] = field(default_factory=list)
    internships: List[Dict[str, str]] = field(default_factory=list)
    projects: List[Dict[str, Any]] = field(default_factory=list)
    extracurriculars: List[str] = field(default_factory=list)
    interests: List[str] = field(default_factory=list)
    career_goals: str = ""
    resume_filename: str = ""
    resume_text: str = ""
    page_count: int = 0
    used_local_llm: bool = False
    flagged_fields: List[str] = field(default_factory=list)
    parser_notes: List[str] = field(default_factory=list)


class ResumeParseError(ValueError):
    """Raised when an uploaded PDF fails validation or text extraction."""


class ScannedPdfError(ResumeParseError):
    """Raised when an uploaded PDF appears to be scanned/image-only without text."""


def sanitize_pdf_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from uploaded filename."""
    base = Path(filename or "resume.pdf").name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    return cleaned or "resume.pdf"


def _detect_section(line: str) -> str | None:
    cleaned = line.strip().strip(":|—–-•* ").strip()
    if not cleaned or len(cleaned) > 60:
        return None
    for section_key, pattern in SECTION_PATTERNS.items():
        if pattern.match(cleaned):
            return section_key
    return None


def _split_tokens(lines: List[str]) -> List[str]:
    tokens: List[str] = []
    seen = set()
    for line in lines:
        # Remove inline category prefixes like "Languages: Python, Go"
        stripped_label = re.sub(r"^[A-Za-z &/]+:\s*", "", line)
        cleaned = re.sub(r"^[\-\*\u2022\d\.\)\s]+", "", stripped_label).strip()
        for part in re.split(r"[,|;/•]+", cleaned):
            item = part.strip()
            if 1 <= len(item) <= 50 and item.lower() not in seen:
                # Avoid tiny standalone punctuation or long prose fragments
                if len(item) == 1 and item.upper() not in {"C", "R"}:
                    continue
                seen.add(item.lower())
                tokens.append(item)
    return tokens


def _match_literal_tokens(text: str, candidates: List[str]) -> List[str]:
    """Return candidate items that literally appear in resume text."""
    found: List[str] = []
    for token in candidates:
        escaped = re.escape(token)
        # Word-boundary tolerant matching for symbols like C++, C#, Next.js
        pattern = rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])"
        if re.search(pattern, text, re.I):
            found.append(token)
    return found


def _extract_phone(header_and_top: str) -> str:
    """Extract plausible phone number while ignoring pure 4-digit years."""
    for match in PHONE_RE.finditer(header_and_top):
        candidate = match.group(0).strip()
        digits = re.sub(r"\D", "", candidate)
        if 10 <= len(digits) <= 13:
            return candidate
    return ""


def _parse_education(edu_lines: List[str]) -> tuple[str, str, str, List[Dict[str, str]]]:
    university = ""
    degree = ""
    graduation_year = ""
    entries: List[Dict[str, str]] = []

    for line in edu_lines[:8]:
        deg_match = DEGREE_RE.search(line)
        years = YEAR_RE.findall(line)
        line_degree = deg_match.group(0) if deg_match else ""
        line_year = years[-1] if years else ""
        line_uni = ""

        if UNIVERSITY_HINT_RE.search(line):
            # Split around comma or dash to isolate university segment
            parts = [p.strip() for p in re.split(r"[,\-\u2013|]+", line) if p.strip()]
            for part in parts:
                if UNIVERSITY_HINT_RE.search(part):
                    line_uni = part
                    break
            if not line_uni:
                line_uni = line

        if not university and line_uni:
            university = line_uni
        if not degree and line_degree:
            degree = line_degree
        if not graduation_year and line_year:
            graduation_year = line_year

        entries.append(
            {
                "institution": line_uni or line,
                "degree": line_degree,
                "field": "",
                "period": " - ".join(years) if len(years) >= 2 else line_year,
            }
        )

    return university, degree, graduation_year, entries


def _parse_text_sections(raw_text: str) -> ParsedResume:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    buckets: Dict[str, List[str]] = {
        "education": [],
        "skills": [],
        "experience": [],
        "internships": [],
        "projects": [],
        "extracurriculars": [],
        "interests": [],
        "career_goals": [],
    }

    current_section: str | None = None
    header_lines: List[str] = []

    for line in lines:
        detected = _detect_section(line)
        if detected:
            current_section = detected
            continue
        if current_section == "__other__":
            continue
        if current_section is None:
            header_lines.append(line)
        else:
            buckets[current_section].append(line)

    top_block = "\n".join(lines[:10])
    email_match = EMAIL_RE.search(top_block) or EMAIL_RE.search(raw_text)
    email = email_match.group(0) if email_match else ""
    phone = _extract_phone(top_block)

    full_name = ""
    for candidate in header_lines[:5]:
        name_part = candidate.split("|", 1)[0].strip() if "|" in candidate else candidate.strip()
        if not name_part or name_part.lower() in HEADER_SKIP_TITLES:
            continue
        if EMAIL_RE.search(name_part) or "http" in name_part.lower():
            continue
        if re.search(r"\d{4,}", name_part) or "," in name_part:
            continue
        words = name_part.split()
        if 2 <= len(words) <= 5 and len(name_part) <= 60:
            full_name = name_part
            break

    university, degree, graduation_year, education = _parse_education(buckets["education"])

    # Skills: strictly grounded in resume text
    programming_languages = _match_literal_tokens(raw_text, PROGRAMMING_LANGUAGES)
    frameworks = _match_literal_tokens(raw_text, FRAMEWORKS)
    tools = _match_literal_tokens(raw_text, TOOLS)

    parsed_skill_tokens = _split_tokens(buckets["skills"])
    skills_combined: List[str] = []
    seen = set()
    for item in programming_languages + frameworks + tools + parsed_skill_tokens:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            skills_combined.append(item)

    # Experience vs Internships
    experience: List[Dict[str, str]] = []
    internships: List[Dict[str, str]] = []

    for raw_line in buckets["internships"][:10]:
        line = re.sub(r"^[\-\*\u2022\s]+", "", raw_line).strip()
        if not line:
            continue
        if re.match(r"^[\-\*\u2022]\s+", raw_line) and internships:
            internships[-1]["summary"] = f"{internships[-1]['summary']} {line}".strip()[:500]
            continue
        internships.append({"company": line, "role": "Intern", "duration": "", "summary": line})

    for raw_line in buckets["experience"][:12]:
        line = re.sub(r"^[\-\*\u2022\s]+", "", raw_line).strip()
        if not line:
            continue
        if re.match(r"^[\-\*\u2022]\s+", raw_line):
            if internships and re.search(r"\bintern(ship)?\b", internships[-1].get("company", ""), re.I):
                internships[-1]["summary"] = f"{internships[-1]['summary']} {line}".strip()[:500]
                continue
            if experience:
                experience[-1]["summary"] = f"{experience[-1]['summary']} {line}".strip()[:500]
                continue
        entry = {"company": line, "role": "", "duration": "", "summary": line}
        if re.search(r"\bintern(ship)?\b", line, re.I):
            internships.append(entry)
        else:
            experience.append(entry)

    projects: List[Dict[str, Any]] = []
    for raw_line in buckets["projects"][:12]:
        clean_line = re.sub(r"^[\-\*\u2022\s]+", "", raw_line).strip()
        if not clean_line:
            continue
        if re.match(r"^[\-\*\u2022]\s+", raw_line) and projects:
            projects[-1]["description"] = f"{projects[-1]['description']} {clean_line}".strip()[:600]
            combined_tech = _match_literal_tokens(
                projects[-1]["description"],
                PROGRAMMING_LANGUAGES + FRAMEWORKS + TOOLS,
            )
            projects[-1]["tech_stack"] = combined_tech
            continue
        if len(projects) >= 8:
            break
        proj_name = re.split(r"[\-\u2013:|]+", clean_line, maxsplit=1)[0].strip()[:80] or clean_line[:80]
        projects.append(
            {
                "name": proj_name,
                "description": clean_line,
                "tech_stack": _match_literal_tokens(clean_line, PROGRAMMING_LANGUAGES + FRAMEWORKS + TOOLS),
            }
        )

    extracurriculars = [
        re.sub(r"^[\-\*\u2022\s]+", "", line).strip()
        for line in buckets["extracurriculars"][:8]
        if line.strip()
    ]
    interests = _split_tokens(buckets["interests"])
    career_goals = " ".join(buckets["career_goals"])[:1500]

    flagged: List[str] = []
    notes: List[str] = []
    for field_name, value in [
        ("full_name", full_name),
        ("email", email),
        ("university", university),
        ("degree", degree),
        ("graduation_year", graduation_year),
        ("skills", skills_combined),
    ]:
        if not value:
            flagged.append(field_name)

    if flagged:
        notes.append(
            f"Please review and confirm uncertain/missing fields: {', '.join(flagged)}."
        )

    return ParsedResume(
        full_name=full_name,
        email=email,
        phone=phone,
        university=university,
        degree=degree,
        graduation_year=graduation_year,
        education=education,
        skills=skills_combined,
        programming_languages=programming_languages,
        frameworks=frameworks,
        tools=tools,
        experience=experience,
        internships=internships,
        projects=projects,
        extracurriculars=extracurriculars,
        interests=interests,
        career_goals=career_goals,
        resume_text=raw_text,
        flagged_fields=flagged,
        parser_notes=notes,
    )


def _assist_ambiguous_fields_with_ollama(
    parsed: ParsedResume,
    settings: Settings | None,
) -> None:
    """Optionally use local Ollama to fill blank ambiguous fields, grounded strictly in resume_text."""
    if settings is None or not settings.ollama_base_url.strip():
        return

    missing_targets = [
        name
        for name in ("university", "degree", "graduation_year", "career_goals")
        if not getattr(parsed, name)
    ]
    if not missing_targets:
        return

    prompt = (
        "Extract ONLY facts explicitly present in the resume text below.\n"
        "If a field is not explicitly present, return an empty string.\n"
        "Return strict JSON with keys: \"university\", \"degree\", \"graduation_year\", \"career_goals\".\n\n"
        f"Resume Text:\n{parsed.resume_text[:3500]}"
    )

    url = f"{settings.ollama_base_url.rstrip('/')}/api/generate"
    try:
        with httpx.Client(timeout=3.0, trust_env=False) as client:
            resp = client.post(
                url,
                json={
                    "model": settings.ollama_model,
                    "prompt": prompt,
                    "format": "json",
                    "stream": False,
                },
            )
            if resp.status_code != 200:
                return
            data = json.loads(resp.json().get("response", "{}"))
    except Exception:
        return

    lowered_text = parsed.resume_text.lower()
    used = False

    for field_name in ("university", "degree", "graduation_year"):
        if not getattr(parsed, field_name):
            candidate = str(data.get(field_name, "")).strip()
            # Grounding guard: candidate phrase or key token must appear in resume text
            if candidate and candidate.lower() in lowered_text:
                setattr(parsed, field_name, candidate)
                if field_name in parsed.flagged_fields:
                    parsed.flagged_fields.remove(field_name)
                used = True

    if not parsed.career_goals:
        goal_candidate = str(data.get("career_goals", "")).strip()
        if goal_candidate and any(
            word.lower() in lowered_text for word in goal_candidate.split()[:4] if len(word) > 3
        ):
            parsed.career_goals = goal_candidate[:1000]
            used = True

    parsed.used_local_llm = used


def parse_resume_pdf(
    file_bytes: bytes,
    filename: str,
    max_bytes: int,
    settings: Settings | None = None,
) -> ParsedResume:
    """Validate and extract structured profile fields from an uploaded PDF resume."""
    safe_name = sanitize_pdf_filename(filename)

    if not safe_name.lower().endswith(".pdf"):
        raise ResumeParseError("Only PDF (.pdf) resume files are supported.")
    if not file_bytes:
        raise ResumeParseError("Uploaded file is empty.")
    if len(file_bytes) > max_bytes:
        raise ResumeParseError(f"Resume exceeds maximum size of {max_bytes // (1024 * 1024)} MB.")
    if not file_bytes.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"%PDF"):
        raise ResumeParseError("Uploaded file content does not have a valid PDF signature.")

    doc = None
    try:
        doc = pymupdf.open(stream=file_bytes, filetype="pdf")
        if getattr(doc, "needs_pass", False) or getattr(doc, "is_encrypted", False):
            raise ResumeParseError(
                "Password-protected or encrypted PDF files are not supported. Please upload an unlocked PDF."
            )
        page_count = doc.page_count
        if page_count == 0:
            raise ResumeParseError("PDF contains zero pages.")

        page_texts = [(page.get_text("text") or "").strip() for page in doc]
        combined_text = "\n".join(text for text in page_texts if text).strip()
    except (ResumeParseError, ScannedPdfError):
        raise
    except Exception as exc:
        logger.warning("Failed to parse uploaded PDF (%s): %s", safe_name, type(exc).__name__)
        raise ResumeParseError("Uploaded file could not be read as a valid PDF document.") from exc
    finally:
        if doc is not None:
            doc.close()

    if len(combined_text) < 30:
        raise ScannedPdfError(
            "This PDF appears to be scanned or image-only with no selectable text. "
            "Please upload a text-based PDF resume or enter your profile details manually."
        )

    parsed = _parse_text_sections(combined_text)
    parsed.resume_filename = safe_name
    parsed.page_count = page_count
    _assist_ambiguous_fields_with_ollama(parsed, settings)
    return parsed
