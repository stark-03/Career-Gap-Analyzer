"""
Career Gap Analyzer — Flask Backend
====================================
Fully runnable server using only pre-installed packages:
  Flask, pypdf, python-docx, scikit-learn, reportlab, numpy

No external DB required — uses in-memory storage.
No spaCy/transformers required — uses regex NER + sklearn TF-IDF similarity.
"""

import os
import re
import io
import json
import uuid
import logging
from datetime import date, datetime
from pathlib import Path
from functools import wraps

from flask import Flask, request, jsonify, send_file, send_from_directory
from pypdf import PdfReader
from docx import Document as DocxDocument
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.colors import HexColor
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, HRFlowable,
)

# ═══════════════════════════════════════════════════════════
# App Setup
# ═══════════════════════════════════════════════════════════

app = Flask(__name__, static_folder="static", static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10MB

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("career-app")

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

# In-memory stores
resume_store: dict = {}
gap_store: dict = {}
skill_store: dict = {}
roadmap_store: dict = {}
chat_store: dict = {}  # session_id -> [messages]


# ═══════════════════════════════════════════════════════════
# Utility: Date Parsing
# ═══════════════════════════════════════════════════════════

MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "september": 9, "oct": 10, "october": 10,
    "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def parse_date(s: str):
    """Parse date strings like 'Jan 2020', '01/2020', '2020-01'."""
    s = s.strip().lower()
    if any(k in s for k in ["present", "current", "now", "ongoing"]):
        return None

    m = re.match(
        r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|"
        r"dec(?:ember)?)\s+(\d{4})", s
    )
    if m:
        return date(int(m.group(2)), MONTH_MAP.get(m.group(1), 1), 1)

    m = re.match(r"(\d{1,2})/(\d{4})", s)
    if m:
        return date(int(m.group(2)), int(m.group(1)), 1)

    m = re.match(r"(\d{4})[-/](\d{1,2})", s)
    if m:
        return date(int(m.group(1)), int(m.group(2)), 1)

    m = re.match(r"^(20[0-2]\d)$", s)
    if m:
        return date(int(m.group(1)), 1, 1)

    return None


def date_to_str(d):
    return d.isoformat() if d else None


# ═══════════════════════════════════════════════════════════
# Resume Parser (regex-based NER — no spaCy needed)
# ═══════════════════════════════════════════════════════════

SKILL_KEYWORDS = [
    "python", "javascript", "typescript", "java", "c++", "c#", "go", "rust",
    "ruby", "php", "swift", "kotlin", "scala", "r", "sql", "html", "css",
    "react", "angular", "vue", "next.js", "node.js", "express", "django",
    "flask", "fastapi", "spring", "laravel", ".net",
    "tensorflow", "pytorch", "scikit-learn", "pandas", "numpy", "spark",
    "hadoop", "kafka", "airflow", "tableau", "power bi",
    "machine learning", "deep learning", "nlp", "computer vision",
    "aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ansible",
    "jenkins", "ci/cd", "github actions",
    "postgresql", "mysql", "mongodb", "redis", "elasticsearch", "dynamodb",
    "git", "agile", "scrum", "jira", "figma", "rest api", "graphql",
    "microservices", "system design", "leadership", "project management",
    "communication", "teamwork", "problem solving",
]


def extract_text_pdf(file_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(file_bytes))
    return "\n".join(p.extract_text() or "" for p in reader.pages)


def extract_text_docx(file_bytes: bytes) -> str:
    doc = DocxDocument(io.BytesIO(file_bytes))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


def extract_email(text):
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    return m.group(0) if m else ""


def extract_phone(text):
    m = re.search(r"(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}", text)
    return m.group(0) if m else ""


def extract_name(text):
    """Heuristic: first non-empty line that doesn't contain @ or too many digits."""
    for line in text.split("\n")[:5]:
        line = line.strip()
        if line and not re.search(r"[@\d{4,}]", line) and len(line) < 60:
            return line
    return ""


def extract_skills(text):
    text_lower = text.lower()
    found = []
    for skill in SKILL_KEYWORDS:
        pattern = r"\b" + re.escape(skill) + r"\b"
        if re.search(pattern, text_lower):
            found.append(skill.title() if len(skill) > 3 else skill.upper())
    return sorted(set(found))


def get_section(text, start_kws, end_kws):
    """Extract a section between header keywords."""
    tl = text.lower()
    start = -1
    for kw in start_kws:
        idx = tl.find(kw)
        if idx != -1:
            nl = text.find("\n", idx)
            start = nl + 1 if nl != -1 else idx + len(kw)
            break
    if start == -1:
        return None
    end = len(text)
    for kw in end_kws:
        idx = tl.find(kw, start + 10)
        if idx != -1 and idx < end:
            end = idx
    sec = text[start:end].strip()
    return sec or None


def extract_date_range(text):
    """Find 'date - date' pattern in text."""
    pattern = (
        r"("
        r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
        r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
        r"Dec(?:ember)?)\s+\d{4}|\d{1,2}/\d{4}|\d{4}[-/]\d{1,2}|\d{4}"
        r")\s*[-–—to]+\s*("
        r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
        r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
        r"Dec(?:ember)?)\s+\d{4}|\d{1,2}/\d{4}|\d{4}[-/]\d{1,2}|\d{4}"
        r"|[Pp]resent|[Cc]urrent|[Nn]ow"
        r")"
    )
    m = re.search(pattern, text, re.IGNORECASE)
    if m:
        return parse_date(m.group(1)), parse_date(m.group(2))
    return None, None


def extract_job_title(block):
    title_re = (
        r"(?:^|\n)\s*(.+?(?:Engineer|Developer|Manager|Director|Analyst|Designer"
        r"|Architect|Lead|Consultant|Specialist|Coordinator|Associate"
        r"|Vice President|VP|CTO|CEO|Intern|Fellow).+?)(?:\n|$)"
    )
    m = re.search(title_re, block, re.IGNORECASE)
    if m and len(m.group(1).strip()) < 80:
        return m.group(1).strip()
    first = block.strip().split("\n")[0].strip()
    if len(first) < 80 and not re.search(r"\d{4}", first):
        return first
    return ""


def extract_company(block):
    """Heuristic: look for Inc, LLC, Corp, Ltd, Co., or capitalized multi-word names."""
    patterns = [
        r"(?:at|@)\s+([A-Z][\w\s&]+?)(?:\n|,|\||–|-)",
        r"([A-Z][\w\s&]*(?:Inc|LLC|Corp|Ltd|Co|Company|Technologies|Systems|Solutions)\.?)",
    ]
    for p in patterns:
        m = re.search(p, block)
        if m:
            return m.group(1).strip()
    return ""


def parse_resume(file_bytes, filename):
    """Full resume parsing pipeline."""
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        raw = extract_text_pdf(file_bytes)
    elif ext == ".docx":
        raw = extract_text_docx(file_bytes)
    else:
        raise ValueError(f"Unsupported: {ext}")

    if not raw.strip():
        raise ValueError("No text extracted from file")

    # Extract work experience
    exp_section = get_section(
        raw,
        ["experience", "employment", "work history", "professional experience"],
        ["education", "skills", "certifications", "projects", "awards"],
    ) or raw

    blocks = re.split(r"\n\s*\n", exp_section)
    work_exp = []
    for block in blocks:
        if len(block.strip()) < 20:
            continue
        title = extract_job_title(block)
        company = extract_company(block)
        start_d, end_d = extract_date_range(block)
        if title or company:
            is_current = end_d is None and any(k in block.lower() for k in ["present", "current", "now"])
            work_exp.append({
                "id": str(uuid.uuid4())[:8],
                "company": company or "Unknown Company",
                "title": title or "Unknown Role",
                "start_date": date_to_str(start_d),
                "end_date": date_to_str(end_d),
                "description": block.strip()[:300],
                "skills": extract_skills(block)[:8],
                "is_current": is_current,
            })

    work_exp.sort(key=lambda x: x["start_date"] or "0000")

    # Extract education
    edu_section = get_section(raw, ["education", "academic"], ["experience", "skills", "projects"])
    education = []
    if edu_section:
        for block in re.split(r"\n\s*\n", edu_section):
            if len(block.strip()) < 10:
                continue
            degree_re = r"((?:Bachelor|Master|Doctor|Ph\.?D|MBA|B\.?S\.?|M\.?S\.?|B\.?A\.?|M\.?A\.?|B\.?E\.?|M\.?E\.?)[^,\n]*)"
            dm = re.search(degree_re, block, re.IGNORECASE)
            start_d, end_d = extract_date_range(block)
            if dm:
                education.append({
                    "institution": extract_company(block) or "Institution",
                    "degree": dm.group(1).strip(),
                    "field_of_study": "",
                    "start_date": date_to_str(start_d),
                    "end_date": date_to_str(end_d),
                })

    resume_id = str(uuid.uuid4())
    result = {
        "id": resume_id,
        "raw_text": raw,
        "name": extract_name(raw),
        "email": extract_email(raw),
        "phone": extract_phone(raw),
        "summary": "",
        "work_experience": work_exp,
        "education": education,
        "skills": extract_skills(raw),
        "certifications": [],
        "parsed_at": datetime.utcnow().isoformat(),
    }
    return result


# ═══════════════════════════════════════════════════════════
# Gap Detection Engine
# ═══════════════════════════════════════════════════════════

GAP_KEYWORDS = {
    "Education": ["university", "college", "degree", "master", "phd", "bootcamp",
                  "certification", "course", "study", "school", "training"],
    "Health": ["health", "medical", "surgery", "recovery", "treatment", "leave", "sabbatical"],
    "Relocation": ["relocation", "moved", "relocated", "visa", "country", "abroad"],
    "Personal": ["family", "parental", "maternity", "paternity", "childcare",
                 "personal", "travel", "volunteer", "gap year"],
}

RECOMMENDATIONS = {
    "Education": "This educational gap strengthens your profile. Highlight specific skills or certifications gained.",
    "Health": "Health gaps are common and protected. Note you took time for personal health. Focus on skills maintained.",
    "Relocation": "Frame as expanding your network and perspective. Highlight cross-cultural experience.",
    "Personal": "Show life experience — mention transferable skills like project management or budgeting.",
    "Unemployment": "Address proactively: mention freelance, open-source, courses, or volunteer work during this period.",
    "Unknown": "Consider adding context for this gap. Brief explanations help hiring managers.",
}


def classify_gap(context_text):
    """Keyword-based gap classification."""
    tl = context_text.lower()
    scores = {}
    for gtype, keywords in GAP_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in tl)
        if score > 0:
            scores[gtype] = score
    if scores:
        best = max(scores, key=scores.get)
        conf = min(scores[best] / 5.0, 0.95)
        return best, round(conf, 2)
    return "Unemployment", 0.35


