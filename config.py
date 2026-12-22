"""
Módulo centralizado de configuração e leitura de segredos do Consultório Psico.
Lê exclusivamente de variáveis de ambiente (.env) ou st.secrets, sem segredos embutidos no código.
"""

import os
from typing import Any, Dict, Optional, Sequence, Tuple

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DEFAULT_DISPLAY_USERNAME = "aparecidagago@gmail.com"


def _ler_st_secret(chave: str) -> Optional[str]:
    """Tenta ler uma chave de st.secrets sem falhar caso o Streamlit não esteja configurado."""
    try:
        import streamlit as st
        if hasattr(st, "secrets") and chave in st.secrets:
            val = st.secrets[chave]
            if val is not None:
                s = str(val).strip()
                if s:
                    return s
    except Exception:
        pass
    return None


def get_config(
    chave: str,
    aliases: Sequence[str] = (),
    default: Optional[str] = None,
) -> Optional[str]:
    """
    Recupera uma configuração a partir de os.environ (prioridade) ou st.secrets.
    Nunca retorna string vazia; se ausente, retorna `default`.
    """
    chaves = (chave, *aliases)
    for k in chaves:
        val_env = os.getenv(k)
        if val_env is not None and val_env.strip():
            return val_env.strip()

    for k in chaves:
        val_sec = _ler_st_secret(k)
        if val_sec:
            return val_sec

    return default


def is_local_db_enabled() -> bool:
    """Retorna True somente quando o modo SQLite local é habilitado explicitamente."""
    val = get_config("USE_LOCAL_DB", default="false")
    return str(val or "false").strip().lower() in ("true", "1", "yes", "sim")


def get_db_path() -> str:
    """Caminho padrão do arquivo SQLite local."""
    return get_config("DB_PATH", default="consultorio.db") or "consultorio.db"


def get_app_username() -> str:
    """Retorna o identificador de usuário para login (não é segredo)."""
    return get_config("APP_USERNAME", default=DEFAULT_DISPLAY_USERNAME) or DEFAULT_DISPLAY_USERNAME


def get_app_password() -> Optional[str]:
    """Retorna a senha configurada da aplicação. Sem fallback hardcoded (falha fechada)."""
    return get_config("APP_PASSWORD", default=None)


def get_turso_config(ignorar_flag_local: bool = False) -> Tuple[Optional[str], Optional[str]]:
    """
    Retorna (url, token) do Turso Cloud configurados no ambiente ou st.secrets.
    Sem valores padrão hardcoded.
    """
    if not ignorar_flag_local and is_local_db_enabled():
        return None, None

    url = get_config("TURSO_DATABASE_URL", aliases=("TURSO_DB_URL",), default=None)
    token = get_config("TURSO_AUTH_TOKEN", aliases=("TURSO_TOKEN",), default=None)
    return url, token


def get_whereby_room_url() -> Optional[str]:
    """Retorna o link da sala Whereby configurado no ambiente/secrets (sem URL pessoal embutida)."""
    return get_config("WHEREBY_ROOM_URL", aliases=("WHEREBY_URL",), default=None)


def get_smtp_config() -> Dict[str, Any]:
    """Retorna configurações de SMTP a partir do ambiente/secrets."""
    porta_raw = get_config("SMTP_PORT", default="587") or "587"
    try:
        porta = int(porta_raw)
    except ValueError:
        porta = 587

    return {
        "host": get_config("SMTP_HOST", default="smtp.gmail.com") or "smtp.gmail.com",
        "port": porta,
        "user": get_config("SMTP_USER", default=get_app_username()) or get_app_username(),
        "password": get_config("SMTP_PASSWORD", default=None) or "",
    }


def get_admin_bootstrap_config() -> Tuple[Optional[str], Optional[str], str]:
    """
    Retorna (email, senha, nome) apenas se o bootstrap de usuário estiver configurado explicitamente.
    """
    email = get_config("ADMIN_EMAIL", default=None)
    senha = get_config("ADMIN_PASSWORD", default=None)
    nome = get_config("ADMIN_NAME", default="Aparecida Gago Machado") or "Aparecida Gago Machado"
    return email, senha, nome
