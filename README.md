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

## 🔐 Credenciais Padrão

- **Usuário / E-mail:** `aparecidagago@gmail.com`
- **Senha:** `200314Amor@`
*(Alteráveis a qualquer momento no arquivo `.env` ou na tabela `usuarios` do SQLite).*

---

## 📦 Estrutura do Projeto

- `app.py`: Interface principal em Streamlit (Alertas, Agenda em Dia/Semana/Mês/Ano, Pacientes, Pagamentos e Prontuários).
- `database.py`: Camada de dados em **SQLite Local (`consultorio.db`)** com suporte híbrido opcional ao **Turso Cloud** e todas as regras de negócio automáticas.
- `auth.py`: Controle de autenticação e sessão.
- `email_service.py`: Geração de convites de calendário `.ics` (iCalendar com suporte a recorrência semanal e quinzenal e link do Whereby) + envio SMTP opcional.
- `.streamlit/config.toml`: Configuração de servidor e tema escuro (`software-dark`).
- `iniciar.bat`: Inicializador rápido para Windows.
