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

# Inicializa o banco de dados na primeira execução da sessão (e aplica migrações)
if "db_migrado_v2" not in st.session_state:
    database.init_db()
    st.session_state["db_inicializado"] = True
    st.session_state["db_migrado_v2"] = True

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

        rotulo_registro = {
            2: "📋 Anotar falta no prontuário",
            3: "📋 Anotar cancelamento no prontuário",
        }.get(sc_atual, "📋 Registrar sessão no prontuário")
        if st.button(rotulo_registro, use_container_width=True, key=f"btn_registro_prontuario_ag_{agendamento_id}"):
            st.session_state["prontuario_paciente_id"] = int(ag["paciente_id"])
            st.session_state["sel_paciente_prontuario"] = int(ag["paciente_id"])
            st.session_state["prontuario_forcar_paciente"] = True
            st.session_state["prontuario_agenda_id"] = int(agendamento_id)
            st.session_state.pop("registro_sessao_editando_id", None)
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
# MODAL (@st.dialog) DE PRONTUÁRIO (Prontuarios.razor)
# ---------------------------------------------------------------------------
@st.dialog("📋 Edição de Prontuário Clínico", width="large")
def modal_editar_prontuario(prontuario: Dict[str, Any], legado_travado: bool = False):
    st.markdown(f"### 👤 Prontuário: **{prontuario.get('paciente_nome')}** — Aba: **{prontuario.get('pagina')}**")
    st.caption(f"Última atualização: {prontuario.get('atualizado_em') or 'Recente'}")
    if legado_travado:
        st.info("Prontuário antigo em somente leitura. Destrave o legado na aba Legado para editar.")

    conteudo_atual = prontuario.get("conteudo") or ""
    # Se o conteúdo veio de legado HTML (RadzenHtmlEditor), preserva ou permite edição limpa
    aba_edicao, aba_preview = st.tabs(["✍️ Editor de Prontuário", "👁️ Visualização Formatada"])

    with aba_edicao:
        novo_conteudo = st.text_area(
            "Anotações Clínicas (suporta Markdown e HTML):",
            value=conteudo_atual,
            height=380,
            key=f"txt_pront_{prontuario['id']}",
            disabled=legado_travado,
        )

    with aba_preview:
        with st.container(border=True):
            if novo_conteudo.strip() and legado_travado:
                st.text(novo_conteudo)
            elif novo_conteudo.strip():
                st.markdown(novo_conteudo, unsafe_allow_html=True)
            else:
                st.caption("*Nenhum conteúdo registrado nesta seção ainda.*")

    c1, c2 = st.columns(2)
    with c1:
        if st.button(
            "💾 Salvar Prontuário",
            type="primary",
            use_container_width=True,
            key=f"btn_save_pront_{prontuario['id']}",
            disabled=legado_travado,
        ):
            try:
                database.atualizar_prontuario(
                    int(prontuario["id"]),
                    prontuario.get("pagina") or "Sessões",
                    novo_conteudo,
                )
            except PermissionError as exc:
                st.error(str(exc))
            else:
                st.toast(f"✅ Prontuário ({prontuario.get('pagina')}) salvo com sucesso!", icon="📋")
                st.rerun()
    with c2:
        if st.button("Cancelar", use_container_width=True, key=f"btn_cancel_pront_{prontuario['id']}"):
            st.rerun()

# ---------------------------------------------------------------------------
# PRONTUÁRIO RESUMIDO (FASE 1): RESUMÃO, SESSÕES, HISTÓRICO E LEGADO
# Campos novos são sempre exibidos como texto comum, sem HTML.
# ---------------------------------------------------------------------------
def _resumo_key(paciente_id: int, campo: str) -> str:
    return f"resumo_{int(paciente_id)}_{campo}"


def _coletar_resumo_form(paciente_id: int) -> Dict[str, str]:
    return {
        campo: str(st.session_state.get(_resumo_key(paciente_id, campo)) or "")
        for campo in database.CAMPOS_RESUMO
    }


def _salvar_rascunho_resumo_callback(paciente_id: int) -> None:
    """Autosave do rascunho a cada edição confirmada de um campo do resumão."""
    try:
        rascunho = database.salvar_rascunho_resumo(
            int(paciente_id),
            _coletar_resumo_form(paciente_id),
            versao_base=st.session_state.get("resumo_versao_base"),
        )
        st.session_state["resumo_rascunho_salvo_em"] = (
            rascunho.get("atualizado_em") if rascunho else None
        )
    except Exception:
        st.toast("Não foi possível salvar o rascunho agora.", icon="⚠️")


