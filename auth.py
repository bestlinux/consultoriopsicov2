"""
Módulo de Autenticação para o Consultório Psico (Streamlit).

A credencial de acesso é lida apenas de variável de ambiente ou dos
secrets do Streamlit. Não há senha padrão nem conta de fallback no código:
sem ``APP_PASSWORD`` configurado, o login falha fechado.
"""

import hmac
import time
import streamlit as st
from typing import Tuple, Optional

from config import get_secret

USUARIO_FIXO_LOGIN = "aparecidagago@gmail.com"
SESSION_TIMEOUT_SECONDS = 4 * 60 * 60  # 4 horas


def obter_credenciais_configuradas() -> Optional[Tuple[str, str]]:
    """
    Retorna (usuário, senha) configurados, ou None se a senha não estiver
    configurada. ``APP_USERNAME`` é opcional (a tela usa o usuário fixo);
    ``APP_PASSWORD`` é obrigatória e nunca tem valor padrão.
    """
    senha = get_secret("APP_PASSWORD")
    if not senha:
        return None
    usuario = get_secret("APP_USERNAME") or USUARIO_FIXO_LOGIN
    return usuario, senha


def verificar_credenciais(usuario_digitado: str, senha_digitada: str) -> Tuple[bool, Optional[str]]:
    """
    Verifica as credenciais somente contra a configuração
    (ambiente/secrets). Sem configuração, recusa o acesso.
    Retorna (autenticado: bool, nome_exibicao: str | None).
    """
    configuradas = obter_credenciais_configuradas()
    if configuradas is None:
        return False, None

    usuario_esperado, senha_esperada = configuradas
    usuario_ok = hmac.compare_digest(
        usuario_digitado.strip().lower(), usuario_esperado.strip().lower()
    )
    senha_ok = hmac.compare_digest(senha_digitada, senha_esperada)
    if usuario_ok and senha_ok:
        return True, usuario_esperado.strip()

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
    if obter_credenciais_configuradas() is None:
        st.error(
            "⚠️ Configuração ausente: defina APP_PASSWORD nas variáveis de "
            "ambiente ou nos secrets do Streamlit para liberar o acesso."
        )
        return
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
