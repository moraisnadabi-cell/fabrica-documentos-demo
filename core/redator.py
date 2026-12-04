"""Redator IA: chama o Gemini, recebe JSON, valida e tenta corrigir sozinho."""

from __future__ import annotations

import json
import os
import re
import time
from typing import Callable, List, Tuple

from .normalizador import assunto_do_objetivo
from .prompts import montar_prompt, montar_prompt_correcao, sistema_para
from .schemas import DadosOficio, SaidaRedator, Secao
from .validador import validar_fidelidade, validar_saida

MODELOS = ("gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash-preview")

# llm(system, prompt) -> texto bruto. Injetável para testes.
LLM = Callable[[str, str], str]


class ErroRedacao(Exception):
    def __init__(self, mensagem: str, erros: List[str] | None = None):
        super().__init__(mensagem)
        self.erros = erros or []


def chamar_gemini(system: str, prompt: str) -> str:
    """Chama o Gemini (SDK google-genai) com modelo reserva e retry."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ErroRedacao("GEMINI_API_KEY não encontrada no ambiente/.env.")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    falhas: List[str] = []
    
    for modelo in MODELOS:
        for tentativa in range(1, 4):
            try:
                resp = client.models.generate_content(
                    model=modelo,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        temperature=0.1,
                        response_mime_type="application/json",
                    ),
                )
                if resp.text and resp.text.strip():
                    return resp.text
                falhas.append(f"{modelo}: resposta vazia")
                break # Se respondeu vazio, não faz sentido retentar com o mesmo modelo
            except Exception as e:
                erro_str = str(e)
                if any(x in erro_str for x in ("503", "429", "RESOURCE_EXHAUSTED", "UNAVAILABLE")):
                    if tentativa < 3:
                        time.sleep(2 * tentativa)
                        continue
                falhas.append(f"{modelo} (tentativa {tentativa}): {e}")
                break # Para outros erros, pula para o próximo modelo

    raise ErroRedacao("Nenhum modelo respondeu. " + " | ".join(falhas))


def _limpar_markdown(t: str) -> str:
    t = re.sub(r"\*\*|__", "", t)
    t = re.sub(r"^\s*#+\s*", "", t, flags=re.M)
    return t.strip()


def _extrair_json(bruto: str) -> dict:
    t = bruto.strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    ini, fim = t.find("{"), t.rfind("}")
    if ini == -1 or fim == -1:
        raise ValueError("a resposta não contém JSON")
    return json.loads(t[ini : fim + 1])


def _para_saida(bruto: str) -> SaidaRedator:
    dados = _extrair_json(bruto)
    paragrafos = dados.get("paragrafos") or []
    if isinstance(paragrafos, str):
        paragrafos = [p for p in re.split(r"\n\s*\n", paragrafos) if p.strip()]
    secoes = [
        Secao(titulo=_limpar_markdown(str(x.get("titulo", ""))),
              texto=_limpar_markdown(str(x.get("texto", ""))))
        for x in (dados.get("secoes") or []) if isinstance(x, dict)
    ]
    return SaidaRedator(
        assunto=_limpar_markdown(str(dados.get("assunto", ""))).rstrip(),
        paragrafos=[_limpar_markdown(str(p)) for p in paragrafos],
        secoes=secoes,
        pendencias=[str(x) for x in (dados.get("pendencias") or [])],
    )


def gerar_texto(
    d: DadosOficio, llm: LLM = chamar_gemini, max_tentativas: int = 3
) -> Tuple[SaidaRedator, List[str]]:
    """Retorna (texto aprovado, avisos). Levanta ErroRedacao se não passar.

    - Ofício e requerimento: o assunto é o OBJETIVO copiado pelo código; a IA
      não o reescreve (evita resumo excessivo e troca de palavras).
    - Problemas de fidelidade (termo jurídico acrescentado, lei não autorizada)
      pedem nova redação; se persistirem na última tentativa, o texto segue
      com aviso para o operador decidir, em vez de travar a emissão.
    """
    prompt_base = montar_prompt(d)
    prompt = prompt_base
    ultimos_erros: List[str] = []

    for tentativa in range(1, max_tentativas + 1):
        bruto = llm(sistema_para(d.tipo), prompt)
        try:
            saida = _para_saida(bruto)
        except Exception as e:
            ultimos_erros = [f"JSON inválido: {e}"]
            prompt = prompt_base + "\n\n" + montar_prompt_correcao(ultimos_erros)
            continue

        if d.tipo in ("oficio", "requerimento"):
            saida.assunto = assunto_do_objetivo(d.objetivo)

        erros, avisos = validar_saida(d, saida)
        # Pendência real (dado faltando) não se resolve reescrevendo: devolve ao operador.
        if erros and any("pendentes" in e for e in erros):
            raise ErroRedacao("Faltam dados para redigir o ofício.", erros)
        fidelidade = validar_fidelidade(d, saida)
        if not erros and not fidelidade:
            return saida, avisos
        if not erros and tentativa == max_tentativas:
            return saida, avisos + [f"Confira antes de emitir: {f}" for f in fidelidade]
        ultimos_erros = erros + fidelidade
        prompt = prompt_base + "\n\n" + montar_prompt_correcao(ultimos_erros)

    raise ErroRedacao("A IA não conseguiu gerar um texto válido.", ultimos_erros)
