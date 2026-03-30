"""
FastAPI Main Application
=========================
Career Gap Analyzer REST API with endpoints for:
- Resume upload and parsing
- Career gap detection
- Skill gap analysis
- AI chatbot interaction
- Roadmap generation and PDF export
"""

import os
import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
import io

from app.core.config import settings
from app.models.schemas import (
    ParsedResume, ResumeUploadResponse,
    GapAnalysisRequest, GapAnalysisResult,
    SkillAnalysisRequest, SkillAnalysisResult,
    ChatRequest, ChatResponse,
    RoadmapRequest, RoadmapDuration, CareerRoadmap,
    DashboardData,
)
from app.services.resume_parser import get_resume_parser
from app.services.gap_detector import get_gap_engine
from app.services.skill_analyzer import get_skill_analyzer
from app.services.chatbot import get_chatbot_service
from app.services.roadmap_generator import get_roadmap_generator

# ── Logging Setup ────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(name)-20s │ %(levelname)-7s │ %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── In-Memory Store (replace with Redis/DB in production) ─
resume_store: dict[str, ParsedResume] = {}
gap_store: dict[str, GapAnalysisResult] = {}
skill_store: dict[str, SkillAnalysisResult] = {}
roadmap_store: dict[str, CareerRoadmap] = {}


# ── Lifespan ─────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")

    # Create upload directory
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    # Initialize chatbot service
    chatbot = await get_chatbot_service()

    yield

    # Cleanup
    if chatbot:
        await chatbot.disconnect()
    logger.info("Application shutdown complete")


# ── App Instance ─────────────────────────────────────────
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered career gap analysis, skill matching, and roadmap generation",
    lifespan=lifespan,
)

# ── CORS ─────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ═══════════════════════════════════════════════════════════
# Health Check
# ═══════════════════════════════════════════════════════════

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "services": {
            "resume_parser": "ready",
            "gap_detector": "ready",
            "skill_analyzer": "ready",
            "chatbot": "ready" if settings.OPENAI_API_KEY else "no_api_key",
        },
    }


# ═══════════════════════════════════════════════════════════
# 1. Resume Upload & Parsing
# ═══════════════════════════════════════════════════════════

@app.post("/api/resume/upload", response_model=ResumeUploadResponse)
async def upload_resume(file: UploadFile = File(...)):
    """
    Upload a PDF/DOCX resume and parse it using spaCy NER.

    Extracts:
    - Contact information (name, email, phone)
    - Work experience with date ranges
    - Education history
    - Skills and certifications
    """
    # Validate file type
    if not file.filename:
        raise HTTPException(400, "No filename provided")

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            400,
            f"Unsupported format: {ext}. Allowed: {settings.ALLOWED_EXTENSIONS}",
        )

    # Validate file size
    contents = await file.read()
    if len(contents) > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(
            400,
            f"File too large. Max: {settings.MAX_UPLOAD_SIZE // (1024*1024)}MB",
        )

    # Parse resume
    try:
        parser = get_resume_parser()
        parsed = parser.parse(contents, file.filename)

        # Store in memory
        resume_store[parsed.id] = parsed

        logger.info(f"Resume parsed: {parsed.id} ({parsed.name})")
        return ResumeUploadResponse(
            resume_id=parsed.id,
            parsed_resume=parsed,
        )

    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.error(f"Resume parsing failed: {e}")
        raise HTTPException(500, f"Failed to parse resume: {str(e)}")


@app.get("/api/resume/{resume_id}", response_model=ParsedResume)
async def get_resume(resume_id: str):
    """Retrieve a previously parsed resume by ID."""
    if resume_id not in resume_store:
        raise HTTPException(404, "Resume not found")
    return resume_store[resume_id]


# ═══════════════════════════════════════════════════════════
# 2. Gap Detection
# ═══════════════════════════════════════════════════════════

