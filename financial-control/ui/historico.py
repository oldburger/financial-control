import streamlit as st

from core.formatacao import data_br, data_hora_br
from core.servico_importacao import FONTES

STATUS = {"confirmada": "Confirmada", "erro": "Erro", "estornada": "Estornada"}


def pagina_historico(api, perfil) -> None:
    st.header("Histórico de importações")
    arquivos = api.listar_arquivos()
    if not arquivos:
        st.info("Nenhum arquivo foi importado ainda.")
        return
    nomes = api.nomes_usuarios()
    linhas = [{
        "Data e hora": data_hora_br(a["importado_em"]),
        "Origem": FONTES.get(a["fonte"], {}).get("rotulo", a["fonte"]),
        "Arquivo": a["nome_original"],
        "Período": f"{data_br(a['periodo_inicio'])} a {data_br(a['periodo_fim'])}",
        "Lidas": a["qtd_lidas"],
        "Importadas": a["qtd_importadas"],
        "Ignoradas": a["qtd_ignoradas"],
        "Erros": a["qtd_erros"],
        "Situação": STATUS.get(a["status"], a["status"]),
        "Responsável": nomes.get(a["importado_por"], "—"),
    } for a in arquivos]
    st.dataframe(linhas, hide_index=True)
