"""Testes dos utilitários da skill panan.

Rode da raiz do projeto:  python -m pytest tests -q   (ou python -m unittest discover tests)
O teste da consulta PostgreSQL só roda com INVESTIGAR_PSQL e INVESTIGAR_PG_URL definidos.
Os testes do coletor em um servidor temporário ficam em test_catalogo_postgresql.py.
"""

import copy
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "panan" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.dont_write_bytecode = True  # não deixar __pycache__ dentro da pasta da skill

import coletar_sqlite  # noqa: E402
import mapa  # noqa: E402


def column(type_="integer", nullable=False, default=None):
    return {"type": type_, "nullable": nullable, "default": default}


def table(columns, pk=(), uniques=None, fks=None, indexes=None):
    return {"columns": columns, "primary_key": list(pk), "unique_keys": uniques or {},
            "foreign_keys": fks or {}, "indexes": indexes or {}, "checks": {}}


def fk(cols, target, refs, **extra):
    return {"columns": cols, "target": target, "target_columns": refs, **extra}


def base_catalog():
    return {
        "format": 1, "complete": True,
        "scope": {"project": "p", "environment": "teste", "engine": "postgresql",
                  "instance": "local", "database": "db", "schemas": ["public"],
                  "visibility": "leitor"},
        "tables": {
            "public.cliente": table({"id": column()}, pk=["id"]),
            "public.pedido": table(
                {"id": column(), "cliente_id": column(), "vendedor_id": column(nullable=True)},
                pk=["id"],
                fks={"pedido_cliente_fk": fk(["cliente_id"], "public.cliente", ["id"]),
                     "pedido_vendedor_fk": fk(["vendedor_id"], "public.cliente", ["id"])}),
            "public.item": table({"pedido_id": column(), "seq": column()}, pk=["pedido_id", "seq"],
                                 fks={"item_pedido_fk": fk(["pedido_id"], "public.pedido", ["id"])}),
            "public.perfil": table({"cliente_id": column()}, pk=["cliente_id"],
                                   fks={"perfil_fk": fk(["cliente_id"], "public.cliente", ["id"])}),
            "public.log": table({"x": column()}),
        },
    }


class Temp(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="investigar-ç-")
        self.tmp = Path(self._tmp.name)
        self.history = self.tmp / "historico"

    def tearDown(self):
        self._tmp.cleanup()

    def revisions(self):
        dirs = [p for p in self.history.iterdir() if p.is_dir() and not p.name.startswith(".")]
        return sorted(r.name for d in dirs for r in mapa.revisions(d))


