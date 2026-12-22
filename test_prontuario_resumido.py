"""
Testes automatizados do Prontuário Resumido — Fase 1 (dados + UI via Streamlit AppTest).
Executa exclusivamente em bancos SQLite temporários com pacientes fictícios.
"""

import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

import database


class TestProntuarioResumidoDados(unittest.TestCase):
    def setUp(self):
        self._old_local = os.environ.get("USE_LOCAL_DB")
        os.environ["USE_LOCAL_DB"] = "true"
        fd, self.db_path = tempfile.mkstemp(prefix="test_prontuario_", suffix=".db")
        os.close(fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        database.init_db(db_path=self.db_path)

        self.pac_ativo_id = database.criar_paciente(
            {
                "nome": "Paciente Ficticio Um",
                "email": "ficticio1@example.com",
                "ativo": 1,
                "valor_sessao": 200.0,
            },
            db_path=self.db_path,
        )
        self.pac_inativo_id = database.criar_paciente(
            {
                "nome": "Paciente Ficticio Inativo",
                "email": "inativo@example.com",
                "ativo": 2,
                "valor_sessao": 200.0,
            },
            db_path=self.db_path,
        )

    def tearDown(self):
        if self._old_local is None:
            os.environ.pop("USE_LOCAL_DB", None)
        else:
            os.environ["USE_LOCAL_DB"] = self._old_local
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_resumao_parcial_campo_livre_e_versoes(self):
        # Salvar parcial: apenas 2 dos 8 campos estruturados + campo livre opcional
        res1 = database.salvar_resumao(
            self.pac_ativo_id,
            {
                "quem_e_desde_quando": "Fictício, desde mar/2026, semanal online.",
                "demanda_inicial": "Ansiedade com mudanças no trabalho.",
                "o_que_nao_coube": "Nota livre opcional fora dos 8 campos.",
            },
            criado_em=datetime(2026, 6, 1, 10, 0),
            db_path=self.db_path,
        )
        self.assertTrue(res1["salvo"])
        self.assertEqual(res1["versao"], 1)
        # Completude conta apenas os 8 campos estruturados (não o campo livre)
        self.assertEqual(res1["campos_preenchidos"], 2)

        # Salvar sem alterações não gera versão duplicada
        res_dup = database.salvar_resumao(
            self.pac_ativo_id,
            {
                "quem_e_desde_quando": "Fictício, desde mar/2026, semanal online.",
                "demanda_inicial": "Ansiedade com mudanças no trabalho.",
                "o_que_nao_coube": "Nota livre opcional fora dos 8 campos.",
            },
            db_path=self.db_path,
        )
        self.assertFalse(res_dup["salvo"])
        self.assertEqual(res_dup["motivo"], "sem_alteracoes")
        self.assertEqual(len(database.listar_versoes_resumao(self.pac_ativo_id, db_path=self.db_path)), 1)

        # Alteração apenas no campo livre gera nova versão v2 no histórico
        res2 = database.salvar_resumao(
            self.pac_ativo_id,
            {
                "quem_e_desde_quando": "Fictício, desde mar/2026, semanal online.",
                "demanda_inicial": "Ansiedade com mudanças no trabalho.",
                "o_que_nao_coube": "Nota livre revisada na v2.",
            },
            criado_em=datetime(2026, 6, 15, 11, 0),
            db_path=self.db_path,
        )
        self.assertTrue(res2["salvo"])
        self.assertEqual(res2["versao"], 2)
        self.assertEqual(res2["campos_preenchidos"], 2)

        versoes = database.listar_versoes_resumao(self.pac_ativo_id, db_path=self.db_path)
        self.assertEqual([v["versao"] for v in versoes], [2, 1])
        self.assertEqual(versoes[0]["o_que_nao_coube"], "Nota livre revisada na v2.")
        self.assertEqual(versoes[1]["o_que_nao_coube"], "Nota livre opcional fora dos 8 campos.")

    def test_rascunho_automatico_resumao(self):
        database.salvar_rascunho_resumao(
            self.pac_ativo_id,
            {"tema_que_retorna": "Rascunho em andamento sem salvar versão."},
            db_path=self.db_path,
        )
        # Rascunho não cria versão
        self.assertIsNone(database.obter_resumao_atual(self.pac_ativo_id, db_path=self.db_path))
        rasc = database.obter_rascunho_resumao(self.pac_ativo_id, db_path=self.db_path)
        self.assertIsNotNone(rasc)
        self.assertTrue(database.rascunho_difere_do_resumao(rasc, None))

        # Salvar resumão limpa o rascunho
        res = database.salvar_resumao(
            self.pac_ativo_id,
            {"tema_que_retorna": "Tema consolidado na v1."},
            db_path=self.db_path,
        )
        self.assertTrue(res["salvo"])
        self.assertIsNone(database.obter_rascunho_resumao(self.pac_ativo_id, db_path=self.db_path))

        # Novo rascunho e descarte manual
        database.salvar_rascunho_resumao(
            self.pac_ativo_id,
            {"tema_que_retorna": "Edição temporária"},
            db_path=self.db_path,
        )
        self.assertIsNotNone(database.obter_rascunho_resumao(self.pac_ativo_id, db_path=self.db_path))
        database.descartar_rascunho_resumao(self.pac_ativo_id, db_path=self.db_path)
        self.assertIsNone(database.obter_rascunho_resumao(self.pac_ativo_id, db_path=self.db_path))

    def test_sessao_curta_versoes_anotacao_livre_duplicidade_e_supervisao(self):
        ids_ag = database.criar_agendamento(
            {
                "paciente_id": self.pac_ativo_id,
                "tipo_consulta": 1,
                "status_consulta": 1,
                "valor_sessao": 200.0,
                "inicio_sessao": datetime(2026, 10, 10, 14, 0),
                "fim_sessao": datetime(2026, 10, 10, 15, 0),
            },
            db_path=self.db_path,
        )
        ag_id = ids_ag[0]

        # Registro curto parcial com anotação livre e marcação de supervisão
        r1 = database.salvar_registro_sessao(
            self.pac_ativo_id,
            {
                "agendamento_id": ag_id,
                "tipo_registro": database.TIPO_REGISTRO_SESSAO,
                "data_sessao": datetime(2026, 10, 10, 14, 0),
                "o_que_apareceu_hoje": "Cansaço e dúvida sobre limites.",
                "fio_proxima_sessao": "Retomar a conversa sobre pedidos da família.",
                "anotacao_livre": "Observação solta v1.",
                "levar_supervisao_terapia": True,
            },
            db_path=self.db_path,
        )
        self.assertTrue(r1["salvo"])
        self.assertEqual(r1["versao"], 1)

        # Tentar salvar de novo com mesmo agendamento_id não duplica: atualiza o existente para v2
        r2 = database.salvar_registro_sessao(
            self.pac_ativo_id,
            {
                "agendamento_id": ag_id,
                "tipo_registro": database.TIPO_REGISTRO_SESSAO,
                "data_sessao": datetime(2026, 10, 10, 14, 0),
                "o_que_apareceu_hoje": "Cansaço e dúvida sobre limites.",
                "fio_proxima_sessao": "Retomar a conversa sobre pedidos da família.",
                "anotacao_livre": "Observação solta v2.",
                "levar_supervisao_terapia": True,
            },
            db_path=self.db_path,
        )
        self.assertTrue(r2["salvo"])
        self.assertEqual(r2["id"], r1["id"])
        self.assertEqual(r2["versao"], 2)
        self.assertTrue(r2["reaproveitou_agendamento"])

        # Histórico de versões do registro da sessão inclui a Anotação livre
        versoes_s = database.listar_versoes_registro_sessao(r1["id"], db_path=self.db_path)
        self.assertEqual([v["versao"] for v in versoes_s], [2, 1])
        self.assertEqual(versoes_s[0]["anotacao_livre"], "Observação solta v2.")
        self.assertEqual(versoes_s[1]["anotacao_livre"], "Observação solta v1.")

        # Registro manual sem supervisão
        r_man = database.salvar_registro_sessao(
            self.pac_ativo_id,
            {
                "tipo_registro": database.TIPO_REGISTRO_SESSAO,
                "data_sessao": datetime(2026, 10, 17, 14, 0),
                "fio_proxima_sessao": "Fio mais recente para usar como base.",
                "levar_supervisao_terapia": False,
            },
            db_path=self.db_path,
        )
        self.assertTrue(r_man["salvo"])

        # Filtro de supervisão traz apenas o marcado
        so_sup = database.listar_registros_sessao(self.pac_ativo_id, apenas_supervisao=True, db_path=self.db_path)
        self.assertEqual(len(so_sup), 1)
        self.assertEqual(so_sup[0]["id"], r1["id"])

        # Último fio da sessão retorna o mais recente
        ult_fio = database.obter_ultimo_fio_sessao(self.pac_ativo_id, db_path=self.db_path)
        self.assertIsNotNone(ult_fio)
        self.assertEqual(ult_fio["fio_proxima_sessao"], "Fio mais recente para usar como base.")

        # Exclusão remove registro e versões
        database.excluir_registro_sessao(r1["id"], db_path=self.db_path)
        self.assertIsNone(database.obter_registro_sessao_por_id(r1["id"], db_path=self.db_path))
        self.assertEqual(database.listar_versoes_registro_sessao(r1["id"], db_path=self.db_path), [])

    def test_falta_cancelamento_anotacao_rapida(self):
        ag_falta = database.criar_agendamento(
            {
                "paciente_id": self.pac_ativo_id,
                "tipo_consulta": 1,
                "status_consulta": 2,  # Faltou
                "valor_sessao": 200.0,
                "inicio_sessao": datetime(2026, 10, 20, 10, 0),
                "fim_sessao": datetime(2026, 10, 20, 11, 0),
            },
            db_path=self.db_path,
        )[0]

        pend_antes = database.listar_pendencias_prontuario(
            data_referencia=date(2026, 10, 21),
            db_path=self.db_path,
        )
        self.assertEqual(len(pend_antes["faltas_sem_anotacao"]), 1)

        # Salva apenas motivo_enquadre, sem preencher nenhum dos 4 campos da sessão
        res_f = database.salvar_registro_sessao(
            self.pac_ativo_id,
            {
                "agendamento_id": ag_falta,
                "tipo_registro": database.TIPO_REGISTRO_FALTA,
                "data_sessao": datetime(2026, 10, 20, 10, 0),
                "motivo_enquadre": "Avisou em cima da hora; sessão mantida conforme enquadre.",
            },
            db_path=self.db_path,
        )
        self.assertTrue(res_f["salvo"])

        pend_depois = database.listar_pendencias_prontuario(
            data_referencia=date(2026, 10, 21),
            db_path=self.db_path,
        )
        self.assertEqual(len(pend_depois["faltas_sem_anotacao"]), 0)

    def test_pendencias_prazo_90_e_91_dias_sem_vazar_conteudo_clinico(self):
        dt_salvo = datetime(2026, 7, 1, 9, 0)
        texto_sensivel = "SEGREDO_CLINICO_NAO_EXPOR_NA_FILA"
        database.salvar_resumao(
            self.pac_ativo_id,
            {"demanda_inicial": texto_sensivel},
            criado_em=dt_salvo,
            db_path=self.db_path,
        )

        # Exatamente 90 dias -> NÃO pendente
        dt_90 = dt_salvo.date() + timedelta(days=90)
        st_90 = database.obter_status_resumao_paciente(self.pac_ativo_id, data_referencia=dt_90, db_path=self.db_path)
        self.assertEqual(st_90["dias_sem_atualizar"], 90)
        self.assertFalse(st_90["pendente_atualizacao"])
        pend_90 = database.listar_pendencias_prontuario(data_referencia=dt_90, db_path=self.db_path)
        self.assertEqual(pend_90["resumoes_pendentes"], [])

        # 91 dias -> pendente com selo discreto "atualizar quando der"
        dt_91 = dt_salvo.date() + timedelta(days=91)
        st_91 = database.obter_status_resumao_paciente(self.pac_ativo_id, data_referencia=dt_91, db_path=self.db_path)
        self.assertEqual(st_91["dias_sem_atualizar"], 91)
        self.assertTrue(st_91["pendente_atualizacao"])
        self.assertEqual(st_91["selo"], "atualizar quando der")

        pend_91 = database.listar_pendencias_prontuario(data_referencia=dt_91, db_path=self.db_path)
        # Apenas o paciente ativo aparece (o inativo não)
        self.assertEqual(len(pend_91["resumoes_pendentes"]), 1)
        self.assertEqual(pend_91["resumoes_pendentes"][0]["paciente_id"], self.pac_ativo_id)
        self.assertEqual(pend_91["resumoes_pendentes"][0]["selo"], "atualizar quando der")
        # Nenhum conteúdo clínico na estrutura de pendências
        self.assertNotIn(texto_sensivel, str(pend_91))

    def test_legado_preservado_migracao_e_trava_somente_leitura(self):
        pronts_leg = database.listar_prontuarios_paciente(self.pac_ativo_id, db_path=self.db_path)
        queixa = next(p for p in pronts_leg if p["pagina"] == "Queixa")
        database.atualizar_prontuario(queixa["id"], "Queixa", "Conteúdo legado original", db_path=self.db_path)

        # Não pode migrar sem resumão salvo
        with self.assertRaises(ValueError):
            database.marcar_paciente_migrado(self.pac_ativo_id, db_path=self.db_path)

        # Salva resumão e migra explicitamente
        database.salvar_resumao(
            self.pac_ativo_id,
            {"demanda_inicial": "Resumo consolidado"},
            db_path=self.db_path,
        )
        estado = database.marcar_paciente_migrado(self.pac_ativo_id, db_path=self.db_path)
        self.assertEqual(estado["migrado"], 1)
        self.assertEqual(estado["legado_somente_leitura"], 1)
        self.assertTrue(database.legado_esta_bloqueado(self.pac_ativo_id, db_path=self.db_path))

        # Conteúdo legado permanece intacto (sem conversão ou remoção)
        pronts_pos = database.listar_prontuarios_paciente(self.pac_ativo_id, db_path=self.db_path)
        queixa_pos = next(p for p in pronts_pos if p["pagina"] == "Queixa")
        self.assertEqual(queixa_pos["conteudo"], "Conteúdo legado original")

        # Tentativa de escrita no legado bloqueado deve falhar
        with self.assertRaises(database.ProntuarioLegadoBloqueadoError):
            database.atualizar_prontuario(queixa["id"], "Queixa", "Tentativa bloqueada", db_path=self.db_path)
        with self.assertRaises(database.ProntuarioLegadoBloqueadoError):
            database.criar_pagina_prontuario(self.pac_ativo_id, "Nova Aba", "Texto", db_path=self.db_path)

        # Destravar permite editar novamente
        database.definir_trava_legado(self.pac_ativo_id, somente_leitura=False, db_path=self.db_path)
        self.assertFalse(database.legado_esta_bloqueado(self.pac_ativo_id, db_path=self.db_path))
        database.atualizar_prontuario(queixa["id"], "Queixa", "Conteúdo legado ajustado após destravar", db_path=self.db_path)

        # Travar novamente volta a bloquear
        database.definir_trava_legado(self.pac_ativo_id, somente_leitura=True, db_path=self.db_path)
        with self.assertRaises(database.ProntuarioLegadoBloqueadoError):
            database.atualizar_prontuario(queixa["id"], "Queixa", "Bloqueado de novo", db_path=self.db_path)

    def test_exclusao_paciente_limpa_tabelas_e_schema_sync_consistente(self):
        database.salvar_resumao(self.pac_ativo_id, {"demanda_inicial": "Texto"}, db_path=self.db_path)
        database.salvar_rascunho_resumao(self.pac_ativo_id, {"demanda_inicial": "Draft"}, db_path=self.db_path)
        database.marcar_paciente_migrado(self.pac_ativo_id, db_path=self.db_path)
        database.salvar_registro_sessao(
            self.pac_ativo_id,
            {"o_que_apareceu_hoje": "Sessão teste"},
            db_path=self.db_path,
        )
        database.salvar_rascunho_sessao("chave_del_1", self.pac_ativo_id, {"anotacao_livre": "Rasc"}, db_path=self.db_path)

        database.excluir_paciente(self.pac_ativo_id, db_path=self.db_path)

        for tabela in (
            "prontuario_resumos",
            "prontuario_resumo_rascunhos",
            "registros_sessao",
            "registros_sessao_versoes",
            "prontuario_sessao_rascunhos",
            "prontuario_estado",
            "prontuarios",
        ):
            res = database.executar_sql(
                f"SELECT COUNT(*) AS total FROM {tabela} WHERE paciente_id = ?",
                [self.pac_ativo_id],
                db_path=self.db_path,
            )
            self.assertEqual(int(res.rows[0]["total"]), 0, f"Sobrou registro em {tabela}")

        # Consistência entre TABELAS_SINCRONIZACAO, ORDEM_DELETE_SINCRONIZACAO e DDL
        self.assertEqual(set(database.TABELAS_SINCRONIZACAO), set(database.ORDEM_DELETE_SINCRONIZACAO))
        ddl_txt = "\n".join(database._obter_ddl_completo())
        for tabela in database.TABELAS_SINCRONIZACAO:
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {tabela}", ddl_txt)


class TestProntuarioResumidoUI(unittest.TestCase):
    """Testes end-to-end da interface Streamlit com AppTest em banco descartável e paciente fictício."""

    def setUp(self):
        self._env_keys = [
            "USE_LOCAL_DB",
            "DB_PATH",
            "APP_USERNAME",
            "APP_PASSWORD",
            "WHEREBY_ROOM_URL",
            "WHEREBY_URL",
            "TURSO_DATABASE_URL",
            "TURSO_AUTH_TOKEN",
        ]
        self._env_backup = {k: os.environ.get(k) for k in self._env_keys}
        fd, self.db_path = tempfile.mkstemp(prefix="test_ui_prontuario_", suffix=".db")
        os.close(fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

        for k in self._env_keys:
            os.environ.pop(k, None)
        os.environ["USE_LOCAL_DB"] = "true"
        os.environ["DB_PATH"] = self.db_path
        os.environ["APP_USERNAME"] = "terapeuta.ui@example.com"
        os.environ["APP_PASSWORD"] = "SenhaUI#Ficticia2026"

        database.init_db(db_path=self.db_path)
        self.pac_id = database.criar_paciente(
            {
                "nome": "Paciente Ficticio UI",
                "email": "ui@example.com",
                "ativo": 1,
                "valor_sessao": 180.0,
            },
            db_path=self.db_path,
        )
        self.ag_atendido_id = database.criar_agendamento(
            {
                "paciente_id": self.pac_id,
                "tipo_consulta": 1,
                "status_consulta": 1,
                "valor_sessao": 180.0,
                "inicio_sessao": datetime.now() - timedelta(days=1),
                "fim_sessao": datetime.now() - timedelta(days=1) + timedelta(hours=1),
            },
            db_path=self.db_path,
        )[0]
        self.ag_falta_id = database.criar_agendamento(
            {
                "paciente_id": self.pac_id,
                "tipo_consulta": 1,
                "status_consulta": 2,
                "valor_sessao": 180.0,
                "inicio_sessao": datetime.now() - timedelta(days=2),
                "fim_sessao": datetime.now() - timedelta(days=2) + timedelta(hours=1),
            },
            db_path=self.db_path,
        )[0]

    def tearDown(self):
        for k, v in self._env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_fluxo_completo_ui_com_apptest(self):
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file("app.py", default_timeout=20)
        at.session_state["authenticated"] = True
        at.session_state["logged_user"] = "terapeuta.ui@example.com"
        at.session_state["pagina_atual"] = "prontuarios"
        at.session_state["prontuario_paciente_id"] = self.pac_id
        at.session_state["prontuario_secao_ativa"] = "Resumão"
        at.run()
        self.assertEqual(len(at.exception), 0, f"Exceção ao abrir Prontuário: {at.exception}")

        # 1. Preenche parcialmente Resumão + campo livre e salva v1
        at.text_area(key=f"resumao_{self.pac_id}_quem_e_desde_quando").set_value("Fictício UI, semanal online.")
        at.text_area(key=f"resumao_{self.pac_id}_o_que_nao_coube").set_value("Campo livre via UI.")
        at.button(key=f"btn_salvar_resumao_{self.pac_id}").click().run()
        self.assertEqual(len(at.exception), 0, f"Exceção ao salvar Resumão: {at.exception}")

        resumao = database.obter_resumao_atual(self.pac_id, db_path=self.db_path)
        self.assertIsNotNone(resumao)
        self.assertEqual(resumao["versao"], 1)
        self.assertEqual(resumao["campos_preenchidos"], 1)
        self.assertEqual(resumao["o_que_nao_coube"], "Campo livre via UI.")

        # 2. Vai para Sessões, registra sessão curta com fio e supervisão
        at.session_state["prontuario_secao_ativa"] = "Sessões"
        at.run()
        self.assertEqual(len(at.exception), 0, f"Exceção ao abrir Sessões: {at.exception}")

        at.text_area(key="psess_o_que_apareceu_hoje").set_value("Tema central da sessão UI.")
        at.text_area(key="psess_fio_proxima_sessao").set_value("Fio vindo da sessão UI.")
        at.text_area(key="psess_anotacao_livre").set_value("Anotação livre da sessão UI.")
        at.checkbox(key="psess_supervisao").check()
        at.button(key="btn_save_sess_reg").click().run()
        self.assertEqual(len(at.exception), 0, f"Exceção ao salvar sessão: {at.exception}")

        regs = database.listar_registros_sessao(self.pac_id, apenas_supervisao=True, db_path=self.db_path)
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0]["fio_proxima_sessao"], "Fio vindo da sessão UI.")
        self.assertEqual(regs[0]["anotacao_livre"], "Anotação livre da sessão UI.")

        # 3. Volta ao Resumão e usa o botão "Usar como base" em Onde paramos (vazio -> preenche rascunho)
        at.session_state["prontuario_secao_ativa"] = "Resumão"
        at.run()
        at.button(key=f"btn_usar_base_fio_{self.pac_id}").click().run()
        self.assertEqual(len(at.exception), 0, f"Exceção ao usar fio como base: {at.exception}")
        self.assertEqual(
            at.text_area(key=f"resumao_{self.pac_id}_onde_paramos").value,
            "Fio vindo da sessão UI.",
        )
        # Não salvou nova versão automaticamente (continua v1)
        self.assertEqual(database.obter_resumao_atual(self.pac_id, db_path=self.db_path)["versao"], 1)

        # Clica de novo em "Usar como base" já havendo texto -> escolhe Acrescentar
        at.button(key=f"btn_usar_base_fio_{self.pac_id}").click().run()
        self.assertEqual(len(at.exception), 0)
        at.button(key=f"btn_op_add_{self.pac_id}").click().run()
        self.assertEqual(len(at.exception), 0)
        self.assertIn("Fio vindo da sessão UI.\n\nFio vindo da sessão UI.", at.text_area(key=f"resumao_{self.pac_id}_onde_paramos").value)

        # Salva v2 para testar Histórico -> "Usar como base no editor" com v1
        at.button(key=f"btn_salvar_resumao_{self.pac_id}").click().run()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(database.obter_resumao_atual(self.pac_id, db_path=self.db_path)["versao"], 2)

        # 4. Vai para Histórico, carrega v1 como base (como rascunho, sem criar v3 automaticamente)
        versoes_hist = database.listar_versoes_resumao(self.pac_id, db_path=self.db_path)
        v1_id = next(v["id"] for v in versoes_hist if v["versao"] == 1)
        at.session_state["prontuario_secao_ativa"] = "Histórico"
        at.run()
        self.assertEqual(len(at.exception), 0, f"Exceção no Histórico: {at.exception}")
        at.button(key=f"btn_hist_base_{v1_id}").click().run()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(database.obter_resumao_atual(self.pac_id, db_path=self.db_path)["versao"], 2)
        self.assertEqual(at.text_area(key=f"resumao_{self.pac_id}_onde_paramos").value, "")

        # 5. Registra Falta/Cancelamento com um único campo vinculado ao agendamento de falta
        at.session_state["prontuario_secao_ativa"] = "Sessões"
        at.session_state["prontuario_agendamento_alvo_id"] = self.ag_falta_id
        at.session_state["prontuario_tipo_alvo"] = database.TIPO_REGISTRO_FALTA
        at.session_state["prontuario_registro_editar_id"] = None
        at.session_state["_pront_sessao_ctx_loaded"] = None
        at.run()
        self.assertEqual(len(at.exception), 0)
        at.text_area(key="psess_motivo_enquadre").set_value("Desmarcou por imprevisto familiar.")
        at.button(key="btn_save_sess_reg").click().run()
        self.assertEqual(len(at.exception), 0)
        reg_falta = database.obter_registro_sessao_por_agendamento(self.ag_falta_id, db_path=self.db_path)
        self.assertIsNotNone(reg_falta)
        self.assertEqual(reg_falta["tipo_registro"], database.TIPO_REGISTRO_FALTA)
        self.assertEqual(reg_falta["motivo_enquadre"], "Desmarcou por imprevisto familiar.")

        # 6. Vai para Legado, marca como migrado e trava, depois destrava
        at.session_state["prontuario_secao_ativa"] = "Legado"
        at.run()
        self.assertEqual(len(at.exception), 0, f"Exceção no Legado: {at.exception}")
        at.button(key=f"btn_migrar_pac_{self.pac_id}").click().run()
        self.assertEqual(len(at.exception), 0, f"Exceção ao migrar: {at.exception}")
        self.assertTrue(database.legado_esta_bloqueado(self.pac_id, db_path=self.db_path))

        at.button(key=f"btn_unlock_leg_{self.pac_id}").click().run()
        self.assertEqual(len(at.exception), 0, f"Exceção ao destravar: {at.exception}")
        self.assertFalse(database.legado_esta_bloqueado(self.pac_id, db_path=self.db_path))

        # 7. Abre Agenda sem WHEREBY_ROOM_URL -> botão desabilitado, sem exceções
        at.session_state["pagina_atual"] = "agendas"
        at.run()
        self.assertEqual(len(at.exception), 0, f"Exceção na Agenda: {at.exception}")
        self.assertTrue(at.button(key="btn_whereby_disabled").disabled)

    def test_login_falha_fechado_sem_app_password(self):
        from streamlit.testing.v1 import AppTest

        os.environ.pop("APP_PASSWORD", None)
        at = AppTest.from_file("app.py", default_timeout=20)
        at.run()
        self.assertEqual(len(at.exception), 0)
        self.assertTrue(any("APP_PASSWORD" in err.value for err in at.error))


if __name__ == "__main__":
    unittest.main()
