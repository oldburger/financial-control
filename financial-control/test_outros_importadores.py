"""Testes dos leitores de pedidos, Mercado Pago e extrato da Brendi (dados fictícios)."""
import io
import unittest
import warnings
from decimal import Decimal

from openpyxl import Workbook

from core.importadores.comum import ArquivoInvalido, para_decimal
from core.importadores.brendi_extrato import ler_brendi_extrato
from core.importadores.brendi_pedidos import ler_brendi_pedidos
from core.importadores.food99_pedidos import ler_food99_pedidos
from core.importadores.ifood_pedidos import ler_ifood_pedidos
from core.importadores.mercado_pago import ler_mercado_pago
from core.previa import montar_previa

warnings.filterwarnings("ignore")


def xlsx(cabecalho, linhas):
    pasta = Workbook()
    ws = pasta.active
    ws.append(cabecalho)
    for l in linhas:
        ws.append(l)
    buf = io.BytesIO()
    pasta.save(buf)
    return buf.getvalue()


class TestConversaoNumerica(unittest.TestCase):
    def test_formatos_diferentes_das_plataformas(self):
        self.assertEqual(para_decimal(79.98), Decimal("79.98"))
        self.assertEqual(para_decimal("79,98"), Decimal("79.98"))
        self.assertEqual(para_decimal("44.98"), Decimal("44.98"))
        self.assertEqual(para_decimal("-7.3"), Decimal("-7.30"))
        self.assertEqual(para_decimal("1.234,50"), Decimal("1234.50"))
        for ruim in ("N/D", "abc", None, ""):
            with self.assertRaises(ValueError):
                para_decimal(ruim)


BRENDI = (
    '"Data";"Pedido";"Cliente";"Telefone";"utm_source";"utm_medium";"utm_campaign";"utm_content";"utm_term";"Cupom";"Pagamento";"Status";"Total (R$)"\n'
    '"02/11/2026 20:10";"#2";"Maria Teste";"62999990000";"-";"-";"62999990000";"-";"-";"-";"PIX Online";"Entregue";"26,36"\n'
    '"02/11/2026 19:00";"#1";"Joao Teste";"62999990001";"-";"-";"-";"-";"-";"CUPOM";"Dinheiro";"Cancelado";"1.045,00"\n'
).encode("utf-8")


class TestBrendiPedidos(unittest.TestCase):
    def test_le_e_descarta_dados_pessoais(self):
        r = ler_brendi_pedidos(BRENDI)
        self.assertEqual((len(r.linhas), len(r.erros)), (2, 0))
        texto = str([l.dados for l in r.linhas]) + str([l.chave_registro for l in r.linhas])
        for proibido in ("Maria", "Joao", "62999990"):
            self.assertNotIn(proibido, texto)
        self.assertEqual(r.linhas[1].dados["total"], "1045.00")

    def test_reimportacao_nao_duplica(self):
        r = ler_brendi_pedidos(BRENDI)
        previa = montar_previa(ler_brendi_pedidos(BRENDI), {l.chave_registro for l in r.linhas})
        self.assertEqual((len(previa.novas), len(previa.duplicadas)), (0, 2))

    def test_layout_errado(self):
        with self.assertRaises(ArquivoInvalido):
            ler_brendi_pedidos(b'"A";"B"\n"1";"2"\n')


COL_IFOOD = ["ID COMPLETO DO PEDIDO", "DATA E HORA DO PEDIDO", "STATUS FINAL DO PEDIDO", "VALOR DOS ITENS (R$)",
             "TOTAL PAGO PELO CLIENTE (R$)", "TAXAS E COMISSOES (R$)", "VALOR LIQUIDO (R$)", "FORMA DE PAGAMENTO"]


class TestIfood(unittest.TestCase):
    def test_le_valores_numericos_e_texto(self):
        arq = xlsx(COL_IFOOD, [
            ["aaa-1", "27/11/2026 20:15:58", "CONCLUIDO", 44.98, "49.98", -7.3, "40.67", "Pgto via APP - PIX"],
            ["aaa-2", "26/11/2026 20:36:58", "CONCLUIDO", 62.98, 62.98, -2.0, 1.66, "Pgto na Entrega - Crédito"],
        ])
        r = ler_ifood_pedidos(arq)
        self.assertEqual((len(r.linhas), len(r.erros)), (2, 0))
        self.assertEqual({l.chave_registro for l in r.linhas}, {"aaa-1", "aaa-2"})
        self.assertEqual(r.linhas[0].dados["valor_liquido"], "40.67")
        self.assertEqual((str(r.periodo_inicio), str(r.periodo_fim)), ("2026-11-26", "2026-11-27"))

    def test_id_repetido_e_erro(self):
        linha = ["aaa-1", "27/11/2026 20:15:58", "CONCLUIDO", 1, 1, 0, 1, "PIX"]
        r = ler_ifood_pedidos(xlsx(COL_IFOOD, [linha, linha]))
        self.assertEqual((len(r.linhas), len(r.erros)), (1, 1))

    def test_linha_com_data_invalida_nao_derruba_arquivo(self):
        ok = ["aaa-1", "27/11/2026 20:15:58", "CONCLUIDO", 1, 1, 0, 1, "PIX"]
        ruim = ["aaa-2", "ontem", "CONCLUIDO", 1, 1, 0, 1, "PIX"]
        r = ler_ifood_pedidos(xlsx(COL_IFOOD, [ok, ruim]))
        self.assertEqual((len(r.linhas), len(r.erros)), (1, 1))

    def test_arquivo_que_nao_e_excel(self):
        with self.assertRaises(ArquivoInvalido):
            ler_ifood_pedidos(b"isto nao e excel")


