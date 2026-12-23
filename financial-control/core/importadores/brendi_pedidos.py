"""Brendi — histórico de pedidos (todos os canais). CSV com separador ';'.

Dados pessoais (cliente, telefone) e campanhas (utm_*) são descartados.
"""
from __future__ import annotations

from .comum import converter_campos
from .tabular import ler_csv, processar_tabela

FORMATOS = ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S")
CAMPOS = {
    "Data": ("data_hora", "datahora"),
    "Pedido": ("pedido", "texto"),
    "Cupom": ("cupom", "texto?"),
    "Pagamento": ("pagamento", "texto"),
    "Status": ("status", "texto"),
    "Total (R$)": ("total", "valor"),
}


def ler_brendi_pedidos(conteudo: bytes, fonte: str = "brendi_pedidos"):
    colunas, linhas = ler_csv(conteudo)

    def converter(linha):
        dados = converter_campos(linha, CAMPOS, FORMATOS)
        chave = f"{dados['data_hora']}|{dados['pedido']}"
        from datetime import datetime
        return chave, dados, datetime.fromisoformat(dados["data_hora"])

    return processar_tabela(fonte=fonte, colunas=colunas, linhas=linhas, obrigatorias=list(CAMPOS),
                            converter=converter, mais_recente_primeiro=True, usar_ocorrencia=True)
