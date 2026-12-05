import os
import tempfile
import warnings
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="qe_test_"))
os.environ["QE_DATABASE_URL"] = os.environ.get("QE_TEST_DATABASE_URL") or f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["QE_STORAGE_DIR"] = str(_TMP / "arrays")
os.environ["QE_LOG_LEVEL"] = "WARNING"
warnings.filterwarnings("ignore", category=UserWarning)


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def rng():
    import numpy as np

    return np.random.default_rng(12345)
