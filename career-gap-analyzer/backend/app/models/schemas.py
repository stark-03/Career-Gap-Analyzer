"""
Data models for the Career Gap Analyzer.
Defines Pydantic schemas for request/response validation and MongoDB/Postgres ORM models.
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime, date
from enum import Enum
import uuid


# ═══════════════════════════════════════════════════════════
# Enums
# ═══════════════════════════════════════════════════════════

class GapType(str, Enum):
    """Classification categories for career gaps."""
    EDUCATION = "Education"
    HEALTH = "Health"
    RELOCATION = "Relocation"
    PERSONAL = "Personal"
    UNEMPLOYMENT = "Unemployment"
    UNKNOWN = "Unknown"


class SkillLevel(str, Enum):
    """Proficiency levels for skills."""
    BEGINNER = "Beginner"
    INTERMEDIATE = "Intermediate"
    ADVANCED = "Advanced"
    EXPERT = "Expert"


class RoadmapDuration(str, Enum):
    """Timeline options for career roadmaps."""
    THREE_MONTHS = "3_months"
    SIX_MONTHS = "6_months"
    TWELVE_MONTHS = "12_months"


# ═══════════════════════════════════════════════════════════
# Resume Models
# ═══════════════════════════════════════════════════════════

class WorkExperience(BaseModel):
    """Single work experience entry parsed from resume."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    company: str
    title: str
    start_date: Optional[date] = None
    end_date: Optional[date] = None       # None = "Present"
    description: str = ""
    skills: list[str] = []
    is_current: bool = False


class Education(BaseModel):
    """Education entry parsed from resume."""
    institution: str
    degree: str
    field_of_study: str = ""
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    gpa: Optional[float] = None


class ParsedResume(BaseModel):
    """Complete parsed resume structure returned by the parser."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    raw_text: str
    name: str = ""
    email: str = ""
    phone: str = ""
    summary: str = ""
    work_experience: list[WorkExperience] = []
    education: list[Education] = []
    skills: list[str] = []
    certifications: list[str] = []
    parsed_at: datetime = Field(default_factory=datetime.utcnow)


# ═══════════════════════════════════════════════════════════
# Gap Detection Models
# ═══════════════════════════════════════════════════════════

class CareerGap(BaseModel):
    """Detected gap between consecutive work experiences."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    start_date: date
    end_date: date
    duration_months: float
    gap_type: GapType = GapType.UNKNOWN
    confidence: float = 0.0                # 0.0 - 1.0
    context_before: str = ""               # Job before the gap
    context_after: str = ""                # Job after the gap
    surrounding_text: str = ""             # Resume text around gap
    recommendation: str = ""


class GapAnalysisResult(BaseModel):
    """Complete gap analysis for a resume."""
    resume_id: str
    gaps: list[CareerGap] = []
    total_career_months: float = 0
    total_gap_months: float = 0
    gap_ratio: float = 0.0                 # % of career in gaps
    risk_score: float = 0.0                # 0-100 overall risk


# ═══════════════════════════════════════════════════════════
# Skill Analysis Models
# ═══════════════════════════════════════════════════════════

class SkillMatch(BaseModel):
    """Semantic similarity match between user skill and market skill."""
    user_skill: str
    market_skill: str
    similarity_score: float                # 0.0 - 1.0
    is_match: bool = False                 # True if score > threshold


class SkillGapItem(BaseModel):
    """A single missing skill identified in the gap analysis."""
    skill: str
    importance: float                      # 0.0 - 1.0 (how critical)
    category: str = ""                     # e.g., "Programming", "Soft Skills"
    difficulty: SkillLevel = SkillLevel.INTERMEDIATE
    learning_resources: list[dict] = []    # {title, url, platform}


class SkillAnalysisResult(BaseModel):
    """Complete skill gap analysis comparing user to target role."""
    resume_id: str
    target_role: str
    matched_skills: list[SkillMatch] = []
    missing_skills: list[SkillGapItem] = []
    match_percentage: float = 0.0          # Overall skill match %
    top_strengths: list[str] = []
    critical_gaps: list[str] = []


# ═══════════════════════════════════════════════════════════
# Chatbot Models
# ═══════════════════════════════════════════════════════════

class ChatMessage(BaseModel):
    """Single message in a chat conversation."""
    role: str                              # "user" | "assistant" | "system"
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ChatSession(BaseModel):
    """Full chat session stored in MongoDB."""
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    resume_id: str
    messages: list[ChatMessage] = []
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ChatRequest(BaseModel):
    """Incoming chat request from the frontend."""
    session_id: Optional[str] = None
    resume_id: str
    message: str


class ChatResponse(BaseModel):
    """Chat response returned to the frontend."""
    session_id: str
    response: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ═══════════════════════════════════════════════════════════
# Roadmap Models
# ═══════════════════════════════════════════════════════════

class LearningResource(BaseModel):
    """A recommended learning resource."""
    title: str
    url: str
    platform: str                          # Coursera, YouTube, GitHub
    duration: str = ""                     # e.g., "4 weeks", "2 hours"
    is_free: bool = True


class RoadmapMilestone(BaseModel):
    """A milestone in the career roadmap."""
    month: int                             # Which month (1-12)
    title: str
    skills_to_learn: list[str] = []
    resources: list[LearningResource] = []
    projects: list[str] = []               # Suggested hands-on projects
    expected_outcome: str = ""


class CareerRoadmap(BaseModel):
    """Complete career roadmap with milestones."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    resume_id: str
    target_role: str
    duration: RoadmapDuration
    milestones: list[RoadmapMilestone] = []
    summary: str = ""
    generated_at: datetime = Field(default_factory=datetime.utcnow)


# ═══════════════════════════════════════════════════════════
# API Request/Response Models
# ═══════════════════════════════════════════════════════════

class ResumeUploadResponse(BaseModel):
    """Response after uploading and parsing a resume."""
    resume_id: str
    parsed_resume: ParsedResume
    message: str = "Resume parsed successfully"


class GapAnalysisRequest(BaseModel):
    """Request to run gap analysis on a parsed resume."""
    resume_id: str


class SkillAnalysisRequest(BaseModel):
    """Request to run skill gap analysis."""
    resume_id: str
    target_role: str


class RoadmapRequest(BaseModel):
    """Request to generate a career roadmap."""
    resume_id: str
    target_role: str
    duration: RoadmapDuration = RoadmapDuration.SIX_MONTHS
    missing_skills: list[str] = []


class DashboardData(BaseModel):
    """Aggregated data for the frontend dashboard."""
    resume: Optional[ParsedResume] = None
    gap_analysis: Optional[GapAnalysisResult] = None
    skill_analysis: Optional[SkillAnalysisResult] = None
    roadmap: Optional[CareerRoadmap] = None
    timeline_data: list[dict] = []         # For Chart.js timeline
    skill_heatmap_data: list[dict] = []    # For skill heatmap
