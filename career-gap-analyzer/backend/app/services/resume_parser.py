"""
Resume Parser Service
=====================
Extracts structured data from PDF/DOCX resumes using:
- PyPDF2 for PDF text extraction
- python-docx for DOCX parsing
- spaCy NER for entity recognition (names, orgs, dates)
- Regex patterns for dates, emails, phone numbers, skills
"""

import re
import io
import logging
from datetime import date, datetime
from typing import Optional
from pathlib import Path

import spacy
from PyPDF2 import PdfReader
from docx import Document

from app.models.schemas import (
    ParsedResume, WorkExperience, Education
)
from app.core.config import settings

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════
# Date Parsing Utilities
# ═══════════════════════════════════════════════════════════

# Common date patterns found in resumes
DATE_PATTERNS = [
    # "January 2020", "Jan 2020"
    r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?'
    r'|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?'
    r'|Dec(?:ember)?)\s+\d{4}',
    # "01/2020", "1/2020"
    r'\d{1,2}/\d{4}',
    # "2020-01", "2020/01"
    r'\d{4}[-/]\d{1,2}',
    # Standalone year (used carefully)
    r'\b20[0-2]\d\b',
]

MONTH_MAP = {
    'jan': 1, 'january': 1, 'feb': 2, 'february': 2,
    'mar': 3, 'march': 3, 'apr': 4, 'april': 4,
    'may': 5, 'jun': 6, 'june': 6, 'jul': 7, 'july': 7,
    'aug': 8, 'august': 8, 'sep': 9, 'september': 9,
    'oct': 10, 'october': 10, 'nov': 11, 'november': 11,
    'dec': 12, 'december': 12,
}

# Curated skill keywords (extensible)
SKILL_KEYWORDS = {
    # Programming Languages
    "python", "javascript", "typescript", "java", "c++", "c#", "go", "rust",
    "ruby", "php", "swift", "kotlin", "scala", "r", "matlab", "sql",
    # Frameworks & Libraries
    "react", "angular", "vue", "next.js", "node.js", "express", "django",
    "flask", "fastapi", "spring", "laravel", "rails", ".net",
    # Data & ML
    "tensorflow", "pytorch", "scikit-learn", "pandas", "numpy", "spark",
    "hadoop", "kafka", "airflow", "dbt", "tableau", "power bi",
    "machine learning", "deep learning", "nlp", "computer vision",
    # Cloud & DevOps
    "aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ansible",
    "jenkins", "ci/cd", "github actions", "circleci",
    # Databases
    "postgresql", "mysql", "mongodb", "redis", "elasticsearch",
    "dynamodb", "cassandra", "neo4j",
    # Tools & Practices
    "git", "agile", "scrum", "jira", "confluence", "figma", "sketch",
    "rest api", "graphql", "microservices", "system design",
    # Soft Skills
    "leadership", "project management", "communication", "teamwork",
    "problem solving", "analytical thinking", "strategic planning",
}


def parse_date_string(date_str: str) -> Optional[date]:
    """
    Convert a date string from a resume into a Python date object.
    Handles formats like 'January 2020', 'Jan 2020', '01/2020', '2020-01'.
    """
    date_str = date_str.strip().lower()

    # "present", "current", "now"
    if any(kw in date_str for kw in ['present', 'current', 'now', 'ongoing']):
        return None  # Signals current position

    # "January 2020" or "Jan 2020"
    month_year = re.match(
        r'(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?'
        r'|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?'
        r'|dec(?:ember)?)\s+(\d{4})', date_str
    )
    if month_year:
        month = MONTH_MAP.get(month_year.group(1), 1)
        year = int(month_year.group(2))
        return date(year, month, 1)

    # "01/2020"
    slash_date = re.match(r'(\d{1,2})/(\d{4})', date_str)
    if slash_date:
        return date(int(slash_date.group(2)), int(slash_date.group(1)), 1)

    # "2020-01"
    dash_date = re.match(r'(\d{4})[-/](\d{1,2})', date_str)
    if dash_date:
        return date(int(dash_date.group(1)), int(dash_date.group(2)), 1)

    # Standalone year
    year_only = re.match(r'^(20[0-2]\d)$', date_str)
    if year_only:
        return date(int(year_only.group(1)), 1, 1)

    return None


