import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


COLLECTOR = Path(__file__).resolve().parents[1] / "panan" / "scripts" / "coletar_sqlite.py"


class SqliteOutputTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.database = self.root / "app.db"
        with closing(sqlite3.connect(self.database)) as conn:
            conn.execute("CREATE TABLE exemplo(id INTEGER PRIMARY KEY)")
            conn.commit()

    def run_collection(self, path, *options):
        return subprocess.run(
            [sys.executable, str(COLLECTOR), str(path), "--projeto", "demo",
             "--ambiente", "teste", *map(str, options)],
            capture_output=True,
        )

    def scope(self, path, *options):
        result = self.run_collection(path, *options)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)["scope"]

    def test_existing_output_is_preserved(self):
        output = self.root / "leitura.json"
        output.write_bytes(b"previous output")
        result = self.run_collection(self.database, "--saida", output)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"j\xc3\xa1 existe", result.stderr)
        self.assertEqual(output.read_bytes(), b"previous output")

    @unittest.skipIf(os.name == "nt", "o Windows não usa os bits de permissão POSIX")
    def test_output_is_readable_only_by_owner(self):
        output = self.root / "privada.json"
        result = self.run_collection(self.database, "--saida", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output.stat().st_mode & 0o077, 0)

    def test_database_is_preserved_when_requested_as_output(self):
        original = self.database.read_bytes()
        alias = self.root / ".." / self.root.name / self.database.name
        result = self.run_collection(self.database, "--saida", alias)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.database.read_bytes(), original)

    def test_default_identity_separates_same_basename_and_resolves_aliases(self):
        other = self.root / "outra" / self.database.name
        other.parent.mkdir()
        other.write_bytes(self.database.read_bytes())
        original = self.scope(self.database)
        alias = other.parent / ".." / self.database.name
        self.assertEqual(original, self.scope(alias))
        self.assertNotEqual(original, self.scope(other))
        self.assertNotIn(str(self.root), original["instance"])

    def test_explicit_identity_preserves_previous_history(self):
        scope = self.scope(self.database, "--instancia", "sqlite-local", "--banco", "logical")
        self.assertEqual(scope["instance"], "sqlite-local")
        self.assertEqual(scope["database"], "logical")
