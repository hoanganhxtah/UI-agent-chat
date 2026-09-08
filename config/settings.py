"""Runtime settings for the Streamlit UI."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


UI_ROOT = Path(__file__).resolve().parents[1]
UI_ENV_FILE = UI_ROOT / ".env"


class UIAPISettings(BaseSettings):
    """Connection settings for the Agent API used by the UI."""

    API_BASE_URL: str = "http://localhost:8000"
    API_REQUEST_TIMEOUT_SECONDS: float = 120.0

    model_config = SettingsConfigDict(
        env_prefix="UI_",
        env_file=UI_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def api_base_url(self) -> str:
        """Return the API base URL without a trailing slash."""
        return self.API_BASE_URL.rstrip("/")


ui_api_settings = UIAPISettings()
