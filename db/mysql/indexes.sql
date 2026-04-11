-- =====================================================================
-- LinkedIn Distributed System — MySQL secondary indexes
-- Owner: Member 7 (Naveen)
-- Task 3 deliverable 3.2
--
-- This file runs AFTER schema.sql (docker-entrypoint-initdb.d executes
-- files in alphabetical order: schema.sql → indexes.sql). Each index
-- here is justified against a specific query the services will run;
-- see docs/db-justification.md for the full mapping.
-- =====================================================================

-- Job search filters by location + employment_type + status.
-- Composite in that order so the leftmost-prefix rule covers both
-- "all open jobs in Hyderabad" and "all open full-time jobs in Hyderabad".
CREATE INDEX idx_jobs_location_type_status
    ON jobs (location, employment_type, status);

-- "Applications for this job" — recruiter dashboard lookups.
CREATE INDEX idx_applications_job_id
    ON applications (job_id);

-- "Applications I've submitted" — member's own application history.
CREATE INDEX idx_applications_member_id
    ON applications (member_id);

-- "Did requester already send a request to receiver?" dedupe check
-- before inserting a new connection_request row.
CREATE INDEX idx_connection_requests_requester_receiver
    ON connection_requests (requester_id, receiver_id);

-- "All jobs posted by this recruiter" — recruiter's own jobs list.
CREATE INDEX idx_jobs_recruiter_id
    ON jobs (recruiter_id);
