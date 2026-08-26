import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console

# Keep application data beside the script/executable. The current working
# directory may be different when a Windows shortcut launches the program.
APP_DIRECTORY = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
ENV_FILE = APP_DIRECTORY / ".env"
SESSION_FILE = APP_DIRECTORY / "maktab_state.json"

load_dotenv(dotenv_path=ENV_FILE)

USERNAME = os.getenv("MAKTAB_USERNAME", "").strip()
PASSWORD = os.getenv("MAKTAB_PASSWORD", "").strip()

MAIN_URL = "https://maktabkhooneh.org"
PROFILE_URL = "https://maktabkhooneh.org/business"  # فقط کاربران لاگین‌شده به این صفحه دسترسی دارند
LOAD_STATE = "domcontentloaded"

console = Console()
