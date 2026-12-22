import streamlit as st

from core.supabase_api import ErroApi


def tela_login(api) -> None:
    st.title("THE OLD BURGER")
    st.subheader("FINANCIAL CONTROL")
    st.write("")
    with st.form("login"):
        email = st.text_input("E-mail")
        senha = st.text_input("Senha", type="password")
        enviar = st.form_submit_button("Entrar")
    if not enviar:
        return
    if not email or not senha:
        st.error("Informe e-mail e senha.")
        return
    try:
        api.entrar(email, senha)
        perfil = api.perfil_atual()
    except ErroApi as erro:
        api.sair()
        st.error(erro.mensagem)
        return
    if perfil is None:
        api.sair()
        st.error("Seu usuário ainda não tem um perfil ativo. Fale com o administrador.")
        return
    st.session_state["perfil"] = perfil
    st.rerun()
