"""Testes. Todos os nomes e dados abaixo são fictícios e usados só aqui."""

import io
import json
import subprocess
from datetime import date

import pytest
import yaml

from core import normalizador as nz
from core.clientes import carregar_cliente, listar_clientes
from core.numeracao import emitir, listar_emissoes, proximo_numero, verificar_pdf
from core.redator import ErroRedacao, gerar_texto
from core.relatorios import csv_bytes, filtrar, resumo
from core.render_docx import gerar_docx
from core.render_pdf import gerar_pdf
from core.revisor import revisar
from core.schemas import DadosOficio, SaidaRedator, Secao, secoes_para_texto, texto_para_secoes
from core.validador import validar_dados, validar_saida


def dados(**kw):
    base = dict(
        tipo="oficio", perfil="escola",
        orgao_linhas=["Estado de Teste", "MUNICIPIO DE TESTE"],
        sigla_orgao="semed", numero=1, ano=2026, data_emissao=date(2026, 11, 4),
        cidade="Teste-Ap",
        destinatario_nome="FULANO DE TAL", destinatario_cargo="Secretário Municipal de Educação",
        signatario_nome="BELTRANA DE TAL", signatario_cargo="Diretora",
        objetivo="Solicitar apoio para campanha de doação de brinquedos",
        pedido="Apoiar a divulgação",
    )
    base.update(kw)
    return nz.normalizar(DadosOficio(**base))


def dados_req(**kw):
    base = dict(
        tipo="requerimento", orgao_linhas=[], destinatario_nome="",
        destinatario_cargo="Secretário Municipal de Educação", destinatario_orgao="Secretaria Municipal de Educação",
        signatario_nome="CICLANO DE TAL", signatario_cargo="",
        qualificacao="brasileiro, solteiro, estudante, CPF 000.000.000-00",
        objetivo="Solicitar segunda via de histórico escolar",
    )
    base.update(kw)
    return dados(**base)


def dados_rel(**kw):
    base = dict(
        tipo="relatorio", destinatario_nome="", destinatario_cargo="",
        periodo="2º bimestre de 2026", unidade="Escola Teste",
        objetivo="Relatar as atividades pedagógicas do bimestre",
        fatos="Foram realizadas 3 oficinas de leitura com 40 alunos.",
    )
    base.update(kw)
    return dados(**base)


def llm_oficio(assunto="Solicitação de apoio à campanha de doação de brinquedos", pendencias=()):
    def _llm(system, prompt):
        return json.dumps({
            "assunto": assunto,
            "paragrafos": ["A escola solicita apoio à campanha.", "Pedimos a divulgação da campanha."],
            "pendencias": list(pendencias),
        }, ensure_ascii=False)
    return _llm


def llm_req(system, prompt):
    return json.dumps({
        "assunto": "Solicitação de segunda via de histórico escolar",
        "paragrafos": ["O requerente concluiu o ensino fundamental na referida unidade e necessita do documento.",
                       "Diante do exposto, requer a emissão da segunda via do histórico escolar."],
        "pendencias": [],
    }, ensure_ascii=False)


def llm_rel(system, prompt):
    return json.dumps({
        "assunto": "Relatório de atividades pedagógicas do segundo bimestre",
        "secoes": [
            {"titulo": "Introdução", "texto": "Este relatório trata das atividades pedagógicas do 2º bimestre de 2026."},
            {"titulo": "Atividades realizadas", "texto": "Foram realizadas 3 oficinas de leitura com 40 alunos.\n\nAs oficinas ocorreram na biblioteca."},
            {"titulo": "Conclusão", "texto": "As atividades cumpriram a finalidade prevista para o período."},
        ],
        "pendencias": [],
    }, ensure_ascii=False)


def texto_pdf(pdf: bytes, tmp_path):
    f = tmp_path / "o.pdf"
    f.write_bytes(pdf)
    return subprocess.run(["pdftotext", "-layout", str(f), "-"], capture_output=True, text=True).stdout


