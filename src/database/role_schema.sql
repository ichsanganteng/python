CREATE TABLE job_categories (
    code TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

CREATE TABLE job_roles (
    code TEXT PRIMARY KEY NOT NULL,
    category_code TEXT NOT NULL REFERENCES job_categories(code),
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);
CREATE INDEX idx_job_roles_category ON job_roles(category_code);

CREATE TABLE role_skills (
    role_code TEXT NOT NULL REFERENCES job_roles(code),
    name TEXT COLLATE NOCASE NOT NULL,
    PRIMARY KEY (role_code, name)
);

CREATE TABLE role_software_requirements (
    role_code TEXT NOT NULL REFERENCES job_roles(code),
    name TEXT COLLATE NOCASE NOT NULL,
    PRIMARY KEY (role_code, name)
);

CREATE TABLE role_device_requirements (
    role_code TEXT NOT NULL REFERENCES job_roles(code),
    tier TEXT NOT NULL CHECK (tier IN ('MINIMUM', 'STANDARD')),
    computer TEXT NOT NULL CHECK (computer IN ('laptop', 'desktop', 'either')),
    cpu_reference TEXT NOT NULL,
    cpu_r23_multi INTEGER NOT NULL CHECK (cpu_r23_multi > 0),
    ram_gb INTEGER NOT NULL CHECK (ram_gb > 0),
    ssd_gb INTEGER NOT NULL CHECK (ssd_gb > 0),
    gpu_vram_gb INTEGER NOT NULL DEFAULT 0 CHECK (gpu_vram_gb >= 0),
    display TEXT NOT NULL,
    connectivity TEXT NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY (role_code, tier)
);

CREATE TABLE role_device_categories (
    role_code TEXT NOT NULL REFERENCES job_roles(code),
    category TEXT NOT NULL,
    keyword TEXT COLLATE NOCASE NOT NULL,
    match_terms TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 90 CHECK (priority BETWEEN 1 AND 120),
    PRIMARY KEY (role_code, category, keyword)
);

CREATE TABLE job_role_mappings (
    job_title_key TEXT PRIMARY KEY NOT NULL,
    role_code TEXT NOT NULL REFERENCES job_roles(code)
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    name TEXT PRIMARY KEY NOT NULL,
    applied_at TEXT NOT NULL DEFAULT (datetime('now')),
    backup_path TEXT
);
