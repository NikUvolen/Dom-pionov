import os
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema


@pytest.fixture
def redesign_migration_db(monkeypatch):
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL required for PostgreSQL migration")
    url = make_url(database_url)
    if url.get_backend_name() != "postgresql" or not (url.database or "").endswith(
        "_test"
    ):
        pytest.fail("Migration validation requires PostgreSQL in a _test database")

    schema = f"redesign_migration_{uuid4().hex}"
    root = create_engine(url)
    with root.begin() as connection:
        connection.execute(CreateSchema(schema))
    isolated_url = url.update_query_dict({"options": f"-csearch_path={schema}"})
    engine = create_engine(isolated_url)
    monkeypatch.setenv(
        "DATABASE_URL", isolated_url.render_as_string(hide_password=False)
    )
    try:
        yield Config("backend/alembic.ini"), engine
    finally:
        engine.dispose()
        with root.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        root.dispose()
