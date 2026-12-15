-- Granularidade: uma linha por registro de origem; vias preservadas.
WITH xml AS (
    SELECT protocolo, data_pagamento, valor, favorecido, cnpj, centro_custo,
           forma_pagamento, CAST(via AS VARCHAR) AS via, banco, agencia,
           conta_destino, codigo_barras, autenticacao, descricao,
           'XML' AS tipo_origem, arquivo_origem, NULL::VARCHAR AS aba_origem,
           registro_origem, 'REAIS' AS unidade, NULL::VARCHAR AS tipo_data,
           NULL::VARCHAR AS tipo_valor, NULL::VARCHAR AS epoch,
           status_parsing, CAST(motivo_recuperacao AS VARCHAR) AS motivo_recuperacao
    FROM bronze.payments_xml
), txt AS (
    SELECT protocolo, data_pagamento, valor, favorecido, cnpj, centro_custo,
           forma_pagamento, CAST(via AS VARCHAR), NULL, NULL,
           conta_destino, NULL, NULL, NULL,
           'TXT', arquivo_origem, NULL, registro_origem,
           unidade_valor_origem, NULL, NULL, NULL,
           status_parsing, CAST(motivo_recuperacao AS VARCHAR)
    FROM bronze.payments_txt
), excel AS (
    SELECT protocolo, data_pagamento, valor, favorecido, cnpj, centro_custo,
           forma_pagamento, CAST(via AS VARCHAR), NULL, NULL,
           conta_destino, NULL, NULL, NULL,
           'EXCEL', arquivo_origem, aba_origem, registro_origem,
           'REAIS', tipo_data_origem, tipo_valor_origem, CAST(epoch_excel AS VARCHAR), status_parsing, NULL::VARCHAR
    FROM bronze.payments_excel
), unified AS (
    SELECT * FROM xml UNION ALL SELECT * FROM txt UNION ALL SELECT * FROM excel
), cleaned AS (
    SELECT *,
           NULLIF(trim(CAST(data_pagamento AS VARCHAR)), '') AS d,
           regexp_replace(trim(CAST(valor AS VARCHAR)), '^(R\$)\s*', '', 'i') AS v,
           upper(strip_accents(trim(CAST(forma_pagamento AS VARCHAR)))) AS forma,
           upper(strip_accents(trim(via))) AS via_texto,
           regexp_replace(trim(CAST(cnpj AS VARCHAR)), '[./ -]', '', 'g') AS cnpj_limpo
    FROM unified
), parsed AS (
    SELECT *,
        CASE
            WHEN tipo_origem = 'EXCEL' AND tipo_data IN ('int','float')
                THEN TRY_CAST(TRY_CAST(substr(epoch,1,10) AS DATE)
                      + TRY_CAST(floor(TRY_CAST(d AS DOUBLE)) AS INTEGER) AS DATE)
            WHEN regexp_full_match(d, '[0-9]{8}')
                THEN CAST(try_strptime(d, '%Y%m%d') AS DATE)
            ELSE CAST(try_strptime(d, ['%Y-%m-%d','%d/%m/%Y','%Y-%m-%d %H:%M:%S','%Y-%m-%dT%H:%M:%S','%d-%m-%Y']) AS DATE)
        END AS data_final,
        CASE
            WHEN unidade = 'CENTAVOS' AND regexp_full_match(v, '[+-]?[0-9]+')
                THEN TRY_CAST(TRY_CAST(v AS DECIMAL(18,0)) * 0.01 AS DECIMAL(18,2))
            WHEN unidade = 'CENTAVOS' THEN NULL
            WHEN regexp_full_match(v, '[+-]?[0-9]{1,3}(\.[0-9]{3})*,[0-9]{1,2}')
                OR regexp_full_match(v, '[+-]?[0-9]+,[0-9]{1,2}')
                THEN TRY_CAST(replace(replace(v,'.',''),',','.') AS DECIMAL(18,2))
            WHEN regexp_full_match(v, '[+-]?[0-9]+(\.[0-9]{1,2})?')
                THEN TRY_CAST(v AS DECIMAL(18,2))
            ELSE NULL
        END AS valor_final
    FROM cleaned
)
SELECT
    NULLIF(upper(trim(protocolo)), '') AS protocolo,
    data_final AS data_pagamento,
    valor_final AS valor,
    NULLIF(trim(favorecido), '') AS favorecido,
    NULLIF(trim(regexp_replace(upper(strip_accents(favorecido)), '[^A-Z0-9]+', ' ', 'g')), '') AS favorecido_normalizado,
    CASE WHEN regexp_full_match(cnpj_limpo, '[0-9]{14}') THEN cnpj_limpo END AS cnpj,
    NULLIF(upper(trim(centro_custo)), '') AS centro_custo,
    CASE
        WHEN forma IN ('PIX','TRANSFERENCIA PIX','TRANSFERÃªNCIA PIX','TRANSFERAªNCIA PIX','TRANSFERAENCIA PIX') OR upper(trim(forma_pagamento)) = upper('TransferÃªncia PIX') THEN 'PIX'
        WHEN forma IN ('TED','TRANSF. TED','TRANSF TED') THEN 'TED'
        WHEN forma IN ('BOL','BOL.','BOLETO','BOLETO BANCARIO') OR upper(trim(forma_pagamento)) = upper('boleto bancÃ¡rio') THEN 'BOLETO'
    END AS forma_pagamento,
    CASE WHEN via_texto IN ('1','1A VIA','1ª VIA','1 VIA','1.0') THEN 1
         WHEN via_texto IN ('2','2A VIA','2ª VIA','2 VIA','2.0') THEN 2 END AS via,
    NULLIF(trim(banco), '') AS banco,
    NULLIF(trim(agencia), '') AS agencia,
    NULLIF(trim(conta_destino), '') AS conta_destino,
    NULLIF(trim(codigo_barras), '') AS codigo_barras,
    NULLIF(trim(autenticacao), '') AS autenticacao,
    NULLIF(trim(descricao), '') AS descricao,
    tipo_origem, arquivo_origem, aba_origem, registro_origem,
    CAST(protocolo AS VARCHAR) AS protocolo_original,
    CAST(data_pagamento AS VARCHAR) AS data_pagamento_original,
    CAST(valor AS VARCHAR) AS valor_original,
    CAST(favorecido AS VARCHAR) AS favorecido_original,
    CAST(cnpj AS VARCHAR) AS cnpj_original,
    CAST(centro_custo AS VARCHAR) AS centro_custo_original,
    CAST(forma_pagamento AS VARCHAR) AS forma_pagamento_original,
    CAST(via AS VARCHAR) AS via_original,
    unidade AS unidade_valor_original, status_parsing, motivo_recuperacao
FROM parsed