import json
from pathlib import Path
from typing import Any

from flask import Flask, current_app, url_for


def _manifest() -> dict[str, Any]:
    manifest_path = Path(current_app.config["VITE_MANIFEST_PATH"])

    try:
        return json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise RuntimeError(
            "Vite assets are missing. Run `npm install` and `npm run build`, "
            "or set VITE_DEV_SERVER_URL while `npm run dev` is running."
        ) from error


def vite_asset(entry: str) -> str:
    """Return a development-server or built asset URL for a Vite entry."""
    dev_server = current_app.config.get("VITE_DEV_SERVER_URL")
    if dev_server:
        return f"{dev_server.rstrip('/')}/{entry.lstrip('/')}"

    manifest = _manifest()
    try:
        filename = manifest[entry]["file"]
    except KeyError as error:
        raise RuntimeError(f"Vite entry {entry!r} was not found in the manifest.") from error

    return url_for("static", filename=f"dist/{filename}")


def vite_styles(entry: str) -> list[str]:
    """Return the built stylesheets associated with a Vite entry."""
    if current_app.config.get("VITE_DEV_SERVER_URL"):
        return []

    manifest = _manifest()
    try:
        styles = manifest[entry].get("css", [])
    except KeyError as error:
        raise RuntimeError(f"Vite entry {entry!r} was not found in the manifest.") from error

    return [url_for("static", filename=f"dist/{filename}") for filename in styles]


def init_vite(app: Flask) -> None:
    """Expose Vite helpers to every Jinja template."""
    app.jinja_env.globals.update(vite_asset=vite_asset, vite_styles=vite_styles)
