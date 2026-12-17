"""Testa o coletor PostgreSQL em um servidor temporário, criado e encerrado pelo próprio teste.

Só roda com INVESTIGAR_PG_BIN apontando para a pasta que contém initdb, pg_ctl e psql.
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "panan" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.dont_write_bytecode = True  # não deixar __pycache__ dentro da pasta da skill

import mapa  # noqa: E402

PG_BIN = os.environ.get("INVESTIGAR_PG_BIN")
QUERY = SCRIPTS / "catalogo_postgresql.sql"
DDL = """
create type cor as enum ('azul', 'verde');
create domain percentual as numeric check (value <= 100);
create table cliente(id int primary key, nome text not null, cor cor default 'azul', cores cor[]);
create table pedido(id int primary key, cliente_id int references cliente(id), taxa percentual,
                    total numeric check (total >= 0));
create index ix_total on pedido(total) where total > 10;
create function f_pedido() returns trigger language plpgsql as
  $$ begin perform 'LITERAL-FUNCAO'; return new; end $$;
create trigger tg_pedido before insert on pedido for each row execute function f_pedido();
create table evento(id int, dia date, origem text) partition by range (dia);
create table evento_2025 partition of evento for values from ('2025-01-01') to ('2026-01-01');
create table evento_2026 partition of evento for values from ('2026-01-01') to ('2027-01-01')
  partition by list (origem);
