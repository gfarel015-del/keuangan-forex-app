import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
import re
from datetime import datetime
from PIL import Image
import pytesseract

st.set_page_config(page_title="Cashflow & Forex Pro", layout="centered")

@st.cache_resource
def init_connection():

    scopes = [
        "https://www.googleapis.com" + "/auth/spreadsheets",
        "https://www.googleapis.com" + "/auth/drive"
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
    st.error(f"Gagal terhubung ke Google Sheets. Periksa pengaturan Secrets: {e}")
    st.stop()

def get_df(worksheet, expected_cols):
    data = worksheet.get_all_records()
    if not data:
        return pd.DataFrame(columns=expected_cols)
    return pd.DataFrame(data)

df_cash = get_df(ws_cash, ["Tanggal", "Jenis", "Kategori", "Nominal", "Keterangan", "Bukti_Mutasi"])
df_forex = get_df(ws_forex, ["Tanggal", "Pair", "Tipe", "Lot", "Kategori_Setup", "PnL"])

st.title("💰 Cashflow & Trading Control")
st.caption("Tersinkronisasi otomatis dengan Google Sheets.")

if not df_cash.empty:
    df_cash["Nominal"] = pd.to_numeric(df_cash["Nominal"], errors="coerce").fillna(0)
    total_masuk = df_cash[df_cash["Jenis"] == "Pemasukan"]["Nominal"].sum()
    total_keluar = df_cash[df_cash["Jenis"] == "Pengeluaran"]["Nominal"].sum()
else:
    total_masuk, total_keluar = 0, 0

sisa_uang = total_masuk - total_keluar

col1, col2, col3 = st.columns(3)
col1.metric("Total Masuk", f"Rp {total_masuk:,.0f}")
col2.metric("Total Keluar", f"Rp {total_keluar:,.0f}")
col3.metric("Sisa Bersih", f"Rp {sisa_uang:,.0f}", delta=f"{sisa_uang:,.0f}")

if sisa_uang < 0:
    st.error("⚠️ **DEFISIT:** Pengeluaran melebihi uang masuk (Kiriman + WD Trading)!")
elif total_masuk > 0 and sisa_uang < (0.2 * total_masuk):
    st.warning("⚠️ **WASPADA:** Sisa uang di bawah 20%. Kendalikan pengeluaran harian!")

st.divider()

tab1, tab2, tab3 = st.tabs(["💸 Catat Mutasi", "📊 Analisis Kebocoran", "📈 Jurnal MT5"])

with tab1:
    st.subheader("Catat Pemasukan & Pengeluaran")
    jenis = st.radio("Jenis Transaksi:", ["Pengeluaran", "Pemasukan"], horizontal=True)
    
    uploaded_mutasi = st.file_uploader(
        "1. Upload Bukti / Screenshot Mutasi (Wajib)", 
        type=["jpg", "jpeg", "png", "pdf", "csv"]
    )
    
    detected_amount = 0
    if uploaded_mutasi is not None:
        st.success(f"Bukti valid terlampir: **{uploaded_mutasi.name}**")
        
        if uploaded_mutasi.type in ["image/jpeg", "image/png", "image/jpg"]:
            try:
                img = Image.open(uploaded_mutasi)
                text = pytesseract.image_to_string(img)
                angka = re.findall(r'(?:Rp\.?\s?)(\d{1,3}(?:[.,]\d{3})+)', text)
                if angka:
                    detected_amount = int(angka[0].replace(".", "").replace(",", ""))
                    st.info(f"🔍 Nominal terbaca otomatis: **Rp {detected_amount:,.0f}**")
            except Exception:
                pass

        with st.form("form_kas", clear_on_submit=True):
            tgl = st.date_input("Tanggal", datetime.today())
            if jenis == "Pemasukan":
                kategori = st.selectbox("Sumber Dana", ["Kiriman Bulanan", "Withdraw Profit Trading", "Lainnya"])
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
            
            nominal = st.number_input("Nominal (Rp)", min_value=1000, step=1000, value=detected_amount if detected_amount >= 1000 else 10000)
            ket = st.text_input("Keterangan (misal: WD News NFP / Bayar Makan)")
            
            if st.form_submit_button("Simpan ke Google Sheets"):
                ws_cash.append_row([str(tgl), jenis, kategori, int(nominal), ket, uploaded_mutasi.name])
                st.success("✅ Data berhasil disimpan permanen!")
                st.rerun()
    else:
        st.error("🔒 Terkunci! Unggah bukti mutasi terlebih dahulu untuk membuka form pencatatan.")

with tab2:
    st.subheader("Evaluasi Pengeluaran")
    if not df_cash.empty and "Pengeluaran" in df_cash["Jenis"].values:
        df_out = df_cash[df_cash["Jenis"] == "Pengeluaran"]
        rekap = df_out.groupby("Kategori")["Nominal"].sum().sort_values(ascending=False)
        st.bar_chart(rekap)
        
        st.warning(f"📌 **Kebocoran Terbesar:** **{rekap.index[0]}** (Rp {rekap.iloc[0]:,.0f})")
        st.dataframe(df_cash.iloc[::-1], use_container_width=True)
    else:
        st.info("Belum ada data pengeluaran.")

with tab3:
    st.subheader("Performa & Konsistensi Trading")
    
    with st.expander("📂 Import Riwayat MT5 (CSV / HTML)"):
        mt5_file = st.file_uploader("Upload Report MT5", type=["csv", "html", "htm"])
        if mt5_file is not None:
            try:
                if mt5_file.name.endswith(".csv"):
                    st.dataframe(pd.read_csv(mt5_file).head(5))
                else:
                    tables = pd.read_html(mt5_file)
                    st.dataframe(tables[0].head(10))
            except Exception as e:
                st.error(f"Gagal membaca file: {e}")

    if not df_forex.empty:
        df_forex["PnL"] = pd.to_numeric(df_forex["PnL"], errors="coerce").fillna(0)
        total_trd = len(df_forex)
        wins = len(df_forex[df_forex["PnL"] > 0])
        losses = len(df_forex[df_forex["PnL"] < 0])
        win_rate = (wins / total_trd) * 100
        net_pnl = df_forex["PnL"].sum()
        
        c1, c2, c3 = st.columns(3)
        c1.metric("Win Rate", f"{win_rate:.1f}%", f"{wins}W / {losses}L")
        c2.metric("Net PnL ($)", f"${net_pnl:.2f}")
        c3.metric("Total Entry", f"{total_trd}x")
        
        st.write("**Profit/Loss per Jenis Setup:**")
        st.bar_chart(df_forex.groupby("Kategori_Setup")["PnL"].sum())
        
        df_forex["Kurva"] = df_forex["PnL"].cumsum()
        st.line_chart(df_forex["Kurva"])

    with st.expander("➕ Catat Entry Trading Baru", expanded=True):
        with st.form("form_forex", clear_on_submit=True):
            tgl_f = st.date_input("Tanggal Entry", datetime.today())
            pair = st.selectbox("Pair", ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "Lainnya"])
            tipe = st.radio("Posisi", ["BUY", "SELL"], horizontal=True)
            lot = st.number_input("Lot", min_value=0.01, step=0.01, value=0.01)
            setup = st.selectbox("Setup", ["Trading News (NFP/CPI/FOMC)", "SND Zone", "Price Action", "Lainnya"])
            pnl = st.number_input("Profit / Loss ($)", step=1.0)
            
            if st.form_submit_button("Simpan Jurnal Trading"):
                ws_forex.append_row([str(tgl_f), pair, tipe, float(lot), setup, float(pnl)])
                st.success("✅ Entry trading tersimpan permanen!")
                st.rerun()
