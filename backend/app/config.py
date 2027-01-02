from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    db_host:        str
    db_port:        int
    db_name:        str
    db_user:        str
    db_password:    str
    frontend_url:   str

    jwt_secret:         str
    jwt_algorithm:      str
    jwt_expire_minutes: int

    groq_api_key:                    str
    groq_base_url:                   str
    groq_model:                      str
    groq_request_timeout_seconds:    float
    groq_max_output_tokens:          int
    groq_temperature:                float

    celery_broker_url:     str
    celery_result_backend: str

    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    class Config:
        env_file = ".env"

settings = Settings()
