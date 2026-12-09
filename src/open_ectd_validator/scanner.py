"""Filesystem inspection helpers."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class SubmissionInventory:
    root: Path
    files: tuple[Path, ...]
    directories: tuple[Path, ...]

    @property
    def xml_files(self) -> tuple[Path, ...]:
        return tuple(path for path in self.files if path.suffix.lower() == ".xml")


def scan_submission(root: str | Path) -> SubmissionInventory:
    """Inventory files beneath *root* without modifying the submission.

    Symbolic links are not followed. Paths returned are absolute paths.
    """
    root_path = Path(root).expanduser().resolve()
    if not root_path.exists():
        raise FileNotFoundError(f"Submission folder does not exist: {root_path}")
    if not root_path.is_dir():
        raise NotADirectoryError(f"Submission path is not a directory: {root_path}")

    files: list[Path] = []
    directories: list[Path] = []

    for path in root_path.rglob("*"):
        if path.is_symlink():
            continue
        if path.is_dir():
            directories.append(path)
        elif path.is_file():
            files.append(path)

    return SubmissionInventory(
        root=root_path,
        files=tuple(sorted(files)),
        directories=tuple(sorted(directories)),
    )
