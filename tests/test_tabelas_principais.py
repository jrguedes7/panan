import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


MAPA = Path(__file__).resolve().parents[1] / "panan" / "scripts" / "mapa.py"


def table(*targets):
    return {
        "columns": {"id": {"type": "integer", "nullable": False, "default": None}},
        "primary_key": ["id"],
        "unique_keys": {},
        "foreign_keys": {
            f"fk_{index}": {"target": target, "columns": ["id"], "target_columns": ["id"]}
            for index, target in enumerate(targets)
        },
        "indexes": {},
        "checks": {},
    }


def named_catalog(complete=True):
    return {
        "format": 1,
        "complete": complete,
        "scope": {
            "project": "teste", "environment": "local", "engine": "postgresql",
            "instance": "sintetica", "database": "loja", "schemas": ["core"],
            "visibility": "teste",
        },
        "tables": {
            "core.pedido": table("core.cliente", "core.cliente", "core.uf"),
            "core.cliente": table("core.pedido", "core.uf", "core.cliente"),
            "core.uf": table(),
            "core.fatura": table("core.cliente"),
            "core.item": table("core.pedido"),
            "core.z_pais": table(),
            "core.cidade": table("core.z_pais"),
            "core.estado": table("core.z_pais"),
            "core.regiao": table("core.z_pais"),
            "core.isolada": table("core.isolada", "outro.auxiliar"),
        },
    }


class TabelasPrincipaisTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)

    def write_catalog(self, data):
        path = self.root / "catalog.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def run_mapa(self, *args):
        return subprocess.run(
            [sys.executable, "-X", "utf8", str(MAPA), *map(str, args)],
            cwd=self.root, capture_output=True, encoding="utf-8", timeout=15,
        )

    def read_ranking(self, source, *args):
        result = self.run_mapa("principais", source, *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_rank_counts_distinct_neighbors_and_orders_ties(self):
        source = self.write_catalog(named_catalog())
        ranking = self.read_ranking(source)

        self.assertEqual(ranking, {
            "complete": True,
            "tables": [
                {"name": "core.z_pais", "degree": 3, "incoming": 3, "outgoing": 0},
                {"name": "core.cliente", "degree": 3, "incoming": 2, "outgoing": 2},
                {"name": "core.pedido", "degree": 3, "incoming": 2, "outgoing": 2},
                {"name": "core.uf", "degree": 2, "incoming": 2, "outgoing": 0},
                {"name": "core.cidade", "degree": 1, "incoming": 0, "outgoing": 1},
                {"name": "core.estado", "degree": 1, "incoming": 0, "outgoing": 1},
                {"name": "core.fatura", "degree": 1, "incoming": 0, "outgoing": 1},
                {"name": "core.item", "degree": 1, "incoming": 0, "outgoing": 1},
            ],
        })

    def test_ranking_can_show_all_linked_tables_but_never_isolated_ones(self):
        source = self.write_catalog(named_catalog())
        ranking = self.read_ranking(source, "--limite", 20)["tables"]

        self.assertEqual(len(ranking), 9)
        self.assertEqual(ranking[-1]["name"], "core.regiao")

    def test_partial_revision_is_indicated_and_remains_read_only(self):
        source = self.write_catalog(named_catalog(complete=False))
        original = source.read_bytes()
        ranking = self.read_ranking(self.root, "--limite", 1)

        self.assertEqual(ranking, {
            "complete": False,
            "tables": [{"name": "core.z_pais", "degree": 3, "incoming": 3, "outgoing": 0}],
        })
        self.assertEqual(list(self.root.iterdir()), [source])
        self.assertEqual(source.read_bytes(), original)

    def test_negative_limit_is_rejected(self):
        source = self.write_catalog(named_catalog())
        result = self.run_mapa("principais", source, "--limite", -1)

        self.assertNotEqual(result.returncode, 0)

    def test_html_and_direct_listing_use_the_same_default_ranking(self):
        source = self.write_catalog(named_catalog())
        ranking = self.read_ranking(source)
        output = self.root / "rede.html"
        result = self.run_mapa("html", source, "--saida", output)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        document = output.read_text(encoding="utf-8")
        payload = re.search(r'<script\b[^>]*\btype="application/json"[^>]*>(.*?)</script>',
                            document, flags=re.DOTALL)
        self.assertIsNotNone(payload)
        self.assertEqual(json.loads(payload[1])["highlights"], ranking["tables"])


if __name__ == "__main__":
    unittest.main()