COL_99 = ["ID do pedido", "Horário do pedido", "Horário do cancelamento", "Receita de vendas",
          "Receita real da loja", "Forma de pagamento", "ID do cliente que fez o pedido"]


class Test99(unittest.TestCase):
    def test_le_cancelados_e_descarta_cliente(self):
        arq = xlsx(COL_99, [
            ["5764703836266629253", "2026-11-29 21:53:58", None, "79,98", "68,7", "Pagamento online", "CLI-1"],
            ["5764703812593977400", "2026-11-29 21:36:54", "2026-11-29 21:40:00", "53,38", "0", "Pagamento em dinheiro", "CLI-2"],
        ])
        r = ler_food99_pedidos(arq)
        self.assertEqual((len(r.linhas), len(r.erros)), (2, 0))
        self.assertIsNone(r.linhas[0].dados["horario_cancelamento"])
        self.assertTrue(r.linhas[1].dados["horario_cancelamento"])
        self.assertNotIn("CLI-", str([l.dados for l in r.linhas]))
        self.assertEqual(r.linhas[0].chave_registro, "5764703836266629253")

    def test_coluna_nova_apenas_muda_a_assinatura(self):
        base = [["1", "2026-11-29 21:53:58", None, "1,00", "1,00", "Pagamento online", "X"]]
        a = ler_food99_pedidos(xlsx(COL_99, base)).layout_assinatura
        b = ler_food99_pedidos(xlsx(COL_99 + ["Coluna nova"], [base[0] + ["y"]])).layout_assinatura
        self.assertNotEqual(a, b)


COL_MP = ["OPERATION_DATE_TIME", "RELEASE_DATE_TIME", "MOVEMENT_TYPE", "PAYMENT_ID", "LOCAL", "CHARGE_METHOD",
          "PAYMENT_METHOD_DETAIL", "PAYMENT_METHOD", "GROSS_VALUE", "SALES_DISCOUNTS", "NET", "SEGMENTATION_DETAIL"]


class TestMercadoPago(unittest.TestCase):
    def test_le_pagamentos(self):
        arq = xlsx(COL_MP, [
            ["01-11-2026 21:24:11", "01-11-2026 21:24:08", "Pagamento", "186240398917", "Loja", "Point",
             "Cartão de crédito", "Visa", "36,33", "-1,29", "35,04", None],
            ["01-11-2026 22:22:47", "01-11-2026 22:22:47", "Pagamento", "187300292474", "Loja", "QR",
             "Pix", None, "66,78", "-2,38", "64,40", "QR"],
        ])
        r = ler_mercado_pago(arq)
        self.assertEqual((len(r.linhas), len(r.erros)), (2, 0))
        self.assertEqual(r.linhas[0].chave_registro, "186240398917|Pagamento")
        self.assertEqual(r.linhas[0].dados["valor_liquido"], "35.04")
        self.assertIsNone(r.linhas[1].dados["bandeira"])


EXTRATO_BRENDI = (
    '"Data";"Descrição";"Forma de pagamento";"Situação";"Liberação";"Valor bruto (R$)";"Taxa (R$)";"Valor líquido (R$)"\n'
    '"13/12/2026 05:34";"Transferência de saldo";"Pix";"Liberado";"13/12/2026 05:34";"510,02";"0,40";"509,62"\n'
    '"12/12/2026 20:30";"Pedido online";"Pix";"Liberado";"12/12/2026 20:30";"36,08";"0,58";"35,50"\n'
    '"12/12/2026 20:30";"Pedido online";"Pix";"Liberado";"12/12/2026 20:30";"36,08";"0,58";"35,50"\n'
).encode("utf-8")


class TestBrendiExtrato(unittest.TestCase):
    def test_pedidos_identicos_no_mesmo_minuto_tem_chaves_distintas(self):
        r = ler_brendi_extrato(EXTRATO_BRENDI)
        self.assertEqual(len({l.chave_registro for l in r.linhas}), 3)

    def test_reimportacao(self):
        r = ler_brendi_extrato(EXTRATO_BRENDI)
        previa = montar_previa(ler_brendi_extrato(EXTRATO_BRENDI), {l.chave_registro for l in r.linhas})
        self.assertEqual(len(previa.novas), 0)


if __name__ == "__main__":
    unittest.main()


class TestPreviaNaTela(unittest.TestCase):
    def test_todas_as_fontes_tem_linha_formatavel(self):
        from core.formatacao import linha_para_tela
        for leitor, arq in [(ler_brendi_extrato, EXTRATO_BRENDI), (ler_brendi_pedidos, BRENDI)]:
            linha = linha_para_tela(leitor(arq).linhas[0].dados)
            self.assertTrue(linha)
        extrato = linha_para_tela(ler_brendi_extrato(EXTRATO_BRENDI).linhas[0].dados)
        self.assertEqual(extrato["Data hora"], "13/12/2026 05:34")
        self.assertEqual(extrato["Valor liquido"], "R$ 509,62")
        self.assertNotIn("Ocorrencia", extrato)
