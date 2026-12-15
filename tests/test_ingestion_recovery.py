"""Testes de recuperação estrutural com dados sintéticos, sem API."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.ingestion.ingest_txt import parse_linha, recuperar_parcial
from src.ingestion.ingest_xml import recuperar_arquivo


class IngestionRecovery(unittest.TestCase):
    def test_txt_largura_invalida(self):
        linha = "20261201" + "0000000025000" + "00000000000001"
        registro, status = parse_linha(linha, "LARGURA_FIXA")
        self.assertIsNone(registro)
        self.assertEqual(status, "LARGURA_INVALIDA")
        parcial = recuperar_parcial(linha, "LARGURA_FIXA")
        self.assertEqual(parcial["data_pagamento"], "20261201")
        self.assertEqual(parcial["valor"], "0000000025000")
        self.assertEqual(parcial["cnpj"], "00000000000001")
        self.assertIsNone(parcial["favorecido"])
        self.assertIsNone(parcial["via"])

    def test_txt_delimitadores_invalidos(self):
        linha = "PAG-2026-000001;2026-12-01;250,00;CC-RH-01"
        parcial = recuperar_parcial(linha, "DELIMITADO_PONTO_VIRGULA")
        self.assertEqual(parcial["protocolo"], "PAG-2026-000001")
        self.assertEqual(parcial["valor"], "250,00")
        self.assertEqual(parcial["centro_custo"], "CC-RH-01")
        self.assertIsNone(parcial["cnpj"])
        self.assertIsNone(parcial["favorecido"])

    def test_xml_incompleto_preservado(self):
        fragmento = b"<pagamento><protocolo>PAG-2026-000001</protocolo><valor>250.00</valor>"
        with TemporaryDirectory() as tmp:
            arquivo = Path(tmp) / "teste.xml"
            arquivo.write_bytes(fragmento)
            registros, rejeitados = recuperar_arquivo(arquivo)
        self.assertEqual(len(registros), 1)
        self.assertEqual(rejeitados, [])
        registro = registros[0]
        self.assertEqual(registro["status_parsing"], "RECUPERACAO_PARCIAL")
        self.assertEqual(registro["protocolo"], "PAG-2026-000001")
        self.assertEqual(registro["valor"], "250.00")
        self.assertIsNone(registro["centro_custo"])
        self.assertEqual(registro["registro_original"], fragmento.decode())
        self.assertEqual(registro["arquivo_origem"], "teste.xml")


if __name__ == "__main__":
    unittest.main()
