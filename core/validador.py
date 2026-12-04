"""Regras determinísticas. Se houver ERRO, o documento não é emitido."""

from __future__ import annotations

import re
import unicodedata
from typing import List, Tuple

from .normalizador import UF_NOMES, assunto_do_objetivo
from .perfis import tratamento_efetivo
from .schemas import DadosOficio, SaidaRedator

PROIBIDOS = [
    r"\bdoutor(a)?\b", r"\bdr\.?(a)?\b", r"vossa\s+excel[êe]ncia",
    r"vossa\s+senhoria", r"excelent[íi]ssim[oa]", r"ilustr[íi]ssim[oa]",
]


def _sem_acento(t: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn"
    )


def _achou_proibido(texto: str) -> str | None:
    for p in PROIBIDOS:
        m = re.search(p, texto, re.I)
        if m:
            return m.group(0)
    return None


def validar_dados(d: DadosOficio, signatarios_autorizados=None) -> List[str]:
    """Valida o formulário ANTES de chamar a IA.

    `signatarios_autorizados`: objetos com .nome e .cargo (cadastro do cliente).
    Se vier preenchida, só esses podem assinar ofício e relatório.
    """
    erros: List[str] = []

    obrig = {"Cidade": d.cidade, "Objetivo": d.objetivo}
    if d.tipo == "oficio":
        obrig.update({
            "Linha do órgão (timbre)": d.orgao_linhas,
            "Cargo do destinatário": d.destinatario_cargo,
            "Nome do signatário": d.signatario_nome,
            "Cargo do signatário": d.signatario_cargo,
        })
    elif d.tipo == "requerimento":
        obrig.update({
            "Cargo do destinatário": d.destinatario_cargo,
            "Órgão do destinatário": d.destinatario_orgao,
            "Nome do requerente": d.signatario_nome,
            "Qualificação do requerente": d.qualificacao,
        })
    else:  # relatorio
        obrig.update({
            "Linha do órgão (timbre)": d.orgao_linhas,
            "Período": d.periodo,
            "Nome do responsável": d.signatario_nome,
            "Cargo do responsável": d.signatario_cargo,
            "Fatos / dados que o relatório deve conter": d.fatos,
        })
    for rotulo, valor in obrig.items():
        if not valor:
            erros.append(f"Campo obrigatório vazio: {rotulo}.")

    if signatarios_autorizados and d.tipo != "requerimento":
        ok = any(
            _sem_acento(a.nome) == _sem_acento(d.signatario_nome)
            and _sem_acento(a.cargo) == _sem_acento(d.signatario_cargo)
            for a in signatarios_autorizados
        )
        if not ok:
            erros.append("Signatário não autorizado para este cliente (ver clientes/<cliente>/perfil.yaml).")

    if d.uf not in UF_NOMES:
        erros.append("UF inválida: use a sigla com 2 letras (ex.: AP).")

    if tratamento_efetivo(d) == "decreto_9758":
        for rotulo, valor in {
            "nome do destinatário": d.destinatario_nome,
            "cargo do destinatário": d.destinatario_cargo,
            "cargo do signatário": d.signatario_cargo,
            "objetivo": d.objetivo,
            "fatos": d.fatos,
            "pedido": d.pedido,
        }.items():
            achado = _achou_proibido(valor)
            if achado:
                erros.append(
                    f"Tratamento não permitido ('{achado}') no campo {rotulo}. "
                    "Use apenas 'Senhor/Senhora' + cargo (Decreto 9.758/2019)."
                )

    return erros


def _radicais(t: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-zçãõáéíóúâêô]{5,}", _sem_acento(t))}


def validar_saida(d: DadosOficio, s: SaidaRedator) -> Tuple[List[str], List[str]]:
    """Valida o texto da IA. Retorna (erros que bloqueiam, avisos)."""
    erros: List[str] = []
    avisos: List[str] = []
    partes = [s.assunto, *s.paragrafos]
    for sec in s.secoes:
        partes += [sec.titulo, sec.texto]
    texto = " ".join(partes)

    if tratamento_efetivo(d) == "decreto_9758":
        achado = _achou_proibido(texto)
        if achado:
            erros.append(f"O texto usa tratamento não permitido: '{achado}'.")

    if not s.assunto.strip():
        erros.append("Assunto/título vazio.")
    if s.assunto.strip().endswith("."):
        erros.append("O assunto/título não leva ponto final.")
    copia_fiel = d.tipo != "relatorio" and s.assunto.strip() == assunto_do_objetivo(d.objetivo)
    if len(s.assunto.split()) > 15 and not copia_fiel:
        erros.append("O assunto/título tem mais de 15 palavras.")
    if re.search(r"(\*\*|__|^#|\n#)", texto):
        erros.append("O texto contém marcação markdown.")

    if d.tipo == "relatorio":
        if not 3 <= len(s.secoes) <= 8:
            erros.append("O relatório deve ter de 3 a 8 seções.")
        else:
            if "introdu" not in _sem_acento(s.secoes[0].titulo):
                erros.append("A primeira seção do relatório deve ser a Introdução.")
            if "conclus" not in _sem_acento(s.secoes[-1].titulo):
                erros.append("A última seção do relatório deve ser a Conclusão.")
        if any(not x.titulo.strip() or not x.texto.strip() for x in s.secoes):
            erros.append("Há seção sem título ou sem texto.")
    else:
        limite = (2, 5) if d.tipo == "oficio" else (2, 4)
        if not limite[0] <= len(s.paragrafos) <= limite[1]:
            erros.append(f"O corpo deve ter de {limite[0]} a {limite[1]} parágrafos.")
        if any(not p.strip() for p in s.paragrafos):
            erros.append("Há parágrafo vazio.")

    if "[INFORMAR" in texto.upper() or s.pendencias:
        erros.append(
            "Há dados pendentes ([INFORMAR ...]). Preencha-os antes de emitir: "
            + "; ".join(s.pendencias or ["ver texto"])
        )

    # Aviso (não bloqueia): assunto sem relação com o objetivo digitado.
    r_obj, r_ass = _radicais(d.objetivo), _radicais(s.assunto)
    if r_obj and not (r_obj & r_ass):
        avisos.append("O assunto/título parece não corresponder ao objetivo informado. Confira antes de emitir.")

    return erros, avisos


