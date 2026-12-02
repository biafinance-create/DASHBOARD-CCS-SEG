import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, date
import requests
import base64
import io
import os
import hashlib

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
            elif col == "Status_Acao_Renovacao":
                df[col] = "Pendente"
            else:
                df[col] = None
    df = df[COLUNAS_PADRAO].copy()
    df["Nome do Cliente"] = df["Nome do Cliente"].fillna("").astype(str).str.strip()
    df["Tipo de Documento"] = df["Tipo de Documento"].fillna("Apólice")
    df["Tipo de Negócio"] = df["Tipo de Negócio"].fillna("Seguro Novo")
    df["Status_Acao_Renovacao"] = df["Status_Acao_Renovacao"].fillna("Pendente").astype(str).str.strip()
    df.loc[df["Status_Acao_Renovacao"] == "", "Status_Acao_Renovacao"] = "Pendente"
    for col_dt in ["Data de Emissão", "Início de Vigência", "Fim de Vigência"]:
        df[col_dt] = pd.to_datetime(df[col_dt], errors="coerce")
    df["Ano de Produção"] = pd.to_numeric(df["Ano de Produção"], errors="coerce").fillna(datetime.now().year).astype(int)
    df["Prêmio Líquido"] = pd.to_numeric(df["Prêmio Líquido"], errors="coerce").fillna(0.0)
    df["Percentual de Comissão (%)"] = pd.to_numeric(df["Percentual de Comissão (%)"], errors="coerce").fillna(0.0)
    df["Valor da Comissão a Receber"] = pd.to_numeric(df["Valor da Comissão a Receber"], errors="coerce").fillna(0.0)
    return df

def carregar_dados_persistentes() -> pd.DataFrame:
    """Carrega os dados salvos no GitHub (se token configurado) ou localmente."""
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
    """Salva os dados permanentemente no GitHub (sobrevive a F5 e reinicializações)."""
    df_salvar = padronizar_colunas_df(df)
    for col_dt in ["Data de Emissão", "Início de Vigência", "Fim de Vigência"]:
        if col_dt in df_salvar.columns and not df_salvar.empty:
            df_salvar[col_dt] = pd.to_datetime(df_salvar[col_dt], errors="coerce").dt.strftime("%Y-%m-%d")

    csv_buffer = df_salvar.to_csv(index=False, sep=";")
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
        df_salvar.to_csv(ARQUIVO_DADOS, index=False, sep=";", encoding="utf-8-sig")

# ==========================================
# FUNÇÕES AUXILIARES E CALLBACKS
# ==========================================
def format_brl(valor: float) -> str:
    if pd.isna(valor):
        return "R$ 0,00"
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def gerar_chave_cliente(nome: str) -> str:
    return hashlib.md5(nome.encode("utf-8")).hexdigest()[:10]

def somar_um_ano(data_base: date) -> date:
    try:
        return data_base.replace(year=data_base.year + 1)
    except ValueError:
        return data_base.replace(year=data_base.year + 1, day=28)

def atualizar_producao_por_emissao():
    dt_em = st.session_state.input_emissao
    st.session_state.input_mes_prod = MESES_PT[dt_em.month]
    st.session_state.input_ano_prod = int(dt_em.year)

def atualizar_fim_vigencia():
    st.session_state.input_fim_vig = somar_um_ano(st.session_state.input_inicio_vig)

def preencher_endosso_cliente_existente():
    cliente_sel = st.session_state.get("input_cliente_endosso_sel", "-- Digitar manualmente --")
    if cliente_sel == "-- Digitar manualmente --":
        return
    df_base = padronizar_colunas_df(st.session_state.carteira_df)
    df_cli = df_base[df_base["Nome do Cliente"] == cliente_sel].sort_values("Fim de Vigência", ascending=False)
    if not df_cli.empty:
        reg = df_cli.iloc[0]
        st.session_state.input_cliente = str(reg["Nome do Cliente"])
        st.session_state.input_seguradora = str(reg["Seguradora"])
        st.session_state.input_corretor = str(reg["Corretor Responsável"])
        st.session_state.input_pct = float(reg["Percentual de Comissão (%)"])
        if pd.notna(reg["Fim de Vigência"]):
            st.session_state.input_fim_vig = pd.to_datetime(reg["Fim de Vigência"]).date()

def atualizar_ren_producao_por_emissao():
    dt_em = st.session_state.ren_emissao
    st.session_state.ren_mes_prod = MESES_PT[dt_em.month]
    st.session_state.ren_ano_prod = int(dt_em.year)

def atualizar_ren_fim_vigencia():
    st.session_state.ren_fim_vig = somar_um_ano(st.session_state.ren_inicio_vig)

