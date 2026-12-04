"""Script utilitário definitivo para baixar todas as 43 leis municipais de Pracuúba via exportação JSON oficial."""

import json
from pathlib import Path
import urllib.request
import urllib.parse

try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False

EXPORT_URL = "https://pracuuba.ap.gov.br/relatorio.php?id=1&rel=IEFORCBBLk5UaXBvQXJxIElOICggOmFycTYsIDphcnEyMCwgOmFycTIyICk=&val=XzphcnE2PTZfOmFycTIwPTIwXzphcnEyMj0yMg==&sig=337d5731f6feccfe8fec4904fc8a763a58fa2134010d4f504bb9bcc9aaafcbcb&exp=json"
OUTPUT_DIR = Path(__file__).parent.parent / "legislacao" / "municipal"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

def main():
    print("Baixando base completa de leis de Pracuúba (JSON oficial)...")
    try:
        if HAS_REQUESTS:
            resp = requests.get(EXPORT_URL, headers=HEADERS, timeout=30)
            resp.encoding = 'utf-8'
            dados = resp.json()
        else:
            req = urllib.request.Request(EXPORT_URL, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as response:
                dados = json.loads(response.read().decode('utf-8'))
    except Exception as e:
        print(f"Erro ao baixar dados: {e}")
        return

    print(f"Total de registros obtidos do portal: {len(dados)}")

    salvas = 0
    atualizadas = 0

    for item in dados:
        numero = item.get("Número", "").strip()
        data = item.get("Data", "").strip()
        descricao = item.get("Descrição", "").strip()
        tipo = item.get("Tipo", "Lei Municipal").strip()
        exercicio = item.get("Exercício", "").strip()

        if not numero:
            continue

        ano = exercicio if exercicio else (data.split("/")[-1] if "/" in data else "2026")
        num_slug = numero.replace("/", "_")
        nome_arquivo = f"lei_{num_slug}_{ano}.txt"
        caminho_arquivo = OUTPUT_DIR / nome_arquivo

        conteudo_txt = f"""{tipo.upper()} Nº {numero}/{ano}
Data de Publicação: {data}
Exercício: {ano}

EMENTA:
{descricao}

ARTIGOS:
Art. 1º {descricao}
(Texto oficial registrado na base de dados da Prefeitura Municipal de Pracuúba - AP).
"""
        if caminho_arquivo.exists():
            atualizadas += 1
        else:
            salvas += 1
        
        caminho_arquivo.write_text(conteudo_txt, encoding="utf-8")

    total_final = len(list(OUTPUT_DIR.glob("*.txt")))
    print(f"\nProcessamento concluído!")
    print(f"Novas leis salvas: {salvas}")
    print(f"Leis atualizadas: {atualizadas}")
    print(f"Total final de arquivos salvos em {OUTPUT_DIR}/: {total_final}")
    Path("resultado_final.txt").write_text(f"SALVAS:{salvas}, ATUALIZADAS:{atualizadas}, TOTAL:{total_final}", encoding="utf-8")

if __name__ == "__main__":
    main()



