from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {
    ".css", ".html", ".iss", ".js", ".json", ".md", ".mjs", ".ps1",
    ".py", ".svg", ".toml", ".ts", ".tsx", ".txt", ".xml", ".yaml", ".yml",
}
IGNORED_PARTS = {
    ".artifacts", ".git", ".venv", ".venv-security", "workspaces", "node_modules", "dist", "bin", "obj", "output", "tmp",
    "__pycache__", ".superpowers",
}
ALLOWED_COMPATIBILITY_FILES = {
    Path("core/legacy_compat.py"),
    Path("frontend/public/legacy-theme-bootstrap.js"),
    Path("frontend/scripts/legacy-compat-contract.mjs"),
    Path("frontend/src/config/legacyCompatibility.ts"),
    Path("tests/test_legacy_compat.py"),
    Path("tests/test_savannaz_contracts.py"),
}
FORMER_NAMES = ("".join(("du", "et")), " ".join(("rpa", "control", "room")))


def test_legacy_brand_is_confined_to_the_compatibility_boundary() -> None:
    residues: list[str] = []

    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        relative = path.relative_to(ROOT)
        if any(part in IGNORED_PARTS for part in relative.parts):
            continue
        if relative.parts[:2] == ("docs", "superpowers"):
            continue
        if relative in ALLOWED_COMPATIBILITY_FILES:
            continue

        if any(name in path.name.lower() for name in FORMER_NAMES):
            residues.append(f"nome: {relative.as_posix()}")
            continue

        contents = path.read_text(encoding="utf-8", errors="ignore")
        if any(name in contents.lower() for name in FORMER_NAMES):
            residues.append(f"conteudo: {relative.as_posix()}")

    assert residues == [], "Identidade legada fora do adaptador:\n" + "\n".join(residues)