# --------------------------------------------------------------- fidelidade
# Conceitos jurídicos/retóricos que a IA costuma acrescentar como "enfeite".
# Só são problema se o operador não os escreveu em nenhum campo.
CONCEITOS_NAO_AUTORIZADOS = [
    "segurança pública", "ordem pública", "interesse público", "saúde pública",
    "utilidade pública", "calamidade pública", "bem comum", "ordenamento jurídico",
    "legislação vigente", "normas vigentes", "fé pública", "função social",
    "dignidade da pessoa humana", "Constituição Federal", "princípio da", "princípios da",
]

_CITACAO_NORMA = re.compile(
    r"\b(?:lei(?:\s+(?:complementar|org[âa]nica|federal|municipal|estadual))?|decreto(?:-lei)?|portaria|"
    r"resolu[çc][ãa]o|instru[çc][ãa]o\s+normativa|medida\s+provis[óo]ria|emenda\s+constitucional)"
    r"\s*(?:n[ºo°.]*\s*)?(\d[\d./-]*)",
    re.I,
)
_ARTIGO = re.compile(r"\bart(?:igo)?s?\.?\s*\d+", re.I)


def _corpus_informado(d: DadosOficio) -> str:
    """Tudo o que o operador escreveu e que a IA pode legitimamente reaproveitar."""
    campos = [
        d.objetivo, d.fatos, d.pedido, d.prazo, d.base_legal, d.periodo, d.unidade,
        d.destinatario_nome, d.destinatario_cargo, d.destinatario_orgao,
        d.signatario_nome, d.signatario_cargo, d.qualificacao, " ".join(d.orgao_linhas),
    ]
    return _sem_acento(" ".join(c for c in campos if c))


def _palavras(t: str) -> set[str]:
    return set(re.findall(r"[a-z]{4,}", _sem_acento(t)))


def validar_fidelidade(d: DadosOficio, s: SaidaRedator) -> List[str]:
    """Problemas de fidelidade do texto da IA aos dados informados.

    Não é a regra de bloqueio da emissão: o redator usa estes itens para pedir
    nova redação à IA; ao emitir, o operador os vê como avisos e decide.
    """
    partes = list(s.paragrafos)
    for sec in s.secoes:
        partes.append(sec.texto)
    texto = " ".join(partes)
    texto_norm = _sem_acento(texto)
    informado = _corpus_informado(d)
    problemas: List[str] = []

    for conceito in CONCEITOS_NAO_AUTORIZADOS:
        c = _sem_acento(conceito)
        if c in texto_norm and c not in informado:
            problemas.append(
                f"O texto acrescentou '{conceito}', que não consta nos dados informados. Remova esse trecho."
            )

    base = _sem_acento(d.base_legal)
    for m in _CITACAO_NORMA.finditer(texto):
        numero = _sem_acento(m.group(1)).strip(".,;-")
        if numero and numero not in base:
            problemas.append(
                f"O texto cita '{m.group(0).strip()}', que não está na base legal autorizada. "
                "Atos de nomeação do signatário são impressos abaixo da assinatura e não entram no texto."
            )
    if _ARTIGO.search(texto) and not _ARTIGO.search(d.base_legal):
        problemas.append("O texto cita artigo de lei que não está na base legal autorizada.")

    # troca de uma letra em termo informado (ex.: 'poste' -> 'posto')
    vocab = _palavras(" ".join([d.objetivo, d.fatos, d.pedido]))
    for w in sorted(_palavras(texto) - _palavras(informado)):
        for v in vocab:
            # troca de uma letra; a/o no fim é só flexão de gênero (inclinado/inclinada)
            if (
                len(v) == len(w)
                and sum(a != b for a, b in zip(v, w)) == 1
                and {v[-1], w[-1]} != {"a", "o"}
            ):
                problemas.append(
                    f"A palavra '{w}' lembra o termo informado '{v}'. Confira se não houve troca indevida."
                )
                break
    return problemas
