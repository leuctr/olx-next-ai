-- Preserva a regra original; autorização será aplicada conforme política.
WITH cleaned AS (
    SELECT
        NULLIF(upper(trim(codigo)), '') AS codigo,
        NULLIF(trim(descricao), '') AS descricao,
        NULLIF(upper(strip_accents(trim(area_dona))), '') AS area_dona,
        NULLIF(trim(restrito), '') AS restricao_original
    FROM bronze.centros_custo
)
SELECT
    codigo,
    descricao,
    area_dona,
    CASE
        WHEN lower(strip_accents(restricao_original)) IN ('nao', 'false', '0') THEN false
        WHEN lower(strip_accents(restricao_original)) IN ('sim', 'true', '1')
          OR starts_with(lower(strip_accents(restricao_original)), 'sim (') THEN true
        ELSE NULL
    END AS restrito,
    restricao_original
FROM cleaned
