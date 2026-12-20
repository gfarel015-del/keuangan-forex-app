import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
import plotly.express as px
import plotly.graph_objects as go

st.set_page_config(page_title="Cashflow & Forex Pro v3", page_icon="💰", layout="centered")

@st.cache_resource
def init_connection():
    scopes = [
        "https://" + "https://googleapis.com",
        "https://" + "https://googleapis.com"
    ]
    creds_dict = dict(st.secrets["gcp_service_account"])
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    return client

try:
    client = init_connection()
    sheet_url = st.secrets["sheet_url"]
    spreadsheet = client.open_by_url(sheet_url)
    ws_cash = spreadsheet.worksheet("Arus_Kas")
    ws_forex = spreadsheet.worksheet("Jurnal_Forex")
except Exception as e:
    st.error(f"Gagal terhubung ke Google Sheets: {e}")
    st.stop()

def get_df(worksheet, expected_cols):
    data = worksheet.get_all_records()
    if not data:
        return pd.DataFrame(columns=expected_cols)
    return pd.DataFrame(data)

df_cash = get_df(ws_cash, ["Tanggal", "Jenis", "Kategori", "Nominal", "Keterangan", "Bukti_Mutasi"])
df_forex = get_df(ws_forex, ["Tanggal", "Pair", "Tipe", "Lot", "Kategori_Setup", "PnL"])

st.title("💰 Cashflow & Trading Control")
st.caption("v3.0 — Multi-Currency Auto-IDR, Interactive Charts & MT5 Analytics")

# ==========================================
# FILTER BULANAN & KARTU METRIK UTAMA
# ==========================================
if not df_cash.empty:
    df_cash["Nominal"] = pd.to_numeric(df_cash["Nominal"], errors="coerce").fillna(0)
    df_cash["Bulan"] = df_cash["Tanggal"].astype(str).str.slice(0, 7)
    daftar_bulan = ["Semua Waktu"] + sorted(df_cash["Bulan"].unique().tolist(), reverse=True)
else:
    daftar_bulan = ["Semua Waktu"]

pilih_bulan = st.selectbox("📅 Pilih Periode Laporan:", daftar_bulan)

if pilih_bulan != "Semua Waktu" and not df_cash.empty:
    df_cash_view = df_cash[df_cash["Bulan"] == pilih_bulan]
else:
    df_cash_view = df_cash

if not df_cash_view.empty:
    total_masuk = df_cash_view[df_cash_view["Jenis"] == "Pemasukan"]["Nominal"].sum()
    total_keluar = df_cash_view[df_cash_view["Jenis"] == "Pengeluaran"]["Nominal"].sum()
else:
    total_masuk, total_keluar = 0, 0

sisa_uang = total_masuk - total_keluar
savings_rate = ((sisa_uang / total_masuk) * 100) if total_masuk > 0 else 0

c1, c2, c3 = st.columns(3)
c1.metric("Total Masuk (Rp)", f"Rp {total_masuk:,.0f}")
c2.metric("Total Keluar (Rp)", f"Rp {total_keluar:,.0f}")
c3.metric("Sisa Bersih", f"Rp {sisa_uang:,.0f}", delta=f"{savings_rate:.1f}% Tersisa")

if sisa_uang < 0:
    st.error("🚨 **STATUS MINUS (DEFISIT):** Pengeluaran lebih besar daripada uang masuk!")
elif total_masuk > 0 and savings_rate < 20:
    st.warning("⚠️ **WASPADA:** Sisa uang di bawah 20% dari pemasukan. Tahan pengeluaran non-primer!")
elif total_masuk > 0:
    st.success(f"✅ **STATUS POSITIF:** Kamu berhasil mempertahankan **{savings_rate:.1f}%** dari total pemasukanmu!")

st.divider()

tab1, tab2, tab3 = st.tabs(["💸 Catat Mutasi (Multi-Kurs)", "📊 Statistik & Grafik", "📈 Jurnal & Import MT5"])

