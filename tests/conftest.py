import os
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("RIGHTS_LEDGER_DB", str(Path(tempfile.mkdtemp()) / "test.db"))

from rights_ledger.adapters import db  # noqa: E402


@pytest.fixture()
def clean_db():
    db.init_db()
    db.reset_database()
    return db