def preencher_campos_renovacao_por_idx(idx_sel):
    df_base = st.session_state.carteira_df
    if idx_sel is not None and idx_sel in df_base.index:
        reg = df_base.loc[idx_sel]
        fim_anterior = pd.to_datetime(reg["Fim de Vigência"]).date() if pd.notna(reg["Fim de Vigência"]) else date.today()
        hoje = date.today()
        st.session_state.ren_idx_carregado = idx_sel
        st.session_state.ren_seguradora = str(reg["Seguradora"])
        st.session_state.ren_corretor = str(reg["Corretor Responsável"])
        st.session_state.ren_emissao = hoje
        st.session_state.ren_mes_prod = MESES_PT[fim_anterior.month]
        st.session_state.ren_ano_prod = int(fim_anterior.year)
        st.session_state.ren_inicio_vig = fim_anterior
        st.session_state.ren_fim_vig = somar_um_ano(fim_anterior)
        st.session_state.ren_premio = float(reg["Prêmio Líquido"])
        st.session_state.ren_pct = float(reg["Percentual de Comissão (%)"])

def carregar_dados_cliente_renovacao():
    idx_sel = st.session_state.get("ren_apolice_idx", None)
    preencher_campos_renovacao_por_idx(idx_sel)

def adicionar_apolice_callback():
    nome = st.session_state.input_cliente.strip()
    seg = st.session_state.input_seguradora.strip()
    corr = st.session_state.input_corretor.strip()
    tipo_doc = st.session_state.input_tipo_doc

    if not nome or not seg or not corr:
        st.session_state.msg_erro_cadastro = "Preencha os campos obrigatórios: Nome do Cliente, Seguradora e Corretor Responsável."
        st.session_state.msg_sucesso_cadastro = ""
        return

    premio = float(st.session_state.input_premio)
    pct = float(st.session_state.input_pct)
    comissao = round(premio * (pct / 100.0), 2)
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

    st.session_state.carteira_df = pd.concat(
        [padronizar_colunas_df(st.session_state.carteira_df), novo_registro],
        ignore_index=True
    )
    salvar_dados_persistentes(st.session_state.carteira_df)

    hoje = date.today()
    st.session_state.input_cliente = ""
    st.session_state.input_seguradora = ""
    st.session_state.input_corretor = ""
    st.session_state.input_premio = 0.0
    st.session_state.input_pct = 0.0
    st.session_state.input_emissao = hoje
    st.session_state.input_mes_prod = MESES_PT[hoje.month]
    st.session_state.input_ano_prod = int(hoje.year)
    st.session_state.input_inicio_vig = hoje
    st.session_state.input_fim_vig = somar_um_ano(hoje)
    if "input_cliente_endosso_sel" in st.session_state:
        st.session_state.input_cliente_endosso_sel = "-- Digitar manualmente --"

    st.session_state.msg_erro_cadastro = ""
    st.session_state.msg_sucesso_cadastro = f"{tipo_doc} de **{nome}** salvo permanentemente!"

def registrar_renovacao_callback():
    idx_sel = st.session_state.get("ren_apolice_idx", None)
    df_base = padronizar_colunas_df(st.session_state.carteira_df)
    if idx_sel is None or idx_sel not in df_base.index:
        st.session_state.msg_erro_renovacao = "Selecione uma apólice válida para renovar."
        st.session_state.msg_sucesso_renovacao = ""
        return

    seg = st.session_state.ren_seguradora.strip()
    corr = st.session_state.ren_corretor.strip()
    if not seg or not corr:
        st.session_state.msg_erro_renovacao = "Preencha Seguradora e Corretor Responsável."
        st.session_state.msg_sucesso_renovacao = ""
        return

    nome_cliente = str(df_base.loc[idx_sel, "Nome do Cliente"]).strip()
    premio = float(st.session_state.ren_premio)
    pct = float(st.session_state.ren_pct)
    comissao = round(premio * (pct / 100.0), 2)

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

    st.session_state.carteira_df = pd.concat(
        [df_base, novo_registro_ren],
        ignore_index=True
    )
    salvar_dados_persistentes(st.session_state.carteira_df)

    st.session_state.msg_erro_renovacao = ""
    st.session_state.msg_sucesso_renovacao = f"Renovação de **{nome_cliente}** registrada e salva permanentemente!"

def marcar_acao_alerta_callback(chave_sel, row_idx):
    escolha_label = st.session_state.get(chave_sel, "-- Selecione --")
    if escolha_label == "-- Selecione --":
        return

    df_base = padronizar_colunas_df(st.session_state.carteira_df)
    if row_idx in df_base.index:
        df_base.loc[row_idx, "Status_Acao_Renovacao"] = escolha_label
        st.session_state.carteira_df = df_base
        salvar_dados_persistentes(st.session_state.carteira_df)

# Inicialização e migração segura do session_state
hoje_init = date.today()
if "carteira_df" not in st.session_state:
    st.session_state.carteira_df = carregar_dados_persistentes()
else:
    st.session_state.carteira_df = padronizar_colunas_df(st.session_state.carteira_df)