def _carregar_resumo_no_form(
    paciente_id: int,
    dados: Optional[Dict[str, Any]],
    versao_base: Optional[int],
    fonte: str,
    rascunho_salvo_em: Optional[str] = None,
) -> None:
    dados = dados or {}
    for campo in database.CAMPOS_RESUMO:
        st.session_state[_resumo_key(paciente_id, campo)] = str(dados.get(campo) or "")
    st.session_state["resumo_paciente_carregado"] = int(paciente_id)
    st.session_state["resumo_versao_base"] = versao_base
    st.session_state["resumo_fonte"] = fonte
    st.session_state["resumo_rascunho_salvo_em"] = rascunho_salvo_em


def _inicializar_resumo_form(paciente_id: int, forcar: bool = False) -> None:
    if not forcar and st.session_state.get("resumo_paciente_carregado") == int(paciente_id):
        return
    rascunho = database.obter_rascunho_resumo(int(paciente_id))
    atual = database.obter_resumo_atual(int(paciente_id))
    if rascunho:
        _carregar_resumo_no_form(
            paciente_id,
            rascunho,
            versao_base=rascunho.get("versao_base"),
            fonte="rascunho",
            rascunho_salvo_em=rascunho.get("atualizado_em"),
        )
    else:
        _carregar_resumo_no_form(
            paciente_id,
            atual,
            versao_base=int(atual["versao"]) if atual else None,
            fonte="atual",
        )


def _aplicar_base_resumo_pendente(paciente_id: int) -> None:
    pendente = st.session_state.pop("resumo_base_pendente", None)
    if not pendente or int(pendente.get("paciente_id") or 0) != int(paciente_id):
        if pendente:
            st.session_state["resumo_base_pendente"] = pendente
        return
    atual = database.obter_resumo_atual(int(paciente_id))
    dados = pendente.get("dados") or {}
    _carregar_resumo_no_form(
        paciente_id,
        dados,
        versao_base=int(atual["versao"]) if atual else None,
        fonte=f"versão {pendente.get('versao_origem')} como base",
    )
    # A base escolhida vira rascunho recuperável, nunca versão automática.
    rascunho = database.salvar_rascunho_resumo(
        int(paciente_id), dados, versao_base=st.session_state.get("resumo_versao_base")
    )
    st.session_state["resumo_rascunho_salvo_em"] = (
        rascunho.get("atualizado_em") if rascunho else None
    )


def _abrir_prontuario_paciente(paciente_id: int, agenda_id: Optional[int] = None) -> None:
    st.session_state["prontuario_paciente_id"] = int(paciente_id)
    st.session_state["sel_paciente_prontuario"] = int(paciente_id)
    st.session_state["prontuario_forcar_paciente"] = True
    if agenda_id:
        st.session_state["prontuario_agenda_id"] = int(agenda_id)
        st.session_state.pop("registro_sessao_editando_id", None)
    navegar_para("prontuarios")


def _render_fila_pendencias_prontuario(pendencias: Dict[str, List[Dict[str, Any]]]) -> None:
    resumos = pendencias.get("resumos") or []
    sessoes = pendencias.get("sessoes_sem_registro") or []
    if not resumos and not sessoes:
        return
    with st.expander(
        f"Para quando der — {len(resumos)} resumão(ões) e {len(sessoes)} registro(s) de sessão",
        expanded=False,
    ):
        for item in resumos:
            c_nome, c_selo, c_btn = st.columns([2.5, 1.5, 1])
            with c_nome:
                st.write(item.get("paciente_nome") or "")
            with c_selo:
                st.caption(item.get("selo") or "atualizar quando der")
            with c_btn:
                if st.button(
                    "Abrir",
                    key=f"fila_resumo_{item['paciente_id']}",
                    use_container_width=True,
                ):
                    _abrir_prontuario_paciente(int(item["paciente_id"]))
        if sessoes:
            st.caption("Sessões, faltas e cancelamentos ainda sem registro/anotação:")
            rotulos = {
                "sessao_sem_registro": "sessão sem registro",
                "falta_sem_anotacao": "falta sem anotação",
                "cancelamento_sem_anotacao": "cancelamento sem anotação",
            }
            for item in sessoes:
                c_nome, c_info, c_btn = st.columns([2.5, 1.8, 1])
                with c_nome:
                    st.write(item.get("paciente_nome") or "")
                with c_info:
                    st.caption(
                        f"{formatar_datahora_br(item.get('inicio_sessao'))} · "
                        f"{rotulos.get(item.get('tipo_pendencia'), '')}"
                    )
                with c_btn:
                    if st.button(
                        "Registrar",
                        key=f"fila_sessao_{item['agenda_id']}",
                        use_container_width=True,
                    ):
                        _abrir_prontuario_paciente(
                            int(item["paciente_id"]), agenda_id=int(item["agenda_id"])
                        )


