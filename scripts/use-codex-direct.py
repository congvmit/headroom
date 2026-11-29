#!/usr/bin/env python3
"""Restore Codex's default OpenAI routing in its user configuration."""

import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile

try:
    import tomllib
except ModuleNotFoundError:
    raise SystemExit("Python 3.11 or newer is required.") from None


def remove_root_setting(content, settings, key):
    """Remove a single assignment and verify that only the root value changed."""
    expected = {name: value for name, value in settings.items() if name != key}
    assignment = re.compile(
        rf"^[ \t]*(?:{key}|\"{key}\"|'{key}')[ \t]*=[^\r\n]*(?:\r?\n|$)", re.MULTILINE
    )
    for match in assignment.finditer(content):
        updated = content[:match.start()] + content[match.end():]
        try:
            if tomllib.loads(updated) == expected:
                return updated, expected
        except tomllib.TOMLDecodeError:
            continue
    raise ValueError(f"Could not safely remove the root {key} setting. Check config.toml.")


def save_config(path, original, updated):
    mode = stat.S_IMODE(path.stat().st_mode)
    with NamedTemporaryFile(
        dir=path.parent, prefix="config.toml.before-direct-", suffix=".bak", delete=False
    ) as backup:
        backup.write(original)

    pending = None
    try:
        with NamedTemporaryFile(
            dir=path.parent, prefix=".config.toml.direct-", delete=False
        ) as replacement:
            pending = Path(replacement.name)
            replacement.write(updated)
            os.fchmod(replacement.fileno(), mode)
        if path.read_bytes() != original:
            raise ValueError("Codex config changed during the switch. Run the script again.")
        pending.replace(path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
    return Path(backup.name)


def main():
    codex_dir = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    config = (codex_dir / "config.toml").resolve()
    original = config.read_bytes() if config.is_file() else b""
    content = original.decode("utf-8")
    settings = tomllib.loads(content)
    provider = settings.get("model_provider", "openai")
    base_url = settings.get("openai_base_url")
    headroom_url = settings.get("model_providers", {}).get("headroom", {}).get("base_url")

    if provider not in ("headroom", "openai"):
        raise ValueError("Codex has a different provider selected. Check model_provider in config.toml.")

    if base_url is not None:
        if not isinstance(base_url, str):
            raise ValueError("openai_base_url must be a string in config.toml.")
        port = os.environ.get("HEADROOM_PORT") or "8787"
        proxy_urls = {f"http://{host}:{port}/v1" for host in ("127.0.0.1", "localhost")}
        if isinstance(headroom_url, str):
            proxy_urls = {headroom_url.rstrip("/")}
        if base_url.rstrip("/") in proxy_urls:
            content, settings = remove_root_setting(content, settings, "openai_base_url")
        elif base_url.rstrip("/") != "https://api.openai.com/v1":
            raise ValueError("Codex has a separate openai_base_url override. Review it in config.toml.")

    if provider == "headroom":
        content, settings = remove_root_setting(content, settings, "model_provider")

    updated = content.encode("utf-8")
    if updated != original:
        backup = save_config(config, original, updated)
        print(f"Switched Codex to direct OpenAI routing. Backup saved at {backup}")
        print("Restart Codex to load the new routing.")
    else:
        print("The Codex user config already uses direct OpenAI routing.")

    if os.environ.get("OPENAI_BASE_URL", "").rstrip("/") not in {"", "https://api.openai.com/v1"}:
        print("Unset OPENAI_BASE_URL in the environment that launches Codex to use direct routing.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(f"Could not switch Codex routing: {error}") from None
