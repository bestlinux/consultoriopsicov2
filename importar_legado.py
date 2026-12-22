"""
Script de Importação dos Dados Legados (.csv) do Consultório Psico para o SQLite (consultorio.db).
Lê os arquivos exportados do SQL Server (Pacientes.csv, Agenda.csv, Pagamentos.csv e Prontuarios.csv)
e popula o banco de dados preservando IDs e relacionamentos originais.
"""

import csv
import os
import sqlite3
import sys
from typing import Dict, List, Optional

import config
import database


def _resolver_pasta_csv(pasta_csv: Optional[str] = None) -> str:
    caminho = (pasta_csv or config.get_config("LEGADO_CSV_DIR") or "").strip()
    if not caminho:
        raise ValueError(
            "Informe o diretório dos CSVs legados via argumento ou variável de ambiente LEGADO_CSV_DIR."
        )
    if not os.path.isdir(caminho):
        raise FileNotFoundError(f"Diretório de CSVs legados não encontrado: {caminho}")
    return caminho


def _limpar_str(val: Optional[str]) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    if s.upper() == "NULL":
        return ""
    return s


def _limpar_int(val: Optional[str], default: Optional[int] = None) -> Optional[int]:
    s = _limpar_str(val)
    if not s:
        return default
    try:
        return int(float(s.replace(",", ".")))
    except ValueError:
        return default


def _limpar_float(val: Optional[str], default: float = 0.0) -> float:
    s = _limpar_str(val)
    if not s:
        return default
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return default


def _limpar_data(val: Optional[str]) -> Optional[str]:
    """Converte 'YYYY-MM-DD HH:MM:SS...' -> 'YYYY-MM-DD'."""
    s = _limpar_str(val)
    if not s:
        return None
    return s[:10]


def _limpar_datahora(val: Optional[str]) -> str:
    """Converte timestamp ISO/SQL Server para 'YYYY-MM-DD HH:MM:SS'."""
    s = _limpar_str(val)
    if not s:
        return ""
    return s.replace("T", " ")[:19]


def _ler_csv_primeira_ocorrencia_colunas(caminho_csv: str) -> List[Dict[str, str]]:
    """
    Lê um arquivo CSV separado por ';' (UTF-8-SIG).
    Mapeia sempre a primeira ocorrência de cada coluna pelo nome.
    """
    registros: List[Dict[str, str]] = []
    with open(caminho_csv, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter=";")
        cabecalho = next(reader)
        mapa_indices: Dict[str, int] = {}
        for idx, nome_col in enumerate(cabecalho):
            chave = nome_col.strip()
            if chave and chave not in mapa_indices:
                mapa_indices[chave] = idx

        for row in reader:
            if not row or not any(c.strip() for c in row):
                continue
            item: Dict[str, str] = {}
            for nome_col, idx in mapa_indices.items():
                item[nome_col] = row[idx] if idx < len(row) else ""
            registros.append(item)
    return registros


