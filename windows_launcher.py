import os
import shutil
import sys
from pathlib import Path

from streamlit.web import cli as stcli


def main():
    app_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    from school_app.config import ROOT_DIR

    user_config = ROOT_DIR / ".streamlit" / "config.toml"
    if not user_config.exists():
        user_config.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(app_dir / ".streamlit" / "config.toml", user_config)
    os.chdir(ROOT_DIR)
    sys.argv = [
        "streamlit",
        "run",
        str(app_dir / "app.py"),
        "--server.address=127.0.0.1",
        "--global.developmentMode=false",
        f"--server.headless={'true' if os.getenv('EDUSPHERE_NO_BROWSER') == '1' else 'false'}",
        "--browser.gatherUsageStats=false",
    ]
    stcli.main()


if __name__ == "__main__":
    main()
