/**
 * TypeScript Type Definitions
 * ============================
 * Mirrors the backend Pydantic models for type-safe API communication.
 */

// ═══════════════════════════════════════════════════════════
// Enums
// ═══════════════════════════════════════════════════════════

export enum GapType {
  EDUCATION = "Education",
  HEALTH = "Health",
  RELOCATION = "Relocation",
  PERSONAL = "Personal",
  UNEMPLOYMENT = "Unemployment",
  UNKNOWN = "Unknown",
}

export enum SkillLevel {
  BEGINNER = "Beginner",
  INTERMEDIATE = "Intermediate",
  ADVANCED = "Advanced",
  EXPERT = "Expert",
}

export enum RoadmapDuration {
  THREE_MONTHS = "3_months",
  SIX_MONTHS = "6_months",
  TWELVE_MONTHS = "12_months",
}

// ═══════════════════════════════════════════════════════════
// Resume Types
// ═══════════════════════════════════════════════════════════

export interface WorkExperience {
  id: string;
  company: string;
  title: string;
  start_date: string | null;
  end_date: string | null;
  description: string;
  skills: string[];
  is_current: boolean;
}

export interface Education {
  institution: string;
  degree: string;
  field_of_study: string;
  start_date: string | null;
  end_date: string | null;
  gpa: number | null;
}

export interface ParsedResume {
  id: string;
  raw_text: string;
  name: string;
  email: string;
  phone: string;
  summary: string;
  work_experience: WorkExperience[];
  education: Education[];
  skills: string[];
  certifications: string[];
  parsed_at: string;
}

// ═══════════════════════════════════════════════════════════
// Gap Analysis Types
// ═══════════════════════════════════════════════════════════

export interface CareerGap {
  id: string;
  start_date: string;
  end_date: string;
  duration_months: number;
  gap_type: GapType;
  confidence: number;
  context_before: string;
  context_after: string;
  surrounding_text: string;
  recommendation: string;
}

export interface GapAnalysisResult {
  resume_id: string;
  gaps: CareerGap[];
  total_career_months: number;
  total_gap_months: number;
  gap_ratio: number;
  risk_score: number;
}

// ═══════════════════════════════════════════════════════════
// Skill Analysis Types
// ═══════════════════════════════════════════════════════════

export interface SkillMatch {
  user_skill: string;
  market_skill: string;
  similarity_score: number;
  is_match: boolean;
}

export interface LearningResource {
  title: string;
  url: string;
  platform: string;
  duration: string;
  is_free: boolean;
}

export interface SkillGapItem {
  skill: string;
  importance: number;
  category: string;
  difficulty: SkillLevel;
  learning_resources: LearningResource[];
}

export interface SkillAnalysisResult {
  resume_id: string;
  target_role: string;
  matched_skills: SkillMatch[];
  missing_skills: SkillGapItem[];
  match_percentage: number;
  top_strengths: string[];
  critical_gaps: string[];
}

// ═══════════════════════════════════════════════════════════
// Chat Types
// ═══════════════════════════════════════════════════════════

export interface ChatMessage {
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: string;
}

export interface ChatRequest {
  session_id?: string;
  resume_id: string;
  message: string;
}

export interface ChatResponse {
  session_id: string;
  response: string;
  timestamp: string;
}

// ═══════════════════════════════════════════════════════════
// Roadmap Types
// ═══════════════════════════════════════════════════════════

export interface RoadmapMilestone {
  month: number;
  title: string;
  skills_to_learn: string[];
  resources: LearningResource[];
  projects: string[];
  expected_outcome: string;
}

export interface CareerRoadmap {
  id: string;
  resume_id: string;
  target_role: string;
  duration: RoadmapDuration;
  milestones: RoadmapMilestone[];
  summary: string;
  generated_at: string;
}

// ═══════════════════════════════════════════════════════════
// Dashboard Types
// ═══════════════════════════════════════════════════════════

export interface TimelineEntry {
  label: string;
  start: string | null;
  end: string | null;
  type: "employment" | "gap";
  duration_months?: number;
  confidence?: number;
}

export interface SkillHeatmapEntry {
  skill: string;
  score: number;
  status: "matched" | "missing";
  importance?: number;
}

export interface DashboardData {
  resume: ParsedResume | null;
  gap_analysis: GapAnalysisResult | null;
  skill_analysis: SkillAnalysisResult | null;
  roadmap: CareerRoadmap | null;
  timeline_data: TimelineEntry[];
  skill_heatmap_data: SkillHeatmapEntry[];
}

// ═══════════════════════════════════════════════════════════
// API Response Types
// ═══════════════════════════════════════════════════════════

export interface ResumeUploadResponse {
  resume_id: string;
  parsed_resume: ParsedResume;
  message: string;
}

export interface RoadmapRequest {
  resume_id: string;
  target_role: string;
  duration: RoadmapDuration;
  missing_skills: string[];
}

export interface AvailableRolesResponse {
  roles: string[];
}
