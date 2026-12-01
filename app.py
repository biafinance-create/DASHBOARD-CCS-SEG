import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, date
import requests
import base64
import io
import os

# ==========================================
# CONFIGURAÇÃO DA PÁGINA
# ==========================================
st.set_page_config(
    page_title="Gestão de Carteira | CCS",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

COLUNAS_PADRAO = [
    "Nome do Cliente",
    "Data de Emissão",
    "Mês de Produção",
    "Ano de Produção",
    "Início de Vigência",
    "Fim de Vigência",
    "Seguradora",
    "Corretor Responsável",
    "Prêmio Líquido",
    "Percentual de Comissão (%)",
    "Valor da Comissão a Receber"
]

MESES_PT = {
    1: "Jan", 2: "Fev", 3: "Mar", 4: "Abr",
    5: "Mai", 6: "Jun", 7: "Jul", 8: "Ago",
    9: "Set", 10: "Out", 11: "Nov", 12: "Dez"
}
MESES_INV = {v: k for k, v in MESES_PT.items()}
LISTA_MESES = list(MESES_PT.values())

ARQUIVO_DADOS = "dados_carteira.csv"
GITHUB_REPO = "biafinance-create/DASHBOARD-CCS-SEG"

# ==========================================
# CAMADA DE PERSISTÊNCIA (GITHUB + LOCAL)
# ==========================================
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
    df_salvar = df.copy()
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

def padronizar_colunas_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_PADRAO)
    for col in COLUNAS_PADRAO:
        if col not in df.columns:
            df[col] = None
    df = df[COLUNAS_PADRAO].copy()
    for col_dt in ["Data de Emissão", "Início de Vigência", "Fim de Vigência"]:
        df[col_dt] = pd.to_datetime(df[col_dt], errors="coerce")
    df["Ano de Produção"] = pd.to_numeric(df["Ano de Produção"], errors="coerce").fillna(datetime.now().year).astype(int)
    df["Prêmio Líquido"] = pd.to_numeric(df["Prêmio Líquido"], errors="coerce").fillna(0.0)
    df["Percentual de Comissão (%)"] = pd.to_numeric(df["Percentual de Comissão (%)"], errors="coerce").fillna(0.0)
    df["Valor da Comissão a Receber"] = pd.to_numeric(df["Valor da Comissão a Receber"], errors="coerce").fillna(0.0)
    return df

# ==========================================
# FUNÇÕES AUXILIARES E CALLBACKS
# ==========================================
def format_brl(valor: float) -> str:
    if pd.isna(valor):
        return "R$ 0,00"
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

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

