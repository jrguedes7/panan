import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from html import unescape
from html.parser import HTMLParser
from pathlib import Path


MAPA = Path(__file__).resolve().parents[1] / "panan" / "scripts" / "mapa.py"


class HtmlDocument(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.elements = []
        self.inline_programs = []
        self.in_executable_script = False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.elements.append((tag, attrs))
        if tag == "script":
            self.in_executable_script = (attrs.get("type") or "").lower() in {
                "", "module", "text/javascript", "application/javascript",
            }

    def handle_data(self, data):
        if self.in_executable_script and data.strip():
            self.inline_programs.append(data)

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_executable_script = False


def catalog(tables):
    return {
        "format": 1,
        "complete": True,
        "scope": {
            "project": "controle-de-movimentos",
            "environment": "teste",
            "engine": "postgresql",
            "instance": "sintetica",
            "database": "movimentos",
            "schemas": ["cadastro", "financeiro", "historico"],
            "visibility": "leitor-catalogo",
        },
        "tables": tables,
    }


def table(columns, *, primary_key=("id",), foreign_keys=None):
    return {
        "columns": {
            name: {"type": data_type, "nullable": False, "default": None}
            for name, data_type in columns.items()
        },
        "primary_key": list(primary_key),
        "unique_keys": {},
        "foreign_keys": foreign_keys or {},
        "indexes": {},
        "checks": {},
    }


def movement_catalog(*, revised=False):
    columns = {
        "id": "integer",
        "agência_origem": "integer",
        "numero_origem": "integer",
        "observação_emissor": "character varying(89)" if revised else "character varying(37)",
    }
    columns["assinatura_validada" if revised else "protocolo_descartado"] = "text"
    target = "historico.ficha" if revised else "cadastro.ficha"
    target_columns = ["agencia_atual", "conta_atual"] if revised else ["agencia_antiga", "conta_antiga"]
    link_name = "movimento_codigo_atual_fk" if revised else "movimento_codigo_origem_fk"
    foreign_keys = {
        link_name: {
            "columns": ["agência_origem", "numero_origem"],
            "target": target,
            "target_columns": target_columns,
            "match": "SIMPLE",
            "on_delete": "NO ACTION",
            "on_update": "NO ACTION",
        }
    }
    extra = "financeiro.lote_validado" if revised else "financeiro.rascunho_arquivado"
    return catalog({
        "financeiro.movimento": table(columns, foreign_keys=foreign_keys),
        "cadastro.ficha": table(
            {"agencia_antiga": "integer", "conta_antiga": "integer"},
            primary_key=("agencia_antiga", "conta_antiga"),
        ),
        "historico.ficha": table(
            {"agencia_atual": "integer", "conta_atual": "integer"},
            primary_key=("agencia_atual", "conta_atual"),
        ),
        extra: table({"id": "integer"}),
    })


def decoded_source(source):
    # Accept either literal text or identifiers encoded as HTML or JavaScript text.
    source = unescape(source)
    source = re.sub(r"\\(?:u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2}))",
                    lambda match: chr(int(match[1] or match[2], 16)), source)
    return source.replace(r"\/", "/")


class MapaHtmlTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)

    def write_catalog(self, filename, data):
        path = self.workspace / filename
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def run_mapa(self, *args):
        return subprocess.run(
            [sys.executable, "-X", "utf8", str(MAPA), *map(str, args)],
            cwd=self.workspace,
            capture_output=True,
            encoding="utf-8",
            timeout=15,
        )

    def export(self, origin, output):
        result = self.run_mapa("html", origin, "--saida", output)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output.is_file(), f"Arquivo não gerado: {output}")
        return output.read_text(encoding="utf-8")

    def assert_offline_document(self, source):
        document = HtmlDocument(source)
        self.assertIn("html", [tag for tag, _ in document.elements])
        self.assertTrue(document.inline_programs,
                        "O documento precisa incluir o programa de interação, além dos dados")
        for tag, attrs in document.elements:
            references = [attrs.get("src"), attrs.get("poster")]
            if tag in {"link", "base", "image", "use"}:
                references.extend([attrs.get("href"), attrs.get("xlink:href")])
            if tag == "object":
                references.append(attrs.get("data"))
            for reference in references:
                if reference:
                    self.assertTrue(reference.strip().startswith(("#", "data:")),
                                    f"Recurso fora do HTML em <{tag}>: {reference}")
        self.assertNotRegex(source, r"(?i)@import\s+(?:url\(\s*)?[\"']?(?:https?:)?//")

    def test_catalog_exports_a_standalone_document_with_graph_data(self):
        origin = self.write_catalog("catálogo de origem.json", movement_catalog())
        original_bytes = origin.read_bytes()
        delivery = self.workspace / "entrega separada"
        delivery.mkdir()
        output = delivery / "mapa local.html"

        source = self.export(origin, output)

        self.assertEqual(list(delivery.iterdir()), [output])
        self.assertEqual(origin.read_bytes(), original_bytes)
        self.assert_offline_document(source)
        text = decoded_source(source)
        for graph_data in (
            "financeiro.movimento", "cadastro.ficha", "historico.ficha",
            "observação_emissor", "movimento_codigo_origem_fk",
            "agência_origem", "numero_origem", "agencia_antiga", "conta_antiga",
        ):
            with self.subTest(graph_data=graph_data):
                self.assertIn(graph_data, text)

    def test_revision_keeps_previous_table_column_and_link_data(self):
        initial = self.write_catalog("v1.json", movement_catalog())
        updated = self.write_catalog("v2.json", movement_catalog(revised=True))
        history = self.workspace / "historico"
        result = self.run_mapa(initial, history)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        old_changes = set(history.rglob("changes.json"))
        result = self.run_mapa(updated, history, "--permitir-reducao")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        new_changes = set(history.rglob("changes.json")) - old_changes
        self.assertEqual(len(new_changes), 1)
        revision = new_changes.pop().parent

        revision_html = decoded_source(self.export(revision, self.workspace / "revisão.html"))
        catalog_html = decoded_source(self.export(updated, self.workspace / "catálogo.html"))

        for previous_value in (
            "financeiro.rascunho_arquivado", "protocolo_descartado",
            "character varying(37)", "movimento_codigo_origem_fk",
        ):
            with self.subTest(previous_value=previous_value):
                self.assertIn(previous_value, revision_html)
                self.assertNotIn(previous_value, catalog_html)
        for current_value in (
            "financeiro.lote_validado", "assinatura_validada",
            "character varying(89)", "movimento_codigo_atual_fk",
        ):
            with self.subTest(current_value=current_value):
                self.assertIn(current_value, revision_html)
                self.assertIn(current_value, catalog_html)

    def test_catalog_identifiers_remain_text_when_they_contain_markup(self):
        column = "antes</sCrIpT><x-panan-probe>depois_ação"
        origin = self.write_catalog("nomes.json", catalog({
            "financeiro.movimento": table({"id": "integer", column: "text"}),
        }))

        source = self.export(origin, self.workspace / "nomes.html")

        self.assertIn(column, decoded_source(source))
        self.assertFalse(any(tag == "x-panan-probe" for tag, _ in HtmlDocument(source).elements))

    def test_content_policy_blocks_network_and_allows_only_the_template_program(self):
        origin = self.write_catalog("politica.json", movement_catalog())
        source = self.export(origin, self.workspace / "politica.html")
        document = HtmlDocument(source)
        policies = [attrs.get("content", "") for tag, attrs in document.elements
                    if tag == "meta" and (attrs.get("http-equiv") or "").lower()
                    == "content-security-policy"]
        self.assertEqual(len(policies), 1)
        program = "".join(document.inline_programs)
        expected = base64.b64encode(hashlib.sha256(program.encode("utf-8")).digest()).decode()
        directives = dict(part.strip().split(" ", 1) for part in policies[0].split(";"))
        self.assertEqual(directives["default-src"], "'none'")
        self.assertEqual(directives["script-src"], f"'sha256-{expected}'")
        self.assertNotIn("__PANAN_SCRIPT_HASH__", source)

    def test_sqlite_unnamed_check_expressions_stay_out_of_revision_html(self):
        fixture = movement_catalog()
        fixture["scope"]["engine"] = "sqlite"
        origin = self.write_catalog("catalog.json", fixture)
        expression = "x <> 'literal-fixture'"
        summary = "sha256:" + hashlib.sha256(json.dumps(expression).encode("utf-8")).hexdigest()[:16]
        changes = {
            "baseline": "000000000001",
            "changes": [
                {"path": ["financeiro.movimento", "checks", f"check({expression})"],
                 "change": "no_longer_visible", "before": {"definition": expression}},
                {"path": ["financeiro.movimento", "checks", f"check({summary})''"],
                 "change": "added", "after": {"definition": summary}},
                {"path": ["financeiro.movimento", "checks", "validacao_nomeada"],
                 "change": "added", "after": {"definition": expression}},
            ],
        }
        report = origin.with_name("changes.json")
        raw = json.dumps(changes)
        report.write_text(raw, encoding="utf-8")
        source = self.export(origin, self.workspace / "sem-expressao.html")
        self.assertNotIn("literal-fixture", decoded_source(source))
        embedded = re.search(r'<script type="application/json" id="catalog-data">(.*?)</script>',
                             source, re.DOTALL)
        self.assertIsNotNone(embedded)
        entries = json.loads(embedded[1])["comparison"]["changes"]
        self.assertEqual([entry["path"][2] for entry in entries],
                         [f"CHECK sem nome ({summary})", f"CHECK sem nome ({summary})''",
                          "validacao_nomeada"])
        self.assertEqual(report.read_text(encoding="utf-8"), raw)

    @unittest.skipIf(os.name == "nt", "o Windows não usa os bits de permissão POSIX")
    def test_output_is_readable_only_by_owner(self):
        origin = self.write_catalog("privado.json", movement_catalog())
        output = self.workspace / "privado.html"
        self.export(origin, output)
        self.assertEqual(output.stat().st_mode & 0o077, 0)

    def test_existing_output_is_preserved(self):
        origin = self.write_catalog("fonte.json", movement_catalog())
        output = self.workspace / "existente.html"
        previous = b"<!doctype html><title>Arquivo existente</title>"
        output.write_bytes(previous)

        result = self.run_mapa("html", origin, "--saida", output)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(output.read_bytes(), previous)


if __name__ == "__main__":
    unittest.main()
