"""Keep mocked app logs and control files away from a real live session."""
import os
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path


@contextmanager
def isolated_runtime_workspace():
    previous = os.getcwd()
    root = (Path(__file__).resolve().parents[1]/'artifacts/test-runtime').resolve()
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as temporary:
        if not Path(temporary).resolve().is_relative_to(root):
            raise RuntimeError('Temporary test directory escaped the workspace')
        os.chdir(temporary)
        try:
            yield
        finally:
            os.chdir(previous)
