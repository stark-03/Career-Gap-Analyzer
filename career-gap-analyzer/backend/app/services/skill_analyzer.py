"""
Skill Gap Analyzer
==================
Compares user skills against target role requirements using:
- sentence-transformers for semantic similarity matching
- Curated job_market_data for role requirements
- Pinecone vector store for scalable similarity search
"""

import logging
from typing import Optional

import numpy as np
from sentence_transformers import SentenceTransformer

from app.models.schemas import (
    ParsedResume, SkillMatch, SkillGapItem, SkillAnalysisResult,
    SkillLevel, LearningResource
)
from app.core.config import settings

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════
# Curated Job Market Data
# (In production, this lives in PostgreSQL job_market_data table)
# ═══════════════════════════════════════════════════════════

JOB_MARKET_DATA = {
    "Software Engineer": {
        "required_skills": [
            "Python", "JavaScript", "SQL", "Git", "REST API",
            "Data Structures", "Algorithms", "System Design",
            "CI/CD", "Docker", "Unit Testing",
        ],
        "preferred_skills": [
            "TypeScript", "React", "Node.js", "AWS", "Kubernetes",
            "Microservices", "GraphQL", "Redis", "PostgreSQL",
        ],
        "soft_skills": [
            "Problem Solving", "Communication", "Teamwork",
            "Code Review", "Agile", "Technical Writing",
        ],
    },
    "Data Scientist": {
        "required_skills": [
            "Python", "SQL", "Machine Learning", "Statistics",
            "Pandas", "NumPy", "Scikit-learn", "Data Visualization",
            "Feature Engineering", "A/B Testing",
        ],
        "preferred_skills": [
            "TensorFlow", "PyTorch", "Deep Learning", "NLP",
            "Computer Vision", "Spark", "Airflow", "R",
            "Tableau", "Power BI",
        ],
        "soft_skills": [
            "Analytical Thinking", "Communication", "Storytelling",
            "Business Acumen", "Research", "Presentation",
        ],
    },
    "Product Manager": {
        "required_skills": [
            "Product Strategy", "User Research", "Agile",
            "Roadmap Planning", "Stakeholder Management",
            "Data Analysis", "A/B Testing", "PRD Writing",
        ],
        "preferred_skills": [
            "SQL", "Jira", "Figma", "Analytics Tools",
            "Python", "Market Research", "Competitive Analysis",
        ],
        "soft_skills": [
            "Leadership", "Communication", "Strategic Thinking",
            "Prioritization", "Cross-functional Collaboration",
        ],
    },
    "DevOps Engineer": {
        "required_skills": [
            "Linux", "Docker", "Kubernetes", "CI/CD",
            "AWS", "Terraform", "Python", "Bash",
            "Monitoring", "Networking",
        ],
        "preferred_skills": [
            "Azure", "GCP", "Ansible", "Jenkins",
            "Prometheus", "Grafana", "Helm", "ArgoCD",
        ],
        "soft_skills": [
            "Problem Solving", "Automation Mindset",
            "Incident Management", "Documentation",
        ],
    },
    "Frontend Developer": {
        "required_skills": [
            "JavaScript", "TypeScript", "React", "HTML", "CSS",
            "Responsive Design", "Git", "REST API", "Testing",
        ],
        "preferred_skills": [
            "Next.js", "Vue", "Tailwind CSS", "GraphQL",
            "Webpack", "Performance Optimization", "Accessibility",
            "Storybook", "Figma",
        ],
        "soft_skills": [
            "UI/UX Sense", "Communication", "Attention to Detail",
            "Cross-browser Debugging",
        ],
    },
    "Machine Learning Engineer": {
        "required_skills": [
            "Python", "Machine Learning", "Deep Learning",
            "TensorFlow", "PyTorch", "MLOps", "Docker",
            "SQL", "Feature Engineering",
        ],
        "preferred_skills": [
            "Kubernetes", "Spark", "AWS SageMaker",
            "Model Serving", "ONNX", "Experiment Tracking",
            "Data Pipeline", "Computer Vision", "NLP",
        ],
        "soft_skills": [
            "Research", "Problem Solving", "Communication",
            "Experimentation", "Technical Writing",
        ],
    },
    "Full Stack Developer": {
        "required_skills": [
            "JavaScript", "TypeScript", "React", "Node.js",
            "SQL", "REST API", "Git", "HTML", "CSS",
            "Database Design",
        ],
        "preferred_skills": [
            "Next.js", "Python", "Docker", "AWS",
            "GraphQL", "Redis", "MongoDB", "PostgreSQL",
            "CI/CD", "Testing",
        ],
        "soft_skills": [
            "Problem Solving", "Communication", "Agile",
            "Full Lifecycle Development",
        ],
    },
}

