"""
Módulo de Autenticação para o Consultório Psico (Streamlit).
Fail-closed: exige APP_PASSWORD configurada em ambiente ou st.secrets, sem senhas hardcoded.
"""

import hmac
import time
from typing import Optional, Tuple

import streamlit as st

import config

SESSION_TIMEOUT_SECONDS = 4 * 60 * 60  # 4 horas


def obter_usuario_login() -> str:
    """Retorna o usuário fixado para exibição/login na tela de autenticação."""
    return config.get_app_username()


def obter_credenciais_configuradas() -> Tuple[str, Optional[str]]:
    """
    Retorna (usuario, senha) lidos de variáveis de ambiente ou st.secrets.
    Sem fallback de senha embutida: retorna None se APP_PASSWORD não estiver configurada.
    """
    return config.get_app_username(), config.get_app_password()


def autenticacao_configurada() -> bool:
    """Indica se APP_PASSWORD está configurada corretamente."""
    _, senha = obter_credenciais_configuradas()
    return bool(senha)


def verificar_credenciais(usuario_digitado: str, senha_digitada: str) -> Tuple[bool, Optional[str]]:
    """
    Verifica credenciais em tempo constante contra APP_USERNAME / APP_PASSWORD configurados.
    Falha fechado (retorna False) se APP_PASSWORD não estiver configurada.
    """
    usuario_esperado, senha_esperada = obter_credenciais_configuradas()
    if not senha_esperada:
        return False, None

    if not usuario_digitado or not senha_digitada:
        return False, None

    u_clean = usuario_digitado.strip().lower()
    u_expected = usuario_esperado.strip().lower()

    usuario_ok = hmac.compare_digest(u_clean.encode("utf-8"), u_expected.encode("utf-8"))
    senha_ok = hmac.compare_digest(senha_digitada.encode("utf-8"), senha_esperada.encode("utf-8"))

    if usuario_ok and senha_ok:
        return True, usuario_esperado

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
    """Renderiza a tela de login com usuário fixado e falha fechada sem APP_PASSWORD."""
    usuario_fixo = obter_usuario_login()
    configurado = autenticacao_configurada()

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
            if not configurado:
                st.error(
                    "🔒 Sistema indisponível por configuração de segurança: "
                    "defina `APP_PASSWORD` nas variáveis de ambiente (`.env`) ou em `st.secrets`."
                )
            elif st.session_state.get("auth_expired_msg"):
                st.warning("⏳ Sua sessão expirou após 4 horas. Por favor, faça login novamente.")

            with st.form("form_login_app", clear_on_submit=False):
                st.text_input(
                    "📧 E-mail ou Usuário:",
                    value=usuario_fixo,
                    disabled=True,
                )
                senha_input = st.text_input(
                    "🔑 Senha:",
                    type="password",
                    placeholder="Digite sua senha",
                    disabled=not configurado,
                )
                lembrar = st.checkbox(
                    "Lembrar sessão (expira em 4h)",
                    value=True,
                    disabled=not configurado,
                )

                btn_login = st.form_submit_button(
                    "🚀 Entrar no Sistema",
                    type="primary",
                    use_container_width=True,
                    disabled=not configurado,
                )

                if btn_login:
                    if not configurado:
                        st.error("❌ APP_PASSWORD não configurada.")
                    elif not senha_input:
                        st.warning("⚠️ Por favor, digite a senha.")
                    else:
                        ok, user_label = verificar_credenciais(usuario_fixo, senha_input)
                        if ok:
                            st.session_state["authenticated"] = True
                            st.session_state["logged_user"] = user_label or usuario_fixo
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
    Falha fechado se APP_PASSWORD não estiver configurada.
    """
    if "authenticated" not in st.session_state:
        st.session_state["authenticated"] = False

    if not autenticacao_configurada():
        st.session_state["authenticated"] = False
        st.session_state["logged_user"] = None
        st.session_state["auth_expires_at"] = None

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
