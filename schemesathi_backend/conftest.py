"""Never run integration fixtures against a developer's application database."""
import os
from uuid import uuid4

import pytest

name = "scheme_test_" + uuid4().hex
os.environ.update(MONGO_URI=os.environ.get("TEST_MONGO_URI", "mongodb://127.0.0.1:27017"),
                  MONGO_DB=name, DB_NAME=name, SCHEMES_COLLECTION="schemes",
                  COLLECTION_NAME="form_submissions", REVIEWER_CLERK_IDS="reviewer")


@pytest.fixture(scope="session", autouse=True)
def cleanup():
    yield
    from database import client
    client.drop_database(name)


@pytest.fixture(autouse=True)
def reset_request_window():
    """Each test simulates an independent API session."""
    import main
    main._requests.clear()