# ═══════════════════════════════════════════════════════════
# Text Extraction
# ═══════════════════════════════════════════════════════════

def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract text from PDF using PyPDF2."""
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        text_parts = []
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
        return "\n".join(text_parts)
    except Exception as e:
        logger.error(f"PDF extraction failed: {e}")
        raise ValueError(f"Could not extract text from PDF: {e}")


def extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract text from DOCX using python-docx."""
    try:
        doc = Document(io.BytesIO(file_bytes))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n".join(paragraphs)
    except Exception as e:
        logger.error(f"DOCX extraction failed: {e}")
        raise ValueError(f"Could not extract text from DOCX: {e}")


# ═══════════════════════════════════════════════════════════
# spaCy NER + Pattern Extraction
# ═══════════════════════════════════════════════════════════

class ResumeParser:
    """
    Main resume parser using spaCy NER and regex patterns.

    Usage:
        parser = ResumeParser()
        result = parser.parse(file_bytes, filename="resume.pdf")
    """

    def __init__(self):
        """Load the spaCy NLP model."""
        try:
            self.nlp = spacy.load(settings.SPACY_MODEL)
            logger.info(f"Loaded spaCy model: {settings.SPACY_MODEL}")
        except OSError:
            logger.warning(f"Downloading spaCy model: {settings.SPACY_MODEL}")
            spacy.cli.download(settings.SPACY_MODEL)
            self.nlp = spacy.load(settings.SPACY_MODEL)

    def parse(self, file_bytes: bytes, filename: str) -> ParsedResume:
        """
        Parse a resume file into structured data.

        Args:
            file_bytes: Raw file content
            filename: Original filename (used to determine format)

        Returns:
            ParsedResume with extracted work experience, education, skills
        """
        # Step 1: Extract raw text based on file type
        ext = Path(filename).suffix.lower()
        if ext == ".pdf":
            raw_text = extract_text_from_pdf(file_bytes)
        elif ext == ".docx":
            raw_text = extract_text_from_docx(file_bytes)
        else:
            raise ValueError(f"Unsupported file format: {ext}")

        if not raw_text.strip():
            raise ValueError("No text could be extracted from the file")

        # Step 2: Run spaCy NER
        doc = self.nlp(raw_text)

        # Step 3: Extract components
        resume = ParsedResume(
            raw_text=raw_text,
            name=self._extract_name(doc, raw_text),
            email=self._extract_email(raw_text),
            phone=self._extract_phone(raw_text),
            summary=self._extract_summary(raw_text),
            work_experience=self._extract_work_experience(doc, raw_text),
            education=self._extract_education(doc, raw_text),
            skills=self._extract_skills(raw_text),
            certifications=self._extract_certifications(raw_text),
        )

        logger.info(
            f"Parsed resume: {resume.name}, "
            f"{len(resume.work_experience)} jobs, "
            f"{len(resume.skills)} skills"
        )
        return resume

    def _extract_name(self, doc, text: str) -> str:
        """Extract person name using spaCy PERSON entity."""
        # First few lines usually contain the name
        first_lines = text.split('\n')[:5]
        first_chunk = ' '.join(first_lines)
        chunk_doc = self.nlp(first_chunk)

        for ent in chunk_doc.ents:
            if ent.label_ == "PERSON":
                return ent.text.strip()

        # Fallback: first non-empty line is often the name
        for line in first_lines:
            line = line.strip()
            if line and not re.search(r'[@\d]', line) and len(line) < 50:
                return line
        return ""

    def _extract_email(self, text: str) -> str:
        """Extract email address via regex."""
        match = re.search(r'[\w.+-]+@[\w-]+\.[\w.-]+', text)
        return match.group(0) if match else ""

    def _extract_phone(self, text: str) -> str:
        """Extract phone number via regex."""
        match = re.search(
            r'(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', text
        )
        return match.group(0) if match else ""

    def _extract_summary(self, text: str) -> str:
        """Extract professional summary/objective section."""
        summary_patterns = [
            r'(?:summary|objective|profile|about\s*me)\s*[:\n](.+?)(?=\n\s*\n|experience|education|skills)',
        ]
        for pattern in summary_patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if match:
                summary = match.group(1).strip()
                return summary[:500]  # Cap at 500 chars
        return ""

    def _extract_work_experience(self, doc, text: str) -> list[WorkExperience]:
        """
        Extract work experience entries using NER + regex heuristics.
        Looks for ORG entities near date ranges and job title patterns.
        """
        experiences = []

        # Find the Experience section
        exp_section = self._get_section(
            text,
            start_keywords=['experience', 'employment', 'work history', 'professional experience'],
            end_keywords=['education', 'skills', 'certifications', 'projects', 'awards']
        )
        if not exp_section:
            exp_section = text

        # Split into blocks by double newline or date patterns
        blocks = re.split(r'\n\s*\n', exp_section)

        for block in blocks:
            if len(block.strip()) < 20:
                continue

            block_doc = self.nlp(block)

            # Extract organization
            company = ""
            for ent in block_doc.ents:
                if ent.label_ == "ORG":
                    company = ent.text
                    break

            # Extract dates from the block
            dates = self._extract_date_range(block)
            start_date, end_date = dates if dates else (None, None)

            # Extract job title (heuristic: line before or after company)
            title = self._extract_job_title(block)

            if company or title:
                is_current = end_date is None and any(
                    kw in block.lower() for kw in ['present', 'current', 'now']
                )
                experiences.append(WorkExperience(
                    company=company or "Unknown Company",
                    title=title or "Unknown Title",
                    start_date=start_date,
                    end_date=end_date,
                    description=block.strip()[:300],
                    skills=self._extract_skills_from_block(block),
                    is_current=is_current,
                ))

        # Sort by start date (oldest first)
        experiences.sort(
            key=lambda x: x.start_date or date.min
        )
        return experiences

    def _extract_date_range(self, text: str) -> Optional[tuple[Optional[date], Optional[date]]]:
        """
        Extract a date range like 'Jan 2019 - Dec 2021' from text.
        Returns (start_date, end_date) or None.
        """
        # Combined pattern for date range
        range_pattern = (
            r'('
            r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?'
            r'|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?'
            r'|Dec(?:ember)?)\s+\d{4}|\d{1,2}/\d{4}|\d{4}'
            r')\s*[-–—to]+\s*('
            r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?'
            r'|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?'
            r'|Dec(?:ember)?)\s+\d{4}|\d{1,2}/\d{4}|\d{4}'
            r'|[Pp]resent|[Cc]urrent|[Nn]ow'
            r')'
        )
        match = re.search(range_pattern, text, re.IGNORECASE)
        if match:
            start = parse_date_string(match.group(1))
            end = parse_date_string(match.group(2))
            return (start, end)
        return None

    def _extract_job_title(self, block: str) -> str:
        """Heuristic extraction of job title from a work experience block."""
        title_patterns = [
            r'(?:^|\n)\s*(.+?(?:Engineer|Developer|Manager|Director|Analyst|Designer'
            r'|Architect|Lead|Consultant|Specialist|Coordinator|Associate'
            r'|Vice President|VP|CTO|CEO|CFO|COO|Intern|Fellow).+?)(?:\n|$)',
        ]
        for pattern in title_patterns:
            match = re.search(pattern, block, re.IGNORECASE)
            if match:
                title = match.group(1).strip()
                if len(title) < 80:
                    return title

        # Fallback: first line of block often contains the title
        first_line = block.strip().split('\n')[0].strip()
        if len(first_line) < 80 and not re.search(r'\d{4}', first_line):
            return first_line
        return ""

    def _extract_education(self, doc, text: str) -> list[Education]:
        """Extract education entries using NER and patterns."""
        education_list = []

        edu_section = self._get_section(
            text,
            start_keywords=['education', 'academic', 'qualifications'],
            end_keywords=['experience', 'skills', 'certifications', 'projects']
        )
        if not edu_section:
            return education_list

        blocks = re.split(r'\n\s*\n', edu_section)
        for block in blocks:
            if len(block.strip()) < 10:
                continue

            block_doc = self.nlp(block)

            institution = ""
            for ent in block_doc.ents:
                if ent.label_ == "ORG":
                    institution = ent.text
                    break

            degree = self._extract_degree(block)
            dates = self._extract_date_range(block)
            start_date, end_date = dates if dates else (None, None)

            if institution or degree:
                education_list.append(Education(
                    institution=institution or "Unknown Institution",
                    degree=degree or "Degree",
                    field_of_study=self._extract_field_of_study(block),
                    start_date=start_date,
                    end_date=end_date,
                ))

        return education_list

    def _extract_degree(self, text: str) -> str:
        """Extract degree type from text."""
        degree_patterns = [
            r"((?:Bachelor|Master|Doctor|Ph\.?D|MBA|B\.?S\.?|M\.?S\.?|B\.?A\.?|M\.?A\.?|B\.?E\.?|M\.?E\.?)"
            r"[^,\n]*)",
        ]
        for pattern in degree_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        return ""

    def _extract_field_of_study(self, text: str) -> str:
        """Extract field of study from education block."""
        fos_pattern = r'(?:in|of)\s+([A-Z][a-zA-Z\s]+?)(?:\n|,|\d)'
        match = re.search(fos_pattern, text)
        return match.group(1).strip() if match else ""

    def _extract_skills(self, text: str) -> list[str]:
        """
        Extract skills by matching against curated keyword list.
        Uses case-insensitive matching on the full resume text.
        """
        text_lower = text.lower()
        found_skills = []
        for skill in SKILL_KEYWORDS:
            # Use word boundary matching for short skills
            pattern = r'\b' + re.escape(skill) + r'\b'
            if re.search(pattern, text_lower):
                found_skills.append(skill.title() if len(skill) > 3 else skill.upper())
        return sorted(set(found_skills))

    def _extract_skills_from_block(self, block: str) -> list[str]:
        """Extract skills from a specific text block."""
        block_lower = block.lower()
        found = []
        for skill in SKILL_KEYWORDS:
            if skill in block_lower:
                found.append(skill.title() if len(skill) > 3 else skill.upper())
        return found[:10]  # Cap per block

    def _extract_certifications(self, text: str) -> list[str]:
        """Extract certification names from resume text."""
        cert_section = self._get_section(
            text,
            start_keywords=['certifications', 'certificates', 'licenses'],
            end_keywords=['experience', 'education', 'skills', 'projects']
        )
        if not cert_section:
            return []

        certs = []
        for line in cert_section.split('\n'):
            line = line.strip()
            if line and len(line) > 5 and len(line) < 120:
                # Clean bullet points
                line = re.sub(r'^[-•*]\s*', '', line)
                if line:
                    certs.append(line)
        return certs[:10]

    def _get_section(
        self,
        text: str,
        start_keywords: list[str],
        end_keywords: list[str]
    ) -> Optional[str]:
        """
        Extract a section of the resume between header keywords.
        """
        text_lower = text.lower()
        start_idx = -1

        for kw in start_keywords:
            idx = text_lower.find(kw)
            if idx != -1:
                # Move past the header line
                newline_idx = text.find('\n', idx)
                start_idx = newline_idx + 1 if newline_idx != -1 else idx + len(kw)
                break

        if start_idx == -1:
            return None

        end_idx = len(text)
        for kw in end_keywords:
            idx = text_lower.find(kw, start_idx + 10)
            if idx != -1 and idx < end_idx:
                end_idx = idx

        section = text[start_idx:end_idx].strip()
        return section if section else None


# Module-level singleton
_parser_instance: Optional[ResumeParser] = None


def get_resume_parser() -> ResumeParser:
    """Get or create the singleton ResumeParser instance."""
    global _parser_instance
    if _parser_instance is None:
        _parser_instance = ResumeParser()
    return _parser_instance
