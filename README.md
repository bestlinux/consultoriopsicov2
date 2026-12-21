# 🧠 Consultório Psico — Sistema de Gestão Clínica (Streamlit + SQLite)

Sistema completo de gerenciamento de consultório de psicologia convertido de `ApiConsultorio` (.NET 8) e `ConsultorioUI` (Blazor WebAssembly) para **Python + Streamlit + SQLite**, seguindo a mesma arquitetura do projeto `HqCatalog`.

**Profissional:** Aparecida Gago Machado — CRP 06/149382 (`aparecidagago@gmail.com`)

---

## 🚀 Como Iniciar

Basta executar o arquivo **`iniciar.bat`** (duplo clique) ou rodar no terminal:

```powershell
py -3.14 -m streamlit run app.py --server.port 8502
```

Acesse no navegador: **http://localhost:8502**

---

## 🔐 Configuração (segredos fora do código)

Não existe senha padrão nem token embutido neste repositório. Configure os
valores reais apenas no `.env` local (ignorado pelo Git) ou nos **secrets do
Streamlit Cloud** — veja os nomes das variáveis em `.env.example`:

- `APP_PASSWORD` (**obrigatória**): senha de acesso ao sistema. Sem ela, o
  login falha fechado com erro de configuração. `APP_USERNAME` é opcional.
- Banco de dados: use `USE_LOCAL_DB=true` para o SQLite local, **ou**
  configure `TURSO_DATABASE_URL` e `TURSO_AUTH_TOKEN` para o Turso Cloud.
  Sem uma das duas opções, o app não abre.
- `WHEREBY_ROOM_URL`: link da sala de atendimento online.
- Bootstrap opcional do usuário inicial no banco: `ADMIN_EMAIL` +
  `ADMIN_PASSWORD` (e `ADMIN_NOME`) apenas na primeira execução; remova
  `ADMIN_PASSWORD` da configuração depois.
- Opcional: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER` e `SMTP_PASSWORD` para
  envio automático dos convites `.ics`.

Nunca commite valores reais de senha, token ou link de sala.

---

## 📦 Estrutura do Projeto

- `app.py`: Interface principal em Streamlit (Alertas, Agenda em Dia/Semana/Mês/Ano, Pacientes, Pagamentos e Prontuários).
- `database.py`: Camada de dados em **SQLite Local (`consultorio.db`)** com suporte híbrido opcional ao **Turso Cloud** e todas as regras de negócio automáticas.
- `auth.py`: Controle de autenticação e sessão.
- `config.py`: Leitura de segredos do ambiente/`st.secrets` (sem valores no código).
- `email_service.py`: Geração de convites de calendário `.ics` (iCalendar com suporte a recorrência semanal e quinzenal e link do Whereby) + envio SMTP opcional.
- `.streamlit/config.toml`: Configuração de servidor e tema escuro (`software-dark`).
- `iniciar.bat`: Inicializador rápido para Windows.

---

## 📋 Prontuário resumido (fase 1)

Na página de prontuário, cada paciente tem as abas **Resumão**, **Sessões**,
**Histórico** e **Legado**:

- Resumão com 8 campos principais + “O que não coube nos campos” opcional,
  salvamento parcial, rascunho automático e histórico de versões.
- Registro curto de sessão com 4 campos + “Anotação livre”, marcação
  “levar para supervisão ou terapia” e vínculo opcional com a agenda.
- Falta/cancelamento com anotação rápida de motivo/enquadre.
- Selo discreto “atualizar quando der” para resumão ausente ou sem
  atualização há mais de 90 dias, além de sessões/faltas/cancelamentos
  ainda sem registro.
- Prontuário antigo preservado no Legado, sem conversão automática; após a
  migração concluída manualmente, fica em somente leitura com opção de
  destravar.

Testes com dados fictícios:

```bash
USE_LOCAL_DB=true python3 -m unittest test_prontuario_resumido -v
USE_LOCAL_DB=true python3 test_app.py
```
