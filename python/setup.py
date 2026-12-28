"""Tag the wheel for Linux x86-64: it carries a compiled Blood library."""
from pathlib import Path

from setuptools import Distribution, setup
from setuptools.command.bdist_wheel import bdist_wheel

if not Path(__file__).with_name("blood_multipart").joinpath("_blood.abi3.so").exists():
    raise SystemExit("Run python/build.sh, which compiles the Blood library first.")


class Compiled(Distribution):
    def has_ext_modules(self):
        return True


class Wheel(bdist_wheel):
    def get_tag(self):
        return "cp311", "abi3", "linux_x86_64"


setup(distclass=Compiled, cmdclass={"bdist_wheel": Wheel})
