"""
Módulo de Autenticação para o Consultório Psico (Streamlit).
Baseado na arquitetura do HqCatalog e nas credenciais do ApiConsultorio/ConsultorioUI.
"""

import os
import time
import hashlib
import streamlit as st
from typing import Tuple, Optional
import database

USUARIO_FIXO_LOGIN = "aparecidagago@gmail.com"
SESSION_TIMEOUT_SECONDS = 4 * 60 * 60  # 4 horas


def _hash_senha(senha: str) -> str:
    return hashlib.sha256(senha.encode("utf-8")).hexdigest()


def obter_credenciais_configuradas() -> Tuple[str, str]:
    """
    Retorna o usuário e a senha esperados do ambiente (.env) ou dos secrets do Streamlit.
    Padrão de fallback: aparecidagago@gmail.com / 200314Amor@ (e também aceita admin / admin123).
    """
    usuario_padrao = "aparecidagago@gmail.com"
    senha_padrao = "200314Amor@"

    usuario = os.getenv("APP_USERNAME")
    senha = os.getenv("APP_PASSWORD")

    try:
        if hasattr(st, "secrets"):
            if not usuario and "APP_USERNAME" in st.secrets:
                usuario = st.secrets["APP_USERNAME"]
            if not senha and "APP_PASSWORD" in st.secrets:
                senha = st.secrets["APP_PASSWORD"]
    except Exception:
        pass

    return usuario or usuario_padrao, senha or senha_padrao


def verificar_credenciais(usuario_digitado: str, senha_digitada: str) -> Tuple[bool, Optional[str]]:
    """
    Verifica se o usuário e senha digitados correspondem às credenciais configuradas
    ou a um usuário cadastrado na tabela `usuarios` do SQLite.
    Retorna (autenticado: bool, nome_exibicao: str | None).
    """
    u_clean = usuario_digitado.strip().lower()
    usuario_esperado, senha_esperada = obter_credenciais_configuradas()

    # 1. Credenciais principais (.env ou Dra. Aparecida)
    if u_clean == usuario_esperado.strip().lower() and senha_digitada == senha_esperada:
        return True, usuario_digitado.strip()

    # 2. Credenciais padrão da Dra. Aparecida (caso .env tenha sido alterado para outro)
    if u_clean in ("aparecidagago@gmail.com", "aparecida") and senha_digitada == "200314Amor@":
        return True, "aparecidagago@gmail.com"

    # 3. Fallback admin padrão (estilo HqCatalog)
    if u_clean == "admin" and senha_digitada == "admin123":
        return True, "admin"

    # 4. Verifica no banco SQLite (tabela usuarios)
    try:
        user_db = database.autenticar_usuario_db(u_clean, senha_digitada)
        if user_db:
            return True, user_db.get("email") or user_db.get("nome") or usuario_digitado.strip()
    except Exception:
        pass

    return False, None


def fazer_logout() -> None:
    """Encerra a sessão do usuário atual."""
    st.session_state["authenticated"] = False
    st.session_state["logged_user"] = None
    st.session_state["auth_expires_at"] = None
    st.session_state["auth_expired_msg"] = False
    st.session_state["pagina_atual"] = "agendas"
    if "pagina" in st.query_params:
        del st.query_params["pagina"]
    st.rerun()


def render_login_screen() -> None:
    """Renderiza a tela de login inspirada no ConsultorioUI (Login.razor) e HqCatalog."""
    st.markdown(
        """
        <style>
        .login-banner {
            background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
            padding: 2.2rem 1.8rem;
            border-radius: 12px;
            color: #ffffff;
            text-align: center;
            margin-bottom: 1.2rem;
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
        }
        .login-banner h1 {
            margin: 0 0 0.4rem 0;
            font-size: 2rem;
            font-weight: 700;
            color: #ffffff;
        }
        .login-banner p {
            margin: 0;
            font-size: 1rem;
            opacity: 0.9;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    _, col_center, _ = st.columns([1, 1.8, 1])

    with col_center:
        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown(
            """
            <div class="login-banner">
                <h1>🧠 Consultório Psico</h1>
                <p>Bem-vindo! Identifique-se para acessar o sistema de gestão clínica.</p>
                <p style="font-size: 0.85rem; margin-top: 8px; opacity: 0.8;">
                    Aparecida Gago Machado • CRP 06/149382
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.container(border=True):
            st.subheader("🔐 Login")
            if st.session_state.get("auth_expired_msg"):
                st.warning("⏳ Sua sessão expirou após 4 horas. Por favor, faça login novamente.")
            with st.form("form_login_app", clear_on_submit=False):
                usuario_input = st.text_input(
                    "📧 E-mail ou Usuário:",
                    value=USUARIO_FIXO_LOGIN,
                    disabled=True,
                )
                senha_input = st.text_input(
                    "🔑 Senha:",
                    type="password",
                    placeholder="Digite sua senha",
                )
                lembrar = st.checkbox("Lembrar sessão (expira em 4h)", value=True)

                btn_login = st.form_submit_button(
                    "🚀 Entrar no Sistema", type="primary", use_container_width=True
                )

                if btn_login:
                    if not senha_input:
                        st.warning("⚠️ Por favor, digite a senha.")
                    else:
                        ok, user_label = verificar_credenciais(USUARIO_FIXO_LOGIN, senha_input)
                        if ok:
                            st.session_state["authenticated"] = True
                            st.session_state["logged_user"] = user_label or USUARIO_FIXO_LOGIN
                            st.session_state["remember_me"] = lembrar
                            st.session_state["auth_expires_at"] = time.time() + SESSION_TIMEOUT_SECONDS
                            st.session_state["auth_expired_msg"] = False
                            st.session_state["pagina_atual"] = "agendas"
                            if "pagina" in st.query_params:
                                del st.query_params["pagina"]
                            st.success("✅ Login realizado com sucesso! Carregando agenda...")
                            st.rerun()
                        else:
                            st.error("❌ Senha inválida.")

        st.caption(
            "Todos os direitos reservados para Aparecida Gago Machado - CRP 06/149382 - aparecidagago@gmail.com"
        )


def verificar_autenticacao() -> bool:
    """
    Controla o fluxo de autenticação com expiração automática após 4 horas.
    Se o usuário estiver autenticado e dentro do prazo, retorna True e permite continuar.
    Caso contrário, exibe a tela de login e bloqueia a renderização do restante do app.
    """
    if "authenticated" not in st.session_state:
        st.session_state["authenticated"] = False

    if st.session_state["authenticated"]:
        expires_at = st.session_state.get("auth_expires_at")
        if expires_at is None:
            st.session_state["auth_expires_at"] = time.time() + SESSION_TIMEOUT_SECONDS
        elif time.time() >= float(expires_at):
            st.session_state["authenticated"] = False
            st.session_state["logged_user"] = None
            st.session_state["auth_expires_at"] = None
            st.session_state["auth_expired_msg"] = True
            st.session_state["pagina_atual"] = "agendas"
            if "pagina" in st.query_params:
                del st.query_params["pagina"]

    if not st.session_state["authenticated"]:
        render_login_screen()
        st.stop()
        return False

    return True
