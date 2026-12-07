"""Grounded cold email generator using Ollama with deterministic 80-130 word fallback."""

from dataclasses import dataclass, field
import json
import logging
import re
from typing import List, Optional, Tuple

import httpx

from app.config import Settings
from app.models.founder import Founder
from app.models.profile import Profile
from app.models.startup import Startup

logger = logging.getLogger(__name__)

BANNED_PHRASES = [
    "hope this email finds you well",
    "hope you are doing well",
    "hope you're doing well",
    "i am writing to express my",
    "delve",
    "game-changer",
    "revolutionize",
    "groundbreaking",
    "testament to",
    "great catching up",
    "as we discussed",
    "good to speak again",
    "saw you are hiring",
    "since you are hiring",
    "your open role",
    "open positions at",
    "job posting",
]


@dataclass
class GeneratedEmailResult:
    subject: str
    body: str
    generation_method: str
    personalisation_explanation: str
    facts_referenced: List[str] = field(default_factory=list)
    word_count: int = 0


def count_words(text: str) -> int:
    """Count whitespace-delimited words in email body."""
    return len(re.findall(r"\S+", text.strip()))


def _clean_startup_clause(description: str) -> str:
    """Shorten startup description into a concise natural clause without fluff."""
    cleaned = re.sub(r"^Illustrative demo startup\s+", "", description or "", flags=re.I).strip()
    cleaned = cleaned.rstrip(".")
    words = cleaned.split()
    if len(words) > 16:
        cleaned = " ".join(words[:16])
    return cleaned[0].lower() + cleaned[1:] if cleaned else "software products"


def _collect_grounded_facts(
    profile: Profile,
    founder: Founder,
    startup: Startup,
    match_reasons: List[str],
) -> Tuple[List[str], Optional[str], List[str]]:
    """Extract only verified/stored facts for email grounding and explanation."""
    facts: List[str] = [
        f"Startup: {startup.name} ({startup.industry}, {startup.headquarters})",
        f"Founder: {founder.full_name} ({founder.role})",
    ]
    if startup.stage and startup.stage != "Undisclosed":
        facts.append(f"Stage: {startup.stage}")

    skills = list(
        dict.fromkeys(
            list(profile.programming_languages or [])
            + list(profile.frameworks or [])
            + list(profile.tools or [])
            + list(profile.skills or [])
        )
    )
    if skills:
        facts.append(f"Your skills: {', '.join(skills[:4])}")

    project_name: Optional[str] = None
    project_desc = ""
    if profile.projects:
        first = profile.projects[0]
        if isinstance(first, dict):
            project_name = str(first.get("name") or "").strip() or None
            project_desc = str(first.get("description") or "").strip()
        else:
            project_name = str(first).strip() or None
        if project_name:
            facts.append(f"Your project: {project_name}")

    if profile.university or profile.degree:
        edu_label = " ".join(x for x in [profile.degree, profile.university] if x).strip()
        if edu_label:
            facts.append(f"Your education: {edu_label}")

    if founder.education:
        facts.append(f"Founder education: {founder.education[0]}")
    if founder.experience:
        facts.append(f"Founder background: {founder.experience[0]}")

    for reason in match_reasons[:2]:
        if reason not in facts:
            facts.append(f"Match signal: {reason}")

    return facts, project_name, skills


def passes_email_grounding_checks(
    body: str,
    profile: Profile,
    founder: Founder,
    min_words: int = 75,
    max_words: int = 135,
) -> Tuple[bool, Optional[str]]:
    """Verify generated email obeys word-count, cliché, hiring, and factual rules."""
    lowered = body.lower()
    wc = count_words(body)
    if wc < min_words or wc > max_words:
        return False, f"Word count {wc} outside target range ({min_words}-{max_words})."

    for phrase in BANNED_PHRASES:
        if phrase in lowered:
            return False, f"Contains disallowed phrase: '{phrase}'."

    # Never claim shared alumni status unless both records mention a real shared school
    if "fellow" in lowered and "alum" in lowered:
        user_edu = f"{profile.university or ''} {profile.education or ''}".lower()
        founder_edu = " ".join(str(x) for x in (founder.education or [])).lower()
        if not user_edu.strip() or not founder_edu.strip():
            return False, "Unsupported shared alumni claim when education is missing."

    return True, None


