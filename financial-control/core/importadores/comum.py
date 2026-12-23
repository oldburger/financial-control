"""Funções e estruturas comuns a todos os importadores de arquivos."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


class ArquivoInvalido(Exception):
    """O arquivo não pode ser processado (formato ou colunas inesperados)."""


def sha256_bytes(conteudo: bytes) -> str:
    """Impressão digital do arquivo: o mesmo conteúdo gera sempre o mesmo valor."""
    return hashlib.sha256(conteudo).hexdigest()


def decodificar(conteudo: bytes) -> str:
    for codificacao in ("utf-8-sig", "cp1252"):
        try:
            return conteudo.decode(codificacao)
        except UnicodeDecodeError:
            continue
    raise ArquivoInvalido("Não foi possível ler o texto do arquivo (codificação desconhecida).")


def normalizar(texto: str) -> str:
    """Minúsculas, sem acentos e sem espaços repetidos (para comparar textos)."""
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acento).strip().lower()


def assinatura_layout(colunas: list[str]) -> str:
    """Identifica o conjunto de colunas; muda se a plataforma alterar o layout."""
    base = "|".join(normalizar(c) for c in colunas)
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


_PADRAO_BRL = re.compile(r"^-?(\d{1,3}(\.\d{3})+|\d+)(,\d{1,2})?$")


def parse_brl(texto: str) -> Decimal:
    """Converte '1.234,56' ou '-691,82' em Decimal. Rejeita formatos ambíguos."""
    limpo = texto.strip().replace("R$", "").replace(" ", "")
    if not _PADRAO_BRL.match(limpo):
        raise ValueError(f"valor inválido: {texto!r}")
    try:
        return Decimal(limpo.replace(".", "").replace(",", ".")).quantize(Decimal("0.01"))
    except InvalidOperation as erro:
        raise ValueError(f"valor inválido: {texto!r}") from erro


def parse_data_br(texto: str) -> date:
    """Converte DD/MM/AAAA em data."""
    try:
        return datetime.strptime(texto.strip(), "%d/%m/%Y").date()
    except ValueError as erro:
        raise ValueError(f"data inválida: {texto!r}") from erro


@dataclass
class LinhaLida:
    numero_linha: int          # posição da linha no arquivo original
    chave_registro: str        # identidade da linha, usada contra duplicidade
    dados: dict                # conteúdo da linha, padronizado


@dataclass
class ErroLinha:
    numero_linha: int
    mensagem: str
    conteudo: str


@dataclass
class ResultadoLeitura:
    fonte: str
    colunas: list[str]
    layout_assinatura: str
    periodo_inicio: date | None
    periodo_fim: date | None
    linhas: list[LinhaLida]
    erros: list[ErroLinha] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def qtd_lidas(self) -> int:
        return len(self.linhas) + len(self.erros)


# ---------------------------------------------------------------------
# Conversões usadas por planilhas (Excel) e CSVs de plataformas
# ---------------------------------------------------------------------
from decimal import Decimal as _Decimal  # noqa: E402


def para_decimal(valor) -> _Decimal:
    """Aceita número do Excel, '1.234,56' (BR) ou '44.98' (ponto decimal)."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        raise ValueError("valor ausente")
    if isinstance(valor, bool):
        raise ValueError(f"valor inválido: {valor!r}")
    if isinstance(valor, (int, float, _Decimal)):
        return _Decimal(str(valor)).quantize(_Decimal("0.01"))
    texto = str(valor).strip().replace("R$", "").strip()
    if "," in texto:
        return parse_brl(texto)
    if re.fullmatch(r"-?\d+(\.\d{1,2})?", texto):
        return _Decimal(texto).quantize(_Decimal("0.01"))
    raise ValueError(f"valor inválido: {valor!r}")


def para_texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def para_datahora(valor, formatos: tuple[str, ...]) -> datetime:
    if isinstance(valor, datetime):
        return valor
    if isinstance(valor, date):
        return datetime(valor.year, valor.month, valor.day)
    texto = para_texto(valor)
    for formato in formatos:
        try:
            return datetime.strptime(texto, formato)
        except ValueError:
            continue
    raise ValueError(f"data/hora inválida: {valor!r}")


def converter_campos(linha: dict, campos: dict, formatos: tuple[str, ...]) -> dict:
    """campos: {'Coluna original': ('chave', 'tipo')}. Tipo termina em '?' se opcional."""
    saida: dict = {}
    for coluna, (chave, tipo) in campos.items():
        bruto = linha.get(coluna)
        opcional = tipo.endswith("?")
        base = tipo.rstrip("?")
        vazio = bruto is None or (isinstance(bruto, str) and bruto.strip() in ("", "-", "N/D"))
        if vazio:
            if opcional:
                saida[chave] = None
                continue
            raise ValueError(f"campo obrigatório vazio: {coluna}")
        try:
            if base == "valor":
                saida[chave] = f"{para_decimal(bruto):.2f}"
            elif base == "datahora":
                saida[chave] = para_datahora(bruto, formatos).isoformat(sep=" ")
            else:
                saida[chave] = para_texto(bruto)
        except ValueError as erro:
            raise ValueError(f"{coluna}: {erro}") from erro
    return saida