if "input_tipo_doc" not in st.session_state:
    st.session_state.input_tipo_doc = "Apólice"
if "input_cliente" not in st.session_state:
    st.session_state.input_cliente = ""
if "input_seguradora" not in st.session_state:
    st.session_state.input_seguradora = ""
if "input_corretor" not in st.session_state:
    st.session_state.input_corretor = ""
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
if "ren_seguradora" not in st.session_state:
    st.session_state.ren_seguradora = ""
if "ren_corretor" not in st.session_state:
    st.session_state.ren_corretor = ""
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
    df["Valor da Comissão a Receber"] = pd.to_numeric(df["Valor da Comissão a Receber"], errors="coerce").fillna(
        df["Prêmio Líquido"] * (df["Percentual de Comissão (%)"] / 100.0)
    )

    df["Dias_Para_Vencer"] = (df["Fim de Vigência"] - hoje).dt.days

    df_apolices_only = df[df["Tipo de Documento"] == "Apólice"]
    max_fim_map = df_apolices_only.groupby("Nome do Cliente")["Fim de Vigência"].max().to_dict()
    df["Max_Fim_Apolice"] = df["Nome do Cliente"].map(max_fim_map)
    df["Ja_Renovada"] = (df["Tipo de Documento"] == "Apólice") & (df["Fim de Vigência"] < df["Max_Fim_Apolice"])

    def classificar_status(row):
        if row["Tipo de Documento"] == "Endosso":
            return "📄 Endosso"
        if row["Ja_Renovada"] or row["Status_Acao_Renovacao"] == "Renovado":
            return "🔵 Renovada (Ciclo Anterior)"
        if row["Status_Acao_Renovacao"] == "Não Renovado":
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
    col_logo, col_titulo = st.columns([1, 9], vertical_alignment="center")
    with col_logo:
        st.image(LOGO_PATH, width=95)
    with col_titulo:
        st.markdown(
            "<h1 style='margin: 0; padding: 0;'>BEM VINDO AO ANALÍTICO CCS SEG</h1>",
            unsafe_allow_html=True
        )
else:
    st.title("BEM VINDO AO ANALÍTICO CCS SEG")

if not st.secrets.get("GITHUB_TOKEN", None):
    st.warning("⚠️ **Aviso de Armazenamento:** Configure o `GITHUB_TOKEN` nos *Secrets* do Streamlit Cloud para que seus dados fiquem salvos permanentemente ao recarregar a página.")

aba_dashboard, aba_mes_ano, aba_cadastro, aba_renovacoes, aba_mes_emissao = st.tabs([
    "📊 Dashboard",
    "🗓️ Mês e Ano",
    "➕ Lançar / Gerenciar Dados",
    "🔄 Renovações",
    "📅 Agenda por Mês"
])

