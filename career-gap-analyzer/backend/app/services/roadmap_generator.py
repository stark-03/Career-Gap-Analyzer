"""
Roadmap Generator Service
==========================
Generates personalized career roadmaps based on:
- Missing skills from the skill gap analysis
- Target role requirements
- Available free learning resources

Outputs 3/6/12-month plans with milestones and exports as PDF.
"""

import io
import logging
from datetime import datetime, date
from typing import Optional

import openai
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.colors import HexColor
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, HRFlowable,
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT

from app.models.schemas import (
    CareerRoadmap, RoadmapMilestone, RoadmapDuration,
    LearningResource, SkillGapItem,
)
from app.core.config import settings

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════
# Roadmap Templates (used when GPT-4 is unavailable)
# ═══════════════════════════════════════════════════════════

MONTH_PLAN_TEMPLATE = {
    RoadmapDuration.THREE_MONTHS: [
        {"month": 1, "focus": "Foundation", "description": "Build core fundamentals"},
        {"month": 2, "focus": "Application", "description": "Hands-on projects and practice"},
        {"month": 3, "focus": "Portfolio", "description": "Build portfolio and start applying"},
    ],
    RoadmapDuration.SIX_MONTHS: [
        {"month": 1, "focus": "Assessment", "description": "Evaluate current skills, set goals"},
        {"month": 2, "focus": "Core Skills", "description": "Learn fundamental missing skills"},
        {"month": 3, "focus": "Advanced Skills", "description": "Dive deeper into key areas"},
        {"month": 4, "focus": "Projects", "description": "Build real-world projects"},
        {"month": 5, "focus": "Networking", "description": "Build connections, attend events"},
        {"month": 6, "focus": "Job Search", "description": "Polish resume, apply, interview"},
    ],
    RoadmapDuration.TWELVE_MONTHS: [
        {"month": 1, "focus": "Self-Assessment", "description": "Map current skills to target"},
        {"month": 2, "focus": "Fundamentals I", "description": "Core skill building"},
        {"month": 3, "focus": "Fundamentals II", "description": "Continue core learning"},
        {"month": 4, "focus": "Intermediate Skills", "description": "Level up core competencies"},
        {"month": 5, "focus": "Specialization", "description": "Deep dive into niche skills"},
        {"month": 6, "focus": "Project Sprint I", "description": "First major project"},
        {"month": 7, "focus": "Open Source", "description": "Contribute to open source"},
        {"month": 8, "focus": "Project Sprint II", "description": "Second major project"},
        {"month": 9, "focus": "Certifications", "description": "Earn relevant certifications"},
        {"month": 10, "focus": "Portfolio", "description": "Build professional portfolio"},
        {"month": 11, "focus": "Networking", "description": "Industry events, LinkedIn"},
        {"month": 12, "focus": "Launch", "description": "Job search and interviews"},
    ],
}

# Free learning platforms
COURSE_PLATFORMS = {
    "Coursera": "https://www.coursera.org/search?query=",
    "YouTube": "https://www.youtube.com/results?search_query=",
    "GitHub": "https://github.com/topics/",
    "freeCodeCamp": "https://www.freecodecamp.org/news/search/?query=",
    "Khan Academy": "https://www.khanacademy.org/search?page_search_query=",
}


