-- ============================================================
-- MotoPro - Helmet Compliance Detection
-- Database: motopro  (MySQL / MariaDB on XAMPP)
-- 8 tables: user_account, risk_rule, media, media_event,
--           detection, review_note, manual_check, activity_log
-- Run this once in phpMyAdmin (Import tab or SQL tab).
-- Already have the database? Run migrate_dec2026.sql instead (keeps your records).
-- ============================================================

-- To start again from empty, remove the two dashes on the next line
-- (this DELETES every table and all saved records):
-- DROP DATABASE IF EXISTS motopro;

CREATE DATABASE IF NOT EXISTS motopro CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE motopro;

-- People who can log in (BR8, BR16). No public sign-up: the first account is made by
-- the first-run setup in MotoPro (always an Admin); after that only an Admin adds accounts.
CREATE TABLE user_account (
  user_id        INT AUTO_INCREMENT PRIMARY KEY,
  username       VARCHAR(50)  NOT NULL UNIQUE,
  password_hash  VARCHAR(255) NOT NULL,
  role           VARCHAR(10)  NOT NULL DEFAULT 'Operator',
  created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT chk_user_role CHECK (role IN ('Admin', 'Operator'))
) ENGINE = InnoDB;

-- Compliance-rate range of each risk level, and what it means (BR6, BR11)
CREATE TABLE risk_rule (
  risk_level  VARCHAR(10)  PRIMARY KEY,
  min_rate    DECIMAL(5,2) NOT NULL,
  max_rate    DECIMAL(5,2) NOT NULL,
  meaning     VARCHAR(100) NOT NULL DEFAULT '',
  CONSTRAINT chk_rule_range CHECK (min_rate >= 0 AND max_rate <= 100 AND min_rate <= max_rate)
) ENGINE = InnoDB;

-- Each uploaded image or video and its overall result
CREATE TABLE media (
  media_id            INT AUTO_INCREMENT PRIMARY KEY,
  file_name           VARCHAR(255) NOT NULL,
  media_type          VARCHAR(5)   NOT NULL,
  file_data           LONGBLOB     NOT NULL,
  file_size           INT          NOT NULL,
  duration_sec        DECIMAL(6,2) NULL,
  file_hash           CHAR(64)     NOT NULL UNIQUE,
  uploaded_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  total_motorcyclists INT          NOT NULL DEFAULT 0,
  compliant_count     INT          NOT NULL DEFAULT 0,
  risk_level          VARCHAR(10)  NULL,
  CONSTRAINT chk_media_type  CHECK (media_type IN ('image', 'video')),
  CONSTRAINT chk_media_count CHECK (compliant_count <= total_motorcyclists),
  CONSTRAINT fk_media_risk   FOREIGN KEY (risk_level) REFERENCES risk_rule (risk_level)
) ENGINE = InnoDB;

-- Each 10-second event of a file (an image is one event) (BR5)
CREATE TABLE media_event (
  event_id            INT AUTO_INCREMENT PRIMARY KEY,
  media_id            INT          NOT NULL,
  event_no            INT          NOT NULL,
  start_sec           DECIMAL(6,2) NOT NULL DEFAULT 0,
  end_sec             DECIMAL(6,2) NOT NULL DEFAULT 0,
  total_motorcyclists INT          NOT NULL DEFAULT 0,
  compliant_count     INT          NOT NULL DEFAULT 0,
  risk_level          VARCHAR(10)  NULL,
  CONSTRAINT uq_event_no     UNIQUE (media_id, event_no),
  CONSTRAINT chk_event_count CHECK (compliant_count <= total_motorcyclists),
  CONSTRAINT fk_event_media  FOREIGN KEY (media_id)   REFERENCES media (media_id) ON DELETE CASCADE,
  CONSTRAINT fk_event_risk   FOREIGN KEY (risk_level) REFERENCES risk_rule (risk_level)
) ENGINE = InnoDB;

-- Each counted motorcyclist, with its snapshot (BR1, BR2, BR4, BR13)
CREATE TABLE detection (
  detection_id    INT AUTO_INCREMENT PRIMARY KEY,
  event_id        INT         NOT NULL,
  tracking_id     INT         NULL,
  helmet_status   VARCHAR(10) NOT NULL,
  confidence      FLOAT       NOT NULL,
  is_corrected    TINYINT(1)  NOT NULL DEFAULT 0,
  snapshot_image  MEDIUMBLOB  NULL,
  CONSTRAINT chk_det_status CHECK (helmet_status IN ('Helmet', 'No Helmet')),
  CONSTRAINT chk_det_conf   CHECK (confidence BETWEEN 0 AND 1),
  CONSTRAINT fk_det_event   FOREIGN KEY (event_id) REFERENCES media_event (event_id) ON DELETE CASCADE
) ENGINE = InnoDB;

-- Notes written about an uploaded file (a reason, plus optional text up to 200 characters).
-- If the writer's account is deleted, the note is kept and user_id becomes NULL.
CREATE TABLE review_note (
  note_id     INT AUTO_INCREMENT PRIMARY KEY,
  media_id    INT          NOT NULL,
  user_id     INT          NULL,
  reason      VARCHAR(40)  NOT NULL DEFAULT 'Other',
  note_text   VARCHAR(200) NULL,
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME     NULL ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_note_media FOREIGN KEY (media_id) REFERENCES media (media_id) ON DELETE CASCADE,
  CONSTRAINT chk_note_reason CHECK (reason IN ('Riders hidden or overlapping', 'Riders too far, small or blurry',
                                               'Helmet hard to see', 'Other')),
  CONSTRAINT fk_note_user  FOREIGN KEY (user_id)  REFERENCES user_account (user_id) ON DELETE SET NULL
) ENGINE = InnoDB;

-- Manual count of a file, used to check the system's accuracy (BR12)
CREATE TABLE manual_check (
  check_id          INT AUTO_INCREMENT PRIMARY KEY,
  media_id          INT      NOT NULL UNIQUE,
  user_id           INT      NULL,
  actual_total      INT      NOT NULL,
  actual_compliant  INT      NOT NULL,
  checked_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME NULL ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT chk_check_total     CHECK (actual_total BETWEEN 0 AND 999),
  CONSTRAINT chk_check_compliant CHECK (actual_compliant BETWEEN 0 AND actual_total),
  CONSTRAINT fk_check_media FOREIGN KEY (media_id) REFERENCES media (media_id) ON DELETE CASCADE,
  CONSTRAINT fk_check_user  FOREIGN KEY (user_id)  REFERENCES user_account (user_id) ON DELETE SET NULL
) ENGINE = InnoDB;

-- Actions of logged-in users
CREATE TABLE activity_log (
  log_id       INT AUTO_INCREMENT PRIMARY KEY,
  user_id      INT          NULL,
  action       VARCHAR(20)  NOT NULL,
  description  VARCHAR(255) NULL,
  logged_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_log_user FOREIGN KEY (user_id) REFERENCES user_account (user_id) ON DELETE SET NULL
) ENGINE = InnoDB;

-- Starting data: default risk rules (BR6)
INSERT INTO risk_rule (risk_level, min_rate, max_rate, meaning) VALUES
  ('Low',    90.00, 100.00, 'Strong helmet compliance'),
  ('Medium', 60.00,  89.99, 'Needs safety awareness'),
  ('High',    0.00,  59.99, 'Priority safety concern');

-- No accounts are inserted here, and none are written in the code.
-- The first time MotoPro opens with no accounts, it asks you to set up the first Admin
-- (the password is saved only as a bcrypt hash). After that, Admins add accounts in Summary > Accounts.
