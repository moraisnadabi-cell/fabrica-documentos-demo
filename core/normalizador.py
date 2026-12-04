"""Normalização determinística (sem IA): UF, acentos conhecidos, data, vocativo."""

from __future__ import annotations

import re
from datetime import date

from .perfis import tratamento_efetivo
from .schemas import ROTULO_TIPO, DadosOficio

MESES = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]

# Correção de acentos para palavras comuns de timbre. Lista parcial: o
# validador não consegue detectar todo acento faltando, então o operador
# ainda deve conferir o cabeçalho.
ACENTOS = {
    "MUNICIPIO": "MUNICÍPIO", "ADMINISTRACAO": "ADMINISTRAÇÃO",
    "EDUCACAO": "EDUCAÇÃO", "SAUDE": "SAÚDE", "GABINETE": "GABINETE",
    "SECRETARIA": "SECRETARIA", "PREFEITURA": "PREFEITURA",
    "ASSISTENCIA": "ASSISTÊNCIA", "INFRAESTRUTURA": "INFRAESTRUTURA",
    "AMAPA": "AMAPÁ", "PRACUUBA": "PRACUÚBA", "PARA": "PARÁ", "GOIAS": "GOIÁS", "CEARA": "CEARÁ",
    "PIAUI": "PIAUÍ", "PARANA": "PARANÁ", "MARANHAO": "MARANHÃO",
    "RONDONIA": "RONDÔNIA", "BRASILIA": "BRASÍLIA", "SAO": "SÃO",
    "ESCOLA": "ESCOLA", "CIDADANIA": "CIDADANIA",
    "SEGURANCA": "SEGURANÇA", "FINANCAS": "FINANÇAS", "AGRICULTURA": "AGRICULTURA",
}

_MINUSCULAS = {"de", "da", "do", "das", "dos", "e"}

UF_NOMES = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS",
    "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC",
    "SP", "SE", "TO",
}


def limpar(texto: str) -> str:
    return re.sub(r"\s+", " ", (texto or "")).strip()


def linha_timbre(texto: str) -> str:
    """Caixa alta + acentos conhecidos, palavra por palavra."""
    palavras = limpar(texto).upper().split(" ")
    return " ".join(ACENTOS.get(p, p) for p in palavras if p)


def nome_proprio(texto: str) -> str:
    """'MARIA DE SOUZA SILVA' ou 'Maria De Souza' -> 'Maria de Souza Silva'."""
    partes = limpar(texto).lower().split(" ")
    saida = []
    for i, p in enumerate(partes):
        if p and (i == 0 or p not in _MINUSCULAS):
            saida.append(p[:1].upper() + p[1:])
        else:
            saida.append(p)
    return " ".join(saida)


def separar_cidade_uf(texto: str) -> tuple[str, str]:
    """'Cidade-Ap', 'Cidade/AP' ou 'Cidade, ap' -> ("Cidade", "AP")."""
    t = limpar(texto)
    m = re.match(r"^(.*?)\s*[-/,]\s*([A-Za-z]{2})$", t)
    if m:
        return m.group(1).strip(), m.group(2).upper()
    return t, ""


def data_por_extenso(d: date) -> str:
    """4 de novembro de 2026 (dia 1 em ordinal: 1º). Independe do locale do servidor."""
    dia = "1º" if d.day == 1 else str(d.day)
    return f"{dia} de {MESES[d.month - 1]} de {d.year}"


def numero_oficio(d: DadosOficio) -> str:
    base = f"Ofício nº {d.numero:02d}/{d.ano}"
    return f"{base}/{d.sigla_orgao.upper()}" if d.sigla_orgao.strip() else base


def identificacao(d: DadosOficio) -> str:
    """'Ofício nº 01/2026/SEMED' (padrão) ou o formato do cliente.

    Formato do cliente, ex.: '{rotulo} Nº {numero}/{ano} - {sigla}' -> 'Ofício Nº 008/2026 - SEMMATUR'.
    """
    sigla = d.sigla_orgao.strip().upper()
    if d.formato_identificacao:
        texto = d.formato_identificacao
        for chave, valor in (
            ("{rotulo}", ROTULO_TIPO[d.tipo]),
            ("{numero}", f"{d.numero:0{max(d.digitos_numero, 1)}d}"),
            ("{ano}", str(d.ano)),
            ("{sigla}", sigla),
        ):
            texto = texto.replace(chave, valor)
        return limpar(texto)
    base = f"{ROTULO_TIPO[d.tipo]} nº {d.numero:02d}/{d.ano}"
    return f"{base}/{sigla}" if sigla else base


