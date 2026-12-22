import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "timbre"
ENTRY_POINTS = {"app.py", "__main__.py"}
OUTSIDE_CHAT = sorted(
    path
    for path in PACKAGE.rglob("*.py")
    if "chat" not in path.relative_to(PACKAGE).parts and path.name not in ENTRY_POINTS
)


def imported_modules(path: Path) -> set[str]:
    modules = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
            modules.update(f"{node.module}.{alias.name}" for alias in node.names)
    return modules


def relative(path: Path) -> str:
    return str(path.relative_to(PACKAGE))


@pytest.mark.parametrize("path", OUTSIDE_CHAT, ids=relative)
def test_only_the_entry_point_imports_chat(path):
    assert [name for name in imported_modules(path) if name.startswith("timbre.chat")] == []


@pytest.mark.parametrize("path", sorted((PACKAGE / "settings").glob("*.py")), ids=relative)
def test_settings_do_not_load_the_file_writers(path):
    assert "timbre.export.files" not in imported_modules(path)
