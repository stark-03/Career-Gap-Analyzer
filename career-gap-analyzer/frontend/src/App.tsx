import { useState, useEffect, useRef, useCallback } from "react";
import {
  Chart as ChartJS,
  CategoryScale, LinearScale, BarElement, PointElement,
  LineElement, ArcElement, Tooltip, Legend, Filler,
} from "chart.js";
import { Bar, Doughnut, Line } from "react-chartjs-2";

ChartJS.register(
  CategoryScale, LinearScale, BarElement, PointElement,
  LineElement, ArcElement, Tooltip, Legend, Filler
);

/* ═══════════════════════════════════════════════════════════
   Type Definitions (mirroring backend schemas)
   ═══════════════════════════════════════════════════════════ */

interface WorkExperience {
  id: string; company: string; title: string;
  start_date: string | null; end_date: string | null;
  description: string; skills: string[]; is_current: boolean;
}
interface Education {
  institution: string; degree: string; field_of_study: string;
  start_date: string | null; end_date: string | null;
}
interface ParsedResume {
  id: string; name: string; email: string; phone: string;
  summary: string; work_experience: WorkExperience[];
  education: Education[]; skills: string[]; certifications: string[];
}
interface CareerGap {
  id: string; start_date: string; end_date: string;
  duration_months: number; gap_type: string; confidence: number;
  context_before: string; context_after: string; recommendation: string;
}
interface GapAnalysis {
  gaps: CareerGap[]; total_career_months: number;
  total_gap_months: number; gap_ratio: number; risk_score: number;
}
interface SkillMatch { user_skill: string; market_skill: string; similarity_score: number; }
interface SkillGapItem {
  skill: string; importance: number; category: string;
  difficulty: string; learning_resources: { title: string; url: string; platform: string }[];
}
interface SkillAnalysis {
  target_role: string; matched_skills: SkillMatch[];
  missing_skills: SkillGapItem[]; match_percentage: number;
  top_strengths: string[]; critical_gaps: string[];
}
interface RoadmapMilestone {
  month: number; title: string; skills_to_learn: string[];
  resources: { title: string; url: string; platform: string }[];
  projects: string[]; expected_outcome: string;
}
interface Roadmap {
  target_role: string; duration: string;
  milestones: RoadmapMilestone[]; summary: string;
}
interface ChatMsg { role: "user" | "assistant"; content: string; }

type Tab = "upload" | "dashboard" | "skills" | "chat" | "roadmap";

/* ═══════════════════════════════════════════════════════════
   Demo Data — used when backend is not connected
   ═══════════════════════════════════════════════════════════ */

const DEMO_RESUME: ParsedResume = {
  id: "demo-001", name: "Sarah Chen", email: "sarah.chen@email.com",
  phone: "+1 (555) 234-5678",
  summary: "Full-stack engineer with 6+ years building scalable web applications. Passionate about clean code, performance optimization, and mentoring junior developers.",
  work_experience: [
    { id: "w1", company: "TechCorp Inc", title: "Senior Software Engineer", start_date: "2022-03-01", end_date: null, description: "Leading a team of 5 engineers building microservices architecture", skills: ["React", "Node.js", "AWS", "Docker"], is_current: true },
    { id: "w2", company: "StartupXYZ", title: "Software Engineer", start_date: "2019-06-01", end_date: "2021-08-01", description: "Built real-time data pipeline processing 1M+ events/day", skills: ["Python", "Kafka", "PostgreSQL"], is_current: false },
    { id: "w3", company: "DataFlow Systems", title: "Junior Developer", start_date: "2017-01-01", end_date: "2019-01-01", description: "Developed REST APIs and frontend dashboards", skills: ["JavaScript", "Flask", "MySQL"], is_current: false },
  ],
  education: [
    { institution: "MIT", degree: "B.S. Computer Science", field_of_study: "Computer Science", start_date: "2013-09-01", end_date: "2017-06-01" },
  ],
  skills: ["Python", "JavaScript", "TypeScript", "React", "Node.js", "AWS", "Docker", "PostgreSQL", "Git", "Agile", "REST API", "SQL", "Flask", "Kafka"],
  certifications: ["AWS Solutions Architect Associate", "Kubernetes CKA"],
};

const DEMO_GAPS: GapAnalysis = {
  gaps: [
    { id: "g1", start_date: "2021-08-01", end_date: "2022-03-01", duration_months: 7, gap_type: "Personal", confidence: 0.78, context_before: "Software Engineer at StartupXYZ", context_after: "Senior Software Engineer at TechCorp Inc", recommendation: "Frame this as expanding your professional network and investing in personal growth. Mention any freelance or open-source contributions during this period." },
    { id: "g2", start_date: "2019-01-01", end_date: "2019-06-01", duration_months: 5, gap_type: "Education", confidence: 0.85, context_before: "Junior Developer at DataFlow Systems", context_after: "Software Engineer at StartupXYZ", recommendation: "This educational gap strengthens your profile. Highlight specific skills, projects, or certifications gained during this period." },
  ],
  total_career_months: 98, total_gap_months: 12, gap_ratio: 12.2, risk_score: 32,
};

