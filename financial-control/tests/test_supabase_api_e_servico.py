"""Testes da camada de acesso e do fluxo de importação, com servidor simulado."""
import json
import unittest
from datetime import date

from core.formatacao import brl, data_br
from core.servico_importacao import FONTES, confirmar, preparar
from core.supabase_api import ErroApi, SupabaseApi

CSV = (" Extrato Conta Corrente \nConta ;1\nPeríodo ;01/11/2026 a 02/11/2026\nSaldo ;110,00\n\n"
       "Data Lançamento;Histórico;Descrição;Valor;Saldo\n"
       "02/11/2026;Pix recebido;Cliente Teste;10,00;110,00\n"
       "01/11/2026;Pix recebido;Cliente Teste;100,00;100,00\n").encode("utf-8")


class Resp:
    def __init__(self, status=200, corpo=None):
        self.status_code = status
        self._corpo = corpo if corpo is not None else {}

    def json(self):
        return self._corpo


class HttpFalso:
    """Registra as chamadas e devolve respostas programadas por (método, trecho da URL)."""
    def __init__(self):
        self.chamadas = []
        self.respostas = {}

    def request(self, metodo, url, **kw):
        self.chamadas.append((metodo, url, kw))
        for (m, trecho), resp in self.respostas.items():
            if m == metodo and trecho in url:
                return resp(kw) if callable(resp) else resp
        return Resp(200, [])


def api_logada(http=None, agora=None):
    http = http or HttpFalso()
    relogio = agora or (lambda: 1000.0)
    http.respostas[("POST", "/auth/v1/token")] = Resp(200, {
        "access_token": "tok1", "refresh_token": "ref1", "expires_in": 3600,
        "user": {"id": "u1", "email": "a@b.c"}})
    api = SupabaseApi("https://x.supabase.co/", "pub-key", http=http, relogio=relogio)
    api.entrar("a@b.c", "senha")
    return api, http


class TestAutenticacao(unittest.TestCase):
    def test_login_guarda_sessao_e_usa_token_nas_chamadas(self):
        api, http = api_logada()
        self.assertTrue(api.logado)
        api.contas()
        cab = http.chamadas[-1][2]["headers"]
        self.assertEqual(cab["Authorization"], "Bearer tok1")
        self.assertEqual(cab["apikey"], "pub-key")

    def test_senha_errada_tem_mensagem_clara(self):
        http = HttpFalso()
        http.respostas[("POST", "/auth/v1/token")] = Resp(400, {"error_code": "invalid_credentials"})
        api = SupabaseApi("https://x.supabase.co", "pub", http=http)
        with self.assertRaises(ErroApi) as ctx:
            api.entrar("a@b.c", "errada")
        self.assertIn("incorretos", ctx.exception.mensagem)
        self.assertFalse(api.logado)

    def test_renova_token_perto_de_expirar(self):
        tempo = [1000.0]
        api, http = api_logada(agora=lambda: tempo[0])
        http.respostas[("POST", "/auth/v1/token")] = Resp(200, {
            "access_token": "tok2", "refresh_token": "ref2", "expires_in": 3600})
        tempo[0] = 1000 + 3600 - 30
        api.contas()
        self.assertEqual(api.access_token, "tok2")
        self.assertEqual(http.chamadas[-1][2]["headers"]["Authorization"], "Bearer tok2")

    def test_sessao_expirada_exige_novo_login(self):
        tempo = [1000.0]
        api, http = api_logada(agora=lambda: tempo[0])
        http.respostas[("POST", "/auth/v1/token")] = Resp(400, {"error": "invalid_grant"})
        tempo[0] = 1000 + 4000
        with self.assertRaises(ErroApi):
            api.contas()
        self.assertFalse(api.logado)

    def test_chave_secreta_nunca_e_enviada(self):
        api, http = api_logada()
        api.contas()
        for _, _, kw in http.chamadas:
            self.assertNotIn("service_role", json.dumps(kw["headers"]))


class TestConsultasEGravacoes(unittest.TestCase):
    def test_paginacao_junta_todas_as_paginas(self):
        api, http = api_logada()
        api.PAGINA = 2
        paginas = {0: [{"chave_registro": "a"}, {"chave_registro": "b"}], 2: [{"chave_registro": "c"}]}
        http.respostas[("GET", "linhas_importadas")] = lambda kw: Resp(200, paginas[kw["params"]["offset"]])
        self.assertEqual(api.chaves_existentes("extrato_banco"), {"a", "b", "c"})

    def test_duplicidade_vira_mensagem_amigavel(self):
        api, http = api_logada()
        http.respostas[("POST", "/rpc/importar_arquivo")] = Resp(409, {"code": "23505", "message": "duplicate key"})
        with self.assertRaises(ErroApi) as ctx:
            api.importar_arquivo({}, [])
        self.assertIn("já foi importado", ctx.exception.mensagem)

    def test_arquivo_original_ja_guardado_nao_e_erro(self):
        api, http = api_logada()
        http.respostas[("POST", "/storage/v1/object/")] = Resp(400, {"statusCode": "409", "error": "Duplicate", "message": "The resource already exists"})
        api.enviar_original("a/b.csv", b"x")  # não deve levantar erro

    def test_sem_permissao(self):
        api, http = api_logada()
        http.respostas[("GET", "contas")] = Resp(403, {"code": "42501", "message": "denied"})
        with self.assertRaises(ErroApi) as ctx:
            api.contas()
        self.assertIn("permissão", ctx.exception.mensagem)


CONTAS = [{"id": "c1", "tipo": "banco_principal"}, {"id": "c2", "tipo": "conta_passagem"}]


