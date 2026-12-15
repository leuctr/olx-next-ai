-- Uma linha por comprovante; grupos e vias são metadados, não filtros.
WITH base AS (
    SELECT p.*,
           CASE WHEN status_parsing <> 'RECUPERACAO_PARCIAL' AND protocolo IS NOT NULL
                  AND data_pagamento IS NOT NULL
                  AND valor IS NOT NULL
                  AND cnpj IS NOT NULL
                  AND centro_custo IS NOT NULL
                  AND forma_pagamento IS NOT NULL
                THEN true ELSE false END AS chave_completa
    FROM silver.payments p
), identified AS (
    SELECT *,
        CASE WHEN chave_completa THEN
            sha256(to_json(struct_pack(
                protocolo := protocolo, data_pagamento := data_pagamento,
                valor := valor, cnpj := cnpj, centro_custo := centro_custo,
                forma_pagamento := forma_pagamento
            )))
        ELSE sha256(to_json(struct_pack(
                tipo_origem := tipo_origem, arquivo_origem := arquivo_origem,
                aba_origem := aba_origem, registro_origem := registro_origem
            ))) END AS id_pagamento
    FROM base
), protocol_stats AS (
    SELECT protocolo, count(DISTINCT id_pagamento) AS grupos_protocolo
    FROM identified
    WHERE protocolo IS NOT NULL
    GROUP BY protocolo
), ranked AS (
    SELECT *,
           count(*) OVER (PARTITION BY id_pagamento) AS quantidade_comprovantes,
           max(via) OVER (PARTITION BY id_pagamento) AS maior_via,
           count(*) OVER (PARTITION BY id_pagamento, via) AS quantidade_mesma_via,
           count(*) FILTER (WHERE via IS NULL) OVER (PARTITION BY id_pagamento) AS vias_desconhecidas,
           row_number() OVER (
               PARTITION BY id_pagamento
               ORDER BY via DESC NULLS LAST, tipo_origem, arquivo_origem,
                        aba_origem NULLS LAST, registro_origem
           ) AS ordem
    FROM identified
), fornecedores AS (
    SELECT cnpj, max(razao_social) AS razao_social,
           max(razao_social_normalizada) AS razao_social_normalizada
    FROM silver.fornecedores
    WHERE cnpj IS NOT NULL
    GROUP BY cnpj
    HAVING count(*) = 1
), centros AS (
    SELECT codigo, max(descricao) AS descricao,
           max(area_dona) AS area_dona,
           bool_or(restrito) AS restrito,
           max(restricao_original) AS restricao_original
    FROM silver.centros_custo
    WHERE codigo IS NOT NULL
    GROUP BY codigo
    HAVING count(*) = 1
)
SELECT
    p.id_pagamento, p.protocolo, p.data_pagamento, p.valor,
    p.favorecido, p.favorecido_normalizado, p.cnpj,
    f.razao_social, f.razao_social_normalizada,
    p.centro_custo, c.descricao AS descricao_centro_custo,
    c.area_dona, c.restrito, c.restricao_original,
    p.forma_pagamento, p.via,
    p.tipo_origem, p.arquivo_origem, p.aba_origem, p.registro_origem,
    p.quantidade_comprovantes, p.maior_via, p.ordem AS ordem_via,
    p.protocolo_original, p.data_pagamento_original, p.valor_original,
    p.favorecido_original, p.cnpj_original, p.centro_custo_original,
    p.forma_pagamento_original, p.via_original, p.unidade_valor_original,
    p.status_parsing, p.motivo_recuperacao,
    coalesce(s.grupos_protocolo, 0) AS grupos_protocolo,
    CASE
        WHEN p.status_parsing = 'RECUPERACAO_PARCIAL' THEN 'RECUPERACAO_PARCIAL'
        WHEN NOT p.chave_completa THEN 'CHAVE_INCOMPLETA'
        WHEN s.grupos_protocolo > 1 THEN 'PROTOCOLO_AMBIGUO'
        WHEN p.vias_desconhecidas > 0 THEN 'VIA_DESCONHECIDA'
        WHEN p.quantidade_mesma_via > 1 THEN 'EMPATE_VIA'
        ELSE 'VIA_CANDIDATA'
    END AS status_consolidacao
FROM ranked p
LEFT JOIN protocol_stats s ON p.protocolo = s.protocolo
LEFT JOIN fornecedores f ON p.cnpj = f.cnpj
LEFT JOIN centros c ON p.centro_custo = c.codigo
