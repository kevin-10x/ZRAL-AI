from app.core.config import Settings


def test_database_configuration_is_environment_driven() -> None:
    settings = Settings(database_url="postgresql+psycopg://user:password@localhost:5432/test_db", secret_key="test-only", app_env="test")
    assert settings.database_url.startswith("postgresql+psycopg://")
    assert settings.secret_key == "test-only"
    assert settings.app_env == "test"