class TestFluxoDeImportacao(unittest.TestCase):
    def setUp(self):
        self.api, self.http = api_logada()

    def test_preparar_arquivo_novo(self):
        p = preparar(self.api, "extrato_banco", "Extrato Nov.csv", CSV, set())
        self.assertIsNone(p.erro)
        self.assertEqual(len(p.previa.novas), 2)
        self.assertTrue(p.pode_confirmar)
        self.assertFalse(p.layout_alterado)

    def test_mesmo_arquivo_nao_pode_ser_confirmado_de_novo(self):
        self.http.respostas[("GET", "arquivos_importados")] = lambda kw: Resp(
            200, [{"id": "z", "nome_original": "x", "importado_em": "2026-12-01T10:00:00+00:00"}]
            if "hash_sha256" in kw["params"] else [])
        p = preparar(self.api, "extrato_banco", "Extrato Nov.csv", CSV, set())
        self.assertIsNotNone(p.arquivo_existente)
        self.assertFalse(p.pode_confirmar)

    def test_linhas_ja_existentes_sao_ignoradas(self):
        primeiro = preparar(self.api, "extrato_banco", "a.csv", CSV, set())
        chaves = {l.chave_registro for l in primeiro.previa.novas[:1]}
        p = preparar(self.api, "extrato_banco", "a.csv", CSV, chaves)
        self.assertEqual((len(p.previa.novas), len(p.previa.duplicadas)), (1, 1))

    def test_nada_novo_nao_confirma(self):
        primeiro = preparar(self.api, "extrato_banco", "a.csv", CSV, set())
        todas = {l.chave_registro for l in primeiro.previa.novas}
        p = preparar(self.api, "extrato_banco", "a.csv", CSV, todas)
        self.assertFalse(p.pode_confirmar)

    def test_layout_alterado_e_sinalizado(self):
        self.http.respostas[("GET", "arquivos_importados")] = lambda kw: Resp(
            200, [{"layout_assinatura": "outro"}] if "layout_assinatura" in kw["params"].get("select", "") else [])
        p = preparar(self.api, "extrato_banco", "a.csv", CSV, set())
        self.assertTrue(p.layout_alterado)

    def test_recusa_formato_vazio_e_grande(self):
        self.assertIn("CSV", preparar(self.api, "extrato_banco", "a.xlsx", CSV, set()).erro)
        self.assertIn("XLSX", preparar(self.api, "mercado_pago", "a.csv", CSV, set()).erro)
        self.assertIn("vazio", preparar(self.api, "extrato_banco", "a.csv", b"", set()).erro)
        self.assertIn("10 MB", preparar(self.api, "extrato_banco", "a.csv", b"x" * (10 * 1024 * 1024 + 1), set()).erro)

    def test_arquivo_que_nao_e_extrato(self):
        p = preparar(self.api, "extrato_banco", "a.csv", b"a;b\n1;2\n", set())
        self.assertIsNotNone(p.erro)
        self.assertFalse(p.pode_confirmar)

    def test_confirmar_envia_original_e_grava_tudo_de_uma_vez(self):
        p = preparar(self.api, "extrato_banco", "Extrato Nov 2026.csv", CSV, set())
        self.http.respostas[("POST", "/rpc/importar_arquivo")] = Resp(200, "id-importacao")
        resultado = confirmar(self.api, p, CONTAS)
        self.assertEqual(resultado, "id-importacao")
        metodos = [(m, u) for m, u, _ in self.http.chamadas if "/storage/" in u or "importar_arquivo" in u]
        self.assertIn("/storage/", metodos[0][1])          # original primeiro
        corpo = [kw for m, u, kw in self.http.chamadas if "importar_arquivo" in u][0]["json"]
        arq, linhas = corpo["p_arquivo"], corpo["p_linhas"]
        self.assertEqual(arq["conta_id"], "c1")
        self.assertEqual((arq["qtd_lidas"], arq["qtd_importadas"], arq["qtd_ignoradas"], arq["qtd_erros"]), (2, 2, 0, 0))
        self.assertEqual(arq["periodo_inicio"], "2026-11-01")
        self.assertEqual(len(linhas), 2)
        self.assertNotIn(" ", arq["storage_path"])
        self.assertNotIn("1", [l["dados"].get("conta") for l in linhas])

    def test_conta_pessoal_usa_a_conta_de_passagem(self):
        p = preparar(self.api, "extrato_conta_passagem", "p.csv", CSV, set())
        self.http.respostas[("POST", "/rpc/importar_arquivo")] = Resp(200, "x")
        confirmar(self.api, p, CONTAS)
        corpo = [kw for m, u, kw in self.http.chamadas if "importar_arquivo" in u][0]["json"]
        self.assertEqual(corpo["p_arquivo"]["conta_id"], "c2")

    def test_nao_confirma_se_nao_pode(self):
        p = preparar(self.api, "extrato_banco", "a.csv", b"", set())
        with self.assertRaises(ErroApi):
            confirmar(self.api, p, CONTAS)


class TestFormatacao(unittest.TestCase):
    def test_moeda_e_data(self):
        self.assertEqual(brl("1234.5"), "R$ 1.234,50")
        self.assertEqual(brl("-691.82"), "-R$ 691,82")
        self.assertEqual(brl("0"), "R$ 0,00")
        self.assertEqual(data_br("2026-11-01"), "01/11/2026")

    def test_fontes_cadastradas(self):
        self.assertEqual(set(FONTES), {"extrato_banco", "extrato_conta_passagem", "brendi_pedidos", "ifood_pedidos", "food99_pedidos", "mercado_pago", "brendi_extrato"})


if __name__ == "__main__":
    unittest.main()
