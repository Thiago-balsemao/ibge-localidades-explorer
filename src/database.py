import sqlite3
import unicodedata
from pathlib import Path


class StorageError(Exception):
    """Exceção de domínio para falhas de conexão, integridade ou operação no SQLite."""


def normalize_text(text: str) -> str:
    """Remove acentos (NFD) e converte para minúsculas para busca insensível a acentos."""
    decomposed = unicodedata.normalize("NFD", text.strip())
    without_accents = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    return without_accents.lower()


def escape_like_prefix(prefix: str) -> str:
    r"""Normaliza o prefixo e escapa curingas SQL LIKE (\, %, _) nesta ordem."""
    normalized = normalize_text(prefix)
    return normalized.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def get_connection(db_path: Path | str) -> sqlite3.Connection:
    """Abre conexão com o SQLite e ativa a verificação de chaves estrangeiras.

    Raises:
        StorageError: Se não for possível criar o diretório ou abrir o banco de dados.
    """
    try:
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn
    except (OSError, sqlite3.Error) as err:
        raise StorageError(
            f"Não foi possível abrir o banco de dados '{db_path}': {err}"
        ) from err


def init_tables(conn: sqlite3.Connection) -> None:
    """Cria as tabelas estados e municipios e o índice da FK caso ainda não existam.

    Raises:
        StorageError: Se houver falha operacional ao criar as estruturas no banco.
    """
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS estados (
                    id INTEGER PRIMARY KEY,
                    sigla TEXT NOT NULL UNIQUE,
                    nome TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS municipios (
                    id INTEGER PRIMARY KEY,
                    nome TEXT NOT NULL,
                    nome_normalizado TEXT NOT NULL,
                    estado_id INTEGER NOT NULL,
                    FOREIGN KEY (estado_id) REFERENCES estados (id)
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_municipios_estado_id
                ON municipios (estado_id);
                """
            )
    except sqlite3.OperationalError as err:
        raise StorageError(
            f"Falha operacional ao inicializar tabelas no banco: {err}"
        ) from err


def save_data(
    conn: sqlite3.Connection, estados: list[dict], municipios: list[dict]
) -> dict[str, int]:
    """Persiste estados e municípios com INSERT OR IGNORE e retorna contagens reais.

    Raises:
        StorageError: Em violações de integridade referencial (FK) ou falhas operacionais.
    """
    estados_inseridos = 0
    municipios_inseridos = 0

    try:
        with conn:
            cursor = conn.cursor()

            for estado in estados:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO estados (id, sigla, nome)
                    VALUES (?, ?, ?);
                    """,
                    (estado["id"], estado["sigla"], estado["nome"]),
                )
                estados_inseridos += cursor.rowcount

            for municipio in municipios:
                nome_limpo = municipio["nome"]
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO municipios (id, nome, nome_normalizado, estado_id)
                    VALUES (?, ?, ?, ?);
                    """,
                    (
                        municipio["id"],
                        nome_limpo,
                        normalize_text(nome_limpo),
                        municipio["estado_id"],
                    ),
                )
                municipios_inseridos += cursor.rowcount
    except sqlite3.IntegrityError as err:
        raise StorageError(
            f"Violação de integridade ao gravar dados (transação revertida): {err}"
        ) from err
    except sqlite3.OperationalError as err:
        raise StorageError(f"Falha operacional no banco de dados: {err}") from err

    return {
        "estados_inseridos": estados_inseridos,
        "estados_ignorados": len(estados) - estados_inseridos,
        "municipios_inseridos": municipios_inseridos,
        "municipios_ignorados": len(municipios) - municipios_inseridos,
    }


def get_municipios_por_estado_stats(
    conn: sqlite3.Connection,
) -> list[tuple[str, str, int]]:
    """Retorna (sigla, nome_estado, total_municipios) ordenado do maior para o menor."""
    cursor = conn.execute(
        """
        SELECT e.sigla, e.nome, COUNT(m.id) AS total
        FROM estados e
        INNER JOIN municipios m ON m.estado_id = e.id
        GROUP BY e.id, e.sigla, e.nome
        ORDER BY total DESC, e.sigla ASC;
        """
    )
    return cursor.fetchall()


def get_estados_lideres(conn: sqlite3.Connection) -> list[tuple[str, str, int]]:
    """Retorna o(s) estado(s) com maior número de municípios via HAVING + subquery."""
    cursor = conn.execute(
        """
        SELECT e.sigla, e.nome, COUNT(m.id) AS total
        FROM estados e
        INNER JOIN municipios m ON m.estado_id = e.id
        GROUP BY e.id, e.sigla, e.nome
        HAVING COUNT(m.id) = (
            SELECT MAX(sub.total)
            FROM (
                SELECT COUNT(id) AS total
                FROM municipios
                GROUP BY estado_id
            ) AS sub
        )
        ORDER BY e.sigla ASC;
        """
    )
    return cursor.fetchall()


def search_municipios_by_prefix(
    conn: sqlite3.Connection, prefixo: str
) -> list[tuple[str, str]]:
    """Busca municípios cujo nome inicia com o prefixo informado (sem acento/case)."""
    if not prefixo:
        return []

    escaped_prefix = escape_like_prefix(prefixo)
    if not escaped_prefix:
        return []

    pattern = f"{escaped_prefix}%"

    # Em Python '\\' representa uma única barra invertida '\' na query SQL final
    cursor = conn.execute(
        """
        SELECT m.nome, e.sigla
        FROM municipios m
        INNER JOIN estados e ON e.id = m.estado_id
        WHERE m.nome_normalizado LIKE ? ESCAPE '\\'
        ORDER BY m.nome_normalizado ASC, m.nome ASC;
        """,
        (pattern,),
    )
    return cursor.fetchall()


def get_total_registros(conn: sqlite3.Connection) -> dict[str, int]:
    """Retorna o total de registros persistidos em cada tabela."""
    total_estados = conn.execute("SELECT COUNT(*) FROM estados;").fetchone()[0]
    total_municipios = conn.execute("SELECT COUNT(*) FROM municipios;").fetchone()[0]
    return {
        "estados": total_estados,
        "municipios": total_municipios,
    }
