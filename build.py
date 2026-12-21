"""Create an installable Magisk ZIP from a pinned official frp release."""
import argparse
import hashlib
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
VERSION = "0.72.1"
# GitHub release asset SHA-256, verified before opening either archive.
DIGESTS = {
    "android_arm64": "a95027c8c582a26d362350f30e1162ff314fdd15bfd41a642cda9cf24fccec43",
    "linux_amd64": "2cd1ea94ad059d457d52a74a5346fa7807ed196187405e834f5547df20ee4394",
}
FILES = ("module.prop", "customize.sh", "service.sh", "action.sh",
         "common.sh", "frpc.example.toml", "LICENSE",
         "LICENSES/AGPL-3.0-only.txt", "LICENSES/MITNC-1.0.txt")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def upstream(platform, archive=None):
    folder = f"frp_{VERSION}_{platform}"
    if archive:
        raw = archive.read_bytes()
    else:
        url = f"https://github.com/fatedier/frp/releases/download/v{VERSION}/{folder}.tar.gz"
        print(f"Fetching {url}", flush=True)
        with urllib.request.urlopen(url, timeout=60) as response:
            raw = response.read(64 * 1024 * 1024)
    if digest(raw) != DIGESTS[platform]:
        raise ValueError(f"SHA-256 mismatch for {folder}.tar.gz")
    result = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        for name in ("frpc", "LICENSE"):
            member = tar.getmember(f"{folder}/{name}")
            if not member.isfile() or not 0 < member.size <= 64 * 1024 * 1024:
                raise ValueError(f"Unexpected archive member: {name}")
            with tar.extractfile(member) as stream:
                result[name] = stream.read()
    return result


def check_example():
    # CI only. The verify subcommand validates TOML without starting a tunnel.
    with tempfile.TemporaryDirectory() as tmp:
        client = Path(tmp) / "frpc"
        client.write_bytes(upstream("linux_amd64")["frpc"])
        client.chmod(0o700)
        subprocess.run([client, "verify", "-c", ROOT / "frpc.example.toml"],
                       check=True, timeout=15, cwd=tmp)


def build(archive=None, out=ROOT / "dist"):
    package = upstream("android_arm64", archive)
    client = package["frpc"]
    if client[:6] != b"\x7fELF\x02\x01" or client[18:20] != b"\xb7\x00":
        raise ValueError("Expected a 64-bit little-endian AArch64 ELF")
    files = {name: (ROOT / name).read_bytes() for name in FILES}
    if any(b"\r" in data for data in files.values()):
        raise ValueError("Use LF line endings for all module files")
    props = dict(line.split("=", 1) for line in files["module.prop"].decode().splitlines())
    if props["id"] != "andfrp" or not props["versionCode"].isdigit():
        raise ValueError("Unexpected module identity or version")
    files["frpc"] = client
    files["LICENSE.frp"] = package["LICENSE"]
    files["SHA256SUMS"] = "".join(
        f"{digest(data)}  {name}\n" for name, data in sorted(files.items())
    ).encode()
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"andfrp-{props['version']}-arm64.zip"
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        target = Path(tmp) / path.name
        with zipfile.ZipFile(target, "w") as z:
            for name, data in sorted(files.items()):
                entry = zipfile.ZipInfo(name)  # fixed timestamp, path and modes
                entry.create_system = 3
                entry.external_attr = (0o100755 if name in ("frpc", "service.sh", "action.sh")
                                       else 0o100644) << 16
                z.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        with zipfile.ZipFile(target) as z:
            if z.testzip() is not None or set(z.namelist()) != set(files):
                raise ValueError("Broken module ZIP")
        target.replace(path)
    line = f"{digest(path.read_bytes())}  {path.name}\n"
    path.with_suffix(".zip.sha256").write_bytes(line.encode("ascii"))
    print(line, end="")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Offline Android ARM64 release tar.gz")
    parser.add_argument("--check-example", action="store_true",
                        help="Additionally verify the example on Linux x86-64 (downloads frpc)")
    args = parser.parse_args()
    if args.check_example:
        check_example()
    build(args.archive)