def analyze_gaps(resume):
    """Detect gaps >3 months between jobs."""
    exps = sorted(
        [e for e in resume["work_experience"] if e["start_date"]],
        key=lambda x: x["start_date"],
    )
    gaps = []
    for i in range(len(exps) - 1):
        curr = exps[i]
        nxt = exps[i + 1]
        if not curr["end_date"] or not nxt["start_date"]:
            continue
        end_d = date.fromisoformat(curr["end_date"])
        start_d = date.fromisoformat(nxt["start_date"])
        gap_months = (start_d - end_d).days / 30.44
        if gap_months < 3:
            continue

        context = f"Left {curr['title']} at {curr['company']}. {curr['description']} Next: {nxt['title']} at {nxt['company']}. {nxt['description']}"
        gtype, conf = classify_gap(context)

        gaps.append({
            "id": str(uuid.uuid4())[:8],
            "start_date": curr["end_date"],
            "end_date": nxt["start_date"],
            "duration_months": round(gap_months, 1),
            "gap_type": gtype,
            "confidence": conf,
            "context_before": f"{curr['title']} at {curr['company']}",
            "context_after": f"{nxt['title']} at {nxt['company']}",
            "recommendation": RECOMMENDATIONS.get(gtype, RECOMMENDATIONS["Unknown"]),
        })

    # Compute metrics
    dates_all = []
    for e in exps:
        if e["start_date"]:
            dates_all.append(date.fromisoformat(e["start_date"]))
        if e["end_date"]:
            dates_all.append(date.fromisoformat(e["end_date"]))

    total_career = (max(dates_all) - min(dates_all)).days / 30.44 if len(dates_all) >= 2 else 0
    total_gap = sum(g["duration_months"] for g in gaps)
    gap_ratio = (total_gap / total_career * 100) if total_career > 0 else 0

    # Risk score
    risk = 0
    risk += min(gap_ratio * 2, 30)
    risk += min(len(gaps) * 5, 20)
    type_w = {"Unemployment": 6, "Unknown": 5, "Personal": 3, "Health": 2, "Relocation": 2, "Education": 1}
    for g in gaps:
        risk += type_w.get(g["gap_type"], 3)
    today = date.today()
    for g in gaps:
        months_ago = (today - date.fromisoformat(g["end_date"])).days / 30.44
        if months_ago < 12:
            risk += 10
        elif months_ago < 24:
            risk += 5
    risk = min(risk, 100)

    return {
        "resume_id": resume["id"],
        "gaps": gaps,
        "total_career_months": round(total_career, 1),
        "total_gap_months": round(total_gap, 1),
        "gap_ratio": round(gap_ratio, 1),
        "risk_score": round(risk, 1),
    }


