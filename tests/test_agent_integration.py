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
        self.assertEqual(final["acao"], "escalar")

if __name__ == "__main__":
    unittest.main()
