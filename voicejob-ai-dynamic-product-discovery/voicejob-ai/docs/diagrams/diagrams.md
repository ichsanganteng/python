# Diagram Sistem VoiceJob AI (Mermaid)

Seluruh diagram mengikuti implementasi aktual pada `src/` dan `app/`. Render dengan ekstensi Mermaid di VS Code atau https://mermaid.live.

## 1. Diagram Arsitektur End-to-End Pipeline

```mermaid
flowchart LR
    subgraph Input
        A1[Mikrofon<br/>st.audio_input] --> A
        A2[Unggah audio<br/>WAV/MP3/M4A/OGG/FLAC/WEBM] --> A
        A3[Input teks<br/>fallback] --> A
    end
    A[Validasi audio<br/>ukuran, format, durasi, hening] --> B[Speech Recognition<br/>Faster-Whisper small, CPU int8, language=id]
    B --> B2[Koreksi transkripsi<br/>oleh pengguna]
    B2 --> C[NLP<br/>normalisasi, intent, entitas,<br/>gaji IDR, lokasi Indonesia]
    C --> C2[Parameter pencarian JSON<br/>job_title, city, skills, salary, ...]
    C2 -->|search_keywords| D{Mode data?}
    D -->|live| E[Web Scraping<br/>KalibrrAdapter, LokerIndonesiaAdapter<br/>HttpClient: timeout, rate limit, retry]
    E --> F[(data/raw<br/>jobs_raw.csv/json)]
    E --> G[Data Cleaning<br/>dedup, HTML strip, normalisasi,<br/>filter Indonesia, flag expired]
    G --> H[(data/cleaned<br/>jobs_cleaned.csv/json)]
    G --> I[(SQLite<br/>jobs + 8 tabel lain)]
    D -->|offline| I
    I --> J[Recommendation Engine<br/>TF-IDF + Cosine Similarity<br/>+ Weighted Scoring]
    C2 --> J
    J --> K[IDSS Ranking<br/>skor akhir, kategori, alasan,<br/>skill cocok/belum, info belum diketahui]
    K --> L[Dashboard Streamlit<br/>8 halaman]
    K --> I
    C2 --> I
    B --> I
```

## 2. Flowchart Proses Pencarian

```mermaid
flowchart TD
    S([Mulai]) --> P1[Pengguna memilih mode data<br/>offline / live]
    P1 --> P2{Sumber input?}
    P2 -->|Audio| P3[Validasi audio]
    P3 -->|Tidak valid| E1[Tampilkan pesan error<br/>kosong / rusak / terlalu besar / hening] --> P2
    P3 -->|Valid| P4[Transkripsi Faster-Whisper]
    P4 -->|Tidak ada ucapan| E1
    P4 --> P5[Tampilkan transkripsi + koreksi]
    P2 -->|Teks| P5
    P5 --> P6[NLP: intent + entitas]
    P6 --> P7{Intent = search_job?}
    P7 -->|Tidak| E2[Minta pengguna menyebut posisi/kata kunci] --> P2
    P7 -->|Ya| P8{Mode live?}
    P8 -->|Ya| P9[Scraping per sumber & kata kunci]
    P9 --> P10{Ada record?}
    P10 -->|Ya| P11[Simpan raw → cleaning → simpan cleaned + SQLite]
    P10 -->|Tidak, semua gagal| P12[Catat log gagal, lanjut dengan data SQLite]
    P11 --> P13[Ambil kandidat dari SQLite]
    P12 --> P13
    P8 -->|Tidak| P13
    P13 --> P14{Kandidat kosong?}
    P14 -->|Ya| E3[Status no_offline_data] --> F([Selesai])
    P14 -->|Tidak| P15[Filter kelayakan: Indonesia, tidak expired, filter wajib]
    P15 --> P16[Hitung skor kriteria 0–1, bobot aktif ternormalisasi]
    P16 --> P17[Urutkan, beri kategori, susun alasan]
    P17 --> P18[Simpan search_history + job_recommendations]
    P18 --> P19[Tampilkan rekomendasi, skor, alasan, tautan asli]
    P19 --> F
```

