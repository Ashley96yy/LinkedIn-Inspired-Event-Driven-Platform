-- =====================================================================
-- LinkedIn Distributed System — Schema Alterations
-- Owner: Member 7 (Naveen) + Member 1 (Rahul review)
-- Task 3 fix — based on API doc field-by-field audit
--
-- Run this AFTER schema.sql and indexes.sql have been applied.
-- Command:
--   docker exec -i mysql mysql -u root -proot linkedin_distributed_systems < db/mysql/alter_schema.sql
--
-- Note: MySQL 8 does not support `ADD COLUMN IF NOT EXISTS` (MariaDB-only
-- syntax). This script is one-shot — it assumes schema.sql has just been
-- applied to a fresh DB, so the new columns don't exist yet. If you need
-- to re-run against an already-altered DB, wipe and recreate:
--   docker compose down -v && docker compose up -d
-- =====================================================================

-- ---------------------------------------------------------------------
-- MEMBERS — add missing columns
-- ---------------------------------------------------------------------
ALTER TABLE members
    ADD COLUMN phone               VARCHAR(30)   NULL          AFTER last_name,
    ADD COLUMN profile_photo_url   VARCHAR(512)  NULL          AFTER skills,
    ADD COLUMN resume_text         TEXT          NULL          AFTER profile_photo_url,
    ADD COLUMN connections_count   INT           NOT NULL DEFAULT 0 AFTER resume_text,
    ADD COLUMN profile_views       INT           NOT NULL DEFAULT 0 AFTER connections_count;

-- ---------------------------------------------------------------------
-- RECRUITERS — add missing columns
-- ---------------------------------------------------------------------
ALTER TABLE recruiters
    ADD COLUMN company_id          VARCHAR(64)   NULL          AFTER recruiter_id,
    ADD COLUMN phone               VARCHAR(30)   NULL          AFTER last_name,
    ADD COLUMN company_industry    VARCHAR(100)  NULL          AFTER company_name,
    ADD COLUMN company_size        VARCHAR(50)   NULL          AFTER company_industry,
    ADD COLUMN role                VARCHAR(50)   NOT NULL DEFAULT 'admin' AFTER company_size;

-- ---------------------------------------------------------------------
-- JOBS — add missing columns + new indexes
-- ---------------------------------------------------------------------
ALTER TABLE jobs
    ADD COLUMN company_id          VARCHAR(64)   NULL          AFTER job_id,
    ADD COLUMN seniority_level     VARCHAR(50)   NULL          AFTER description,
    ADD COLUMN work_mode           ENUM('remote','hybrid','onsite') NULL AFTER location,
    ADD COLUMN industry            VARCHAR(100)  NULL          AFTER work_mode,
    ADD COLUMN skills_required     JSON          NULL          AFTER industry,
    ADD COLUMN salary_currency     VARCHAR(10)   NOT NULL DEFAULT 'USD' AFTER salary_max,
    ADD COLUMN views_count         INT           NOT NULL DEFAULT 0,
    ADD COLUMN applicants_count    INT           NOT NULL DEFAULT 0;

-- New indexes for job search filters
CREATE INDEX idx_jobs_industry  ON jobs (industry);
CREATE INDEX idx_jobs_work_mode ON jobs (work_mode);

-- ---------------------------------------------------------------------
-- APPLICATIONS — fix enum mismatch (CRITICAL) + add missing columns
--
-- Old enum: submitted, under_review, shortlisted, rejected, hired
-- Correct per API doc: submitted, reviewing, interview, offer, rejected
-- ---------------------------------------------------------------------
ALTER TABLE applications
    MODIFY COLUMN status ENUM('submitted','reviewing','interview','offer','rejected')
        NOT NULL DEFAULT 'submitted',
    ADD COLUMN resume_text         TEXT          NULL          AFTER resume_ref,
    ADD COLUMN answers             JSON          NULL          AFTER cover_letter,
    ADD COLUMN idempotency_key     VARCHAR(255)  NULL          AFTER answers,
    ADD UNIQUE KEY uq_applications_idempotency_key (idempotency_key);

-- NOTE: application_datetime is aliased to created_at in the service layer.
-- No duplicate column needed — document this mapping in the Profile Service.

-- ---------------------------------------------------------------------
-- CONNECTION_REQUESTS — no changes needed
-- Note: 'message' column maps to API field 'note' — service layer handles
-- the name mapping. 'withdrawn' status is a valid team addition.
-- ---------------------------------------------------------------------

-- ---------------------------------------------------------------------
-- CONNECTIONS — no changes needed
-- ---------------------------------------------------------------------

-- ---------------------------------------------------------------------
-- Verify all alterations applied
-- ---------------------------------------------------------------------
SELECT 'members columns' as check_name, COUNT(*) as col_count
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'members'
UNION
SELECT 'recruiters columns', COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'recruiters'
UNION
SELECT 'jobs columns', COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'jobs'
UNION
SELECT 'applications columns', COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'applications';
