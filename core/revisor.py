"""Revisor IA (2ª passada). Nunca bloqueia: devolve avisos para o operador."""

from __future__ import annotations

from typing import List

from .prompts import SYSTEM_REVISOR, montar_prompt_revisor
from .redator import LLM, _extrair_json, chamar_gemini
from .schemas import DadosOficio, SaidaRedator


def revisar(d: DadosOficio, s: SaidaRedator, llm: LLM = chamar_gemini) -> List[str]:
    try:
        dados = _extrair_json(llm(SYSTEM_REVISOR, montar_prompt_revisor(d, s)))
    except Exception as e:  # revisão é opcional: falha vira aviso
        return [f"Revisão por IA indisponível ({e}). Revise o texto manualmente."]
    if dados.get("aprovado") is True:
        return []
    problemas = [str(p) for p in (dados.get("problemas") or [])]
    return [f"Revisão por IA: {p}" for p in problemas] or ["Revisão por IA reprovou o texto."]