# ==========================================
# NOVA ABA: ESCOLHA DO MÊS E DO ANO (BASEADO NOS DADOS CADASTRADOS)
# ==========================================
with aba_mes_ano:
    st.subheader("🗓️ Consulta por Mês e Ano de Produção")
    st.caption("Escolha o ano e o mês de produção com base nos lançamentos cadastrados na carteira.")

    if st.session_state.carteira_df.empty:
        st.info("📭 Nenhum registro cadastrado ainda. Vá até a aba **➕ Lançar / Gerenciar Dados** para cadastrar suas apólices ou importar uma planilha.")
    else:
        df_ma_base = processar_dados(st.session_state.carteira_df)

        anos_cadastrados = sorted(df_ma_base["Ano_Prod_Int"].dropna().unique().astype(int), reverse=True)
        opcoes_ano_ma = ["Todos"] + anos_cadastrados

        col_sel_a, col_sel_m = st.columns(2)
        with col_sel_a:
            ano_ma_sel = st.selectbox(
                "Selecione o Ano de Produção:",
                options=opcoes_ano_ma,
                format_func=lambda a: "Todos os anos" if a == "Todos" else str(a),
                key="sel_ano_mes_ano"
            )

        if ano_ma_sel == "Todos":
            df_para_meses = df_ma_base
        else:
            df_para_meses = df_ma_base[df_ma_base["Ano_Prod_Int"] == ano_ma_sel]

        meses_cadastrados = sorted(df_para_meses["Mes_Num"].dropna().unique().astype(int))
        opcoes_mes_ma = ["Todos"] + meses_cadastrados

        with col_sel_m:
            mes_ma_sel = st.selectbox(
                "Selecione o Mês de Produção:",
                options=opcoes_mes_ma,
                format_func=lambda m: "Todos os meses" if m == "Todos" else f"{MESES_PT[m]} — {MESES_COMPLETOS_PT[m]}",
                key="sel_mes_mes_ano"
            )

        df_ma_filtrado = df_para_meses.copy()
        if mes_ma_sel != "Todos":
            df_ma_filtrado = df_ma_filtrado[df_ma_filtrado["Mes_Num"] == mes_ma_sel]

        premio_ma = df_ma_filtrado["Prêmio Líquido"].sum()
        comissao_ma = df_ma_filtrado["Valor da Comissão a Receber"].sum()
        comissao_media_ma = (comissao_ma / premio_ma * 100) if premio_ma > 0 else 0.0
        qtd_ma = len(df_ma_filtrado)

        st.markdown("---")
        m_c1, m_c2, m_c3, m_c4 = st.columns(4)
        m_c1.metric("Prêmio Líquido", format_brl(premio_ma))
        m_c2.metric("Comissão a Receber", format_brl(comissao_ma))
        m_c3.metric("Comissão Média", f"{comissao_media_ma:.2f}%")
        m_c4.metric("Lançamentos no Período", f"{qtd_ma} registro(s)")

        if df_ma_filtrado.empty:
            st.info("Nenhum lançamento encontrado para a combinação de mês e ano selecionada.")
        else:
            st.markdown("#### Resumo por Tipo de Negócio")
            df_resumo_tipo = (
                df_ma_filtrado.groupby("Tipo de Negócio", as_index=False)
                .agg(
                    Quantidade=("Nome do Cliente", "count"),
                    Prêmio_Total=("Prêmio Líquido", "sum"),
                    Comissão_Total=("Valor da Comissão a Receber", "sum")
                )
            )
            df_resumo_tipo["Prêmio_Total"] = df_resumo_tipo["Prêmio_Total"].apply(format_brl)
            df_resumo_tipo["Comissão_Total"] = df_resumo_tipo["Comissão_Total"].apply(format_brl)
            df_resumo_tipo.rename(columns={
                "Prêmio_Total": "Prêmio Líquido",
                "Comissão_Total": "Comissão a Receber"
            }, inplace=True)
            st.dataframe(df_resumo_tipo, use_container_width=True, hide_index=True)

            st.markdown("#### Lançamentos do Período Selecionado")
            df_ma_exib = df_ma_filtrado.sort_values(["Data de Emissão", "Nome do Cliente"], ascending=[False, True])[[
                "Nome do Cliente", "Tipo de Documento", "Tipo de Negócio", "Data de Emissão",
                "Mês de Produção", "Ano de Produção", "Início de Vigência", "Fim de Vigência",
                "Seguradora", "Corretor Responsável", "Prêmio Líquido",
                "Percentual de Comissão (%)", "Valor da Comissão a Receber"
            ]].copy()

            df_ma_exib["Data de Emissão"] = df_ma_exib["Data de Emissão"].dt.strftime("%d/%m/%Y").fillna("-")
            df_ma_exib["Início de Vigência"] = df_ma_exib["Início de Vigência"].dt.strftime("%d/%m/%Y").fillna("-")
            df_ma_exib["Fim de Vigência"] = df_ma_exib["Fim de Vigência"].dt.strftime("%d/%m/%Y").fillna("-")
            df_ma_exib["Prêmio Líquido"] = df_ma_exib["Prêmio Líquido"].apply(format_brl)
            df_ma_exib["Percentual de Comissão (%)"] = df_ma_exib["Percentual de Comissão (%)"].apply(lambda x: f"{x:.2f}%")
            df_ma_exib["Valor da Comissão a Receber"] = df_ma_exib["Valor da Comissão a Receber"].apply(format_brl)

            st.dataframe(df_ma_exib, use_container_width=True, hide_index=True)