def local_data(d: DadosOficio) -> str:
    """'Cidade/UF, 4 de novembro de 2026.' (manual) ou 'Cidade, 4 de novembro de 2026' (simples)."""
    data = data_por_extenso(d.data_emissao)
    if d.estilo == "simples":
        return f"{d.cidade}, {data}"
    return f"{d.cidade}/{d.uf}, {data}."


def assunto_do_objetivo(objetivo: str) -> str:
    """Assunto = OBJETIVO copiado integralmente, só sem o ponto final."""
    return re.sub(r"[.\s]+$", "", limpar(objetivo))


_ATO_NOMEACAO = re.compile(r"-GAB-|nomea[cç][aã]o|\bposse\b", re.I)


def separar_ato_nomeacao(base_legal: str, ato: str) -> tuple[str, str]:
    """Tira da base legal os atos de nomeação/competência do signatário.

    Eles não fundamentam os fatos: são impressos abaixo do cargo do signatário.
    Itens da base legal separados por ';'. Se o operador já informou o ato, ele vale.
    """
    itens = [x.strip() for x in base_legal.split(";") if x.strip()]
    atos = [i for i in itens if _ATO_NOMEACAO.search(i)]
    resto = [i for i in itens if i not in atos]
    return "; ".join(resto), (limpar(ato) or "; ".join(atos))


FECHO_REQUERIMENTO = "Nestes termos, pede deferimento."


def abertura_requerimento(d: DadosOficio) -> tuple[str, str]:
    """(NOME EM CAIXA ALTA, restante do parágrafo de abertura)."""
    qualif = f", {d.qualificacao.rstrip('.,; ')}" if d.qualificacao else ""
    resto = f"{qualif}, vem, respeitosamente, apresentar o presente requerimento, nos termos a seguir."
    return d.signatario_nome.upper(), resto


def tratamento_destinatario(d: DadosOficio) -> str:
    masc = d.destinatario_genero == "M"
    if tratamento_efetivo(d) == "formal":
        return "Ao Excelentíssimo Senhor" if masc else "À Excelentíssima Senhora"
    return "Ao Senhor" if masc else "À Senhora"


def vocativo(d: DadosOficio) -> str:
    """'Senhor Secretário,' a partir do cargo (primeira palavra)."""
    pronome = "Senhor" if d.destinatario_genero == "M" else "Senhora"
    cargo = limpar(d.destinatario_cargo)
    primeira = cargo.split(" ")[0] if cargo else ""
    return f"{pronome} {primeira}," if primeira else f"{pronome},"


def fecho(d: DadosOficio) -> str:
    """Respeitosamente para autoridade superior; Atenciosamente nos demais casos."""
    return "Respeitosamente," if d.hierarquia == "superior" else "Atenciosamente,"


def normalizar(d: DadosOficio) -> DadosOficio:
    cidade, uf = separar_cidade_uf(d.cidade)
    uf = (d.uf or uf).strip().upper()
    base_legal, ato = separar_ato_nomeacao(limpar(d.base_legal), d.signatario_ato)
    return d.model_copy(
        update={
            "orgao_linhas": [linha_timbre(x) for x in d.orgao_linhas if limpar(x)],
            "sigla_orgao": limpar(d.sigla_orgao).upper(),
            "cidade": cidade,
            "uf": uf,
            "destinatario_nome": nome_proprio(d.destinatario_nome),
            "destinatario_cargo": limpar(d.destinatario_cargo),
            "destinatario_orgao": limpar(d.destinatario_orgao),
            "signatario_nome": nome_proprio(d.signatario_nome),
            "signatario_cargo": limpar(d.signatario_cargo),
            "qualificacao": limpar(d.qualificacao),
            "periodo": limpar(d.periodo),
            "unidade": limpar(d.unidade),
            "base_legal": base_legal,
            "signatario_ato": ato,
            "objetivo": limpar(d.objetivo),
            "fatos": d.fatos.strip(),
            "pedido": limpar(d.pedido),
            "prazo": limpar(d.prazo),
        }
    )
