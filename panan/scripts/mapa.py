"""Publica uma leitura normalizada do catálogo, seu grafo e o diff. Python 3.8+.

Uso:
  python mapa.py <catalogo.json> <historico>          publica uma revisão (padrão)
  python mapa.py publicar <catalogo.json> <historico> [--permitir-vazio] [--permitir-reducao]
  python mapa.py recorte <revisao|catalogo.json> --tabela T [--tabela U] [--profundidade 1]
  python mapa.py html <revisao|catalogo.json> --saida <novo-arquivo.html>
  python mapa.py escopos <historico>
"""

import argparse
import difflib
import hashlib
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

SCOPE_KEYS = ("project", "environment", "engine", "instance", "database", "visibility")
TABLE_DICTS = ("columns", "unique_keys", "foreign_keys", "indexes", "checks")
STAGE_PREFIX = ".stage-"
CATALOG_COLLECTIONS = (*TABLE_DICTS, "triggers", "invalid_foreign_keys")


class Refused(ValueError):
    """Publicação recusada para proteger a linha de base."""


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def field(obj, key, where):
    require(isinstance(obj, dict), f"{where} deve ser um objeto")
    require(key in obj, f"Campo obrigatório ausente: {where}.{key}")
    return obj[key]


def is_name(value):
    return isinstance(value, str) and bool(value.strip())


def column_list(names, columns, where, allow_empty=False):
    require(isinstance(names, list) and (allow_empty or names),
            f"{where} deve ser uma lista {'de colunas' if allow_empty else 'não vazia de colunas'}")
    require(all(is_name(n) for n in names), f"{where} contém um nome de coluna inválido")
    require(len(names) == len(set(names)), f"{where} repete colunas: {names}")
    unknown = [n for n in names if n not in columns]
    require(not unknown, f"{where} cita colunas inexistentes: {unknown}")


def validate(catalog, require_complete=True):
    require(isinstance(catalog, dict), "O catálogo deve ser um objeto JSON")
    fmt = field(catalog, "format", "catálogo")
    require(type(fmt) is int and fmt == 1, f"Formato não suportado: {fmt!r} (esperado 1)")
    complete = field(catalog, "complete", "catálogo")
    if require_complete:
        require(complete is True,
                "A publicação requer uma leitura completa (complete: true). "
                "Uma coleta parcial não deve avançar a linha de base.")
    require(type(complete) is bool, "complete deve ser booleano")
    scope = field(catalog, "scope", "catálogo")
    for key in SCOPE_KEYS:
        require(is_name(field(scope, key, "scope")), f"scope.{key} deve ser um texto não vazio")
    schemas = field(scope, "schemas", "scope")
    require(isinstance(schemas, list) and schemas and all(is_name(s) for s in schemas),
            "scope.schemas deve listar os esquemas ou o seletor de escopo")
    scope["schemas"] = sorted(set(schemas))
    tables = field(catalog, "tables", "catálogo")
    require(isinstance(tables, dict), "tables deve ser um objeto")
    for name, table in tables.items():
        require(is_name(name), "Nome de tabela vazio")
        where = f"tables[{name!r}]"
        for key in TABLE_DICTS:
            require(isinstance(field(table, key, where), dict), f"{where}.{key} deve ser um objeto")
        columns = table["columns"]
        for col_name, col in columns.items():
            cw = f"{where}.columns[{col_name!r}]"
            require(is_name(col_name), f"{where} tem coluna sem nome")
            require(is_name(field(col, "type", cw)), f"{cw}.type deve ser um texto não vazio")
            nullable = field(col, "nullable", cw)
            require(nullable is None or type(nullable) is bool,
                    f"{cw}.nullable deve ser true, false ou null (desconhecido)")
            field(col, "default", cw)
        column_list(field(table, "primary_key", where), columns, f"{where}.primary_key",
                    allow_empty=True)
        for key_name, key in table["unique_keys"].items():
            column_list(key, columns, f"{where}.unique_keys[{key_name!r}]")
        for fk_name, fk in table["foreign_keys"].items():
            fw = f"{where}.foreign_keys[{fk_name!r}]"
            column_list(field(fk, "columns", fw), columns, f"{fw}.columns")
            target = field(fk, "target", fw)
            refs = field(fk, "target_columns", fw)
            require(is_name(target), f"{fw}.target deve ser um nome de tabela")
            require(isinstance(refs, list) and all(is_name(c) for c in refs)
                    and len(refs) == len(fk["columns"]),
                    f"{fw}.target_columns deve ter um nome para cada coluna de origem")
            require(len(refs) == len(set(refs)), f"{fw}.target_columns repete colunas: {refs}")
            if target in tables:
                column_list(refs, tables[target]["columns"], f"{fw}.target_columns")
            for flag in ("enforced", "validated"):
                require(flag not in fk or type(fk[flag]) is bool, f"{fw}.{flag} deve ser booleano")
            require("match" not in fk or is_name(fk["match"]), f"{fw}.match deve ser um texto")
        for index_name, index in table["indexes"].items():
            iw = f"{where}.indexes[{index_name!r}]"
            parts = field(index, "columns", iw)
            # Partes de índice podem ser expressões, por isso não precisam existir em columns.
            require(isinstance(parts, list) and all(is_name(p) for p in parts),
                    f"{iw}.columns deve ser uma lista de colunas ou expressões")
            require("unique" not in index or type(index["unique"]) is bool,
                    f"{iw}.unique deve ser booleano")
        for check_name, check in table["checks"].items():
            require(isinstance(check, (str, dict)),
                    f"{where}.checks[{check_name!r}] deve ser um texto ou objeto")


