"""Fábrica de Documentos Oficiais — interface Streamlit.

Gera ofícios, requerimentos e relatórios (PDF + DOCX) e mostra relatórios
gerenciais das emissões.  Execute com:  streamlit run app.py
"""

import os
from datetime import date
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from core import normalizador as nz
from core.clientes import carregar_cliente, listar_clientes
from core.numeracao import emitir, listar_emissoes, proximo_numero, verificar_pdf
from core.perfis import PERFIS
from core.redator import ErroRedacao, gerar_texto
from core.relatorios import csv_bytes, filtrar, resumo
from core.render_docx import gerar_docx
from core.render_pdf import FAMILIAS, gerar_pdf
from core.revisor import revisar
from core.schemas import (
    ROTULO_TIPO, TIPOS, DadosOficio, SaidaRedator, secoes_para_texto, texto_para_secoes, AnexoImagem,
)
from core.validador import validar_dados, validar_fidelidade, validar_saida

load_dotenv()
DB = Path(__file__).parent / "dados" / "registro.db"

st.set_page_config(page_title="Fábrica de Documentos Oficiais", layout="wide")

if not os.getenv("GEMINI_API_KEY"):
    st.error("Chave da API Gemini não encontrada. Crie o arquivo .env com GEMINI_API_KEY=...")
    st.stop()

for chave, padrao in {"pdf": None, "docx": None, "nome_base": "", "avisos": []}.items():
    st.session_state.setdefault(chave, padrao)

# ------------------------------------------------------------------ SIDEBAR
sb = st.sidebar
sb.header("📑 Documento")
tipo = sb.radio("Tipo", TIPOS, format_func=lambda t: ROTULO_TIPO[t])

sb.header("🏢 Cliente")
slugs = [""] + listar_clientes()
slug = sb.selectbox(
    "Cliente cadastrado", slugs,
    format_func=lambda s: "(preencher manualmente)" if not s else carregar_cliente(s).nome or s,
)
cli = carregar_cliente(slug) if slug else None
ks = f"{slug or 'manual'}_{tipo}"  # trocar cliente/tipo recarrega os campos

perfis = list(PERFIS)
perfil = sb.selectbox(
    "Tipo de cliente", perfis, format_func=lambda k: PERFIS[k]["rotulo"],
    index=perfis.index(cli.perfil) if cli else 1, key=f"perfil_{ks}",
)
ROT_TRAT = {
    "": "Padrão do tipo de cliente",
    "decreto_9758": "Senhor + cargo (Decreto 9.758/2019)",
    "cortes": "Cortês",
    "formal": "Formal (Excelentíssimo Senhor / Vossa Senhoria)",
}
tratamento = sb.selectbox(
    "Tratamento do destinatário", list(ROT_TRAT), format_func=lambda k: ROT_TRAT[k],
    index=list(ROT_TRAT).index(cli.tratamento) if cli else 0, key=f"trat_{ks}",
)
obrig_timbre = "" if tipo != "requerimento" else " (opcional)"
linhas_padrao = (cli.orgao_linhas if cli else []) + [""] * 4

with sb.expander("⚙️ Configurar timbre e dados fixos"):
    linhas = [
        sb.text_input(f"Timbre — linha {i + 1}{obrig_timbre if i == 0 else ''}", linhas_padrao[i], key=f"l{i}_{ks}")
        for i in range(4)
    ]
    sigla = sb.text_input("Sigla do órgão (entra no número)", cli.sigla_orgao if cli else "", key=f"sigla_{ks}")
    contato = sb.text_input("Rodapé: endereço/telefone/e-mail", cli.rodape_contato if cli else "", key=f"contato_{ks}")

sig_ato = ""
if tipo == "requerimento":
    sb.header("✍️ Requerente")
    sig_nome = sb.text_input("Nome completo do requerente", placeholder="Ex.: João da Silva", key=f"signome_{ks}")
    sig_cargo = sb.text_input("Cargo/função (opcional)", placeholder="Ex.: Servidor Público", key=f"sigcargo_{ks}")
