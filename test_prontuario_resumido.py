"""
Testes da fase 1 do prontuário resumido.

Somente dados fictícios e banco SQLite temporário. Nenhum acesso a rede/Turso:
a sincronização é testada por estrutura e por simulação local com monkeypatch.
"""

import os
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

os.environ.setdefault("USE_LOCAL_DB", "true")
os.environ.pop("ADMIN_EMAIL", None)
os.environ.pop("ADMIN_PASSWORD", None)

import database


class TestProntuarioResumido(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="prontuario-ficticio-")
        self.db = os.path.join(self._tmp.name, "teste.db")
        database.init_db(db_path=self.db)
        # Migração idempotente: rodar de novo não duplica nem quebra.
        database.init_db(db_path=self.db)
        self.pid = database.criar_paciente(
            {"nome": "Paciente Fictício", "ativo": 1},
            db_path=self.db,
        )

    def tearDown(self):
        self._tmp.cleanup()

    def _agenda(self, status, inicio):
        ids = database.criar_agendamento(
            {
                "paciente_id": self.pid,
                "tipo_consulta": 1,
                "valor_sessao": 100.0,
                "inicio_sessao": inicio,
                "fim_sessao": inicio + timedelta(hours=1),
                "status_consulta": status,
            },
            db_path=self.db,
        )
        # criar_agendamento pode não aceitar status inicial em todos os fluxos;
        # garante o status desejado direto no banco de teste.
        conn = sqlite3.connect(self.db)
        conn.execute(
            "UPDATE agendas SET status_consulta = ? WHERE id = ?",
            (status, ids[0]),
        )
        conn.commit()
        conn.close()
        return ids[0]

    def test_resumo_versoes_parcial_livre_e_sem_alteracao(self):
        self.assertIsNone(database.obter_resumo_atual(self.pid, db_path=self.db))
        self.assertEqual(database.completude_resumo(None), 0)

        r1 = database.salvar_resumo(
            self.pid,
            {
                "demanda_inicial": "Demanda fictícia",
                "o_que_nao_coube_nos_campos": "Escrita livre fictícia",
            },
            db_path=self.db,
        )
        self.assertTrue(r1["criou_versao"])
        self.assertEqual(r1["versao"], 1)
        # Completude conta só os 8 principais, não a escrita livre.
        self.assertEqual(database.completude_resumo(r1["resumo"]), 1)

        r_sem = database.salvar_resumo(
            self.pid,
            {
                "demanda_inicial": "Demanda fictícia",
                "o_que_nao_coube_nos_campos": "Escrita livre fictícia",
            },
            db_path=self.db,
        )
        self.assertFalse(r_sem["criou_versao"])
        self.assertEqual(len(database.listar_historico_resumos(self.pid, db_path=self.db)), 1)

        r2 = database.salvar_resumo(
            self.pid,
            {
                "demanda_inicial": "Demanda fictícia",
                "onde_paramos": "Paramos num ponto fictício",
                "o_que_nao_coube_nos_campos": "Escrita livre alterada",
            },
            db_path=self.db,
        )
        self.assertTrue(r2["criou_versao"])
        self.assertEqual(r2["versao"], 2)
        historico = database.listar_historico_resumos(self.pid, db_path=self.db)
        self.assertEqual([h["versao"] for h in historico], [2, 1])
        self.assertEqual(historico[1]["o_que_nao_coube_nos_campos"], "Escrita livre fictícia")
        self.assertEqual(historico[0]["o_que_nao_coube_nos_campos"], "Escrita livre alterada")

    def test_rascunho_nao_vira_versao_e_limpa_ao_salvar(self):
        database.salvar_resumo(
            self.pid, {"demanda_inicial": "Base fictícia"}, db_path=self.db
        )
        rascunho = database.salvar_rascunho_resumo(
            self.pid,
            {"demanda_inicial": "Base fictícia", "onde_paramos": "Rascunho fictício"},
            db_path=self.db,
        )
        self.assertIsNotNone(rascunho)
        self.assertEqual(rascunho["versao_base"], 1)
        self.assertTrue(rascunho["atualizado_em"])
        # Rascunho recuperável, sem criar versão.
        recuperado = database.obter_rascunho_resumo(self.pid, db_path=self.db)
        self.assertEqual(recuperado["onde_paramos"], "Rascunho fictício")
        self.assertEqual(len(database.listar_historico_resumos(self.pid, db_path=self.db)), 1)

        database.salvar_resumo(
            self.pid,
            {"demanda_inicial": "Base fictícia", "onde_paramos": "Rascunho fictício"},
            db_path=self.db,
        )
        self.assertIsNone(database.obter_rascunho_resumo(self.pid, db_path=self.db))
        self.assertEqual(len(database.listar_historico_resumos(self.pid, db_path=self.db)), 2)

        # Descarte explícito.
        database.salvar_rascunho_resumo(
            self.pid, {"demanda_inicial": "Outra ideia fictícia"}, db_path=self.db
        )
        self.assertTrue(database.descartar_rascunho_resumo(self.pid, db_path=self.db))
        self.assertIsNone(database.obter_rascunho_resumo(self.pid, db_path=self.db))

    def test_sessao_agenda_duplicidade_manual_supervisao_e_edicao(self):
        inicio = datetime(2026, 12, 20, 14, 0)
        agenda_id = self._agenda(1, inicio)
        criado = database.criar_registro_sessao(
            {
                "paciente_id": self.pid,
                "agenda_id": agenda_id,
                "data_sessao": inicio.date(),
                "tipo_registro": "sessao",
                "o_que_apareceu_hoje": "Tema fictício",
                "fala_cena_que_ficou": "Cena fictícia",
                "como_me_senti": "Sentimento fictício",
                "fio_proxima_sessao": "Fio fictício",
                "anotacao_livre": "Nota livre fictícia",
                "levar_supervisao_terapia": True,
            },
            db_path=self.db,
        )
        self.assertFalse(criado["ja_existia"])

        duplicado = database.criar_registro_sessao(
            {
                "paciente_id": self.pid,
                "agenda_id": agenda_id,
                "data_sessao": inicio.date(),
                "tipo_registro": "sessao",
                "o_que_apareceu_hoje": "Não deve duplicar",
            },
            db_path=self.db,
        )
        self.assertTrue(duplicado["ja_existia"])
        self.assertEqual(duplicado["id"], criado["id"])
        self.assertEqual(len(database.listar_registros_sessao(self.pid, db_path=self.db)), 1)

        manual = database.criar_registro_sessao(
            {
                "paciente_id": self.pid,
                "data_sessao": date(2026, 12, 21),
                "tipo_registro": "sessao",
                "o_que_apareceu_hoje": "Registro manual fictício",
            },
            db_path=self.db,
        )
        self.assertIsNone(manual["agenda_id"])

        marcados = database.listar_registros_sessao(
            self.pid, apenas_supervisao_terapia=True, db_path=self.db
        )
        self.assertEqual([r["id"] for r in marcados], [criado["id"]])
        ultimo_fio = database.obter_ultimo_fio_sessao(self.pid, db_path=self.db)
        self.assertEqual(ultimo_fio["fio_proxima_sessao"], "Fio fictício")

        # Edição atualiza o mesmo registro e o carimbo de edição.
        conn = sqlite3.connect(self.db)
        conn.execute(
            "UPDATE registros_sessao SET atualizado_em = '2020-01-01 00:00:00' WHERE id = ?",
            (criado["id"],),
        )
        conn.commit()
        conn.close()
        editado = database.atualizar_registro_sessao(
            criado["id"],
            {"fio_proxima_sessao": "Fio fictício editado"},
            db_path=self.db,
        )
        self.assertEqual(editado["fio_proxima_sessao"], "Fio fictício editado")
        self.assertNotEqual(editado["atualizado_em"], "2020-01-01 00:00:00")
        self.assertEqual(len(database.listar_registros_sessao(self.pid, db_path=self.db)), 2)

        self.assertTrue(database.excluir_registro_sessao(manual["id"], db_path=self.db))
        self.assertEqual(len(database.listar_registros_sessao(self.pid, db_path=self.db)), 1)

    def test_falta_e_cancelamento_um_campo_so(self):
        agenda_falta = self._agenda(2, datetime(2026, 12, 18, 14, 0))
        falta = database.criar_registro_sessao(
            {
                "paciente_id": self.pid,
                "agenda_id": agenda_falta,
                "data_sessao": date(2026, 12, 18),
                "tipo_registro": "falta",
                "motivo_enquadre": "Motivo fictício",
                "o_que_apareceu_hoje": "deve ser ignorado",
            },
            db_path=self.db,
        )
        self.assertEqual(falta["motivo_enquadre"], "Motivo fictício")
        self.assertEqual(falta["o_que_apareceu_hoje"], "")

        agenda_canc = self._agenda(3, datetime(2026, 12, 19, 14, 0))
        canc = database.criar_registro_sessao(
            {
                "paciente_id": self.pid,
                "agenda_id": agenda_canc,
                "data_sessao": date(2026, 12, 19),
                "tipo_registro": "cancelamento",
                "motivo_enquadre": "Cancelamento fictício",
            },
            db_path=self.db,
        )
        self.assertEqual(canc["tipo_registro"], "cancelamento")

    def test_pendencias_90_dias_e_sessoes_sem_registro(self):
        agora = datetime(2026, 12, 21, 12, 0)
        # Sem resumão: entra com selo discreto.
        pend = database.listar_pendencias_prontuario(agora=agora, db_path=self.db)
        self.assertEqual([i["paciente_id"] for i in pend["resumos"]], [self.pid])
        self.assertEqual(pend["resumos"][0]["selo"], "atualizar quando der")
        self.assertEqual(pend["resumos"][0]["motivo"], "sem_resumao")

        database.salvar_resumo(
            self.pid, {"demanda_inicial": "Fictícia"}, db_path=self.db
        )
        conn = sqlite3.connect(self.db)
        # Exatamente 90 dias: ainda não entra. 91 dias: entra.
        conn.execute(
            "UPDATE prontuario_resumos SET criado_em = ? WHERE paciente_id = ?",
            ((agora - timedelta(days=90)).strftime("%Y-%m-%d %H:%M:%S"), self.pid),
        )
        conn.commit()
        pend = database.listar_pendencias_prontuario(agora=agora, db_path=self.db)
        self.assertEqual(pend["resumos"], [])
        conn.execute(
            "UPDATE prontuario_resumos SET criado_em = ? WHERE paciente_id = ?",
            ((agora - timedelta(days=91)).strftime("%Y-%m-%d %H:%M:%S"), self.pid),
        )
        conn.commit()
        conn.close()
        pend = database.listar_pendencias_prontuario(agora=agora, db_path=self.db)
        self.assertEqual(pend["resumos"][0]["motivo"], "desatualizado")

        ag_atendido = self._agenda(1, agora - timedelta(days=1))
        ag_falta = self._agenda(2, agora - timedelta(days=2))
        ag_canc = self._agenda(3, agora - timedelta(days=3))
        ag_futuro = self._agenda(1, agora + timedelta(days=1))
        pend = database.listar_pendencias_prontuario(agora=agora, db_path=self.db)
        tipos = {i["agenda_id"]: i["tipo_pendencia"] for i in pend["sessoes_sem_registro"]}
        self.assertEqual(tipos[ag_atendido], "sessao_sem_registro")
        self.assertEqual(tipos[ag_falta], "falta_sem_anotacao")
        self.assertEqual(tipos[ag_canc], "cancelamento_sem_anotacao")
        self.assertNotIn(ag_futuro, tipos)

        database.criar_registro_sessao(
            {
                "paciente_id": self.pid,
                "agenda_id": ag_atendido,
                "data_sessao": (agora - timedelta(days=1)).date(),
                "tipo_registro": "sessao",
                "o_que_apareceu_hoje": "Fictício",
            },
            db_path=self.db,
        )
        pend = database.listar_pendencias_prontuario(agora=agora, db_path=self.db)
        self.assertNotIn(
            ag_atendido,
            [i["agenda_id"] for i in pend["sessoes_sem_registro"]],
        )

    def test_legado_trava_destrava_nas_funcoes_de_escrita(self):
        paginas = database.listar_prontuarios_paciente(self.pid, db_path=self.db)
        self.assertEqual(
            sorted(p["pagina"] for p in paginas),
            ["Entrevista", "Queixa", "Sessões"],
        )
        queixa = [p for p in paginas if p["pagina"] == "Queixa"][0]
        database.atualizar_prontuario(
            queixa["id"], "Queixa", "Legado fictício", db_path=self.db
        )

        # Sem resumão, não conclui migração.
        with self.assertRaises(ValueError):
            database.concluir_migracao_prontuario(self.pid, db_path=self.db)

        database.salvar_resumo(
            self.pid, {"demanda_inicial": "Fictícia"}, db_path=self.db
        )
        estado = database.concluir_migracao_prontuario(self.pid, db_path=self.db)
        self.assertTrue(estado["migrado_em"])
        self.assertTrue(database.legado_prontuario_travado(self.pid, db_path=self.db))

        with self.assertRaises(PermissionError):
            database.atualizar_prontuario(
                queixa["id"], "Queixa", "Não deve salvar", db_path=self.db
            )
        with self.assertRaises(PermissionError):
            database.criar_pagina_prontuario(self.pid, "Nova", db_path=self.db)

        # Conteúdo legado preservado.
        paginas = database.listar_prontuarios_paciente(self.pid, db_path=self.db)
        queixa_depois = [p for p in paginas if p["pagina"] == "Queixa"][0]
        self.assertEqual(queixa_depois["conteudo"], "Legado fictício")

        database.destravar_legado_prontuario(self.pid, db_path=self.db)
        self.assertFalse(database.legado_prontuario_travado(self.pid, db_path=self.db))
        database.atualizar_prontuario(
            queixa["id"], "Queixa", "Legado fictício editado", db_path=self.db
        )
        database.travar_legado_prontuario(self.pid, db_path=self.db)
        self.assertTrue(database.legado_prontuario_travado(self.pid, db_path=self.db))

    def test_exclusao_paciente_remove_tabelas_novas(self):
        database.salvar_resumo(
            self.pid, {"demanda_inicial": "Fictícia"}, db_path=self.db
        )
        database.salvar_rascunho_resumo(
            self.pid, {"demanda_inicial": "Rascunho fictício"}, db_path=self.db
        )
        database.criar_registro_sessao(
            {
                "paciente_id": self.pid,
                "data_sessao": date(2026, 12, 21),
                "tipo_registro": "sessao",
                "o_que_apareceu_hoje": "Fictício",
            },
            db_path=self.db,
        )
        database.concluir_migracao_prontuario(self.pid, db_path=self.db)

        database.excluir_paciente(self.pid, db_path=self.db)
        conn = sqlite3.connect(self.db)
        for tabela in (
            "prontuarios",
            "prontuario_resumos",
            "prontuario_resumo_rascunhos",
            "registros_sessao",
            "prontuario_estado",
            "pacientes",
        ):
            total = conn.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
            self.assertEqual(total, 0, tabela)
        conn.close()

    def test_schema_e_sincronizacao_estrutura_sem_rede(self):
        novas = {
            "prontuario_resumos",
            "prontuario_resumo_rascunhos",
            "registros_sessao",
            "prontuario_estado",
        }
        self.assertTrue(novas.issubset(set(database.TABELAS_SINCRONIZACAO)))
        self.assertTrue(novas.issubset(set(database.ORDEM_DELETE_SINCRONIZACAO)))
        # Dependências: paciente/agenda antes dos registros; limpeza inversa.
        ordem = database.TABELAS_SINCRONIZACAO
        self.assertLess(ordem.index("pacientes"), ordem.index("prontuario_resumos"))
        self.assertLess(ordem.index("agendas"), ordem.index("registros_sessao"))
        dele = database.ORDEM_DELETE_SINCRONIZACAO
        self.assertLess(dele.index("registros_sessao"), dele.index("agendas"))
        self.assertLess(dele.index("prontuario_resumos"), dele.index("pacientes"))

        # DDL do Turso capturado sem rede contém as tabelas novas.
        capturado = {}

        def fake_batch(statements, **kwargs):
            capturado.setdefault("statements", []).extend(s for s, _ in statements)

        with mock.patch.object(database, "executar_turso_batch", fake_batch):
            database._garantir_schema_turso()
        ddl = "\n".join(capturado["statements"])
        for tabela in novas:
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {tabela}", ddl)

        # Simulação local -> "Turso" capturando comandos, sem credenciais/rede.
        database.salvar_resumo(
            self.pid, {"demanda_inicial": "Fictícia"}, db_path=self.db
        )
        comandos = []

        def fake_batch2(statements, **kwargs):
            comandos.extend(s for s, _ in statements)

        with mock.patch.object(
            database, "get_turso_credentials", return_value=("https://exemplo.invalid", "token-ficticio")
        ), mock.patch.object(database, "_garantir_schema_turso", lambda: None), mock.patch.object(
            database, "executar_turso_batch", fake_batch2
        ):
            totais = database.sincronizar_local_para_turso(db_origem_path=self.db)
        self.assertEqual(totais["prontuario_resumos"], 1)
        deletes = [c for c in comandos if c.startswith("DELETE FROM")]
        self.assertEqual(
            deletes,
            [f"DELETE FROM {t}" for t in database.ORDEM_DELETE_SINCRONIZACAO],
        )
        inserts = [c for c in comandos if c.startswith("INSERT INTO")]
        self.assertTrue(any(c.startswith("INSERT INTO prontuario_resumos") for c in inserts))

    def test_sincronizacao_volta_simulada_local(self):
        database.salvar_resumo(
            self.pid,
            {"demanda_inicial": "Fictícia", "o_que_nao_coube_nos_campos": "Livre"},
            db_path=self.db,
        )
        database.criar_registro_sessao(
            {
                "paciente_id": self.pid,
                "data_sessao": date(2026, 12, 21),
                "tipo_registro": "sessao",
                "o_que_apareceu_hoje": "Fictício",
            },
            db_path=self.db,
        )
        destino = os.path.join(self._tmp.name, "destino.db")
        database.init_db(db_path=destino)

        def fake_query(sql, params=None, ignorar_flag_local=False):
            tabela = sql.rsplit(" ", 1)[-1]
            conn = sqlite3.connect(self.db)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(f"SELECT * FROM {tabela}").fetchall()
            conn.close()
            cols = list(rows[0].keys()) if rows else [
                r[1]
                for r in sqlite3.connect(self.db).execute(f"PRAGMA table_info({tabela})")
            ]
            cols_map = {name: i for i, name in enumerate(cols)}
            return database.TursoResultSet(
                columns=cols,
                rows=[database.TursoRow(tuple(r), cols_map) for r in rows],
            )

        with mock.patch.object(
            database, "get_turso_credentials", return_value=("https://exemplo.invalid", "token-ficticio")
        ), mock.patch.object(database, "_garantir_schema_turso", lambda: None), mock.patch.object(
            database, "executar_turso_query", fake_query
        ):
            totais = database.sincronizar_turso_para_local(
                db_destino_path=destino, fazer_backup_previo=False
            )
        self.assertEqual(totais["prontuario_resumos"], 1)
        self.assertEqual(totais["registros_sessao"], 1)
        resumo = database.obter_resumo_atual(self.pid, db_path=destino)
        self.assertEqual(resumo["o_que_nao_coube_nos_campos"], "Livre")


if __name__ == "__main__":
    unittest.main(verbosity=2)
