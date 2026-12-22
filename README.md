# 🧠 Consultório Psico — Sistema de Gestão Clínica (Streamlit + SQLite / Turso)

Sistema de gerenciamento de consultório de psicologia em **Python + Streamlit + SQLite / Turso Cloud**.

**Profissional:** Aparecida Gago Machado — CRP 06/149382 (`aparecidagago@gmail.com`)

---

## 🔒 Configuração Obrigatória (Falha Fechada)

O sistema **não possui senhas nem tokens embutidos no código** e falha fechado sem configuração.
Antes de iniciar, copie `.env.example` para `.env` (ou configure `st.secrets` no Streamlit Cloud) e defina:

- `APP_PASSWORD` *(obrigatório)*: senha de acesso ao sistema.
- `APP_USERNAME` *(opcional)*: usuário de login (padrão `aparecidagago@gmail.com`).
- **Banco de dados** *(escolha um modo)*:
  - Modo local: `USE_LOCAL_DB=true` (usa `DB_PATH`, padrão `consultorio.db`).
  - Modo nuvem: `USE_LOCAL_DB=false` + `TURSO_DATABASE_URL` + `TURSO_AUTH_TOKEN`.
- `WHEREBY_ROOM_URL` *(opcional)*: link da sala online (sem ela, o botão da sala fica desabilitado).
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` *(opcionais)*: envio automático de convites `.ics`.

---

## 🚀 Como Iniciar

Localmente (com `.env` configurado):

```bash
streamlit run app.py --server.port 8502
```

No Windows, também é possível usar `iniciar.bat`.

---

## 📋 Prontuário Resumido — Fase 1

Na aba **Prontuário**, cada paciente dispõe de 4 seções:

- **Resumão:** 8 campos estruturados + campo livre opcional (*"O que não coube nos campos"*, sem orientação), salvar parcial sempre, completude calculada apenas sobre os 8 campos, **rascunho automático** ao sair/confirmar cada campo (sem virar versão até clicar em salvar) e botão **"Usar como base"** em *Onde paramos* puxando o fio da última sessão sob demanda.
- **Sessões:** registro curto com 4 campos + *"Anotação livre"* (sem orientação) + marcação *"Levar para supervisão ou terapia"* (com filtro), vínculo opcional à agenda sem duplicidade, registro manual, histórico de versões, rascunho automático e anotação rápida de **falta/cancelamento** (campo único de motivo/enquadre).
- **Histórico:** versões do Resumão em ordem decrescente com opção *"Usar como base no editor"* (carrega como rascunho sem salvar sozinho).
- **Legado:** prontuário antigo (*Queixa*, *Entrevista*, *Sessões*) preservado integralmente, sem apagar nem converter automaticamente. Após migração explícita do paciente (exigindo ao menos 1 Resumão salvo), o legado trava em **somente leitura**, com botão para destravar/travar novamente.
- **Fila discreta de pendências:** selo *"atualizar quando der"* para pacientes ativos sem resumão ou há **mais de 90 dias** sem atualização, além de sessões atendidas sem registro e faltas/cancelamentos sem anotação (sem exibir conteúdo clínico).

*(Fechamento da semana e Pensamento do caso ficam reservados para a Fase 2.)*

---

## 📦 Estrutura do Projeto

- `app.py`: Interface principal em Streamlit (Alertas, Agenda em Dia/Semana/Mês/Ano, Pacientes, Pagamentos e Prontuário Resumido).
- `config.py`: Leitura centralizada de variáveis de ambiente / `st.secrets` (sem segredos hardcoded).
- `database.py`: Camada de dados híbrida (SQLite Local / Turso Cloud via HTTP Pipeline), DDL compartilhado e regras de negócio.
- `auth.py`: Autenticação em tempo constante, falha fechada sem `APP_PASSWORD` e expiração de sessão em 4 horas.
- `email_service.py`: Geração de convites `.ics` e envio SMTP opcional.
- `test_app.py` e `test_prontuario_resumido.py`: Testes automatizados usando apenas pacientes fictícios em banco SQLite temporário.
