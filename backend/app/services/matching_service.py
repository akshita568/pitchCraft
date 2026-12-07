"""Hybrid structured + semantic founder matching and deterministic ranking engine.

Weights:
- Technical skill overlap:        30%
- Industry & project relevance:   25%
- Education & background:         15%
- Shared interests & experiences: 15%
- Career goals & role fit:        15%
"""

from dataclasses import dataclass
from functools import lru_cache
import logging
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.config import get_settings
from app.models.founder import Founder
from app.models.profile import Profile
from app.models.startup import Startup

logger = logging.getLogger(__name__)

# Normalized institutional tokens that should NEVER by themselves imply shared alma mater
GENERIC_INSTITUTION_WORDS = {
    "university", "institute", "college", "school", "academy", "technology",
    "engineering", "science", "sciences", "management", "india", "indian",
    "national", "public", "private", "degree", "bachelor", "master",
    "b.tech", "b.e", "b.e.", "m.tech", "m.s", "m.s.", "mba", "phd", "ph.d",
    "computer", "electrical", "electronics", "information", "mechanical",
    "illustrative", "of", "and", "in", "for", "the", "at",
}

ACADEMIC_DISCIPLINES = {
    "computer science", "software engineering", "electrical engineering",
    "information technology", "information science", "artificial intelligence",
    "machine learning", "data science", "electronics", "fintech", "management",
}

SOFTWARE_STACK_SKILLS = {
    "python", "typescript", "javascript", "java", "c++", "go", "rust", "sql",
    "fastapi", "django", "flask", "react", "next.js", "node.js", "postgresql",
    "sqlite", "mysql", "mongodb", "redis", "docker", "kubernetes", "aws", "gcp",
    "git", "pymupdf", "tailwind css", "sqlalchemy", "graphql", "kafka",
    "pytorch", "tensorflow", "sentence transformers", "langchain",
}

SOFTWARE_PRODUCT_HINTS = {
    "software", "api", "apis", "platform", "cloud", "ai", "ml", "llm", "llms",
    "saas", "developer", "infrastructure", "data", "automation", "analytics",
    "open-source", "dashboard", "invoicing", "payments", "observability", "security",
}


@dataclass
class MatchComputation:
    overall_score: float
    match_category: str
    skills_score: float
    industry_score: float
    education_score: float
    interests_score: float
    career_fit_score: float
    match_reasons: List[str]
    scoring_method: str


def classify_match_category(overall_score: float) -> str:
    """Classify normalized 0..100 score into Strong, Good, or Moderate."""
    if overall_score >= 70.0:
        return "Strong"
    if overall_score >= 50.0:
        return "Good"
    return "Moderate"


def _format_entity_name(value: str) -> str:
    """Title-case organization/institution names while preserving common academic/industry acronyms."""
    titled = value.title()
    return re.sub(
        r"\b(iit|iiit|nit|bits|iim|iisc|ai|ml)\b",
        lambda m: "IISc" if m.group(1).lower() == "iisc" else m.group(1).upper(),
        titled,
        flags=re.IGNORECASE,
    )


@lru_cache(maxsize=1)
def _load_sentence_transformer(model_name: str):
    """Load and cache SentenceTransformer once; prefers local cache first."""
    try:
        from sentence_transformers import SentenceTransformer

        try:
            return SentenceTransformer(model_name, local_files_only=True)
        except Exception:
            return SentenceTransformer(model_name)
    except Exception as exc:
        logger.warning(
            "SentenceTransformer '%s' unavailable (%s); using deterministic TF-IDF fallback.",
            model_name,
            exc,
        )
        return None


def _flatten_items(items: Any) -> str:
    if not items:
        return ""
    if isinstance(items, str):
        return items
    parts: List[str] = []
    if isinstance(items, list):
        for entry in items:
            if isinstance(entry, dict):
                parts.extend(str(v) for v in entry.values() if v)
            else:
                parts.append(str(entry))
    return " ".join(parts)


def _extract_tokens(text: str) -> Set[str]:
    return {tok.lower() for tok in re.findall(r"[a-zA-Z0-9\+\.#\-]{2,}", text)}


def _extract_institution_names(raw_entries: Sequence[Any]) -> Set[str]:
    """Extract distinct normalized institution identifiers from education entries."""
    names: Set[str] = set()
    for entry in raw_entries:
        if isinstance(entry, dict):
            val = str(entry.get("institution") or entry.get("university") or "").strip()
        else:
            val = str(entry).strip()
        if not val:
            continue
        cleaned = re.sub(r"\(illustrative\)", "", val, flags=re.I).strip()
        for segment in re.split(r"[,|\-]+", cleaned):
            seg = segment.strip().lower()
            if len(seg) >= 3 and any(w not in GENERIC_INSTITUTION_WORDS for w in seg.split()):
                names.add(seg)
    return names