# ==========================================
# TAB 1: INPUT ARUS KAS MULTI-MATA UANG (WAJIB MUTASI)
# ==========================================
with tab1:
    st.subheader("Input Pemasukan & Pengeluaran")
    jenis = st.radio("Jenis Transaksi:", ["Pengeluaran", "Pemasukan"], horizontal=True)
    
    uploaded_mutasi = st.file_uploader(
        "1. Unggah Bukti / Screenshot Mutasi (Wajib)", 
        type=["jpg", "jpeg", "png", "pdf", "csv"]
    )
    
    if uploaded_mutasi is not None:
        st.success(f"Bukti valid terlampir: **{uploaded_mutasi.name}**")
        
        mata_uang_kas = st.selectbox("Pilih Mata Uang Transaksi:", ["IDR (Rupiah)", "USD (Dolar $)", "Cent (USC)"])
        kurs_kas = 16000
        if mata_uang_kas in ["USD (Dolar $)", "Cent (USC)"]:
            kurs_kas = st.number_input("Kurs Konversi ke Rupiah (Rp per $1):", min_value=1000, value=16000, step=100)

        with st.form("form_kas", clear_on_submit=True):
            tgl = st.date_input("Tanggal Transaksi", datetime.today())
            if jenis == "Pemasukan":
                kategori = st.selectbox("Sumber Pemasukan", ["Kiriman Bulanan", "Withdraw Profit Trading", "Bonus / Lainnya"])
            else:
                kategori = st.selectbox("Kategori Pengeluaran", [
                    "Makan & Minum / Nongkrong",
                    "Topup Akun Trading",
                    "Topup E-Wallet (DANA/dll)",
                    "Transportasi & Bensin",
                    "Tagihan / Kuota / Kos",
                    "Belanja / Keinginan",
                    "Lainnya"
                ])
            
            raw_nominal = st.number_input(
                f"Nominal dalam {mata_uang_kas}:", 
                min_value=0.01, 
                step=1.0 if mata_uang_kas != "IDR (Rupiah)" else 1000.0, 
                value=10.0 if mata_uang_kas != "IDR (Rupiah)" else 10000.0
            )
            
            # Hitung otomatis ke Rupiah
            if mata_uang_kas == "USD (Dolar $)":
                nominal_rp = int(round(raw_nominal * kurs_kas))
                info_kurs = f" [${raw_nominal:,.2f} x Rp {kurs_kas:,}]"
            elif mata_uang_kas == "Cent (USC)":
                usd_eq = raw_nominal / 100.0
                nominal_rp = int(round(usd_eq * kurs_kas))
                info_kurs = f" [{raw_nominal:,.0f} Cent = ${usd_eq:,.2f} x Rp {kurs_kas:,}]"
            else:
                nominal_rp = int(round(raw_nominal))
                info_kurs = ""

            st.info(f"💱 Otomatis dicatat sebagai: **Rp {nominal_rp:,.0f}**")
            ket = st.text_input("Keterangan Detail (misal: WD News NFP / Kiriman Orang Tua)")
            
            if st.form_submit_button("Simpan ke Buku Kas"):
                ket_final = f"{ket}{info_kurs}".strip()
                ws_cash.append_row([str(tgl), jenis, kategori, nominal_rp, ket_final, uploaded_mutasi.name])
                st.success(f"✅ Tersimpan sebesar Rp {nominal_rp:,.0f}!")
                st.rerun()
    else:
        st.error("🔒 Terkunci! Unggah bukti mutasi terlebih dahulu agar pencatatan tetap akurat.")

# ==========================================
# TAB 2: GRAFIK STATISTIK & ANALISIS KEBOCORAN
# ==========================================
with tab2:
    st.subheader("Visualisasi Arus Kas & Kebocoran")
    
    # Grafik 1: Perbandingan Bulanan Pemasukan vs Pengeluaran
    if not df_cash.empty:
        rekap_bulanan = df_cash.groupby(["Bulan", "Jenis"])["Nominal"].sum().reset_index()
        fig_bar = px.bar(
            rekap_bulanan, x="Bulan", y="Nominal", color="Jenis", barmode="group",
            title="Perbandingan Pemasukan vs Pengeluaran per Bulan",
            color_discrete_map={"Pemasukan": "#00CC96", "Pengeluaran": "#EF553B"}
        )
        fig_bar.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig_bar, use_container_width=True)

    # Grafik 2: Donut Chart Kebocoran Pengeluaran
    if not df_cash_view.empty and "Pengeluaran" in df_cash_view["Jenis"].values:
        df_out = df_cash_view[df_cash_view["Jenis"] == "Pengeluaran"]
        rekap_kat = df_out.groupby("Kategori")["Nominal"].sum().reset_index().sort_values(by="Nominal", ascending=False)
        
        fig_pie = px.pie(
            rekap_kat, values="Nominal", names="Kategori", hole=0.45,
            title=f"Proporsi Kebocoran Pengeluaran ({pilih_bulan})"
        )
        fig_pie.update_traces(textposition="inside", textinfo="percent+label")
        fig_pie.update_layout(height=350, showlegend=False, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig_pie, use_container_width=True)
        
        top_kat = rekap_kat.iloc[0]["Kategori"]
        top_val = rekap_kat.iloc[0]["Nominal"]
        st.warning(f"📌 **Pos Paling Boros:** **{top_kat}** (Rp {top_val:,.0f})")
    else:
        st.info("Belum ada data pengeluaran pada periode ini.")

    if not df_cash_view.empty:
        st.subheader("Riwayat Mutasi Tercatat")
        st.dataframe(df_cash_view.drop(columns=["Bulan"], errors="ignore").iloc[::-1], use_container_width=True)

# ==========================================
# TAB 3: JURNAL FOREX & AUTO-IMPORT MT5
# ==========================================
with tab3:
    st.subheader("Evaluasi Konsistensi Trading")
    
    with st.expander("📂 Auto-Import Laporan MT5 (HTML / CSV) ke Google Sheets"):
        akun_import = st.selectbox("Mata Uang Akun di Laporan MT5:", ["IDR (Rupiah)", "Cent (USC)", "USD ($)"], key="imp_curr")
        kurs_import = st.number_input("Kurs USD/IDR (jika pilih IDR):", min_value=1000, value=16000, step=500, key="imp_kurs")
        setup_import = st.selectbox("Label Setup Laporan Ini:", ["Trading News (NFP/CPI/FOMC)", "SND Zone", "Price Action", "Campuran / Lainnya"], key="imp_setup")
        
        mt5_file = st.file_uploader("Upload File Report MT5 (.html / .csv)", type=["html", "htm", "csv"])
        
        if mt5_file is not None:
            try:
                if mt5_file.name.endswith(".csv"):
                    df_raw = pd.read_csv(mt5_file)
                else:
                    tables = pd.read_html(mt5_file)
                    df_raw = max(tables, key=len)
                
                df_raw.columns = [str(c).strip() for c in df_raw.columns]
                col_map = {}
                for c in df_raw.columns:
                    cl = c.lower()
                    if "symbol" in cl or "simbol" in cl: col_map["symbol"] = c
                    elif "type" in cl or "tipe" in cl: col_map["type"] = c
                    elif "volume" in cl or "lot" in cl: col_map["lot"] = c
                    elif "profit" in cl: col_map["profit"] = c
