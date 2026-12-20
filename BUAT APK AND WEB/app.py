import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
import plotly.express as px

st.set_page_config(page_title="Cashflow & Forex Pro v3", page_icon="💰", layout="centered")

@st.cache_resource
def init_connection():
    scopes = [
        "https://" + "https://googleapis.com" + "/auth/spreadsheets",
        "https://" + "https://googleapis.com" + "/auth/drive"
    ]
    creds_dict = dict(st.secrets["gcp_service_account"])
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    return gspread.authorize(creds)

try:
    client = init_connection()
    spreadsheet = client.open_by_url(st.secrets["sheet_url"])
    ws_cash = spreadsheet.worksheet("Arus_Kas")
    ws_forex = spreadsheet.worksheet("Jurnal_Forex")
except Exception as e:
    st.error(f"Gagal terhubung ke Google Sheets: {e}")
    st.stop()

def get_df(ws, cols):
    data = ws.get_all_records()
    return pd.DataFrame(data) if data else pd.DataFrame(columns=cols)

df_cash = get_df(ws_cash, ["Tanggal", "Jenis", "Kategori", "Nominal", "Keterangan", "Bukti_Mutasi"])
df_forex = get_df(ws_forex, ["Tanggal", "Pair", "Tipe", "Lot", "Kategori_Setup", "PnL"])

st.title("💰 Cashflow & Trading Control")
st.caption("v3.0 — Multi-Currency Auto-IDR, Interactive Charts & MT5 Analytics")

if not df_cash.empty:
    df_cash["Nominal"] = pd.to_numeric(df_cash["Nominal"], errors="coerce").fillna(0)
    df_cash["Bulan"] = df_cash["Tanggal"].astype(str).str.slice(0, 7)
    daftar_bulan = ["Semua Waktu"] + sorted(df_cash["Bulan"].unique().tolist(), reverse=True)
else:
    daftar_bulan = ["Semua Waktu"]

pilih_bulan = st.selectbox("📅 Pilih Periode Laporan:", daftar_bulan)
df_cash_view = df_cash[df_cash["Bulan"] == pilih_bulan] if (pilih_bulan != "Semua Waktu" and not df_cash.empty) else df_cash

total_masuk = df_cash_view[df_cash_view["Jenis"] == "Pemasukan"]["Nominal"].sum() if not df_cash_view.empty else 0
total_keluar = df_cash_view[df_cash_view["Jenis"] == "Pengeluaran"]["Nominal"].sum() if not df_cash_view.empty else 0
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

with tab1:
    st.subheader("Input Pemasukan & Pengeluaran")
    jenis = st.radio("Jenis Transaksi:", ["Pengeluaran", "Pemasukan"], horizontal=True)
    uploaded_mutasi = st.file_uploader("1. Unggah Bukti / Screenshot Mutasi (Wajib)", type=["jpg", "jpeg", "png", "pdf", "csv"])
    
    if uploaded_mutasi is not None:
        st.success(f"Bukti valid terlampir: **{uploaded_mutasi.name}**")
        mata_uang_kas = st.selectbox("Pilih Mata Uang Transaksi:", ["IDR (Rupiah)", "USD (Dolar $)", "Cent (USC)"])
        kurs_kas = st.number_input("Kurs Konversi ke Rupiah (Rp per $1):", min_value=1000, value=16000, step=100) if mata_uang_kas != "IDR (Rupiah)" else 16000

        with st.form("form_kas", clear_on_submit=True):
            tgl = st.date_input("Tanggal Transaksi", datetime.today())
            kategori = st.selectbox("Sumber Pemasukan", ["Kiriman Bulanan", "Withdraw Profit Trading", "Bonus / Lainnya"]) if jenis == "Pemasukan" else st.selectbox("Kategori Pengeluaran", ["Makan & Minum / Nongkrong", "Topup Akun Trading", "Topup E-Wallet (DANA/dll)", "Transportasi & Bensin", "Tagihan / Kuota / Kos", "Belanja / Keinginan", "Lainnya"])
            raw_nominal = st.number_input(f"Nominal dalam {mata_uang_kas}:", min_value=0.01, step=1.0 if mata_uang_kas != "IDR (Rupiah)" else 1000.0, value=10.0 if mata_uang_kas != "IDR (Rupiah)" else 10000.0)
            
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
                ws_cash.append_row([str(tgl), jenis, kategori, nominal_rp, f"{ket}{info_kurs}".strip(), uploaded_mutasi.name])
                st.success(f"✅ Tersimpan sebesar Rp {nominal_rp:,.0f}!")
                st.rerun()
    else:
        st.error("🔒 Terkunci! Unggah bukti mutasi terlebih dahulu agar pencatatan tetap akurat.")

