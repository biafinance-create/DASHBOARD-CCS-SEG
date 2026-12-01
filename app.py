import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import random
import io

# ==========================================
# CONFIGURAÇÃO DA PÁGINA
# ==========================================
st.set_page_config(
    page_title="Gestão de Carteira | Corretora",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Estilo CSS customizado para KPIs e tabelas
st.markdown("""
    <style>
    .metric-card {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 16px;
    }
    </style>
""", unsafe_allow_html=True)

# ==========================================
# FUNÇÕES AUXILIARES E FORMATAÇÃO
# ==========================================
def format_brl(valor: float) -> str:
    if pd.isna(valor):
        return "R$ 0,00"
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

MESES_PT = {
    1: "Jan", 2: "Fev", 3: "Mar", 4: "Abr",
    5: "Mai", 6: "Jun", 7: "Jul", 8: "Ago",
    9: "Set", 10: "Out", 11: "Nov", 12: "Dez"
}

@st.cache_data
def gerar_dados_exemplo() -> pd.DataFrame:
    """Gera uma carteira fictícia realista abrangendo ano anterior, ano atual e vencimentos próximos."""
    random.seed(42)
    hoje = datetime.now().date()
    ano_atual = hoje.year
    ano_anterior = ano_atual - 1

    clientes = [
        "TechSul Soluções Ltda", "Metalúrgica Rio Branco", "Clínica Vida & Saúde",
        "Transportadora Horizonte", "Supermercado Bom Preço", "Construtora Aliança",
        "Agropecuária Santa Fé", "Padaria Estrela Dalva", "Logística Express Brasil",
        "Colégio Futuro Brilhante", "Indústria Plástica Nova Era", "Hotel Miramar",
        "Auto Peças Avenida", "Farmácia Bem Estar", "Gráfica Digital Print",
        "Restaurante Sabor da Terra", "Consultoria Nexus", "Distribuidora Atlântica",
        "Engenharia & Projetos S.A.", "Comércio de Alimentos Vale", "Studio Arquitetura",
        "Clínica Odontológica Sorriso", "Transportes Rápido Sul", "Mercado Central"
    ]
    seguradoras = ["Porto Seguro", "Bradesco Seguros", "Allianz", "Tokio Marine", "Mapfre", "SulAmérica"]
    corretores = ["Ana Paula", "Carlos Eduardo", "Mariana Costa", "Roberto Alves"]

    registros = []

    # Gerar histórico distribuído nos 12 meses do ano anterior e ano atual
    for ano in [ano_anterior, ano_atual]:
        for mes in range(1, 13):
            qtd_vendas = random.randint(4, 9)
            for _ in range(qtd_vendas):
                dia = random.randint(1, 28)
                inicio_vig = datetime(ano, mes, dia).date()
                data_emissao = inicio_vig - timedelta(days=random.randint(1, 7))
                fim_vig = inicio_vig + timedelta(days=365)

                premio = round(random.uniform(1800.0, 28000.0), 2)
                comissao_pct = random.choice([10.0, 12.5, 15.0, 18.0, 20.0, 25.0])
                comissao_val = round(premio * (comissao_pct / 100), 2)

                registros.append({
                    "Nome do Cliente": random.choice(clientes),
                    "Data de Emissão": data_emissao,
                    "Início de Vigência": inicio_vig,
                    "Fim de Vigência": fim_vig,
                    "Seguradora": random.choice(seguradoras),
                    "Corretor Responsável": random.choice(corretores),
                    "Prêmio Líquido": premio,
                    "Percentual de Comissão (%)": comissao_pct,
                    "Valor da Comissão a Receber": comissao_val
                })

    # Injetar propositalmente 5 apólices vencendo nos próximos 10 dias para testar os alertas
    for i in range(5):
        dias_para_vencer = random.randint(1, 10)
        fim_vig = hoje + timedelta(days=dias_para_vencer)
        inicio_vig = fim_vig - timedelta(days=365)
        data_emissao = inicio_vig - timedelta(days=3)
        premio = round(random.uniform(5000.0, 35000.0), 2)
        comissao_pct = random.choice([15.0, 20.0])

        registros.append({
            "Nome do Cliente": f"{clientes[i]} (Renovação Prioritária)",
            "Data de Emissão": data_emissao,
            "Início de Vigência": inicio_vig,
            "Fim de Vigência": fim_vig,
            "Seguradora": random.choice(seguradoras),
            "Corretor Responsável": random.choice(corretores),
            "Prêmio Líquido": premio,
            "Percentual de Comissão (%)": comissao_pct,
            "Valor da Comissão a Receber": round(premio * (comissao_pct / 100), 2)
        })

    return pd.DataFrame(registros)

def processar_dados(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    hoje = pd.Timestamp(datetime.now().date())

    # Padronização de datas
    df["Data de Emissão"] = pd.to_datetime(df["Data de Emissão"], dayfirst=True, errors="coerce")
    df["Início de Vigência"] = pd.to_datetime(df["Início de Vigência"], dayfirst=True, errors="coerce")

    if "Fim de Vigência" not in df.columns or df["Fim de Vigência"].isna().all():
        df["Fim de Vigência"] = df["Início de Vigência"] + pd.DateOffset(years=1)
    else:
        df["Fim de Vigência"] = pd.to_datetime(df["Fim de Vigência"], dayfirst=True, errors="coerce")
        df["Fim de Vigência"] = df["Fim de Vigência"].fillna(df["Início de Vigência"] + pd.DateOffset(years=1))

    # Conversão numérica
    df["Prêmio Líquido"] = pd.to_numeric(df["Prêmio Líquido"], errors="coerce").fillna(0.0)
    df["Percentual de Comissão (%)"] = pd.to_numeric(df["Percentual de Comissão (%)"], errors="coerce").fillna(0.0)

    if "Valor da Comissão a Receber" not in df.columns:
        df["Valor da Comissão a Receber"] = df["Prêmio Líquido"] * (df["Percentual de Comissão (%)"] / 100.0)
    else:
        df["Valor da Comissão a Receber"] = pd.to_numeric(df["Valor da Comissão a Receber"], errors="coerce")
        df["Valor da Comissão a Receber"] = df["Valor da Comissão a Receber"].fillna(
            df["Prêmio Líquido"] * (df["Percentual de Comissão (%)"] / 100.0)
        )

    # Colunas temporais baseadas no Início de Vigência
    df["Ano_Vigencia"] = df["Início de Vigência"].dt.year
    df["Mes_Num"] = df["Início de Vigência"].dt.month
    df["Mes_Nome"] = df["Mes_Num"].map(MESES_PT)

    # Cálculo de dias para vencimento e status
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

def gerar_modelo_excel() -> bytes:
    df_modelo = pd.DataFrame({
        "Nome do Cliente": ["Empresa Exemplo Ltda"],
        "Data de Emissão": ["10/01/2026"],
        "Início de Vigência": ["15/01/2026"],
        "Fim de Vigência": ["15/01/2027"],
        "Seguradora": ["Porto Seguro"],
        "Corretor Responsável": ["Ana Paula"],
        "Prêmio Líquido": [12500.00],
        "Percentual de Comissão (%)": [15.0],
        "Valor da Comissão a Receber": [1875.00]
    })
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_modelo.to_excel(writer, index=False, sheet_name="Carteira")
    return output.getvalue()

# ==========================================
# BARRA LATERAL: UPLOAD E FILTROS
# ==========================================
st.sidebar.title("🛡️ Gestão de Carteira")
st.sidebar.markdown("---")

fonte_dados = st.sidebar.radio(
    "Fonte de Dados:",
    ["Usar Base de Demonstração", "Importar Planilha (Excel/CSV)"]
)

if fonte_dados == "Importar Planilha (Excel/CSV)":
    arquivo = st.sidebar.file_uploader("Envie sua planilha", type=["xlsx", "xls", "csv"])
    st.sidebar.download_button(
        label="📥 Baixar Planilha Modelo (.xlsx)",
        data=gerar_modelo_excel(),
        file_name="modelo_carteira_corretora.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    if arquivo is not None:
        if arquivo.name.endswith(".csv"):
            df_raw = pd.read_csv(arquivo)
        else:
            df_raw = pd.read_excel(arquivo)
    else:
        st.info("👈 Faça o upload da planilha na barra lateral ou selecione **Usar Base de Demonstração** para visualizar o painel.")
        st.stop()
else:
    df_raw = gerar_dados_exemplo()

df = processar_dados(df_raw)

st.sidebar.markdown("### 🔍 Filtros")

anos_disponiveis = sorted(df["Ano_Vigencia"].dropna().unique().astype(int), reverse=True)
ano_atual_sel = st.sidebar.selectbox("Ano Vigente (Referência)", anos_disponiveis, index=0)
ano_anterior_sel = ano_atual_sel - 1

meses_sel = st.sidebar.multiselect(
    "Mês (Início de Vigência)",
    options=list(MESES_PT.keys()),
    format_func=lambda x: MESES_PT[x],
    default=list(MESES_PT.keys())
)

seguradoras_sel = st.sidebar.multiselect(
    "Seguradora",
    options=sorted(df["Seguradora"].dropna().unique()),
    default=sorted(df["Seguradora"].dropna().unique())
)

corretores_sel = st.sidebar.multiselect(
    "Corretor Responsável",
    options=sorted(df["Corretor Responsável"].dropna().unique()),
    default=sorted(df["Corretor Responsável"].dropna().unique())
)

status_sel = st.sidebar.multiselect(
    "Status de Renovação",
    options=sorted(df["Status_Renovacao"].dropna().unique()),
    default=sorted(df["Status_Renovacao"].dropna().unique())
)

# Aplicação dos filtros base (exceto ano, para permitir comparação YoY)
df_filtrado_geral = df[
    (df["Mes_Num"].isin(meses_sel)) &
    (df["Seguradora"].isin(seguradoras_sel)) &
    (df["Corretor Responsável"].isin(corretores_sel))
]

df_ano_atual = df_filtrado_geral[
    (df_filtrado_geral["Ano_Vigencia"] == ano_atual_sel) &
    (df_filtrado_geral["Status_Renovacao"].isin(status_sel))
]

df_ano_anterior = df_filtrado_geral[df_filtrado_geral["Ano_Vigencia"] == ano_anterior_sel]

# ==========================================
# CABEÇALHO E KPIs PRINCIPAIS
# ==========================================
st.title("📊 Dashboard de Carteira & Renovações")
st.caption(f"Organização mensal por **Início de Vigência** | Comparativo **{ano_atual_sel} vs. {ano_anterior_sel}**")

premio_atual = df_ano_atual["Prêmio Líquido"].sum()
premio_ant = df_ano_anterior["Prêmio Líquido"].sum()
delta_premio = ((premio_atual - premio_ant) / premio_ant * 100) if premio_ant > 0 else 0.0

comissao_atual = df_ano_atual["Valor da Comissão a Receber"].sum()
comissao_ant = df_ano_anterior["Valor da Comissão a Receber"].sum()
delta_comissao = ((comissao_atual - comissao_ant) / comissao_ant * 100) if comissao_ant > 0 else 0.0

comissao_media_pct = (comissao_atual / premio_atual * 100) if premio_atual > 0 else 0.0

# Alertas de renovação olham para toda a carteira ativa independente do ano de emissão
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
        delta=f"{delta_premio:+.1f}% vs {ano_anterior_sel}" if premio_ant > 0 else "Sem base anterior"
    )

with col2:
    st.metric(
        label=f"Comissão a Receber ({ano_atual_sel})",
        value=format_brl(comissao_atual),
        delta=f"{delta_comissao:+.1f}% vs {ano_anterior_sel}" if comissao_ant > 0 else "Sem base anterior"
    )

with col3:
    st.metric(
        label="Comissão Média / Apólices",
        value=f"{comissao_media_pct:.2f}%",
        delta=f"{len(df_ano_atual)} apólices no período",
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

# ==========================================
# PAINEL DE ALERTAS DE RENOVAÇÃO (10 DIAS)
# ==========================================
st.subheader("🔔 Alertas de Renovação — Vencimento nos Próximos 10 Dias")

if alertas_10_dias.empty:
    st.success("✅ Nenhuma apólice vencendo nos próximos 10 dias para os filtros selecionados.")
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
# COMPARATIVO MÊS A MÊS (ANO VIGENTE VS ANTERIOR)
# ==========================================
st.subheader(f"📈 Comparativo de Crescimento Mês a Mês ({ano_anterior_sel} vs. {ano_atual_sel})")

metrica_grafico = st.radio(
    "Selecione o indicador para comparação:",
    ["Prêmio Líquido", "Valor da Comissão a Receber"],
    horizontal=True
)

base_meses = pd.DataFrame({"Mes_Num": range(1, 13), "Mês": [MESES_PT[m] for m in range(1, 13)]})

grp_atual = df_filtrado_geral[df_filtrado_geral["Ano_Vigencia"] == ano_atual_sel].groupby("Mes_Num")[metrica_grafico].sum().reset_index()
grp_ant = df_filtrado_geral[df_filtrado_geral["Ano_Vigencia"] == ano_anterior_sel].groupby("Mes_Num")[metrica_grafico].sum().reset_index()

comp_df = base_meses.merge(grp_ant, on="Mes_Num", how="left").merge(grp_atual, on="Mes_Num", how="left", suffixes=("_Ant", "_Atual"))
comp_df.fillna(0.0, inplace=True)

comp_df["Crescimento (%)"] = comp_df.apply(
    lambda r: ((r[f"{metrica_grafico}_Atual"] - r[f"{metrica_grafico}_Ant"]) / r[f"{metrica_grafico}_Ant"] * 100)
    if r[f"{metrica_grafico}_Ant"] > 0 else (100.0 if r[f"{metrica_grafico}_Atual"] > 0 else 0.0),
    axis=1
)

col_g1, col_g2 = st.columns([3, 2])

with col_g1:
    fig_comp = go.Figure()
    fig_comp.add_trace(go.Bar(
        x=comp_df["Mês"],
        y=comp_df[f"{metrica_grafico}_Ant"],
        name=str(ano_anterior_sel),
        marker_color="#94a3b8"
    ))
    fig_comp.add_trace(go.Bar(
        x=comp_df["Mês"],
        y=comp_df[f"{metrica_grafico}_Atual"],
        name=str(ano_atual_sel),
        marker_color="#1e3a8a"
    ))
    fig_comp.update_layout(
        title=f"{metrica_grafico} Mensal — {ano_anterior_sel} vs. {ano_atual_sel}",
        barmode="group",
        xaxis_title="Mês (Início de Vigência)",
        yaxis_title="Valor (R$)",
        legend_title="Ano",
        height=400,
        margin=dict(l=20, r=20, t=50, b=20)
    )
    st.plotly_chart(fig_comp, use_container_width=True)

with col_g2:
    cores_cresc = ["#16a34a" if v >= 0 else "#dc2626" for v in comp_df["Crescimento (%)"]]
    fig_cresc = go.Figure(go.Bar(
        x=comp_df["Mês"],
        y=comp_df["Crescimento (%)"],
        marker_color=cores_cresc,
        text=[f"{v:+.1f}%" for v in comp_df["Crescimento (%)"]],
        textposition="outside"
    ))
    fig_cresc.update_layout(
        title="Variação Percentual (%) Mês a Mês",
        xaxis_title="Mês",
        yaxis_title="Crescimento (%)",
        height=400,
        margin=dict(l=20, r=20, t=50, b=20)
    )
    st.plotly_chart(fig_cresc, use_container_width=True)

# Tabela resumo YoY
with st.expander("📋 Ver Tabela Detalhada do Comparativo Mensal"):
    tabela_yoy = comp_df[["Mês", f"{metrica_grafico}_Ant", f"{metrica_grafico}_Atual", "Crescimento (%)"]].copy()
    tabela_yoy.columns = ["Mês", f"{ano_anterior_sel} (R$)", f"{ano_atual_sel} (R$)", "Crescimento (%)"]
    tabela_yoy[f"{ano_anterior_sel} (R$)"] = tabela_yoy[f"{ano_anterior_sel} (R$)"].apply(format_brl)
    tabela_yoy[f"{ano_atual_sel} (R$)"] = tabela_yoy[f"{ano_atual_sel} (R$)"].apply(format_brl)
    tabela_yoy["Crescimento (%)"] = tabela_yoy["Crescimento (%)"].apply(lambda x: f"{x:+.2f}%")
    st.dataframe(tabela_yoy, use_container_width=True, hide_index=True)

st.markdown("---")

# ==========================================
# PERFORMANCE POR CORRETOR E SEGURADORA
# ==========================================
st.subheader(f"🏢 Distribuição da Carteira ({ano_atual_sel})")

col_c1, col_c2 = st.columns(2)

with col_c1:
    df_corretor = df_ano_atual.groupby("Corretor Responsável", as_index=False).agg({
        "Prêmio Líquido": "sum",
        "Valor da Comissão a Receber": "sum"
    }).sort_values("Valor da Comissão a Receber", ascending=True)

    fig_corr = px.bar(
        df_corretor,
        x="Valor da Comissão a Receber",
        y="Corretor Responsável",
        orientation="h",
        title="Comissão a Receber por Corretor",
        text_auto=".2s",
        color_discrete_sequence=["#1e3a8a"]
    )
    fig_corr.update_layout(height=360, margin=dict(l=20, r=20, t=50, b=20))
    st.plotly_chart(fig_corr, use_container_width=True)

with col_c2:
    df_seg = df_ano_atual.groupby("Seguradora", as_index=False)["Prêmio Líquido"].sum()
    fig_seg = px.pie(
        df_seg,
        names="Seguradora",
        values="Prêmio Líquido",
        title="Participação de Prêmio Líquido por Seguradora",
        hole=0.45,
        color_discrete_sequence=px.colors.qualitative.Safe
    )
    fig_seg.update_layout(height=360, margin=dict(l=20, r=20, t=50, b=20))
    st.plotly_chart(fig_seg, use_container_width=True)

st.markdown("---")

# ==========================================
# BASE DETALHADA DE CLIENTES E EXPORTAÇÃO
# ==========================================
st.subheader(f"🗂️ Base Detalhada de Clientes ({ano_atual_sel})")

busca_cliente = st.text_input("🔎 Buscar cliente pelo nome:", placeholder="Digite o nome do segurado...")

df_tabela = df_ano_atual.copy()
if busca_cliente:
    df_tabela = df_tabela[df_tabela["Nome do Cliente"].str.contains(busca_cliente, case=False, na=False)]

df_tabela = df_tabela.sort_values("Início de Vigência", ascending=False)

colunas_exibicao = [
    "Status_Renovacao", "Nome do Cliente", "Data de Emissão", "Início de Vigência",
    "Fim de Vigência", "Seguradora", "Corretor Responsável", "Prêmio Líquido",
    "Percentual de Comissão (%)", "Valor da Comissão a Receber"
]

df_display = df_tabela[colunas_exibicao].copy()
df_display["Data de Emissão"] = df_display["Data de Emissão"].dt.strftime("%d/%m/%Y")
df_display["Início de Vigência"] = df_display["Início de Vigência"].dt.strftime("%d/%m/%Y")
df_display["Fim de Vigência"] = df_display["Fim de Vigência"].dt.strftime("%d/%m/%Y")
df_display["Prêmio Líquido"] = df_display["Prêmio Líquido"].apply(format_brl)
df_display["Percentual de Comissão (%)"] = df_display["Percentual de Comissão (%)"].apply(lambda x: f"{x:.2f}%")
df_display["Valor da Comissão a Receber"] = df_display["Valor da Comissão a Receber"].apply(format_brl)
df_display.rename(columns={"Status_Renovacao": "Status"}, inplace=True)

st.dataframe(df_display, use_container_width=True, hide_index=True)

csv_export = df_tabela[colunas_exibicao].to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
st.download_button(
    label="⬇️ Exportar Base Filtrada (CSV)",
    data=csv_export,
    file_name=f"carteira_seguros_{ano_atual_sel}.csv",
    mime="text/csv"
)
