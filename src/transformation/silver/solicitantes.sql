-- Identidade cadastral: email e ID Slack, não nome livre.
SELECT
    NULLIF(trim(nome), '') AS nome,
    NULLIF(lower(trim(email)), '') AS email,
    NULLIF(upper(strip_accents(trim(area))), '') AS area,
    NULLIF(trim(id_slack), '') AS id_slack
FROM bronze.solicitantes