with tab2:
    st.subheader("Visualisasi Arus Kas & Kebocoran")
    if not df_cash.empty:
        rekap_bulanan = df_cash.groupby(["Bulan", "Jenis"])["Nominal"].sum().reset_index()
        fig_bar = px.bar(rekap_bulanan, x="Bulan", y="Nominal", color="Jenis", barmode="group", title="Pemasukan vs Pengeluaran per Bulan", color_discrete_map={"Pemasukan": "#00CC96", "Pengeluaran": "#EF553B"})
        fig_bar.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig_bar, use_container_width=True)

    if not df_cash_view.empty and "Pengeluaran" in df_cash_view["Jenis"].values:
        df_out = df_cash_view[df_cash_view["Jenis"] == "Pengeluaran"]
        rekap_kat = df_out.groupby("Kategori")["Nominal"].sum().reset_index().sort_values(by="Nominal", ascending=False)
        fig_pie = px.pie(rekap_kat, values="Nominal", names="Kategori", hole=0.45, title=f"Proporsi Kebocoran ({pilih_bulan})")
        fig_pie.update_traces(textposition="inside", textinfo="percent+label")
        fig_pie.update_layout(height=350, showlegend=False, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig_pie, use_container_width=True)
        st.warning(f"📌 **Pos Paling Boros:** **{rekap_kat.iloc[0]['Kategori']}** (Rp {rekap_kat.iloc[0]['Nominal']:,.0f})")
    else:
        st.info("Belum ada data pengeluaran pada periode ini.")

    if not df_cash_view.empty:
        st.subheader("Riwayat Mutasi Tercatat")
        st.dataframe(df_cash_view.drop(columns=["Bulan"], errors="ignore").iloc[::-1], use_container_width=True)
