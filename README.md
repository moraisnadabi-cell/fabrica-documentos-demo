# Fábrica de Documentos Oficiais

Gera **ofícios, requerimentos e relatórios** (PDF + DOCX editável) no padrão do Manual de Redação da Presidência,
com IA (Gemini) só para redigir o texto. Todo o resto é regra em código.

## Instalação (uma vez)
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
# edite o .env e coloque sua chave NOVA do Gemini
```

## Rodar
```bash
./rodar.sh                         # Linux/Mac: instala tudo sozinho na 1ª vez
streamlit run app.py               # alternativa manual (ou rodar.bat no Windows)
python -m pytest -q                # testes (não usam a internet nem a chave)
```

## Como funciona
```
Formulário → normalizador → validar_dados → Redator IA (JSON) → validar_saida
          → Revisor IA (avisos) → você revisa/edita → validar → PDF + DOCX
          → numeração sequencial + hash SHA-256 (histórico / verificação)
```
| Arquivo | Função |
|---|---|
| `app.py` | Interface (abas: Novo documento, Histórico, Relatórios, Verificar PDF) |
| `core/schemas.py` | Modelos de dados |
| `core/perfis.py` | Regras por tipo de cliente (federal, municipal, escola, empresa) |
| `core/clientes.py` | Lê `clientes/<cliente>/perfil.yaml` |
| `core/normalizador.py` | UF, acentos do timbre, data por extenso, vocativo, fecho |
| `core/prompts.py` | Prompts do redator e do revisor |
| `core/redator.py` | Chama o Gemini (com modelo reserva), valida e corrige sozinho |
| `core/revisor.py` | 2ª passada de IA (nunca bloqueia, só avisa) |
| `core/validador.py` | Regras que BLOQUEIAM a emissão |
| `core/render_pdf.py` / `render_docx.py` | Layout oficial |
| `core/numeracao.py` | Numeração por órgão/ano, histórico e verificação de PDF |
| `core/relatorios.py` | Relatórios gerenciais das emissões (filtros, resumo, CSV) |

## Correções desta versão (relatório de falhas do ofício SEMMATUR)
- **Assunto = Objetivo.** Em ofício e requerimento o assunto é o campo "Objetivo" copiado pelo código
  (só sem o ponto final). A IA não resume mais, e o limite de 15 palavras não vale para essa cópia.
- **Sem "enfeites".** Prompt proíbe conceitos não informados (ex.: "segurança pública") e o código confere
  (`validar_fidelidade`): termo jurídico novo, lei/decreto/artigo fora da base legal e troca de letra
  em termo informado (poste → posto). A IA é mandada reescrever; se persistir, vira **aviso** e não trava a emissão.
- **Ato de nomeação.** Decretos do tipo `-GAB-` (ou com "nomeação") saem da base legal e são impressos
  abaixo do cargo do signatário, nunca no corpo. Pode vir do `perfil.yaml` (`ato:`) ou do campo da barra lateral.
- **Revisor IA** agora recebe remetente, destinatário e signatário (antes acusava "CEA Equatorial" como dado inventado).
- **Tratamento `formal`** (Excelentíssimo Senhor / Vossa Senhoria) e **estilo `simples`** (modelo da prefeitura:
  `Ofício Nº 008/2026 - SEMMATUR`, data sem UF, sem vocativo). Configuráveis por cliente; ver `clientes/_modelo`.
- Nome do destinatário deixou de ser obrigatório no ofício (o modelo oficial endereça só pelo cargo).
- `requirements.txt` agora inclui `pyyaml` e `python-docx` (faltavam e o app não abria em máquina limpa).

## Cadastrar um cliente
Para cadastrar um cliente, copie `clientes/_modelo/` para `clientes/<novo_cliente>/`. Para outros, copie `clientes/_modelo/` para `clientes/<novo_cliente>/`, preencha o
`perfil.yaml` (timbre, sigla, rodapé, signatários autorizados) e coloque o brasão na pasta.
Se a lista de signatários estiver preenchida, só eles podem assinar.

## Tipos de documento
| Tipo | O que a IA escreve | O que o código monta |
|---|---|---|
| Ofício | assunto + 2 a 5 parágrafos | número/sigla, data, endereçamento, vocativo, fecho, assinatura |
| Requerimento | assunto + 2 a 4 parágrafos (termina no "Diante do exposto, requer…") | endereçamento, título, abertura com a qualificação do requerente, "Nestes termos, pede deferimento.", data, assinatura. Timbre é opcional (serve a cidadão) |
| Relatório | título + 3 a 8 seções (Introdução … Conclusão) | timbre, identificação (unidade, período, responsável), numeração das seções, data, assinatura |

A aba **Relatórios** mostra totais por tipo, cliente e mês, com filtros, e exporta CSV para o Excel.

## Regras aplicadas
- Tratamento só "Senhor/Senhora + cargo" (proíbe Doutor, Vossa Excelência...) nos perfis
  federal, municipal e escola. O Decreto 9.758/2019 obriga a esfera federal; para os
  demais é o padrão adotado aqui. Mude em `core/perfis.py` se um cliente exigir outro.
- Fecho: "Respeitosamente," para autoridade superior; "Atenciosamente," nos demais casos.
- Dado faltando vira `[INFORMAR: ...]` e bloqueia a emissão. A IA não inventa lei, valor, número ou prazo; só cita lei escrita no campo "Base legal".
- No relatório, números e datas só aparecem se você os informou em "Dados e atividades".
- A correção automática de acentos no timbre é parcial: confira o cabeçalho.
- O PDF gerado deve receber assinatura digital (gov.br / ICP-Brasil) para ter validade formal.
- Este sistema não substitui revisão jurídica quando o ofício tiver efeito legal.

## Segurança
- Nunca coloque a chave no código nem envie o `.env` a ninguém. Revogue chaves já expostas.
- A pasta `dados/` (histórico) e o `.env` estão no `.gitignore`.
