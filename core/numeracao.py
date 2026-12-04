"""Numeração sequencial por órgão/tipo/ano e registro de emissões (SQLite)."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime
from pathlib import Path

DB_PADRAO = Path("dados") / "registro.db"


def _conn(db: Path | str) -> sqlite3.Connection:
    Path(db).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db))
    con.execute(
        "CREATE TABLE IF NOT EXISTS numeracao ("
        "orgao TEXT, tipo TEXT, ano INTEGER, ultimo INTEGER, PRIMARY KEY (orgao, tipo, ano))"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS emissoes ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, orgao TEXT, tipo TEXT, ano INTEGER, numero INTEGER,"
        "emitido_em TEXT, sha256 TEXT, assunto TEXT, destinatario TEXT, cliente TEXT)"
    )
    return con


def proximo_numero(orgao: str, ano: int, db: Path | str = DB_PADRAO, tipo: str = "oficio") -> int:
    """Só consulta (não consome o número)."""
    with _conn(db) as con:
        row = con.execute(
            "SELECT ultimo FROM numeracao WHERE orgao=? AND tipo=? AND ano=?",
            (orgao or "GERAL", tipo, ano),
        ).fetchone()
    return (row[0] if row else 0) + 1


def emitir(
    orgao: str, ano: int, pdf: bytes, assunto: str, destinatario: str,
    numero: int | None = None, db: Path | str = DB_PADRAO, cliente: str = "",
    tipo: str = "oficio",
) -> int:
    """Consome o número e registra o hash do PDF. Retorna o número usado.

    Se `numero` for informado, a sequência avança até ele para não repetir
    número em emissões futuras.
    """
    orgao = orgao or "GERAL"
    with _conn(db) as con:
        row = con.execute(
            "SELECT ultimo FROM numeracao WHERE orgao=? AND tipo=? AND ano=?", (orgao, tipo, ano)
        ).fetchone()
        usado = numero if numero is not None else (row[0] if row else 0) + 1
        con.execute(
            "INSERT INTO numeracao (orgao, tipo, ano, ultimo) VALUES (?,?,?,?) "
            "ON CONFLICT(orgao, tipo, ano) DO UPDATE SET ultimo=MAX(ultimo, excluded.ultimo)",
            (orgao, tipo, ano, usado),
        )
        con.execute(
            "INSERT INTO emissoes (orgao, tipo, ano, numero, emitido_em, sha256, assunto, destinatario, cliente)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (orgao, tipo, ano, usado, datetime.now().isoformat(timespec="seconds"),
             hashlib.sha256(pdf).hexdigest(), assunto, destinatario, cliente),
        )
    return usado


def listar_emissoes(limite: int = 1000, db: Path | str = DB_PADRAO) -> list[dict]:
    with _conn(db) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT orgao, tipo, ano, numero, emitido_em, assunto, destinatario, cliente, sha256 "
            "FROM emissoes ORDER BY id DESC LIMIT ?", (limite,)
        ).fetchall()
    return [dict(r) for r in rows]


def verificar_pdf(pdf: bytes, db: Path | str = DB_PADRAO) -> dict | None:
    """Confere se este PDF (byte a byte) foi emitido pelo sistema."""
    h = hashlib.sha256(pdf).hexdigest()
    with _conn(db) as con:
        con.row_factory = sqlite3.Row
        row = con.execute("SELECT * FROM emissoes WHERE sha256=?", (h,)).fetchone()
    return dict(row) if row else None
