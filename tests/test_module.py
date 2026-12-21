"""Run with plain sh or MODULE_SHELL="busybox ash". No root, network or phone."""
import hashlib
import io
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import time
import tomllib
import unittest
from unittest.mock import patch
import zipfile

import build

SHELL = shlex.split(os.environ.get("MODULE_SHELL", "sh"))
INSTALL = """
ui_print() { echo "$*"; }
abort() { echo "$*"; exit 1; }
set_perm() { chmod "$4" "$1"; }
. "$MODPATH/customize.sh"
"""
CLIENT = """#!/bin/sh
case "$1" in
  --version) echo fixture ;;
  verify)
    [ "$2" = -c ] && [ -s "$3" ] || exit 8
    echo "synthetic-secret" >&2
    ! grep -q INVALID "$3" ;;
  -c)
    [ "$2" = config/frpc.toml ] || exit 9
    echo started >> calls
    echo synthetic-secret
    /bin/sleep "${DELAY:-0}"
    exit 7 ;;
  *) exit 8 ;;
esac
"""


class ModuleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="andfrp test ")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.mod = root / "modules_update/andfrp"
        self.old = root / "modules/andfrp"
        self.mod.mkdir(parents=True)
        self.old.mkdir(parents=True)
        for p in build.FILES:
            (self.mod / p).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(build.ROOT / p, self.mod / p)
        self.cfg = self.mod / "config/frpc.toml"
        (self.mod / "frpc").write_text(CLIENT)
        (self.mod / "SHA256SUMS").write_text("".join(
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(self.mod).as_posix()}\n"
            for p in self.mod.rglob("*") if p.is_file()
        ))
        getprop = root / "getprop"
        getprop.write_text('#!/bin/sh\necho "${BOOT_STATE-1}"\n')
        getprop.chmod(0o755)
        self.env = dict(os.environ, MODPATH=str(self.mod), BOOTMODE="true", ARCH="arm64",
                        PATH=f"{root}:{os.environ['PATH']}")

    def call(self, *args, code=0, **env):
        proc = subprocess.run(SHELL + list(args), cwd=self.mod, env={**self.env, **env},
                              capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertNotIn("synthetic-secret", proc.stdout + proc.stderr)
        return proc.stdout

    def install(self, **kw):
        return self.call("-c", INSTALL, **kw)

    def status(self):
        return (self.mod / ".status").read_text()

    def test_install_is_inert_and_private(self):
        self.install()
        self.assertFalse(self.cfg.exists())
        for path in ("frpc", "config", "service.sh", "action.sh"):
            self.assertEqual((self.mod / path).stat().st_mode & 0o777, 0o700)
        self.call("service.sh")
        self.assertIn("未配置", self.status())
        self.assertIn("未配置", self.call("action.sh", code=1))
        self.assertFalse((self.mod / "calls").exists())

    def test_reject_incompatible_install_and_corruption(self):
        self.install(ARCH="x86", code=1)
        self.install(BOOTMODE="false", code=1)
        (self.mod / "frpc").write_text("changed")
        self.install(code=1)

    def test_v1_backup_only(self):
        (self.old / "frpc.toml").write_text("synthetic-secret")
        self.install()
        self.assertEqual((self.mod / "config/frpc.v1.toml").read_text(), "synthetic-secret")
        self.assertFalse(self.cfg.exists())
        self.call("service.sh")
        self.assertFalse((self.mod / "calls").exists())

    def test_update_preserves_only_settings(self):
        folder = self.old / "config"
        folder.mkdir()
        for name in ("frpc.toml", "frpc.v1.toml", "ca.pem", "other"):
            (folder / name).write_text(name)
        self.install()
        self.assertFalse((self.mod / "config/other").exists())
        for name in ("frpc.toml", "frpc.v1.toml", "ca.pem"):
            p = self.cfg.parent / name
            self.assertEqual(p.read_text(), name)
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)

    def test_reject_symlink_on_upgrade(self):
        (self.old / "frpc.toml").symlink_to(self.mod / "LICENSE")
        self.install(code=1)
        self.assertFalse(self.cfg.exists())

    def test_invalid_config_and_template_stay_offline(self):
        self.install()
        sample = (self.mod / "frpc.example.toml").read_text()
        self.assertNotIn("proxies", tomllib.loads(sample))
        for value in ("", "# only comments", sample, "INVALID"):
            self.cfg.write_text(value)
            self.call("service.sh")
            self.assertNotIn("synthetic-secret", self.status())
            self.call("action.sh", code=1)
        self.assertFalse((self.mod / "calls").exists())

    def test_disabled_and_timeout(self):
        self.install()
        self.cfg.write_text("valid")
        for name in ("remove", "disable"):
            marker = self.mod / name
            marker.touch()
            self.call("service.sh")
            marker.unlink()
        # BusyBox ash can prefer its sleep applet over PATH. Override the
        # function in this test shell only and keep the full retry count.
        self.call("-c", "sleep() { :; }; . ./service.sh", "./service.sh",
                  BOOT_STATE="", code=1)
        self.assertIn("超时", self.status())
        self.assertFalse((self.mod / "calls").exists())

    def test_exit_and_stale_pid(self):
        self.install()
        self.cfg.write_text("valid")
        self.call("service.sh", code=7)
        self.assertIn("退出码 7", self.status())
        self.assertNotIn("synthetic-secret", self.status())
        pid = self.mod / ".client.pid"
        self.assertFalse(pid.exists())
        pid.write_text(f"{os.getpid()}\n")
        self.assertIn("未运行", self.call("action.sh"))

    def test_duplicate_start(self):
        self.install()
        self.cfg.write_text("valid")
        with subprocess.Popen(SHELL + ["service.sh"], cwd=self.mod,
                              env={**self.env, "DELAY": "1"}) as process:
            for _ in range(100):
                if (self.mod / "calls").exists():
                    break
                time.sleep(0.02)
            self.assertTrue((self.mod / "calls").exists())
            self.call("service.sh")
            self.assertEqual(process.wait(timeout=4), 7)
        self.assertEqual((self.mod / "calls").read_text(), "started\n")


