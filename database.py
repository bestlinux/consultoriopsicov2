"""
Módulo de Gerenciamento do Banco de Dados para o Consultório Psico (Streamlit + SQLite).
Baseado na arquitetura híbrida do HqCatalog (SQLite Local como padrão + suporte opcional ao Turso Cloud)
e implementando 100% das entidades e regras de negócio do ApiConsultorio e ConsultorioUI.
"""

import io
import os
import time
import base64
import shutil
import sqlite3
import hashlib
from datetime import datetime, date, timedelta
from typing import List, Dict, Any, Optional, Tuple

try:
    import requests
except ImportError:
    requests = None

try:
    import pandas as pd
except ImportError:
    pd = None

import config

DB_DEFAULT_PATH = config.get_db_path()
DB_FILE = DB_DEFAULT_PATH


class DatabaseConfigError(RuntimeError):
    """Erro levantado quando o banco não está configurado (falha fechada)."""


class ProntuarioLegadoBloqueadoError(PermissionError):
    """Erro levantado ao tentar alterar o prontuário legado de um paciente travado em somente leitura."""


# ---------------------------------------------------------------------------
# CONSTANTES DE DOMÍNIO (Mapeadas do ApiConsultorio / ConsultorioUI)
# ---------------------------------------------------------------------------
SEXO_MAP = {
    1: "Masculino",
    2: "Feminino",
    3: "Outros",
}

PAIS_MAP = {
    1: "Brasil",
    2: "Espanha",
}

TIPO_PAGAMENTO_MAP = {
    1: "Mensal",
    2: "Por sessão",
    3: "Por sessão",
    "1": "Mensal",
    "2": "Por sessão",
    "3": "Por sessão",
}


def normalizar_forma_pagamento(valor: Any) -> str:
    """Normaliza a forma de pagamento para '1' (Mensal) ou '2' (Por sessão)."""
    s = str(valor or "1").strip().lower()
    if s in ("2", "3", "por sessão", "por sessao", "avulso", "semanal"):
        return "2"
    return "1"

ATIVO_MAP = {
    1: "Ativo",
    2: "Inativo",
}

TIPO_CONSULTA_MAP = {
    1: "Online",
    2: "Presencial",
    3: "Primeiro Atendimento",
    4: "Aniversário",
}

STATUS_CONSULTA_MAP = {
    0: "Aniversário",
    1: "Atendido",
    2: "Faltou",
    3: "Desmarcado",
    4: "Não atendido",
}

STATUS_CONSULTA_CORES = {
    0: "#ec4899",  # Rosa (Aniversário)
    1: "#16a34a",  # Verde (Atendido)
    2: "#dc2626",  # Vermelho (Faltou)
    3: "#ca8a04",  # Amarelo/Âmbar (Desmarcado)
    4: "#ff6347",  # Tomate/Salmão (Não atendido - padrão)
}

CATEGORIA_PESSOAL_MAP = {
    1: "Médico",
    2: "Terapia",
    3: "Supervisão",
    4: "Grupo de Estudos",
    5: "Clube do livro psicanálise",
    6: "Clube do livro",
    7: "Textos de Freud",
    8: "Confraria",
    9: "Psicanálise",
    10: "Francês",
    11: "Outros",
}

TIPO_RECORRENCIA_MAP = {
    0: "Nenhuma",
    5: "Semanal",
    6: "Quinzenal",
}

STATUS_PAGAMENTO_MAP = {
    1: "Pago",
    2: "Aberto",
}

MESES_MAP = {
    1: "Janeiro",
    2: "Fevereiro",
    3: "Março",
    4: "Abril",
    5: "Maio",
    6: "Junho",
    7: "Julho",
    8: "Agosto",
    9: "Setembro",
    10: "Outubro",
    11: "Novembro",
    12: "Dezembro",
}

PAGINAS_PRONTUARIO_PADRAO = ["Queixa", "Entrevista", "Sessões"]

# ---------------------------------------------------------------------------
# CONSTANTES DO PRONTUÁRIO RESUMIDO (FASE 1)
# ---------------------------------------------------------------------------
PRAZO_ATUALIZACAO_RESUMAO_DIAS = 90
SELO_PENDENCIA_RESUMAO = "atualizar quando der"
RESUMAO_REGRA_DE_OURO = (
    "Regra de ouro: separar fato (o que aconteceu), escuta (o que você ouviu) "
    "e hipótese (o que você pensa — marcada como hipótese)."
)

RESUMAO_CAMPOS_ESTRUTURADOS = [
    {
        "chave": "quem_e_desde_quando",
        "titulo": "1. Quem é / desde quando",
        "orientacao": "Início, frequência, online ou presencial.",
    },
    {
        "chave": "demanda_inicial",
        "titulo": "2. Demanda inicial",
        "orientacao": "O que trouxe quando chegou?",
    },
    {
        "chave": "o_que_mudou",
        "titulo": "3. O que mudou até aqui",
        "orientacao": "O que já se moveu, mesmo que pouco?",
    },
    {
        "chave": "tema_que_retorna",
        "titulo": "4. Tema que retorna",
        "orientacao": "Aquilo que volta de sessão em sessão, com outras roupas.",
    },
    {
        "chave": "relacao_e_enquadre",
        "titulo": "5. Relação e enquadre",
        "orientacao": "Como chega, faltas e atrasos, pagamento, pedidos — e como você se sente na relação.",
    },
    {
        "chave": "fatos_importantes",
        "titulo": "6. Fatos importantes",
        "orientacao": "Só marcos: datas, acontecimentos, mudanças de vida relevantes.",
    },
    {
        "chave": "onde_paramos",
        "titulo": "7. Onde paramos",
        "orientacao": "Última sessão: tema, uma fala que ficou e o fio para a próxima.",
    },
    {
        "chave": "o_que_pensar_depois",
        "titulo": "8. O que pensar depois",
        "orientacao": "Uma pergunta do caso e uma leitura curta que dialogue com ela.",
    },
]

RESUMAO_CAMPO_LIVRE = {
    "chave": "o_que_nao_coube",
    "titulo": "O que não coube nos campos",
    "orientacao": "",
}

RESUMAO_CHAVES_ESTRUTURADAS = [c["chave"] for c in RESUMAO_CAMPOS_ESTRUTURADOS]
RESUMAO_TODAS_CHAVES = RESUMAO_CHAVES_ESTRUTURADAS + [RESUMAO_CAMPO_LIVRE["chave"]]

SESSAO_CAMPOS_ESTRUTURADOS = [
    {
        "chave": "o_que_apareceu_hoje",
        "titulo": "O que apareceu hoje",
        "orientacao": "Tema e afetos em 1 frase",
    },
    {
        "chave": "fala_ou_cena",
        "titulo": "Uma fala ou cena que ficou",
        "orientacao": "",
    },
    {
        "chave": "como_eu_me_senti",
        "titulo": "Como eu me senti",
        "orientacao": "O que me tocou, em 1 frase",
    },
    {
        "chave": "fio_proxima_sessao",
        "titulo": "Fio para a próxima sessão",
        "orientacao": "",
    },
]

SESSAO_CAMPO_LIVRE = {
    "chave": "anotacao_livre",
    "titulo": "Anotação livre",
    "orientacao": "",
}

SESSAO_CHAVES_ESTRUTURADAS = [c["chave"] for c in SESSAO_CAMPOS_ESTRUTURADOS]
SESSAO_TODAS_CHAVES = SESSAO_CHAVES_ESTRUTURADAS + [SESSAO_CAMPO_LIVRE["chave"]]

TIPO_REGISTRO_SESSAO = "sessao"
TIPO_REGISTRO_FALTA = "falta_cancelamento"


# ---------------------------------------------------------------------------
# CAMADA DE CONEXÃO SQLITE LOCAL + SUPORTE HÍBRIDO TURSO CLOUD (FAIL-CLOSED)
# ---------------------------------------------------------------------------
def get_turso_credentials(ignorar_flag_local: bool = False) -> Tuple[Optional[str], Optional[str]]:
    """Recupera as credenciais do Turso do ambiente ou dos secrets do Streamlit (sem defaults hardcoded)."""
    return config.get_turso_config(ignorar_flag_local=ignorar_flag_local)


def is_using_turso() -> bool:
    """Verifica se o banco está configurado para usar o Turso Cloud."""
    url, token = get_turso_credentials()
    return bool(url and token)


class TursoRow(tuple):
    """Representação leve e compatível de uma linha retornada pelo Turso Cloud ou SQLite."""
    def __new__(cls, values, cols_map):
        inst = super().__new__(cls, values)
        inst._cols_map = cols_map
        return inst

    def __getitem__(self, item):
        if isinstance(item, str):
            idx = self._cols_map.get(item)
            if idx is None:
                # Tenta busca case-insensitive
                for k, v in self._cols_map.items():
                    if k.lower() == item.lower():
                        return super().__getitem__(v)
                raise KeyError(f"Coluna '{item}' não encontrada na linha.")
            return super().__getitem__(idx)
        return super().__getitem__(item)

    def __contains__(self, key):
        return key in self._cols_map

    def keys(self):
        return list(self._cols_map.keys())

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def as_dict(self) -> Dict[str, Any]:
        return {k: super(TursoRow, self).__getitem__(idx) for k, idx in self._cols_map.items()}


class TursoResultSet:
    """Conjunto de resultados de consulta compatível com SQLite."""
    def __init__(
        self,
        columns: List[str],
        rows: List[TursoRow],
        last_insert_rowid: Optional[int] = None,
        rows_affected: int = 0,
    ):
        self.columns = tuple(columns)
        self.rows = rows
        self.last_insert_rowid = last_insert_rowid
        self.rows_affected = rows_affected


def _serializar_param_turso(val: Any) -> Dict[str, Any]:
    if val is None:
        return {"type": "null"}
    elif isinstance(val, bool):
        return {"type": "integer", "value": "1" if val else "0"}
    elif isinstance(val, int):
        return {"type": "integer", "value": str(val)}
    elif isinstance(val, float):
        return {"type": "float", "value": val}
    elif isinstance(val, (bytes, bytearray)):
        return {"type": "blob", "base64": base64.b64encode(val).decode("ascii")}
    else:
        return {"type": "text", "value": str(val)}


def _deserializar_valor_turso(v: Any) -> Any:
    if not isinstance(v, dict):
        return v
    vtype = v.get("type")
    if vtype == "null":
        return None
    elif vtype == "integer":
        return int(v.get("value", 0))
    elif vtype == "float":
        return float(v.get("value", 0.0))
    elif vtype == "text":
        return str(v.get("value", ""))
    elif vtype == "blob":
        return base64.b64decode(v.get("base64", ""))
    return v.get("value")


_TURSO_HTTP_SESSION = None


def get_turso_session() -> Any:
    global _TURSO_HTTP_SESSION
    if requests is None:
        raise RuntimeError("Biblioteca 'requests' não instalada para conexão com o Turso Cloud.")
    if _TURSO_HTTP_SESSION is None:
        _TURSO_HTTP_SESSION = requests.Session()
    return _TURSO_HTTP_SESSION


def executar_turso_query(
    sql: str,
    params: Optional[List[Any]] = None,
    max_retries: int = 3,
    ignorar_flag_local: bool = False,
) -> TursoResultSet:
    """Executa uma consulta no Turso Cloud via HTTP Pipeline."""
    url, token = get_turso_credentials(ignorar_flag_local=ignorar_flag_local)
    if not url or not token:
        raise DatabaseConfigError("Credenciais do Turso não configuradas.")

    endpoint = url.replace("libsql://", "https://").rstrip("/") + "/v2/pipeline"
    session = get_turso_session()

    clean_params = params if params is not None else []
    args = [_serializar_param_turso(p) for p in clean_params]
    payload = {
        "requests": [
            {"type": "execute", "stmt": {"sql": sql, "args": args}},
            {"type": "close"},
        ]
    }
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    ultimo_erro = None
    for tentativa in range(1, max_retries + 1):
        try:
            r = session.post(endpoint, json=payload, headers=headers, timeout=45)
            r.raise_for_status()
            data = r.json()
            res_block = data.get("results", [{}])[0]
            if res_block.get("type") == "error":
                err_msg = res_block.get("error", {}).get("message", "Erro no Turso")
                raise RuntimeError(err_msg)

            result_data = res_block.get("response", {}).get("result", {})
            cols = [c.get("name", "") for c in result_data.get("cols", [])]
            cols_map = {name: i for i, name in enumerate(cols)}

            rows = []
            for r_raw in result_data.get("rows", []):
                vals = [_deserializar_valor_turso(cell) for cell in r_raw]
                rows.append(TursoRow(vals, cols_map))

            return TursoResultSet(
                columns=cols,
                rows=rows,
                last_insert_rowid=result_data.get("last_insert_rowid"),
                rows_affected=result_data.get("affected_row_count", 0),
            )
        except Exception as ex:
            ultimo_erro = ex
            if tentativa < max_retries:
                time.sleep(0.2 * tentativa)

    raise ultimo_erro


