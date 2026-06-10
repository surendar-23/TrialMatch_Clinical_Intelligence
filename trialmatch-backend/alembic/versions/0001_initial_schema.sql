-- Clinical Trial Participant Matching and Eligibility Screener
-- MySQL Workbench-ready backend schema
--
-- How to use:
-- 1. Open MySQL Workbench.
-- 2. Connect using username: root, password: root.
-- 3. Open this file and run the full script.
-- 4. The script creates database `clinical_trial_matching_nlp`.
--
-- Notes:
-- - Demo records are fictional and safe for local testing.
-- - The audit tables are protected with triggers that prevent update/delete.
-- - The NLP model is represented as model/parser run metadata; do not store API keys here.

CREATE DATABASE IF NOT EXISTS `clinical_trial_matching_nlp`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `clinical_trial_matching_nlp`;

SET FOREIGN_KEY_CHECKS = 0;

-- ---------------------------------------------------------------------------
-- IAM / ORGANIZATION
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `organizations` (
  `organization_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `organization_name` VARCHAR(180) NOT NULL,
  `organization_type` ENUM('sponsor','cro','hospital','research_site','academic','other') NOT NULL DEFAULT 'hospital',
  `country_code` CHAR(2) NOT NULL DEFAULT 'US',
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`organization_id`),
  UNIQUE KEY `uk_organizations_name` (`organization_name`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `sites` (
  `site_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `organization_id` BIGINT UNSIGNED NOT NULL,
  `site_code` VARCHAR(50) NOT NULL,
  `site_name` VARCHAR(180) NOT NULL,
  `timezone` VARCHAR(80) NOT NULL DEFAULT 'UTC',
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`site_id`),
  UNIQUE KEY `uk_sites_org_code` (`organization_id`, `site_code`),
  KEY `idx_sites_org` (`organization_id`),
  CONSTRAINT `fk_sites_organization` FOREIGN KEY (`organization_id`)
    REFERENCES `organizations` (`organization_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `users` (
  `user_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `organization_id` BIGINT UNSIGNED NOT NULL,
  `site_id` BIGINT UNSIGNED NULL,
  `email` VARCHAR(254) NOT NULL,
  `display_name` VARCHAR(180) NOT NULL,
  `password_hash` VARCHAR(255) NULL,
  `status` ENUM('active','inactive','locked') NOT NULL DEFAULT 'active',
  `last_login_at` DATETIME NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `uk_users_email` (`email`),
  KEY `idx_users_org` (`organization_id`),
  KEY `idx_users_site` (`site_id`),
  CONSTRAINT `fk_users_organization` FOREIGN KEY (`organization_id`)
    REFERENCES `organizations` (`organization_id`),
  CONSTRAINT `fk_users_site` FOREIGN KEY (`site_id`)
    REFERENCES `sites` (`site_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `roles` (
  `role_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `role_code` VARCHAR(80) NOT NULL,
  `role_name` VARCHAR(120) NOT NULL,
  `description` VARCHAR(500) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`role_id`),
  UNIQUE KEY `uk_roles_code` (`role_code`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `user_roles` (
  `user_role_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `role_id` BIGINT UNSIGNED NOT NULL,
  `site_id` BIGINT UNSIGNED NULL,
  `granted_by_user_id` BIGINT UNSIGNED NULL,
  `granted_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `revoked_at` DATETIME NULL,
  PRIMARY KEY (`user_role_id`),
  UNIQUE KEY `uk_user_roles_scope` (`user_id`, `role_id`, `site_id`),
  KEY `idx_user_roles_role` (`role_id`),
  KEY `idx_user_roles_site` (`site_id`),
  KEY `idx_user_roles_granted_by` (`granted_by_user_id`),
  CONSTRAINT `fk_user_roles_user` FOREIGN KEY (`user_id`)
    REFERENCES `users` (`user_id`),
  CONSTRAINT `fk_user_roles_role` FOREIGN KEY (`role_id`)
    REFERENCES `roles` (`role_id`),
  CONSTRAINT `fk_user_roles_site` FOREIGN KEY (`site_id`)
    REFERENCES `sites` (`site_id`),
  CONSTRAINT `fk_user_roles_granted_by` FOREIGN KEY (`granted_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `data_sources` (
  `data_source_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `organization_id` BIGINT UNSIGNED NOT NULL,
  `source_code` VARCHAR(80) NOT NULL,
  `source_name` VARCHAR(180) NOT NULL,
  `source_type` ENUM('ehr','fhir','omop','csv','json','clinicaltrials_api','manual','other') NOT NULL,
  `connection_metadata` JSON NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`data_source_id`),
  UNIQUE KEY `uk_data_sources_org_code` (`organization_id`, `source_code`),
  KEY `idx_data_sources_org` (`organization_id`),
  CONSTRAINT `fk_data_sources_organization` FOREIGN KEY (`organization_id`)
    REFERENCES `organizations` (`organization_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- TERMINOLOGY
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `code_systems` (
  `code_system_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `system_code` VARCHAR(50) NOT NULL,
  `system_name` VARCHAR(160) NOT NULL,
  `version_label` VARCHAR(80) NULL,
  `uri` VARCHAR(500) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`code_system_id`),
  UNIQUE KEY `uk_code_systems_code` (`system_code`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `concepts` (
  `concept_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `code_system_id` BIGINT UNSIGNED NOT NULL,
  `concept_code` VARCHAR(120) NOT NULL,
  `preferred_label` VARCHAR(300) NOT NULL,
  `concept_type` ENUM('diagnosis','lab','medication','procedure','allergy','vital','demographic','document_text','other') NOT NULL DEFAULT 'other',
  `synonyms` JSON NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`concept_id`),
  UNIQUE KEY `uk_concepts_system_code` (`code_system_id`, `concept_code`),
  KEY `idx_concepts_type` (`concept_type`),
  CONSTRAINT `fk_concepts_code_system` FOREIGN KEY (`code_system_id`)
    REFERENCES `code_systems` (`code_system_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `concept_mappings` (
  `concept_mapping_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `source_concept_id` BIGINT UNSIGNED NOT NULL,
  `target_concept_id` BIGINT UNSIGNED NOT NULL,
  `mapping_type` ENUM('exact','narrower','broader','related','manual_review') NOT NULL DEFAULT 'related',
  `confidence_score` DECIMAL(5,4) NOT NULL DEFAULT 1.0000,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`concept_mapping_id`),
  UNIQUE KEY `uk_concept_mappings_pair` (`source_concept_id`, `target_concept_id`),
  KEY `idx_concept_mappings_target` (`target_concept_id`),
  CONSTRAINT `fk_concept_mappings_source` FOREIGN KEY (`source_concept_id`)
    REFERENCES `concepts` (`concept_id`),
  CONSTRAINT `fk_concept_mappings_target` FOREIGN KEY (`target_concept_id`)
    REFERENCES `concepts` (`concept_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `unit_mappings` (
  `unit_mapping_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `concept_id` BIGINT UNSIGNED NULL,
  `from_unit` VARCHAR(80) NOT NULL,
  `to_unit` VARCHAR(80) NOT NULL,
  `multiplier` DECIMAL(18,8) NOT NULL DEFAULT 1.00000000,
  `offset_value` DECIMAL(18,8) NOT NULL DEFAULT 0.00000000,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`unit_mapping_id`),
  UNIQUE KEY `uk_unit_mappings` (`concept_id`, `from_unit`, `to_unit`),
  CONSTRAINT `fk_unit_mappings_concept` FOREIGN KEY (`concept_id`)
    REFERENCES `concepts` (`concept_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- CLINICAL PATIENT DATA
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `patients` (
  `patient_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `organization_id` BIGINT UNSIGNED NOT NULL,
  `site_id` BIGINT UNSIGNED NULL,
  `patient_public_id` VARCHAR(80) NOT NULL,
  `first_name` VARCHAR(120) NULL,
  `last_name` VARCHAR(120) NULL,
  `date_of_birth` DATE NULL,
  `sex_at_birth` ENUM('female','male','intersex','unknown') NOT NULL DEFAULT 'unknown',
  `gender_identity` VARCHAR(80) NULL,
  `race` VARCHAR(120) NULL,
  `ethnicity` VARCHAR(120) NULL,
  `deceased_at` DATETIME NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`patient_id`),
  UNIQUE KEY `uk_patients_org_public_id` (`organization_id`, `patient_public_id`),
  KEY `idx_patients_org` (`organization_id`),
  KEY `idx_patients_site` (`site_id`),
  KEY `idx_patients_dob` (`date_of_birth`),
  CONSTRAINT `fk_patients_organization` FOREIGN KEY (`organization_id`)
    REFERENCES `organizations` (`organization_id`),
  CONSTRAINT `fk_patients_site` FOREIGN KEY (`site_id`)
    REFERENCES `sites` (`site_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `patient_identifiers` (
  `patient_identifier_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_id` BIGINT UNSIGNED NOT NULL,
  `data_source_id` BIGINT UNSIGNED NOT NULL,
  `identifier_type` VARCHAR(80) NOT NULL,
  `identifier_value` VARCHAR(160) NOT NULL,
  `is_primary` TINYINT(1) NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`patient_identifier_id`),
  UNIQUE KEY `uk_patient_identifiers_source_value` (`data_source_id`, `identifier_type`, `identifier_value`),
  KEY `idx_patient_identifiers_patient` (`patient_id`),
  CONSTRAINT `fk_patient_identifiers_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`),
  CONSTRAINT `fk_patient_identifiers_data_source` FOREIGN KEY (`data_source_id`)
    REFERENCES `data_sources` (`data_source_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `encounters` (
  `encounter_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_id` BIGINT UNSIGNED NOT NULL,
  `site_id` BIGINT UNSIGNED NULL,
  `data_source_id` BIGINT UNSIGNED NULL,
  `encounter_type` ENUM('office_visit','admission','emergency','procedure','telehealth','lab_only','other') NOT NULL DEFAULT 'other',
  `encounter_start` DATETIME NOT NULL,
  `encounter_end` DATETIME NULL,
  `external_encounter_id` VARCHAR(160) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`encounter_id`),
  KEY `idx_encounters_patient_start` (`patient_id`, `encounter_start`),
  KEY `idx_encounters_site` (`site_id`),
  KEY `idx_encounters_source` (`data_source_id`),
  CONSTRAINT `fk_encounters_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`),
  CONSTRAINT `fk_encounters_site` FOREIGN KEY (`site_id`)
    REFERENCES `sites` (`site_id`),
  CONSTRAINT `fk_encounters_data_source` FOREIGN KEY (`data_source_id`)
    REFERENCES `data_sources` (`data_source_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `conditions` (
  `condition_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_id` BIGINT UNSIGNED NOT NULL,
  `encounter_id` BIGINT UNSIGNED NULL,
  `concept_id` BIGINT UNSIGNED NOT NULL,
  `diagnosis_code_raw` VARCHAR(120) NULL,
  `diagnosis_text_raw` VARCHAR(500) NULL,
  `clinical_status` ENUM('active','resolved','historical','unknown') NOT NULL DEFAULT 'unknown',
  `verification_status` ENUM('confirmed','unconfirmed','refuted','entered_in_error','unknown') NOT NULL DEFAULT 'unknown',
  `onset_date` DATE NULL,
  `resolution_date` DATE NULL,
  `data_source_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`condition_id`),
  KEY `idx_conditions_patient_concept` (`patient_id`, `concept_id`),
  KEY `idx_conditions_onset` (`onset_date`),
  KEY `idx_conditions_encounter` (`encounter_id`),
  KEY `idx_conditions_source` (`data_source_id`),
  CONSTRAINT `fk_conditions_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`),
  CONSTRAINT `fk_conditions_encounter` FOREIGN KEY (`encounter_id`)
    REFERENCES `encounters` (`encounter_id`),
  CONSTRAINT `fk_conditions_concept` FOREIGN KEY (`concept_id`)
    REFERENCES `concepts` (`concept_id`),
  CONSTRAINT `fk_conditions_data_source` FOREIGN KEY (`data_source_id`)
    REFERENCES `data_sources` (`data_source_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `observations` (
  `observation_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_id` BIGINT UNSIGNED NOT NULL,
  `encounter_id` BIGINT UNSIGNED NULL,
  `concept_id` BIGINT UNSIGNED NOT NULL,
  `observation_type` ENUM('lab','vital','measurement','score','other') NOT NULL DEFAULT 'lab',
  `value_number` DECIMAL(18,6) NULL,
  `value_text` VARCHAR(500) NULL,
  `unit` VARCHAR(80) NULL,
  `reference_range_low` DECIMAL(18,6) NULL,
  `reference_range_high` DECIMAL(18,6) NULL,
  `abnormal_flag` ENUM('normal','low','high','critical_low','critical_high','unknown') NOT NULL DEFAULT 'unknown',
  `effective_at` DATETIME NOT NULL,
  `data_source_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`observation_id`),
  KEY `idx_observations_patient_concept_time` (`patient_id`, `concept_id`, `effective_at`),
  KEY `idx_observations_concept_value` (`concept_id`, `value_number`),
  KEY `idx_observations_encounter` (`encounter_id`),
  KEY `idx_observations_source` (`data_source_id`),
  CONSTRAINT `fk_observations_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`),
  CONSTRAINT `fk_observations_encounter` FOREIGN KEY (`encounter_id`)
    REFERENCES `encounters` (`encounter_id`),
  CONSTRAINT `fk_observations_concept` FOREIGN KEY (`concept_id`)
    REFERENCES `concepts` (`concept_id`),
  CONSTRAINT `fk_observations_data_source` FOREIGN KEY (`data_source_id`)
    REFERENCES `data_sources` (`data_source_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `medications` (
  `medication_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_id` BIGINT UNSIGNED NOT NULL,
  `encounter_id` BIGINT UNSIGNED NULL,
  `concept_id` BIGINT UNSIGNED NOT NULL,
  `medication_text_raw` VARCHAR(500) NULL,
  `status` ENUM('active','completed','stopped','on_hold','unknown') NOT NULL DEFAULT 'unknown',
  `route` VARCHAR(80) NULL,
  `dose` VARCHAR(120) NULL,
  `frequency` VARCHAR(120) NULL,
  `start_date` DATE NULL,
  `end_date` DATE NULL,
  `data_source_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`medication_id`),
  KEY `idx_medications_patient_concept` (`patient_id`, `concept_id`),
  KEY `idx_medications_status` (`status`),
  KEY `idx_medications_dates` (`start_date`, `end_date`),
  KEY `idx_medications_encounter` (`encounter_id`),
  KEY `idx_medications_source` (`data_source_id`),
  CONSTRAINT `fk_medications_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`),
  CONSTRAINT `fk_medications_encounter` FOREIGN KEY (`encounter_id`)
    REFERENCES `encounters` (`encounter_id`),
  CONSTRAINT `fk_medications_concept` FOREIGN KEY (`concept_id`)
    REFERENCES `concepts` (`concept_id`),
  CONSTRAINT `fk_medications_data_source` FOREIGN KEY (`data_source_id`)
    REFERENCES `data_sources` (`data_source_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `procedures` (
  `procedure_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_id` BIGINT UNSIGNED NOT NULL,
  `encounter_id` BIGINT UNSIGNED NULL,
  `concept_id` BIGINT UNSIGNED NOT NULL,
  `procedure_text_raw` VARCHAR(500) NULL,
  `performed_at` DATETIME NULL,
  `status` ENUM('performed','scheduled','cancelled','unknown') NOT NULL DEFAULT 'performed',
  `data_source_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`procedure_id`),
  KEY `idx_procedures_patient_concept_time` (`patient_id`, `concept_id`, `performed_at`),
  KEY `idx_procedures_encounter` (`encounter_id`),
  KEY `idx_procedures_source` (`data_source_id`),
  CONSTRAINT `fk_procedures_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`),
  CONSTRAINT `fk_procedures_encounter` FOREIGN KEY (`encounter_id`)
    REFERENCES `encounters` (`encounter_id`),
  CONSTRAINT `fk_procedures_concept` FOREIGN KEY (`concept_id`)
    REFERENCES `concepts` (`concept_id`),
  CONSTRAINT `fk_procedures_data_source` FOREIGN KEY (`data_source_id`)
    REFERENCES `data_sources` (`data_source_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `allergies` (
  `allergy_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_id` BIGINT UNSIGNED NOT NULL,
  `concept_id` BIGINT UNSIGNED NOT NULL,
  `allergy_text_raw` VARCHAR(500) NULL,
  `reaction` VARCHAR(500) NULL,
  `severity` ENUM('mild','moderate','severe','life_threatening','unknown') NOT NULL DEFAULT 'unknown',
  `status` ENUM('active','inactive','unknown') NOT NULL DEFAULT 'active',
  `recorded_at` DATETIME NULL,
  `data_source_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`allergy_id`),
  KEY `idx_allergies_patient_concept` (`patient_id`, `concept_id`),
  KEY `idx_allergies_source` (`data_source_id`),
  CONSTRAINT `fk_allergies_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`),
  CONSTRAINT `fk_allergies_concept` FOREIGN KEY (`concept_id`)
    REFERENCES `concepts` (`concept_id`),
  CONSTRAINT `fk_allergies_data_source` FOREIGN KEY (`data_source_id`)
    REFERENCES `data_sources` (`data_source_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `clinical_documents` (
  `clinical_document_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_id` BIGINT UNSIGNED NOT NULL,
  `encounter_id` BIGINT UNSIGNED NULL,
  `data_source_id` BIGINT UNSIGNED NULL,
  `document_type` ENUM('progress_note','discharge_summary','pathology','radiology','lab_report','other') NOT NULL DEFAULT 'other',
  `document_title` VARCHAR(300) NULL,
  `document_text` LONGTEXT NOT NULL,
  `authored_at` DATETIME NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`clinical_document_id`),
  KEY `idx_clinical_documents_patient_date` (`patient_id`, `authored_at`),
  KEY `idx_clinical_documents_encounter` (`encounter_id`),
  KEY `idx_clinical_documents_source` (`data_source_id`),
  CONSTRAINT `fk_clinical_documents_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`),
  CONSTRAINT `fk_clinical_documents_encounter` FOREIGN KEY (`encounter_id`)
    REFERENCES `encounters` (`encounter_id`),
  CONSTRAINT `fk_clinical_documents_data_source` FOREIGN KEY (`data_source_id`)
    REFERENCES `data_sources` (`data_source_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `document_mentions` (
  `document_mention_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `clinical_document_id` BIGINT UNSIGNED NOT NULL,
  `concept_id` BIGINT UNSIGNED NOT NULL,
  `mention_text` VARCHAR(500) NOT NULL,
  `section_name` VARCHAR(160) NULL,
  `negated` TINYINT(1) NOT NULL DEFAULT 0,
  `temporality` ENUM('current','historical','future','hypothetical','unknown') NOT NULL DEFAULT 'unknown',
  `confidence_score` DECIMAL(5,4) NOT NULL DEFAULT 1.0000,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`document_mention_id`),
  KEY `idx_document_mentions_document` (`clinical_document_id`),
  KEY `idx_document_mentions_concept` (`concept_id`),
  CONSTRAINT `fk_document_mentions_document` FOREIGN KEY (`clinical_document_id`)
    REFERENCES `clinical_documents` (`clinical_document_id`),
  CONSTRAINT `fk_document_mentions_concept` FOREIGN KEY (`concept_id`)
    REFERENCES `concepts` (`concept_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- TRIALS AND ELIGIBILITY CRITERIA
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `trials` (
  `trial_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `owning_organization_id` BIGINT UNSIGNED NULL,
  `registry_source` VARCHAR(80) NOT NULL DEFAULT 'manual',
  `registry_id` VARCHAR(120) NOT NULL,
  `trial_title` VARCHAR(500) NOT NULL,
  `phase` ENUM('early_phase_1','phase_1','phase_1_2','phase_2','phase_2_3','phase_3','phase_4','not_applicable','unknown') NOT NULL DEFAULT 'unknown',
  `therapeutic_area` VARCHAR(180) NULL,
  `trial_status` ENUM('draft','recruiting','active_not_recruiting','completed','terminated','unknown') NOT NULL DEFAULT 'draft',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`trial_id`),
  UNIQUE KEY `uk_trials_registry` (`registry_source`, `registry_id`),
  KEY `idx_trials_org` (`owning_organization_id`),
  KEY `idx_trials_status` (`trial_status`),
  CONSTRAINT `fk_trials_organization` FOREIGN KEY (`owning_organization_id`)
    REFERENCES `organizations` (`organization_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `trial_versions` (
  `trial_version_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `trial_id` BIGINT UNSIGNED NOT NULL,
  `version_label` VARCHAR(120) NOT NULL,
  `protocol_number` VARCHAR(120) NULL,
  `protocol_date` DATE NULL,
  `version_status` ENUM('draft','reviewed','approved','retired') NOT NULL DEFAULT 'draft',
  `source_hash` CHAR(64) NULL,
  `created_by_user_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`trial_version_id`),
  UNIQUE KEY `uk_trial_versions_trial_label` (`trial_id`, `version_label`),
  KEY `idx_trial_versions_created_by` (`created_by_user_id`),
  CONSTRAINT `fk_trial_versions_trial` FOREIGN KEY (`trial_id`)
    REFERENCES `trials` (`trial_id`),
  CONSTRAINT `fk_trial_versions_created_by` FOREIGN KEY (`created_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `trial_sites` (
  `trial_site_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `trial_id` BIGINT UNSIGNED NOT NULL,
  `site_id` BIGINT UNSIGNED NOT NULL,
  `site_trial_status` ENUM('planned','open','paused','closed') NOT NULL DEFAULT 'planned',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`trial_site_id`),
  UNIQUE KEY `uk_trial_sites_trial_site` (`trial_id`, `site_id`),
  KEY `idx_trial_sites_site` (`site_id`),
  CONSTRAINT `fk_trial_sites_trial` FOREIGN KEY (`trial_id`)
    REFERENCES `trials` (`trial_id`),
  CONSTRAINT `fk_trial_sites_site` FOREIGN KEY (`site_id`)
    REFERENCES `sites` (`site_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `trial_documents` (
  `trial_document_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `trial_version_id` BIGINT UNSIGNED NOT NULL,
  `document_type` ENUM('protocol','registry_record','amendment','manual_entry','other') NOT NULL DEFAULT 'protocol',
  `document_title` VARCHAR(300) NOT NULL,
  `document_text` LONGTEXT NOT NULL,
  `source_uri` VARCHAR(800) NULL,
  `content_hash` CHAR(64) NULL,
  `uploaded_by_user_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`trial_document_id`),
  KEY `idx_trial_documents_version` (`trial_version_id`),
  KEY `idx_trial_documents_uploaded_by` (`uploaded_by_user_id`),
  CONSTRAINT `fk_trial_documents_version` FOREIGN KEY (`trial_version_id`)
    REFERENCES `trial_versions` (`trial_version_id`),
  CONSTRAINT `fk_trial_documents_uploaded_by` FOREIGN KEY (`uploaded_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `trial_document_sections` (
  `trial_document_section_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `trial_document_id` BIGINT UNSIGNED NOT NULL,
  `section_type` ENUM('inclusion','exclusion','background','schedule','other') NOT NULL DEFAULT 'other',
  `section_heading` VARCHAR(300) NULL,
  `section_text` LONGTEXT NOT NULL,
  `section_order` INT UNSIGNED NOT NULL DEFAULT 1,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`trial_document_section_id`),
  KEY `idx_trial_document_sections_document` (`trial_document_id`),
  KEY `idx_trial_document_sections_type` (`section_type`),
  CONSTRAINT `fk_trial_document_sections_document` FOREIGN KEY (`trial_document_id`)
    REFERENCES `trial_documents` (`trial_document_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `eligibility_criteria` (
  `eligibility_criterion_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `trial_version_id` BIGINT UNSIGNED NOT NULL,
  `trial_document_section_id` BIGINT UNSIGNED NULL,
  `criterion_order` INT UNSIGNED NOT NULL DEFAULT 1,
  `polarity` ENUM('inclusion','exclusion') NOT NULL,
  `criterion_type` ENUM('demographic','condition','lab','medication','procedure','allergy','document_text','consent','other') NOT NULL DEFAULT 'other',
  `raw_text` TEXT NOT NULL,
  `normalized_text` TEXT NULL,
  `review_status` ENUM('draft','needs_review','approved','rejected') NOT NULL DEFAULT 'draft',
  `reviewed_by_user_id` BIGINT UNSIGNED NULL,
  `reviewed_at` DATETIME NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`eligibility_criterion_id`),
  KEY `idx_eligibility_criteria_version` (`trial_version_id`),
  KEY `idx_eligibility_criteria_section` (`trial_document_section_id`),
  KEY `idx_eligibility_criteria_polarity` (`polarity`),
  KEY `idx_eligibility_criteria_reviewed_by` (`reviewed_by_user_id`),
  CONSTRAINT `fk_eligibility_criteria_version` FOREIGN KEY (`trial_version_id`)
    REFERENCES `trial_versions` (`trial_version_id`),
  CONSTRAINT `fk_eligibility_criteria_section` FOREIGN KEY (`trial_document_section_id`)
    REFERENCES `trial_document_sections` (`trial_document_section_id`),
  CONSTRAINT `fk_eligibility_criteria_reviewed_by` FOREIGN KEY (`reviewed_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `criterion_rules` (
  `criterion_rule_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `eligibility_criterion_id` BIGINT UNSIGNED NOT NULL,
  `concept_id` BIGINT UNSIGNED NULL,
  `rule_type` ENUM(
    'min_age',
    'max_age',
    'sex',
    'diagnosis_present',
    'diagnosis_absent',
    'lab_threshold',
    'medication_present',
    'medication_absent',
    'procedure_present',
    'procedure_absent',
    'allergy_present',
    'allergy_absent',
    'text_mention',
    'consent_required',
    'custom'
  ) NOT NULL,
  `operator_symbol` ENUM('=','!=','>','>=','<','<=','between','contains','present','absent','unknown') NOT NULL DEFAULT 'unknown',
  `value_number` DECIMAL(18,6) NULL,
  `value_number_high` DECIMAL(18,6) NULL,
  `value_text` VARCHAR(500) NULL,
  `unit` VARCHAR(80) NULL,
  `lookback_days` INT UNSIGNED NULL,
  `logic_group` VARCHAR(80) NULL,
  `structured_rule` JSON NULL,
  `confidence_score` DECIMAL(5,4) NOT NULL DEFAULT 1.0000,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`criterion_rule_id`),
  KEY `idx_criterion_rules_criterion` (`eligibility_criterion_id`),
  KEY `idx_criterion_rules_concept` (`concept_id`),
  KEY `idx_criterion_rules_type` (`rule_type`),
  CONSTRAINT `fk_criterion_rules_criterion` FOREIGN KEY (`eligibility_criterion_id`)
    REFERENCES `eligibility_criteria` (`eligibility_criterion_id`),
  CONSTRAINT `fk_criterion_rules_concept` FOREIGN KEY (`concept_id`)
    REFERENCES `concepts` (`concept_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `criterion_concepts` (
  `criterion_concept_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `eligibility_criterion_id` BIGINT UNSIGNED NOT NULL,
  `concept_id` BIGINT UNSIGNED NOT NULL,
  `mention_text` VARCHAR(500) NULL,
  `extraction_method` ENUM('nlp','manual','rule_based') NOT NULL DEFAULT 'nlp',
  `confidence_score` DECIMAL(5,4) NOT NULL DEFAULT 1.0000,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`criterion_concept_id`),
  UNIQUE KEY `uk_criterion_concepts` (`eligibility_criterion_id`, `concept_id`, `mention_text`),
  KEY `idx_criterion_concepts_concept` (`concept_id`),
  CONSTRAINT `fk_criterion_concepts_criterion` FOREIGN KEY (`eligibility_criterion_id`)
    REFERENCES `eligibility_criteria` (`eligibility_criterion_id`),
  CONSTRAINT `fk_criterion_concepts_concept` FOREIGN KEY (`concept_id`)
    REFERENCES `concepts` (`concept_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- NLP PARSER / MODEL METADATA
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `model_versions` (
  `model_version_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `provider` VARCHAR(80) NOT NULL,
  `model_name` VARCHAR(160) NOT NULL,
  `model_version_label` VARCHAR(160) NOT NULL,
  `task_type` ENUM('criteria_parser','patient_matcher','explanation_generator','note_extractor','other') NOT NULL,
  `prompt_version` VARCHAR(120) NULL,
  `configuration` JSON NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`model_version_id`),
  UNIQUE KEY `uk_model_versions` (`provider`, `model_name`, `model_version_label`, `task_type`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `parser_runs` (
  `parser_run_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `trial_version_id` BIGINT UNSIGNED NOT NULL,
  `trial_document_id` BIGINT UNSIGNED NULL,
  `model_version_id` BIGINT UNSIGNED NOT NULL,
  `started_by_user_id` BIGINT UNSIGNED NULL,
  `run_status` ENUM('queued','running','completed','failed','cancelled') NOT NULL DEFAULT 'queued',
  `started_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `completed_at` DATETIME NULL,
  `input_hash` CHAR(64) NULL,
  `error_message` TEXT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`parser_run_id`),
  KEY `idx_parser_runs_version` (`trial_version_id`),
  KEY `idx_parser_runs_document` (`trial_document_id`),
  KEY `idx_parser_runs_model` (`model_version_id`),
  KEY `idx_parser_runs_user` (`started_by_user_id`),
  CONSTRAINT `fk_parser_runs_trial_version` FOREIGN KEY (`trial_version_id`)
    REFERENCES `trial_versions` (`trial_version_id`),
  CONSTRAINT `fk_parser_runs_document` FOREIGN KEY (`trial_document_id`)
    REFERENCES `trial_documents` (`trial_document_id`),
  CONSTRAINT `fk_parser_runs_model` FOREIGN KEY (`model_version_id`)
    REFERENCES `model_versions` (`model_version_id`),
  CONSTRAINT `fk_parser_runs_user` FOREIGN KEY (`started_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `parser_outputs` (
  `parser_output_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `parser_run_id` BIGINT UNSIGNED NOT NULL,
  `eligibility_criterion_id` BIGINT UNSIGNED NULL,
  `criterion_rule_id` BIGINT UNSIGNED NULL,
  `raw_output` JSON NOT NULL,
  `normalized_output` JSON NULL,
  `confidence_score` DECIMAL(5,4) NOT NULL DEFAULT 1.0000,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`parser_output_id`),
  KEY `idx_parser_outputs_run` (`parser_run_id`),
  KEY `idx_parser_outputs_criterion` (`eligibility_criterion_id`),
  KEY `idx_parser_outputs_rule` (`criterion_rule_id`),
  CONSTRAINT `fk_parser_outputs_run` FOREIGN KEY (`parser_run_id`)
    REFERENCES `parser_runs` (`parser_run_id`),
  CONSTRAINT `fk_parser_outputs_criterion` FOREIGN KEY (`eligibility_criterion_id`)
    REFERENCES `eligibility_criteria` (`eligibility_criterion_id`),
  CONSTRAINT `fk_parser_outputs_rule` FOREIGN KEY (`criterion_rule_id`)
    REFERENCES `criterion_rules` (`criterion_rule_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- SCREENING, MATCHING, EXPLANATIONS
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `screening_cohorts` (
  `screening_cohort_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `trial_version_id` BIGINT UNSIGNED NOT NULL,
  `site_id` BIGINT UNSIGNED NULL,
  `cohort_name` VARCHAR(180) NOT NULL,
  `cohort_status` ENUM('draft','ready','screened','archived') NOT NULL DEFAULT 'draft',
  `created_by_user_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`screening_cohort_id`),
  KEY `idx_screening_cohorts_version` (`trial_version_id`),
  KEY `idx_screening_cohorts_site` (`site_id`),
  KEY `idx_screening_cohorts_user` (`created_by_user_id`),
  CONSTRAINT `fk_screening_cohorts_trial_version` FOREIGN KEY (`trial_version_id`)
    REFERENCES `trial_versions` (`trial_version_id`),
  CONSTRAINT `fk_screening_cohorts_site` FOREIGN KEY (`site_id`)
    REFERENCES `sites` (`site_id`),
  CONSTRAINT `fk_screening_cohorts_user` FOREIGN KEY (`created_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `cohort_patients` (
  `cohort_patient_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `screening_cohort_id` BIGINT UNSIGNED NOT NULL,
  `patient_id` BIGINT UNSIGNED NOT NULL,
  `added_by_user_id` BIGINT UNSIGNED NULL,
  `added_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`cohort_patient_id`),
  UNIQUE KEY `uk_cohort_patients` (`screening_cohort_id`, `patient_id`),
  KEY `idx_cohort_patients_patient` (`patient_id`),
  KEY `idx_cohort_patients_user` (`added_by_user_id`),
  CONSTRAINT `fk_cohort_patients_cohort` FOREIGN KEY (`screening_cohort_id`)
    REFERENCES `screening_cohorts` (`screening_cohort_id`),
  CONSTRAINT `fk_cohort_patients_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`),
  CONSTRAINT `fk_cohort_patients_user` FOREIGN KEY (`added_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `match_runs` (
  `match_run_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `screening_cohort_id` BIGINT UNSIGNED NOT NULL,
  `trial_version_id` BIGINT UNSIGNED NOT NULL,
  `model_version_id` BIGINT UNSIGNED NULL,
  `started_by_user_id` BIGINT UNSIGNED NULL,
  `run_status` ENUM('queued','running','completed','failed','cancelled') NOT NULL DEFAULT 'queued',
  `started_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `completed_at` DATETIME NULL,
  `matching_algorithm_version` VARCHAR(120) NOT NULL DEFAULT 'rules-v1',
  `configuration` JSON NULL,
  `error_message` TEXT NULL,
  PRIMARY KEY (`match_run_id`),
  KEY `idx_match_runs_cohort` (`screening_cohort_id`),
  KEY `idx_match_runs_version` (`trial_version_id`),
  KEY `idx_match_runs_model` (`model_version_id`),
  KEY `idx_match_runs_user` (`started_by_user_id`),
  CONSTRAINT `fk_match_runs_cohort` FOREIGN KEY (`screening_cohort_id`)
    REFERENCES `screening_cohorts` (`screening_cohort_id`),
  CONSTRAINT `fk_match_runs_trial_version` FOREIGN KEY (`trial_version_id`)
    REFERENCES `trial_versions` (`trial_version_id`),
  CONSTRAINT `fk_match_runs_model` FOREIGN KEY (`model_version_id`)
    REFERENCES `model_versions` (`model_version_id`),
  CONSTRAINT `fk_match_runs_user` FOREIGN KEY (`started_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `patient_matches` (
  `patient_match_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `match_run_id` BIGINT UNSIGNED NOT NULL,
  `patient_id` BIGINT UNSIGNED NOT NULL,
  `overall_status` ENUM('eligible','partial','needs_review','excluded') NOT NULL DEFAULT 'needs_review',
  `match_score` DECIMAL(5,2) NOT NULL DEFAULT 0.00,
  `inclusion_pass_count` INT UNSIGNED NOT NULL DEFAULT 0,
  `inclusion_total_count` INT UNSIGNED NOT NULL DEFAULT 0,
  `exclusion_hit_count` INT UNSIGNED NOT NULL DEFAULT 0,
  `missing_data_count` INT UNSIGNED NOT NULL DEFAULT 0,
  `plain_language_summary` TEXT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`patient_match_id`),
  UNIQUE KEY `uk_patient_matches_run_patient` (`match_run_id`, `patient_id`),
  KEY `idx_patient_matches_patient` (`patient_id`),
  KEY `idx_patient_matches_status` (`overall_status`),
  KEY `idx_patient_matches_score` (`match_score`),
  CONSTRAINT `fk_patient_matches_match_run` FOREIGN KEY (`match_run_id`)
    REFERENCES `match_runs` (`match_run_id`),
  CONSTRAINT `fk_patient_matches_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `criterion_evaluations` (
  `criterion_evaluation_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_match_id` BIGINT UNSIGNED NOT NULL,
  `criterion_rule_id` BIGINT UNSIGNED NOT NULL,
  `evaluation_result` ENUM('passed','failed','unknown','not_applicable') NOT NULL DEFAULT 'unknown',
  `confidence_score` DECIMAL(5,4) NOT NULL DEFAULT 1.0000,
  `evidence_summary` TEXT NULL,
  `computed_value_number` DECIMAL(18,6) NULL,
  `computed_value_text` VARCHAR(500) NULL,
  `computed_unit` VARCHAR(80) NULL,
  `evaluated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`criterion_evaluation_id`),
  UNIQUE KEY `uk_criterion_evaluations_match_rule` (`patient_match_id`, `criterion_rule_id`),
  KEY `idx_criterion_evaluations_rule` (`criterion_rule_id`),
  KEY `idx_criterion_evaluations_result` (`evaluation_result`),
  CONSTRAINT `fk_criterion_evaluations_patient_match` FOREIGN KEY (`patient_match_id`)
    REFERENCES `patient_matches` (`patient_match_id`),
  CONSTRAINT `fk_criterion_evaluations_rule` FOREIGN KEY (`criterion_rule_id`)
    REFERENCES `criterion_rules` (`criterion_rule_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `evidence_links` (
  `evidence_link_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `criterion_evaluation_id` BIGINT UNSIGNED NOT NULL,
  `source_table` ENUM('patients','conditions','observations','medications','procedures','allergies','clinical_documents','document_mentions') NOT NULL,
  `source_record_id` BIGINT UNSIGNED NOT NULL,
  `evidence_role` ENUM('supports','contradicts','context','missing_expected') NOT NULL DEFAULT 'supports',
  `evidence_text` TEXT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`evidence_link_id`),
  KEY `idx_evidence_links_evaluation` (`criterion_evaluation_id`),
  KEY `idx_evidence_links_source` (`source_table`, `source_record_id`),
  CONSTRAINT `fk_evidence_links_evaluation` FOREIGN KEY (`criterion_evaluation_id`)
    REFERENCES `criterion_evaluations` (`criterion_evaluation_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `missing_data_items` (
  `missing_data_item_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_match_id` BIGINT UNSIGNED NOT NULL,
  `criterion_rule_id` BIGINT UNSIGNED NOT NULL,
  `missing_data_type` ENUM('lab','diagnosis','medication','procedure','document','consent','demographic','other') NOT NULL DEFAULT 'other',
  `description` VARCHAR(700) NOT NULL,
  `status` ENUM('open','requested','resolved','waived') NOT NULL DEFAULT 'open',
  `resolved_by_user_id` BIGINT UNSIGNED NULL,
  `resolved_at` DATETIME NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`missing_data_item_id`),
  KEY `idx_missing_data_items_match` (`patient_match_id`),
  KEY `idx_missing_data_items_rule` (`criterion_rule_id`),
  KEY `idx_missing_data_items_status` (`status`),
  KEY `idx_missing_data_items_resolved_by` (`resolved_by_user_id`),
  CONSTRAINT `fk_missing_data_items_patient_match` FOREIGN KEY (`patient_match_id`)
    REFERENCES `patient_matches` (`patient_match_id`),
  CONSTRAINT `fk_missing_data_items_rule` FOREIGN KEY (`criterion_rule_id`)
    REFERENCES `criterion_rules` (`criterion_rule_id`),
  CONSTRAINT `fk_missing_data_items_resolved_by` FOREIGN KEY (`resolved_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `screening_flags` (
  `screening_flag_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_match_id` BIGINT UNSIGNED NOT NULL,
  `criterion_evaluation_id` BIGINT UNSIGNED NULL,
  `flag_category` ENUM('exclusion_conflict','missing_data','data_quality','model_confidence','manual_review','other') NOT NULL DEFAULT 'other',
  `severity` ENUM('info','warning','critical') NOT NULL DEFAULT 'warning',
  `flag_text` VARCHAR(800) NOT NULL,
  `status` ENUM('open','acknowledged','resolved') NOT NULL DEFAULT 'open',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `resolved_by_user_id` BIGINT UNSIGNED NULL,
  `resolved_at` DATETIME NULL,
  PRIMARY KEY (`screening_flag_id`),
  KEY `idx_screening_flags_match` (`patient_match_id`),
  KEY `idx_screening_flags_evaluation` (`criterion_evaluation_id`),
  KEY `idx_screening_flags_status` (`status`),
  KEY `idx_screening_flags_resolved_by` (`resolved_by_user_id`),
  CONSTRAINT `fk_screening_flags_patient_match` FOREIGN KEY (`patient_match_id`)
    REFERENCES `patient_matches` (`patient_match_id`),
  CONSTRAINT `fk_screening_flags_evaluation` FOREIGN KEY (`criterion_evaluation_id`)
    REFERENCES `criterion_evaluations` (`criterion_evaluation_id`),
  CONSTRAINT `fk_screening_flags_resolved_by` FOREIGN KEY (`resolved_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `review_tasks` (
  `review_task_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_match_id` BIGINT UNSIGNED NOT NULL,
  `assigned_to_user_id` BIGINT UNSIGNED NULL,
  `assigned_by_user_id` BIGINT UNSIGNED NULL,
  `task_status` ENUM('open','in_progress','completed','cancelled') NOT NULL DEFAULT 'open',
  `priority` ENUM('low','normal','high','urgent') NOT NULL DEFAULT 'normal',
  `due_at` DATETIME NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `completed_at` DATETIME NULL,
  PRIMARY KEY (`review_task_id`),
  KEY `idx_review_tasks_match` (`patient_match_id`),
  KEY `idx_review_tasks_assigned_to` (`assigned_to_user_id`),
  KEY `idx_review_tasks_status` (`task_status`),
  CONSTRAINT `fk_review_tasks_patient_match` FOREIGN KEY (`patient_match_id`)
    REFERENCES `patient_matches` (`patient_match_id`),
  CONSTRAINT `fk_review_tasks_assigned_to` FOREIGN KEY (`assigned_to_user_id`)
    REFERENCES `users` (`user_id`),
  CONSTRAINT `fk_review_tasks_assigned_by` FOREIGN KEY (`assigned_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `reviewer_decisions` (
  `reviewer_decision_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_match_id` BIGINT UNSIGNED NOT NULL,
  `criterion_evaluation_id` BIGINT UNSIGNED NULL,
  `reviewer_user_id` BIGINT UNSIGNED NOT NULL,
  `decision` ENUM('eligible','ineligible','needs_more_info','override_include','override_exclude') NOT NULL,
  `decision_reason` TEXT NOT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`reviewer_decision_id`),
  KEY `idx_reviewer_decisions_match` (`patient_match_id`),
  KEY `idx_reviewer_decisions_evaluation` (`criterion_evaluation_id`),
  KEY `idx_reviewer_decisions_user` (`reviewer_user_id`),
  CONSTRAINT `fk_reviewer_decisions_patient_match` FOREIGN KEY (`patient_match_id`)
    REFERENCES `patient_matches` (`patient_match_id`),
  CONSTRAINT `fk_reviewer_decisions_evaluation` FOREIGN KEY (`criterion_evaluation_id`)
    REFERENCES `criterion_evaluations` (`criterion_evaluation_id`),
  CONSTRAINT `fk_reviewer_decisions_user` FOREIGN KEY (`reviewer_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `patient_consents` (
  `patient_consent_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `patient_id` BIGINT UNSIGNED NOT NULL,
  `trial_id` BIGINT UNSIGNED NULL,
  `consent_type` ENUM('research_contact','data_use','trial_prescreening','trial_participation','other') NOT NULL,
  `consent_status` ENUM('granted','revoked','unknown') NOT NULL DEFAULT 'unknown',
  `effective_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `expires_at` DATETIME NULL,
  `recorded_by_user_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`patient_consent_id`),
  KEY `idx_patient_consents_patient` (`patient_id`),
  KEY `idx_patient_consents_trial` (`trial_id`),
  KEY `idx_patient_consents_user` (`recorded_by_user_id`),
  CONSTRAINT `fk_patient_consents_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`),
  CONSTRAINT `fk_patient_consents_trial` FOREIGN KEY (`trial_id`)
    REFERENCES `trials` (`trial_id`),
  CONSTRAINT `fk_patient_consents_user` FOREIGN KEY (`recorded_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- COMPLIANCE / AUDIT
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `audit_events` (
  `audit_event_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `actor_user_id` BIGINT UNSIGNED NULL,
  `action` VARCHAR(100) NOT NULL,
  `entity_type` VARCHAR(80) NOT NULL,
  `entity_id` BIGINT UNSIGNED NULL,
  `summary` VARCHAR(700) NOT NULL,
  `old_values` JSON NULL,
  `new_values` JSON NULL,
  `metadata` JSON NULL,
  `request_id` VARCHAR(120) NULL,
  `ip_address` VARCHAR(64) NULL,
  `user_agent` VARCHAR(500) NULL,
  `previous_event_hash` CHAR(64) NULL,
  `event_hash` CHAR(64) NOT NULL,
  `occurred_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`audit_event_id`),
  KEY `idx_audit_events_actor_time` (`actor_user_id`, `occurred_at`),
  KEY `idx_audit_events_entity` (`entity_type`, `entity_id`),
  KEY `idx_audit_events_action` (`action`),
  CONSTRAINT `fk_audit_events_actor` FOREIGN KEY (`actor_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `electronic_signatures` (
  `electronic_signature_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `audit_event_id` BIGINT UNSIGNED NOT NULL,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `signature_meaning` ENUM('reviewed','approved','rejected','certified','attested') NOT NULL,
  `signature_reason` VARCHAR(700) NOT NULL,
  `signature_hash` CHAR(64) NOT NULL,
  `signed_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`electronic_signature_id`),
  UNIQUE KEY `uk_electronic_signatures_event_user` (`audit_event_id`, `user_id`, `signature_meaning`),
  KEY `idx_electronic_signatures_user` (`user_id`),
  CONSTRAINT `fk_electronic_signatures_audit_event` FOREIGN KEY (`audit_event_id`)
    REFERENCES `audit_events` (`audit_event_id`),
  CONSTRAINT `fk_electronic_signatures_user` FOREIGN KEY (`user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `data_snapshots` (
  `data_snapshot_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `match_run_id` BIGINT UNSIGNED NULL,
  `patient_match_id` BIGINT UNSIGNED NULL,
  `snapshot_scope` ENUM('match_run','patient_match','criterion_evaluation','patient_record','trial_version') NOT NULL,
  `snapshot_payload` JSON NOT NULL,
  `snapshot_hash` CHAR(64) NOT NULL,
  `created_by_user_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`data_snapshot_id`),
  KEY `idx_data_snapshots_match_run` (`match_run_id`),
  KEY `idx_data_snapshots_patient_match` (`patient_match_id`),
  KEY `idx_data_snapshots_user` (`created_by_user_id`),
  CONSTRAINT `fk_data_snapshots_match_run` FOREIGN KEY (`match_run_id`)
    REFERENCES `match_runs` (`match_run_id`),
  CONSTRAINT `fk_data_snapshots_patient_match` FOREIGN KEY (`patient_match_id`)
    REFERENCES `patient_matches` (`patient_match_id`),
  CONSTRAINT `fk_data_snapshots_user` FOREIGN KEY (`created_by_user_id`)
    REFERENCES `users` (`user_id`)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `access_logs` (
  `access_log_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NULL,
  `patient_id` BIGINT UNSIGNED NULL,
  `trial_id` BIGINT UNSIGNED NULL,
  `access_type` ENUM('view','search','export','download','api_read','api_write','login','logout','other') NOT NULL,
  `access_reason` VARCHAR(500) NULL,
  `request_id` VARCHAR(120) NULL,
  `ip_address` VARCHAR(64) NULL,
  `user_agent` VARCHAR(500) NULL,
  `occurred_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`access_log_id`),
  KEY `idx_access_logs_user_time` (`user_id`, `occurred_at`),
  KEY `idx_access_logs_patient` (`patient_id`),
  KEY `idx_access_logs_trial` (`trial_id`),
  CONSTRAINT `fk_access_logs_user` FOREIGN KEY (`user_id`)
    REFERENCES `users` (`user_id`),
  CONSTRAINT `fk_access_logs_patient` FOREIGN KEY (`patient_id`)
    REFERENCES `patients` (`patient_id`),
  CONSTRAINT `fk_access_logs_trial` FOREIGN KEY (`trial_id`)
    REFERENCES `trials` (`trial_id`)
) ENGINE=InnoDB;

SET FOREIGN_KEY_CHECKS = 1;

-- ---------------------------------------------------------------------------
-- APPEND-ONLY TRIGGERS FOR REGULATORY AUDIT DATA
-- ---------------------------------------------------------------------------

DROP TRIGGER IF EXISTS `trg_audit_events_no_update`;
DROP TRIGGER IF EXISTS `trg_audit_events_no_delete`;
DROP TRIGGER IF EXISTS `trg_electronic_signatures_no_update`;
DROP TRIGGER IF EXISTS `trg_electronic_signatures_no_delete`;
DROP TRIGGER IF EXISTS `trg_data_snapshots_no_update`;
DROP TRIGGER IF EXISTS `trg_data_snapshots_no_delete`;

DELIMITER $$

CREATE TRIGGER `trg_audit_events_no_update`
BEFORE UPDATE ON `audit_events`
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'audit_events is append-only';
END$$

CREATE TRIGGER `trg_audit_events_no_delete`
BEFORE DELETE ON `audit_events`
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'audit_events is append-only';
END$$

CREATE TRIGGER `trg_electronic_signatures_no_update`
BEFORE UPDATE ON `electronic_signatures`
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'electronic_signatures is append-only';
END$$

CREATE TRIGGER `trg_electronic_signatures_no_delete`
BEFORE DELETE ON `electronic_signatures`
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'electronic_signatures is append-only';
END$$

CREATE TRIGGER `trg_data_snapshots_no_update`
BEFORE UPDATE ON `data_snapshots`
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'data_snapshots is append-only';
END$$

CREATE TRIGGER `trg_data_snapshots_no_delete`
BEFORE DELETE ON `data_snapshots`
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'data_snapshots is append-only';
END$$

DELIMITER ;

-- ---------------------------------------------------------------------------
-- STORED PROCEDURES
-- ---------------------------------------------------------------------------

DROP PROCEDURE IF EXISTS `sp_log_audit_event`;

DELIMITER $$

CREATE PROCEDURE `sp_log_audit_event`(
  IN p_actor_user_id BIGINT UNSIGNED,
  IN p_action VARCHAR(100),
  IN p_entity_type VARCHAR(80),
  IN p_entity_id BIGINT UNSIGNED,
  IN p_summary VARCHAR(700),
  IN p_old_values JSON,
  IN p_new_values JSON,
  IN p_metadata JSON,
  IN p_request_id VARCHAR(120),
  IN p_ip_address VARCHAR(64),
  IN p_user_agent VARCHAR(500)
)
BEGIN
  DECLARE v_previous_hash CHAR(64);
  DECLARE v_event_hash CHAR(64);
  DECLARE v_occurred_at DATETIME;

  SET v_occurred_at = UTC_TIMESTAMP();

  SELECT (
    SELECT `event_hash`
    FROM `audit_events`
    ORDER BY `audit_event_id` DESC
    LIMIT 1
  )
  INTO v_previous_hash;

  SET v_event_hash = SHA2(
    CONCAT_WS(
      '|',
      COALESCE(CAST(p_actor_user_id AS CHAR), ''),
      p_action,
      p_entity_type,
      COALESCE(CAST(p_entity_id AS CHAR), ''),
      p_summary,
      COALESCE(JSON_EXTRACT(p_old_values, '$'), JSON_OBJECT()),
      COALESCE(JSON_EXTRACT(p_new_values, '$'), JSON_OBJECT()),
      COALESCE(JSON_EXTRACT(p_metadata, '$'), JSON_OBJECT()),
      COALESCE(v_previous_hash, ''),
      CAST(v_occurred_at AS CHAR)
    ),
    256
  );

  INSERT INTO `audit_events` (
    `actor_user_id`,
    `action`,
    `entity_type`,
    `entity_id`,
    `summary`,
    `old_values`,
    `new_values`,
    `metadata`,
    `request_id`,
    `ip_address`,
    `user_agent`,
    `previous_event_hash`,
    `event_hash`,
    `occurred_at`
  )
  VALUES (
    p_actor_user_id,
    p_action,
    p_entity_type,
    p_entity_id,
    p_summary,
    p_old_values,
    p_new_values,
    p_metadata,
    p_request_id,
    p_ip_address,
    p_user_agent,
    v_previous_hash,
    v_event_hash,
    v_occurred_at
  );
END$$

DELIMITER ;

-- ---------------------------------------------------------------------------
-- USEFUL VIEWS
-- ---------------------------------------------------------------------------

CREATE OR REPLACE VIEW `v_patient_match_dashboard` AS
SELECT
  pm.`patient_match_id`,
  mr.`match_run_id`,
  t.`trial_id`,
  t.`registry_id`,
  t.`trial_title`,
  p.`patient_id`,
  p.`patient_public_id`,
  p.`sex_at_birth`,
  p.`date_of_birth`,
  TIMESTAMPDIFF(YEAR, p.`date_of_birth`, CURDATE()) AS `patient_age_years`,
  pm.`overall_status`,
  pm.`match_score`,
  pm.`inclusion_pass_count`,
  pm.`inclusion_total_count`,
  pm.`exclusion_hit_count`,
  pm.`missing_data_count`,
  pm.`plain_language_summary`,
  pm.`created_at`
FROM `patient_matches` pm
JOIN `match_runs` mr ON mr.`match_run_id` = pm.`match_run_id`
JOIN `trial_versions` tv ON tv.`trial_version_id` = mr.`trial_version_id`
JOIN `trials` t ON t.`trial_id` = tv.`trial_id`
JOIN `patients` p ON p.`patient_id` = pm.`patient_id`;

CREATE OR REPLACE VIEW `v_criterion_evidence` AS
SELECT
  ce.`criterion_evaluation_id`,
  pm.`patient_match_id`,
  p.`patient_public_id`,
  ec.`polarity`,
  ec.`criterion_type`,
  ec.`raw_text` AS `criterion_text`,
  cr.`rule_type`,
  cr.`operator_symbol`,
  cr.`value_number`,
  cr.`value_number_high`,
  cr.`value_text`,
  cr.`unit`,
  cr.`lookback_days`,
  ce.`evaluation_result`,
  ce.`confidence_score`,
  ce.`evidence_summary`,
  el.`source_table`,
  el.`source_record_id`,
  el.`evidence_role`,
  el.`evidence_text`
FROM `criterion_evaluations` ce
JOIN `criterion_rules` cr ON cr.`criterion_rule_id` = ce.`criterion_rule_id`
JOIN `eligibility_criteria` ec ON ec.`eligibility_criterion_id` = cr.`eligibility_criterion_id`
JOIN `patient_matches` pm ON pm.`patient_match_id` = ce.`patient_match_id`
JOIN `patients` p ON p.`patient_id` = pm.`patient_id`
LEFT JOIN `evidence_links` el ON el.`criterion_evaluation_id` = ce.`criterion_evaluation_id`;

CREATE OR REPLACE VIEW `v_table_dependency_map` AS
SELECT 'organizations' AS `table_name`, NULL AS `depends_on`, 'Root organization table' AS `purpose`
UNION ALL SELECT 'sites', 'organizations', 'Clinical/research sites'
UNION ALL SELECT 'users', 'organizations, sites', 'System users'
UNION ALL SELECT 'roles', NULL, 'Role definitions'
UNION ALL SELECT 'user_roles', 'users, roles, sites', 'RBAC assignments'
UNION ALL SELECT 'data_sources', 'organizations', 'EHR/FHIR/CSV/API sources'
UNION ALL SELECT 'code_systems', NULL, 'SNOMED/LOINC/RxNorm/ICD/local systems'
UNION ALL SELECT 'concepts', 'code_systems', 'Normalized clinical concepts'
UNION ALL SELECT 'concept_mappings', 'concepts', 'Terminology crosswalks'
UNION ALL SELECT 'unit_mappings', 'concepts', 'Clinical unit conversions'
UNION ALL SELECT 'patients', 'organizations, sites', 'Patient master records'
UNION ALL SELECT 'patient_identifiers', 'patients, data_sources', 'Source identifiers'
UNION ALL SELECT 'encounters', 'patients, sites, data_sources', 'Visits/admissions'
UNION ALL SELECT 'conditions', 'patients, encounters, concepts, data_sources', 'Diagnoses'
UNION ALL SELECT 'observations', 'patients, encounters, concepts, data_sources', 'Labs/vitals'
UNION ALL SELECT 'medications', 'patients, encounters, concepts, data_sources', 'Medications'
UNION ALL SELECT 'procedures', 'patients, encounters, concepts, data_sources', 'Procedures'
UNION ALL SELECT 'allergies', 'patients, concepts, data_sources', 'Allergy facts'
UNION ALL SELECT 'clinical_documents', 'patients, encounters, data_sources', 'Clinical notes'
UNION ALL SELECT 'document_mentions', 'clinical_documents, concepts', 'NLP note mentions'
UNION ALL SELECT 'trials', 'organizations', 'Clinical trial master records'
UNION ALL SELECT 'trial_versions', 'trials, users', 'Versioned protocols'
UNION ALL SELECT 'trial_sites', 'trials, sites', 'Trial-site mapping'
UNION ALL SELECT 'trial_documents', 'trial_versions, users', 'Protocol/registry text'
UNION ALL SELECT 'trial_document_sections', 'trial_documents', 'Split criteria sections'
UNION ALL SELECT 'eligibility_criteria', 'trial_versions, trial_document_sections, users', 'Raw/reviewed criteria'
UNION ALL SELECT 'criterion_rules', 'eligibility_criteria, concepts', 'Executable rule representation'
UNION ALL SELECT 'criterion_concepts', 'eligibility_criteria, concepts', 'Extracted criteria concepts'
UNION ALL SELECT 'model_versions', NULL, 'NLP/matching model metadata'
UNION ALL SELECT 'parser_runs', 'trial_versions, trial_documents, model_versions, users', 'Criteria parser jobs'
UNION ALL SELECT 'parser_outputs', 'parser_runs, eligibility_criteria, criterion_rules', 'Raw parser outputs'
UNION ALL SELECT 'screening_cohorts', 'trial_versions, sites, users', 'Patients selected for screening'
UNION ALL SELECT 'cohort_patients', 'screening_cohorts, patients, users', 'Cohort membership'
UNION ALL SELECT 'match_runs', 'screening_cohorts, trial_versions, model_versions, users', 'Matching jobs'
UNION ALL SELECT 'patient_matches', 'match_runs, patients', 'Overall patient match results'
UNION ALL SELECT 'criterion_evaluations', 'patient_matches, criterion_rules', 'Per-rule pass/fail/unknown'
UNION ALL SELECT 'evidence_links', 'criterion_evaluations', 'Evidence facts behind evaluations'
UNION ALL SELECT 'missing_data_items', 'patient_matches, criterion_rules, users', 'Manual follow-up data needs'
UNION ALL SELECT 'screening_flags', 'patient_matches, criterion_evaluations, users', 'Exclusion/missing/data quality flags'
UNION ALL SELECT 'review_tasks', 'patient_matches, users', 'Reviewer workflow'
UNION ALL SELECT 'reviewer_decisions', 'patient_matches, criterion_evaluations, users', 'Human decisions'
UNION ALL SELECT 'patient_consents', 'patients, trials, users', 'Recruitment and screening consent'
UNION ALL SELECT 'audit_events', 'users', 'Append-only regulatory audit trail'
UNION ALL SELECT 'electronic_signatures', 'audit_events, users', 'Part 11-style signatures'
UNION ALL SELECT 'data_snapshots', 'match_runs, patient_matches, users', 'Immutable data snapshots'
UNION ALL SELECT 'access_logs', 'users, patients, trials', 'PHI/trial access tracking';

-- ---------------------------------------------------------------------------
-- DEMO SEED DATA
-- ---------------------------------------------------------------------------

INSERT INTO `organizations` (`organization_id`, `organization_name`, `organization_type`, `country_code`, `is_active`)
VALUES (1, 'Demo Research Hospital', 'hospital', 'US', 1)
ON DUPLICATE KEY UPDATE
  `organization_name` = VALUES(`organization_name`),
  `organization_type` = VALUES(`organization_type`),
  `country_code` = VALUES(`country_code`),
  `is_active` = VALUES(`is_active`);

INSERT INTO `sites` (`site_id`, `organization_id`, `site_code`, `site_name`, `timezone`, `is_active`)
VALUES (1, 1, 'SITE-001', 'Demo Research Hospital Main Site', 'UTC', 1)
ON DUPLICATE KEY UPDATE
  `site_name` = VALUES(`site_name`),
  `timezone` = VALUES(`timezone`),
  `is_active` = VALUES(`is_active`);

INSERT INTO `roles` (`role_id`, `role_code`, `role_name`, `description`)
VALUES
  (1, 'admin', 'Administrator', 'Full system administration'),
  (2, 'clinical_reviewer', 'Clinical Reviewer', 'Reviews criteria and patient matches'),
  (3, 'auditor', 'Auditor', 'Read-only audit and compliance review')
ON DUPLICATE KEY UPDATE
  `role_name` = VALUES(`role_name`),
  `description` = VALUES(`description`);

INSERT INTO `users` (`user_id`, `organization_id`, `site_id`, `email`, `display_name`, `status`)
VALUES
  (1, 1, 1, 'admin@example.local', 'Demo Admin', 'active'),
  (2, 1, 1, 'reviewer@example.local', 'Demo Clinical Reviewer', 'active'),
  (3, 1, 1, 'auditor@example.local', 'Demo Auditor', 'active')
ON DUPLICATE KEY UPDATE
  `display_name` = VALUES(`display_name`),
  `status` = VALUES(`status`);

INSERT INTO `user_roles` (`user_role_id`, `user_id`, `role_id`, `site_id`, `granted_by_user_id`)
VALUES
  (1, 1, 1, 1, 1),
  (2, 2, 2, 1, 1),
  (3, 3, 3, 1, 1)
ON DUPLICATE KEY UPDATE
  `revoked_at` = NULL,
  `granted_by_user_id` = VALUES(`granted_by_user_id`);

INSERT INTO `data_sources` (`data_source_id`, `organization_id`, `source_code`, `source_name`, `source_type`, `connection_metadata`)
VALUES
  (1, 1, 'DEMO_EHR', 'Demo EHR CSV Import', 'csv', JSON_OBJECT('description', 'Local fictional CSV dataset')),
  (2, 1, 'CTGOV', 'ClinicalTrials.gov API', 'clinicaltrials_api', JSON_OBJECT('base_url', 'https://clinicaltrials.gov/data-api'))
ON DUPLICATE KEY UPDATE
  `source_name` = VALUES(`source_name`),
  `source_type` = VALUES(`source_type`),
  `connection_metadata` = VALUES(`connection_metadata`);

INSERT INTO `code_systems` (`code_system_id`, `system_code`, `system_name`, `version_label`, `uri`)
VALUES
  (1, 'SNOMED_CT', 'SNOMED CT', 'demo', 'http://snomed.info/sct'),
  (2, 'LOINC', 'Logical Observation Identifiers Names and Codes', 'demo', 'http://loinc.org'),
  (3, 'RXNORM', 'RxNorm', 'demo', 'http://www.nlm.nih.gov/research/umls/rxnorm'),
  (4, 'ICD10_CM', 'ICD-10-CM', 'demo', 'https://www.cms.gov/medicare/coding-billing/icd-10-codes'),
  (5, 'LOCAL', 'Local Demonstration Codes', 'demo', 'urn:local:demo')
ON DUPLICATE KEY UPDATE
  `system_name` = VALUES(`system_name`),
  `version_label` = VALUES(`version_label`),
  `uri` = VALUES(`uri`);

INSERT INTO `concepts` (`concept_id`, `code_system_id`, `concept_code`, `preferred_label`, `concept_type`, `synonyms`)
VALUES
  (1, 1, '44054006', 'Type 2 diabetes mellitus', 'diagnosis', JSON_ARRAY('T2DM', 'type II diabetes')),
  (2, 2, '4548-4', 'Hemoglobin A1c/Hemoglobin.total in Blood', 'lab', JSON_ARRAY('HbA1c', 'A1c')),
  (3, 2, '751-8', 'Neutrophils absolute count in Blood', 'lab', JSON_ARRAY('ANC', 'absolute neutrophil count')),
  (4, 5, 'MED-PEMBROLIZUMAB', 'Pembrolizumab', 'medication', JSON_ARRAY('Keytruda')),
  (5, 1, '22298006', 'Myocardial infarction', 'diagnosis', JSON_ARRAY('MI', 'heart attack')),
  (6, 5, 'PROC-RADIATION', 'Radiation therapy', 'procedure', JSON_ARRAY('radiotherapy')),
  (7, 4, 'C34.90', 'Malignant neoplasm of unspecified part of unspecified bronchus or lung', 'diagnosis', JSON_ARRAY('lung cancer'))
ON DUPLICATE KEY UPDATE
  `preferred_label` = VALUES(`preferred_label`),
  `concept_type` = VALUES(`concept_type`),
  `synonyms` = VALUES(`synonyms`);

INSERT INTO `unit_mappings` (`unit_mapping_id`, `concept_id`, `from_unit`, `to_unit`, `multiplier`, `offset_value`)
VALUES
  (1, 2, '%', '%', 1.00000000, 0.00000000),
  (2, 3, 'cells/uL', 'cells/uL', 1.00000000, 0.00000000),
  (3, 3, 'cells/mm3', 'cells/uL', 1.00000000, 0.00000000)
ON DUPLICATE KEY UPDATE
  `multiplier` = VALUES(`multiplier`),
  `offset_value` = VALUES(`offset_value`);

INSERT INTO `patients` (`patient_id`, `organization_id`, `site_id`, `patient_public_id`, `first_name`, `last_name`, `date_of_birth`, `sex_at_birth`, `race`, `ethnicity`)
VALUES
  (1, 1, 1, 'PT-1001', 'Avery', 'Stone', '1968-02-14', 'female', 'Not specified', 'Not specified'),
  (2, 1, 1, 'PT-1002', 'Jordan', 'Reed', '1984-07-20', 'male', 'Not specified', 'Not specified'),
  (3, 1, 1, 'PT-1003', 'Taylor', 'Kim', '2009-11-03', 'female', 'Not specified', 'Not specified')
ON DUPLICATE KEY UPDATE
  `first_name` = VALUES(`first_name`),
  `last_name` = VALUES(`last_name`),
  `date_of_birth` = VALUES(`date_of_birth`),
  `sex_at_birth` = VALUES(`sex_at_birth`);

INSERT INTO `patient_identifiers` (`patient_identifier_id`, `patient_id`, `data_source_id`, `identifier_type`, `identifier_value`, `is_primary`)
VALUES
  (1, 1, 1, 'MRN', 'MRN-1001', 1),
  (2, 2, 1, 'MRN', 'MRN-1002', 1),
  (3, 3, 1, 'MRN', 'MRN-1003', 1)
ON DUPLICATE KEY UPDATE
  `is_primary` = VALUES(`is_primary`);

INSERT INTO `encounters` (`encounter_id`, `patient_id`, `site_id`, `data_source_id`, `encounter_type`, `encounter_start`, `encounter_end`, `external_encounter_id`)
VALUES
  (1, 1, 1, 1, 'office_visit', '2026-05-15 09:00:00', '2026-05-15 09:45:00', 'ENC-1001-1'),
  (2, 2, 1, 1, 'office_visit', '2026-05-10 11:00:00', '2026-05-10 11:50:00', 'ENC-1002-1'),
  (3, 3, 1, 1, 'office_visit', '2026-05-12 14:00:00', '2026-05-12 14:40:00', 'ENC-1003-1')
ON DUPLICATE KEY UPDATE
  `encounter_start` = VALUES(`encounter_start`),
  `encounter_end` = VALUES(`encounter_end`);

INSERT INTO `conditions` (`condition_id`, `patient_id`, `encounter_id`, `concept_id`, `diagnosis_code_raw`, `diagnosis_text_raw`, `clinical_status`, `verification_status`, `onset_date`, `data_source_id`)
VALUES
  (1, 1, 1, 1, 'E11.9', 'Type 2 diabetes mellitus', 'active', 'confirmed', '2014-05-01', 1),
  (2, 2, 2, 1, 'E11.9', 'Type 2 diabetes mellitus', 'active', 'confirmed', '2018-08-01', 1),
  (3, 2, 2, 5, 'I21.9', 'Myocardial infarction', 'historical', 'confirmed', '2026-03-10', 1)
ON DUPLICATE KEY UPDATE
  `clinical_status` = VALUES(`clinical_status`),
  `verification_status` = VALUES(`verification_status`),
  `onset_date` = VALUES(`onset_date`);

INSERT INTO `observations` (`observation_id`, `patient_id`, `encounter_id`, `concept_id`, `observation_type`, `value_number`, `value_text`, `unit`, `reference_range_low`, `reference_range_high`, `abnormal_flag`, `effective_at`, `data_source_id`)
VALUES
  (1, 1, 1, 2, 'lab', 8.200000, NULL, '%', 4.000000, 5.600000, 'high', '2026-05-15 08:30:00', 1),
  (2, 1, 1, 3, 'lab', 2200.000000, NULL, 'cells/uL', 1500.000000, 8000.000000, 'normal', '2026-05-15 08:35:00', 1),
  (3, 2, 2, 2, 'lab', 7.800000, NULL, '%', 4.000000, 5.600000, 'high', '2026-05-10 10:30:00', 1),
  (4, 2, 2, 3, 'lab', 3100.000000, NULL, 'cells/uL', 1500.000000, 8000.000000, 'normal', '2026-05-10 10:35:00', 1)
ON DUPLICATE KEY UPDATE
  `value_number` = VALUES(`value_number`),
  `unit` = VALUES(`unit`),
  `abnormal_flag` = VALUES(`abnormal_flag`),
  `effective_at` = VALUES(`effective_at`);

INSERT INTO `medications` (`medication_id`, `patient_id`, `encounter_id`, `concept_id`, `medication_text_raw`, `status`, `route`, `dose`, `frequency`, `start_date`, `end_date`, `data_source_id`)
VALUES
  (1, 2, 2, 4, 'Pembrolizumab', 'active', 'IV', '200 mg', 'Every 3 weeks', '2026-04-01', NULL, 1)
ON DUPLICATE KEY UPDATE
  `status` = VALUES(`status`),
  `start_date` = VALUES(`start_date`),
  `end_date` = VALUES(`end_date`);

INSERT INTO `trials` (`trial_id`, `owning_organization_id`, `registry_source`, `registry_id`, `trial_title`, `phase`, `therapeutic_area`, `trial_status`)
VALUES
  (1, 1, 'manual', 'NCT-DEMO-001', 'Demo Metabolic Biomarker Trial', 'phase_2', 'Endocrinology', 'recruiting')
ON DUPLICATE KEY UPDATE
  `trial_title` = VALUES(`trial_title`),
  `phase` = VALUES(`phase`),
  `therapeutic_area` = VALUES(`therapeutic_area`),
  `trial_status` = VALUES(`trial_status`);

INSERT INTO `trial_versions` (`trial_version_id`, `trial_id`, `version_label`, `protocol_number`, `protocol_date`, `version_status`, `source_hash`, `created_by_user_id`)
VALUES
  (1, 1, 'v1.0', 'DEMO-MET-001', '2026-05-01', 'approved', SHA2('DEMO-MET-001-v1.0', 256), 1)
ON DUPLICATE KEY UPDATE
  `protocol_number` = VALUES(`protocol_number`),
  `protocol_date` = VALUES(`protocol_date`),
  `version_status` = VALUES(`version_status`),
  `source_hash` = VALUES(`source_hash`);

INSERT INTO `trial_sites` (`trial_site_id`, `trial_id`, `site_id`, `site_trial_status`)
VALUES (1, 1, 1, 'open')
ON DUPLICATE KEY UPDATE
  `site_trial_status` = VALUES(`site_trial_status`);

INSERT INTO `trial_documents` (`trial_document_id`, `trial_version_id`, `document_type`, `document_title`, `document_text`, `source_uri`, `content_hash`, `uploaded_by_user_id`)
VALUES (
  1,
  1,
  'protocol',
  'Demo Metabolic Biomarker Trial Protocol',
  'Inclusion Criteria: Age 18 years or older. Diagnosis of type 2 diabetes mellitus. Hemoglobin A1c greater than or equal to 7.0 percent within 90 days. Exclusion Criteria: Myocardial infarction within 180 days. Current pembrolizumab therapy.',
  NULL,
  SHA2('demo protocol text', 256),
  1
)
ON DUPLICATE KEY UPDATE
  `document_text` = VALUES(`document_text`),
  `content_hash` = VALUES(`content_hash`);

INSERT INTO `trial_document_sections` (`trial_document_section_id`, `trial_document_id`, `section_type`, `section_heading`, `section_text`, `section_order`)
VALUES
  (1, 1, 'inclusion', 'Inclusion Criteria', 'Age 18 years or older. Diagnosis of type 2 diabetes mellitus. Hemoglobin A1c greater than or equal to 7.0 percent within 90 days.', 1),
  (2, 1, 'exclusion', 'Exclusion Criteria', 'Myocardial infarction within 180 days. Current pembrolizumab therapy.', 2)
ON DUPLICATE KEY UPDATE
  `section_text` = VALUES(`section_text`);

INSERT INTO `eligibility_criteria` (`eligibility_criterion_id`, `trial_version_id`, `trial_document_section_id`, `criterion_order`, `polarity`, `criterion_type`, `raw_text`, `normalized_text`, `review_status`, `reviewed_by_user_id`, `reviewed_at`)
VALUES
  (1, 1, 1, 1, 'inclusion', 'demographic', 'Age 18 years or older.', 'Patient age must be at least 18 years.', 'approved', 2, '2026-05-02 10:00:00'),
  (2, 1, 1, 2, 'inclusion', 'condition', 'Diagnosis of type 2 diabetes mellitus.', 'Patient must have confirmed type 2 diabetes mellitus.', 'approved', 2, '2026-05-02 10:05:00'),
  (3, 1, 1, 3, 'inclusion', 'lab', 'Hemoglobin A1c greater than or equal to 7.0 percent within 90 days.', 'Most recent HbA1c within 90 days must be >= 7.0%.', 'approved', 2, '2026-05-02 10:10:00'),
  (4, 1, 2, 1, 'exclusion', 'condition', 'Myocardial infarction within 180 days.', 'Exclude if myocardial infarction occurred within 180 days.', 'approved', 2, '2026-05-02 10:15:00'),
  (5, 1, 2, 2, 'exclusion', 'medication', 'Current pembrolizumab therapy.', 'Exclude if currently receiving pembrolizumab.', 'approved', 2, '2026-05-02 10:20:00')
ON DUPLICATE KEY UPDATE
  `raw_text` = VALUES(`raw_text`),
  `normalized_text` = VALUES(`normalized_text`),
  `review_status` = VALUES(`review_status`);

INSERT INTO `criterion_rules` (`criterion_rule_id`, `eligibility_criterion_id`, `concept_id`, `rule_type`, `operator_symbol`, `value_number`, `value_number_high`, `value_text`, `unit`, `lookback_days`, `logic_group`, `structured_rule`, `confidence_score`)
VALUES
  (1, 1, NULL, 'min_age', '>=', 18.000000, NULL, NULL, 'years', NULL, 'INCL-AGE', JSON_OBJECT('field', 'patient_age_years', 'operator', '>=', 'value', 18), 0.9900),
  (2, 2, 1, 'diagnosis_present', 'present', NULL, NULL, NULL, NULL, NULL, 'INCL-DX', JSON_OBJECT('source_table', 'conditions', 'concept_code', '44054006', 'required_status', 'active_or_historical'), 0.9700),
  (3, 3, 2, 'lab_threshold', '>=', 7.000000, NULL, NULL, '%', 90, 'INCL-LAB', JSON_OBJECT('source_table', 'observations', 'concept_code', '4548-4', 'operator', '>=', 'value', 7.0, 'lookback_days', 90), 0.9800),
  (4, 4, 5, 'diagnosis_absent', 'absent', NULL, NULL, NULL, NULL, 180, 'EXCL-MI', JSON_OBJECT('source_table', 'conditions', 'concept_code', '22298006', 'must_be_absent_within_days', 180), 0.9600),
  (5, 5, 4, 'medication_absent', 'absent', NULL, NULL, NULL, NULL, NULL, 'EXCL-MED', JSON_OBJECT('source_table', 'medications', 'concept_code', 'MED-PEMBROLIZUMAB', 'must_not_be_active', true), 0.9400)
ON DUPLICATE KEY UPDATE
  `structured_rule` = VALUES(`structured_rule`),
  `confidence_score` = VALUES(`confidence_score`);

INSERT INTO `criterion_concepts` (`criterion_concept_id`, `eligibility_criterion_id`, `concept_id`, `mention_text`, `extraction_method`, `confidence_score`)
VALUES
  (1, 2, 1, 'type 2 diabetes mellitus', 'nlp', 0.9700),
  (2, 3, 2, 'Hemoglobin A1c', 'nlp', 0.9800),
  (3, 4, 5, 'Myocardial infarction', 'nlp', 0.9600),
  (4, 5, 4, 'pembrolizumab', 'nlp', 0.9400)
ON DUPLICATE KEY UPDATE
  `confidence_score` = VALUES(`confidence_score`);

INSERT INTO `model_versions` (`model_version_id`, `provider`, `model_name`, `model_version_label`, `task_type`, `prompt_version`, `configuration`, `is_active`)
VALUES
  (1, 'anthropic', 'claude', 'demo-parser-v1', 'criteria_parser', 'criteria-prompt-v1', JSON_OBJECT('temperature', 0, 'notes', 'Demo metadata only'), 1),
  (2, 'local', 'rules-engine', 'rules-v1', 'patient_matcher', NULL, JSON_OBJECT('deterministic', true), 1)
ON DUPLICATE KEY UPDATE
  `prompt_version` = VALUES(`prompt_version`),
  `configuration` = VALUES(`configuration`),
  `is_active` = VALUES(`is_active`);

INSERT INTO `parser_runs` (`parser_run_id`, `trial_version_id`, `trial_document_id`, `model_version_id`, `started_by_user_id`, `run_status`, `started_at`, `completed_at`, `input_hash`)
VALUES
  (1, 1, 1, 1, 1, 'completed', '2026-05-02 09:55:00', '2026-05-02 09:58:00', SHA2('demo parser input', 256))
ON DUPLICATE KEY UPDATE
  `run_status` = VALUES(`run_status`),
  `completed_at` = VALUES(`completed_at`);

INSERT INTO `parser_outputs` (`parser_output_id`, `parser_run_id`, `eligibility_criterion_id`, `criterion_rule_id`, `raw_output`, `normalized_output`, `confidence_score`)
VALUES
  (1, 1, 1, 1, JSON_OBJECT('criterion', 'Age 18 years or older'), JSON_OBJECT('rule_type', 'min_age', 'operator', '>=', 'value', 18), 0.9900),
  (2, 1, 2, 2, JSON_OBJECT('criterion', 'Diagnosis of type 2 diabetes mellitus'), JSON_OBJECT('rule_type', 'diagnosis_present', 'concept_id', 1), 0.9700),
  (3, 1, 3, 3, JSON_OBJECT('criterion', 'HbA1c >= 7.0 within 90 days'), JSON_OBJECT('rule_type', 'lab_threshold', 'concept_id', 2, 'operator', '>=', 'value', 7.0, 'lookback_days', 90), 0.9800)
ON DUPLICATE KEY UPDATE
  `raw_output` = VALUES(`raw_output`),
  `normalized_output` = VALUES(`normalized_output`),
  `confidence_score` = VALUES(`confidence_score`);

INSERT INTO `screening_cohorts` (`screening_cohort_id`, `trial_version_id`, `site_id`, `cohort_name`, `cohort_status`, `created_by_user_id`)
VALUES (1, 1, 1, 'Demo May 2026 Screening Cohort', 'screened', 2)
ON DUPLICATE KEY UPDATE
  `cohort_status` = VALUES(`cohort_status`);

INSERT INTO `cohort_patients` (`cohort_patient_id`, `screening_cohort_id`, `patient_id`, `added_by_user_id`)
VALUES
  (1, 1, 1, 2),
  (2, 1, 2, 2),
  (3, 1, 3, 2)
ON DUPLICATE KEY UPDATE
  `added_by_user_id` = VALUES(`added_by_user_id`);

INSERT INTO `match_runs` (`match_run_id`, `screening_cohort_id`, `trial_version_id`, `model_version_id`, `started_by_user_id`, `run_status`, `started_at`, `completed_at`, `matching_algorithm_version`, `configuration`)
VALUES (1, 1, 1, 2, 2, 'completed', '2026-05-16 09:00:00', '2026-05-16 09:03:00', 'rules-v1', JSON_OBJECT('explainability', true, 'audit_snapshot', true))
ON DUPLICATE KEY UPDATE
  `run_status` = VALUES(`run_status`),
  `completed_at` = VALUES(`completed_at`);

INSERT INTO `patient_matches` (`patient_match_id`, `match_run_id`, `patient_id`, `overall_status`, `match_score`, `inclusion_pass_count`, `inclusion_total_count`, `exclusion_hit_count`, `missing_data_count`, `plain_language_summary`)
VALUES
  (1, 1, 1, 'eligible', 92.00, 3, 3, 0, 0, 'Meets age, diabetes diagnosis, and HbA1c criteria. No exclusion evidence found.'),
  (2, 1, 2, 'excluded', 41.00, 3, 3, 2, 0, 'Meets inclusion criteria but has recent myocardial infarction and active pembrolizumab therapy.'),
  (3, 1, 3, 'needs_review', 38.00, 0, 3, 0, 2, 'Patient is under age threshold and lacks required diabetes/HbA1c evidence.')
ON DUPLICATE KEY UPDATE
  `overall_status` = VALUES(`overall_status`),
  `match_score` = VALUES(`match_score`),
  `plain_language_summary` = VALUES(`plain_language_summary`);

INSERT INTO `criterion_evaluations` (`criterion_evaluation_id`, `patient_match_id`, `criterion_rule_id`, `evaluation_result`, `confidence_score`, `evidence_summary`, `computed_value_number`, `computed_value_text`, `computed_unit`)
VALUES
  (1, 1, 1, 'passed', 1.0000, 'Patient age is 58 years.', 58.000000, NULL, 'years'),
  (2, 1, 2, 'passed', 0.9700, 'Confirmed type 2 diabetes diagnosis found.', NULL, 'Type 2 diabetes mellitus', NULL),
  (3, 1, 3, 'passed', 0.9800, 'HbA1c is 8.2% within 90 days.', 8.200000, NULL, '%'),
  (4, 1, 4, 'passed', 0.9600, 'No myocardial infarction found within 180 days.', NULL, NULL, NULL),
  (5, 1, 5, 'passed', 0.9400, 'No active pembrolizumab therapy found.', NULL, NULL, NULL),
  (6, 2, 1, 'passed', 1.0000, 'Patient age is 41 years.', 41.000000, NULL, 'years'),
  (7, 2, 2, 'passed', 0.9700, 'Confirmed type 2 diabetes diagnosis found.', NULL, 'Type 2 diabetes mellitus', NULL),
  (8, 2, 3, 'passed', 0.9800, 'HbA1c is 7.8% within 90 days.', 7.800000, NULL, '%'),
  (9, 2, 4, 'failed', 0.9600, 'Myocardial infarction found within 180 days.', NULL, 'Myocardial infarction on 2026-03-10', NULL),
  (10, 2, 5, 'failed', 0.9400, 'Active pembrolizumab therapy found.', NULL, 'Pembrolizumab active', NULL),
  (11, 3, 1, 'failed', 1.0000, 'Patient age is 16 years.', 16.000000, NULL, 'years'),
  (12, 3, 2, 'unknown', 0.5000, 'No diabetes diagnosis evidence found in available records.', NULL, NULL, NULL),
  (13, 3, 3, 'unknown', 0.5000, 'No HbA1c result found within required lookback window.', NULL, NULL, '%')
ON DUPLICATE KEY UPDATE
  `evaluation_result` = VALUES(`evaluation_result`),
  `evidence_summary` = VALUES(`evidence_summary`),
  `computed_value_number` = VALUES(`computed_value_number`),
  `computed_value_text` = VALUES(`computed_value_text`);

INSERT INTO `evidence_links` (`evidence_link_id`, `criterion_evaluation_id`, `source_table`, `source_record_id`, `evidence_role`, `evidence_text`)
VALUES
  (1, 1, 'patients', 1, 'supports', 'Date of birth 1968-02-14 supports age >= 18.'),
  (2, 2, 'conditions', 1, 'supports', 'Confirmed active type 2 diabetes diagnosis.'),
  (3, 3, 'observations', 1, 'supports', 'HbA1c 8.2% on 2026-05-15.'),
  (4, 6, 'patients', 2, 'supports', 'Date of birth 1984-07-20 supports age >= 18.'),
  (5, 7, 'conditions', 2, 'supports', 'Confirmed active type 2 diabetes diagnosis.'),
  (6, 8, 'observations', 3, 'supports', 'HbA1c 7.8% on 2026-05-10.'),
  (7, 9, 'conditions', 3, 'contradicts', 'Myocardial infarction onset 2026-03-10 is within 180 days.'),
  (8, 10, 'medications', 1, 'contradicts', 'Pembrolizumab is active from 2026-04-01.'),
  (9, 11, 'patients', 3, 'contradicts', 'Date of birth 2009-11-03 indicates age below 18.')
ON DUPLICATE KEY UPDATE
  `evidence_role` = VALUES(`evidence_role`),
  `evidence_text` = VALUES(`evidence_text`);

INSERT INTO `missing_data_items` (`missing_data_item_id`, `patient_match_id`, `criterion_rule_id`, `missing_data_type`, `description`, `status`)
VALUES
  (1, 3, 2, 'diagnosis', 'Need confirmation of type 2 diabetes diagnosis.', 'open'),
  (2, 3, 3, 'lab', 'Need HbA1c result within 90 days.', 'open')
ON DUPLICATE KEY UPDATE
  `description` = VALUES(`description`),
  `status` = VALUES(`status`);

INSERT INTO `screening_flags` (`screening_flag_id`, `patient_match_id`, `criterion_evaluation_id`, `flag_category`, `severity`, `flag_text`, `status`)
VALUES
  (1, 2, 9, 'exclusion_conflict', 'critical', 'Recent myocardial infarction triggers exclusion.', 'open'),
  (2, 2, 10, 'exclusion_conflict', 'critical', 'Active pembrolizumab therapy triggers exclusion.', 'open'),
  (3, 3, 12, 'missing_data', 'warning', 'Diabetes diagnosis evidence is missing.', 'open'),
  (4, 3, 13, 'missing_data', 'warning', 'HbA1c evidence is missing.', 'open')
ON DUPLICATE KEY UPDATE
  `severity` = VALUES(`severity`),
  `flag_text` = VALUES(`flag_text`),
  `status` = VALUES(`status`);

INSERT INTO `review_tasks` (`review_task_id`, `patient_match_id`, `assigned_to_user_id`, `assigned_by_user_id`, `task_status`, `priority`, `due_at`)
VALUES
  (1, 3, 2, 2, 'open', 'high', '2026-05-20 17:00:00')
ON DUPLICATE KEY UPDATE
  `task_status` = VALUES(`task_status`),
  `priority` = VALUES(`priority`);

INSERT INTO `patient_consents` (`patient_consent_id`, `patient_id`, `trial_id`, `consent_type`, `consent_status`, `effective_at`, `recorded_by_user_id`)
VALUES
  (1, 1, 1, 'trial_prescreening', 'granted', '2026-05-01 10:00:00', 2),
  (2, 2, 1, 'trial_prescreening', 'granted', '2026-05-01 10:05:00', 2),
  (3, 3, 1, 'trial_prescreening', 'unknown', '2026-05-01 10:10:00', 2)
ON DUPLICATE KEY UPDATE
  `consent_status` = VALUES(`consent_status`);

INSERT IGNORE INTO `data_snapshots` (`data_snapshot_id`, `match_run_id`, `patient_match_id`, `snapshot_scope`, `snapshot_payload`, `snapshot_hash`, `created_by_user_id`)
VALUES
  (1, 1, NULL, 'match_run', JSON_OBJECT('match_run_id', 1, 'trial_version_id', 1, 'patient_count', 3, 'algorithm', 'rules-v1'), SHA2(JSON_OBJECT('match_run_id', 1, 'trial_version_id', 1, 'patient_count', 3, 'algorithm', 'rules-v1'), 256), 2);

INSERT IGNORE INTO `audit_events` (`audit_event_id`, `actor_user_id`, `action`, `entity_type`, `entity_id`, `summary`, `old_values`, `new_values`, `metadata`, `request_id`, `previous_event_hash`, `event_hash`, `occurred_at`)
VALUES
  (
    1,
    2,
    'MATCH_RUN_COMPLETED',
    'match_runs',
    1,
    'Demo match run completed for trial version 1.',
    NULL,
    JSON_OBJECT('run_status', 'completed', 'patient_count', 3),
    JSON_OBJECT('algorithm', 'rules-v1', 'demo', true),
    'REQ-DEMO-001',
    NULL,
    '9ccfabb284bec3f79e1fd5b6184a6392233803300c24898413de4f6ce7e6493a',
    '2026-05-16 09:03:05'
  );

INSERT IGNORE INTO `electronic_signatures` (`electronic_signature_id`, `audit_event_id`, `user_id`, `signature_meaning`, `signature_reason`, `signature_hash`, `signed_at`)
VALUES
  (1, 1, 2, 'reviewed', 'Reviewer attested that demo screening output was reviewed.', SHA2('audit_event:1|user:2|reviewed', 256), '2026-05-16 09:10:00');

INSERT INTO `access_logs` (`access_log_id`, `user_id`, `patient_id`, `trial_id`, `access_type`, `access_reason`, `request_id`, `ip_address`, `user_agent`, `occurred_at`)
VALUES
  (1, 2, 1, 1, 'view', 'Demo screening review', 'REQ-DEMO-002', '127.0.0.1', 'MySQL Workbench', '2026-05-16 09:12:00'),
  (2, 2, 2, 1, 'view', 'Demo screening review', 'REQ-DEMO-003', '127.0.0.1', 'MySQL Workbench', '2026-05-16 09:13:00'),
  (3, 2, 3, 1, 'view', 'Demo screening review', 'REQ-DEMO-004', '127.0.0.1', 'MySQL Workbench', '2026-05-16 09:14:00')
ON DUPLICATE KEY UPDATE
  `access_reason` = VALUES(`access_reason`);

-- ---------------------------------------------------------------------------
-- QUICK CHECK QUERIES
-- Uncomment and run after script execution if desired.
-- ---------------------------------------------------------------------------

-- SELECT * FROM `v_table_dependency_map` ORDER BY `table_name`;
-- SELECT * FROM `v_patient_match_dashboard` ORDER BY `match_score` DESC;
-- SELECT * FROM `v_criterion_evidence` WHERE `patient_public_id` = 'PT-1002';
-- CALL `sp_log_audit_event`(2, 'USER_VIEWED_DASHBOARD', 'trials', 1, 'Reviewer viewed trial dashboard.', NULL, NULL, JSON_OBJECT('screen', 'match_dashboard'), 'REQ-DEMO-005', '127.0.0.1', 'MySQL Workbench');
-- SELECT * FROM `audit_events` ORDER BY `audit_event_id` DESC;