class BuildTests(unittest.TestCase):
    def test_archive_validation_and_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "test.tar.gz"
            elf = b"\x7fELF\x02\x01" + bytes(12) + b"\xb7\x00"
            with tarfile.open(archive, "w:gz") as tar:
                for name, data in (("frpc", elf), ("LICENSE", b"upstream")):
                    entry = tarfile.TarInfo(f"frp_{build.VERSION}_android_arm64/{name}")
                    entry.size = len(data)
                    tar.addfile(entry, io.BytesIO(data))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                build.build(archive, root)
            with patch.dict(build.DIGESTS, android_arm64=build.digest(archive.read_bytes())):
                path = build.build(archive, root)
                first = path.read_bytes()
                self.assertEqual(first, build.build(archive, root).read_bytes())
            with zipfile.ZipFile(path) as z:
                self.assertEqual(set(z.namelist()), set(build.FILES) |
                                 {"frpc", "LICENSE.frp", "SHA256SUMS"})
                self.assertEqual(z.read("LICENSE.frp"), b"upstream")
                for name in ("LICENSE", "LICENSES/AGPL-3.0-only.txt", "LICENSES/MITNC-1.0.txt"):
                    self.assertEqual(z.read(name), (build.ROOT / name).read_bytes())
                self.assertEqual(z.read("frpc"), elf)
                for name in ("system.prop", "frpc.toml", "uninstall.sh"):
                    self.assertNotIn(name, z.namelist())
                for row in z.read("SHA256SUMS").decode().splitlines():
                    checksum, name = row.split("  ")
                    self.assertEqual(build.digest(z.read(name)), checksum)