# ═══════════════════════════════════════════════════════════
# Skill Gap Analyzer (TF-IDF cosine similarity)
# ═══════════════════════════════════════════════════════════

JOB_MARKET = {
    "Software Engineer": {
        "required": ["Python", "JavaScript", "SQL", "Git", "REST API", "Data Structures", "Algorithms", "System Design", "CI/CD", "Docker", "Unit Testing"],
        "preferred": ["TypeScript", "React", "Node.js", "AWS", "Kubernetes", "Microservices", "GraphQL", "Redis", "PostgreSQL"],
    },
    "Data Scientist": {
        "required": ["Python", "SQL", "Machine Learning", "Statistics", "Pandas", "NumPy", "Scikit-learn", "Data Visualization", "Feature Engineering"],
        "preferred": ["TensorFlow", "PyTorch", "Deep Learning", "NLP", "Computer Vision", "Spark", "R", "Tableau", "Power BI"],
    },
    "Product Manager": {
        "required": ["Product Strategy", "User Research", "Agile", "Roadmap Planning", "Stakeholder Management", "Data Analysis", "A/B Testing"],
        "preferred": ["SQL", "Jira", "Figma", "Analytics Tools", "Python", "Market Research"],
    },
    "DevOps Engineer": {
        "required": ["Linux", "Docker", "Kubernetes", "CI/CD", "AWS", "Terraform", "Python", "Bash", "Monitoring", "Networking"],
        "preferred": ["Azure", "GCP", "Ansible", "Jenkins", "Prometheus", "Grafana", "Helm"],
    },
    "Frontend Developer": {
        "required": ["JavaScript", "TypeScript", "React", "HTML", "CSS", "Responsive Design", "Git", "REST API", "Testing"],
        "preferred": ["Next.js", "Vue", "Tailwind CSS", "GraphQL", "Webpack", "Performance Optimization", "Accessibility"],
    },
    "Full Stack Developer": {
        "required": ["JavaScript", "TypeScript", "React", "Node.js", "SQL", "REST API", "Git", "HTML", "CSS", "Database Design"],
        "preferred": ["Next.js", "Python", "Docker", "AWS", "GraphQL", "Redis", "MongoDB", "PostgreSQL", "CI/CD"],
    },
    "Machine Learning Engineer": {
        "required": ["Python", "Machine Learning", "Deep Learning", "TensorFlow", "PyTorch", "MLOps", "Docker", "SQL", "Feature Engineering"],
        "preferred": ["Kubernetes", "Spark", "AWS SageMaker", "Model Serving", "ONNX", "Computer Vision", "NLP"],
    },
}

