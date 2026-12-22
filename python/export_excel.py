"""
Export cleaned YouTube data to a multi-sheet Excel workbook.

Update strategy:
  - Channels, Live_Videos, Data_Quality  -> overwritten each run (latest snapshot)
  - Collection_Log, Channel_History        -> appended each run (historical tracking)
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from config import EXCEL_OUTPUT
from data_cleaning import (
    build_channel_history_row,
    build_quality_report,
    clean_channels_df,
    clean_live_videos_df,
)


def _read_existing_sheet(path: Path, sheet_name: str) -> pd.DataFrame:
    """Safely read an existing Excel sheet; return empty DataFrame if missing."""
    if not path.exists():
        return pd.DataFrame()

    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ValueError:
        return pd.DataFrame()


def _append_history(existing: pd.DataFrame, new_rows: pd.DataFrame) -> pd.DataFrame:
    """Append new history rows and remove exact duplicates."""
    if existing.empty:
        combined = new_rows.copy()
    else:
        combined = pd.concat([existing, new_rows], ignore_index=True)

    if "Snapshot_Date" in combined.columns:
        combined["Snapshot_Date"] = pd.to_datetime(
            combined["Snapshot_Date"], errors="coerce", utc=True
        ).dt.tz_localize(None)

    dedupe_cols = [c for c in ("Snapshot_Date", "Channel_ID") if c in combined.columns]
    if dedupe_cols:
        combined = combined.drop_duplicates(subset=dedupe_cols, keep="last")

    return combined


def _append_log(existing: pd.DataFrame, new_log: dict) -> pd.DataFrame:
    """Append a new collection log entry."""
    new_row = pd.DataFrame([new_log])
    if existing.empty:
        return new_row
    return pd.concat([existing, new_row], ignore_index=True)


def export_to_excel(
    channels_df: pd.DataFrame,
    live_df: pd.DataFrame,
    collection_log: dict,
    output_path: Path | None = None,
) -> Path:
    """
    Write the full Excel workbook with all required sheets.

    Returns:
        Path to the saved Excel file.
    """
    output_path = output_path or EXCEL_OUTPUT
    output_path.parent.mkdir(parents=True, exist_ok=True)

    channels_clean = clean_channels_df(channels_df)
    live_clean = clean_live_videos_df(live_df)
    quality_df = build_quality_report(channels_clean, live_clean)
    history_new = build_channel_history_row(channels_clean)

    existing_history = _read_existing_sheet(output_path, "Channel_History")
    existing_log = _read_existing_sheet(output_path, "Collection_Log")

    history_final = _append_history(existing_history, history_new)
    log_final = _append_log(existing_log, collection_log)

    channels_export = channels_clean.copy()
    live_export = live_clean.copy()

    for df in (channels_export, live_export, history_final):
        for col in df.select_dtypes(include=["datetimetz"]).columns:
            df[col] = df[col].dt.tz_localize(None)

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        channels_export.to_excel(writer, sheet_name="Channels", index=False)
        live_export.to_excel(writer, sheet_name="Live_Videos", index=False)
        quality_df.to_excel(writer, sheet_name="Data_Quality", index=False)
        log_final.to_excel(writer, sheet_name="Collection_Log", index=False)
        history_final.to_excel(writer, sheet_name="Channel_History", index=False)

    return output_path