# Learning resource templates for missing skills
LEARNING_RESOURCES = {
    "Python": [
        {"title": "Python for Everybody", "url": "https://www.coursera.org/specializations/python", "platform": "Coursera", "duration": "8 weeks"},
        {"title": "Python Tutorial - Full Course", "url": "https://www.youtube.com/watch?v=_uQrJ0TkZlc", "platform": "YouTube", "duration": "6 hours"},
    ],
    "JavaScript": [
        {"title": "JavaScript: Understanding the Weird Parts", "url": "https://www.youtube.com/watch?v=Bv_5Zv5c-Ts", "platform": "YouTube", "duration": "3.5 hours"},
        {"title": "The Odin Project - JavaScript", "url": "https://www.theodinproject.com/paths/full-stack-javascript", "platform": "GitHub", "duration": "Self-paced"},
    ],
    "React": [
        {"title": "React Official Tutorial", "url": "https://react.dev/learn", "platform": "React.dev", "duration": "Self-paced"},
        {"title": "Full React Course 2024", "url": "https://www.youtube.com/watch?v=CgkZ7MvWUAA", "platform": "YouTube", "duration": "12 hours"},
    ],
    "Machine Learning": [
        {"title": "Machine Learning by Andrew Ng", "url": "https://www.coursera.org/learn/machine-learning", "platform": "Coursera", "duration": "11 weeks"},
        {"title": "fast.ai Practical Deep Learning", "url": "https://course.fast.ai/", "platform": "fast.ai", "duration": "7 weeks"},
    ],
    "Docker": [
        {"title": "Docker Mastery", "url": "https://www.youtube.com/watch?v=pTFZFxd4hOI", "platform": "YouTube", "duration": "3 hours"},
        {"title": "Docker Docs - Getting Started", "url": "https://docs.docker.com/get-started/", "platform": "Docker", "duration": "Self-paced"},
    ],
    "SQL": [
        {"title": "SQL for Data Science", "url": "https://www.coursera.org/learn/sql-for-data-science", "platform": "Coursera", "duration": "4 weeks"},
        {"title": "SQLBolt Interactive Tutorial", "url": "https://sqlbolt.com/", "platform": "SQLBolt", "duration": "Self-paced"},
    ],
    "AWS": [
        {"title": "AWS Cloud Practitioner Essentials", "url": "https://www.coursera.org/learn/aws-cloud-practitioner-essentials", "platform": "Coursera", "duration": "6 weeks"},
        {"title": "AWS Free Tier Hands-On", "url": "https://aws.amazon.com/free/", "platform": "AWS", "duration": "Self-paced"},
    ],
    "Kubernetes": [
        {"title": "Kubernetes for Beginners", "url": "https://www.youtube.com/watch?v=X48VuDVv0do", "platform": "YouTube", "duration": "4 hours"},
        {"title": "Kubernetes The Hard Way", "url": "https://github.com/kelseyhightower/kubernetes-the-hard-way", "platform": "GitHub", "duration": "Self-paced"},
    ],
}

# Semantic similarity threshold for skill matching
SIMILARITY_THRESHOLD = 0.65