## 3. Use Case Diagram

```mermaid
flowchart LR
    actor1((Pencari kerja))
    actor2((Anggota tim /<br/>evaluator))
    actor3((Responden UAT))
    subgraph VoiceJob AI
        UC1[Merekam / mengunggah perintah suara]
        UC2[Mengetik perintah teks]
        UC3[Mengoreksi transkripsi]
        UC4[Melihat hasil ekstraksi NLP]
        UC5[Mencari lowongan live / offline]
        UC6[Melihat rekomendasi, skor, alasan]
        UC7[Memfilter, mengurutkan, export CSV]
        UC8[Membuka lowongan asli]
        UC9[Menelusuri database lowongan]
        UC10[Melihat riwayat pencarian]
        UC11[Menjalankan scraper manual]
        UC12[Menjalankan evaluasi model]
        UC13[Mengisi kuesioner UAT]
        UC14[Melihat rekap UAT]
    end
    actor1 --> UC1 & UC2 & UC3 & UC4 & UC5 & UC6 & UC7 & UC8 & UC9 & UC10
    actor2 --> UC11 & UC12 & UC14
    actor3 --> UC13
    UC5 -.include.-> UC4
    UC6 -.include.-> UC5
```

## 4. Activity Diagram (Pencarian Suara)

```mermaid
stateDiagram-v2
    [*] --> MenyetujuiPemrosesanAudio
    MenyetujuiPemrosesanAudio --> MerekamAtauUnggah
    MerekamAtauUnggah --> ValidasiAudio
    ValidasiAudio --> PesanError : tidak valid
    PesanError --> MerekamAtauUnggah
    ValidasiAudio --> Transkripsi : valid
    Transkripsi --> MenampilkanTranskripsi
    MenampilkanTranskripsi --> KoreksiTeks : pengguna mengoreksi
    MenampilkanTranskripsi --> EkstraksiNLP : pengguna menerima
    KoreksiTeks --> EkstraksiNLP
    EkstraksiNLP --> MenampilkanParameterJSON
    MenampilkanParameterJSON --> MenjalankanPipeline : klik "Cari lowongan"
    state MenjalankanPipeline {
        [*] --> Scraping
        Scraping --> Cleaning
        Cleaning --> SimpanSQLite
        SimpanSQLite --> Ranking
        Ranking --> SimpanRiwayat
        SimpanRiwayat --> [*]
    }
    MenjalankanPipeline --> MenampilkanRekomendasi
    MenampilkanRekomendasi --> [*]
```

## 5. Sequence Diagram

```mermaid
sequenceDiagram
    actor U as Pengguna
    participant UI as Streamlit (voice_search.py)
    participant SR as SpeechRecognizer
    participant NLP as process_command
    participant PL as VoiceJobPipeline
    participant SC as Adapter (Kalibrr/LokerIndonesia)
    participant CL as clean_records
    participant DB as Repository (SQLite)
    participant RE as rank_jobs

    U->>UI: rekam/unggah audio + persetujuan
    UI->>SR: transcribe_bytes(audio)
    SR-->>UI: TranscriptionResult(text, durasi, waktu)
    UI->>U: tampilkan transkripsi (koreksi)
    UI->>NLP: process_command(text)
    NLP-->>UI: intent + parameter JSON
    U->>UI: klik Cari lowongan
    UI->>PL: run(text, data_mode, sources, hard_filters)
    PL->>NLP: process_command(text)
    PL->>DB: insert_nlp_result
    alt mode live
        loop setiap sumber × kata kunci
            PL->>SC: search(keyword)
            SC-->>PL: ScrapeResult(records, status)
            PL->>DB: insert_scraping_log
        end
        PL->>CL: clean_records(raw)
        CL-->>PL: cleaned + QualityReport
        PL->>DB: upsert_jobs(cleaned)
    end
    PL->>DB: fetch_jobs()
    PL->>RE: rank_jobs(entities, jobs)
    RE-->>PL: RankingResult
    PL->>DB: insert_search + insert_recommendations
    PL-->>UI: PipelineResult
    UI->>U: rekomendasi, skor, alasan, tautan asli
```

