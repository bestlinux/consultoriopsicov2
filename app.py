"""
Consultório Psico - Sistema de Gestão Clínica em Streamlit + SQLite
Convertido a partir de ApiConsultorio (.NET) e ConsultorioUI (Blazor)
seguindo o padrão arquitetural e visual do HqCatalog.

Profissional Responsável: Aparecida Gago Machado - CRP 06/149382 - aparecidagago@gmail.com
"""

import calendar
import importlib
import os
import re
from datetime import datetime, date, time as dt_time, timedelta
from typing import Dict, Any, List, Optional

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

import config
importlib.reload(config)
import database
importlib.reload(database)
import auth
importlib.reload(auth)
import email_service
importlib.reload(email_service)

# ---------------------------------------------------------------------------
# CONFIGURAÇÃO DA PÁGINA STREAMLIT
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Consultório Psico | Aparecida Gago Machado",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# ESTILOS CSS GLOBAIS (Inspirados no tema software-dark do ConsultorioUI + HqCatalog)
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    /* Badges de status e categorias */
    .badge-status {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        color: #ffffff;
    }
    .badge-verde { background-color: #16a34a; }
    .badge-vermelho { background-color: #dc2626; }
    .badge-amarelo { background-color: #ca8a04; color: #fff; }
    .badge-salmao { background-color: #ff6347; }
    .badge-azul { background-color: #1e3a8a; }
    .badge-rosa { background-color: #db2777; }
    .badge-discreto {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 500;
        color: #cbd5e1;
        background-color: rgba(148, 163, 184, 0.16);
        border: 1px solid rgba(148, 163, 184, 0.35);
    }

    /* Cards de compromissos no calendário */
    .ag-card {
        border-radius: 8px;
        padding: 6px 10px;
        margin-bottom: 6px;
        font-size: 0.82rem;
        color: #ffffff;
        box-shadow: 0 2px 5px rgba(0,0,0,0.25);
        border-left: 4px solid rgba(255,255,255,0.6);
    }
    .ag-card-atendido { background: rgba(22, 163, 74, 0.88); }
    .ag-card-faltou { background: rgba(220, 38, 38, 0.88); }
    .ag-card-desmarcado { background: rgba(202, 138, 4, 0.90); }
    .ag-card-pendente { background: rgba(255, 99, 71, 0.78); }
    .ag-card-pessoal { background: rgb(0, 24, 117); }
    .ag-card-aniversario { background: rgba(219, 39, 119, 0.85); }
    .ag-card-livre {
        background: rgba(16, 185, 129, 0.14);
        border: 1px dashed rgba(16, 185, 129, 0.65);
        border-left: 4px solid #10b981;
        color: #a7f3d0;
    }

    /* Rodapé fixo institucional */
    .rodape-institucional {
        margin-top: 2.5rem;
        padding-top: 1rem;
        border-top: 1px solid rgba(250, 250, 250, 0.12);
        text-align: center;
        font-size: 0.85rem;
        color: #9ca3af;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# SEGURANÇA: VERIFICAÇÃO DE LOGIN
# ---------------------------------------------------------------------------
auth.verificar_autenticacao()

# Inicializa o banco de dados na primeira execução da sessão (falha fechado se não configurado)
if "db_migrado_v3" not in st.session_state:
    try:
        database.init_db()
    except database.DatabaseConfigError as ex_db:
        st.error(f"🔒 {ex_db}")
        st.stop()
    st.session_state["db_inicializado"] = True
    st.session_state["db_migrado_v3"] = True

# Sincroniza página atual com query_params (padrão: Agenda)
if "pagina_atual" not in st.session_state:
    pag_qp = st.query_params.get("pagina", "agendas")
    st.session_state["pagina_atual"] = pag_qp if pag_qp in ("alertas", "agendas", "pacientes", "pagamentos", "prontuarios", "home") else "agendas"


# ---------------------------------------------------------------------------
# FUNÇÕES UTILITÁRIAS DE FORMATAÇÃO E MÁSCARAS
# ---------------------------------------------------------------------------
def formatar_moeda(valor: Any) -> str:
    try:
        v = float(valor or 0.0)
    except (ValueError, TypeError):
        v = 0.0
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_cpf(cpf: Optional[str]) -> str:
    digs = "".join(c for c in str(cpf or "") if c.isdigit())
    if len(digs) == 11:
        return f"{digs[:3]}.{digs[3:6]}.{digs[6:9]}-{digs[9:]}"
    return str(cpf or "")


def formatar_telefone(tel: Optional[str]) -> str:
    digs = "".join(c for c in str(tel or "") if c.isdigit())
    if len(digs) == 11:
        return f"({digs[:2]}) {digs[2:7]}-{digs[7:]}"
    elif len(digs) == 10:
        return f"({digs[:2]}) {digs[2:6]}-{digs[6:]}"
    return str(tel or "")


def formatar_cep(cep: Optional[str]) -> str:
    digs = "".join(c for c in str(cep or "") if c.isdigit())
    if len(digs) == 8:
        return f"{digs[:5]}-{digs[5:]}"
    return str(cep or "")


def formatar_data_br(dt_str: Optional[str]) -> str:
    if not dt_str:
        return ""
    s = str(dt_str)[:10]
    try:
        return datetime.strptime(s, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return str(dt_str)


def formatar_datahora_br(dt_str: Optional[str]) -> str:
    if not dt_str:
        return ""
    s = str(dt_str).replace("T", " ")[:16]
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M").strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return str(dt_str)


def navegar_para(nome_pagina: str) -> None:
    st.session_state["pagina_atual"] = nome_pagina
    if nome_pagina == "agendas" and "pagina" in st.query_params:
        del st.query_params["pagina"]
    elif nome_pagina != "agendas":
        st.query_params["pagina"] = nome_pagina
    st.rerun()


def classe_css_agendamento(ag: Dict[str, Any]) -> str:
    if ag.get("tipo_consulta") == 4:
        return "ag-card ag-card-aniversario"
    if ag.get("categoria_agendamento") is not None and not ag.get("paciente_id"):
        return "ag-card ag-card-pessoal"
    st_cons = int(ag.get("status_consulta") or 4)
    if st_cons == 1:
        return "ag-card ag-card-atendido"
    elif st_cons == 2:
        return "ag-card ag-card-faltou"
    elif st_cons == 3:
        return "ag-card ag-card-desmarcado"
    return "ag-card ag-card-pendente"


def icone_agendamento(ag: Dict[str, Any]) -> str:
    if ag.get("tipo_consulta") == 4:
        return "🎂"
    if ag.get("categoria_agendamento") is not None and not ag.get("paciente_id"):
        return "📌"
    st_cons = int(ag.get("status_consulta") or 4)
    if st_cons == 1:
        return "✅"
    elif st_cons == 2:
        return "❌"
    elif st_cons == 3:
        return "⚠️"
    return "🗓️"


def calcular_horarios_livres(
    dia: date,
    ags_dia: List[Dict[str, Any]],
    hora_inicio: int = 8,
    hora_fim: int = 21,
) -> List[dt_time]:
    """Retorna os horários cheios (blocos de 1h) livres no dia, ignorando aniversários e consultas desmarcadas."""
    ocupados = []
    for ag in ags_dia:
        if ag.get("tipo_consulta") == 4:
            continue
        if ag.get("paciente_id") and int(ag.get("status_consulta") or 4) == 3:
            continue
        dt_i = database._parse_dt(ag.get("inicio_sessao"))
        dt_f = database._parse_dt(ag.get("fim_sessao"))
        if dt_f <= dt_i:
            dt_f = dt_i + timedelta(hours=1)
        ocupados.append((dt_i, dt_f))

    livres: List[dt_time] = []
    for h in range(hora_inicio, hora_fim + 1):
        slot_ini = datetime.combine(dia, dt_time(h, 0))
        slot_fim = slot_ini + timedelta(hours=1)
        if not any(ag_i < slot_fim and ag_f > slot_ini for ag_i, ag_f in ocupados):
            livres.append(dt_time(h, 0))
    return livres


# ---------------------------------------------------------------------------
# MODAIS (@st.dialog) DA AGENDA (INCLUIR / EDITAR PROFISSIONAL E PESSOAL)
# ---------------------------------------------------------------------------
@st.dialog("🗓️ Novo Agendamento na Agenda", width="large")
def modal_incluir_agendamento(data_padrao: Optional[date] = None, hora_inicio_padrao: Optional[dt_time] = None):
    dt_base = data_padrao or date.today()
    hr_ini_base = hora_inicio_padrao or dt_time(9, 0)
    dt_ini_full = datetime.combine(dt_base, hr_ini_base)
    dt_fim_full = dt_ini_full + timedelta(hours=1)

    st.markdown("##### Qual tipo de agendamento você deseja?")
    tipo_fluxo = st.radio(
        "Tipo de Agendamento:",
        options=["Profissional (Paciente)", "Pessoal"],
        horizontal=True,
        label_visibility="collapsed",
        key="dlg_inc_tipo_fluxo",
    )
    st.markdown("---")

    if tipo_fluxo == "Profissional (Paciente)":
        pacientes_ativos = database.listar_pacientes(apenas_ativos=True)
        if not pacientes_ativos:
            st.warning("⚠️ Nenhum paciente ativo cadastrado. Cadastre um paciente primeiro na aba **Pacientes**.")
            return

        mapa_pac = {f"{p['nome']} (ID: {p['id']})": p for p in pacientes_ativos}
        pac_chave = st.selectbox("👤 Paciente (Apenas Ativos):", options=list(mapa_pac.keys()), key="dlg_inc_pac")
        pac_sel = mapa_pac[pac_chave]

        col_tc, col_val = st.columns([2, 1])
        with col_tc:
            tipo_consulta = st.radio(
                "Tipo da Consulta:",
                options=[1, 2, 3],
                format_func=lambda x: database.TIPO_CONSULTA_MAP.get(x, ""),
                horizontal=True,
                index=0,
                key="dlg_inc_tipo_consulta",
            )
        with col_val:
            valor_padrao_pac = float(pac_sel.get("valor_sessao") or 0.0)
            if tipo_consulta != 3:
                valor_sessao = st.number_input(
                    "💰 Valor da Sessão (R$):",
                    min_value=0.0,
                    value=valor_padrao_pac,
                    step=10.0,
                    format="%.2f",
                    key="dlg_inc_valor_sessao",
                )
            else:
                st.info("ℹ️ Primeiro Atendimento (Isento)")
                valor_sessao = 0.0

        col_rec, col_qtd = st.columns([2, 1])
        with col_rec:
            tipo_recorrencia = st.radio(
                "🔁 Tipo da Recorrência:",
                options=[0, 5, 6],
                format_func=lambda x: database.TIPO_RECORRENCIA_MAP.get(x, "Nenhuma"),
                horizontal=True,
                index=0,
                key="dlg_inc_rec_prof",
            )
        with col_qtd:
            if tipo_recorrencia != 0:
                numero_recorrencias = st.number_input(
                    "Quantidade de recorrências:",
                    min_value=1,
                    max_value=104,
                    value=4,
                    step=1,
                    key="dlg_inc_qtd_prof",
                )
            else:
                numero_recorrencias = 1

        c_d1, c_h1, c_d2, c_h2 = st.columns(4)
        with c_d1:
            d_ini = st.date_input("📅 Data Início:", value=dt_ini_full.date(), format="DD/MM/YYYY", key="dlg_inc_dini_p")
        with c_h1:
            h_ini = st.time_input("⏰ Hora Início:", value=dt_ini_full.time(), step=timedelta(minutes=15), key="dlg_inc_hini_p")
        with c_d2:
            d_fim = st.date_input("📅 Data Fim:", value=dt_fim_full.date(), format="DD/MM/YYYY", key="dlg_inc_dfim_p")
        with c_h2:
            h_fim = st.time_input("⏰ Hora Fim:", value=dt_fim_full.time(), step=timedelta(minutes=15), key="dlg_inc_hfim_p")

        obs_prof = st.text_input("📝 Observações (opcional):", value="", key="dlg_inc_obs_p")
        enviar_email = st.checkbox("📧 Deseja enviar e-mail / gerar convite (.ics) para agendamento?", value=False, key="dlg_inc_email_p")

        c_btn1, c_btn2 = st.columns(2)
        with c_btn1:
            if st.button("💾 Salvar Agendamento", type="primary", use_container_width=True, key="btn_salvar_inc_prof"):
                dt_inicio_final = datetime.combine(d_ini, h_ini)
                dt_fim_final = datetime.combine(d_fim, h_fim)
                if dt_fim_final <= dt_inicio_final:
                    dt_fim_final = dt_inicio_final + timedelta(minutes=50)

                ids = database.criar_agendamento(
                    {
                        "paciente_id": pac_sel["id"],
                        "paciente_nome": pac_sel["nome"],
                        "cpf": pac_sel.get("cpf", ""),
                        "cpf_pagador": pac_sel.get("cpf_pagador", ""),
                        "tipo_consulta": tipo_consulta,
                        "status_consulta": 4,  # Não atendido
                        "valor_sessao": valor_sessao,
                        "inicio_sessao": dt_inicio_final,
                        "fim_sessao": dt_fim_final,
                        "observacoes": obs_prof,
                        "tipo_recorrencia": tipo_recorrencia,
                        "numero_recorrencias": int(numero_recorrencias),
                    }
                )

                if enviar_email:
                    enviado, msg_email, ics_str = email_service.enviar_email_agendamento(
                        paciente_nome=pac_sel["nome"],
                        paciente_email=pac_sel.get("email", ""),
                        inicio_sessao=dt_inicio_final,
                        fim_sessao=dt_fim_final,
                        tipo_recorrencia=tipo_recorrencia,
                        numero_recorrencias=int(numero_recorrencias),
                        tipo_consulta=tipo_consulta,
                    )
                    st.session_state["ultimo_ics_gerado"] = {
                        "paciente": pac_sel["nome"],
                        "conteudo": ics_str,
                        "mensagem": msg_email,
                        "enviado": enviado,
                    }

                st.toast(f"✅ {len(ids)} agendamento(s) criado(s) para {pac_sel['nome']}!", icon="🗓️")
                st.rerun()
        with c_btn2:
            if st.button("Cancelar", use_container_width=True, key="btn_cancel_inc_prof"):
                st.rerun()

    else:
        # Agendamento Pessoal
        categoria_id = st.selectbox(
            "📌 Categoria do Agendamento Pessoal:",
            options=list(database.CATEGORIA_PESSOAL_MAP.keys()),
            format_func=lambda k: database.CATEGORIA_PESSOAL_MAP[k],
            key="dlg_inc_cat_pessoal",
        )
        observacoes_pessoal = st.text_area("📝 Observação:", value="", height=90, key="dlg_inc_obs_pessoal")

        col_rec_p, col_qtd_p = st.columns([2, 1])
        with col_rec_p:
            tipo_recorrencia_p = st.radio(
                "🔁 Tipo da Recorrência:",
                options=[0, 5, 6],
                format_func=lambda x: database.TIPO_RECORRENCIA_MAP.get(x, "Nenhuma"),
                horizontal=True,
                index=0,
                key="dlg_inc_rec_pess",
            )
        with col_qtd_p:
            if tipo_recorrencia_p != 0:
                numero_recorrencias_p = st.number_input(
                    "Quantidade de recorrências:",
                    min_value=1,
                    max_value=104,
                    value=4,
                    step=1,
                    key="dlg_inc_qtd_pess",
                )
            else:
                numero_recorrencias_p = 1

        c_d1, c_h1, c_d2, c_h2 = st.columns(4)
        with c_d1:
            d_ini_p = st.date_input("📅 Data Início:", value=dt_ini_full.date(), format="DD/MM/YYYY", key="dlg_inc_dini_ps")
        with c_h1:
            h_ini_p = st.time_input("⏰ Hora Início:", value=dt_ini_full.time(), step=timedelta(minutes=15), key="dlg_inc_hini_ps")
        with c_d2:
            d_fim_p = st.date_input("📅 Data Fim:", value=dt_fim_full.date(), format="DD/MM/YYYY", key="dlg_inc_dfim_ps")
        with c_h2:
            h_fim_p = st.time_input("⏰ Hora Fim:", value=dt_fim_full.time(), step=timedelta(minutes=15), key="dlg_inc_hfim_ps")

        c_btn1, c_btn2 = st.columns(2)
        with c_btn1:
            if st.button("💾 Salvar Compromisso Pessoal", type="primary", use_container_width=True, key="btn_salvar_inc_pess"):
                dt_inicio_final = datetime.combine(d_ini_p, h_ini_p)
                dt_fim_final = datetime.combine(d_fim_p, h_fim_p)
                if dt_fim_final <= dt_inicio_final:
                    dt_fim_final = dt_inicio_final + timedelta(hours=1)

                ids = database.criar_agendamento(
                    {
                        "paciente_id": None,
                        "paciente_nome": "",
                        "categoria_agendamento": categoria_id,
                        "observacoes": observacoes_pessoal,
                        "tipo_consulta": None,
                        "status_consulta": 4,
                        "valor_sessao": 0.0,
                        "inicio_sessao": dt_inicio_final,
                        "fim_sessao": dt_fim_final,
                        "tipo_recorrencia": tipo_recorrencia_p,
                        "numero_recorrencias": int(numero_recorrencias_p),
                    }
                )
                st.toast(f"✅ {len(ids)} compromisso(s) pessoal(is) criado(s)!", icon="📌")
                st.rerun()
        with c_btn2:
            if st.button("Cancelar", use_container_width=True, key="btn_cancel_inc_pess"):
                st.rerun()


@st.dialog("✏️ Editar Agendamento", width="large")
def modal_editar_agendamento(agendamento_id: int):
    ag = database.obter_agendamento_por_id(agendamento_id)
    if not ag:
        st.error("Agendamento não encontrado.")
        return

    dt_ini = database._parse_dt(ag.get("inicio_sessao"))
    dt_fim = database._parse_dt(ag.get("fim_sessao"))

    # Caso 1: Aniversário
    if ag.get("tipo_consulta") == 4:
        st.markdown(f"### 🎂 Aniversário de **{ag.get('paciente_nome')}**")
        st.info(f"📅 Data comemorativa: **{dt_ini.strftime('%d/%m/%Y')}** — Não esqueça de enviar os parabéns!")
        if st.button("Fechar", use_container_width=True):
            st.rerun()
        return

    # Caso 2: Agendamento Profissional (tem paciente_id)
    if ag.get("paciente_id"):
        c_ro1, c_ro2, c_ro3 = st.columns([2, 1, 1])
        with c_ro1:
            st.text_input("👤 Nome do Paciente:", value=ag.get("paciente_nome") or "", disabled=True)
        with c_ro2:
            st.text_input("🪪 CPF:", value=formatar_cpf(ag.get("cpf")), disabled=True)
        with c_ro3:
            st.text_input("🪪 CPF Pagador:", value=formatar_cpf(ag.get("cpf_pagador")), disabled=True)

        tc_atual = int(ag.get("tipo_consulta") or 1)
        if tc_atual not in (1, 2, 3):
            tc_atual = 1
        sc_atual = int(ag.get("status_consulta") or 4)
        if sc_atual not in (1, 2, 3, 4):
            sc_atual = 4

        col_tc, col_sc = st.columns(2)
        with col_tc:
            novo_tipo_consulta = st.radio(
                "Tipo da Consulta:",
                options=[1, 2, 3],
                index=[1, 2, 3].index(tc_atual),
                format_func=lambda x: database.TIPO_CONSULTA_MAP.get(x, ""),
                horizontal=True,
                key=f"edit_ag_tc_{agendamento_id}",
            )
        with col_sc:
            novo_status_consulta = st.radio(
                "Status da Consulta:",
                options=[1, 2, 3, 4],
                index=[1, 2, 3, 4].index(sc_atual),
                format_func=lambda x: database.STATUS_CONSULTA_MAP.get(x, ""),
                horizontal=True,
                key=f"edit_ag_sc_{agendamento_id}",
            )

        if novo_tipo_consulta != 3:
            novo_valor = st.number_input(
                "💰 Valor da Sessão (R$):",
                min_value=0.0,
                value=float(ag.get("valor_sessao") or 0.0),
                step=10.0,
                format="%.2f",
                key=f"edit_ag_val_{agendamento_id}",
            )
        else:
            st.info("ℹ️ Primeiro Atendimento (Isento de cobrança)")
            novo_valor = 0.0

        c_d1, c_h1, c_d2, c_h2 = st.columns(4)
        with c_d1:
            d_ini = st.date_input("📅 Data Início:", value=dt_ini.date(), format="DD/MM/YYYY", key=f"ed_dini_{agendamento_id}")
        with c_h1:
            h_ini = st.time_input("⏰ Hora Início:", value=dt_ini.time(), step=timedelta(minutes=15), key=f"ed_hini_{agendamento_id}")
        with c_d2:
            d_fim = st.date_input("📅 Data Fim:", value=dt_fim.date(), format="DD/MM/YYYY", key=f"ed_dfim_{agendamento_id}")
        with c_h2:
            h_fim = st.time_input("⏰ Hora Fim:", value=dt_fim.time(), step=timedelta(minutes=15), key=f"ed_hfim_{agendamento_id}")

        nova_obs = st.text_input("📝 Observações:", value=ag.get("observacoes") or "", key=f"ed_obs_{agendamento_id}")

        if novo_status_consulta in (1, 2) and sc_atual not in (1, 2) and novo_tipo_consulta != 3:
            st.caption(
                "💡 *Ao salvar como **Atendido** ou **Faltou**, um lançamento financeiro em aberto será gerado automaticamente em **Pagamentos**.*"
            )

        reg_vinculado = database.obter_registro_sessao_por_agendamento(agendamento_id)
        eh_falta_ou_canc = novo_status_consulta in (2, 3)
        if reg_vinculado:
            lbl_atalho_pront = (
                "📝 Abrir anotação de falta/cancelamento"
                if reg_vinculado.get("tipo_registro") == database.TIPO_REGISTRO_FALTA
                else "📋 Abrir registro desta sessão no Prontuário"
            )
        else:
            lbl_atalho_pront = (
                "📝 Anotar falta / cancelamento no Prontuário"
                if eh_falta_ou_canc
                else "📋 Registrar sessão curta no Prontuário"
            )

        if st.button(lbl_atalho_pront, use_container_width=True, key=f"btn_goto_pront_ag_{agendamento_id}"):
            st.session_state["prontuario_paciente_id"] = int(ag["paciente_id"])
            st.session_state["prontuario_secao_ativa"] = "Sessões"
            st.session_state["prontuario_agendamento_alvo_id"] = int(agendamento_id)
            st.session_state["prontuario_tipo_alvo"] = (
                database.TIPO_REGISTRO_FALTA if eh_falta_ou_canc else database.TIPO_REGISTRO_SESSAO
            )
            st.session_state["prontuario_registro_editar_id"] = int(reg_vinculado["id"]) if reg_vinculado else None
            st.session_state.pop("prontuario_sessao_ctx_carregado", None)
            navegar_para("prontuarios")

        st.markdown("---")
        b1, b2, b3 = st.columns(3)
        with b1:
            if st.button("💾 Salvar", type="primary", use_container_width=True, key=f"btn_save_ag_{agendamento_id}"):
                res_upd = database.atualizar_agendamento(
                    agendamento_id,
                    {
                        "tipo_consulta": novo_tipo_consulta,
                        "status_consulta": novo_status_consulta,
                        "valor_sessao": novo_valor,
                        "inicio_sessao": datetime.combine(d_ini, h_ini),
                        "fim_sessao": datetime.combine(d_fim, h_fim),
                        "observacoes": nova_obs,
                    },
                )
                if res_upd.get("pagamento_gerado_id"):
                    st.toast("✅ Agendamento atualizado e lançamento gerado em Pagamentos!", icon="💳")
                else:
                    st.toast("✅ Agendamento atualizado com sucesso!", icon="✅")
                st.rerun()
        with b2:
            if st.button("🗑️ Excluir", use_container_width=True, key=f"btn_del_ag_{agendamento_id}"):
                st.session_state[f"confirm_del_ag_{agendamento_id}"] = "unico"
        with b3:
            if st.button("🗑️ Excluir Recorrência", use_container_width=True, key=f"btn_del_rec_ag_{agendamento_id}"):
                st.session_state[f"confirm_del_ag_{agendamento_id}"] = "recorrencia"

        acao_conf = st.session_state.get(f"confirm_del_ag_{agendamento_id}")
        if acao_conf == "unico":
            st.warning(f"⚠️ Você deseja excluir este agendamento do paciente **{ag.get('paciente_nome')}**?")
            cc1, cc2 = st.columns(2)
            with cc1:
                if st.button("Sim, excluir este", type="primary", use_container_width=True, key=f"yes_del_u_{agendamento_id}"):
                    database.excluir_agendamento(agendamento_id)
                    st.session_state.pop(f"confirm_del_ag_{agendamento_id}", None)
                    st.toast("🗑️ Agendamento excluído!", icon="🗑️")
                    st.rerun()
            with cc2:
                if st.button("Não", use_container_width=True, key=f"no_del_u_{agendamento_id}"):
                    st.session_state.pop(f"confirm_del_ag_{agendamento_id}", None)
                    st.rerun()
        elif acao_conf == "recorrencia":
            st.error(
                f"⚠️ Você deseja excluir toda a recorrência pendente (`Não atendido`) do paciente **{ag.get('paciente_nome')}**?"
            )
            cc1, cc2 = st.columns(2)
            with cc1:
                if st.button("Sim, excluir recorrência", type="primary", use_container_width=True, key=f"yes_del_r_{agendamento_id}"):
                    qtd = database.excluir_recorrencia_profissional(int(ag["paciente_id"]))
                    st.session_state.pop(f"confirm_del_ag_{agendamento_id}", None)
                    st.toast(f"🗑️ {qtd} agendamento(s) da recorrência excluídos!", icon="🗑️")
                    st.rerun()
            with cc2:
                if st.button("Não", use_container_width=True, key=f"no_del_r_{agendamento_id}"):
                    st.session_state.pop(f"confirm_del_ag_{agendamento_id}", None)
                    st.rerun()

    # Caso 3: Agendamento Pessoal
    else:
        cat_atual = int(ag.get("categoria_agendamento") or 1)
        cats_keys = list(database.CATEGORIA_PESSOAL_MAP.keys())
        idx_cat = cats_keys.index(cat_atual) if cat_atual in cats_keys else 0

        nova_cat = st.selectbox(
            "📌 Categoria do Agendamento:",
            options=cats_keys,
            index=idx_cat,
            format_func=lambda k: database.CATEGORIA_PESSOAL_MAP[k],
            key=f"ed_pess_cat_{agendamento_id}",
        )
        nova_obs_p = st.text_area(
            "📝 Observação:",
            value=ag.get("observacoes") or "",
            height=100,
            key=f"ed_pess_obs_{agendamento_id}",
        )

        c_d1, c_h1, c_d2, c_h2 = st.columns(4)
        with c_d1:
            d_ini = st.date_input("📅 Data Início:", value=dt_ini.date(), format="DD/MM/YYYY", key=f"edp_dini_{agendamento_id}")
        with c_h1:
            h_ini = st.time_input("⏰ Hora Início:", value=dt_ini.time(), step=timedelta(minutes=15), key=f"edp_hini_{agendamento_id}")
        with c_d2:
            d_fim = st.date_input("📅 Data Fim:", value=dt_fim.date(), format="DD/MM/YYYY", key=f"edp_dfim_{agendamento_id}")
        with c_h2:
            h_fim = st.time_input("⏰ Hora Fim:", value=dt_fim.time(), step=timedelta(minutes=15), key=f"edp_hfim_{agendamento_id}")

        st.markdown("---")
        b1, b2, b3 = st.columns(3)
        with b1:
            if st.button("💾 Salvar", type="primary", use_container_width=True, key=f"btn_save_agp_{agendamento_id}"):
                database.atualizar_agendamento(
                    agendamento_id,
                    {
                        "categoria_agendamento": nova_cat,
                        "observacoes": nova_obs_p,
                        "inicio_sessao": datetime.combine(d_ini, h_ini),
                        "fim_sessao": datetime.combine(d_fim, h_fim),
                    },
                )
                st.toast("✅ Compromisso pessoal atualizado!", icon="✅")
                st.rerun()
        with b2:
            if st.button("🗑️ Excluir", use_container_width=True, key=f"btn_del_agp_{agendamento_id}"):
                st.session_state[f"confirm_del_agp_{agendamento_id}"] = "unico"
        with b3:
            if st.button("🗑️ Excluir Recorrência", use_container_width=True, key=f"btn_del_rec_agp_{agendamento_id}"):
                st.session_state[f"confirm_del_agp_{agendamento_id}"] = "recorrencia"

        acao_conf_p = st.session_state.get(f"confirm_del_agp_{agendamento_id}")
        nome_cat = database.CATEGORIA_PESSOAL_MAP.get(nova_cat, "Pessoal")
        if acao_conf_p == "unico":
            st.warning(f"⚠️ Você deseja excluir este agendamento pessoal (**{nome_cat}**)?")
            cc1, cc2 = st.columns(2)
            with cc1:
                if st.button("Sim, excluir este", type="primary", use_container_width=True, key=f"yes_del_up_{agendamento_id}"):
                    database.excluir_agendamento(agendamento_id)
                    st.session_state.pop(f"confirm_del_agp_{agendamento_id}", None)
                    st.toast("🗑️ Compromisso pessoal excluído!", icon="🗑️")
                    st.rerun()
            with cc2:
                if st.button("Não", use_container_width=True, key=f"no_del_up_{agendamento_id}"):
                    st.session_state.pop(f"confirm_del_agp_{agendamento_id}", None)
                    st.rerun()
        elif acao_conf_p == "recorrencia":
            st.error(f"⚠️ Você deseja excluir toda a recorrência pessoal da categoria **{nome_cat}**?")
            cc1, cc2 = st.columns(2)
            with cc1:
                if st.button("Sim, excluir recorrência", type="primary", use_container_width=True, key=f"yes_del_rp_{agendamento_id}"):
                    qtd = database.excluir_recorrencia_pessoal(nova_cat)
                    st.session_state.pop(f"confirm_del_agp_{agendamento_id}", None)
                    st.toast(f"🗑️ {qtd} compromisso(s) da categoria {nome_cat} excluídos!", icon="🗑️")
                    st.rerun()
            with cc2:
                if st.button("Não", use_container_width=True, key=f"no_del_rp_{agendamento_id}"):
                    st.session_state.pop(f"confirm_del_agp_{agendamento_id}", None)
                    st.rerun()


# ---------------------------------------------------------------------------
# MODAL (@st.dialog) DE PACIENTE (CRIAR / EDITAR - PacienteForm.razor)
# ---------------------------------------------------------------------------
@st.dialog("👤 Cadastro de Paciente", width="large")
def modal_formulario_paciente(paciente_id: Optional[int] = None):
    pac = database.obter_paciente_por_id(paciente_id) if paciente_id else {}
    modo_edicao = bool(pac and pac.get("id"))

    st.markdown(f"#### {'✏️ Editar Paciente' if modo_edicao else '➕ Novo Paciente'}")

    # Inicializa estado de endereço para permitir preenchimento automático via CEP
    prefix = f"pac_form_{paciente_id or 'novo'}"
    if f"{prefix}_init" not in st.session_state:
        st.session_state[f"{prefix}_cep"] = pac.get("cep") or ""
        st.session_state[f"{prefix}_logradouro"] = pac.get("logradouro") or ""
        st.session_state[f"{prefix}_bairro"] = pac.get("bairro") or ""
        st.session_state[f"{prefix}_cidade"] = pac.get("cidade") or ""
        st.session_state[f"{prefix}_estado"] = pac.get("estado") or ""
        st.session_state[f"{prefix}_init"] = True

    with st.container(border=True):
        st.markdown("##### 📇 Informações de Contato")
        c1, c2 = st.columns([2.2, 1.2])
        with c1:
            nome = st.text_input("Nome Completo *:", value=pac.get("nome") or "", key=f"{prefix}_nome")
        with c2:
            sexo_atual = int(pac.get("sexo") or 1)
            if sexo_atual not in (1, 2, 3):
                sexo_atual = 1
            sexo = st.radio(
                "Sexo:",
                options=[1, 2, 3],
                index=[1, 2, 3].index(sexo_atual),
                format_func=lambda x: database.SEXO_MAP[x],
                horizontal=True,
                key=f"{prefix}_sexo",
            )

        c3, c4, c5 = st.columns(3)
        with c3:
            dt_nasc_val = None
            if pac.get("data_nascimento"):
                try:
                    dt_nasc_val = datetime.strptime(str(pac["data_nascimento"])[:10], "%Y-%m-%d").date()
                except ValueError:
                    dt_nasc_val = None
            data_nascimento = st.date_input(
                "📅 Data de Nascimento:",
                value=dt_nasc_val,
                min_value=date(1920, 1, 1),
                max_value=date.today(),
                format="DD/MM/YYYY",
                key=f"{prefix}_dt_nasc",
            )
        with c4:
            telefone = st.text_input(
                "📱 Telefone:",
                value=pac.get("telefone") or "",
                placeholder="(11) 99999-9999",
                key=f"{prefix}_tel",
            )
        with c5:
            email = st.text_input(
                "📧 E-mail:",
                value=pac.get("email") or "",
                placeholder="paciente@email.com",
                key=f"{prefix}_email",
            )

        c6, c7 = st.columns(2)
        with c6:
            cpf = st.text_input(
                "🪪 CPF:",
                value=pac.get("cpf") or "",
                placeholder="000.000.000-00",
                key=f"{prefix}_cpf",
            )
        with c7:
            cpf_pagador = st.text_input(
                "🪪 CPF Pagador (se diferente):",
                value=pac.get("cpf_pagador") or "",
                placeholder="000.000.000-00",
                key=f"{prefix}_cpf_pag",
            )

    tab_end, tab_fin = st.tabs(["📍 Endereço", "💰 Informações Financeiras"])

    with tab_end:
        ce1, ce2, ce3 = st.columns([1.2, 1.5, 1])
        with ce1:
            pais_atual = int(pac.get("pais") or 1)
            pais = st.selectbox(
                "🌎 País:",
                options=[1, 2],
                index=0 if pais_atual == 1 else 1,
                format_func=lambda x: database.PAIS_MAP[x],
                key=f"{prefix}_pais",
            )
        with ce2:
            cep_input = st.text_input(
                "📮 CEP:",
                value=st.session_state.get(f"{prefix}_cep", ""),
                placeholder="00000-000",
                key=f"{prefix}_cep_in",
            )
        with ce3:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            if st.button("🔍 Buscar CEP", use_container_width=True, key=f"{prefix}_btn_cep"):
                end_cep = database.buscar_cep(cep_input)
                if end_cep:
                    st.session_state[f"{prefix}_cep"] = cep_input
                    st.session_state[f"{prefix}_logradouro"] = end_cep.get("logradouro", "")
                    st.session_state[f"{prefix}_bairro"] = end_cep.get("bairro", "")
                    st.session_state[f"{prefix}_cidade"] = end_cep.get("cidade", "")
                    st.session_state[f"{prefix}_estado"] = end_cep.get("estado", "")
                    st.toast("✅ Endereço preenchido pelo CEP!", icon="📍")
                else:
                    st.warning("CEP não encontrado ou inválido.")

        ce4, ce5, ce6 = st.columns([2, 1, 1.5])
        with ce4:
            cidade = st.text_input("Cidade:", value=st.session_state.get(f"{prefix}_cidade", ""), key=f"{prefix}_cid_in")
        with ce5:
            estado = st.text_input("Estado (UF):", value=st.session_state.get(f"{prefix}_estado", ""), key=f"{prefix}_uf_in")
        with ce6:
            bairro = st.text_input("Bairro:", value=st.session_state.get(f"{prefix}_bairro", ""), key=f"{prefix}_bai_in")

        ce7, ce8, ce9 = st.columns([2.2, 0.8, 1.2])
        with ce7:
            logradouro = st.text_input("Logradouro:", value=st.session_state.get(f"{prefix}_logradouro", ""), key=f"{prefix}_log_in")
        with ce8:
            numero_logradouro = st.text_input("Número:", value=pac.get("numero_logradouro") or "", key=f"{prefix}_num_in")
        with ce9:
            complemento = st.text_input("Complemento:", value=pac.get("complemento") or "", key=f"{prefix}_comp_in")

    with tab_fin:
        cf1, cf2, cf3 = st.columns(3)
        with cf1:
            tp_atual = database.normalizar_forma_pagamento(pac.get("tipo_pagamento") or "1")
            tipo_pagamento = st.selectbox(
                "💳 Forma de Pagamento:",
                options=["1", "2"],
                index=["1", "2"].index(tp_atual),
                format_func=lambda x: database.TIPO_PAGAMENTO_MAP[x],
                key=f"{prefix}_tp_pag",
            )
        with cf2:
            valor_sessao = st.number_input(
                "💰 Valor Mensal / Sessão (R$):",
                min_value=0.0,
                value=float(pac.get("valor_sessao") or 0.0),
                step=10.0,
                format="%.2f",
                key=f"{prefix}_val_sessao",
            )
        with cf3:
            # Dia de Vencimento oculto quando Por sessão ("2")
            if tipo_pagamento != "2":
                dia_vencimento = st.number_input(
                    "📆 Dia de Vencimento:",
                    min_value=0,
                    max_value=31,
                    value=int(pac.get("dia_vencimento") or 10),
                    step=1,
                    key=f"{prefix}_dia_venc",
                )
            else:
                st.info("ℹ️ Pagamento Por sessão: o dia de vencimento é atualizado pela data da sessão.")
                dia_vencimento = 0

        ativo_atual = int(pac.get("ativo") or 1)
        ativo = st.radio(
            "Status do Paciente:",
            options=[1, 2],
            index=0 if ativo_atual == 1 else 1,
            format_func=lambda x: database.ATIVO_MAP[x],
            horizontal=True,
            key=f"{prefix}_ativo",
        )

    st.markdown("---")
    cb1, cb2 = st.columns(2)
    with cb1:
        label_btn = "💾 Atualizar Paciente" if modo_edicao else "💾 Cadastrar Paciente"
        if st.button(label_btn, type="primary", use_container_width=True, key=f"{prefix}_btn_submit"):
            if not nome.strip():
                st.error("⚠️ O nome do paciente é obrigatório.")
            else:
                payload = {
                    "nome": nome.strip(),
                    "sexo": sexo,
                    "data_nascimento": data_nascimento,
                    "telefone": formatar_telefone(telefone),
                    "email": email.strip(),
                    "cpf": formatar_cpf(cpf),
                    "cpf_pagador": formatar_cpf(cpf_pagador),
                    "pais": pais,
                    "cep": formatar_cep(cep_input),
                    "cidade": cidade.strip(),
                    "estado": estado.strip(),
                    "bairro": bairro.strip(),
                    "logradouro": logradouro.strip(),
                    "numero_logradouro": numero_logradouro.strip(),
                    "complemento": complemento.strip(),
                    "tipo_pagamento": tipo_pagamento,
                    "valor_sessao": valor_sessao,
                    "dia_vencimento": dia_vencimento if tipo_pagamento != "2" else 0,
                    "ativo": ativo,
                }
                if modo_edicao:
                    database.atualizar_paciente(int(pac["id"]), payload)
                    st.toast(f"✅ Paciente '{nome}' atualizado com sucesso!", icon="✅")
                else:
                    database.criar_paciente(payload)
                    st.toast(f"✅ Paciente '{nome}' cadastrado (com Prontuário e Aniversários na Agenda)!", icon="🎉")

                for k in list(st.session_state.keys()):
                    if k.startswith(prefix):
                        del st.session_state[k]
                st.rerun()
    with cb2:
        if st.button("Cancelar", use_container_width=True, key=f"{prefix}_btn_cancel"):
            for k in list(st.session_state.keys()):
                if k.startswith(prefix):
                    del st.session_state[k]
            st.rerun()


# ---------------------------------------------------------------------------
# MODAL (@st.dialog) DE PAGAMENTOS (NOVO / EDITAR PAGAMENTO)
# ---------------------------------------------------------------------------
@st.dialog("💳 Lançamento de Pagamento", width="large")
def modal_formulario_pagamento(pagamento: Optional[Dict[str, Any]] = None):
    modo_edicao = bool(pagamento and pagamento.get("id"))
    pacientes = database.listar_pacientes(apenas_ativos=False)
    if not pacientes:
        st.warning("⚠️ Cadastre um paciente antes de registrar pagamentos.")
        return

    mapa_pac = {p["id"]: p for p in pacientes}
    ids_pac = [p["id"] for p in pacientes]

    idx_pac = 0
    if modo_edicao and pagamento.get("paciente_id") in ids_pac:
        idx_pac = ids_pac.index(pagamento["paciente_id"])

    pac_id_sel = st.selectbox(
        "👤 Paciente:",
        options=ids_pac,
        index=idx_pac,
        format_func=lambda pid: f"{mapa_pac[pid]['nome']} ({database.TIPO_PAGAMENTO_MAP.get(str(mapa_pac[pid].get('tipo_pagamento', '1')), 'Mensal')})",
        key=f"dlg_pag_pac_{pagamento['id'] if modo_edicao else 'novo'}",
    )
    pac_obj = mapa_pac[pac_id_sel]

    cs1, cs2 = st.columns(2)
    with cs1:
        status_atual = int(pagamento.get("status_pagamento") or 1) if modo_edicao else 1
        status_pag = st.radio(
            "📌 Status do Pagamento:",
            options=[1, 2],
            index=0 if status_atual == 1 else 1,
            format_func=lambda s: "✅ Pago" if s == 1 else "🔴 Aberto",
            horizontal=True,
            key=f"dlg_pag_status_{pagamento['id'] if modo_edicao else 'novo'}",
        )
    with cs2:
        fp_default = (
            database.normalizar_forma_pagamento(
                pagamento.get("forma_pagamento") or pagamento.get("paciente_tipo_pagamento") or "1"
            )
            if modo_edicao
            else database.normalizar_forma_pagamento(pac_obj.get("tipo_pagamento") or "1")
        )
        forma_pag_sel = st.radio(
            "💳 Forma de Pagamento:",
            options=["1", "2"],
            index=0 if fp_default == "1" else 1,
            format_func=lambda f: database.TIPO_PAGAMENTO_MAP[f],
            horizontal=True,
            key=f"dlg_pag_forma_{pagamento['id'] if modo_edicao else f'novo_{pac_id_sel}'}",
        )

    c1, c2, c3 = st.columns(3)
    with c1:
        mes_atual = int(pagamento.get("mes") or datetime.now().month) if modo_edicao else datetime.now().month
        mes_sel = st.selectbox(
            "📅 Mês:",
            options=list(database.MESES_MAP.keys()),
            index=mes_atual - 1 if 1 <= mes_atual <= 12 else 0,
            format_func=lambda m: f"{m:02d} - {database.MESES_MAP[m]}",
            key=f"dlg_pag_mes_{pagamento['id'] if modo_edicao else 'novo'}",
        )
    with c2:
        ano_atual = int(pagamento.get("ano") or datetime.now().year) if modo_edicao else datetime.now().year
        ano_sel = st.number_input(
            "📆 Ano:",
            min_value=2000,
            max_value=2100,
            value=ano_atual,
            step=1,
            key=f"dlg_pag_ano_{pagamento['id'] if modo_edicao else 'novo'}",
        )
    with c3:
        val_default = float(pagamento.get("valor") or 0.0) if modo_edicao else float(pac_obj.get("valor_sessao") or 0.0)
        valor_sel = st.number_input(
            "💰 Valor (R$):",
            min_value=0.0,
            value=val_default,
            step=10.0,
            format="%.2f",
            key=f"dlg_pag_val_{pagamento['id'] if modo_edicao else 'novo'}",
        )

    obs_sel = st.text_area(
        "📝 Observação:",
        value=(pagamento.get("observacao") or "") if modo_edicao else "",
        height=80,
        key=f"dlg_pag_obs_{pagamento['id'] if modo_edicao else 'novo'}",
    )

    b1, b2 = st.columns(2)
    with b1:
        if st.button("💾 Salvar Pagamento", type="primary", use_container_width=True, key=f"btn_save_pag_{pagamento['id'] if modo_edicao else 'novo'}"):
            dados_pg = {
                "paciente_id": pac_id_sel,
                "status_pagamento": status_pag,
                "forma_pagamento": forma_pag_sel,
                "mes": mes_sel,
                "ano": int(ano_sel),
                "valor": valor_sel,
                "observacao": obs_sel,
            }
            if modo_edicao:
                database.atualizar_pagamento(int(pagamento["id"]), dados_pg)
                st.toast("✅ Pagamento atualizado com sucesso!", icon="💳")
            else:
                database.criar_pagamento(dados_pg)
                st.toast("✅ Novo pagamento registrado!", icon="💳")
            st.rerun()
    with b2:
        if st.button("Cancelar", use_container_width=True, key=f"btn_cancel_pag_{pagamento['id'] if modo_edicao else 'novo'}"):
            st.rerun()


# ---------------------------------------------------------------------------
# MODAL (@st.dialog) DE PRONTUÁRIO LEGADO (Prontuarios.razor)
# ---------------------------------------------------------------------------
@st.dialog("📋 Prontuário Legado", width="large")
def modal_editar_prontuario(prontuario: Dict[str, Any], somente_leitura: bool = False):
    pac_id_pront = int(prontuario.get("paciente_id") or 0)
    bloqueado = somente_leitura or (pac_id_pront > 0 and database.legado_esta_bloqueado(pac_id_pront))

    st.markdown(f"### 👤 Legado: **{prontuario.get('paciente_nome')}** — Aba: **{prontuario.get('pagina')}**")
    st.caption(f"Última atualização: {prontuario.get('atualizado_em') or 'Recente'}")

    conteudo_atual = prontuario.get("conteudo") or ""
    if bloqueado:
        st.info("🔒 Este prontuário legado está em **somente leitura** (paciente migrado). Destrave na aba Legado se precisar editar.")
        with st.container(border=True):
            if conteudo_atual.strip():
                st.markdown(conteudo_atual, unsafe_allow_html=True)
            else:
                st.caption("*Nenhum conteúdo registrado nesta seção.*")
        if st.button("Fechar", use_container_width=True, key=f"btn_close_pront_ro_{prontuario['id']}"):
            st.rerun()
        return

    # Se o conteúdo veio de legado HTML (RadzenHtmlEditor), preserva ou permite edição limpa
    aba_edicao, aba_preview = st.tabs(["✍️ Editor de Prontuário (Legado)", "👁️ Visualização Formatada"])

    with aba_edicao:
        novo_conteudo = st.text_area(
            "Anotações Clínicas (suporta Markdown e HTML):",
            value=conteudo_atual,
            height=380,
            key=f"txt_pront_{prontuario['id']}",
        )

    with aba_preview:
        with st.container(border=True):
            if novo_conteudo.strip():
                st.markdown(novo_conteudo, unsafe_allow_html=True)
            else:
                st.caption("*Nenhum conteúdo registrado nesta seção ainda.*")

    c1, c2 = st.columns(2)
    with c1:
        if st.button("💾 Salvar Prontuário Legado", type="primary", use_container_width=True, key=f"btn_save_pront_{prontuario['id']}"):
            try:
                database.atualizar_prontuario(
                    int(prontuario["id"]),
                    prontuario.get("pagina") or "Sessões",
                    novo_conteudo,
                )
                st.toast(f"✅ Prontuário legado ({prontuario.get('pagina')}) salvo com sucesso!", icon="📋")
                st.rerun()
            except database.ProntuarioLegadoBloqueadoError as ex_lock:
                st.error(f"🔒 {ex_lock}")
    with c2:
        if st.button("Cancelar", use_container_width=True, key=f"btn_cancel_pront_{prontuario['id']}"):
            st.rerun()


# ---------------------------------------------------------------------------
# BARRA LATERAL (SIDEBAR) - ESTILO HQCATALOG + NAVMENU DO CONSULTORIOUI
# ---------------------------------------------------------------------------
stats_gerais = database.obter_estatisticas()
pag_atual = st.session_state.get("pagina_atual", "agendas")

with st.sidebar:
    st.markdown("### 🧠 Consultório Psico")
    st.caption("Dra. Aparecida Gago Machado • CRP 06/149382")

    # Usuário logado + Logout
    usuario_logado = st.session_state.get("logged_user", "aparecidagago@gmail.com")
    col_u, col_out = st.columns([3, 1.6])
    with col_u:
        st.caption(f"👤 **{usuario_logado}**")
    with col_out:
        if st.button("🚪 Sair", key="btn_logout_sidebar", use_container_width=True):
            auth.fazer_logout()

    st.markdown("---")

    # Navegação Principal (grade de botões estilo HqCatalog + badge de Alertas do MainLayout.razor)
    st.markdown("#### 🧭 Menu de Navegação")
    badge_alertas = f"🔔 Alertas ({stats_gerais['total_alertas_mes']})"

    if st.button(
        badge_alertas,
        use_container_width=True,
        type="primary" if pag_atual == "alertas" else "secondary",
        key="nav_btn_alertas",
    ):
        navegar_para("alertas")

    cn1, cn2 = st.columns(2)
    with cn1:
        if st.button(
            "🗓️ Agenda",
            use_container_width=True,
            type="primary" if pag_atual == "agendas" else "secondary",
            key="nav_btn_agendas",
        ):
            navegar_para("agendas")
        if st.button(
            "💳 Pagamentos",
            use_container_width=True,
            type="primary" if pag_atual == "pagamentos" else "secondary",
            key="nav_btn_pagamentos",
        ):
            navegar_para("pagamentos")
    with cn2:
        if st.button(
            "👥 Pacientes",
            use_container_width=True,
            type="primary" if pag_atual == "pacientes" else "secondary",
            key="nav_btn_pacientes",
        ):
            navegar_para("pacientes")
        if st.button(
            "📋 Prontuário",
            use_container_width=True,
            type="primary" if pag_atual == "prontuarios" else "secondary",
            key="nav_btn_prontuarios",
        ):
            navegar_para("prontuarios")

    st.markdown("---")

    # Status do Banco de Dados (SQLite Local vs Turso Cloud - idêntico ao HqCatalog)
    tem_cred_turso = bool(database.get_turso_credentials(ignorar_flag_local=True)[0])
    if database.is_using_turso():
        st.success("☁️ **Banco: Turso Cloud**", icon="🗄️")
        with st.expander("🔄 Sincronização / Backup", expanded=False):
            cs1, cs2 = st.columns(2)
            with cs1:
                if st.button("📥 Baixar Nuvem", use_container_width=True, key="btn_sync_down"):
                    res_s = database.sincronizar_turso_para_local()
                    st.success(f"Baixado em {res_s['tempo_segundos']}s!")
            with cs2:
                if st.button("📤 Enviar Local", use_container_width=True, key="btn_sync_up"):
                    res_u = database.sincronizar_local_para_turso()
                    st.success(f"Enviado em {res_u['tempo_segundos']}s!")
    else:
        st.info("💾 **Banco: SQLite Local (`consultorio.db`)**", icon="📁")
        if tem_cred_turso:
            with st.expander("☁️ Sincronizar com Turso Cloud", expanded=False):
                if st.button("📤 Enviar SQLite Local para Turso", use_container_width=True, key="btn_up_turso"):
                    res_u2 = database.sincronizar_local_para_turso()
                    st.success(f"Enviado em {res_u2['tempo_segundos']}s!")

    st.markdown("---")

    # Métricas Rápidas do Consultório
    st.markdown("#### 📊 Resumo do Consultório")
    cm1, cm2 = st.columns(2)
    with cm1:
        st.metric("👥 Pacientes Ativos", stats_gerais["pacientes_ativos"], delta=f"Total: {stats_gerais['total_pacientes']}")
        st.metric("✅ Pago (Mês)", formatar_moeda(stats_gerais["total_pago_mes"]))
    with cm2:
        st.metric("🗓️ Sessões Hoje", stats_gerais["sessoes_hoje"])
        st.metric("🔴 Em Aberto (Mês)", formatar_moeda(stats_gerais["total_aberto_mes"]))

    st.markdown("---")
    st.download_button(
        label="📥 Exportar Pacientes (CSV)",
        data=database.exportar_pacientes_csv_bytes(),
        file_name=f"pacientes_consultorio_{datetime.now().strftime('%Y%m%d')}.csv",
        mime="text/csv",
        use_container_width=True,
    )


# ---------------------------------------------------------------------------
# BANNER DE CONVITE .ICS GERADO (SE HOUVER)
# ---------------------------------------------------------------------------
if "ultimo_ics_gerado" in st.session_state and st.session_state["ultimo_ics_gerado"]:
    info_ics = st.session_state["ultimo_ics_gerado"]
    with st.container(border=True):
        ci1, ci2, ci3 = st.columns([3, 1.2, 0.6])
        with ci1:
            if info_ics.get("enviado"):
                st.success(f"📧 {info_ics['mensagem']}")
            else:
                st.info(f"📅 {info_ics['mensagem']}")
        with ci2:
            st.download_button(
                "📥 Baixar Convite (invite.ics)",
                data=info_ics["conteudo"].encode("utf-8"),
                file_name=f"invite_{info_ics['paciente'].replace(' ', '_')}.ics",
                mime="text/calendar",
                use_container_width=True,
                key="btn_dl_ics_top",
            )
        with ci3:
            if st.button("✖️ Fechar", use_container_width=True, key="btn_close_ics_top"):
                st.session_state["ultimo_ics_gerado"] = None
                st.rerun()


# ===========================================================================
# PÁGINA 1: ALERTAS (Alertas.razor — Rota principal '/')
# ===========================================================================
if pag_atual == "alertas":
    col_tit, col_f1, col_f2, col_f3 = st.columns([2.2, 1.2, 1, 1.2])
    with col_tit:
        st.title("🔔 Alertas do Consultório")
        st.caption("Aniversariantes do mês e lembretes de pagamentos em aberto.")
    with col_f1:
        mes_alerta = st.selectbox(
            "📅 Mês de Referência:",
            options=list(database.MESES_MAP.keys()),
            index=datetime.now().month - 1,
            format_func=lambda m: f"{m:02d} - {database.MESES_MAP[m]}",
            key="alerta_filtro_mes",
        )
    with col_f2:
        ano_alerta = st.number_input(
            "📆 Ano:",
            min_value=2020,
            max_value=2100,
            value=datetime.now().year,
            step=1,
            key="alerta_filtro_ano",
        )
    with col_f3:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        mostrar_pag_alerta = st.checkbox("Incluir Pagamentos Pendentes", value=True, key="alerta_inc_pag")

    alertas = database.listar_alertas_mes_ano(
        mes=mes_alerta,
        ano=int(ano_alerta),
        incluir_pagamentos_abertos=mostrar_pag_alerta,
    )

    aniversarios_mes = [a for a in alertas if a["categoria"] == 1]
    pagamentos_mes = [a for a in alertas if a["categoria"] == 2]

    k1, k2, k3 = st.columns(3)
    with k1:
        with st.container(border=True):
            st.metric("🎂 Aniversariantes no Mês", len(aniversarios_mes))
    with k2:
        with st.container(border=True):
            st.metric("💳 Pagamentos Pendentes no Mês", len(pagamentos_mes))
    with k3:
        with st.container(border=True):
            st.metric("🔔 Total de Alertas", len(alertas))

    with st.container(border=True):
        st.subheader(f"📋 Lista de Alertas — {database.MESES_MAP[mes_alerta]} / {ano_alerta}")
        if not alertas:
            st.success("🎉 Nenhum alerta pendente para o período selecionado!")
        else:
            for item in alertas:
                c_desc, c_cat, c_acao = st.columns([4.5, 1.2, 1.2])
                with c_desc:
                    icone = "🎂" if item["categoria"] == 1 else "💳"
                    st.markdown(f"**{icone} {item['descricao']}**")
                with c_cat:
                    if item["categoria"] == 1:
                        st.markdown('<span class="badge-status badge-verde">Aniversário</span>', unsafe_allow_html=True)
                    else:
                        st.markdown('<span class="badge-status badge-vermelho">Pagamento</span>', unsafe_allow_html=True)
                with c_acao:
                    if item["categoria"] == 1:
                        if st.button("👤 Ver Paciente", key=f"al_ver_pac_{item['id']}", use_container_width=True):
                            modal_formulario_paciente(int(item["paciente_id"]))
                    else:
                        if st.button("💳 Ver Pagamentos", key=f"al_ver_pag_{item['id']}", use_container_width=True):
                            st.session_state["filtro_pag_paciente_id"] = int(item["paciente_id"])
                            st.session_state["filtro_pag_mes"] = int(mes_alerta)
                            st.session_state["filtro_pag_ano"] = int(ano_alerta)
                            navegar_para("pagamentos")
                st.divider()


# ===========================================================================
# PÁGINA 2: AGENDA (Agenda.razor — Visualizações Dia, Semana, Mês e Ano)
# ===========================================================================
elif pag_atual == "agendas":
    if "agenda_data_ref" not in st.session_state:
        st.session_state["agenda_data_ref"] = date.today()
    if "agenda_modo_visao" not in st.session_state:
        st.session_state["agenda_modo_visao"] = "Semana"

    def _deslocar_ano(d: date, delta_anos: int) -> date:
        novo_ano = d.year + delta_anos
        ultimo_dia_mes = calendar.monthrange(novo_ano, d.month)[1]
        return date(novo_ano, d.month, min(d.day, ultimo_dia_mes))

    def _ag_ir_anterior() -> None:
        d_atual = st.session_state.get("agenda_data_ref") or date.today()
        visao = st.session_state.get("agenda_modo_visao") or "Semana"
        if visao == "Dia":
            st.session_state["agenda_data_ref"] = d_atual - timedelta(days=1)
        elif visao == "Semana":
            st.session_state["agenda_data_ref"] = d_atual - timedelta(days=7)
        elif visao == "Mês":
            primeiro = d_atual.replace(day=1)
            st.session_state["agenda_data_ref"] = (primeiro - timedelta(days=1)).replace(day=1)
        else:
            st.session_state["agenda_data_ref"] = _deslocar_ano(d_atual, -1)

    def _ag_ir_hoje() -> None:
        st.session_state["agenda_data_ref"] = date.today()

    def _ag_ir_proximo() -> None:
        d_atual = st.session_state.get("agenda_data_ref") or date.today()
        visao = st.session_state.get("agenda_modo_visao") or "Semana"
        if visao == "Dia":
            st.session_state["agenda_data_ref"] = d_atual + timedelta(days=1)
        elif visao == "Semana":
            st.session_state["agenda_data_ref"] = d_atual + timedelta(days=7)
        elif visao == "Mês":
            ultimo_dia = calendar.monthrange(d_atual.year, d_atual.month)[1]
            st.session_state["agenda_data_ref"] = d_atual.replace(day=ultimo_dia) + timedelta(days=1)
        else:
            st.session_state["agenda_data_ref"] = _deslocar_ano(d_atual, 1)

    def _ag_abrir_mes(ano_alvo: int, mes_alvo: int) -> None:
        st.session_state["agenda_data_ref"] = date(ano_alvo, mes_alvo, 1)
        st.session_state["agenda_modo_visao"] = "Mês"

    col_t, col_btn_novo, col_btn_whereby = st.columns([2.6, 1.2, 1.2])
    with col_t:
        st.title("🗓️ Agenda do Consultório")
    with col_btn_novo:
        st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
        if st.button("➕ Novo Agendamento", type="primary", use_container_width=True, key="btn_novo_ag_topo"):
            modal_incluir_agendamento(data_padrao=st.session_state["agenda_data_ref"])
    with col_btn_whereby:
        st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
        whereby_url_atual = email_service.obter_whereby_url()
        if whereby_url_atual:
            st.link_button("🎥 Abrir Sala Whereby", url=whereby_url_atual, use_container_width=True)
        else:
            st.button(
                "🎥 Sala Whereby (não configurada)",
                disabled=True,
                use_container_width=True,
                help="Configure WHEREBY_ROOM_URL no .env ou st.secrets para habilitar o link da sala.",
                key="btn_whereby_disabled",
            )

    # Legenda de cores igual ao OnAppointmentRender do Agenda.razor
    st.markdown(
        """
        <div style="display:flex; gap:10px; flex-wrap:wrap; margin-bottom:12px;">
            <span class="badge-status badge-salmao">🗓️ Não Atendido (Agendado)</span>
            <span class="badge-status badge-verde">✅ Atendido</span>
            <span class="badge-status badge-vermelho">❌ Faltou</span>
            <span class="badge-status badge-amarelo">⚠️ Desmarcado</span>
            <span class="badge-status badge-azul">📌 Pessoal</span>
            <span class="badge-status badge-rosa">🎂 Aniversário</span>
            <span class="badge-status" style="background:rgba(16,185,129,0.25); border:1px dashed #10b981; color:#a7f3d0;">🟢 Horário Livre</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Barra de controles do Calendário (Dia, Semana, Mês, Ano)
    with st.container(border=True):
        cc1, cc2, cc3, cc4, cc5, cc6, cc7 = st.columns([1.8, 0.75, 0.65, 0.75, 1.15, 1.0, 1.0])
        with cc1:
            modo_visao = st.segmented_control(
                "Visualização:",
                options=["Semana", "Dia", "Mês", "Ano"],
                label_visibility="collapsed",
                key="agenda_modo_visao",
            ) or "Semana"
        with cc2:
            st.button("◀ Anterior", use_container_width=True, key="ag_nav_prev", on_click=_ag_ir_anterior)
        with cc3:
            st.button("📍 Hoje", use_container_width=True, key="ag_nav_today", on_click=_ag_ir_hoje)
        with cc4:
            st.button("Próximo ▶", use_container_width=True, key="ag_nav_next", on_click=_ag_ir_proximo)
        with cc5:
            st.date_input(
                "Data de referência:",
                format="DD/MM/YYYY",
                label_visibility="collapsed",
                key="agenda_data_ref",
            )
        with cc6:
            exibir_livres = st.checkbox("🟢 Horários Livres", value=True, key="ag_chk_livres")
        with cc7:
            exibir_aniv = st.checkbox("🎂 Aniversários", value=True, key="ag_chk_aniv")

    dt_ref: date = st.session_state["agenda_data_ref"]
    DIAS_SEMANA_PT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

    # -----------------------------------------------------------------------
    # VISÃO 1: SEMANA (WeekView — Padrão do Agenda.razor)
    # -----------------------------------------------------------------------
    if modo_visao == "Semana":
        inicio_semana = dt_ref - timedelta(days=dt_ref.weekday())  # Segunda-feira
        fim_semana = inicio_semana + timedelta(days=6)             # Domingo
        st.subheader(
            f"📅 Semana de {inicio_semana.strftime('%d/%m/%Y')} a {fim_semana.strftime('%d/%m/%Y')}"
        )

        ags_semana = database.listar_agendamentos(
            data_inicio=inicio_semana.strftime("%Y-%m-%d"),
            data_fim=fim_semana.strftime("%Y-%m-%d"),
            incluir_aniversarios=exibir_aniv,
        )

        cols_sem = st.columns(7)
        for idx_dia in range(7):
            dia_corr = inicio_semana + timedelta(days=idx_dia)
            dia_str = dia_corr.strftime("%Y-%m-%d")
            eh_hoje = dia_corr == date.today()
            ags_dia = [a for a in ags_semana if str(a.get("inicio_sessao", ""))[:10] == dia_str]

            with cols_sem[idx_dia]:
                with st.container(border=True):
                    destaque_hoje = "🟢 " if eh_hoje else ""
                    st.markdown(f"**{destaque_hoje}{DIAS_SEMANA_PT[idx_dia]} • {dia_corr.strftime('%d/%m')}**")
                    if st.button("➕ Agendar", key=f"add_slot_sem_{dia_str}", use_container_width=True):
                        modal_incluir_agendamento(data_padrao=dia_corr)

                    if not ags_dia:
                        st.caption("Sem agendamentos")
                    else:
                        for ag in ags_dia:
                            hr_i = str(ag.get("inicio_sessao", ""))[11:16]
                            hr_f = str(ag.get("fim_sessao", ""))[11:16]
                            icone = icone_agendamento(ag)
                            css_cls = classe_css_agendamento(ag)
                            titulo_curto = ag.get("texto_agenda") or "Compromisso"

                            # Tooltip detalhado igual ao OnAppointmentMouseEnter do Agenda.razor
                            if ag.get("tipo_consulta") == 4:
                                tooltip_txt = f"🎂 Aniversário de {titulo_curto}"
                            elif ag.get("paciente_id"):
                                tooltip_txt = (
                                    f"Paciente: {titulo_curto} | "
                                    f"Horário: {hr_i} às {hr_f} | "
                                    f"Status: {database.STATUS_CONSULTA_MAP.get(ag.get('status_consulta'), '')} | "
                                    f"CPF: {formatar_cpf(ag.get('cpf'))} | "
                                    f"CPF Pagador: {formatar_cpf(ag.get('cpf_pagador'))}"
                                )
                            else:
                                tooltip_txt = (
                                    f"Pessoal: {titulo_curto} | "
                                    f"Horário: {hr_i} às {hr_f} | "
                                    f"Obs: {ag.get('observacoes') or '-'}"
                                )

                            st.markdown(
                                f'<div class="{css_cls}" title="{tooltip_txt}">'
                                f"<strong>{icone} {hr_i}-{hr_f}</strong><br>{titulo_curto}"
                                f"</div>",
                                unsafe_allow_html=True,
                            )
                            if st.button(
                                "✏️ Abrir",
                                key=f"open_ag_sem_{ag['id']}",
                                help=tooltip_txt,
                                use_container_width=True,
                            ):
                                modal_editar_agendamento(int(ag["id"]))

                    if exibir_livres:
                        livres_dia = calcular_horarios_livres(dia_corr, ags_dia)
                        if livres_dia:
                            horas_txt = ", ".join(h.strftime("%H:%M") for h in livres_dia)
                            st.markdown(
                                f'<div class="ag-card ag-card-livre">'
                                f"<strong>🟢 Livres ({len(livres_dia)})</strong><br>"
                                f"<span style='font-size:0.75rem;'>{horas_txt}</span>"
                                f"</div>",
                                unsafe_allow_html=True,
                            )
                            with st.expander(f"Agendar livre ({len(livres_dia)})", expanded=False):
                                for hr_l in livres_dia:
                                    if st.button(
                                        f"➕ {hr_l.strftime('%H:%M')}",
                                        key=f"book_free_sem_{dia_str}_{hr_l.hour}",
                                        use_container_width=True,
                                    ):
                                        modal_incluir_agendamento(data_padrao=dia_corr, hora_inicio_padrao=hr_l)
                        else:
                            st.caption("🔴 Agenda cheia (08h-21h)")

    # -----------------------------------------------------------------------
    # VISÃO 2: DIA (DayView)
    # -----------------------------------------------------------------------
    elif modo_visao == "Dia":
        dia_str = dt_ref.strftime("%Y-%m-%d")
        st.subheader(f"📅 Compromissos de {DIAS_SEMANA_PT[dt_ref.weekday()]}, {dt_ref.strftime('%d/%m/%Y')}")
        ags_dia = database.listar_agendamentos(
            data_inicio=dia_str,
            data_fim=dia_str,
            incluir_aniversarios=exibir_aniv,
        )

        with st.container(border=True):
            if exibir_livres:
                livres_dia = calcular_horarios_livres(dt_ref, ags_dia)
                st.caption(f"🟢 **{len(livres_dia)} horário(s) livre(s)** entre 08:00 e 21:00.")

                # Monta linha do tempo combinando agendamentos e horários livres em ordem cronológica
                itens_timeline: List[Dict[str, Any]] = []
                for ag in ags_dia:
                    dt_i = database._parse_dt(ag.get("inicio_sessao"))
                    itens_timeline.append({"tipo": "ag", "sort_key": (dt_i.hour, dt_i.minute, 0), "ag": ag})
                for hr_l in livres_dia:
                    itens_timeline.append({"tipo": "livre", "sort_key": (hr_l.hour, hr_l.minute, 1), "hora": hr_l})
                itens_timeline.sort(key=lambda x: x["sort_key"])

                for item in itens_timeline:
                    if item["tipo"] == "livre":
                        hr_l = item["hora"]
                        hr_f_dt = (datetime.combine(dt_ref, hr_l) + timedelta(hours=1)).time()
                        c_card, c_info, c_act = st.columns([2.2, 2.5, 1.2])
                        with c_card:
                            st.markdown(
                                f'<div class="ag-card ag-card-livre"><strong>🟢 {hr_l.strftime("%H:%M")} às {hr_f_dt.strftime("%H:%M")}</strong> — Horário Livre</div>',
                                unsafe_allow_html=True,
                            )
                        with c_info:
                            st.caption("Disponível para agendamento")
                        with c_act:
                            if st.button("➕ Agendar", key=f"book_free_dia_{dia_str}_{hr_l.hour}", use_container_width=True):
                                modal_incluir_agendamento(data_padrao=dt_ref, hora_inicio_padrao=hr_l)
                    else:
                        ag = item["ag"]
                        hr_i = str(ag.get("inicio_sessao", ""))[11:16]
                        hr_f = str(ag.get("fim_sessao", ""))[11:16]
                        icone = icone_agendamento(ag)
                        css_cls = classe_css_agendamento(ag)
                        c_card, c_info, c_act = st.columns([2.2, 2.5, 1.2])
                        with c_card:
                            st.markdown(
                                f'<div class="{css_cls}"><strong>{icone} {hr_i} às {hr_f}</strong> — {ag.get("texto_agenda")}</div>',
                                unsafe_allow_html=True,
                            )
                        with c_info:
                            if ag.get("tipo_consulta") == 4:
                                st.caption("🎂 Aniversário do Paciente")
                            elif ag.get("paciente_id"):
                                tc_lbl = database.TIPO_CONSULTA_MAP.get(ag.get("tipo_consulta"), "Online")
                                sc_lbl = database.STATUS_CONSULTA_MAP.get(ag.get("status_consulta"), "Não atendido")
                                st.caption(
                                    f"**{tc_lbl}** • Status: **{sc_lbl}** • Valor: **{formatar_moeda(ag.get('valor_sessao'))}**  \n"
                                    f"CPF: `{formatar_cpf(ag.get('cpf'))}` | CPF Pagador: `{formatar_cpf(ag.get('cpf_pagador'))}`"
                                )
                            else:
                                st.caption(f"📌 Pessoal • Obs: {ag.get('observacoes') or '-'}")
                        with c_act:
                            if st.button("✏️ Editar / Status", key=f"ed_dia_{ag['id']}", use_container_width=True):
                                modal_editar_agendamento(int(ag["id"]))
            elif not ags_dia:
                st.info("Nenhum agendamento registrado para este dia.")
            else:
                for ag in ags_dia:
                    hr_i = str(ag.get("inicio_sessao", ""))[11:16]
                    hr_f = str(ag.get("fim_sessao", ""))[11:16]
                    icone = icone_agendamento(ag)
                    css_cls = classe_css_agendamento(ag)
                    c_card, c_info, c_act = st.columns([2.2, 2.5, 1.2])
                    with c_card:
                        st.markdown(
                            f'<div class="{css_cls}"><strong>{icone} {hr_i} às {hr_f}</strong> — {ag.get("texto_agenda")}</div>',
                            unsafe_allow_html=True,
                        )
                    with c_info:
                        if ag.get("tipo_consulta") == 4:
                            st.caption("🎂 Aniversário do Paciente")
                        elif ag.get("paciente_id"):
                            tc_lbl = database.TIPO_CONSULTA_MAP.get(ag.get("tipo_consulta"), "Online")
                            sc_lbl = database.STATUS_CONSULTA_MAP.get(ag.get("status_consulta"), "Não atendido")
                            st.caption(
                                f"**{tc_lbl}** • Status: **{sc_lbl}** • Valor: **{formatar_moeda(ag.get('valor_sessao'))}**  \n"
                                f"CPF: `{formatar_cpf(ag.get('cpf'))}` | CPF Pagador: `{formatar_cpf(ag.get('cpf_pagador'))}`"
                            )
                        else:
                            st.caption(f"📌 Pessoal • Obs: {ag.get('observacoes') or '-'}")
                    with c_act:
                        if st.button("✏️ Editar / Status", key=f"ed_dia_{ag['id']}", use_container_width=True):
                            modal_editar_agendamento(int(ag["id"]))

    # -----------------------------------------------------------------------
    # VISÃO 3: MÊS (MonthView)
    # -----------------------------------------------------------------------
    elif modo_visao == "Mês":
        ano_m, mes_m = dt_ref.year, dt_ref.month
        ult_dia_m = calendar.monthrange(ano_m, mes_m)[1]
        ini_mes_str = f"{ano_m:04d}-{mes_m:02d}-01"
        fim_mes_str = f"{ano_m:04d}-{mes_m:02d}-{ult_dia_m:02d}"

        st.subheader(f"📅 {database.MESES_MAP[mes_m]} de {ano_m}")
        ags_mes = database.listar_agendamentos(
            data_inicio=ini_mes_str,
            data_fim=fim_mes_str,
            incluir_aniversarios=exibir_aniv,
        )

        # Agrupa por dia YYYY-MM-DD
        mapa_por_dia: Dict[str, List[Dict[str, Any]]] = {}
        for a in ags_mes:
            d_key = str(a.get("inicio_sessao", ""))[:10]
            mapa_por_dia.setdefault(d_key, []).append(a)

        cal = calendar.Calendar(firstweekday=0)  # Segunda-feira primeiro
        semanas_mes = cal.monthdatescalendar(ano_m, mes_m)

        cols_hdr = st.columns(7)
        for i, nome_d in enumerate(DIAS_SEMANA_PT):
            cols_hdr[i].markdown(f"<div style='text-align:center; font-weight:700;'>{nome_d}</div>", unsafe_allow_html=True)

        for sem in semanas_mes:
            cols_w = st.columns(7)
            for i, d_cell in enumerate(sem):
                with cols_w[i]:
                    with st.container(border=True):
                        d_str = d_cell.strftime("%Y-%m-%d")
                        opacidade = "1.0" if d_cell.month == mes_m else "0.4"
                        st.markdown(
                            f"<div style='opacity:{opacidade}; font-weight:600;'>{d_cell.day:02d}/{d_cell.month:02d}</div>",
                            unsafe_allow_html=True,
                        )
                        eventos_d = mapa_por_dia.get(d_str, [])
                        for ev in eventos_d[:4]:
                            hr_i = str(ev.get("inicio_sessao", ""))[11:16]
                            ic = icone_agendamento(ev)
                            lbl_ev = f"{ic} {hr_i} {ev.get('texto_agenda', '')[:12]}"
                            if st.button(lbl_ev, key=f"m_ev_{ev['id']}_{d_str}", use_container_width=True):
                                modal_editar_agendamento(int(ev["id"]))
                        if len(eventos_d) > 4:
                            st.caption(f"+{len(eventos_d) - 4} mais...")
                        if exibir_livres and d_cell.month == mes_m:
                            qtd_livres = len(calcular_horarios_livres(d_cell, eventos_d))
                            st.caption(f"🟢 {qtd_livres} livre(s)")

    # -----------------------------------------------------------------------
    # VISÃO 4: ANO (YearView)
    # -----------------------------------------------------------------------
    else:
        ano_y = dt_ref.year
        st.subheader(f"📅 Visão Anual — {ano_y}")
        ags_ano = database.listar_agendamentos(
            data_inicio=f"{ano_y:04d}-01-01",
            data_fim=f"{ano_y:04d}-12-31",
            incluir_aniversarios=exibir_aniv,
        )

        for linha in range(3):
            cols_y = st.columns(4)
            for col_idx in range(4):
                mes_num = linha * 4 + col_idx + 1
                prefix_m = f"{ano_y:04d}-{mes_num:02d}"
                ags_m = [a for a in ags_ano if str(a.get("inicio_sessao", "")).startswith(prefix_m)]
                atendidos_m = sum(1 for a in ags_m if a.get("status_consulta") == 1)
                pendentes_m = sum(1 for a in ags_m if a.get("status_consulta") == 4 and a.get("tipo_consulta") != 4)
                faltas_m = sum(1 for a in ags_m if a.get("status_consulta") == 2)

                with cols_y[col_idx]:
                    with st.container(border=True):
                        st.markdown(f"#### {database.MESES_MAP[mes_num]}")
                        st.caption(
                            f"Total: **{len(ags_m)}** | ✅ Atendidos: **{atendidos_m}** | "
                            f"🗓️ Pendentes: **{pendentes_m}** | ❌ Faltas: **{faltas_m}**"
                        )
                        st.button(
                            f"Abrir {database.MESES_MAP[mes_num]}",
                            key=f"btn_yr_m_{mes_num}",
                            use_container_width=True,
                            on_click=_ag_abrir_mes,
                            args=(ano_y, mes_num),
                        )


# ===========================================================================
# PÁGINA 3: PACIENTES (Pacientes.razor, Create.razor, Edit.razor, PacienteForm.razor)
# ===========================================================================
elif pag_atual == "pacientes":
    col_tp, col_busca, col_status_f, col_novo_p = st.columns([2, 2, 1.2, 1.2])
    with col_tp:
        st.title("👥 Pacientes")
    with col_busca:
        st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
        busca_pac = st.text_input("🔍 Filtrar por Nome, CPF, E-mail ou Telefone:", value="", placeholder="Digite para buscar...", label_visibility="collapsed")
    with col_status_f:
        st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
        filtro_ativo_pac = st.selectbox(
            "Status:",
            options=["Todos", "Ativos", "Inativos"],
            label_visibility="collapsed",
            key="pac_filtro_status",
        )
    with col_novo_p:
        st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
        if st.button("➕ Novo Paciente", type="primary", use_container_width=True, key="btn_novo_paciente"):
            modal_formulario_paciente(None)

    todos_pacientes = database.listar_pacientes(
        apenas_ativos=(filtro_ativo_pac == "Ativos"),
        busca=busca_pac,
    )
    if filtro_ativo_pac == "Inativos":
        todos_pacientes = [p for p in todos_pacientes if int(p.get("ativo") or 1) == 2]

    with st.container(border=True):
        st.caption(f"**Total de pacientes cadastrados (listados): {len(todos_pacientes)}**")

        if not todos_pacientes:
            st.info("Nenhum paciente encontrado. Clique em **➕ Novo Paciente** para cadastrar.")
        else:
            # Tabela formatada + ações por paciente
            linhas_df = []
            for p in todos_pacientes:
                linhas_df.append(
                    {
                        "ID": p["id"],
                        "Nome": p.get("nome") or "",
                        "Email": p.get("email") or "",
                        "Data de Nascimento": formatar_data_br(p.get("data_nascimento")),
                        "Telefone": formatar_telefone(p.get("telefone")),
                        "CPF": formatar_cpf(p.get("cpf")),
                        "CPF Pagador": formatar_cpf(p.get("cpf_pagador")),
                        "Ativo": "🟢 Ativo" if int(p.get("ativo") or 1) == 1 else "🔴 Inativo",
                        "Forma de Pagamento": database.TIPO_PAGAMENTO_MAP.get(
                            database.normalizar_forma_pagamento(p.get("tipo_pagamento") or "1"), "Mensal"
                        ),
                        "Valor da Sessão": formatar_moeda(p.get("valor_sessao")),
                    }
                )

            df_pac = pd.DataFrame(linhas_df)
            evento_sel = st.dataframe(
                df_pac,
                use_container_width=True,
                hide_index=True,
                height=360,
                on_select="rerun",
                selection_mode="single-row",
                key="grid_pacientes_main",
            )

            # Ações rápidas: seleção por nome ou clique na linha da tabela
            st.markdown("##### ⚡ Selecionar Paciente pelo Nome")
            mapa_p_acoes = {p["id"]: p for p in todos_pacientes}
            ids_pac_acoes = list(mapa_p_acoes.keys())

            grid_rows_atual = (
                list(evento_sel.selection.rows)
                if (evento_sel and evento_sel.selection and evento_sel.selection.rows)
                else []
            )
            grid_rows_ant = st.session_state.get("_pac_grid_last_sel", [])
            if grid_rows_atual != grid_rows_ant:
                st.session_state["_pac_grid_last_sel"] = grid_rows_atual
                if grid_rows_atual and 0 <= grid_rows_atual[0] < len(todos_pacientes):
                    st.session_state["sel_pac_acao_rapida"] = todos_pacientes[grid_rows_atual[0]]["id"]

            if st.session_state.get("sel_pac_acao_rapida") not in mapa_p_acoes:
                st.session_state["sel_pac_acao_rapida"] = ids_pac_acoes[0]

            ca1, ca2, ca3, ca4 = st.columns([2.5, 1.1, 1.1, 1.1])
            with ca1:
                pac_acao_id = st.selectbox(
                    "Selecione o paciente pelo nome:",
                    options=ids_pac_acoes,
                    format_func=lambda pid: f"{mapa_p_acoes[pid]['nome']} (CPF: {formatar_cpf(mapa_p_acoes[pid].get('cpf')) or 'N/I'})",
                    label_visibility="collapsed",
                    key="sel_pac_acao_rapida",
                )
            with ca2:
                if st.button("✏️ Editar", type="primary", use_container_width=True, key="btn_edit_pac_sel"):
                    prefix_ed = f"pac_form_{int(pac_acao_id)}"
                    for k_old in list(st.session_state.keys()):
                        if k_old.startswith(prefix_ed):
                            del st.session_state[k_old]
                    modal_formulario_paciente(int(pac_acao_id))
            with ca3:
                if st.button("📋 Abrir Prontuário", use_container_width=True, key="btn_pront_pac_sel"):
                    st.session_state["prontuario_paciente_id"] = int(pac_acao_id)
                    navegar_para("prontuarios")
            with ca4:
                if st.button("🗑️ Excluir Paciente", use_container_width=True, key="btn_del_pac_sel"):
                    st.session_state["confirm_del_paciente_id"] = int(pac_acao_id)

            if st.session_state.get("confirm_del_paciente_id") == int(pac_acao_id):
                nome_del = mapa_p_acoes[pac_acao_id]["nome"]
                st.error(f"⚠️ Você deseja excluir o paciente **{nome_del}**?")
                cd1, cd2, _ = st.columns([1, 1, 2])
                with cd1:
                    if st.button("Sim, confirmar exclusão", type="primary", use_container_width=True, key="btn_yes_del_pac"):
                        database.excluir_paciente(int(pac_acao_id))
                        st.session_state.pop("confirm_del_paciente_id", None)
                        st.toast(f"🗑️ Paciente '{nome_del}' excluído.", icon="🗑️")
                        st.rerun()
                with cd2:
                    if st.button("Cancelar", use_container_width=True, key="btn_no_del_pac"):
                        st.session_state.pop("confirm_del_paciente_id", None)
                        st.rerun()


# ===========================================================================
# PÁGINA 4: PAGAMENTOS (Pagamentos.razor)
# ===========================================================================
elif pag_atual == "pagamentos":
    col_tpg, col_btn_add_pg = st.columns([3, 1.2])
    with col_tpg:
        st.title("💳 Controle de Pagamentos")
    with col_btn_add_pg:
        st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
        if st.button("➕ Adicionar Novo Pagamento", type="primary", use_container_width=True, key="btn_novo_pagamento"):
            modal_formulario_pagamento(None)

    pacientes_todos = database.listar_pacientes(apenas_ativos=False)
    mapa_pac_pg = {0: "Todos os Pacientes"}
    for p in pacientes_todos:
        mapa_pac_pg[p["id"]] = p["nome"]

    if "filtro_pag_paciente_id" not in st.session_state:
        st.session_state["filtro_pag_paciente_id"] = 0
    if "filtro_pag_ano" not in st.session_state:
        st.session_state["filtro_pag_ano"] = datetime.now().year
    if "filtro_pag_mes" not in st.session_state:
        st.session_state["filtro_pag_mes"] = 0
    if "filtro_pag_forma" not in st.session_state:
        st.session_state["filtro_pag_forma"] = "Todas"

    def _limpar_filtros_pag() -> None:
        st.session_state["filtro_pag_paciente_id"] = 0
        st.session_state["filtro_pag_mes"] = 0
        st.session_state["filtro_pag_forma"] = "Todas"
        st.session_state["ui_f_pag_pac"] = 0
        st.session_state["ui_f_pag_mes"] = 0
        st.session_state["ui_f_pag_forma"] = "Todas"

    # Sincroniza filtros vindos de Alertas (quando filtro_pag_* muda externamente)
    if st.session_state.get("_pag_sync_pac") != st.session_state["filtro_pag_paciente_id"]:
        st.session_state["ui_f_pag_pac"] = st.session_state["filtro_pag_paciente_id"]
        st.session_state["_pag_sync_pac"] = st.session_state["filtro_pag_paciente_id"]
    if st.session_state.get("_pag_sync_mes") != st.session_state["filtro_pag_mes"]:
        st.session_state["ui_f_pag_mes"] = st.session_state["filtro_pag_mes"]
        st.session_state["_pag_sync_mes"] = st.session_state["filtro_pag_mes"]
    if st.session_state.get("_pag_sync_ano") != st.session_state["filtro_pag_ano"]:
        st.session_state["ui_f_pag_ano"] = int(st.session_state["filtro_pag_ano"])
        st.session_state["_pag_sync_ano"] = int(st.session_state["filtro_pag_ano"])

    # Barra de Filtros em Cards + Botão "Todos"
    cf_card1, cf_card2, cf_card3, cf_card4, cf_card5 = st.columns([2.0, 0.95, 1.25, 1.35, 0.85])
    with cf_card1:
        with st.container(border=True):
            st.markdown("**1. Pacientes**")
            opcoes_pac_ids = list(mapa_pac_pg.keys())
            if st.session_state.get("ui_f_pag_pac") not in opcoes_pac_ids:
                st.session_state["ui_f_pag_pac"] = 0
            f_pac_id = st.selectbox(
                "Selecione o paciente:",
                options=opcoes_pac_ids,
                format_func=lambda k: mapa_pac_pg[k],
                label_visibility="collapsed",
                key="ui_f_pag_pac",
            )
            st.session_state["filtro_pag_paciente_id"] = f_pac_id
            st.session_state["_pag_sync_pac"] = f_pac_id
    with cf_card2:
        with st.container(border=True):
            st.markdown("**2. Ano**")
            f_ano = st.number_input(
                "Ano:",
                min_value=2000,
                max_value=2100,
                step=1,
                label_visibility="collapsed",
                key="ui_f_pag_ano",
            )
            st.session_state["filtro_pag_ano"] = int(f_ano)
            st.session_state["_pag_sync_ano"] = int(f_ano)
    with cf_card3:
        with st.container(border=True):
            st.markdown("**3. Mês**")
            opcoes_mes = [0] + list(database.MESES_MAP.keys())
            if st.session_state.get("ui_f_pag_mes") not in opcoes_mes:
                st.session_state["ui_f_pag_mes"] = 0
            f_mes = st.selectbox(
                "Selecione o mês:",
                options=opcoes_mes,
                format_func=lambda m: "Todos os Meses" if m == 0 else f"{m:02d} - {database.MESES_MAP[m]}",
                label_visibility="collapsed",
                key="ui_f_pag_mes",
            )
            st.session_state["filtro_pag_mes"] = f_mes
            st.session_state["_pag_sync_mes"] = f_mes
    with cf_card4:
        with st.container(border=True):
            st.markdown("**4. Forma de Pagamento**")
            if st.session_state.get("ui_f_pag_forma") not in ("Todas", "1", "2"):
                st.session_state["ui_f_pag_forma"] = "Todas"
            f_forma = st.selectbox(
                "Forma de Pagamento:",
                options=["Todas", "1", "2"],
                format_func=lambda fp: "Todas" if fp == "Todas" else database.TIPO_PAGAMENTO_MAP[fp],
                label_visibility="collapsed",
                key="ui_f_pag_forma",
            )
            st.session_state["filtro_pag_forma"] = f_forma
    with cf_card5:
        st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
        st.button(
            "🔄 Todos",
            use_container_width=True,
            help="Limpar filtros e exibir todos os pagamentos",
            key="btn_pag_todos",
            on_click=_limpar_filtros_pag,
        )

    pagamentos_lista = database.listar_pagamentos(
        paciente_id=f_pac_id if f_pac_id > 0 else None,
        mes=f_mes if f_mes > 0 else None,
        ano=int(f_ano) if f_ano > 0 else None,
        forma_pagamento=f_forma if f_forma in ("1", "2") else None,
    )

    total_pago = sum(float(pg.get("valor") or 0.0) for pg in pagamentos_lista if int(pg.get("status_pagamento") or 2) == 1)
    total_aberto = sum(float(pg.get("valor") or 0.0) for pg in pagamentos_lista if int(pg.get("status_pagamento") or 2) == 2)

    # Rodapé/Resumo Financeiro em destaque (Verde para Total Pago, Vermelho para Total Em Aberto)
    ct1, ct2, ct3 = st.columns(3)
    with ct1:
        with st.container(border=True):
            st.markdown(
                f"<div style='font-size:0.9rem; color:#9ca3af;'>Total Pago no Período</div>"
                f"<div style='font-size:1.7rem; font-weight:700; color:#22c55e;'>{formatar_moeda(total_pago)}</div>",
                unsafe_allow_html=True,
            )
    with ct2:
        with st.container(border=True):
            st.markdown(
                f"<div style='font-size:0.9rem; color:#9ca3af;'>Total Em Aberto no Período</div>"
                f"<div style='font-size:1.7rem; font-weight:700; color:#ef4444;'>{formatar_moeda(total_aberto)}</div>",
                unsafe_allow_html=True,
            )
    with ct3:
        with st.container(border=True):
            st.markdown(
                f"<div style='font-size:0.9rem; color:#9ca3af;'>Total Geral ({len(pagamentos_lista)} lançamentos)</div>"
                f"<div style='font-size:1.7rem; font-weight:700; color:#60a5fa;'>{formatar_moeda(total_pago + total_aberto)}</div>",
                unsafe_allow_html=True,
            )

    with st.container(border=True):
        if not pagamentos_lista:
            st.info("Nenhum lançamento financeiro encontrado para os filtros selecionados.")
        else:
            linhas_pg = []
            for pg in pagamentos_lista:
                st_pg = int(pg.get("status_pagamento") or 2)
                fp_cod = database.normalizar_forma_pagamento(
                    pg.get("forma_pagamento") or pg.get("paciente_tipo_pagamento") or "1"
                )
                linhas_pg.append(
                    {
                        "ID": pg["id"],
                        "Paciente": pg.get("paciente_nome") or "",
                        "Status Pagamento": "🟢 Pago" if st_pg == 1 else "🔴 Aberto",
                        "Forma de Pagamento": database.TIPO_PAGAMENTO_MAP.get(fp_cod, "Mensal"),
                        "Dia Vencimento": int(pg.get("paciente_dia_vencimento") or 0),
                        "Valor": formatar_moeda(pg.get("valor")),
                        "Mês": database.MESES_MAP.get(int(pg.get("mes") or 1), ""),
                        "Ano": int(pg.get("ano") or datetime.now().year),
                        "Observação": pg.get("observacao") or "",
                    }
                )

            df_pg = pd.DataFrame(linhas_pg)
            ev_pg = st.dataframe(
                df_pg,
                use_container_width=True,
                hide_index=True,
                height=360,
                on_select="rerun",
                selection_mode="single-row",
                key="grid_pagamentos_main",
            )

            mapa_pg_id = {pg["id"]: pg for pg in pagamentos_lista}
            ids_pg_lista = list(mapa_pg_id.keys())

            pg_rows_atual = (
                list(ev_pg.selection.rows)
                if (ev_pg and ev_pg.selection and ev_pg.selection.rows)
                else []
            )
            pg_rows_ant = st.session_state.get("_pg_grid_last_sel", [])
            if pg_rows_atual != pg_rows_ant:
                st.session_state["_pg_grid_last_sel"] = pg_rows_atual
                if pg_rows_atual and 0 <= pg_rows_atual[0] < len(pagamentos_lista):
                    st.session_state["sel_pg_acao_rapida"] = pagamentos_lista[pg_rows_atual[0]]["id"]

            if st.session_state.get("sel_pg_acao_rapida") not in mapa_pg_id:
                st.session_state["sel_pg_acao_rapida"] = ids_pg_lista[0]

            st.markdown("##### ⚡ Selecionar Pagamento pelo Nome")
            cp1, cp2, cp3, cp4 = st.columns([2.6, 1.2, 1.1, 1.1])
            with cp1:
                pg_id_acao = st.selectbox(
                    "Selecione o pagamento pelo nome:",
                    options=ids_pg_lista,
                    format_func=lambda pid: (
                        f"{mapa_pg_id[pid].get('paciente_nome')} — "
                        f"{database.MESES_MAP.get(int(mapa_pg_id[pid].get('mes') or 1))}/{mapa_pg_id[pid].get('ano')} • "
                        f"{database.TIPO_PAGAMENTO_MAP.get(database.normalizar_forma_pagamento(mapa_pg_id[pid].get('forma_pagamento') or mapa_pg_id[pid].get('paciente_tipo_pagamento') or '1'), 'Mensal')} • "
                        f"{formatar_moeda(mapa_pg_id[pid].get('valor'))} [#{pid}]"
                    ),
                    label_visibility="collapsed",
                    key="sel_pg_acao_rapida",
                )
            obj_pg_sel = mapa_pg_id[pg_id_acao]
            with cp2:
                novo_st_rapido = 1 if int(obj_pg_sel.get("status_pagamento") or 2) == 2 else 2
                lbl_toggle = "✅ Marcar como Pago" if novo_st_rapido == 1 else "🔴 Marcar em Aberto"
                if st.button(lbl_toggle, use_container_width=True, key="btn_toggle_pg_status"):
                    database.atualizar_pagamento(
                        int(pg_id_acao),
                        {
                            "paciente_id": obj_pg_sel["paciente_id"],
                            "status_pagamento": novo_st_rapido,
                            "forma_pagamento": database.normalizar_forma_pagamento(
                                obj_pg_sel.get("forma_pagamento") or obj_pg_sel.get("paciente_tipo_pagamento") or "1"
                            ),
                            "valor": obj_pg_sel["valor"],
                            "mes": obj_pg_sel["mes"],
                            "ano": obj_pg_sel["ano"],
                            "observacao": obj_pg_sel.get("observacao", ""),
                        },
                    )
                    st.toast("✅ Status do pagamento atualizado!", icon="💳")
                    st.rerun()
            with cp3:
                if st.button("✏️ Editar", type="primary", use_container_width=True, key="btn_edit_pg_sel"):
                    modal_formulario_pagamento(obj_pg_sel)
            with cp4:
                if st.button("🗑️ Excluir", use_container_width=True, key="btn_del_pg_sel"):
                    database.excluir_pagamento(int(pg_id_acao))
                    st.toast("🗑️ Pagamento excluído!", icon="🗑️")
                    st.rerun()


# ===========================================================================
# PÁGINA 5: PRONTUÁRIO RESUMIDO — FASE 1 (RESUMÃO, SESSÕES, HISTÓRICO, LEGADO)
# ===========================================================================
elif pag_atual == "prontuarios":
    st.title("📋 Prontuário Clínico")
    st.caption(database.RESUMAO_REGRA_DE_OURO)

    pacientes_pront = database.listar_pacientes(apenas_ativos=False)
    if not pacientes_pront:
        st.info("Nenhum paciente cadastrado. Cadastre um paciente na seção **Pacientes** para abrir seu prontuário.")
    else:
        mapa_p_pront = {p["id"]: p for p in pacientes_pront}
        ids_p_pront = list(mapa_p_pront.keys())

        if "prontuario_secao_ativa" not in st.session_state or st.session_state["prontuario_secao_ativa"] not in (
            "Resumão",
            "Sessões",
            "Histórico",
            "Legado",
        ):
            st.session_state["prontuario_secao_ativa"] = "Resumão"

        if "prontuario_paciente_id" not in st.session_state or st.session_state["prontuario_paciente_id"] not in mapa_p_pront:
            st.session_state["prontuario_paciente_id"] = ids_p_pront[0]

        # Sincroniza selectbox quando o paciente muda externamente (Agenda ou Fila de Pendências)
        if st.session_state.get("_pront_sync_pac") != st.session_state["prontuario_paciente_id"]:
            st.session_state["sel_paciente_prontuario"] = st.session_state["prontuario_paciente_id"]
            st.session_state["_pront_sync_pac"] = st.session_state["prontuario_paciente_id"]
        if st.session_state.get("sel_paciente_prontuario") not in mapa_p_pront:
            st.session_state["sel_paciente_prontuario"] = ids_p_pront[0]

        # Callbacks de navegação para a Fila de Pendências
        def _ir_para_resumao_paciente(pid_alvo: int) -> None:
            st.session_state["prontuario_paciente_id"] = int(pid_alvo)
            st.session_state["sel_paciente_prontuario"] = int(pid_alvo)
            st.session_state["_pront_sync_pac"] = int(pid_alvo)
            st.session_state["prontuario_secao_ativa"] = "Resumão"

        def _ir_para_registro_agendamento(pid_alvo: int, ag_id_alvo: int, tipo_alvo: str) -> None:
            reg_exist = database.obter_registro_sessao_por_agendamento(int(ag_id_alvo))
            st.session_state["prontuario_paciente_id"] = int(pid_alvo)
            st.session_state["sel_paciente_prontuario"] = int(pid_alvo)
            st.session_state["_pront_sync_pac"] = int(pid_alvo)
            st.session_state["prontuario_secao_ativa"] = "Sessões"
            st.session_state["prontuario_agendamento_alvo_id"] = int(ag_id_alvo)
            st.session_state["prontuario_tipo_alvo"] = tipo_alvo
            st.session_state["prontuario_registro_editar_id"] = int(reg_exist["id"]) if reg_exist else None
            st.session_state.pop("_pront_sessao_ctx_loaded", None)

        # -------------------------------------------------------------------
        # FILA DISCRETA DE PENDÊNCIAS (SEM CONTEÚDO CLÍNICO, PRAZO 90 DIAS)
        # -------------------------------------------------------------------
        opcoes_janela_pend = {"Últimos 30 dias": 30, "Últimos 90 dias": 90, "Todos": None}
        if "pront_pend_janela" not in st.session_state:
            st.session_state["pront_pend_janela"] = "Últimos 90 dias"
        dias_janela_pend = opcoes_janela_pend.get(st.session_state["pront_pend_janela"], 90)
        pendencias = database.listar_pendencias_prontuario(limite_dias_agenda=dias_janela_pend)
        qtd_pend_res = len(pendencias["resumoes_pendentes"])
        qtd_pend_ses = len(pendencias["sessoes_sem_registro"])
        qtd_pend_fal = len(pendencias["faltas_sem_anotacao"])
        total_pend = pendencias["total_pendencias"]

        rotulo_fila = (
            f"📌 Fila de pendências — {total_pend} item(ns) para atualizar quando der"
            if total_pend > 0
            else "📌 Fila de pendências — tudo em dia"
        )
        with st.expander(rotulo_fila, expanded=False):
            st.caption(
                "Acompanhamento discreto (sem exibir conteúdo clínico). "
                "Resumões sem atualização entram aqui depois de 90 dias."
            )
            cp_j1, cp_j2 = st.columns([1.6, 3.4])
            with cp_j1:
                st.selectbox(
                    "Janela da agenda para sessões/faltas:",
                    options=list(opcoes_janela_pend.keys()),
                    key="pront_pend_janela",
                )
            with cp_j2:
                st.caption(
                    f"Resumões ({qtd_pend_res}) • Sessões atendidas sem registro ({qtd_pend_ses}) • "
                    f"Faltas/cancelamentos sem anotação ({qtd_pend_fal})"
                )

            if total_pend == 0:
                st.caption("Nenhuma pendência no período selecionado.")
            else:
                if pendencias["resumoes_pendentes"]:
                    st.markdown("**Resumões — atualizar quando der**")
                    for item_r in pendencias["resumoes_pendentes"]:
                        c1, c2, c3 = st.columns([2.5, 2.2, 1.3])
                        with c1:
                            st.write(item_r["paciente_nome"])
                        with c2:
                            if item_r["motivo"] == "sem_resumao":
                                st.caption("Sem resumão salvo • atualizar quando der")
                            else:
                                st.caption(
                                    f"Última atualização há {item_r['dias_sem_atualizar']} dias • atualizar quando der"
                                )
                        with c3:
                            st.button(
                                "Abrir resumão",
                                key=f"pend_res_open_{item_r['paciente_id']}",
                                use_container_width=True,
                                on_click=_ir_para_resumao_paciente,
                                args=(int(item_r["paciente_id"]),),
                            )

                if pendencias["sessoes_sem_registro"]:
                    st.markdown("**Sessões atendidas sem registro curto**")
                    for item_s in pendencias["sessoes_sem_registro"]:
                        c1, c2, c3 = st.columns([2.5, 2.2, 1.3])
                        with c1:
                            st.write(item_s["paciente_nome"])
                        with c2:
                            st.caption(f"Atendido em {formatar_datahora_br(item_s['inicio_sessao'])}")
                        with c3:
                            st.button(
                                "Registrar sessão",
                                key=f"pend_ses_open_{item_s['agendamento_id']}",
                                use_container_width=True,
                                on_click=_ir_para_registro_agendamento,
                                args=(
                                    int(item_s["paciente_id"]),
                                    int(item_s["agendamento_id"]),
                                    database.TIPO_REGISTRO_SESSAO,
                                ),
                            )

                if pendencias["faltas_sem_anotacao"]:
                    st.markdown("**Faltas e cancelamentos sem anotação rápida**")
                    for item_f in pendencias["faltas_sem_anotacao"]:
                        c1, c2, c3 = st.columns([2.5, 2.2, 1.3])
                        with c1:
                            st.write(item_f["paciente_nome"])
                        with c2:
                            st_lbl = database.STATUS_CONSULTA_MAP.get(int(item_f.get("status_consulta") or 2), "Falta")
                            st.caption(f"{st_lbl} em {formatar_datahora_br(item_f['inicio_sessao'])}")
                        with c3:
                            st.button(
                                "Anotar motivo",
                                key=f"pend_fal_open_{item_f['agendamento_id']}",
                                use_container_width=True,
                                on_click=_ir_para_registro_agendamento,
                                args=(
                                    int(item_f["paciente_id"]),
                                    int(item_f["agendamento_id"]),
                                    database.TIPO_REGISTRO_FALTA,
                                ),
                            )

        # -------------------------------------------------------------------
        # SELETOR DE PACIENTE + RESUMO DE ESTADO + NAVEGAÇÃO DAS 4 SEÇÕES
        # -------------------------------------------------------------------
        resumoes_pend_ids = {item["paciente_id"] for item in pendencias["resumoes_pendentes"]}

        with st.container(border=True):
            c_sel_p, c_meta_p = st.columns([2.6, 2.4])
            with c_sel_p:
                pac_pront_id = st.selectbox(
                    "👤 Paciente:",
                    options=ids_p_pront,
                    format_func=lambda pid: (
                        f"{mapa_p_pront[pid]['nome']} "
                        f"({'Ativo' if mapa_p_pront[pid].get('ativo') == 1 else 'Inativo'})"
                        + (" • atualizar quando der" if pid in resumoes_pend_ids else "")
                    ),
                    key="sel_paciente_prontuario",
                )
                if pac_pront_id != st.session_state.get("prontuario_paciente_id"):
                    st.session_state["prontuario_paciente_id"] = pac_pront_id
                    st.session_state["_pront_sync_pac"] = pac_pront_id
                    st.session_state.pop("prontuario_agendamento_alvo_id", None)
                    st.session_state.pop("prontuario_registro_editar_id", None)
                    st.session_state.pop("_pront_sessao_ctx_loaded", None)

            pac_atual_obj = mapa_p_pront[pac_pront_id]
            status_resumao = database.obter_status_resumao_paciente(int(pac_pront_id))
            estado_pront = database.obter_estado_prontuario(int(pac_pront_id))
            eh_ativo_pac = int(pac_atual_obj.get("ativo") or 1) == 1

            with c_meta_p:
                st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
                if status_resumao["tem_resumao"]:
                    st.caption(
                        f"Resumão **v{status_resumao['versao_atual']}** • "
                        f"**{status_resumao['campos_preenchidos']}/8** campos estruturados • "
                        f"Salvo em {formatar_datahora_br(status_resumao['ultima_atualizacao'])}"
                    )
                else:
                    st.caption("Resumão ainda não iniciado • salvar parcial sempre permitido")

                badges_html = []
                if eh_ativo_pac and status_resumao["pendente_atualizacao"]:
                    badges_html.append('<span class="badge-discreto">atualizar quando der</span>')
                if int(estado_pront.get("migrado") or 0) == 1:
                    if int(estado_pront.get("legado_somente_leitura") or 0) == 1:
                        badges_html.append('<span class="badge-discreto">🔒 Migrado • Legado somente leitura</span>')
                    else:
                        badges_html.append('<span class="badge-discreto">🔓 Migrado • Legado destravado</span>')
                else:
                    badges_html.append('<span class="badge-discreto">Legado preservado (aberto)</span>')

                if badges_html:
                    st.markdown(" ".join(badges_html), unsafe_allow_html=True)

            secao_pront = (
                st.segmented_control(
                    "Seção do Prontuário:",
                    options=["Resumão", "Sessões", "Histórico", "Legado"],
                    label_visibility="collapsed",
                    key="prontuario_secao_ativa",
                )
                or "Resumão"
            )

        # ===================================================================
        # SEÇÃO 1: RESUMÃO (8 CAMPOS + CAMPO LIVRE + RASCUNHO + USAR COMO BASE)
        # ===================================================================
        if secao_pront == "Resumão":
            pid_int = int(pac_pront_id)
            resumao_atual = database.obter_resumao_atual(pid_int)
            rascunho_atual = database.obter_rascunho_resumao(pid_int)
            tem_rascunho_pendente = database.rascunho_difere_do_resumao(rascunho_atual, resumao_atual)

            nonce_res = int(st.session_state.get("_pront_resumao_nonce", 0))
            chave_carga_res = (pid_int, nonce_res)
            if st.session_state.get("_pront_resumao_loaded_key") != chave_carga_res:
                fonte_dados = rascunho_atual if tem_rascunho_pendente else (resumao_atual or {})
                for ch in database.RESUMAO_TODAS_CHAVES:
                    st.session_state[f"resumao_{pid_int}_{ch}"] = str(fonte_dados.get(ch) or "")
                st.session_state["_pront_resumao_loaded_key"] = chave_carga_res
                st.session_state.pop(f"_confirm_onde_paramos_{pid_int}", None)

            def _cb_autosave_resumao(pid_cb: int) -> None:
                dados_draft = {
                    ch: st.session_state.get(f"resumao_{pid_cb}_{ch}", "")
                    for ch in database.RESUMAO_TODAS_CHAVES
                }
                database.salvar_rascunho_resumao(pid_cb, dados_draft)

            def _cb_descartar_rascunho_resumao(pid_cb: int) -> None:
                database.descartar_rascunho_resumao(pid_cb)
                base_salva = database.obter_resumao_atual(pid_cb) or {}
                for ch in database.RESUMAO_TODAS_CHAVES:
                    st.session_state[f"resumao_{pid_cb}_{ch}"] = str(base_salva.get(ch) or "")
                st.session_state["_pront_resumao_nonce"] = int(st.session_state.get("_pront_resumao_nonce", 0)) + 1
                st.session_state.pop(f"_confirm_onde_paramos_{pid_cb}", None)

            def _cb_aplicar_fio_onde_paramos(pid_cb: int, texto_fio: str, modo: str) -> None:
                chave_op = f"resumao_{pid_cb}_onde_paramos"
                atual_op = str(st.session_state.get(chave_op) or "").strip()
                if modo == "acrescentar" and atual_op:
                    st.session_state[chave_op] = f"{atual_op}\n\n{texto_fio}"
                else:
                    st.session_state[chave_op] = texto_fio
                st.session_state.pop(f"_confirm_onde_paramos_{pid_cb}", None)
                _cb_autosave_resumao(pid_cb)

            if tem_rascunho_pendente and rascunho_atual:
                with st.container(border=True):
                    cr1, cr2 = st.columns([3.5, 1.3])
                    with cr1:
                        st.info(
                            f"📝 Rascunho automático recuperado ({formatar_datahora_br(rascunho_atual.get('atualizado_em'))}). "
                            "Ele só vira nova versão quando você clicar em **Salvar Resumão**."
                        )
                    with cr2:
                        st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
                        st.button(
                            "🗑️ Descartar rascunho",
                            key=f"btn_desc_draft_top_{pid_int}",
                            use_container_width=True,
                            on_click=_cb_descartar_rascunho_resumao,
                            args=(pid_int,),
                        )

            with st.container(border=True):
                st.subheader(f"📄 Resumão — {pac_atual_obj['nome']}")
                st.caption(
                    "Oito perguntas-chave (1 a 3 frases por resposta) + campo livre opcional. "
                    "Nenhum campo é obrigatório; o rascunho é salvo automaticamente ao sair/confirmar cada campo."
                )

                # Campos 1 a 6 em pares de colunas
                campos_est = database.RESUMAO_CAMPOS_ESTRUTURADOS
                for idx_par in range(0, 6, 2):
                    col_a, col_b = st.columns(2)
                    for col_atual, campo_cfg in ((col_a, campos_est[idx_par]), (col_b, campos_est[idx_par + 1])):
                        with col_atual:
                            st.markdown(f"**{campo_cfg['titulo']}**")
                            st.caption(campo_cfg["orientacao"])
                            st.text_area(
                                campo_cfg["titulo"],
                                height=110,
                                label_visibility="collapsed",
                                key=f"resumao_{pid_int}_{campo_cfg['chave']}",
                                on_change=_cb_autosave_resumao,
                                args=(pid_int,),
                            )

                # Campo 7: Onde paramos + botão "Usar como base" (fio da última sessão, sem preencher sozinho)
                campo_7 = campos_est[6]
                ultimo_fio = database.obter_ultimo_fio_sessao(pid_int)
                c7_tit, c7_btn = st.columns([3.4, 1.6])
                with c7_tit:
                    st.markdown(f"**{campo_7['titulo']}**")
                    st.caption(campo_7["orientacao"])
                with c7_btn:
                    if ultimo_fio:
                        texto_fio_ult = str(ultimo_fio.get("fio_proxima_sessao") or "").strip()
                        dt_fio_ult = formatar_data_br(ultimo_fio.get("data_sessao"))
                        if st.button(
                            "🧵 Usar como base",
                            key=f"btn_usar_base_fio_{pid_int}",
                            help=f"Trazer o fio da última sessão ({dt_fio_ult}) para editar, sem salvar automaticamente.",
                            use_container_width=True,
                        ):
                            atual_op_val = str(st.session_state.get(f"resumao_{pid_int}_onde_paramos") or "").strip()
                            if atual_op_val:
                                st.session_state[f"_confirm_onde_paramos_{pid_int}"] = texto_fio_ult
                            else:
                                _cb_aplicar_fio_onde_paramos(pid_int, texto_fio_ult, "substituir")
                                st.toast("🧵 Fio da última sessão carregado em 'Onde paramos' (rascunho).", icon="🧵")
                                st.rerun()
                    else:
                        st.button(
                            "🧵 Usar como base",
                            key=f"btn_usar_base_fio_dis_{pid_int}",
                            disabled=True,
                            help="Disponível quando houver pelo menos uma sessão com 'Fio para a próxima sessão' preenchido.",
                            use_container_width=True,
                        )

                fio_pendente_conf = st.session_state.get(f"_confirm_onde_paramos_{pid_int}")
                if fio_pendente_conf:
                    with st.container(border=True):
                        st.warning("O campo **Onde paramos** já possui texto. Como deseja usar o fio da última sessão?")
                        st.text(fio_pendente_conf)
                        cf1, cf2, cf3 = st.columns(3)
                        with cf1:
                            st.button(
                                "Substituir",
                                type="primary",
                                use_container_width=True,
                                key=f"btn_op_sub_{pid_int}",
                                on_click=_cb_aplicar_fio_onde_paramos,
                                args=(pid_int, fio_pendente_conf, "substituir"),
                            )
                        with cf2:
                            st.button(
                                "Acrescentar",
                                use_container_width=True,
                                key=f"btn_op_add_{pid_int}",
                                on_click=_cb_aplicar_fio_onde_paramos,
                                args=(pid_int, fio_pendente_conf, "acrescentar"),
                            )
                        with cf3:
                            if st.button("Cancelar", use_container_width=True, key=f"btn_op_canc_{pid_int}"):
                                st.session_state.pop(f"_confirm_onde_paramos_{pid_int}", None)
                                st.rerun()

                st.text_area(
                    campo_7["titulo"],
                    height=110,
                    label_visibility="collapsed",
                    key=f"resumao_{pid_int}_{campo_7['chave']}",
                    on_change=_cb_autosave_resumao,
                    args=(pid_int,),
                )

                # Campo 8: O que pensar depois
                campo_8 = campos_est[7]
                st.markdown(f"**{campo_8['titulo']}**")
                st.caption(campo_8["orientacao"])
                st.text_area(
                    campo_8["titulo"],
                    height=110,
                    label_visibility="collapsed",
                    key=f"resumao_{pid_int}_{campo_8['chave']}",
                    on_change=_cb_autosave_resumao,
                    args=(pid_int,),
                )

                # Campo livre opcional e sem orientação: "O que não coube nos campos"
                st.markdown(f"**{database.RESUMAO_CAMPO_LIVRE['titulo']}**")
                st.text_area(
                    database.RESUMAO_CAMPO_LIVRE["titulo"],
                    height=110,
                    label_visibility="collapsed",
                    key=f"resumao_{pid_int}_{database.RESUMAO_CAMPO_LIVRE['chave']}",
                    on_change=_cb_autosave_resumao,
                    args=(pid_int,),
                )

                dados_form_atual = {
                    ch: st.session_state.get(f"resumao_{pid_int}_{ch}", "")
                    for ch in database.RESUMAO_TODAS_CHAVES
                }
                qtd_preenchidos_form = database.contar_campos_resumao(dados_form_atual)
                st.caption(
                    f"Completude do resumão: **{qtd_preenchidos_form} de 8** campos estruturados preenchidos "
                    "(o campo livre é opcional e também entra no histórico de versões)."
                )

                ca_s1, ca_s2 = st.columns([2.2, 1.2])
                with ca_s1:
                    if st.button(
                        "💾 Salvar Resumão (nova versão)",
                        type="primary",
                        use_container_width=True,
                        key=f"btn_salvar_resumao_{pid_int}",
                    ):
                        res_save = database.salvar_resumao(pid_int, dados_form_atual)
                        if res_save.get("salvo"):
                            st.session_state["_pront_resumao_nonce"] = nonce_res + 1
                            st.toast(
                                f"✅ Resumão salvo como versão v{res_save['versao']} ({res_save['campos_preenchidos']}/8 campos).",
                                icon="📋",
                            )
                            st.rerun()
                        elif res_save.get("motivo") == "sem_alteracoes":
                            st.session_state["_pront_resumao_nonce"] = nonce_res + 1
                            st.info("Nenhuma alteração em relação à última versão salva (nenhuma versão duplicada foi criada).")
                            st.rerun()
                        else:
                            st.warning("Escreva em pelo menos um campo para salvar o primeiro Resumão.")
                with ca_s2:
                    st.button(
                        "🗑️ Descartar rascunho",
                        use_container_width=True,
                        disabled=not tem_rascunho_pendente,
                        key=f"btn_desc_draft_bot_{pid_int}",
                        on_click=_cb_descartar_rascunho_resumao,
                        args=(pid_int,),
                    )

        # ===================================================================
        # SEÇÃO 2: SESSÕES (REGISTRO CURTO 4+1 CAMPOS & FALTA/CANCELAMENTO)
        # ===================================================================
        elif secao_pront == "Sessões":
            pid_int = int(pac_pront_id)
            ags_pac = database.listar_agendamentos(paciente_id=pid_int, incluir_aniversarios=False)
            ags_pac_desc = list(reversed(ags_pac))
            mapa_ags_pac = {int(a["id"]): a for a in ags_pac_desc}

            ag_alvo_id = st.session_state.get("prontuario_agendamento_alvo_id")
            if ag_alvo_id and int(ag_alvo_id) not in mapa_ags_pac:
                ag_alvo_id = None
                st.session_state.pop("prontuario_agendamento_alvo_id", None)

            reg_edit_id = st.session_state.get("prontuario_registro_editar_id")
            reg_edit_obj = database.obter_registro_sessao_por_id(int(reg_edit_id)) if reg_edit_id else None
            if reg_edit_obj and int(reg_edit_obj.get("paciente_id") or 0) != pid_int:
                reg_edit_obj = None
                reg_edit_id = None
                st.session_state.pop("prontuario_registro_editar_id", None)

            # Evita duplicidade por agendamento: se já existir registro para o agendamento alvo, abre o existente
            if reg_edit_obj is None and ag_alvo_id:
                reg_exist_ag = database.obter_registro_sessao_por_agendamento(int(ag_alvo_id))
                if reg_exist_ag:
                    reg_edit_obj = reg_exist_ag
                    reg_edit_id = int(reg_exist_ag["id"])
                    st.session_state["prontuario_registro_editar_id"] = reg_edit_id

            chave_rasc_sess = f"pac_{pid_int}_reg_{reg_edit_id or 0}_ag_{ag_alvo_id or 0}"
            sess_nonce = int(st.session_state.get("_pront_sessao_nonce", 0))
            rasc_sess = database.obter_rascunho_sessao(chave_rasc_sess)

            if st.session_state.get("_pront_sessao_ctx_loaded") != (chave_rasc_sess, sess_nonce):
                if rasc_sess:
                    tipo_ini = rasc_sess.get("tipo_registro") or database.TIPO_REGISTRO_SESSAO
                    dt_s_ini = database._parse_dt(rasc_sess.get("data_sessao")) if rasc_sess.get("data_sessao") else datetime.now()
                    fonte_s = rasc_sess
                elif reg_edit_obj:
                    tipo_ini = reg_edit_obj.get("tipo_registro") or database.TIPO_REGISTRO_SESSAO
                    dt_s_ini = database._parse_dt(reg_edit_obj.get("data_sessao"))
                    fonte_s = reg_edit_obj
                elif ag_alvo_id and int(ag_alvo_id) in mapa_ags_pac:
                    ag_ref = mapa_ags_pac[int(ag_alvo_id)]
                    tipo_ini = st.session_state.get("prontuario_tipo_alvo") or (
                        database.TIPO_REGISTRO_FALTA
                        if int(ag_ref.get("status_consulta") or 4) in (2, 3)
                        else database.TIPO_REGISTRO_SESSAO
                    )
                    dt_s_ini = database._parse_dt(ag_ref.get("inicio_sessao"))
                    fonte_s = {}
                else:
                    tipo_ini = st.session_state.get("prontuario_tipo_alvo") or database.TIPO_REGISTRO_SESSAO
                    dt_s_ini = datetime.now()
                    fonte_s = {}

                st.session_state["psess_tipo"] = tipo_ini
                st.session_state["psess_data"] = dt_s_ini.date()
                st.session_state["psess_hora"] = dt_s_ini.time().replace(second=0, microsecond=0)
                st.session_state["psess_o_que_apareceu_hoje"] = str(fonte_s.get("o_que_apareceu_hoje") or "")
                st.session_state["psess_fala_ou_cena"] = str(fonte_s.get("fala_ou_cena") or "")
                st.session_state["psess_como_eu_me_senti"] = str(fonte_s.get("como_eu_me_senti") or "")
                st.session_state["psess_fio_proxima_sessao"] = str(fonte_s.get("fio_proxima_sessao") or "")
                st.session_state["psess_anotacao_livre"] = str(fonte_s.get("anotacao_livre") or "")
                st.session_state["psess_motivo_enquadre"] = str(fonte_s.get("motivo_enquadre") or "")
                st.session_state["psess_supervisao"] = bool(int(fonte_s.get("levar_supervisao_terapia") or 0))
                st.session_state["_pront_sessao_ctx_loaded"] = (chave_rasc_sess, sess_nonce)

            def _cb_autosave_sessao(chave_cb: str, pid_cb: int, ag_cb: Optional[int], reg_cb: Optional[int]) -> None:
                d_cb = st.session_state.get("psess_data") or date.today()
                h_cb = st.session_state.get("psess_hora") or dt_time(9, 0)
                dt_comb = datetime.combine(d_cb, h_cb).strftime("%Y-%m-%d %H:%M:%S")
                database.salvar_rascunho_sessao(
                    chave_cb,
                    pid_cb,
                    {
                        "agendamento_id": ag_cb,
                        "registro_id": reg_cb,
                        "tipo_registro": st.session_state.get("psess_tipo", database.TIPO_REGISTRO_SESSAO),
                        "data_sessao": dt_comb,
                        "o_que_apareceu_hoje": st.session_state.get("psess_o_que_apareceu_hoje", ""),
                        "fala_ou_cena": st.session_state.get("psess_fala_ou_cena", ""),
                        "como_eu_me_senti": st.session_state.get("psess_como_eu_me_senti", ""),
                        "fio_proxima_sessao": st.session_state.get("psess_fio_proxima_sessao", ""),
                        "anotacao_livre": st.session_state.get("psess_anotacao_livre", ""),
                        "motivo_enquadre": st.session_state.get("psess_motivo_enquadre", ""),
                        "levar_supervisao_terapia": bool(st.session_state.get("psess_supervisao", False)),
                    },
                )

            def _cb_descartar_rasc_sess(chave_cb: str) -> None:
                database.descartar_rascunho_sessao(chave_cb)
                st.session_state["_pront_sessao_nonce"] = int(st.session_state.get("_pront_sessao_nonce", 0)) + 1

            def _cb_limpar_contexto_sessao() -> None:
                st.session_state.pop("prontuario_agendamento_alvo_id", None)
                st.session_state.pop("prontuario_registro_editar_id", None)
                st.session_state.pop("prontuario_tipo_alvo", None)
                st.session_state["_pront_sessao_nonce"] = int(st.session_state.get("_pront_sessao_nonce", 0)) + 1

            with st.container(border=True):
                if reg_edit_obj:
                    st.subheader(f"✏️ Editando registro #{reg_edit_obj['id']} (v{reg_edit_obj.get('versao', 1)}) — {pac_atual_obj['nome']}")
                else:
                    st.subheader(f"📝 Novo Registro — {pac_atual_obj['nome']}")

                if rasc_sess:
                    cr_s1, cr_s2 = st.columns([3.5, 1.3])
                    with cr_s1:
                        st.info(
                            f"📝 Rascunho automático recuperado ({formatar_datahora_br(rasc_sess.get('atualizado_em'))})."
                        )
                    with cr_s2:
                        st.button(
                            "🗑️ Descartar rascunho",
                            key="btn_desc_rasc_sess",
                            use_container_width=True,
                            on_click=_cb_descartar_rasc_sess,
                            args=(chave_rasc_sess,),
                        )

                # Vínculo opcional à agenda
                opcoes_ag_vinc = [0] + list(mapa_ags_pac.keys())
                ag_sel_default = int(ag_alvo_id) if ag_alvo_id else (int(reg_edit_obj["agendamento_id"]) if (reg_edit_obj and reg_edit_obj.get("agendamento_id") in mapa_ags_pac) else 0)
                idx_ag_vinc = opcoes_ag_vinc.index(ag_sel_default) if ag_sel_default in opcoes_ag_vinc else 0

                def _formatar_ag_opcao(aid_opt: int) -> str:
                    if aid_opt == 0:
                        return "Registro manual (sem vínculo à agenda)"
                    ag_o = mapa_ags_pac[aid_opt]
                    st_o = database.STATUS_CONSULTA_MAP.get(int(ag_o.get("status_consulta") or 4), "")
                    reg_ja = database.obter_registro_sessao_por_agendamento(aid_opt)
                    sufixo_ja = " [já registrado]" if reg_ja else ""
                    return f"{formatar_datahora_br(ag_o['inicio_sessao'])} — {st_o}{sufixo_ja}"

                cv1, cv2, cv3 = st.columns([2.4, 1.1, 1.0])
                with cv1:
                    ag_escolhido = st.selectbox(
                        "🗓️ Vínculo com a Agenda (opcional):",
                        options=opcoes_ag_vinc,
                        index=idx_ag_vinc,
                        format_func=_formatar_ag_opcao,
                        key=f"sel_ag_vinc_{pid_int}_{sess_nonce}",
                    )
                    ag_final_id = int(ag_escolhido) if ag_escolhido > 0 else None
                    if ag_final_id != ag_alvo_id and not reg_edit_obj:
                        st.session_state["prontuario_agendamento_alvo_id"] = ag_final_id
                        if ag_final_id and ag_final_id in mapa_ags_pac:
                            st_ag_n = int(mapa_ags_pac[ag_final_id].get("status_consulta") or 4)
                            st.session_state["prontuario_tipo_alvo"] = (
                                database.TIPO_REGISTRO_FALTA if st_ag_n in (2, 3) else database.TIPO_REGISTRO_SESSAO
                            )
                        st.session_state.pop("_pront_sessao_ctx_loaded", None)
                        st.rerun()

                with cv2:
                    data_sess_in = st.date_input(
                        "📅 Data:",
                        format="DD/MM/YYYY",
                        key="psess_data",
                        on_change=_cb_autosave_sessao,
                        args=(chave_rasc_sess, pid_int, ag_final_id, reg_edit_id),
                    )
                with cv3:
                    hora_sess_in = st.time_input(
                        "⏰ Hora:",
                        step=timedelta(minutes=15),
                        key="psess_hora",
                        on_change=_cb_autosave_sessao,
                        args=(chave_rasc_sess, pid_int, ag_final_id, reg_edit_id),
                    )

                tipo_reg_sel = st.radio(
                    "Tipo de anotação:",
                    options=[database.TIPO_REGISTRO_SESSAO, database.TIPO_REGISTRO_FALTA],
                    format_func=lambda t: (
                        "🗣️ Registro curto da sessão (4 campos + anotação livre)"
                        if t == database.TIPO_REGISTRO_SESSAO
                        else "📌 Falta / cancelamento (anotação rápida)"
                    ),
                    horizontal=True,
                    key="psess_tipo",
                    on_change=_cb_autosave_sessao,
                    args=(chave_rasc_sess, pid_int, ag_final_id, reg_edit_id),
                )

                if tipo_reg_sel == database.TIPO_REGISTRO_SESSAO:
                    st.caption("5 minutinhos, logo depois • quatro linhas, sem literatura • salvar parcial sempre.")
                    for campo_s in database.SESSAO_CAMPOS_ESTRUTURADOS:
                        st.markdown(f"**{campo_s['titulo']}**")
                        if campo_s["orientacao"]:
                            st.caption(campo_s["orientacao"])
                        st.text_area(
                            campo_s["titulo"],
                            height=80,
                            label_visibility="collapsed",
                            key=f"psess_{campo_s['chave']}",
                            on_change=_cb_autosave_sessao,
                            args=(chave_rasc_sess, pid_int, ag_final_id, reg_edit_id),
                        )

                    # Campo livre curto e sem orientação
                    st.markdown(f"**{database.SESSAO_CAMPO_LIVRE['titulo']}**")
                    st.text_area(
                        database.SESSAO_CAMPO_LIVRE["titulo"],
                        height=75,
                        label_visibility="collapsed",
                        key="psess_anotacao_livre",
                        on_change=_cb_autosave_sessao,
                        args=(chave_rasc_sess, pid_int, ag_final_id, reg_edit_id),
                    )
                else:
                    st.caption("Anotação rápida de motivo/enquadre ligada à falta ou cancelamento (sem preencher os 4 campos da sessão).")
                    st.markdown("**Motivo / enquadre**")
                    st.text_area(
                        "Motivo / enquadre",
                        height=100,
                        label_visibility="collapsed",
                        key="psess_motivo_enquadre",
                        on_change=_cb_autosave_sessao,
                        args=(chave_rasc_sess, pid_int, ag_final_id, reg_edit_id),
                    )

                st.checkbox(
                    "Levar para supervisão ou terapia",
                    key="psess_supervisao",
                    on_change=_cb_autosave_sessao,
                    args=(chave_rasc_sess, pid_int, ag_final_id, reg_edit_id),
                )

                cb_s1, cb_s2 = st.columns([2.2, 1.2])
                with cb_s1:
                    lbl_btn_sess = "💾 Salvar alterações (nova versão)" if reg_edit_obj else "💾 Salvar registro"
                    if st.button(lbl_btn_sess, type="primary", use_container_width=True, key="btn_save_sess_reg"):
                        dt_sess_final = datetime.combine(data_sess_in, hora_sess_in)
                        payload_sess = {
                            "agendamento_id": ag_final_id,
                            "tipo_registro": tipo_reg_sel,
                            "data_sessao": dt_sess_final,
                            "o_que_apareceu_hoje": st.session_state.get("psess_o_que_apareceu_hoje", ""),
                            "fala_ou_cena": st.session_state.get("psess_fala_ou_cena", ""),
                            "como_eu_me_senti": st.session_state.get("psess_como_eu_me_senti", ""),
                            "fio_proxima_sessao": st.session_state.get("psess_fio_proxima_sessao", ""),
                            "anotacao_livre": st.session_state.get("psess_anotacao_livre", ""),
                            "motivo_enquadre": st.session_state.get("psess_motivo_enquadre", ""),
                            "levar_supervisao_terapia": bool(st.session_state.get("psess_supervisao", False)),
                        }
                        res_s = database.salvar_registro_sessao(
                            pid_int,
                            payload_sess,
                            registro_id=reg_edit_id,
                            chave_rascunho=chave_rasc_sess,
                        )
                        if res_s.get("salvo"):
                            _cb_limpar_contexto_sessao()
                            st.toast(f"✅ Registro salvo (v{res_s['versao']})!", icon="📝")
                            st.rerun()
                        elif res_s.get("motivo") == "sem_alteracoes":
                            st.info("Nenhuma alteração em relação à última versão deste registro.")
                        else:
                            st.warning("Preencha pelo menos um campo ou marque a opção antes de salvar.")
                with cb_s2:
                    if reg_edit_obj or ag_alvo_id:
                        st.button(
                            "Cancelar / Novo registro",
                            use_container_width=True,
                            key="btn_cancel_edit_sess",
                            on_click=_cb_limpar_contexto_sessao,
                        )

            # Lista de registros do paciente com filtro de supervisão/terapia
            with st.container(border=True):
                cf_l1, cf_l2, cf_l3 = st.columns([2.2, 1.5, 1.5])
                with cf_l1:
                    st.subheader("📚 Registros de Sessões e Faltas")
                with cf_l2:
                    filtro_sup = st.checkbox(
                        "🔎 Só 'levar para supervisão ou terapia'",
                        value=False,
                        key=f"chk_filtro_sup_{pid_int}",
                    )
                with cf_l3:
                    filtro_tipo_s = st.selectbox(
                        "Filtrar tipo:",
                        options=["Todos", database.TIPO_REGISTRO_SESSAO, database.TIPO_REGISTRO_FALTA],
                        format_func=lambda x: (
                            "Todos"
                            if x == "Todos"
                            else ("Sessões" if x == database.TIPO_REGISTRO_SESSAO else "Faltas / Cancelamentos")
                        ),
                        label_visibility="collapsed",
                        key=f"sel_filtro_tipo_s_{pid_int}",
                    )

                registros_lista = database.listar_registros_sessao(
                    pid_int,
                    apenas_supervisao=filtro_sup,
                    tipo_registro=None if filtro_tipo_s == "Todos" else filtro_tipo_s,
                )

                if not registros_lista:
                    st.caption("Nenhum registro encontrado para os filtros selecionados.")
                else:
                    def _cb_editar_reg(rid_alvo: int, ag_vinc_alvo: Optional[int]) -> None:
                        st.session_state["prontuario_registro_editar_id"] = int(rid_alvo)
                        st.session_state["prontuario_agendamento_alvo_id"] = int(ag_vinc_alvo) if ag_vinc_alvo else None
                        st.session_state.pop("_pront_sessao_ctx_loaded", None)

                    for reg in registros_lista:
                        rid = int(reg["id"])
                        eh_falta = reg.get("tipo_registro") == database.TIPO_REGISTRO_FALTA
                        tipo_tag = "📌 Falta / Cancelamento" if eh_falta else "🗣️ Sessão"
                        sup_tag = " • ⭐ Levar para supervisão/terapia" if int(reg.get("levar_supervisao_terapia") or 0) == 1 else ""
                        vinc_tag = " • Vinculado à agenda" if reg.get("agendamento_id") else " • Registro manual"

                        with st.container(border=True):
                            ch1, ch2, ch3 = st.columns([3.4, 0.8, 0.8])
                            with ch1:
                                st.markdown(
                                    f"**{tipo_tag}** — {formatar_datahora_br(reg.get('data_sessao'))} "
                                    f"*(v{reg.get('versao', 1)}{vinc_tag}{sup_tag})*"
                                )
                            with ch2:
                                st.button(
                                    "✏️ Editar",
                                    key=f"btn_ed_reg_{rid}",
                                    use_container_width=True,
                                    on_click=_cb_editar_reg,
                                    args=(rid, reg.get("agendamento_id")),
                                )
                            with ch3:
                                if st.button("🗑️ Excluir", key=f"btn_ask_del_reg_{rid}", use_container_width=True):
                                    st.session_state["confirm_del_reg_sess_id"] = rid

                            if st.session_state.get("confirm_del_reg_sess_id") == rid:
                                st.warning("⚠️ Deseja excluir este registro e seu histórico de versões?")
                                cd1, cd2, _ = st.columns([1, 1, 2])
                                with cd1:
                                    if st.button("Confirmar exclusão", type="primary", use_container_width=True, key=f"btn_yes_del_reg_{rid}"):
                                        database.excluir_registro_sessao(rid)
                                        st.session_state.pop("confirm_del_reg_sess_id", None)
                                        if st.session_state.get("prontuario_registro_editar_id") == rid:
                                            _cb_limpar_contexto_sessao()
                                        st.toast("🗑️ Registro excluído.", icon="🗑️")
                                        st.rerun()
                                with cd2:
                                    if st.button("Cancelar", use_container_width=True, key=f"btn_no_del_reg_{rid}"):
                                        st.session_state.pop("confirm_del_reg_sess_id", None)
                                        st.rerun()

                            # Exibição estritamente em texto comum (sem unsafe_allow_html)
                            if eh_falta:
                                if (reg.get("motivo_enquadre") or "").strip():
                                    st.caption("Motivo / enquadre")
                                    st.text(reg["motivo_enquadre"])
                            else:
                                for campo_s in database.SESSAO_CAMPOS_ESTRUTURADOS:
                                    val_s = (reg.get(campo_s["chave"]) or "").strip()
                                    if val_s:
                                        st.caption(campo_s["titulo"])
                                        st.text(val_s)
                                val_livre_s = (reg.get("anotacao_livre") or "").strip()
                                if val_livre_s:
                                    st.caption("Anotação livre")
                                    st.text(val_livre_s)

                            # Histórico de versões do registro de sessão (inclui Anotação livre)
                            versoes_reg = database.listar_versoes_registro_sessao(rid)
                            if len(versoes_reg) > 1:
                                with st.expander(f"🕒 Histórico deste registro ({len(versoes_reg)} versões)", expanded=False):
                                    for vr in versoes_reg:
                                        st.markdown(f"**v{vr['versao']}** — {formatar_datahora_br(vr.get('criado_em'))}")
                                        if vr.get("tipo_registro") == database.TIPO_REGISTRO_FALTA:
                                            if (vr.get("motivo_enquadre") or "").strip():
                                                st.caption("Motivo / enquadre")
                                                st.text(vr["motivo_enquadre"])
                                        else:
                                            for campo_s in database.SESSAO_CAMPOS_ESTRUTURADOS:
                                                vv = (vr.get(campo_s["chave"]) or "").strip()
                                                if vv:
                                                    st.caption(campo_s["titulo"])
                                                    st.text(vv)
                                            if (vr.get("anotacao_livre") or "").strip():
                                                st.caption("Anotação livre")
                                                st.text(vr["anotacao_livre"])
                                        st.divider()

        # ===================================================================
        # SEÇÃO 3: HISTÓRICO DE VERSÕES DO RESUMÃO
        # ===================================================================
        elif secao_pront == "Histórico":
            pid_int = int(pac_pront_id)
            versoes_res = database.listar_versoes_resumao(pid_int)

            def _cb_usar_versao_como_base(pid_cb: int, versao_obj: Dict[str, Any]) -> None:
                dados_base = {ch: str(versao_obj.get(ch) or "") for ch in database.RESUMAO_TODAS_CHAVES}
                database.salvar_rascunho_resumao(pid_cb, dados_base)
                for ch, val in dados_base.items():
                    st.session_state[f"resumao_{pid_cb}_{ch}"] = val
                st.session_state["_pront_resumao_nonce"] = int(st.session_state.get("_pront_resumao_nonce", 0)) + 1
                st.session_state["prontuario_secao_ativa"] = "Resumão"

            with st.container(border=True):
                st.subheader(f"🕒 Histórico de Versões do Resumão — {pac_atual_obj['nome']}")
                st.caption(
                    "Versões salvas em ordem decrescente. Clique em **Usar como base no editor** "
                    "para carregar uma versão anterior como rascunho (sem salvar automaticamente)."
                )

                if not versoes_res:
                    st.info("Nenhuma versão do Resumão foi salva ainda para este paciente.")
                else:
                    for ver in versoes_res:
                        v_num = int(ver["versao"])
                        v_dt = formatar_datahora_br(ver.get("criado_em"))
                        v_qtd = int(ver.get("campos_preenchidos") or 0)
                        tem_livre = bool((ver.get("o_que_nao_coube") or "").strip())
                        suf_livre = " + campo livre" if tem_livre else ""

                        with st.expander(f"v{v_num} — {v_dt} ({v_qtd}/8 campos{suf_livre})", expanded=(v_num == int(versoes_res[0]["versao"]))):
                            st.button(
                                "📋 Usar como base no editor",
                                key=f"btn_hist_base_{ver['id']}",
                                on_click=_cb_usar_versao_como_base,
                                args=(pid_int, ver),
                            )
                            for campo_cfg in database.RESUMAO_CAMPOS_ESTRUTURADOS:
                                txt_c = (ver.get(campo_cfg["chave"]) or "").strip()
                                if txt_c:
                                    st.markdown(f"**{campo_cfg['titulo']}**")
                                    st.text(txt_c)
                            txt_livre = (ver.get("o_que_nao_coube") or "").strip()
                            if txt_livre:
                                st.markdown(f"**{database.RESUMAO_CAMPO_LIVRE['titulo']}**")
                                st.text(txt_livre)

        # ===================================================================
        # SEÇÃO 4: LEGADO (PRESERVADO + MIGRAÇÃO EXPLÍCITA + TRAVA SOMENTE LEITURA)
        # ===================================================================
        else:
            pid_int = int(pac_pront_id)
            estado_leg = database.obter_estado_prontuario(pid_int)
            migrado_leg = int(estado_leg.get("migrado") or 0) == 1
            bloqueado_leg = int(estado_leg.get("legado_somente_leitura") or 0) == 1
            tem_resumao_leg = bool(database.obter_resumao_atual(pid_int))

            with st.container(border=True):
                st.subheader(f"🗄️ Prontuário Legado — {pac_atual_obj['nome']}")
                st.caption(
                    "O prontuário antigo (Queixa, Entrevista, Sessões) é preservado integralmente aqui, "
                    "sem apagar nem converter nada automaticamente."
                )

                cl1, cl2 = st.columns([2.8, 1.8])
                with cl1:
                    if migrado_leg and bloqueado_leg:
                        st.info(
                            f"🔒 Paciente migrado em {formatar_datahora_br(estado_leg.get('migrado_em'))}. "
                            "O legado está travado em **somente leitura**."
                        )
                    elif migrado_leg and not bloqueado_leg:
                        st.warning(
                            "🔓 Paciente migrado, mas o legado está **destravado temporariamente** para edição."
                        )
                    else:
                        st.caption(
                            "Paciente ainda não marcado como migrado. Quando terminar de montar o Resumão, "
                            "você pode marcar como migrado para travar o legado em somente leitura."
                        )
                with cl2:
                    if not migrado_leg:
                        if st.button(
                            "✅ Marcar como migrado e travar legado",
                            type="primary",
                            use_container_width=True,
                            disabled=not tem_resumao_leg,
                            help=(
                                "Trava o prontuário legado em somente leitura após migração."
                                if tem_resumao_leg
                                else "Salve ao menos uma versão do Resumão antes de marcar o paciente como migrado."
                            ),
                            key=f"btn_migrar_pac_{pid_int}",
                        ):
                            try:
                                database.marcar_paciente_migrado(pid_int)
                                st.toast("🔒 Paciente migrado e legado travado em somente leitura.", icon="🔒")
                                st.rerun()
                            except ValueError as ex_m:
                                st.warning(str(ex_m))
                    elif bloqueado_leg:
                        if st.button("🔓 Destravar legado", use_container_width=True, key=f"btn_unlock_leg_{pid_int}"):
                            database.definir_trava_legado(pid_int, somente_leitura=False)
                            st.toast("🔓 Legado destravado para edição.", icon="🔓")
                            st.rerun()
                    else:
                        if st.button("🔒 Travar legado novamente", use_container_width=True, key=f"btn_lock_leg_{pid_int}"):
                            database.definir_trava_legado(pid_int, somente_leitura=True)
                            st.toast("🔒 Legado travado em somente leitura.", icon="🔒")
                            st.rerun()

                if not bloqueado_leg:
                    with st.popover("➕ Nova Página/Seção no Legado"):
                        nome_nova_pag = st.text_input("Nome da seção:", placeholder="Ex: Evolução / Laudo", key=f"in_nova_pag_leg_{pid_int}")
                        if st.button("Criar Seção", type="primary", use_container_width=True, key=f"btn_criar_pag_leg_{pid_int}"):
                            if nome_nova_pag.strip():
                                try:
                                    database.criar_pagina_prontuario(pid_int, nome_nova_pag.strip())
                                    st.toast(f"✅ Seção '{nome_nova_pag}' adicionada ao legado!", icon="📋")
                                    st.rerun()
                                except database.ProntuarioLegadoBloqueadoError as ex_bl:
                                    st.error(f"🔒 {ex_bl}")

                paginas_pront = database.listar_prontuarios_paciente(pid_int)
                for pr in paginas_pront:
                    c_pag, c_resumo, c_btn = st.columns([1.5, 3.8, 1.3])
                    with c_pag:
                        st.markdown(f"#### 📄 {pr['pagina']}")
                    with c_resumo:
                        texto_limpo = re.sub(r"<[^>]+>", " ", pr.get("conteudo") or "").strip()
                        if texto_limpo:
                            previa = texto_limpo[:160] + ("..." if len(texto_limpo) > 160 else "")
                            st.caption(previa)
                        else:
                            st.caption("*Sem anotações registradas nesta página.*")
                    with c_btn:
                        lbl_btn_leg = "👁️ Visualizar (somente leitura)" if bloqueado_leg else "📝 Abrir / Editar"
                        if st.button(
                            lbl_btn_leg,
                            key=f"btn_open_pront_{pr['id']}",
                            type="secondary" if bloqueado_leg else "primary",
                            use_container_width=True,
                        ):
                            modal_editar_prontuario(pr, somente_leitura=bloqueado_leg)
                    st.divider()


# ---------------------------------------------------------------------------
# RODAPÉ INSTITUCIONAL (MainLayout.razor)
# ---------------------------------------------------------------------------
st.markdown(
    """
    <div class="rodape-institucional">
        Todos os direitos reservados para <strong>Aparecida Gago Machado</strong> - CRP 06/149382 - aparecidagago@gmail.com
    </div>
    """,
    unsafe_allow_html=True,
)
