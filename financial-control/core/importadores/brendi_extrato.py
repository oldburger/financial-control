"""Brendi — extrato financeiro (pedidos online e transferências de saldo). CSV com ';'."""
from __future__ import annotations

from datetime import datetime

from .comum import converter_campos, normalizar
from .tabular import ler_csv, processar_tabela

FORMATOS = ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S")
CAMPOS = {
    "Data": ("data_hora", "datahora"),
    "Descrição": ("descricao", "texto"),
    "Forma de pagamento": ("forma_pagamento", "texto?"),
    "Situação": ("situacao", "texto?"),
    "Liberação": ("liberacao", "datahora?"),
    "Valor bruto (R$)": ("valor_bruto", "valor"),
    "Taxa (R$)": ("taxa", "valor"),
    "Valor líquido (R$)": ("valor_liquido", "valor"),
}
OBRIGATORIAS = [c for c, (_, t) in CAMPOS.items() if not t.endswith("?")]


def ler_brendi_extrato(conteudo: bytes, fonte: str = "brendi_extrato"):
    colunas, linhas = ler_csv(conteudo)

    def converter(linha):
        dados = converter_campos(linha, CAMPOS, FORMATOS)
        chave = "|".join([dados["data_hora"], normalizar(dados["descricao"]),
                          normalizar(dados["forma_pagamento"] or ""), dados["valor_bruto"], dados["valor_liquido"]])
        return chave, dados, datetime.fromisoformat(dados["data_hora"])

    return processar_tabela(fonte=fonte, colunas=colunas, linhas=linhas, obrigatorias=OBRIGATORIAS,
                            converter=converter, mais_recente_primeiro=True, usar_ocorrencia=True)
