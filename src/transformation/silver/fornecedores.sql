-- Cadastro de fornecedores. Centro de custo padrão é apenas referência.
WITH cleaned AS (
    SELECT
        regexp_replace(trim(cnpj), '[./ -]', '', 'g') AS cnpj_limpo,
        NULLIF(trim(razao_social), '') AS razao_social,
        NULLIF(upper(trim(centro_custo_padrao)), '') AS centro_custo_padrao
    FROM bronze.fornecedores
)
SELECT
    CASE WHEN regexp_full_match(cnpj_limpo, '[0-9]{14}') THEN cnpj_limpo END AS cnpj,
    razao_social,
    NULLIF(trim(regexp_replace(upper(strip_accents(razao_social)), '[^A-Z0-9]+', ' ', 'g')), '') AS razao_social_normalizada,
    centro_custo_padrao
FROM cleaned
