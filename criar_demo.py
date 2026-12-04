import os
import shutil
from pathlib import Path

origem = Path(r"c:\Users\diasestelita\Desktop\fabrica_oficios")
destino = Path(r"c:\Users\diasestelita\Desktop\fabrica-documentos-demo")

print(f"Copiando de {origem} para {destino}...")

if destino.exists():
    shutil.rmtree(destino)

# Ignorar pastas e arquivos específicos na cópia
ignorados = {
    ".env",
    "dados",
    "pracuuba_semmatur",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".git"
}

def ignorar_func(dir_path, contents):
    ignorados_nesta_pasta = set()
    p = Path(dir_path)
    for item in contents:
        if item in ignorados:
            ignorados_nesta_pasta.add(item)
        # Se for dentro de clientes, ignorar pracuuba_semmatur
        if p.name == "clientes" and item == "pracuuba_semmatur":
            ignorados_nesta_pasta.add(item)
    return ignorados_nesta_pasta

shutil.copytree(origem, destino, ignore=ignorar_func)

print("Cópia concluída. Removendo extras se restaram...")
# Garantir remoção explícita de dados/, .env, clientes/pracuuba_semmatur
for p_rem in [
    destino / ".env",
    destino / "dados",
    destino / "clientes" / "pracuuba_semmatur",
    destino / ".pytest_cache",
    destino / ".venv"
]:
    if p_rem.is_file():
        p_rem.unlink()
        print(f"Removido arquivo: {p_rem}")
    elif p_rem.is_dir():
        shutil.rmtree(p_rem)
        print(f"Removida pasta: {p_rem}")

# Ajustar README.md para remover referências a pracuuba_semmatur
readme_path = destino / "README.md"
if readme_path.exists():
    texto_readme = readme_path.read_text(encoding="utf-8")
    texto_readme = texto_readme.replace("clientes/pracuuba_semmatur", "clientes/_modelo")
    texto_readme = texto_readme.replace("Vem cadastrado o cliente `pracuuba_semmatur`.", "Para cadastrar um cliente, copie `clientes/_modelo/` para `clientes/<novo_cliente>/`.")
    readme_path.write_text(texto_readme, encoding="utf-8")
    print("README.md atualizado.")

# Ajustar tests/test_fabrica.py para usar um cliente fictício criado dinamicamente ou _modelo em vez de pracuuba_semmatur
test_path = destino / "tests" / "test_fabrica.py"
if test_path.exists():
    conteudo_test = test_path.read_text(encoding="utf-8")
    
    # Vamos criar um cliente de teste fictício na pasta clientes/exemplo para os testes funcionarem com dados fictícios
    cliente_exemplo = destino / "clientes" / "exemplo"
    cliente_exemplo.mkdir(parents=True, exist_ok=True)
    (cliente_exemplo / "perfil.yaml").write_text('''nome: "Prefeitura de Exemplo"
perfil: municipal
tratamento: formal
estilo: simples
formato_identificacao: "{rotulo} Nº {numero}/{ano} - {sigla}"
digitos_numero: 3
sigla_orgao: "EXEMP"
orgao_linhas:
  - "MUNICÍPIO DE EXEMPLO"
  - "PREFEITURA MUNICIPAL DE EXEMPLO"
  - "SECRETARIA MUNICIPAL DE EXEMPLO"
rodape_contato: ""
brasao: ""
cidade_padrao: "Cidade Exemplo/EX"
signatarios:
  - nome: "Fulano de Tal"
    cargo: "Secretário Municipal de Exemplo"
    ato: "Decreto nº 001/2026"
''', encoding="utf-8")

    # Substituir pracuuba_semmatur por exemplo nos testes
    conteudo_test = conteudo_test.replace('"pracuuba_semmatur"', '"exemplo"')
    conteudo_test = conteudo_test.replace("dados_semmatur", "dados_exemplo")
    conteudo_test = conteudo_test.replace("Decreto nº 046/2025-GAB-PMP", "Decreto nº 001/2026")
    conteudo_test = conteudo_test.replace("Ofício Nº 008/2026 - SEMMATUR", "Ofício Nº 008/2026 - EXEMP")
    conteudo_test = conteudo_test.replace("Pracuúba, 30 de junho de 2026", "Cidade Exemplo, 30 de junho de 2026")
    conteudo_test = conteudo_test.replace("MUNICÍPIO DE PRACUÚBA", "MUNICÍPIO DE EXEMPLO")
    conteudo_test = conteudo_test.replace("SECRETARIA MUNICIPAL DE MEIO AMBIENTE E TURISMO - SEMMATUR", "SECRETARIA MUNICIPAL DE EXEMPLO")
    conteudo_test = conteudo_test.replace("Ilson Magave Ramos", "Fulano de Tal")
    
    test_path.write_text(conteudo_test, encoding="utf-8")
    print("tests/test_fabrica.py atualizado com dados fictícios.")

print("Processo de criação da demo concluído com sucesso em:", destino)
