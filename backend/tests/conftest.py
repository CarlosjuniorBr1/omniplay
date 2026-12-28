import pytest

from app.db import init_db, session_scope


@pytest.fixture
def db():
    init_db(":memory:")
    with session_scope() as s:
        yield s
