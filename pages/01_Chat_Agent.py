# pages/01_Chat_Agent.py  (Ultra Hybrid - full copy)
# Streamlit page for Hybrid AI Chat (Groq online + offline fallback)

import streamlit as st
import pandas as pd
import textwrap
import sys, os

# ensure project root on path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.append(ROOT)

# Local engine (hybrid entrypoint)
from src.llm_engine import ask_ai_hybrid, describe_self, format_insights, answer_about_indicator

# Analysis helpers (data reading / analysis)
from src.analysis_engine import (
    read_uploaded_file,
    clean_df,
    detect_anomalies,
    generate_insights,
    yoy_comparison,
    mom_change,
    forecast_next_year_by_month_trend,
    plot_multiyear,
    plot_year,
    plot_heatmap,
    plot_forecast_vs_actual,
)

# Page config
st.set_page_config(page_title="AI GRI — Ultra Hybrid Chat", page_icon="🤖", layout="wide")
st.title("🤖 AI GRI — Ultra Hybrid Chat (Online + Offline fallback)")

with st.expander("About this assistant"):
    st.write(describe_self())

# Sidebar: file upload + options
st.sidebar.header("Data & Settings")
uploaded = st.sidebar.file_uploader("Upload Excel (multi-sheet) or CSV", type=["xlsx", "xls", "csv"]) 
use_context = st.sidebar.checkbox("Inject context from uploaded file into AI prompt", value=True)

# model mode info
st.sidebar.markdown("**Mode:** Hybrid — Groq online first, offline fallback if needed.")

# Load sheets if uploaded
sheets = {}
indicator = None
if uploaded:
    try:
        sheets = read_uploaded_file(uploaded)
        if not sheets:
            st.sidebar.error("No sheets detected in uploaded file.")
        else:
            indicator = st.sidebar.selectbox("Select indicator (sheet)", list(sheets.keys()))
            st.sidebar.success(f"Loaded {len(sheets)} sheet(s)")
    except Exception as e:
        st.sidebar.error(f"Failed to read file: {e}")

# Left: Data explorer and auto analysis
col1, col2 = st.columns([1.2, 1])

with col1:
    st.header("Data Explorer & Auto Analysis")

    if not uploaded:
        st.info("Upload a file to explore data and enable context-aware chat. You can still ask general GRI questions below.")
    else:
        df = sheets[indicator].copy()
        st.subheader(f"Indicator: {indicator}")
        st.dataframe(df.head(200))

        # Clean
        df_clean = clean_df(df)

        # Auto analyses
        try:
            df_anom = detect_anomalies(df_clean)
        except Exception:
            df_anom = pd.DataFrame()

        try:
            mom = mom_change(df_clean)
        except Exception:
            mom = pd.DataFrame()

        try:
            yoy = yoy_comparison(df_clean)
        except Exception:
            yoy = pd.DataFrame()

        try:
            forecast_df = forecast_next_year_by_month_trend(df_clean)
        except Exception:
            forecast_df = pd.DataFrame()

        insights = generate_insights(df_clean, indicator_name=indicator)

        st.markdown("---")
        st.subheader("Automatic Insights")
        if insights:
            st.info(format_insights("\n\n".join(insights)))
        else:
            st.info("No auto-insights available for this dataset.")

        st.markdown("### Charts")
        try:
            st.plotly_chart(plot_multiyear(df_clean), use_container_width=True)
            latest_year = int(df_clean['Year'].max())
            st.plotly_chart(plot_year(df_clean, latest_year), use_container_width=True)
            st.plotly_chart(plot_heatmap(df_clean, title=f"Heatmap — {indicator}"), use_container_width=True)
            if not forecast_df.empty:
                st.plotly_chart(plot_forecast_vs_actual(df_clean, forecast_df, latest_year), use_container_width=True)
        except Exception as e:
            st.warning(f"Some charts failed to render: {e}")

with col2:
    st.header("Chat — Ask the Assistant")
    st.markdown("Ask in English. Context injection will include summary tables/charts from the uploaded file if enabled.")

    user_question = st.text_area("Your question (English)", placeholder="E.g. Explain anomalies in Energy for 2024 and provide recommended actions.", height=140)

    # Build context function
    def build_context(ind_name, df_orig, df_anom, mom_df, yoy_df, forecast_df, insights_list, max_rows=8):
        ctx_parts = []
        ctx_parts.append(f"Indicator: {ind_name}")

        # sample rows
        try:
            sample = df_orig.head(max_rows)
            ctx_parts.append("Sample rows (CSV):\n" + sample.to_csv(index=False))
        except Exception:
            pass

        # summary numbers
        try:
            if 'Value' in df_orig.columns:
                ctx_parts.append(f"Count rows={len(df_orig)}, mean={df_orig['Value'].mean():.2f}, max={df_orig['Value'].max():.2f}, min={df_orig['Value'].min():.2f}")
        except Exception:
            pass

        # YoY latest
        try:
            if not yoy_df.empty:
                last = yoy_df.sort_values('Year').iloc[-1]
                ctx_parts.append(f"YoY latest: Year={int(last['Year'])}, Total={last['Total']:.2f}, YoY%={last['YoY_pct']:.2f}")
        except Exception:
            pass

        # MoM recent
        try:
            if not mom_df.empty:
                recent = mom_df.tail(6)[['Month','Value','MoM_pct']]
                ctx_parts.append('MoM recent (Month,Value,MoM%):\n' + recent.to_csv(index=False))
        except Exception:
            pass

        # anomalies summary
        try:
            if not df_anom.empty:
                ctx_parts.append(f"Anomalies detected: {len(df_anom)}")
        except Exception:
            pass

        # forecast summary
        try:
            if not forecast_df.empty:
                ctx_parts.append(f"Forecast next year (avg monthly) approx={forecast_df['Forecast'].mean():.2f}")
        except Exception:
            pass

        # auto insights
        if insights_list:
            ctx_parts.append('Auto insights:')
            ctx_parts.extend(insights_list)

        return "\n\n".join(ctx_parts)

    context_text = ""
    if uploaded and use_context:
        context_text = build_context(indicator, df_clean, df_anom, mom, yoy, forecast_df, insights)

        st.markdown("**Context preview**")
        with st.expander("Show context (truncated)"):
            st.code(textwrap.shorten(context_text, width=2000, placeholder="..."), language='text')

    # Buttons: Ask (with hybrid call)
    if st.button("Ask (Hybrid)"):
        if not user_question.strip():
            st.warning("Please enter a question first.")
        else:
            prompt = user_question
            if use_context and context_text:
                # inject context
                ai_response = ask_ai_hybrid(prompt, context=context_text)
            else:
                ai_response = ask_ai_hybrid(prompt, context="")

            st.markdown("### 🤖 AI Response")
            st.write(ai_response)

    # Quick canned actions
    st.markdown('---')
    st.markdown('**Quick Actions**')
    if st.button('Explain anomalies'):
        q = 'Explain the anomalies found in the dataset and suggest likely causes and remediation steps.'
        res = answer_about_indicator(indicator if indicator else 'General', q)
        st.write(res)

    if st.button('Generate report paragraph'):
        q = 'Write a professional paragraph for the GRI report summarizing this indicator, the main trend, and 3 recommendations.'
        res = answer_about_indicator(indicator if indicator else 'General', q)
        st.write(res)

# Footer tips
st.markdown('---')
st.caption('Mode: Hybrid — Groq online with offline fallback. Upload files for best context-aware answers. Keep questions in English.')