else:
    sb.header("✍️ Signatário" if tipo == "oficio" else "✍️ Responsável")
    if cli and cli.signatarios:
        opc = [f"{s.nome} — {s.cargo}" for s in cli.signatarios]
        escolhido = cli.signatarios[opc.index(sb.selectbox("Quem assina", opc, key=f"sig_{ks}"))]
        sig_nome, sig_cargo = escolhido.nome, escolhido.cargo
        sig_ato = sb.text_input("Ato de nomeação (sai abaixo do cargo)", escolhido.ato, key=f"sigato_{ks}_{escolhido.nome}", placeholder="Ex.: Decreto nº 046/2025-GAB-PMP")
    else:
        sig_nome = sb.text_input("Nome", placeholder="Ex.: João da Silva", key=f"signome_{ks}")
        sig_cargo = sb.text_input("Cargo", placeholder="Ex.: Diretor Escolar", key=f"sigcargo_{ks}")
        sig_ato = sb.text_input(
            "Ato de nomeação (opcional, sai abaixo do cargo)", key=f"sigato_{ks}",
            placeholder="Ex.: Decreto nº 046/2025-GAB-PMP",
            help="Ex.: Decreto nº 046/2025-GAB-PMP. Fica fora do texto redigido pela IA.",
        )

sb.header("⚙️ Opções")
usar_revisor = sb.checkbox("Revisão por IA (2ª passada)", value=False)
with sb.expander("📐 Layout (padrão do Manual já aplicado)"):
    fonte = st.selectbox("Fonte do PDF", list(FAMILIAS), index=0)
    tamanho = st.slider("Tamanho da fonte", 10, 14, 12)
    brasao_cm = st.slider("Largura do brasão (cm)", 1.5, 3.5, 2.2, 0.1)
    m_esq = st.slider("Margem esquerda (cm)", 2.0, 4.0, 3.0, 0.5)
    m_dir = st.slider("Margem direita (cm)", 1.0, 3.0, 1.5, 0.5)
    m_sup = st.slider("Margem superior (cm)", 1.0, 4.0, 2.0, 0.5)

# --------------------------------------------------------------------- ABAS
st.title("🏛️ Fábrica de Documentos Oficiais")
aba_novo, aba_hist, aba_rel, aba_ver = st.tabs(
    ["📄 Novo documento", "🗂️ Histórico", "📊 Relatórios", "🔎 Verificar PDF"]
)