# ==========================================
# ABA 2: LANÇAR / GERENCIAR DADOS
# ==========================================
with aba_cadastro:
    st.subheader("Cadastrar Novo Lançamento (Apólice ou Endosso)")

    if st.session_state.msg_erro_cadastro:
        st.error(st.session_state.msg_erro_cadastro)
    if st.session_state.msg_sucesso_cadastro:
        st.success(st.session_state.msg_sucesso_cadastro)

    with st.container(border=True):
        st.radio(
            "Tipo de Documento *",
            options=["Apólice", "Endosso"],
            horizontal=True,
            key="input_tipo_doc"
        )

        if st.session_state.input_tipo_doc == "Endosso" and not st.session_state.carteira_df.empty:
            clientes_existentes = ["-- Digitar manualmente --"] + sorted(
                st.session_state.carteira_df["Nome do Cliente"].dropna().unique().tolist()
            )
            st.selectbox(
                "🔎 Puxar dados de segurado já cadastrado (opcional):",
                options=clientes_existentes,
                key="input_cliente_endosso_sel",
                on_change=preencher_endosso_cliente_existente
            )

        c1, c2, c3 = st.columns(3)
        with c1:
            st.text_input("Nome do Cliente *", placeholder="Ex: Empresa ABC Ltda", key="input_cliente")
            st.text_input("Seguradora *", placeholder="Ex: Porto Seguro", key="input_seguradora")
            st.text_input("Corretor Responsável *", placeholder="Ex: Beatriz", key="input_corretor")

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
                on_change=atualizar_fim_vigencia
            )

        with c3:
            st.date_input(
                "Fim de Vigência * (automático +1 ano, editável)",
                format="DD/MM/YYYY",
                key="input_fim_vig"
            )
            st.number_input("Prêmio Líquido (R$) *", step=100.0, format="%.2f", key="input_premio", help="Para endosso de restituição/cancelamento, pode lançar valor negativo.")
            st.number_input("Percentual de Comissão (%) *", min_value=0.0, max_value=100.0, step=0.5, format="%.2f", key="input_pct")
            comissao_calculada = round(st.session_state.input_premio * (st.session_state.input_pct / 100.0), 2)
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
                            elif col == "Status_Acao_Renovacao":
                                df_imp[col] = "Pendente"
                            else:
                                df_imp[col] = None

                    df_imp = df_imp[COLUNAS_PADRAO].copy()
                    df_imp["Nome do Cliente"] = df_imp["Nome do Cliente"].fillna("").astype(str).str.strip()
                    df_imp["Tipo de Documento"] = df_imp["Tipo de Documento"].fillna("Apólice")
                    df_imp["Tipo de Negócio"] = df_imp["Tipo de Negócio"].fillna("Seguro Novo")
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
                    df_imp["Valor da Comissão a Receber"] = pd.to_numeric(df_imp["Valor da Comissão a Receber"], errors="coerce").fillna(
                        df_imp["Prêmio Líquido"] * (df_imp["Percentual de Comissão (%)"] / 100.0)
                    )

                    st.session_state.carteira_df = pd.concat(
                        [padronizar_colunas_df(st.session_state.carteira_df), df_imp],
                        ignore_index=True
                    )
                    salvar_dados_persistentes(st.session_state.carteira_df)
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
        st.caption("Clique no nome do segurado abaixo para expandir todo o histórico dele (apólices, renovações e endossos), editar células ou excluir linhas.")

        busca_edicao = st.text_input(
            "🔎 Buscar segurado para editar:",
            placeholder="Digite o nome do segurado...",
            key="busca_edicao_cliente"
        )

        clientes_ordenados = sorted(df_atual_base["Nome do Cliente"].dropna().unique())
        if busca_edicao.strip():
            clientes_ordenados = [
                c for c in clientes_ordenados if busca_edicao.strip().lower() in c.lower()
            ]

        if not clientes_ordenados:
            st.warning(f"Nenhum segurado encontrado para **'{busca_edicao}'**.")
        else:
            st.caption(f"Mostrando **{len(clientes_ordenados)}** segurado(s) único(s) ({len(df_atual_base)} registro(s) no total).")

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

                chave_cli = gerar_chave_cliente(cliente_nome)
                with st.expander(titulo_expander, expanded=False):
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
                            "Prêmio Líquido": st.column_config.NumberColumn("Prêmio Líquido (R$)", format="R$ %.2f"),
                            "Percentual de Comissão (%)": st.column_config.NumberColumn("Comissão (%)", format="%.2f%%"),
                            "Valor da Comissão a Receber": st.column_config.NumberColumn("Comissão a Receber (R$)", format="R$ %.2f"),
                            "Status_Acao_Renovacao": st.column_config.SelectboxColumn("Ação Renovação", options=["Pendente", "Renovado", "Não Renovado"]),
                        },
                        key=f"editor_cli_{chave_cli}"
                    )

                    if st.button(f"💾 Salvar Alterações de {cliente_nome}", key=f"btn_save_cli_{chave_cli}"):
                        df_restante = df_atual_base[df_atual_base["Nome do Cliente"] != cliente_nome].copy()
                        if not df_cli_editado.empty:
                            df_cli_editado.insert(0, "Nome do Cliente", cliente_nome)
                            df_cli_editado["Valor da Comissão a Receber"] = (
                                pd.to_numeric(df_cli_editado["Prêmio Líquido"], errors="coerce").fillna(0.0) *
                                (pd.to_numeric(df_cli_editado["Percentual de Comissão (%)"], errors="coerce").fillna(0.0) / 100.0)
                            ).round(2)
                            df_novo_total = pd.concat([df_restante, df_cli_editado], ignore_index=True)
                        else:
                            df_novo_total = df_restante.reset_index(drop=True)

                        st.session_state.carteira_df = padronizar_colunas_df(df_novo_total)
                        salvar_dados_persistentes(st.session_state.carteira_df)
                        st.success(f"Registros de **{cliente_nome}** atualizados permanentemente!")
                        st.rerun()

