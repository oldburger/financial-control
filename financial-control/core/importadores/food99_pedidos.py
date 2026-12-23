"""99Food — relatório "Dados do pedido" (Excel). Dados do cliente são descartados."""
from __future__ import annotations

from datetime import datetime

from .comum import converter_campos
from .tabular import ler_xlsx, processar_tabela

FORMATOS = ("%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S")
CAMPOS = {
    "ID do pedido": ("id_pedido", "texto"),
    "Horário do pedido": ("horario_pedido", "datahora"),
    "Horário da conclusão": ("horario_conclusao", "datahora?"),
    "Horário do cancelamento": ("horario_cancelamento", "datahora?"),
    "Receita de vendas": ("receita_vendas", "valor"),
    "Preço original do item": ("preco_original_item", "valor?"),
    "Receita real da loja": ("receita_real_loja", "valor"),
    "Despesas de marketing": ("despesas_marketing", "valor?"),
    "Despesas de comissão": ("despesas_comissao", "valor?"),
    "Taxas de processamento de pagamento": ("taxas_processamento", "valor?"),
    "Recompensas da plataforma": ("recompensas_plataforma", "valor?"),
    "Gorjeta": ("gorjeta", "valor?"),
    "Valor do reembolso": ("valor_reembolso", "valor?"),
    "Custo líquido da loja na oferta de entrega grátis": ("custo_entrega_gratis", "valor?"),
    "Custos logísticos": ("custos_logisticos", "valor?"),
    "Forma de pagamento": ("forma_pagamento", "texto"),
    "Método de entrega": ("metodo_entrega", "texto?"),
    "Parte responsável pelo cancelamento": ("responsavel_cancelamento", "texto?"),
}
OBRIGATORIAS = [c for c, (_, t) in CAMPOS.items() if not t.endswith("?")]


def ler_food99_pedidos(conteudo: bytes, fonte: str = "food99_pedidos"):
    colunas, linhas = ler_xlsx(conteudo)

    def converter(linha):
        dados = converter_campos(linha, CAMPOS, FORMATOS)
        return dados["id_pedido"], dados, datetime.fromisoformat(dados["horario_pedido"])

    return processar_tabela(fonte=fonte, colunas=colunas, linhas=linhas,
                            obrigatorias=OBRIGATORIAS, converter=converter)
