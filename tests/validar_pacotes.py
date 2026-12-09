"""Confere metadados, links locais e arquivos entregues pelas duas skills."""

import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml


ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\((?:<([^>\n]+)>|([^\s)]+))(?:\s+[^)]+)?\)")


def validate_links(document, boundary):
    boundary = boundary.resolve()
    for match in LINK.finditer(document.read_text(encoding="utf-8")):
        link = urlsplit(match.group(1) or match.group(2))
        if link.scheme or link.netloc or not link.path:
            continue
        target = (document.parent / unquote(link.path)).resolve()
        try:
            target.relative_to(boundary)
        except ValueError:
            raise ValueError(f"{document}: link fora do pacote: {link.path}") from None
        if not target.exists():
            raise ValueError(f"{document}: link sem destino: {link.path}")


def validate_skill(name):
    folder = ROOT / name
    skill = folder / "SKILL.md"
    contents = skill.read_text(encoding="utf-8")
    header = re.match(r"\A---[ \t]*\n(.*?)\n---[ \t]*\n", contents, re.DOTALL)
    if not header:
        raise ValueError(f"{skill}: frontmatter YAML ausente")
    metadata = yaml.safe_load(header.group(1))
    if not isinstance(metadata, dict) or metadata.get("name") != folder.name:
        raise ValueError(f"{skill}: name deve ser {folder.name}")
    description = metadata.get("description")
    if not isinstance(description, str) or not 0 < len(description.strip()) <= 1024:
        raise ValueError(f"{skill}: description deve ter de 1 a 1024 caracteres")
    agent = folder / "agents" / "openai.yaml"
    if not isinstance(yaml.safe_load(agent.read_text(encoding="utf-8")), dict):
        raise ValueError(f"{agent}: metadados do agente inválidos")
    for document in folder.rglob("*.md"):
        validate_links(document, folder)


def validate_manual_install():
    guide = ROOT / "INSTALACAO.md"
    manifest = re.search(
        r"\$arquivos = @\(\n(.*?)\n\)", guide.read_text(encoding="utf-8"), re.DOTALL
    )
    if not manifest:
        raise ValueError("INSTALACAO.md: lista de arquivos da instalação manual ausente")
    listed = set(re.findall(r"^\s*'([^'\n]+)'\s*$", manifest.group(1), re.MULTILINE))
    folder = ROOT / "panan"
    shipped = {
        file.relative_to(folder).as_posix()
        for file in folder.rglob("*")
        if file.is_file() and "__pycache__" not in file.parts and file.suffix != ".pyc"
    }
    if listed != shipped:
        missing = sorted(shipped - listed)
        extra = sorted(listed - shipped)
        raise ValueError(f"INSTALACAO.md: arquivos ausentes {missing}, inexistentes {extra}")


def main():
    try:
        for skill in ("panan", "panan-ticket"):
            validate_skill(skill)
        for file in ("README.md", "INSTALACAO.md"):
            validate_links(ROOT / file, ROOT)
        validate_manual_install()
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(error, file=sys.stderr)
        return 1
    print("Metadados, links e arquivos instaláveis das duas skills conferidos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