# ---------------------------------------------------------------- ofício
def test_doutor_rejeitado():
    assert any("Tratamento não permitido" in e for e in validar_dados(dados(destinatario_cargo="Doutor")))


def test_assunto_diferente_do_objetivo_gera_aviso():
    s = SaidaRedator(assunto="Reparo urgente na iluminação da praça central", paragrafos=["Um.", "Dois."])
    assert validar_saida(dados(), s)[1]


def test_assunto_coerente_sem_aviso():
    assert gerar_texto(dados(), llm=llm_oficio())[1] == []


def test_pendencia_bloqueia():
    with pytest.raises(ErroRedacao) as e:
        gerar_texto(dados(), llm=llm_oficio(pendencias=["prazo"]))
    assert any("pendentes" in x for x in e.value.erros)


def test_ia_com_tratamento_proibido_e_barrada():
    def ruim(system, prompt):
        return json.dumps({"assunto": "Apoio à campanha de doação de brinquedos",
                           "paragrafos": ["Prezado Doutor, solicitamos.", "Aguardamos."], "pendencias": []},
                          ensure_ascii=False)
    with pytest.raises(ErroRedacao):
        gerar_texto(dados(), llm=ruim, max_tentativas=2)


def test_ia_corrige_na_segunda_tentativa():
    chamadas = []
    def llm(system, prompt):
        chamadas.append(prompt)
        return "isto não é json" if len(chamadas) == 1 else llm_oficio()(system, prompt)
    gerar_texto(dados(), llm=llm)
    assert len(chamadas) == 2 and "JSON inválido" in chamadas[1]


def test_normalizacao():
    d = dados()
    assert (d.cidade, d.uf) == ("Teste", "AP")
    assert d.orgao_linhas[1] == "MUNICÍPIO DE TESTE"
    assert d.signatario_nome == "Beltrana de Tal"
    assert nz.identificacao(d) == "Ofício nº 01/2026/SEMED"
    assert nz.data_por_extenso(date(2026, 11, 1)) == "1º de novembro de 2026"
    assert nz.vocativo(d) == "Senhor Secretário,"
    assert nz.fecho(dados(hierarquia="superior")) == "Respeitosamente,"


def test_pdf_oficio_uma_pagina(tmp_path):
    d = dados()
    s, _ = gerar_texto(d, llm=llm_oficio())
    txt = texto_pdf(gerar_pdf(d, s), tmp_path)
    assert "Ofício nº 01/2026/SEMED" in txt and "Teste/AP, 4 de novembro de 2026." in txt
    assert "Senhor Secretário," in txt and "Página 1" not in txt and "Doutor" not in txt


def test_pdf_duas_paginas_numera_so_a_segunda(tmp_path):
    s = SaidaRedator(assunto="Apoio à campanha de doação de brinquedos",
                     paragrafos=["Parágrafo extenso " + ("texto institucional " * 60)] * 5)
    txt = texto_pdf(gerar_pdf(dados(), s), tmp_path)
    assert "Página 2" in txt and "Página 1" not in txt


# ----------------------------------------------------------- requerimento
def test_requerimento_validacao():
    assert validar_dados(dados_req()) == []
    erros = validar_dados(dados_req(qualificacao=""))
    assert any("Qualificação" in e for e in erros)
    assert any("Tratamento" in e for e in validar_dados(dados_req(destinatario_cargo="Doutor")))


