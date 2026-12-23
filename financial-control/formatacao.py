"""Formatação para a tela: moeda BRL e datas DD/MM/AAAA."""
from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal


def brl(valor) -> str:
    d = Decimal(str(valor))
    sinal = "-" if d < 0 else ""
    inteiro, fracao = f"{abs(d):.2f}".split(".")
    inteiro = f"{int(inteiro):,}".replace(",", ".")
    return f"{sinal}R$ {inteiro},{fracao}"


def data_br(iso: str | None) -> str:
    if not iso:
        return ""
    ano, mes, dia = iso[:10].split("-")
    return f"{dia}/{mes}/{ano}"


def data_hora_br(timestamp_iso: str | None) -> str:
    """Converte um horário do banco (UTC) para o horário de São Paulo."""
    if not timestamp_iso:
        return ""
    momento = datetime.fromisoformat(timestamp_iso)
    try:
        from zoneinfo import ZoneInfo
        momento = momento.astimezone(ZoneInfo("America/Sao_Paulo"))
    except Exception:  # sem base de fusos: mantém o horário recebido
        pass
    return momento.strftime("%d/%m/%Y %H:%M")


_DATA_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?: (\d{2}:\d{2})(?::\d{2})?)?$")
_VALOR = re.compile(r"^-?\d+\.\d{2}$")


def linha_para_tela(dados: dict) -> dict:
    """Prepara uma linha importada para exibição: datas DD/MM/AAAA e valores em R$."""
    saida = {}
    for chave, valor in dados.items():
        if chave == "ocorrencia":
            continue
        titulo = chave.replace("_", " ").capitalize()
        if valor is None:
            texto = ""
        elif isinstance(valor, str) and (m := _DATA_ISO.match(valor)):
            texto = f"{m[3]}/{m[2]}/{m[1]}" + (f" {m[4]}" if m[4] else "")
        elif isinstance(valor, str) and _VALOR.match(valor):
            texto = brl(valor)
        else:
            texto = str(valor)
        saida[titulo] = texto
    return saida
