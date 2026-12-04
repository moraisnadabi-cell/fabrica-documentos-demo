"""Perfis de redação por tipo de cliente.

O Decreto 9.758/2019 obriga a administração federal. Prefeituras e escolas
costumam adotá-lo como padrão; empresas podem usar tratamento cortês.
Ajuste aqui conforme a exigência de cada cliente.
"""

PERFIS = {
    "federal": {
        "rotulo": "Órgão federal",
        "tratamento": "decreto_9758",
    },
    "municipal": {
        "rotulo": "Prefeitura / órgão municipal",
        "tratamento": "decreto_9758",
    },
    "escola": {
        "rotulo": "Escola / rede de ensino",
        "tratamento": "decreto_9758",
    },
    "empresa": {
        "rotulo": "Empresa privada",
        "tratamento": "cortes",
    },
}


def tratamento_do_perfil(perfil: str) -> str:
    return PERFIS.get(perfil, PERFIS["municipal"])["tratamento"]


def tratamento_efetivo(d) -> str:
    """Tratamento escolhido no documento; se vazio, o padrão do perfil."""
    return getattr(d, "tratamento", "") or tratamento_do_perfil(d.perfil)