def get_sqlite_connection(db_path: str = DB_DEFAULT_PATH) -> sqlite3.Connection:
    """Retorna uma conexão SQLite local configurada com Row factory."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _row_to_dict(row: Any) -> Dict[str, Any]:
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    if isinstance(row, TursoRow):
        return row.as_dict()
    if isinstance(row, sqlite3.Row):
        return {k: row[k] for k in row.keys()}
    return dict(row)


def executar_sql(
    sql: str,
    params: Optional[List[Any]] = None,
    db_path: str = DB_DEFAULT_PATH,
) -> TursoResultSet:
    """
    Executa qualquer comando SQL no SQLite local (quando USE_LOCAL_DB=true ou db_path explícito)
    ou no Turso Cloud (quando TURSO_DATABASE_URL e TURSO_AUTH_TOKEN estiverem configurados).
    Falha fechado (DatabaseConfigError) se nenhum modo estiver configurado.
    """
    clean_params = params if params is not None else []
    usando_path_custom = db_path != DB_DEFAULT_PATH

    if not usando_path_custom:
        if not config.is_local_db_enabled():
            url, token = get_turso_credentials()
            if url and token:
                return executar_turso_query(sql, clean_params)
            raise DatabaseConfigError(
                "Banco de dados não configurado: defina TURSO_DATABASE_URL e TURSO_AUTH_TOKEN "
                "ou habilite explicitamente USE_LOCAL_DB=true para usar SQLite local."
            )

    conn = get_sqlite_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute(sql, clean_params)
        if sql.lstrip().upper().startswith(("SELECT", "PRAGMA")):
            fetched = cur.fetchall()
            cols = [desc[0] for desc in cur.description] if cur.description else []
            cols_map = {name: i for i, name in enumerate(cols)}
            rows = [TursoRow(tuple(r), cols_map) for r in fetched]
            return TursoResultSet(columns=cols, rows=rows, last_insert_rowid=cur.lastrowid, rows_affected=len(rows))
        else:
            conn.commit()
            return TursoResultSet(
                columns=[],
                rows=[],
                last_insert_rowid=cur.lastrowid,
                rows_affected=cur.rowcount,
            )
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# INICIALIZAÇÃO DO BANCO DE DADOS E MIGRAÇÕES (DDL COMPARTILHADO SQLITE/TURSO)
# ---------------------------------------------------------------------------
def _obter_ddl_completo() -> List[str]:
    """Retorna todos os comandos DDL idempotentes compartilhados entre SQLite local e Turso Cloud."""
    return [
        """
        CREATE TABLE IF NOT EXISTS pacientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            telefone TEXT DEFAULT '',
            data_nascimento TEXT,
            sexo INTEGER DEFAULT 1,
            email TEXT DEFAULT '',
            cpf TEXT DEFAULT '',
            cpf_pagador TEXT DEFAULT '',
            pais INTEGER DEFAULT 1,
            cep TEXT DEFAULT '',
            logradouro TEXT DEFAULT '',
            numero_logradouro TEXT DEFAULT '',
            complemento TEXT DEFAULT '',
            bairro TEXT DEFAULT '',
            cidade TEXT DEFAULT '',
            estado TEXT DEFAULT '',
            tipo_pagamento TEXT DEFAULT '1',
            valor_sessao REAL DEFAULT 0.0,
            dia_vencimento INTEGER DEFAULT 0,
            status_pagamento INTEGER DEFAULT 1,
            ativo INTEGER DEFAULT 1,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS agendas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            paciente_id INTEGER,
            paciente_nome TEXT DEFAULT '',
            cpf TEXT DEFAULT '',
            cpf_pagador TEXT DEFAULT '',
            tipo_consulta INTEGER DEFAULT 1,
            categoria_agendamento INTEGER,
            observacoes TEXT DEFAULT '',
            status_consulta INTEGER DEFAULT 4,
            inicio_sessao TEXT NOT NULL,
            fim_sessao TEXT NOT NULL,
            valor_sessao REAL DEFAULT 0.0,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id) ON DELETE SET NULL
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS pagamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            paciente_id INTEGER,
            status_pagamento INTEGER NOT NULL DEFAULT 2,
            valor REAL NOT NULL DEFAULT 0.0,
            observacao TEXT DEFAULT '',
            mes INTEGER NOT NULL,
            ano INTEGER NOT NULL,
            forma_pagamento TEXT DEFAULT '',
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id) ON DELETE SET NULL
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS prontuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            paciente_id INTEGER NOT NULL,
            pagina TEXT NOT NULL,
            conteudo TEXT DEFAULT '',
            atualizado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS prontuario_estado (
            paciente_id INTEGER PRIMARY KEY,
            migrado INTEGER NOT NULL DEFAULT 0,
            migrado_em TEXT,
            legado_somente_leitura INTEGER NOT NULL DEFAULT 0,
            legado_alterado_em TEXT,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS prontuario_resumos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            paciente_id INTEGER NOT NULL,
            versao INTEGER NOT NULL,
            quem_e_desde_quando TEXT DEFAULT '',
            demanda_inicial TEXT DEFAULT '',
            o_que_mudou TEXT DEFAULT '',
            tema_que_retorna TEXT DEFAULT '',
            relacao_e_enquadre TEXT DEFAULT '',
            fatos_importantes TEXT DEFAULT '',
            onde_paramos TEXT DEFAULT '',
            o_que_pensar_depois TEXT DEFAULT '',
            o_que_nao_coube TEXT DEFAULT '',
            campos_preenchidos INTEGER NOT NULL DEFAULT 0,
            criado_em TEXT NOT NULL,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS prontuario_resumo_rascunhos (
            paciente_id INTEGER PRIMARY KEY,
            quem_e_desde_quando TEXT DEFAULT '',
            demanda_inicial TEXT DEFAULT '',
            o_que_mudou TEXT DEFAULT '',
            tema_que_retorna TEXT DEFAULT '',
            relacao_e_enquadre TEXT DEFAULT '',
            fatos_importantes TEXT DEFAULT '',
            onde_paramos TEXT DEFAULT '',
            o_que_pensar_depois TEXT DEFAULT '',
            o_que_nao_coube TEXT DEFAULT '',
            atualizado_em TEXT NOT NULL,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS registros_sessao (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            paciente_id INTEGER NOT NULL,
            agendamento_id INTEGER,
            tipo_registro TEXT NOT NULL DEFAULT 'sessao',
            data_sessao TEXT NOT NULL,
            o_que_apareceu_hoje TEXT DEFAULT '',
            fala_ou_cena TEXT DEFAULT '',
            como_eu_me_senti TEXT DEFAULT '',
            fio_proxima_sessao TEXT DEFAULT '',
            anotacao_livre TEXT DEFAULT '',
            motivo_enquadre TEXT DEFAULT '',
            levar_supervisao_terapia INTEGER NOT NULL DEFAULT 0,
            versao INTEGER NOT NULL DEFAULT 1,
            criado_em TEXT NOT NULL,
            atualizado_em TEXT NOT NULL,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id) ON DELETE CASCADE,
            FOREIGN KEY (agendamento_id) REFERENCES agendas(id) ON DELETE SET NULL
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS registros_sessao_versoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registro_sessao_id INTEGER NOT NULL,
            paciente_id INTEGER NOT NULL,
            versao INTEGER NOT NULL,
            tipo_registro TEXT NOT NULL DEFAULT 'sessao',
            data_sessao TEXT NOT NULL,
            o_que_apareceu_hoje TEXT DEFAULT '',
            fala_ou_cena TEXT DEFAULT '',
            como_eu_me_senti TEXT DEFAULT '',
            fio_proxima_sessao TEXT DEFAULT '',
            anotacao_livre TEXT DEFAULT '',
            motivo_enquadre TEXT DEFAULT '',
            levar_supervisao_terapia INTEGER NOT NULL DEFAULT 0,
            criado_em TEXT NOT NULL,
            FOREIGN KEY (registro_sessao_id) REFERENCES registros_sessao(id) ON DELETE CASCADE,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS prontuario_sessao_rascunhos (
            chave TEXT PRIMARY KEY,
            paciente_id INTEGER NOT NULL,
            agendamento_id INTEGER,
            registro_id INTEGER,
            tipo_registro TEXT NOT NULL DEFAULT 'sessao',
            data_sessao TEXT DEFAULT '',
            o_que_apareceu_hoje TEXT DEFAULT '',
            fala_ou_cena TEXT DEFAULT '',
            como_eu_me_senti TEXT DEFAULT '',
            fio_proxima_sessao TEXT DEFAULT '',
            anotacao_livre TEXT DEFAULT '',
            motivo_enquadre TEXT DEFAULT '',
            levar_supervisao_terapia INTEGER NOT NULL DEFAULT 0,
            atualizado_em TEXT NOT NULL,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS tarefas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            paciente_id INTEGER,
            paciente_nome TEXT DEFAULT '',
            descricao TEXT DEFAULT '',
            status INTEGER DEFAULT 1,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id) ON DELETE SET NULL
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            senha_hash TEXT NOT NULL,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_agendas_inicio ON agendas(inicio_sessao);",
        "CREATE INDEX IF NOT EXISTS idx_agendas_paciente ON agendas(paciente_id);",
        "CREATE INDEX IF NOT EXISTS idx_pagamentos_pac_ano_mes ON pagamentos(paciente_id, ano, mes);",
        "CREATE INDEX IF NOT EXISTS idx_prontuarios_paciente ON prontuarios(paciente_id);",
        "CREATE INDEX IF NOT EXISTS idx_resumos_paciente_versao ON prontuario_resumos(paciente_id, versao DESC);",
        "CREATE INDEX IF NOT EXISTS idx_registros_sessao_paciente_data ON registros_sessao(paciente_id, data_sessao DESC);",
        "CREATE INDEX IF NOT EXISTS idx_registros_sessao_agendamento ON registros_sessao(agendamento_id);",
        "CREATE INDEX IF NOT EXISTS idx_registros_sessao_versoes_reg ON registros_sessao_versoes(registro_sessao_id, versao DESC);",
        "CREATE INDEX IF NOT EXISTS idx_sessao_rascunhos_paciente ON prontuario_sessao_rascunhos(paciente_id);",
    ]


def init_db(db_path: str = DB_DEFAULT_PATH, force: bool = False) -> None:
    """
    Cria todas as tabelas do Consultório no SQLite/Turso caso não existam.
    Não faz seed com senha hardcoded; só cria/atualiza usuário se ADMIN_EMAIL e ADMIN_PASSWORD
    estiverem configurados explicitamente.
    """
    for stmt in _obter_ddl_completo():
        executar_sql(stmt, db_path=db_path)

    # Migração segura: garante coluna forma_pagamento na tabela pagamentos
    try:
        res_cols_pg = executar_sql("PRAGMA table_info(pagamentos)", db_path=db_path)
        cols_pg = {str(r["name"]).lower() for r in res_cols_pg.rows}
        if "forma_pagamento" not in cols_pg:
            executar_sql("ALTER TABLE pagamentos ADD COLUMN forma_pagamento TEXT DEFAULT ''", db_path=db_path)
    except Exception:
        pass

    # Bootstrap explícito de usuário somente quando configurado em ambiente/secrets
    admin_email, admin_password, admin_nome = config.get_admin_bootstrap_config()
    if admin_email and admin_password:
        senha_hash = hashlib.sha256(admin_password.encode("utf-8")).hexdigest()
        executar_sql(
            """
            INSERT INTO usuarios (nome, email, senha_hash)
            VALUES (?, ?, ?)
            ON CONFLICT(email) DO UPDATE SET
                nome = excluded.nome,
                senha_hash = excluded.senha_hash
            """,
            [admin_nome, admin_email.strip().lower(), senha_hash],
            db_path=db_path,
        )


# ---------------------------------------------------------------------------
# AUTENTICAÇÃO E USUÁRIOS NO BANCO
# ---------------------------------------------------------------------------
def autenticar_usuario_db(email_ou_nome: str, senha: str, db_path: str = DB_DEFAULT_PATH) -> Optional[Dict[str, Any]]:
    """Verifica usuário na tabela usuarios do SQLite."""
    senha_hash = hashlib.sha256(senha.encode("utf-8")).hexdigest()
    res = executar_sql(
        """
        SELECT id, nome, email
        FROM usuarios
        WHERE (LOWER(email) = LOWER(?) OR LOWER(nome) = LOWER(?))
          AND senha_hash = ?
        LIMIT 1
        """,
        [email_ou_nome.strip(), email_ou_nome.strip(), senha_hash],
        db_path=db_path,
    )
    if res.rows:
        return _row_to_dict(res.rows[0])
    return None


def registrar_usuario_db(nome: str, email: str, senha: str, db_path: str = DB_DEFAULT_PATH) -> int:
    """Cria um novo usuário no banco."""
    senha_hash = hashlib.sha256(senha.encode("utf-8")).hexdigest()
    res = executar_sql(
        "INSERT INTO usuarios (nome, email, senha_hash) VALUES (?, ?, ?)",
        [nome.strip(), email.strip().lower(), senha_hash],
        db_path=db_path,
    )
    return res.last_insert_rowid or 0


# ---------------------------------------------------------------------------
# CONSULTA DE CEP (ViaCEP)
# ---------------------------------------------------------------------------
def buscar_cep(cep: str) -> Dict[str, str]:
    """
    Consulta o endereço a partir do CEP via API ViaCEP.
    Retorna dict com logradouro, bairro, cidade, estado (ou vazio se não encontrar).
    """
    if requests is None:
        return {}
    apenas_digitos = "".join(ch for ch in (cep or "") if ch.isdigit())
    if len(apenas_digitos) != 8:
        return {}
    try:
        r = requests.get(f"https://viacep.com.br/ws/{apenas_digitos}/json/", timeout=6)
        if r.status_code == 200:
            dados = r.json()
            if not dados.get("erro"):
                return {
                    "logradouro": dados.get("logradouro", "") or "",
                    "bairro": dados.get("bairro", "") or "",
                    "cidade": dados.get("localidade", "") or "",
                    "estado": dados.get("uf", "") or "",
                }
    except Exception:
        pass
    return {}


# ---------------------------------------------------------------------------
# PACIENTES (CRUD + REGRAS AUTOMÁTICAS DE PRONTUÁRIO E ANIVERSÁRIO)
# ---------------------------------------------------------------------------
def _gerar_aniversarios_paciente(
    paciente_id: int,
    nome: str,
    data_nascimento_str: Optional[str],
    db_path: str = DB_DEFAULT_PATH,
) -> None:
    """
    Regra do ApiConsultorio (CreatePacienteHandler / UpdatePacienteHandler):
    Gera compromissos de aniversário (tipo_consulta = 4, status_consulta = 0)
    das 09:00 às 18:00 para o paciente caso ainda não existam.
    Para manter o banco rápido e enxuto sem perder o comportamento, geramos de 2024 a 2040.
    """
    if not data_nascimento_str:
        return
    try:
        dt_nasc = datetime.strptime(str(data_nascimento_str)[:10], "%Y-%m-%d").date()
    except ValueError:
        return

    # Verifica se já existem aniversários para este paciente
    res_exist = executar_sql(
        "SELECT COUNT(*) as total FROM agendas WHERE paciente_id = ? AND tipo_consulta = 4",
        [paciente_id],
        db_path=db_path,
    )
    if res_exist.rows and int(res_exist.rows[0]["total"]) > 0:
        # Atualiza o nome e a data nos aniversários existentes caso tenham mudado
        executar_sql(
            "DELETE FROM agendas WHERE paciente_id = ? AND tipo_consulta = 4",
            [paciente_id],
            db_path=db_path,
        )

    for ano in range(2024, 2045):
        try:
            dt_aniv = date(ano, dt_nasc.month, dt_nasc.day)
        except ValueError:
            # 29 de fevereiro em ano não bissexto -> 28 de fevereiro
            dt_aniv = date(ano, 2, 28)

        inicio_str = f"{dt_aniv.strftime('%Y-%m-%d')} 09:00:00"
        fim_str = f"{dt_aniv.strftime('%Y-%m-%d')} 18:00:00"
        executar_sql(
            """
            INSERT INTO agendas (
                paciente_id, paciente_nome, tipo_consulta, status_consulta,
                inicio_sessao, fim_sessao, valor_sessao
            ) VALUES (?, ?, 4, 0, ?, ?, 0.0)
            """,
            [paciente_id, nome, inicio_str, fim_str],
            db_path=db_path,
        )


def _garantir_prontuarios_iniciais(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> None:
    """
    Regra do ApiConsultorio (CreatePacienteHandler):
    Ao criar um paciente, cria automaticamente as 3 páginas de Prontuário:
    'Queixa', 'Entrevista', 'Sessões'.
    """
    res = executar_sql(
        "SELECT pagina FROM prontuarios WHERE paciente_id = ?",
        [paciente_id],
        db_path=db_path,
    )
    paginas_existentes = {str(r["pagina"]).strip().lower() for r in res.rows}
    for pagina in PAGINAS_PRONTUARIO_PADRAO:
        if pagina.lower() not in paginas_existentes:
            executar_sql(
                "INSERT INTO prontuarios (paciente_id, pagina, conteudo) VALUES (?, ?, '')",
                [paciente_id, pagina],
                db_path=db_path,
            )


def criar_paciente(dados: Dict[str, Any], db_path: str = DB_DEFAULT_PATH) -> int:
    """
    Cria um novo paciente e dispara as regras automáticas:
    1. Se TipoPagamento == 3 (Semanal), DiaVencimento = 0.
    2. Cria as 3 páginas padrão de Prontuário ('Queixa', 'Entrevista', 'Sessões').
    3. Cria os eventos de Aniversário na Agenda (TipoConsulta = 4).
    """
    tipo_pag = str(dados.get("tipo_pagamento", "1") or "1")
    dia_venc = int(dados.get("dia_vencimento") or 0)
    if tipo_pag in ("2", "3"):
        dia_venc = 0

    nome = (dados.get("nome") or "").strip()
    data_nasc = dados.get("data_nascimento")
    if isinstance(data_nasc, (date, datetime)):
        data_nasc = data_nasc.strftime("%Y-%m-%d")

    res = executar_sql(
        """
        INSERT INTO pacientes (
            nome, telefone, data_nascimento, sexo, email, cpf, cpf_pagador,
            pais, cep, logradouro, numero_logradouro, complemento, bairro,
            cidade, estado, tipo_pagamento, valor_sessao, dia_vencimento,
            status_pagamento, ativo
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            nome,
            (dados.get("telefone") or "").strip(),
            data_nasc,
            int(dados.get("sexo") or 1),
            (dados.get("email") or "").strip(),
            (dados.get("cpf") or "").strip(),
            (dados.get("cpf_pagador") or "").strip(),
            int(dados.get("pais") or 1),
            (dados.get("cep") or "").strip(),
            (dados.get("logradouro") or "").strip(),
            (dados.get("numero_logradouro") or "").strip(),
            (dados.get("complemento") or "").strip(),
            (dados.get("bairro") or "").strip(),
            (dados.get("cidade") or "").strip(),
            (dados.get("estado") or "").strip(),
            tipo_pag,
            float(dados.get("valor_sessao") or 0.0),
            dia_venc,
            int(dados.get("status_pagamento") or 1),
            int(dados.get("ativo") or 1),
        ],
        db_path=db_path,
    )
    novo_id = int(res.last_insert_rowid or 0)
    if novo_id > 0:
        _garantir_prontuarios_iniciais(novo_id, db_path=db_path)
        if data_nasc:
            _gerar_aniversarios_paciente(novo_id, nome, data_nasc, db_path=db_path)
    return novo_id


def atualizar_paciente(paciente_id: int, dados: Dict[str, Any], db_path: str = DB_DEFAULT_PATH) -> bool:
    """
    Atualiza os dados de um paciente existente e garante páginas de prontuário e aniversários.
    """
    tipo_pag = str(dados.get("tipo_pagamento", "1") or "1")
    dia_venc = int(dados.get("dia_vencimento") or 0)
    if tipo_pag in ("2", "3"):
        dia_venc = 0

    nome = (dados.get("nome") or "").strip()
    data_nasc = dados.get("data_nascimento")
    if isinstance(data_nasc, (date, datetime)):
        data_nasc = data_nasc.strftime("%Y-%m-%d")

    executar_sql(
        """
        UPDATE pacientes SET
            nome = ?,
            telefone = ?,
            data_nascimento = ?,
            sexo = ?,
            email = ?,
            cpf = ?,
            cpf_pagador = ?,
            pais = ?,
            cep = ?,
            logradouro = ?,
            numero_logradouro = ?,
            complemento = ?,
            bairro = ?,
            cidade = ?,
            estado = ?,
            tipo_pagamento = ?,
            valor_sessao = ?,
            dia_vencimento = ?,
            status_pagamento = ?,
            ativo = ?
        WHERE id = ?
        """,
        [
            nome,
            (dados.get("telefone") or "").strip(),
            data_nasc,
            int(dados.get("sexo") or 1),
            (dados.get("email") or "").strip(),
            (dados.get("cpf") or "").strip(),
            (dados.get("cpf_pagador") or "").strip(),
            int(dados.get("pais") or 1),
            (dados.get("cep") or "").strip(),
            (dados.get("logradouro") or "").strip(),
            (dados.get("numero_logradouro") or "").strip(),
            (dados.get("complemento") or "").strip(),
            (dados.get("bairro") or "").strip(),
            (dados.get("cidade") or "").strip(),
            (dados.get("estado") or "").strip(),
            tipo_pag,
            float(dados.get("valor_sessao") or 0.0),
            dia_venc,
            int(dados.get("status_pagamento") or 1),
            int(dados.get("ativo") or 1),
            int(paciente_id),
        ],
        db_path=db_path,
    )

    # Atualiza também o nome/CPF nos agendamentos vinculados ao paciente
    executar_sql(
        """
        UPDATE agendas
        SET paciente_nome = ?, cpf = ?, cpf_pagador = ?
        WHERE paciente_id = ?
        """,
        [
            nome,
            (dados.get("cpf") or "").strip(),
            (dados.get("cpf_pagador") or "").strip(),
            int(paciente_id),
        ],
        db_path=db_path,
    )

    _garantir_prontuarios_iniciais(int(paciente_id), db_path=db_path)
    if data_nasc:
        _gerar_aniversarios_paciente(int(paciente_id), nome, data_nasc, db_path=db_path)

    return True


def excluir_paciente(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> bool:
    """Exclui um paciente, seus prontuários (legado e resumido), sessões, rascunhos e aniversários."""
    pid = int(paciente_id)
    executar_sql("DELETE FROM prontuario_sessao_rascunhos WHERE paciente_id = ?", [pid], db_path=db_path)
    executar_sql("DELETE FROM registros_sessao_versoes WHERE paciente_id = ?", [pid], db_path=db_path)
    executar_sql("DELETE FROM registros_sessao WHERE paciente_id = ?", [pid], db_path=db_path)
    executar_sql("DELETE FROM prontuario_resumo_rascunhos WHERE paciente_id = ?", [pid], db_path=db_path)
    executar_sql("DELETE FROM prontuario_resumos WHERE paciente_id = ?", [pid], db_path=db_path)
    executar_sql("DELETE FROM prontuario_estado WHERE paciente_id = ?", [pid], db_path=db_path)
    executar_sql("DELETE FROM prontuarios WHERE paciente_id = ?", [pid], db_path=db_path)
    executar_sql("DELETE FROM agendas WHERE paciente_id = ? AND tipo_consulta = 4", [pid], db_path=db_path)
    executar_sql("DELETE FROM pacientes WHERE id = ?", [pid], db_path=db_path)
    return True


def listar_pacientes(apenas_ativos: bool = False, busca: str = "", db_path: str = DB_DEFAULT_PATH) -> List[Dict[str, Any]]:
    """Lista todos os pacientes ordenados por nome."""
    sql = "SELECT * FROM pacientes WHERE 1=1"
    params: List[Any] = []
    if apenas_ativos:
        sql += " AND ativo = 1"
    if busca and busca.strip():
        termo = f"%{busca.strip()}%"
        sql += " AND (nome LIKE ? OR email LIKE ? OR cpf LIKE ? OR telefone LIKE ?)"
        params.extend([termo, termo, termo, termo])
    sql += " ORDER BY nome COLLATE NOCASE ASC"
    res = executar_sql(sql, params, db_path=db_path)
    return [_row_to_dict(r) for r in res.rows]


def obter_paciente_por_id(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> Optional[Dict[str, Any]]:
    """Busca um paciente específico pelo ID."""
    res = executar_sql("SELECT * FROM pacientes WHERE id = ?", [int(paciente_id)], db_path=db_path)
    if res.rows:
        return _row_to_dict(res.rows[0])
    return None


# ---------------------------------------------------------------------------
# AGENDA (CRUD + RECORRÊNCIA + REGRA AUTOMÁTICA DE PAGAMENTO AO ATENDER/FALTAR)
# ---------------------------------------------------------------------------
def _normalizar_dt_str(dt_val: Any) -> str:
    if isinstance(dt_val, datetime):
        return dt_val.strftime("%Y-%m-%d %H:%M:%S")
    s = str(dt_val or "").strip().replace("T", " ")
    if len(s) == 16:  # YYYY-MM-DD HH:MM
        s += ":00"
    return s


def _parse_dt(dt_str: Any) -> datetime:
    if isinstance(dt_str, datetime):
        return dt_str
    s = _normalizar_dt_str(dt_str)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return datetime.now()


def criar_agendamento(dados: Dict[str, Any], db_path: str = DB_DEFAULT_PATH) -> List[int]:
    """
    Cria um agendamento (Profissional ou Pessoal) aplicando as regras do CreateAgendaHandler:
    - Se Profissional: copia nome, cpf e cpf_pagador do paciente; status_consulta inicial = 4 (Não atendido).
    - Se TipoConsulta == 3 (Primeiro Atendimento): valor_sessao = 0.0.
    - Se TipoRecorrencia == 5 (Semanal): cria N ocorrências somando +7 dias a cada uma.
    - Se TipoRecorrencia == 6 (Quinzenal): cria N ocorrências somando +14 dias a cada uma.
    """
    paciente_id = dados.get("paciente_id")
    paciente_nome = (dados.get("paciente_nome") or "").strip()
    cpf = (dados.get("cpf") or "").strip()
    cpf_pagador = (dados.get("cpf_pagador") or "").strip()

    if paciente_id:
        pac = obter_paciente_por_id(int(paciente_id), db_path=db_path)
        if pac:
            paciente_nome = pac.get("nome") or paciente_nome
            cpf = pac.get("cpf") or cpf
            cpf_pagador = pac.get("cpf_pagador") or cpf_pagador

    tipo_consulta = dados.get("tipo_consulta")
    if tipo_consulta is not None:
        tipo_consulta = int(tipo_consulta)

    categoria_agendamento = dados.get("categoria_agendamento")
    if categoria_agendamento is not None:
        categoria_agendamento = int(categoria_agendamento)

    observacoes = (dados.get("observacoes") or "").strip()
    status_consulta = int(dados.get("status_consulta") if dados.get("status_consulta") is not None else 4)

    valor_sessao = float(dados.get("valor_sessao") or 0.0)
    if tipo_consulta == 3:
        # Primeiro Atendimento não cobra valor
        valor_sessao = 0.0

    dt_inicio = _parse_dt(dados.get("inicio_sessao"))
    dt_fim = _parse_dt(dados.get("fim_sessao"))
    if dt_fim <= dt_inicio:
        dt_fim = dt_inicio + timedelta(minutes=50)

    tipo_recorrencia = int(dados.get("tipo_recorrencia") or 0)
    numero_recorrencias = int(dados.get("numero_recorrencias") or 1)
    if tipo_recorrencia not in (5, 6) or numero_recorrencias < 1:
        numero_recorrencias = 1

    salto_dias = 7 if tipo_recorrencia == 5 else (14 if tipo_recorrencia == 6 else 0)

    ids_criados: List[int] = []
    for i in range(numero_recorrencias):
        ini_atual = dt_inicio + timedelta(days=i * salto_dias)
        fim_atual = dt_fim + timedelta(days=i * salto_dias)

        res = executar_sql(
            """
            INSERT INTO agendas (
                paciente_id, paciente_nome, cpf, cpf_pagador,
                tipo_consulta, categoria_agendamento, observacoes,
                status_consulta, inicio_sessao, fim_sessao, valor_sessao
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                int(paciente_id) if paciente_id else None,
                paciente_nome,
                cpf,
                cpf_pagador,
                tipo_consulta,
                categoria_agendamento,
                observacoes,
                status_consulta,
                _normalizar_dt_str(ini_atual),
                _normalizar_dt_str(fim_atual),
                valor_sessao,
            ],
            db_path=db_path,
        )
        if res.last_insert_rowid:
            ids_criados.append(int(res.last_insert_rowid))

    return ids_criados


def atualizar_agendamento(agendamento_id: int, dados: Dict[str, Any], db_path: str = DB_DEFAULT_PATH) -> Dict[str, Any]:
    """
    Atualiza um agendamento existente e aplica a Regra Financeira do UpdateAgendaHandler:
    - Quando `status_consulta` passa a ser `1` (Atendido) ou `2` (Faltou)
      E `tipo_consulta != 3` (não é Primeiro Atendimento)
      E existe `paciente_id`:
      1. Cria um registro em `pagamentos` com `status_pagamento = 2` (Aberto),
         `valor = valor_sessao`, `mes = inicio_sessao.month`, `ano = inicio_sessao.year`.
      2. Se o paciente tiver `tipo_pagamento == '3'` (Semanal), atualiza
         `paciente.dia_vencimento = inicio_sessao.day`.
    """
    ag_anterior = obter_agendamento_por_id(agendamento_id, db_path=db_path)
    status_anterior = int(ag_anterior.get("status_consulta") or 4) if ag_anterior else 4

    paciente_id = dados.get("paciente_id", ag_anterior.get("paciente_id") if ag_anterior else None)
    paciente_nome = dados.get("paciente_nome", ag_anterior.get("paciente_nome") if ag_anterior else "")
    cpf = dados.get("cpf", ag_anterior.get("cpf") if ag_anterior else "")
    cpf_pagador = dados.get("cpf_pagador", ag_anterior.get("cpf_pagador") if ag_anterior else "")

    tipo_consulta = dados.get("tipo_consulta", ag_anterior.get("tipo_consulta") if ag_anterior else 1)
    if tipo_consulta is not None:
        tipo_consulta = int(tipo_consulta)

    categoria_agendamento = dados.get(
        "categoria_agendamento",
        ag_anterior.get("categoria_agendamento") if ag_anterior else None,
    )
    if categoria_agendamento is not None:
        categoria_agendamento = int(categoria_agendamento)

    observacoes = dados.get("observacoes", ag_anterior.get("observacoes") if ag_anterior else "")
    status_consulta = int(dados.get("status_consulta", status_anterior))

    valor_sessao = float(dados.get("valor_sessao") if dados.get("valor_sessao") is not None else (ag_anterior.get("valor_sessao") or 0.0))
    if tipo_consulta == 3:
        valor_sessao = 0.0

    dt_inicio = _parse_dt(dados.get("inicio_sessao", ag_anterior.get("inicio_sessao") if ag_anterior else datetime.now()))
    dt_fim = _parse_dt(dados.get("fim_sessao", ag_anterior.get("fim_sessao") if ag_anterior else datetime.now()))

    executar_sql(
        """
        UPDATE agendas SET
            paciente_id = ?,
            paciente_nome = ?,
            cpf = ?,
            cpf_pagador = ?,
            tipo_consulta = ?,
            categoria_agendamento = ?,
            observacoes = ?,
            status_consulta = ?,
            inicio_sessao = ?,
            fim_sessao = ?,
            valor_sessao = ?
        WHERE id = ?
        """,
        [
            int(paciente_id) if paciente_id else None,
            paciente_nome,
            cpf,
            cpf_pagador,
            tipo_consulta,
            categoria_agendamento,
            observacoes,
            status_consulta,
            _normalizar_dt_str(dt_inicio),
            _normalizar_dt_str(dt_fim),
            valor_sessao,
            int(agendamento_id),
        ],
        db_path=db_path,
    )

    pagamento_gerado_id = None
    # Regra do UpdateAgendaHandler: se marcado como Atendido (1) ou Faltou (2) e não é Primeiro Atendimento (3)
    # Evitamos duplicar lançamento se o agendamento já estava com o mesmo status (1 ou 2)
    if (
        paciente_id
        and status_consulta in (1, 2)
        and tipo_consulta not in (3, 4)
        and status_anterior not in (1, 2)
    ):
        pac = obter_paciente_por_id(int(paciente_id), db_path=db_path)
        forma_pag = normalizar_forma_pagamento(pac.get("tipo_pagamento") if pac else "1")
        status_label = "Atendido" if status_consulta == 1 else "Faltou"
        obs_auto = f"Sessão de {dt_inicio.strftime('%d/%m/%Y %H:%M')} ({status_label})"
        pagamento_gerado_id = criar_pagamento(
            {
                "paciente_id": int(paciente_id),
                "status_pagamento": 2,  # Aberto
                "valor": valor_sessao,
                "mes": dt_inicio.month,
                "ano": dt_inicio.year,
                "observacao": obs_auto,
                "forma_pagamento": forma_pag,
            },
            db_path=db_path,
        )

        # Se paciente for Por sessão (TipoPagamento == '2' ou '3'), atualiza DiaVencimento para o dia da sessão
        if pac and str(pac.get("tipo_pagamento")) in ("2", "3"):
            executar_sql(
                "UPDATE pacientes SET dia_vencimento = ? WHERE id = ?",
                [dt_inicio.day, int(paciente_id)],
                db_path=db_path,
            )

    return {"atualizado": True, "pagamento_gerado_id": pagamento_gerado_id}


def obter_agendamento_por_id(agendamento_id: int, db_path: str = DB_DEFAULT_PATH) -> Optional[Dict[str, Any]]:
    res = executar_sql("SELECT * FROM agendas WHERE id = ?", [int(agendamento_id)], db_path=db_path)
    if res.rows:
        return _row_to_dict(res.rows[0])
    return None


def excluir_agendamento(agendamento_id: int, db_path: str = DB_DEFAULT_PATH) -> bool:
    executar_sql("DELETE FROM agendas WHERE id = ?", [int(agendamento_id)], db_path=db_path)
    return True


def excluir_recorrencia_profissional(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> int:
    """
    Regra do DeleteAgendaByRecorrenciaHandler:
    Exclui todos os agendamentos com StatusConsulta == 4 (Não atendido) daquele PacienteId.
    """
    res = executar_sql(
        "DELETE FROM agendas WHERE paciente_id = ? AND status_consulta = 4",
        [int(paciente_id)],
        db_path=db_path,
    )
    return res.rows_affected


def excluir_recorrencia_pessoal(categoria_agendamento: int, db_path: str = DB_DEFAULT_PATH) -> int:
    """
    Regra do DeleteAgendaPessoalByRecorrenciaHandler:
    Exclui todos os agendamentos pessoais daquela CategoriaAgendamento.
    """
    res = executar_sql(
        "DELETE FROM agendas WHERE categoria_agendamento = ? AND paciente_id IS NULL",
        [int(categoria_agendamento)],
        db_path=db_path,
    )
    return res.rows_affected


def listar_agendamentos(
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    paciente_id: Optional[int] = None,
    incluir_aniversarios: bool = True,
    db_path: str = DB_DEFAULT_PATH,
) -> List[Dict[str, Any]]:
    """Lista agendamentos com filtros opcionais de período e paciente."""
    sql = "SELECT * FROM agendas WHERE 1=1"
    params: List[Any] = []

    if not incluir_aniversarios:
        sql += " AND (tipo_consulta IS NULL OR tipo_consulta != 4)"
    if data_inicio:
        sql += " AND substr(inicio_sessao, 1, 10) >= ?"
        params.append(str(data_inicio)[:10])
    if data_fim:
        sql += " AND substr(inicio_sessao, 1, 10) <= ?"
        params.append(str(data_fim)[:10])
    if paciente_id:
        sql += " AND paciente_id = ?"
        params.append(int(paciente_id))

    sql += " ORDER BY inicio_sessao ASC"
    res = executar_sql(sql, params, db_path=db_path)

    lista = []
    for r in res.rows:
        item = _row_to_dict(r)
        # Calcula texto de exibição (TextoAgenda do ConsultorioUI)
        if item.get("paciente_id"):
            item["texto_agenda"] = item.get("paciente_nome") or "Paciente"
        else:
            cat_id = item.get("categoria_agendamento")
            item["texto_agenda"] = CATEGORIA_PESSOAL_MAP.get(cat_id, "Pessoal")
        lista.append(item)
    return lista


# ---------------------------------------------------------------------------
# PAGAMENTOS (CRUD + FILTROS POR PACIENTE/MÊS/ANO + TOTAIS)
# ---------------------------------------------------------------------------
def criar_pagamento(dados: Dict[str, Any], db_path: str = DB_DEFAULT_PATH) -> int:
    forma_pag = str(dados.get("forma_pagamento") or "").strip()
    if forma_pag:
        forma_pag = normalizar_forma_pagamento(forma_pag)
    res = executar_sql(
        """
        INSERT INTO pagamentos (paciente_id, status_pagamento, valor, observacao, mes, ano, forma_pagamento)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            int(dados["paciente_id"]) if dados.get("paciente_id") else None,
            int(dados.get("status_pagamento") or 1),
            float(dados.get("valor") or 0.0),
            (dados.get("observacao") or "").strip(),
            int(dados.get("mes") or datetime.now().month),
            int(dados.get("ano") or datetime.now().year),
            forma_pag,
        ],
        db_path=db_path,
    )
    return int(res.last_insert_rowid or 0)


def atualizar_pagamento(pagamento_id: int, dados: Dict[str, Any], db_path: str = DB_DEFAULT_PATH) -> bool:
    forma_pag = str(dados.get("forma_pagamento") or "").strip()
    if forma_pag:
        forma_pag = normalizar_forma_pagamento(forma_pag)
    executar_sql(
        """
        UPDATE pagamentos SET
            paciente_id = ?,
            status_pagamento = ?,
            valor = ?,
            observacao = ?,
            mes = ?,
            ano = ?,
            forma_pagamento = ?
        WHERE id = ?
        """,
        [
            int(dados["paciente_id"]) if dados.get("paciente_id") else None,
            int(dados.get("status_pagamento") or 1),
            float(dados.get("valor") or 0.0),
            (dados.get("observacao") or "").strip(),
            int(dados.get("mes") or datetime.now().month),
            int(dados.get("ano") or datetime.now().year),
            forma_pag,
            int(pagamento_id),
        ],
        db_path=db_path,
    )
    return True


def excluir_pagamento(pagamento_id: int, db_path: str = DB_DEFAULT_PATH) -> bool:
    executar_sql("DELETE FROM pagamentos WHERE id = ?", [int(pagamento_id)], db_path=db_path)
    return True


def listar_pagamentos(
    paciente_id: Optional[int] = None,
    mes: Optional[int] = None,
    ano: Optional[int] = None,
    status_pagamento: Optional[int] = None,
    forma_pagamento: Optional[str] = None,
    db_path: str = DB_DEFAULT_PATH,
) -> List[Dict[str, Any]]:
    """
    Lista pagamentos com JOIN em pacientes (como em GetAllPagamentoHandler e
    GetAllPagamentoByPacienteMesAnoHandler).
    """
    sql = """
    SELECT
        pg.id,
        pg.paciente_id,
        pg.status_pagamento,
        pg.valor,
        pg.observacao,
        pg.mes,
        pg.ano,
        COALESCE(NULLIF(pg.forma_pagamento, ''), p.tipo_pagamento, '1') AS forma_pagamento,
        pg.criado_em,
        p.nome AS paciente_nome,
        p.tipo_pagamento AS paciente_tipo_pagamento,
        p.dia_vencimento AS paciente_dia_vencimento,
        p.cpf AS paciente_cpf,
        p.cpf_pagador AS paciente_cpf_pagador
    FROM pagamentos pg
    INNER JOIN pacientes p ON p.id = pg.paciente_id
    WHERE 1=1
    """
    params: List[Any] = []

    if paciente_id is not None and int(paciente_id) > 0:
        sql += " AND pg.paciente_id = ?"
        params.append(int(paciente_id))

    if ano is not None and int(ano) > 0:
        sql += " AND pg.ano = ?"
        params.append(int(ano))

    if mes is not None and int(mes) > 0:
        sql += " AND pg.mes = ?"
        params.append(int(mes))

    if status_pagamento is not None and int(status_pagamento) in (1, 2):
        sql += " AND pg.status_pagamento = ?"
        params.append(int(status_pagamento))

    if forma_pagamento is not None and str(forma_pagamento).strip() in ("1", "2", "3"):
        fp_norm = normalizar_forma_pagamento(forma_pagamento)
        if fp_norm == "1":
            sql += " AND COALESCE(NULLIF(pg.forma_pagamento, ''), p.tipo_pagamento, '1') = '1'"
        else:
            sql += " AND COALESCE(NULLIF(pg.forma_pagamento, ''), p.tipo_pagamento, '1') IN ('2', '3')"

    sql += " ORDER BY pg.ano DESC, pg.mes DESC, p.nome COLLATE NOCASE ASC, pg.id DESC"
    res = executar_sql(sql, params, db_path=db_path)
    return [_row_to_dict(r) for r in res.rows]


# ---------------------------------------------------------------------------
# PRONTUÁRIOS (LISTAGEM POR PACIENTE, EDIÇÃO DE PÁGINAS E CRIAÇÃO DE NOVAS ABAS)
# ---------------------------------------------------------------------------
def listar_prontuarios_paciente(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> List[Dict[str, Any]]:
    """
    Garante que o paciente possua as 3 páginas padrão ('Entrevista', 'Queixa', 'Sessões')
    e retorna todas as páginas de prontuário daquele paciente ordenadas por nome.
    """
    _garantir_prontuarios_iniciais(int(paciente_id), db_path=db_path)
    sql = """
    SELECT
        pr.id,
        pr.paciente_id,
        pr.pagina,
        pr.conteudo,
        pr.atualizado_em,
        p.nome AS paciente_nome
    FROM prontuarios pr
    INNER JOIN pacientes p ON p.id = pr.paciente_id
    WHERE pr.paciente_id = ?
    ORDER BY pr.pagina COLLATE NOCASE ASC
    """
    res = executar_sql(sql, [int(paciente_id)], db_path=db_path)
    return [_row_to_dict(r) for r in res.rows]


def atualizar_prontuario(prontuario_id: int, pagina: str, conteudo: str, db_path: str = DB_DEFAULT_PATH) -> bool:
    res_orig = executar_sql(
        "SELECT paciente_id FROM prontuarios WHERE id = ? LIMIT 1",
        [int(prontuario_id)],
        db_path=db_path,
    )
    if res_orig.rows:
        pac_id = int(res_orig.rows[0]["paciente_id"])
        if legado_esta_bloqueado(pac_id, db_path=db_path):
            raise ProntuarioLegadoBloqueadoError(
                "O prontuário legado deste paciente está travado em somente leitura. Destrave para editar."
            )
    executar_sql(
        """
        UPDATE prontuarios
        SET pagina = ?, conteudo = ?, atualizado_em = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        [pagina.strip(), conteudo or "", int(prontuario_id)],
        db_path=db_path,
    )
    return True


def criar_pagina_prontuario(paciente_id: int, pagina: str, conteudo: str = "", db_path: str = DB_DEFAULT_PATH) -> int:
    if legado_esta_bloqueado(int(paciente_id), db_path=db_path):
        raise ProntuarioLegadoBloqueadoError(
            "O prontuário legado deste paciente está travado em somente leitura. Destrave para criar novas seções."
        )
    res = executar_sql(
        "INSERT INTO prontuarios (paciente_id, pagina, conteudo) VALUES (?, ?, ?)",
        [int(paciente_id), pagina.strip(), conteudo or ""],
        db_path=db_path,
    )
    return int(res.last_insert_rowid or 0)


# ---------------------------------------------------------------------------
# PRONTUÁRIO RESUMIDO — FASE 1 (RESUMÃO, RASCUNHO, SESSÕES, FALTAS, PENDÊNCIAS E LEGADO)
# ---------------------------------------------------------------------------
def _agora_str(dt_val: Optional[Any] = None) -> str:
    if dt_val is None:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(dt_val, datetime):
        return dt_val.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(dt_val, date):
        return f"{dt_val.strftime('%Y-%m-%d')} 00:00:00"
    return _normalizar_dt_str(dt_val)


def _limpar_texto_clinico(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def contar_campos_resumao(dados: Dict[str, Any]) -> int:
    """Conta quantos dos 8 campos estruturados do resumão estão preenchidos (não inclui o campo livre)."""
    return sum(1 for ch in RESUMAO_CHAVES_ESTRUTURADAS if _limpar_texto_clinico(dados.get(ch)))


def obter_estado_prontuario(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> Dict[str, Any]:
    """Retorna o estado de migração e trava em somente leitura do prontuário legado do paciente."""
    pid = int(paciente_id)
    res = executar_sql(
        "SELECT * FROM prontuario_estado WHERE paciente_id = ? LIMIT 1",
        [pid],
        db_path=db_path,
    )
    if res.rows:
        return _row_to_dict(res.rows[0])
    return {
        "paciente_id": pid,
        "migrado": 0,
        "migrado_em": None,
        "legado_somente_leitura": 0,
        "legado_alterado_em": None,
    }


def legado_esta_bloqueado(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> bool:
    """Indica se o prontuário legado do paciente está travado em somente leitura."""
    estado = obter_estado_prontuario(paciente_id, db_path=db_path)
    return bool(int(estado.get("legado_somente_leitura") or 0))


def marcar_paciente_migrado(
    paciente_id: int,
    agora: Optional[Any] = None,
    db_path: str = DB_DEFAULT_PATH,
) -> Dict[str, Any]:
    """
    Marca explicitamente o paciente como migrado para o prontuário resumido e trava o legado
    em somente leitura. Exige ao menos 1 versão do resumão já salva.
    """
    pid = int(paciente_id)
    resumao = obter_resumao_atual(pid, db_path=db_path)
    if not resumao:
        raise ValueError("Salve pelo menos uma versão do Resumão antes de marcar o paciente como migrado.")

    ts = _agora_str(agora)
    executar_sql(
        """
        INSERT INTO prontuario_estado (
            paciente_id, migrado, migrado_em, legado_somente_leitura, legado_alterado_em
        ) VALUES (?, 1, ?, 1, ?)
        ON CONFLICT(paciente_id) DO UPDATE SET
            migrado = 1,
            migrado_em = COALESCE(prontuario_estado.migrado_em, excluded.migrado_em),
            legado_somente_leitura = 1,
            legado_alterado_em = excluded.legado_alterado_em
        """,
        [pid, ts, ts],
        db_path=db_path,
    )
    return obter_estado_prontuario(pid, db_path=db_path)


def definir_trava_legado(
    paciente_id: int,
    somente_leitura: bool,
    agora: Optional[Any] = None,
    db_path: str = DB_DEFAULT_PATH,
) -> Dict[str, Any]:
    """Permite destravar ou travar novamente o prontuário legado de um paciente."""
    pid = int(paciente_id)
    ts = _agora_str(agora)
    flag = 1 if somente_leitura else 0
    executar_sql(
        """
        INSERT INTO prontuario_estado (
            paciente_id, migrado, migrado_em, legado_somente_leitura, legado_alterado_em
        ) VALUES (?, 0, NULL, ?, ?)
        ON CONFLICT(paciente_id) DO UPDATE SET
            legado_somente_leitura = excluded.legado_somente_leitura,
            legado_alterado_em = excluded.legado_alterado_em
        """,
        [pid, flag, ts],
        db_path=db_path,
    )
    return obter_estado_prontuario(pid, db_path=db_path)


def obter_resumao_atual(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> Optional[Dict[str, Any]]:
    """Retorna a versão mais recente salva do Resumão do paciente."""
    res = executar_sql(
        """
        SELECT * FROM prontuario_resumos
        WHERE paciente_id = ?
        ORDER BY versao DESC, id DESC
        LIMIT 1
        """,
        [int(paciente_id)],
        db_path=db_path,
    )
    if res.rows:
        return _row_to_dict(res.rows[0])
    return None


def listar_versoes_resumao(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> List[Dict[str, Any]]:
    """Lista todas as versões do Resumão do paciente em ordem decrescente."""
    res = executar_sql(
        """
        SELECT * FROM prontuario_resumos
        WHERE paciente_id = ?
        ORDER BY versao DESC, id DESC
        """,
        [int(paciente_id)],
        db_path=db_path,
    )
    return [_row_to_dict(r) for r in res.rows]


def salvar_resumao(
    paciente_id: int,
    dados: Dict[str, Any],
    criado_em: Optional[Any] = None,
    db_path: str = DB_DEFAULT_PATH,
) -> Dict[str, Any]:
    """
    Salva uma nova versão do Resumão (8 campos estruturados + campo livre opcional).
    - Nenhum campo específico é obrigatório (salvar parcial sempre).
    - Só cria nova versão se houver alteração em pelo menos um dos 9 campos.
    - Limpa o rascunho automático após salvar.
    """
    pid = int(paciente_id)
    valores = {ch: _limpar_texto_clinico(dados.get(ch)) for ch in RESUMAO_TODAS_CHAVES}
    atual = obter_resumao_atual(pid, db_path=db_path)

    if atual is None:
        if not any(valores.values()):
            return {"salvo": False, "motivo": "vazio", "versao": 0, "id": None}
        nova_versao = 1
    else:
        houve_mudanca = any(valores[ch] != _limpar_texto_clinico(atual.get(ch)) for ch in RESUMAO_TODAS_CHAVES)
        if not houve_mudanca:
            descartar_rascunho_resumao(pid, db_path=db_path)
            return {
                "salvo": False,
                "motivo": "sem_alteracoes",
                "versao": int(atual["versao"]),
                "id": int(atual["id"]),
            }
        nova_versao = int(atual["versao"]) + 1

    campos_preenchidos = contar_campos_resumao(valores)
    ts = _agora_str(criado_em)
    res = executar_sql(
        """
        INSERT INTO prontuario_resumos (
            paciente_id, versao,
            quem_e_desde_quando, demanda_inicial, o_que_mudou, tema_que_retorna,
            relacao_e_enquadre, fatos_importantes, onde_paramos, o_que_pensar_depois,
            o_que_nao_coube, campos_preenchidos, criado_em
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            pid,
            nova_versao,
            valores["quem_e_desde_quando"],
            valores["demanda_inicial"],
            valores["o_que_mudou"],
            valores["tema_que_retorna"],
            valores["relacao_e_enquadre"],
            valores["fatos_importantes"],
            valores["onde_paramos"],
            valores["o_que_pensar_depois"],
            valores["o_que_nao_coube"],
            campos_preenchidos,
            ts,
        ],
        db_path=db_path,
    )
    descartar_rascunho_resumao(pid, db_path=db_path)
    return {
        "salvo": True,
        "motivo": "criado",
        "versao": nova_versao,
        "id": int(res.last_insert_rowid or 0),
        "campos_preenchidos": campos_preenchidos,
        "criado_em": ts,
    }


def obter_rascunho_resumao(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> Optional[Dict[str, Any]]:
    """Retorna o rascunho automático salvo para o Resumão do paciente, se existir."""
    res = executar_sql(
        "SELECT * FROM prontuario_resumo_rascunhos WHERE paciente_id = ? LIMIT 1",
        [int(paciente_id)],
        db_path=db_path,
    )
    if res.rows:
        return _row_to_dict(res.rows[0])
    return None


def salvar_rascunho_resumao(
    paciente_id: int,
    dados: Dict[str, Any],
    atualizado_em: Optional[Any] = None,
    db_path: str = DB_DEFAULT_PATH,
) -> bool:
    """Salva rascunho automático do Resumão sem gerar nova versão no histórico."""
    pid = int(paciente_id)
    valores = {ch: _limpar_texto_clinico(dados.get(ch)) for ch in RESUMAO_TODAS_CHAVES}
    ts = _agora_str(atualizado_em)
    executar_sql(
        """
        INSERT INTO prontuario_resumo_rascunhos (
            paciente_id,
            quem_e_desde_quando, demanda_inicial, o_que_mudou, tema_que_retorna,
            relacao_e_enquadre, fatos_importantes, onde_paramos, o_que_pensar_depois,
            o_que_nao_coube, atualizado_em
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(paciente_id) DO UPDATE SET
            quem_e_desde_quando = excluded.quem_e_desde_quando,
            demanda_inicial = excluded.demanda_inicial,
            o_que_mudou = excluded.o_que_mudou,
            tema_que_retorna = excluded.tema_que_retorna,
            relacao_e_enquadre = excluded.relacao_e_enquadre,
            fatos_importantes = excluded.fatos_importantes,
            onde_paramos = excluded.onde_paramos,
            o_que_pensar_depois = excluded.o_que_pensar_depois,
            o_que_nao_coube = excluded.o_que_nao_coube,
            atualizado_em = excluded.atualizado_em
        """,
        [
            pid,
            valores["quem_e_desde_quando"],
            valores["demanda_inicial"],
            valores["o_que_mudou"],
            valores["tema_que_retorna"],
            valores["relacao_e_enquadre"],
            valores["fatos_importantes"],
            valores["onde_paramos"],
            valores["o_que_pensar_depois"],
            valores["o_que_nao_coube"],
            ts,
        ],
        db_path=db_path,
    )
    return True


def descartar_rascunho_resumao(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> bool:
    """Remove o rascunho automático do Resumão do paciente."""
    executar_sql(
        "DELETE FROM prontuario_resumo_rascunhos WHERE paciente_id = ?",
        [int(paciente_id)],
        db_path=db_path,
    )
    return True


def rascunho_difere_do_resumao(
    rascunho: Optional[Dict[str, Any]],
    resumao_atual: Optional[Dict[str, Any]],
) -> bool:
    """Indica se um rascunho tem conteúdo diferente da última versão salva (ou texto não vazio se ainda não há versão)."""
    if not rascunho:
        return False
    base = resumao_atual or {}
    return any(
        _limpar_texto_clinico(rascunho.get(ch)) != _limpar_texto_clinico(base.get(ch))
        for ch in RESUMAO_TODAS_CHAVES
    )


def obter_registro_sessao_por_id(registro_id: int, db_path: str = DB_DEFAULT_PATH) -> Optional[Dict[str, Any]]:
    res = executar_sql(
        "SELECT * FROM registros_sessao WHERE id = ? LIMIT 1",
        [int(registro_id)],
        db_path=db_path,
    )
    if res.rows:
        return _row_to_dict(res.rows[0])
    return None


def obter_registro_sessao_por_agendamento(agendamento_id: int, db_path: str = DB_DEFAULT_PATH) -> Optional[Dict[str, Any]]:
    res = executar_sql(
        "SELECT * FROM registros_sessao WHERE agendamento_id = ? ORDER BY id DESC LIMIT 1",
        [int(agendamento_id)],
        db_path=db_path,
    )
    if res.rows:
        return _row_to_dict(res.rows[0])
    return None


def listar_registros_sessao(
    paciente_id: int,
    apenas_supervisao: bool = False,
    tipo_registro: Optional[str] = None,
    db_path: str = DB_DEFAULT_PATH,
) -> List[Dict[str, Any]]:
    """Lista registros curtos de sessão e anotações de falta/cancelamento do paciente."""
    sql = """
    SELECT rs.*, a.status_consulta AS agendamento_status, a.tipo_consulta AS agendamento_tipo
    FROM registros_sessao rs
    LEFT JOIN agendas a ON a.id = rs.agendamento_id
    WHERE rs.paciente_id = ?
    """
    params: List[Any] = [int(paciente_id)]
    if apenas_supervisao:
        sql += " AND rs.levar_supervisao_terapia = 1"
    if tipo_registro in (TIPO_REGISTRO_SESSAO, TIPO_REGISTRO_FALTA):
        sql += " AND rs.tipo_registro = ?"
        params.append(tipo_registro)
    sql += " ORDER BY rs.data_sessao DESC, rs.id DESC"
    res = executar_sql(sql, params, db_path=db_path)
    return [_row_to_dict(r) for r in res.rows]


def listar_versoes_registro_sessao(registro_sessao_id: int, db_path: str = DB_DEFAULT_PATH) -> List[Dict[str, Any]]:
    """Lista o histórico de versões de um registro de sessão/falta em ordem decrescente."""
    res = executar_sql(
        """
        SELECT * FROM registros_sessao_versoes
        WHERE registro_sessao_id = ?
        ORDER BY versao DESC, id DESC
        """,
        [int(registro_sessao_id)],
        db_path=db_path,
    )
    return [_row_to_dict(r) for r in res.rows]


def obter_ultimo_fio_sessao(paciente_id: int, db_path: str = DB_DEFAULT_PATH) -> Optional[Dict[str, Any]]:
    """
    Retorna a sessão mais recente do paciente que possui texto em `fio_proxima_sessao`
    para ser usada sob demanda pelo botão 'Usar como base' no campo 'Onde paramos'.
    """
    res = executar_sql(
        """
        SELECT id, data_sessao, fio_proxima_sessao, o_que_apareceu_hoje, fala_ou_cena
        FROM registros_sessao
        WHERE paciente_id = ?
          AND tipo_registro = ?
          AND TRIM(COALESCE(fio_proxima_sessao, '')) != ''
        ORDER BY data_sessao DESC, id DESC
        LIMIT 1
        """,
        [int(paciente_id), TIPO_REGISTRO_SESSAO],
        db_path=db_path,
    )
    if res.rows:
        return _row_to_dict(res.rows[0])
    return None


def salvar_registro_sessao(
    paciente_id: int,
    dados: Dict[str, Any],
    registro_id: Optional[int] = None,
    criado_em: Optional[Any] = None,
    chave_rascunho: Optional[str] = None,
    db_path: str = DB_DEFAULT_PATH,
) -> Dict[str, Any]:
    """
    Cria ou atualiza um registro curto de sessão (`tipo_registro='sessao'`) ou uma anotação rápida
    de falta/cancelamento (`tipo_registro='falta_cancelamento'`).
    - Salvar parcial sempre permitido (nenhum campo clínico específico é obrigatório).
    - Evita duplicidade por `agendamento_id`: se já existir registro para o agendamento, atualiza-o.
    - Mantém histórico de versões em `registros_sessao_versoes` (incluindo `anotacao_livre`).
    """
    pid = int(paciente_id)
    ag_id_raw = dados.get("agendamento_id")
    ag_id = int(ag_id_raw) if ag_id_raw else None

    existente = None
    if registro_id:
        existente = obter_registro_sessao_por_id(int(registro_id), db_path=db_path)
    elif ag_id:
        existente = obter_registro_sessao_por_agendamento(ag_id, db_path=db_path)

    tipo_reg = str(dados.get("tipo_registro") or (existente.get("tipo_registro") if existente else TIPO_REGISTRO_SESSAO)).strip()
    if tipo_reg not in (TIPO_REGISTRO_SESSAO, TIPO_REGISTRO_FALTA):
        tipo_reg = TIPO_REGISTRO_SESSAO

    data_sessao = _agora_str(
        dados.get("data_sessao")
        or (existente.get("data_sessao") if existente else None)
    )

    o_que_apareceu_hoje = _limpar_texto_clinico(dados.get("o_que_apareceu_hoje"))
    fala_ou_cena = _limpar_texto_clinico(dados.get("fala_ou_cena"))
    como_eu_me_senti = _limpar_texto_clinico(dados.get("como_eu_me_senti"))
    fio_proxima_sessao = _limpar_texto_clinico(dados.get("fio_proxima_sessao"))
    anotacao_livre = _limpar_texto_clinico(dados.get("anotacao_livre"))
    motivo_enquadre = _limpar_texto_clinico(dados.get("motivo_enquadre"))
    levar_sup = 1 if dados.get("levar_supervisao_terapia") else 0

    if tipo_reg == TIPO_REGISTRO_FALTA:
        tem_conteudo = bool(motivo_enquadre or levar_sup)
    else:
        tem_conteudo = bool(
            o_que_apareceu_hoje
            or fala_ou_cena
            or como_eu_me_senti
            or fio_proxima_sessao
            or anotacao_livre
            or levar_sup
        )

    if existente is None and not tem_conteudo:
        return {"salvo": False, "motivo": "vazio", "id": None, "versao": 0}

    ts = _agora_str(criado_em)

    if existente is None:
        res = executar_sql(
            """
            INSERT INTO registros_sessao (
                paciente_id, agendamento_id, tipo_registro, data_sessao,
                o_que_apareceu_hoje, fala_ou_cena, como_eu_me_senti,
                fio_proxima_sessao, anotacao_livre, motivo_enquadre,
                levar_supervisao_terapia, versao, criado_em, atualizado_em
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            [
                pid,
                ag_id,
                tipo_reg,
                data_sessao,
                o_que_apareceu_hoje,
                fala_ou_cena,
                como_eu_me_senti,
                fio_proxima_sessao,
                anotacao_livre,
                motivo_enquadre,
                levar_sup,
                ts,
                ts,
            ],
            db_path=db_path,
        )
        novo_id = int(res.last_insert_rowid or 0)
        executar_sql(
            """
            INSERT INTO registros_sessao_versoes (
                registro_sessao_id, paciente_id, versao, tipo_registro, data_sessao,
                o_que_apareceu_hoje, fala_ou_cena, como_eu_me_senti,
                fio_proxima_sessao, anotacao_livre, motivo_enquadre,
                levar_supervisao_terapia, criado_em
            ) VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                novo_id,
                pid,
                tipo_reg,
                data_sessao,
                o_que_apareceu_hoje,
                fala_ou_cena,
                como_eu_me_senti,
                fio_proxima_sessao,
                anotacao_livre,
                motivo_enquadre,
                levar_sup,
                ts,
            ],
            db_path=db_path,
        )
        if chave_rascunho:
            descartar_rascunho_sessao(chave_rascunho, db_path=db_path)
        return {
            "salvo": True,
            "motivo": "criado",
            "id": novo_id,
            "versao": 1,
            "reaproveitou_agendamento": False,
        }

    # Atualização de registro existente (ou reaproveitado via agendamento_id)
    reg_id_atual = int(existente["id"])
    versao_atual = int(existente.get("versao") or 1)
    campos_iguais = (
        str(existente.get("tipo_registro") or "") == tipo_reg
        and str(existente.get("data_sessao") or "") == data_sessao
        and _limpar_texto_clinico(existente.get("o_que_apareceu_hoje")) == o_que_apareceu_hoje
        and _limpar_texto_clinico(existente.get("fala_ou_cena")) == fala_ou_cena
        and _limpar_texto_clinico(existente.get("como_eu_me_senti")) == como_eu_me_senti
        and _limpar_texto_clinico(existente.get("fio_proxima_sessao")) == fio_proxima_sessao
        and _limpar_texto_clinico(existente.get("anotacao_livre")) == anotacao_livre
        and _limpar_texto_clinico(existente.get("motivo_enquadre")) == motivo_enquadre
        and int(existente.get("levar_supervisao_terapia") or 0) == levar_sup
    )
    if campos_iguais:
        if chave_rascunho:
            descartar_rascunho_sessao(chave_rascunho, db_path=db_path)
        return {
            "salvo": False,
            "motivo": "sem_alteracoes",
            "id": reg_id_atual,
            "versao": versao_atual,
            "reaproveitou_agendamento": bool(registro_id is None and ag_id),
        }

    nova_versao = versao_atual + 1
    executar_sql(
        """
        UPDATE registros_sessao SET
            agendamento_id = ?,
            tipo_registro = ?,
            data_sessao = ?,
            o_que_apareceu_hoje = ?,
            fala_ou_cena = ?,
            como_eu_me_senti = ?,
            fio_proxima_sessao = ?,
            anotacao_livre = ?,
            motivo_enquadre = ?,
            levar_supervisao_terapia = ?,
            versao = ?,
            atualizado_em = ?
        WHERE id = ?
        """,
        [
            ag_id if ag_id is not None else existente.get("agendamento_id"),
            tipo_reg,
            data_sessao,
            o_que_apareceu_hoje,
            fala_ou_cena,
            como_eu_me_senti,
            fio_proxima_sessao,
            anotacao_livre,
            motivo_enquadre,
            levar_sup,
            nova_versao,
            ts,
            reg_id_atual,
        ],
        db_path=db_path,
    )
    executar_sql(
        """
        INSERT INTO registros_sessao_versoes (
            registro_sessao_id, paciente_id, versao, tipo_registro, data_sessao,
            o_que_apareceu_hoje, fala_ou_cena, como_eu_me_senti,
            fio_proxima_sessao, anotacao_livre, motivo_enquadre,
            levar_supervisao_terapia, criado_em
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            reg_id_atual,
            pid,
            nova_versao,
            tipo_reg,
            data_sessao,
            o_que_apareceu_hoje,
            fala_ou_cena,
            como_eu_me_senti,
            fio_proxima_sessao,
            anotacao_livre,
            motivo_enquadre,
            levar_sup,
            ts,
        ],
        db_path=db_path,
    )
    if chave_rascunho:
        descartar_rascunho_sessao(chave_rascunho, db_path=db_path)
    return {
        "salvo": True,
        "motivo": "atualizado",
        "id": reg_id_atual,
        "versao": nova_versao,
        "reaproveitou_agendamento": bool(registro_id is None and ag_id),
    }


def excluir_registro_sessao(registro_id: int, db_path: str = DB_DEFAULT_PATH) -> bool:
    """Exclui um registro de sessão/falta e seu histórico de versões."""
    rid = int(registro_id)
    executar_sql("DELETE FROM prontuario_sessao_rascunhos WHERE registro_id = ?", [rid], db_path=db_path)
    executar_sql("DELETE FROM registros_sessao_versoes WHERE registro_sessao_id = ?", [rid], db_path=db_path)
    executar_sql("DELETE FROM registros_sessao WHERE id = ?", [rid], db_path=db_path)
    return True


def obter_rascunho_sessao(chave: str, db_path: str = DB_DEFAULT_PATH) -> Optional[Dict[str, Any]]:
    res = executar_sql(
        "SELECT * FROM prontuario_sessao_rascunhos WHERE chave = ? LIMIT 1",
        [str(chave)],
        db_path=db_path,
    )
    if res.rows:
        return _row_to_dict(res.rows[0])
    return None


def salvar_rascunho_sessao(
    chave: str,
    paciente_id: int,
    dados: Dict[str, Any],
    atualizado_em: Optional[Any] = None,
    db_path: str = DB_DEFAULT_PATH,
) -> bool:
    """Salva rascunho automático do registro de sessão/falta sem criar versão."""
    ts = _agora_str(atualizado_em)
    ag_id = int(dados["agendamento_id"]) if dados.get("agendamento_id") else None
    reg_id = int(dados["registro_id"]) if dados.get("registro_id") else None
    tipo_reg = str(dados.get("tipo_registro") or TIPO_REGISTRO_SESSAO)
    executar_sql(
        """
        INSERT INTO prontuario_sessao_rascunhos (
            chave, paciente_id, agendamento_id, registro_id, tipo_registro, data_sessao,
            o_que_apareceu_hoje, fala_ou_cena, como_eu_me_senti,
            fio_proxima_sessao, anotacao_livre, motivo_enquadre,
            levar_supervisao_terapia, atualizado_em
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(chave) DO UPDATE SET
            agendamento_id = excluded.agendamento_id,
            registro_id = excluded.registro_id,
            tipo_registro = excluded.tipo_registro,
            data_sessao = excluded.data_sessao,
            o_que_apareceu_hoje = excluded.o_que_apareceu_hoje,
            fala_ou_cena = excluded.fala_ou_cena,
            como_eu_me_senti = excluded.como_eu_me_senti,
            fio_proxima_sessao = excluded.fio_proxima_sessao,
            anotacao_livre = excluded.anotacao_livre,
            motivo_enquadre = excluded.motivo_enquadre,
            levar_supervisao_terapia = excluded.levar_supervisao_terapia,
            atualizado_em = excluded.atualizado_em
        """,
        [
            str(chave),
            int(paciente_id),
            ag_id,
            reg_id,
            tipo_reg,
            str(dados.get("data_sessao") or ""),
            _limpar_texto_clinico(dados.get("o_que_apareceu_hoje")),
            _limpar_texto_clinico(dados.get("fala_ou_cena")),
            _limpar_texto_clinico(dados.get("como_eu_me_senti")),
            _limpar_texto_clinico(dados.get("fio_proxima_sessao")),
            _limpar_texto_clinico(dados.get("anotacao_livre")),
            _limpar_texto_clinico(dados.get("motivo_enquadre")),
            1 if dados.get("levar_supervisao_terapia") else 0,
            ts,
        ],
        db_path=db_path,
    )
    return True


def descartar_rascunho_sessao(chave: str, db_path: str = DB_DEFAULT_PATH) -> bool:
    executar_sql("DELETE FROM prontuario_sessao_rascunhos WHERE chave = ?", [str(chave)], db_path=db_path)
    return True


def obter_status_resumao_paciente(
    paciente_id: int,
    data_referencia: Optional[Any] = None,
    db_path: str = DB_DEFAULT_PATH,
) -> Dict[str, Any]:
    """
    Avalia o estado de atualização do Resumão do paciente com prazo de 90 dias.
    Selo discreto 'atualizar quando der' quando não há resumão ou > 90 dias sem atualizar.
    """
    ref_dt = _parse_dt(data_referencia) if data_referencia is not None else datetime.now()
    ref_date = ref_dt.date() if isinstance(ref_dt, datetime) else ref_dt

    atual = obter_resumao_atual(paciente_id, db_path=db_path)
    if not atual:
        return {
            "tem_resumao": False,
            "versao_atual": 0,
            "campos_preenchidos": 0,
            "ultima_atualizacao": None,
            "dias_sem_atualizar": None,
            "pendente_atualizacao": True,
            "motivo_pendencia": "sem_resumao",
            "selo": SELO_PENDENCIA_RESUMAO,
        }

    dt_ult = _parse_dt(atual.get("criado_em"))
    dias = (ref_date - dt_ult.date()).days
    pendente = dias > PRAZO_ATUALIZACAO_RESUMAO_DIAS
    return {
        "tem_resumao": True,
        "versao_atual": int(atual.get("versao") or 1),
        "campos_preenchidos": int(atual.get("campos_preenchidos") or 0),
        "ultima_atualizacao": atual.get("criado_em"),
        "dias_sem_atualizar": dias,
        "pendente_atualizacao": pendente,
        "motivo_pendencia": "desatualizado" if pendente else None,
        "selo": SELO_PENDENCIA_RESUMAO if pendente else "",
    }


def listar_pendencias_prontuario(
    data_referencia: Optional[Any] = None,
    limite_dias_agenda: Optional[int] = None,
    paciente_id: Optional[int] = None,
    db_path: str = DB_DEFAULT_PATH,
) -> Dict[str, Any]:
    """
    Monta a fila discreta de pendências clínicas sem expor nenhum conteúdo clínico:
    1. Pacientes ativos sem resumão ou com resumão há > 90 dias ('atualizar quando der').
    2. Sessões atendidas (status_consulta = 1) sem registro curto vinculado.
    3. Faltas (2) e desmarcados (3) sem anotação rápida de motivo/enquadre.
    """
    ref_dt = _parse_dt(data_referencia) if data_referencia is not None else datetime.now()
    ref_date = ref_dt.date() if isinstance(ref_dt, datetime) else ref_dt

    # 1. Resumões pendentes (pacientes ativos)
    sql_pac = "SELECT id, nome FROM pacientes WHERE ativo = 1"
    params_pac: List[Any] = []
    if paciente_id:
        sql_pac += " AND id = ?"
        params_pac.append(int(paciente_id))
    sql_pac += " ORDER BY nome COLLATE NOCASE ASC"
    res_pacs = executar_sql(sql_pac, params_pac, db_path=db_path)

    res_ultimos = executar_sql(
        """
        SELECT paciente_id, MAX(criado_em) AS ultima_atualizacao
        FROM prontuario_resumos
        GROUP BY paciente_id
        """,
        db_path=db_path,
    )
    mapa_ult_resumo = {int(r["paciente_id"]): r["ultima_atualizacao"] for r in res_ultimos.rows}

    resumoes_pendentes: List[Dict[str, Any]] = []
    for r in res_pacs.rows:
        pid = int(r["id"])
        ult = mapa_ult_resumo.get(pid)
        if not ult:
            resumoes_pendentes.append(
                {
                    "paciente_id": pid,
                    "paciente_nome": r["nome"],
                    "motivo": "sem_resumao",
                    "ultima_atualizacao": None,
                    "dias_sem_atualizar": None,
                    "selo": SELO_PENDENCIA_RESUMAO,
                }
            )
        else:
            dias = (ref_date - _parse_dt(ult).date()).days
            if dias > PRAZO_ATUALIZACAO_RESUMAO_DIAS:
                resumoes_pendentes.append(
                    {
                        "paciente_id": pid,
                        "paciente_nome": r["nome"],
                        "motivo": "desatualizado",
                        "ultima_atualizacao": ult,
                        "dias_sem_atualizar": dias,
                        "selo": SELO_PENDENCIA_RESUMAO,
                    }
                )

    # Filtro opcional de janela de agenda
    filtro_data_sql = ""
    params_ag_base: List[Any] = []
    if limite_dias_agenda is not None and int(limite_dias_agenda) > 0:
        dt_corte = (ref_date - timedelta(days=int(limite_dias_agenda))).strftime("%Y-%m-%d")
        filtro_data_sql = " AND substr(a.inicio_sessao, 1, 10) >= ?"
        params_ag_base.append(dt_corte)

    filtro_pac_ag_sql = ""
    if paciente_id:
        filtro_pac_ag_sql = " AND a.paciente_id = ?"
        params_ag_base.append(int(paciente_id))

    # 2. Sessões atendidas sem registro
    res_sem_reg = executar_sql(
        f"""
        SELECT a.id AS agendamento_id, a.paciente_id, p.nome AS paciente_nome,
               a.inicio_sessao, a.tipo_consulta
        FROM agendas a
        INNER JOIN pacientes p ON p.id = a.paciente_id
        LEFT JOIN registros_sessao rs ON rs.agendamento_id = a.id
        WHERE a.paciente_id IS NOT NULL
          AND a.status_consulta = 1
          AND (a.tipo_consulta IS NULL OR a.tipo_consulta != 4)
          AND rs.id IS NULL
          {filtro_data_sql}
          {filtro_pac_ag_sql}
        ORDER BY a.inicio_sessao DESC
        """,
        list(params_ag_base),
        db_path=db_path,
    )
    sessoes_sem_registro = [_row_to_dict(r) for r in res_sem_reg.rows]

    # 3. Faltas e cancelamentos sem anotação rápida
    res_faltas = executar_sql(
        f"""
        SELECT a.id AS agendamento_id, a.paciente_id, p.nome AS paciente_nome,
               a.inicio_sessao, a.status_consulta
        FROM agendas a
        INNER JOIN pacientes p ON p.id = a.paciente_id
        LEFT JOIN registros_sessao rs ON rs.agendamento_id = a.id
        WHERE a.paciente_id IS NOT NULL
          AND a.status_consulta IN (2, 3)
          AND (a.tipo_consulta IS NULL OR a.tipo_consulta != 4)
          AND rs.id IS NULL
          {filtro_data_sql}
          {filtro_pac_ag_sql}
        ORDER BY a.inicio_sessao DESC
        """,
        list(params_ag_base),
        db_path=db_path,
    )
    faltas_sem_anotacao = [_row_to_dict(r) for r in res_faltas.rows]

    return {
        "resumoes_pendentes": resumoes_pendentes,
        "sessoes_sem_registro": sessoes_sem_registro,
        "faltas_sem_anotacao": faltas_sem_anotacao,
        "total_pendencias": len(resumoes_pendentes) + len(sessoes_sem_registro) + len(faltas_sem_anotacao),
    }


# ---------------------------------------------------------------------------
# ALERTAS DO MÊS / ANO (ANIVERSÁRIOS E PAGAMENTOS EM ABERTO)
# ---------------------------------------------------------------------------
def listar_alertas_mes_ano(
    mes: Optional[int] = None,
    ano: Optional[int] = None,
    incluir_pagamentos_abertos: bool = True,
    db_path: str = DB_DEFAULT_PATH,
) -> List[Dict[str, Any]]:
    """
    Implementa GetAllAlertasByMesAnoHandler:
    - Categoria 1 (Aniversário): Pacientes cujo mês de nascimento == mes.
    - Categoria 2 (Pagamento): Pagamentos com StatusPagamento == 2 (Aberto) no mês/ano.
    """
    mes_alvo = int(mes or datetime.now().month)
    ano_alvo = int(ano or datetime.now().year)
    mes_str = f"{mes_alvo:02d}"

    alertas: List[Dict[str, Any]] = []
    alerta_id = 1

    # 1. Aniversariantes do mês
    res_pac = executar_sql(
        """
        SELECT id, nome, data_nascimento, ativo
        FROM pacientes
        WHERE data_nascimento IS NOT NULL
          AND substr(data_nascimento, 6, 2) = ?
        ORDER BY substr(data_nascimento, 9, 2) ASC, nome COLLATE NOCASE ASC
        """,
        [mes_str],
        db_path=db_path,
    )
    for r in res_pac.rows:
        pac = _row_to_dict(r)
        dt_nasc_str = str(pac.get("data_nascimento") or "")
        dia = dt_nasc_str[8:10].lstrip("0") or dt_nasc_str[8:10]
        alertas.append(
            {
                "id": alerta_id,
                "paciente_id": pac["id"],
                "paciente_nome": pac["nome"],
                "dia": dia,
                "descricao": f"Paciente {pac['nome']} faz aniversário no dia {dia} deste mês ! Não esqueça os parabéns !",
                "categoria": 1,
                "categoria_nome": "Aniversário",
            }
        )
        alerta_id += 1

    # 2. Pagamentos em aberto no mês/ano
    if incluir_pagamentos_abertos:
        res_pag = executar_sql(
            """
            SELECT pg.id, pg.paciente_id, pg.valor, pg.mes, pg.ano, p.nome AS paciente_nome
            FROM pagamentos pg
            INNER JOIN pacientes p ON p.id = pg.paciente_id
            WHERE pg.mes = ? AND pg.ano = ? AND pg.status_pagamento = 2
            ORDER BY p.nome COLLATE NOCASE ASC
            """,
            [mes_alvo, ano_alvo],
            db_path=db_path,
        )
        for r in res_pag.rows:
            pg = _row_to_dict(r)
            val_fmt = f"{float(pg.get('valor') or 0.0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            alertas.append(
                {
                    "id": alerta_id,
                    "paciente_id": pg["paciente_id"],
                    "paciente_nome": pg["paciente_nome"],
                    "pagamento_id": pg["id"],
                    "valor": float(pg.get("valor") or 0.0),
                    "descricao": (
                        f"Paciente {pg['paciente_nome']} possui pagamento pendente para o mês "
                        f"{MESES_MAP.get(mes_alvo, str(mes_alvo))}/{ano_alvo} no valor de R$ {val_fmt}"
                    ),
                    "categoria": 2,
                    "categoria_nome": "Pagamento",
                }
            )
            alerta_id += 1

    return alertas


# ---------------------------------------------------------------------------
# ESTATÍSTICAS E MÉTRICAS PARA A SIDEBAR E DASHBOARD (ESTILO HQCATALOG)
# ---------------------------------------------------------------------------
def obter_estatisticas(db_path: str = DB_DEFAULT_PATH) -> Dict[str, Any]:
    """Retorna contadores gerais para exibir na barra lateral e no painel."""
    hoje = datetime.now()
    mes_atual = hoje.month
    ano_atual = hoje.year
    hoje_str = hoje.strftime("%Y-%m-%d")

    res_pac = executar_sql(
        """
        SELECT
            COUNT(*) AS total_pacientes,
            SUM(CASE WHEN ativo = 1 THEN 1 ELSE 0 END) AS pacientes_ativos,
            SUM(CASE WHEN ativo = 2 THEN 1 ELSE 0 END) AS pacientes_inativos
        FROM pacientes
        """,
        db_path=db_path,
    )
    row_pac = _row_to_dict(res_pac.rows[0]) if res_pac.rows else {}

    res_ag_hoje = executar_sql(
        """
        SELECT COUNT(*) AS sessoes_hoje
        FROM agendas
        WHERE substr(inicio_sessao, 1, 10) = ?
          AND (tipo_consulta IS NULL OR tipo_consulta != 4)
        """,
        [hoje_str],
        db_path=db_path,
    )
    sessoes_hoje = int(res_ag_hoje.rows[0]["sessoes_hoje"] or 0) if res_ag_hoje.rows else 0

    res_pag_mes = executar_sql(
        """
        SELECT
            SUM(CASE WHEN status_pagamento = 1 THEN valor ELSE 0 END) AS total_pago_mes,
            SUM(CASE WHEN status_pagamento = 2 THEN valor ELSE 0 END) AS total_aberto_mes
        FROM pagamentos
        WHERE mes = ? AND ano = ?
        """,
        [mes_atual, ano_atual],
        db_path=db_path,
    )
    row_pag = _row_to_dict(res_pag_mes.rows[0]) if res_pag_mes.rows else {}

    alertas_atuais = listar_alertas_mes_ano(mes_atual, ano_atual, db_path=db_path)

    return {
        "total_pacientes": int(row_pac.get("total_pacientes") or 0),
        "pacientes_ativos": int(row_pac.get("pacientes_ativos") or 0),
        "pacientes_inativos": int(row_pac.get("pacientes_inativos") or 0),
        "sessoes_hoje": sessoes_hoje,
        "total_pago_mes": float(row_pag.get("total_pago_mes") or 0.0),
        "total_aberto_mes": float(row_pag.get("total_aberto_mes") or 0.0),
        "total_alertas_mes": len(alertas_atuais),
    }


def exportar_pacientes_csv_bytes(db_path: str = DB_DEFAULT_PATH) -> bytes:
    """Exporta a base de pacientes em CSV UTF-8 com BOM para Excel."""
    pacientes = listar_pacientes(db_path=db_path)
    if not pacientes or pd is None:
        return "id,nome,email,telefone,cpf\n".encode("utf-8-sig")
    df = pd.DataFrame(pacientes)
    return df.to_csv(index=False).encode("utf-8-sig")


# ---------------------------------------------------------------------------
# SINCRONIZAÇÃO SQLITE LOCAL <-> TURSO CLOUD (ESTILO HQCATALOG)
# ---------------------------------------------------------------------------
TABELAS_SINCRONIZACAO = [
    "pacientes",
    "agendas",
    "pagamentos",
    "prontuarios",
    "prontuario_estado",
    "prontuario_resumos",
    "prontuario_resumo_rascunhos",
    "registros_sessao",
    "registros_sessao_versoes",
    "prontuario_sessao_rascunhos",
    "tarefas",
    "usuarios",
]

ORDEM_DELETE_SINCRONIZACAO = [
    "prontuario_sessao_rascunhos",
    "registros_sessao_versoes",
    "registros_sessao",
    "prontuario_resumo_rascunhos",
    "prontuario_resumos",
    "prontuario_estado",
    "prontuarios",
    "pagamentos",
    "agendas",
    "tarefas",
    "usuarios",
    "pacientes",
]


def executar_turso_batch(
    statements: List[Tuple[str, List[Any]]],
    batch_size: int = 150,
    max_retries: int = 3,
    ignorar_flag_local: bool = False,
) -> None:
    """Executa múltiplos comandos SQL em lote via HTTP Pipeline do Turso Cloud."""
    if not statements:
        return

    url, token = get_turso_credentials(ignorar_flag_local=ignorar_flag_local)
    if not url or not token:
        raise DatabaseConfigError("Credenciais do Turso não configuradas.")

    endpoint = url.replace("libsql://", "https://").rstrip("/") + "/v2/pipeline"
    session = get_turso_session()
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    for i in range(0, len(statements), batch_size):
        chunk = statements[i : i + batch_size]
        reqs = []
        for sql, params in chunk:
            args = [_serializar_param_turso(p) for p in (params or [])]
            reqs.append({"type": "execute", "stmt": {"sql": sql, "args": args}})
        reqs.append({"type": "close"})
        payload = {"requests": reqs}

        ultimo_erro = None
        for tentativa in range(1, max_retries + 1):
            try:
                r = session.post(endpoint, json=payload, headers=headers, timeout=60)
                r.raise_for_status()
                data = r.json()
                for res_block in data.get("results", []):
                    if res_block.get("type") == "error":
                        err_msg = res_block.get("error", {}).get("message", "Erro em lote no Turso")
                        raise RuntimeError(err_msg)
                ultimo_erro = None
                break
            except Exception as ex:
                ultimo_erro = ex
                if tentativa < max_retries:
                    time.sleep(0.3 * tentativa)
        if ultimo_erro is not None:
            raise ultimo_erro


def _garantir_schema_turso() -> None:
    """Garante que todas as tabelas e índices existam no Turso Cloud usando o DDL compartilhado."""
    ddl_statements = _obter_ddl_completo()
    executar_turso_batch([(stmt, []) for stmt in ddl_statements], batch_size=25, ignorar_flag_local=True)


def sincronizar_local_para_turso(
    db_origem_path: str = DB_DEFAULT_PATH,
    progresso_callback: Optional[Any] = None,
) -> Dict[str, Any]:
    """Envia os dados do banco SQLite local para o Turso Cloud em lotes via HTTP Pipeline."""
    url, token = get_turso_credentials(ignorar_flag_local=True)
    if not url or not token:
        raise DatabaseConfigError("Configure TURSO_DATABASE_URL e TURSO_AUTH_TOKEN no arquivo .env.")

    inicio_t = time.time()
    _garantir_schema_turso()

    conn_local = get_sqlite_connection(db_origem_path)
    cur_local = conn_local.cursor()
    totais: Dict[str, Any] = {}

    try:
        # 1. Limpa tabelas no Turso na ordem reversa das chaves estrangeiras
        executar_turso_batch(
            [(f"DELETE FROM {t}", []) for t in ORDEM_DELETE_SINCRONIZACAO],
            batch_size=25,
            ignorar_flag_local=True,
        )

        # 2. Insere dados na ordem correta de dependências
        for idx, tabela in enumerate(TABELAS_SINCRONIZACAO, start=1):
            cur_local.execute(f"SELECT * FROM {tabela}")
            rows = cur_local.fetchall()
            totais[tabela] = len(rows)
            if rows:
                cols = list(rows[0].keys())
                placeholders = ", ".join(["?"] * len(cols))
                sql_ins = f"INSERT INTO {tabela} ({', '.join(cols)}) VALUES ({placeholders})"
                batch_stmts = [(sql_ins, [r[c] for c in cols]) for r in rows]
                executar_turso_batch(batch_stmts, batch_size=150, ignorar_flag_local=True)

            if progresso_callback:
                progresso_callback(idx, len(TABELAS_SINCRONIZACAO))

        totais["tempo_segundos"] = round(time.time() - inicio_t, 2)
        return totais
    finally:
        conn_local.close()


def sincronizar_turso_para_local(
    db_destino_path: str = DB_DEFAULT_PATH,
    fazer_backup_previo: bool = True,
    progresso_callback: Optional[Any] = None,
) -> Dict[str, Any]:
    """Baixa os dados do Turso Cloud para o banco SQLite local."""
    url, token = get_turso_credentials(ignorar_flag_local=True)
    if not url or not token:
        raise DatabaseConfigError("Configure TURSO_DATABASE_URL e TURSO_AUTH_TOKEN no arquivo .env.")

    inicio_t = time.time()
    backup_path = None
    if fazer_backup_previo and os.path.exists(db_destino_path):
        ts_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = f"consultorio_backup_{ts_str}.db"
        shutil.copy2(db_destino_path, backup_path)

    init_db(db_path=db_destino_path)
    conn_local = get_sqlite_connection(db_destino_path)
    cur_local = conn_local.cursor()
    totais: Dict[str, Any] = {"backup_path": backup_path}

    try:
        cur_local.execute("PRAGMA foreign_keys = OFF;")
        for t in ORDEM_DELETE_SINCRONIZACAO:
            cur_local.execute(f"DELETE FROM {t}")
        for idx, tabela in enumerate(TABELAS_SINCRONIZACAO, start=1):
            res_remote = executar_turso_query(f"SELECT * FROM {tabela}", ignorar_flag_local=True)
            totais[tabela] = len(res_remote.rows)
            if res_remote.rows:
                cols = list(res_remote.columns)
                placeholders = ", ".join(["?"] * len(cols))
                sql_ins = f"INSERT INTO {tabela} ({', '.join(cols)}) VALUES ({placeholders})"
                for r in res_remote.rows:
                    cur_local.execute(sql_ins, [r[c] for c in cols])
            if progresso_callback:
                progresso_callback(idx, len(TABELAS_SINCRONIZACAO))

        conn_local.commit()
        cur_local.execute("PRAGMA foreign_keys = ON;")
        totais["tempo_segundos"] = round(time.time() - inicio_t, 2)
        return totais
    except Exception:
        conn_local.rollback()
        raise
    finally:
        conn_local.close()