with tab3:
    st.subheader("Evaluasi Konsistensi Trading")
    with st.expander("📂 Auto-Import Laporan MT5 (HTML / CSV) ke Google Sheets"):
        akun_import = st.selectbox("Mata Uang Akun di Laporan MT5:", ["IDR (Rupiah)", "Cent (USC)", "USD ($)"], key="imp_curr")
        kurs_import = st.number_input("Kurs USD/IDR (jika pilih IDR):", min_value=1000, value=16000, step=500, key="imp_kurs")
        setup_import = st.selectbox("Label Setup Laporan Ini:", ["Trading News (NFP/CPI/FOMC)", "SND Zone", "Price Action", "Campuran / Lainnya"], key="imp_setup")
        mt5_file = st.file_uploader("Upload File Report MT5 (.html / .csv)", type=["html", "htm", "csv"])
        
        if mt5_file is not None:
            try:
                df_raw = pd.read_csv(mt5_file) if mt5_file.name.endswith(".csv") else max(pd.read_html(mt5_file), key=len)
                df_raw.columns = [str(c).strip() for c in df_raw.columns]
                col_map = {}
                for c in df_raw.columns:
                    cl = c.lower()
                    if "symbol" in cl or "simbol" in cl: col_map["symbol"] = c
                    elif "type" in cl or "tipe" in cl: col_map["type"] = c
                    elif "volume" in cl or "lot" in cl: col_map["lot"] = c
                    elif "profit" in cl: col_map["profit"] = c
                    elif "time" in cl or "waktu" in cl: col_map["time"] = c

                if all(k in col_map for k in ["symbol", "type", "lot", "profit"]):
                    df_trades = df_raw[df_raw[col_map["type"]].astype(str).str.lower().isin(["buy", "sell"])].copy()
                    if not df_trades.empty:
                        st.info(f"Ditemukan **{len(df_trades)} posisi entry** siap disimpan.")
                        if st.button("🚀 Simpan Semua ke Google Sheets"):
                            rows_to_add = []
                            for _, r in df_trades.iterrows():
                                tgl_str = str(r[col_map["time"]])[:10].replace(".", "-") if "time" in col_map else str(datetime.today().date())
                                pair_str = str(r[col_map["symbol"]])
                                tipe_str = str(r[col_map["type"]]).upper()
                                lot_val = float(str(r[col_map["lot"]]).split("/")[0].strip())
                                raw_pnl = float(str(r[col_map["profit"]]).replace(" ", "").replace(",", ""))
                                pnl_usd = round(raw_pnl / kurs_import, 2) if akun_import == "IDR (Rupiah)" else (round(raw_pnl / 100.0, 2) if akun_import == "Cent (USC)" else round(raw_pnl, 2))
                                rows_to_add.append([tgl_str, pair_str, tipe_str, lot_val, setup_import, pnl_usd])
                            ws_forex.append_rows(rows_to_add)
                            st.success(f"✅ Berhasil mengimpor {len(rows_to_add)} transaksi!")
                            st.rerun()
                    else:
                        st.warning("Tidak ditemukan baris BUY/SELL pada file ini.")
                else:
                    st.warning("Format kolom tidak standar. Gunakan input manual di bawah.")
            except Exception as e:
                st.error(f"Gagal memproses file MT5: {e}")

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

        df_forex["Entry_Ke"] = range(1, len(df_forex) + 1)
        df_forex["Kumulatif_USD"] = df_forex["PnL"].cumsum()
        fig_eq = px.area(df_forex, x="Entry_Ke", y="Kumulatif_USD", title="Kurva Pertumbuhan Profit Trading ($)", markers=True)
        fig_eq.add_hline(y=0, line_dash="dash", line_color="red")
        fig_eq.update_layout(height=300, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig_eq, use_container_width=True)

        setup_df = df_forex.groupby("Kategori_Setup")["PnL"].sum().reset_index()
        fig_setup = px.bar(setup_df, x="Kategori_Setup", y="PnL", color="PnL", title="Profit/Loss ($) per Setup", color_continuous_scale=["#EF553B", "#00CC96"])
        fig_setup.update_layout(height=300, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig_setup, use_container_width=True)

    with st.expander("➕ Catat Entry Trading Manual (Auto-Konversi IDR/Cent/USD)", expanded=True):
        akun_manual = st.selectbox("Jenis Akun yang Dipakai:", ["IDR (Rupiah)", "USD ($)", "Cent (USC)"])
        kurs_manual = st.number_input("Kurs Broker (Rp per $1):", min_value=1000, value=16000, step=500) if akun_manual == "IDR (Rupiah)" else 16000

        with st.form("form_forex", clear_on_submit=True):
            tgl_f = st.date_input("Tanggal Entry", datetime.today())
            pair = st.selectbox("Pair", ["XAUUSD", "XAUUSDm", "XAUUSDc", "EURUSD", "GBPUSD", "USDJPY", "Lainnya"])
            tipe = st.radio("Posisi", ["BUY", "SELL"], horizontal=True)
            lot = st.number_input("Total Lot (misal 10 layer x 0.01 = 0.10)", min_value=0.01, step=0.01, value=0.01)
            setup = st.selectbox("Setup", ["Trading News (NFP/CPI/FOMC)", "SND Zone", "Price Action", "Lainnya"])
            raw_input_pnl = st.number_input(f"Profit / Loss dalam {akun_manual} (minus - jika loss)", step=1.0)

            if st.form_submit_button("Simpan Jurnal Trading"):
                final_usd = round(raw_input_pnl / kurs_manual, 2) if akun_manual == "IDR (Rupiah)" else (round(raw_input_pnl / 100.0, 2) if akun_manual == "Cent (USC)" else round(raw_input_pnl, 2))
                ws_forex.append_row([str(tgl_f), pair, tipe, float(lot), setup, final_usd])
                st.success(f"✅ Tersimpan! ({raw_input_pnl:,.2f} {akun_manual} = ${final_usd:.2f} USD)")
                st.rerun()
