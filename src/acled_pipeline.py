from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory

import pandas as pd
import requests

from config.settings import get_settings


def _publish_csvs(directory: Path, frames: dict[str, pd.DataFrame]) -> None:
    """Stage complete CSVs on the destination filesystem and undo failed replacements."""
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory, prefix=".acled-") as temp:
        staging = Path(temp)
        for name, frame in frames.items():
            frame.to_csv(staging / name, index=False)
            if (directory / name).exists():
                copy2(directory / name, staging / f"{name}.bak")

        with ExitStack() as rollback:
            for name in frames:
                target = directory / name
                backup = staging / f"{name}.bak"
                (staging / name).replace(target)
                if backup.exists():
                    rollback.callback(backup.replace, target)
                else:
                    rollback.callback(target.unlink)
            rollback.pop_all()


class ACLEDPipeline:
    """
    Pipeline for collecting and cleaning ACLED conflict data
    for the Sahel region (Burkina Faso, Mali, Niger).
    Uses OAuth2 authentication and automatic pagination.
    """

    def __init__(self):
        self.settings = get_settings()
        self.token         = None
        self.refresh_token = None
        self.session = requests.Session()
        self._authenticate()

    def _request_json(
        self,
        method: str,
        url: str,
        *,
        retry_on_unauthorized: bool = True,
        **kwargs,
    ) -> dict:
        response = self.session.request(method, url, **kwargs)
        if response.status_code == 401 and retry_on_unauthorized:
            if self.refresh_token:
                self._refresh_access_token()
            else:
                self._authenticate()
            # The first request used the expired token; rebuild its headers.
            kwargs["headers"] = {**kwargs.get("headers", {}), **self._headers}
            response = self.session.request(method, url, **kwargs)
        response.raise_for_status()
        try:
            data = response.json()
        except ValueError as e:
            raise RuntimeError("ACLED API returned a non-JSON response.") from e
        if not isinstance(data, dict):
            raise RuntimeError("ACLED API returned an invalid response.")
        return data

    # ------------------------------------------------------------------
    # 0. AUTHENTICATION
    # ------------------------------------------------------------------
    def _authenticate(self):
        """Obtain an OAuth2 access token and refresh token."""
        print("Authenticating with ACLED API...")
        response = self.session.post(
            self.settings.acled_token_url,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "username":   self.settings.acled_username,
                "password":   self.settings.acled_password,
                "grant_type": "password",
                "client_id":  "acled",
            },
            timeout=self.settings.request_timeout_s,
        )
        if response.status_code == 200:
            data               = response.json()
            self.token         = data["access_token"]
            self.refresh_token = data.get("refresh_token")
            print("Authentication successful. Token valid for 24 hours.")
        else:
            raise RuntimeError(f"Authentication failed: HTTP {response.status_code}.")

    def _refresh_access_token(self):
        """Renew the access token using the refresh token (valid 14 days)."""
        print("Refreshing access token...")
        response = self.session.post(
            self.settings.acled_token_url,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "refresh_token": self.refresh_token,
                "grant_type":    "refresh_token",
                "client_id":     "acled",
            },
            timeout=self.settings.request_timeout_s,
        )
        if response.status_code == 200:
            data               = response.json()
            self.token         = data["access_token"]
            self.refresh_token = data.get("refresh_token", self.refresh_token)
            print("Token successfully refreshed.")
        else:
            raise RuntimeError(f"Token refresh failed: HTTP {response.status_code}.")

    @property
    def _headers(self) -> dict:
        """Authorization headers for all API requests."""
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type":  "application/json",
        }

    # ------------------------------------------------------------------
    # 1. DATA FETCHING WITH PAGINATION
    # ------------------------------------------------------------------
    def fetch_country(self, country: str, page_size: int = 5000) -> pd.DataFrame:
        """Fetch all data for a single country using pagination."""
        if isinstance(page_size, bool) or not isinstance(page_size, int) or page_size <= 0:
            raise ValueError("page_size must be a positive integer.")
        all_frames = []
        seen_ids = set()
        page       = 1

        while True:
            params = {
                "country": country,
                "event_date": f"{self.settings.start_date}|{self.settings.end_date}",
                "event_date_where": "BETWEEN",
                "limit": page_size,
                "page": page,
                "fields": (
                    "event_id_cnty|event_date|event_type|sub_event_type|"
                    "disorder_type|actor1|actor2|country|admin1|admin2|"
                    "location|latitude|longitude|fatalities|notes"
                ),
            }

            json_data = self._request_json(
                "GET",
                self.settings.acled_base_url,
                headers=self._headers,
                params=params,
                timeout=self.settings.request_timeout_s,
            )

            if str(json_data.get("status")) != "200":
                raise RuntimeError(f"ACLED API error on page {page} for {country}.")

            data = json_data.get("data")
            if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
                raise RuntimeError(f"Invalid ACLED data on page {page} for {country}.")
            if not data:
                break

            # A server ignoring the page parameter would otherwise loop forever.
            if len(data) >= page_size:
                page_ids = {str(row.get("event_id_cnty") or "").strip() for row in data}
                page_ids.discard("")
                if page_ids.issubset(seen_ids):
                    raise RuntimeError(f"No new ACLED event IDs on page {page} for {country}.")
                seen_ids.update(page_ids)

            df = pd.DataFrame(data)
            all_frames.append(df)
            print(f"  [{country}] Page {page} -> {len(df):,} records")

            if len(data) < page_size:
                break

            page += 1

        if not all_frames:
            print(f"  No data retrieved for {country}.")
            return pd.DataFrame()

        return pd.concat(all_frames, ignore_index=True)


    def fetch_all_countries(self, page_size: int = 5000) -> pd.DataFrame:
        """
        Fetch data for all Sahel countries individually and merge.
        Separate requests per country to avoid ACLED's OR syntax issues.
        """
        print(f"Fetching data for: {', '.join(self.settings.countries)}")
        print(f"Date range: {self.settings.start_date} to {self.settings.end_date}\n")

        all_frames = []
        for country in self.settings.countries:
            df = self.fetch_country(country, page_size)
            if not df.empty:
                all_frames.append(df)

        if not all_frames:
            raise RuntimeError("No data retrieved for any country.")

        combined = pd.concat(all_frames, ignore_index=True)
        print(f"\nTotal raw records: {len(combined):,}")
        return combined

    # ------------------------------------------------------------------
    # 2. DATA CLEANING
    # ------------------------------------------------------------------
    def clean_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Clean and enrich the raw ACLED data.
        - Enforce correct data types
        - Extract time features from event_date
        - Remove rows with missing coordinates
        - Remove duplicate records
        """

        required = {"event_id_cnty", "event_date", "fatalities", "latitude", "longitude"}
        missing = required.difference(df.columns)
        if missing:
            raise ValueError(f"Missing ACLED columns: {', '.join(sorted(missing))}")
        df = df.copy()

        # --- Parse dates
        df["event_date"] = pd.to_datetime(df["event_date"], errors="coerce")

        # --- Numeric types
        df["fatalities"] = (
            pd.to_numeric(df["fatalities"], errors="coerce")
            .replace([float("inf"), float("-inf")], 0)
            .fillna(0).clip(lower=0).astype(int)
        )
        df["latitude"]   = pd.to_numeric(df["latitude"],   errors="coerce")
        df["longitude"]  = pd.to_numeric(df["longitude"],  errors="coerce")

        # Invalid dates/IDs and out-of-range coordinates cannot be used reliably.
        before = len(df)
        df = df.dropna(subset=["event_date", "event_id_cnty", "latitude", "longitude"])
        df = df[
            df["latitude"].between(-90, 90)
            & df["longitude"].between(-180, 180)
            & df["event_id_cnty"].astype(str).str.strip().ne("")
        ].copy()
        if before != len(df):
            print(f"  Removed {before - len(df)} rows with invalid dates, IDs or coordinates.")

        # --- Extract time features (used later for trend analysis and dashboard filters)
        df["year"]       = df["event_date"].dt.year
        df["month"]      = df["event_date"].dt.month
        iso_calendar = df["event_date"].dt.isocalendar()
        df["week"]       = iso_calendar.week.astype(int)
        df["year_month"] = df["event_date"].dt.strftime("%Y-%m")
        df["year_week"] = (
            iso_calendar.year.astype(str) + "-W" + iso_calendar.week.astype(str).str.zfill(2)
        )

        # --- Remove duplicates based on ACLED unique event ID
        before = len(df)
        df     = df.drop_duplicates(subset=["event_id_cnty"]).reset_index(drop=True)
        dupes  = before - len(df)
        if dupes:
            print(f"  Removed {dupes} duplicate records.")

        # --- Sort chronologically
        df = df.sort_values("event_date").reset_index(drop=True)

        print(f"Cleaning complete: {len(df):,} valid records.")
        return df

    # ------------------------------------------------------------------
    # 3. SAVING
    # ------------------------------------------------------------------
    def save_data(self, df: pd.DataFrame, raw_df: pd.DataFrame | None = None):
        """
        Save both a dated raw snapshot and the latest processed file.
        - Raw file: timestamped, kept for historical reference
        - Processed file: always overwritten with the latest clean data
        """
        if df.empty:
            raise ValueError("Refusing to overwrite processed data with an empty dataset.")
        required = {
            "event_id_cnty", "event_date", "year", "year_month", "country", "event_type",
            "latitude", "longitude", "fatalities", "admin1", "location", "actor1", "notes",
        }
        missing = required.difference(df.columns)
        if missing:
            raise ValueError(f"Missing dashboard columns: {', '.join(sorted(missing))}")
        for column in ("country", "event_type", "year_month", "event_id_cnty"):
            if df[column].astype("string").str.strip().fillna("").eq("").any():
                raise ValueError(f"Missing {column} would exclude incidents from monthly counts.")

        raw_dir = Path(self.settings.data_raw_path)
        processed_dir = Path(self.settings.data_processed_path)

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S_%f")
        raw_path = raw_dir / f"acled_raw_{today}.csv"
        processed_path = processed_dir / "acled_processed.csv"

        # Keep dashboard aggregates in sync with the newly collected incidents.
        processed = {processed_path.name: df}
        for filename, keys in [
            ("monthly_by_country.csv", ["year_month", "country"]),
            ("monthly_by_type.csv", ["year_month", "event_type"]),
            ("monthly_total.csv", ["year_month"]),
        ]:
            processed[filename] = df.groupby(keys).agg(
                incidents=("event_id_cnty", "count"), fatalities=("fatalities", "sum")
            ).reset_index()

        _publish_csvs(raw_dir, {raw_path.name: raw_df if raw_df is not None else df})
        _publish_csvs(processed_dir, processed)

        print(f"\nSaved raw snapshot  -> {raw_path}")
        print(f"Saved processed file -> {processed_path}")

    # ------------------------------------------------------------------
    # 4. SUMMARY
    # ------------------------------------------------------------------
    def summary(self, df: pd.DataFrame):
        """Print a quick overview of the collected dataset."""
        print("\n" + "="*55)
        print("DATASET SUMMARY - SAHEL CONFLICT MONITOR")
        print("="*55)
        print(f"Date range      : {df['event_date'].min().date()} -> {df['event_date'].max().date()}")
        print(f"Total incidents : {len(df):,}")
        print(f"Total fatalities: {df['fatalities'].sum():,}")

        print("\nBy country:")
        print(df.groupby("country").agg(
            incidents  =("event_type",  "count"),
            fatalities =("fatalities",  "sum")
        ).to_string())

        print("\nBy event type:")
        print(df["event_type"].value_counts().to_string())

        print("\nBy year:")
        print(df.groupby("year")["event_id_cnty"].count().to_string())