@app.post("/api/gaps/analyze", response_model=GapAnalysisResult)
async def analyze_gaps(request: GapAnalysisRequest):
    """
    Detect career gaps in a parsed resume.

    - Compares consecutive job dates
    - Flags gaps > 3 months
    - Classifies gap type using DistilBERT
    - Computes risk score
    """
    resume = resume_store.get(request.resume_id)
    if not resume:
        raise HTTPException(404, "Resume not found. Upload first.")

    try:
        engine = get_gap_engine()
        result = engine.analyze(resume)

        # Store result
        gap_store[request.resume_id] = result

        logger.info(
            f"Gap analysis: {len(result.gaps)} gaps found, "
            f"risk score: {result.risk_score}"
        )
        return result

    except Exception as e:
        logger.error(f"Gap analysis failed: {e}")
        raise HTTPException(500, f"Gap analysis error: {str(e)}")


# ═══════════════════════════════════════════════════════════
# 3. Skill Gap Analysis
# ═══════════════════════════════════════════════════════════

@app.post("/api/skills/analyze", response_model=SkillAnalysisResult)
async def analyze_skills(request: SkillAnalysisRequest):
    """
    Compare user skills against target role requirements.

    Uses sentence-transformers for semantic matching:
    - Finds matched skills (similarity > 0.65)
    - Identifies missing critical skills
    - Recommends learning resources
    """
    resume = resume_store.get(request.resume_id)
    if not resume:
        raise HTTPException(404, "Resume not found. Upload first.")

    try:
        analyzer = get_skill_analyzer()
        result = analyzer.analyze(resume, request.target_role)

        # Store result
        skill_store[request.resume_id] = result

        logger.info(
            f"Skill analysis: {result.match_percentage}% match for "
            f"'{request.target_role}', {len(result.missing_skills)} gaps"
        )
        return result

    except Exception as e:
        logger.error(f"Skill analysis failed: {e}")
        raise HTTPException(500, f"Skill analysis error: {str(e)}")


@app.get("/api/skills/roles")
async def get_available_roles():
    """List all available target roles for skill analysis."""
    from app.services.skill_analyzer import JOB_MARKET_DATA
    return {
        "roles": list(JOB_MARKET_DATA.keys()),
    }


# ═══════════════════════════════════════════════════════════
# 4. AI Mentor Chatbot
# ═══════════════════════════════════════════════════════════

@app.post("/api/chat", response_model=ChatResponse)
async def chat_with_mentor(request: ChatRequest):
    """
    Send a message to the AI career mentor.

    The chatbot:
    - Receives the parsed resume as context
    - Maintains multi-turn conversation history
    - Provides personalized career advice
    """
    resume = resume_store.get(request.resume_id)
    if not resume:
        raise HTTPException(404, "Resume not found. Upload first.")

    try:
        chatbot = await get_chatbot_service()

        # Build gap summary if available
        gap_summary = ""
        gap_result = gap_store.get(request.resume_id)
        if gap_result:
            gap_lines = [
                f"- {g.duration_months:.0f} month gap ({g.gap_type.value}): "
                f"{g.context_before} -> {g.context_after}"
                for g in gap_result.gaps
            ]
            gap_summary = "\n".join(gap_lines) if gap_lines else "No significant gaps"

        response = await chatbot.chat(request, resume, gap_summary)
        return response

    except Exception as e:
        logger.error(f"Chat error: {e}")
        raise HTTPException(500, f"Chat error: {str(e)}")


@app.get("/api/chat/history/{session_id}")
async def get_chat_history(session_id: str):
    """Retrieve chat history for a session."""
    chatbot = await get_chatbot_service()
    messages = await chatbot.get_session_history(session_id)
    return {"session_id": session_id, "messages": messages}


# ═══════════════════════════════════════════════════════════
# 5. Roadmap Generator
# ═══════════════════════════════════════════════════════════