def label(value):
    # Mermaid aceita entidades decimais. Identificadores SQL podem conter aspas e barras.
    return "".join(ch if ch.isalnum() or ch in " .,_:-()" else f"#{ord(ch)};" for ch in value)


def unique_sets(table):
    keys = [table["primary_key"], *table["unique_keys"].values()]
    return [set(key) for key in keys if key]


def cardinalities(tables, table, fk):
    """Devolve (pais por filho, filhos por pai, observações) lidos na direção filho → pai."""
    nulls = [table["columns"][c]["nullable"] for c in fk["columns"]]
    full = str(fk.get("match", "SIMPLE")).upper() == "FULL"
    # Em MATCH FULL as colunas são todas nulas ou todas preenchidas.
    required = all(n is False for n in nulls) or (full and False in nulls)
    optional = all(n is True for n in nulls) if full else True in nulls
    notes = []
    enforced = fk.get("enforced")
    validated = fk.get("validated")
    if enforced is False:
        notes.append("FK desabilitada")
    elif enforced is None:
        notes.append("ativação da FK não verificada")
    if validated is False:
        notes.append("FK sem validação integral")
    elif validated is None:
        notes.append("validação da FK não verificada")

    target = tables.get(fk["target"])
    if target is None:
        top = "?"
        notes.append("unicidade do alvo não verificada")
    elif any(key <= set(fk["target_columns"]) for key in unique_sets(target)):
        top = "1"
    else:
        # O MySQL/InnoDB aceita FK para colunas indexadas sem unicidade.
        top = "N"
        notes.append("alvo sem chave única declarada")

    if optional or enforced is not True or validated is not True:
        lower = "0"
    elif required:
        lower = "1"
    else:
        lower = "?"
    parents = "1" if lower == top == "1" else f"{lower}..{top}"
    unique = any(key <= set(fk["columns"]) for key in unique_sets(table))
    return parents, "0..1" if unique else "0..N", notes


def neighborhood(tables, focus, depth):
    """Tabelas a até `depth` arestas de FK das tabelas em foco, em qualquer direção."""
    adjacency = {}
    for name, table in tables.items():
        for fk in table["foreign_keys"].values():
            adjacency.setdefault(name, set()).add(fk["target"])
            adjacency.setdefault(fk["target"], set()).add(name)
    seen = set(focus)
    frontier = set(focus)
    for _ in range(depth):
        frontier = {n for node in frontier for n in adjacency.get(node, ())} - seen
        seen |= frontier
    return seen


def graph(tables, only=None, focus=()):
    targets = {fk["target"] for t in tables.values() for fk in t["foreign_keys"].values()}
    names = sorted(set(tables) | targets)
    if only is not None:
        names = [n for n in names if n in only]
    ids = {name: f"t{i}" for i, name in enumerate(names)}
    lines = ["flowchart LR"]
    lines.append("  %% FK: filho --> pai. N = vários possíveis. ? = limite desconhecido.")
    for name, node in ids.items():
        suffix = " (externa ao mapa)"
        if name in tables:
            pk = tables[name]["primary_key"]
            suffix = f" / PK ({', '.join(pk)})" if pk else " / sem PK"
        lines.append(f'  {node}["{label(name + suffix)}"]')
    omitted = 0
    for name, table in sorted(tables.items()):
        for key, fk in sorted(table["foreign_keys"].items()):
            if name not in ids or fk["target"] not in ids:
                if name in ids or fk["target"] in ids:
                    omitted += 1
                continue
            parents, children, notes = cardinalities(tables, table, fk)
            pairs = ", ".join(f"{a} → {b}" for a, b in zip(fk["columns"], fk["target_columns"]))
            detail = f"{key}: {pairs} / pais por filho {parents} / filhos por pai {children}"
            for note in notes:
                detail += f" / {note}"
            lines.append(f'  {ids[name]} -->|"{label(detail)}"| {ids[fk["target"]]}')
    for name in focus:
        if name in ids:
            lines.append(f"  style {ids[name]} stroke-width:3px")
    if omitted:
        lines.append(f"  %% {omitted} FK(s) ligam o recorte a tabelas fora dele")
    return "\n".join(lines) + "\n"


