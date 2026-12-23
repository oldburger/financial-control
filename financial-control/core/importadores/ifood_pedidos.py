"""iFood — relatório de pedidos (Excel)."""
from __future__ import annotations

from datetime import datetime

from .comum import converter_campos
from .tabular import ler_xlsx, processar_tabela

FORMATOS = ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S")
CAMPOS = {
    "ID COMPLETO DO PEDIDO": ("id_pedido", "texto"),
    "ID CURTO DO PEDIDO": ("id_curto", "texto?"),
    "DATA E HORA DO PEDIDO": ("data_hora", "datahora"),
    "STATUS FINAL DO PEDIDO": ("status", "texto"),
    "VALOR DOS ITENS (R$)": ("valor_itens", "valor"),
    "TOTAL PAGO PELO CLIENTE (R$)": ("total_pago_cliente", "valor"),
    "TAXA DE ENTREGA PAGA PELO CLIENTE (R$)": ("taxa_entrega_cliente", "valor?"),
    "INCENTIVO PROMOCIONAL DO IFOOD (R$)": ("incentivo_ifood", "valor?"),
    "INCENTIVO PROMOCIONAL DA LOJA (R$)": ("incentivo_loja", "valor?"),
    "INCENTIVO PROMOCIONAL DA REDE (R$)": ("incentivo_rede", "valor?"),
    "TAXA DE SERVIÇO (R$)": ("taxa_servico", "valor?"),
    "TAXAS E COMISSOES (R$)": ("taxas_comissoes", "valor"),
    "VALOR LIQUIDO (R$)": ("valor_liquido", "valor"),
    "FORMA DE PAGAMENTO": ("forma_pagamento", "texto"),
    "CANAL DE VENDA": ("canal", "texto?"),
}
OBRIGATORIAS = [c for c, (_, t) in CAMPOS.items() if not t.endswith("?")]


def ler_ifood_pedidos(conteudo: bytes, fonte: str = "ifood_pedidos"):
    colunas, linhas = ler_xlsx(conteudo)

    def converter(linha):
        dados = converter_campos(linha, CAMPOS, FORMATOS)
        return dados["id_pedido"], dados, datetime.fromisoformat(dados["data_hora"])

    return processar_tabela(fonte=fonte, colunas=colunas, linhas=linhas,
                            obrigatorias=OBRIGATORIAS, converter=converter)
