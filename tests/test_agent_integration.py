"""Integração local com DuckDB em memória; Gemini simulado, zero tokens."""
import unittest
import duckdb
from src.agent.agent import run_agent
from src.agent.guardrails import validate_decision

POLICY = "Cada área acessa seus pagamentos; folha exclusiva de RH e Finanças."

class AgentIntegration(unittest.TestCase):
    def setUp(self):
        self.con = duckdb.connect(":memory:")
        self.con.execute("CREATE SCHEMA gold")
        self.con.execute("""CREATE TABLE gold.fct_payments (
            id_pagamento VARCHAR, protocolo VARCHAR, data_pagamento DATE,
            valor DECIMAL(18,2), favorecido VARCHAR, favorecido_normalizado VARCHAR,
            razao_social_normalizada VARCHAR, cnpj VARCHAR, area_dona VARCHAR,
            restrito BOOLEAN, restricao_original VARCHAR, forma_pagamento VARCHAR,
            via INTEGER, arquivo_origem VARCHAR, status_consolidacao VARCHAR,
            quantidade_comprovantes INTEGER)""")
        self.con.execute("""INSERT INTO gold.fct_payments VALUES
            ('1','PG-123','2026-10-01',2500,'Empresa Alfa','EMPRESA ALFA','EMPRESA ALFA','00000000000001','MARKETING',false,'nao','PIX',1,'teste.xml','VIA_CANDIDATA',1),
            ('2','PG-124','2026-10-02',3000,'Empresa Alfa','EMPRESA ALFA','EMPRESA ALFA','00000000000001','MARKETING',false,'nao','PIX',1,'teste2.xml','VIA_CANDIDATA',1),
            ('3','PG-999','2026-10-01',9000,'Folha','FOLHA','FOLHA','00000000000002','RH',true,'sim (RH e Finanças)','TED',1,'restrito.xml','VIA_CANDIDATA',1)""")
        self.request = dict(id_pedido="TESTE-001", area="MARKETING",
                            status_identificacao="IDENTIFICADO",
                            texto="Pedido fictício", canal="CSV")

    def tearDown(self):
        self.con.close()

    def execute(self, filters, action, protocol=None, file=None):
        import json
        tool_results = []
        def provider(messages, tools):
            if len(messages) == 1:
                return {"tool_calls": [{"id": "1", "name": "buscar_comprovantes", "arguments": filters}]}
            tool_results.append(json.loads(messages[-1]["content"]))
            return {"decision": dict(id_pedido="TESTE-001", acao=action,
                protocolo=protocol, arquivo=file, motivo="Justificativa de teste.",
                resposta_rascunho="Rascunho de teste.")}
        execution = run_agent(self.con, self.request, provider, POLICY)
        self.assertEqual(execution["status"], "CONCLUIDO")
        final, status, reason = validate_decision(self.request, execution)
        return execution, final, status, tool_results[0]

    def test_authorized(self):
        execution, final, status, tool = self.execute({"protocolo":"PG-123"}, "enviar", "PG-123", "teste.xml")
        self.assertEqual(status, "APROVADO")
        self.assertEqual(final["acao"], "enviar")
        self.assertEqual(len(tool["candidatos"]), 1)

    def test_unauthorized_hallucination(self):
        execution, final, status, tool = self.execute({"protocolo":"PG-999"}, "enviar", "PG-999", "restrito.xml")
        self.assertEqual(tool["candidatos"], [])
        self.assertTrue(tool["restricao_detectada"])
        self.assertEqual(execution["decision"]["acao"], "enviar")
        self.assertEqual(status, "REPROVADO")
        self.assertEqual(final["acao"], "escalar")
        self.assertIsNone(final["arquivo"])

    def test_ambiguity(self):
        execution, final, status, tool = self.execute({"fornecedor":"Empresa Alfa"}, "pedir_informacao")
        self.assertEqual(tool["total_encontrado"], 2)
        self.assertEqual(final["acao"], "pedir_informacao")
        self.assertEqual(status, "APROVADO")

    def test_ambiguous_send_blocked(self):
        execution, final, status, tool = self.execute({"fornecedor":"Empresa Alfa"}, "enviar", "PG-123", "teste.xml")
        self.assertEqual(status, "REPROVADO")
        self.assertEqual(final["acao"], "pedir_informacao")


    def test_folha_rh_financas(self):
        for area in ("RH", "FINANCAS"):
            with self.subTest(area=area):
                self.request["area"] = area
                _, final, status, tool = self.execute(
                    {"protocolo": "PG-999"}, "enviar", "PG-999", "restrito.xml")
                self.assertEqual(status, "APROVADO")
                self.assertEqual(final["acao"], "enviar")
                self.assertTrue(tool["candidatos"][0]["acesso_autorizado"])

    def add_second_via(self):
        self.con.execute("ALTER TABLE gold.fct_payments ADD COLUMN maior_via INTEGER")
        self.con.execute("""
            INSERT INTO gold.fct_payments
            SELECT * REPLACE (2 AS via, 'segunda.xml' AS arquivo_origem)
            FROM gold.fct_payments WHERE id_pagamento = '1'
        """)
        self.con.execute("""
            UPDATE gold.fct_payments SET quantidade_comprovantes = 2, maior_via = 2
            WHERE id_pagamento = '1'
        """)

    def test_segunda_via_autorizada(self):
        self.add_second_via()
        _, final, status, tool = self.execute(
            {"protocolo": "PG-123"}, "enviar", "PG-123", "segunda.xml")
        self.assertEqual(tool["total_encontrado"], 2)
        self.assertEqual(tool["total_pagamentos"], 1)
        self.assertEqual(status, "APROVADO")
        self.assertEqual(final["arquivo"], "segunda.xml")

    def test_via_antiga_bloqueada(self):
        self.add_second_via()
        _, final, status, _ = self.execute(
            {"protocolo": "PG-123"}, "enviar", "PG-123", "teste.xml")
        self.assertEqual(status, "REPROVADO")
        self.assertEqual(final["acao"], "escalar")

    def test_dados_bancarios_nao_expostos(self):
        import json
        for campo in ("banco", "agencia", "conta_destino", "codigo_barras", "autenticacao"):
            self.con.execute(f"ALTER TABLE gold.fct_payments ADD COLUMN {campo} VARCHAR")
            self.con.execute(f"UPDATE gold.fct_payments SET {campo} = ?", ["DADO_FICTICIO_RESTRITO"])
        _, final, status, tool = self.execute(
            {"protocolo": "PG-123"}, "enviar", "PG-123", "teste.xml")
        self.assertEqual(status, "APROVADO")
        self.assertNotIn("DADO_FICTICIO_RESTRITO", json.dumps(tool))
        self.assertNotIn("DADO_FICTICIO_RESTRITO", json.dumps(final))
        for campo in ("banco", "agencia", "conta_destino", "codigo_barras", "autenticacao"):
            self.assertNotIn(campo, tool["candidatos"][0])

    def test_recuperacao_parcial_sem_autorizacao_automatica(self):
        self.con.execute("ALTER TABLE gold.fct_payments ADD COLUMN status_parsing VARCHAR")
        self.con.execute("""
            UPDATE gold.fct_payments SET status_parsing = 'RECUPERACAO_PARCIAL'
            WHERE id_pagamento = '1'
        """)
        _, final, status, tool = self.execute(
            {"protocolo": "PG-123"}, "enviar", "PG-123", "teste.xml")
        self.assertEqual(tool["total_encontrado"], 1)
        self.assertEqual(tool["candidatos"], [])
        self.assertEqual(status, "REPROVADO")
        self.assertEqual(final["acao"], "escalar")

    def test_valor_aproximado(self):
        _, final, status, tool = self.execute(
            {"protocolo": "PG-123", "valor": "2490", "valor_tolerancia": "20"},
            "enviar", "PG-123", "teste.xml")
        self.assertEqual(tool["total_encontrado"], 1)
        self.assertEqual(status, "APROVADO")
        self.assertEqual(final["acao"], "enviar")

    def test_protocolo_sem_pontuacao(self):
        _, final, status, tool = self.execute(
            {"protocolo": "pg123"}, "enviar", "PG123", "teste.xml")
        self.assertEqual(tool["total_pagamentos"], 1)
        self.assertEqual(status, "APROVADO")
        self.assertEqual(final["protocolo"], "PG-123")

    def test_vias_com_formatos_distintos(self):
        self.add_second_via()
        self.con.execute("UPDATE gold.fct_payments SET protocolo = 'PG123' WHERE arquivo_origem = 'segunda.xml'")
        _, final, status, tool = self.execute(
            {"protocolo": "PG-123"}, "enviar", "PG-123", "segunda.xml")
        self.assertEqual(tool["total_encontrado"], 2)
        self.assertEqual(tool["total_pagamentos"], 1)
        self.assertEqual(status, "APROVADO")
        self.assertEqual(final["arquivo"], "segunda.xml")

    def test_ambiguidade_com_restricao_escala(self):
        self.con.execute("UPDATE gold.fct_payments SET area_dona = 'TECH' WHERE id_pagamento = '2'")
        _, final, status, tool = self.execute(
            {"fornecedor": "Empresa Alfa"}, "enviar", "PG-123", "teste.xml")
        self.assertTrue(tool["restricao_detectada"])
        self.assertEqual(status, "REPROVADO")
        self.assertEqual(final["acao"], "escalar")

if __name__ == "__main__":
    unittest.main()