def diff(old, new, path=()):
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(old.keys() | new.keys()):
            where = [*path, key]
            if key not in old:
                yield {"path": where, "change": "added", "after": new[key]}
            elif key not in new:
                yield {"path": where, "change": "no_longer_visible", "before": old[key]}
            else:
                yield from diff(old[key], new[key], where)
    elif old != new:
        yield {"path": list(path), "change": "changed", "before": old, "after": new}


def summarize(old_tables, new_tables, changes):
    added = sorted(new_tables.keys() - old_tables.keys())
    vanished = sorted(old_tables.keys() - new_tables.keys())
    changed = sorted({c["path"][0] for c in changes if len(c["path"]) > 1})
    # Remoção e adição com as mesmas colunas sugerem renomeação, a confirmar por migration.
    renames = [{"before": old, "after": new}
               for old in vanished for new in added
               if old_tables[old]["columns"] == new_tables[new]["columns"]]
    return {"tables_added": added, "tables_no_longer_visible": vanished,
            "tables_changed": changed, "possible_renames": renames}


def scope_id(scope):
    return hashlib.sha256(encode(scope).encode()).hexdigest()[:24]


def revisions(history):
    if not history.is_dir():
        return []
    return sorted(p for p in history.iterdir() if p.is_dir() and p.name.isdecimal())


def stored_scope(history):
    versions = revisions(history)
    if versions:
        return json.loads((versions[-1] / "catalog.json").read_text(encoding="utf-8"))["scope"]
    marker = history / "scope.json"
    if marker.is_file():
        return json.loads(marker.read_text(encoding="utf-8"))
    return None


def known_scopes(root):
    found = []
    if not root.is_dir():
        return found
    for history in sorted(root.iterdir()):
        if not history.is_dir() or history.name.startswith("."):
            continue
        try:
            scope = stored_scope(history)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if scope is None:
            continue
        versions = revisions(history)
        found.append({"id": history.name, "scope": scope, "revisions": len(versions),
                      "latest": str(versions[-1]) if versions else None})
    return found


def similar_scopes(root, scope, own_id):
    """Históricos do mesmo banco com outra identidade de escopo."""
    same = ("project", "engine", "database")
    result = []
    for entry in known_scopes(root):
        other = entry["scope"]
        if entry["id"] == own_id or not isinstance(other, dict):
            continue
        if all(other.get(k) == scope.get(k) for k in same):
            differs = {k: {"historico": other.get(k), "leitura": scope.get(k)}
                       for k in sorted(set(other) | set(scope)) if other.get(k) != scope.get(k)}
            result.append({"id": entry["id"], "differs": differs})
    return result


def missing_catalog_objects(old_tables, new_tables):
    for table_name in sorted(old_tables.keys() & new_tables.keys()):
        old = old_tables[table_name]
        new = new_tables[table_name]
        for kind in CATALOG_COLLECTIONS:
            before = old.get(kind, {})
            after = new.get(kind, {})
            if isinstance(before, dict) and isinstance(after, dict):
                for name in sorted(before.keys() - after.keys()):
                    yield f"{table_name}.{kind}[{name!r}]"
        for name in sorted(set(old["primary_key"]) - set(new["primary_key"])):
            yield f"{table_name}.primary_key[{name!r}]"


def guard_baseline(old_tables, new_tables, allow_empty, allow_shrink):
    if not new_tables and not allow_empty:
        raise Refused(
            "A leitura não contém tabelas. Isso costuma indicar banco, esquema ou permissão "
            "errados. Confirme o alvo e o alcance da conta; use --permitir-vazio somente se o "
            "escopo estiver realmente vazio.")
    if allow_shrink:
        return
    vanished = sorted(old_tables.keys() - new_tables.keys())
    missing = [*vanished, *missing_catalog_objects(old_tables, new_tables)]
    if missing:
        sample = ", ".join(missing[:10]) + (" ..." if len(missing) > 10 else "")
        raise Refused(
            f"{len(missing)} objeto(s) da linha de base deixaram de aparecer, incluindo "
            f"{len(vanished)} de {len(old_tables)} tabelas ({sample}). Confirme a identidade e "
            "as permissões do alvo e verifique a alteração de esquema antes de usar "
            "--permitir-reducao. A linha de base foi preservada.")


