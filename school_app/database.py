from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from school_app.config import DATABASE_URL

class Base(DeclarativeBase):
    pass

_engine_kwargs = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
engine = create_engine(DATABASE_URL, **_engine_kwargs)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

def init_db():
    from school_app import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    upgrade_school_profile_columns(engine)


def upgrade_school_profile_columns(bind):
    school_columns = {column["name"] for column in inspect(bind).get_columns("schools")}
    with bind.begin() as connection:
        if "po_box" not in school_columns:
            connection.execute(text("ALTER TABLE schools ADD COLUMN po_box VARCHAR(80)"))
        if "uneb_center_number" not in school_columns:
            connection.execute(text(
                "ALTER TABLE schools ADD COLUMN uneb_center_number VARCHAR(80)"
            ))

def get_session():
    return SessionLocal()