def test_requerimento_pdf_e_docx(tmp_path):
    from docx import Document
    d = dados_req()
    s, _ = gerar_texto(d, llm=llm_req)
    txt = texto_pdf(gerar_pdf(d, s), tmp_path)
    assert "REQUERIMENTO" in txt
    assert "CICLANO DE TAL, brasileiro, solteiro, estudante, CPF 000.000.000-00, vem, respeitosamente" in txt.replace("\n", " ").replace("  ", " ")
    assert "Nestes termos, pede deferimento." in txt and "Teste/AP, 4 de novembro de 2026." in txt
    f = tmp_path / "r.docx"
    f.write_bytes(gerar_docx(d, s))
    corpo = "\n".join(p.text for p in Document(str(f)).paragraphs)
    assert "REQUERIMENTO" in corpo and "Nestes termos, pede deferimento." in corpo


def test_requerimento_nao_exige_signatario_autorizado():
    from core.clientes import Signatario
    assert validar_dados(dados_req(), [Signatario(nome="Outra Pessoa", cargo="Diretora")]) == []


# --------------------------------------------------------------- relatório
def test_relatorio_validacao():
    assert validar_dados(dados_rel()) == []
    assert any("Período" in e for e in validar_dados(dados_rel(periodo="")))
    assert any("Fatos" in e for e in validar_dados(dados_rel(fatos="")))


def test_relatorio_estrutura_exigida():
    d = dados_rel()
    ruim = SaidaRedator(assunto="Relatório de atividades", secoes=[
        Secao(titulo="Atividades", texto="x"), Secao(titulo="Resultados", texto="y"),
        Secao(titulo="Outras", texto="z")])
    erros, _ = validar_saida(d, ruim)
    assert any("Introdução" in e for e in erros) and any("Conclusão" in e for e in erros)
    pouco = SaidaRedator(assunto="Relatório de atividades", secoes=[Secao(titulo="Introdução", texto="x")])
    assert any("3 a 8" in e for e in validar_saida(d, pouco)[0])


def test_relatorio_pdf_e_docx(tmp_path):
    from docx import Document
    d = dados_rel()
    s, _ = gerar_texto(d, llm=llm_rel)
    txt = texto_pdf(gerar_pdf(d, s), tmp_path)
    assert "RELATÓRIO DE ATIVIDADES PEDAGÓGICAS DO SEGUNDO BIMESTRE" in txt
    assert "Relatório nº 01/2026/SEMED" in txt and "Período:" in txt and "2º bimestre de 2026" in txt
    assert "1. Introdução" in txt and "3. Conclusão" in txt
    f = tmp_path / "rel.docx"
    f.write_bytes(gerar_docx(d, s))
    corpo = "\n".join(p.text for p in Document(str(f)).paragraphs)
    assert "1. Introdução" in corpo and "3. Conclusão" in corpo


def test_secoes_ida_e_volta():
    secs = [Secao(titulo="Introdução", texto="a\n\nb"), Secao(titulo="Conclusão", texto="c")]
    assert texto_para_secoes(secoes_para_texto(secs)) == secs


# -------------------------------------------------- clientes e revisor
def test_cliente_modelo_em_branco_e_novo_cliente(tmp_path):
    base = tmp_path / "clientes"
    (base / "_modelo").mkdir(parents=True)
    (base / "_modelo" / "perfil.yaml").write_text("nome: ''\n", encoding="utf-8")
    (base / "acme").mkdir()
    from PIL import Image
    Image.new("RGB", (4, 4)).save(base / "acme" / "logo.png")
    (base / "acme" / "perfil.yaml").write_text(yaml.safe_dump({
        "nome": "Acme Teste", "perfil": "empresa", "sigla_orgao": "ACM", "brasao": "logo.png",
        "signatarios": [{"nome": "Fulano", "cargo": "Diretor"}]}), encoding="utf-8")
    assert listar_clientes(base) == ["acme"]  # _modelo é ignorado
    c = carregar_cliente("acme", base)
    assert c.perfil == "empresa" and c.brasao_bytes(base) and c.signatarios[0].cargo == "Diretor"


def test_modelo_nao_e_listado_como_cliente():
    assert "_modelo" not in listar_clientes()


