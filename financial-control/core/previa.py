"""Prévia de importação: o que será gravado, o que será ignorado e os erros."""
from __future__ import annotations

from dataclasses import dataclass, field

from .importadores.comum import ErroLinha, LinhaLida, ResultadoLeitura


@dataclass
class Previa:
    novas: list[LinhaLida]
    duplicadas: list[LinhaLida]
    erros: list[ErroLinha]
    avisos: list[str] = field(default_factory=list)

    @property
    def qtd_lidas(self) -> int:
        return len(self.novas) + len(self.duplicadas) + len(self.erros)


def montar_previa(resultado: ResultadoLeitura, chaves_existentes: set[str]) -> Previa:
    """Separa linhas novas das que já foram importadas (mesma chave de registro)."""
    novas: list[LinhaLida] = []
    duplicadas: list[LinhaLida] = []
    for linha in resultado.linhas:
        (duplicadas if linha.chave_registro in chaves_existentes else novas).append(linha)
    return Previa(novas=novas, duplicadas=duplicadas, erros=list(resultado.erros), avisos=list(resultado.avisos))
