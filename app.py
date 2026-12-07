import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, date
import requests
import base64
import io
import os
import html
import hashlib
import unicodedata
import inspect
import streamlit.components.v1 as components

# ==========================================
# CONFIGURAÇÃO DA PÁGINA
# ==========================================
LOGO_PATH = None
for nome_logo in ["logo.png", "logo.jpeg", "logo.jpg", "WhatsApp Image 2026-12-02 at 10.06.05.jpeg"]:
    if os.path.exists(nome_logo):
        LOGO_PATH = nome_logo
        break

st.set_page_config(
    page_title="Analítico CCS Seg",
    page_icon=LOGO_PATH if LOGO_PATH else "🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

OPCOES_CORRETOR = ["CCS SEG", "MARCO"]
PCT_DESCONTO_BASE_MARCO = 0.1120
PCT_COMISSAO_MARCO = 0.40
SUPORTA_NEW_OPTIONS = "accept_new_options" in inspect.signature(st.selectbox).parameters

COLUNAS_PADRAO = [
    "Nome do Cliente",
    "Tipo de Documento",
    "Tipo de Negócio",
    "Data de Emissão",
    "Mês de Produção",
    "Ano de Produção",
    "Início de Vigência",
    "Fim de Vigência",
    "Seguradora",
    "Corretor Responsável",
    "Prêmio Líquido",
    "Percentual de Comissão (%)",
    "Valor da Comissão a Receber",
    "Status_Acao_Renovacao"
]

MESES_PT = {
    1: "Jan", 2: "Fev", 3: "Mar", 4: "Abr",
    5: "Mai", 6: "Jun", 7: "Jul", 8: "Ago",
    9: "Set", 10: "Out", 11: "Nov", 12: "Dez"
}
MESES_COMPLETOS_PT = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
    5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
    9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro"
}
MESES_INV = {v: k for k, v in MESES_PT.items()}
LISTA_MESES = list(MESES_PT.values())

ARQUIVO_DADOS = "dados_carteira.csv"
GITHUB_REPO = "biafinance-create/DASHBOARD-CCS-SEG"

# ==========================================
# FUNÇÕES DE COMISSÃO
# ==========================================
def calcular_comissao_total(premio: float, pct: float) -> float:
    return round(float(premio) * (float(pct) / 100.0), 2)

def calcular_base_liquida_marco(comissao_total: float) -> float:
    return round(float(comissao_total) * (1.0 - PCT_DESCONTO_BASE_MARCO), 2)

def calcular_comissao_corretor(corretor: str, comissao_total: float) -> float:
    if str(corretor).strip().upper() == "MARCO":
        base_liquida = calcular_base_liquida_marco(comissao_total)
        return round(base_liquida * PCT_COMISSAO_MARCO, 2)
    return round(float(comissao_total), 2)

# ==========================================
# CAMADA DE PERSISTÊNCIA (GITHUB + LOCAL)
# ==========================================
def padronizar_colunas_df(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=COLUNAS_PADRAO)
    df = df.copy()
    for col in COLUNAS_PADRAO:
        if col not in df.columns:
            if col == "Tipo de Documento":
                df[col] = "Apólice"
            elif col == "Tipo de Negócio":
                df[col] = "Seguro Novo"
            elif col == "Corretor Responsável":
                df[col] = "CCS SEG"
            elif col == "Status_Acao_Renovacao":
                df[col] = "Pendente"
            else:
                df[col] = None
    df = df[COLUNAS_PADRAO].copy()
    df["Nome do Cliente"] = df["Nome do Cliente"].fillna("").astype(str).str.strip()
    df["Tipo de Documento"] = df["Tipo de Documento"].fillna("Apólice")
    df["Tipo de Negócio"] = df["Tipo de Negócio"].fillna("Seguro Novo")
    df["Corretor Responsável"] = df["Corretor Responsável"].fillna("CCS SEG").astype(str).str.strip()
    df.loc[df["Corretor Responsável"] == "", "Corretor Responsável"] = "CCS SEG"
    df["Status_Acao_Renovacao"] = df["Status_Acao_Renovacao"].fillna("Pendente").astype(str).str.strip()
    df.loc[df["Status_Acao_Renovacao"] == "", "Status_Acao_Renovacao"] = "Pendente"
    for col_dt in ["Data de Emissão", "Início de Vigência", "Fim de Vigência"]:
        df[col_dt] = pd.to_datetime(df[col_dt], errors="coerce")
    df["Ano de Produção"] = pd.to_numeric(df["Ano de Produção"], errors="coerce").fillna(datetime.now().year).astype(int)
    df["Prêmio Líquido"] = pd.to_numeric(df["Prêmio Líquido"], errors="coerce").fillna(0.0)
    df["Percentual de Comissão (%)"] = pd.to_numeric(df["Percentual de Comissão (%)"], errors="coerce").fillna(0.0)
    com_calc = (df["Prêmio Líquido"] * (df["Percentual de Comissão (%)"] / 100.0)).round(2)
    com_existente = pd.to_numeric(df["Valor da Comissão a Receber"], errors="coerce")
    df["Valor da Comissão a Receber"] = com_existente.fillna(com_calc)
    return df.reset_index(drop=True)

def calcular_assinatura_base(df: pd.DataFrame) -> str:
    df_p = padronizar_colunas_df(df)
    if df_p.empty:
        return "vazio"
    csv_bytes = df_p.to_csv(index=True, sep=";").encode("utf-8")
    return hashlib.md5(csv_bytes).hexdigest()

def carregar_dados_persistentes() -> pd.DataFrame:
    token = st.secrets.get("GITHUB_TOKEN", None)
    if token:
        url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{ARQUIVO_DADOS}"
        headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
        resp = requests.get(url, headers=headers)
        if resp.status_code == 200:
            conteudo_b64 = resp.json().get("content", "")
            csv_texto = base64.b64decode(conteudo_b64).decode("utf-8-sig")
            if csv_texto.strip():
                df = pd.read_csv(io.StringIO(csv_texto), sep=";")
                return padronizar_colunas_df(df)
        return pd.DataFrame(columns=COLUNAS_PADRAO)

    if os.path.exists(ARQUIVO_DADOS):
        df = pd.read_csv(ARQUIVO_DADOS, sep=";")
        return padronizar_colunas_df(df)
    return pd.DataFrame(columns=COLUNAS_PADRAO)

def salvar_dados_persistentes(df: pd.DataFrame):
    df_salvar = padronizar_colunas_df(df)
    st.session_state.carteira_df = df_salvar
    st.session_state.base_hash_atual = calcular_assinatura_base(df_salvar)
    st.session_state.ren_chave_carregada = None

    df_export_csv = df_salvar.copy()
    for col_dt in ["Data de Emissão", "Início de Vigência", "Fim de Vigência"]:
        if col_dt in df_export_csv.columns and not df_export_csv.empty:
            df_export_csv[col_dt] = pd.to_datetime(df_export_csv[col_dt], errors="coerce").dt.strftime("%Y-%m-%d")

    csv_buffer = df_export_csv.to_csv(index=False, sep=";")
    token = st.secrets.get("GITHUB_TOKEN", None)

    if token:
        url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{ARQUIVO_DADOS}"
        headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
        resp_get = requests.get(url, headers=headers)
        sha = resp_get.json().get("sha") if resp_get.status_code == 200 else None

        payload = {
            "message": f"Atualização automática da carteira ({datetime.now().strftime('%d/%m/%Y %H:%M')})",
            "content": base64.b64encode(csv_buffer.encode("utf-8-sig")).decode("utf-8"),
            "branch": "main"
        }
        if sha:
            payload["sha"] = sha

        resp_put = requests.put(url, headers=headers, json=payload)
        if resp_put.status_code not in (200, 201):
            st.error(f"Erro ao sincronizar com o GitHub: {resp_put.json().get('message')}")
    else:
        df_export_csv.to_csv(ARQUIVO_DADOS, index=False, sep=";", encoding="utf-8-sig")

# ==========================================
# FUNÇÕES AUXILIARES E CALLBACKS
# ==========================================
def format_brl(valor: float) -> str:
    if pd.isna(valor):
        return "R$ 0,00"
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def gerar_chave_cliente(nome: str) -> str:
    return hashlib.md5(nome.encode("utf-8")).hexdigest()[:10]

def normalizar_texto_ordenacao(texto: str) -> str:
    return unicodedata.normalize("NFKD", str(texto).strip()).encode("ASCII", "ignore").decode("ASCII").upper()

def obter_letra_inicial(nome: str) -> str:
    s = normalizar_texto_ordenacao(nome)
    if not s:
        return "#"
    ch = s[0]
    return ch if "A" <= ch <= "Z" else "#"

def somar_um_ano(data_base: date) -> date:
    try:
        return data_base.replace(year=data_base.year + 1)
    except ValueError:
        return data_base.replace(year=data_base.year + 1, day=28)

def obter_lista_clientes_cadastrados() -> list:
    df_b = padronizar_colunas_df(st.session_state.carteira_df)
    if df_b.empty:
        return []
    nomes = [str(x).strip() for x in df_b["Nome do Cliente"].dropna().unique() if str(x).strip()]
    return sorted(set(nomes), key=normalizar_texto_ordenacao)

def obter_lista_seguradoras_cadastradas() -> list:
    df_b = padronizar_colunas_df(st.session_state.carteira_df)
    if df_b.empty:
        return []
    segs = [str(x).strip() for x in df_b["Seguradora"].dropna().unique() if str(x).strip()]
    return sorted(set(segs), key=normalizar_texto_ordenacao)

def campo_autocomplete_cadastro(label: str, opcoes: list, key_texto: str, key_sel: str, placeholder: str, on_select_callback=None):
    if SUPORTA_NEW_OPTIONS:
        atual = str(st.session_state.get(key_texto, "") or "").strip()
        opcoes_final = list(opcoes)
        if atual and atual not in opcoes_final:
            opcoes_final = [atual] + opcoes_final
        idx_sel = opcoes_final.index(atual) if atual in opcoes_final else None

        def _sync_new_opt():
            val = st.session_state.get(key_sel)
            st.session_state[key_texto] = str(val).strip() if val else ""
            if on_select_callback:
                on_select_callback()

        st.selectbox(
            label,
            options=opcoes_final,
            index=idx_sel,
            placeholder=placeholder,
            accept_new_options=True,
            key=key_sel,
            on_change=_sync_new_opt
        )
    else:
        st.text_input(label, placeholder=placeholder, key=key_texto)
        if opcoes:
            termo = str(st.session_state.get(key_texto, "") or "").strip().lower()
            filtradas = [o for o in opcoes if termo in o.lower()] if termo else opcoes
            if filtradas:
                atual = str(st.session_state.get(key_texto, "") or "").strip()
                op_lista = ["-- Selecionar dos cadastrados --"] + filtradas
                idx_op = op_lista.index(atual) if atual in op_lista else 0

                def _sync_fallback():
                    val = st.session_state.get(key_sel, "-- Selecionar dos cadastrados --")
                    if val and val != "-- Selecionar dos cadastrados --":
                        st.session_state[key_texto] = val
                        if on_select_callback:
                            on_select_callback()

                st.selectbox(
                    f"Sugestões ({len(filtradas)})",
                    options=op_lista,
                    index=idx_op,
                    key=key_sel,
                    on_change=_sync_fallback,
                    label_visibility="collapsed"
                )

def atualizar_producao_por_emissao():
    dt_em = st.session_state.input_emissao
    st.session_state.input_mes_prod = MESES_PT[dt_em.month]
    st.session_state.input_ano_prod = int(dt_em.year)

def atualizar_por_inicio_vigencia():
    dt_ini = st.session_state.input_inicio_vig
    st.session_state.input_emissao = dt_ini
    st.session_state.input_fim_vig = somar_um_ano(dt_ini)
    st.session_state.input_mes_prod = MESES_PT[dt_ini.month]
    st.session_state.input_ano_prod = int(dt_ini.year)

def preencher_dados_se_cliente_existente():
    if st.session_state.get("input_tipo_doc") != "Endosso":
        return
    cliente_sel = str(st.session_state.get("input_cliente", "") or "").strip()
    if not cliente_sel:
        return
    df_base = padronizar_colunas_df(st.session_state.carteira_df)
    df_cli = df_base[df_base["Nome do Cliente"] == cliente_sel].sort_values("Fim de Vigência", ascending=False)
    if not df_cli.empty:
        reg = df_cli.iloc[0]
        seg_val = str(reg["Seguradora"]).strip()
        st.session_state.input_seguradora = seg_val
        if "input_seguradora_auto_sel" in st.session_state:
            st.session_state.input_seguradora_auto_sel = seg_val if seg_val else None
        corr_val = str(reg["Corretor Responsável"]).strip()
        st.session_state.input_corretor = corr_val if corr_val in OPCOES_CORRETOR else "CCS SEG"
        st.session_state.input_pct = float(reg["Percentual de Comissão (%)"])
        if pd.notna(reg["Fim de Vigência"]):
            st.session_state.input_fim_vig = pd.to_datetime(reg["Fim de Vigência"]).date()

