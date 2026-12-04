"""Modelos de dados da Fábrica de Documentos."""

from __future__ import annotations

from datetime import date
from typing import List, Literal

from pydantic import BaseModel, Field

TIPOS = ("oficio", "requerimento", "relatorio")
ROTULO_TIPO = {"oficio": "Ofício", "requerimento": "Requerimento", "relatorio": "Relatório"}


class AnexoImagem(BaseModel):
    bytes: bytes
    legenda: str = ""


class DadosOficio(BaseModel):
    """Tudo que o operador informa no formulário (já normalizado).

    Serve aos três tipos de documento; cada tipo usa só os campos que lhe cabem.
    """

    tipo: Literal["oficio", "requerimento", "relatorio"] = "oficio"
    perfil: Literal["federal", "municipal", "escola", "empresa"] = "municipal"

    # Cabeçalho (cada item é uma linha do timbre)
    orgao_linhas: List[str] = Field(default_factory=list)
    sigla_orgao: str = ""
    rodape_contato: str = ""

    # Identificação
    numero: int = 1
    ano: int = Field(default_factory=lambda: date.today().year)
    data_emissao: date = Field(default_factory=date.today)
    cidade: str = ""
    uf: str = ""

    # Destinatário (ofício e requerimento)
    destinatario_nome: str = ""
    destinatario_cargo: str = ""
    destinatario_orgao: str = ""
    destinatario_genero: Literal["M", "F"] = "M"
    hierarquia: Literal["superior", "igual", "inferior"] = "igual"

    # Tratamento: vazio = padrão do perfil. "decreto_9758" (Senhor + cargo),
    # "cortes" (cortês) ou "formal" (Excelentíssimo Senhor / Vossa Senhoria).
    tratamento: Literal["", "decreto_9758", "cortes", "formal"] = ""

    # Estilo do modelo: "manual" (padrão do Manual de Redação) ou "simples"
    # (modelo de prefeitura: data sem UF e sem ponto final, sem vocativo e sem
    # cidade no endereçamento).
    estilo: Literal["manual", "simples"] = "manual"
    # Ex.: "{rotulo} Nº {numero}/{ano} - {sigla}". Vazio = "Ofício nº 08/2026/SIGLA".
    formato_identificacao: str = ""
    digitos_numero: int = 2

    # Signatário (ofício/relatório) ou requerente (requerimento)
    signatario_nome: str = ""
    signatario_cargo: str = ""
    # Ato de nomeação/competência do signatário. É impresso pelo código abaixo
    # do cargo; a IA nunca o recebe nem o cita no texto.
    signatario_ato: str = ""

    # Requerimento
    qualificacao: str = ""  # nacionalidade, estado civil, profissão, CPF, endereço...

    # Relatório
    periodo: str = ""
    unidade: str = ""

    # Conteúdo (a IA escreve a partir disto; nunca inventa além disto)
    objetivo: str = ""
    fatos: str = ""
    pedido: str = ""
    prazo: str = ""
    base_legal: str = ""  # leis/atos que o operador autoriza citar
    
    anexos: List[AnexoImagem] = Field(default_factory=list)


DadosDocumento = DadosOficio


class Secao(BaseModel):
    titulo: str
    texto: str


class SaidaRedator(BaseModel):
    """Texto produzido pela IA. Endereçamento, vocativo, fecho, data e
    assinatura são montados pelo código, não pela IA."""

    assunto: str  # assunto (ofício/requerimento) ou título (relatório)
    paragrafos: List[str] = Field(default_factory=list)
    secoes: List[Secao] = Field(default_factory=list)  # só relatório
    pendencias: List[str] = Field(default_factory=list)


def secoes_para_texto(secoes: List[Secao]) -> str:
    return "\n\n".join(f"## {s.titulo}\n{s.texto}" for s in secoes)


def texto_para_secoes(texto: str) -> List[Secao]:
    """Inverso de secoes_para_texto: blocos iniciados por '## Título'."""
    secoes: List[Secao] = []
    titulo, linhas = None, []
    for linha in texto.splitlines():
        if linha.startswith("## "):
            if titulo is not None:
                secoes.append(Secao(titulo=titulo, texto="\n".join(linhas).strip()))
            titulo, linhas = linha[3:].strip(), []
        elif titulo is not None:
            linhas.append(linha)
    if titulo is not None:
        secoes.append(Secao(titulo=titulo, texto="\n".join(linhas).strip()))
    return secoes
