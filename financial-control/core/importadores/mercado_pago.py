"""Mercado Pago — relatório de vendas / extrato de movimentações (Excel)."""
from __future__ import annotations

from datetime import datetime

from .comum import converter_campos
from .tabular import ler_xlsx, processar_tabela

FORMATOS = ("%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S")
CAMPOS = {
    "OPERATION_DATE_TIME": ("data_hora", "datahora"),
    "RELEASE_DATE_TIME": ("data_liberacao", "datahora?"),
    "MOVEMENT_TYPE": ("tipo_movimento", "texto"),
    "PAYMENT_ID": ("id_pagamento", "texto"),
    "LOCAL": ("local", "texto?"),
    "CHARGE_METHOD": ("metodo_cobranca", "texto?"),
    "PAYMENT_METHOD_DETAIL": ("meio_pagamento", "texto?"),
    "PAYMENT_METHOD": ("bandeira", "texto?"),
    "GROSS_VALUE": ("valor_bruto", "valor"),
    "SALES_DISCOUNTS": ("descontos_taxas", "valor"),
    "NET": ("valor_liquido", "valor"),
    "SEGMENTATION_DETAIL": ("segmentacao", "texto?"),
}
OBRIGATORIAS = [c for c, (_, t) in CAMPOS.items() if not t.endswith("?")]


def ler_mercado_pago(conteudo: bytes, fonte: str = "mercado_pago"):
    colunas, linhas = ler_xlsx(conteudo)

    def converter(linha):
        dados = converter_campos(linha, CAMPOS, FORMATOS)
        chave = f"{dados['id_pagamento']}|{dados['tipo_movimento']}"
        return chave, dados, datetime.fromisoformat(dados["data_hora"])

    return processar_tabela(fonte=fonte, colunas=colunas, linhas=linhas,
                            obrigatorias=OBRIGATORIAS, converter=converter)