LEARNING_RESOURCES = {
    "Python": [{"title": "Python for Everybody", "url": "https://www.coursera.org/specializations/python", "platform": "Coursera"}],
    "JavaScript": [{"title": "The Odin Project", "url": "https://www.theodinproject.com/paths/full-stack-javascript", "platform": "GitHub"}],
    "React": [{"title": "React Official Tutorial", "url": "https://react.dev/learn", "platform": "React.dev"}],
    "Machine Learning": [{"title": "ML by Andrew Ng", "url": "https://www.coursera.org/learn/machine-learning", "platform": "Coursera"}],
    "Docker": [{"title": "Docker Getting Started", "url": "https://docs.docker.com/get-started/", "platform": "Docker"}],
    "SQL": [{"title": "SQLBolt Tutorial", "url": "https://sqlbolt.com/", "platform": "SQLBolt"}],
    "AWS": [{"title": "AWS Cloud Practitioner", "url": "https://www.coursera.org/learn/aws-cloud-practitioner-essentials", "platform": "Coursera"}],
    "Kubernetes": [{"title": "K8s The Hard Way", "url": "https://github.com/kelseyhightower/kubernetes-the-hard-way", "platform": "GitHub"}],
    "System Design": [{"title": "System Design Primer", "url": "https://github.com/donnemartin/system-design-primer", "platform": "GitHub"}],
    "TypeScript": [{"title": "TS Handbook", "url": "https://www.typescriptlang.org/docs/handbook/", "platform": "TypeScript"}],
    "GraphQL": [{"title": "How to GraphQL", "url": "https://www.howtographql.com/", "platform": "HowToGraphQL"}],
}

# Pre-fit a TF-IDF vectorizer on all skill names for semantic matching
_all_skills = list({s for role in JOB_MARKET.values() for s in role["required"] + role["preferred"]} | set(SKILL_KEYWORDS))
_vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
_skill_matrix = _vectorizer.fit_transform([s.lower() for s in _all_skills])


def skill_similarity(user_skill, market_skill):
    """Compute similarity between two skill strings using TF-IDF char n-grams."""
    if user_skill.lower() == market_skill.lower():
        return 1.0
    # Check substring containment
    if user_skill.lower() in market_skill.lower() or market_skill.lower() in user_skill.lower():
        return 0.85
    try:
        vecs = _vectorizer.transform([user_skill.lower(), market_skill.lower()])
        sim = cosine_similarity(vecs[0:1], vecs[1:2])[0][0]
        return float(round(sim, 3))
    except Exception:
        return 0.0


