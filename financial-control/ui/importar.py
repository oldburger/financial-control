import streamlit as st

from core.formatacao import brl, data_br
from core.servico_importacao import FONTES, confirmar, preparar
from core.supabase_api import ErroApi


def _chaves(api, fonte: str) -> set[str]:
    cache = st.session_state.setdefault("_chaves", {})
    if fonte not in cache:
        cache[fonte] = api.chaves_existentes(fonte)
    return cache[fonte]


def pagina_importar(api, perfil) -> None:
    st.header("Importar arquivos")

    sucesso = st.session_state.pop("_sucesso_importacao", None)
    if sucesso:
        st.success(sucesso)

    rotulos = {k: v["rotulo"] for k, v in FONTES.items()}
    fonte = st.selectbox("Origem do arquivo", list(rotulos), format_func=rotulos.get)
    versao = st.session_state.get("_versao_upload", 0)
    extensoes = [e.lstrip(".") for e in FONTES[fonte]["extensoes"]]
    arquivos = st.file_uploader(
        "Selecione um ou mais arquivos (" + ", ".join(e.upper() for e in extensoes) + ")",
        type=extensoes, accept_multiple_files=True,
        key=f"upload_{fonte}_{versao}",
    )
    if not arquivos:
        st.caption("Nada será gravado antes da sua confirmação. Você verá uma prévia de cada arquivo.")
        return

    try:
        chaves = _chaves(api, fonte)
        contas = api.contas()
        for indice, arquivo in enumerate(arquivos):
            preparo = preparar(api, fonte, arquivo.name, arquivo.getvalue(), chaves)
            with st.container(border=True):
                st.subheader(arquivo.name)
                _mostrar_preparo(api, preparo, contas, indice, fonte)
    except ErroApi as erro:
        st.error(erro.mensagem)


def _mostrar_preparo(api, preparo, contas, indice: int, fonte: str) -> None:
    if preparo.erro:
        st.error(preparo.erro)
        return
    if preparo.arquivo_existente:
        st.warning("Este arquivo já foi importado (mesmo conteúdo). Nada será gravado.")
        return

    previa, res = preparo.previa, preparo.resultado
    if preparo.layout_alterado:
        st.warning("O formato das colunas é diferente do usado nas importações anteriores. "
                   "Confira a prévia com atenção.")
    for aviso in previa.avisos:
        st.warning(aviso)

    st.write(f"Período do arquivo: **{data_br(res.periodo_inicio.isoformat())} a {data_br(res.periodo_fim.isoformat())}**")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Linhas lidas", previa.qtd_lidas)
    c2.metric("Serão importadas", len(previa.novas))
    c3.metric("Já existiam (ignoradas)", len(previa.duplicadas))
    c4.metric("Com erro", len(previa.erros))

    if previa.erros:
        with st.expander("Ver linhas com erro"):
            st.dataframe([{"Linha": e.numero_linha, "Problema": e.mensagem, "Conteúdo": e.conteudo}
                          for e in previa.erros], hide_index=True)

    if previa.novas:
        with st.expander("Ver prévia das linhas que serão importadas", expanded=True):
            st.dataframe([{
                "Data": data_br(l.dados["data"]),
                "Histórico": l.dados["historico"],
                "Descrição": l.dados["descricao"],
                "Valor": brl(l.dados["valor"]),
                "Saldo": brl(l.dados["saldo"]),
            } for l in previa.novas], hide_index=True)
    else:
        st.info("Todas as linhas deste arquivo já estão no sistema. Nada a importar.")
        return

    if st.button(f"Confirmar importação de {len(previa.novas)} linhas", key=f"ok_{fonte}_{indice}_{preparo.hash_sha256[:8]}"):
        try:
            confirmar(api, preparo, contas)
        except ErroApi as erro:
            st.error(erro.mensagem)
            return
        st.session_state.get("_chaves", {}).pop(fonte, None)
        st.session_state["_versao_upload"] = st.session_state.get("_versao_upload", 0) + 1
        st.session_state["_sucesso_importacao"] = (
            f"Importação concluída: {len(previa.novas)} linhas gravadas de “{preparo.nome}”.")
        st.rerun()