## 6. Entity Relationship Diagram (sesuai `src/database/schema.sql`)

```mermaid
erDiagram
    job_sources ||--o{ jobs : "source"
    job_sources ||--o{ scraping_logs : "source"
    speech_transcriptions ||--o{ nlp_results : "transcription_id"
    speech_transcriptions ||--o{ search_history : "transcription_id"
    nlp_results ||--o{ search_history : "nlp_id"
    search_history ||--o{ job_recommendations : "search_id"
    jobs ||--o{ job_recommendations : "job_id"

    job_sources {
        TEXT source_code PK
        TEXT source_name
        TEXT base_url
        INTEGER robots_allowed
        TEXT notes
    }
    jobs {
        TEXT job_id PK
        TEXT job_title
        TEXT company_name
        TEXT company_industry
        TEXT category
        TEXT province
        TEXT city
        TEXT country
        TEXT job_type
        TEXT work_mode
        TEXT education_level
        TEXT experience_level
        REAL years_of_experience
        TEXT required_skills
        REAL salary_min
        REAL salary_max
        TEXT salary_period
        TEXT currency
        TEXT job_description
        TEXT qualifications
        TEXT benefits
        TEXT posted_date
        TEXT expired_date
        INTEGER is_expired
        TEXT source FK
        TEXT job_url UK
        TEXT search_keyword
        TEXT scraped_at
        TEXT fingerprint
        TEXT data_mode
    }
    speech_transcriptions {
        INTEGER transcription_id PK
        TEXT input_type
        TEXT file_name
        REAL duration_sec
        TEXT model_name
        TEXT transcript
        TEXT corrected_transcript
        INTEGER processing_time_ms
        TEXT status
    }
    nlp_results {
        INTEGER nlp_id PK
        INTEGER transcription_id FK
        TEXT input_text
        TEXT intent
        REAL intent_confidence
        TEXT entities_json
        INTEGER processing_time_ms
    }
    search_history {
        INTEGER search_id PK
        TEXT input_mode
        TEXT raw_text
        INTEGER transcription_id FK
        INTEGER nlp_id FK
        TEXT data_mode
        TEXT sources_used
        INTEGER total_candidates
        INTEGER total_results
        INTEGER processing_time_ms
        TEXT status
    }
    job_recommendations {
        INTEGER recommendation_id PK
        INTEGER search_id FK
        TEXT job_id FK
        INTEGER rank
        REAL final_score
        TEXT category_label
        REAL job_score
        REAL skill_score
        REAL location_score
        REAL experience_score
        REAL education_score
        REAL salary_score
        TEXT matched_skills
        TEXT missing_skills
        TEXT unknown_fields
        TEXT reason
        INTEGER baseline_rank
    }
    scraping_logs {
        INTEGER log_id PK
        TEXT source FK
        TEXT search_keyword
        INTEGER pages_requested
        INTEGER pages_success
        INTEGER records_parsed
        REAL avg_response_ms
        TEXT status
        INTEGER structure_warning
    }
    evaluation_results {
        INTEGER evaluation_id PK
        TEXT module
        TEXT metric_name
        REAL metric_value
        TEXT dataset_name
        INTEGER sample_size
        TEXT details_json
    }
    uat_responses {
        INTEGER response_id PK
        TEXT respondent_code UK
        TEXT respondent_group
        INTEGER consent
        INTEGER q1_kemudahan
        INTEGER q10_gunakan_lagi
        TEXT suggestions
    }
```

Indeks: `jobs(job_title, city, province, category, source, fingerprint, search_keyword)`, `job_recommendations(search_id)`, `evaluation_results(module)`. Unique: `jobs.job_url`, `(search_id, job_id)`, `uat_responses.respondent_code`.
