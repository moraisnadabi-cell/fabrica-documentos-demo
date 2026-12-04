"""Relatórios gerenciais sobre os documentos emitidos (filtros, resumo, CSV)."""

from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import date
from typing import Iterable, List, Optional

from .schemas import ROTULO_TIPO


def _data(e: dict) -> date:
    return date.fromisoformat(e["emitido_em"][:10])


def filtrar(
    emissoes: Iterable[dict],
    cliente: Optional[str] = None,
    tipo: Optional[str] = None,
    de: Optional[date] = None,
    ate: Optional[date] = None,
) -> List[dict]:
    saida = []
    for e in emissoes:
        if cliente and e.get("cliente") != cliente:
            continue
        if tipo and e.get("tipo") != tipo:
            continue
        if de and _data(e) < de:
            continue
        if ate and _data(e) > ate:
            continue
        saida.append(e)
    return saida


def resumo(emissoes: List[dict]) -> dict:
    return {
        "total": len(emissoes),
        "por_tipo": dict(Counter(ROTULO_TIPO.get(e["tipo"], e["tipo"]) for e in emissoes)),
        "por_cliente": dict(Counter(e.get("cliente") or "(manual)" for e in emissoes)),
        "por_mes": dict(sorted(Counter(e["emitido_em"][:7] for e in emissoes).items())),
    }


def csv_bytes(emissoes: List[dict]) -> bytes:
    """CSV com ';' e BOM UTF-8, para abrir direto no Excel em português."""
    campos = ["emitido_em", "tipo", "orgao", "ano", "numero", "cliente", "destinatario", "assunto", "sha256"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=campos, delimiter=";", extrasaction="ignore")
    w.writeheader()
    for e in emissoes:
        w.writerow({**e, "tipo": ROTULO_TIPO.get(e["tipo"], e["tipo"])})
    return buf.getvalue().encode("utf-8-sig")
