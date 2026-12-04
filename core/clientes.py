"""Cadastro de clientes: uma pasta em clientes/<slug>/ com perfil.yaml e brasão."""

from __future__ import annotations

from pathlib import Path
from typing import List, Literal, Optional

import yaml
from pydantic import BaseModel, Field

CLIENTES_DIR = Path(__file__).resolve().parent.parent / "clientes"


class Signatario(BaseModel):
    nome: str
    cargo: str
    ato: str = ""  # ato de nomeação; sai abaixo do cargo (ex.: Decreto nº 046/2025-GAB-PMP)


class Cliente(BaseModel):
    slug: str = ""
    nome: str
    perfil: Literal["federal", "municipal", "escola", "empresa"] = "municipal"
    sigla_orgao: str = ""
    orgao_linhas: List[str] = Field(default_factory=list)
    rodape_contato: str = ""
    brasao: Optional[str] = None
    cidade_padrao: str = ""
    tratamento: Literal["", "decreto_9758", "cortes", "formal"] = ""
    estilo: Literal["manual", "simples"] = "manual"
    formato_identificacao: str = ""
    digitos_numero: int = 2
    signatarios: List[Signatario] = Field(default_factory=list)

    def brasao_bytes(self, base: Path = CLIENTES_DIR) -> Optional[bytes]:
        if not self.brasao:
            return None
        arq = base / self.slug / self.brasao
        return arq.read_bytes() if arq.is_file() else None


def listar_clientes(base: Path = CLIENTES_DIR) -> List[str]:
    if not base.is_dir():
        return []
    return sorted(
        p.name for p in base.iterdir()
        if not p.name.startswith("_") and (p / "perfil.yaml").is_file()
    )


def carregar_cliente(slug: str, base: Path = CLIENTES_DIR) -> Cliente:
    arq = base / slug / "perfil.yaml"
    dados = yaml.safe_load(arq.read_text(encoding="utf-8")) or {}
    return Cliente(slug=slug, **dados)