class SkillAnalyzer:
    """
    Semantic skill gap analyzer using sentence-transformers.

    Encodes both user skills and market requirements as embeddings,
    then computes cosine similarity to find matches and gaps.
    """

    def __init__(self):
        self.model: Optional[SentenceTransformer] = None
        self._loaded = False

    def load_model(self):
        """Load the sentence-transformer model."""
        if self._loaded:
            return
        try:
            logger.info(f"Loading sentence-transformer: {settings.SENTENCE_TRANSFORMER_MODEL}")
            self.model = SentenceTransformer(settings.SENTENCE_TRANSFORMER_MODEL)
            self._loaded = True
            logger.info("Sentence-transformer loaded successfully")
        except Exception as e:
            logger.error(f"Failed to load sentence-transformer: {e}")
            self._loaded = False

    def analyze(
        self,
        resume: ParsedResume,
        target_role: str,
    ) -> SkillAnalysisResult:
        """
        Compare user skills against target role requirements.

        Args:
            resume: ParsedResume with extracted skills
            target_role: Target job title to compare against

        Returns:
            SkillAnalysisResult with matched/missing skills and metrics
        """
        self.load_model()

        # Get role requirements (fall back to closest match)
        role_data = self._get_role_data(target_role)
        if not role_data:
            logger.warning(f"No data for role '{target_role}', using generic")
            role_data = {
                "required_skills": [],
                "preferred_skills": [],
                "soft_skills": [],
            }

        all_required = role_data["required_skills"] + role_data["preferred_skills"]
        user_skills = resume.skills

        # Compute semantic matches
        matched, missing = self._compute_matches(user_skills, all_required)

        # Build missing skill items with resources
        missing_items = []
        for skill in missing:
            importance = (
                0.9 if skill in role_data["required_skills"]
                else 0.6
            )
            resources = self._get_resources(skill)
            missing_items.append(SkillGapItem(
                skill=skill,
                importance=importance,
                category=self._categorize_skill(skill),
                difficulty=self._estimate_difficulty(skill),
                learning_resources=resources,
            ))

        # Sort missing by importance
        missing_items.sort(key=lambda x: x.importance, reverse=True)

        # Calculate match percentage
        total_required = len(all_required)
        match_pct = (len(matched) / total_required * 100) if total_required > 0 else 0

        # Top strengths (highest similarity matches)
        top_strengths = [
            m.user_skill for m in sorted(
                matched, key=lambda x: x.similarity_score, reverse=True
            )[:5]
        ]

        # Critical gaps (required skills with high importance)
        critical = [
            item.skill for item in missing_items
            if item.importance >= 0.8
        ][:5]

        return SkillAnalysisResult(
            resume_id=resume.id,
            target_role=target_role,
            matched_skills=matched,
            missing_skills=missing_items,
            match_percentage=round(match_pct, 1),
            top_strengths=top_strengths,
            critical_gaps=critical,
        )

    def _compute_matches(
        self,
        user_skills: list[str],
        required_skills: list[str],
    ) -> tuple[list[SkillMatch], list[str]]:
        """
        Use sentence-transformers to find semantic matches.

        Returns:
            (matched_skills, unmatched_required_skills)
        """
        if not user_skills or not required_skills:
            return [], required_skills

        matched = []
        unmatched = []

        if self._loaded and self.model:
            # Encode all skills
            user_embeddings = self.model.encode(
                [s.lower() for s in user_skills], convert_to_numpy=True
            )
            req_embeddings = self.model.encode(
                [s.lower() for s in required_skills], convert_to_numpy=True
            )

            # Compute cosine similarity matrix
            # Normalize embeddings
            user_norm = user_embeddings / (
                np.linalg.norm(user_embeddings, axis=1, keepdims=True) + 1e-8
            )
            req_norm = req_embeddings / (
                np.linalg.norm(req_embeddings, axis=1, keepdims=True) + 1e-8
            )
            similarity_matrix = np.dot(req_norm, user_norm.T)

            for i, req_skill in enumerate(required_skills):
                best_idx = np.argmax(similarity_matrix[i])
                best_score = float(similarity_matrix[i][best_idx])

                if best_score >= SIMILARITY_THRESHOLD:
                    matched.append(SkillMatch(
                        user_skill=user_skills[best_idx],
                        market_skill=req_skill,
                        similarity_score=round(best_score, 3),
                        is_match=True,
                    ))
                else:
                    unmatched.append(req_skill)
        else:
            # Fallback: exact string matching
            user_lower = {s.lower() for s in user_skills}
            for req in required_skills:
                if req.lower() in user_lower:
                    matched.append(SkillMatch(
                        user_skill=req,
                        market_skill=req,
                        similarity_score=1.0,
                        is_match=True,
                    ))
                else:
                    unmatched.append(req)

        return matched, unmatched

    def _get_role_data(self, target_role: str) -> Optional[dict]:
        """Look up role requirements from job market data."""
        # Exact match
        if target_role in JOB_MARKET_DATA:
            return JOB_MARKET_DATA[target_role]

        # Fuzzy match using semantic similarity
        if self._loaded and self.model:
            role_names = list(JOB_MARKET_DATA.keys())
            target_emb = self.model.encode([target_role.lower()])
            role_embs = self.model.encode([r.lower() for r in role_names])

            similarities = np.dot(
                target_emb / np.linalg.norm(target_emb),
                (role_embs / np.linalg.norm(role_embs, axis=1, keepdims=True)).T
            )[0]

            best_idx = np.argmax(similarities)
            if similarities[best_idx] > 0.5:
                logger.info(
                    f"Matched '{target_role}' to '{role_names[best_idx]}' "
                    f"(sim={similarities[best_idx]:.2f})"
                )
                return JOB_MARKET_DATA[role_names[best_idx]]

        return None

    def _get_resources(self, skill: str) -> list[dict]:
        """Get learning resources for a skill."""
        # Check exact match
        if skill in LEARNING_RESOURCES:
            return LEARNING_RESOURCES[skill]

        # Check case-insensitive
        for key, resources in LEARNING_RESOURCES.items():
            if key.lower() == skill.lower():
                return resources

        # Default: generate generic resource links
        query = skill.replace(" ", "+")
        return [
            {
                "title": f"Learn {skill} - Coursera",
                "url": f"https://www.coursera.org/search?query={query}",
                "platform": "Coursera",
                "duration": "Self-paced",
            },
            {
                "title": f"{skill} Tutorial",
                "url": f"https://www.youtube.com/results?search_query={query}+tutorial",
                "platform": "YouTube",
                "duration": "Varies",
            },
        ]

    def _categorize_skill(self, skill: str) -> str:
        """Categorize a skill into broad groups."""
        categories = {
            "Programming": ["python", "javascript", "java", "c++", "typescript", "go", "rust", "ruby", "php", "sql"],
            "Frameworks": ["react", "angular", "vue", "django", "flask", "node.js", "next.js", "spring"],
            "Data & ML": ["machine learning", "deep learning", "tensorflow", "pytorch", "pandas", "numpy", "nlp"],
            "Cloud & DevOps": ["aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ci/cd"],
            "Databases": ["postgresql", "mysql", "mongodb", "redis", "elasticsearch"],
            "Tools": ["git", "jira", "figma", "tableau", "power bi"],
            "Soft Skills": ["leadership", "communication", "teamwork", "problem solving", "agile"],
        }
        skill_lower = skill.lower()
        for category, keywords in categories.items():
            if skill_lower in keywords:
                return category
        return "Other"

    def _estimate_difficulty(self, skill: str) -> SkillLevel:
        """Estimate learning difficulty for a skill."""
        advanced_skills = {
            "system design", "kubernetes", "microservices", "deep learning",
            "distributed systems", "mlops", "terraform",
        }
        beginner_skills = {
            "html", "css", "git", "agile", "jira",
            "communication", "teamwork",
        }
        if skill.lower() in advanced_skills:
            return SkillLevel.ADVANCED
        if skill.lower() in beginner_skills:
            return SkillLevel.BEGINNER
        return SkillLevel.INTERMEDIATE


# Singleton
_analyzer_instance: Optional[SkillAnalyzer] = None


def get_skill_analyzer() -> SkillAnalyzer:
    global _analyzer_instance
    if _analyzer_instance is None:
        _analyzer_instance = SkillAnalyzer()
    return _analyzer_instance
