-- Unifica os três canais sem interpretar o conteúdo dos pedidos.
-- Datas sem fuso são interpretadas no fuso operacional America/Sao_Paulo.
-- A área recebida do CSV é declarada, não uma autorização.
WITH csv AS (
    SELECT id_pedido, data_hora AS data_original, solicitante, email,
           NULL::VARCHAR AS id_slack, area AS area_declarada,
           NULL::VARCHAR AS assunto, texto, 'CSV' AS canal,
           arquivo_origem, registro_origem
    FROM bronze.requests_csv
), slack AS (
    SELECT id_pedido, data_hora, solicitante, NULL::VARCHAR,
           id_usuario_origem, NULL::VARCHAR, NULL::VARCHAR, texto,
           'SLACK', arquivo_origem, registro_origem
    FROM bronze.requests_slack
), email AS (
    SELECT id_pedido, data_hora, solicitante, email,
           NULL::VARCHAR, NULL::VARCHAR, assunto, texto,
           'EMAIL', arquivo_origem, registro_origem
    FROM bronze.requests_email
), unified AS (
    SELECT * FROM csv UNION ALL SELECT * FROM slack UNION ALL SELECT * FROM email
), cleaned AS (
    SELECT *, NULLIF(trim(data_original), '') AS d
    FROM unified
)
SELECT
    NULLIF(trim(id_pedido), '') AS id_pedido,
    CASE
        WHEN canal = 'SLACK' THEN to_timestamp(TRY_CAST(d AS DOUBLE))
        WHEN canal = 'EMAIL' THEN COALESCE(
            TRY_CAST(d AS TIMESTAMPTZ),
            try_strptime(d, ['%a, %d %b %Y %H:%M:%S %z', '%d %b %Y %H:%M:%S %z'])
        )
        WHEN regexp_matches(d, '(Z|[+-][0-9]{2}:?[0-9]{2})$')
            THEN TRY_CAST(d AS TIMESTAMPTZ)
        ELSE timezone('America/Sao_Paulo', COALESCE(
            TRY_CAST(d AS TIMESTAMP),
            try_strptime(d, ['%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M'])
        ))
    END AS data_hora,
    canal,
    NULLIF(trim(solicitante), '') AS solicitante,
    NULLIF(lower(trim(email)), '') AS email,
    NULLIF(trim(id_slack), '') AS id_slack,
    NULLIF(upper(strip_accents(trim(area_declarada))), '') AS area_declarada,
    NULLIF(trim(assunto), '') AS assunto,
    texto,
    arquivo_origem,
    registro_origem
FROM cleaned
