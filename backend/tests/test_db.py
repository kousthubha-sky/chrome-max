import pytest

from db import DB_PATH, database_url, make_engine


def test_sqlite_is_the_default(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert database_url() == f"sqlite:///{DB_PATH}"
    assert database_url("   ") == f"sqlite:///{DB_PATH}"


@pytest.mark.parametrize("prefix", ["postgres://", "postgresql://"])
def test_neon_style_urls_use_the_psycopg_3_driver(prefix):
    url = database_url(f"{prefix}user:pw@ep-cool-123.eu-central-1.aws.neon.tech/leakhunt?sslmode=require")
    assert url == "postgresql+psycopg://user:pw@ep-cool-123.eu-central-1.aws.neon.tech/leakhunt?sslmode=require"


def test_explicit_drivers_and_sqlite_urls_are_left_alone():
    assert database_url("postgresql+psycopg://u:p@h/d") == "postgresql+psycopg://u:p@h/d"
    assert database_url("sqlite:///other.db") == "sqlite:///other.db"


def test_database_url_env_variable_is_used(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/d")
    assert database_url() == "postgresql+psycopg://u:p@h/d"


def test_engines_pick_the_right_dialect_without_connecting():
    assert make_engine("sqlite://").dialect.name == "sqlite"
    postgres = make_engine("postgresql+psycopg://u:p@nowhere.invalid/d")  # engines connect lazily
    assert (postgres.dialect.name, postgres.dialect.driver) == ("postgresql", "psycopg")