const DEMO_SKILLS: SkillAnalysis = {
  target_role: "Senior Full Stack Engineer",
  matched_skills: [
    { user_skill: "React", market_skill: "React", similarity_score: 1.0 },
    { user_skill: "Node.js", market_skill: "Node.js", similarity_score: 1.0 },
    { user_skill: "TypeScript", market_skill: "TypeScript", similarity_score: 1.0 },
    { user_skill: "AWS", market_skill: "AWS", similarity_score: 0.95 },
    { user_skill: "Docker", market_skill: "Docker", similarity_score: 1.0 },
    { user_skill: "PostgreSQL", market_skill: "PostgreSQL", similarity_score: 1.0 },
    { user_skill: "REST API", market_skill: "REST API", similarity_score: 0.92 },
    { user_skill: "Git", market_skill: "Git", similarity_score: 1.0 },
  ],
  missing_skills: [
    { skill: "Kubernetes", importance: 0.9, category: "Cloud & DevOps", difficulty: "Advanced", learning_resources: [{ title: "Kubernetes for Beginners", url: "https://youtube.com", platform: "YouTube" }] },
    { skill: "GraphQL", importance: 0.7, category: "Frameworks", difficulty: "Intermediate", learning_resources: [{ title: "GraphQL Full Course", url: "https://coursera.org", platform: "Coursera" }] },
    { skill: "System Design", importance: 0.9, category: "Other", difficulty: "Advanced", learning_resources: [{ title: "System Design Primer", url: "https://github.com", platform: "GitHub" }] },
    { skill: "CI/CD", importance: 0.8, category: "Cloud & DevOps", difficulty: "Intermediate", learning_resources: [{ title: "CI/CD Pipeline Tutorial", url: "https://youtube.com", platform: "YouTube" }] },
    { skill: "Redis", importance: 0.6, category: "Databases", difficulty: "Intermediate", learning_resources: [{ title: "Redis University", url: "https://university.redis.com", platform: "Redis" }] },
  ],
  match_percentage: 68.4,
  top_strengths: ["React", "Node.js", "TypeScript", "AWS", "Docker"],
  critical_gaps: ["Kubernetes", "System Design"],
};

const DEMO_ROADMAP: Roadmap = {
  target_role: "Senior Full Stack Engineer", duration: "6_months",
  summary: "6-month roadmap: 5 skills to develop across 6 phases targeting Senior Full Stack Engineer.",
  milestones: [
    { month: 1, title: "Assessment & Foundations", skills_to_learn: ["System Design basics"], resources: [{ title: "System Design Primer", url: "https://github.com/donnemartin/system-design-primer", platform: "GitHub" }], projects: ["Design a URL shortener system"], expected_outcome: "Understand core system design patterns" },
    { month: 2, title: "Container Orchestration", skills_to_learn: ["Kubernetes", "Helm"], resources: [{ title: "Kubernetes Course", url: "https://youtube.com", platform: "YouTube" }], projects: ["Deploy a multi-service app on K8s"], expected_outcome: "Manage K8s clusters and deployments" },
    { month: 3, title: "API & Caching", skills_to_learn: ["GraphQL", "Redis"], resources: [{ title: "GraphQL Tutorial", url: "https://coursera.org", platform: "Coursera" }], projects: ["Build a GraphQL API with Redis caching"], expected_outcome: "Design efficient API layers" },
    { month: 4, title: "DevOps Pipeline", skills_to_learn: ["CI/CD", "GitHub Actions"], resources: [{ title: "CI/CD Pipeline Course", url: "https://youtube.com", platform: "YouTube" }], projects: ["Set up full CI/CD for a project"], expected_outcome: "Automate testing and deployment" },
    { month: 5, title: "Advanced Projects", skills_to_learn: ["Microservices patterns"], resources: [{ title: "Microservices Course", url: "https://coursera.org", platform: "Coursera" }], projects: ["Build a distributed e-commerce system"], expected_outcome: "Senior-level architecture skills" },
    { month: 6, title: "Portfolio & Job Prep", skills_to_learn: ["Interview prep"], resources: [{ title: "Tech Interview Handbook", url: "https://github.com/yangshun/tech-interview-handbook", platform: "GitHub" }], projects: ["Polish portfolio, mock interviews"], expected_outcome: "Ready for senior-level interviews" },
  ],
};