def test_signatario_nao_autorizado_e_barrado():
    from core.clientes import Signatario
    aut = [Signatario(nome="Beltrana de Tal", cargo="Diretora")]
    assert not any("autorizado" in e for e in validar_dados(dados(), aut))
    assert any("autorizado" in e for e in validar_dados(dados(signatario_nome="Outro Nome"), aut))


def test_revisor_aprova_reprova_e_falha_sem_bloquear():
    d = dados()
    s, _ = gerar_texto(d, llm=llm_oficio())
    assert revisar(d, s, llm=lambda a, b: '{"aprovado": true, "problemas": []}') == []
    assert revisar(d, s, llm=lambda a, b: '{"aprovado": false, "problemas": ["cita lei inexistente"]}') == [
        "Revisão por IA: cita lei inexistente"]
    def quebra(a, b):
        raise RuntimeError("fora do ar")
    assert "indisponível" in revisar(d, s, llm=quebra)[0]


# ------------------------------------------------ numeração e relatórios
def test_numeracao_por_tipo(tmp_path):
    db = tmp_path / "r.db"
    assert proximo_numero("SEMED", 2026, db) == 1
    assert emitir("SEMED", 2026, b"a", "x", "y", db=db) == 1
    assert emitir("SEMED", 2026, b"b", "x", "y", db=db) == 2
    assert proximo_numero("SEMED", 2026, db) == 3
    assert proximo_numero("SEMED", 2026, db, tipo="relatorio") == 1  # sequência própria
    assert proximo_numero("OUTRO", 2026, db) == 1


def test_verificacao_de_autenticidade(tmp_path):
    db = tmp_path / "r.db"
    emitir("SEMED", 2026, b"pdf-original", "Assunto", "Fulano", db=db, cliente="x")
    assert verificar_pdf(b"pdf-original", db)["numero"] == 1
    assert verificar_pdf(b"pdf-adulterado", db) is None



def test_buscar_artigos_legislacao():
    from core.legislacao import buscar_artigos, _normalizar_palavra, _normalizar_texto
    assert _normalizar_palavra("diarias") == "diaria"
    assert _normalizar_palavra("passagens") == "passagem"
    assert _normalizar_palavra("agricultores") == "agricultor"
    assert _normalizar_palavra("lei") == "lei"

    resultados = buscar_artigos("diarias e passagens")
    assert isinstance(resultados, list)
    if resultados:
        assert any("diária" in art.get('texto', '').lower() or "diária" in art.get('ementa', '').lower() or "passagem" in art.get('texto', '').lower() or "passagem" in art.get('ementa', '').lower() for art in resultados)

    res_eca = buscar_artigos("conselho tutelar faltas escola")
    assert isinstance(res_eca, list)
    assert len(res_eca) > 0

    res_edu = buscar_artigos("aluno", area="Educação")
    assert isinstance(res_edu, list)

    # Empty query should return first items up to limit
    vazio = buscar_artigos("", limite=4)
    assert len(vazio) <= 4


def test_relatorios_gerenciais(tmp_path):
    db = tmp_path / "r.db"
    emitir("A", 2026, b"1", "Assunto um", "Dest", db=db, cliente="c1", tipo="oficio")
    emitir("A", 2026, b"2", "Assunto dois", "Dest", db=db, cliente="c1", tipo="relatorio")
    emitir("B", 2026, b"3", "Assunto três", "Dest", db=db, cliente="c2", tipo="oficio")
    todos = listar_emissoes(db=db)
    assert len(filtrar(todos, cliente="c1")) == 2
    assert len(filtrar(todos, tipo="oficio")) == 2
    assert filtrar(todos, de=date(2999, 1, 1)) == []
    r = resumo(todos)
    assert r["total"] == 3 and r["por_tipo"] == {"Ofício": 2, "Relatório": 1}
    assert r["por_cliente"] == {"c1": 2, "c2": 1}
    linhas = csv_bytes(todos).decode("utf-8-sig").splitlines()
    assert linhas[0].startswith("emitido_em;tipo;") and len(linhas) == 4