def _extract_employer_names(raw_entries: Sequence[Any]) -> Set[str]:
    """Extract normalized employer names from work experience or internships."""
    employers: Set[str] = set()
    for entry in raw_entries:
        if isinstance(entry, dict):
            company = str(entry.get("company") or "").strip()
        else:
            text = str(entry).strip()
            match = re.search(r"(?:at|@)\s+([A-Za-z0-9\.\-& ]{2,40})", text, re.I)
            company = match.group(1) if match else re.split(r"[\-\u2013:|,]", text, maxsplit=1)[0]
        cleaned = re.sub(r"\(illustrative\)", "", company, flags=re.I).strip().lower()
        if len(cleaned) >= 3 and cleaned not in {"previously", "engineer", "intern", "founder"}:
            employers.add(cleaned)
    return employers


def _calibrate_minilm_cosine(cos: float) -> float:
    """Calibrate MiniLM cosine similarity (typically 0.10..0.65) onto 0..100."""
    scaled = ((cos - 0.10) / 0.55) * 100.0
    return round(max(0.0, min(100.0, scaled)), 2)


def _pairwise_cosine_scores(
    pairs: List[Tuple[str, str]],
    model_name: str,
) -> Tuple[List[float], str]:
    """Compute 0..100 cosine similarity for a list of (text_a, text_b) pairs deterministically."""
    if not pairs:
        return [], "empty"

    model = _load_sentence_transformer(model_name)
    unique_texts = sorted({t for pair in pairs for t in pair if t.strip()})

    if not unique_texts:
        return [0.0 for _ in pairs], "empty_text"

    if model is not None:
        vectors = model.encode(unique_texts, normalize_embeddings=True, show_progress_bar=False)
        vec_map: Dict[str, np.ndarray] = {txt: vectors[idx] for idx, txt in enumerate(unique_texts)}
        scores: List[float] = []
        for a, b in pairs:
            if not a.strip() or not b.strip():
                scores.append(0.0)
                continue
            cos = float(np.dot(vec_map[a], vec_map[b]))
            scores.append(_calibrate_minilm_cosine(cos))
        return scores, "sentence_transformers+hybrid"

    vectorizer = TfidfVectorizer(stop_words="english")
    matrix = vectorizer.fit_transform(unique_texts)
    idx_map = {txt: i for i, txt in enumerate(unique_texts)}
    scores = []
    for a, b in pairs:
        if not a.strip() or not b.strip():
            scores.append(0.0)
            continue
        cos = float(cosine_similarity(matrix[idx_map[a] : idx_map[a] + 1], matrix[idx_map[b] : idx_map[b] + 1])[0][0])
        scores.append(round(max(0.0, min(100.0, cos * 150.0)), 2))
    return scores, "tfidf_fallback+hybrid"