with aba_novo:
    col1, col2 = st.columns(2)

    with col1:
        st.header(f"📋 Dados — {ROTULO_TIPO[tipo]}")
        arq = st.file_uploader("Brasão / logo (substitui o do cliente)", type=["png", "jpg", "jpeg"])
        brasao = arq.getvalue() if arq is not None else (cli.brasao_bytes() if cli else None)
        if brasao:
            st.image(brasao, width=90, caption="Brasão ativo")

        data_emissao = st.date_input("Data do documento", value=date.today(), format="DD/MM/YYYY")
        numero = st.number_input(
            "Número (sugerido pela sequência do órgão)" if tipo != "requerimento" else "Nº de registro interno (não impresso)",
            min_value=1, step=1,
            value=proximo_numero(sigla.strip().upper(), data_emissao.year, DB, tipo),
        )
        cidade_uf = st.text_input(
            "Cidade/UF do documento", cli.cidade_padrao if cli else "", key=f"cidade_{ks}",
            help="Ex.: Macapá/AP. Vai na data e no endereçamento.",
        )

        dest_nome = dest_cargo = dest_orgao = ""
        dest_genero, hierarquia = "M", "igual"
        if tipo in ("oficio", "requerimento"):
            st.subheader("Destinatário")
            dest_nome = st.text_input("Nome" + (" (opcional)" if tipo == "requerimento" else ""))
            dest_cargo = st.text_input("Cargo (ex.: Secretário Municipal de Obras)")
            dest_orgao = st.text_input("Órgão/Entidade" + (" (obrigatório)" if tipo == "requerimento" else " (opcional)"))
            c_a, c_b = st.columns(2)
            dest_genero = c_a.radio(
                "Tratamento", ["M", "F"], format_func=lambda g: "Senhor" if g == "M" else "Senhora", horizontal=True
            )
            if tipo == "oficio":
                hierarquia = c_b.selectbox(
                    "O destinatário é…", ["igual", "superior", "inferior"],
                    format_func=lambda h: {"igual": "mesma hierarquia", "superior": "autoridade superior",
                                           "inferior": "hierarquia inferior"}[h],
                )

        qualificacao = periodo = unidade = pedido = prazo = ""
        if tipo == "requerimento":
            st.subheader("Requerente")
            qualificacao = st.text_area(
                "Qualificação (nacionalidade, estado civil, profissão, documento, endereço…)", height=80,
                help="Escreva só o que o órgão exige. Esse texto vai impresso no documento.",
            )
        if tipo == "relatorio":
            st.subheader("Identificação do relatório")
            periodo = st.text_input("Período (ex.: 2º bimestre de 2026)")
            unidade = st.text_input("Unidade/setor (opcional)")

        st.subheader("Conteúdo")
        objetivo = st.text_input(
            {"oficio": "Objetivo (o assunto sai daqui)", "requerimento": "O que se requer (o assunto sai daqui)",
             "relatorio": "Finalidade do relatório"}[tipo]
        )
        fatos = st.text_area(
            "Dados e atividades que o relatório deve conter (números, datas, nomes)" if tipo == "relatorio"
            else "Fatos e contexto (só o que for verdadeiro; a IA não inventa)", height=130,
        )
        arquivos_anexos = st.file_uploader("Fotos (opcional)", type=["png", "jpg", "jpeg"], accept_multiple_files=True)
        anexos_processados = []
        if arquivos_anexos:
            for i, arq in enumerate(arquivos_anexos):
                legenda = st.text_input(f"Legenda da foto {i+1}:", key=f"leg_{i}")
                anexos_processados.append(AnexoImagem(bytes=arq.getvalue(), legenda=legenda))
        
        if tipo != "relatorio":
            pedido = st.text_input("Pedido detalhado / providência esperada (opcional)")
            prazo = st.text_input("Prazo (opcional)")
        base_legal = st.text_input(
            "Base legal que pode ser citada (opcional)",
            help="Só leis/atos escritos aqui poderão aparecer no texto. Atos de nomeação (ex.: decreto -GAB-) vão abaixo da assinatura automaticamente.",
        )

        with st.expander("📚 Consultar leis cadastradas na base (Municipal / Estadual / Federal)"):
            from core.legislacao import buscar_artigos
            sugestao_busca = f"{objetivo} {fatos}".strip()

            col_esf, col_area = st.columns(2)
            esferas_opts = ["Todas", "Municipal", "Estadual", "Federal"]
            esfera_sel = col_esf.selectbox("Esfera", esferas_opts, key=f"esfera_leg_{ks}")

            areas_opts = ["Todas", "Educação", "Meio Ambiente / Rural", "Saúde", "Administração / Geral"]
            identificador_cliente = f"{slug} {sigla} {perfil}".lower()
            default_area_idx = 0
            if perfil == "escola" or any(k in identificador_cliente for k in ["escola", "educacao", "semed", "ensino"]):
                default_area_idx = areas_opts.index("Educação")
            elif any(k in identificador_cliente for k in ["semmatur", "ambiental", "rural", "agricultura"]):
                default_area_idx = areas_opts.index("Meio Ambiente / Rural")
            elif any(k in identificador_cliente for k in ["saude", "hospital"]):
                default_area_idx = areas_opts.index("Saúde")

            area_sel = col_area.selectbox("Área temática", areas_opts, index=default_area_idx, key=f"area_leg_{ks}")

            termo_busca = st.text_input("Filtrar artigos por palavra-chave ou tema", value=sugestao_busca, key=f"busca_leg_{ks}")
            st.button("🔍 Buscar leis relacionadas ao assunto", key=f"btn_busca_leg_{ks}")

            if "artigos_cache_dict" not in st.session_state:
                st.session_state.artigos_cache_dict = {}

            if not termo_busca.strip() and not objetivo.strip() and not fatos.strip():
                st.caption("Preencha o Objetivo acima ou digite uma palavra-chave para consultar a base de leis.")
                artigos_encontrados = []
            else:
                query_busca = termo_busca if termo_busca.strip() else sugestao_busca
                artigos_encontrados = buscar_artigos(query_busca, limite=8, esfera=esfera_sel, area=area_sel)

            opcoes_dict = {}
            for art in artigos_encontrados:
                titulo_curto = art.get('lei', '').split(" — ")[0].strip()
                if len(titulo_curto) > 65:
                    titulo_curto = titulo_curto[:62] + "..."
                key_label = f"[{art['esfera']}] {art['artigo']} — {titulo_curto}"
                opcoes_dict[key_label] = art
                st.session_state.artigos_cache_dict[key_label] = art

            if f"selecionados_anteriores_{ks}" not in st.session_state:
                st.session_state[f"selecionados_anteriores_{ks}"] = []

            todas_opcoes = list(dict.fromkeys(list(opcoes_dict.keys()) + st.session_state[f"selecionados_anteriores_{ks}"]))

            selecionados = st.multiselect(
                "Selecione os artigos que deseja citar no documento:",
                options=todas_opcoes,
                key=f"multiselect_leis_{ks}"
            )

            st.session_state[f"selecionados_anteriores_{ks}"] = selecionados

            if selecionados:
                with st.container(border=True):
                    st.markdown("##### 📌 Artigos selecionados para inclusão:")
                    for sel in selecionados:
                        art = st.session_state.artigos_cache_dict.get(sel)
                        if art:
                            st.markdown(f"**[{art['esfera']}] {art['lei']} — {art['artigo']}**")
                            st.caption(art['texto'])
                            st.markdown("---")

            artigos_selecionados = []
            for sel in selecionados:
                art = st.session_state.artigos_cache_dict.get(sel)
                if art:
                    artigos_selecionados.append(f"[{art['lei']} - {art['artigo']}]: {art['texto']}")

            if artigos_selecionados:
                artigos_str = "\n".join(artigos_selecionados)
                if base_legal:
                    base_legal = f"{base_legal}\n{artigos_str}"
                else:
                    base_legal = artigos_str

        gerar_clicado = st.button("🚀 Gerar rascunho com IA", type="primary")

    def montar_dados() -> DadosOficio:
        cidade, uf = nz.separar_cidade_uf(cidade_uf)
        return nz.normalizar(DadosOficio(
            tipo=tipo, perfil=perfil, orgao_linhas=linhas, sigla_orgao=sigla, rodape_contato=contato,
            numero=int(numero), ano=data_emissao.year, data_emissao=data_emissao, cidade=cidade, uf=uf,
            destinatario_nome=dest_nome, destinatario_cargo=dest_cargo, destinatario_orgao=dest_orgao,
            destinatario_genero=dest_genero, hierarquia=hierarquia,
            signatario_nome=sig_nome, signatario_cargo=sig_cargo, signatario_ato=sig_ato,
            tratamento=tratamento,
            estilo=cli.estilo if cli else "manual",
            formato_identificacao=cli.formato_identificacao if cli else "",
            digitos_numero=cli.digitos_numero if cli else 2,
            qualificacao=qualificacao, periodo=periodo, unidade=unidade,
            objetivo=objetivo, fatos=fatos, pedido=pedido, prazo=prazo, base_legal=base_legal,
            anexos=anexos_processados,
        ))

    autorizados = cli.signatarios if cli else None

    if gerar_clicado:
        st.session_state.pdf = st.session_state.docx = None
        dados = montar_dados()
        erros = validar_dados(dados, autorizados)
        if erros:
            for e in erros:
                col1.error(e)
        else:
            with st.spinner("O agente está redigindo o documento…"):
                try:
                    saida, avisos = gerar_texto(dados)
                    if usar_revisor:
                        avisos += revisar(dados, saida)
                    st.session_state["assunto_edit"] = saida.assunto
                    st.session_state["corpo_edit"] = (
                        secoes_para_texto(saida.secoes) if tipo == "relatorio" else "\n\n".join(saida.paragrafos)
                    )
                    st.session_state.avisos = avisos
                    st.toast("Rascunho gerado e validado.", icon="✅")
                except ErroRedacao as e:
                    col1.error(str(e))
                    for x in e.erros:
                        col1.warning(x)

    with col2:
        st.header("📝 Revisão e emissão")
        st.caption("Revise ou edite livremente o assunto e os parágrafos abaixo antes de gerar o PDF e o DOCX finais.")
        if "assunto_edit" not in st.session_state:
            st.info("Preencha os dados e clique em “Gerar rascunho com IA”.")
        else:
            for a in st.session_state.avisos:
                st.warning(a)
            assunto_edit = st.text_input("Título/assunto (sem ponto final)", key="assunto_edit")
            corpo_edit = st.text_area(
                "Seções (cada uma começa com “## Título”; parágrafos separados por linha em branco)"
                if tipo == "relatorio" else "Corpo (um parágrafo por bloco, separados por linha em branco)",
                key="corpo_edit", height=380,
            )

            if st.button("📄 Validar e emitir"):
                dados = montar_dados()
                erros = validar_dados(dados, autorizados)
                if tipo == "relatorio":
                    saida = SaidaRedator(assunto=assunto_edit.strip(), secoes=texto_para_secoes(corpo_edit))
                else:
                    saida = SaidaRedator(
                        assunto=assunto_edit.strip(),
                        paragrafos=[p.strip() for p in corpo_edit.split("\n\n") if p.strip()],
                    )
                e2, avisos = validar_saida(dados, saida)
                erros += e2
                avisos += [f"Confira: {f}" for f in validar_fidelidade(dados, saida)]
                if erros:
                    for e in erros:
                        st.error(e)
                else:
                    try:
                        kw = dict(brasao=brasao, tamanho=tamanho, brasao_cm=brasao_cm,
                                  margem_esq_cm=m_esq, margem_dir_cm=m_dir, margem_sup_cm=m_sup)
                        pdf = gerar_pdf(dados, saida, fonte=fonte, **kw)
                        docx = gerar_docx(dados, saida, **kw)
                        destino = dados.destinatario_nome or dados.destinatario_cargo or dados.unidade
                        emitir(dados.sigla_orgao, dados.ano, pdf, saida.assunto, destino,
                               numero=dados.numero, db=DB, cliente=slug, tipo=tipo)
                        st.session_state.pdf, st.session_state.docx = pdf, docx
                        st.session_state.nome_base = (
                            nz.identificacao(dados).replace(" ", "_").replace("/", "-")
                        )
                        for a in avisos:
                            st.warning(a)
                        st.success("Documento validado e registrado. Baixe abaixo.")
                    except Exception as e:
                        st.error(f"Erro ao gerar o documento: {e}")

            if st.session_state.pdf:
                b1, b2 = st.columns(2)
                b1.download_button("📥 Baixar PDF", st.session_state.pdf,
                                   file_name=st.session_state.nome_base + ".pdf", mime="application/pdf")
                b2.download_button(
                    "📝 Baixar DOCX (editável)", st.session_state.docx,
                    file_name=st.session_state.nome_base + ".docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
                st.caption("Para validade formal, assine o PDF digitalmente (gov.br / certificado ICP-Brasil).")

with aba_hist:
    st.header("Documentos emitidos")
    todos = listar_emissoes(db=DB)
    if todos:
        st.dataframe(
            [{**e, "tipo": ROTULO_TIPO.get(e["tipo"], e["tipo"])} for e in todos],
            use_container_width=True, hide_index=True,
        )
    else:
        st.info("Nenhum documento emitido ainda.")

with aba_rel:
    st.header("Relatórios das emissões")
    todos = listar_emissoes(db=DB)
    if not todos:
        st.info("Ainda não há emissões para relatar.")
    else:
        f1, f2, f3, f4 = st.columns(4)
        f_cli = f1.selectbox("Cliente", ["(todos)"] + sorted({e["cliente"] or "" for e in todos}))
        f_tipo = f2.selectbox("Tipo", ["(todos)", *TIPOS], format_func=lambda t: t if t == "(todos)" else ROTULO_TIPO[t])
        f_de = f3.date_input("De", value=None, format="DD/MM/YYYY")
        f_ate = f4.date_input("Até", value=None, format="DD/MM/YYYY")
        sel = filtrar(
            todos,
            cliente=None if f_cli == "(todos)" else f_cli,
            tipo=None if f_tipo == "(todos)" else f_tipo,
            de=f_de, ate=f_ate,
        )
        r = resumo(sel)
        st.metric("Documentos no filtro", r["total"])
        m1, m2, m3 = st.columns(3)
        m1.subheader("Por tipo")
        m1.bar_chart(r["por_tipo"])
        m2.subheader("Por cliente")
        m2.bar_chart(r["por_cliente"])
        m3.subheader("Por mês")
        m3.bar_chart(r["por_mes"])
        st.download_button("📥 Baixar CSV (Excel)", csv_bytes(sel), file_name="relatorio_emissoes.csv", mime="text/csv")

with aba_ver:
    st.header("Conferir se um PDF foi emitido por este sistema")
    up = st.file_uploader("Envie o PDF", type=["pdf"], key="ver_pdf")
    if up is not None:
        achado = verificar_pdf(up.getvalue(), DB)
        if achado:
            st.success(
                f"Documento autêntico: {ROTULO_TIPO.get(achado['tipo'], 'documento')} nº "
                f"{achado['numero']:02d}/{achado['ano']} ({achado['orgao']}), emitido em {achado['emitido_em']}."
            )
        else:
            st.error("Este arquivo não consta no registro (foi alterado ou não foi emitido aqui).")