def atualizar_ren_producao_por_emissao():
    dt_em = st.session_state.ren_emissao
    st.session_state.ren_mes_prod = MESES_PT[dt_em.month]
    st.session_state.ren_ano_prod = int(dt_em.year)

def atualizar_ren_por_inicio_vigencia():
    dt_ini = st.session_state.ren_inicio_vig
    st.session_state.ren_emissao = dt_ini
    st.session_state.ren_fim_vig = somar_um_ano(dt_ini)
    st.session_state.ren_mes_prod = MESES_PT[dt_ini.month]
    st.session_state.ren_ano_prod = int(dt_ini.year)

def preencher_campos_renovacao_por_idx(idx_sel, base_hash: str):
    df_base = padronizar_colunas_df(st.session_state.carteira_df)
    if idx_sel is not None and idx_sel in df_base.index:
        reg = df_base.loc[idx_sel]
        fim_anterior = pd.to_datetime(reg["Fim de Vigência"]).date() if pd.notna(reg["Fim de Vigência"]) else date.today()
        corr_ant = str(reg["Corretor Responsável"]).strip()
        seg_ant = str(reg["Seguradora"]).strip()
        st.session_state.ren_idx_carregado = idx_sel
        st.session_state.ren_chave_carregada = f"{base_hash}_{idx_sel}"
        st.session_state.ren_seguradora = seg_ant
        if "ren_seguradora_auto_sel" in st.session_state:
            st.session_state.ren_seguradora_auto_sel = seg_ant if seg_ant else None
        st.session_state.ren_corretor = corr_ant if corr_ant in OPCOES_CORRETOR else "CCS SEG"
        st.session_state.ren_emissao = fim_anterior
        st.session_state.ren_mes_prod = MESES_PT[fim_anterior.month]
        st.session_state.ren_ano_prod = int(fim_anterior.year)
        st.session_state.ren_inicio_vig = fim_anterior
        st.session_state.ren_fim_vig = somar_um_ano(fim_anterior)
        st.session_state.ren_premio = float(reg["Prêmio Líquido"])
        st.session_state.ren_pct = float(reg["Percentual de Comissão (%)"])

def adicionar_apolice_callback():
    nome = str(st.session_state.get("input_cliente", "") or "").strip()
    seg = str(st.session_state.get("input_seguradora", "") or "").strip()
    corr = str(st.session_state.get("input_corretor", "") or "").strip()
    tipo_doc = st.session_state.input_tipo_doc

    if not nome or not seg or not corr:
        st.session_state.msg_erro_cadastro = "Preencha os campos obrigatórios: Nome do Cliente, Seguradora e Corretor Responsável."
        st.session_state.msg_sucesso_cadastro = ""
        return

    premio = float(st.session_state.input_premio)
    pct = float(st.session_state.input_pct)
    comissao = calcular_comissao_total(premio, pct)
    tipo_negocio = "Endosso" if tipo_doc == "Endosso" else "Seguro Novo"

    novo_registro = pd.DataFrame([{
        "Nome do Cliente": nome,
        "Tipo de Documento": tipo_doc,
        "Tipo de Negócio": tipo_negocio,
        "Data de Emissão": pd.to_datetime(st.session_state.input_emissao),
        "Mês de Produção": st.session_state.input_mes_prod,
        "Ano de Produção": int(st.session_state.input_ano_prod),
        "Início de Vigência": pd.to_datetime(st.session_state.input_inicio_vig),
        "Fim de Vigência": pd.to_datetime(st.session_state.input_fim_vig),
        "Seguradora": seg,
        "Corretor Responsável": corr,
        "Prêmio Líquido": premio,
        "Percentual de Comissão (%)": pct,
        "Valor da Comissão a Receber": comissao,
        "Status_Acao_Renovacao": "Pendente"
    }])

    df_atualizado = pd.concat(
        [padronizar_colunas_df(st.session_state.carteira_df), novo_registro],
        ignore_index=True
    )
    salvar_dados_persistentes(df_atualizado)

    hoje = date.today()
    st.session_state.input_cliente = ""
    st.session_state.input_seguradora = ""
    if "input_cliente_auto_sel" in st.session_state:
        st.session_state.input_cliente_auto_sel = None if SUPORTA_NEW_OPTIONS else "-- Selecionar dos cadastrados --"
    if "input_seguradora_auto_sel" in st.session_state:
        st.session_state.input_seguradora_auto_sel = None if SUPORTA_NEW_OPTIONS else "-- Selecionar dos cadastrados --"
    st.session_state.input_corretor = "CCS SEG"
    st.session_state.input_premio = 0.0
    st.session_state.input_pct = 0.0
    st.session_state.input_emissao = hoje
    st.session_state.input_mes_prod = MESES_PT[hoje.month]
    st.session_state.input_ano_prod = int(hoje.year)
    st.session_state.input_inicio_vig = hoje
    st.session_state.input_fim_vig = somar_um_ano(hoje)

    st.session_state.msg_erro_cadastro = ""
    st.session_state.msg_sucesso_cadastro = f"{tipo_doc} de **{nome}** salvo permanentemente!"

def registrar_renovacao_callback():
    idx_sel = st.session_state.get("ren_idx_carregado", None)
    df_base = padronizar_colunas_df(st.session_state.carteira_df)
    if idx_sel is None or idx_sel not in df_base.index:
        st.session_state.msg_erro_renovacao = "Pesquise e selecione um segurado e apólice válidos para renovar."
        st.session_state.msg_sucesso_renovacao = ""
        return

    seg = str(st.session_state.get("ren_seguradora", "") or "").strip()
    corr = str(st.session_state.get("ren_corretor", "") or "").strip()
    if not seg or not corr:
        st.session_state.msg_erro_renovacao = "Preencha Seguradora e Corretor Responsável."
        st.session_state.msg_sucesso_renovacao = ""
        return

    nome_cliente = str(df_base.loc[idx_sel, "Nome do Cliente"]).strip()
    premio = float(st.session_state.ren_premio)
    pct = float(st.session_state.ren_pct)
    comissao = calcular_comissao_total(premio, pct)

    df_base.loc[idx_sel, "Status_Acao_Renovacao"] = "Renovado"

    novo_registro_ren = pd.DataFrame([{
        "Nome do Cliente": nome_cliente,
        "Tipo de Documento": "Apólice",
        "Tipo de Negócio": "Renovação",
        "Data de Emissão": pd.to_datetime(st.session_state.ren_emissao),
        "Mês de Produção": st.session_state.ren_mes_prod,
        "Ano de Produção": int(st.session_state.ren_ano_prod),
        "Início de Vigência": pd.to_datetime(st.session_state.ren_inicio_vig),
        "Fim de Vigência": pd.to_datetime(st.session_state.ren_fim_vig),
        "Seguradora": seg,
        "Corretor Responsável": corr,
        "Prêmio Líquido": premio,
        "Percentual de Comissão (%)": pct,
        "Valor da Comissão a Receber": comissao,
        "Status_Acao_Renovacao": "Pendente"
    }])

    df_atualizado = pd.concat([df_base, novo_registro_ren], ignore_index=True)
    salvar_dados_persistentes(df_atualizado)

    st.session_state.msg_erro_renovacao = ""
    st.session_state.msg_sucesso_renovacao = f"Renovação de **{nome_cliente}** registrada e salva permanentemente!"

def marcar_acao_alerta_callback(chave_sel, row_idx):
    escolha_label = st.session_state.get(chave_sel, "-- Selecione --")
    if escolha_label == "-- Selecione --":
        return

    df_base = padronizar_colunas_df(st.session_state.carteira_df)
    if row_idx in df_base.index:
        if escolha_label == "Renovar":
            df_base.loc[row_idx, "Status_Acao_Renovacao"] = "Renovado"
            salvar_dados_persistentes(df_base)

            nome_cli = str(df_base.loc[row_idx, "Nome do Cliente"]).strip()
            st.session_state.busca_ren_nome = nome_cli
            st.session_state.ren_cliente_escolhido_radio = nome_cli
            preencher_campos_renovacao_por_idx(row_idx, st.session_state.base_hash_atual)
            st.session_state.ir_para_aba_renovacoes = True
            st.session_state.msg_erro_renovacao = ""
            st.session_state.msg_sucesso_renovacao = f"Apólice de **{nome_cli}** marcada como Renovada e carregada abaixo para lançar o novo ciclo!"
        elif escolha_label == "Não Renovar":
            df_base.loc[row_idx, "Status_Acao_Renovacao"] = "Não Renovado"
            salvar_dados_persistentes(df_base)

# Inicialização e migração segura do session_state
hoje_init = date.today()
if "carteira_df" not in st.session_state:
    st.session_state.carteira_df = carregar_dados_persistentes()
else:
    st.session_state.carteira_df = padronizar_colunas_df(st.session_state.carteira_df)

if "base_hash_atual" not in st.session_state:
    st.session_state.base_hash_atual = calcular_assinatura_base(st.session_state.carteira_df)

if "seguradora_clicada_dash" not in st.session_state:
    st.session_state.seguradora_clicada_dash = None

if "ir_para_aba_renovacoes" not in st.session_state:
    st.session_state.ir_para_aba_renovacoes = False

if "input_tipo_doc" not in st.session_state:
    st.session_state.input_tipo_doc = "Apólice"
if "input_cliente" not in st.session_state:
    st.session_state.input_cliente = ""
if "input_seguradora" not in st.session_state:
    st.session_state.input_seguradora = ""
if "input_corretor" not in st.session_state or st.session_state.input_corretor not in OPCOES_CORRETOR:
    st.session_state.input_corretor = "CCS SEG"
if "input_emissao" not in st.session_state:
    st.session_state.input_emissao = hoje_init
if "input_mes_prod" not in st.session_state:
    st.session_state.input_mes_prod = MESES_PT[hoje_init.month]
if "input_ano_prod" not in st.session_state:
    st.session_state.input_ano_prod = int(hoje_init.year)
if "input_inicio_vig" not in st.session_state:
    st.session_state.input_inicio_vig = hoje_init
if "input_fim_vig" not in st.session_state:
    st.session_state.input_fim_vig = somar_um_ano(hoje_init)
if "input_premio" not in st.session_state:
    st.session_state.input_premio = 0.0
if "input_pct" not in st.session_state:
    st.session_state.input_pct = 0.0
if "msg_erro_cadastro" not in st.session_state:
    st.session_state.msg_erro_cadastro = ""
if "msg_sucesso_cadastro" not in st.session_state:
    st.session_state.msg_sucesso_cadastro = ""

if "ren_idx_carregado" not in st.session_state:
    st.session_state.ren_idx_carregado = None
if "ren_chave_carregada" not in st.session_state:
    st.session_state.ren_chave_carregada = None
if "ren_seguradora" not in st.session_state:
    st.session_state.ren_seguradora = ""
if "ren_corretor" not in st.session_state or st.session_state.ren_corretor not in OPCOES_CORRETOR:
    st.session_state.ren_corretor = "CCS SEG"
if "ren_emissao" not in st.session_state:
    st.session_state.ren_emissao = hoje_init
if "ren_mes_prod" not in st.session_state:
    st.session_state.ren_mes_prod = MESES_PT[hoje_init.month]
if "ren_ano_prod" not in st.session_state:
    st.session_state.ren_ano_prod = int(hoje_init.year)
if "ren_inicio_vig" not in st.session_state:
    st.session_state.ren_inicio_vig = hoje_init
if "ren_fim_vig" not in st.session_state:
    st.session_state.ren_fim_vig = somar_um_ano(hoje_init)
if "ren_premio" not in st.session_state:
    st.session_state.ren_premio = 0.0
if "ren_pct" not in st.session_state:
    st.session_state.ren_pct = 0.0
if "msg_erro_renovacao" not in st.session_state:
    st.session_state.msg_erro_renovacao = ""
if "msg_sucesso_renovacao" not in st.session_state:
    st.session_state.msg_sucesso_renovacao = ""

def normalizar_mes_producao(valor) -> int:
    if pd.isna(valor):
        return None
    s = str(valor).strip()
    if s.isdigit():
        num = int(s)
        return num if 1 <= num <= 12 else None
    s_cap = s[:3].capitalize()
    return MESES_INV.get(s_cap, None)

