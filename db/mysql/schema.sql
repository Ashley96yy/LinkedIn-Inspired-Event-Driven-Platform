-- =====================================================================
-- LinkedIn Distributed System — MySQL schema
-- Owner: Member 7 (Naveen)
-- Task 3 deliverable 3.1
--
-- Notes:
--   * All tables use InnoDB so FK constraints are enforced.
--   * utf8mb4 is used everywhere so that profile text, headlines, and
--     message content can safely store emoji / non-BMP characters.
--   * members.experience and members.education are JSON columns on
--     purpose — the team agreed not to normalize these because we never
--     filter or JOIN on their contents (see docs/db-justification.md).
--   * Every table carries created_at + updated_at with the standard
--     CURRENT_TIMESTAMP / ON UPDATE CURRENT_TIMESTAMP defaults required
--     by the task spec.
-- =====================================================================

-- ---------------------------------------------------------------------
-- members
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS members (
    member_id       VARCHAR(64)   NOT NULL,
    email           VARCHAR(255)  NOT NULL,
    password_hash   VARCHAR(255)  NOT NULL,
    first_name      VARCHAR(100)  NOT NULL,
    last_name       VARCHAR(100)  NOT NULL,
    headline        VARCHAR(255)  NULL,
    location        VARCHAR(255)  NULL,
    about           TEXT          NULL,
    experience      JSON          NULL,
    education       JSON          NULL,
    skills          JSON          NULL,
    created_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP
                                          ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (member_id),
    UNIQUE KEY uq_members_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- recruiters
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recruiters (
    recruiter_id    VARCHAR(64)   NOT NULL,
    email           VARCHAR(255)  NOT NULL,
    password_hash   VARCHAR(255)  NOT NULL,
    first_name      VARCHAR(100)  NOT NULL,
    last_name       VARCHAR(100)  NOT NULL,
    company_name    VARCHAR(255)  NOT NULL,
    company_website VARCHAR(255)  NULL,
    created_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP
                                          ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (recruiter_id),
    UNIQUE KEY uq_recruiters_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- jobs
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS jobs (
    job_id          VARCHAR(64)   NOT NULL,
    recruiter_id    VARCHAR(64)   NOT NULL,
    title           VARCHAR(255)  NOT NULL,
    description     TEXT          NOT NULL,
    location        VARCHAR(255)  NOT NULL,
    employment_type ENUM('full_time','part_time','contract','internship','temporary')
                                  NOT NULL,
    status          ENUM('open','closed','draft') NOT NULL DEFAULT 'open',
    salary_min      DECIMAL(12,2) NULL,
    salary_max      DECIMAL(12,2) NULL,
    posted_at       TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP
                                          ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (job_id),
    CONSTRAINT fk_jobs_recruiter
        FOREIGN KEY (recruiter_id) REFERENCES recruiters(recruiter_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- applications
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS applications (
    application_id  VARCHAR(64)   NOT NULL,
    job_id          VARCHAR(64)   NOT NULL,
    member_id       VARCHAR(64)   NOT NULL,
    status          ENUM('submitted','under_review','shortlisted','rejected','hired')
                                  NOT NULL DEFAULT 'submitted',
    resume_ref      VARCHAR(512)  NULL,
    cover_letter    TEXT          NULL,
    submission_source VARCHAR(50) NULL,
    created_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP
                                          ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (application_id),
    UNIQUE KEY uq_applications_job_member (job_id, member_id),
    CONSTRAINT fk_applications_job
        FOREIGN KEY (job_id) REFERENCES jobs(job_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_applications_member
        FOREIGN KEY (member_id) REFERENCES members(member_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- connection_requests
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS connection_requests (
    request_id      VARCHAR(64)   NOT NULL,
    requester_id    VARCHAR(64)   NOT NULL,
    receiver_id     VARCHAR(64)   NOT NULL,
    status          ENUM('pending','accepted','rejected','withdrawn')
                                  NOT NULL DEFAULT 'pending',
    message         VARCHAR(500)  NULL,
    created_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP
                                          ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (request_id),
    CONSTRAINT fk_connreq_requester
        FOREIGN KEY (requester_id) REFERENCES members(member_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_connreq_receiver
        FOREIGN KEY (receiver_id) REFERENCES members(member_id)
        ON DELETE CASCADE,
    UNIQUE KEY uq_pending_req (
        (CASE WHEN status = 'pending' THEN requester_id ELSE NULL END),
        (CASE WHEN status = 'pending' THEN receiver_id ELSE NULL END)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- connections
-- Stores the accepted relationship. member_a_id < member_b_id is
-- enforced at the application layer so the pair is unique regardless
-- of who initiated the request.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS connections (
    connection_id   VARCHAR(64)   NOT NULL,
    member_a_id     VARCHAR(64)   NOT NULL,
    member_b_id     VARCHAR(64)   NOT NULL,
    created_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP
                                          ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (connection_id),
    UNIQUE KEY uq_connections_pair (member_a_id, member_b_id),
    CONSTRAINT fk_connections_member_a
        FOREIGN KEY (member_a_id) REFERENCES members(member_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_connections_member_b
        FOREIGN KEY (member_b_id) REFERENCES members(member_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- idempotency_keys
-- Generic table used by every write-path service to guarantee
-- at-most-once DB effects on Kafka consumer retries.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS idempotency_keys (
    idempotency_key VARCHAR(255)  NOT NULL,
    created_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (idempotency_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- outbox_events
-- Stores events to be reliably published to Kafka
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS outbox_events (
    event_id        VARCHAR(64)   NOT NULL,
    aggregate_type  VARCHAR(255)  NOT NULL,
    aggregate_id    VARCHAR(64)   NOT NULL,
    event_type      VARCHAR(255)  NOT NULL,
    payload         JSON          NOT NULL,
    created_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at    TIMESTAMP     NULL,
    PRIMARY KEY (event_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
