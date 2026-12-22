import streamlit as st

from core.formatacao import data_hora_br


def pagina_inicio(api, perfil) -> None:
    st.header("Início")
    arquivos = [a for a in api.listar_arquivos() if a["status"] == "confirmada"]
    col1, col2, col3 = st.columns(3)
    col1.metric("Arquivos importados", len(arquivos))
    col2.metric("Linhas gravadas", sum(a["qtd_importadas"] for a in arquivos))
    col3.metric("Última importação", data_hora_br(arquivos[0]["importado_em"]) if arquivos else "—")
    st.info("Os painéis financeiros (vendas, conciliações, fluxo de caixa e DRE) "
            "serão adicionados nas próximas fases, conforme as importações forem validadas.")