def analyze_skills(resume, target_role):
    """Compare user skills vs target role requirements."""
    role_data = JOB_MARKET.get(target_role)
    if not role_data:
        # Fuzzy match role name
        for rname in JOB_MARKET:
            if target_role.lower() in rname.lower() or rname.lower() in target_role.lower():
                role_data = JOB_MARKET[rname]
                target_role = rname
                break
    if not role_data:
        role_data = {"required": [], "preferred": []}

    all_required = role_data["required"] + role_data["preferred"]
    user_skills = resume["skills"]

    matched = []
    missing = []
    THRESHOLD = 0.55

    for req in all_required:
        best_score = 0
        best_user = ""
        for us in user_skills:
            sim = skill_similarity(us, req)
            if sim > best_score:
                best_score = sim
                best_user = us
        if best_score >= THRESHOLD:
            matched.append({
                "user_skill": best_user,
                "market_skill": req,
                "similarity_score": round(best_score, 3),
                "is_match": True,
            })
        else:
            importance = 0.9 if req in role_data["required"] else 0.6
            resources = LEARNING_RESOURCES.get(req, [
                {"title": f"Learn {req}", "url": f"https://www.coursera.org/search?query={req.replace(' ', '+')}", "platform": "Coursera"},
                {"title": f"{req} Tutorial", "url": f"https://www.youtube.com/results?search_query={req.replace(' ', '+')}+tutorial", "platform": "YouTube"},
            ])
            missing.append({
                "skill": req,
                "importance": importance,
                "category": categorize_skill(req),
                "difficulty": "Advanced" if importance > 0.8 else "Intermediate",
                "learning_resources": resources,
            })

    missing.sort(key=lambda x: x["importance"], reverse=True)
    total = len(all_required)
    match_pct = (len(matched) / total * 100) if total > 0 else 0

    return {
        "resume_id": resume["id"],
        "target_role": target_role,
        "matched_skills": matched,
        "missing_skills": missing,
        "match_percentage": round(match_pct, 1),
        "top_strengths": [m["user_skill"] for m in sorted(matched, key=lambda x: x["similarity_score"], reverse=True)[:5]],
        "critical_gaps": [s["skill"] for s in missing if s["importance"] >= 0.8][:5],
    }


def categorize_skill(skill):
    cats = {
        "Programming": ["python", "javascript", "java", "c++", "typescript", "go", "rust", "ruby", "php", "sql", "r"],
        "Frameworks": ["react", "angular", "vue", "django", "flask", "node.js", "next.js", "spring", "express"],
        "Data & ML": ["machine learning", "deep learning", "tensorflow", "pytorch", "pandas", "numpy", "nlp", "scikit-learn"],
        "Cloud & DevOps": ["aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ci/cd", "jenkins"],
        "Databases": ["postgresql", "mysql", "mongodb", "redis", "elasticsearch"],
    }
    sl = skill.lower()
    for cat, kws in cats.items():
        if sl in kws:
            return cat
    return "Other"


# ═══════════════════════════════════════════════════════════
# Chatbot (mock — works without OpenAI key)
# ═══════════════════════════════════════════════════════════

