import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "panan" / "scripts"))
sys.dont_write_bytecode = True

import verificar_atualizacao as checker


def blob_sha(content):
    prefix = f"blob {len(content)}\0".encode("ascii")
    return hashlib.sha1(prefix + content).hexdigest()


def tree(files, pointer="a" * 40, name="panan"):
    return {
        "truncated": False,
        "tree": [
            {"path": name, "type": "tree", "mode": "040000", "sha": pointer},
            *[
                {
                    "path": f"{name}/{p}",
                    "type": "blob",
                    "mode": "100644",
                    "sha": blob_sha(content),
                }
                for p, content in files.items()
            ],
        ],
    }


class VerificarAtualizacaoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.agent = self.home / ".agents"
        self.root = self.agent / "skills" / "panan"
        self.root.mkdir(parents=True)
        self.markdown = b"# Panan\n"
        (self.root / "SKILL.md").write_bytes(self.markdown)
        home = patch.object(Path, "home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)

    def check_status(self, remote, expected, root=None):
        result = checker.check(root or self.root, fetch=lambda: remote)
        self.assertEqual(result["status"], expected)
        self.assertEqual(result["url"], checker.PUBLIC_URL + (root or self.root).name)

    def write_lock(self, pointer, **extra):
        info = {
            "source": "jrguedes7/panan",
            "ref": "main",
            "skillPath": "panan/SKILL.md",
            "skillFolderHash": pointer,
            **extra,
        }
        (self.agent / ".skill-lock.json").write_text(
            json.dumps({"skills": {"panan": info}}), encoding="utf-8"
        )

    def test_ignores_other_skill_and_local_runtime_cache(self):
        self.write_lock("b" * 40)
        remote = tree({"SKILL.md": self.markdown})
        remote["tree"].extend(tree({"SKILL.md": b"modificada"}, name="panan-ticket")["tree"])
        (self.root / "__pycache__").mkdir()
        (self.root / "__pycache__" / "cache.pyc").write_bytes(b"cache")
        (self.root / "metadata.json").write_bytes(b"{}")
        self.check_status(remote, "atualizada")

    def test_compares_only_skill_named_by_local_directory(self):
        companion = self.root.with_name("panan-ticket")
        companion.mkdir()
        (companion / "SKILL.md").write_bytes(b"# Ticket\n")
        remote = tree({"SKILL.md": b"# Ticket\n"}, name="panan-ticket")
        remote["tree"].extend(tree({"SKILL.md": self.markdown})["tree"])
        self.check_status(remote, "atualizada", companion)

    def test_identifies_upstream_change_and_differences_without_pointer(self):
        remote = tree({"SKILL.md": b"# Nova versao\n"})
        self.check_status(remote, "diferente")
        self.write_lock("b" * 40)
        self.check_status(remote, "atualizacao_disponivel")

    def test_identifies_local_change_on_same_remote_tree(self):
        self.write_lock("a" * 40)
        self.check_status(tree({"SKILL.md": b"# Outra revisao\n"}), "alteracao_local")

    def test_wrong_ref_or_source_does_not_supply_a_pointer(self):
        remote = tree({"SKILL.md": b"# Outra revisao\n"})
        for mismatch in ({"ref": "test"}, {"source": "outro/panan"}, {"skillPath": "panan-ticket/SKILL.md"}):
            with self.subTest(mismatch=mismatch):
                self.write_lock("a" * 40, **mismatch)
                self.check_status(remote, "diferente")

    def test_accepts_lf_and_crlf_in_either_direction_for_text(self):
        crlf = self.markdown.replace(b"\n", b"\r\n")
        self.check_status(tree({"SKILL.md": crlf}), "atualizada")
        (self.root / "SKILL.md").write_bytes(crlf)
        self.check_status(tree({"SKILL.md": self.markdown}), "atualizada")

    def test_detects_added_removed_files_and_binary_change(self):
        self.write_lock("b" * 40)
        remote = tree({"SKILL.md": self.markdown, "script.py": b"print(1)\n"})
        self.check_status(remote, "atualizacao_disponivel")
        (self.root / "script.py").write_bytes(b"print(1)\n")
        self.check_status(tree({"SKILL.md": self.markdown}), "atualizacao_disponivel")
        (self.root / "arquivo.bin").write_bytes(b"\0\r\n")
        remote = tree({
            "SKILL.md": self.markdown,
            "script.py": b"print(1)\n",
            "arquivo.bin": b"\0\n",
        })
        self.check_status(remote, "atualizacao_disponivel")

    def test_unavailable_for_invalid_remote_metadata_or_network(self):
        for remote in (
            {"truncated": True, "tree": []},
            tree({}, name="outra-skill"),
            tree({"SKILL.md": self.markdown}, pointer="invalid"),
        ):
            with self.subTest(remote=remote):
                self.check_status(remote, "indisponivel")

        def fail():
            raise URLError("sem rede")

        self.assertEqual(checker.check(self.root, fetch=fail)["status"], "indisponivel")

    def test_does_not_follow_link_outside_skill(self):
        link = self.root / "link.md"
        link.write_bytes(b"simula um link")
        original_read = Path.read_bytes
        original_is_symlink = Path.is_symlink

        def read(path):
            self.assertNotEqual(path, link)
            return original_read(path)

        with patch.object(Path, "read_bytes", read), patch.object(
            Path, "is_symlink", lambda path: path == link or original_is_symlink(path)
        ):
            self.check_status(tree({"SKILL.md": self.markdown, "link.md": b"simula um link"}), "indisponivel")

    def test_uses_one_public_read_request(self):
        content = json.dumps(tree({"SKILL.md": self.markdown})).encode("utf-8")
        with patch.object(checker, "urlopen", return_value=io.BytesIO(content)) as urlopen:
            self.assertEqual(checker.check(self.root)["status"], "atualizada")
        urlopen.assert_called_once()
        request, = urlopen.call_args.args
        self.assertEqual(request.full_url, checker.TREE_URL)
        self.assertEqual(request.get_method(), "GET")
        self.assertIsNone(request.get_header("Authorization"))
        self.assertLessEqual(urlopen.call_args.kwargs["timeout"], 5)

    def test_both_packages_ship_identical_helper(self):
        helper = Path("scripts") / "verificar_atualizacao.py"
        self.assertEqual((ROOT / "panan" / helper).read_bytes(), (ROOT / "panan-ticket" / helper).read_bytes())
