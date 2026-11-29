# Install Headroom and RTK for Codex on macOS

This setup uses RTK to condense shell output and Headroom to proxy Codex requests locally. It is adapted for Codex from [Andrew Patterson’s article](https://andrewpatterson.dev/posts/token-savings-rtk-headroom/), whose installation examples target Claude Code. Do not copy its Claude hooks or `ANTHROPIC_BASE_URL` settings into Codex.

## Installed on this machine

Installed on 25 October 2026 on Apple Silicon macOS:

| Component | Version or location |
| --- | --- |
| Codex CLI | 0.144.1, existing ChatGPT login |
| RTK | 1.0.1, `~/.local/bin/rtk` |
| Headroom | 0.41.0, `~/.local/bin/headroom` |
| uv | 0.13.5, `~/.local/bin/uv` |
| Headroom Python | uv-managed Python 3.13.17 |
| Proxy | `http://127.0.0.1:8787` |
| Background service | `~/Library/LaunchAgents/com.headroom.codex.plist` |
| Deployment | `~/.headroom/deploy/codex/` |
| Original Codex settings backup | `~/.codex/backups/headroom-rtk-20261025-180016/` |

Headroom is configured only for Codex. The existing model selection and other hooks are preserved. Anonymous reporting is disabled. Optional cross-agent memory and code compression are not enabled.

Restart the Codex app after installation so newly started chats load the settings. This cannot reroute requests already running in an open chat.

## 1. Check prerequisites

Open Terminal and run:

```sh
uname -m
command -v codex python3.12
codex --version
codex login status
```

This machine reports `arm64` and `Logged in using ChatGPT`. Headroom supports that login through its Codex provider; no separate API key was added.

The steps below use an existing Python 3.12 to bootstrap uv, which then installs Python 3.13. If `python3.12` is absent, use an installed compatible Python 3 interpreter for the bootstrap command.

## 2. Install uv without rebuilding Homebrew dependencies

On this Mac, Homebrew attempted a large source-build dependency chain. That attempt was stopped, and the standalone package path below was used instead. Homebrew updated its metadata and added the RTK tap during that initial attempt.

```sh
python3.12 -m venv /tmp/headroom-bootstrap
/tmp/headroom-bootstrap/bin/pip install 'uv==0.13.5'
mkdir -p "$HOME/.local/bin"
# If uv is already installed, keep the existing installation instead.
cp /tmp/headroom-bootstrap/bin/uv "$HOME/.local/bin/uv"
cp /tmp/headroom-bootstrap/bin/uvx "$HOME/.local/bin/uvx"
export PATH="$HOME/.local/bin:$PATH"
uv --version
```

If `~/.local/bin` is missing from your normal Terminal PATH, add `export PATH="$HOME/.local/bin:$PATH"` to `~/.zshrc` once and open a new Terminal. It was already on PATH on this machine.

## 3. Install RTK

Download and inspect the upstream installer, then install the pinned release:

```sh
curl -fsSL https://raw.githubusercontent.com/rtk-ai/rtk/master/install.sh \
  -o /tmp/rtk-install.sh
less /tmp/rtk-install.sh
RTK_VERSION=v1.0.1 sh /tmp/rtk-install.sh
"$HOME/.local/bin/rtk" --version
```

The installer selects the macOS ARM64 release and verifies its published SHA-256 checksum before installation. Use the `rtk-ai/rtk` project; another unrelated package also uses the name RTK. The default release’s licensing differs from older versions; consult the upstream project for edition details.

## 4. Install Headroom in its own Python environment

```sh
uv tool install --python 3.13 'headroom-ai[proxy]==0.41.0'
"$HOME/.local/bin/headroom" --version
```

The `proxy` extra supplies the local server and Responses API support. Its dependencies remain in `~/.local/share/uv/tools/headroom-ai/`, separate from system Python. First startup can download compression model assets.

## 5. Back up Codex settings

Run before enabling either integration:

```sh
python3 - <<'PY'
from pathlib import Path
from datetime import datetime
import shutil
root = Path.home() / '.codex'
backup = root / 'backups' / ('headroom-rtk-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
backup.mkdir(parents=True, mode=0o700)
for name in ('config.toml', 'hooks.json', 'AGENTS.md', 'RTK.md'):
    source = root / name
    if source.exists():
        shutil.copy2(source, backup / name)
        (backup / name).chmod(0o600)
print(backup)
PY
```

Keep the printed backup path. Credentials are not copied by this backup step.

## 6. Enable RTK for Codex

```sh
rtk init -g --codex --dry-run
rtk init -g --codex
```

This adds the Codex hook in `~/.codex/hooks.json`, writes `~/.codex/RTK.md`, and references it from `~/.codex/AGENTS.md`.

Make the hook executable path absolute so the desktop app can locate it:

```sh
python3 - <<'PY'
from pathlib import Path
import json
p = Path.home() / '.codex/hooks.json'
data = json.loads(p.read_text())
for group in data.get('hooks', {}).get('PreToolUse', []):
    for hook in group.get('hooks', []):
        if hook.get('command') == 'rtk hook codex':
            hook['command'] = f'"{Path.home() / ".local/bin/rtk"}" hook codex'
p.write_text(json.dumps(data, indent=2) + '\n')
PY
```

The existing `[features]` section in this machine’s `~/.codex/config.toml` already has `hooks = true`. On another installation, enable that setting in the existing table; do not create a duplicate table. If Codex requests hook trust, review and accept the RTK hook through its normal prompt.

Use the Codex-specific integration. Do not apply the article’s Claude-specific hook-output modifications to it. RTK’s Codex adapter supplies the response shape required by Codex.

## 7. Start Headroom as a persistent local service

### Docker Compose alternative

To run the same local proxy in Docker instead of the macOS login service, use the included script:

```sh
cd /Users/congvm/Workspace/headroom_init
./scripts/start-headroom.sh
```

The script starts the pinned Headroom 0.41.0 image, waits for the readiness endpoint, publishes the proxy only on `127.0.0.1:8787`, and persists state in `~/.headroom`. It mounts `~/.codex` so Headroom can use the existing Codex login. Anonymous reporting remains disabled.

Do not run the Docker and native persistent services on the same port. If the native service is already installed, stop it first with `headroom install stop --profile codex`. To customize the Docker startup, set variables before running the script:

```sh
HEADROOM_PORT=8788 ./scripts/start-headroom.sh
HEADROOM_IMAGE=ghcr.io/headroomlabs-ai/headroom:latest ./scripts/start-headroom.sh
HEADROOM_WORKSPACE=/path/to/project ./scripts/start-headroom.sh
```

Manage the container with the same Compose file and project name:

```sh
docker compose -p headroom-local -f docker-compose.local.yml logs -f proxy
docker compose -p headroom-local -f docker-compose.local.yml down
```

The native persistent-service setup remains available below.

```sh
headroom install apply \
  --preset persistent-service \
  --runtime python \
  --scope provider \
  --providers manual \
  --target codex \
  --profile codex \
  --port 8787 \
  --no-telemetry \
  --env HEADROOM_BEACON=off \
  --env DO_NOT_TRACK=1
```

This creates a macOS login service and adds a managed provider block to `~/.codex/config.toml`. The resulting settings include:

```toml
# Root-level keys, before any TOML table
model_provider = "headroom"
openai_base_url = "http://127.0.0.1:8787/v1"

[model_providers.headroom]
name = "Headroom persistent proxy"
base_url = "http://127.0.0.1:8787/v1"
supports_websockets = true
requires_openai_auth = true
```

Let the installer merge this block; do not paste a second copy. The auth setting preserves the existing ChatGPT login. Headroom can also update local chat provider metadata to retain history visibility when switching providers.

## 8. Verify and restart Codex

```sh
headroom install status --profile codex
curl -fsS http://127.0.0.1:8787/readyz
rtk ls .
rtk gain
```

Expect `Status: running`, `Healthy: yes`, and readiness JSON containing `"ready":true`. Headroom may show `Default backend: anthropic`; Codex Responses requests are routed separately using their authentication. That label alone does not mean Codex traffic goes to Anthropic.

Test command rewriting without executing the command:

```sh
printf '%s' '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"git status"},"permission_mode":"default"}' \
  | "$HOME/.local/bin/rtk" hook codex
```

Expect `updatedInput.command` to be `rtk git status`.

This workspace includes a minimal authenticated proxy check. It reads the existing local Codex login, sends one short model request, and never prints credentials:

```sh
cd /Users/congvm/Workspace/headroom_init
"$HOME/.local/share/uv/tools/headroom-ai/bin/python" scripts/verify-headroom.py
```

Expected output: HTTP 200, `HEADROOM_OK`, and `Completed: True`. It uses a small amount of ChatGPT plan usage. It requires file-backed Codex authentication.

Quit and reopen Codex, start a new chat, and ask it to run a supported shell command such as `git status` in a repository. RTK only compresses commands that pass through its supported shell hook; it does not automatically filter every connector or built-in file-reading tool. Actual savings depend on output size and content.

## Troubleshooting

- **Proxy unavailable:** run `headroom install restart --profile codex`, then check readiness again. Inspect `~/.headroom/deploy/codex/runner.log` if needed.
- **Port occupied:** inspect `lsof -nP -iTCP:8787 -sTCP:LISTEN`. Choose another port in the install command if another application owns it.
- **RTK command not found:** check PATH and the absolute hook path. Re-running `rtk init` can regenerate the hook; verify the absolute path afterward.
- **RTK history cannot be written:** filtering can still work when Codex blocks the tracking database. RTK prints its data directory during initialization. Grant only that directory using your Codex permission configuration if persistent savings history is needed. This installation did not broaden Codex filesystem permissions.
- **RTK says no hook installed:** inspect the Codex hook directly and run the sample hook check above; do not install Claude hooks solely to silence that warning.
- **No savings on a tiny request:** normal. A successful connectivity test proves routing, not a particular compression percentage.

## Stop or undo

To switch Codex back to its default OpenAI routing, run `./scripts/use-codex-direct.py` with Python 3.11 or later, then restart Codex. The script updates the user `config.toml`, saves a backup next to it, and works with both the Docker and native setups. If you configured only `openai_base_url` with a custom Headroom port, pass that port when running the script, for example `HEADROOM_PORT=8788 ./scripts/use-codex-direct.py`. If you launch Codex with `OPENAI_BASE_URL` set to Headroom, unset that variable before restarting.

```sh
# Temporarily stop the deployment; Headroom also deactivates its managed wiring.
headroom install stop --profile codex

# Resume it and restore managed wiring.
headroom install start --profile codex

# Remove the persistent service and its managed Codex configuration.
headroom install remove --profile codex

# Remove RTK’s Codex integration.
rtk init -g --codex --uninstall
```

Restart Codex after changing routing. Compare with the backup if settings need recovery; avoid overwriting unrelated settings added since installation. Remove packages only after removing their integrations:

```sh
uv tool uninstall headroom-ai
rm "$HOME/.local/bin/rtk"
```

## References

- [Original article](https://andrewpatterson.dev/posts/token-savings-rtk-headroom/)
- [RTK source and installation](https://github.com/rtk-ai/rtk)
- [RTK Codex integration](https://github.com/rtk-ai/rtk/blob/master/hooks/codex/README.md)
- [Headroom source](https://github.com/headroomlabs-ai/headroom)
- [Headroom persistent installation](https://docs.headroomlabs.ai/docs/persistent-installs)
- [Official Codex advanced configuration](https://learn.chatgpt.com/docs/config-file/config-advanced)