def get_mentor_response(message, resume, gap_result):
    """Generate a context-aware mentor response (rule-based for offline use)."""
    ml = message.lower()
    name = resume.get("name", "there")
    skills = ", ".join(resume.get("skills", [])[:6])
    n_gaps = len(gap_result.get("gaps", [])) if gap_result else 0

    if any(k in ml for k in ["gap", "break", "unemploy"]):
        if n_gaps > 0:
            g = gap_result["gaps"][0]
            return (
                f"I see you have a {g['duration_months']:.0f}-month gap classified as '{g['gap_type']}'. "
                f"Here's my advice:\n\n"
                f"**1. Frame it positively** — Focus on what you learned or accomplished.\n"
                f"**2. Be honest but brief** — One sentence is usually enough.\n"
                f"**3. Show growth** — Mention any courses, certifications, or freelance work.\n\n"
                f"For your specific gap after {g['context_before']}:\n"
                f"_{g['recommendation']}_\n\n"
                f"Would you like me to help craft a specific interview response?"
            )
        return "Based on your resume, I don't see any significant career gaps. That's great! Would you like to work on something else?"

    if any(k in ml for k in ["interview", "prepare", "question"]):
        return (
            f"Let's prepare for interviews, {name}! Based on your skills ({skills}), here are key questions:\n\n"
            f"**1. 'Tell me about yourself'** — Lead with your most recent impact.\n"
            f"**2. 'Why are you looking to move?'** — Be positive about growth.\n"
            f"**3. Technical deep-dive** — Expect questions on your listed skills.\n"
            f"**4. System design** — For senior roles, prepare architecture discussions.\n\n"
            f"Want me to do a mock interview? Just tell me the target role!"
        )

    if any(k in ml for k in ["skill", "learn", "improve", "missing"]):
        return (
            f"Your current skills are solid: {skills}. "
            f"To level up, check the **Skills** tab for a detailed gap analysis against your target role. "
            f"The **Roadmap** tab has a month-by-month learning plan with free resources.\n\n"
            f"Some quick wins: focus on the skills marked as 'critical gaps' first — they'll have the biggest impact on your job search."
        )

    if any(k in ml for k in ["resume", "cv", "improve", "feedback"]):
        return (
            f"Looking at your resume, {name}, here's my feedback:\n\n"
            f"**Strengths:**\n"
            f"- Clear progression through {len(resume.get('work_experience', []))} roles\n"
            f"- Strong technical skill set ({len(resume.get('skills', []))} skills detected)\n\n"
            f"**Suggestions:**\n"
            f"- Quantify achievements (e.g., 'reduced load time by 40%')\n"
            f"- Add a strong summary statement at the top\n"
            f"- For each role, use the STAR format: Situation, Task, Action, Result\n\n"
            f"Want me to help rewrite any specific section?"
        )

    return (
        f"Hi {name}! I'm your AI career mentor. Based on your resume, I can help with:\n\n"
        f"• **Resume feedback** — Specific improvements for your experience\n"
        f"• **Gap explanations** — Crafting compelling narratives\n"
        f"• **Interview prep** — Practice common questions\n"
        f"• **Skill roadmap** — Planning your next career steps\n\n"
        f"What would you like to work on?"
    )


# ═══════════════════════════════════════════════════════════
# Roadmap Generator
# ═══════════════════════════════════════════════════════════

PLAN_TEMPLATE = {
    "3_months": [
        {"month": 1, "focus": "Foundation", "desc": "Build core fundamentals"},
        {"month": 2, "focus": "Application", "desc": "Hands-on projects and practice"},
        {"month": 3, "focus": "Portfolio", "desc": "Build portfolio and start applying"},
    ],
    "6_months": [
        {"month": 1, "focus": "Assessment", "desc": "Evaluate current skills, set goals"},
        {"month": 2, "focus": "Core Skills", "desc": "Learn fundamental missing skills"},
        {"month": 3, "focus": "Advanced Skills", "desc": "Dive deeper into key areas"},
        {"month": 4, "focus": "Projects", "desc": "Build real-world projects"},
        {"month": 5, "focus": "Networking", "desc": "Build connections, attend events"},
        {"month": 6, "focus": "Job Search", "desc": "Polish resume, apply, interview"},
    ],
    "12_months": [
        {"month": i + 1, "focus": f, "desc": d}
        for i, (f, d) in enumerate([
            ("Self-Assessment", "Map skills to target"), ("Fundamentals I", "Core learning"),
            ("Fundamentals II", "Continue core"), ("Intermediate", "Level up"),
            ("Specialization", "Deep dive"), ("Project Sprint I", "First major project"),
            ("Open Source", "Contribute"), ("Project Sprint II", "Second project"),
            ("Certifications", "Earn certs"), ("Portfolio", "Build portfolio"),
            ("Networking", "Industry events"), ("Launch", "Job search"),
        ])
    ],
}


