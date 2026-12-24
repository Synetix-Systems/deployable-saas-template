import secrets
import warnings
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AnyUrl,
    BeforeValidator,
    EmailStr,
    HttpUrl,
    PostgresDsn,
    computed_field,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


def parse_cors(v: Any) -> list[str] | str:
    if isinstance(v, str) and not v.startswith("["):
        return [i.strip() for i in v.split(",") if i.strip()]
    elif isinstance(v, list | str):
        return v
    raise ValueError(v)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
    )
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = secrets.token_urlsafe(32)
    FRONTEND_HOST: str = "http://localhost:5173"
    ENVIRONMENT: Literal["local", "staging", "production"] = "local"

    BACKEND_CORS_ORIGINS: Annotated[
        list[AnyUrl] | str, BeforeValidator(parse_cors)
    ] = []

    @computed_field  # type: ignore[prop-decorator]
    @property
    def all_cors_origins(self) -> list[str]:
        return [str(origin).rstrip("/") for origin in self.BACKEND_CORS_ORIGINS] + [
            self.FRONTEND_HOST
        ]

    # Public URL of this API. Empty = same host as the frontend, as in the
    # cluster. Synetix ID needs the exact redirect URI
    # <BACKEND_HOST>/api/v1/auth/callback.
    BACKEND_HOST: str = ""

    @computed_field  # type: ignore[prop-decorator]
    @property
    def backend_host(self) -> str:
        if self.BACKEND_HOST:
            return self.BACKEND_HOST
        return (
            "http://localhost:8000"
            if self.ENVIRONMENT == "local"
            else self.FRONTEND_HOST
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def cookies_secure(self) -> bool:
        return self.backend_host.startswith("https://")

    # Synetix ID. Local development uses the stand-in provider in backend/dev.
    OIDC_ISSUER: str = ""
    OIDC_CLIENT_ID: str = ""
    OIDC_CLIENT_SECRET: str = ""

    @model_validator(mode="after")
    def _check_oidc(self) -> Self:
        if self.ENVIRONMENT == "local":
            self.OIDC_ISSUER = self.OIDC_ISSUER or "http://localhost:8090"
            self.OIDC_CLIENT_ID = self.OIDC_CLIENT_ID or "app"
            self.OIDC_CLIENT_SECRET = self.OIDC_CLIENT_SECRET or "app-secret"
        else:
            # https also keeps the stand-in provider, which accepts anyone,
            # out of deployed environments.
            if not self.OIDC_ISSUER.startswith("https://"):
                raise ValueError("OIDC_ISSUER must be an https:// URL")
            if not self.FRONTEND_HOST.startswith("https://"):
                raise ValueError("FRONTEND_HOST must be an https:// URL")
            if not (self.OIDC_CLIENT_ID and self.OIDC_CLIENT_SECRET):
                raise ValueError("Set OIDC_CLIENT_ID and OIDC_CLIENT_SECRET")
        self.OIDC_ISSUER = self.OIDC_ISSUER.rstrip("/")
        self.FRONTEND_HOST = self.FRONTEND_HOST.rstrip("/")
        self.BACKEND_HOST = self.BACKEND_HOST.rstrip("/")
        return self

    PROJECT_NAME: str
    SENTRY_DSN: HttpUrl | None = None
    POSTGRES_SERVER: str
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DB: str = ""

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> PostgresDsn:
        return PostgresDsn.build(
            scheme="postgresql+psycopg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_SERVER,
            port=self.POSTGRES_PORT,
            path=self.POSTGRES_DB,
        )

    # Redis — Celery broker + result backend. In-cluster the chart points these
    # at the bundled `redis` Service; locally Docker Compose runs a `redis`
    # service. DB 0 = broker, DB 1 = results.
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # S3-compatible object storage (app uploads). Defaults target a local
    # SeaweedFS; the Helm chart runs SeaweedFS in-cluster too. Leave S3_ENDPOINT_URL
    # empty for real AWS S3.
    S3_ENDPOINT_URL: str = "http://localhost:8333"
    S3_ACCESS_KEY_ID: str = "admin"
    S3_SECRET_ACCESS_KEY: str = "adminadmin"
    S3_BUCKET_NAME: str = "app"
    S3_REGION: str = "us-east-1"

    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: str | None = None

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changethis":
            message = (
                f'The value of {var_name} is "changethis", '
                "for security, please change it, at least for deployments."
            )
            if self.ENVIRONMENT == "local":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        self._check_default_secret("POSTGRES_PASSWORD", self.POSTGRES_PASSWORD)

        return self


settings = Settings()  # type: ignore