# ==========================================
# ABA 3: RENOVAÇÕES
# ==========================================
with aba_renovacoes:
    st.subheader("🔄 Registrar Renovação de Segurado")
    st.caption("Busque ou selecione um cliente já cadastrado na carteira para puxar os dados da apólice anterior e registrar o novo ciclo de renovação.")

    if st.session_state.msg_erro_renovacao:
        st.error(st.session_state.msg_erro_renovacao)
    if st.session_state.msg_sucesso_renovacao:
        st.success(st.session_state.msg_sucesso_renovacao)

    df_base_ren_all = padronizar_colunas_df(st.session_state.carteira_df)
    df_base_ren = df_base_ren_all[df_base_ren_all["Tipo de Documento"] == "Apólice"].copy()

    if df_base_ren.empty:
        st.info("📭 Nenhuma apólice cadastrada na carteira ainda. Cadastre primeiro na aba **➕ Lançar / Gerenciar Dados**.")
    else:
        df_base_ren["_dt_ord"] = pd.to_datetime(df_base_ren["Fim de Vigência"], errors="coerce")
        df_ultimos = (
            df_base_ren.sort_values("_dt_ord", ascending=False)
            .drop_duplicates(subset=["Nome do Cliente"], keep="first")
            .sort_values("Nome do Cliente")
        )

        busca_ren_nome = st.text_input(
            "🔎 Buscar segurado pelo nome:",
            placeholder="Digite o nome ou parte do nome do segurado...",
            key="busca_ren_nome"
        )

        if busca_ren_nome.strip():
            df_ultimos_filtrados = df_ultimos[
                df_ultimos["Nome do Cliente"].str.contains(busca_ren_nome.strip(), case=False, na=False)
            ]
        else:
            df_ultimos_filtrados = df_ultimos

        indices_mais_recentes = df_ultimos_filtrados.index.tolist()

        if not indices_mais_recentes:
            st.warning(f"Nenhum segurado encontrado com o termo **'{busca_ren_nome}'**.")
        else:
            def formatar_opcao_cliente(idx):
                r = df_base_ren.loc[idx]
                fim_str = pd.to_datetime(r["Fim de Vigência"]).strftime("%d/%m/%Y") if pd.notna(r["Fim de Vigência"]) else "S/D"
                return f"{r['Nome do Cliente']}  |  {r['Seguradora']}  |  Vence em: {fim_str}"

            idx_selecionado = st.selectbox(
                f"Selecione o Segurado / Apólice Base para Renovar ({len(indices_mais_recentes)} encontrado(s)):",
                options=indices_mais_recentes,
                format_func=formatar_opcao_cliente,
                key="ren_apolice_idx",
                on_change=carregar_dados_cliente_renovacao
            )

            if idx_selecionado is not None and st.session_state.ren_idx_carregado != idx_selecionado:
                preencher_campos_renovacao_por_idx(idx_selecionado)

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
                    st.text_input("Seguradora (Renovação) *", key="ren_seguradora")
                    st.text_input("Corretor Responsável *", key="ren_corretor")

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
                        on_change=atualizar_ren_fim_vigencia
                    )

                with rc3:
                    st.date_input(
                        "Fim da Nova Vigência * (automático +1 ano, editável)",
                        format="DD/MM/YYYY",
                        key="ren_fim_vig"
                    )
                    st.number_input("Novo Prêmio Líquido (R$) *", min_value=0.0, step=100.0, format="%.2f", key="ren_premio")
                    st.number_input("Novo Percentual de Comissão (%) *", min_value=0.0, max_value=100.0, step=0.5, format="%.2f", key="ren_pct")

                    nova_comissao_calc = round(st.session_state.ren_premio * (st.session_state.ren_pct / 100.0), 2)
                    st.markdown(f"Nova Comissão calculada: **{format_brl(nova_comissao_calc)}**")

                diff_p_prev = st.session_state.ren_premio - premio_ant_ren
                var_p_prev = (diff_p_prev / premio_ant_ren * 100) if premio_ant_ren > 0 else 0.0
                diff_c_prev = nova_comissao_calc - comissao_ant_ren
                var_c_prev = (diff_c_prev / comissao_ant_ren * 100) if comissao_ant_ren > 0 else 0.0

                st.info(
                    f"📊 **Prévia da Renovação vs. Apólice Anterior:** "
                    f"Prêmio: **{format_brl(diff_p_prev)}** ({var_p_prev:+.1f}%)  |  "
                    f"Comissão: **{format_brl(diff_c_prev)}** ({var_c_prev:+.1f}%)"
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
    st.caption("Agrupa cada segurado pelo mês de emissão (sem o ano). Caso a apólice já tenha sido renovada, exibe apenas as datas da renovação mais recente.")

    df_agenda_base = padronizar_colunas_df(st.session_state.carteira_df)
    df_agenda_ap = df_agenda_base[df_agenda_base["Tipo de Documento"] == "Apólice"].copy()

    if df_agenda_ap.empty:
        st.info("📭 Nenhuma apólice cadastrada ainda. Cadastre na aba **➕ Lançar / Gerenciar Dados**.")
    else:
        df_agenda_ap["Data de Emissão"] = pd.to_datetime(df_agenda_ap["Data de Emissão"], errors="coerce")
        df_agenda_ap["Início de Vigência"] = pd.to_datetime(df_agenda_ap["Início de Vigência"], errors="coerce")
        df_agenda_ap["Fim de Vigência"] = pd.to_datetime(df_agenda_ap["Fim de Vigência"], errors="coerce")

        df_mais_recente = (
            df_agenda_ap.sort_values(["Fim de Vigência", "Data de Emissão"], ascending=[False, False])
            .drop_duplicates(subset=["Nome do Cliente"], keep="first")
            .copy()
        )
        df_mais_recente["Mes_Emissao_Num"] = df_mais_recente["Data de Emissão"].dt.month

        col_f1, col_f2 = st.columns([3, 2])
        with col_f1:
            busca_agenda = st.text_input(
                "🔎 Buscar segurado na agenda:",
                placeholder="Digite o nome do segurado...",
                key="busca_agenda_mes"
            )
        with col_f2:
            mes_filtro_agenda = st.selectbox(
                "Filtrar por mês:",
                options=[0] + list(MESES_COMPLETOS_PT.keys()),
                format_func=lambda m: "Todos os meses" if m == 0 else MESES_COMPLETOS_PT[m],
                key="filtro_mes_agenda"
            )

        if busca_agenda.strip():
            df_mais_recente = df_mais_recente[
                df_mais_recente["Nome do Cliente"].str.contains(busca_agenda.strip(), case=False, na=False)
            ]

        meses_a_exibir = list(range(1, 13)) if mes_filtro_agenda == 0 else [mes_filtro_agenda]
        encontrou_algum = False

        for mes_num in meses_a_exibir:
            df_mes = df_mais_recente[df_mais_recente["Mes_Emissao_Num"] == mes_num].copy()
            if df_mes.empty:
                continue

            encontrou_algum = True
            df_mes = df_mes.sort_values(["Data de Emissão", "Nome do Cliente"], ascending=[True, True])

            df_mes_exib = pd.DataFrame({
                "Nome do Cliente": df_mes["Nome do Cliente"],
                "Data de Emissão": df_mes["Data de Emissão"].dt.strftime("%d/%m/%Y").fillna("-"),
                "Início de Vigência": df_mes["Início de Vigência"].dt.strftime("%d/%m/%Y").fillna("-"),
                "Fim de Vigência": df_mes["Fim de Vigência"].dt.strftime("%d/%m/%Y").fillna("-")
            })

            with st.expander(f"📆 {MESES_COMPLETOS_PT[mes_num]}   ({len(df_mes_exib)} segurado(s))", expanded=True):
                st.dataframe(df_mes_exib, use_container_width=True, hide_index=True)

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

        df_ano_anterior = (
            df_filtrado_geral[df_filtrado_geral["Ano_Prod_Int"] == ano_anterior_sel]
            if ano_anterior_sel is not None else pd.DataFrame(columns=df.columns)
        )

        if ano_anterior_sel is not None:
            st.caption(f"Organização mensal pelas datas lançadas na produção | Comparativo **{ano_atual_sel} vs. {ano_anterior_sel}**")
        else:
            st.caption(f"Organização mensal pelas datas lançadas na produção | Ano **{ano_atual_sel}**")

        premio_atual = df_ano_atual["Prêmio Líquido"].sum()
        premio_ant = df_ano_anterior["Prêmio Líquido"].sum() if ano_anterior_sel is not None else 0.0
        delta_premio = ((premio_atual - premio_ant) / premio_ant * 100) if premio_ant > 0 else 0.0

        comissao_atual = df_ano_atual["Valor da Comissão a Receber"].sum()
        comissao_ant = df_ano_anterior["Valor da Comissão a Receber"].sum() if ano_anterior_sel is not None else 0.0
        delta_comissao = ((comissao_atual - comissao_ant) / comissao_ant * 100) if comissao_ant > 0 else 0.0

        comissao_media_pct = (comissao_atual / premio_atual * 100) if premio_atual > 0 else 0.0

        alertas_10_dias = df[
            (df["Tipo de Documento"] == "Apólice") &
            (~df["Ja_Renovada"]) &
            (df["Status_Acao_Renovacao"] == "Pendente") &
            (df["Dias_Para_Vencer"] >= 0) &
            (df["Dias_Para_Vencer"] <= 10) &
            (df["Seguradora"].isin(seguradoras_sel)) &
            (df["Corretor Responsável"].isin(corretores_sel))
        ]

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric(
                label=f"Prêmio Líquido ({ano_atual_sel})",
                value=format_brl(premio_atual),
                delta=f"{delta_premio:+.1f}% vs {ano_anterior_sel}" if (ano_anterior_sel and premio_ant > 0) else "Base atual"
            )

        with col2:
            st.metric(
                label=f"Comissão a Receber ({ano_atual_sel})",
                value=format_brl(comissao_atual),
                delta=f"{delta_comissao:+.1f}% vs {ano_anterior_sel}" if (ano_anterior_sel and comissao_ant > 0) else "Base atual"
            )

        with col3:
            st.metric(
                label="Comissão Média / Registros",
                value=f"{comissao_media_pct:.2f}%",
                delta=f"{len(df_ano_atual)} lançamentos na produção",
                delta_color="off"
            )

        with col4:
            st.metric(
                label="🚨 Alertas de Renovação (≤ 10 dias)",
                value=f"{len(alertas_10_dias)} apólices",
                delta=format_brl(alertas_10_dias["Prêmio Líquido"].sum()) + " em risco",
                delta_color="inverse"
            )

        st.markdown("---")

        st.subheader("🔔 Alertas de Renovação — Vencimento nos Próximos 10 Dias")

        if alertas_10_dias.empty:
            st.success("✅ Nenhuma apólice pendente vencendo nos próximos 10 dias.")
        else:
            st.warning(f"Atenção: Existem **{len(alertas_10_dias)}** apólices a menos de 10 dias do fim da vigência.")
            alertas_ordenados = alertas_10_dias.sort_values("Dias_Para_Vencer")

            for row_idx, r_alerta in alertas_ordenados.iterrows():
                with st.container(border=True):
                    ca1, ca2, ca3, ca4, ca5, ca6 = st.columns([2.2, 1.3, 1.3, 1.2, 1.4, 2.0], vertical_alignment="center")
                    ca1.markdown(f"**{r_alerta['Nome do Cliente']}**")
                    ca2.caption(f"Seguradora: **{r_alerta['Seguradora']}**")
                    ca3.caption(f"Corretor: **{r_alerta['Corretor Responsável']}**")
                    fim_al_str = r_alerta["Fim de Vigência"].strftime("%d/%m/%Y") if pd.notna(r_alerta["Fim de Vigência"]) else "-"
                    ca4.caption(f"Vence: **{fim_al_str}** ({int(r_alerta['Dias_Para_Vencer'])}d)")
                    ca5.caption(f"Prêmio: **{format_brl(r_alerta['Prêmio Líquido'])}**")

                    chave_sel_al = f"alerta_sel_{row_idx}"
                    ca6.selectbox(
                        "Status da renovação",
                        options=["-- Selecione --", "Renovado", "Não Renovado"],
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
        # DISTRIBUIÇÃO DA CARTEIRA (APENAS SEGURADORA)
        # ==========================================
        st.subheader(f"🏢 Distribuição da Carteira ({ano_atual_sel})")

        if not df_ano_atual.empty:
            df_seg = df_ano_atual.groupby("Seguradora", as_index=False)["Prêmio Líquido"].sum()
            fig_seg = px.pie(
                df_seg,
                names="Seguradora",
                values="Prêmio Líquido",
                title="Participação de Prêmio Líquido por Seguradora",
                hole=0.45,
                color_discrete_sequence=px.colors.qualitative.Safe
            )
            fig_seg.update_layout(height=400, margin=dict(l=20, r=20, t=50, b=20))
            st.plotly_chart(fig_seg, use_container_width=True)
        else:
            st.info("Sem dados de produção para exibir a participação por seguradora nos filtros selecionados.")

        st.markdown("---")

        # ==========================================
        # BASE DETALHADA DE CLIENTES (AGRUPADA POR SEGURADO)
        # ==========================================
        st.subheader("🗂️ Base Detalhada de Clientes (Agrupada por Segurado)")

        busca_cliente = st.text_input("🔎 Buscar cliente pelo nome:", placeholder="Digite o nome do segurado...")

        df_tabela = df_filtrado_geral[df_filtrado_geral["Status_Renovacao"].isin(status_sel)].copy()
        if busca_cliente:
            df_tabela = df_tabela[df_tabela["Nome do Cliente"].str.contains(busca_cliente, case=False, na=False)]

        if df_tabela.empty:
            st.info("Nenhum registro encontrado para os filtros selecionados.")
        else:
            clientes_dash_ord = sorted(df_tabela["Nome do Cliente"].dropna().unique())
            st.caption(f"Exibindo **{len(clientes_dash_ord)}** segurado(s) único(s) ({len(df_tabela)} registro(s) no total). Clique no nome para ver todos os documentos.")

            colunas_exibicao_cli = [
                "Status_Renovacao", "Tipo de Documento", "Tipo de Negócio", "Data de Emissão",
                "Mês de Produção", "Ano de Produção", "Início de Vigência", "Fim de Vigência",
                "Seguradora", "Corretor Responsável", "Prêmio Líquido",
                "Percentual de Comissão (%)", "Valor da Comissão a Receber"
            ]

            for cli_nome in clientes_dash_ord:
                df_sub = df_tabela[df_tabela["Nome do Cliente"] == cli_nome].sort_values(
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
                    df_disp_cli.rename(columns={"Status_Renovacao": "Status"}, inplace=True)

                    st.dataframe(df_disp_cli, use_container_width=True, hide_index=True)
