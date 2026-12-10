"""Compara os arquivos da skill com a árvore pública na branch principal."""

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path, PurePosixPath
from urllib.request import Request, urlopen


SOURCE = "jrguedes7/panan"
REF = "main"
PUBLIC_URL = f"https://github.com/{SOURCE}/tree/{REF}/"
TREE_URL = f"https://api.github.com/repos/{SOURCE}/git/trees/{REF}?recursive=1"
SKILLS = {"panan", "panan-ticket"}
CACHE_SECONDS = 24 * 60 * 60
DISABLE = "PANAN_VERIFICAR_ATUALIZACAO"
OFF_VALUES = {"0", "false", "off", "nao", "não"}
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


def cache_file():
    base = os.environ.get("LOCALAPPDATA" if os.name == "nt" else "XDG_CACHE_HOME")
    folder = Path(base) if base else Path.home() / ".cache"
    return folder / "panan" / "arvore-publicada.json"


def complete_tree(payload):
    return (isinstance(payload, dict) and payload.get("truncated") is False
            and isinstance(payload.get("tree"), list))


def write_cache(path, payload):
    temporary = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".panan-", dir=str(path.parent))
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream)
        os.replace(temporary, path)
    except OSError:
        if temporary is not None:
            try:
                Path(temporary).unlink(missing_ok=True)
            except OSError:
                pass


def cached_tree(fetch=fetch_tree, cache=None, now=time.time, *, refresh=False):
    """Reaproveita por um dia a árvore pública já lida. Sem cache válido, consulta o GitHub."""
    cache = cache or cache_file()
    moment = now()
    if not refresh:
        try:
            stored = json.loads(cache.read_text(encoding="utf-8"))
            age = moment - stored["fetched_at"]
            if stored["url"] == TREE_URL and 0 <= age < CACHE_SECONDS and complete_tree(stored["tree"]):
                return stored["tree"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    payload = fetch()
    if complete_tree(payload):
        write_cache(cache, {"url": TREE_URL, "fetched_at": moment, "tree": payload})
    return payload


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


def local_fingerprint(root):
    """Identifica os arquivos e o ponteiro de origem usados para classificar a diferença."""
    pointer = installed_pointer(root) or ""
    digest = hashlib.sha256(pointer.encode("ascii") + b"\0")
    for name, path in sorted(local_files(root, root)):
        digest.update(name.encode("utf-8") + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def confirmed_difference(marker, comparison):
    try:
        return json.loads(marker.read_text(encoding="utf-8")) == comparison
    except (OSError, ValueError):
        return False


def main(root=None):
    root = root or Path(__file__).resolve().parent.parent
    if os.environ.get(DISABLE, "").strip().lower() in OFF_VALUES:
        return {"status": "desativada", "url": PUBLIC_URL + root.name}

    cache = cache_file()
    requested = False
    tree = None
    divergent = ("atualizacao_disponivel", "alteracao_local", "diferente")

    def fetch():
        nonlocal requested
        requested = True
        return fetch_tree()

    def load_tree(refresh=False):
        nonlocal tree
        tree = cached_tree(fetch, cache, refresh=refresh)
        return tree

    result = check(root, fetch=load_tree)
    if result["status"] not in divergent:
        return result

    try:
        root = root.resolve()
        fingerprint = local_fingerprint(root)
    except (OSError, RuntimeError, ValueError):
        return {"status": "indisponivel", "url": result["url"]}

    # Uma confirmação de outra skill não deve sobrescrever a desta nem a árvore em cache.
    marker = cache.with_name(f"{cache.stem}-{root.name}.json")

    def comparison():
        remote_sha, _ = remote_manifest(tree, root.name)
        return {"url": TREE_URL, "tree": remote_sha, "local": fingerprint}

    if not requested and not confirmed_difference(marker, comparison()):
        # Uma instalação recente pode ser mais nova que a árvore ainda válida no cache.
        result = check(root, fetch=lambda: load_tree(refresh=True))
    if requested and result["status"] in divergent:
        write_cache(marker, comparison())
    return result


if __name__ == "__main__":
    print(json.dumps(main()))
