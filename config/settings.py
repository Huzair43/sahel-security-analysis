from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv_if_available() -> None:
    dotenv_path = REPO_ROOT / ".env"

    try:
        from dotenv import load_dotenv  # type: ignore
    except ImportError:
        if dotenv_path.exists():
            raise RuntimeError(
                "Found a .env file but 'python-dotenv' is not installed. "
                "Install dependencies with: pip install -r requirements.txt"
            )
        return

    if dotenv_path.exists():
        load_dotenv(dotenv_path=dotenv_path)


_load_dotenv_if_available()


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        raise RuntimeError(
            f"Missing required environment variable: {name}. "
            "Create a .env file (see .env.example) or export it in your shell."
        )
    return value


@dataclass(frozen=True)
class Settings:
    acled_username: str
    acled_password: str
    acled_token_url: str
    acled_base_url: str
    countries: list[str]
    start_date: str
    end_date: str
    data_raw_path: str
    data_processed_path: str
    request_timeout_s: int


def get_settings() -> Settings:
    start_date = os.getenv("START_DATE") or "2020-01-01"
    end_date = os.getenv("END_DATE") or date.today().isoformat()
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError as exc:
        raise ValueError("START_DATE and END_DATE must use YYYY-MM-DD format.") from exc
    if start > end:
        raise ValueError("START_DATE must not be after END_DATE.")

    try:
        request_timeout_s = int(os.getenv("REQUEST_TIMEOUT_S") or "30")
    except ValueError as exc:
        raise ValueError("REQUEST_TIMEOUT_S must be a positive integer.") from exc
    if request_timeout_s <= 0:
        raise ValueError("REQUEST_TIMEOUT_S must be a positive integer.")

    countries = [
        country.strip()
        for country in (os.getenv("COUNTRIES") or "Burkina Faso,Mali,Niger").split(",")
        if country.strip()
    ]
    if not countries:
        raise ValueError("COUNTRIES must contain at least one country.")

    def data_path(name: str, default: str) -> str:
        path = Path(os.getenv(name) or default).expanduser()
        return str(path if path.is_absolute() else REPO_ROOT / path)

    return Settings(
        acled_username=_require_env("ACLED_USERNAME"),
        acled_password=_require_env("ACLED_PASSWORD"),
        acled_token_url=os.getenv("ACLED_TOKEN_URL") or "https://acleddata.com/oauth/token",
        acled_base_url=os.getenv("ACLED_BASE_URL")
        or "https://acleddata.com/api/acled/read?_format=json",
        countries=list(dict.fromkeys(countries)),
        start_date=start_date,
        end_date=end_date,
        data_raw_path=data_path("DATA_RAW_PATH", "data/raw"),
        data_processed_path=data_path("DATA_PROCESSED_PATH", "data/processed"),
        request_timeout_s=request_timeout_s,
    )
