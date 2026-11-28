-- Staging: suppliers from the ERP extract.
-- Grain: one row per supplier. Status values arrive in mixed case with stray
-- whitespace ("active", " ACTIVE"), so they are trimmed and upper-cased.
CREATE OR REPLACE TABLE stg_erp__suppliers AS
SELECT
    CAST(supplier_id AS BIGINT)          AS supplier_id,
    TRIM(supplier_name)                  AS supplier_name,
    UPPER(TRIM(supplier_code))           AS supplier_code,
    UPPER(TRIM(status))                  AS supplier_status,
    LOWER(TRIM(contact_email))           AS contact_email,
    CAST(created_at AS TIMESTAMP)        AS created_at,
    CAST(updated_at AS TIMESTAMP)        AS updated_at
FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__suppliers.csv', header = true, all_varchar = true);
