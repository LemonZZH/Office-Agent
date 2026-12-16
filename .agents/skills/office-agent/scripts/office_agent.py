#!/usr/bin/env python3
"""Install, package, diagnose and run the self-contained office-agent skill (stdlib only)."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile


SKILL_NAME = "office-agent"
SKILL_ROOT = Path(__file__).resolve().parents[1]
PROJECT_DIRS = {
    "codex": ".agents/skills", "claude": ".claude/skills",
    "cursor": ".cursor/skills", "gemini": ".gemini/skills",
    "opencode": ".opencode/skills", "zcode": ".zcode/skills",
    "trae": ".trae/skills", "qoder": ".qoder/skills",
    "codebuddy": ".codebuddy/skills",
}
USER_DIRS = dict(PROJECT_DIRS, opencode=".config/opencode/skills")
USER_DIRS.pop("trae")  # Regional editions have different user directories.
CONTENT_DIRS = {"scripts", "references", "themes", "agents", "assets"}
CONTENT_SUFFIXES = {".py", ".js", ".sh", ".md", ".json", ".yaml", ".yml",
                    ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".txt"}
EXCLUDED_DIRS = {"node_modules", "__pycache__", "memory", "decks", "dist",
                 "render", "renders", "benchmarks", "runs", "venv"}
MANIFEST_NAMES = ("package.json", "package-lock.json", "requirements.txt", "LICENSE")


def manifest_root(skill_root):
    """Prefer embedded manifests; a checkout is only the development fallback."""
    if all((skill_root / name).is_file() for name in MANIFEST_NAMES):
        return skill_root
    for ancestor in skill_root.parents:
        if (ancestor / ".agents/skills" / SKILL_NAME) == skill_root:
            if all((ancestor / name).is_file() for name in MANIFEST_NAMES):
                return ancestor
    raise ValueError("Missing package.json, package-lock.json, requirements.txt or LICENSE beside the skill.")


def payload(skill_root=SKILL_ROOT):
    """An explicit content allowlist keeps workspaces, local state and dependencies out."""
    skill_root = Path(skill_root).resolve()
    files = {}
    for source in sorted(skill_root.rglob("*")):
        relative = source.relative_to(skill_root)
        if any(part.startswith(".") or part in EXCLUDED_DIRS for part in relative.parts):
            continue
        allowed = relative == Path("SKILL.md") or (
            relative.parts[0] in CONTENT_DIRS and source.suffix.lower() in CONTENT_SUFFIXES)
        if not allowed:
            continue
        if source.is_symlink():
            raise ValueError(f"Refusing to package a symlink: {relative}")
        if source.is_file():
            files[relative.as_posix()] = source.read_bytes()
    if "SKILL.md" not in files or "scripts/office_agent.py" not in files:
        raise ValueError("The canonical skill is incomplete (SKILL.md or distribution CLI missing).")
    manifests = manifest_root(skill_root)
    package = json.loads((manifests / "package.json").read_text(encoding="utf-8"))
    runtime = {key: package[key] for key in
               ("name", "version", "license", "type", "engines", "dependencies") if key in package}
    lock = json.loads((manifests / "package-lock.json").read_text(encoding="utf-8"))
    locked = lock.get("packages", {}).get("", {})
    if any(runtime.get(key) != locked.get(key) for key in ("name", "version", "dependencies")):
        raise ValueError("package-lock.json does not match the runtime manifest; regenerate the root lock first.")
    files["package.json"] = (json.dumps(runtime, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    for name in ("package-lock.json", "requirements.txt", "LICENSE", "THIRD_PARTY_NOTICES.md"):
        source = manifests / name
        if source.is_symlink():
            raise ValueError(f"Refusing to package a symlink: {name}")
        if source.is_file():
            files[name] = source.read_bytes()
    return files


def safe_path(value):
    """Do not resolve away a symlink before deciding whether it is safe to write."""
    target = Path(os.path.abspath(os.path.expanduser(str(value))))
    for component in (target, *target.parents):
        if component.is_symlink():
            raise ValueError(f"Destination contains a symlink; use its intended real directory explicitly: {component}")
    return target


def pack(output, skill_root=SKILL_ROOT):
    files = payload(skill_root)
    output = safe_path(output)
    if output == Path(skill_root).resolve() or Path(skill_root).resolve() in output.parents:
        raise ValueError("Place the archive outside the skill source directory.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=".office-pack-", suffix=".zip", dir=output.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in sorted(files.items()):
                info = zipfile.ZipInfo(f"{SKILL_NAME}/{name}", (2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
                archive.writestr(info, data)
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return output


def installation_target(client, scope="project", project=None, skills_dir=None):
    if skills_dir:
        return safe_path(skills_dir) / SKILL_NAME
    directories = PROJECT_DIRS if scope == "project" else USER_DIRS
    if client not in directories:
        raise ValueError(f"No verified {scope} skills directory for {client!r}; pass --skills-dir <host-skills-directory>.")
    base = Path(project or Path.cwd()) if scope == "project" else Path.home()
    return safe_path(base / directories[client]) / SKILL_NAME


def installed_files(target):
    files = {}
    for source in target.rglob("*"):
        relative = source.relative_to(target)
        if any(part in {"node_modules", ".venv", "__pycache__"} for part in relative.parts):
            continue
        if source.is_symlink():
            raise ValueError(f"Existing skill contains a symlink; refusing to replace it: {relative}")
        if source.is_file():
            files[relative.as_posix()] = source.read_bytes()
    return files


def private_python(skill_root):
    candidate = skill_root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return str(candidate) if candidate.is_file() else sys.executable


def install_dependencies(target):
    # Run after the staged directory reaches its final path: venv entry-point paths stay valid.
    subprocess.run([sys.executable, "-m", "venv", str(target / ".venv")], check=True)
    interpreter = private_python(target)
    subprocess.run([interpreter, "-m", "pip", "install", "-r", str(target / "requirements.txt")], check=True)
    npm = shutil.which("npm")
    if not npm:
        raise ValueError("npm is missing; install Node.js >=18 with npm, then retry --with-deps.")
    subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=target, check=True)


def install(target, with_deps=False, force=False, skill_root=SKILL_ROOT):
    target = safe_path(target)
    files = payload(skill_root)
    if target.exists():
        if not target.is_dir():
            raise ValueError(f"Skill target is not a directory: {target}")
        identical = installed_files(target) == files
        if not identical and not force:
            raise ValueError(f"A different skill already exists: {target}. Review it, then use --force to replace it.")
        if identical and not with_deps:
            return target
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".office-install-", dir=target.parent) as temporary:
        staging = Path(temporary) / "new"
        backup = Path(temporary) / "previous"
        staging.mkdir()
        for name, data in files.items():
            destination = staging / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            if name.endswith(".sh"):
                destination.chmod(0o755)
        # Recheck immediately before changing the target. Dependencies and swap share rollback.
        safe_path(target)
        if target.exists():
            target.rename(backup)
        try:
            staging.rename(target)
            if with_deps:
                install_dependencies(target)
        except BaseException:
            if target.is_symlink():
                target.unlink()
            elif target.exists():
                shutil.rmtree(target)
            if backup.exists():
                backup.rename(target)
            raise
    return target


def module_env(skill_root):
    paths = [str(skill_root / "node_modules")]
    try:
        root = manifest_root(skill_root)
        if root != skill_root:
            paths.append(str(root / "node_modules"))
    except ValueError:
        pass
    if os.environ.get("NODE_PATH"):
        paths.append(os.environ["NODE_PATH"])
    return dict(os.environ, OFFICE_AGENT_SKILL_ROOT=str(skill_root), NODE_PATH=os.pathsep.join(paths))


def font_has_cjk(path):
    """Read Unicode cmap entries, so a Latin fallback or renamed file cannot pass as CJK."""
    try:
        data = path.read_bytes()
        u16 = lambda at: struct.unpack_from(">H", data, at)[0]
        u32 = lambda at: struct.unpack_from(">I", data, at)[0]
        offsets = [0]
        if data[:4] == b"ttcf":
            offsets = [u32(12 + i * 4) for i in range(min(u32(8), 64))]
        for offset in offsets:
            for i in range(u16(offset + 4)):
                record = offset + 12 + 16 * i
                if data[record:record + 4] != b"cmap":
                    continue
                cmap = u32(record + 8)
                for j in range(u16(cmap + 2)):
                    encoding = cmap + 4 + 8 * j
                    if u16(encoding) not in (0, 3):
                        continue
                    table = cmap + u32(encoding + 4)
                    form = u16(table)
                    def contains(codepoint):
                        if form == 12:
                            low, high = 0, u32(table + 12)
                            while low < high:
                                middle = (low + high) // 2
                                group = table + 16 + middle * 12
                                start, end, glyph = struct.unpack_from(">III", data, group)
                                if codepoint < start:
                                    high = middle
                                elif codepoint > end:
                                    low = middle + 1
                                else:
                                    return glyph + codepoint - start != 0
                        elif form == 4:
                            count = u16(table + 6) // 2
                            for k in range(count):
                                end = u16(table + 14 + k * 2)
                                start = u16(table + 16 + count * 2 + k * 2)
                                if start <= codepoint <= end:
                                    delta = u16(table + 16 + count * 4 + k * 2)
                                    range_at = table + 16 + count * 6 + k * 2
                                    distance = u16(range_at)
                                    glyph = u16(range_at + distance + (codepoint - start) * 2) if distance else codepoint
                                    return bool(glyph and (glyph + delta) % 65536)
                        return False
                    if all(contains(codepoint) for codepoint in (0x4E2D, 0x6587, 0x56FD)):
                        return True
    except (OSError, ValueError, struct.error, IndexError):
        pass
    return False


def cjk_font():
    explicit = os.environ.get("PPT_FONT_DIR")
    if explicit:
        roots = [Path(explicit).expanduser()]
    elif sys.platform == "darwin":
        roots = [Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library/Fonts"]
    elif os.name == "nt":
        roots = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"]
    else:
        roots = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
                 Path.home() / ".local/share/fonts", Path.home() / ".fonts"]
    for root in roots:
        fonts = [p for p in root.rglob("*") if p.suffix.lower() in {".ttf", ".otf", ".ttc"}] if root.is_dir() else []
        fonts.sort(key=lambda p: (not re.search(r"cjk|hei|pingfang|hiragino|simsun|msyh", p.name, re.I), str(p)))
        for font in fonts:
            if font_has_cjk(font):
                return str(font)
    return None


def probe(command, **kwargs):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, **kwargs)
        return result.returncode == 0, (result.stdout or result.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)


def doctor(skill_root=SKILL_ROOT):
    checks = {}
    def add(name, ok, detail, fix):
        checks[name] = {"ok": bool(ok), "detail": detail, "fix": "" if ok else fix}
    interpreter = private_python(skill_root)
    ok, detail = probe([interpreter, "-B", "-c", "import sys; print('.'.join(map(str,sys.version_info[:3]))); sys.exit(sys.version_info<(3,10))"])
    add("python", ok, detail, "Install Python >=3.10; recreate this skill's private .venv if necessary.")
    ok, detail = probe(["node", "--version"])
    match = re.search(r"v?(\d+)\.", detail)
    add("node", ok and match and int(match.group(1)) >= 18, detail, "Install Node.js >=18 and ensure node is on PATH.")
    requirements = (manifest_root(skill_root) / "requirements.txt").read_text(encoding="utf-8")
    imports = {"python-pptx": "pptx", "Pillow": "PIL", "defusedxml": "defusedxml", "lxml": "lxml",
               "python-docx": "docx", "openpyxl": "openpyxl"}
    for line in requirements.splitlines():
        match = re.fullmatch(r"\s*([\w.-]+)(?:>=([\d.]+))?\s*(?:#.*)?", line)
        if not match:
            continue
        name, minimum = match.groups()
        module = imports.get(name, name.replace("-", "_"))
        script = ("import importlib,importlib.metadata,json,re; "
                  f"importlib.import_module({module!r}); v=importlib.metadata.version({name!r}); print(v); "
                  f"minimum={minimum!r}; "
                  "parts=lambda x: tuple(map(int,re.findall(r'\\d+',x)[:3])); "
                  "raise SystemExit(0 if not minimum or parts(v)>=parts(minimum) else 1)")
        ok, detail = probe([interpreter, "-B", "-c", script])
        add(f"python:{name}", ok, detail, "Run install --with-deps using the chosen skill target (private dependencies only).")
    ok, detail = probe(["node", "-e", "const P=require('pptxgenjs'); new P(); console.log(require.resolve('pptxgenjs'));"],
                       cwd=skill_root, env=module_env(skill_root))
    add("pptxgenjs", ok, detail, "Run install --with-deps, or npm ci inside the installed skill directory.")
    soffice = shutil.which("soffice")
    if not soffice and Path("/Applications/LibreOffice.app/Contents/MacOS/soffice").is_file():
        soffice = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
    ok, detail = probe([soffice, "--version"]) if soffice else (False, "soffice not found")
    add("libreoffice", ok, detail, "Install LibreOffice and add soffice to PATH (macOS application path is also recognized).")
    pdftoppm = shutil.which("pdftoppm")
    ok, detail = probe([pdftoppm, "-v"]) if pdftoppm else (False, "pdftoppm not found")
    add("pdftoppm", ok, detail, "Install Poppler and add pdftoppm to PATH.")
    bash = shutil.which("bash")
    add("bash", bool(bash), bash or "bash not found", "Install Bash and add it to PATH for render.sh (Windows needs a compatible Bash environment).")
    font = cjk_font()
    add("cjk_font", bool(font), font or "No font containing 中 / 文 / 国 found.",
        "Install a CJK font such as Noto Sans CJK, or set PPT_FONT_DIR to a directory containing CJK TTF/OTF/TTC files.")
    render_keys = ("libreoffice", "pdftoppm", "cjk_font", "bash")
    build_keys = [key for key in checks if key not in render_keys]
    return {"ok": all(item["ok"] for item in checks.values()),
            "build_ready": all(checks[key]["ok"] for key in build_keys),
            "render_ready": all(checks[key]["ok"] for key in render_keys),
            "checks": checks, "missing": [key for key, value in checks.items() if not value["ok"]],
            "verification_scope": "Dependency diagnosis only; no host UI or native slideshow playback tested."}


def delegate(command, arguments, skill_root=SKILL_ROOT):
    """Delegate artifact work while keeping the public CLI stable."""
    arguments = list(arguments)
    if command == "ingest":
        if not arguments:
            raise ValueError("ingest requires a source path")
        source = Path(arguments[0])
        output = None
        if "--out" in arguments:
            output = arguments[arguments.index("--out") + 1]
        if not output:
            raise ValueError("ingest requires --out <workspace/sources>")
        script = skill_root / "scripts" / ("ingest_docx.py" if source.suffix.lower() == ".docx" else "ingest_xlsx.py")
        return subprocess.run([private_python(skill_root), str(script), *arguments], env=module_env(skill_root)).returncode
    if command == "validate":
        script = skill_root / "scripts" / "validate_office.py"
        return subprocess.run([private_python(skill_root), str(script), *arguments], env=module_env(skill_root)).returncode
    if command == "memory":
        script = skill_root / "scripts" / "memory_manager.py"
        return subprocess.run([private_python(skill_root), str(script), *arguments], env=module_env(skill_root)).returncode
    if command == "init":
        kind = None
        if "--type" in arguments:
            kind = arguments[arguments.index("--type") + 1]
        if kind in {"docx", "xlsx"}:
            script = skill_root / "scripts" / "init_office.py"
        else:
            script = skill_root / "scripts" / "init_workspace.py"
        return subprocess.run([private_python(skill_root), str(script), *arguments], env=module_env(skill_root)).returncode
    if command == "build":
        workspace = Path(arguments[0]).resolve() if arguments else None
        kind = None
        if "--type" in arguments:
            kind = arguments[arguments.index("--type") + 1]
            arguments = [value for i, value in enumerate(arguments) if i not in (arguments.index("--type"), arguments.index("--type") + 1)]
        if kind == "auto" or kind is None:
            from importlib.util import spec_from_file_location, module_from_spec
            common_spec = spec_from_file_location("office_common", skill_root / "scripts" / "office_common.py")
            common = module_from_spec(common_spec); common_spec.loader.exec_module(common)
            kind = common.artifact_type(workspace)
        script_name = {"pptx": "build_deck.py", "docx": "build_docx.py", "xlsx": "build_xlsx.py"}.get(kind)
        if not script_name:
            raise ValueError(f"Unsupported artifact type: {kind}")
        script = skill_root / "scripts" / script_name
        return subprocess.run([private_python(skill_root), str(script), *arguments], env=module_env(skill_root)).returncode
    raise ValueError(f"Unsupported command: {command}")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    package = commands.add_parser("pack", help="Create a standalone office-agent/ ZIP; no installed dependencies or local state.")
    package.add_argument("--out", required=True)
    installer = commands.add_parser("install", help="Install files to a verified client path, or any host's explicit --skills-dir.")
    installer.add_argument("--client", default="generic", help="codex, claude, cursor, gemini, opencode, zcode, trae, qoder, codebuddy, generic, or another host with --skills-dir")
    installer.add_argument("--scope", choices=("project", "user"), default="project")
    installer.add_argument("--project", help="Project root; defaults to the current directory for project scope.")
    installer.add_argument("--skills-dir", help="Explicit parent skills directory; office-agent is appended.")
    installer.add_argument("--with-deps", action="store_true", help="Create a private .venv and local node_modules; requires network access and npm.")
    installer.add_argument("--force", action="store_true", help="Explicitly replace an existing different skill; failures restore the previous directory.")
    diagnostic = commands.add_parser("doctor", help="Read-only dependency, renderer and actual CJK font checks.")
    diagnostic.add_argument("--json", action="store_true")
    for command, description in (("build", "Build a PPTX, DOCX or XLSX workspace."),
                                 ("init", "Create a portable editable workspace."),
                                 ("ingest", "Normalize a DOCX or XLSX source into a workspace."),
                                 ("validate", "Validate a generated DOCX or XLSX artifact."),
                                 ("memory", "Read and update local, reversible preference memory.")):
        delegated = commands.add_parser(command, help=description, add_help=False)
        delegated.add_argument("arguments", nargs=argparse.REMAINDER)
    args, unknown = parser.parse_known_args(argv)
    if unknown and args.command not in {"build", "init", "ingest", "validate", "memory"}:
        parser.error("unrecognized arguments: " + " ".join(unknown))
    try:
        if args.command == "pack":
            print(pack(args.out))
        elif args.command == "install":
            if args.project and args.scope == "user":
                raise ValueError("--project applies only to --scope project.")
            target = installation_target(args.client, args.scope, args.project, args.skills_dir)
            print(install(target, args.with_deps, args.force))
        elif args.command == "doctor":
            result = doctor()
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                for name, check in result["checks"].items():
                    print(f"{'OK' if check['ok'] else 'MISSING'} {name}: {check['detail']}")
                    if check["fix"]:
                        print(f"  Fix: {check['fix']}")
                print(result["verification_scope"])
            return 0 if result["ok"] else 1
        else:
            return delegate(args.command, argv[1:])
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"office-agent: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
