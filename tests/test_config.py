from school_app import config


def test_database_url_prefers_environment_over_streamlit_secret(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://environment")
    monkeypatch.setattr(config.st, "secrets", {"DATABASE_URL": "postgresql+psycopg://secret"})

    assert config._load_database_url("sqlite:///fallback.db") == "postgresql+psycopg://environment"


def test_database_url_reads_streamlit_secret(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(config.st, "secrets", {"DATABASE_URL": "postgresql+psycopg://secret"})

    assert config._load_database_url("sqlite:///fallback.db") == "postgresql+psycopg://secret"


def test_database_url_uses_fallback_without_environment_or_secret(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(config.st, "secrets", {})

    assert config._load_database_url("sqlite:///fallback.db") == "sqlite:///fallback.db"