class RoadmapGenerator:
    """
    Generates career development roadmaps with free course links
    and exports them as downloadable PDFs.
    """

    def __init__(self):
        self.openai_client = None
        if settings.OPENAI_API_KEY:
            self.openai_client = openai.AsyncOpenAI(
                api_key=settings.OPENAI_API_KEY
            )

    async def generate(
        self,
        resume_id: str,
        target_role: str,
        duration: RoadmapDuration,
        missing_skills: list[SkillGapItem],
    ) -> CareerRoadmap:
        """
        Generate a career roadmap.

        Args:
            resume_id: ID of the parsed resume
            target_role: Target career role
            duration: 3, 6, or 12 month plan
            missing_skills: Skills to learn from gap analysis

        Returns:
            CareerRoadmap with milestones and resources
        """
        # Try GPT-4 generation first
        if self.openai_client and missing_skills:
            try:
                return await self._generate_with_gpt4(
                    resume_id, target_role, duration, missing_skills
                )
            except Exception as e:
                logger.warning(f"GPT-4 roadmap generation failed: {e}")

        # Fallback: template-based generation
        return self._generate_from_template(
            resume_id, target_role, duration, missing_skills
        )

    async def _generate_with_gpt4(
        self,
        resume_id: str,
        target_role: str,
        duration: RoadmapDuration,
        missing_skills: list[SkillGapItem],
    ) -> CareerRoadmap:
        """Generate roadmap using GPT-4 for personalized recommendations."""
        duration_months = {"3_months": 3, "6_months": 6, "12_months": 12}[duration.value]
        skills_text = "\n".join(
            f"- {s.skill} (importance: {s.importance:.0%}, difficulty: {s.difficulty.value})"
            for s in missing_skills[:15]
        )

        prompt = f"""Create a {duration_months}-month career development roadmap for someone 
targeting a {target_role} position. They need to learn these skills:

{skills_text}

For each month, provide:
1. A focus area title
2. Specific skills to learn that month
3. One hands-on project idea
4. Expected outcome

Distribute skills logically: fundamentals first, advanced later.
Be specific and actionable. Format as JSON array of objects with fields:
month, title, skills_to_learn (array), project, expected_outcome"""

        response = await self.openai_client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "You are a career development expert. Respond only with valid JSON."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=2000,
            temperature=0.7,
        )

        # Parse GPT-4 response and build milestones
        import json
        content = response.choices[0].message.content
        # Strip markdown code fences if present
        content = content.strip().strip("```json").strip("```").strip()
        plan_data = json.loads(content)

        milestones = []
        for item in plan_data:
            skills = item.get("skills_to_learn", [])
            resources = []
            for skill in skills[:3]:
                resources.extend(self._find_resources(skill))

            milestones.append(RoadmapMilestone(
                month=item["month"],
                title=item["title"],
                skills_to_learn=skills,
                resources=resources,
                projects=[item.get("project", "")],
                expected_outcome=item.get("expected_outcome", ""),
            ))

        return CareerRoadmap(
            resume_id=resume_id,
            target_role=target_role,
            duration=duration,
            milestones=milestones,
            summary=f"Personalized {duration_months}-month plan to become a {target_role}",
        )

    def _generate_from_template(
        self,
        resume_id: str,
        target_role: str,
        duration: RoadmapDuration,
        missing_skills: list[SkillGapItem],
    ) -> CareerRoadmap:
        """Generate roadmap from templates when GPT-4 is unavailable."""
        template = MONTH_PLAN_TEMPLATE[duration]
        skill_names = [s.skill for s in missing_skills]

        # Distribute skills across months
        milestones = []
        skills_per_month = max(1, len(skill_names) // len(template))

        for i, month_template in enumerate(template):
            start_idx = i * skills_per_month
            end_idx = start_idx + skills_per_month
            month_skills = skill_names[start_idx:end_idx]

            # Ensure last month gets remaining skills
            if i == len(template) - 1:
                month_skills = skill_names[start_idx:]

            resources = []
            for skill in month_skills[:3]:
                resources.extend(self._find_resources(skill))

            projects = []
            if month_skills:
                projects = [
                    f"Build a small project using {month_skills[0]}",
                    f"Complete exercises on {', '.join(month_skills[:2])}",
                ]

            milestones.append(RoadmapMilestone(
                month=month_template["month"],
                title=f"{month_template['focus']}: {month_template['description']}",
                skills_to_learn=month_skills,
                resources=resources,
                projects=projects,
                expected_outcome=f"Proficiency in {', '.join(month_skills[:3]) or 'core concepts'}",
            ))

        duration_months = {"3_months": 3, "6_months": 6, "12_months": 12}[duration.value]
        return CareerRoadmap(
            resume_id=resume_id,
            target_role=target_role,
            duration=duration,
            milestones=milestones,
            summary=(
                f"{duration_months}-month roadmap to {target_role}: "
                f"{len(skill_names)} skills to develop across {len(milestones)} phases."
            ),
        )

    def _find_resources(self, skill: str) -> list[LearningResource]:
        """Generate learning resource links for a skill."""
        query = skill.replace(" ", "+").lower()
        resources = [
            LearningResource(
                title=f"{skill} - Free Course",
                url=f"{COURSE_PLATFORMS['Coursera']}{query}",
                platform="Coursera",
                duration="Self-paced",
                is_free=True,
            ),
            LearningResource(
                title=f"Learn {skill} - Tutorial",
                url=f"{COURSE_PLATFORMS['YouTube']}{query}+full+course+2024",
                platform="YouTube",
                duration="Varies",
                is_free=True,
            ),
            LearningResource(
                title=f"{skill} Projects",
                url=f"{COURSE_PLATFORMS['GitHub']}{query}",
                platform="GitHub",
                duration="Self-paced",
                is_free=True,
            ),
        ]
        return resources

    def export_to_pdf(self, roadmap: CareerRoadmap) -> bytes:
        """
        Export a career roadmap as a professionally formatted PDF.

        Returns:
            PDF file content as bytes
        """
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=60,
            leftMargin=60,
            topMargin=60,
            bottomMargin=60,
        )

        styles = getSampleStyleSheet()

        # Custom styles
        title_style = ParagraphStyle(
            'RoadmapTitle',
            parent=styles['Title'],
            fontSize=24,
            textColor=HexColor('#1a1a2e'),
            spaceAfter=6,
            alignment=TA_CENTER,
        )
        subtitle_style = ParagraphStyle(
            'RoadmapSubtitle',
            parent=styles['Normal'],
            fontSize=12,
            textColor=HexColor('#666666'),
            alignment=TA_CENTER,
            spaceAfter=20,
        )
        milestone_title_style = ParagraphStyle(
            'MilestoneTitle',
            parent=styles['Heading2'],
            fontSize=14,
            textColor=HexColor('#16213e'),
            spaceBefore=16,
            spaceAfter=8,
        )
        body_style = ParagraphStyle(
            'RoadmapBody',
            parent=styles['Normal'],
            fontSize=10,
            leading=14,
            spaceAfter=6,
        )
        resource_style = ParagraphStyle(
            'ResourceStyle',
            parent=styles['Normal'],
            fontSize=9,
            textColor=HexColor('#0066cc'),
            leftIndent=20,
            spaceAfter=3,
        )

        # Build story
        story = []

        # Title
        story.append(Paragraph("Career Development Roadmap", title_style))
        story.append(Paragraph(
            f"Target Role: {roadmap.target_role} | "
            f"Generated: {roadmap.generated_at.strftime('%B %d, %Y')}",
            subtitle_style,
        ))
        story.append(HRFlowable(
            width="100%", thickness=2,
            color=HexColor('#1a1a2e'),
            spaceAfter=20,
        ))

        # Summary
        if roadmap.summary:
            story.append(Paragraph(roadmap.summary, body_style))
            story.append(Spacer(1, 12))

        # Milestones
        for milestone in roadmap.milestones:
            story.append(Paragraph(
                f"Month {milestone.month}: {milestone.title}",
                milestone_title_style,
            ))

            # Skills to learn
            if milestone.skills_to_learn:
                skills_text = ", ".join(milestone.skills_to_learn)
                story.append(Paragraph(
                    f"<b>Skills to Learn:</b> {skills_text}", body_style
                ))

            # Expected outcome
            if milestone.expected_outcome:
                story.append(Paragraph(
                    f"<b>Expected Outcome:</b> {milestone.expected_outcome}",
                    body_style,
                ))

            # Projects
            if milestone.projects:
                for proj in milestone.projects:
                    if proj:
                        story.append(Paragraph(f"<b>Project:</b> {proj}", body_style))

            # Resources
            if milestone.resources:
                story.append(Paragraph("<b>Free Resources:</b>", body_style))
                for res in milestone.resources[:4]:
                    story.append(Paragraph(
                        f'<link href="{res.url}">{res.title}</link> '
                        f'({res.platform})',
                        resource_style,
                    ))

            story.append(Spacer(1, 8))
            story.append(HRFlowable(
                width="80%", thickness=0.5,
                color=HexColor('#cccccc'),
                spaceAfter=8,
            ))

        # Footer
        story.append(Spacer(1, 30))
        story.append(Paragraph(
            "Generated by AI Career Gap Analyzer",
            ParagraphStyle(
                'Footer', parent=styles['Normal'],
                fontSize=8, textColor=HexColor('#999999'),
                alignment=TA_CENTER,
            ),
        ))

        doc.build(story)
        return buffer.getvalue()


# Singleton
_generator_instance: Optional[RoadmapGenerator] = None


def get_roadmap_generator() -> RoadmapGenerator:
    global _generator_instance
    if _generator_instance is None:
        _generator_instance = RoadmapGenerator()
    return _generator_instance
