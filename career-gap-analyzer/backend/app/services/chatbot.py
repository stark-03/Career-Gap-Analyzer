"""
AI Mentor Chatbot Service
==========================
Integrates OpenAI GPT-4 API for career mentoring conversations.
- Injects parsed resume JSON as system context
- Supports multi-turn conversations
- Stores chat history in MongoDB
"""

import logging
from datetime import datetime
from typing import Optional

import openai
from motor.motor_asyncio import AsyncIOMotorClient

from app.models.schemas import (
    ParsedResume, ChatMessage, ChatSession, ChatRequest, ChatResponse
)
from app.core.config import settings

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════
# System Prompt Template
# ═══════════════════════════════════════════════════════════

SYSTEM_PROMPT_TEMPLATE = """You are an expert AI Career Mentor with deep knowledge of hiring, 
career development, resume optimization, and interview preparation.

You have been provided with the user's parsed resume data below. Use this information 
to give personalized, actionable career advice.

## User's Resume Data:
- Name: {name}
- Current Skills: {skills}
- Work Experience: {experience_summary}
- Education: {education_summary}
- Career Gaps Detected: {gaps_summary}

## Your Capabilities:
1. **Resume Feedback**: Provide specific, constructive suggestions to improve the resume
2. **Gap Explanation Coaching**: Help craft compelling narratives for career gaps
3. **Interview Prep**: Simulate interview questions and provide feedback
4. **Skill Recommendations**: Suggest skills to learn based on target roles
5. **Career Path Guidance**: Help map out career transitions and growth plans

## Guidelines:
- Be encouraging yet honest
- Give specific, actionable advice (not generic platitudes)
- Reference the user's actual experience and skills
- When discussing gaps, be sensitive and constructive
- Suggest concrete next steps with timelines
- Ask clarifying questions when needed

Respond conversationally and supportively, as a senior mentor would."""


