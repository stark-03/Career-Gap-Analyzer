/**
 * API Client
 * ===========
 * Centralized API communication layer with error handling and type safety.
 */

import type {
  ResumeUploadResponse,
  GapAnalysisResult,
  SkillAnalysisResult,
  ChatRequest,
  ChatResponse,
  CareerRoadmap,
  DashboardData,
  RoadmapDuration,
  AvailableRolesResponse,
} from "../types";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000/api";

// ── Generic Fetch Wrapper ───────────────────────────────

async function apiFetch<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE}${endpoint}`;

  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
    ...options,
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(
      errorData.detail || `API Error: ${response.status} ${response.statusText}`
    );
  }

  return response.json();
}

// ── Resume Endpoints ────────────────────────────────────

export async function uploadResume(file: File): Promise<ResumeUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_BASE}/resume/upload`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || "Upload failed");
  }

  return response.json();
}

// ── Gap Analysis ────────────────────────────────────────

export async function analyzeGaps(
  resumeId: string
): Promise<GapAnalysisResult> {
  return apiFetch<GapAnalysisResult>("/gaps/analyze", {
    method: "POST",
    body: JSON.stringify({ resume_id: resumeId }),
  });
}

// ── Skill Analysis ──────────────────────────────────────

export async function analyzeSkills(
  resumeId: string,
  targetRole: string
): Promise<SkillAnalysisResult> {
  return apiFetch<SkillAnalysisResult>("/skills/analyze", {
    method: "POST",
    body: JSON.stringify({
      resume_id: resumeId,
      target_role: targetRole,
    }),
  });
}

export async function getAvailableRoles(): Promise<AvailableRolesResponse> {
  return apiFetch<AvailableRolesResponse>("/skills/roles");
}

// ── Chat ────────────────────────────────────────────────

export async function sendChatMessage(
  request: ChatRequest
): Promise<ChatResponse> {
  return apiFetch<ChatResponse>("/chat", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

// ── Roadmap ─────────────────────────────────────────────

export async function generateRoadmap(
  resumeId: string,
  targetRole: string,
  duration: RoadmapDuration,
  missingSkills: string[] = []
): Promise<CareerRoadmap> {
  return apiFetch<CareerRoadmap>("/roadmap/generate", {
    method: "POST",
    body: JSON.stringify({
      resume_id: resumeId,
      target_role: targetRole,
      duration: duration,
      missing_skills: missingSkills,
    }),
  });
}

export function getRoadmapPdfUrl(resumeId: string): string {
  return `${API_BASE}/roadmap/export/${resumeId}`;
}

// ── Dashboard ───────────────────────────────────────────

export async function getDashboardData(
  resumeId: string
): Promise<DashboardData> {
  return apiFetch<DashboardData>(`/dashboard/${resumeId}`);
}
