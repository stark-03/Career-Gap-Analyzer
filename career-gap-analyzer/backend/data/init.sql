-- ═══════════════════════════════════════════════════════════
-- Career Gap Analyzer — PostgreSQL Schema
-- Job Market Data for Skill Gap Analysis
-- ═══════════════════════════════════════════════════════════

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ── Job Roles ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS job_roles (
    id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
    title VARCHAR(200) NOT NULL UNIQUE,
    category VARCHAR(100),
    avg_salary_usd INTEGER,
    demand_level VARCHAR(20) DEFAULT 'Medium',  -- Low, Medium, High, Very High
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ── Job Market Skills ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS job_market_data (
    id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
    role_id UUID REFERENCES job_roles(id) ON DELETE CASCADE,
    skill VARCHAR(200) NOT NULL,
    category VARCHAR(100),           -- Programming, Frameworks, Cloud, etc.
    importance FLOAT DEFAULT 0.5,    -- 0.0-1.0 (how critical)
    is_required BOOLEAN DEFAULT FALSE,
    skill_level VARCHAR(20) DEFAULT 'Intermediate',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ── Skill Embeddings (for vector similarity) ──────────────
CREATE TABLE IF NOT EXISTS skill_embeddings (
    id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
    skill VARCHAR(200) NOT NULL UNIQUE,
    embedding FLOAT[] NOT NULL,      -- sentence-transformer embedding
    model_name VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ── Learning Resources ────────────────────────────────────
CREATE TABLE IF NOT EXISTS learning_resources (
    id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
    skill VARCHAR(200) NOT NULL,
    title VARCHAR(500) NOT NULL,
    url TEXT NOT NULL,
    platform VARCHAR(100),           -- Coursera, YouTube, GitHub, etc.
    duration VARCHAR(50),
    is_free BOOLEAN DEFAULT TRUE,
    rating FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ── Indexes ───────────────────────────────────────────────
CREATE INDEX idx_market_data_role ON job_market_data(role_id);
CREATE INDEX idx_market_data_skill ON job_market_data(skill);
CREATE INDEX idx_resources_skill ON learning_resources(skill);
CREATE INDEX idx_roles_title ON job_roles(title);

-- ═══════════════════════════════════════════════════════════
-- Seed Data
-- ═══════════════════════════════════════════════════════════

-- Insert roles
INSERT INTO job_roles (title, category, avg_salary_usd, demand_level) VALUES
('Software Engineer', 'Engineering', 130000, 'Very High'),
('Senior Software Engineer', 'Engineering', 170000, 'Very High'),
('Data Scientist', 'Data', 145000, 'High'),
('Product Manager', 'Product', 140000, 'High'),
('DevOps Engineer', 'Engineering', 150000, 'Very High'),
('Frontend Developer', 'Engineering', 120000, 'High'),
('Machine Learning Engineer', 'Data', 165000, 'Very High'),
('Full Stack Developer', 'Engineering', 135000, 'Very High')
ON CONFLICT (title) DO NOTHING;

-- Insert skills for Software Engineer
INSERT INTO job_market_data (role_id, skill, category, importance, is_required, skill_level)
SELECT r.id, s.skill, s.category, s.importance, s.is_required, s.skill_level
FROM job_roles r
CROSS JOIN (VALUES
    ('Python', 'Programming', 0.9, true, 'Intermediate'),
    ('JavaScript', 'Programming', 0.9, true, 'Intermediate'),
    ('SQL', 'Programming', 0.8, true, 'Intermediate'),
    ('Git', 'Tools', 0.9, true, 'Beginner'),
    ('REST API', 'Architecture', 0.8, true, 'Intermediate'),
    ('Data Structures', 'Fundamentals', 0.9, true, 'Advanced'),
    ('Algorithms', 'Fundamentals', 0.9, true, 'Advanced'),
    ('System Design', 'Architecture', 0.8, true, 'Advanced'),
    ('Docker', 'DevOps', 0.7, false, 'Intermediate'),
    ('CI/CD', 'DevOps', 0.7, false, 'Intermediate'),
    ('TypeScript', 'Programming', 0.7, false, 'Intermediate'),
    ('React', 'Frameworks', 0.7, false, 'Intermediate'),
    ('AWS', 'Cloud', 0.7, false, 'Intermediate'),
    ('Kubernetes', 'DevOps', 0.5, false, 'Advanced')
) AS s(skill, category, importance, is_required, skill_level)
WHERE r.title = 'Software Engineer';

-- Insert skills for Data Scientist
INSERT INTO job_market_data (role_id, skill, category, importance, is_required, skill_level)
SELECT r.id, s.skill, s.category, s.importance, s.is_required, s.skill_level
FROM job_roles r
CROSS JOIN (VALUES
    ('Python', 'Programming', 0.95, true, 'Advanced'),
    ('SQL', 'Programming', 0.8, true, 'Intermediate'),
    ('Machine Learning', 'ML', 0.95, true, 'Advanced'),
    ('Statistics', 'Math', 0.9, true, 'Advanced'),
    ('Pandas', 'Libraries', 0.85, true, 'Intermediate'),
    ('NumPy', 'Libraries', 0.8, true, 'Intermediate'),
    ('Scikit-learn', 'ML', 0.85, true, 'Intermediate'),
    ('TensorFlow', 'ML', 0.7, false, 'Advanced'),
    ('PyTorch', 'ML', 0.7, false, 'Advanced'),
    ('Deep Learning', 'ML', 0.7, false, 'Advanced'),
    ('NLP', 'ML', 0.6, false, 'Advanced'),
    ('Spark', 'Big Data', 0.5, false, 'Intermediate')
) AS s(skill, category, importance, is_required, skill_level)
WHERE r.title = 'Data Scientist';

-- Insert learning resources
INSERT INTO learning_resources (skill, title, url, platform, duration, is_free) VALUES
('Python', 'Python for Everybody Specialization', 'https://www.coursera.org/specializations/python', 'Coursera', '8 weeks', true),
('Python', 'Python Tutorial - Full Course for Beginners', 'https://www.youtube.com/watch?v=_uQrJ0TkZlc', 'YouTube', '6 hours', true),
('JavaScript', 'The Odin Project - JavaScript Path', 'https://www.theodinproject.com/paths/full-stack-javascript', 'The Odin Project', 'Self-paced', true),
('React', 'React Official Tutorial', 'https://react.dev/learn', 'React.dev', 'Self-paced', true),
('Machine Learning', 'Machine Learning by Andrew Ng', 'https://www.coursera.org/learn/machine-learning', 'Coursera', '11 weeks', true),
('Docker', 'Docker Getting Started', 'https://docs.docker.com/get-started/', 'Docker Docs', 'Self-paced', true),
('Kubernetes', 'Kubernetes The Hard Way', 'https://github.com/kelseyhightower/kubernetes-the-hard-way', 'GitHub', 'Self-paced', true),
('SQL', 'SQLBolt Interactive Tutorial', 'https://sqlbolt.com/', 'SQLBolt', 'Self-paced', true),
('AWS', 'AWS Cloud Practitioner Essentials', 'https://www.coursera.org/learn/aws-cloud-practitioner-essentials', 'Coursera', '6 weeks', true),
('System Design', 'System Design Primer', 'https://github.com/donnemartin/system-design-primer', 'GitHub', 'Self-paced', true),
('GraphQL', 'How to GraphQL', 'https://www.howtographql.com/', 'HowToGraphQL', 'Self-paced', true),
('TypeScript', 'TypeScript Handbook', 'https://www.typescriptlang.org/docs/handbook/', 'TypeScript', 'Self-paced', true);

-- ── Verification ──────────────────────────────────────────
-- SELECT r.title, COUNT(m.id) as skill_count
-- FROM job_roles r LEFT JOIN job_market_data m ON r.id = m.role_id
-- GROUP BY r.title ORDER BY r.title;
