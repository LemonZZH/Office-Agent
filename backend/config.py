"""Central configuration, path constants, and runtime LLM provider settings.

This module intentionally uses only the Python standard library so it can be
imported cleanly by scripts, tests, and the FastAPI server without extra setup.
Configuration precedence (highest to lowest):
  1. Runtime overrides saved in ``memory/.studio-config.json`` (edited via UI)
  2. Process environment variables & repository ``.env`` file
  3. DeepSeek-first defaults (falls back cleanly to zero-key ``demo`` mode)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Repository & runtime directory layout
# ---------------------------------------------------------------------------

REPO_ROOT: Path = Path(__file__).resolve().parent.parent
SKILL_ROOT: Path = REPO_ROOT / ".agents" / "skills" / "office-agent"
SCRIPTS_DIR: Path = SKILL_ROOT / "scripts"
WORKSPACES_ROOT: Path = REPO_ROOT / "decks" / "studio"
MEMORY_ROOT: Path = REPO_ROOT / "memory"
CUSTOM_TEMPLATES_DIR: Path = MEMORY_ROOT / "custom-templates"
DB_PATH: Path = MEMORY_ROOT / "studio.sqlite3"
STUDIO_CONFIG_PATH: Path = MEMORY_ROOT / ".studio-config.json"
FRONTEND_DIST: Path = REPO_ROOT / "frontend" / "dist"


# ---------------------------------------------------------------------------
# Lightweight stdlib .env loader
# ---------------------------------------------------------------------------


def load_dotenv(env_path: Path | None = None) -> dict[str, str]:
    """Parse a standard ``.env`` file and populate unset environment variables."""
    target = env_path or (REPO_ROOT / ".env")
    loaded: dict[str, str] = {}
    if not target.is_file():
        return loaded
    try:
        raw_lines = target.read_text(encoding="utf-8").splitlines()
    except OSError:
        return loaded
    for raw in raw_lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        # Strip matching single/double quotes and inline comments for unquoted values.
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].strip()
        loaded[key] = value
        os.environ.setdefault(key, value)
    return loaded


def _parse_bool_env(raw: Any, default: bool = False) -> bool:
    """Parse boolean config values from env vars or JSON payloads."""
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return bool(raw)
    text = str(raw).strip().lower()
    if text in {"1", "true", "yes", "y", "on"}:
        return True
    if text in {"0", "false", "no", "n", "off", ""}:
        return False
    return default


def _is_local_base_url(base_url: str) -> bool:
    """Return True if base_url points to a local/LAN OpenAI-compatible server."""
    lower_url = (base_url or "").strip().lower()
    return any(host in lower_url for host in ("localhost", "127.0.0.1", "192.168."))


# Load repository .env immediately at import time without clobbering shell env.
load_dotenv()


# ---------------------------------------------------------------------------
# Environment defaults (DeepSeek-first; optional Vision Critic opt-in)
# ---------------------------------------------------------------------------

DEFAULT_LLM_PROVIDER: str = os.environ.get("LLM_PROVIDER", "auto").strip().lower() or "auto"
DEFAULT_LLM_BASE_URL: str = (
    os.environ.get("LLM_BASE_URL")
    or os.environ.get("DEEPSEEK_BASE_URL")
    or "https://api.deepseek.com"
).strip().rstrip("/")
DEFAULT_LLM_MODEL: str = (
    os.environ.get("LLM_MODEL")
    or os.environ.get("DEEPSEEK_MODEL")
    or "deepseek-chat"
).strip()
DEFAULT_LLM_REASONER_MODEL: str = (
    os.environ.get("LLM_REASONER_MODEL")
    or os.environ.get("DEEPSEEK_REASONER_MODEL")
    or "deepseek-reasoner"
).strip()
DEFAULT_STUDIO_HOST: str = os.environ.get("STUDIO_HOST", "127.0.0.1").strip()
DEFAULT_STUDIO_PORT: int = int(os.environ.get("STUDIO_PORT", "8787"))

# Optional Vision Critic (VLM) environment defaults — strictly opt-in.
DEFAULT_VISION_BASE_URL: str = os.environ.get("VISION_BASE_URL", "").strip().rstrip("/")
DEFAULT_VISION_API_KEY: str = os.environ.get("VISION_API_KEY", "").strip()
DEFAULT_VISION_MODEL: str = os.environ.get("VISION_MODEL", "").strip()
DEFAULT_VISION_ENABLED: bool = _parse_bool_env(os.environ.get("VISION_ENABLED"), default=False)

# Aliases kept for convenient direct import.
LLM_PROVIDER: str = DEFAULT_LLM_PROVIDER
LLM_BASE_URL: str = DEFAULT_LLM_BASE_URL
LLM_MODEL: str = DEFAULT_LLM_MODEL
LLM_REASONER_MODEL: str = DEFAULT_LLM_REASONER_MODEL
VISION_BASE_URL: str = DEFAULT_VISION_BASE_URL
VISION_API_KEY: str = DEFAULT_VISION_API_KEY
VISION_MODEL: str = DEFAULT_VISION_MODEL
VISION_ENABLED: bool = DEFAULT_VISION_ENABLED


def ensure_directories() -> None:
    """Create all runtime directories needed by Studio if they do not exist."""
    for directory in (WORKSPACES_ROOT, MEMORY_ROOT, CUSTOM_TEMPLATES_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def mask_api_key(api_key: str) -> str:
    """Return a display-safe masked representation of an API key."""
    key = (api_key or "").strip()
    if not key:
        return ""
    if len(key) <= 8:
        return "•" * len(key)
    return f"{key[:4]}{'•' * max(6, min(16, len(key) - 8))}{key[-4:]}"


def _read_studio_overrides() -> dict[str, Any]:
    if not STUDIO_CONFIG_PATH.is_file():
        return {}
    try:
        data = json.loads(STUDIO_CONFIG_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_studio_overrides(data: dict[str, Any]) -> None:
    STUDIO_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STUDIO_CONFIG_PATH.with_name(f".studio-config.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, STUDIO_CONFIG_PATH)


def _env_api_key() -> str:
    return (
        os.environ.get("DEEPSEEK_API_KEY")
        or os.environ.get("LLM_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or ""
    ).strip()


def _env_vision_api_key() -> str:
    return (os.environ.get("VISION_API_KEY") or "").strip()


def _env_vision_base_url() -> str:
    return (os.environ.get("VISION_BASE_URL") or "").strip().rstrip("/")


def _env_vision_model() -> str:
    return (os.environ.get("VISION_MODEL") or "").strip()


def _env_vision_enabled() -> bool:
    return _parse_bool_env(os.environ.get("VISION_ENABLED"), default=False)


def get_effective_api_key() -> str:
    """Return the active raw API key (runtime override takes precedence over env)."""
    overrides = _read_studio_overrides()
    if "api_key" in overrides and overrides["api_key"] is not None:
        return str(overrides["api_key"]).strip()
    return _env_api_key()


def get_effective_vision_config() -> dict[str, Any]:
    """Return merged runtime settings for the optional Vision Critic (VLM).

    ``has_vlm`` is True whenever a vision ``model`` is configured together with
    either a non-empty ``api_key`` or a local/LAN ``base_url`` (``localhost``,
    ``127.0.0.1``, or ``192.168.*``). DeepSeek-only setups leave ``has_vlm``
    False and fall back cleanly to the deterministic Pillow visual audit.
    """
    overrides = _read_studio_overrides()
    if "vision_enabled" in overrides and overrides["vision_enabled"] is not None:
        enabled = _parse_bool_env(overrides["vision_enabled"], default=False)
    else:
        enabled = _env_vision_enabled()

    if "vision_base_url" in overrides and overrides["vision_base_url"] is not None:
        base_url = str(overrides["vision_base_url"]).strip().rstrip("/")
    else:
        base_url = _env_vision_base_url()

    if "vision_model" in overrides and overrides["vision_model"] is not None:
        model = str(overrides["vision_model"]).strip()
    else:
        model = _env_vision_model()

    if "vision_api_key" in overrides and overrides["vision_api_key"] is not None:
        api_key = str(overrides["vision_api_key"]).strip()
    else:
        api_key = _env_vision_api_key()

    has_vlm = bool(model) and (bool(api_key) or _is_local_base_url(base_url))
    return {
        "enabled": enabled,
        "base_url": base_url,
        "api_key": api_key,
        "model": model,
        "has_vlm": has_vlm,
    }


def _resolve_provider_mode(configured_provider: str, api_key: str, base_url: str) -> str:
    """Resolve ``auto`` into concrete runtime mode (``deepseek``, ``openai``, or ``demo``)."""
    provider = (configured_provider or "auto").strip().lower()
    if provider == "demo":
        return "demo"
    if provider == "auto":
        if not api_key:
            # Allow keyless local OpenAI-compatible servers (Ollama / LM Studio).
            if _is_local_base_url(base_url):
                return "openai"
            return "demo"
        return "deepseek" if "deepseek" in (base_url or "").lower() else "openai"
    if not api_key:
        if _is_local_base_url(base_url):
            return provider
        return "demo"
    return provider


def get_runtime_model_config(*, include_secret: bool = False) -> dict[str, Any]:
    """Return the merged runtime model configuration.

    By default ``api_key`` and ``vision_api_key`` are NOT returned raw; callers
    receive masked variants and boolean presence flags safe for the frontend.
    """
    overrides = _read_studio_overrides()
    configured_provider = str(overrides.get("provider") or DEFAULT_LLM_PROVIDER).strip().lower()
    base_url = str(overrides.get("base_url") or DEFAULT_LLM_BASE_URL).strip().rstrip("/")
    model = str(overrides.get("model") or DEFAULT_LLM_MODEL).strip()
    reasoner_model = str(overrides.get("reasoner_model") or DEFAULT_LLM_REASONER_MODEL).strip()
    temperature = float(overrides.get("temperature", 0.3))
    api_key = get_effective_api_key()
    effective_mode = _resolve_provider_mode(configured_provider, api_key, base_url)
    vision_cfg = get_effective_vision_config()
    vision_api_key = vision_cfg["api_key"]

    config: dict[str, Any] = {
        "provider": configured_provider,
        "mode": effective_mode,
        "base_url": base_url,
        "model": model,
        "reasoner_model": reasoner_model,
        "temperature": temperature,
        "has_api_key": bool(api_key),
        "api_key_masked": mask_api_key(api_key),
        "api_key_source": (
            "studio_config"
            if ("api_key" in overrides and bool(str(overrides.get("api_key") or "").strip()))
            else ("env" if bool(_env_api_key()) else "none")
        ),
        "vision_enabled": bool(vision_cfg["enabled"]),
        "vision_base_url": vision_cfg["base_url"],
        "vision_model": vision_cfg["model"],
        "has_vision_api_key": bool(vision_api_key),
        "vision_api_key_masked": mask_api_key(vision_api_key),
        "has_vlm": bool(vision_cfg["has_vlm"]),
        "vision_api_key_source": (
            "studio_config"
            if ("vision_api_key" in overrides and bool(str(overrides.get("vision_api_key") or "").strip()))
            else ("env" if bool(_env_vision_api_key()) else "none")
        ),
    }
    if include_secret:
        config["api_key"] = api_key
        config["vision_api_key"] = vision_api_key
    return config


def save_runtime_model_config(patch: dict[str, Any]) -> dict[str, Any]:
    """Persist runtime model configuration overrides to ``memory/.studio-config.json``.

    Masked placeholder strings (containing ``•``) are ignored so saving other
    fields from the UI never corrupts a previously stored API key. Pass
    ``{"clear_api_key": True}`` or ``{"api_key": ""}`` to clear a saved LLM key,
    and ``{"clear_vision_api_key": True}`` to explicitly clear a saved vision key
    (omitted or blank ``vision_api_key`` preserves the previously saved key).
    """
    if not isinstance(patch, dict):
        raise ValueError("Model config patch must be a JSON object")

    current = _read_studio_overrides()
    if "provider" in patch and patch["provider"] is not None:
        provider = str(patch["provider"]).strip().lower()
        if provider not in {"auto", "deepseek", "openai", "custom", "demo"}:
            raise ValueError(f"Unsupported provider: {provider!r}")
        current["provider"] = provider
    if "base_url" in patch and patch["base_url"] is not None:
        base_url = str(patch["base_url"]).strip().rstrip("/")
        if base_url:
            current["base_url"] = base_url
    if "model" in patch and patch["model"] is not None:
        model = str(patch["model"]).strip()
        if model:
            current["model"] = model
    if "reasoner_model" in patch and patch["reasoner_model"] is not None:
        reasoner = str(patch["reasoner_model"]).strip()
        if reasoner:
            current["reasoner_model"] = reasoner
    if "temperature" in patch and patch["temperature"] is not None:
        temp = float(patch["temperature"])
        if not 0.0 <= temp <= 2.0:
            raise ValueError("temperature must be between 0.0 and 2.0")
        current["temperature"] = temp

    if patch.get("clear_api_key"):
        current.pop("api_key", None)
    elif "api_key" in patch and patch["api_key"] is not None:
        candidate = str(patch["api_key"]).strip()
        if candidate == "":
            current.pop("api_key", None)
        elif "•" not in candidate:
            current["api_key"] = candidate

    # Optional Vision Critic runtime settings
    if "vision_enabled" in patch and patch["vision_enabled"] is not None:
        current["vision_enabled"] = _parse_bool_env(patch["vision_enabled"], default=False)
    if "vision_base_url" in patch and patch["vision_base_url"] is not None:
        current["vision_base_url"] = str(patch["vision_base_url"]).strip().rstrip("/")
    if "vision_model" in patch and patch["vision_model"] is not None:
        current["vision_model"] = str(patch["vision_model"]).strip()

    if patch.get("clear_vision_api_key"):
        current.pop("vision_api_key", None)
    elif "vision_api_key" in patch and patch["vision_api_key"] is not None:
        candidate = str(patch["vision_api_key"]).strip()
        if candidate and "•" not in candidate:
            current["vision_api_key"] = candidate

    _write_studio_overrides(current)
    return get_runtime_model_config(include_secret=False)


def get_node_path() -> str:
    """Build NODE_PATH so subprocesses always resolve pptxgenjs reliably."""
    paths: list[str] = []
    for candidate in (SKILL_ROOT / "node_modules", REPO_ROOT / "node_modules"):
        if candidate.is_dir():
            paths.append(str(candidate))
    existing = os.environ.get("NODE_PATH")
    if existing:
        paths.append(existing)
    return os.pathsep.join(paths)


def check_environment() -> dict[str, Any]:
    """Quick environment readiness check for Studio health / settings UI."""
    node_bin = shutil.which("node")
    soffice_bin = shutil.which("soffice") or (
        "/Applications/LibreOffice.app/Contents/MacOS/soffice"
        if Path("/Applications/LibreOffice.app/Contents/MacOS/soffice").is_file()
        else None
    )
    pdftoppm_bin = shutil.which("pdftoppm")
    pdftotext_bin = shutil.which("pdftotext")

    pptxgenjs_ok = False
    if node_bin:
        try:
            env = dict(os.environ, NODE_PATH=get_node_path())
            subprocess.run(
                [node_bin, "-e", "require('pptxgenjs')"],
                env=env,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
            pptxgenjs_ok = True
        except (OSError, subprocess.SubprocessError):
            pptxgenjs_ok = False

    checks = {
        "python": {"ok": True, "version": sys.version.split()[0]},
        "node": {"ok": bool(node_bin), "path": node_bin},
        "pptxgenjs": {"ok": pptxgenjs_ok},
        "libreoffice": {"ok": bool(soffice_bin), "path": soffice_bin},
        "pdftoppm": {"ok": bool(pdftoppm_bin), "path": pdftoppm_bin},
        "pdftotext": {"ok": bool(pdftotext_bin), "path": pdftotext_bin},
    }
    missing = [name for name, item in checks.items() if not item["ok"]]
    return {
        "build_ready": bool(node_bin and pptxgenjs_ok),
        "render_ready": bool(soffice_bin and pdftoppm_bin),
        "pdf_ingest_ready": bool(pdftotext_bin),
        "missing": missing,
        "checks": checks,
    }