const DEMO_CHAT: ChatMsg[] = [
  { role: "user", content: "How should I explain the 7-month gap between StartupXYZ and TechCorp?" },
  { role: "assistant", content: "Great question! For that gap, here's a strong approach:\n\n**Frame it positively:** \"I took intentional time between roles to invest in professional development and recharge after an intense startup experience.\"\n\n**Be specific about what you did:**\n- Mention any freelance projects, open-source contributions, or side projects\n- Highlight courses or certifications you completed\n- Note any volunteering or mentoring\n\n**Keep it brief in interviews:** One or two sentences is enough. Interviewers care more about what you learned than the gap itself.\n\nWould you like me to help you craft a specific response for interviews?" },
];

/* ═══════════════════════════════════════════════════════════
   Utility Helpers
   ═══════════════════════════════════════════════════════════ */

const fmt = (d: string | null) => {
  if (!d) return "Present";
  return new Date(d).toLocaleDateString("en-US", { year: "numeric", month: "short" });
};

const gapColor = (type: string) => {
  const map: Record<string, string> = {
    Education: "#6366f1", Health: "#f59e0b", Relocation: "#06b6d4",
    Personal: "#8b5cf6", Unemployment: "#ef4444", Unknown: "#9ca3af",
  };
  return map[type] || "#9ca3af";
};

const riskLabel = (score: number) => {
  if (score < 25) return { text: "Low Risk", color: "#10b981" };
  if (score < 50) return { text: "Moderate", color: "#f59e0b" };
  if (score < 75) return { text: "High Risk", color: "#f97316" };
  return { text: "Critical", color: "#ef4444" };
};

/* ═══════════════════════════════════════════════════════════
   Sub-components
   ═══════════════════════════════════════════════════════════ */

function ScoreCard({ label, value, sub, color }: { label: string; value: string; sub?: string; color: string }) {
  return (
    <div style={{
      background: "rgba(255,255,255,0.04)", borderRadius: 16,
      padding: "24px 28px", border: "1px solid rgba(255,255,255,0.06)",
      flex: "1 1 200px", minWidth: 180,
    }}>
      <div style={{ fontSize: 12, color: "#8b8fa3", textTransform: "uppercase", letterSpacing: 1.2, marginBottom: 8 }}>{label}</div>
      <div style={{ fontSize: 32, fontWeight: 700, color, lineHeight: 1.1 }}>{value}</div>
      {sub && <div style={{ fontSize: 12, color: "#6b7094", marginTop: 6 }}>{sub}</div>}
    </div>
  );
}

function Badge({ text, color = "#6366f1" }: { text: string; color?: string }) {
  return (
    <span style={{
      display: "inline-block", padding: "4px 12px", borderRadius: 20,
      fontSize: 11, fontWeight: 600, background: `${color}20`, color,
      border: `1px solid ${color}30`, margin: "2px 4px 2px 0",
    }}>{text}</span>
  );
}

/* ═══════════════════════════════════════════════════════════
   Main App Component
   ═══════════════════════════════════════════════════════════ */

