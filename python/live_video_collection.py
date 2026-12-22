"""
Collect currently live YouTube broadcasts related to data topics.

IMPORTANT:
  This is a SNAPSHOT at collection time — NOT continuous real-time data.
  Live status and viewer counts reflect the moment the API was called.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

import pandas as pd
from googleapiclient.errors import HttpError

from youtube_data_collection import (
    CATEGORY_KEYWORDS,
    REQUEST_DELAY_SECONDS,
    SEARCH_KEYWORDS,
    chunk_list,
    classify_channel,
    standardize_country,
)

LIVE_SEARCH_KEYWORDS = SEARCH_KEYWORDS
MAX_LIVE_RESULTS_PER_KEYWORD = 25  # Quota-aware: 100 units per search call


def search_live_videos_by_keyword(youtube, keyword: str) -> tuple[set[str], list[str]]:
    """Search for currently live videos matching a keyword."""
    video_ids: set[str] = set()
    errors: list[str] = []

    try:
        request = youtube.search().list(
            part="snippet",
            q=keyword,
            type="video",
            eventType="live",
            maxResults=MAX_LIVE_RESULTS_PER_KEYWORD,
        )
        response = request.execute()
        time.sleep(REQUEST_DELAY_SECONDS)

        for item in response.get("items", []):
            video_id = item.get("id", {}).get("videoId")
            if video_id:
                video_ids.add(video_id)

    except HttpError as error:
        errors.append(f"live search '{keyword}': {error}")

    return video_ids, errors


def fetch_channel_countries(youtube, channel_ids: list[str]) -> dict[str, str]:
    """Look up country for channel IDs not already in the channels dataset."""
    country_map: dict[str, str] = {}

    for batch in chunk_list(channel_ids, 50):
        try:
            request = youtube.channels().list(part="snippet", id=",".join(batch))
            response = request.execute()
            time.sleep(REQUEST_DELAY_SECONDS)

            for item in response.get("items", []):
                channel_id = item.get("id", "")
                raw_country = item.get("snippet", {}).get("country")
                country_map[channel_id] = standardize_country(raw_country)

        except HttpError:
            continue

    return country_map


def fetch_live_video_details(
    youtube,
    video_ids: list[str],
    channel_country_lookup: dict[str, str],
) -> tuple[list[dict], list[str]]:
    """
    Retrieve live video details including concurrent viewers when available.

    concurrentViewers is only returned by the API while a broadcast is actively live.
    """
    records: list[dict] = []
    errors: list[str] = []
    collection_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    for batch in chunk_list(video_ids, 50):
        try:
            request = youtube.videos().list(
                part="snippet,liveStreamingDetails,statistics",
                id=",".join(batch),
            )
            response = request.execute()
            time.sleep(REQUEST_DELAY_SECONDS)

            for item in response.get("items", []):
                snippet = item.get("snippet", {})
                live_details = item.get("liveStreamingDetails", {})
                video_id = item.get("id", "")

                channel_id = snippet.get("channelId", "")
                title = snippet.get("title", "")
                description = snippet.get("description", "")
                live_status = snippet.get("liveBroadcastContent", "Unknown")

                country = channel_country_lookup.get(channel_id, "Unknown")
                category = classify_channel(title, description)

                viewer_count = live_details.get("concurrentViewers")
                if viewer_count is not None:
                    try:
                        viewer_count = int(viewer_count)
                    except (TypeError, ValueError):
                        viewer_count = None

                records.append(
                    {
                        "Video_ID": video_id,
                        "Channel_ID": channel_id,
                        "Channel_Name": snippet.get("channelTitle", "Unknown"),
                        "Country": country,
                        "Category": category,
                        "Live_Title": title,
                        "Published_Date": snippet.get("publishedAt", ""),
                        "Live_Status": live_status,
                        "Viewer_Count": viewer_count,
                        "Video_URL": f"https://www.youtube.com/watch?v={video_id}",
                        "Data_Collected_Date": collection_time,
                    }
                )

        except HttpError as error:
            errors.append(f"videos.list batch: {error}")

    return records, errors


def collect_live_videos(
    youtube,
    channels_df: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, dict]:
    """
    Collect a snapshot of currently live data-related broadcasts.

    Returns:
        DataFrame of live videos and a log dictionary.
    """
    all_video_ids: set[str] = set()
    all_errors: list[str] = []
    collection_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    print(f"\nSearching live broadcasts across {len(LIVE_SEARCH_KEYWORDS)} keywords...\n")

    for keyword in LIVE_SEARCH_KEYWORDS:
        ids, errors = search_live_videos_by_keyword(youtube, keyword)
        all_video_ids.update(ids)
        all_errors.extend(errors)
        print(f"  '{keyword}' -> {len(ids)} live videos (running total: {len(all_video_ids)})")

    print(f"\nUnique live videos found: {len(all_video_ids)}")

    channel_country_lookup: dict[str, str] = {}
    if channels_df is not None and not channels_df.empty:
        channel_country_lookup = dict(
            zip(channels_df["Channel_ID"], channels_df["Country"], strict=False)
        )

    if all_video_ids:
        records, detail_errors = fetch_live_video_details(
            youtube, sorted(all_video_ids), channel_country_lookup
        )
        all_errors.extend(detail_errors)
        live_df = pd.DataFrame(records)

        if not live_df.empty:
            missing_channel_ids = live_df.loc[
                live_df["Country"] == "Unknown", "Channel_ID"
            ].dropna().unique().tolist()

            if missing_channel_ids:
                api_countries = fetch_channel_countries(youtube, missing_channel_ids)
                live_df["Country"] = live_df.apply(
                    lambda row: api_countries.get(row["Channel_ID"], row["Country"])
                    if row["Country"] == "Unknown"
                    else row["Country"],
                    axis=1,
                )

            live_df = live_df.drop_duplicates(subset=["Video_ID"], keep="first")
    else:
        live_df = pd.DataFrame()

    log = {
        "Live_Collection_Timestamp": collection_time,
        "Live_Search_Keywords": ", ".join(LIVE_SEARCH_KEYWORDS),
        "Unique_Live_Videos_Found": len(all_video_ids),
        "Live_Videos_Retrieved": len(live_df),
        "Live_API_Errors": "; ".join(all_errors) if all_errors else "None",
        "Estimated_Live_Quota_Used": len(LIVE_SEARCH_KEYWORDS) * 100
        + max(1, len(all_video_ids) // 50 + 1),
    }

    return live_df, log
