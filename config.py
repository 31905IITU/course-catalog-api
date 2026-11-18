from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")
    graphql_introspection: bool = True

    database_url: str
    sql_echo: bool = False


settings = Settings()