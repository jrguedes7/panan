"""Compara os arquivos da skill com a árvore pública na branch principal."""

import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from urllib.request import Request, urlopen


SOURCE = "jrguedes7/panan"
REF = "main"
PUBLIC_URL = f"https://github.com/{SOURCE}/tree/{REF}/"
TREE_URL = f"https://api.github.com/repos/{SOURCE}/git/trees/{REF}?recursive=1"
SKILLS = {"panan", "panan-ticket"}
IGNORED = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
           ".DS_Store", "Thumbs.db", "metadata.json"}


def is_ignored(name):
    return name in IGNORED or name.endswith((".pyc", ".pyo"))


def is_sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def fetch_tree():
    request = Request(TREE_URL, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "panan-update-check",
    })
    with urlopen(request, timeout=5) as response:
        return json.load(response)


def remote_manifest(payload, skill):
    if (not isinstance(payload, dict) or payload.get("truncated") is not False
            or not isinstance(payload.get("tree"), list)):
        raise ValueError("Árvore incompleta")
    sha = None
    blobs = {}
    prefix = f"{skill}/"
    for entry in payload["tree"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise ValueError("Caminho remoto inválido")
        path = entry["path"]
        if path == skill:
            if (sha is not None or entry.get("type") != "tree"
                    or entry.get("mode") != "040000" or not is_sha(entry.get("sha"))):
                raise ValueError("Pasta remota inválida")
            sha = entry["sha"]
        elif path.startswith(prefix):
            relative = path[len(prefix):]
            parts = PurePosixPath(relative).parts
            if not parts or ".." in parts or "/".join(parts) != relative:
                raise ValueError("Caminho inválido na skill remota")
            if any(is_ignored(part) for part in parts):
                continue
            if entry.get("type") == "tree":
                if entry.get("mode") != "040000" or not is_sha(entry.get("sha")):
                    raise ValueError("Subpasta remota inválida")
                continue
            if (entry.get("type") != "blob" or entry.get("mode") not in ("100644", "100755")
                    or not is_sha(entry.get("sha")) or relative in blobs):
                raise ValueError("Arquivo remoto inválido ou não regular")
            blobs[relative] = entry["sha"]
    if sha is None or "SKILL.md" not in blobs:
        raise ValueError("Skill ausente na árvore")
    return sha, blobs


def local_files(root, folder):
    for path in folder.iterdir():
        if is_ignored(path.name):
            continue
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("Link no diretório da skill")
        if path.is_dir():
            yield from local_files(root, path)
        elif path.is_file():
            yield path.relative_to(root).as_posix(), path
        else:
            raise ValueError("Arquivo local não regular")


def blob_sha(content):
    prefix = f"blob {len(content)}\0".encode("ascii")
    return hashlib.sha1(prefix + content).hexdigest()


def blob_matches(path, expected):
    content = path.read_bytes()
    if blob_sha(content) == expected:
        return True
    if b"\0" not in content and b"\n" in content:
        try:
            content.decode("utf-8")
        except UnicodeDecodeError:
            return False
        lf = content.replace(b"\r\n", b"\n")
        return expected in (blob_sha(lf), blob_sha(lf.replace(b"\n", b"\r\n")))
    return False


def installed_pointer(root):
    agents_dir = root.parent.parent
    if root.parent.name != "skills" or agents_dir != (Path.home() / ".agents").resolve():
        return None
    path = agents_dir / ".skill-lock.json"
    try:
        if path.is_symlink() or path.resolve() != path:
            return None
        lock = json.loads(path.read_text(encoding="utf-8"))
        entry = lock["skills"][root.name]
    except (OSError, ValueError, TypeError, KeyError):
        return None
    if (isinstance(entry, dict) and entry.get("source") == SOURCE
            and entry.get("ref") == REF and entry.get("skillPath") == f"{root.name}/SKILL.md"
            and is_sha(entry.get("skillFolderHash"))):
        return entry["skillFolderHash"]
    return None


def check(root, fetch=fetch_tree):
    result = {"status": "indisponivel", "url": PUBLIC_URL}
    try:
        root = root.resolve()
        if root.name not in SKILLS:
            return result
        result["url"] += root.name
        remote_sha, remotes = remote_manifest(fetch(), root.name)
        locals_by_path = dict(local_files(root, root))
        if (locals_by_path.keys() == remotes.keys()
                and all(blob_matches(path, remotes[name]) for name, path in locals_by_path.items())):
            result["status"] = "atualizada"
        else:
            pointer = installed_pointer(root)
            if pointer is None:
                result["status"] = "diferente"
            elif pointer == remote_sha:
                result["status"] = "alteracao_local"
            else:
                result["status"] = "atualizacao_disponivel"
    except (OSError, RuntimeError, ValueError):
        pass
    return result


if __name__ == "__main__":
    print(json.dumps(check(Path(__file__).parent.parent)))