def generate_roadmap(resume_id, target_role, duration, missing_skills):
    template = PLAN_TEMPLATE.get(duration, PLAN_TEMPLATE["6_months"])
    skills_per_month = max(1, len(missing_skills) // len(template))

    milestones = []
    for i, t in enumerate(template):
        start = i * skills_per_month
        end = start + skills_per_month
        month_skills = missing_skills[start:end] if i < len(template) - 1 else missing_skills[start:]
        skill_names = [s["skill"] if isinstance(s, dict) else s for s in month_skills]

        resources = []
        for sn in skill_names[:3]:
            resources.extend(LEARNING_RESOURCES.get(sn, [
                {"title": f"Learn {sn}", "url": f"https://www.coursera.org/search?query={sn.replace(' ', '+')}", "platform": "Coursera"},
                {"title": f"{sn} Tutorial", "url": f"https://www.youtube.com/results?search_query={sn.replace(' ', '+')}+tutorial", "platform": "YouTube"},
            ]))

        milestones.append({
            "month": t["month"],
            "title": f"{t['focus']}: {t['desc']}",
            "skills_to_learn": skill_names,
            "resources": resources,
            "projects": [f"Build a project using {skill_names[0]}"] if skill_names else [],
            "expected_outcome": f"Proficiency in {', '.join(skill_names[:3]) or 'core concepts'}",
        })

    dur_months = {"3_months": 3, "6_months": 6, "12_months": 12}.get(duration, 6)
    return {
        "id": str(uuid.uuid4()),
        "resume_id": resume_id,
        "target_role": target_role,
        "duration": duration,
        "milestones": milestones,
        "summary": f"{dur_months}-month roadmap to {target_role}: {len(missing_skills)} skills across {len(milestones)} phases.",
        "generated_at": datetime.utcnow().isoformat(),
    }


def export_roadmap_pdf(roadmap):
    """Generate PDF from roadmap data."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, rightMargin=60, leftMargin=60, topMargin=60, bottomMargin=60)
    styles = getSampleStyleSheet()

    title_s = ParagraphStyle("T", parent=styles["Title"], fontSize=24, textColor=HexColor("#1a1a2e"), spaceAfter=6, alignment=TA_CENTER)
    sub_s = ParagraphStyle("S", parent=styles["Normal"], fontSize=12, textColor=HexColor("#666"), alignment=TA_CENTER, spaceAfter=20)
    h_s = ParagraphStyle("H", parent=styles["Heading2"], fontSize=14, textColor=HexColor("#16213e"), spaceBefore=16, spaceAfter=8)
    b_s = ParagraphStyle("B", parent=styles["Normal"], fontSize=10, leading=14, spaceAfter=6)
    r_s = ParagraphStyle("R", parent=styles["Normal"], fontSize=9, textColor=HexColor("#0066cc"), leftIndent=20, spaceAfter=3)

    story = []
    story.append(Paragraph("Career Development Roadmap", title_s))
    story.append(Paragraph(f"Target: {roadmap['target_role']} | Generated: {datetime.utcnow().strftime('%B %d, %Y')}", sub_s))
    story.append(HRFlowable(width="100%", thickness=2, color=HexColor("#1a1a2e"), spaceAfter=20))

    if roadmap.get("summary"):
        story.append(Paragraph(roadmap["summary"], b_s))
        story.append(Spacer(1, 12))

    for ms in roadmap["milestones"]:
        story.append(Paragraph(f"Month {ms['month']}: {ms['title']}", h_s))
        if ms["skills_to_learn"]:
            story.append(Paragraph(f"<b>Skills:</b> {', '.join(ms['skills_to_learn'])}", b_s))
        if ms.get("expected_outcome"):
            story.append(Paragraph(f"<b>Outcome:</b> {ms['expected_outcome']}", b_s))
        for proj in ms.get("projects", []):
            if proj:
                story.append(Paragraph(f"<b>Project:</b> {proj}", b_s))
        for res in ms.get("resources", [])[:3]:
            story.append(Paragraph(f'<link href="{res["url"]}">{res["title"]}</link> ({res["platform"]})', r_s))
        story.append(Spacer(1, 8))
        story.append(HRFlowable(width="80%", thickness=0.5, color=HexColor("#ccc"), spaceAfter=8))

    story.append(Spacer(1, 30))
    story.append(Paragraph("Generated by AI Career Gap Analyzer", ParagraphStyle("F", parent=styles["Normal"], fontSize=8, textColor=HexColor("#999"), alignment=TA_CENTER)))
    doc.build(story)
    return buf.getvalue()


# ═══════════════════════════════════════════════════════════
# API Routes
# ═══════════════════════════════════════════════════════════

@app.route("/")
def serve_index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/health")
def health():
    return jsonify({"status": "healthy", "version": "1.0.0"})


@app.route("/api/resume/upload", methods=["POST"])
def upload_resume():
    if "file" not in request.files:
        return jsonify({"detail": "No file provided"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"detail": "No filename"}), 400
    ext = Path(f.filename).suffix.lower()
    if ext not in [".pdf", ".docx"]:
        return jsonify({"detail": f"Unsupported format: {ext}. Use PDF or DOCX."}), 400

    try:
        data = f.read()
        parsed = parse_resume(data, f.filename)
        resume_store[parsed["id"]] = parsed
        log.info(f"Parsed resume: {parsed['name']} ({len(parsed['skills'])} skills, {len(parsed['work_experience'])} jobs)")
        return jsonify({"resume_id": parsed["id"], "parsed_resume": parsed, "message": "Resume parsed successfully"})
    except Exception as e:
        log.error(f"Parse error: {e}")
        return jsonify({"detail": str(e)}), 400


@app.route("/api/resume/<resume_id>")
def get_resume(resume_id):
    r = resume_store.get(resume_id)
    if not r:
        return jsonify({"detail": "Resume not found"}), 404
    return jsonify(r)


@app.route("/api/gaps/analyze", methods=["POST"])
def gaps_analyze():
    body = request.get_json()
    rid = body.get("resume_id")
    resume = resume_store.get(rid)
    if not resume:
        return jsonify({"detail": "Resume not found"}), 404
    result = analyze_gaps(resume)
    gap_store[rid] = result
    log.info(f"Gap analysis: {len(result['gaps'])} gaps, risk={result['risk_score']}")
    return jsonify(result)


@app.route("/api/skills/analyze", methods=["POST"])
def skills_analyze():
    body = request.get_json()
    rid = body.get("resume_id")
    target = body.get("target_role", "Software Engineer")
    resume = resume_store.get(rid)
    if not resume:
        return jsonify({"detail": "Resume not found"}), 404
    result = analyze_skills(resume, target)
    skill_store[rid] = result
    log.info(f"Skill analysis: {result['match_percentage']}% match for '{target}'")
    return jsonify(result)


@app.route("/api/skills/roles")
def roles():
    return jsonify({"roles": list(JOB_MARKET.keys())})


@app.route("/api/chat", methods=["POST"])
def chat():
    body = request.get_json()
    rid = body.get("resume_id")
    msg = body.get("message", "")
    session_id = body.get("session_id") or str(uuid.uuid4())

    resume = resume_store.get(rid)
    if not resume:
        return jsonify({"detail": "Resume not found"}), 404

    # Store history
    if session_id not in chat_store:
        chat_store[session_id] = []
    chat_store[session_id].append({"role": "user", "content": msg})

    gap_result = gap_store.get(rid)
    response = get_mentor_response(msg, resume, gap_result)
    chat_store[session_id].append({"role": "assistant", "content": response})

    return jsonify({"session_id": session_id, "response": response, "timestamp": datetime.utcnow().isoformat()})


@app.route("/api/roadmap/generate", methods=["POST"])
def roadmap_gen():
    body = request.get_json()
    rid = body.get("resume_id")
    target = body.get("target_role", "Software Engineer")
    duration = body.get("duration", "6_months")

    resume = resume_store.get(rid)
    if not resume:
        return jsonify({"detail": "Resume not found"}), 404

    # Use missing skills from previous analysis or from request
    skill_result = skill_store.get(rid)
    missing = skill_result["missing_skills"] if skill_result else [{"skill": s} for s in body.get("missing_skills", [])]

    result = generate_roadmap(rid, target, duration, missing)
    roadmap_store[rid] = result
    log.info(f"Roadmap: {len(result['milestones'])} milestones for '{target}'")
    return jsonify(result)


@app.route("/api/roadmap/export/<resume_id>")
def roadmap_export(resume_id):
    rm = roadmap_store.get(resume_id)
    if not rm:
        return jsonify({"detail": "Roadmap not found. Generate one first."}), 404
    pdf_bytes = export_roadmap_pdf(rm)
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"career_roadmap_{resume_id[:8]}.pdf",
    )


@app.route("/api/dashboard/<resume_id>")
def dashboard(resume_id):
    resume = resume_store.get(resume_id)
    if not resume:
        return jsonify({"detail": "Resume not found"}), 404

    gap_result = gap_store.get(resume_id)
    skill_result = skill_store.get(resume_id)
    rm = roadmap_store.get(resume_id)

    timeline = []
    for e in resume["work_experience"]:
        timeline.append({"label": f"{e['title']} @ {e['company']}", "start": e["start_date"], "end": e["end_date"], "type": "employment"})
    if gap_result:
        for g in gap_result["gaps"]:
            timeline.append({"label": f"Gap ({g['gap_type']})", "start": g["start_date"], "end": g["end_date"], "type": "gap", "duration_months": g["duration_months"]})

    heatmap = []
    if skill_result:
        for m in skill_result["matched_skills"]:
            heatmap.append({"skill": m["market_skill"], "score": m["similarity_score"], "status": "matched"})
        for m in skill_result["missing_skills"]:
            heatmap.append({"skill": m["skill"], "score": 0, "status": "missing", "importance": m["importance"]})

    return jsonify({
        "resume": resume, "gap_analysis": gap_result, "skill_analysis": skill_result,
        "roadmap": rm, "timeline_data": timeline, "skill_heatmap_data": heatmap,
    })


# ═══════════════════════════════════════════════════════════
# Run
# ═══════════════════════════════════════════════════════════

if __name__ == "__main__":
    log.info("Starting Career Gap Analyzer on http://localhost:8000")
    app.run(host="0.0.0.0", port=8000, debug=False)
