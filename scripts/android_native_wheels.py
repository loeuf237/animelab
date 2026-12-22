"""Build the missing CPython 3.15 Android wheels with Chaquopy's toolchain.

The upstream curl_cffi ARM64 wheel is used unchanged. Never rename desktop wheels
or relax their dependency metadata to make a dependency probe appear successful.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import urlopen

CHAQUOPY_COMMIT = "1f63c93d8beaf7062fbe51888ab9235475df3bb8"
TARGET_VERSION = "3.15.0-0"


def run(*args, cwd=None):
    env = os.environ.copy()
    bin_dir = str(Path(sys.executable).resolve().parent)
    if bin_dir not in env.get("PATH", "").split(os.pathsep):
        env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")
    # wheel 0.33.6 rejects sdist files with pre-1980 mtimes (e.g. epoch 0 LICENSE)
    # unless SOURCE_DATE_EPOCH is set.
    env.setdefault("SOURCE_DATE_EPOCH", "1767225600")
    subprocess.run(args, cwd=cwd, env=env, check=True)


def build(root: Path):
    checkout = root / "build/android-native/chaquopy"
    if not checkout.exists():
        checkout.parent.mkdir(parents=True, exist_ok=True)
        run("git", "clone", "https://github.com/chaquo/chaquopy.git", str(checkout))
    run("git", "checkout", "--detach", CHAQUOPY_COMMIT, cwd=checkout)
    run("git", "restore", "server/pypi/build-wheel.py", "server/pypi/packages/cffi/meta.yaml", cwd=checkout)
    pypi = checkout / "server/pypi"
    run(sys.executable, "-m", "pip", "install", "-r", str(pypi / "requirements.txt"))
    target = checkout / f"maven/com/chaquo/python/target/{TARGET_VERSION}"
    if not target.exists():
        run("bash", "target/download-target.sh", str(target), cwd=checkout)
    ffi_dir = pypi / "dist/chaquopy-libffi"
    ffi_dir.mkdir(parents=True, exist_ok=True)
    filename = "chaquopy_libffi-3.3-3-py3-none-android_24_arm64_v8a.whl"
    with urlopen("https://chaquo.com/pypi-13.1/chaquopy-libffi/" + filename, timeout=60) as response:
        (ffi_dir / filename).write_bytes(response.read())
    recipe = pypi / "packages/cffi/meta.yaml"
    recipe.write_text(recipe.read_text().replace('version: "1.17.1"', 'version: "2.1.1"'))
    # pydantic-core requires the full CPython API, including datetime. The generic
    # legacy Rust recipe assumes abi3 and would incorrectly remove these APIs.
    tool = pypi / "build-wheel.py"
    contents = tool.read_text()
    old = '"PYO3_NO_PYTHON": "1",'
    if old not in contents:
        raise RuntimeError("Chaquopy Rust configuration changed; review the native build")
    contents = contents.replace(old, '"PYO3_CONFIG_FILE": f"{self.build_dir}/pyo3-config.txt",')
    anchor = '    def get_rust_env_vars(self, env):\n'
    if contents.count(anchor) != 1:
        raise RuntimeError("Chaquopy Rust helper changed")
    contents = contents.replace(anchor, anchor + '''        Path(f"{self.build_dir}/pyo3-config.txt").write_text(
            f"implementation=CPython\\nversion={self.python}\\nshared=true\\nabi3=false\\n"
            f"lib_name=python{self.python}\\nlib_dir={self.host_env}/chaquopy/lib\\n"
            "pointer_width=64\\nbuild_flags=\\nsuppress_build_script_link_lines=false\\n")
''')
    # New target packages provide both libpython3 and libpython3.15. The legacy
    # helper attempts to create the same convenience symlink for both libraries.
    contents = contents.replace('if link_filename != filename:',
        'if link_filename != filename and not exists(f"{reqs_lib_dir}/{link_filename}"):')
    tool.write_text(contents)
    core = pypi / "packages/pydantic-core"
    core.mkdir(exist_ok=True)
    (core / "meta.yaml").write_text('''package:
  name: pydantic-core
  version: "2.50.5"
build:
  number: 0
requirements:
  build:
    - rust
''')
    for package in ("cffi", "pydantic-core"):
        run(sys.executable, "build-wheel.py", "--python", "3.15", "--abi", "arm64-v8a", package, cwd=pypi)
    output = root / "android/wheels"
    output.mkdir(parents=True, exist_ok=True)
    for package in ("cffi", "pydantic-core"):
        wheels = list((pypi / "dist" / package).glob("*cp315*arm64_v8a.whl"))
        if len(wheels) != 1:
            raise RuntimeError(f"Expected one ARM64 CPython 3.15 wheel for {package}: {wheels}")
        shutil.copy2(wheels[0], output / wheels[0].name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    build(parser.parse_args().root.resolve())