def _render_aba_resumo(paciente: Dict[str, Any], pendencias: Dict[str, List[Dict[str, Any]]]) -> None:
    pid = int(paciente["id"])
    _aplicar_base_resumo_pendente(pid)
    _inicializar_resumo_form(pid)
    atual = database.obter_resumo_atual(pid)
    estado = database.obter_estado_prontuario(pid)
    rascunho = database.obter_rascunho_resumo(pid)

    if any(int(i["paciente_id"]) == pid for i in (pendencias.get("resumos") or [])):
        st.caption("atualizar quando der")
    if atual:
        st.caption(
            f"Versão atual: {atual.get('versao')} · salva em "
            f"{formatar_datahora_br(atual.get('criado_em'))}"
        )
    else:
        st.caption("Resumão ainda não salvo. Pode preencher aos poucos e salvar parcial.")
    fonte = st.session_state.get("resumo_fonte")
    if fonte and fonte not in ("atual", "rascunho"):
        st.info(f"Editando a partir da {fonte}. Nada vira versão nova até você apertar salvar.")
    if rascunho:
        c_info, c_descartar = st.columns([3, 1])
        with c_info:
            st.info(
                "Rascunho salvo automaticamente em "
                f"{formatar_datahora_br(rascunho.get('atualizado_em'))}. "
                "Ele ainda não é uma versão do resumão."
            )
        with c_descartar:
            if st.button("Descartar rascunho", key=f"descartar_rascunho_{pid}", use_container_width=True):
                database.descartar_rascunho_resumo(pid)
                st.session_state.pop("resumo_paciente_carregado", None)
                st.toast("Rascunho descartado.", icon="🗑️")
                st.rerun()

    ultimo_fio = database.obter_ultimo_fio_sessao(pid)
    for campo in database.CAMPOS_RESUMO:
        if campo == "onde_paramos" and ultimo_fio:
            fio = str(ultimo_fio.get("fio_proxima_sessao") or "")
            st.caption(
                f"Último fio registrado ({formatar_data_br(ultimo_fio.get('data_sessao'))}): {fio}"
            )
            chave_confirmar = f"confirmar_usar_fio_{pid}"
            if st.session_state.get(chave_confirmar):
                st.write("O campo “Onde paramos” já tem texto. Como quer usar o fio?")
                c_sub, c_acr, c_can = st.columns(3)
                with c_sub:
                    if st.button("Substituir", key=f"fio_substituir_{pid}", use_container_width=True):
                        st.session_state[_resumo_key(pid, campo)] = fio
                        st.session_state.pop(chave_confirmar, None)
                        _salvar_rascunho_resumo_callback(pid)
                        st.rerun()
                with c_acr:
                    if st.button("Acrescentar", key=f"fio_acrescentar_{pid}", use_container_width=True):
                        texto_atual = str(st.session_state.get(_resumo_key(pid, campo)) or "").rstrip()
                        st.session_state[_resumo_key(pid, campo)] = (
                            f"{texto_atual}\n{fio}" if texto_atual else fio
                        )
                        st.session_state.pop(chave_confirmar, None)
                        _salvar_rascunho_resumo_callback(pid)
                        st.rerun()
                with c_can:
                    if st.button("Cancelar", key=f"fio_cancelar_{pid}", use_container_width=True):
                        st.session_state.pop(chave_confirmar, None)
                        st.rerun()
            elif st.button("Usar como base", key=f"usar_fio_base_{pid}"):
                if str(st.session_state.get(_resumo_key(pid, campo)) or "").strip():
                    st.session_state[chave_confirmar] = True
                else:
                    st.session_state[_resumo_key(pid, campo)] = fio
                    _salvar_rascunho_resumo_callback(pid)
                st.rerun()

        orientacao = database.CAMPOS_RESUMO_ORIENTACOES.get(campo) or ""
        st.text_area(
            database.CAMPOS_RESUMO_ROTULOS[campo],
            placeholder=orientacao or None,
            help=orientacao or None,
            height=110 if campo == database.CAMPO_RESUMO_LIVRE else 90,
            key=_resumo_key(pid, campo),
            on_change=_salvar_rascunho_resumo_callback,
            args=(pid,),
        )

    valores = _coletar_resumo_form(pid)
    st.caption(
        f"Campos principais preenchidos: {database.completude_resumo(valores)} de 8. "
        "Salvar parcial é permitido."
    )
    if st.button("Salvar nova versão", type="primary", key=f"salvar_resumo_{pid}"):
        resultado = database.salvar_resumo(pid, valores)
        st.session_state.pop("resumo_paciente_carregado", None)
        if resultado.get("criou_versao"):
            st.toast(f"Resumão salvo como versão {resultado.get('versao')}.", icon="📋")
        else:
            st.toast("Nada mudou desde a última versão; nenhuma versão nova foi criada.", icon="📋")
        st.rerun()

    st.divider()
    if estado.get("legado_travado"):
        st.caption("Migração concluída: o prontuário antigo está em somente leitura na aba Legado.")
    elif atual:
        chave_conf = f"confirmar_migracao_{pid}"
        if st.session_state.get(chave_conf):
            st.warning(
                "Concluir a migração trava o prontuário antigo em somente leitura. "
                "Você poderá destravar depois, se precisar."
            )
            c_sim, c_nao = st.columns(2)
            with c_sim:
                if st.button("Sim, concluir e travar o legado", type="primary", key=f"migracao_sim_{pid}", use_container_width=True):
                    database.concluir_migracao_prontuario(pid)
                    st.session_state.pop(chave_conf, None)
                    st.toast("Migração concluída e legado travado.", icon="🔒")
                    st.rerun()
            with c_nao:
                if st.button("Agora não", key=f"migracao_nao_{pid}", use_container_width=True):
                    st.session_state.pop(chave_conf, None)
                    st.rerun()
        elif st.button("Concluir migração e travar o legado", key=f"concluir_migracao_{pid}"):
            st.session_state[chave_conf] = True
            st.rerun()