def importar_csvs_legado(
    pasta_csv: Optional[str] = None,
    db_path: str = database.DB_DEFAULT_PATH,
) -> Dict[str, int]:
    """Importa Pacientes.csv, Agenda.csv, Pagamentos.csv e Prontuarios.csv para o SQLite."""
    diretorio = _resolver_pasta_csv(pasta_csv)
    database.init_db(db_path=db_path)

    arq_pacientes = os.path.join(diretorio, "Pacientes.csv")
    arq_agenda = os.path.join(diretorio, "Agenda.csv")
    arq_pagamentos = os.path.join(diretorio, "Pagamentos.csv")
    arq_prontuarios = os.path.join(diretorio, "Prontuarios.csv")

    rows_pacientes = _ler_csv_primeira_ocorrencia_colunas(arq_pacientes)
    rows_agenda = _ler_csv_primeira_ocorrencia_colunas(arq_agenda)
    rows_pagamentos = _ler_csv_primeira_ocorrencia_colunas(arq_pagamentos)
    rows_prontuarios = _ler_csv_primeira_ocorrencia_colunas(arq_prontuarios)

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    try:
        cur.execute("PRAGMA foreign_keys = OFF;")
        cur.execute("BEGIN TRANSACTION;")

        # Limpa dados anteriores nas 4 tabelas para importar fielmente o banco legado
        cur.execute("DELETE FROM prontuarios;")
        cur.execute("DELETE FROM pagamentos;")
        cur.execute("DELETE FROM agendas;")
        cur.execute("DELETE FROM pacientes;")

        # 1. Importar Pacientes
        ids_pacientes_validos = set()
        for r in rows_pacientes:
            pid = _limpar_int(r.get("Id"))
            if not pid:
                continue
            ids_pacientes_validos.add(pid)
            cur.execute(
                """
                INSERT INTO pacientes (
                    id, nome, telefone, data_nascimento, sexo, email, cpf, cpf_pagador,
                    pais, cep, logradouro, numero_logradouro, complemento, bairro,
                    cidade, estado, tipo_pagamento, valor_sessao, dia_vencimento,
                    status_pagamento, ativo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    _limpar_str(r.get("Nome")),
                    _limpar_str(r.get("Telefone")),
                    _limpar_data(r.get("DataNascimento")),
                    _limpar_int(r.get("Sexo"), 1),
                    _limpar_str(r.get("Email")),
                    _limpar_str(r.get("CPF")),
                    _limpar_str(r.get("CPFPagador")),
                    _limpar_int(r.get("Pais"), 1),
                    _limpar_str(r.get("CEP")),
                    _limpar_str(r.get("Logradouro")),
                    _limpar_str(r.get("NumeroLogradouro")),
                    _limpar_str(r.get("Complemento")),
                    _limpar_str(r.get("Bairro")),
                    _limpar_str(r.get("Cidade")),
                    _limpar_str(r.get("Estado")),
                    _limpar_str(r.get("TipoPagamento")) or "1",
                    _limpar_float(r.get("ValorSessao"), 0.0),
                    _limpar_int(r.get("DiaVencimento"), 0),
                    _limpar_int(r.get("StatusPagamento"), 1),
                    _limpar_int(r.get("Ativo"), 1),
                ),
            )

        # 2. Importar Agendas
        tot_agendas = 0
        for r in rows_agenda:
            aid = _limpar_int(r.get("Id"))
            if not aid:
                continue
            pac_id = _limpar_int(r.get("PacienteId"), None)
            if pac_id is not None and pac_id not in ids_pacientes_validos:
                pac_id = None

            cur.execute(
                """
                INSERT INTO agendas (
                    id, paciente_id, paciente_nome, cpf, cpf_pagador,
                    tipo_consulta, categoria_agendamento, observacoes,
                    status_consulta, inicio_sessao, fim_sessao, valor_sessao
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    aid,
                    pac_id,
                    _limpar_str(r.get("PacienteNome")),
                    _limpar_str(r.get("CPF")),
                    _limpar_str(r.get("CPFPagador")),
                    _limpar_int(r.get("TipoConsulta"), None),
                    _limpar_int(r.get("CategoriaAgendamento"), None),
                    _limpar_str(r.get("Observacoes")),
                    _limpar_int(r.get("StatusConsulta"), 4),
                    _limpar_datahora(r.get("InicioSessao")),
                    _limpar_datahora(r.get("FimSessao")),
                    _limpar_float(r.get("ValorSessao"), 0.0),
                ),
            )
            tot_agendas += 1

        # 3. Importar Pagamentos
        tot_pagamentos = 0
        for r in rows_pagamentos:
            pg_id = _limpar_int(r.get("Id"))
            if not pg_id:
                continue
            pac_id = _limpar_int(r.get("PacienteId"), None)
            if pac_id is not None and pac_id not in ids_pacientes_validos:
                pac_id = None

            cur.execute(
                """
                INSERT INTO pagamentos (
                    id, paciente_id, status_pagamento, valor, observacao, mes, ano
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pg_id,
                    pac_id,
                    _limpar_int(r.get("StatusPagamento"), 2),
                    _limpar_float(r.get("Valor"), 0.0),
                    _limpar_str(r.get("Observacao")),
                    _limpar_int(r.get("Mes"), 1),
                    _limpar_int(r.get("Ano"), 2024),
                ),
            )
            tot_pagamentos += 1

        # 4. Importar Prontuários
        tot_prontuarios = 0
        for r in rows_prontuarios:
            pr_id = _limpar_int(r.get("Id"))
            pac_id = _limpar_int(r.get("PacienteId"), None)
            if not pr_id or not pac_id or pac_id not in ids_pacientes_validos:
                continue

            cur.execute(
                """
                INSERT INTO prontuarios (
                    id, paciente_id, pagina, conteudo
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    pr_id,
                    pac_id,
                    _limpar_str(r.get("Pagina")) or "Sessões",
                    _limpar_str(r.get("Conteudo")),
                ),
            )
            tot_prontuarios += 1

        # Atualiza sequências do sqlite_sequence para que novos cadastros continuem do maior ID
        for tabela in ("pacientes", "agendas", "pagamentos", "prontuarios"):
            cur.execute(f"SELECT COALESCE(MAX(id), 0) FROM {tabela};")
            max_id = cur.fetchone()[0]
            cur.execute("DELETE FROM sqlite_sequence WHERE name = ?;", (tabela,))
            cur.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?);", (tabela, max_id))

        conn.commit()
        cur.execute("PRAGMA foreign_keys = ON;")

        resumo = {
            "pacientes": len(ids_pacientes_validos),
            "agendas": tot_agendas,
            "pagamentos": tot_pagamentos,
            "prontuarios": tot_prontuarios,
        }
        return resumo

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    pasta_arg = sys.argv[1] if len(sys.argv) > 1 else None
    resultado = importar_csvs_legado(pasta_csv=pasta_arg)
    print("✅ Importação concluída com sucesso!")
    for k, v in resultado.items():
        print(f"  - {k.capitalize()}: {v:,} registros importados")
