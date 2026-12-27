-- ============================================================
-- MotoPro database update - December 2026
-- Run ONCE in phpMyAdmin (SQL tab) on your existing motopro database,
-- AFTER making a backup (Export tab). Your saved records are kept.
--
-- What it changes:
--   1. user_account.role      - every account is an 'Admin' or an 'Operator'
--   2. review_note.reason     - why a note was written (4 fixed options)
--   3. review_note.note_text  - up to 200 characters, optional
--   4. Deleting an account keeps its notes, count checks and log entries
--      (their user_id becomes empty instead of blocking the delete)
-- ============================================================

USE motopro;

-- Step 0: run ONLY this SELECT first. Notes longer than 200 characters would stop step 3 halfway.
-- If it shows no rows, run the whole file. If it shows rows, shorten those notes (Records > Edit note) first.
SELECT note_id, CHAR_LENGTH(note_text) AS characters FROM review_note WHERE CHAR_LENGTH(note_text) > 200;

-- 1. Roles. New accounts are Operators unless an Admin chooses Admin.
ALTER TABLE user_account
  ADD COLUMN role VARCHAR(10) NOT NULL DEFAULT 'Operator' AFTER password_hash,
  ADD CONSTRAINT chk_user_role CHECK (role IN ('Admin', 'Operator'));

-- The oldest existing account becomes the first Admin (if there are accounts).
UPDATE user_account SET role = 'Admin' ORDER BY user_id LIMIT 1;

-- 2 and 3. Note reason and the 200-character note.
ALTER TABLE review_note
  ADD COLUMN reason VARCHAR(40) NOT NULL DEFAULT 'Other' AFTER user_id,
  MODIFY note_text VARCHAR(200) NULL,
  ADD CONSTRAINT chk_note_reason CHECK (reason IN (
      'Riders hidden or overlapping',
      'Riders too far, small or blurry',
      'Helmet hard to see',
      'Other'));

-- 4. Keep history when an account is deleted.
ALTER TABLE review_note  DROP FOREIGN KEY fk_note_user;
ALTER TABLE review_note  MODIFY user_id INT NULL,
  ADD CONSTRAINT fk_note_user  FOREIGN KEY (user_id) REFERENCES user_account (user_id) ON DELETE SET NULL;

ALTER TABLE manual_check DROP FOREIGN KEY fk_check_user;
ALTER TABLE manual_check MODIFY user_id INT NULL,
  ADD CONSTRAINT fk_check_user FOREIGN KEY (user_id) REFERENCES user_account (user_id) ON DELETE SET NULL;

ALTER TABLE activity_log DROP FOREIGN KEY fk_log_user;
ALTER TABLE activity_log MODIFY user_id INT NULL,
  ADD CONSTRAINT fk_log_user   FOREIGN KEY (user_id) REFERENCES user_account (user_id) ON DELETE SET NULL;

-- Check the result:
SELECT user_id, username, role FROM user_account;
