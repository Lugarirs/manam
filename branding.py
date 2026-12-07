"""Change the app name/tagline here or via APP_NAME / APP_TAGLINE in .env."""
import envfile  # noqa: F401
import os

APP_NAME = os.environ.get("APP_NAME", "Manam")
APP_TAGLINE = os.environ.get("APP_TAGLINE", "Where hearts and values meet")
