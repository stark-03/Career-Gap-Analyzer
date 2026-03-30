"""
Gap Detection Engine
====================
Identifies and classifies career gaps in parsed resumes.

1. Compares consecutive job end/start dates
2. Flags gaps > 3 months
3. Classifies gap type using a DistilBERT classifier on surrounding context
"""

import logging
from datetime import date
from typing import Optional

import numpy as np
import torch
from transformers import (
    DistilBertTokenizer,
    DistilBertForSequenceClassification,
)

from app.models.schemas import (
    ParsedResume, CareerGap, GapAnalysisResult, GapType, WorkExperience
)
from app.core.config import settings

logger = logging.getLogger(__name__)

# Gap type label mapping for the classifier
GAP_TYPE_LABELS = {
    0: GapType.EDUCATION,
    1: GapType.HEALTH,
    2: GapType.RELOCATION,
    3: GapType.PERSONAL,
    4: GapType.UNEMPLOYMENT,
}

# Context keywords used as fallback classification
GAP_CONTEXT_KEYWORDS = {
    GapType.EDUCATION: [
        "university", "college", "degree", "master", "phd", "bootcamp",
        "certification", "course", "study", "school", "program", "mba",
        "training", "fellowship", "residency",
    ],
    GapType.HEALTH: [
        "health", "medical", "surgery", "recovery", "treatment",
        "disability", "leave", "sabbatical", "wellness",
    ],
    GapType.RELOCATION: [
        "relocation", "moved", "relocated", "immigrat", "visa",
        "country", "city", "state", "abroad", "international",
    ],
    GapType.PERSONAL: [
        "family", "parental", "maternity", "paternity", "childcare",
        "caregiv", "personal", "travel", "volunteer", "gap year",
    ],
}

# Minimum gap duration to flag (in months)
MIN_GAP_MONTHS = 3


class GapClassifier:
    """
    DistilBERT-based classifier for career gap types.

    In production, this would be fine-tuned on labeled gap data.
    Here we provide the architecture and a keyword-enhanced fallback.
    """

    def __init__(self):
        self.tokenizer = None
        self.model = None
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self._loaded = False

    def load_model(self):
        """Load the DistilBERT model for sequence classification."""
        if self._loaded:
            return
        try:
            logger.info("Loading DistilBERT gap classifier...")
            self.tokenizer = DistilBertTokenizer.from_pretrained(
                settings.GAP_CLASSIFIER_MODEL
            )
            self.model = DistilBertForSequenceClassification.from_pretrained(
                settings.GAP_CLASSIFIER_MODEL,
                num_labels=len(GAP_TYPE_LABELS),
            )
            self.model.to(self.device)
            self.model.eval()
            self._loaded = True
            logger.info("DistilBERT classifier loaded successfully")
        except Exception as e:
            logger.warning(f"Could not load DistilBERT model: {e}. Using keyword fallback.")
            self._loaded = False

    def classify(self, context_text: str) -> tuple[GapType, float]:
        """
        Classify the gap type from surrounding resume text context.

        Args:
            context_text: Combined text from jobs before and after the gap

        Returns:
            (gap_type, confidence_score)
        """
        # Try DistilBERT classification first
        if self._loaded and self.model and self.tokenizer:
            try:
                return self._classify_with_model(context_text)
            except Exception as e:
                logger.warning(f"Model classification failed: {e}")

        # Fallback to keyword-based classification
        return self._classify_with_keywords(context_text)

    def _classify_with_model(self, text: str) -> tuple[GapType, float]:
        """Run DistilBERT inference for gap classification."""
        inputs = self.tokenizer(
            text,
            truncation=True,
            max_length=256,
            padding="max_length",
            return_tensors="pt",
        ).to(self.device)

        with torch.no_grad():
            outputs = self.model(**inputs)
            logits = outputs.logits
            probs = torch.softmax(logits, dim=-1)
            pred_idx = torch.argmax(probs, dim=-1).item()
            confidence = probs[0][pred_idx].item()

        gap_type = GAP_TYPE_LABELS.get(pred_idx, GapType.UNKNOWN)
        return gap_type, confidence

    def _classify_with_keywords(self, text: str) -> tuple[GapType, float]:
        """
        Keyword-based gap classification fallback.
        Scores each gap type by counting matching keywords in context.
        """
        text_lower = text.lower()
        scores = {}

        for gap_type, keywords in GAP_CONTEXT_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in text_lower)
            if score > 0:
                scores[gap_type] = score

        if scores:
            best_type = max(scores, key=scores.get)
            # Normalize confidence based on keyword matches
            max_score = max(scores.values())
            confidence = min(max_score / 5.0, 0.95)  # Cap at 0.95
            return best_type, confidence

        return GapType.UNEMPLOYMENT, 0.3