def processar_dados(df: pd.DataFrame) -> pd.DataFrame:
    df = padronizar_colunas_df(df)
    if df.empty:
        return df

    hoje = pd.Timestamp(datetime.now().date())

    df["Tipo de Documento"] = df["Tipo de Documento"].fillna("Apólice")
    df["Tipo de Negócio"] = df["Tipo de Negócio"].fillna("Seguro Novo")
    df["Data de Emissão"] = pd.to_datetime(df["Data de Emissão"], dayfirst=True, errors="coerce")
    df["Início de Vigência"] = pd.to_datetime(df["Início de Vigência"], dayfirst=True, errors="coerce")

    if df["Fim de Vigência"].isna().all():
        df["Fim de Vigência"] = df["Início de Vigência"] + pd.DateOffset(years=1)
    else:
        df["Fim de Vigência"] = pd.to_datetime(df["Fim de Vigência"], dayfirst=True, errors="coerce")
        df["Fim de Vigência"] = df["Fim de Vigência"].fillna(df["Início de Vigência"] + pd.DateOffset(years=1))

    df["Mês de Produção"] = df["Mês de Produção"].fillna(df["Data de Emissão"].dt.month.map(MESES_PT))
    df["Ano de Produção"] = pd.to_numeric(df["Ano de Produção"], errors="coerce").fillna(df["Data de Emissão"].dt.year)

    df["Mes_Num"] = df["Mês de Produção"].apply(normalizar_mes_producao).fillna(df["Data de Emissão"].dt.month)
    df["Mes_Nome"] = df["Mes_Num"].map(MESES_PT)
    df["Ano_Prod_Int"] = pd.to_numeric(df["Ano de Produção"], errors="coerce").fillna(df["Data de Emissão"].dt.year).astype("Int64")

    df["Prêmio Líquido"] = pd.to_numeric(df["Prêmio Líquido"], errors="coerce").fillna(0.0)
    df["Percentual de Comissão (%)"] = pd.to_numeric(df["Percentual de Comissão (%)"], errors="coerce").fillna(0.0)
    com_calc = (df["Prêmio Líquido"] * (df["Percentual de Comissão (%)"] / 100.0)).round(2)
    com_existente = pd.to_numeric(df["Valor da Comissão a Receber"], errors="coerce")
    df["Valor da Comissão a Receber"] = com_existente.fillna(com_calc)

    df["Comissao_Corretor"] = df.apply(
        lambda r: calcular_comissao_corretor(r["Corretor Responsável"], r["Valor da Comissão a Receber"]),
        axis=1
    )

    df["Dias_Para_Vencer"] = (df["Fim de Vigência"] - hoje).dt.days

    df_renovacoes = df[
        (df["Tipo de Documento"] == "Apólice") &
        (df["Tipo de Negócio"] == "Renovação")
    ]
    max_fim_renovacao_map = df_renovacoes.groupby("Nome do Cliente")["Fim de Vigência"].max().to_dict()

    def verificar_ja_renovada(row):
        if row["Tipo de Documento"] != "Apólice":
            return False
        if row["Tipo de Negócio"] == "Renovação":
            return False
        max_fim_ren = max_fim_renovacao_map.get(row["Nome do Cliente"], pd.NaT)
        if pd.notna(max_fim_ren) and pd.notna(row["Fim de Vigência"]) and row["Fim de Vigência"] < max_fim_ren:
            return True
        return False

    df["Ja_Renovada"] = df.apply(verificar_ja_renovada, axis=1)

    def classificar_status(row):
        if row["Tipo de Documento"] == "Endosso":
            return "📄 Endosso"
        if str(row.get("Status_Acao_Renovacao", "Pendente")).strip() == "Renovado":
            return "🔵 Renovada"
        if str(row.get("Status_Acao_Renovacao", "Pendente")).strip() == "Não Renovado":
            return "⚪ Não Renovado"
        dias = row["Dias_Para_Vencer"]
        if pd.isna(dias):
            return "Indefinido"
        if dias < 0:
            return "⚫ Vencida"
        elif dias <= 10:
            return "🔴 Crítico (≤ 10 dias)"
        elif dias <= 30:
            return "🟡 Atenção (11 a 30 dias)"
        else:
            return "🟢 Vigente (> 30 dias)"

    df["Status_Renovacao"] = df.apply(classificar_status, axis=1)
    return df

def gerar_comparativo_renovacoes(df: pd.DataFrame) -> pd.DataFrame:
    df_ap = df[df["Tipo de Documento"] == "Apólice"].copy()
    if df_ap.empty or len(df_ap) < 2:
        return pd.DataFrame()

    df_ord = df_ap.sort_values(["Nome do Cliente", "Início de Vigência", "Data de Emissão"]).copy()
    pares = []

    for cliente, grupo in df_ord.groupby("Nome do Cliente", sort=False):
        if len(grupo) < 2:
            continue
        grupo = grupo.reset_index(drop=True)
        for i in range(1, len(grupo)):
            ant = grupo.iloc[i - 1]
            atu = grupo.iloc[i]

            if atu["Tipo de Negócio"] != "Renovação":
                continue

            p_ant = float(ant["Prêmio Líquido"])
            p_atu = float(atu["Prêmio Líquido"])
            diff_premio = p_atu - p_ant
            var_premio_pct = ((p_atu - p_ant) / p_ant * 100) if p_ant > 0 else 0.0

            c_ant = float(ant["Valor da Comissão a Receber"])
            c_atu = float(atu["Valor da Comissão a Receber"])
            diff_comissao = c_atu - c_ant
            var_comissao_pct = ((c_atu - c_ant) / c_ant * 100) if c_ant > 0 else 0.0

            pares.append({
                "Nome do Cliente": cliente,
                "Seguradora Anterior": ant["Seguradora"],
                "Seguradora Renovada": atu["Seguradora"],
                "Vigência Anterior": f"{ant['Início de Vigência'].strftime('%d/%m/%Y')} a {ant['Fim de Vigência'].strftime('%d/%m/%Y')}" if pd.notna(ant["Início de Vigência"]) else "-",
                "Vigência Renovada": f"{atu['Início de Vigência'].strftime('%d/%m/%Y')} a {atu['Fim de Vigência'].strftime('%d/%m/%Y')}" if pd.notna(atu["Início de Vigência"]) else "-",
                "Mês/Ano Produção": f"{atu['Mês de Produção']}/{atu['Ano de Produção']}",
                "Ano_Prod_Ren": int(atu["Ano_Prod_Int"]),
                "Prêmio Anterior (R$)": p_ant,
                "Prêmio Renovado (R$)": p_atu,
                "Dif. Prêmio (R$)": diff_premio,
                "Var. Prêmio (%)": var_premio_pct,
                "Comissão Anterior (R$)": c_ant,
                "Comissão Renovada (R$)": c_atu,
                "Dif. Comissão (R$)": diff_comissao,
                "Var. Comissão (%)": var_comissao_pct
            })

    return pd.DataFrame(pares)

