"""Distribution behavior in temporary locations; no real host settings or global installs."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".agents/skills/office-agent/scripts/office_agent.py"
spec = importlib.util.spec_from_file_location("office_agent_distribution", SCRIPT)
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


def write_payload(destination, files):
    destination.mkdir(parents=True)
    for name, data in files.items():
        file = destination / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)


def font_bytes(codepoints):
    """Minimal SFNT cmap fixture: real Unicode coverage, with no font library dependency."""
    groups = b"".join(struct.pack(">III", codepoint, codepoint, i + 1)
                      for i, codepoint in enumerate(sorted(codepoints)))
    subtable = struct.pack(">HHIII", 12, 0, 16 + len(groups), 0, len(codepoints)) + groups
    cmap = struct.pack(">HHHHI", 0, 1, 3, 10, 12) + subtable
    return struct.pack(">IHHHH", 0x10000, 1, 0, 0, 0) + struct.pack(">4sIII", b"cmap", 0, 28, len(cmap)) + cmap


class DistributionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="office distribution ")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.source = self.base / "发行源 skill"
        self.files = cli.payload()
        write_payload(self.source, self.files)

    def command(self, script, *arguments, **kwargs):
        return subprocess.run([sys.executable, "-B", str(script), *map(str, arguments)],
                              text=True, capture_output=True, **kwargs)

    def test_pack_is_standalone_and_repackable_without_checkout(self):
        archive_path = cli.pack(self.base / "输出 文件.zip", self.source)
        extracted = self.base / "独立 extracted"
        with zipfile.ZipFile(archive_path) as archive:
            self.assertEqual({Path(name).parts[0] for name in archive.namelist()}, {"office-agent"})
            archive.extractall(extracted)
        shutil.rmtree(self.source)
        standalone = extracted / "office-agent"
        repacked = self.base / "repacked.zip"
        result = self.command(standalone / "scripts/office_agent.py", "pack", "--out", repacked, cwd=self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        with zipfile.ZipFile(archive_path) as first, zipfile.ZipFile(repacked) as second:
            self.assertEqual({name: first.read(name) for name in first.namelist()},
                             {name: second.read(name) for name in second.namelist()})

    def test_package_preserves_dependency_lock_identity_and_license(self):
        package = json.loads(self.files["package.json"])
        original = json.loads((ROOT / "package.json").read_text())
        lock = json.loads(self.files["package-lock.json"])
        for key in ("name", "version", "license", "dependencies"):
            self.assertEqual(package[key], original[key])
            self.assertEqual(package[key], lock["packages"][""][key])
        self.assertNotIn("scripts", package)
        self.assertEqual(self.files["requirements.txt"], (ROOT / "requirements.txt").read_bytes())
        self.assertEqual(self.files["LICENSE"], (ROOT / "LICENSE").read_bytes())

    def test_payload_excludes_private_state_and_other_skills(self):
        for name in ("memory/private.md", "decks/client/build.js", ".verification/log.json",
                     "node_modules/dependency/index.js", "scripts/__pycache__/cached.pyc",
                     "scripts/.env", "references/.secret.md", "benchmarks/runs/private.json",
                     "other-skill/SKILL.md", ".venv/bin/python", "secret.pem"):
            file = self.source / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("PRIVATE DISTRIBUTION FIXTURE")
        archive_path = cli.pack(self.base / "filtered.zip", self.source)
        with zipfile.ZipFile(archive_path) as archive:
            self.assertEqual({name.removeprefix("office-agent/") for name in archive.namelist()}, set(self.files))
            self.assertFalse(any(b"PRIVATE DISTRIBUTION FIXTURE" in archive.read(name) for name in archive.namelist()))

    def test_pack_rejects_mismatched_lock(self):
        package = json.loads((self.source / "package.json").read_text())
        package["name"] = "different-package"
        (self.source / "package.json").write_text(json.dumps(package))
        with self.assertRaises(ValueError):
            cli.pack(self.base / "bad.zip", self.source)
        self.assertFalse((self.base / "bad.zip").exists())

    def test_unicode_external_install_and_initializer(self):
        skills = self.base / "客户 空间" / "任意宿主 skills"
        result = self.command(self.source / "scripts/office_agent.py", "install", "--client", "generic",
                              "--skills-dir", skills, cwd=self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        installed = skills / "office-agent"
        self.assertEqual(cli.installed_files(installed), self.files)
        self.assertFalse((installed / ".venv").exists())
        self.assertFalse((installed / "node_modules").exists())
        shutil.rmtree(self.source)
        workspace = self.base / "外部工作区 带空格"
        result = self.command(installed / "scripts/office_agent.py", "init", workspace,
                              "--scenario", "technical", "--title", "客户的 ‘试点’ 方案", cwd=self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(set(json.loads((workspace / "anim.json").read_text())["slides"]), {"1", "2"})
        self.assertTrue((workspace / "build.js").is_file())

    def test_unknown_host_is_open_with_explicit_directory(self):
        with self.assertRaises(ValueError):
            cli.installation_target("future-agent", project=self.base)
        with self.assertRaises(ValueError):
            cli.installation_target("generic", project=self.base)
        target = cli.installation_target("future-agent", skills_dir=self.base / "new-host")
        cli.install(target, skill_root=self.source)
        self.assertEqual(cli.installed_files(target), self.files)

    def test_verified_project_paths_and_ambiguous_trae_user(self):
        for host, directory in cli.PROJECT_DIRS.items():
            self.assertEqual(cli.installation_target(host, project=self.base), self.base / directory / "office-agent")
        with self.assertRaises(ValueError):
            cli.installation_target("trae", scope="user")
        self.assertEqual(cli.installation_target("trae", scope="user", skills_dir=self.base / "区域 skills"),
                         self.base / "区域 skills/office-agent")

    def test_existing_different_skill_is_preserved_and_force_is_explicit(self):
        target = self.base / "skills/office-agent"
        target.mkdir(parents=True)
        (target / "SKILL.md").write_text("user skill")
        with self.assertRaises(ValueError):
            cli.install(target, skill_root=self.source)
        self.assertEqual((target / "SKILL.md").read_text(), "user skill")
        cli.install(target, force=True, skill_root=self.source)
        self.assertEqual(cli.installed_files(target), self.files)

    def test_identical_install_preserves_private_dependencies(self):
        target = self.base / "skills/office-agent"
        cli.install(target, skill_root=self.source)
        private = target / ".venv/local-only.txt"
        private.parent.mkdir()
        private.write_text("private dependency marker")
        cli.install(target, skill_root=self.source)
        self.assertEqual(private.read_text(), "private dependency marker")

    def test_failed_dependency_install_restores_previous_skill(self):
        target = self.base / "skills/office-agent"
        target.mkdir(parents=True)
        (target / "SKILL.md").write_text("previous customized skill")
        def fail(final_target):
            self.assertEqual(final_target, target)
            (final_target / "partial.txt").write_text("incomplete dependencies")
            raise subprocess.CalledProcessError(1, "dependency-install")
        with patch.object(cli, "install_dependencies", side_effect=fail):
            with self.assertRaises(subprocess.CalledProcessError):
                cli.install(target, with_deps=True, force=True, skill_root=self.source)
        self.assertEqual({p.name for p in target.iterdir()}, {"SKILL.md"})
        self.assertEqual((target / "SKILL.md").read_text(), "previous customized skill")
        self.assertEqual({p.name for p in target.parent.iterdir()}, {"office-agent"})

    def test_failed_new_dependency_install_leaves_no_partial_skill(self):
        target = self.base / "skills/office-agent"
        with patch.object(cli, "install_dependencies", side_effect=ValueError("npm unavailable")):
            with self.assertRaises(ValueError):
                cli.install(target, with_deps=True, skill_root=self.source)
        self.assertFalse(target.exists())
        self.assertEqual(list(target.parent.iterdir()), [])

    @unittest.skipIf(os.name == "nt", "Symlink permission differs on Windows; needs native acceptance.")
    def test_target_and_parent_symlinks_cannot_redirect_overwrite(self):
        outside = self.base / "unrelated"
        outside.mkdir()
        (outside / "precious.txt").write_text("untouched")
        linked = self.base / "linked-skills"
        linked.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            cli.install(linked / "office-agent", force=True, skill_root=self.source)
        direct = self.base / "office-agent"
        direct.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            cli.install(direct, force=True, skill_root=self.source)
        self.assertEqual({p.name for p in outside.iterdir()}, {"precious.txt"})

    def test_cjk_check_inspects_glyph_coverage_and_ppt_font_dir(self):
        fonts = self.base / "font fixtures"
        fonts.mkdir()
        latin = fonts / "NotoSansCJK-LatinOnly.ttf"
        latin.write_bytes(font_bytes([0x41, 0x42]))
        self.assertFalse(cli.font_has_cjk(latin))
        with patch.dict(os.environ, {"PPT_FONT_DIR": str(fonts)}):
            self.assertIsNone(cli.cjk_font())
            chinese = fonts / "custom.otf"
            chinese.write_bytes(font_bytes([0x4E2D, 0x6587, 0x56FD]))
            self.assertTrue(cli.font_has_cjk(chinese))
            self.assertEqual(cli.cjk_font(), str(chinese))

    def test_doctor_missing_tools_is_json_failure_and_read_only(self):
        fonts = self.base / "empty-fonts"
        fonts.mkdir()
        before = cli.installed_files(self.source)
        env = dict(os.environ, PATH="", PPT_FONT_DIR=str(fonts))
        result = self.command(self.source / "scripts/office_agent.py", "doctor", "--json", env=env, cwd=self.base)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["ok"])
        self.assertFalse(report["render_ready"])
        for name in ("node", "pdftoppm", "cjk_font", "bash"):
            self.assertIn(name, report["missing"])
            self.assertTrue(report["checks"][name]["fix"])
        self.assertEqual(cli.installed_files(self.source), before)
        self.assertFalse(list(self.source.rglob("__pycache__")))

    def test_build_delegation_uses_own_private_python_and_skill_root(self):
        executable = self.source / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        executable.parent.mkdir(parents=True)
        executable.touch()
        with patch.object(cli.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
            result = cli.delegate("build", ["外部 workspace", "--render"], self.source)
        self.assertEqual(result, 0)
        command = run.call_args.args[0]
        self.assertEqual(command, [str(executable), str(self.source / "scripts/build_deck.py"), "外部 workspace", "--render"])
        self.assertEqual(run.call_args.kwargs["env"]["OFFICE_AGENT_SKILL_ROOT"], str(self.source))
        self.assertEqual(run.call_args.kwargs["env"]["NODE_PATH"].split(os.pathsep)[0], str(self.source / "node_modules"))


if __name__ == "__main__":
    unittest.main()