def _limpar_form_registro_sessao(paciente_id: int) -> None:
    prefixos = (f"reg_{int(paciente_id)}_", f"registro_agenda_sel_{int(paciente_id)}_")
    for chave in list(st.session_state.keys()):
        if chave.startswith(prefixos):
            del st.session_state[chave]
    st.session_state.pop("registro_sessao_editando_id", None)
    st.session_state.pop("prontuario_agenda_id", None)


def _render_aba_sessoes(paciente: Dict[str, Any], pendencias: Dict[str, List[Dict[str, Any]]]) -> None:
    pid = int(paciente["id"])
    agenda_atalho = st.session_state.get("prontuario_agenda_id")
    if agenda_atalho:
        st.info("Atalho da agenda aberto abaixo: confira os dados e registre quando quiser.")

    pendentes_paciente = [
        i for i in (pendencias.get("sessoes_sem_registro") or [])
        if int(i["paciente_id"]) == pid
    ]
    if pendentes_paciente:
        st.caption("Para quando der, ainda sem registro/anotação:")
        for item in pendentes_paciente:
            c_info, c_btn = st.columns([3, 1])
            with c_info:
                st.write(
                    f"{formatar_datahora_br(item.get('inicio_sessao'))} · "
                    f"{database.STATUS_CONSULTA_MAP.get(int(item.get('status_consulta') or 4), '')}"
                )
            with c_btn:
                if st.button("Registrar", key=f"pend_sessao_{item['agenda_id']}", use_container_width=True):
                    st.session_state["prontuario_agenda_id"] = int(item["agenda_id"])
                    st.session_state.pop("registro_sessao_editando_id", None)
                    _limpar_form_registro_sessao(pid)
                    st.session_state["prontuario_agenda_id"] = int(item["agenda_id"])
                    st.rerun()

    editando_id = st.session_state.get("registro_sessao_editando_id")
    registro_editando = (
        database.obter_registro_sessao(int(editando_id)) if editando_id else None
    )
    if registro_editando and int(registro_editando.get("paciente_id") or 0) != pid:
        registro_editando = None
        editando_id = None

    st.subheader("Editar registro" if registro_editando else "Novo registro")
    agendas = [
        a for a in database.listar_agendamentos(paciente_id=pid, incluir_aniversarios=False)
        if int(a.get("tipo_consulta") or 1) != 4
    ]
    agendas = sorted(
        agendas,
        key=lambda a: str(a.get("inicio_sessao") or ""),
        reverse=True,
    )[:60]
    mapa_agendas = {int(a["id"]): a for a in agendas}
    opcoes_agenda: List[Optional[int]] = [None] + list(mapa_agendas.keys())
    chave_agenda = f"registro_agenda_sel_{pid}_{editando_id or 'novo'}"
    if chave_agenda not in st.session_state:
        if registro_editando and registro_editando.get("agenda_id"):
            st.session_state[chave_agenda] = int(registro_editando["agenda_id"])
        elif agenda_atalho and int(agenda_atalho) in mapa_agendas:
            st.session_state[chave_agenda] = int(agenda_atalho)
        else:
            st.session_state[chave_agenda] = None
    agenda_sel = st.selectbox(
        "Agendamento vinculado (opcional):",
        options=opcoes_agenda,
        format_func=lambda aid: (
            "Registro manual, sem agendamento"
            if aid is None
            else (
                f"{formatar_datahora_br(mapa_agendas[aid].get('inicio_sessao'))} · "
                f"{database.STATUS_CONSULTA_MAP.get(int(mapa_agendas[aid].get('status_consulta') or 4), '')}"
            )
        ),
        key=chave_agenda,
    )
    agenda_obj = mapa_agendas.get(int(agenda_sel)) if agenda_sel else None
    existente_agenda = (
        database.obter_registro_por_agenda(int(agenda_sel)) if agenda_sel else None
    )
    if existente_agenda and not registro_editando:
        st.info("Esse agendamento já tem registro. Abrindo o existente evita duplicidade.")
        if st.button("Abrir registro existente", key=f"abrir_existente_{agenda_sel}"):
            st.session_state["registro_sessao_editando_id"] = int(existente_agenda["id"])
            st.session_state.pop("prontuario_agenda_id", None)
            st.rerun()

    if registro_editando:
        tipo_padrao = registro_editando.get("tipo_registro") or "sessao"
        data_padrao = database._parse_dt(registro_editando.get("data_sessao")).date()
    elif agenda_obj:
        status_ag = int(agenda_obj.get("status_consulta") or 4)
        tipo_padrao = {2: "falta", 3: "cancelamento"}.get(status_ag, "sessao")
        data_padrao = database._parse_dt(agenda_obj.get("inicio_sessao")).date()
    else:
        tipo_padrao = "sessao"
        data_padrao = date.today()
    rotulos_tipo = {
        "sessao": "Sessão realizada",
        "falta": "Falta",
        "cancelamento": "Cancelamento",
    }
    tipo_sel = st.radio(
        "Tipo de registro:",
        options=list(rotulos_tipo.keys()),
        index=list(rotulos_tipo.keys()).index(tipo_padrao),
        format_func=lambda t: rotulos_tipo[t],
        horizontal=True,
        key=f"reg_{pid}_{editando_id or 'novo'}_{agenda_sel or 'manual'}_tipo",
    )
    data_sel = st.date_input(
        "Data:",
        value=data_padrao,
        format="DD/MM/YYYY",
        key=f"reg_{pid}_{editando_id or 'novo'}_{agenda_sel or 'manual'}_data",
    )

    valores: Dict[str, Any] = {
        "paciente_id": pid,
        "agenda_id": int(agenda_sel) if agenda_sel else None,
        "data_sessao": data_sel,
        "tipo_registro": tipo_sel,
    }
    base_chave = f"reg_{pid}_{editando_id or 'novo'}"
    if tipo_sel == "sessao":
        for campo in database.CAMPOS_SESSAO:
            orientacao = database.CAMPOS_SESSAO_ORIENTACOES.get(campo) or ""
            valores[campo] = st.text_area(
                database.CAMPOS_SESSAO_ROTULOS[campo],
                value=str((registro_editando or {}).get(campo) or ""),
                placeholder=orientacao or None,
                help=orientacao or None,
                height=80,
                key=f"{base_chave}_{campo}",
            )
        valores["anotacao_livre"] = st.text_area(
            database.CAMPOS_SESSAO_ROTULOS["anotacao_livre"],
            value=str((registro_editando or {}).get("anotacao_livre") or ""),
            height=60,
            key=f"{base_chave}_anotacao_livre",
        )
        valores["levar_supervisao_terapia"] = st.checkbox(
            "Levar para supervisão ou terapia",
            value=bool(int((registro_editando or {}).get("levar_supervisao_terapia") or 0)),
            key=f"{base_chave}_supervisao",
        )
    else:
        valores["motivo_enquadre"] = st.text_area(
            database.CAMPOS_SESSAO_ROTULOS["motivo_enquadre"],
            value=str((registro_editando or {}).get("motivo_enquadre") or ""),
            placeholder=database.CAMPOS_SESSAO_ORIENTACOES["motivo_enquadre"],
            height=80,
            key=f"{base_chave}_motivo_enquadre",
        )

    c_salvar, c_novo = st.columns(2)
    with c_salvar:
        if st.button(
            "Salvar registro",
            type="primary",
            key=f"salvar_registro_{pid}_{editando_id or 'novo'}",
            use_container_width=True,
        ):
            try:
                if registro_editando:
                    database.atualizar_registro_sessao(int(editando_id), valores)
                    st.toast("Registro atualizado.", icon="📋")
                else:
                    criado = database.criar_registro_sessao(valores)
                    if criado.get("ja_existia"):
                        st.session_state["registro_sessao_editando_id"] = int(criado["id"])
                        st.toast("Esse agendamento já tinha registro; abri o existente.", icon="📋")
                        st.rerun()
                    st.toast("Registro salvo.", icon="📋")
                _limpar_form_registro_sessao(pid)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
    with c_novo:
        if st.button("Novo registro manual", key=f"novo_registro_{pid}", use_container_width=True):
            _limpar_form_registro_sessao(pid)
            st.rerun()

    st.divider()
    apenas_supervisao = st.checkbox(
        "Mostrar só os marcados para supervisão ou terapia",
        key=f"filtro_supervisao_{pid}",
    )
    registros = database.listar_registros_sessao(
        pid, apenas_supervisao_terapia=bool(apenas_supervisao)
    )
    if not registros:
        st.caption("Nenhum registro por aqui ainda.")
    for registro in registros:
        titulo = (
            f"{formatar_data_br(registro.get('data_sessao'))} · "
            f"{rotulos_tipo.get(registro.get('tipo_registro'), registro.get('tipo_registro'))}"
        )
        if int(registro.get("levar_supervisao_terapia") or 0):
            titulo += " · supervisão ou terapia"
        with st.expander(titulo, expanded=False):
            if registro.get("tipo_registro") == "sessao":
                for campo in database.CAMPOS_SESSAO + ("anotacao_livre",):
                    valor = str(registro.get(campo) or "").strip()
                    if valor:
                        st.markdown(f"**{database.CAMPOS_SESSAO_ROTULOS[campo]}**")
                        st.text(valor)
            else:
                valor = str(registro.get("motivo_enquadre") or "").strip()
                st.markdown(f"**{database.CAMPOS_SESSAO_ROTULOS['motivo_enquadre']}**")
                st.text(valor or "—")
            st.caption(
                f"Criado em {formatar_datahora_br(registro.get('criado_em'))} · "
                f"última edição em {formatar_datahora_br(registro.get('atualizado_em'))}"
            )
            c_editar, c_excluir = st.columns(2)
            with c_editar:
                if st.button("Editar", key=f"editar_registro_{registro['id']}", use_container_width=True):
                    _limpar_form_registro_sessao(pid)
                    st.session_state["registro_sessao_editando_id"] = int(registro["id"])
                    st.rerun()
            with c_excluir:
                if st.button("Excluir", key=f"excluir_registro_{registro['id']}", use_container_width=True):
                    st.session_state["confirmar_excluir_registro_id"] = int(registro["id"])
                    st.rerun()
            if st.session_state.get("confirmar_excluir_registro_id") == int(registro["id"]):
                st.warning("Excluir este registro? Essa ação não tem desfazer.")
                c_sim, c_nao = st.columns(2)
                with c_sim:
                    if st.button("Sim, excluir", type="primary", key=f"excluir_sim_{registro['id']}", use_container_width=True):
                        database.excluir_registro_sessao(int(registro["id"]))
                        st.session_state.pop("confirmar_excluir_registro_id", None)
                        _limpar_form_registro_sessao(pid)
                        st.toast("Registro excluído.", icon="🗑️")
                        st.rerun()
                with c_nao:
                    if st.button("Cancelar", key=f"excluir_nao_{registro['id']}", use_container_width=True):
                        st.session_state.pop("confirmar_excluir_registro_id", None)
                        st.rerun()


