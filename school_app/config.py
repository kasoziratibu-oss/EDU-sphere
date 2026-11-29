from pathlib import Path
import os
import sys
from dotenv import load_dotenv
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

if getattr(sys, "frozen", False):
    ROOT_DIR = Path(
        os.getenv(
            "EDUSPHERE_DATA_DIR",
            Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "EduSphere",
        )
    )
    ROOT_DIR.mkdir(parents=True, exist_ok=True)
else:
    ROOT_DIR = Path(__file__).resolve().parent.parent

load_dotenv(ROOT_DIR / ".env")

APP_NAME = os.getenv("APP_NAME", "EduSphere School Management")
CURRENCY = os.getenv("CURRENCY", "UGX")


def _load_database_url(fallback: str) -> str:
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return database_url
    try:
        return st.secrets["DATABASE_URL"]
    except (KeyError, StreamlitSecretNotFoundError):
        return fallback


DATABASE_URL = _load_database_url(f"sqlite:///{(ROOT_DIR / 'school.db').as_posix()}")
SESSION_TIMEOUT_MINUTES = int(os.getenv("SESSION_TIMEOUT_MINUTES", "60"))
UPLOAD_DIR = ROOT_DIR / "uploads"
BACKUP_DIR = ROOT_DIR / "backups"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

ROLES = {
    "Platform Super Administrator",
    "Headteacher",
    "Deputy Headteacher",
    "Director of Studies",
    "Bursar",
    "Teacher",
    "Class Teacher",
    "Parent",
}
STAFF_ROLES = {
    "Headteacher", "Deputy Headteacher", "Director of Studies",
    "Bursar", "Teacher", "Class Teacher"
}
ACADEMIC_ROLES = {"Headteacher", "Deputy Headteacher", "Director of Studies"}
MARK_DRAFT_ROLES = {"Headteacher", "Deputy Headteacher", "Director of Studies", "Teacher", "Class Teacher"}
