-- Run this once in phpMyAdmin (SQL tab) on your existing motopro database.
-- It adds a "meaning" column to risk_rule, so the text shown next to each risk level
-- (for example "Strong helmet compliance") comes from the database instead of the code.
-- Your saved records are not touched.

USE motopro;

ALTER TABLE risk_rule ADD COLUMN meaning VARCHAR(100) NOT NULL DEFAULT '';

UPDATE risk_rule SET meaning = 'Strong helmet compliance' WHERE risk_level = 'Low';
UPDATE risk_rule SET meaning = 'Needs safety awareness'   WHERE risk_level = 'Medium';
UPDATE risk_rule SET meaning = 'Priority safety concern'  WHERE risk_level = 'High';
