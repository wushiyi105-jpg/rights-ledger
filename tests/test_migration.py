import sqlite3

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from rights_ledger.adapters import db


def test_legacy_database_is_stamped_upgraded_and_preserved(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    connection = sqlite3.connect(path)
    connection.execute(
        """CREATE TABLE records (
        id VARCHAR(24) PRIMARY KEY,
        kind VARCHAR(48) NOT NULL,
        status VARCHAR(16) NOT NULL,
        fields JSON NOT NULL,
        result JSON NOT NULL,
        created_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL
        )"""
    )
    connection.execute(
        "INSERT INTO records VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            "legacy-1",
            "rights-ledger",
            "partial",
            "{}",
            '{"summary":"旧记录"}',
            "2026-11-01 00:00:00",
            "2026-11-01 00:00:00",
        ),
    )
    connection.commit()
    connection.close()

    engine = create_engine(f"sqlite:///{path}", future=True, connect_args={"check_same_thread": False})
    monkeypatch.setattr(db, "DB_PATH", path)
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=engine, expire_on_commit=False))
    db.init_db()

    tables = set(inspect(engine).get_table_names())
    assert {"records", "assets", "rights_terms", "release_plans", "release_checks", "alembic_version"} <= tables
    with sqlite3.connect(path) as check:
        assert check.execute("select id, result from records").fetchone() == ("legacy-1", '{"summary":"旧记录"}')
        assert check.execute("select count(*) from assets").fetchone()[0] == 6
        assert check.execute("select count(*) from release_checks").fetchone()[0] == 1