@app.post("/api/roadmap/generate", response_model=CareerRoadmap)
async def generate_roadmap(request: RoadmapRequest):
    """
    Generate a career development roadmap.

    Creates a milestone-based plan with:
    - Skills to learn each month
    - Free course links (Coursera, YouTube, GitHub)
    - Hands-on project suggestions
    """
    resume = resume_store.get(request.resume_id)
    if not resume:
        raise HTTPException(404, "Resume not found. Upload first.")

    # Get missing skills from skill analysis or request
    skill_result = skill_store.get(request.resume_id)
    missing_skills = []
    if skill_result:
        missing_skills = skill_result.missing_skills
    elif request.missing_skills:
        from app.models.schemas import SkillGapItem, SkillLevel
        missing_skills = [
            SkillGapItem(skill=s, importance=0.7, difficulty=SkillLevel.INTERMEDIATE)
            for s in request.missing_skills
        ]

    try:
        generator = get_roadmap_generator()
        roadmap = await generator.generate(
            request.resume_id,
            request.target_role,
            request.duration,
            missing_skills,
        )

        # Store
        roadmap_store[request.resume_id] = roadmap

        logger.info(f"Roadmap generated: {len(roadmap.milestones)} milestones")
        return roadmap

    except Exception as e:
        logger.error(f"Roadmap generation failed: {e}")
        raise HTTPException(500, f"Roadmap error: {str(e)}")


@app.get("/api/roadmap/export/{resume_id}")
async def export_roadmap_pdf(resume_id: str):
    """Export the career roadmap as a downloadable PDF."""
    roadmap = roadmap_store.get(resume_id)
    if not roadmap:
        raise HTTPException(404, "Roadmap not found. Generate one first.")

    try:
        generator = get_roadmap_generator()
        pdf_bytes = generator.export_to_pdf(roadmap)

        return StreamingResponse(
            io.BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename=career_roadmap_{resume_id[:8]}.pdf"
            },
        )

    except Exception as e:
        logger.error(f"PDF export failed: {e}")
        raise HTTPException(500, f"PDF export error: {str(e)}")


# ═══════════════════════════════════════════════════════════
# 6. Dashboard Data
# ═══════════════════════════════════════════════════════════

@app.get("/api/dashboard/{resume_id}", response_model=DashboardData)
async def get_dashboard_data(resume_id: str):
    """
    Get aggregated dashboard data for a resume.

    Returns:
    - Parsed resume summary
    - Gap analysis results
    - Skill analysis results
    - Timeline data for Chart.js
    - Skill heatmap data
    """
    resume = resume_store.get(resume_id)
    if not resume:
        raise HTTPException(404, "Resume not found")

    gap_result = gap_store.get(resume_id)
    skill_result = skill_store.get(resume_id)
    roadmap = roadmap_store.get(resume_id)

    # Build timeline data for Chart.js
    timeline_data = []
    for exp in resume.work_experience:
        timeline_data.append({
            "label": f"{exp.title} @ {exp.company}",
            "start": exp.start_date.isoformat() if exp.start_date else None,
            "end": exp.end_date.isoformat() if exp.end_date else None,
            "type": "employment",
        })

    if gap_result:
        for gap in gap_result.gaps:
            timeline_data.append({
                "label": f"Gap ({gap.gap_type.value})",
                "start": gap.start_date.isoformat(),
                "end": gap.end_date.isoformat(),
                "type": "gap",
                "duration_months": gap.duration_months,
                "confidence": gap.confidence,
            })

    # Build skill heatmap data
    skill_heatmap = []
    if skill_result:
        for match in skill_result.matched_skills:
            skill_heatmap.append({
                "skill": match.market_skill,
                "score": match.similarity_score,
                "status": "matched",
            })
        for missing in skill_result.missing_skills:
            skill_heatmap.append({
                "skill": missing.skill,
                "score": 0.0,
                "status": "missing",
                "importance": missing.importance,
            })

    return DashboardData(
        resume=resume,
        gap_analysis=gap_result,
        skill_analysis=skill_result,
        roadmap=roadmap,
        timeline_data=timeline_data,
        skill_heatmap_data=skill_heatmap,
    )


# ═══════════════════════════════════════════════════════════
# Run
# ═══════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