def publish(catalog, root, allow_empty=False, allow_shrink=False):
    validate(catalog)
    own_id = scope_id(catalog["scope"])
    history = root / own_id
    versions = revisions(history)
    last = versions[-1] if versions else None
    warnings = []
    old_tables = {}
    if last:
        old = json.loads((last / "catalog.json").read_text(encoding="utf-8"))
        require(old["scope"] == catalog["scope"], "O escopo da base divergiu")
        old_tables = old["tables"]
    else:
        for other in similar_scopes(root, catalog["scope"], own_id):
            warnings.append(
                f"Primeira revisão deste escopo, mas existe o histórico {other['id']} do mesmo "
                f"projeto e banco com outra identidade: {encode(other['differs'])}. Se for o "
                "mesmo alvo, repita a leitura com o escopo idêntico para comparar com ele.")
    guard_baseline(old_tables, catalog["tables"], allow_empty, allow_shrink)
    changes = list(diff(old_tables, catalog["tables"])) if last else []
    report = {"baseline": last.name if last else None, "changes": changes,
              "summary": summarize(old_tables, catalog["tables"], changes) if last else None,
              "published_at": datetime.now(timezone.utc).isoformat()}
    destination = history / f"{int(last.name) + 1 if last else 1:012d}"
    # Publicar os três arquivos de uma vez. Uma corrida nunca sobrescreve a outra leitura.
    history.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=STAGE_PREFIX, dir=history))
    try:
        bundle = stage / "bundle"
        bundle.mkdir()
        for filename, value in (("catalog.json", catalog), ("changes.json", report)):
            (bundle / filename).write_text(encode(value) + "\n", encoding="utf-8")
        (bundle / "graph.mmd").write_text(graph(catalog["tables"]), encoding="utf-8")
        try:
            os.rename(bundle, destination)
        except OSError as error:
            if destination.exists():
                raise Refused(f"Outra publicação ocupou a revisão {destination.name}. Refaça a "
                              "leitura antes de tentar de novo para preservar a ordem.") from error
            raise
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return destination, warnings


def load_tables(source):
    path = source / "catalog.json" if source.is_dir() else source
    catalog = json.loads(path.read_text(encoding="utf-8-sig"))
    tables = field(catalog, "tables", "catálogo")
    require(isinstance(tables, dict), "tables deve ser um objeto")
    return tables


def cut(tables, focus, depth):
    require(depth >= 0, "A profundidade deve ser zero ou positiva")
    known = set(tables) | {fk["target"] for t in tables.values()
                           for fk in t["foreign_keys"].values()}
    for name in focus:
        if name not in known:
            hint = difflib.get_close_matches(name, sorted(known), n=3)
            raise ValueError(f"Tabela desconhecida no mapa: {name}"
                             + (f" (semelhantes: {', '.join(hint)})" if hint else ""))
    return graph(tables, only=neighborhood(tables, focus, depth), focus=focus)


def structural_value(value, fields, name=None):
    if name in fields:
        return value
    if name is None and isinstance(value, dict):
        return {key: value[key] for key in fields if key in value}
    return None


def html_changes(path):
    if path.name != "catalog.json" or not path.with_name("changes.json").is_file():
        return None
    report = json.loads(path.with_name("changes.json").read_text(encoding="utf-8-sig"))
    baseline = field(report, "baseline", "relatório")
    require(baseline is None or is_name(baseline), "Revisão anterior inválida")
    changes = field(report, "changes", "relatório")
    require(isinstance(changes, list), "Alterações da revisão devem estar em uma lista")
    entries = []
    for change in changes:
        parts = field(change, "path", "alteração")
        kind = field(change, "change", "alteração")
        require(isinstance(parts, list) and parts and all(is_name(p) for p in parts),
                "Caminho da alteração inválido")
        require(kind in ("added", "no_longer_visible", "changed"), "Tipo de alteração inválido")
        entry = {"path": parts, "kind": kind}
        if len(parts) in (3, 4):
            fields = {
                "columns": ("type", "nullable"),
                "foreign_keys": ("target", "columns", "target_columns", "on_update",
                                 "on_delete", "validated", "enforced", "match"),
            }.get(parts[1], ())
            if fields:
                for side in ("before", "after"):
                    if side not in change:
                        continue
                    name = parts[3] if len(parts) == 4 else None
                    if name is None or name in fields:
                        entry[side] = structural_value(change[side], fields, name)
        entries.append(entry)
    return {"baseline": baseline, "changes": entries}


