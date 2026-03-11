"""
Bank Statement Reconciliation UI
Streamlit application for reconciling bank statements with CBS statements
"""

import streamlit as st
import pandas as pd
import io
import time
import threading
from reconciliation import ReconciliationEngine
import plotly.express as px
import plotly.graph_objects as go

# Extra time added to estimate (seconds)
ESTIMATE_SPARE_SECONDS = 300  # 5 minutes


def _estimate_recon_seconds(bank_rows: int, cbs_rows: int, match_ref: bool, match_amt_date: bool, match_desc: bool) -> float:
    """Rough estimate: comparisons scale with bank×cbs per strategy. ~150k comparisons/sec (conservative). Includes 5 min spare."""
    strategies = sum([match_ref, match_amt_date, match_desc])
    if strategies == 0:
        return 0.0
    comparisons = bank_rows * cbs_rows * strategies
    sec = comparisons / 150_000  # conservative
    sec = min(sec, 600)  # cap base at 10 min
    return sec + ESTIMATE_SPARE_SECONDS


def _format_min_sec(seconds: float) -> str:
    """Format seconds as 'X sec' if < 60, else 'X min Y sec'."""
    s = int(round(seconds))
    if s < 60:
        return f"{s} sec"
    m, s = divmod(s, 60)
    return f"{m} min {s} sec"

