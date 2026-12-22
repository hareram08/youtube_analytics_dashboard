"""
Step 3 — Full data pipeline: channels + live videos + cleaning + Excel export.

Usage:
    cd python
    python run_pipeline.py

This script:
  1. Collects channel data (snapshot)
  2. Collects currently live broadcasts (snapshot — NOT real-time)
  3. Cleans and validates data
  4. Exports youtube_data_analytics.xlsx with 5 sheets
"""

from __future__ import annotations

from config import EXCEL_OUTPUT, get_api_key
from data_cleaning import clean_channels_df, clean_live_videos_df
from export_excel import export_to_excel
from live_video_collection import collect_live_videos
from youtube_data_collection import build_youtube_client, collect_all_channels


def main() -> None:
    print("=" * 60)
    print("YouTube Data Analytics — Full Pipeline (Step 3)")
    print("=" * 60)
    print()
    print("NOTE: All data is a SNAPSHOT at collection time.")
    print("      Live viewer counts are NOT real-time streaming data.")
    print()

    api_key = get_api_key()
    youtube = build_youtube_client(api_key)

    # --- Step A: Channels ---
    print("--- PART A: Channel Collection ---")
    channels_raw, channel_log = collect_all_channels(youtube)

    # --- Step B: Live videos (uses channel countries where available) ---
    print("\n--- PART B: Live Broadcast Collection (Snapshot) ---")
    live_raw, live_log = collect_live_videos(youtube, channels_raw)

    # --- Step C: Clean ---
    print("\n--- PART C: Data Cleaning ---")
    channels_clean = clean_channels_df(channels_raw)
    live_clean = clean_live_videos_df(live_raw)

    print(f"  Channels after cleaning:   {len(channels_clean)}")
    print(f"  Live videos after cleaning: {len(live_clean)}")
    print(f"  Missing countries:       {(channels_clean['Country'] == 'Unknown').sum()}")
    print(f"  Duplicate channel IDs:   {channels_clean['Channel_ID'].duplicated().sum()}")

    # --- Step D: Excel export ---
    print("\n--- PART D: Excel Export ---")
    full_log = {
        **channel_log,
        **live_log,
        "Channels_After_Cleaning": len(channels_clean),
        "Live_Videos_After_Cleaning": len(live_clean),
        "Total_Estimated_Quota_Used": channel_log.get("Estimated_Quota_Used", 0)
        + live_log.get("Estimated_Live_Quota_Used", 0),
    }

    excel_path = export_to_excel(channels_clean, live_clean, full_log)

    print(f"\nSaved Excel workbook: {excel_path}")
    print("\nSheets created/updated:")
    print("  1. Channels         (latest snapshot — overwritten)")
    print("  2. Live_Videos      (latest snapshot — overwritten)")
    print("  3. Data_Quality     (metrics — overwritten)")
    print("  4. Collection_Log   (run history — appended)")
    print("  5. Channel_History  (growth tracking — appended)")

    if not live_clean.empty:
        print("\n--- Live snapshot summary ---")
        print(f"  Currently live videos: {len(live_clean)}")
        print(f"  With viewer count:     {live_clean['Viewer_Count'].notna().sum()}")
        top_live = live_clean.sort_values("Viewer_Count", ascending=False, na_position="last").head(3)
        for _, row in top_live.iterrows():
            viewers = row["Viewer_Count"]
            viewers_str = f"{int(viewers):,}" if viewers == viewers else "Unknown"
            print(f"  - {row['Live_Title'][:50]} | {viewers_str} viewers")
    else:
        print("\n--- Live snapshot summary ---")
        print("  No live data-related broadcasts found at collection time.")
        print("  This is normal — live content depends on when you run the script.")

    print("\n" + "=" * 60)
    print("Step 3 complete. Open the Excel file, then reply 'DONE'.")
    print("=" * 60)


if __name__ == "__main__":
    main()