def _render_aba_historico(paciente: Dict[str, Any]) -> None:
    pid = int(paciente["id"])
    historico = database.listar_historico_resumos(pid)
    if not historico:
        st.caption("Nenhuma versão salva ainda.")
        return
    for versao in historico:
        titulo = (
            f"Versão {versao.get('versao')} · "
            f"{formatar_datahora_br(versao.get('criado_em'))} · "
            f"{database.completude_resumo(versao)} de 8 campos"
        )
        with st.expander(titulo, expanded=False):
            for campo in database.CAMPOS_RESUMO:
                valor = str(versao.get(campo) or "").strip()
                if valor:
                    st.markdown(f"**{database.CAMPOS_RESUMO_ROTULOS[campo]}**")
                    st.text(valor)
            if st.button(
                "Usar esta versão como base",
                key=f"usar_versao_base_{pid}_{versao['versao']}",
            ):
                st.session_state["resumo_base_pendente"] = {
                    "paciente_id": pid,
                    "versao_origem": int(versao["versao"]),
                    "dados": {
                        campo: str(versao.get(campo) or "")
                        for campo in database.CAMPOS_RESUMO
                    },
                }
                st.session_state.pop("resumo_paciente_carregado", None)
                st.toast("Versão carregada como base na aba Resumão. Salve para virar versão nova.", icon="📋")
                st.rerun()


