"""Leitura centralizada de configuração sensível.

Segredos são lidos apenas de variáveis de ambiente ou de ``st.secrets``.
Nenhum valor real deve ser versionado neste repositório.
"""

import os
from typing import Iterable, Optional


def get_secret(nome: str, aliases: Iterable[str] = ()) -> Optional[str]:
    """Retorna o primeiro valor configurado para ``nome``/aliases, ou None."""
    nomes = (nome, *tuple(aliases))

    for chave in nomes:
        valor = os.getenv(chave)
        if valor:
            return valor

    try:
        import streamlit as st

        secrets = st.secrets
        for chave in nomes:
            if chave in secrets:
                valor = secrets[chave]
                if valor:
                    return str(valor)
    except Exception:
        # Fora do Streamlit (testes/scripts) ou sem secrets.toml: sem fallback.
        pass

    return None


def require_secret(nome: str, aliases: Iterable[str] = ()) -> str:
    """Retorna um secret obrigatório ou falha fechado com erro claro."""
    valor = get_secret(nome, aliases)
    if not valor:
        raise RuntimeError(
            f"Configuração ausente: defina {nome} nas variáveis de ambiente "
            "ou nos secrets do Streamlit."
        )
    return valor
