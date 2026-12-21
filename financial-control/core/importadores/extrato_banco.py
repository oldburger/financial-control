"""Leitor de extrato de conta corrente em CSV (conta principal e conta pessoal).

Layout reconhecido:
    linhas de resumo (Conta, Período, Saldo), uma linha em branco e a tabela
    Data Lançamento;Histórico;Descrição;Valor;Saldo
O extrato vem do mais recente para o mais antigo.
"""
from __future__ import annotations

import csv
import io
import re
from collections import Counter
from decimal import Decimal

from .comum import (
    ArquivoInvalido, ErroLinha, LinhaLida, ResultadoLeitura,
    assinatura_layout, decodificar, normalizar, parse_brl, parse_data_br,
)

FONTES = ("extrato_banco", "extrato_conta_passagem")
COLUNAS_ESPERADAS = ["Data Lançamento", "Histórico", "Descrição", "Valor", "Saldo"]


def _fmt(valor: Decimal) -> str:
    return f"{valor:.2f}"


def ler_extrato(conteudo: bytes, fonte: str) -> ResultadoLeitura:
    if fonte not in FONTES:
        raise ValueError(f"Fonte desconhecida: {fonte}")

    linhas = decodificar(conteudo).splitlines()

    indice = next(
        (i for i, l in enumerate(linhas) if normalizar(l.split(";")[0]) == "data lancamento"),
        None,
    )
    if indice is None:
        raise ArquivoInvalido(
            "Não encontrei a tabela de lançamentos (coluna 'Data Lançamento'). "
            "Este arquivo parece não ser um extrato de conta corrente."
        )

    colunas = [c.strip() for c in linhas[indice].split(";")]
    if [normalizar(c) for c in colunas] != [normalizar(c) for c in COLUNAS_ESPERADAS]:
        raise ArquivoInvalido(
            "O layout do extrato mudou. Colunas encontradas: "
            + ", ".join(colunas)
            + ". Colunas esperadas: " + ", ".join(COLUNAS_ESPERADAS) + "."
        )

    # Resumo no topo (o número da conta é ignorado de propósito).
    periodo_cabecalho = None
    saldo_cabecalho = None
    for texto in linhas[:indice]:
        partes = texto.split(";", 1)
        if len(partes) < 2:
            continue
        rotulo = normalizar(partes[0])
        if rotulo == "periodo":
            datas = re.findall(r"\d{2}/\d{2}/\d{4}", partes[1])
            if len(datas) == 2:
                periodo_cabecalho = (parse_data_br(datas[0]), parse_data_br(datas[1]))
        elif rotulo == "saldo":
            try:
                saldo_cabecalho = parse_brl(partes[1])
            except ValueError:
                pass

    validas: list[dict] = []
    erros: list[ErroLinha] = []
    leitor = csv.reader(io.StringIO("\n".join(linhas[indice + 1:])), delimiter=";")
    for deslocamento, campos in enumerate(leitor):
        numero = indice + 2 + deslocamento
        if not any(c.strip() for c in campos):
            continue
        bruto = ";".join(campos)
        if len(campos) != len(COLUNAS_ESPERADAS):
            erros.append(ErroLinha(numero, f"esperava {len(COLUNAS_ESPERADAS)} colunas, encontrei {len(campos)}", bruto))
            continue
        try:
            validas.append({
                "numero": numero,
                "data": parse_data_br(campos[0]),
                "historico": re.sub(r"\s+", " ", campos[1]).strip(),
                "descricao": re.sub(r"\s+", " ", campos[2]).strip(),
                "valor": parse_brl(campos[3]),
                "saldo": parse_brl(campos[4]),
            })
        except ValueError as erro:
            erros.append(ErroLinha(numero, str(erro), bruto))

    if not validas:
        raise ArquivoInvalido("O arquivo não contém nenhum lançamento válido.")

    # Ordem cronológica: o extrato vem do mais recente para o mais antigo.
    datas = [r["data"] for r in validas]
    decrescente = len(datas) < 2 or datas[0] >= datas[-1]
    cronologico = list(reversed(validas)) if decrescente else list(validas)

    # Chave da linha: data + histórico + descrição + valor + ocorrência do dia.
    # A ocorrência diferencia lançamentos idênticos no mesmo dia.
    contagem: Counter = Counter()
    resultado_linhas: list[LinhaLida] = []
    for r in cronologico:
        base = (r["data"], normalizar(r["historico"]), normalizar(r["descricao"]), r["valor"])
        contagem[base] += 1
        n = contagem[base]
        chave = f"{r['data'].isoformat()}|{base[1]}|{base[2]}|{_fmt(r['valor'])}|{n}"
        resultado_linhas.append(LinhaLida(
            numero_linha=r["numero"],
            chave_registro=chave,
            dados={
                "data": r["data"].isoformat(),
                "historico": r["historico"],
                "descricao": r["descricao"],
                "valor": _fmt(r["valor"]),
                "saldo": _fmt(r["saldo"]),
                "ocorrencia": n,
            },
        ))
    resultado_linhas.sort(key=lambda l: l.numero_linha)

    avisos: list[str] = []
    rupturas = sum(
        1 for anterior, atual in zip(cronologico, cronologico[1:])
        if anterior["saldo"] + atual["valor"] != atual["saldo"]
    )
    if rupturas:
        avisos.append(f"{rupturas} lançamento(s) com saldo que não confere com o anterior. Verifique se o extrato está completo.")
    if saldo_cabecalho is not None and cronologico[-1]["saldo"] != saldo_cabecalho:
        avisos.append("O saldo do resumo do extrato difere do saldo do último lançamento.")

    inicio, fim = min(datas), max(datas)
    if periodo_cabecalho and (inicio < periodo_cabecalho[0] or fim > periodo_cabecalho[1]):
        avisos.append("Há lançamentos fora do período informado no resumo do extrato.")

    return ResultadoLeitura(
        fonte=fonte,
        colunas=colunas,
        layout_assinatura=assinatura_layout(colunas),
        periodo_inicio=inicio,
        periodo_fim=fim,
        linhas=resultado_linhas,
        erros=erros,
        avisos=avisos,
    )