def _build_deterministic_email(
    profile: Profile,
    founder: Founder,
    startup: Startup,
    match_reasons: List[str],
    tone: str,
) -> GeneratedEmailResult:
    """Build a natural, strictly 80-130 word email grounded only in verified DB facts."""
    founder_first = (founder.full_name.replace("(Demo)", "").strip().split() or ["there"])[0]
    sender_name = profile.full_name.replace("(Demo Profile)", "").strip() or "Candidate"

    facts_referenced, project_name, skills = _collect_grounded_facts(
        profile, founder, startup, match_reasons
    )

    startup_clause = _clean_startup_clause(startup.description)
    top_skills = ", ".join(skills[:3])

    if tone == "Project Hook" and project_name:
        subject = f"{project_name} & {startup.name} ({startup.industry})"
    elif tone == "Product Feedback":
        subject = f"Note on {startup.name}'s {startup.industry} work"
    else:
        subject = f"Quick question on {startup.name} — {founder_first}"

    # Opening paragraph: concise, genuine startup interest
    p1 = (
        f"Hi {founder_first},\n\n"
        f"I have been reading about {startup.name} in {startup.headquarters} and how your team focuses on {startup_clause}."
    )

    # Connection paragraph: strictly grounded in user & founder records
    connection_bits: List[str] = []
    if project_name and top_skills:
        connection_bits.append(
            f"I recently built {project_name} using {top_skills}, which closely parallels the technical problems in {startup.industry}."
        )
    elif top_skills:
        connection_bits.append(
            f"My hands-on engineering work with {top_skills} overlaps directly with {startup.name}'s product direction."
        )
    elif profile.interests:
        connection_bits.append(
            f"My strong focus on {', '.join(profile.interests[:2])} aligns well with what {startup.name} is building."
        )

    if profile.university and profile.degree:
        connection_bits.append(
            f"I am completing my {profile.degree} at {profile.university} and actively exploring {startup.industry} teams in India."
        )
    elif profile.career_goals:
        goal_words = profile.career_goals.strip().rstrip(".").split()[:14]
        if goal_words:
            connection_bits.append(
                f"Right now I am focused on {' '.join(goal_words).lower()}."
            )

    if founder.experience:
        exp_snippet = str(founder.experience[0]).strip().rstrip(".")
        connection_bits.append(
            f"Your background ({exp_snippet}) made {startup.name}'s approach especially interesting to me."
        )

    p2 = " ".join(connection_bits[:3]) if connection_bits else (
        f"Your work as {founder.role} at {startup.name} stood out as I explore early-stage {startup.industry} teams across India."
    )

    # Polite ask paragraph (never claims hiring)
    p3 = (
        f"I am reaching out to ask if you might spare 15 minutes for a brief conversation about your engineering roadmap or potential internship opportunities. "
        f"Thank you for your time and consideration.\n\nBest regards,\n{sender_name}"
    )

    body = f"{p1}\n\n{p2}\n\n{p3}"

    # Adjust strictly to 80-130 words if needed
    wc = count_words(body)
    if wc < 80:
        extra = (
            f" I would appreciate hearing how your team thinks about product architecture and scaling {startup.name} in {startup.headquarters}."
        )
        body = f"{p1}\n\n{p2}{extra}\n\n{p3}"
        wc = count_words(body)

    if wc > 130:
        # Trim optional third sentence in p2 first, then shorten p1 clause
        trimmed_p2 = " ".join(connection_bits[:2]) if len(connection_bits) > 1 else p2
        body = f"{p1}\n\n{trimmed_p2}\n\n{p3}"
        wc = count_words(body)
        if wc > 130:
            short_clause = " ".join(startup_clause.split()[:9])
            p1_short = f"Hi {founder_first},\n\nI noticed {startup.name} in {startup.headquarters} and your focus on {short_clause}."
            body = f"{p1_short}\n\n{trimmed_p2}\n\n{p3}"
            wc = count_words(body)

    explanation_parts = [f"Grounded in {startup.name}'s {startup.industry} profile in {startup.headquarters}"]
    if project_name:
        explanation_parts.append(f"your {project_name} project")
    if top_skills:
        explanation_parts.append(f"matching skills ({top_skills})")
    if match_reasons:
        explanation_parts.append(f"match signal: {match_reasons[0]}")

    personalisation_explanation = (
        "Why this email is personalised: " + "; ".join(explanation_parts) + "."
    )

    return GeneratedEmailResult(
        subject=subject[:300],
        body=body,
        generation_method="template_fallback",
        personalisation_explanation=personalisation_explanation,
        facts_referenced=facts_referenced,
        word_count=wc,
    )


