"""
Step 2 — YouTube channel data collection.

Searches data-related keywords, retrieves channel details from YouTube Data API v3,
classifies channels by category, and saves a CSV snapshot for validation.

Usage:
    cd python
    python youtube_data_collection.py
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import DATA_DIR, get_api_key

# ---------------------------------------------------------------------------
# Search configuration (quota-aware defaults)
# ---------------------------------------------------------------------------
SEARCH_KEYWORDS = [
    "data science",
    "data analytics",
    "data engineering",
    "machine learning",
    "business intelligence",
    "data analyst",
    "power bi",
    "tableau analytics",
    "sql data analysis",
    "python data analysis",
    "apache spark",
    "data warehouse",
]

MAX_RESULTS_PER_PAGE = 50
MAX_PAGES_PER_KEYWORD = 1  # 1 page = 50 channels max per keyword (~100 quota units each)
REQUEST_DELAY_SECONDS = 0.2  # Small pause between API calls

# ---------------------------------------------------------------------------
# Category classification keywords
# A channel is scored by matching words in title + description.
# ---------------------------------------------------------------------------
CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "Data Science": [
        "data science",
        "data scientist",
        "statistics",
        "statistical analysis",
        "data science tutorial",
    ],
    "Data Analytics": [
        "data analytics",
        "data analyst",
        "data analysis",
        "analytics",
        "excel analytics",
        "sql",
        "sql tutorial",
    ],
    "Data Engineering": [
        "data engineering",
        "data engineer",
        "etl",
        "data pipeline",
        "data warehouse",
        "apache spark",
        "airflow",
        "databricks",
        "snowflake",
        "dbt",
    ],
    "Machine Learning": [
        "machine learning",
        "deep learning",
        "neural network",
        "artificial intelligence",
        " ai ",
        " ml ",
        "nlp",
        "computer vision",
    ],
    "Business Intelligence": [
        "business intelligence",
        "power bi",
        "tableau",
        "looker",
        "dashboard",
        "bi tutorial",
        "business analytics",
    ],
}

# ISO country codes from YouTube -> readable names for analysis
COUNTRY_NAME_MAP: dict[str, str] = {
    "IN": "India",
    "US": "USA",
    "GB": "UK",
    "CA": "Canada",
    "AU": "Australia",
}


def build_youtube_client(api_key: str):
    """Create an authenticated YouTube API client."""
    return build("youtube", "v3", developerKey=api_key)


def search_channels_by_keyword(
    youtube,
    keyword: str,
    max_pages: int = MAX_PAGES_PER_KEYWORD,
) -> tuple[set[str], list[str]]:
    """
    Search for channels matching a keyword.

    Returns:
        channel_ids: set of unique channel IDs
        errors: list of error messages (if any)
    """
    channel_ids: set[str] = set()
    errors: list[str] = []
    page_token = None

    for _ in range(max_pages):
        try:
            request = youtube.search().list(
                part="snippet",
                q=keyword,
                type="channel",
                maxResults=MAX_RESULTS_PER_PAGE,
                pageToken=page_token,
            )
            response = request.execute()
            time.sleep(REQUEST_DELAY_SECONDS)

            for item in response.get("items", []):
                channel_id = item.get("snippet", {}).get("channelId")
                if channel_id:
                    channel_ids.add(channel_id)

            page_token = response.get("nextPageToken")
            if not page_token:
                break

        except HttpError as error:
            errors.append(f"search '{keyword}': {error}")
            break

    return channel_ids, errors


def chunk_list(items: list[str], size: int) -> list[list[str]]:
    """Split a list into fixed-size chunks (YouTube allows 50 IDs per channels.list call)."""
    return [items[i : i + size] for i in range(0, len(items), size)]


def fetch_channel_details(youtube, channel_ids: list[str]) -> tuple[list[dict], list[str]]:
    """
    Retrieve detailed channel information in batches of 50.

    Uses channels.list — cost: 1 quota unit per call.
    """
    records: list[dict] = []
    errors: list[str] = []

    for batch in chunk_list(channel_ids, 50):
        try:
            request = youtube.channels().list(
                part="snippet,statistics",
                id=",".join(batch),
            )
            response = request.execute()
            time.sleep(REQUEST_DELAY_SECONDS)

            for item in response.get("items", []):
                snippet = item.get("snippet", {})
                stats = item.get("statistics", {})
                channel_id = item.get("id", "")

                raw_country = snippet.get("country")
                country = standardize_country(raw_country)

                title = snippet.get("title", "")
                description = snippet.get("description", "")
                categories = classify_channel(title, description)

                records.append(
                    {
                        "Channel_ID": channel_id,
                        "Channel_Name": title,
                        "Channel_Description": description,
                        "Country": country,
                        "Category": categories,
                        "Subscribers": safe_int(stats.get("subscriberCount")),
                        "Total_Views": safe_int(stats.get("viewCount")),
                        "Video_Count": safe_int(stats.get("videoCount")),
                        "Created_Date": snippet.get("publishedAt", ""),
                        "Channel_URL": f"https://www.youtube.com/channel/{channel_id}",
                    }
                )

        except HttpError as error:
            errors.append(f"channels.list batch: {error}")

    return records, errors


def safe_int(value) -> int | None:
    """Convert API string counts to integers; return None if missing."""
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def standardize_country(raw_country: str | None) -> str:
    """
    Use YouTube-provided country when available.
    Do NOT guess country from channel name or description.
    """
    if not raw_country or str(raw_country).strip() == "":
        return "Unknown"

    code = str(raw_country).strip().upper()
    return COUNTRY_NAME_MAP.get(code, code)


def classify_channel(title: str, description: str) -> str:
    """
    Classify a channel into one or more categories based on keyword matching.

    Method:
      1. Combine channel title + description (lowercase).
      2. Score each category by counting keyword matches.
      3. Assign all categories with score > 0 (comma-separated).
      4. If no keyword matches, assign 'Other Data'.
    """
    text = f" {title.lower()} {description.lower()} "
    matched_categories: list[str] = []

    for category, keywords in CATEGORY_KEYWORDS.items():
        score = 0
        for keyword in keywords:
            pattern = rf"\b{re.escape(keyword.strip())}\b"
            if re.search(pattern, text):
                score += 1
            elif keyword.strip() in text:
                score += 1

        if score > 0:
            matched_categories.append(category)

    if not matched_categories:
        return "Other Data"

    return ", ".join(matched_categories)


def collect_all_channels(youtube) -> tuple[pd.DataFrame, dict]:
    """
    Run the full channel collection pipeline.

    Returns:
        DataFrame of channels and a collection log dictionary.
    """
    all_channel_ids: set[str] = set()
    all_errors: list[str] = []
    collection_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    print(f"\nSearching {len(SEARCH_KEYWORDS)} keywords...\n")

    for keyword in SEARCH_KEYWORDS:
        ids, errors = search_channels_by_keyword(youtube, keyword)
        all_channel_ids.update(ids)
        all_errors.extend(errors)
        print(f"  '{keyword}' -> {len(ids)} channels (running total: {len(all_channel_ids)})")

    print(f"\nUnique channels found: {len(all_channel_ids)}")
    print("Fetching channel details (this may take a minute)...\n")

    records, detail_errors = fetch_channel_details(youtube, sorted(all_channel_ids))
    all_errors.extend(detail_errors)

    df = pd.DataFrame(records)
    if not df.empty:
        df["Data_Collected_Date"] = collection_time
        df = df.drop_duplicates(subset=["Channel_ID"], keep="first")

    log = {
        "Collection_Timestamp": collection_time,
        "Search_Keywords": ", ".join(SEARCH_KEYWORDS),
        "Keywords_Searched": len(SEARCH_KEYWORDS),
        "Unique_Channels_Found": len(all_channel_ids),
        "Channels_Retrieved": len(df),
        "API_Errors": "; ".join(all_errors) if all_errors else "None",
        "Estimated_Quota_Used": len(SEARCH_KEYWORDS) * 100 + max(1, len(all_channel_ids) // 50 + 1),
    }

    return df, log


def print_summary(df: pd.DataFrame, log: dict) -> None:
    """Print a human-readable collection summary."""
    print("=" * 60)
    print("COLLECTION SUMMARY")
    print("=" * 60)
    print(f"Timestamp:          {log['Collection_Timestamp']}")
    print(f"Unique channels:    {log['Channels_Retrieved']}")
    print(f"Estimated quota:    ~{log['Estimated_Quota_Used']} units (of 10,000/day)")
    print(f"API errors:         {log['API_Errors']}")

    if df.empty:
        print("\nNo channels retrieved.")
        return

    print("\n--- Country breakdown ---")
    print(df["Country"].value_counts().head(10).to_string())

    print("\n--- Category breakdown (primary split) ---")
    primary = df["Category"].str.split(", ").str[0]
    print(primary.value_counts().to_string())

    print("\n--- Top 5 channels by subscribers ---")
    top = df.sort_values("Subscribers", ascending=False, na_position="last").head(5)
    for _, row in top.iterrows():
        subs = row["Subscribers"]
        subs_str = f"{subs:,}" if pd.notna(subs) else "Hidden/Unknown"
        print(f"  {row['Channel_Name'][:45]:<45} | {subs_str:>12} subs | {row['Country']}")

    print("\n--- Data quality quick check ---")
    print(f"  Missing country:  {(df['Country'] == 'Unknown').sum()} / {len(df)}")
    print(f"  Duplicate IDs:    {df['Channel_ID'].duplicated().sum()}")
    print(f"  Null subscribers: {df['Subscribers'].isnull().sum()}")


def save_channels_csv(df: pd.DataFrame) -> Path:
    """Save channel snapshot to data/channels_snapshot.csv."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    output_path = DATA_DIR / "channels_snapshot.csv"
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    return output_path


def main() -> None:
    print("=" * 60)
    print("YouTube Data Analytics — Channel Collection (Step 2)")
    print("=" * 60)

    api_key = get_api_key()
    youtube = build_youtube_client(api_key)

    df, log = collect_all_channels(youtube)
    print_summary(df, log)

    if not df.empty:
        output_path = save_channels_csv(df)
        print(f"\nSaved: {output_path}")
    else:
        print("\nNo data saved — check API errors above.")

    print("\n" + "=" * 60)
    print("Step 2 complete. Review the summary and CSV, then reply 'DONE'.")
    print("=" * 60)


if __name__ == "__main__":
    main()