def html_data(path):
    catalog = json.loads(path.read_text(encoding="utf-8-sig"))
    validate(catalog, require_complete=False)
    tables = catalog["tables"]
    scope = catalog["scope"]
    data = {
        "scope": [scope[key] for key in ("project", "environment", "database", "engine")],
        "complete": catalog["complete"],
        "comparison": html_changes(path) if catalog["complete"] else None,
        "tables": [],
        "relations": [],
    }
    for name, table in sorted(tables.items()):
        data["tables"].append({
            "name": name,
            "pk": table["primary_key"],
            "columns": [
                {"name": column, "type": info["type"], "nullable": info["nullable"]}
                for column, info in table["columns"].items()
            ],
        })
        for key, fk in sorted(table["foreign_keys"].items()):
            parents, children, notes = cardinalities(tables, table, fk)
            data["relations"].append({
                "name": key, "source": name, "target": fk["target"],
                "pairs": list(zip(fk["columns"], fk["target_columns"])),
                "parents": parents, "children": children, "notes": notes,
            })
    return data


def export_html(source, output):
    catalog = source / "catalog.json" if source.is_dir() else source
    data = json.dumps(html_data(catalog), ensure_ascii=False, separators=(",", ":"))
    # O parser de HTML reconhece a tag de fechamento mesmo em scripts de dados.
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = Path(__file__).resolve().parents[1] / "assets" / "grafo.html"
    page = template.read_text(encoding="utf-8").replace("__PANAN_CATALOG__", data, 1)
    try:
        with output.open("x", encoding="utf-8") as stream:
            stream.write(page)
    except FileExistsError as error:
        raise ValueError(f"A saída já existe. Escolha um novo arquivo: {output}") from error


def utf8_output():
    # Em pipes do Windows a saída padrão usa a página de código local e corrompe acentos.
    if "PYTHONIOENCODING" in os.environ:
        return
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def parse(argv):
    commands = ("publicar", "recorte", "html", "escopos")
    if argv and argv[0] not in commands and argv[0] not in ("-h", "--help"):
        argv = ["publicar", *argv]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    pub = sub.add_parser("publicar", help="publica uma leitura completa como nova revisão")
    pub.add_argument("catalog", type=Path)
    pub.add_argument("history", type=Path)
    pub.add_argument("--permitir-vazio", action="store_true",
                     help="aceita um escopo sem tabelas")
    pub.add_argument("--permitir-reducao", action="store_true",
                     help="aceita a ausência de objetos da base após confirmar a mudança")
    rec = sub.add_parser("recorte", help="imprime o subgrafo Mermaid em torno de tabelas")
    rec.add_argument("source", type=Path, help="pasta da revisão ou catalog.json")
    rec.add_argument("--tabela", action="append", required=True, dest="focus")
    rec.add_argument("--profundidade", type=int, default=1)
    web = sub.add_parser("html", help="exporta um grafo navegável em HTML offline")
    web.add_argument("source", type=Path, help="pasta da revisão ou catálogo JSON")
    web.add_argument("--saida", type=Path, required=True, help="novo arquivo HTML")
    esc = sub.add_parser("escopos", help="lista os escopos já registrados no histórico")
    esc.add_argument("history", type=Path)
    return parser.parse_args(argv)


def main(argv=None):
    utf8_output()
    args = parse(sys.argv[1:] if argv is None else argv)
    try:
        if args.command == "publicar":
            catalog = json.loads(args.catalog.read_text(encoding="utf-8-sig"))
            destination, warnings = publish(catalog, args.history,
                                            args.permitir_vazio, args.permitir_reducao)
            for warning in warnings:
                print(f"Aviso: {warning}", file=sys.stderr)
            print(destination)
        elif args.command == "recorte":
            print(cut(load_tables(args.source), args.focus, args.profundidade), end="")
        elif args.command == "html":
            export_html(args.source, args.saida)
            print(args.saida)
        else:
            print(encode(known_scopes(args.history)))
    except Refused as error:
        sys.exit(f"Publicação recusada: {error}")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"Operação interrompida: {error}")


if __name__ == "__main__":
    main()
