"""SQLite online backup helper."""
from datetime import datetime
from pathlib import Path
import sqlite3
from sqlalchemy.engine import make_url
from school_app.database import engine
from school_app.config import BACKUP_DIR, DATABASE_URL


def create_sqlite_backup() -> Path:
    url = make_url(DATABASE_URL)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        raise RuntimeError("The one-click backup helper currently supports file-based SQLite databases only.")
    source_path = Path(url.database)
    if not source_path.is_absolute():
        source_path = (Path.cwd() / source_path).resolve()
    if not source_path.exists():
        raise FileNotFoundError("The database file has not been created yet.")
    dest = BACKUP_DIR / f"school_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    engine.dispose()
    with sqlite3.connect(str(source_path)) as source, sqlite3.connect(str(dest)) as target:
        source.backup(target)
    return dest