# Page configuration
st.set_page_config(
    page_title="Bank Statement Reconciliation",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS (including recon-running math/finance animations)
st.markdown("""
    <style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 2rem;
    }
    .metric-card {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
    }
    .success-box {
        background-color: #d4edda;
        border: 1px solid #c3e6cb;
        border-radius: 0.5rem;
        padding: 1rem;
        margin: 1rem 0;
    }
    .warning-box {
        background-color: #fff3cd;
        border: 1px solid #ffeaa7;
        border-radius: 0.5rem;
        padding: 1rem;
        margin: 1rem 0;
    }
    /* Recon running: math & finance animations */
    .recon-anim-container {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 1.5rem;
        padding: 1rem 1.5rem;
        margin: 0.5rem 0;
        background: linear-gradient(135deg, #e8f4fc 0%, #f0f7ff 50%, #e8f4fc 100%);
        border-radius: 12px;
        border: 1px solid #b8d4e8;
    }
    .recon-anim-container .recon-icon {
        font-size: 2rem;
        animation: recon-float 2s ease-in-out infinite;
    }
    .recon-anim-container .recon-icon:nth-child(1) { animation-delay: 0s; }
    .recon-anim-container .recon-icon:nth-child(2) { animation-delay: 0.2s; }
    .recon-anim-container .recon-icon:nth-child(3) { animation-delay: 0.4s; }
    .recon-anim-container .recon-icon:nth-child(4) { animation-delay: 0.6s; }
    .recon-anim-container .recon-icon:nth-child(5) { animation-delay: 0.8s; }
    .recon-anim-container .recon-spin {
        font-size: 2rem;
        animation: recon-spin 1.5s linear infinite;
    }
    .recon-anim-container .recon-pulse {
        font-size: 1.5rem;
        color: #1f77b4;
        font-weight: 600;
        animation: recon-pulse 1.2s ease-in-out infinite;
    }
    @keyframes recon-float {
        0%, 100% { transform: translateY(0); opacity: 1; }
        50% { transform: translateY(-6px); opacity: 0.85; }
    }
    @keyframes recon-spin {
        from { transform: rotate(0deg); }
        to { transform: rotate(360deg); }
    }
    @keyframes recon-pulse {
        0%, 100% { opacity: 1; transform: scale(1); }
        50% { opacity: 0.7; transform: scale(1.05); }
    }
    </style>
""", unsafe_allow_html=True)

def main():
    st.markdown('<h1 class="main-header">🏦 Bank Statement Reconciliation</h1>', unsafe_allow_html=True)
    st.markdown("---")
    
    # Initialize session state
    if 'recon_engine' not in st.session_state:
        st.session_state.recon_engine = ReconciliationEngine()
    if 'bank_loaded' not in st.session_state:
        st.session_state.bank_loaded = False
    if 'cbs_loaded' not in st.session_state:
        st.session_state.cbs_loaded = False
    if 'reconciliation_done' not in st.session_state:
        st.session_state.reconciliation_done = False
    if 'last_bank_file_name' not in st.session_state:
        st.session_state.last_bank_file_name = None
    if 'last_cbs_file_name' not in st.session_state:
        st.session_state.last_cbs_file_name = None
    
    # Sidebar for file uploads and settings
    with st.sidebar:
        st.header("📁 File Upload")
        
        # Bank Statement Upload
        st.subheader("Bank Statement")
        bank_file = st.file_uploader(
            "Upload Bank Statement",
            type=['csv', 'xlsx', 'xls'],
            key='bank_upload',
            help="Upload your bank statement in CSV or Excel format"
        )
        
        if bank_file is None:
            st.session_state.last_bank_file_name = None
            st.session_state.bank_loaded = False
        elif bank_file is not None:
            try:
                if st.session_state.get('last_bank_file_name') != bank_file.name:
                    file_type = 'csv' if bank_file.name.endswith('.csv') else 'excel'
                    file_bytes = io.BytesIO(bank_file.read())
                    file_bytes.name = bank_file.name
                    st.session_state.recon_engine.load_bank_statement(file_bytes, file_type)
                    st.session_state.last_bank_file_name = bank_file.name
                st.session_state.bank_loaded = True
                st.success(f"✅ Bank statement loaded: {bank_file.name}")
                st.info(f"Rows: {len(st.session_state.recon_engine.bank_df)}")
                
                bank_df = st.session_state.recon_engine.bank_df
                bank_col_list = list(bank_df.columns)
                st.caption("Amount columns (optional — override auto-detect)")
                bc, bd = st.columns(2)
                with bc:
                    bank_credit_sel = st.selectbox(
                        "Bank: Credit column",
                        options=["(Auto-detect)"] + bank_col_list,
                        key="bank_credit_col",
                        help="Column containing credit amounts. Use Auto-detect if column names are standard."
                    )
                with bd:
                    bank_debit_sel = st.selectbox(
                        "Bank: Debit column",
                        options=["(Auto-detect)"] + bank_col_list,
                        key="bank_debit_col",
                        help="Column containing debit amounts."
                    )
                bank_credit_col = None if bank_credit_sel == "(Auto-detect)" else bank_credit_sel
                bank_debit_col = None if bank_debit_sel == "(Auto-detect)" else bank_debit_sel
                st.session_state.recon_engine.set_bank_amount_columns(bank_credit_col, bank_debit_col)
                
                bank_cols = st.session_state.recon_engine.detect_columns(bank_df)
                with st.expander("Detected Columns"):
                    st.json(bank_cols)
            except Exception as e:
                st.error(f"Error loading bank statement: {str(e)}")
                st.session_state.bank_loaded = False
        
        st.markdown("---")
        
        # CBS Statement Upload
        st.subheader("CBS Statement")
        cbs_file = st.file_uploader(
            "Upload CBS Statement",
            type=['csv', 'xlsx', 'xls'],
            key='cbs_upload',
            help="Upload your CBS statement in CSV or Excel format"
        )
        
        if cbs_file is None:
            st.session_state.last_cbs_file_name = None
            st.session_state.cbs_loaded = False
        elif cbs_file is not None:
            try:
                if st.session_state.get('last_cbs_file_name') != cbs_file.name:
                    file_type = 'csv' if cbs_file.name.endswith('.csv') else 'excel'
                    file_bytes = io.BytesIO(cbs_file.read())
                    file_bytes.name = cbs_file.name
                    st.session_state.recon_engine.load_cbs_statement(file_bytes, file_type)
                    st.session_state.last_cbs_file_name = cbs_file.name
                st.session_state.cbs_loaded = True
                st.success(f"✅ CBS statement loaded: {cbs_file.name}")
                st.info(f"Rows: {len(st.session_state.recon_engine.cbs_df)}")
                
                cbs_df = st.session_state.recon_engine.cbs_df
                cbs_col_list = list(cbs_df.columns)
                st.caption("Amount columns (optional — override auto-detect)")
                cc, cd = st.columns(2)
                with cc:
                    cbs_credit_sel = st.selectbox(
                        "CBS: Credit column",
                        options=["(Auto-detect)"] + cbs_col_list,
                        key="cbs_credit_col",
                        help="Column containing credit amounts."
                    )
                with cd:
                    cbs_debit_sel = st.selectbox(
                        "CBS: Debit column",
                        options=["(Auto-detect)"] + cbs_col_list,
                        key="cbs_debit_col",
                        help="Column containing debit amounts."
                    )
                cbs_credit_col = None if cbs_credit_sel == "(Auto-detect)" else cbs_credit_sel
                cbs_debit_col = None if cbs_debit_sel == "(Auto-detect)" else cbs_debit_sel
                st.session_state.recon_engine.set_cbs_amount_columns(cbs_credit_col, cbs_debit_col)
                
                cbs_cols = st.session_state.recon_engine.detect_columns(cbs_df)
                with st.expander("Detected Columns"):
                    st.json(cbs_cols)
            except Exception as e:
                st.error(f"Error loading CBS statement: {str(e)}")
                st.session_state.cbs_loaded = False
        
        st.markdown("---")
        
        # Reconciliation Settings
        st.header("⚙️ Reconciliation Settings")
        
        amount_tolerance = st.number_input(
            "Amount tolerance (decimal difference)",
            min_value=0.0,
            max_value=1000000.0,
            value=0.01,
            step=0.01,
            format="%.4f",
            help="Max difference in amounts to still consider a match (e.g. 0.01 for rounding; increase if decimals differ between files)."
        )
        
        date_tolerance = st.number_input(
            "Value / Transaction date tolerance (days)",
            min_value=0,
            max_value=30,
            value=2,
            step=1,
            help="Max days between value dates (or transaction dates) to consider a match. Default 2 days."
        )
        
        bank_credit_is_cbs_debit = st.checkbox(
            "Bank credit = CBS debit (opposite signs match)",
            value=True,
            help="When enabled: bank credit matches CBS debit (same amount, opposite side). Standard for bank vs core banking reconciliation."
        )
        
        st.caption("Only the strategies checked below are used when you run reconciliation.")
        match_by_reference = st.checkbox("Match by Reference Number", value=True)
        match_by_amount_date = st.checkbox("Match by Amount + Date", value=True)
        match_by_description = st.checkbox("Match by Description (Fuzzy)", value=False)
        
        at_least_one_strategy = match_by_reference or match_by_amount_date or match_by_description
        
        # Estimated time when both files loaded
        if st.session_state.bank_loaded and st.session_state.cbs_loaded and at_least_one_strategy:
            bank_rows = len(st.session_state.recon_engine.bank_df)
            cbs_rows = len(st.session_state.recon_engine.cbs_df)
            est_sec = _estimate_recon_seconds(
                bank_rows, cbs_rows,
                match_by_reference, match_by_amount_date, match_by_description
            )
            st.caption(f"⏱️ Est. time for {bank_rows:,} × {cbs_rows:,} rows (selected strategies): **~{_format_min_sec(est_sec)}**")
        
        # Run Reconciliation Button
        if st.button("🔄 Run Reconciliation", type="primary", width='stretch'):
            if not st.session_state.bank_loaded or not st.session_state.cbs_loaded:
                st.warning("⚠️ Please upload both Bank and CBS statements first")
            elif not at_least_one_strategy:
                st.warning("⚠️ Select at least one matching strategy (Reference, Amount+Date, or Description).")
            else:
                bank_rows = len(st.session_state.recon_engine.bank_df)
                cbs_rows = len(st.session_state.recon_engine.cbs_df)
                est_sec = _estimate_recon_seconds(
                    bank_rows, cbs_rows,
                    match_by_reference, match_by_amount_date, match_by_description
                )
                result_holder = {"summary": None, "error": None, "done": False}
                engine = st.session_state.recon_engine
                kwargs = {
                    "amount_tolerance": amount_tolerance,
                    "date_tolerance_days": date_tolerance,
                    "match_by_reference": match_by_reference,
                    "match_by_amount_date": match_by_amount_date,
                    "match_by_description": match_by_description,
                    "fuzzy_match": match_by_description,
                    "bank_credit_is_cbs_debit": bank_credit_is_cbs_debit,
                }

                def run_recon():
                    try:
                        s = engine.reconcile(**kwargs)
                        result_holder["summary"] = s
                    except Exception as e:
                        result_holder["error"] = str(e)
                    finally:
                        result_holder["done"] = True

                thread = threading.Thread(target=run_recon)
                thread.start()
                t0 = time.perf_counter()
                # Single container so the loader is the only focus; no other interactions
                loader_placeholder = st.empty()
                recon_anim_html = """
                <div class="recon-anim-container">
                    <span class="recon-icon">📊</span>
                    <span class="recon-icon">💰</span>
                    <span class="recon-spin">🔢</span>
                    <span class="recon-icon">📈</span>
                    <span class="recon-icon">📋</span>
                    <span class="recon-pulse">Reconciling…</span>
                </div>
                """
                while not result_holder["done"]:
                    elapsed = time.perf_counter() - t0
                    remaining = est_sec - elapsed
                    if remaining >= 0:
                        time_text = f"**Elapsed:** {_format_min_sec(elapsed)}  ·  **Remaining:** ~{_format_min_sec(remaining)}"
                    else:
                        time_text = f"**Elapsed:** {_format_min_sec(elapsed)}  ·  **Over by:** {_format_min_sec(-remaining)}"
                    with loader_placeholder.container():
                        st.warning("⏳ **Reconciliation in progress.** Please wait — do not refresh or click. The loader below is your progress.")
                        st.markdown(recon_anim_html, unsafe_allow_html=True)
                        st.markdown(f"⏱️ {time_text}")
                    time.sleep(1)
                thread.join()
                loader_placeholder.empty()

                if result_holder["error"]:
                    st.error(f"Error during reconciliation: {result_holder['error']}")
                    st.session_state.reconciliation_done = False
                else:
                    elapsed = time.perf_counter() - t0
                    st.session_state.reconciliation_summary = result_holder["summary"]
                    st.session_state.reconciliation_done = True
                    st.session_state.recon_elapsed_sec = elapsed
                    st.success(f"✅ Reconciliation completed in **{_format_min_sec(elapsed)}**")
        
        st.markdown("---")
        st.caption("Developed by **Erick D. Makilagi** · [GitHub](https://github.com/makilagied) · [☕ Buy me a coffee](https://snippe.me/pay/makilagied)")
    
    # Main content area
    if st.session_state.bank_loaded and st.session_state.cbs_loaded:
        # Show data previews
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("📊 Bank Statement Preview")
            st.dataframe(st.session_state.recon_engine.bank_df.head(10), width='stretch')
        
        with col2:
            st.subheader("📊 CBS Statement Preview")
            st.dataframe(st.session_state.recon_engine.cbs_df.head(10), width='stretch')
        
        # Show reconciliation results
        if st.session_state.reconciliation_done:
            st.markdown("---")
            st.header("📈 Reconciliation Results")
            if st.session_state.get("recon_elapsed_sec") is not None:
                st.caption(f"⏱️ Completed in **{_format_min_sec(st.session_state.recon_elapsed_sec)}**")
            summary = st.session_state.reconciliation_summary
            if summary['matched_count'] == 0 and (summary['total_bank_transactions'] > 0 and summary['total_cbs_transactions'] > 0):
                st.warning(
                    "**No matches found.** Check: (1) **Bank** = file from the bank, **CBS** = file from your core banking system. "
                    "(2) Value/transaction date tolerance (e.g. 2 days). (3) Amount tolerance for decimal differences. "
                    "(4) Credit/Debit column selection for each file."
                )
            
            # Summary Metrics
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric(
                    "Total Matched",
                    f"{summary['matched_count']}",
                    f"{summary['match_percentage']:.1f}%"
                )
            
            with col2:
                st.metric(
                    "Unmatched Bank",
                    summary['unmatched_bank_count']
                )
            
            with col3:
                st.metric(
                    "Unmatched CBS",
                    summary['unmatched_cbs_count']
                )
            
            with col4:
                st.metric(
                    "Amount Difference",
                    f"TZS {summary['difference']:,.2f}"
                )
            
            # Visualizations
            st.markdown("### 📊 Visualizations")
            
            col1, col2 = st.columns(2)
            
            with col1:
                # Match status pie chart
                fig_pie = px.pie(
                    values=[
                        summary['matched_count'],
                        summary['unmatched_bank_count'],
                        summary['unmatched_cbs_count']
                    ],
                    names=['Matched', 'Unmatched Bank', 'Unmatched CBS'],
                    title="Reconciliation Status"
                )
                st.plotly_chart(fig_pie, width='stretch')
            
            with col2:
                # Amount comparison bar chart
                fig_bar = go.Figure()
                fig_bar.add_trace(go.Bar(
                    name='Bank Total',
                    x=['Total Amount'],
                    y=[summary['bank_total']],
                    marker_color='#1f77b4'
                ))
                fig_bar.add_trace(go.Bar(
                    name='CBS Total',
                    x=['Total Amount'],
                    y=[summary['cbs_total']],
                    marker_color='#ff7f0e'
                ))
                fig_bar.update_layout(
                    title="Amount Comparison",
                    yaxis_title="Amount",
                    barmode='group'
                )
                st.plotly_chart(fig_bar, width='stretch')
            
            # Detailed Results Tabs
            st.markdown("### 📋 Detailed Results")

            # Build full report workbook (Summary + Matched + Unmatched Bank + Unmatched CBS)
            report_data = {
                "Metric": [
                    "Total Bank Transactions", "Total CBS Transactions", "Matched Transactions",
                    "Unmatched Bank Transactions", "Unmatched CBS Transactions", "Match Percentage",
                    "Bank Total Amount", "CBS Total Amount", "Matched Bank Amount", "Matched CBS Amount", "Total Difference",
                ],
                "Value": [
                    str(summary["total_bank_transactions"]), str(summary["total_cbs_transactions"]), str(summary["matched_count"]),
                    str(summary["unmatched_bank_count"]), str(summary["unmatched_cbs_count"]), f"{summary['match_percentage']:.2f}%",
                    f"TZS {summary['bank_total']:,.2f}", f"TZS {summary['cbs_total']:,.2f}",
                    f"TZS {summary['matched_bank_total']:,.2f}", f"TZS {summary['matched_cbs_total']:,.2f}", f"TZS {summary['difference']:,.2f}",
                ],
            }
            summary_report_df = pd.DataFrame(report_data)
            matched_full_df = st.session_state.recon_engine.get_matched_details() if st.session_state.recon_engine.matched_pairs else pd.DataFrame()
            buf = io.BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as wb:
                summary_report_df.to_excel(wb, sheet_name="Summary", index=False)
                matched_full_df.to_excel(wb, sheet_name="Matched", index=False)
                st.session_state.recon_engine.unmatched_bank.to_excel(wb, sheet_name="Unmatched Bank", index=False)
                st.session_state.recon_engine.unmatched_cbs.to_excel(wb, sheet_name="Unmatched CBS", index=False)
            buf.seek(0)
            st.download_button(
                label="📥 Download full report (Excel workbook)",
                data=buf,
                file_name="reconciliation_full_report.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="download_full_report",
            )
            st.markdown("")  # spacing
            
            tab1, tab2, tab3, tab4 = st.tabs([
                "✅ Matched Transactions",
                "⚠️ Unmatched Bank",
                "⚠️ Unmatched CBS",
                "📊 Summary Report"
            ])
            
            with tab1:
                st.subheader("Matched Transactions")
                if st.session_state.recon_engine.matched_pairs:
                    matched_df = st.session_state.recon_engine.get_matched_details()
                    st.dataframe(matched_df, width='stretch')
                    
                    # Download button
                    csv = matched_df.to_csv(index=False)
                    st.download_button(
                        label="📥 Download Matched Transactions (CSV)",
                        data=csv,
                        file_name="matched_transactions.csv",
                        mime="text/csv"
                    )
                else:
                    st.info("No matched transactions found.")
            
            with tab2:
                st.subheader("Unmatched Bank Transactions")
                if len(st.session_state.recon_engine.unmatched_bank) > 0:
                    st.dataframe(st.session_state.recon_engine.unmatched_bank, width='stretch')
                    
                    # Download button
                    csv = st.session_state.recon_engine.unmatched_bank.to_csv(index=False)
                    st.download_button(
                        label="📥 Download Unmatched Bank (CSV)",
                        data=csv,
                        file_name="unmatched_bank.csv",
                        mime="text/csv"
                    )
                else:
                    st.success("All bank transactions are matched!")
            
            with tab3:
                st.subheader("Unmatched CBS Transactions")
                if len(st.session_state.recon_engine.unmatched_cbs) > 0:
                    st.dataframe(st.session_state.recon_engine.unmatched_cbs, width='stretch')
                    
                    # Download button
                    csv = st.session_state.recon_engine.unmatched_cbs.to_csv(index=False)
                    st.download_button(
                        label="📥 Download Unmatched CBS (CSV)",
                        data=csv,
                        file_name="unmatched_cbs.csv",
                        mime="text/csv"
                    )
                else:
                    st.success("All CBS transactions are matched!")
            
            with tab4:
                st.subheader("Reconciliation Summary Report")
                
                report_data = {
                    'Metric': [
                        'Total Bank Transactions',
                        'Total CBS Transactions',
                        'Matched Transactions',
                        'Unmatched Bank Transactions',
                        'Unmatched CBS Transactions',
                        'Match Percentage',
                        'Bank Total Amount',
                        'CBS Total Amount',
                        'Matched Bank Amount',
                        'Matched CBS Amount',
                        'Total Difference'
                    ],
                    'Value': [
                        str(summary['total_bank_transactions']),
                        str(summary['total_cbs_transactions']),
                        str(summary['matched_count']),
                        str(summary['unmatched_bank_count']),
                        str(summary['unmatched_cbs_count']),
                        f"{summary['match_percentage']:.2f}%",
                        f"TZS {summary['bank_total']:,.2f}",
                        f"TZS {summary['cbs_total']:,.2f}",
                        f"TZS {summary['matched_bank_total']:,.2f}",
                        f"TZS {summary['matched_cbs_total']:,.2f}",
                        f"TZS {summary['difference']:,.2f}"
                    ]
                }
                
                report_df = pd.DataFrame(report_data)
                st.dataframe(report_df, width='stretch', hide_index=True)
                
                # Download summary
                csv = report_df.to_csv(index=False)
                st.download_button(
                    label="📥 Download Summary Report (CSV)",
                    data=csv,
                    file_name="reconciliation_summary.csv",
                    mime="text/csv"
                )
                
                # Column detection info
                with st.expander("Detected Column Mappings"):
                    col1, col2 = st.columns(2)
                    with col1:
                        st.write("**Bank Statement Columns:**")
                        st.json(summary['bank_columns'])
                    with col2:
                        st.write("**CBS Statement Columns:**")
                        st.json(summary['cbs_columns'])
    
    else:
        # Welcome message
        st.info("👈 Please upload both Bank Statement and CBS Statement files using the sidebar to begin reconciliation.")
        
        st.markdown("""
        ### 📖 How to Use:
        1. **Upload Files**: Use the sidebar to upload your Bank Statement and CBS Statement files (CSV or Excel format)
        2. **Configure Settings**: Adjust reconciliation parameters in the sidebar:
           - Amount Tolerance: Maximum difference in amounts to consider a match
           - Date Tolerance: Maximum days difference to consider a match
           - Matching Strategies: Choose which matching methods to use
        3. **Run Reconciliation**: Click the "Run Reconciliation" button
        4. **Review Results**: View matched and unmatched transactions in the detailed tabs
        5. **Export**: Download results as CSV files for further analysis
        
        ### 🔍 Matching Strategies:
        - **Reference Number**: Exact match on reference/transaction ID
        - **Amount + Date**: Match transactions with similar amounts and dates
        - **Description (Fuzzy)**: Fuzzy matching on transaction descriptions
        """)

if __name__ == "__main__":
    main()

