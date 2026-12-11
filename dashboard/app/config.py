from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    nextcloud_base_url: str = "http://pcs-nextcloud"
    nextcloud_api_user: str = "ncadmin"
    nextcloud_api_app_password: str = ""
    ocs_timeout_seconds: float = 10.0

    dashboard_admin_user: str = "admin"
    dashboard_admin_password: str = "admin123"
    session_secret_key: str = "change-me-in-env-min-32-chars-secret"
    session_max_age_seconds: int = 28800  # 8 jam
    cookie_secure: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()