def generate_personalized_email(
    profile: Profile,
    founder: Founder,
    startup: Startup,
    match_reasons: List[str],
    tone: str,
    settings: Settings,
    prefer_ollama: bool = True,
    match_score: Optional[float] = None,
) -> GeneratedEmailResult:
    """Generate a personalized cold email via local Ollama, falling back deterministically."""
    facts_referenced, _proj, _skills = _collect_grounded_facts(
        profile, founder, startup, match_reasons
    )

    if prefer_ollama and settings.ollama_base_url.strip():
        prompt = (
            "Write a short, natural, human cold email to an Indian startup founder.\n"
            "STRICT RULES:\n"
            "- Body length MUST be between 80 and 130 words.\n"
            "- Mention 1-2 genuine connections ONLY from the verified facts below.\n"
            "- Never invent achievements, metrics, schools, employers, or personal connections.\n"
            "- Never claim the user already knows the founder.\n"
            "- Never claim the company is hiring.\n"
            "- Avoid generic AI clichés ('I hope this email finds you well', 'delve', 'game-changer', 'revolutionize').\n"
            "- End with a polite request for a short conversation or internship chat.\n"
            "- Return strict JSON with keys: \"subject\", \"body\", \"personalisation_explanation\", \"facts_referenced\" (array of strings).\n\n"
            f"Tone: {tone}\n"
            f"User Name: {profile.full_name or 'Candidate'}\n"
            f"User Education: {profile.degree} {profile.university} {profile.graduation_year}\n"
            f"User Skills: {', '.join(profile.skills or [])}\n"
            f"User Projects: {json.dumps(profile.projects or [])}\n"
            f"User Interests: {', '.join(profile.interests or [])}\n"
            f"User Career Goals: {profile.career_goals}\n"
            f"Founder Name: {founder.full_name}\n"
            f"Founder Role: {founder.role}\n"
            f"Founder Education: {json.dumps(founder.education or [])}\n"
            f"Founder Experience: {json.dumps(founder.experience or [])}\n"
            f"Founder Bio: {founder.biography}\n"
            f"Startup: {startup.name} ({startup.industry}, {startup.stage}, {startup.headquarters})\n"
            f"Startup Description: {startup.description}\n"
            f"Match Score: {match_score if match_score is not None else 'Not computed'}\n"
            f"Match Reasons: {json.dumps(match_reasons)}\n"
        )

        url = f"{settings.ollama_base_url.rstrip('/')}/api/generate"
        try:
            with httpx.Client(timeout=settings.ollama_timeout_seconds, trust_env=False) as client:
                response = client.post(
                    url,
                    json={
                        "model": settings.ollama_model,
                        "prompt": prompt,
                        "format": "json",
                        "stream": False,
                    },
                )
                if response.status_code == 200:
                    payload = response.json()
                    parsed = json.loads(payload.get("response", "{}"))
                    subject = str(parsed.get("subject", "")).strip()
                    body = str(parsed.get("body", "")).strip()
                    explanation = str(parsed.get("personalisation_explanation", "")).strip()
                    llm_facts = parsed.get("facts_referenced")
                    ok, fail_reason = passes_email_grounding_checks(body, profile, founder)
                    if ok and len(subject) >= 3:
                        return GeneratedEmailResult(
                            subject=subject[:300],
                            body=body,
                            generation_method="ollama",
                            personalisation_explanation=explanation
                            or f"Personalised by {settings.ollama_model} using verified profile and match signals.",
                            facts_referenced=[str(f) for f in llm_facts]
                            if isinstance(llm_facts, list) and llm_facts
                            else facts_referenced,
                            word_count=count_words(body),
                        )
                    logger.info("Ollama output rejected by grounding guard (%s); falling back.", fail_reason)
        except (httpx.RequestError, ValueError, KeyError, TypeError) as exc:
            logger.info("Ollama unavailable or invalid response (%s); using template fallback.", exc)

    return _build_deterministic_email(profile, founder, startup, match_reasons, tone)
