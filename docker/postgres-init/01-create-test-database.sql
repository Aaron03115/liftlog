-- Runs once, when the PostgreSQL volume is first created.
-- The main "liftlog" database comes from POSTGRES_DB; tests use their own.
CREATE DATABASE liftlog_test OWNER liftlog;