# ------------------------------------------- regressão: ofício SEMMATUR / CEA
OBJ_POSTE = (
    "Solicitação urgente de substituição de poste de alta tensão em área de banho "
    "(Balneário do Henrique – BR-156)"
)


def dados_exemplo(**kw):
    cli = carregar_cliente("exemplo")
    sig = cli.signatarios[0]
    base = dict(
        tipo="oficio", perfil=cli.perfil, tratamento=cli.tratamento, estilo=cli.estilo,
        formato_identificacao=cli.formato_identificacao, digitos_numero=cli.digitos_numero,
        orgao_linhas=cli.orgao_linhas, sigla_orgao=cli.sigla_orgao, numero=8, ano=2026,
        data_emissao=date(2026, 6, 30), cidade=cli.cidade_padrao,
        destinatario_cargo="Gerente de Operações da CEA Equatorial",
        destinatario_orgao="Concessionária de Saneamento e Energia do Amapá",
        signatario_nome=sig.nome, signatario_cargo=sig.cargo,
        objetivo=OBJ_POSTE + ".",
        fatos=("Poste de alta tensão da concessionária, no Balneário do Henrique, BR-156, severamente "
               "inclinado, com risco iminente de queda dentro da água. Área tradicional de banho, com "
               "intensa frequência de banhistas. Fotos em anexo."),
        pedido="Substituição imediata do poste", base_legal="Decreto nº 001/2026",
    )
    base.update(kw)
    return nz.normalizar(DadosOficio(**base))


def llm_poste(assunto="Solicitação urgente de substituição de posto de alta tensão em balneário",
              extra=""):
    def _llm(system, prompt):
        return json.dumps({
            "assunto": assunto,
            "paragrafos": [
                "Cumprimentando-o cordialmente, dirijo-me a Vossa Senhoria para manifestar a preocupação "
                "desta Secretaria com um poste de alta tensão no Balneário do Henrique, na BR-156.",
                "A estrutura encontra-se severamente inclinada, com risco iminente de queda dentro da água. "
                "Fotos em anexo. A área é tradicional de banho, com intensa frequência de banhistas." + extra,
                "Solicitamos a substituição imediata do referido poste.",
            ],
            "pendencias": [],
        }, ensure_ascii=False)
    return _llm


def test_assunto_e_copia_fiel_do_objetivo_mesmo_com_mais_de_15_palavras():
    d = dados_exemplo()
    s, avisos = gerar_texto(d, llm=llm_poste())
    assert s.assunto == OBJ_POSTE          # sem ponto final, sem "posto", sem cortes
    assert len(s.assunto.split()) > 15
    assert "posto" not in s.assunto and "BR-156" in s.assunto and "área de banho" in s.assunto
    assert not any("15 palavras" in a for a in avisos)


def test_ato_de_nomeacao_sai_da_base_legal():
    d = dados_exemplo()
    assert d.base_legal == ""
    assert d.signatario_ato == "Decreto nº 001/2026"
    d2 = dados_exemplo(base_legal="Lei nº 9.605/1998; Decreto nº 001/2026")
    assert d2.base_legal == "Lei nº 9.605/1998" and d2.signatario_ato.startswith("Decreto")


def test_termo_juridico_inventado_e_corrigido_ou_avisado():
    d = dados_exemplo()
    ruim = llm_poste(extra=" A medida visa à segurança pública.")
    chamadas = []
    def llm(system, prompt):
        chamadas.append(prompt)
        return ruim(system, prompt) if len(chamadas) == 1 else llm_poste()(system, prompt)
    s, _ = gerar_texto(d, llm=llm)
    assert len(chamadas) == 2 and "segurança pública" in chamadas[1]
    assert "segurança pública" not in " ".join(s.paragrafos)


