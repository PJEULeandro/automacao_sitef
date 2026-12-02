import tempfile
import unittest
from pathlib import Path

import pandas as pd

from automacao_sitef.transformacao import transformar_arquivo


COLUNAS_ORIGEM = [
    "Data",
    "Codigo Loja",
    "Descricao Loja",
    "Cartao",
    "PDV",
    "NSU",
    "Valor",
    "Rede",
    "Tipo Produto",
    "Nr. Parcelas",
    "Estado Transacao",
    "Cupom Fiscal",
]


class TestTransformacaoRelatorio(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.pasta = Path(self.temporary_directory.name)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_converte_linha_para_formato_do_banco(self):
        origem = self.pasta / "relatorio.xlsx"
        pd.DataFrame(
            [
                [
                    "01/12/2026 08:15:00",
                    "00123",
                    "Loja",
                    "411111******1111",
                    "01",
                    "0001",
                    "10,50",
                    "REDE",
                    "CREDITO",
                    "1",
                    "APROVADA",
                    "456",
                ]
            ],
            columns=COLUNAS_ORIGEM,
        ).to_excel(origem, index=False)

        resultado = transformar_arquivo(str(origem))

        self.assertEqual(len(resultado), 1)
        self.assertEqual(
            resultado.loc[0, "DATAHORAMOV"],
            pd.Timestamp("2026-12-01 08:15:00"),
        )
        self.assertEqual(resultado.loc[0, "CODIGOLOJA"], "00123")
        self.assertEqual(resultado.loc[0, "NSU"], "0001")
        self.assertEqual(resultado.loc[0, "VALOR"], 10.5)
        self.assertEqual(resultado.loc[0, "ESTADOTRANSACAO"], "APROVADA")

    def test_rejeita_relatorio_sem_coluna_obrigatoria(self):
        origem = self.pasta / "relatorio_incompleto.xlsx"
        dados = {
            coluna: ["valor"]
            for coluna in COLUNAS_ORIGEM
            if coluna != "Valor"
        }
        pd.DataFrame(dados).to_excel(origem, index=False)

        with self.assertRaisesRegex(KeyError, "valor"):
            transformar_arquivo(str(origem))


if __name__ == "__main__":
    unittest.main()