create table evento_2026_web partition of evento_2026 for values in ('LITERAL-PARTICAO');
alter table cliente enable row level security;
create policy p_leitura on cliente for select using (nome <> 'LITERAL-POLITICA');
create table fechada(id int);
alter table fechada enable row level security;
"""


@unittest.skipUnless(PG_BIN, "defina INVESTIGAR_PG_BIN para testar o coletor em um servidor temporário")
class PostgresCollectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(prefix="panan-pg-")
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        data = cls.root / "dados"
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            cls.port = str(probe.getsockname()[1])
        cls.tool("initdb", "-D", data, "-U", "postgres", "-A", "trust", "-E", "UTF8", "--locale=C", "-N")
        cls.tool("pg_ctl", "-D", data, "-w", "-l", cls.root / "servidor.log", "-o",
                 f"-p {cls.port} -c listen_addresses=127.0.0.1 -c unix_socket_directories= -F", "start")
        cls.addClassCleanup(cls.tool, "pg_ctl", "-D", data, "-w", "-m", "immediate", "stop")
        cls.version = int(cls.sql("show server_version_num", database="postgres"))

    @classmethod
    def tool(cls, name, *args, env=None, check=True):
        # O servidor herdaria pipes abertos no Windows. A saída vai para arquivos.
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            result = subprocess.run([str(Path(PG_BIN) / name), *map(str, args)], stdout=out,
                                    stderr=err, stdin=subprocess.DEVNULL, timeout=180,
                                    env={**os.environ, **(env or {})})
            out.seek(0)
            err.seek(0)
            result.stdout, result.stderr = out.read(), err.read()
        if check and result.returncode:
            raise AssertionError(f"{name}: {result.stderr.decode('utf-8', 'replace')}")
        return result

    @classmethod
    def psql(cls, database, *args, user="postgres", **options):
        return cls.tool("psql", "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1", "-h", "127.0.0.1",
                        "-p", cls.port, "-U", user, "-d", database, *args, **options)

    @classmethod
    def sql(cls, command, database=None, **options):
        script = cls.root / "comando.sql"
        script.write_text(command, encoding="utf-8")
        result = cls.psql(database or cls.database, "-f", script,
                          env={"PGCLIENTENCODING": "UTF8"}, **options)
        return result.stdout.decode("utf-8").strip()

    def setUp(self):
        type(self).database = self.id().rsplit(".", 1)[1][:60]
        self.sql(f"create database {self.database}", database="postgres")
        self.history = self.root / f"historico-{self.database}"

    def read(self, query=QUERY, **options):
        output = self.root / f"{self.database}.json"
        result = self.psql(self.database, "-f", query, "-o", output, **options)
        self.assertEqual(result.stderr, b"")
        return output.read_bytes()

    def collect(self, **options):
        return json.loads(self.read(**options).decode("utf-8"))

    def test_reads_structure_and_keeps_literals_out_of_history(self):
        self.sql(DDL)
        catalog = self.collect()
        tables = catalog["tables"]
        self.assertEqual(catalog["collector"], "postgresql/2")
        self.assertEqual(sorted(tables), ["public.cliente", "public.evento", "public.fechada",
                                          "public.pedido"])
        self.assertEqual(tables["public.cliente"]["columns"]["cor"]["enum"], ["azul", "verde"])
        self.assertEqual(tables["public.cliente"]["columns"]["cores"]["enum"], ["azul", "verde"])
        self.assertIn("100", tables["public.pedido"]["columns"]["taxa"]["domain"])
        self.assertEqual(sorted(tables["public.evento"]["partitions"]),
                         ["public.evento_2025", "public.evento_2026", "public.evento_2026_web"])
        policy = tables["public.cliente"]["policies"]["p_leitura"]
        self.assertEqual((policy["command"], policy["roles"]), ("SELECT", ["public"]))
        self.assertEqual(tables["public.fechada"]["policies"], {})
        self.assertNotIn("policies", tables["public.pedido"])
        (relation,) = tables["public.pedido"]["foreign_keys"].values()
        self.assertEqual((relation["target"], relation["target_columns"], relation["enforced"]),
                         ("public.cliente", ["id"], True))
        self.assertNotIn("LITERAL-FUNCAO", json.dumps(catalog))
        destination, _ = mapa.publish(catalog, self.history)
        self.assertNotIn("LITERAL-", (destination / "catalog.json").read_text(encoding="utf-8"))

    def test_changes_outside_the_table_definition_are_reported(self):
        self.sql(DDL)
        mapa.publish(self.collect(), self.history)
        cases = {
            "função do trigger": (
                "create or replace function f_pedido() returns trigger language plpgsql as "
                "$$ begin return null; end $$",
                ["public.pedido", "triggers", "tg_pedido", "function_digest"]),
            "política de linha": (
                "alter policy p_leitura on cliente using (id = 99)",
                ["public.cliente", "policies", "p_leitura", "definition"]),
            "partição removida": (
                "drop table evento_2025",
                ["public.evento", "partitions", "public.evento_2025"]),
            "valor de enum": (
                "alter type cor add value 'roxo'", ["public.cliente", "columns", "cor", "enum"]),
            "regra do domínio": (
                "alter domain percentual add constraint minimo check (value >= 0)",
                ["public.pedido", "columns", "taxa", "domain"]),
        }
        for name, (command, path) in cases.items():
            with self.subTest(name):
                self.sql(command)
                destination, warnings = mapa.publish(self.collect(), self.history)
                report = json.loads((destination / "changes.json").read_text(encoding="utf-8"))
                self.assertIn(path, [change["path"] for change in report["changes"]])
                self.assertEqual(warnings, [])

    def test_removed_policy_is_refused_until_confirmed(self):
        self.sql(DDL)
        mapa.publish(self.collect(), self.history)
        self.sql("drop policy p_leitura on cliente")
        with self.assertRaisesRegex(mapa.Refused, "p_leitura"):
            mapa.publish(self.collect(), self.history)

    def test_catalog_query_uses_the_catalog_search_path(self):
        self.sql("create schema app; create table app.registro(id int)")
        probe = self.root / "verifica-caminho.sql"
        source = QUERY.read_text(encoding="utf-8")
        probe.write_text(source.replace("WITH RECURSIVE params AS (",
                                        "SELECT current_setting('search_path');\n"
                                        "WITH RECURSIVE params AS (", 1), encoding="utf-8")
        active_path, _, document = self.read(query=probe, env={
            "PGOPTIONS": "-c search_path=app,public",
        }).decode("utf-8").partition("\n")
        self.assertEqual([item.strip() for item in active_path.split(",")], ["pg_catalog", "pg_temp"])
        self.assertIn("app.registro", json.loads(document)["tables"])

    def test_builtin_catalog_rendering_under_alternate_session_settings(self):
        self.sql(DDL + "create table \"situação\"(id int, \"Índice\" text default 'à vista');"
                       "create schema app; create type app.porte as enum ('p');"
                       "create table app.x(c app.porte default 'p');" + r"""
            create table public.formatos (
                dia date default date '2026-12-17',
                instante timestamptz default timestamptz '2026-12-17 13:14:15+00',
                duracao interval default interval '1 day 02:03:04',
                conteudo bytea default bytea '\x00ff',
                medida double precision default 1.2345678901234567,
                local text default E'c:\\arquivo'
            );
        """)
        expected = self.read()
        self.assertIn("situação", expected.decode("utf-8"))
        settings = ("search_path=app,public", "datestyle=SQL,DMY", "timezone=America/Sao_Paulo",
                    "intervalstyle=iso_8601", "bytea_output=escape", "extra_float_digits=-3",
                    "standard_conforming_strings=off")
        environments = [{"PGOPTIONS": f"-c {setting}"} for setting in settings]
        for env in [*environments, {"PGCLIENTENCODING": "WIN1252"}]:
            with self.subTest(env):
                self.assertEqual(self.read(env=env), expected)

    def test_partition_catalog_respects_selected_schemas(self):
        self.sql("""
            create schema fora;
            create table public.evento(dia date, origem text) partition by range (dia);
            create table fora.evento_2026 partition of public.evento
                for values from ('2026-01-01') to ('2027-01-01') partition by list (origem);
            create table public.evento_centro partition of fora.evento_2026 for values in ('centro');
            create table fora.evento_sul partition of fora.evento_2026 for values in ('sul');
        """)
        selected = self.root / "apenas-public.sql"
        source = QUERY.read_text(encoding="utf-8")
        selected.write_text(source.replace("NULL::text[]       AS only_schemas",
                                           "ARRAY['public']::text[] AS only_schemas", 1),
                            encoding="utf-8")
        catalog = self.collect(query=selected)
        self.assertEqual(catalog["scope"]["schemas"], ["public"])
        self.assertEqual(sorted(catalog["tables"]), ["public.evento"])
        self.assertEqual(list(catalog["tables"]["public.evento"]["partitions"]),
                         ["public.evento_centro"])

    def test_latin1_database_produces_utf8(self):
        self.sql("create database banco_latin1 encoding 'LATIN1' template template0",
                 database="postgres")
        type(self).database = "banco_latin1"
        self.sql('create table "situação"(id int)')
        self.assertIn('public."situação"', self.collect()["tables"])

    def test_unvalidated_not_null_is_not_a_guarantee(self):
        if self.version < 180000:
            self.skipTest("NOT NULL NOT VALID existe a partir do PostgreSQL 18")
        self.sql("create table cliente(id int primary key);"
                 "create table pedido(id int, cliente_id int references cliente(id));"
                 "insert into pedido values (1, null);"
                 "alter table pedido add constraint nn not null cliente_id not valid;")
        tables = self.collect()["tables"]
        pedido = tables["public.pedido"]
        (relation,) = pedido["foreign_keys"].values()
        self.assertTrue(pedido["columns"]["cliente_id"]["nullable"])
        self.assertEqual(mapa.cardinalities(tables, pedido, relation)[0], "0..1")
        self.sql("delete from pedido; alter table pedido validate constraint nn;")
        tables = self.collect()["tables"]
        pedido = tables["public.pedido"]
        self.assertEqual(mapa.cardinalities(tables, pedido, relation)[0], "1")

    def test_temporal_fk_allows_many_parents(self):
        if self.version < 180000:
            self.skipTest("FK com PERIOD existe a partir do PostgreSQL 18")
        self.sql("create table preco(id int4range, vigencia daterange, "
                 "primary key(id, vigencia without overlaps));"
                 "create table venda(id int4range not null, periodo daterange not null, "
                 "foreign key(id, period periodo) references preco(id, period vigencia));")
        tables = self.collect()["tables"]
        venda = tables["public.venda"]
        (relation,) = venda["foreign_keys"].values()
        parents, _, notes = mapa.cardinalities(tables, venda, relation)
        self.assertEqual(parents, "1..N")
        self.assertTrue(any("temporal" in note for note in notes))

    def test_many_tables_fit_in_the_time_limit(self):
        # A versão quadrática passava de 16 s neste tamanho. A folga cobre máquinas lentas.
        self.sql("do $$ begin for i in 1..2000 loop execute format('create table t%s(id int primary "
                 "key, a int, b int unique, pai int references t%s(id))', i, greatest(i - 1, 1)); "
                 "if i % 200 = 0 then commit; end if; end loop; end $$")
        faster = self.root / "dez-segundos.sql"
        text = QUERY.read_text(encoding="utf-8")
        self.assertIn("statement_timeout = '60s'", text)
        faster.write_text(text.replace("'60s'", "'10s'"), encoding="utf-8")
        self.assertEqual(len(self.collect(query=faster)["tables"]), 2000)


if __name__ == "__main__":
    unittest.main()
