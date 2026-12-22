"""
Shared configuration for the YouTube Data Analytics project.
Loads .env from project root (preferred) or python/ folder.
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
PYTHON_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
EXCEL_OUTPUT = DATA_DIR / "youtube_data_analytics.xlsx"


def load_env() -> None:
    """Load environment variables from the first .env file found."""
    for env_path in (PROJECT_ROOT / ".env", PYTHON_DIR / ".env"):
        if env_path.exists():
            load_dotenv(env_path)
            return
    load_dotenv()


def get_api_key() -> str:
    """Return the YouTube API key or exit with a helpful message."""
    load_env()
    api_key = os.getenv("YOUTUBE_API_KEY")

    if not api_key or api_key.strip() == "your_api_key_here":
        print("ERROR: API key not found or still set to placeholder.")
        print(f"Create .env at: {PROJECT_ROOT / '.env'}")
        print("With: YOUTUBE_API_KEY=your_actual_key")
        sys.exit(1)

    return api_key.strip()
