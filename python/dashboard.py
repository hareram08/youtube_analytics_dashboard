"""
YouTube Data Analytics — browser dashboard (Streamlit).

Run from project root:
    .\\venv\\Scripts\\streamlit.exe run python/dashboard.py

Or:
    cd python
    ..\\venv\\Scripts\\streamlit.exe run dashboard.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from config import EXCEL_OUTPUT

st.set_page_config(
    page_title="YouTube Data Analytics",
    page_icon="YT",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(show_spinner=False)
def load_workbook(path: str) -> dict[str, pd.DataFrame]:
    xlsx = Path(path)
    if not xlsx.exists():
        return {}
    sheets = pd.read_excel(xlsx, sheet_name=None)
    return sheets


def fmt(n: float | int) -> str:
    n = float(n)
    if abs(n) >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f}B"
    if abs(n) >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if abs(n) >= 1_000:
        return f"{n / 1_000:.1f}K"
    return f"{n:,.0f}"


def url_link_column(label: str, open_label: str) -> st.column_config.LinkColumn:
    """Clickable URL column for Streamlit dataframes."""
    return st.column_config.LinkColumn(
        label,
        help=f"Click to {open_label.lower()} on YouTube",
        display_text=open_label,
        max_chars=100,
    )


def prepare_channels(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["Primary_Category"] = out["Category"].astype(str).str.split(", ").str[0]
    for col in ("Subscribers", "Total_Views", "Video_Count"):
        out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0)
    return out


def prepare_live(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["Viewer_Count"] = pd.to_numeric(out["Viewer_Count"], errors="coerce")
    out["Primary_Category"] = out["Category"].astype(str).str.split(", ").str[0]
    return out


def main() -> None:
    st.title("YouTube Data Analytics")
    st.caption(
        "Browser dashboard over the Excel snapshot from `run_pipeline.py`. "
        "Live viewer counts are point-in-time, not a streaming feed."
    )

    sheets = load_workbook(str(EXCEL_OUTPUT))
    if not sheets:
        st.error(
            f"Excel file not found at `{EXCEL_OUTPUT}`. "
            "Run `python run_pipeline.py` first to collect data."
        )
        st.stop()

    channels = prepare_channels(sheets.get("Channels", pd.DataFrame()))
    live = prepare_live(sheets.get("Live_Videos", pd.DataFrame()))
    quality = sheets.get("Data_Quality", pd.DataFrame())
    collection_log = sheets.get("Collection_Log", pd.DataFrame())

    collected = (
        str(channels["Data_Collected_Date"].max())[:19]
        if not channels.empty and "Data_Collected_Date" in channels.columns
        else "unknown"
    )

    with st.sidebar:
        st.header("Filters")
        st.write(f"**Source:** `{EXCEL_OUTPUT.name}`")
        st.write(f"**Collected:** {collected}")

        countries = sorted(channels["Country"].dropna().unique().tolist()) if not channels.empty else []
        categories = (
            sorted(channels["Primary_Category"].dropna().unique().tolist()) if not channels.empty else []
        )

        selected_countries = st.multiselect("Country", countries, default=[])
        selected_categories = st.multiselect("Category", categories, default=[])
        min_subs = st.number_input("Min subscribers", min_value=0, value=0, step=1000)

        st.divider()
        st.markdown(
            "**Folders note**\n\n"
            "`powerbi/` and `screenshots/` are empty — "
            "this Streamlit app is the browser UI for the same Excel data."
        )

    filtered = channels.copy()
    if selected_countries:
        filtered = filtered[filtered["Country"].isin(selected_countries)]
    if selected_categories:
        filtered = filtered[filtered["Primary_Category"].isin(selected_categories)]
    if min_subs:
        filtered = filtered[filtered["Subscribers"] >= min_subs]

    # --- KPIs ---
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Channels", f"{len(filtered):,}")
    c2.metric("Subscribers", fmt(filtered["Subscribers"].sum()) if not filtered.empty else "0")
    c3.metric("Views", fmt(filtered["Total_Views"].sum()) if not filtered.empty else "0")
    c4.metric("Videos", fmt(filtered["Video_Count"].sum()) if not filtered.empty else "0")
    c5.metric("Live streams", f"{len(live):,}")

    tab_overview, tab_channels, tab_live, tab_quality = st.tabs(
        ["Overview", "Channels", "Live snapshot", "Data quality"]
    )

    with tab_overview:
        left, right = st.columns(2)

        by_cat = (
            filtered.groupby("Primary_Category", as_index=False)
            .agg(Channels=("Channel_ID", "count"), Subscribers=("Subscribers", "sum"), Views=("Total_Views", "sum"))
            .sort_values("Channels", ascending=False)
        )
        by_country = (
            filtered.groupby("Country", as_index=False)
            .agg(Channels=("Channel_ID", "count"), Subscribers=("Subscribers", "sum"))
            .sort_values("Channels", ascending=False)
            .head(12)
        )

        with left:
            st.subheader("Channels by category")
            if not by_cat.empty:
                fig = px.bar(
                    by_cat,
                    x="Channels",
                    y="Primary_Category",
                    orientation="h",
                    text="Channels",
                    color="Subscribers",
                    color_continuous_scale="Blues",
                )
                fig.update_layout(yaxis={"categoryorder": "total ascending"}, height=360, margin=dict(l=10, r=10, t=30, b=10))
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("No channels match the current filters.")

        with right:
            st.subheader("Channels by country (top 12)")
            if not by_country.empty:
                fig = px.bar(by_country, x="Country", y="Channels", text="Channels")
                fig.update_layout(height=360, margin=dict(l=10, r=10, t=30, b=10))
                st.plotly_chart(fig, use_container_width=True)

        st.subheader("Subscriber size distribution")
        if not filtered.empty:
            bins = [0, 1_000, 10_000, 100_000, 1_000_000, 10_000_000, 10**12]
            labels = ["<1K", "1K–10K", "10K–100K", "100K–1M", "1M–10M", "10M+"]
            bucket = pd.cut(filtered["Subscribers"], bins=bins, labels=labels, right=False)
            bucket_counts = bucket.value_counts().reindex(labels).fillna(0).reset_index()
            bucket_counts.columns = ["Bucket", "Channels"]
            fig = px.bar(bucket_counts, x="Bucket", y="Channels", text="Channels")
            fig.update_layout(height=320, margin=dict(l=10, r=10, t=30, b=10))
            st.plotly_chart(fig, use_container_width=True)

    with tab_channels:
        st.subheader("Top channels by subscribers")
        top = filtered.nlargest(15, "Subscribers")[
            ["Channel_Name", "Country", "Primary_Category", "Subscribers", "Total_Views", "Video_Count", "Channel_URL"]
        ]
        if not top.empty:
            fig = px.bar(
                top.sort_values("Subscribers"),
                x="Subscribers",
                y="Channel_Name",
                orientation="h",
                color="Primary_Category",
                hover_data=["Country", "Total_Views", "Video_Count"],
            )
            fig.update_layout(height=520, margin=dict(l=10, r=10, t=30, b=10), yaxis_title="")
            st.plotly_chart(fig, use_container_width=True)

            display = top.copy()
            display["Channel_URL"] = display["Channel_URL"].fillna("").astype(str)
            display["Subscribers"] = display["Subscribers"].map(lambda x: f"{int(x):,}")
            display["Total_Views"] = display["Total_Views"].map(lambda x: f"{int(x):,}")
            st.dataframe(
                display,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Channel_URL": url_link_column("Channel_URL", "Open channel"),
                },
            )
        else:
            st.info("No channels match the current filters.")

        st.subheader("All filtered channels")
        all_channels = filtered[
            [
                "Channel_Name",
                "Country",
                "Primary_Category",
                "Subscribers",
                "Total_Views",
                "Video_Count",
                "Channel_URL",
            ]
        ].sort_values("Subscribers", ascending=False).copy()
        all_channels["Channel_URL"] = all_channels["Channel_URL"].fillna("").astype(str)
        st.dataframe(
            all_channels,
            use_container_width=True,
            hide_index=True,
            height=360,
            column_config={
                "Channel_URL": url_link_column("Channel_URL", "Open channel"),
                "Subscribers": st.column_config.NumberColumn("Subscribers", format="%d"),
                "Total_Views": st.column_config.NumberColumn("Total_Views", format="%d"),
            },
        )

    with tab_live:
        st.subheader("Live broadcast snapshot")
        if live.empty:
            st.warning("No live videos in this snapshot. Re-run the pipeline when streams are active.")
        else:
            k1, k2, k3 = st.columns(3)
            k1.metric("Live videos", f"{len(live):,}")
            k2.metric("With viewer count", f"{live['Viewer_Count'].notna().sum():,}")
            k3.metric(
                "Sum of viewers",
                fmt(live["Viewer_Count"].fillna(0).sum()),
            )

            left, right = st.columns(2)
            top_live = live.nlargest(12, "Viewer_Count")
            with left:
                fig = px.bar(
                    top_live.sort_values("Viewer_Count"),
                    x="Viewer_Count",
                    y="Live_Title",
                    orientation="h",
                    hover_data=["Channel_Name", "Country"],
                )
                fig.update_layout(height=420, margin=dict(l=10, r=10, t=30, b=10), yaxis_title="")
                st.plotly_chart(fig, use_container_width=True)

            with right:
                by_live_country = (
                    live.groupby("Country", as_index=False)
                    .agg(Streams=("Video_ID", "count"), Viewers=("Viewer_Count", "sum"))
                    .sort_values("Viewers", ascending=False)
                    .head(10)
                )
                fig = px.bar(by_live_country, x="Country", y="Viewers", text="Streams")
                fig.update_layout(height=420, margin=dict(l=10, r=10, t=30, b=10))
                st.plotly_chart(fig, use_container_width=True)

            live_table = live[
                [
                    "Live_Title",
                    "Channel_Name",
                    "Country",
                    "Primary_Category",
                    "Viewer_Count",
                    "Live_Status",
                    "Video_URL",
                ]
            ].sort_values("Viewer_Count", ascending=False, na_position="last").copy()
            live_table["Video_URL"] = live_table["Video_URL"].fillna("").astype(str)
            st.dataframe(
                live_table,
                use_container_width=True,
                hide_index=True,
                height=360,
                column_config={
                    "Video_URL": url_link_column("Video_URL", "Open video"),
                    "Viewer_Count": st.column_config.NumberColumn("Viewer_Count", format="%d"),
                },
            )

    with tab_quality:
        st.subheader("Data quality metrics")
        if quality.empty:
            st.info("No Data_Quality sheet found.")
        else:
            q = quality.copy()
            if {"Metric", "Value"}.issubset(q.columns):
                cols = st.columns(min(4, len(q)))
                for i, row in enumerate(q.itertuples(index=False)):
                    cols[i % len(cols)].metric(str(row.Metric).replace("_", " "), f"{int(row.Value):,}")
                st.dataframe(q, use_container_width=True, hide_index=True)
            else:
                st.dataframe(q, use_container_width=True, hide_index=True)

        st.subheader("Collection log")
        if collection_log.empty:
            st.info("No Collection_Log sheet found.")
        else:
            st.dataframe(collection_log, use_container_width=True, hide_index=True)

        st.caption(
            "Power BI path (optional): open `data/youtube_data_analytics.xlsx` in Power BI Desktop, "
            "build visuals, save `.pbix` into `powerbi/`, then publish to Power BI Service for a web URL."
        )


if __name__ == "__main__":
    main()
