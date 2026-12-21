"""Testes do leitor de extrato. Usam dados fictícios (nunca dados reais)."""
import unittest
from datetime import date
from decimal import Decimal

from core.importadores.comum import ArquivoInvalido, parse_brl, parse_data_br, sha256_bytes
from core.importadores.extrato_banco import ler_extrato
from core.previa import montar_previa

CABECALHO = " Extrato Conta Corrente \nConta ;1234567\nPeríodo ;01/11/2026 a 03/11/2026\nSaldo ;{saldo}\n\n"
TABELA = "Data Lançamento;Histórico;Descrição;Valor;Saldo\n"

# Do mais recente para o mais antigo, como o banco entrega. Saldo inicial: 100,00.
LINHAS = (
    "03/11/2026;Pix enviado ;Fornecedor Teste;-50,00;1.100,00\n"
    "02/11/2026;Pix recebido;Cliente Um;10,00;1.150,00\n"
    "02/11/2026;Pix recebido;Cliente Um;10,00;1.140,00\n"
    "01/11/2026;Pix recebido;Plataforma Teste;1.030,00;1.130,00\n"
)


def extrato(linhas=LINHAS, saldo="1.100,00"):
    return (CABECALHO.format(saldo=saldo) + TABELA + linhas).encode("utf-8")


class TestConversoes(unittest.TestCase):
    def test_valores_em_reais(self):
        self.assertEqual(parse_brl("1.234,56"), Decimal("1234.56"))
        self.assertEqual(parse_brl("-691,82"), Decimal("-691.82"))
        self.assertEqual(parse_brl("5"), Decimal("5.00"))

    def test_rejeita_formato_ambiguo(self):
        for ruim in ("1.5", "abc", "", "1,234,56"):
            with self.assertRaises(ValueError):
                parse_brl(ruim)

    def test_data(self):
        self.assertEqual(parse_data_br("05/11/2026"), date(2026, 11, 5))
        with self.assertRaises(ValueError):
            parse_data_br("2026-11-05")


class TestLeituraExtrato(unittest.TestCase):
    def test_le_todas_as_linhas(self):
        r = ler_extrato(extrato(), "extrato_banco")
        self.assertEqual(r.qtd_lidas, 4)
        self.assertEqual(len(r.erros), 0)
        self.assertEqual(r.periodo_inicio, date(2026, 11, 1))
        self.assertEqual(r.periodo_fim, date(2026, 11, 3))
        self.assertEqual(r.avisos, [])

    def test_lancamentos_identicos_no_mesmo_dia_tem_chaves_distintas(self):
        r = ler_extrato(extrato(), "extrato_banco")
        chaves = [l.chave_registro for l in r.linhas]
        self.assertEqual(len(set(chaves)), 4)
        iguais = [l for l in r.linhas if l.dados["descricao"] == "Cliente Um"]
        self.assertEqual(sorted(l.dados["ocorrencia"] for l in iguais), [1, 2])

    def test_reimportar_o_mesmo_arquivo_nao_gera_linhas_novas(self):
        r = ler_extrato(extrato(), "extrato_banco")
        existentes = {l.chave_registro for l in r.linhas}
        previa = montar_previa(ler_extrato(extrato(), "extrato_banco"), existentes)
        self.assertEqual(len(previa.novas), 0)
        self.assertEqual(len(previa.duplicadas), 4)

    def test_extratos_com_periodos_sobrepostos_nao_duplicam(self):
        completo = ler_extrato(extrato(), "extrato_banco")
        existentes = {l.chave_registro for l in completo.linhas}
        # Segundo extrato: só 02/11 e 03/11, com uma linha nova em 03/11.
        parcial = (
            "03/11/2026;Pix enviado ;Outro Fornecedor;-5,00;1.095,00\n"
            "03/11/2026;Pix enviado ;Fornecedor Teste;-50,00;1.100,00\n"
            "02/11/2026;Pix recebido;Cliente Um;10,00;1.150,00\n"
            "02/11/2026;Pix recebido;Cliente Um;10,00;1.140,00\n"
        )
        previa = montar_previa(ler_extrato(extrato(parcial, "1.095,00"), "extrato_banco"), existentes)
        self.assertEqual(len(previa.novas), 1)
        self.assertEqual(previa.novas[0].dados["descricao"], "Outro Fornecedor")
        self.assertEqual(len(previa.duplicadas), 3)

    def test_linha_com_erro_nao_derruba_o_arquivo(self):
        linhas = LINHAS + "31/02/2026;Pix enviado ;Teste;-1,00;0,00\nlinha quebrada\n"
        r = ler_extrato(extrato(linhas), "extrato_banco")
        self.assertEqual(len(r.linhas), 4)
        self.assertEqual(len(r.erros), 2)
        self.assertTrue(all(e.numero_linha > 0 for e in r.erros))

    def test_aviso_quando_saldo_nao_confere(self):
        linhas = LINHAS.replace("1.150,00", "1.999,00")
        r = ler_extrato(extrato(linhas), "extrato_banco")
        self.assertTrue(any("saldo" in a.lower() for a in r.avisos))

    def test_layout_diferente_e_recusado_com_mensagem_clara(self):
        ruim = (CABECALHO.format(saldo="0,00") + "Data Lançamento;Histórico;Valor\n01/11/2026;x;1,00\n").encode()
        with self.assertRaises(ArquivoInvalido) as ctx:
            ler_extrato(ruim, "extrato_banco")
        self.assertIn("layout", str(ctx.exception).lower())

    def test_arquivo_que_nao_e_extrato_e_recusado(self):
        with self.assertRaises(ArquivoInvalido):
            ler_extrato(b"a;b;c\n1;2;3\n", "extrato_banco")

    def test_aceita_codificacao_windows(self):
        r = ler_extrato(extrato().decode("utf-8").encode("cp1252"), "extrato_banco")
        self.assertEqual(r.qtd_lidas, 4)

    def test_numero_da_conta_nao_e_guardado(self):
        r = ler_extrato(extrato(), "extrato_banco")
        texto = str([l.dados for l in r.linhas])
        self.assertNotIn("1234567", texto)

    def test_hash_identifica_o_mesmo_conteudo(self):
        self.assertEqual(sha256_bytes(extrato()), sha256_bytes(extrato()))
        self.assertNotEqual(sha256_bytes(extrato()), sha256_bytes(extrato(saldo="1,00")))

    def test_assinatura_de_layout_estavel(self):
        a = ler_extrato(extrato(), "extrato_banco").layout_assinatura
        b = ler_extrato(extrato(LINHAS[:60]), "extrato_banco").layout_assinatura
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