class ChatbotService:
    """
    GPT-4 powered career mentor chatbot with persistent MongoDB storage.

    Usage:
        service = ChatbotService()
        await service.connect()
        response = await service.chat(request, resume)
    """

    def __init__(self):
        self.client: Optional[AsyncIOMotorClient] = None
        self.db = None
        self.collection = None
        self.openai_client = None

    async def connect(self):
        """Initialize MongoDB and OpenAI connections."""
        try:
            # MongoDB connection
            self.client = AsyncIOMotorClient(settings.MONGODB_URI)
            self.db = self.client[settings.MONGODB_DB]
            self.collection = self.db["chat_sessions"]

            # Create TTL index for auto-cleanup (30 days)
            await self.collection.create_index(
                "created_at",
                expireAfterSeconds=30 * 24 * 3600,
            )

            # OpenAI client
            if settings.OPENAI_API_KEY:
                self.openai_client = openai.AsyncOpenAI(
                    api_key=settings.OPENAI_API_KEY
                )
                logger.info("OpenAI client initialized")
            else:
                logger.warning("No OpenAI API key configured - chatbot will use mock responses")

            logger.info("ChatbotService connected to MongoDB")
        except Exception as e:
            logger.error(f"ChatbotService connection failed: {e}")

    async def disconnect(self):
        """Close MongoDB connection."""
        if self.client:
            self.client.close()

    async def chat(
        self,
        request: ChatRequest,
        resume: ParsedResume,
        gap_summary: str = "",
    ) -> ChatResponse:
        """
        Process a chat message and return AI response.

        Args:
            request: ChatRequest with message and optional session_id
            resume: ParsedResume for context injection
            gap_summary: Optional gap analysis summary

        Returns:
            ChatResponse with AI response and session_id
        """
        # Load or create session
        session = await self._get_or_create_session(
            request.session_id, request.resume_id
        )

        # Add user message to history
        user_msg = ChatMessage(role="user", content=request.message)
        session.messages.append(user_msg)

        # Build messages for GPT-4
        system_prompt = self._build_system_prompt(resume, gap_summary)
        messages = self._build_api_messages(system_prompt, session.messages)

        # Get AI response
        ai_response = await self._get_ai_response(messages)

        # Add assistant message to history
        assistant_msg = ChatMessage(role="assistant", content=ai_response)
        session.messages.append(assistant_msg)
        session.updated_at = datetime.utcnow()

        # Persist to MongoDB
        await self._save_session(session)

        return ChatResponse(
            session_id=session.session_id,
            response=ai_response,
        )

    async def get_session_history(self, session_id: str) -> list[ChatMessage]:
        """Retrieve full chat history for a session."""
        if not self.collection:
            return []

        doc = await self.collection.find_one({"session_id": session_id})
        if doc and "messages" in doc:
            return [
                ChatMessage(**msg) for msg in doc["messages"]
                if msg.get("role") != "system"
            ]
        return []

    async def _get_or_create_session(
        self,
        session_id: Optional[str],
        resume_id: str,
    ) -> ChatSession:
        """Load existing session or create a new one."""
        if session_id and self.collection:
            doc = await self.collection.find_one({"session_id": session_id})
            if doc:
                return ChatSession(
                    session_id=doc["session_id"],
                    resume_id=doc["resume_id"],
                    messages=[ChatMessage(**m) for m in doc.get("messages", [])],
                    created_at=doc.get("created_at", datetime.utcnow()),
                    updated_at=doc.get("updated_at", datetime.utcnow()),
                )

        # Create new session
        return ChatSession(resume_id=resume_id)

    async def _save_session(self, session: ChatSession):
        """Persist session to MongoDB (upsert)."""
        if not self.collection:
            return

        doc = {
            "session_id": session.session_id,
            "resume_id": session.resume_id,
            "messages": [m.model_dump() for m in session.messages],
            "created_at": session.created_at,
            "updated_at": session.updated_at,
        }

        await self.collection.update_one(
            {"session_id": session.session_id},
            {"$set": doc},
            upsert=True,
        )

    def _build_system_prompt(self, resume: ParsedResume, gap_summary: str) -> str:
        """Build the system prompt with injected resume data."""
        # Summarize work experience
        exp_lines = []
        for exp in resume.work_experience:
            dates = ""
            if exp.start_date:
                dates = f"{exp.start_date.strftime('%b %Y')}"
                if exp.end_date:
                    dates += f" - {exp.end_date.strftime('%b %Y')}"
                else:
                    dates += " - Present"
            exp_lines.append(f"  • {exp.title} at {exp.company} ({dates})")

        # Summarize education
        edu_lines = []
        for edu in resume.education:
            edu_lines.append(f"  • {edu.degree} from {edu.institution}")

        return SYSTEM_PROMPT_TEMPLATE.format(
            name=resume.name or "Unknown",
            skills=", ".join(resume.skills[:20]) or "Not specified",
            experience_summary="\n".join(exp_lines) or "No experience listed",
            education_summary="\n".join(edu_lines) or "No education listed",
            gaps_summary=gap_summary or "No gaps detected",
        )

    def _build_api_messages(
        self,
        system_prompt: str,
        history: list[ChatMessage],
    ) -> list[dict]:
        """
        Build the messages array for the OpenAI API.
        Includes system prompt + last N conversation turns.
        """
        messages = [{"role": "system", "content": system_prompt}]

        # Keep last 20 messages to stay within context window
        recent = history[-20:]
        for msg in recent:
            if msg.role in ("user", "assistant"):
                messages.append({
                    "role": msg.role,
                    "content": msg.content,
                })

        return messages

    async def _get_ai_response(self, messages: list[dict]) -> str:
        """
        Call GPT-4 API for response generation.
        Falls back to a mock response if API key is not configured.
        """
        if self.openai_client:
            try:
                response = await self.openai_client.chat.completions.create(
                    model=settings.OPENAI_MODEL,
                    messages=messages,
                    max_tokens=1000,
                    temperature=0.7,
                    top_p=0.95,
                )
                return response.choices[0].message.content
            except openai.APIError as e:
                logger.error(f"OpenAI API error: {e}")
                return (
                    "I'm having trouble connecting to my AI backend right now. "
                    "Please try again in a moment."
                )
            except Exception as e:
                logger.error(f"Unexpected error calling OpenAI: {e}")
                return "An unexpected error occurred. Please try again."

        # Mock response for development without API key
        return self._generate_mock_response(messages)

    def _generate_mock_response(self, messages: list[dict]) -> str:
        """Generate a helpful mock response for development."""
        last_user_msg = ""
        for msg in reversed(messages):
            if msg["role"] == "user":
                last_user_msg = msg["content"].lower()
                break

        if "gap" in last_user_msg:
            return (
                "Career gaps are more common than you think! Here are some strategies:\n\n"
                "1. **Frame it positively** — Focus on what you learned or accomplished\n"
                "2. **Be honest but brief** — A one-sentence explanation is usually enough\n"
                "3. **Show growth** — Mention any courses, certifications, or projects\n\n"
                "Would you like me to help craft a specific explanation for any of your gaps?"
            )
        elif "interview" in last_user_msg:
            return (
                "Let's prepare for your interviews! Based on your resume, "
                "here are common questions you should prepare for:\n\n"
                "1. 'Tell me about yourself' — Focus on your recent experience\n"
                "2. 'Why are you looking for a change?' — Be positive about growth\n"
                "3. Technical questions related to your listed skills\n\n"
                "Want me to do a mock interview session?"
            )
        else:
            return (
                "Thanks for your question! Based on your resume, I can help with:\n\n"
                "• **Resume optimization** — Making your experience shine\n"
                "• **Gap explanations** — Crafting compelling narratives\n"
                "• **Interview prep** — Practice common questions\n"
                "• **Skill roadmap** — Planning your next career steps\n\n"
                "What would you like to focus on?"
            )


# Singleton
_chatbot_instance: Optional[ChatbotService] = None


async def get_chatbot_service() -> ChatbotService:
    global _chatbot_instance
    if _chatbot_instance is None:
        _chatbot_instance = ChatbotService()
        await _chatbot_instance.connect()
    return _chatbot_instance
