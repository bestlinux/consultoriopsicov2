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