def test_fidelidade_persistente_nao_trava_a_emissao():
    d = dados_exemplo()
    s, avisos = gerar_texto(d, llm=llm_poste(extra=" Trata-se de segurança pública."))
    assert any("segurança pública" in a for a in avisos)   # vira aviso, não bloqueio
    assert s.assunto == OBJ_POSTE


def test_decreto_de_nomeacao_citado_no_texto_e_detectado():
    from core.validador import validar_fidelidade
    d = dados_exemplo()
    s = SaidaRedator(assunto=OBJ_POSTE, paragrafos=["Fatos.", "Conforme o Decreto nº 001/2026, frequentam banhistas."])
    assert any("001/2026" in p for p in validar_fidelidade(d, s))


def test_troca_poste_por_posto_gera_aviso():
    from core.validador import validar_fidelidade
    d = dados_exemplo()
    s = SaidaRedator(assunto=OBJ_POSTE, paragrafos=["O posto de alta tensão está inclinado.", "Solicitamos providências."])
    assert any("posto" in p and "poste" in p for p in validar_fidelidade(d, s))


def test_texto_fiel_nao_gera_problema_de_fidelidade():
    from core.validador import validar_fidelidade
    d = dados_exemplo()
    s, _ = gerar_texto(d, llm=llm_poste())
    assert validar_fidelidade(d, s) == []


def test_tratamento_formal_permite_vossa_senhoria_e_decreto_nao():
    assert validar_dados(dados_exemplo()) == []
    assert any("Tratamento" in e for e in validar_dados(dados_exemplo(tratamento="decreto_9758", pedido="Pedido a Vossa Senhoria")))


def test_pdf_do_modelo_oficial_da_prefeitura(tmp_path):
    d = dados_exemplo()
    s, _ = gerar_texto(d, llm=llm_poste())
    txt = texto_pdf(gerar_pdf(d, s), tmp_path)
    plano = " ".join(txt.split())
    assert "Ofício Nº 008/2026 - EXEMP" in plano
    assert "Cidade Exemplo, 30 de junho de 2026" in plano and "Pracuúba/AP" not in plano
    assert "Ao Excelentíssimo Senhor" in plano
    assert "Assunto: " + OBJ_POSTE in plano
    assert "MUNICÍPIO DE EXEMPLO" in plano and "SECRETARIA MUNICIPAL DE EXEMPLO" in plano
    assert "Senhor Gerente," not in plano            # o modelo não tem vocativo
    assert "Atenciosamente," in plano
    # o decreto sai depois do cargo do signatário, não dentro do texto
    assert plano.rindex("Decreto nº 001/2026") > plano.index("Secretário Municipal de Exemplo")
    assert plano.count("Decreto nº 001/2026") == 1


def test_docx_do_modelo_oficial(tmp_path):
    from docx import Document
    d = dados_exemplo()
    s, _ = gerar_texto(d, llm=llm_poste())
    f = tmp_path / "o.docx"
    f.write_bytes(gerar_docx(d, s))
    paras = [p.text for p in Document(str(f)).paragraphs]
    assert paras[-1] == "Decreto nº 001/2026"
    assert any(p.startswith("Assunto: ") and p.endswith("BR-156)") for p in paras)
    assert "Senhor Gerente," not in paras


def test_revisor_recebe_destinatario_e_signatario():
    from core.prompts import montar_prompt_revisor
    d = dados_exemplo()
    s, _ = gerar_texto(d, llm=llm_poste())
    p = montar_prompt_revisor(d, s)
    assert "CEA Equatorial" in p and "Fulano de Tal" in p


def test_requirements_tem_todas_as_dependencias():
    from pathlib import Path
    req = (Path(__file__).resolve().parent.parent / "requirements.txt").read_text().lower()
    for pacote in ("streamlit", "google-genai", "pydantic", "pyyaml", "python-docx", "reportlab", "pillow", "python-dotenv"):
        assert pacote in req
