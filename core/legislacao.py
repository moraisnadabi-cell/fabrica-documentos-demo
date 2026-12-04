"""Módulo de busca e consulta de legislação verificada."""

from pathlib import Path
import re
import unicodedata

LEGISLACAO_DIR = Path(__file__).parent.parent / "legislacao"

STOPWORDS = {
    "de", "da", "do", "das", "dos", "em", "na", "no", "nas", "nos", "por", "para",
    "com", "sem", "aos", "às", "ao", "à", "e", "ou", "mas", "que", "se", "um", "uma",
    "uns", "umas", "o", "a", "os", "as", "como", "mais", "sua", "seu", "suas", "seus",
    "pelo", "pela", "pelos", "pelas", "este", "esta", "estes", "estas",
    "esse", "essa", "esses", "essas", "foi", "ser", "ter", "haver"
}


def _remover_acentos(texto: str) -> str:
    nfkd = unicodedata.normalize('NFKD', texto)
    return "".join([c for c in nfkd if not unicodedata.combining(c)]).lower()


def _normalizar_palavra(p: str) -> str:
    p = _remover_acentos(p).lower()
    if len(p) > 4 and p.endswith('s'):
        p = p[:-1]
    return p


def _normalizar_texto(texto: str) -> str:
    texto_limpo = _remover_acentos(texto).lower()
    def repl(match):
        w = match.group(0)
        return _normalizar_palavra(w)
    return re.sub(r'\b\w+\b', repl, texto_limpo)


def _classificar_area(texto_completo: str) -> str:
    txt = _remover_acentos(texto_completo)
    if any(k in txt for k in ["escola", "ensino", "educacao", "aluno", "docente", "ldb", "fundeb", "matricula", "professor", "merenda", "creche"]):
        return "Educação"
    if any(k in txt for k in ["ambiental", "florestal", "rural", "agricultor", "fauna", "flora", "poluicao", "sustentavel", "extrativista"]):
        return "Meio Ambiente / Rural"
    if any(k in txt for k in ["saude", "vacina", "hospital", "sus", "medico", "enfermeiro", "sanitario"]):
        return "Saúde"
    return "Administração / Geral"


def carregar_base_legislacao() -> list[dict]:
    resultados = []
    if not LEGISLACAO_DIR.exists():
        return resultados
    
    for caminho in LEGISLACAO_DIR.glob("**/*"):
        if caminho.is_file() and caminho.suffix.lower() in (".txt", ".md"):
            if caminho.name.lower() == "readme.md":
                continue
            
            esfera_map = {"municipal": "Municipal", "estadual": "Estadual", "federal": "Federal"}
            esfera_folder = caminho.parent.name.lower()
            esfera = esfera_map.get(esfera_folder, esfera_folder.capitalize())

            try:
                texto_completo = caminho.read_text(encoding="utf-8")
            except Exception:
                continue

            partes = re.split(r'(?m)^(?=Art\.\s*\d+)', texto_completo)
            lei_identificacao = caminho.stem
            ementa = ""

            if partes:
                texto_cabecalho = partes[0]
                ementa_match = re.search(r'EMENTA:\s*(.*)', texto_cabecalho, re.DOTALL | re.IGNORECASE)
                if ementa_match:
                    ementa = ementa_match.group(1).strip()
                    header_part = texto_cabecalho[:ementa_match.start()].strip()
                    lei_linhas = [l.strip() for l in header_part.splitlines() if l.strip()]
                    if lei_linhas:
                        lei_identificacao = " — ".join(lei_linhas)
                else:
                    lei_linhas = [l.strip() for l in texto_cabecalho.splitlines() if l.strip()]
                    if lei_linhas:
                        lei_identificacao = " — ".join(lei_linhas)

            for parte in partes[1:]:
                art_num_match = re.search(r'Art\.\s*\d+[ºª°]?', parte)
                artigo_nome = art_num_match.group(0) if art_num_match else "Art."
                artigo_texto = parte.strip()
                texto_item = f"{lei_identificacao} {ementa} {artigo_nome} {artigo_texto}"
                area_classificada = _classificar_area(texto_item)
                resultados.append({
                    "esfera": esfera,
                    "lei": lei_identificacao,
                    "ementa": ementa,
                    "artigo": artigo_nome,
                    "texto": artigo_texto,
                    "area": area_classificada,
                    "arquivo": caminho.name
                })
    return resultados


def buscar_artigos(consulta: str, limite: int = 8, esfera: str = "Todas", area: str = "Todas") -> list[dict]:
    artigos = carregar_base_legislacao()
    if not artigos:
        return []

    artigos_filtrados = []
    for art in artigos:
        if esfera != "Todas" and art.get("esfera") != esfera:
            continue
        if area != "Todas" and art.get("area") not in (area, "Administração / Geral"):
            continue
        artigos_filtrados.append(art)

    if not artigos_filtrados:
        return []

    if not consulta or not consulta.strip():
        return artigos_filtrados[:limite]

    consulta_limpa = _remover_acentos(consulta)
    palavras = [
        _normalizar_palavra(p) for p in re.findall(r'\b\w+\b', consulta_limpa)
        if p not in STOPWORDS and len(p) > 2
    ]

    if not palavras:
        return artigos_filtrados[:limite]

    scored = []
    for art in artigos_filtrados:
        texto_titulo_ementa = f"{art.get('lei', '')} {art.get('ementa', '')}"
        texto_artigo = f"{art.get('artigo', '')} {art.get('texto', '')}"

        norm_titulo_ementa = _normalizar_texto(texto_titulo_ementa)
        norm_artigo = _normalizar_texto(texto_artigo)

        score = 0
        for p in palavras:
            occ_te = norm_titulo_ementa.count(p)
            occ_art = norm_artigo.count(p)
            score += (occ_te * 3) + (occ_art * 1)

        if score > 0:
            scored.append((score, art))

    scored.sort(key=lambda x: x[0], reverse=True)
    
    resultados = [art for score, art in scored]
    return resultados[:limite]


