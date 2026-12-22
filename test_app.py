"""
Suite de testes automatizados para validar segurança (falha fechada) e regras de negócio
principais do Consultório Psico em banco SQLite descartável com pacientes fictícios.
Nunca acessa banco de produção nem Turso real.
"""

import os
import tempfile
from datetime import date, datetime

import auth
import database
import email_service


def _env_backup(chaves):
    return {k: os.environ.get(k) for k in chaves}


def _env_restore(backup):
    for k, v in backup.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def rodar_testes():
    chaves_env = [
        "APP_USERNAME",
        "APP_PASSWORD",
        "USE_LOCAL_DB",
        "TURSO_DATABASE_URL",
        "TURSO_DB_URL",
        "TURSO_AUTH_TOKEN",
        "TURSO_TOKEN",
        "WHEREBY_ROOM_URL",
        "WHEREBY_URL",
        "ADMIN_EMAIL",
        "ADMIN_PASSWORD",
        "ADMIN_NAME",
    ]
    backup_env = _env_backup(chaves_env)
    fd, test_db = tempfile.mkstemp(prefix="test_consultorio_", suffix=".db")
    os.close(fd)
    if os.path.exists(test_db):
        os.remove(test_db)

    try:
        # Limpa variáveis sensíveis para testar falha fechada
        for k in chaves_env:
            os.environ.pop(k, None)

        print("1. Testando falha fechada de autenticação (sem APP_PASSWORD)...")
        assert auth.autenticacao_configurada() is False
        ok, _ = auth.verificar_credenciais("aparecidagago@gmail.com", "qualquer_senha")
        assert ok is False, "Sem APP_PASSWORD, autenticação deve recusar"
        ok_adm, _ = auth.verificar_credenciais("admin", "admin123")
        assert ok_adm is False, "Fallback admin/admin123 não deve existir"

        print("2. Testando autenticação com credenciais fictícias configuradas via ambiente...")
        os.environ["APP_USERNAME"] = "terapeuta.teste@example.com"
        os.environ["APP_PASSWORD"] = "SenhaFicticia#2026"
        assert auth.autenticacao_configurada() is True
        ok_val, user_val = auth.verificar_credenciais("terapeuta.teste@example.com", "SenhaFicticia#2026")
        assert ok_val is True and user_val == "terapeuta.teste@example.com"
        ok_err, _ = auth.verificar_credenciais("terapeuta.teste@example.com", "senha_errada")
        assert ok_err is False

        print("3. Testando falha fechada de banco de dados (sem USE_LOCAL_DB=true e sem Turso)...")
        os.environ["USE_LOCAL_DB"] = "false"
        falhou_fechado = False
        try:
            database.executar_sql("SELECT 1")
        except database.DatabaseConfigError:
            falhou_fechado = True
        assert falhou_fechado is True, "Deveria lançar DatabaseConfigError sem modo local nem Turso"

        print("4. Inicializando banco SQLite descartável e verificando ausência de seed hardcoded...")
        os.environ["USE_LOCAL_DB"] = "true"
        database.init_db(db_path=test_db)
        res_u = database.executar_sql("SELECT COUNT(*) AS total FROM usuarios", db_path=test_db)
        assert int(res_u.rows[0]["total"]) == 0, "init_db não deve criar usuário hardcoded sem ADMIN_EMAIL/ADMIN_PASSWORD"

        # Bootstrap explícito com dados fictícios
        os.environ["ADMIN_EMAIL"] = "bootstrap.teste@example.com"
        os.environ["ADMIN_PASSWORD"] = "BootstrapFicticio#1"
        database.init_db(db_path=test_db)
        u_boot = database.autenticar_usuario_db("bootstrap.teste@example.com", "BootstrapFicticio#1", db_path=test_db)
        assert u_boot is not None and u_boot["email"] == "bootstrap.teste@example.com"

        print("5. Testando criação de Paciente fictício + 3 Prontuários legados + Aniversários na Agenda...")
        pac_id = database.criar_paciente(
            {
                "nome": "Paciente Ficticio Alfa",
                "telefone": "(11) 98888-7777",
                "data_nascimento": date(1990, 11, 20),
                "sexo": 2,
                "email": "alfa@example.com",
                "cpf": "111.222.333-44",
                "cpf_pagador": "555.666.777-88",
                "pais": 1,
                "cep": "01001-000",
                "logradouro": "Rua Exemplo",
                "numero_logradouro": "10",
                "bairro": "Centro",
                "cidade": "São Paulo",
                "estado": "SP",
                "tipo_pagamento": "3",  # Semanal -> normalizado Por sessão, zera dia_vencimento inicialmente
                "valor_sessao": 180.0,
                "dia_vencimento": 15,
                "ativo": 1,
            },
            db_path=test_db,
        )
        assert pac_id > 0

        pac = database.obter_paciente_por_id(pac_id, db_path=test_db)
        assert pac["dia_vencimento"] == 0, "Pagamento Por sessão deve iniciar com dia_vencimento = 0"

        pronts = database.listar_prontuarios_paciente(pac_id, db_path=test_db)
        paginas = sorted([p["pagina"] for p in pronts])
        assert paginas == ["Entrevista", "Queixa", "Sessões"], f"Páginas incorretas: {paginas}"

        ags_aniv = database.listar_agendamentos(paciente_id=pac_id, incluir_aniversarios=True, db_path=test_db)
        assert any(a["tipo_consulta"] == 4 for a in ags_aniv), "Aniversários não foram gerados na agenda"

        print("6. Testando criação de Agendamento Profissional com Recorrência Semanal (4 sessões)...")
        ids_ag = database.criar_agendamento(
            {
                "paciente_id": pac_id,
                "tipo_consulta": 1,
                "valor_sessao": 180.0,
                "inicio_sessao": datetime(2026, 11, 13, 14, 0),
                "fim_sessao": datetime(2026, 11, 13, 15, 0),
                "tipo_recorrencia": 5,
                "numero_recorrencias": 4,
            },
            db_path=test_db,
        )
        assert len(ids_ag) == 4, f"Esperava 4 agendamentos criados, obteve {len(ids_ag)}"

        print("7. Testando atualização para 'Atendido (1)' -> Geração automática de Pagamento + DiaVencimento...")
        res_upd = database.atualizar_agendamento(
            ids_ag[0],
            {
                "status_consulta": 1,
                "tipo_consulta": 1,
                "valor_sessao": 180.0,
                "inicio_sessao": datetime(2026, 11, 13, 14, 0),
                "fim_sessao": datetime(2026, 11, 13, 15, 0),
            },
            db_path=test_db,
        )
        assert res_upd["pagamento_gerado_id"] is not None, "Deveria ter gerado pagamento automaticamente"

        pags = database.listar_pagamentos(paciente_id=pac_id, mes=11, ano=2026, db_path=test_db)
        assert len(pags) == 1 and pags[0]["status_pagamento"] == 2 and float(pags[0]["valor"]) == 180.0

        pac_pos = database.obter_paciente_por_id(pac_id, db_path=test_db)
        assert pac_pos["dia_vencimento"] == 13

        print("8. Testando Alertas do mês 11/2026 e exclusão de recorrência pendente...")
        alertas = database.listar_alertas_mes_ano(mes=11, ano=2026, incluir_pagamentos_abertos=True, db_path=test_db)
        categorias = {a["categoria"] for a in alertas}
        assert 1 in categorias and 2 in categorias

        excluidos = database.excluir_recorrencia_profissional(pac_id, db_path=test_db)
        assert excluidos == 3

        print("9. Testando convite .ics sem link Whereby pessoal embutido...")
        assert email_service.obter_whereby_url() is None
        ics_str = email_service.gerar_conteudo_ics(
            paciente_nome="Paciente Ficticio Alfa",
            paciente_email="alfa@example.com",
            inicio_sessao=datetime(2026, 11, 13, 14, 0),
            fim_sessao=datetime(2026, 11, 13, 15, 0),
            tipo_recorrencia=5,
            numero_recorrencias=4,
        )
        assert "BEGIN:VCALENDAR" in ics_str and "FREQ=WEEKLY;INTERVAL=1;COUNT=4" in ics_str
        assert "LOCATION:Atendimento Online" in ics_str
        assert "whereby.com/" not in ics_str.lower()

        print("\n✅ TODOS OS TESTES BASE E DE SEGURANÇA PASSARAM COM SUCESSO!")
    finally:
        _env_restore(backup_env)
        if os.path.exists(test_db):
            os.remove(test_db)


if __name__ == "__main__":
    rodar_testes()