def _render_aba_legado(paciente: Dict[str, Any]) -> None:
    pid = int(paciente["id"])
    estado = database.obter_estado_prontuario(pid)
    travado = bool(int(estado.get("legado_travado") or 0))
    if travado:
        st.info("Prontuário antigo em somente leitura, após a migração deste paciente.")
        chave_conf = f"confirmar_destravar_{pid}"
        if st.session_state.get(chave_conf):
            st.warning("Destravar permite editar o prontuário antigo novamente.")
            c_sim, c_nao = st.columns(2)
            with c_sim:
                if st.button("Sim, destravar", type="primary", key=f"destravar_sim_{pid}", use_container_width=True):
                    database.destravar_legado_prontuario(pid)
                    st.session_state.pop(chave_conf, None)
                    st.toast("Legado destravado.", icon="🔓")
                    st.rerun()
            with c_nao:
                if st.button("Cancelar", key=f"destravar_nao_{pid}", use_container_width=True):
                    st.session_state.pop(chave_conf, None)
                    st.rerun()
        elif st.button("Destravar legado", key=f"destravar_legado_{pid}"):
            st.session_state[chave_conf] = True
            st.rerun()
    else:
        if estado.get("migrado_em"):
            st.caption("Legado destravado para edição.")
            if st.button("Travar legado novamente", key=f"travar_legado_{pid}"):
                database.travar_legado_prontuario(pid)
                st.toast("Legado travado em somente leitura.", icon="🔒")
                st.rerun()
        with st.popover("➕ Nova Página/Seção", use_container_width=False):
            nome_nova_pag = st.text_input(
                "Nome da seção:",
                placeholder="Ex: Evolução / Laudo",
                key=f"nova_pagina_legado_{pid}",
            )
            if st.button("Criar Seção", type="primary", key=f"criar_pagina_legado_{pid}"):
                if nome_nova_pag.strip():
                    try:
                        database.criar_pagina_prontuario(pid, nome_nova_pag.strip())
                        st.toast(f"✅ Seção '{nome_nova_pag}' adicionada ao prontuário!", icon="📋")
                        st.rerun()
                    except PermissionError as exc:
                        st.error(str(exc))

    paginas = database.listar_prontuarios_paciente(pid)
    for pr in paginas:
        c_pag, c_resumo, c_btn = st.columns([1.5, 3.8, 1.2])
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
            rotulo = "👁️ Abrir" if travado else "📝 Abrir / Editar"
            if st.button(rotulo, key=f"btn_open_pront_{pr['id']}", type="primary", use_container_width=True):
                modal_editar_prontuario(pr, legado_travado=travado)
        st.divider()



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
    tem_cred_turso = database.turso_configurado()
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
        whereby_url = email_service.obter_whereby_url()
        if whereby_url:
            st.link_button("🎥 Abrir Sala Whereby", url=whereby_url, use_container_width=True)
        else:
            st.button(
                "🎥 Sala Whereby não configurada",
                disabled=True,
                use_container_width=True,
                help="Defina WHEREBY_ROOM_URL no .env ou nos secrets do Streamlit.",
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

    pendencias_pac = database.listar_pendencias_prontuario()
    resumo_para_quando_der = {
        int(i["paciente_id"]) for i in (pendencias_pac.get("resumos") or [])
    }
    registros_para_quando_der: Dict[int, int] = {}
    for item_pend in pendencias_pac.get("sessoes_sem_registro") or []:
        pid_pend = int(item_pend["paciente_id"])
        registros_para_quando_der[pid_pend] = registros_para_quando_der.get(pid_pend, 0) + 1
    if st.checkbox(
        "Mostrar primeiro quem está para atualizar quando der",
        key="pac_ordenar_pendencias_prontuario",
    ):
        todos_pacientes = sorted(
            todos_pacientes,
            key=lambda p: (
                0 if int(p["id"]) in resumo_para_quando_der or registros_para_quando_der.get(int(p["id"])) else 1,
                str(p.get("nome") or "").lower(),
            ),
        )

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
                        "Resumão": "atualizar quando der" if int(p["id"]) in resumo_para_quando_der else "",
                        "Registros para quando der": registros_para_quando_der.get(int(p["id"]), 0),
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
                    st.session_state["sel_paciente_prontuario"] = int(pac_acao_id)
                    st.session_state["prontuario_forcar_paciente"] = True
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
# PÁGINA 5: PRONTUÁRIO RESUMIDO + LEGADO
# ===========================================================================
elif pag_atual == "prontuarios":
    st.title("📋 Prontuário Clínico")
    st.caption("Resumão do caso, registro curto das sessões, histórico de versões e prontuário antigo preservado.")

    pacientes_pront = database.listar_pacientes(apenas_ativos=False)
    if not pacientes_pront:
        st.info("Nenhum paciente cadastrado. Cadastre um paciente na seção **Pacientes** para abrir seu prontuário.")
    else:
        pendencias_pront = database.listar_pendencias_prontuario()
        _render_fila_pendencias_prontuario(pendencias_pront)

        mapa_p_pront = {p["id"]: p for p in pacientes_pront}
        ids_p_pront = list(mapa_p_pront.keys())
        id_ini_pront = st.session_state.get("prontuario_paciente_id", ids_p_pront[0])
        if id_ini_pront not in ids_p_pront:
            id_ini_pront = ids_p_pront[0]
        # O atalho da agenda precisa sobreviver à limpeza do formulário abaixo.
        agenda_atalho_pagina = st.session_state.get("prontuario_agenda_id")
        if st.session_state.pop("prontuario_forcar_paciente", False):
            st.session_state["sel_paciente_prontuario"] = int(id_ini_pront)
            st.session_state.pop("resumo_paciente_carregado", None)
            _limpar_form_registro_sessao(int(id_ini_pront))
            if agenda_atalho_pagina:
                st.session_state["prontuario_agenda_id"] = int(agenda_atalho_pagina)

        with st.container(border=True):
            pac_pront_id = st.selectbox(
                "👤 Paciente:",
                options=ids_p_pront,
                index=ids_p_pront.index(id_ini_pront),
                format_func=lambda pid: f"{mapa_p_pront[pid]['nome']} ({'Ativo' if mapa_p_pront[pid].get('ativo') == 1 else 'Inativo'})",
                key="sel_paciente_prontuario",
            )
            if int(pac_pront_id) != int(st.session_state.get("prontuario_paciente_id") or pac_pront_id):
                st.session_state.pop("prontuario_agenda_id", None)
                st.session_state.pop("registro_sessao_editando_id", None)
            st.session_state["prontuario_paciente_id"] = int(pac_pront_id)
            if agenda_atalho_pagina and int(pac_pront_id) == int(id_ini_pront):
                st.session_state["prontuario_agenda_id"] = int(agenda_atalho_pagina)

        pac_atual_obj = mapa_p_pront[pac_pront_id]
        if st.session_state.get("prontuario_agenda_id"):
            st.info("Atalho da agenda pronto: abra a aba **Sessões** para registrar ou anotar.")
        aba_resumo, aba_sessoes, aba_historico, aba_legado = st.tabs(
            ["Resumão", "Sessões", "Histórico", "Legado"]
        )
        with aba_resumo:
            _render_aba_resumo(pac_atual_obj, pendencias_pront)
        with aba_sessoes:
            _render_aba_sessoes(pac_atual_obj, pendencias_pront)
        with aba_historico:
            _render_aba_historico(pac_atual_obj)
        with aba_legado:
            _render_aba_legado(pac_atual_obj)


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
