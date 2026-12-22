"""Acesso ao Supabase por HTTP, sempre com a chave pública e o login da pessoa.

Nenhuma chave secreta é usada aqui. Cada chamada vai com o token de quem está
logado, então as regras de segurança (RLS) do banco valem para cada usuário.
"""
from __future__ import annotations

import time
from typing import Any
from urllib.parse import quote

import requests

BUCKET = "arquivos-originais"


class ErroApi(Exception):
    def __init__(self, mensagem: str, status: int | None = None, codigo: str = ""):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status
        self.codigo = codigo


class SupabaseApi:
    TIMEOUT = 30
    PAGINA = 1000

    def __init__(self, url: str, chave_publica: str, http=None, relogio=time.time):
        self.url = url.rstrip("/")
        self.chave = chave_publica
        self.http = http or requests.Session()
        self.relogio = relogio
        self.access_token: str | None = None
        self.refresh_token: str | None = None
        self.expira_em: float = 0
        self.usuario_id: str | None = None
        self.email: str | None = None

    # ------------------------------------------------------------ sessão
    @property
    def logado(self) -> bool:
        return bool(self.access_token)

    def entrar(self, email: str, senha: str) -> None:
        resp = self._requisitar(
            "POST", "/auth/v1/token", params={"grant_type": "password"},
            json={"email": email.strip(), "password": senha}, autenticar=False,
        )
        if resp.status_code in (400, 401, 422):
            raise ErroApi("E-mail ou senha incorretos.", resp.status_code)
        if resp.status_code == 429:
            raise ErroApi("Muitas tentativas. Aguarde alguns minutos e tente de novo.", 429)
        if resp.status_code >= 400:
            raise self._erro(resp)
        self._guardar_sessao(resp.json())

    def sair(self) -> None:
        if self.access_token:
            try:
                self._requisitar("POST", "/auth/v1/logout", json={})
            except ErroApi:
                pass
        self.access_token = self.refresh_token = self.usuario_id = self.email = None
        self.expira_em = 0

    def _guardar_sessao(self, corpo: dict) -> None:
        self.access_token = corpo["access_token"]
        self.refresh_token = corpo.get("refresh_token")
        self.expira_em = self.relogio() + int(corpo.get("expires_in", 3600))
        usuario = corpo.get("user") or {}
        self.usuario_id = usuario.get("id", self.usuario_id)
        self.email = usuario.get("email", self.email)

    def _renovar_se_preciso(self) -> None:
        if not self.access_token or not self.refresh_token:
            return
        if self.relogio() < self.expira_em - 60:
            return
        resp = self._requisitar(
            "POST", "/auth/v1/token", params={"grant_type": "refresh_token"},
            json={"refresh_token": self.refresh_token}, autenticar=False,
        )
        if resp.status_code >= 400:
            self.access_token = None
            raise ErroApi("Sua sessão expirou. Entre novamente.", resp.status_code)
        self._guardar_sessao(resp.json())

    # ------------------------------------------------------------ HTTP
    def _cabecalhos(self, extra: dict | None, autenticar: bool) -> dict:
        token = self.access_token if (autenticar and self.access_token) else self.chave
        cab = {"apikey": self.chave, "Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        cab.update(extra or {})
        return cab

    def _requisitar(self, metodo: str, caminho: str, *, params=None, json=None,
                    dados=None, extra=None, autenticar: bool = True):
        if autenticar:
            self._renovar_se_preciso()
        try:
            return self.http.request(
                metodo, self.url + caminho, params=params, json=json, data=dados,
                headers=self._cabecalhos(extra, autenticar), timeout=self.TIMEOUT,
            )
        except requests.RequestException as erro:
            raise ErroApi("Não foi possível conectar ao servidor. Verifique a internet e tente novamente.") from erro

    def _chamar(self, metodo: str, caminho: str, **kw):
        resp = self._requisitar(metodo, caminho, **kw)
        if resp.status_code >= 400:
            raise self._erro(resp)
        return resp

    @staticmethod
    def _erro(resp) -> ErroApi:
        try:
            corpo = resp.json()
        except ValueError:
            corpo = {}
        if not isinstance(corpo, dict):
            corpo = {}
        mensagem = (corpo.get("message") or corpo.get("msg") or corpo.get("error_description")
                    or corpo.get("error") or "")
        codigo = str(corpo.get("code") or corpo.get("error_code") or corpo.get("statusCode") or "")
        status = resp.status_code
        if status == 401 or codigo in ("PGRST301", "PGRST303", "bad_jwt"):
            return ErroApi("Sua sessão expirou. Entre novamente.", status, codigo)
        if codigo == "23505":
            return ErroApi("Este arquivo, ou parte dele, já foi importado.", status, codigo)
        if codigo == "42501" or status == 403:
            return ErroApi("Você não tem permissão para esta operação.", status, codigo)
        return ErroApi(f"Erro do servidor ({status}): {mensagem or 'sem detalhes'}", status, codigo)

    def _selecionar(self, tabela: str, params: dict) -> list[dict]:
        linhas: list[dict] = []
        deslocamento = 0
        for _ in range(500):
            p = dict(params, limit=self.PAGINA, offset=deslocamento)
            lote = self._chamar("GET", f"/rest/v1/{tabela}", params=p).json()
            linhas.extend(lote)
            if len(lote) < self.PAGINA:
                break
            deslocamento += self.PAGINA
        return linhas

    # ------------------------------------------------------------ consultas
    def perfil_atual(self) -> dict | None:
        lote = self._selecionar("perfis", {"select": "id,nome,papel,ativo", "id": f"eq.{self.usuario_id}"})
        if lote and lote[0].get("ativo"):
            return lote[0]
        return None

    def contas(self) -> list[dict]:
        return self._selecionar("contas", {"select": "id,nome,tipo", "order": "nome"})

    def chaves_existentes(self, fonte: str) -> set[str]:
        linhas = self._selecionar("linhas_importadas", {
            "select": "chave_registro", "fonte": f"eq.{fonte}", "ativa": "is.true", "order": "id"})
        return {l["chave_registro"] for l in linhas}

    def arquivo_por_hash(self, fonte: str, hash_sha256: str) -> dict | None:
        lote = self._selecionar("arquivos_importados", {
            "select": "id,nome_original,importado_em", "fonte": f"eq.{fonte}",
            "hash_sha256": f"eq.{hash_sha256}", "status": "eq.confirmada"})
        return lote[0] if lote else None

    def assinaturas_de_layout(self, fonte: str) -> set[str]:
        lote = self._selecionar("arquivos_importados", {
            "select": "layout_assinatura", "fonte": f"eq.{fonte}", "status": "eq.confirmada"})
        return {l["layout_assinatura"] for l in lote if l.get("layout_assinatura")}

    def listar_arquivos(self) -> list[dict]:
        return self._selecionar("arquivos_importados", {
            "select": "id,fonte,nome_original,periodo_inicio,periodo_fim,qtd_lidas,qtd_importadas,"
                      "qtd_ignoradas,qtd_erros,status,importado_por,importado_em",
            "order": "importado_em.desc"})

    def nomes_usuarios(self) -> dict[str, str]:
        corpo = self._chamar("POST", "/rest/v1/rpc/nomes_usuarios", json={}).json()
        return {l["id"]: l["nome"] for l in corpo}

    # ------------------------------------------------------------ gravações
    def enviar_original(self, caminho: str, conteudo: bytes, content_type: str = "text/csv") -> None:
        """Guarda o arquivo original no armazenamento privado (sem sobrescrever)."""
        try:
            self._chamar(
                "POST", f"/storage/v1/object/{BUCKET}/{quote(caminho)}", dados=conteudo,
                extra={"Content-Type": content_type, "x-upsert": "false"},
            )
        except ErroApi as erro:
            if erro.codigo == "409" or "already exists" in erro.mensagem.lower() or "duplicate" in erro.mensagem.lower():
                return  # o mesmo arquivo já está guardado
            raise

    def importar_arquivo(self, arquivo: dict[str, Any], linhas: list[dict[str, Any]]) -> str:
        corpo = self._chamar("POST", "/rest/v1/rpc/importar_arquivo",
                             json={"p_arquivo": arquivo, "p_linhas": linhas}).json()
        return str(corpo)