export default function CareerGapAnalyzer() {
  const [tab, setTab] = useState<Tab>("upload");
  const [resume, setResume] = useState<ParsedResume | null>(null);
  const [gaps, setGaps] = useState<GapAnalysis | null>(null);
  const [skills, setSkills] = useState<SkillAnalysis | null>(null);
  const [roadmap, setRoadmap] = useState<Roadmap | null>(null);
  const [chatMsgs, setChatMsgs] = useState<ChatMsg[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [targetRole, setTargetRole] = useState("Senior Full Stack Engineer");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);

  // Auto-scroll chat
  useEffect(() => { chatEndRef.current?.scrollIntoView({ behavior: "smooth" }); }, [chatMsgs]);

  // Load demo data
  const loadDemo = useCallback(() => {
    setLoading(true);
    setTimeout(() => {
      setResume(DEMO_RESUME);
      setGaps(DEMO_GAPS);
      setSkills(DEMO_SKILLS);
      setRoadmap(DEMO_ROADMAP);
      setChatMsgs(DEMO_CHAT);
      setTab("dashboard");
      setLoading(false);
    }, 800);
  }, []);

  const handleUpload = useCallback(async () => {
    if (!uploadFile) return;
    setLoading(true);
    // In production: call uploadResume(uploadFile)
    // For demo, simulate processing
    setTimeout(() => {
      loadDemo();
    }, 1500);
  }, [uploadFile, loadDemo]);

  const handleChat = useCallback(() => {
    if (!chatInput.trim()) return;
    const userMsg: ChatMsg = { role: "user", content: chatInput };
    setChatMsgs(prev => [...prev, userMsg]);
    setChatInput("");
    // Simulate AI response
    setTimeout(() => {
      const aiMsg: ChatMsg = {
        role: "assistant",
        content: "Based on your resume, I'd recommend focusing on strengthening your system design skills — it's one of the most impactful areas for senior-level roles. You already have strong fundamentals with your microservices experience at StartupXYZ. Want me to suggest some specific practice problems or mock interview scenarios?",
      };
      setChatMsgs(prev => [...prev, aiMsg]);
    }, 1200);
  }, [chatInput]);

  /* ─── Styles ──────────────────────────────────────────── */

  const bg = "#0a0b1a";
  const surface = "rgba(255,255,255,0.03)";
  const border = "rgba(255,255,255,0.06)";
  const accent = "#6366f1";
  const accentGlow = "0 0 40px rgba(99,102,241,0.15)";

  const tabStyle = (t: Tab): React.CSSProperties => ({
    padding: "10px 20px", borderRadius: 10, fontSize: 13, fontWeight: 600,
    cursor: "pointer", transition: "all 0.2s", border: "none",
    background: tab === t ? accent : "transparent",
    color: tab === t ? "#fff" : "#8b8fa3",
    opacity: (!resume && t !== "upload") ? 0.4 : 1,
    pointerEvents: (!resume && t !== "upload") ? "none" : "auto",
  });

  const cardStyle: React.CSSProperties = {
    background: surface, borderRadius: 16, padding: 28,
    border: `1px solid ${border}`, marginBottom: 20,
  };

  const btnStyle: React.CSSProperties = {
    padding: "12px 28px", borderRadius: 10, border: "none",
    background: accent, color: "#fff", fontSize: 14, fontWeight: 600,
    cursor: "pointer", transition: "all 0.2s",
  };

  /* ─── Timeline Chart Data ─────────────────────────────── */

  const timelineChartData = resume ? {
    labels: [
      ...resume.work_experience.map(e => `${e.title}`),
      ...(gaps?.gaps.map(g => `Gap (${g.gap_type})`) || []),
    ],
    datasets: [{
      label: "Duration (months)",
      data: [
        ...resume.work_experience.map(e => {
          if (!e.start_date) return 0;
          const start = new Date(e.start_date);
          const end = e.end_date ? new Date(e.end_date) : new Date();
          return Math.round((end.getTime() - start.getTime()) / (1000 * 60 * 60 * 24 * 30.44));
        }),
        ...(gaps?.gaps.map(g => g.duration_months) || []),
      ],
      backgroundColor: [
        ...resume.work_experience.map(() => "rgba(99,102,241,0.7)"),
        ...(gaps?.gaps.map(g => `${gapColor(g.gap_type)}99`) || []),
      ],
      borderColor: [
        ...resume.work_experience.map(() => accent),
        ...(gaps?.gaps.map(g => gapColor(g.gap_type)) || []),
      ],
      borderWidth: 2, borderRadius: 6,
    }],
  } : null;

  /* ─── Skill Match Chart ───────────────────────────────── */

  const skillChartData = skills ? {
    labels: ["Matched Skills", "Missing Skills"],
    datasets: [{
      data: [skills.matched_skills.length, skills.missing_skills.length],
      backgroundColor: ["rgba(99,102,241,0.8)", "rgba(239,68,68,0.6)"],
      borderColor: ["#6366f1", "#ef4444"],
      borderWidth: 2,
    }],
  } : null;

  /* ─── Skill Similarity Line Chart ─────────────────────── */

  const similarityData = skills ? {
    labels: skills.matched_skills.map(m => m.market_skill),
    datasets: [{
      label: "Similarity Score",
      data: skills.matched_skills.map(m => m.similarity_score),
      borderColor: accent,
      backgroundColor: "rgba(99,102,241,0.1)",
      fill: true, tension: 0.4, pointRadius: 5,
      pointBackgroundColor: accent,
    }],
  } : null;

  /* ─── Render ──────────────────────────────────────────── */

  return (
    <div style={{
      minHeight: "100vh", background: bg, color: "#e2e4f0",
      fontFamily: "'DM Sans', 'Segoe UI', system-ui, sans-serif",
    }}>
      {/* Header */}
      <header style={{
        padding: "20px 40px", borderBottom: `1px solid ${border}`,
        display: "flex", alignItems: "center", justifyContent: "space-between",
        background: "rgba(10,11,26,0.95)", backdropFilter: "blur(20px)",
        position: "sticky", top: 0, zIndex: 100,
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <div style={{
            width: 38, height: 38, borderRadius: 10, background: `linear-gradient(135deg, ${accent}, #a855f7)`,
            display: "flex", alignItems: "center", justifyContent: "center",
            fontSize: 18, fontWeight: 800, boxShadow: accentGlow,
          }}>C</div>
          <div>
            <div style={{ fontSize: 16, fontWeight: 700, letterSpacing: -0.3 }}>Career Gap Analyzer</div>
            <div style={{ fontSize: 11, color: "#6b7094" }}>AI-Powered Career Intelligence</div>
          </div>
        </div>
        <nav style={{ display: "flex", gap: 6 }}>
          {(["upload", "dashboard", "skills", "chat", "roadmap"] as Tab[]).map(t => (
            <button key={t} style={tabStyle(t)} onClick={() => setTab(t)}>
              {t === "upload" ? "Upload" : t === "dashboard" ? "Dashboard" : t === "skills" ? "Skills" : t === "chat" ? "AI Mentor" : "Roadmap"}
            </button>
          ))}
        </nav>
      </header>

      {/* Loading overlay */}
      {loading && (
        <div style={{
          position: "fixed", inset: 0, background: "rgba(10,11,26,0.85)",
          display: "flex", flexDirection: "column", alignItems: "center",
          justifyContent: "center", zIndex: 200,
        }}>
          <div style={{
            width: 48, height: 48, border: `3px solid ${border}`,
            borderTopColor: accent, borderRadius: "50%",
            animation: "spin 0.8s linear infinite",
          }} />
          <div style={{ marginTop: 16, color: "#8b8fa3", fontSize: 14 }}>
            Analyzing your career data...
          </div>
          <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
        </div>
      )}

      {/* Content */}
      <main style={{ maxWidth: 1200, margin: "0 auto", padding: "32px 40px" }}>

        {/* ═══ UPLOAD TAB ═══════════════════════════════════ */}
        {tab === "upload" && (
          <div style={{ maxWidth: 640, margin: "60px auto", textAlign: "center" }}>
            <h1 style={{ fontSize: 40, fontWeight: 800, letterSpacing: -1, marginBottom: 12, background: `linear-gradient(135deg, #e2e4f0, ${accent})`, WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>
              Upload Your Resume
            </h1>
            <p style={{ color: "#6b7094", fontSize: 15, marginBottom: 40 }}>
              Drop a PDF or DOCX file to get AI-powered career gap analysis, skill matching, and a personalized development roadmap.
            </p>

            {/* Drop zone */}
            <div
              style={{
                ...cardStyle, padding: 60, cursor: "pointer",
                border: `2px dashed ${uploadFile ? accent : "rgba(255,255,255,0.1)"}`,
                background: uploadFile ? "rgba(99,102,241,0.05)" : surface,
                transition: "all 0.3s",
              }}
              onClick={() => document.getElementById("file-input")?.click()}
              onDragOver={e => e.preventDefault()}
              onDrop={e => {
                e.preventDefault();
                const f = e.dataTransfer.files[0];
                if (f) setUploadFile(f);
              }}
            >
              <input
                id="file-input" type="file" accept=".pdf,.docx"
                style={{ display: "none" }}
                onChange={e => { if (e.target.files?.[0]) setUploadFile(e.target.files[0]); }}
              />
              <div style={{ fontSize: 48, marginBottom: 16 }}>{uploadFile ? "📄" : "📁"}</div>
              <div style={{ fontSize: 16, fontWeight: 600, marginBottom: 8 }}>
                {uploadFile ? uploadFile.name : "Click or drag to upload"}
              </div>
              <div style={{ fontSize: 12, color: "#6b7094" }}>
                Supports PDF and DOCX — Max 10MB
              </div>
            </div>

            <div style={{ display: "flex", gap: 12, justifyContent: "center", marginTop: 28 }}>
              <button style={{ ...btnStyle, opacity: uploadFile ? 1 : 0.4 }} onClick={handleUpload} disabled={!uploadFile}>
                Analyze Resume
              </button>
              <button style={{ ...btnStyle, background: "rgba(255,255,255,0.06)", color: "#8b8fa3" }} onClick={loadDemo}>
                Load Demo Data
              </button>
            </div>
          </div>
        )}

        {/* ═══ DASHBOARD TAB ════════════════════════════════ */}
        {tab === "dashboard" && resume && (
          <div>
            {/* Profile header */}
            <div style={{ ...cardStyle, display: "flex", alignItems: "center", gap: 24 }}>
              <div style={{
                width: 64, height: 64, borderRadius: 16,
                background: `linear-gradient(135deg, ${accent}, #a855f7)`,
                display: "flex", alignItems: "center", justifyContent: "center",
                fontSize: 26, fontWeight: 800, flexShrink: 0,
              }}>
                {resume.name.split(" ").map(n => n[0]).join("")}
              </div>
              <div style={{ flex: 1 }}>
                <h2 style={{ fontSize: 22, fontWeight: 700, margin: 0 }}>{resume.name}</h2>
                <div style={{ color: "#6b7094", fontSize: 13, marginTop: 4 }}>{resume.email} • {resume.phone}</div>
                {resume.summary && <p style={{ color: "#8b8fa3", fontSize: 13, marginTop: 8, lineHeight: 1.5 }}>{resume.summary}</p>}
              </div>
              <div style={{ textAlign: "right" }}>
                <div style={{ fontSize: 11, color: "#6b7094", textTransform: "uppercase" }}>Experience</div>
                <div style={{ fontSize: 24, fontWeight: 700, color: accent }}>{resume.work_experience.length} roles</div>
              </div>
            </div>

            {/* Score cards */}
            <div style={{ display: "flex", gap: 16, flexWrap: "wrap", marginBottom: 24 }}>
              <ScoreCard label="Skills Detected" value={`${resume.skills.length}`} sub="From resume analysis" color={accent} />
              <ScoreCard label="Career Gaps" value={`${gaps?.gaps.length || 0}`} sub={`${gaps?.total_gap_months.toFixed(0) || 0} months total`} color={gaps && gaps.gaps.length > 0 ? "#f59e0b" : "#10b981"} />
              <ScoreCard label="Risk Score" value={`${gaps?.risk_score.toFixed(0) || 0}`} sub={riskLabel(gaps?.risk_score || 0).text} color={riskLabel(gaps?.risk_score || 0).color} />
              <ScoreCard label="Skill Match" value={`${skills?.match_percentage.toFixed(0) || "—"}%`} sub={`vs ${skills?.target_role || "target role"}`} color={accent} />
            </div>

            {/* Charts row */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 20, marginBottom: 24 }}>
              {/* Timeline chart */}
              <div style={cardStyle}>
                <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 16, margin: 0 }}>Career Timeline</h3>
                {timelineChartData && (
                  <Bar data={timelineChartData} options={{
                    responsive: true, indexAxis: "y",
                    plugins: { legend: { display: false } },
                    scales: {
                      x: { grid: { color: "rgba(255,255,255,0.04)" }, ticks: { color: "#6b7094", font: { size: 10 } } },
                      y: { grid: { display: false }, ticks: { color: "#8b8fa3", font: { size: 10 } } },
                    },
                  }} />
                )}
              </div>

              {/* Skill match doughnut */}
              <div style={cardStyle}>
                <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 16, margin: 0 }}>Skill Coverage</h3>
                {skillChartData && (
                  <div style={{ maxWidth: 260, margin: "0 auto" }}>
                    <Doughnut data={skillChartData} options={{
                      responsive: true, cutout: "65%",
                      plugins: {
                        legend: { position: "bottom", labels: { color: "#8b8fa3", font: { size: 11 }, padding: 16 } },
                      },
                    }} />
                  </div>
                )}
              </div>
            </div>

            {/* Gap cards */}
            {gaps && gaps.gaps.length > 0 && (
              <div style={cardStyle}>
                <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 16, margin: 0 }}>Detected Career Gaps</h3>
                {gaps.gaps.map(g => (
                  <div key={g.id} style={{
                    padding: 20, borderRadius: 12, marginBottom: 12,
                    background: "rgba(255,255,255,0.02)", border: `1px solid ${gapColor(g.gap_type)}30`,
                  }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start", marginBottom: 10 }}>
                      <div>
                        <Badge text={g.gap_type} color={gapColor(g.gap_type)} />
                        <Badge text={`${g.duration_months.toFixed(0)} months`} color="#8b8fa3" />
                        <Badge text={`${(g.confidence * 100).toFixed(0)}% confidence`} color="#06b6d4" />
                      </div>
                      <div style={{ fontSize: 12, color: "#6b7094" }}>{fmt(g.start_date)} — {fmt(g.end_date)}</div>
                    </div>
                    <div style={{ fontSize: 12, color: "#8b8fa3", marginBottom: 6 }}>
                      {g.context_before} → {g.context_after}
                    </div>
                    <div style={{ fontSize: 12, color: "#a5b4fc", lineHeight: 1.5 }}>
                      💡 {g.recommendation}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Skills list */}
            <div style={cardStyle}>
              <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 12, margin: 0 }}>Skills Extracted</h3>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                {resume.skills.map(s => <Badge key={s} text={s} color={accent} />)}
              </div>
            </div>
          </div>
        )}

        {/* ═══ SKILLS TAB ══════════════════════════════════ */}
        {tab === "skills" && skills && (
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24 }}>
              <h2 style={{ fontSize: 24, fontWeight: 800, margin: 0 }}>Skill Gap Analysis</h2>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <label style={{ fontSize: 12, color: "#6b7094" }}>Target Role:</label>
                <select
                  value={targetRole} onChange={e => setTargetRole(e.target.value)}
                  style={{
                    padding: "8px 16px", borderRadius: 8, border: `1px solid ${border}`,
                    background: surface, color: "#e2e4f0", fontSize: 13,
                  }}
                >
                  {["Software Engineer", "Senior Full Stack Engineer", "Data Scientist", "Product Manager", "DevOps Engineer", "Frontend Developer", "Machine Learning Engineer"].map(r =>
                    <option key={r} value={r}>{r}</option>
                  )}
                </select>
              </div>
            </div>

            {/* Match score */}
            <div style={{ ...cardStyle, textAlign: "center", padding: 40 }}>
              <div style={{ fontSize: 64, fontWeight: 800, color: accent, lineHeight: 1 }}>
                {skills.match_percentage.toFixed(0)}%
              </div>
              <div style={{ fontSize: 14, color: "#6b7094", marginTop: 8 }}>
                Skill Match for {skills.target_role}
              </div>
              <div style={{
                width: "100%", height: 8, borderRadius: 4,
                background: "rgba(255,255,255,0.06)", marginTop: 20, overflow: "hidden",
              }}>
                <div style={{
                  width: `${skills.match_percentage}%`, height: "100%",
                  background: `linear-gradient(90deg, ${accent}, #a855f7)`,
                  borderRadius: 4, transition: "width 1s ease",
                }} />
              </div>
            </div>

            {/* Similarity line chart */}
            {similarityData && (
              <div style={{ ...cardStyle }}>
                <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 16, margin: 0 }}>Skill Similarity Scores</h3>
                <Line data={similarityData} options={{
                  responsive: true,
                  scales: {
                    y: { min: 0, max: 1.1, grid: { color: "rgba(255,255,255,0.04)" }, ticks: { color: "#6b7094" } },
                    x: { grid: { display: false }, ticks: { color: "#8b8fa3", font: { size: 10 } } },
                  },
                  plugins: { legend: { display: false } },
                }} />
              </div>
            )}

            {/* Matched vs Missing */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 20 }}>
              <div style={cardStyle}>
                <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 12, margin: 0, color: "#10b981" }}>
                  ✓ Matched Skills ({skills.matched_skills.length})
                </h3>
                {skills.matched_skills.map(m => (
                  <div key={m.market_skill} style={{
                    display: "flex", justifyContent: "space-between", padding: "8px 0",
                    borderBottom: `1px solid ${border}`, fontSize: 13,
                  }}>
                    <span>{m.market_skill}</span>
                    <span style={{ color: "#10b981", fontWeight: 600 }}>{(m.similarity_score * 100).toFixed(0)}%</span>
                  </div>
                ))}
              </div>
              <div style={cardStyle}>
                <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 12, margin: 0, color: "#ef4444" }}>
                  ✗ Missing Skills ({skills.missing_skills.length})
                </h3>
                {skills.missing_skills.map(s => (
                  <div key={s.skill} style={{
                    padding: "10px 0", borderBottom: `1px solid ${border}`,
                  }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13, marginBottom: 4 }}>
                      <span style={{ fontWeight: 600 }}>{s.skill}</span>
                      <Badge text={`${(s.importance * 100).toFixed(0)}% critical`} color={s.importance > 0.8 ? "#ef4444" : "#f59e0b"} />
                    </div>
                    <div style={{ fontSize: 11, color: "#6b7094" }}>
                      {s.category} • {s.difficulty}
                    </div>
                    <div style={{ marginTop: 6, display: "flex", gap: 8 }}>
                      {s.learning_resources.slice(0, 2).map((r, i) => (
                        <a key={i} href={r.url} target="_blank" rel="noopener noreferrer"
                          style={{ fontSize: 11, color: accent, textDecoration: "none" }}
                        >
                          📚 {r.platform}
                        </a>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* ═══ CHAT TAB ════════════════════════════════════ */}
        {tab === "chat" && (
          <div style={{ maxWidth: 800, margin: "0 auto" }}>
            <h2 style={{ fontSize: 24, fontWeight: 800, marginBottom: 20 }}>AI Career Mentor</h2>
            <div style={{
              ...cardStyle, height: 520, display: "flex", flexDirection: "column",
              padding: 0, overflow: "hidden",
            }}>
              {/* Messages */}
              <div style={{ flex: 1, overflowY: "auto", padding: 24 }}>
                {chatMsgs.length === 0 && (
                  <div style={{ textAlign: "center", padding: 60, color: "#6b7094" }}>
                    <div style={{ fontSize: 40, marginBottom: 12 }}>🤖</div>
                    <div style={{ fontSize: 14 }}>Ask me anything about your career, gaps, or interview prep!</div>
                  </div>
                )}
                {chatMsgs.map((msg, i) => (
                  <div key={i} style={{
                    display: "flex", justifyContent: msg.role === "user" ? "flex-end" : "flex-start",
                    marginBottom: 16,
                  }}>
                    <div style={{
                      maxWidth: "75%", padding: "14px 18px", borderRadius: 16,
                      background: msg.role === "user"
                        ? `linear-gradient(135deg, ${accent}, #a855f7)`
                        : "rgba(255,255,255,0.05)",
                      border: msg.role === "user" ? "none" : `1px solid ${border}`,
                      fontSize: 13, lineHeight: 1.6, whiteSpace: "pre-wrap",
                    }}>
                      {msg.content}
                    </div>
                  </div>
                ))}
                <div ref={chatEndRef} />
              </div>
              {/* Input */}
              <div style={{
                padding: "16px 24px", borderTop: `1px solid ${border}`,
                display: "flex", gap: 12,
              }}>
                <input
                  value={chatInput} onChange={e => setChatInput(e.target.value)}
                  onKeyDown={e => { if (e.key === "Enter") handleChat(); }}
                  placeholder="Ask about your career, gaps, skills..."
                  style={{
                    flex: 1, padding: "12px 16px", borderRadius: 10,
                    border: `1px solid ${border}`, background: surface,
                    color: "#e2e4f0", fontSize: 13, outline: "none",
                  }}
                />
                <button style={btnStyle} onClick={handleChat}>Send</button>
              </div>
            </div>
          </div>
        )}

        {/* ═══ ROADMAP TAB ═════════════════════════════════ */}
        {tab === "roadmap" && roadmap && (
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24 }}>
              <div>
                <h2 style={{ fontSize: 24, fontWeight: 800, margin: 0 }}>Career Roadmap</h2>
                <p style={{ color: "#6b7094", fontSize: 13, marginTop: 4 }}>{roadmap.summary}</p>
              </div>
              <button style={btnStyle} onClick={() => {
                // In production: window.open(getRoadmapPdfUrl(resume.id))
                alert("PDF export would download via /api/roadmap/export/{resume_id}");
              }}>
                📥 Export PDF
              </button>
            </div>

            {/* Milestones timeline */}
            <div style={{ position: "relative" }}>
              {/* Vertical line */}
              <div style={{
                position: "absolute", left: 28, top: 30, bottom: 30,
                width: 3, background: `linear-gradient(180deg, ${accent}, #a855f7)`,
                borderRadius: 2,
              }} />

              {roadmap.milestones.map((m, i) => (
                <div key={i} style={{
                  display: "flex", gap: 24, marginBottom: 24,
                  position: "relative",
                }}>
                  {/* Month bubble */}
                  <div style={{
                    width: 56, height: 56, borderRadius: "50%", flexShrink: 0,
                    background: `linear-gradient(135deg, ${accent}, #a855f7)`,
                    display: "flex", alignItems: "center", justifyContent: "center",
                    fontSize: 14, fontWeight: 800, zIndex: 1,
                    boxShadow: `0 0 20px rgba(99,102,241,0.3)`,
                  }}>
                    M{m.month}
                  </div>
                  {/* Content card */}
                  <div style={{ ...cardStyle, flex: 1, marginBottom: 0 }}>
                    <h4 style={{ fontSize: 15, fontWeight: 700, margin: "0 0 10px 0" }}>{m.title}</h4>

                    {m.skills_to_learn.length > 0 && (
                      <div style={{ marginBottom: 10 }}>
                        <span style={{ fontSize: 11, color: "#6b7094", textTransform: "uppercase" }}>Skills: </span>
                        {m.skills_to_learn.map(s => <Badge key={s} text={s} />)}
                      </div>
                    )}

                    {m.projects.filter(Boolean).length > 0 && (
                      <div style={{ fontSize: 12, color: "#8b8fa3", marginBottom: 8 }}>
                        🔨 {m.projects.filter(Boolean).join(", ")}
                      </div>
                    )}

                    {m.expected_outcome && (
                      <div style={{ fontSize: 12, color: "#a5b4fc" }}>
                        🎯 {m.expected_outcome}
                      </div>
                    )}

                    {m.resources.length > 0 && (
                      <div style={{ marginTop: 10, display: "flex", flexWrap: "wrap", gap: 8 }}>
                        {m.resources.slice(0, 3).map((r, j) => (
                          <a key={j} href={r.url} target="_blank" rel="noopener noreferrer"
                            style={{
                              fontSize: 11, color: accent, textDecoration: "none",
                              padding: "4px 10px", borderRadius: 6,
                              background: "rgba(99,102,241,0.1)", border: `1px solid rgba(99,102,241,0.2)`,
                            }}
                          >
                            {r.platform}: {r.title}
                          </a>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
