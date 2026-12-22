"""THE OLD BURGER | FINANCIAL CONTROL — ponto de entrada do aplicativo."""
import streamlit as st

from core.supabase_api import ErroApi, SupabaseApi
from ui.historico import pagina_historico
from ui.importar import pagina_importar
from ui.inicio import pagina_inicio
from ui.login import tela_login

st.set_page_config(page_title="The Old Burger | Financial Control", layout="wide")
st.markdown(
    "<style>h1{letter-spacing:.06em;font-weight:800}"
    "[data-testid='stSidebar']{border-right:1px solid #111}</style>",
    unsafe_allow_html=True,
)

PAGINAS = {
    "Início": pagina_inicio,
    "Importar arquivos": pagina_importar,
    "Histórico de importações": pagina_historico,
}


def obter_api() -> SupabaseApi:
    if "api" not in st.session_state:
        try:
            cfg = st.secrets["supabase"]
            st.session_state["api"] = SupabaseApi(cfg["url"], cfg["publishable_key"])
        except (KeyError, FileNotFoundError):
            st.error("Configuração ausente: defina [supabase] url e publishable_key nos Secrets do aplicativo.")
            st.stop()
    return st.session_state["api"]


api = obter_api()

if not api.logado or "perfil" not in st.session_state:
    tela_login(api)
    st.stop()

perfil = st.session_state["perfil"]

with st.sidebar:
    st.markdown("### THE OLD BURGER\nFINANCIAL CONTROL")
    st.caption(f"{perfil['nome']} · {perfil['papel'].capitalize()}")
    escolha = st.radio("Menu", list(PAGINAS), label_visibility="collapsed")
    if st.button("Sair"):
        api.sair()
        st.session_state.clear()
        st.rerun()

try:
    PAGINAS[escolha](api, perfil)
except ErroApi as erro:
    if "sessão expirou" in erro.mensagem.lower():
        api.sair()
        st.session_state.clear()
        st.warning(erro.mensagem)
        st.rerun()
    st.error(erro.mensagem)
