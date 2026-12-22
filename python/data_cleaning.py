"""
Data cleaning and quality reporting for YouTube Data Analytics project.

Usage:
    Imported by run_pipeline.py — not run directly.
"""

from __future__ import annotations

import pandas as pd


CHANNEL_COLUMNS = [
    "Channel_ID",
    "Channel_Name",
    "Country",
    "Category",
    "Subscribers",
    "Total_Views",
    "Video_Count",
    "Created_Date",
    "Channel_URL",
    "Data_Collected_Date",
]

LIVE_VIDEO_COLUMNS = [
    "Video_ID",
    "Channel_ID",
    "Channel_Name",
    "Country",
    "Category",
    "Live_Title",
    "Published_Date",
    "Live_Status",
    "Viewer_Count",
    "Video_URL",
    "Data_Collected_Date",
]


def clean_channels_df(df: pd.DataFrame) -> pd.DataFrame:
    """Clean and validate the channels dataset."""
    if df.empty:
        return pd.DataFrame(columns=CHANNEL_COLUMNS)

    cleaned = df.copy()

    cleaned = cleaned.drop_duplicates(subset=["Channel_ID"], keep="first")
    cleaned = cleaned[cleaned["Channel_ID"].notna() & (cleaned["Channel_ID"].astype(str).str.strip() != "")]

    cleaned["Channel_Name"] = cleaned["Channel_Name"].fillna("Unknown").astype(str).str.strip()
    cleaned["Country"] = cleaned["Country"].fillna("Unknown").astype(str).str.strip()
    cleaned["Category"] = cleaned["Category"].fillna("Other Data").astype(str).str.strip()
    cleaned["Channel_URL"] = cleaned["Channel_URL"].fillna("").astype(str).str.strip()

    for col in ("Subscribers", "Total_Views", "Video_Count"):
        cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")

    cleaned["Created_Date"] = pd.to_datetime(cleaned["Created_Date"], errors="coerce", utc=True)
    cleaned["Data_Collected_Date"] = pd.to_datetime(
        cleaned["Data_Collected_Date"], errors="coerce", utc=True
    )

    existing = [c for c in CHANNEL_COLUMNS if c in cleaned.columns]
    return cleaned[existing]


def clean_live_videos_df(df: pd.DataFrame) -> pd.DataFrame:
    """Clean and validate the live videos dataset."""
    if df.empty:
        return pd.DataFrame(columns=LIVE_VIDEO_COLUMNS)

    cleaned = df.copy()

    cleaned = cleaned.drop_duplicates(subset=["Video_ID"], keep="first")
    cleaned = cleaned[cleaned["Video_ID"].notna() & (cleaned["Video_ID"].astype(str).str.strip() != "")]

    cleaned["Channel_Name"] = cleaned["Channel_Name"].fillna("Unknown").astype(str).str.strip()
    cleaned["Country"] = cleaned["Country"].fillna("Unknown").astype(str).str.strip()
    cleaned["Category"] = cleaned["Category"].fillna("Other Data").astype(str).str.strip()
    cleaned["Live_Title"] = cleaned["Live_Title"].fillna("Unknown").astype(str).str.strip()
    cleaned["Live_Status"] = cleaned["Live_Status"].fillna("Unknown").astype(str).str.strip()
    cleaned["Video_URL"] = cleaned["Video_URL"].fillna("").astype(str).str.strip()

    cleaned["Viewer_Count"] = pd.to_numeric(cleaned["Viewer_Count"], errors="coerce")

    cleaned["Published_Date"] = pd.to_datetime(cleaned["Published_Date"], errors="coerce", utc=True)
    cleaned["Data_Collected_Date"] = pd.to_datetime(
        cleaned["Data_Collected_Date"], errors="coerce", utc=True
    )

    existing = [c for c in LIVE_VIDEO_COLUMNS if c in cleaned.columns]
    return cleaned[existing]


def build_quality_report(
    channels_df: pd.DataFrame,
    live_df: pd.DataFrame,
) -> pd.DataFrame:
    """Build a Data_Quality sheet with key validation metrics."""
    primary_categories = (
        channels_df["Category"].str.split(", ").str[0]
        if not channels_df.empty and "Category" in channels_df.columns
        else pd.Series(dtype=str)
    )

    metrics = {
        "Total_Channel_Records": len(channels_df),
        "Duplicate_Channel_IDs": int(channels_df["Channel_ID"].duplicated().sum())
        if not channels_df.empty
        else 0,
        "Missing_Countries": int((channels_df["Country"] == "Unknown").sum())
        if not channels_df.empty
        else 0,
        "Null_Subscribers": int(channels_df["Subscribers"].isnull().sum())
        if not channels_df.empty
        else 0,
        "Null_Total_Views": int(channels_df["Total_Views"].isnull().sum())
        if not channels_df.empty
        else 0,
        "Number_Of_Countries": int(channels_df["Country"].nunique()) if not channels_df.empty else 0,
        "Number_Of_Categories": int(primary_categories.nunique()) if not primary_categories.empty else 0,
        "Total_Live_Video_Records": len(live_df),
        "Duplicate_Video_IDs": int(live_df["Video_ID"].duplicated().sum()) if not live_df.empty else 0,
        "Live_Videos_With_Unknown_Country": int((live_df["Country"] == "Unknown").sum())
        if not live_df.empty
        else 0,
        "Live_Videos_With_Null_Viewers": int(live_df["Viewer_Count"].isnull().sum())
        if not live_df.empty
        else 0,
    }

    return pd.DataFrame({"Metric": list(metrics.keys()), "Value": list(metrics.values())})


def build_channel_history_row(channels_df: pd.DataFrame) -> pd.DataFrame:
    """
    Build a history snapshot for trend analysis in Power BI.

    Each pipeline run appends one row per channel with current subscriber/view counts.
    """
    if channels_df.empty:
        return pd.DataFrame(columns=["Snapshot_Date", "Channel_ID", "Channel_Name", "Subscribers", "Total_Views"])

    history = channels_df[["Channel_ID", "Channel_Name", "Subscribers", "Total_Views", "Data_Collected_Date"]].copy()
    history = history.rename(columns={"Data_Collected_Date": "Snapshot_Date"})
    return history