class PublishTests(Temp):
    def test_first_publication_has_null_baseline_and_scope_in_revision(self):
        destination, warnings = mapa.publish(base_catalog(), self.history)
        self.assertEqual(destination.name, "000000000001")
        report = json.loads((destination / "changes.json").read_text(encoding="utf-8"))
        self.assertIsNone(report["baseline"])
        self.assertEqual(report["changes"], [])
        self.assertTrue((destination / "graph.mmd").is_file())
        self.assertFalse((destination.parent / "scope.json").exists())
        self.assertEqual(mapa.known_scopes(self.history)[0]["scope"], base_catalog()["scope"])
        self.assertEqual(warnings, [])

    def test_identical_reading_keeps_revision_and_records_the_date(self):
        first, _ = mapa.publish(base_catalog(), self.history)
        destination, warnings = mapa.publish(base_catalog(), self.history)
        self.assertEqual(destination, first)
        self.assertEqual(self.revisions(), ["000000000001"])
        self.assertIn("Nenhuma revisão nova", warnings[0])
        reading = json.loads((first.parent / mapa.LAST_READING).read_text(encoding="utf-8"))
        self.assertEqual(reading["revision"], "000000000001")
        self.assertFalse(reading["changed"])
        self.assertEqual(mapa.known_scopes(self.history)[0]["last_reading"], reading)

    def test_changed_reading_reports_baseline_and_records_the_date(self):
        mapa.publish(base_catalog(), self.history)
        changed = base_catalog()
        changed["tables"]["public.log"]["columns"]["y"] = column()
        destination, _ = mapa.publish(changed, self.history)
        report = json.loads((destination / "changes.json").read_text(encoding="utf-8"))
        self.assertEqual(report["baseline"], "000000000001")
        self.assertEqual([c["path"] for c in report["changes"]],
                         [["public.log", "columns", "y"]])
        reading = json.loads((destination.parent / mapa.LAST_READING).read_text(encoding="utf-8"))
        self.assertEqual(reading["revision"], "000000000002")
        self.assertTrue(reading["changed"])

    def test_definitions_are_stored_as_digests_that_still_reveal_changes(self):
        catalog = base_catalog()
        log = catalog["tables"]["public.log"]
        log["columns"]["x"]["default"] = "'padrao_visivel'"
        log["columns"]["x"]["generation"] = "upper('segredo-geracao')"
        log["ddl"] = "CREATE TABLE log (x text DEFAULT 'segredo-ddl')"
        log["checks"] = {"ck_texto": "x <> 'segredo-check'",
                         "ck_objeto": {"definition": "x <> 'segredo-objeto'", "validated": True}}
        log["triggers"] = {"tg": {"definition": "EXECUTE 'segredo-trigger'", "enabled": True}}
        log["indexes"] = {"ix": {"columns": ["x"], "predicate": "x <> 'segredo-predicado'",
                                 "sql": "CREATE INDEX ix ON log(x) WHERE x <> 'segredo-sql'"}}
        destination, _ = mapa.publish(copy.deepcopy(catalog), self.history)
        stored = (destination / "catalog.json").read_text(encoding="utf-8")
        self.assertNotIn("segredo", stored)
        self.assertIn("padrao_visivel", stored)
        saved = json.loads(stored)["tables"]["public.log"]
        self.assertTrue(saved["triggers"]["tg"]["definition"].startswith(mapa.DIGEST_PREFIX))
        self.assertTrue(saved["triggers"]["tg"]["enabled"])
        self.assertEqual(saved["indexes"]["ix"]["columns"], ["x"])

        log["triggers"]["tg"]["definition"] = "EXECUTE 'segredo-novo'"
        destination, _ = mapa.publish(catalog, self.history)
        changes = json.loads((destination / "changes.json").read_text(encoding="utf-8"))["changes"]
        self.assertEqual([c["path"] for c in changes],
                         [["public.log", "triggers", "tg", "definition"]])
        self.assertNotIn("segredo", json.dumps(changes))

    def test_plain_baseline_is_compared_through_digests(self):
        catalog = base_catalog()
        catalog["tables"]["public.log"]["ddl"] = "CREATE TABLE log (x int)"
        first, _ = mapa.publish(copy.deepcopy(catalog), self.history, keep_definitions=True)
        stored = json.loads((first / "catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["tables"]["public.log"]["ddl"], "CREATE TABLE log (x int)")
        destination, _ = mapa.publish(catalog, self.history)
        self.assertEqual(destination, first)

    def test_functional_index_terms_are_protected_without_hiding_column_names(self):
        catalog = base_catalog()
        log = catalog["tables"]["public.log"]
        log["columns"]["tenant Id"] = column()
        terms = ["x", '"tenant Id" DESC NULLS LAST', "substr(x, 1, 2) || 'literal-fixture'"]
        log["indexes"]["ix"] = {"columns": terms, "predicate": "x IS NOT NULL"}
        old, _ = mapa.publish(copy.deepcopy(catalog), self.history, keep_definitions=True)
        self.assertEqual(mapa.publish(copy.deepcopy(catalog), self.history)[0], old)

        terms[2] += " || 'outro-literal-fixture'"
        new, _ = mapa.publish(catalog, self.history)
        snapshot = json.loads((new / "catalog.json").read_text(encoding="utf-8"))
        index = snapshot["tables"]["public.log"]["indexes"]["ix"]
        self.assertEqual(index["columns"][:2], terms[:2])
        self.assertRegex(index["columns"][2], r"^sha256:[0-9a-f]{16}$")
        self.assertRegex(index["predicate"], r"^sha256:[0-9a-f]{16}$")
        report = (new / "changes.json").read_text(encoding="utf-8")
        self.assertNotIn("literal-fixture", report)
        self.assertEqual([c["path"] for c in json.loads(report)["changes"]],
                         [["public.log", "indexes", "ix", "columns"]])

    def test_plain_sql_with_digest_prefix_is_still_protected(self):
        catalog = base_catalog()
        catalog["tables"]["public.log"]["triggers"] = {
            "tg": {"definition": "sha256: BEGIN exemplo; END", "enabled": True}}
        destination, _ = mapa.publish(catalog, self.history)
        snapshot = (destination / "catalog.json").read_text(encoding="utf-8")
        self.assertNotIn("BEGIN exemplo", snapshot)

    def test_policies_partitions_and_domains_are_compared_without_their_text(self):
        catalog = base_catalog()
        catalog["tables"]["public.log"]["columns"]["x"]["domain"] = "integer CHECK (VALUE <> 483920)"
        catalog["tables"]["public.log"]["policies"] = {
            "p": {"command": "SELECT", "roles": ["public"], "definition": "USING (x = 483920)"}}
        catalog["tables"]["public.log"]["partitions"] = {
            "public.log_a": {"definition": "FOR VALUES IN (483920)"}}
        first, _ = mapa.publish(catalog, self.history)
        self.assertNotIn("483920", (first / "catalog.json").read_text(encoding="utf-8"))
        changed = copy.deepcopy(catalog)
        changed["tables"]["public.log"]["policies"]["p"]["definition"] = "USING (x = 1)"
        del changed["tables"]["public.log"]["partitions"]["public.log_a"]
        second, _ = mapa.publish(changed, self.history)  # partições podem sair na rotina do banco
        report = (second / "changes.json").read_text(encoding="utf-8")
        self.assertNotIn("483920", report)
        self.assertCountEqual([change["path"] for change in json.loads(report)["changes"]],
                              [["public.log", "policies", "p", "definition"],
                               ["public.log", "partitions", "public.log_a"]])
        changed["tables"]["public.log"]["policies"] = {}
        with self.assertRaisesRegex(mapa.Refused, "policies"):
            mapa.publish(changed, self.history)

    def test_differences_after_a_new_collector_or_server_are_flagged(self):
        old = base_catalog()
        old["server_version"] = "17.1"
        mapa.publish(old, self.history)
        new = copy.deepcopy(old)
        new["collector"] = "postgresql/2"
        new["tables"]["public.log"]["columns"]["x"]["type"] = "bigint"
        _, warnings = mapa.publish(new, self.history)
        self.assertEqual(len(warnings), 1)
        self.assertIn("O coletor mudou de não registrado para postgresql/2", warnings[0])
        newer = copy.deepcopy(new)
        newer["server_version"] = "18.0"
        _, unchanged = mapa.publish(newer, self.history)
        self.assertEqual(len(unchanged), 1)
        self.assertIn("nos objetos cobertos", unchanged[0])
        newer["tables"]["public.log"]["columns"]["x"]["type"] = "text"
        _, warnings = mapa.publish(newer, self.history)
        self.assertEqual(len(warnings), 1)
        self.assertIn("A versão do servidor mudou de 17.1 para 18.0", warnings[0])

    def test_late_reading_of_old_revision_is_not_reported_for_the_new_one(self):
        catalog = base_catalog()
        old, _ = mapa.publish(copy.deepcopy(catalog), self.history)
        catalog["tables"]["public.log"]["columns"]["nova"] = column()
        new, _ = mapa.publish(catalog, self.history)
        mapa.record_reading(old.parent, old.name, "2026-01-01T00:00:00Z", False, [])
        scope = mapa.known_scopes(self.history)[0]
        self.assertEqual(scope["latest"], str(new))
        self.assertIsNone(scope["last_reading"])

    def test_keep_definitions_does_not_rewrite_an_identical_revision(self):
        catalog = base_catalog()
        catalog["tables"]["public.log"]["ddl"] = "CREATE TABLE log (x int)"
        first, _ = mapa.publish(copy.deepcopy(catalog), self.history)
        same, warnings = mapa.publish(catalog, self.history, keep_definitions=True)
        self.assertEqual(same, first)
        self.assertTrue(any("--manter-definicoes só afeta novas revisões" in line for line in warnings))
        self.assertNotIn("CREATE TABLE", (same / "catalog.json").read_text(encoding="utf-8"))

    @unittest.skipIf(os.name == "nt", "o Windows não usa os bits de permissão POSIX")
    def test_new_history_directories_are_private(self):
        destination, _ = mapa.publish(base_catalog(), self.history)
        for folder in (self.history, destination.parent, destination):
            with self.subTest(folder=folder):
                self.assertEqual(folder.stat().st_mode & 0o077, 0)

    def test_empty_reading_is_refused_and_keeps_baseline(self):
        mapa.publish(base_catalog(), self.history)
        empty = base_catalog()
        empty["tables"] = {}
        with self.assertRaises(mapa.Refused):
            mapa.publish(empty, self.history)
        self.assertEqual(self.revisions(), ["000000000001"])

    def test_empty_first_reading_is_refused_unless_allowed(self):
        empty = base_catalog()
        empty["tables"] = {}
        with self.assertRaises(mapa.Refused):
            mapa.publish(copy.deepcopy(empty), self.history)
        destination, _ = mapa.publish(empty, self.history, allow_empty=True)
        self.assertEqual(destination.name, "000000000001")

    def test_large_disappearance_is_refused_until_confirmed(self):
        mapa.publish(base_catalog(), self.history)
        shrunk = base_catalog()
        for name in ("public.item", "public.perfil"):
            del shrunk["tables"][name]
        with self.assertRaises(mapa.Refused) as ctx:
            mapa.publish(copy.deepcopy(shrunk), self.history)
        self.assertIn("2 de 5", str(ctx.exception))
        self.assertEqual(self.revisions(), ["000000000001"])
        destination, _ = mapa.publish(shrunk, self.history, allow_shrink=True)
        report = json.loads((destination / "changes.json").read_text(encoding="utf-8"))
        self.assertEqual(report["summary"]["tables_no_longer_visible"],
                         ["public.item", "public.perfil"])

    def test_even_one_missing_table_is_refused_until_confirmed(self):
        mapa.publish(base_catalog(), self.history)
        smaller = base_catalog()
        del smaller["tables"]["public.log"]
        with self.assertRaises(mapa.Refused):
            mapa.publish(copy.deepcopy(smaller), self.history)
        self.assertEqual(self.revisions(), ["000000000001"])
        destination, _ = mapa.publish(smaller, self.history, allow_shrink=True)
        changes = json.loads((destination / "changes.json").read_text(encoding="utf-8"))["changes"]
        self.assertEqual(changes[0]["change"], "no_longer_visible")

    def test_missing_catalog_objects_are_refused_until_confirmed(self):
        initial = base_catalog()
        initial["tables"]["public.log"]["triggers"] = {"log_tg": {"definition": "SELECT 1"}}
        mapa.publish(initial, self.history)
        fewer_objects = copy.deepcopy(initial)
        fewer_objects["tables"]["public.log"]["triggers"] = {}
        del fewer_objects["tables"]["public.pedido"]["foreign_keys"]["pedido_vendedor_fk"]
        with self.assertRaises(mapa.Refused) as ctx:
            mapa.publish(copy.deepcopy(fewer_objects), self.history)
        self.assertIn("log_tg", str(ctx.exception))
        self.assertIn("pedido_vendedor_fk", str(ctx.exception))
        self.assertEqual(self.revisions(), ["000000000001"])
        destination, _ = mapa.publish(fewer_objects, self.history, allow_shrink=True)
        self.assertEqual(destination.name, "000000000002")

    def test_changed_sqlite_check_and_fk_names_derived_from_sql_are_not_losses(self):
        catalog = base_catalog()
        catalog["scope"]["engine"] = "sqlite"
        log = catalog["tables"]["public.log"]
        log["checks"] = {"check(x > 0)": {"definition": "x > 0"}, "ck_nomeado": "x < 99"}
        pedido = catalog["tables"]["public.pedido"]
        pedido["foreign_keys"] = {
            "fk(cliente_id) -> public.cliente(id)": fk(["cliente_id"], "public.cliente", ["id"])}
        mapa.publish(copy.deepcopy(catalog), self.history)

        log["checks"] = {"check(x >= 0)": {"definition": "x >= 0"}, "ck_nomeado": "x < 99"}
        pedido["foreign_keys"] = {
            "fk(cliente_id) -> public.log(x)": fk(["cliente_id"], "public.log", ["x"])}
        destination, warnings = mapa.publish(copy.deepcopy(catalog), self.history)
        self.assertEqual(destination.name, "000000000002")
        self.assertEqual(len(warnings), 2)
        self.assertIn("public.log", warnings[0])
        self.assertIn(mapa.digest("x > 0"), warnings[0])
        self.assertNotIn("x > 0", warnings[0])
        self.assertIn("public.pedido", warnings[1])
        self.assertIn("fk(cliente_id) -> public.cliente(id)", warnings[1])

        log["checks"] = {"ck_nomeado": "x < 99"}
        with self.assertRaises(mapa.Refused) as ctx:
            mapa.publish(copy.deepcopy(catalog), self.history)
        self.assertIn("checks[1 sem nome próprio]", str(ctx.exception))
        self.assertNotIn("x >= 0", str(ctx.exception))
        log["checks"] = {"check(x >= 0)": {"definition": "x >= 0"}}
        with self.assertRaises(mapa.Refused) as ctx:
            mapa.publish(catalog, self.history)
        self.assertIn("ck_nomeado", str(ctx.exception))

    def test_sqlite_generated_check_disappearance_warns_even_when_count_grows(self):
        catalog = base_catalog()
        catalog["scope"]["engine"] = "sqlite"
        log = catalog["tables"]["public.log"]
        log["checks"] = {"check(x <> 'literal-privado')": "x <> 'literal-privado'"}
        mapa.publish(catalog, self.history)

        log["checks"].update({"check(x > 0)": "x > 0"})
        _, addition_warnings = mapa.publish(catalog, self.history)
        self.assertEqual(addition_warnings, [])

        log["checks"] = {"check(x > 0)": "x > 0", "check(x < 99)": "x < 99",
                         "check(x % 2 = 0)": "x % 2 = 0"}
        destination, warnings = mapa.publish(catalog, self.history)

        self.assertEqual(destination.name, "000000000003")
        self.assertEqual(len(warnings), 1)
        self.assertIn("public.log", warnings[0])
        self.assertIn("(1 no total", warnings[0])
        self.assertIn(mapa.digest("x <> 'literal-privado'"), warnings[0])
        self.assertNotIn("literal-privado", warnings[0])

        del catalog["tables"]["public.log"]
        _, removal_warnings = mapa.publish(catalog, self.history, allow_shrink=True)
        self.assertEqual(len(removal_warnings), 1)
        self.assertIn("public.log", removal_warnings[0])
        self.assertIn("(3 no total", removal_warnings[0])
        for expression in ("x > 0", "x < 99", "x % 2 = 0"):
            self.assertIn(mapa.digest(expression), removal_warnings[0])

    def test_sqlite_generated_fk_moving_between_collections_does_not_warn(self):
        catalog = base_catalog()
        catalog["scope"]["engine"] = "sqlite"
        pedido = catalog["tables"]["public.pedido"]
        name = "fk(cliente_id) -> public.cliente(id)"
        relation = fk(["cliente_id"], "public.cliente", ["id"])
        pedido["invalid_foreign_keys"] = {name: dict(relation, problem="inválida")}
        mapa.publish(catalog, self.history)

        pedido["invalid_foreign_keys"].clear()
        pedido["foreign_keys"][name] = relation
        destination, warnings = mapa.publish(catalog, self.history)

        self.assertEqual(destination.name, "000000000002")
        self.assertEqual(warnings, [])

    def test_sqlite_removed_table_warning_lists_ten_checks_but_preserves_full_diff(self):
        catalog = base_catalog()
        catalog["scope"]["engine"] = "sqlite"
        expressions = [f"x > {number}" for number in range(12)]
        catalog["tables"]["public.log"]["checks"] = {
            f"check({expression})": expression for expression in expressions
        }
        mapa.publish(catalog, self.history)

        del catalog["tables"]["public.log"]
        destination, warnings = mapa.publish(catalog, self.history, allow_shrink=True)

        names = sorted(f"check({mapa.digest(expression)})" for expression in expressions)
        sample = ", ".join(repr(name) for name in names[:10])
        self.assertEqual(len(warnings), 1)
        self.assertIn(f"(12 no total, {sample} ...)", warnings[0])
        for omitted in names[10:]:
            self.assertNotIn(omitted, warnings[0])

        report = json.loads((destination / "changes.json").read_text(encoding="utf-8"))
        self.assertEqual(len(report["changes"]), 1)
        removed = report["changes"][0]
        self.assertEqual(removed["path"], ["public.log"])
        self.assertEqual(removed["change"], "no_longer_visible")
        self.assertEqual(sorted(removed["before"]["checks"]), names)

    def test_derived_names_are_only_relaxed_for_sqlite(self):
        catalog = base_catalog()
        catalog["tables"]["public.log"]["checks"] = {"check(x > 0)": "x > 0"}
        mapa.publish(copy.deepcopy(catalog), self.history)
        catalog["tables"]["public.log"]["checks"] = {"check(x >= 0)": "x >= 0"}
        with self.assertRaises(mapa.Refused):
            mapa.publish(catalog, self.history)

    def test_sqlite_named_check_that_looks_generated_still_blocks_a_loss(self):
        catalog = base_catalog()
        catalog["scope"]["engine"] = "sqlite"
        log = catalog["tables"]["public.log"]
        log["checks"] = {"check(x > 0)": {"definition": "x > 1"}}
        first, _ = mapa.publish(copy.deepcopy(catalog), self.history)
        for expression in ("x > 0", "x > 1"):
            with self.subTest(expression=expression):
                log["checks"] = {f"check({expression})": {"definition": expression}}
                with self.assertRaisesRegex(mapa.Refused, r"check\(x > 0\)"):
                    mapa.publish(catalog, self.history)
        self.assertEqual(self.revisions(), [first.name])

    def test_optional_object_field_can_disappear_without_losing_object(self):
        catalog = base_catalog()
        item_fk = catalog["tables"]["public.item"]["foreign_keys"]["item_pedido_fk"]
        item_fk["validated"] = True
        mapa.publish(catalog, self.history)
        del item_fk["validated"]
        destination, _ = mapa.publish(catalog, self.history)
        self.assertEqual(destination.name, "000000000002")

    def test_possible_rename_is_flagged(self):
        mapa.publish(base_catalog(), self.history)
        renamed = base_catalog()
        renamed["tables"]["public.registro"] = renamed["tables"].pop("public.log")
        destination, _ = mapa.publish(renamed, self.history, allow_shrink=True)
        summary = json.loads((destination / "changes.json").read_text(encoding="utf-8"))["summary"]
        self.assertEqual(summary["possible_renames"],
                         [{"before": "public.log", "after": "public.registro"}])

    def test_similar_scope_with_other_identity_warns(self):
        mapa.publish(base_catalog(), self.history)
        other = base_catalog()
        other["scope"]["visibility"] = "leitor-catalogo"
        _, warnings = mapa.publish(other, self.history)
        self.assertEqual(len(warnings), 1)
        self.assertIn("visibility", warnings[0])

    def test_scopes_command_lists_histories(self):
        mapa.publish(base_catalog(), self.history)
        scopes = mapa.known_scopes(self.history)
        self.assertEqual(len(scopes), 1)
        self.assertEqual(scopes[0]["revisions"], 1)
        self.assertEqual(scopes[0]["scope"]["database"], "db")

    def test_scope_is_read_even_when_legacy_marker_is_corrupt(self):
        destination, _ = mapa.publish(base_catalog(), self.history)
        (destination.parent / "scope.json").write_text("parcial", encoding="utf-8")
        self.assertEqual(mapa.known_scopes(self.history)[0]["scope"]["project"], "p")

    def test_revision_race_is_refused_without_overwrite(self):
        mapa.publish(base_catalog(), self.history)
        real_rename = os.rename

        def rival_first(src, dst):
            Path(dst).mkdir()
            (Path(dst) / "catalog.json").write_text("rival", encoding="utf-8")
            return real_rename(src, dst)

        changed = base_catalog()
        changed["tables"]["public.log"]["columns"]["y"] = column()
        with mock.patch.object(mapa.os, "rename", side_effect=rival_first):
            with self.assertRaises(mapa.Refused):
                mapa.publish(changed, self.history)
        rival = next(self.history.iterdir()) / "000000000002" / "catalog.json"
        self.assertEqual(rival.read_text(encoding="utf-8"), "rival")
        leftovers = [p for p in next(self.history.iterdir()).iterdir() if p.name.startswith(".")]
        self.assertEqual(leftovers, [])

    def test_publication_preserves_other_stage_directories(self):
        destination, _ = mapa.publish(base_catalog(), self.history)
        stale = destination.parent / ".stage-antigo"
        stale.mkdir()
        old = time.time() - 7200
        os.utime(stale, (old, old))
        fresh = destination.parent / ".stage-recente"
        fresh.mkdir()
        changed = base_catalog()
        changed["tables"]["public.log"]["columns"]["y"] = column()
        self.assertEqual(mapa.publish(changed, self.history)[0].name, "000000000002")
        self.assertEqual(sorted(p.name for p in destination.parent.glob(".stage-*")),
                         [stale.name, fresh.name])


class ValidationTests(unittest.TestCase):
    def refused(self, catalog, fragment):
        with self.assertRaises(ValueError) as ctx:
            mapa.validate(catalog)
        self.assertIn(fragment, str(ctx.exception))

    def test_missing_format_names_the_field(self):
        catalog = base_catalog()
        del catalog["format"]
        self.refused(catalog, "catálogo.format")

    def test_boolean_is_not_format_one(self):
        catalog = base_catalog()
        catalog["format"] = True
        self.refused(catalog, "Formato não suportado")

    def test_partial_reading_is_refused(self):
        catalog = base_catalog()
        catalog["complete"] = False
        self.refused(catalog, "leitura completa")

    def test_missing_column_default_names_the_column(self):
        catalog = base_catalog()
        del catalog["tables"]["public.cliente"]["columns"]["id"]["default"]
        self.refused(catalog, "columns['id'].default")

    def test_primary_key_must_be_a_list(self):
        catalog = base_catalog()
        catalog["tables"]["public.cliente"]["primary_key"] = "id"
        self.refused(catalog, "primary_key")

    def test_fk_pairs_must_match(self):
        catalog = base_catalog()
        catalog["tables"]["public.item"]["foreign_keys"]["item_pedido_fk"]["target_columns"] = []
        self.refused(catalog, "target_columns")

    def test_fk_target_columns_must_exist_in_mapped_target(self):
        catalog = base_catalog()
        catalog["tables"]["public.item"]["foreign_keys"]["item_pedido_fk"]["target_columns"] = ["x"]
        self.refused(catalog, "inexistentes")

    def test_fk_to_external_table_is_accepted(self):
        catalog = base_catalog()
        catalog["tables"]["public.log"]["foreign_keys"]["ext"] = fk(["x"], "outro.tabela", ["y"])
        mapa.validate(catalog)

    def test_index_needs_column_list_but_accepts_expressions(self):
        catalog = base_catalog()
        catalog["tables"]["public.log"]["indexes"]["ix"] = {"columns": ["lower(x)"], "unique": False}
        mapa.validate(catalog)
        catalog["tables"]["public.log"]["indexes"]["ix"] = {"unique": True}
        self.refused(catalog, "indexes['ix'].columns")

    def test_fk_flags_must_be_boolean(self):
        catalog = base_catalog()
        catalog["tables"]["public.item"]["foreign_keys"]["item_pedido_fk"]["enforced"] = "no"
        self.refused(catalog, "enforced")


class CardinalityTests(unittest.TestCase):
    def setUp(self):
        self.tables = base_catalog()["tables"]
        for tbl in self.tables.values():
            for relation in tbl["foreign_keys"].values():
                relation.update(enforced=True, validated=True)

    def card(self, child, name):
        return mapa.cardinalities(self.tables, self.tables[child],
                                  self.tables[child]["foreign_keys"][name])

    def test_required_fk(self):
        self.assertEqual(self.card("public.pedido", "pedido_cliente_fk")[:2], ("1", "0..N"))

    def test_optional_fk(self):
        self.assertEqual(self.card("public.pedido", "pedido_vendedor_fk")[:2], ("0..1", "0..N"))

    def test_unique_source_limits_children_to_one(self):
        self.assertEqual(self.card("public.perfil", "perfil_fk")[:2], ("1", "0..1"))

    def test_unknown_nullability(self):
        self.tables["public.pedido"]["columns"]["cliente_id"]["nullable"] = None
        self.assertEqual(self.card("public.pedido", "pedido_cliente_fk")[0], "?..1")

    def test_match_full_with_one_not_null_column_is_required(self):
        self.tables["public.nota"] = table(
            {"a": column(nullable=False), "b": column(nullable=True)},
            fks={"f": fk(["a", "b"], "public.item", ["pedido_id", "seq"], match="FULL",
                         enforced=True, validated=True)})
        self.assertEqual(self.card("public.nota", "f")[0], "1")
        self.tables["public.nota"]["foreign_keys"]["f"]["match"] = "SIMPLE"
        self.assertEqual(self.card("public.nota", "f")[0], "0..1")

    def test_target_without_unique_key_allows_many_parents(self):
        self.tables["public.alvo"] = table({"k": column()})
        self.tables["public.fonte"] = table({"k": column()},
                                            fks={"f": fk(["k"], "public.alvo", ["k"],
                                                         enforced=True, validated=True)})
        parents, _, notes = self.card("public.fonte", "f")
        self.assertEqual(parents, "1..N")
        self.assertIn("alvo sem chave única declarada", notes)

    def test_superset_of_unique_key_still_one_parent(self):
        self.tables["public.fonte"] = table({"a": column(), "b": column()},
                                            fks={"f": fk(["a", "b"], "public.item",
                                                         ["pedido_id", "seq"],
                                                         enforced=True, validated=True)})
        self.assertEqual(self.card("public.fonte", "f")[0], "1")

    def test_external_target_is_flagged(self):
        self.tables["public.fonte"] = table({"k": column()},
                                            fks={"f": fk(["k"], "outro.alvo", ["k"])})
        parents, _, notes = self.card("public.fonte", "f")
        self.assertEqual(parents, "0..?")
        self.assertIn("unicidade do alvo não verificada", notes)

    def test_fk_without_known_enforcement_or_validation_cannot_guarantee_a_parent(self):
        relation = self.tables["public.pedido"]["foreign_keys"]["pedido_cliente_fk"]
        for flag in ("enforced", "validated"):
            with self.subTest(flag=flag):
                for state in (False, None):
                    if state is None:
                        relation.pop(flag)
                    else:
                        relation[flag] = state
                    parents, _, notes = self.card("public.pedido", "pedido_cliente_fk")
                    self.assertEqual(parents, "0..1")
                    self.assertTrue(notes)
                relation[flag] = True


    def test_temporal_fk_counts_children_over_the_parent_period(self):
        self.tables["public.cliente"] = table(
            {"id": column(), "vigencia": column("daterange")}, pk=["id", "vigencia"])
        pedido = self.tables["public.pedido"] = table(
            {"cliente_id": column(), "vigencia": column("daterange")},
            pk=["cliente_id", "vigencia"],
            fks={"pedido_cliente_fk": fk(["cliente_id", "vigencia"], "public.cliente",
                                         ["id", "vigencia"], period=True, enforced=True,
                                         validated=True)})
        parents, children, notes = self.card("public.pedido", "pedido_cliente_fk")
        self.assertEqual((parents, children), ("1..N", "0..N"))
        self.assertTrue(any("temporal" in note for note in notes))

        pedido["unique_keys"]["cliente_unico"] = ["cliente_id"]
        self.assertEqual(self.card("public.pedido", "pedido_cliente_fk")[:2], ("1..N", "0..1"))

    def test_broken_fk_explains_the_problem(self):
        relation = self.tables["public.pedido"]["foreign_keys"]["pedido_cliente_fk"]
        relation["problem"] = "destino sem chave"
        self.assertIn("FK com problema, destino sem chave",
                      self.card("public.pedido", "pedido_cliente_fk")[2])


class GraphTests(unittest.TestCase):
    def test_invalid_fks_are_drawn_apart_and_reachable_from_both_sides(self):
        tables = base_catalog()["tables"]
        tables["public.log"]["invalid_foreign_keys"] = {
            "fk(x) -> item(?)": {"columns": ["x"], "target": "public.item", "target_columns": [None],
                                 "problem": 'destino "omitido"'}}
        for focus in ("public.log", "public.item"):
            with self.subTest(focus):
                text = mapa.cut(tables, [focus], 1)
                self.assertIn("public.log", text)
                (edge,) = [line for line in text.splitlines() if "-.->" in line]
                self.assertIn("FK inválida", edge)
                self.assertNotIn('"omitido"', edge)
        self.assertNotIn("-.->", mapa.cut(tables, ["public.item"], 0))
        # O formato portátil aceita coleções montadas à mão. Conteúdo estranho não impede o mapa.
        for odd in (None, [], {"a": None}, {"a": {"target": 3}}, {"a": {"target": "public.item"}}):
            tables["public.log"]["invalid_foreign_keys"] = odd
            self.assertIn("public.log", mapa.graph(tables))

    def test_labels_escape_quotes_and_mark_external_nodes(self):
        tables = base_catalog()["tables"]
        tables['public."a.b"'] = table({"x": column()}, fks={"f": fk(["x"], "x.y", ["z"])})
        text = mapa.graph(tables)
        self.assertNotIn('"a.b"', text)
        self.assertIn("#34;", text)
        self.assertIn("externa ao mapa", text)

    def test_cut_keeps_neighbourhood_and_counts_omitted_edges(self):
        tables = base_catalog()["tables"]
        text = mapa.cut(tables, ["public.item"], 1)
        self.assertIn("public.pedido", text)
        self.assertNotIn("public.perfil", text)
        self.assertIn("style", text)
        self.assertIn("ligam o recorte", text)
        deeper = mapa.cut(tables, ["public.item"], 2)
        self.assertIn("public.cliente", deeper)

    def test_cut_suggests_close_names(self):
        with self.assertRaises(ValueError) as ctx:
            mapa.cut(base_catalog()["tables"], ["public.pedidos"], 1)
        self.assertIn("public.pedido", str(ctx.exception))


class CliTests(Temp):
    def run_cli(self, *args):
        env = {k: v for k, v in os.environ.items() if k != "PYTHONIOENCODING"}
        return subprocess.run([sys.executable, str(SCRIPTS / "mapa.py"), *map(str, args)],
                              capture_output=True, env=env)

    def test_legacy_invocation_prints_utf8_path(self):
        source = self.tmp / "leitura.json"
        source.write_text(json.dumps(base_catalog()), encoding="utf-8")
        result = self.run_cli(source, self.history)
        self.assertEqual(result.returncode, 0, result.stderr)
        printed = Path(result.stdout.decode("utf-8").strip())
        self.assertTrue((printed / "catalog.json").is_file())
        self.assertIn("ç", str(printed))

    def test_refusal_exits_with_readable_message(self):
        empty = base_catalog()
        empty["tables"] = {}
        source = self.tmp / "vazio.json"
        source.write_text(json.dumps(empty), encoding="utf-8")
        result = self.run_cli("publicar", source, self.history)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Publicação recusada", result.stderr.decode("utf-8"))

    def test_recorte_and_escopos_commands(self):
        source = self.tmp / "leitura.json"
        source.write_text(json.dumps(base_catalog()), encoding="utf-8")
        revision = Path(self.run_cli(source, self.history).stdout.decode("utf-8").strip())
        cut = self.run_cli("recorte", revision, "--tabela", "public.perfil", "--profundidade", "1")
        self.assertEqual(cut.returncode, 0, cut.stderr)
        self.assertTrue(cut.stdout.decode("utf-8").startswith("flowchart LR"))
        scopes = json.loads(self.run_cli("escopos", self.history).stdout.decode("utf-8"))
        self.assertEqual(scopes[0]["revisions"], 1)

    @unittest.skipUnless(shutil.which("git"), "requer git")
    def test_warns_when_output_can_enter_git(self):
        repository = self.tmp / "projeto"
        repository.mkdir()
        subprocess.run(["git", "init", "-q", str(repository)], check=True)
        source = self.tmp / "leitura.json"
        source.write_text(json.dumps(base_catalog()), encoding="utf-8")

        exposed = self.run_cli("html", source, "--saida", repository / "grafo.html")
        self.assertEqual(exposed.returncode, 0, exposed.stderr)
        self.assertIn("sem regra de exclusão", exposed.stderr.decode("utf-8"))

        (repository / ".gitignore").write_text("/.panan/\n", encoding="utf-8")
        (repository / ".panan").mkdir()
        ignored = self.run_cli("html", source, "--saida", repository / ".panan" / "grafo.html")
        self.assertEqual(ignored.returncode, 0, ignored.stderr)
        self.assertNotIn("Aviso", ignored.stderr.decode("utf-8"))
        outside = self.run_cli("html", source, "--saida", self.tmp / "grafo.html")
        self.assertNotIn("Aviso", outside.stderr.decode("utf-8"))


    @unittest.skipUnless(os.name == "nt", "a busca do git.exe é específica do Windows")
    def test_windows_git_uses_an_absolute_program_outside_the_project(self):
        repository = (self.tmp / "projeto").resolve()
        repository.mkdir()
        (repository / ".git").write_text("gitdir: metadados\n", encoding="utf-8")
        output_dir = repository / "saida"
        output_dir.mkdir()
        current_dir = (self.tmp / "sessao").resolve()
        current_dir.mkdir()
        (current_dir / ".git").mkdir()
        installed_git = (self.tmp / "programas" / "git.exe").resolve()
        entries = (".", "bin", str(current_dir), str(current_dir / "ferramentas"),
                   str(repository / "ferramentas"),
                   f'"{installed_git.parent}"')
        env = {"PATH": os.pathsep.join(entries), "NoDefaultCurrentDirectoryInExePath": "original"}
        results = [subprocess.CompletedProcess([], 0, stdout=f"{repository}\n"),
                   subprocess.CompletedProcess([], 1)]

        with mock.patch.dict(os.environ, env), mock.patch.object(Path, "cwd", return_value=current_dir), \
                mock.patch.object(Path, "is_file", return_value=True), \
                mock.patch.object(mapa.subprocess, "run", side_effect=results) as run:
            self.assertEqual(mapa.versioned_by_git(output_dir / "grafo.html"), str(repository))
            self.assertEqual(os.environ["NoDefaultCurrentDirectoryInExePath"], "original")

        programs = [call.args[0][0] for call in run.call_args_list]
        self.assertEqual(programs, [str(installed_git), str(installed_git)])

    @unittest.skipUnless(os.name == "nt", "a busca do git.exe é específica do Windows")
    def test_windows_git_skips_the_warning_if_no_absolute_program_is_found(self):
        env = {"PATH": os.pathsep.join((".", "bin", str(self.tmp / "programas")))}
        with mock.patch.dict(os.environ, env), mock.patch.object(Path, "is_file", return_value=False), \
                mock.patch.object(mapa.subprocess, "run") as run:
            self.assertIsNone(mapa.versioned_by_git(self.tmp / "grafo.html"))
        run.assert_not_called()


SQLITE_DDL = """
create table cliente(id integer primary key, email text unique, nome text);
create table "pedido.x"(
  id integer primary key,
  cliente_id int not null references cliente(id),
  comprador_id int references Cliente,
  total numeric(10,2) default 0 check (total >= 0),
  -- check (comentario) não é restrição
  constraint ck_obs check (cliente_id <> ')')
);
create table item(pedido_id int not null, seq int not null, sku text, primary key(pedido_id, seq),
  foreign key(pedido_id) references "pedido.x"(id) on delete cascade) without rowid;
create table nota(pedido_id int, seq int, foreign key(seq, pedido_id) references item);
create table quebrada(a int references item);
create table livre(codigo text primary key, valor int);
create table estrita(codigo text primary key, valor int) strict;
create table gerada(a int, b int generated always as (a * 2) stored, c int as (a + 1));
create unique index ux_parcial on livre(valor) where valor > 0;
create unique index ux_expr on cliente(lower(nome));
create index ix_expr on "pedido.x"(lower(cast(total as text)), cliente_id desc) where total > 0;
create trigger tg_cliente after insert on cliente begin select 1; end;
"""


class SqliteCollectorTests(Temp):
    def setUp(self):
        super().setUp()
        self.db = self.tmp / "app ç.db"
        conn = sqlite3.connect(self.db)
        conn.executescript(SQLITE_DDL)
        conn.commit()
        conn.close()
        self.scope = {"project": "p", "environment": "teste", "engine": "sqlite",
                      "instance": "local", "database": "app", "schemas": ["main"],
                      "visibility": "arquivo"}

    def collect(self):
        return coletar_sqlite.collect(self.db, dict(self.scope))

    def test_file_is_not_modified(self):
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        self.collect()
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), before)
        self.assertFalse(Path(str(self.db) + "-journal").exists())

    def test_missing_file_is_not_created(self):
        with self.assertRaises(FileNotFoundError):
            coletar_sqlite.collect(self.tmp / "nao-existe.db", dict(self.scope))
        self.assertFalse((self.tmp / "nao-existe.db").exists())

    def test_primary_key_nullability_rules(self):
        tables = self.collect()["tables"]
        self.assertFalse(tables["main.cliente"]["columns"]["id"]["nullable"])  # alias do rowid
        self.assertTrue(tables["main.livre"]["columns"]["codigo"]["nullable"])  # PK rowid comum
        self.assertFalse(tables["main.estrita"]["columns"]["codigo"]["nullable"])
        self.assertFalse(tables["main.item"]["columns"]["seq"]["nullable"])
        self.assertTrue(tables["main.item"]["without_rowid"])
        self.assertTrue(tables["main.estrita"]["strict"])

    def test_omitted_fk_target_uses_parent_pk_in_order(self):
        nota = self.collect()["tables"]["main.nota"]["foreign_keys"]
        (spec,) = nota.values()
        self.assertEqual(spec["columns"], ["seq", "pedido_id"])
        self.assertEqual(spec["target_columns"], ["pedido_id", "seq"])

    def test_fk_target_name_is_resolved_case_insensitively_and_quoted(self):
        tables = self.collect()["tables"]
        targets = {f["target"] for f in tables['main."pedido.x"']["foreign_keys"].values()}
        self.assertEqual(targets, {"main.cliente"})
        (item_fk,) = tables["main.item"]["foreign_keys"].values()
        self.assertEqual(item_fk["target"], 'main."pedido.x"')
        self.assertEqual(item_fk["on_delete"], "CASCADE")

    def test_incompatible_omitted_target_is_kept_out_of_foreign_keys(self):
        catalog = self.collect()
        quebrada = catalog["tables"]["main.quebrada"]
        self.assertEqual(quebrada["foreign_keys"], {})
        self.assertEqual(len(quebrada["invalid_foreign_keys"]), 1)
        self.assertTrue(any("FK inválida" in n for n in catalog["notes"]))

    def test_checks_respect_strings_and_comments(self):
        checks = self.collect()["tables"]['main."pedido.x"']["checks"]
        self.assertEqual(checks["ck_obs"]["definition"], "cliente_id <> ')'")
        self.assertIn("check(total >= 0)", checks)
        self.assertEqual(len(checks), 2)

    def test_unique_keys_exclude_partial_and_expression_indexes(self):
        tables = self.collect()["tables"]
        self.assertEqual(list(tables["main.cliente"]["unique_keys"].values()), [["email"]])
        self.assertEqual(tables["main.livre"]["unique_keys"], {})
        self.assertEqual(tables["main.livre"]["indexes"]["ux_parcial"]["predicate"], "valor > 0")

    def test_expression_index_parts_and_order(self):
        ix = self.collect()["tables"]['main."pedido.x"']["indexes"]["ix_expr"]
        self.assertEqual(ix["columns"], ["lower(cast(total as text))", "cliente_id"])
        self.assertEqual(ix["descending"], [False, True])

    def test_generated_columns_and_triggers(self):
        tables = self.collect()["tables"]
        self.assertEqual(tables["main.gerada"]["columns"]["b"]["generated"], "stored")
        self.assertEqual(tables["main.gerada"]["columns"]["c"]["generated"], "virtual")
        self.assertIn("tg_cliente", tables["main.cliente"]["triggers"])

    def test_collected_catalog_publishes_and_draws(self):
        destination, _ = mapa.publish(self.collect(), self.history)
        graph = (destination / "graph.mmd").read_text(encoding="utf-8")
        self.assertIn("main.nota", graph)
        self.assertIn("pais por filho 0..1", graph)

    def test_changed_sqlite_anonymous_check_stays_private_and_compares_with_old_snapshot(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("CREATE TABLE marcador (valor TEXT CHECK(valor <> 'literal-inicial'))")
        first, _ = mapa.publish(self.collect(), self.history)
        path = first / "catalog.json"
        published = path.read_text(encoding="utf-8")
        self.assertNotIn("literal-inicial", published)

        # A v0.1.0 resumia a definição mas deixava a expressão na chave.
        legacy = json.loads(published)
        checks = legacy["tables"]["main.marcador"]["checks"]
        (protected_key,) = checks
        checks["check(valor <> 'literal-inicial')"] = checks.pop(protected_key)
        path.write_text(json.dumps(legacy), encoding="utf-8")
        same, same_warnings = mapa.publish(self.collect(), self.history)
        self.assertEqual(same, first)
        self.assertEqual(len(same_warnings), 1)
        self.assertIn("Nenhuma revisão nova", same_warnings[0])

        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("DROP TABLE marcador")
            conn.execute("CREATE TABLE marcador (valor TEXT CHECK(valor <> 'literal-novo'))")
        changed, warnings = mapa.publish(self.collect(), self.history)
        self.assertNotEqual(changed, first)
        self.assertEqual(len(warnings), 1)
        self.assertIn(protected_key, warnings[0])
        self.assertNotIn("literal-", warnings[0])
        self.assertNotIn("literal-", (changed / "catalog.json").read_text(encoding="utf-8"))
        report = (changed / "changes.json").read_text(encoding="utf-8")
        self.assertNotIn("literal-", report)
        check_changes = [change["change"] for change in json.loads(report)["changes"]
                         if change["path"][:2] == ["main.marcador", "checks"]]
        self.assertCountEqual(check_changes, ["no_longer_visible", "added"])

    def test_repairing_invalid_sqlite_fk_is_reported_without_requiring_loss_override(self):
        first, _ = mapa.publish(self.collect(), self.history)
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("DROP TABLE quebrada")
            conn.execute("CREATE TABLE quebrada (a int REFERENCES cliente)")
        changed, _ = mapa.publish(self.collect(), self.history)
        self.assertNotEqual(changed, first)
        report = json.loads((changed / "changes.json").read_text(encoding="utf-8"))
        self.assertIn(["main.quebrada", "invalid_foreign_keys"],
                      [change["path"] for change in report["changes"]])
        self.assertIn(["main.quebrada", "foreign_keys", "fk(a) -> cliente(id)"],
                      [change["path"] for change in report["changes"]])

    def execute(self, script):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.executescript(script)

    def test_trigger_is_found_when_the_table_name_uses_another_case(self):
        self.execute("create trigger tg_caixa after insert on CLIENTE begin select 2; end;")
        self.assertEqual(sorted(self.collect()["tables"]["main.cliente"]["triggers"]),
                         ["tg_caixa", "tg_cliente"])

    def test_fk_target_column_is_resolved_like_sqlite_does(self):
        self.execute("create table Usuario(Id integer primary key, Código text unique);"
                     "create table acesso(u int not null references usuario(ID));"
                     "create table outro(c text references Usuario(CÓDIGO));")
        catalog = self.collect()
        (relation,) = catalog["tables"]["main.acesso"]["foreign_keys"].values()
        self.assertEqual((relation["target"], relation["target_columns"]), ("main.Usuario", ["Id"]))
        self.assertNotIn("problem", relation)
        # Fora do ASCII o SQLite diferencia a caixa, portanto esta FK é inválida.
        (broken,) = catalog["tables"]["main.outro"]["invalid_foreign_keys"].values()
        self.assertEqual(broken["problem"], "coluna de destino inexistente: CÓDIGO")
        mapa.publish(catalog, self.history)

    def test_reported_problems_match_what_sqlite_rejects(self):
        parents = ("create table p(id integer primary key, a int, b int, c int, d int unique);"
                   "create unique index parcial on p(a) where a > 0;"
                   "create unique index expressao on p(abs(b));"
                   "create unique index par on p(b, c);"
                   "create table pk(a int, b int, primary key(a, b));"
                   "create table semrowid(a text primary key) without rowid;"
                   "create view v as select id from p;"
                   "insert into p values (1, 1, 1, 1, 1); insert into pk values (1, 1);"
                   "insert into semrowid values ('1');")
        cases = {"p(ID)": 1, "p(d)": 1, "p": 1, "p(b, c)": 2, "p(c, b)": 2, "pk(b, a)": 2, "pk": 2,
                 "semrowid(A)": 1, "p(nada)": 1, "p(a)": 1, "p(b)": 1, "p(c)": 1, "p(rowid)": 1,
                 "pk(a)": 1, "pk(a, a)": 2, "sumiu": 1, "sumiu(id)": 1, "v(id)": 1}
        self.execute(parents + "".join(
            f"create table f{i}(x text, y text, foreign key({'x, y' if size == 2 else 'x'}) "
            f"references {target});" for i, (target, size) in enumerate(cases.items())))
        tables = self.collect()["tables"]
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("pragma foreign_keys = on")
            for i, target in enumerate(cases):
                with self.subTest(target):
                    try:
                        conn.execute(f"insert into f{i} values ('1', '1')")
                        rejected = False
                    except sqlite3.Error as error:
                        self.assertNotIn("constraint failed", str(error))
                        rejected = True
                    table_ = tables[f"main.f{i}"]
                    specs = [*table_["foreign_keys"].values(),
                             *table_.get("invalid_foreign_keys", {}).values()]
                    self.assertEqual(["problem" in spec for spec in specs], [rejected])

    def test_broken_fks_reach_every_command(self):
        self.execute("create table pedido(cliente_id int references cliente__old(id));")
        out, page = self.tmp / "leitura.json", self.tmp / "grafo.html"

        def run(script, *args):
            result = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                                    capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout.decode("utf-8"), result.stderr.decode("utf-8")

        reason = "não é uma tabela deste arquivo"
        _, collected = run("coletar_sqlite.py", self.db, "--projeto", "p", "--ambiente", "teste",
                           "--saida", out)
        self.assertIn(reason, collected)
        self.assertNotIn("PRAGMA foreign_keys", collected)  # a nota geral fica só no JSON
        revision, published = run("mapa.py", "publicar", out, self.history)
        self.assertIn("2 FK(s) com problema", published)
        self.assertIn(reason, published)
        self.assertIn("main.quebrada", published)
        cut = run("mapa.py", "recorte", revision.strip(), "--tabela", "main.pedido")[0]
        self.assertIn(reason, cut)
        self.assertIn("-.->", cut)
        run("mapa.py", "html", revision.strip(), "--saida", page)
        source = page.read_text(encoding="utf-8")
        self.assertIn(reason, source)
        self.assertIn("destino omitido e PK do pai incompatível", source)

    def test_cli_writes_output_file(self):
        out = self.tmp / "leitura.json"
        result = subprocess.run([sys.executable, str(SCRIPTS / "coletar_sqlite.py"), str(self.db),
                                 "--projeto", "p", "--ambiente", "teste", "--saida", str(out)],
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        catalog = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(catalog["scope"]["database"], "app ç.db")
        self.assertTrue(catalog["complete"])


@unittest.skipUnless(os.environ.get("INVESTIGAR_PSQL") and os.environ.get("INVESTIGAR_PG_URL"),
                     "defina INVESTIGAR_PSQL e INVESTIGAR_PG_URL para testar a consulta PostgreSQL")
class PostgresQueryTests(Temp):
    def test_query_output_publishes(self):
        out = self.tmp / "pg.json"
        result = subprocess.run(
            [os.environ["INVESTIGAR_PSQL"], os.environ["INVESTIGAR_PG_URL"], "-X", "-q",
             "-v", "ON_ERROR_STOP=1", "-At", "-f", str(SCRIPTS / "catalogo_postgresql.sql"),
             "-o", str(out)], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        catalog = json.loads(out.read_text(encoding="utf-8"))
        destination, _ = mapa.publish(catalog, self.history, allow_empty=True)
        self.assertTrue((destination / "graph.mmd").is_file())


if __name__ == "__main__":
    unittest.main()