def exportar_excel(df_export: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_export.to_excel(writer, index=False, sheet_name="Carteira")
    return output.getvalue()

# ==========================================
# CABEÇALHO & NAVEGAÇÃO POR ABAS
# ==========================================
if LOGO_PATH:
    col_logo, col_titulo, col_sync = st.columns([1, 7.5, 1.5], vertical_alignment="center")
    with col_logo:
        st.image(LOGO_PATH, width=95)
    with col_titulo:
        st.markdown(
            "<h1 style='margin: 0; padding: 0;'>BEM VINDO AO ANALÍTICO CCS SEG</h1>",
            unsafe_allow_html=True
        )
    with col_sync:
        if st.button("🔄 Sincronizar Base", help="Recarrega os dados diretamente do arquivo salvo"):
            st.session_state.carteira_df = carregar_dados_persistentes()
            st.session_state.base_hash_atual = calcular_assinatura_base(st.session_state.carteira_df)
            st.session_state.ren_chave_carregada = None
            st.rerun()
else:
    col_titulo, col_sync = st.columns([8.5, 1.5], vertical_alignment="center")
    with col_titulo:
        st.title("BEM VINDO AO ANALÍTICO CCS SEG")
    with col_sync:
        if st.button("🔄 Sincronizar Base", help="Recarrega os dados diretamente do arquivo salvo"):
            st.session_state.carteira_df = carregar_dados_persistentes()
            st.session_state.base_hash_atual = calcular_assinatura_base(st.session_state.carteira_df)
            st.session_state.ren_chave_carregada = None
            st.rerun()

if not st.secrets.get("GITHUB_TOKEN", None):
    st.warning("⚠️ **Aviso de Armazenamento:** Configure o `GITHUB_TOKEN` nos *Secrets* do Streamlit Cloud para que seus dados fiquem salvos permanentemente ao recarregar a página.")

aba_dashboard, aba_cadastro, aba_renovacoes, aba_mes_emissao = st.tabs([
    "📊 Dashboard",
    "➕ Lançar / Gerenciar Dados",
    "🔄 Renovações",
    "📅 Agenda por Mês"
])

if st.session_state.get("ir_para_aba_renovacoes", False):
    st.session_state.ir_para_aba_renovacoes = False
    components.html(
        """
        <script>
        (function() {
            const doc = window.parent.document;
            const tabs = doc.querySelectorAll('button[data-baseweb="tab"]');
            if (tabs && tabs.length >= 3) {
                tabs[2].click();
            }
        })();
        </script>
        """,
        height=0,
        width=0
    )

# ==========================================
# ABA 2: LANÇAR / GERENCIAR DADOS
# ==========================================
with aba_cadastro:
    st.subheader("Cadastrar Novo Lançamento (Apólice ou Endosso)")

    if st.session_state.msg_erro_cadastro:
        st.error(st.session_state.msg_erro_cadastro)
    if st.session_state.msg_sucesso_cadastro:
        st.success(st.session_state.msg_sucesso_cadastro)

    clientes_cadastrados_lista = obter_lista_clientes_cadastrados()
    seguradoras_cadastradas_lista = obter_lista_seguradoras_cadastradas()

    with st.container(border=True):
        st.radio(
            "Tipo de Documento *",
            options=["Apólice", "Endosso"],
            horizontal=True,
            key="input_tipo_doc"
        )

        c1, c2, c3 = st.columns(3)
        with c1:
            campo_autocomplete_cadastro(
                label="Nome do Cliente * (digite para buscar ou cadastrar novo)",
                opcoes=clientes_cadastrados_lista,
                key_texto="input_cliente",
                key_sel="input_cliente_auto_sel",
                placeholder="Ex: Empresa ABC Ltda",
                on_select_callback=preencher_dados_se_cliente_existente
            )
            campo_autocomplete_cadastro(
                label="Seguradora * (digite para buscar ou cadastrar nova)",
                opcoes=seguradoras_cadastradas_lista,
                key_texto="input_seguradora",
                key_sel="input_seguradora_auto_sel",
                placeholder="Ex: Porto Seguro"
            )
            st.selectbox("Corretor Responsável *", options=OPCOES_CORRETOR, key="input_corretor")

        with c2:
            st.date_input(
                "Data de Emissão *",
                format="DD/MM/YYYY",
                key="input_emissao",
                on_change=atualizar_producao_por_emissao
            )
            col_mp, col_ap = st.columns(2)
            with col_mp:
                st.selectbox("Mês de Produção *", options=LISTA_MESES, key="input_mes_prod")
            with col_ap:
                st.number_input("Ano de Produção *", min_value=2000, max_value=2100, step=1, key="input_ano_prod")

            st.date_input(
                "Início de Vigência *",
                format="DD/MM/YYYY",
                key="input_inicio_vig",
                on_change=atualizar_por_inicio_vigencia
            )

        with c3:
            st.date_input(
                "Fim de Vigência * (automático +1 ano, editável)",
                format="DD/MM/YYYY",
                key="input_fim_vig"
            )
            st.number_input("Prêmio Líquido (R$) *", step=100.0, format="%.2f", key="input_premio", help="Para endosso de restituição/cancelamento, pode lançar valor negativo.")
            st.number_input("Percentual de Comissão (%) *", min_value=0.0, max_value=100.0, step=0.5, format="%.2f", key="input_pct")
            comissao_calculada = calcular_comissao_total(st.session_state.input_premio, st.session_state.input_pct)
            comissao_corr_cad = calcular_comissao_corretor(st.session_state.input_corretor, comissao_calculada)
            if st.session_state.input_corretor == "MARCO":
                base_liq_cad = calcular_base_liquida_marco(comissao_calculada)
                st.markdown(
                    f"Comissão total: **{format_brl(comissao_calculada)}**  |  "
                    f"Base (-11,20%): **{format_brl(base_liq_cad)}**  |  "
                    f"Comissão MARCO (40%): **{format_brl(comissao_corr_cad)}**"
                )
            else:
                st.markdown(f"Comissão calculada automaticamente: **{format_brl(comissao_calculada)}**")

        texto_botao = "✅ Adicionar Apólice à Carteira" if st.session_state.input_tipo_doc == "Apólice" else "✅ Adicionar Endosso à Carteira"
        st.button(texto_botao, type="primary", on_click=adicionar_apolice_callback)

    st.markdown("---")

    col_imp, col_exp = st.columns(2)
    with col_imp:
        st.markdown("#### 📤 Importar Planilha Existente")
        arquivo_upload = st.file_uploader(
            "Carregar arquivo Excel (.xlsx) ou CSV (.csv) para adicionar à base",
            type=["xlsx", "xls", "csv"]
        )
        if arquivo_upload is not None:
            if st.button("📥 Confirmar Importação da Planilha"):
                try:
                    if arquivo_upload.name.endswith(".csv"):
                        df_imp = pd.read_csv(arquivo_upload)
                    else:
                        df_imp = pd.read_excel(arquivo_upload)

                    for col in COLUNAS_PADRAO:
                        if col not in df_imp.columns:
                            if col == "Tipo de Documento":
                                df_imp[col] = "Apólice"
                            elif col == "Tipo de Negócio":
                                df_imp[col] = "Seguro Novo"
                            elif col == "Corretor Responsável":
                                df_imp[col] = "CCS SEG"
                            elif col == "Status_Acao_Renovacao":
                                df_imp[col] = "Pendente"
                            else:
                                df_imp[col] = None

                    df_imp = df_imp[COLUNAS_PADRAO].copy()
                    df_imp["Nome do Cliente"] = df_imp["Nome do Cliente"].fillna("").astype(str).str.strip()
                    df_imp["Tipo de Documento"] = df_imp["Tipo de Documento"].fillna("Apólice")
                    df_imp["Tipo de Negócio"] = df_imp["Tipo de Negócio"].fillna("Seguro Novo")
                    df_imp["Corretor Responsável"] = df_imp["Corretor Responsável"].fillna("CCS SEG").astype(str).str.strip()
                    df_imp.loc[df_imp["Corretor Responsável"] == "", "Corretor Responsável"] = "CCS SEG"
                    df_imp["Status_Acao_Renovacao"] = df_imp["Status_Acao_Renovacao"].fillna("Pendente")
                    df_imp["Data de Emissão"] = pd.to_datetime(df_imp["Data de Emissão"], dayfirst=True, errors="coerce")
                    df_imp["Início de Vigência"] = pd.to_datetime(df_imp["Início de Vigência"], dayfirst=True, errors="coerce")
                    df_imp["Fim de Vigência"] = pd.to_datetime(df_imp["Fim de Vigência"], dayfirst=True, errors="coerce")
                    df_imp["Fim de Vigência"] = df_imp["Fim de Vigência"].fillna(df_imp["Início de Vigência"] + pd.DateOffset(years=1))

                    df_imp["Mês de Produção"] = df_imp["Mês de Produção"].fillna(
                        df_imp["Data de Emissão"].dt.month.map(MESES_PT)
                    )
                    df_imp["Ano de Produção"] = pd.to_numeric(df_imp["Ano de Produção"], errors="coerce").fillna(
                        df_imp["Data de Emissão"].dt.year
                    ).astype(int)

                    df_imp["Prêmio Líquido"] = pd.to_numeric(df_imp["Prêmio Líquido"], errors="coerce").fillna(0.0)
                    df_imp["Percentual de Comissão (%)"] = pd.to_numeric(df_imp["Percentual de Comissão (%)"], errors="coerce").fillna(0.0)
                    com_imp_calc = (df_imp["Prêmio Líquido"] * (df_imp["Percentual de Comissão (%)"] / 100.0)).round(2)
                    df_imp["Valor da Comissão a Receber"] = pd.to_numeric(df_imp["Valor da Comissão a Receber"], errors="coerce").fillna(com_imp_calc)

                    df_atualizado = pd.concat(
                        [padronizar_colunas_df(st.session_state.carteira_df), df_imp],
                        ignore_index=True
                    )
                    salvar_dados_persistentes(df_atualizado)
                    st.success(f"{len(df_imp)} registros importados e salvos com sucesso!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Erro ao ler a planilha: {e}")

    with col_exp:
        st.markdown("#### 💾 Backup / Planilha Modelo")
        st.caption("Baixe uma cópia de segurança em Excel a qualquer momento.")
        df_para_baixar = padronizar_colunas_df(st.session_state.carteira_df)
        if not df_para_baixar.empty:
            for col_dt in ["Data de Emissão", "Início de Vigência", "Fim de Vigência"]:
                df_para_baixar[col_dt] = pd.to_datetime(df_para_baixar[col_dt]).dt.strftime("%d/%m/%Y")

        st.download_button(
            label="⬇️ Baixar Planilha Excel (.xlsx)",
            data=exportar_excel(df_para_baixar),
            file_name=f"carteira_seguros_{datetime.now().strftime('%Y%m%d')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

    st.markdown("---")
    st.subheader("📝 Editar ou Excluir Registros Cadastrados (Agrupados por Segurado)")

    df_atual_base = padronizar_colunas_df(st.session_state.carteira_df)
    if df_atual_base.empty:
        st.info("Nenhum registro cadastrado ainda. Preencha o formulário acima ou importe uma planilha.")
    else:
        st.caption("Selecione ou digite o nome do segurado para autocompletar, ou escolha uma letra inicial.")

        todos_clientes_base = sorted(
            df_atual_base["Nome do Cliente"].dropna().unique(),
            key=normalizar_texto_ordenacao
        )
        letras_presentes = sorted({obter_letra_inicial(c) for c in todos_clientes_base if obter_letra_inicial(c) != "#"})
        opcoes_letras = ["Todas"] + letras_presentes + (["#"] if any(obter_letra_inicial(c) == "#" for c in todos_clientes_base) else [])

        col_ed_busca, col_ed_letra = st.columns([3, 2])
        with col_ed_busca:
            busca_edicao = st.selectbox(
                "🔎 Buscar segurado para editar (digite para filtrar):",
                options=[""] + todos_clientes_base,
                format_func=lambda x: "Selecione ou digite o nome do segurado..." if x == "" else x,
                key="busca_edicao_cliente"
            )
        with col_ed_letra:
            letra_edicao = st.selectbox(
                "🔤 Ordem alfabética (Letra inicial):",
                options=opcoes_letras,
                format_func=lambda l: "Todas as letras (A–Z)" if l == "Todas" else ("Números / Outros (#)" if l == "#" else f"Letra {l}"),
                key="filtro_letra_edicao"
            )

        filtro_ativo = bool(busca_edicao.strip()) or (letra_edicao != "Todas")

        if not filtro_ativo:
            st.info(
                f"🔒 **{len(todos_clientes_base)}** segurado(s) cadastrado(s) ({len(df_atual_base)} registro(s) no total). "
                "Digite/selecione um nome na busca acima ou escolha uma letra inicial para exibir os clientes."
            )
        else:
            clientes_ordenados = todos_clientes_base
            if letra_edicao != "Todas":
                clientes_ordenados = [c for c in clientes_ordenados if obter_letra_inicial(c) == letra_edicao]
            if busca_edicao.strip():
                clientes_ordenados = [
                    c for c in clientes_ordenados if busca_edicao.strip().lower() in c.lower()
                ]

            if not clientes_ordenados:
                st.warning("Nenhum segurado encontrado para o filtro selecionado.")
            else:
                st.caption(f"Mostrando **{len(clientes_ordenados)}** segurado(s) encontrado(s).")

                for cliente_nome in clientes_ordenados:
                    df_cli = df_atual_base[df_atual_base["Nome do Cliente"] == cliente_nome].sort_values(
                        ["Início de Vigência", "Data de Emissão"], ascending=[True, True]
                    )
                    qtd_reg = len(df_cli)
                    ult_reg = df_cli.iloc[-1]
                    fim_ult = pd.to_datetime(ult_reg["Fim de Vigência"]).strftime("%d/%m/%Y") if pd.notna(ult_reg["Fim de Vigência"]) else "-"
                    premio_total_cli = df_cli["Prêmio Líquido"].sum()

                    titulo_expander = (
                        f"👤 {cliente_nome}   |   {qtd_reg} registro(s)   |   "
                        f"Seguradora: {ult_reg['Seguradora']}   |   Vencimento atual: {fim_ult}   |   "
                        f"Prêmio acumulado: {format_brl(premio_total_cli)}"
                    )

                    chave_cli = f"{gerar_chave_cliente(cliente_nome)}_{st.session_state.base_hash_atual[:6]}"
                    with st.expander(titulo_expander, expanded=False):
                        novo_nome_cliente = st.text_input(
                            "✏️ Nome do Cliente",
                            value=cliente_nome,
                            key=f"nome_cli_edit_{chave_cli}"
                        )

                        opcoes_corr_editor = sorted(
                            set(OPCOES_CORRETOR).union(
                                {str(x).strip() for x in df_cli["Corretor Responsável"].dropna() if str(x).strip()}
                            )
                        )

                        df_cli_sem_nome = df_cli.drop(columns=["Nome do Cliente"]).reset_index(drop=True)
                        df_cli_editado = st.data_editor(
                            df_cli_sem_nome,
                            num_rows="dynamic",
                            use_container_width=True,
                            column_config={
                                "Tipo de Documento": st.column_config.SelectboxColumn("Tipo de Documento", options=["Apólice", "Endosso"]),
                                "Tipo de Negócio": st.column_config.SelectboxColumn("Tipo de Negócio", options=["Seguro Novo", "Renovação", "Endosso"]),
                                "Data de Emissão": st.column_config.DateColumn("Data de Emissão", format="DD/MM/YYYY"),
                                "Mês de Produção": st.column_config.SelectboxColumn("Mês de Produção", options=LISTA_MESES),
                                "Ano de Produção": st.column_config.NumberColumn("Ano de Produção", format="%d"),
                                "Início de Vigência": st.column_config.DateColumn("Início de Vigência", format="DD/MM/YYYY"),
                                "Fim de Vigência": st.column_config.DateColumn("Fim de Vigência", format="DD/MM/YYYY"),
                                "Corretor Responsável": st.column_config.SelectboxColumn("Corretor Responsável", options=opcoes_corr_editor),
                                "Prêmio Líquido": st.column_config.NumberColumn("Prêmio Líquido (R$)", format="R$ %.2f"),
                                "Percentual de Comissão (%)": st.column_config.NumberColumn("Comissão (%)", format="%.2f%%"),
                                "Valor da Comissão a Receber": st.column_config.NumberColumn("Comissão a Receber (R$)", format="R$ %.2f"),
                                "Status_Acao_Renovacao": st.column_config.SelectboxColumn("Ação Renovação", options=["Pendente", "Renovado", "Não Renovado"]),
                            },
                            key=f"editor_cli_{chave_cli}"
                        )

                        if st.button(f"💾 Salvar Alterações de {cliente_nome}", key=f"btn_save_cli_{chave_cli}"):
                            nome_final = novo_nome_cliente.strip()
                            if not nome_final:
                                st.error("O nome do cliente não pode ficar vazio.")
                            else:
                                df_restante = df_atual_base[df_atual_base["Nome do Cliente"] != cliente_nome].copy()
                                if not df_cli_editado.empty:
                                    df_cli_editado.insert(0, "Nome do Cliente", nome_final)
                                    df_cli_editado["Valor da Comissão a Receber"] = (
                                        pd.to_numeric(df_cli_editado["Prêmio Líquido"], errors="coerce").fillna(0.0) *
                                        (pd.to_numeric(df_cli_editado["Percentual de Comissão (%)"], errors="coerce").fillna(0.0) / 100.0)
                                    ).round(2)
                                    df_novo_total = pd.concat([df_restante, df_cli_editado], ignore_index=True)
                                else:
                                    df_novo_total = df_restante.reset_index(drop=True)

                                salvar_dados_persistentes(df_novo_total)
                                st.success(f"Registros de **{nome_final}** atualizados permanentemente!")
                                st.rerun()

# ==========================================
# ABA 3: RENOVAÇÕES
# ==========================================
with aba_renovacoes:
    st.subheader("🔄 Registrar Renovação de Segurado")
    st.caption("Digite o nome do segurado para autocompletar, puxar os dados atualizados da base e registrar o novo ciclo.")

    if st.session_state.msg_erro_renovacao:
        st.error(st.session_state.msg_erro_renovacao)
    if st.session_state.msg_sucesso_renovacao:
        st.success(st.session_state.msg_sucesso_renovacao)

    df_base_ren_all = padronizar_colunas_df(st.session_state.carteira_df)
    hash_atual_ren = calcular_assinatura_base(df_base_ren_all)
    df_base_ren = df_base_ren_all[df_base_ren_all["Tipo de Documento"] == "Apólice"].copy()

    if df_base_ren.empty:
        st.info("📭 Nenhuma apólice cadastrada na carteira ainda. Cadastre primeiro na aba **➕ Lançar / Gerenciar Dados**.")
    else:
        clientes_ren_lista = sorted(
            df_base_ren["Nome do Cliente"].dropna().unique(),
            key=normalizar_texto_ordenacao
        )
        opcoes_busca_ren = [""] + clientes_ren_lista
        valor_busca_atual = st.session_state.get("busca_ren_nome", "")
        if valor_busca_atual not in opcoes_busca_ren:
            st.session_state.busca_ren_nome = ""

        busca_ren_nome = st.selectbox(
            "🔎 Buscar segurado pelo nome (digite para filtrar):",
            options=opcoes_busca_ren,
            format_func=lambda x: "Digite ou selecione o nome do segurado..." if x == "" else x,
            key="busca_ren_nome"
        )

        if not str(busca_ren_nome).strip():
            st.session_state.ren_idx_carregado = None
            st.session_state.ren_chave_carregada = None
            st.info("Selecione ou digite o nome do segurado acima para carregar a apólice base e registrar a renovação.")
        else:
            df_correspondentes = df_base_ren[
                df_base_ren["Nome do Cliente"].str.contains(str(busca_ren_nome).strip(), case=False, na=False)
            ].copy()

            if df_correspondentes.empty:
                st.session_state.ren_idx_carregado = None
                st.session_state.ren_chave_carregada = None
                st.warning(f"Nenhum segurado encontrado com o termo **'{busca_ren_nome}'**.")
            else:
                clientes_encontrados = sorted(
                    df_correspondentes["Nome do Cliente"].dropna().unique(),
                    key=normalizar_texto_ordenacao
                )

                if len(clientes_encontrados) == 1:
                    cliente_escolhido_ren = clientes_encontrados[0]
                else:
                    cliente_escolhido_ren = st.radio(
                        "Foram encontrados mais de um segurado. Escolha o cliente:",
                        options=clientes_encontrados,
                        key="ren_cliente_escolhido_radio"
                    )

                df_apolices_cliente = df_correspondentes[
                    df_correspondentes["Nome do Cliente"] == cliente_escolhido_ren
                ].sort_values(["Fim de Vigência", "Início de Vigência", "Data de Emissão"], ascending=[False, False, False])

                indices_apolices_cliente = df_apolices_cliente.index.tolist()

                if len(indices_apolices_cliente) == 1:
                    idx_selecionado = indices_apolices_cliente[0]
                else:
                    def formatar_apolice_cliente(idx):
                        r = df_base_ren.loc[idx]
                        ini_str = pd.to_datetime(r["Início de Vigência"]).strftime("%d/%m/%Y") if pd.notna(r["Início de Vigência"]) else "-"
                        fim_str = pd.to_datetime(r["Fim de Vigência"]).strftime("%d/%m/%Y") if pd.notna(r["Fim de Vigência"]) else "-"
                        st_acao = str(r.get("Status_Acao_Renovacao", "Pendente"))
                        return (
                            f"{r['Seguradora']}  |  Vigência: {ini_str} a {fim_str}  |  "
                            f"Prêmio: {format_brl(float(r['Prêmio Líquido']))}  |  Status: {st_acao}"
                        )

                    idx_selecionado = st.radio(
                        f"O segurado **{cliente_escolhido_ren}** possui {len(indices_apolices_cliente)} apólices. Escolha qual apólice deseja renovar:",
                        options=indices_apolices_cliente,
                        format_func=formatar_apolice_cliente,
                        key=f"ren_apolice_cliente_radio_{gerar_chave_cliente(cliente_escolhido_ren)}_{hash_atual_ren[:6]}"
                    )

                chave_esperada_ren = f"{hash_atual_ren}_{idx_selecionado}"
                if idx_selecionado is not None and st.session_state.ren_chave_carregada != chave_esperada_ren:
                    preencher_campos_renovacao_por_idx(idx_selecionado, hash_atual_ren)

                reg_anterior = df_base_ren.loc[idx_selecionado]
                premio_ant_ren = float(reg_anterior["Prêmio Líquido"])
                comissao_ant_ren = float(reg_anterior["Valor da Comissão a Receber"])

                st.markdown("#### 📋 Dados da Apólice Anterior (Base)")
                m1, m2, m3, m4, m5 = st.columns(5)
                m1.metric("Seguradora Anterior", str(reg_anterior["Seguradora"]))
                m2.metric(
                    "Fim Vigência Anterior",
                    pd.to_datetime(reg_anterior["Fim de Vigência"]).strftime("%d/%m/%Y") if pd.notna(reg_anterior["Fim de Vigência"]) else "-"
                )
                m3.metric("Prêmio Anterior", format_brl(premio_ant_ren))
                m4.metric("Comissão (%) Anterior", f"{float(reg_anterior['Percentual de Comissão (%)']):.2f}%")
                m5.metric("Comissão Anterior (R$)", format_brl(comissao_ant_ren))

                st.markdown("#### ✍️ Dados da Nova Apólice (Renovação)")
                with st.container(border=True):
                    rc1, rc2, rc3 = st.columns(3)
                    with rc1:
                        st.text_input("Segurado", value=str(reg_anterior["Nome do Cliente"]), disabled=True)
                        campo_autocomplete_cadastro(
                            label="Seguradora (Renovação) *",
                            opcoes=obter_lista_seguradoras_cadastradas(),
                            key_texto="ren_seguradora",
                            key_sel="ren_seguradora_auto_sel",
                            placeholder="Digite ou selecione a seguradora"
                        )
                        st.selectbox("Corretor Responsável *", options=OPCOES_CORRETOR, key="ren_corretor")

                    with rc2:
                        st.date_input(
                            "Data de Emissão da Renovação *",
                            format="DD/MM/YYYY",
                            key="ren_emissao",
                            on_change=atualizar_ren_producao_por_emissao
                        )
                        col_rmp, col_rap = st.columns(2)
                        with col_rmp:
                            st.selectbox("Mês de Produção *", options=LISTA_MESES, key="ren_mes_prod")
                        with col_rap:
                            st.number_input("Ano de Produção *", min_value=2000, max_value=2100, step=1, key="ren_ano_prod")

                        st.date_input(
                            "Início da Nova Vigência *",
                            format="DD/MM/YYYY",
                            key="ren_inicio_vig",
                            on_change=atualizar_ren_por_inicio_vigencia
                        )

                    with rc3:
                        st.date_input(
                            "Fim da Nova Vigência * (automático +1 ano, editável)",
                            format="DD/MM/YYYY",
                            key="ren_fim_vig"
                        )
                        st.number_input("Novo Prêmio Líquido (R$) *", min_value=0.0, step=100.0, format="%.2f", key="ren_premio")
                        st.number_input("Novo Percentual de Comissão (%) *", min_value=0.0, max_value=100.0, step=0.5, format="%.2f", key="ren_pct")

                        nova_comissao_calc = calcular_comissao_total(st.session_state.ren_premio, st.session_state.ren_pct)
                        nova_comissao_corr = calcular_comissao_corretor(st.session_state.ren_corretor, nova_comissao_calc)
                        if st.session_state.ren_corretor == "MARCO":
                            base_liq_ren = calcular_base_liquida_marco(nova_comissao_calc)
                            st.markdown(
                                f"Nova Comissão total: **{format_brl(nova_comissao_calc)}**  |  "
                                f"Base (-11,20%): **{format_brl(base_liq_ren)}**  |  "
                                f"Comissão MARCO (40%): **{format_brl(nova_comissao_corr)}**"
                            )
                        else:
                            st.markdown(f"Nova Comissão calculada: **{format_brl(nova_comissao_calc)}**")

                    diff_p_prev = st.session_state.ren_premio - premio_ant_ren
                    var_p_prev = (diff_p_prev / premio_ant_ren * 100) if premio_ant_ren > 0 else 0.0
                    diff_c_prev = nova_comissao_calc - comissao_ant_ren
                    var_c_prev = (diff_c_prev / comissao_ant_ren * 100) if comissao_ant_ren > 0 else 0.0

                    st.info(
                        f"📊 **Prévia da Renovação vs. Apólice Anterior:** "
                        f"Prêmio: **{format_brl(diff_p_prev)}** ({var_p_prev:+.1f}%)  |  "
                        f"Comissão Total: **{format_brl(diff_c_prev)}** ({var_c_prev:+.1f}%)"
                    )

                    st.button("🔄 Confirmar e Salvar Renovação", type="primary", on_click=registrar_renovacao_callback)

        st.markdown("---")
        st.subheader("📑 Histórico Comparativo das Renovações Realizadas")
        df_proc_ren = processar_dados(st.session_state.carteira_df)
        df_pares_ren = gerar_comparativo_renovacoes(df_proc_ren)

        if df_pares_ren.empty:
            st.caption("Nenhuma renovação comparada registrada ainda. Ao salvar uma renovação acima, o comparativo aparecerá aqui e no Dashboard.")
        else:
            df_pares_exib = df_pares_ren.copy()
            for c_brl in ["Prêmio Anterior (R$)", "Prêmio Renovado (R$)", "Dif. Prêmio (R$)", "Comissão Anterior (R$)", "Comissão Renovada (R$)", "Dif. Comissão (R$)"]:
                df_pares_exib[c_brl] = df_pares_exib[c_brl].apply(format_brl)
            df_pares_exib["Var. Prêmio (%)"] = df_pares_exib["Var. Prêmio (%)"].apply(lambda x: f"{x:+.1f}%")
            df_pares_exib["Var. Comissão (%)"] = df_pares_exib["Var. Comissão (%)"].apply(lambda x: f"{x:+.1f}%")
            df_pares_exib.drop(columns=["Ano_Prod_Ren"], inplace=True)
            st.dataframe(df_pares_exib, use_container_width=True, hide_index=True)

# ==========================================
# ABA 4: AGENDA POR MÊS DE EMISSÃO
# ==========================================
with aba_mes_emissao:
    st.subheader("📅 Segurados Organizados por Mês de Emissão")
    st.caption(
        "Exibe os seguros ativos de cada mês de emissão acompanhando a base de dados. Quando um seguro é renovado, "
        "a vigência antiga é substituída pelas datas da renovação. Clientes com mais de uma apólice possuem menu suspenso diretamente na tabela."
    )

    df_agenda_base = padronizar_colunas_df(st.session_state.carteira_df)
    df_agenda_ap = df_agenda_base[df_agenda_base["Tipo de Documento"] == "Apólice"].copy()

    if df_agenda_ap.empty:
        st.info("📭 Nenhuma apólice cadastrada ainda. Cadastre na aba **➕ Lançar / Gerenciar Dados**.")
    else:
        df_agenda_ap["Data de Emissão"] = pd.to_datetime(df_agenda_ap["Data de Emissão"], errors="coerce")
        df_agenda_ap["Início de Vigência"] = pd.to_datetime(df_agenda_ap["Início de Vigência"], errors="coerce")
        df_agenda_ap["Fim de Vigência"] = pd.to_datetime(df_agenda_ap["Fim de Vigência"], errors="coerce")

        df_ren_agenda = df_agenda_ap[df_agenda_ap["Tipo de Negócio"] == "Renovação"]
        indices_substituidos = set()

        for idx_r, row_r in df_agenda_ap.iterrows():
            if str(row_r.get("Status_Acao_Renovacao", "")).strip() == "Renovado":
                ren_cli = df_ren_agenda[
                    (df_ren_agenda["Nome do Cliente"] == row_r["Nome do Cliente"]) &
                    (df_ren_agenda.index != idx_r)
                ]
                if not ren_cli.empty:
                    if pd.isna(row_r["Fim de Vigência"]) or (ren_cli["Fim de Vigência"] > row_r["Fim de Vigência"]).any():
                        indices_substituidos.add(idx_r)
            elif row_r["Tipo de Negócio"] != "Renovação" and pd.notna(row_r["Fim de Vigência"]):
                ren_mesma_seg = df_ren_agenda[
                    (df_ren_agenda["Nome do Cliente"] == row_r["Nome do Cliente"]) &
                    (df_ren_agenda["Seguradora"] == row_r["Seguradora"]) &
                    (df_ren_agenda["Fim de Vigência"] > row_r["Fim de Vigência"])
                ]
                if not ren_mesma_seg.empty:
                    indices_substituidos.add(idx_r)

        df_agenda_ativas = df_agenda_ap[~df_agenda_ap.index.isin(indices_substituidos)].copy()
        df_agenda_ativas["Mes_Emissao_Num"] = df_agenda_ativas["Data de Emissão"].dt.month

        clientes_agenda_lista = sorted(
            df_agenda_ativas["Nome do Cliente"].dropna().unique(),
            key=normalizar_texto_ordenacao
        )
        opcoes_agenda_busca = [""] + clientes_agenda_lista
        if st.session_state.get("busca_agenda_mes", "") not in opcoes_agenda_busca:
            st.session_state.busca_agenda_mes = ""

        col_f1, col_f2 = st.columns([3, 2])
        with col_f1:
            busca_agenda = st.selectbox(
                "🔎 Buscar segurado na agenda (digite para filtrar):",
                options=opcoes_agenda_busca,
                format_func=lambda x: "Todos os segurados (ou digite para filtrar)..." if x == "" else x,
                key="busca_agenda_mes"
            )
        with col_f2:
            mes_filtro_agenda = st.selectbox(
                "Filtrar por mês:",
                options=[0] + list(MESES_COMPLETOS_PT.keys()),
                format_func=lambda m: "Todos os meses" if m == 0 else MESES_COMPLETOS_PT[m],
                key="filtro_mes_agenda"
            )

        if str(busca_agenda).strip():
            df_agenda_ativas = df_agenda_ativas[
                df_agenda_ativas["Nome do Cliente"].str.contains(str(busca_agenda).strip(), case=False, na=False)
            ]

        meses_a_exibir = list(range(1, 13)) if mes_filtro_agenda == 0 else [mes_filtro_agenda]
        encontrou_algum = False

        for mes_num in meses_a_exibir:
            df_mes = df_agenda_ativas[df_agenda_ativas["Mes_Emissao_Num"] == mes_num].copy()
            if df_mes.empty:
                continue

            encontrou_algum = True
            df_mes = df_mes.sort_values(["Data de Emissão", "Nome do Cliente", "Seguradora"], ascending=[True, True, True])

            qtd_segurados_unicos = df_mes["Nome do Cliente"].nunique()
            qtd_apolices_mes = len(df_mes)
            titulo_mes = (
                f"📆 {MESES_COMPLETOS_PT[mes_num]}   ({qtd_segurados_unicos} segurado(s))"
                if qtd_segurados_unicos == qtd_apolices_mes
                else f"📆 {MESES_COMPLETOS_PT[mes_num]}   ({qtd_segurados_unicos} segurado(s) | {qtd_apolices_mes} apólice(s))"
            )

            with st.expander(titulo_mes, expanded=True):
                html_rows = []
                td_style = "padding:10px; border-bottom:1px solid #e5e7eb; vertical-align:top;"

                for cliente_nome, grupo_cli in df_mes.groupby("Nome do Cliente", sort=False):
                    grupo_ord = grupo_cli.sort_values(["Data de Emissão", "Seguradora"])
                    primeira = grupo_ord.iloc[0]

                    nome_esc = html.escape(str(cliente_nome))
                    seg_esc = html.escape(str(primeira["Seguradora"]))
                    dt_em = primeira["Data de Emissão"].strftime("%d/%m/%Y") if pd.notna(primeira["Data de Emissão"]) else "-"
                    dt_ini = primeira["Início de Vigência"].strftime("%d/%m/%Y") if pd.notna(primeira["Início de Vigência"]) else "-"
                    dt_fim = primeira["Fim de Vigência"].strftime("%d/%m/%Y") if pd.notna(primeira["Fim de Vigência"]) else "-"

                    if len(grupo_ord) == 1:
                        html_rows.append(
                            f"<tr>"
                            f"<td style='{td_style}'>{nome_esc}</td>"
                            f"<td style='{td_style}'>{seg_esc}</td>"
                            f"<td style='{td_style}'>{dt_em}</td>"
                            f"<td style='{td_style}'>{dt_ini}</td>"
                            f"<td style='{td_style}'>{dt_fim}</td>"
                            f"</tr>"
                        )
                    else:
                        sub_linhas = "".join(
                            f"<div style='padding: 5px 0; border-top: 1px solid #e5e7eb;'>"
                            f"<b>Seguradora:</b> {html.escape(str(r_sub['Seguradora']))} &nbsp;|&nbsp; "
                            f"<b>Emissão:</b> {r_sub['Data de Emissão'].strftime('%d/%m/%Y') if pd.notna(r_sub['Data de Emissão']) else '-'} &nbsp;|&nbsp; "
                            f"<b>Início:</b> {r_sub['Início de Vigência'].strftime('%d/%m/%Y') if pd.notna(r_sub['Início de Vigência']) else '-'} &nbsp;|&nbsp; "
                            f"<b>Fim:</b> {r_sub['Fim de Vigência'].strftime('%d/%m/%Y') if pd.notna(r_sub['Fim de Vigência']) else '-'}"
                            f"</div>"
                            for _, r_sub in grupo_ord.iterrows()
                        )
                        html_rows.append(
                            f"<tr>"
                            f"<td style='{td_style}'>"
                            f"<details>"
                            f"<summary style='cursor:pointer; font-weight:600;'>{nome_esc} ({len(grupo_ord)} apólices)</summary>"
                            f"<div style='margin-top:6px; padding:8px; background:#f8fafc; border-radius:6px; font-size:0.9em;'>{sub_linhas}</div>"
                            f"</details>"
                            f"</td>"
                            f"<td style='{td_style}'>{seg_esc}</td>"
                            f"<td style='{td_style}'>{dt_em}</td>"
                            f"<td style='{td_style}'>{dt_ini}</td>"
                            f"<td style='{td_style}'>{dt_fim}</td>"
                            f"</tr>"
                        )

                tabela_html = (
                    "<div style='overflow-x:auto; border:1px solid #e5e7eb; border-radius:8px;'>"
                    "<table style='width:100%; border-collapse:collapse; font-size:0.95em;'>"
                    "<thead>"
                    "<tr style='background:#f3f4f6; text-align:left; border-bottom:1px solid #d1d5db;'>"
                    "<th style='padding:10px;'>Nome do Cliente</th>"
                    "<th style='padding:10px;'>Seguradora</th>"
                    "<th style='padding:10px;'>Data de Emissão</th>"
                    "<th style='padding:10px;'>Início de Vigência</th>"
                    "<th style='padding:10px;'>Fim de Vigência</th>"
                    "</tr>"
                    "</thead>"
                    "<tbody style='line-height:1.5;'>"
                    + "".join(html_rows)
                    + "</tbody></table></div>"
                )
                st.markdown(tabela_html, unsafe_allow_html=True)

        if not encontrou_algum:
            st.info("Nenhum segurado encontrado para o filtro selecionado.")

# ==========================================
# ABA 1: DASHBOARD
# ==========================================
with aba_dashboard:
    if st.session_state.carteira_df.empty:
        st.info("📭 O dashboard está vazio no momento. Vá até a aba **➕ Lançar / Gerenciar Dados** para cadastrar suas primeiras apólices ou importar uma planilha.")
    else:
        df = processar_dados(st.session_state.carteira_df)

        st.sidebar.header("🔍 Filtros do Dashboard")

        anos_disponiveis = sorted(df["Ano_Prod_Int"].dropna().unique().astype(int), reverse=True)
        if not anos_disponiveis:
            anos_disponiveis = [datetime.now().year]

        ano_atual_sel = st.sidebar.selectbox("Ano Principal (KPIs e Gráficos)", anos_disponiveis, index=0)

        opcoes_ano_comp = [a for a in anos_disponiveis if a != ano_atual_sel]
        if opcoes_ano_comp:
            ano_anterior_sel = st.sidebar.selectbox("Comparar com o Ano", opcoes_ano_comp, index=0)
        else:
            ano_anterior_sel = None

        meses_sel = st.sidebar.multiselect(
            "Mês de Produção",
            options=list(MESES_PT.keys()),
            format_func=lambda x: MESES_PT[x],
            default=list(MESES_PT.keys())
        )

        docs_unicos = sorted(df["Tipo de Documento"].dropna().unique())
        docs_sel = st.sidebar.multiselect(
            "Tipo de Documento",
            options=docs_unicos,
            default=docs_unicos
        )

        tipos_unicos = sorted(df["Tipo de Negócio"].dropna().unique())
        tipos_sel = st.sidebar.multiselect(
            "Tipo de Negócio",
            options=tipos_unicos,
            default=tipos_unicos
        )

        seguradoras_unicas = sorted(df["Seguradora"].dropna().unique())
        seguradoras_sel = st.sidebar.multiselect(
            "Seguradora",
            options=seguradoras_unicas,
            default=seguradoras_unicas
        )

        corretores_unicos = sorted(df["Corretor Responsável"].dropna().unique())
        corretores_sel = st.sidebar.multiselect(
            "Corretor Responsável",
            options=corretores_unicos,
            default=corretores_unicos
        )

        status_unicos = sorted(df["Status_Renovacao"].dropna().unique())
        status_sel = st.sidebar.multiselect(
            "Status de Renovação",
            options=status_unicos,
            default=status_unicos
        )

        df_filtrado_geral = df[
            (df["Mes_Num"].isin(meses_sel)) &
            (df["Tipo de Documento"].isin(docs_sel)) &
            (df["Tipo de Negócio"].isin(tipos_sel)) &
            (df["Seguradora"].isin(seguradoras_sel)) &
            (df["Corretor Responsável"].isin(corretores_sel))
        ]

        df_ano_atual = df_filtrado_geral[
            (df_filtrado_geral["Ano_Prod_Int"] == ano_atual_sel) &
            (df_filtrado_geral["Status_Renovacao"].isin(status_sel))
        ]

        # ==========================================
        # CONSULTA POR MÊS E ANO (BASEADO NOS DADOS CADASTRADOS)
        # ==========================================
        with st.container(border=True):
            st.markdown("#### 🗓️ Consulta por Mês e Ano (Dados Cadastrados)")
            anos_base_dash = sorted(df["Ano_Prod_Int"].dropna().unique().astype(int), reverse=True)
            opcoes_ano_dash = ["Todos"] + anos_base_dash

            col_da, col_dm = st.columns(2)
            with col_da:
                ano_dash_sel = st.selectbox(
                    "Ano de Produção",
                    options=opcoes_ano_dash,
                    format_func=lambda a: "Todos os anos" if a == "Todos" else str(a),
                    key="dash_sel_ano_prod"
                )

            df_base_mes_dash = df if ano_dash_sel == "Todos" else df[df["Ano_Prod_Int"] == ano_dash_sel]
            meses_base_dash = sorted(df_base_mes_dash["Mes_Num"].dropna().unique().astype(int))
            opcoes_mes_dash = ["Todos"] + meses_base_dash

            with col_dm:
                mes_dash_sel = st.selectbox(
                    "Mês de Produção",
                    options=opcoes_mes_dash,
                    format_func=lambda m: "Todos os meses" if m == "Todos" else f"{MESES_PT[m]} — {MESES_COMPLETOS_PT[m]}",
                    key="dash_sel_mes_prod"
                )

            df_recorte_ma = df_base_mes_dash.copy()
            if mes_dash_sel != "Todos":
                df_recorte_ma = df_recorte_ma[df_recorte_ma["Mes_Num"] == mes_dash_sel]

            premio_ma_d = float(pd.to_numeric(df_recorte_ma["Prêmio Líquido"], errors="coerce").fillna(0.0).sum())
            comissao_ma_d = float(pd.to_numeric(df_recorte_ma["Valor da Comissão a Receber"], errors="coerce").fillna(0.0).sum())
            comissao_marco_ma_d = float(
                pd.to_numeric(
                    df_recorte_ma[df_recorte_ma["Corretor Responsável"].astype(str).str.strip().str.upper() == "MARCO"]["Comissao_Corretor"],
                    errors="coerce"
                ).fillna(0.0).sum()
            )

            rm1, rm2, rm3, rm4 = st.columns(4)
            rm1.metric("Prêmio Líquido (Período)", format_brl(premio_ma_d))
            rm2.metric("Comissão a Receber (Período)", format_brl(comissao_ma_d))
            rm3.metric("Comissão MARCO — 40% s/ Base Líq. (Período)", format_brl(comissao_marco_ma_d))
            rm4.metric("Registros (Período)", f"{len(df_recorte_ma)}")

        st.markdown("---")

        # ==========================================
        # ALERTAS DE RENOVAÇÃO (FILTRO 10, 15 OU 30 DIAS)
        # ==========================================
        col_al_tit, col_al_filt = st.columns([3, 2], vertical_alignment="center")
        with col_al_filt:
            prazo_alerta_dias = st.radio(
                "Janela de vencimento:",
                options=[10, 15, 30],
                format_func=lambda d: f"{d} dias",
                horizontal=True,
                key="filtro_prazo_alerta_dias"
            )

        with col_al_tit:
            st.subheader(f"🔔 Alertas de Renovação — Vencimento nos Próximos {prazo_alerta_dias} Dias")

        alertas_prazo = df[
            (df["Tipo de Documento"] == "Apólice") &
            (df["Status_Acao_Renovacao"].astype(str).str.strip() == "Pendente") &
            (df["Dias_Para_Vencer"] >= 0) &
            (df["Dias_Para_Vencer"] <= prazo_alerta_dias) &
            (df["Seguradora"].isin(seguradoras_sel)) &
            (df["Corretor Responsável"].isin(corretores_sel))
        ]

        if alertas_prazo.empty:
            st.success(f"✅ Nenhuma apólice pendente vencendo nos próximos {prazo_alerta_dias} dias.")
        else:
            st.warning(f"Atenção: Existem **{len(alertas_prazo)}** apólices a menos de {prazo_alerta_dias} dias do fim da vigência.")
            alertas_ordenados = alertas_prazo.sort_values("Dias_Para_Vencer")

            for row_idx, r_alerta in alertas_ordenados.iterrows():
                with st.container(border=True):
                    ca1, ca2, ca3, ca4, ca5, ca6 = st.columns([2.2, 1.3, 1.3, 1.2, 1.4, 2.0], vertical_alignment="center")
                    ca1.markdown(f"**{r_alerta['Nome do Cliente']}**")
                    ca2.caption(f"Seguradora: **{r_alerta['Seguradora']}**")
                    ca3.caption(f"Corretor: **{r_alerta['Corretor Responsável']}**")
                    fim_al_str = r_alerta["Fim de Vigência"].strftime("%d/%m/%Y") if pd.notna(r_alerta["Fim de Vigência"]) else "-"
                    ca4.caption(f"Vence: **{fim_al_str}** ({int(r_alerta['Dias_Para_Vencer'])}d)")
                    ca5.caption(f"Prêmio: **{format_brl(r_alerta['Prêmio Líquido'])}**")

                    chave_sel_al = f"alerta_sel_{row_idx}_{st.session_state.base_hash_atual[:6]}"
                    ca6.selectbox(
                        "Status da renovação",
                        options=["-- Selecione --", "Renovar", "Não Renovar"],
                        key=chave_sel_al,
                        on_change=marcar_acao_alerta_callback,
                        args=(chave_sel_al, row_idx),
                        label_visibility="collapsed"
                    )

        st.markdown("---")

        # ==========================================
        # COMPARATIVO DE CRESCIMENTO MÊS A MÊS
        # ==========================================
        titulo_comp = (
            f"📈 Comparativo de Crescimento Mês a Mês ({ano_anterior_sel} vs. {ano_atual_sel})"
            if ano_anterior_sel is not None else f"📈 Evolução Mensal da Produção ({ano_atual_sel})"
        )
        st.subheader(titulo_comp)

        metrica_grafico = st.radio(
            "Selecione o indicador para análise:",
            ["Prêmio Líquido", "Valor da Comissão a Receber"],
            horizontal=True
        )

        grp_atual = df_filtrado_geral[df_filtrado_geral["Ano_Prod_Int"] == ano_atual_sel].groupby("Mes_Num")[metrica_grafico].sum().reset_index()

        if ano_anterior_sel is not None:
            grp_ant = df_filtrado_geral[df_filtrado_geral["Ano_Prod_Int"] == ano_anterior_sel].groupby("Mes_Num")[metrica_grafico].sum().reset_index()
            meses_com_lancamento = sorted(set(grp_atual["Mes_Num"]).union(set(grp_ant["Mes_Num"])))
        else:
            grp_ant = pd.DataFrame(columns=["Mes_Num", metrica_grafico])
            meses_com_lancamento = sorted(set(grp_atual["Mes_Num"]))

        if not meses_com_lancamento:
            st.info("Nenhum lançamento encontrado para os filtros selecionados.")
        else:
            base_meses_reais = pd.DataFrame({
                "Mes_Num": meses_com_lancamento,
                "Mês": [MESES_PT[m] for m in meses_com_lancamento]
            })

            comp_df = (
                base_meses_reais
                .merge(grp_ant, on="Mes_Num", how="left")
                .merge(grp_atual, on="Mes_Num", how="left", suffixes=("_Ant", "_Atual"))
            )
            comp_df.fillna(0.0, inplace=True)

            if ano_anterior_sel is not None:
                def calcular_variacao_real(row):
                    v_ant = row[f"{metrica_grafico}_Ant"]
                    v_atu = row[f"{metrica_grafico}_Atual"]
                    if v_ant > 0 and v_atu > 0:
                        return ((v_atu - v_ant) / v_ant) * 100
                    elif v_ant > 0 and v_atu == 0:
                        return -100.0
                    else:
                        return None

                comp_df["Crescimento (%)"] = comp_df.apply(calcular_variacao_real, axis=1)

                col_g1, col_g2 = st.columns([3, 2])

                with col_g1:
                    fig_comp = go.Figure()
                    fig_comp.add_trace(go.Bar(
                        x=comp_df["Mês"],
                        y=comp_df[f"{metrica_grafico}_Ant"],
                        name=str(ano_anterior_sel),
                        marker_color="#94a3b8",
                        text=[format_brl(v) if v > 0 else "" for v in comp_df[f"{metrica_grafico}_Ant"]],
                        textposition="auto"
                    ))
                    fig_comp.add_trace(go.Bar(
                        x=comp_df["Mês"],
                        y=comp_df[f"{metrica_grafico}_Atual"],
                        name=str(ano_atual_sel),
                        marker_color="#1e3a8a",
                        text=[format_brl(v) if v > 0 else "" for v in comp_df[f"{metrica_grafico}_Atual"]],
                        textposition="auto"
                    ))
                    fig_comp.update_layout(
                        title=f"{metrica_grafico} por Mês Lançado — {ano_anterior_sel} vs. {ano_atual_sel}",
                        barmode="group",
                        xaxis_title="Mês de Produção Lançado",
                        yaxis_title="Valor (R$)",
                        legend_title="Ano",
                        height=400,
                        margin=dict(l=20, r=20, t=50, b=20)
                    )
                    st.plotly_chart(fig_comp, use_container_width=True)

                with col_g2:
                    df_var_valida = comp_df.dropna(subset=["Crescimento (%)"])
                    if df_var_valida.empty:
                        st.info(f"Ainda não há meses em comum lançados entre {ano_anterior_sel} e {ano_atual_sel} para calcular a variação percentual.")
                    else:
                        cores_cresc = ["#16a34a" if v >= 0 else "#dc2626" for v in df_var_valida["Crescimento (%)"]]
                        fig_cresc = go.Figure(go.Bar(
                            x=df_var_valida["Mês"],
                            y=df_var_valida["Crescimento (%)"],
                            marker_color=cores_cresc,
                            text=[f"{v:+.1f}%" for v in df_var_valida["Crescimento (%)"]],
                            textposition="outside"
                        ))
                        fig_cresc.update_layout(
                            title=f"Variação (%) nos Meses Comparáveis ({ano_anterior_sel} → {ano_atual_sel})",
                            xaxis_title="Mês de Produção",
                            yaxis_title="Crescimento (%)",
                            height=400,
                            margin=dict(l=20, r=20, t=50, b=20)
                        )
                        st.plotly_chart(fig_cresc, use_container_width=True)

                with st.expander("📋 Ver Tabela Detalhada do Comparativo Mensal"):
                    tabela_yoy = comp_df[["Mês", f"{metrica_grafico}_Ant", f"{metrica_grafico}_Atual", "Crescimento (%)"]].copy()
                    tabela_yoy.columns = ["Mês", f"{ano_anterior_sel} (R$)", f"{ano_atual_sel} (R$)", "Crescimento (%)"]
                    tabela_yoy[f"{ano_anterior_sel} (R$)"] = tabela_yoy[f"{ano_anterior_sel} (R$)"].apply(format_brl)
                    tabela_yoy[f"{ano_atual_sel} (R$)"] = tabela_yoy[f"{ano_atual_sel} (R$)"].apply(format_brl)
                    tabela_yoy["Crescimento (%)"] = tabela_yoy["Crescimento (%)"].apply(
                        lambda x: f"{x:+.2f}%" if pd.notna(x) else "Sem base no ano anterior"
                    )
                    st.dataframe(tabela_yoy, use_container_width=True, hide_index=True)

            else:
                fig_unico = go.Figure(go.Bar(
                    x=comp_df["Mês"],
                    y=comp_df[f"{metrica_grafico}_Atual"],
                    name=str(ano_atual_sel),
                    marker_color="#1e3a8a",
                    text=[format_brl(v) for v in comp_df[f"{metrica_grafico}_Atual"]],
                    textposition="auto"
                ))
                fig_unico.update_layout(
                    title=f"{metrica_grafico} por Mês Lançado — {ano_atual_sel}",
                    xaxis_title="Mês de Produção Lançado",
                    yaxis_title="Valor (R$)",
                    height=400,
                    margin=dict(l=20, r=20, t=50, b=20)
                )
                st.plotly_chart(fig_unico, use_container_width=True)

        st.markdown("---")

        # ==========================================
        # ANALÍTICO DE RENOVAÇÕES (SEGURO ANTERIOR VS RENOVADO)
        # ==========================================
        st.subheader("🔄 Analítico Comparativo de Renovações")
        df_pares_dash = gerar_comparativo_renovacoes(df)

        if df_pares_dash.empty:
            st.info("Ainda não há apólices renovadas registradas. Use a aba **🔄 Renovações** para lançar uma renovação e liberar o comparativo entre apólice anterior e renovada.")
        else:
            p_ant_tot = df_pares_dash["Prêmio Anterior (R$)"].sum()
            p_ren_tot = df_pares_dash["Prêmio Renovado (R$)"].sum()
            var_p_tot = ((p_ren_tot - p_ant_tot) / p_ant_tot * 100) if p_ant_tot > 0 else 0.0

            c_ant_tot = df_pares_dash["Comissão Anterior (R$)"].sum()
            c_ren_tot = df_pares_dash["Comissão Renovada (R$)"].sum()
            var_c_tot = ((c_ren_tot - c_ant_tot) / c_ant_tot * 100) if c_ant_tot > 0 else 0.0

            rk1, rk2, rk3 = st.columns(3)
            rk1.metric("Total de Renovações Comparadas", f"{len(df_pares_dash)} apólices")
            rk2.metric(
                "Prêmio Líquido Renovado vs. Anterior",
                format_brl(p_ren_tot),
                delta=f"{format_brl(p_ren_tot - p_ant_tot)} ({var_p_tot:+.1f}%)"
            )
            rk3.metric(
                "Comissão Renovada vs. Anterior",
                format_brl(c_ren_tot),
                delta=f"{format_brl(c_ren_tot - c_ant_tot)} ({var_c_tot:+.1f}%)"
            )

            col_rg1, col_rg2 = st.columns([2, 3])
            with col_rg1:
                df_tipo_chart = df_ano_atual.groupby("Tipo de Negócio", as_index=False)["Prêmio Líquido"].sum()
                if not df_tipo_chart.empty:
                    fig_tipo = px.pie(
                        df_tipo_chart,
                        names="Tipo de Negócio",
                        values="Prêmio Líquido",
                        title=f"Composição da Produção ({ano_atual_sel}): Seguro Novo, Renovação e Endosso",
                        hole=0.45,
                        color_discrete_map={"Seguro Novo": "#1e3a8a", "Renovação": "#0d9488", "Endosso": "#d97706"}
                    )
                    fig_tipo.update_layout(height=360, margin=dict(l=20, r=20, t=50, b=20))
                    st.plotly_chart(fig_tipo, use_container_width=True)

            with col_rg2:
                fig_ren_bar = go.Figure()
                fig_ren_bar.add_trace(go.Bar(
                    x=df_pares_dash["Nome do Cliente"],
                    y=df_pares_dash["Prêmio Anterior (R$)"],
                    name="Prêmio Anterior",
                    marker_color="#94a3b8"
                ))
                fig_ren_bar.add_trace(go.Bar(
                    x=df_pares_dash["Nome do Cliente"],
                    y=df_pares_dash["Prêmio Renovado (R$)"],
                    name="Prêmio Renovado",
                    marker_color="#0d9488"
                ))
                fig_ren_bar.update_layout(
                    title="Comparativo Individual por Segurado (Prêmio Anterior vs. Renovado)",
                    barmode="group",
                    xaxis_title="Segurado",
                    yaxis_title="Prêmio Líquido (R$)",
                    height=360,
                    margin=dict(l=20, r=20, t=50, b=20)
                )
                st.plotly_chart(fig_ren_bar, use_container_width=True)

            df_pares_dash_exib = df_pares_dash.copy()
            for c_brl in ["Prêmio Anterior (R$)", "Prêmio Renovado (R$)", "Dif. Prêmio (R$)", "Comissão Anterior (R$)", "Comissão Renovada (R$)", "Dif. Comissão (R$)"]:
                df_pares_dash_exib[c_brl] = df_pares_dash_exib[c_brl].apply(format_brl)
            df_pares_dash_exib["Var. Prêmio (%)"] = df_pares_dash_exib["Var. Prêmio (%)"].apply(lambda x: f"{x:+.1f}%")
            df_pares_dash_exib["Var. Comissão (%)"] = df_pares_dash_exib["Var. Comissão (%)"].apply(lambda x: f"{x:+.1f}%")
            df_pares_dash_exib.drop(columns=["Ano_Prod_Ren"], inplace=True)
            st.dataframe(df_pares_dash_exib, use_container_width=True, hide_index=True)

        st.markdown("---")

        # ==========================================
        # DISTRIBUIÇÃO DA CARTEIRA (CLIQUE NA SEGURADORA -> CLIENTES)
        # ==========================================
        st.subheader(f"🏢 Distribuição da Carteira ({ano_atual_sel})")

        if not df_ano_atual.empty:
            df_seg = (
                df_ano_atual.groupby("Seguradora", as_index=False)["Prêmio Líquido"]
                .sum()
                .sort_values("Prêmio Líquido", ascending=False)
            )
            lista_seg_graf = df_seg["Seguradora"].tolist()

            fig_seg = px.pie(
                df_seg,
                names="Seguradora",
                values="Prêmio Líquido",
                title="Participação de Prêmio Líquido por Seguradora (clique na fatia para ver os clientes)",
                hole=0.45,
                color_discrete_sequence=px.colors.qualitative.Safe
            )
            fig_seg.update_layout(height=400, margin=dict(l=20, r=20, t=50, b=20))

            evento_seg = st.plotly_chart(
                fig_seg,
                use_container_width=True,
                key="grafico_distribuicao_seguradoras",
                on_select="rerun",
                selection_mode="points"
            )

            if evento_seg and hasattr(evento_seg, "selection") and evento_seg.selection.points:
                ponto_sel = evento_seg.selection.points[0]
                seg_clicada = ponto_sel.get("label", None)
                if not seg_clicada and "point_number" in ponto_sel:
                    idx_p = ponto_sel["point_number"]
                    if isinstance(idx_p, int) and 0 <= idx_p < len(lista_seg_graf):
                        seg_clicada = lista_seg_graf[idx_p]
                if seg_clicada in lista_seg_graf:
                    st.session_state.seguradora_clicada_dash = seg_clicada

            opcoes_seg_detalhe = ["-- Selecione uma seguradora --"] + lista_seg_graf
            idx_seg_atual = (
                opcoes_seg_detalhe.index(st.session_state.seguradora_clicada_dash)
                if st.session_state.seguradora_clicada_dash in lista_seg_graf
                else 0
            )

            col_sel_seg, col_limp_seg = st.columns([4, 1], vertical_alignment="bottom")
            with col_sel_seg:
                seguradora_aberta = st.selectbox(
                    "📋 Clientes da Seguradora selecionada:",
                    options=opcoes_seg_detalhe,
                    index=idx_seg_atual,
                    key="selectbox_seguradora_clientes_dash"
                )
            with col_limp_seg:
                if st.button("✖ Limpar seleção", key="btn_limpar_seg_dash"):
                    st.session_state.seguradora_clicada_dash = None
                    st.rerun()

            if seguradora_aberta != "-- Selecione uma seguradora --":
                st.session_state.seguradora_clicada_dash = seguradora_aberta
                df_cli_seg = df_ano_atual[df_ano_atual["Seguradora"] == seguradora_aberta].sort_values(
                    ["Nome do Cliente", "Início de Vigência", "Data de Emissão"],
                    ascending=[True, True, True]
                )

                total_premio_seg = float(df_cli_seg["Prêmio Líquido"].sum())
                total_com_seg = float(df_cli_seg["Valor da Comissão a Receber"].sum())
                qtd_clientes_seg = df_cli_seg["Nome do Cliente"].nunique()

                with st.container(border=True):
                    st.markdown(f"#### 👥 Clientes da Seguradora: **{seguradora_aberta}**")
                    ks1, ks2, ks3, ks4 = st.columns(4)
                    ks1.metric("Clientes Únicos", f"{qtd_clientes_seg}")
                    ks2.metric("Registros / Documentos", f"{len(df_cli_seg)}")
                    ks3.metric("Prêmio Líquido Total", format_brl(total_premio_seg))
                    ks4.metric("Comissão Total", format_brl(total_com_seg))

                    df_resumo_cli_seg = (
                        df_cli_seg.groupby("Nome do Cliente", as_index=False)
                        .agg({
                            "Tipo de Documento": "count",
                            "Prêmio Líquido": "sum",
                            "Valor da Comissão a Receber": "sum",
                            "Comissao_Corretor": "sum",
                            "Fim de Vigência": "max"
                        })
                        .rename(columns={"Tipo de Documento": "Qtd. Registros"})
                        .sort_values("Prêmio Líquido", ascending=False)
                    )

                    df_resumo_cli_seg["Fim de Vigência"] = df_resumo_cli_seg["Fim de Vigência"].dt.strftime("%d/%m/%Y").fillna("-")
                    df_resumo_cli_seg["Prêmio Líquido"] = df_resumo_cli_seg["Prêmio Líquido"].apply(format_brl)
                    df_resumo_cli_seg["Valor da Comissão a Receber"] = df_resumo_cli_seg["Valor da Comissão a Receber"].apply(format_brl)
                    df_resumo_cli_seg["Comissao_Corretor"] = df_resumo_cli_seg["Comissao_Corretor"].apply(format_brl)
                    df_resumo_cli_seg.rename(columns={"Comissao_Corretor": "Comissão Corretor"}, inplace=True)

                    st.dataframe(df_resumo_cli_seg, use_container_width=True, hide_index=True)

                    with st.expander(f"🔎 Ver lançamentos individuais de {seguradora_aberta}"):
                        df_det_seg = df_cli_seg[[
                            "Nome do Cliente", "Tipo de Documento", "Tipo de Negócio",
                            "Corretor Responsável", "Data de Emissão", "Início de Vigência",
                            "Fim de Vigência", "Prêmio Líquido", "Percentual de Comissão (%)",
                            "Valor da Comissão a Receber", "Comissao_Corretor"
                        ]].copy()
                        df_det_seg["Data de Emissão"] = df_det_seg["Data de Emissão"].dt.strftime("%d/%m/%Y").fillna("-")
                        df_det_seg["Início de Vigência"] = df_det_seg["Início de Vigência"].dt.strftime("%d/%m/%Y").fillna("-")
                        df_det_seg["Fim de Vigência"] = df_det_seg["Fim de Vigência"].dt.strftime("%d/%m/%Y").fillna("-")
                        df_det_seg["Prêmio Líquido"] = df_det_seg["Prêmio Líquido"].apply(format_brl)
                        df_det_seg["Percentual de Comissão (%)"] = df_det_seg["Percentual de Comissão (%)"].apply(lambda x: f"{x:.2f}%")
                        df_det_seg["Valor da Comissão a Receber"] = df_det_seg["Valor da Comissão a Receber"].apply(format_brl)
                        df_det_seg["Comissao_Corretor"] = df_det_seg["Comissao_Corretor"].apply(format_brl)
                        df_det_seg.rename(columns={"Comissao_Corretor": "Comissão Corretor"}, inplace=True)
                        st.dataframe(df_det_seg, use_container_width=True, hide_index=True)
        else:
            st.info("Sem dados de produção para exibir a participação por seguradora nos filtros selecionados.")

        st.markdown("---")

        # ==========================================
        # BASE DETALHADA DE CLIENTES (AGRUPADA POR SEGURADO)
        # ==========================================
        st.subheader("🗂️ Base Detalhada de Clientes (Agrupada por Segurado)")

        df_tabela = df_filtrado_geral[df_filtrado_geral["Status_Renovacao"].isin(status_sel)].copy()

        if df_tabela.empty:
            st.info("Nenhum registro encontrado para os filtros selecionados.")
        else:
            corretores_base_tabela = sorted(
                df_tabela["Corretor Responsável"].dropna().unique(),
                key=normalizar_texto_ordenacao
            )
            opcoes_corretor_dash = ["Todos"] + corretores_base_tabela

            meses_base_tabela = sorted(df_tabela["Mes_Num"].dropna().unique().astype(int))
            opcoes_mes_base_dash = ["Todos"] + meses_base_tabela

            clientes_tabela_opcoes = sorted(
                df_tabela["Nome do Cliente"].dropna().unique(),
                key=normalizar_texto_ordenacao
            )
            opcoes_busca_cli_dash = [""] + clientes_tabela_opcoes
            if st.session_state.get("busca_cliente_dash", "") not in opcoes_busca_cli_dash:
                st.session_state.busca_cliente_dash = ""

            col_db_busca, col_db_corr, col_db_mes, col_db_letra = st.columns([2.4, 1.5, 1.5, 1.6])
            with col_db_busca:
                busca_cliente = st.selectbox(
                    "🔎 Buscar cliente pelo nome (digite para filtrar):",
                    options=opcoes_busca_cli_dash,
                    format_func=lambda x: "Selecione ou digite o nome do segurado..." if x == "" else x,
                    key="busca_cliente_dash"
                )
            with col_db_corr:
                corretor_dash_sel = st.selectbox(
                    "👤 Corretor Responsável:",
                    options=opcoes_corretor_dash,
                    format_func=lambda c: "Todos os corretores" if c == "Todos" else c,
                    key="filtro_corretor_base_dash"
                )
            with col_db_mes:
                mes_base_dash_sel = st.selectbox(
                    "🗓️ Mês:",
                    options=opcoes_mes_base_dash,
                    format_func=lambda m: "Todos os meses" if m == "Todos" else f"{MESES_PT[m]} — {MESES_COMPLETOS_PT[m]}",
                    key="filtro_mes_base_dash"
                )

            df_tabela_corr = (
                df_tabela if corretor_dash_sel == "Todos"
                else df_tabela[df_tabela["Corretor Responsável"] == corretor_dash_sel]
            )
            if mes_base_dash_sel != "Todos":
                df_tabela_corr = df_tabela_corr[df_tabela_corr["Mes_Num"] == mes_base_dash_sel]

            todos_clientes_dash = sorted(
                df_tabela_corr["Nome do Cliente"].dropna().unique(),
                key=normalizar_texto_ordenacao
            )
            letras_dash = sorted({obter_letra_inicial(c) for c in todos_clientes_dash if obter_letra_inicial(c) != "#"})
            opcoes_letras_dash = ["Todas"] + letras_dash + (["#"] if any(obter_letra_inicial(c) == "#" for c in todos_clientes_dash) else [])

            with col_db_letra:
                letra_dash = st.selectbox(
                    "🔤 Ordem alfabética (Letra inicial):",
                    options=opcoes_letras_dash,
                    format_func=lambda l: "Todas as letras (A–Z)" if l == "Todas" else ("Números / Outros (#)" if l == "#" else f"Letra {l}"),
                    key="filtro_letra_dash"
                )

            filtro_dash_ativo = (
                bool(str(busca_cliente).strip())
                or (letra_dash != "Todas")
                or (corretor_dash_sel != "Todos")
                or (mes_base_dash_sel != "Todos")
            )

            if not filtro_dash_ativo:
                st.info(
                    f"🔒 **{len(todos_clientes_dash)}** segurado(s) único(s) ({len(df_tabela_corr)} registro(s) no total). "
                    "Digite/selecione o nome do segurado, selecione um corretor responsável, um mês ou uma letra inicial para exibir os detalhes."
                )
            else:
                clientes_dash_ord = todos_clientes_dash
                if letra_dash != "Todas":
                    clientes_dash_ord = [c for c in clientes_dash_ord if obter_letra_inicial(c) == letra_dash]
                if str(busca_cliente).strip():
                    clientes_dash_ord = [
                        c for c in clientes_dash_ord if str(busca_cliente).strip().lower() in c.lower()
                    ]

                if not clientes_dash_ord:
                    st.warning("Nenhum segurado encontrado para os filtros selecionados.")
                else:
                    qtd_regs_exibidos = len(df_tabela_corr[df_tabela_corr["Nome do Cliente"].isin(clientes_dash_ord)])
                    st.caption(
                        f"Exibindo **{len(clientes_dash_ord)}** segurado(s) único(s) ({qtd_regs_exibidos} registro(s)). "
                        "Clique no nome para ver todos os documentos."
                    )

                    colunas_exibicao_cli = [
                        "Status_Renovacao", "Tipo de Documento", "Tipo de Negócio", "Data de Emissão",
                        "Mês de Produção", "Ano de Produção", "Início de Vigência", "Fim de Vigência",
                        "Seguradora", "Corretor Responsável", "Prêmio Líquido",
                        "Percentual de Comissão (%)", "Valor da Comissão a Receber", "Comissao_Corretor"
                    ]

                    for cli_nome in clientes_dash_ord:
                        df_sub = df_tabela_corr[df_tabela_corr["Nome do Cliente"] == cli_nome].sort_values(
                            ["Início de Vigência", "Data de Emissão"], ascending=[True, True]
                        )
                        ult = df_sub.iloc[-1]
                        fim_str = ult["Fim de Vigência"].strftime("%d/%m/%Y") if pd.notna(ult["Fim de Vigência"]) else "-"
                        premio_cli = df_sub["Prêmio Líquido"].sum()
                        comissao_cli = df_sub["Valor da Comissão a Receber"].sum()

                        header_cli = (
                            f"👤 {cli_nome}   |   {ult['Status_Renovacao']}   |   "
                            f"{len(df_sub)} registro(s)   |   Vencimento atual: {fim_str}   |   "
                            f"Prêmio total: {format_brl(premio_cli)}   |   Comissão total: {format_brl(comissao_cli)}"
                        )

                        with st.expander(header_cli, expanded=False):
                            df_disp_cli = df_sub[colunas_exibicao_cli].copy()
                            df_disp_cli["Data de Emissão"] = df_disp_cli["Data de Emissão"].dt.strftime("%d/%m/%Y")
                            df_disp_cli["Início de Vigência"] = df_disp_cli["Início de Vigência"].dt.strftime("%d/%m/%Y")
                            df_disp_cli["Fim de Vigência"] = df_disp_cli["Fim de Vigência"].dt.strftime("%d/%m/%Y")
                            df_disp_cli["Prêmio Líquido"] = df_disp_cli["Prêmio Líquido"].apply(format_brl)
                            df_disp_cli["Percentual de Comissão (%)"] = df_disp_cli["Percentual de Comissão (%)"].apply(lambda x: f"{x:.2f}%")
                            df_disp_cli["Valor da Comissão a Receber"] = df_disp_cli["Valor da Comissão a Receber"].apply(format_brl)
                            df_disp_cli["Comissao_Corretor"] = df_disp_cli["Comissao_Corretor"].apply(format_brl)
                            df_disp_cli.rename(
                                columns={
                                    "Status_Renovacao": "Status",
                                    "Comissao_Corretor": "Comissão Corretor (R$)"
                                },
                                inplace=True
                            )

                            st.dataframe(df_disp_cli, use_container_width=True, hide_index=True)
