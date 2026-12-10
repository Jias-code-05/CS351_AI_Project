import shutil
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


@contextmanager
def workspace_directory():
    """Temporary test directory using Windows-compatible default ACLs."""
    root = Path.cwd().resolve()
    path = root / f".test-{uuid4().hex}"
    path.mkdir()
    try:
        yield path
    finally:
        if path.resolve().parent != root or not path.name.startswith(".test-"):
            raise RuntimeError("refusing to remove directory outside test workspace")
        shutil.rmtree(path)
