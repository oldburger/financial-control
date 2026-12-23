"""Fluxo de importação: preparar (ler e conferir) e confirmar (gravar)."""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from .importadores.comum import ArquivoInvalido, ResultadoLeitura, normalizar, sha256_bytes
from .importadores.brendi_extrato import ler_brendi_extrato
from .importadores.brendi_pedidos import ler_brendi_pedidos
from .importadores.extrato_banco import ler_extrato
from .importadores.food99_pedidos import ler_food99_pedidos
from .importadores.ifood_pedidos import ler_ifood_pedidos
from .importadores.mercado_pago import ler_mercado_pago
from .previa import Previa, montar_previa
from .supabase_api import ErroApi, SupabaseApi

LIMITE_BYTES = 10 * 1024 * 1024  # 10 MB, o mesmo limite do armazenamento

FONTES = {
    "extrato_banco": {
        "rotulo": "Extrato da conta principal (CNPJ)",
        "leitor": ler_extrato, "tipo_conta": "banco_principal", "extensoes": (".csv",),
    },
    "extrato_conta_passagem": {
        "rotulo": "Extrato da conta pessoal (passagem do iFood)",
        "leitor": ler_extrato, "tipo_conta": "conta_passagem", "extensoes": (".csv",),
    },
    "brendi_pedidos": {
        "rotulo": "Brendi — histórico de pedidos (todos os canais)",
        "leitor": ler_brendi_pedidos, "tipo_conta": None, "extensoes": (".csv",),
    },
    "ifood_pedidos": {
        "rotulo": "iFood — relatório de pedidos",
        "leitor": ler_ifood_pedidos, "tipo_conta": None, "extensoes": (".xlsx",),
    },
    "food99_pedidos": {
        "rotulo": "99Food — dados do pedido",
        "leitor": ler_food99_pedidos, "tipo_conta": None, "extensoes": (".xlsx",),
    },
    "mercado_pago": {
        "rotulo": "Mercado Pago — relatório de vendas",
        "leitor": ler_mercado_pago, "tipo_conta": "mercado_pago", "extensoes": (".xlsx",),
    },
    "brendi_extrato": {
        "rotulo": "Brendi — extrato financeiro",
        "leitor": ler_brendi_extrato, "tipo_conta": "brendi", "extensoes": (".csv",),
    },
}


@dataclass
class Preparo:
    nome: str
    conteudo: bytes
    hash_sha256: str
    fonte: str
    resultado: ResultadoLeitura | None = None
    previa: Previa | None = None
    erro: str | None = None
    arquivo_existente: dict | None = None
    layout_alterado: bool = False

    @property
    def pode_confirmar(self) -> bool:
        return bool(self.previa and self.previa.novas and not self.erro and not self.arquivo_existente)


def preparar(api: SupabaseApi, fonte: str, nome: str, conteudo: bytes,
             chaves_existentes: set[str]) -> Preparo:
    preparo = Preparo(nome=nome, conteudo=conteudo, hash_sha256=sha256_bytes(conteudo), fonte=fonte)

    extensoes = FONTES[fonte]["extensoes"]
    if not nome.lower().endswith(extensoes):
        preparo.erro = "Formato não aceito para esta origem. Envie o arquivo em " + " ou ".join(e.upper().lstrip(".") for e in extensoes) + "."
        return preparo
    if not conteudo:
        preparo.erro = "O arquivo está vazio."
        return preparo
    if len(conteudo) > LIMITE_BYTES:
        preparo.erro = "O arquivo é maior que 10 MB."
        return preparo

    preparo.arquivo_existente = api.arquivo_por_hash(fonte, preparo.hash_sha256)

    try:
        preparo.resultado = FONTES[fonte]["leitor"](conteudo, fonte)
    except ArquivoInvalido as erro:
        preparo.erro = str(erro)
        return preparo

    preparo.previa = montar_previa(preparo.resultado, chaves_existentes)
    conhecidas = api.assinaturas_de_layout(fonte)
    preparo.layout_alterado = bool(conhecidas) and preparo.resultado.layout_assinatura not in conhecidas
    return preparo


def _nome_seguro(nome: str) -> str:
    return re.sub(r"[^a-z0-9._-]+", "_", normalizar(nome)).strip("_") or "arquivo.csv"


def confirmar(api: SupabaseApi, preparo: Preparo, contas: list[dict]) -> str:
    """Guarda o original e grava arquivo e linhas de uma vez. Devolve o id da importação."""
    if not preparo.pode_confirmar:
        raise ErroApi("Esta importação não pode ser confirmada.")

    tipo = FONTES[preparo.fonte]["tipo_conta"]
    conta = next((c for c in contas if c["tipo"] == tipo), None) if tipo else None
    if tipo and conta is None:
        raise ErroApi("Conta financeira não encontrada no banco de dados.")

    res, previa = preparo.resultado, preparo.previa
    mes = res.periodo_inicio.strftime("%Y-%m") if res.periodo_inicio else "sem-periodo"
    caminho = f"{preparo.fonte}/{mes}/{preparo.hash_sha256[:16]}_{_nome_seguro(preparo.nome)}"

    arquivo = {
        "id": str(uuid.uuid4()),
        "fonte": preparo.fonte,
        "conta_id": conta["id"] if conta else None,
        "nome_original": preparo.nome,
        "hash_sha256": preparo.hash_sha256,
        "tamanho_bytes": len(preparo.conteudo),
        "storage_path": caminho,
        "layout_assinatura": res.layout_assinatura,
        "periodo_inicio": res.periodo_inicio.isoformat() if res.periodo_inicio else None,
        "periodo_fim": res.periodo_fim.isoformat() if res.periodo_fim else None,
        "qtd_lidas": previa.qtd_lidas,
        "qtd_importadas": len(previa.novas),
        "qtd_ignoradas": len(previa.duplicadas),
        "qtd_erros": len(previa.erros),
        "observacao": None,
    }
    linhas = [
        {"numero_linha": l.numero_linha, "chave_registro": l.chave_registro, "dados": l.dados}
        for l in previa.novas
    ]

    api.enviar_original(caminho, preparo.conteudo)
    return api.importar_arquivo(arquivo, linhas)
