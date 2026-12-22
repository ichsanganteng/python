-- Skema SQLite VoiceJob AI
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS job_sources (
    source_code     TEXT PRIMARY KEY,                 -- contoh: kalibrr, lokerindonesia
    source_name     TEXT NOT NULL,
    base_url        TEXT NOT NULL,
    robots_allowed  INTEGER NOT NULL DEFAULT 1,       -- 1 = robots.txt mengizinkan jalur yang dipakai
    notes           TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS jobs (
    job_id              TEXT PRIMARY KEY,             -- <source>-<id sumber>
    job_title           TEXT NOT NULL,
    company_name        TEXT,
    company_industry    TEXT,
    category            TEXT,
    province            TEXT,
    city                TEXT,
    country             TEXT NOT NULL DEFAULT 'Indonesia',
    job_type            TEXT,                         -- Full-time, Part-time, Internship, Freelance, Contract, Temporary
    work_mode           TEXT,                         -- Remote, Hybrid, On-site
    education_level     TEXT,                         -- SMA, SMK, D3, D4, S1, S2, S3
    experience_level    TEXT,                         -- Fresh graduate, Entry level, Junior, Mid level, Senior, Manager
    years_of_experience REAL,
    required_skills     TEXT,                         -- JSON array of strings
    salary_min          REAL,
    salary_max          REAL,
    salary_period       TEXT,                         -- month, year, day, hour
    currency            TEXT,                         -- IDR, USD, ...
    job_description     TEXT,
    qualifications      TEXT,
    benefits            TEXT,
    posted_date         TEXT,                         -- ISO date
    expired_date        TEXT,                         -- ISO date
    is_expired          INTEGER NOT NULL DEFAULT 0,
    source              TEXT NOT NULL REFERENCES job_sources(source_code),
    job_url             TEXT NOT NULL UNIQUE,
    search_keyword      TEXT,
    scraped_at          TEXT NOT NULL,                -- ISO datetime (UTC)
    fingerprint         TEXT,                         -- hash(title+company+city) untuk deduplikasi lintas sumber
    data_mode           TEXT NOT NULL DEFAULT 'live'  -- live / offline
);
CREATE INDEX IF NOT EXISTS idx_jobs_title ON jobs(job_title);
CREATE INDEX IF NOT EXISTS idx_jobs_city ON jobs(city);
CREATE INDEX IF NOT EXISTS idx_jobs_province ON jobs(province);
CREATE INDEX IF NOT EXISTS idx_jobs_category ON jobs(category);
CREATE INDEX IF NOT EXISTS idx_jobs_source ON jobs(source);
CREATE INDEX IF NOT EXISTS idx_jobs_fingerprint ON jobs(fingerprint);
CREATE INDEX IF NOT EXISTS idx_jobs_keyword ON jobs(search_keyword);
CREATE INDEX IF NOT EXISTS idx_jobs_posted ON jobs(posted_date DESC, scraped_at DESC);  -- urutan default fetch_jobs
CREATE INDEX IF NOT EXISTS idx_jobs_scraped ON jobs(scraped_at);                            -- recent_job_urls

CREATE TABLE IF NOT EXISTS speech_transcriptions (
    transcription_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    input_type          TEXT NOT NULL,                -- microphone / upload
    file_name           TEXT,                         -- nama file saja, bukan isi audio
    duration_sec        REAL,
    model_name          TEXT NOT NULL,
    language            TEXT,
    transcript          TEXT,
    corrected_transcript TEXT,
    processing_time_ms  INTEGER,
    status              TEXT NOT NULL,                -- success / empty / error
    error_message       TEXT
);

CREATE TABLE IF NOT EXISTS nlp_results (
    nlp_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    transcription_id    INTEGER REFERENCES speech_transcriptions(transcription_id),
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    input_text          TEXT NOT NULL,
    intent              TEXT NOT NULL,
    intent_confidence   REAL,
    entities_json       TEXT NOT NULL,                -- JSON seluruh parameter hasil ekstraksi
    processing_time_ms  INTEGER
);

CREATE TABLE IF NOT EXISTS search_history (
    search_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    input_mode          TEXT NOT NULL,                -- voice / upload / text
    raw_text            TEXT NOT NULL,
    transcription_id    INTEGER REFERENCES speech_transcriptions(transcription_id),
    nlp_id              INTEGER REFERENCES nlp_results(nlp_id),
    data_mode           TEXT NOT NULL,                -- live / offline
    sources_used        TEXT,                         -- JSON array
    total_candidates    INTEGER,
    total_results       INTEGER,
    processing_time_ms  INTEGER,
    status              TEXT NOT NULL,
    error_message       TEXT
);

CREATE TABLE IF NOT EXISTS job_recommendations (
    recommendation_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    search_id           INTEGER NOT NULL REFERENCES search_history(search_id) ON DELETE CASCADE,
    job_id              TEXT NOT NULL REFERENCES jobs(job_id),
    rank                INTEGER NOT NULL,
    final_score         REAL NOT NULL,
    category_label      TEXT,
    job_score           REAL,
    skill_score         REAL,
    location_score      REAL,
    experience_score    REAL,
    education_score     REAL,
    salary_score        REAL,
    matched_skills      TEXT,                         -- JSON
    missing_skills      TEXT,                         -- JSON
    unknown_fields      TEXT,                         -- JSON
    reason              TEXT,
    baseline_rank       INTEGER,                      -- peringkat pada baseline TF-IDF murni
    UNIQUE(search_id, job_id)
);
CREATE INDEX IF NOT EXISTS idx_rec_search ON job_recommendations(search_id);

CREATE TABLE IF NOT EXISTS scraping_logs (
    log_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source              TEXT NOT NULL REFERENCES job_sources(source_code),
    search_keyword      TEXT,
    started_at          TEXT NOT NULL,
    finished_at         TEXT,
    pages_requested     INTEGER DEFAULT 0,
    pages_success       INTEGER DEFAULT 0,
    records_parsed      INTEGER DEFAULT 0,
    records_valid       INTEGER DEFAULT 0,
    records_duplicate   INTEGER DEFAULT 0,
    records_invalid     INTEGER DEFAULT 0,
    avg_response_ms     REAL,
    status              TEXT NOT NULL,                -- success / partial / failed
    structure_warning   INTEGER NOT NULL DEFAULT 0,   -- 1 jika struktur HTML terdeteksi berubah
    error_message       TEXT
);

CREATE TABLE IF NOT EXISTS evaluation_results (
    evaluation_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    module              TEXT NOT NULL,                -- speech / nlp / recommendation / scraper
    metric_name         TEXT NOT NULL,
    metric_value        REAL,
    dataset_name        TEXT,
    sample_size         INTEGER,
    details_json        TEXT
);
CREATE INDEX IF NOT EXISTS idx_eval_module ON evaluation_results(module);

-- Riwayat impor dataset anggota tim (audit). Tabel ini TIDAK menggantikan jobs/products; menghapus
-- barisnya tidak memengaruhi data utama. Ditambahkan 21 Des 2026 (migrasi aditif, idempoten).
CREATE TABLE IF NOT EXISTS import_history (
    import_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    data_type           TEXT NOT NULL,                -- jobs / products
    file_name           TEXT NOT NULL,
    source_code         TEXT,
    channel             TEXT NOT NULL DEFAULT 'ui',   -- ui / cli
    rows_read           INTEGER DEFAULT 0,
    rows_valid          INTEGER DEFAULT 0,
    rows_invalid        INTEGER DEFAULT 0,
    rows_duplicate      INTEGER DEFAULT 0,
    inserted            INTEGER DEFAULT 0,
    updated             INTEGER DEFAULT 0,
    unchanged           INTEGER DEFAULT 0,
    skipped             INTEGER DEFAULT 0,
    failed              INTEGER DEFAULT 0,
    status              TEXT NOT NULL,                -- success / partial / failed / dry_run
    backup_path         TEXT,
    report_path         TEXT,
    message             TEXT
);

CREATE TABLE IF NOT EXISTS uat_responses (
    response_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    respondent_code     TEXT NOT NULL UNIQUE,         -- ID anonim, contoh R01
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    respondent_group    TEXT,                         -- mahasiswa / fresh graduate / pencari kerja / profesional
    consent             INTEGER NOT NULL DEFAULT 0,
    tasks_completed     INTEGER,
    q1_kemudahan        INTEGER CHECK (q1_kemudahan BETWEEN 1 AND 5),
    q2_kejelasan        INTEGER CHECK (q2_kejelasan BETWEEN 1 AND 5),
    q3_suara            INTEGER CHECK (q3_suara BETWEEN 1 AND 5),
    q4_ekstraksi        INTEGER CHECK (q4_ekstraksi BETWEEN 1 AND 5),
    q5_relevansi        INTEGER CHECK (q5_relevansi BETWEEN 1 AND 5),
    q6_kecepatan        INTEGER CHECK (q6_kecepatan BETWEEN 1 AND 5),
    q7_kelengkapan      INTEGER CHECK (q7_kelengkapan BETWEEN 1 AND 5),
    q8_manfaat          INTEGER CHECK (q8_manfaat BETWEEN 1 AND 5),
    q9_kepuasan         INTEGER CHECK (q9_kepuasan BETWEEN 1 AND 5),
    q10_gunakan_lagi    INTEGER CHECK (q10_gunakan_lagi BETWEEN 1 AND 5),
    suggestions         TEXT
);
