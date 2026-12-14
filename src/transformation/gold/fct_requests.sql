-- Identificação por email (CSV/email) ou ID Slack.
-- Área declarada e nome livre nunca substituem o cadastro.
WITH cadastro_email AS (
    SELECT email, max(nome) AS nome, max(area) AS area,
           max(id_slack) AS id_slack
    FROM silver.solicitantes
    WHERE email IS NOT NULL
    GROUP BY email
    HAVING count(*) = 1
), cadastro_slack AS (
    SELECT id_slack, max(nome) AS nome, max(area) AS area,
           max(email) AS email
    FROM silver.solicitantes
    WHERE id_slack IS NOT NULL
    GROUP BY id_slack
    HAVING count(*) = 1
)
SELECT
    r.id_pedido, r.data_hora, r.canal, r.solicitante,
    coalesce(e.nome, s.nome) AS nome_cadastral,
    coalesce(e.email, s.email, r.email) AS email,
    coalesce(e.id_slack, s.id_slack, r.id_slack) AS id_slack,
    r.area_declarada,
    coalesce(e.area, s.area) AS area,
    CASE
        WHEN e.email IS NULL AND s.id_slack IS NULL THEN 'NAO_IDENTIFICADO'
        WHEN coalesce(e.area, s.area) IS NULL THEN 'AREA_DESCONHECIDA'
        WHEN r.area_declarada IS NOT NULL
          AND r.area_declarada <> coalesce(e.area, s.area) THEN 'AREA_DIVERGENTE'
        ELSE 'IDENTIFICADO'
    END AS status_identificacao,
    r.assunto, r.texto, r.arquivo_origem, r.registro_origem
FROM silver.requests r
LEFT JOIN cadastro_email e
    ON r.canal IN ('CSV', 'EMAIL') AND r.email = e.email
LEFT JOIN cadastro_slack s
    ON r.canal = 'SLACK' AND r.id_slack = s.id_slack
