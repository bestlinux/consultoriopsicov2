"""
Suite de testes automatizados para validar 100% das regras de negócio
do Consultório Psico (SQLite + Regras de Domínio do ApiConsultorio/ConsultorioUI).
"""

import os
import sqlite3
import tempfile
from datetime import datetime, date

# Configuração fictícia de teste — nenhum segredo real, banco isolado.
os.environ.setdefault("APP_USERNAME", "teste@exemplo.invalid")
os.environ.setdefault("APP_PASSWORD", "senha-de-teste-ficticia")
os.environ.setdefault("USE_LOCAL_DB", "true")
os.environ.setdefault("WHEREBY_ROOM_URL", "https://whereby.com/sala-de-teste-ficticia")
os.environ.pop("ADMIN_EMAIL", None)
os.environ.pop("ADMIN_PASSWORD", None)

import database
import auth
import email_service

_TEST_DIR = tempfile.TemporaryDirectory(prefix="consultorio-teste-")
TEST_DB = os.path.join(_TEST_DIR.name, "test_consultorio_temp.db")


def rodar_testes():
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)

    try:
        print("1. Inicializando banco SQLite de teste...")
        database.init_db(db_path=TEST_DB)

        print("2. Testando autenticação configurada e recusas...")
        ok, user = auth.verificar_credenciais("teste@exemplo.invalid", "senha-de-teste-ficticia")
        assert ok is True and user == "teste@exemplo.invalid", "Falha no login configurado"
        ok_errada, _ = auth.verificar_credenciais("teste@exemplo.invalid", "senha-errada-ficticia")
        assert ok_errada is False, "Senha errada não deveria autenticar"
        ok_admin, _ = auth.verificar_credenciais("admin", "senha-errada-ficticia")
        assert ok_admin is False, "Não deve existir conta de fallback"
        conn = sqlite3.connect(TEST_DB)
        total_usuarios = conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]
        conn.close()
        assert total_usuarios == 0, "init_db não deve criar usuário sem bootstrap configurado"

        print("3. Testando criação de Paciente + geração automática de 3 Prontuários e Aniversários na Agenda...")
        pac_id = database.criar_paciente(
            {
                "nome": "Maria Silva Teste",
                "telefone": "(11) 98888-7777",
                "data_nascimento": date(1990, 11, 20),
                "sexo": 2,
                "email": "maria@teste.com",
                "cpf": "123.456.789-00",
                "cpf_pagador": "987.654.321-00",
                "pais": 1,
                "cep": "01001-000",
                "logradouro": "Praça da Sé",
                "numero_logradouro": "10",
                "bairro": "Sé",
                "cidade": "São Paulo",
                "estado": "SP",
                "tipo_pagamento": "3",  # Semanal -> deve zerar dia_vencimento inicialmente
                "valor_sessao": 180.0,
                "dia_vencimento": 15,
                "ativo": 1,
            },
            db_path=TEST_DB,
        )
        assert pac_id > 0

        pac = database.obter_paciente_por_id(pac_id, db_path=TEST_DB)
        assert pac["dia_vencimento"] == 0, "Pagamento Semanal deve iniciar com dia_vencimento = 0"

        # Verifica as 3 páginas automáticas de prontuário
        pronts = database.listar_prontuarios_paciente(pac_id, db_path=TEST_DB)
        paginas = sorted([p["pagina"] for p in pronts])
        assert paginas == ["Entrevista", "Queixa", "Sessões"], f"Páginas incorretas: {paginas}"

        # Verifica aniversários gerados na agenda (TipoConsulta == 4)
        ags_aniv = database.listar_agendamentos(paciente_id=pac_id, incluir_aniversarios=True, db_path=TEST_DB)
        assert any(a["tipo_consulta"] == 4 for a in ags_aniv), "Aniversários não foram gerados na agenda"

        print("4. Testando criação de Agendamento Profissional com Recorrência Semanal (4 sessões)...")
        ids_ag = database.criar_agendamento(
            {
                "paciente_id": pac_id,
                "tipo_consulta": 1,  # Online
                "valor_sessao": 180.0,
                "inicio_sessao": datetime(2026, 11, 13, 14, 0),
                "fim_sessao": datetime(2026, 11, 13, 15, 0),
                "tipo_recorrencia": 5,  # Semanal
                "numero_recorrencias": 4,
            },
            db_path=TEST_DB,
        )
        assert len(ids_ag) == 4, f"Esperava 4 agendamentos criados, obteve {len(ids_ag)}"

        print("5. Testando atualização de Agendamento para 'Atendido (1)' -> Geração automática de Pagamento + DiaVencimento...")
        res_upd = database.atualizar_agendamento(
            ids_ag[0],
            {
                "status_consulta": 1,  # Atendido
                "tipo_consulta": 1,
                "valor_sessao": 180.0,
                "inicio_sessao": datetime(2026, 11, 13, 14, 0),
                "fim_sessao": datetime(2026, 11, 13, 15, 0),
            },
            db_path=TEST_DB,
        )
        assert res_upd["pagamento_gerado_id"] is not None, "Deveria ter gerado pagamento automaticamente"

        pags = database.listar_pagamentos(paciente_id=pac_id, mes=11, ano=2026, db_path=TEST_DB)
        assert len(pags) == 1 and pags[0]["status_pagamento"] == 2 and float(pags[0]["valor"]) == 180.0

        pac_pos = database.obter_paciente_por_id(pac_id, db_path=TEST_DB)
        assert pac_pos["dia_vencimento"] == 13, f"DiaVencimento deveria ser 13 (dia da sessão), mas é {pac_pos['dia_vencimento']}"

        print("6. Testando Alertas do mês 11/2026 (Aniversário + Pagamento em Aberto)...")
        alertas = database.listar_alertas_mes_ano(mes=11, ano=2026, incluir_pagamentos_abertos=True, db_path=TEST_DB)
        categorias = {a["categoria"] for a in alertas}
        assert 1 in categorias and 2 in categorias, f"Esperava alertas de aniversário (1) e pagamento (2), obteve: {alertas}"

        print("7. Testando exclusão de recorrência pendente do paciente...")
        excluidos = database.excluir_recorrencia_profissional(pac_id, db_path=TEST_DB)
        assert excluidos == 3, f"Esperava excluir as 3 sessões restantes pendentes (status 4), excluiu {excluidos}"

        print("8. Testando geração de convite .ics com RRULE...")
        ics_str = email_service.gerar_conteudo_ics(
            paciente_nome="Maria Silva Teste",
            paciente_email="maria@teste.com",
            inicio_sessao=datetime(2026, 11, 13, 14, 0),
            fim_sessao=datetime(2026, 11, 13, 15, 0),
            tipo_recorrencia=5,
            numero_recorrencias=4,
        )
        assert "BEGIN:VCALENDAR" in ics_str and "FREQ=WEEKLY;INTERVAL=1;COUNT=4" in ics_str

        print("\n✅ TODOS OS TESTES PASSARAM COM SUCESSO!")

    finally:
        if os.path.exists(TEST_DB):
            os.remove(TEST_DB)


if __name__ == "__main__":
    rodar_testes()