def compute_batch_matches(
    profile: Profile,
    founders_with_startups: List[Tuple[Founder, Startup]],
    embedding_model_name: Optional[str] = None,
) -> List[Tuple[Founder, Startup, MatchComputation]]:
    """Compute deterministic hybrid scores and 2-4 evidence-backed reasons for all founders."""
    if not founders_with_startups:
        return []

    model_name = embedding_model_name or get_settings().embedding_model_name

    user_skills = list(
        dict.fromkeys(
            [str(s).strip() for s in (profile.skills or []) if str(s).strip()]
            + [str(s).strip() for s in (profile.programming_languages or []) if str(s).strip()]
            + [str(s).strip() for s in (profile.frameworks or []) if str(s).strip()]
            + [str(s).strip() for s in (profile.tools or []) if str(s).strip()]
        )
    )
    user_exp_text = " ".join(
        [_flatten_items(profile.experience), _flatten_items(profile.internships)]
    ).strip()
    user_skills_exp_text = " ".join([" ".join(user_skills), user_exp_text]).strip()
    user_projects_text = _flatten_items(profile.projects).strip()
    user_interests = [str(i).strip() for i in (profile.interests or []) if str(i).strip()]
    user_extracurriculars = [str(e).strip() for e in (profile.extracurriculars or []) if str(e).strip()]
    user_interests_goals_text = " ".join(
        [" ".join(user_interests), " ".join(user_extracurriculars), (profile.career_goals or "").strip()]
    ).strip()

    pairs: List[Tuple[str, str]] = []
    for founder, startup in founders_with_startups:
        startup_desc_text = f"{startup.name}. {startup.industry}. {startup.description}".strip()
        founder_bio_text = f"{founder.role}. {founder.biography} {_flatten_items(founder.experience)}".strip()

        pairs.append((user_skills_exp_text, startup_desc_text))
        pairs.append((user_projects_text or user_skills_exp_text, startup_desc_text))
        pairs.append((user_interests_goals_text, founder_bio_text))
        pairs.append((user_interests_goals_text or user_skills_exp_text, startup_desc_text))

    sem_scores, scoring_method = _pairwise_cosine_scores(pairs, model_name)

    user_edu_entries = list(profile.education or [])
    if profile.university or profile.degree:
        user_edu_entries.append({"institution": profile.university, "degree": profile.degree})
    user_institutions = _extract_institution_names(user_edu_entries)
    user_edu_text = f"{profile.university or ''} {profile.degree or ''} {_flatten_items(profile.education)}".lower()
    user_employers = _extract_employer_names(
        list(profile.experience or []) + list(profile.internships or [])
    )
    user_has_software_stack = any(s.lower() in SOFTWARE_STACK_SKILLS for s in user_skills)

    project_names = [
        str(p.get("name")).strip()
        for p in (profile.projects or [])
        if isinstance(p, dict) and str(p.get("name") or "").strip()
    ]

    output: List[Tuple[Founder, Startup, MatchComputation]] = []

    for idx, (founder, startup) in enumerate(founders_with_startups):
        sem_skills_startup = sem_scores[idx * 4]
        sem_projects_startup = sem_scores[idx * 4 + 1]
        sem_interests_bio = sem_scores[idx * 4 + 2]
        sem_goals_startup = sem_scores[idx * 4 + 3]

        target_text = " ".join(
            [
                startup.industry or "",
                startup.description or "",
                founder.biography or "",
                _flatten_items(founder.experience),
            ]
        ).lower()
        target_tokens = _extract_tokens(target_text)

        # 1. Technical Skill Overlap (30%)
        matched_skills = [
            skill
            for skill in user_skills
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(skill.lower())}(?![A-Za-z0-9])", target_text)
        ]
        software_product_hits = len(target_tokens & SOFTWARE_PRODUCT_HINTS)

        if not user_skills_exp_text:
            technical_score = 0.0
        else:
            direct_pts = (len(matched_skills) / max(1, min(len(user_skills), 4))) * 85.0 if user_skills else 0.0
            stack_product_pts = min(60.0, software_product_hits * 18.0) if user_has_software_stack else 0.0
            structured_tech = min(100.0, max(direct_pts, stack_product_pts) + (15.0 if matched_skills else 0.0))
            technical_score = round(min(100.0, 0.55 * structured_tech + 0.45 * sem_skills_startup), 1)

        # 2. Industry & Project Relevance (25%)
        user_proj_interest_text = f"{user_projects_text} {' '.join(user_interests)} {profile.career_goals or ''} {user_exp_text}".lower()
        industry_tokens = _extract_tokens(startup.industry or "") - {"and", "the", "for"}
        desc_tokens = _extract_tokens(startup.description or "") - {"and", "the", "for", "with", "india", "indian"}
        user_proj_tokens = _extract_tokens(user_proj_interest_text) - {"and", "the", "for", "with", "using"}

        industry_name_hits = len(industry_tokens & user_proj_tokens)
        desc_overlap_hits = len(desc_tokens & user_proj_tokens)

        if not (user_projects_text or user_interests or user_exp_text):
            industry_score = 0.0
        else:
            structured_industry = min(100.0, industry_name_hits * 45.0 + desc_overlap_hits * 16.0)
            industry_score = round(min(100.0, 0.55 * structured_industry + 0.45 * sem_projects_startup), 1)

        # 3. Education & Background (15%) — STRICT verification rule
        founder_edu_entries = list(founder.education or [])
        founder_institutions = _extract_institution_names(founder_edu_entries)
        founder_edu_text = _flatten_items(founder_edu_entries).lower()
        founder_employers = _extract_employer_names(list(founder.experience or []))

        shared_institutions = sorted(
            inst
            for inst in user_institutions
            if any(inst in f_inst or f_inst in inst for f_inst in founder_institutions)
        )
        shared_employers = sorted(
            emp
            for emp in user_employers
            if any(emp in f_emp or f_emp in emp for f_emp in founder_employers)
        )
        shared_disciplines = sorted(
            disc for disc in ACADEMIC_DISCIPLINES if disc in user_edu_text and disc in founder_edu_text
        )

        if not (user_edu_entries or user_employers):
            education_score = 0.0
        elif not (founder_edu_entries or founder_employers):
            education_score = 0.0
        else:
            edu_points = 25.0
            if shared_institutions:
                edu_points += 55.0
            if shared_employers:
                edu_points += 45.0
            if shared_disciplines:
                edu_points += 35.0
            education_score = min(100.0, round(edu_points, 1))

        # 4. Shared Interests & Experiences (15%)
        matched_interests = [
            item
            for item in user_interests
            if any(
                tok in target_text
                for tok in _extract_tokens(item)
                if len(tok) > 1 and tok not in {"indian", "startup", "startups", "workflows"}
            )
        ]
        if not user_interests_goals_text:
            interests_score = 0.0
        else:
            structured_interest = min(100.0, (len(matched_interests) / max(1, min(len(user_interests), 2))) * 85.0)
            interests_score = round(min(100.0, 0.55 * structured_interest + 0.45 * sem_interests_bio), 1)

        # 5. Career Goals & Role Fit (15%)
        career_goals_lower = (profile.career_goals or "").lower()
        stage_lower = (startup.stage or "").lower()
        hq_lower = (startup.headquarters or "").lower()
        goal_tokens = _extract_tokens(career_goals_lower)
        stage_match = any(
            kw in career_goals_lower and kw in stage_lower
            for kw in ("seed", "pre-seed", "early", "series a", "series b", "growth")
        )
        city_match = bool(hq_lower and hq_lower in career_goals_lower)
        role_fit_overlap = goal_tokens & _extract_tokens(f"{startup.industry} {startup.description}")

        if not (career_goals_lower or user_skills_exp_text):
            career_fit_score = 0.0
        else:
            structured_career = min(
                100.0,
                (35.0 if stage_match else 0.0)
                + (25.0 if city_match else 0.0)
                + min(55.0, len(role_fit_overlap) * 20.0),
            )
            career_fit_score = round(min(100.0, 0.50 * structured_career + 0.50 * sem_goals_startup), 1)

        overall_score = round(
            0.30 * technical_score
            + 0.25 * industry_score
            + 0.15 * education_score
            + 0.15 * interests_score
            + 0.15 * career_fit_score,
            1,
        )
        overall_score = max(0.0, min(100.0, overall_score))
        match_category = classify_match_category(overall_score)

        # Part 3: 2-4 Evidence-Backed Reasons (strictly grounded)
        reasons: List[str] = []

        if matched_skills:
            reasons.append(
                f"Your {', '.join(matched_skills[:4])} experience is relevant to {startup.name}'s {startup.industry} products."
            )
        elif user_has_software_stack and software_product_hits >= 2:
            reasons.append(
                f"Your {', '.join(user_skills[:3])} background aligns with {startup.name}'s software product engineering focus."
            )

        if matched_interests:
            reasons.append(
                f"Your interest in {', '.join(matched_interests[:2])} overlaps with {startup.name}'s documented {startup.industry} focus."
            )
        elif sem_projects_startup >= 35.0 and project_names:
            reasons.append(
                f"Your {project_names[0]} project demonstrates relevant development skills for {startup.name}."
            )

        if shared_institutions:
            reasons.append(
                f"Both your profile and {founder.full_name}'s public record establish {_format_entity_name(shared_institutions[0])}."
            )
        elif shared_employers:
            reasons.append(
                f"Verified experience records establish shared background at {_format_entity_name(shared_employers[0])}."
            )
        elif shared_disciplines:
            reasons.append(
                f"Both records show academic training in {shared_disciplines[0]}."
            )

        if stage_match or city_match or (len(reasons) < 2 and sem_goals_startup >= 30.0):
            reasons.append(
                f"Your career goals fit {startup.name}'s {startup.stage} {startup.industry} trajectory in {startup.headquarters}."
            )

        if len(reasons) < 2:
            if not user_skills and not user_projects_text and not career_goals_lower:
                reasons.append(
                    f"Profile background is currently sparse; add skills and career goals to sharpen matching with {startup.name}."
                )
            else:
                reasons.append(
                    f"{founder.full_name} leads {startup.name} ({startup.industry}) in {startup.headquarters} with relevant domain overlap."
                )

        if len(reasons) < 2:
            reasons.append(
                f"Evaluated across technical ({technical_score:.0f}%), industry ({industry_score:.0f}%), and career fit ({career_fit_score:.0f}%) dimensions."
            )

        output.append(
            (
                founder,
                startup,
                MatchComputation(
                    overall_score=overall_score,
                    match_category=match_category,
                    skills_score=technical_score,
                    industry_score=industry_score,
                    education_score=education_score,
                    interests_score=interests_score,
                    career_fit_score=career_fit_score,
                    match_reasons=reasons[:4],
                    scoring_method=scoring_method,
                ),
            )
        )

    output.sort(key=lambda item: (-item[2].overall_score, item[0].id))
    return output


def compute_founder_match(
    profile: Profile,
    founder: Founder,
    startup: Startup,
    embedding_model_name: Optional[str] = None,
) -> MatchComputation:
    """Convenience single-founder wrapper using the hybrid batch matcher."""
    _, _, computation = compute_batch_matches(
        profile=profile,
        founders_with_startups=[(founder, startup)],
        embedding_model_name=embedding_model_name,
    )[0]
    return computation
