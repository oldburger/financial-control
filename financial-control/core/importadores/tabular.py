"""Leitura de CSV/Excel em forma de tabela e conversão para linhas padronizadas."""
from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import date, datetime

from .comum import (
    ArquivoInvalido, ErroLinha, LinhaLida, ResultadoLeitura,
    assinatura_layout, decodificar, normalizar,
)


def ler_csv(conteudo: bytes, delimitador: str = ";") -> tuple[list[str], list[tuple[int, list]]]:
    registros = list(csv.reader(io.StringIO(decodificar(conteudo)), delimiter=delimitador))
    return _separar_cabecalho(list(enumerate(registros, start=1)))


def ler_xlsx(conteudo: bytes) -> tuple[list[str], list[tuple[int, list]]]:
    from openpyxl import load_workbook
    try:
        pasta = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
        planilha = pasta.worksheets[0]
        planilha.reset_dimensions()  # alguns relatórios informam o tamanho da planilha errado
        registros = [list(l) for l in planilha.iter_rows(values_only=True)]
    except Exception as erro:  # arquivo corrompido ou não é Excel
        raise ArquivoInvalido("Não foi possível abrir a planilha Excel. Verifique se o arquivo está íntegro.") from erro
    return _separar_cabecalho(list(enumerate(registros, start=1)))


def _vazia(linha) -> bool:
    return not any(c is not None and str(c).strip() for c in linha)


def _separar_cabecalho(numeradas):
    numeradas = [(n, l) for n, l in numeradas if not _vazia(l)]
    if not numeradas:
        raise ArquivoInvalido("O arquivo está vazio.")
    colunas = [str(c).strip() if c is not None else "" for c in numeradas[0][1]]
    return colunas, numeradas[1:]


def processar_tabela(*, fonte: str, colunas: list[str], linhas: list[tuple[int, list]],
                     obrigatorias: list[str], converter, mais_recente_primeiro: bool = False,
                     usar_ocorrencia: bool = False) -> ResultadoLeitura:
    """converter(dict) devolve (chave_base, dados, momento). Levanta ValueError se a linha for inválida."""
    presentes = {normalizar(c) for c in colunas}
    ausentes = [c for c in obrigatorias if normalizar(c) not in presentes]
    if ausentes:
        raise ArquivoInvalido(
            "Este arquivo não parece ser deste tipo de relatório, ou o layout mudou. "
            "Colunas ausentes: " + ", ".join(ausentes) + ".")

    erros: list[ErroLinha] = []
    lidas: list[tuple[int, str, dict, datetime | date]] = []
    for numero, valores in linhas:
        bruto = ";".join("" if v is None else str(v) for v in valores)
        if len(valores) > len(colunas) and any(v not in (None, "") for v in valores[len(colunas):]):
            erros.append(ErroLinha(numero, "linha com mais colunas que o cabeçalho", bruto))
            continue
        registro = {c: (valores[i] if i < len(valores) else None) for i, c in enumerate(colunas)}
        try:
            chave, dados, momento = converter(registro)
        except (ValueError, KeyError) as erro:
            erros.append(ErroLinha(numero, str(erro), bruto))
            continue
        lidas.append((numero, chave, dados, momento))

    if not lidas:
        raise ArquivoInvalido("O arquivo não contém nenhuma linha válida.")

    resultado: list[LinhaLida] = []
    if usar_ocorrencia:
        ordem = list(reversed(lidas)) if mais_recente_primeiro else list(lidas)
        contagem: Counter = Counter()
        for numero, chave, dados, _ in ordem:
            contagem[chave] += 1
            resultado.append(LinhaLida(numero, f"{chave}|{contagem[chave]}", dados))
    else:
        vistas: set[str] = set()
        for numero, chave, dados, _ in lidas:
            if chave in vistas:
                erros.append(ErroLinha(numero, f"identificador repetido no arquivo: {chave}", ""))
                continue
            vistas.add(chave)
            resultado.append(LinhaLida(numero, chave, dados))
    resultado.sort(key=lambda l: l.numero_linha)

    dias = [m.date() if isinstance(m, datetime) else m for *_, m in lidas]
    return ResultadoLeitura(
        fonte=fonte, colunas=colunas, layout_assinatura=assinatura_layout(colunas),
        periodo_inicio=min(dias), periodo_fim=max(dias), linhas=resultado, erros=erros)