class GapDetectionEngine:
    """
    Core gap detection engine.

    Workflow:
    1. Sort work experiences chronologically
    2. Compare consecutive end/start dates
    3. Flag gaps > 3 months
    4. Classify each gap using DistilBERT
    5. Compute risk scores
    """

    def __init__(self):
        self.classifier = GapClassifier()

    def analyze(self, resume: ParsedResume) -> GapAnalysisResult:
        """
        Run full gap analysis on a parsed resume.

        Args:
            resume: ParsedResume with work_experience list

        Returns:
            GapAnalysisResult with detected gaps and metrics
        """
        # Load classifier (lazy initialization)
        self.classifier.load_model()

        experiences = resume.work_experience
        if len(experiences) < 2:
            return GapAnalysisResult(
                resume_id=resume.id,
                gaps=[],
                total_career_months=self._total_career_months(experiences),
                total_gap_months=0,
                gap_ratio=0.0,
                risk_score=0.0,
            )

        # Sort by start date ascending
        sorted_exp = sorted(
            experiences,
            key=lambda x: x.start_date or date.min
        )

        # Detect gaps between consecutive positions
        gaps = []
        for i in range(len(sorted_exp) - 1):
            current_job = sorted_exp[i]
            next_job = sorted_exp[i + 1]

            gap = self._detect_gap(current_job, next_job, resume.raw_text)
            if gap:
                gaps.append(gap)

        # Calculate metrics
        total_career = self._total_career_months(sorted_exp)
        total_gap = sum(g.duration_months for g in gaps)
        gap_ratio = (total_gap / total_career * 100) if total_career > 0 else 0
        risk_score = self._calculate_risk_score(gaps, gap_ratio)

        return GapAnalysisResult(
            resume_id=resume.id,
            gaps=gaps,
            total_career_months=round(total_career, 1),
            total_gap_months=round(total_gap, 1),
            gap_ratio=round(gap_ratio, 1),
            risk_score=round(risk_score, 1),
        )

    def _detect_gap(
        self,
        current: WorkExperience,
        next_job: WorkExperience,
        full_text: str,
    ) -> Optional[CareerGap]:
        """
        Check for a gap between two consecutive work experiences.
        Returns CareerGap if gap > MIN_GAP_MONTHS, else None.
        """
        # Need end date for current and start date for next
        end_date = current.end_date
        start_date = next_job.start_date

        if not end_date or not start_date:
            return None

        # Calculate gap duration in months
        gap_days = (start_date - end_date).days
        gap_months = gap_days / 30.44  # Average days per month

        if gap_months < MIN_GAP_MONTHS:
            return None

        # Build context for classification
        context = (
            f"Left position: {current.title} at {current.company}. "
            f"{current.description} "
            f"Next position: {next_job.title} at {next_job.company}. "
            f"{next_job.description}"
        )

        # Classify the gap
        gap_type, confidence = self.classifier.classify(context)

        # Generate recommendation
        recommendation = self._generate_recommendation(gap_type, gap_months)

        return CareerGap(
            start_date=end_date,
            end_date=start_date,
            duration_months=round(gap_months, 1),
            gap_type=gap_type,
            confidence=round(confidence, 2),
            context_before=f"{current.title} at {current.company}",
            context_after=f"{next_job.title} at {next_job.company}",
            surrounding_text=context[:500],
            recommendation=recommendation,
        )

    def _total_career_months(self, experiences: list[WorkExperience]) -> float:
        """Calculate total career span in months."""
        if not experiences:
            return 0

        dates = []
        for exp in experiences:
            if exp.start_date:
                dates.append(exp.start_date)
            if exp.end_date:
                dates.append(exp.end_date)

        if len(dates) < 2:
            return 0

        earliest = min(dates)
        latest = max(dates)
        return (latest - earliest).days / 30.44

    def _calculate_risk_score(self, gaps: list[CareerGap], gap_ratio: float) -> float:
        """
        Calculate an overall risk score (0-100) based on:
        - Number of gaps
        - Total gap duration
        - Gap types (unemployment gaps are riskier)
        - Recency (recent gaps weighted more)
        """
        if not gaps:
            return 0.0

        score = 0.0

        # Factor 1: Gap ratio (0-30 points)
        score += min(gap_ratio * 2, 30)

        # Factor 2: Number of gaps (0-20 points)
        score += min(len(gaps) * 5, 20)

        # Factor 3: Gap types (0-30 points)
        type_weights = {
            GapType.UNEMPLOYMENT: 6,
            GapType.UNKNOWN: 5,
            GapType.PERSONAL: 3,
            GapType.HEALTH: 2,
            GapType.RELOCATION: 2,
            GapType.EDUCATION: 1,
        }
        for gap in gaps:
            score += type_weights.get(gap.gap_type, 3)

        # Factor 4: Recent gaps (0-20 points)
        today = date.today()
        for gap in gaps:
            recency_months = (today - gap.end_date).days / 30.44
            if recency_months < 12:
                score += 10
            elif recency_months < 24:
                score += 5

        return min(score, 100)

    def _generate_recommendation(self, gap_type: GapType, duration: float) -> str:
        """Generate actionable recommendation for addressing a gap."""
        recommendations = {
            GapType.EDUCATION: (
                "This educational gap strengthens your profile. Highlight specific "
                "skills, projects, or certifications gained during this period."
            ),
            GapType.HEALTH: (
                "Health-related gaps are common and protected. Simply note you took "
                "time for personal health. Focus on skills maintained or learned."
            ),
            GapType.RELOCATION: (
                "Frame this as expanding your professional network and perspective. "
                "Highlight any cross-cultural experience or new market knowledge."
            ),
            GapType.PERSONAL: (
                "Personal gaps for family or travel show life experience. "
                "If relevant, mention transferable skills like project management "
                "or budget planning."
            ),
            GapType.UNEMPLOYMENT: (
                "Address proactively: mention freelance work, open-source contributions, "
                "online courses, or volunteer work during this period."
            ),
            GapType.UNKNOWN: (
                "Consider adding context for this gap in your resume. "
                "Even brief explanations help hiring managers."
            ),
        }
        base = recommendations.get(gap_type, recommendations[GapType.UNKNOWN])
        if duration > 12:
            base += (
                f" At {duration:.0f} months, this is a significant gap. "
                "Consider preparing a clear narrative for interviews."
            )
        return base


# Module-level singleton
_engine_instance: Optional[GapDetectionEngine] = None


def get_gap_engine() -> GapDetectionEngine:
    """Get or create the singleton GapDetectionEngine."""
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = GapDetectionEngine()
    return _engine_instance