def adicionar_apolice_callback():
    nome = st.session_state.input_cliente.strip()
    seg = st.session_state.input_seguradora.strip()
    corr = st.session_state.input_corretor.strip()

    if not nome or not seg or not corr:
        st.session_state.msg_erro_cadastro = "Preencha os campos obrigatórios: Nome do Cliente, Seguradora e Corretor Responsável."
        st.session_state.msg_sucesso_cadastro = ""
        return

    premio = float(st.session_state.input_premio)
    pct = float(st.session_state.input_pct)
    comissao = round(premio * (pct / 100.0), 2)

    novo_registro = pd.DataFrame([{
        "Nome do Cliente": nome,
        "Data de Emissão": pd.to_datetime(st.session_state.input_emissao),
        "Mês de Produção": st.session_state.input_mes_prod,
        "Ano de Produção": int(st.session_state.input_ano_prod),
        "Início de Vigência": pd.to_datetime(st.session_state.input_inicio_vig),
        "Fim de Vigência": pd.to_datetime(st.session_state.input_fim_vig),
        "Seguradora": seg,
        "Corretor Responsável": corr,
        "Prêmio Líquido": premio,
        "Percentual de Comissão (%)": pct,
        "Valor da Comissão a Receber": comissao
    }])

    st.session_state.carteira_df = pd.concat(
        [st.session_state.carteira_df, novo_registro],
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

    st.session_state.msg_erro_cadastro = ""
    st.session_state.msg_sucesso_cadastro = f"Apólice de **{nome}** salva permanentemente!"

hoje_init = date.today()
if "carteira_df" not in st.session_state:
    st.session_state.carteira_df = carregar_dados_persistentes()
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
    if df.empty:
        return df.copy()

    df = df.copy()
    hoje = pd.Timestamp(datetime.now().date())

    df["Data de Emissão"] = pd.to_datetime(df["Data de Emissão"], dayfirst=True, errors="coerce")
    df["Início de Vigência"] = pd.to_datetime(df["Início de Vigência"], dayfirst=True, errors="coerce")

    if "Fim de Vigência" not in df.columns or df["Fim de Vigência"].isna().all():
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

    def classificar_status(dias):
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

    df["Status_Renovacao"] = df["Dias_Para_Vencer"].apply(classificar_status)
    return df

def exportar_excel(df_export: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_export.to_excel(writer, index=False, sheet_name="Carteira")
    return output.getvalue()

# ==========================================
# NAVEGAÇÃO POR ABAS
# ==========================================
st.title("🛡️ Gestão de Carteira & Renovações")

if not st.secrets.get("GITHUB_TOKEN", None):
    st.warning("⚠️ **Aviso de Armazenamento:** Configure o `GITHUB_TOKEN` nos *Secrets* do Streamlit Cloud para que seus dados fiquem salvos permanentemente ao recarregar a página.")

aba_dashboard, aba_cadastro = st.tabs([
    "📊 Dashboard",
    "➕ Lançar / Gerenciar Dados"
])

# ==========================================
# ABA 2: LANÇAR / GERENCIAR DADOS
# ==========================================
with aba_cadastro:
    st.subheader("Cadastrar Nova Apólice")

    if st.session_state.msg_erro_cadastro:
        st.error(st.session_state.msg_erro_cadastro)
    if st.session_state.msg_sucesso_cadastro:
        st.success(st.session_state.msg_sucesso_cadastro)

    with st.container(border=True):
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
            st.number_input("Prêmio Líquido (R$) *", min_value=0.0, step=100.0, format="%.2f", key="input_premio")
            st.number_input("Percentual de Comissão (%) *", min_value=0.0, max_value=100.0, step=0.5, format="%.2f", key="input_pct")
            comissao_calculada = round(st.session_state.input_premio * (st.session_state.input_pct / 100.0), 2)
            st.markdown(f"Comissão calculada automaticamente: **{format_brl(comissao_calculada)}**")

        st.button("✅ Adicionar à Carteira", type="primary", on_click=adicionar_apolice_callback)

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
                            df_imp[col] = None

                    df_imp = df_imp[COLUNAS_PADRAO].copy()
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
                        [st.session_state.carteira_df, df_imp],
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
        df_para_baixar = st.session_state.carteira_df.copy()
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
    st.subheader("📝 Editar ou Excluir Registros Cadastrados")

    if st.session_state.carteira_df.empty:
        st.info("Nenhum registro cadastrado ainda. Preencha o formulário acima ou importe uma planilha.")
    else:
        st.caption("Altere qualquer célula diretamente na tabela abaixo ou selecione linhas e aperte **Delete** no teclado para remover, depois clique em **Salvar Edições**.")
        df_editado = st.data_editor(
            st.session_state.carteira_df,
            num_rows="dynamic",
            use_container_width=True,
            column_config={
                "Data de Emissão": st.column_config.DateColumn("Data de Emissão", format="DD/MM/YYYY"),
                "Mês de Produção": st.column_config.SelectboxColumn("Mês de Produção", options=LISTA_MESES),
                "Ano de Produção": st.column_config.NumberColumn("Ano de Produção", format="%d"),
                "Início de Vigência": st.column_config.DateColumn("Início de Vigência", format="DD/MM/YYYY"),
                "Fim de Vigência": st.column_config.DateColumn("Fim de Vigência", format="DD/MM/YYYY"),
                "Prêmio Líquido": st.column_config.NumberColumn("Prêmio Líquido (R$)", format="R$ %.2f"),
                "Percentual de Comissão (%)": st.column_config.NumberColumn("Comissão (%)", format="%.2f%%"),
                "Valor da Comissão a Receber": st.column_config.NumberColumn("Comissão a Receber (R$)", format="R$ %.2f"),
            },
            key="editor_carteira"
        )

        col_save, col_clear = st.columns([1, 4])
        with col_save:
            if st.button("💾 Salvar Edições da Tabela"):
                df_editado["Valor da Comissão a Receber"] = (
                    pd.to_numeric(df_editado["Prêmio Líquido"], errors="coerce").fillna(0.0) *
                    (pd.to_numeric(df_editado["Percentual de Comissão (%)"], errors="coerce").fillna(0.0) / 100.0)
                ).round(2)
                st.session_state.carteira_df = df_editado
                salvar_dados_persistentes(st.session_state.carteira_df)
                st.success("Alterações salvas permanentemente!")
                st.rerun()

        with col_clear:
            if st.button("🗑️ Limpar Toda a Base"):
                st.session_state.carteira_df = pd.DataFrame(columns=COLUNAS_PADRAO)
                salvar_dados_persistentes(st.session_state.carteira_df)
                st.rerun()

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

        # Opções reais de anos para comparação baseadas apenas nos anos cadastrados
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
                label="Comissão Média / Apólices",
                value=f"{comissao_media_pct:.2f}%",
                delta=f"{len(df_ano_atual)} apólices na produção",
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
            st.success("✅ Nenhuma apólice vencendo nos próximos 10 dias.")
        else:
            st.warning(f"Atenção: Existem **{len(alertas_10_dias)}** apólices a menos de 10 dias do fim da vigência.")
            df_alertas_exib = alertas_10_dias.sort_values("Dias_Para_Vencer")[
                ["Nome do Cliente", "Seguradora", "Corretor Responsável", "Início de Vigência", "Fim de Vigência", "Dias_Para_Vencer", "Prêmio Líquido", "Valor da Comissão a Receber"]
            ].copy()

            df_alertas_exib["Início de Vigência"] = df_alertas_exib["Início de Vigência"].dt.strftime("%d/%m/%Y")
            df_alertas_exib["Fim de Vigência"] = df_alertas_exib["Fim de Vigência"].dt.strftime("%d/%m/%Y")
            df_alertas_exib["Prêmio Líquido"] = df_alertas_exib["Prêmio Líquido"].apply(format_brl)
            df_alertas_exib["Valor da Comissão a Receber"] = df_alertas_exib["Valor da Comissão a Receber"].apply(format_brl)
            df_alertas_exib.rename(columns={"Dias_Para_Vencer": "Dias Restantes"}, inplace=True)

            st.dataframe(df_alertas_exib, use_container_width=True, hide_index=True)

        st.markdown("---")

        # ==========================================
        # COMPARATIVO DE CRESCIMENTO (BASEADO APENAS NAS DATAS LANÇADAS)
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
                # Quando há apenas 1 ano cadastrado na base até o momento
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
        # BASE DETALHADA DE CLIENTES (CARTEIRA COMPLETA - TODOS OS ANOS)
        # ==========================================
        st.subheader("🗂️ Base Detalhada de Clientes (Carteira Completa)")

        busca_cliente = st.text_input("🔎 Buscar cliente pelo nome:", placeholder="Digite o nome do segurado...")

        df_tabela = df_filtrado_geral[df_filtrado_geral["Status_Renovacao"].isin(status_sel)].copy()
        if busca_cliente:
            df_tabela = df_tabela[df_tabela["Nome do Cliente"].str.contains(busca_cliente, case=False, na=False)]

        df_tabela = df_tabela.sort_values(["Ano_Prod_Int", "Mes_Num", "Início de Vigência"], ascending=[False, False, False])

        colunas_exibicao = [
            "Status_Renovacao", "Nome do Cliente", "Data de Emissão", "Mês de Produção", "Ano de Produção",
            "Início de Vigência", "Fim de Vigência", "Seguradora", "Corretor Responsável",
            "Prêmio Líquido", "Percentual de Comissão (%)", "Valor da Comissão a Receber"
        ]

        df_display = df_tabela[colunas_exibicao].copy()
        df_display["Data de Emissão"] = df_display["Data de Emissão"].dt.strftime("%d/%m/%Y")
        df_display["Início de Vigência"] = df_display["Início de Vigência"].dt.strftime("%d/%m/%Y")
        df_display["Fim de Vigência"] = df_display["Fim de Vigência"].dt.strftime("%d/%m/%Y")
        df_display["Prêmio Líquido"] = df_display["Prêmio Líquido"].apply(format_brl)
        df_display["Percentual de Comissão (%)"] = df_display["Percentual de Comissão (%)"].apply(lambda x: f"{x:.2f}%")
        df_display["Valor da Comissão a Receber"] = df_display["Valor da Comissão a Receber"].apply(format_brl)
        df_display.rename(columns={"Status_Renovacao": "Status"}, inplace=True)

        st.caption(f"Exibindo **{len(df_display)}** registro(s) no total da carteira.")
        st.dataframe(df_display, use_container_width=True, hide_index=True)
