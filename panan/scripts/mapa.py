"""Publica uma leitura normalizada do catálogo, seu grafo e o diff. Python 3.8+.

Uso:
  python mapa.py <catalogo.json> <historico>          publica uma revisão (padrão)
  python mapa.py publicar <catalogo.json> <historico> [--permitir-vazio] [--permitir-reducao]
                                                      [--manter-definicoes]
  python mapa.py recorte <revisao|catalogo.json> --tabela T [--tabela U] [--profundidade 1]
  python mapa.py html <revisao|catalogo.json> --saida <novo-arquivo.html>
  python mapa.py principais <revisao|catalogo.json> [--limite 8]
  python mapa.py escopos <historico>
"""

import argparse
import base64
import copy
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from itertools import zip_longest
from pathlib import Path

SCOPE_KEYS = ("project", "environment", "engine", "instance", "database", "visibility")
TABLE_DICTS = ("columns", "unique_keys", "foreign_keys", "indexes", "checks")
STAGE_PREFIX = ".stage-"
CATALOG_COLLECTIONS = (*TABLE_DICTS, "triggers", "policies", "invalid_foreign_keys")
HIGHLIGHT_LIMIT = 8
# Definições SQL podem trazer literais sensíveis. O histórico guarda um resumo que revela mudanças.
DIGEST_PREFIX = "sha256:"
DIGEST_PATTERN = re.compile(DIGEST_PREFIX + r"[0-9a-f]{16}")
INDEX_DEFINITIONS = ("sql", "definition", "predicate")
INDEX_ORDER = re.compile(r"\s+(?:(?:ASC|DESC)(?:\s+NULLS\s+(?:FIRST|LAST))?|NULLS\s+(?:FIRST|LAST))\Z",
                         re.IGNORECASE)
DEFINITION_MAPS = ("checks", "triggers", "policies", "partitions")
COLUMN_DEFINITIONS = ("generation", "domain")
# Mudanças nestes campos do documento alteram o texto do catálogo sem alterar o banco.
READER_FIELDS = (("collector", "O coletor"), ("server_version", "A versão do servidor"))
# Nomes que o coletor SQLite gera a partir da definição de CHECKs anônimos e de FKs.
DERIVED_CHECK = re.compile(r"check\((.*)\)('*)", re.DOTALL)
DERIVED_FK = re.compile(r"fk\(.*\) -> .*\(.*\)'*", re.DOTALL)
SQLITE_FK_COLLECTIONS = ("foreign_keys", "invalid_foreign_keys")
LAST_READING = "last_reading.json"
PRIVATE_DIR = 0o700
PRIVATE_FILE = 0o600
SCRIPT_HASH = "__PANAN_SCRIPT_HASH__"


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
        for check in table["checks"].values():
            require(isinstance(check, (str, dict)),
                    f"{where}.checks deve associar cada nome a um texto ou objeto")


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
        # O InnoDB do MySQL 8.0 aceita FK para colunas indexadas sem unicidade. A partir do 8.4,
        # restrict_fk_on_non_standard_key recusa novas FKs assim, mas esquemas antigos as mantêm.
        top = "N"
        notes.append("alvo sem chave única declarada")
    equality_columns = fk["columns"]
    if fk.get("period") is True:
        # Uma FK temporal exige cobertura do intervalo, que pode vir de várias linhas do pai.
        top = "N"
        notes.append("FK temporal, o intervalo do filho pode abranger várias linhas do pai")
        # A coluna PERIOD é a última. Apenas as anteriores são comparadas por igualdade.
        equality_columns = equality_columns[:-1]
    if is_name(fk.get("problem")):
        notes.append(f"FK com problema, {fk['problem']}")

    if optional or enforced is not True or validated is not True:
        lower = "0"
    elif required:
        lower = "1"
    else:
        lower = "?"
    parents = "1" if lower == top == "1" else f"{lower}..{top}"
    unique = any(key <= set(equality_columns) for key in unique_sets(table))
    return parents, "0..1" if unique else "0..N", notes


def invalid_relations(table):
    """FKs fora de foreign_keys por inconsistência, como (nome, alvo, pares de colunas, motivo)."""
    found = table.get("invalid_foreign_keys")
    for name, fk in sorted(found.items()) if isinstance(found, dict) else ():
        if not isinstance(fk, dict) or not is_name(fk.get("target")):
            continue
        sides = [fk[key] if isinstance(fk.get(key), list) else []
                 for key in ("columns", "target_columns")]
        pairs = [[str(side or "?") for side in pair] for pair in zip_longest(*sides)]
        reason = fk["problem"] if is_name(fk.get("problem")) else "motivo não informado"
        yield name, fk["target"], pairs, f"FK inválida, {reason}"


def linked_tables(table):
    """Alvos das FKs da tabela, inclusive das inválidas."""
    return {fk["target"] for fk in table["foreign_keys"].values()} | {
        target for _, target, _, _ in invalid_relations(table)}


def broken_relations(tables):
    for name, table in sorted(tables.items()):
        for key, fk in sorted(table["foreign_keys"].items()):
            if is_name(fk.get("problem")):
                yield f"{name}: {key} ({fk['problem']})"
        for key, _, _, reason in invalid_relations(table):
            yield f"{name}: {key} ({reason})"


def neighborhood(tables, focus, depth):
    """Tabelas a até `depth` arestas de FK das tabelas em foco, em qualquer direção."""
    adjacency = {}
    for name, table in tables.items():
        for target in linked_tables(table):
            adjacency.setdefault(name, set()).add(target)
            adjacency.setdefault(target, set()).add(name)
    seen = set(focus)
    frontier = set(focus)
    for _ in range(depth):
        frontier = {n for node in frontier for n in adjacency.get(node, ())} - seen
        seen |= frontier
    return seen


def graph(tables, only=None, focus=()):
    names = sorted(set(tables).union(*map(linked_tables, tables.values())))
    if only is not None:
        names = [n for n in names if n in only]
    ids = {name: f"t{i}" for i, name in enumerate(names)}
    lines = ["flowchart LR"]
    lines.append("  %% FK: filho --> pai. N = vários possíveis. ? = limite desconhecido. "
                 "Tracejada = FK com problema.")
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
            arrow = "-.->" if is_name(fk.get("problem")) else "-->"
            lines.append(f'  {ids[name]} {arrow}|"{label(detail)}"| {ids[fk["target"]]}')
        for key, target, pairs, reason in invalid_relations(table):
            if name not in ids or target not in ids:
                omitted += name in ids or target in ids
                continue
            columns = ", ".join(" → ".join(pair) for pair in pairs)
            lines.append(f'  {ids[name]} -.->|"{label(f"{key}: {columns} / {reason}")}"| '
                         f'{ids[target]}')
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


def digest(value):
    if isinstance(value, str) and DIGEST_PATTERN.fullmatch(value):
        return value
    return DIGEST_PREFIX + hashlib.sha256(encode(value).encode()).hexdigest()[:16]


def protected_check_key(name, check):
    """Conserva o sufixo de duplicatas e confirma que o nome veio da definição."""
    match = DERIVED_CHECK.fullmatch(name)
    if match is None:
        return None
    expression, suffix = match.groups()
    definition = check.get("definition") if isinstance(check, dict) else check
    if not isinstance(definition, str):
        return None
    summary = digest(definition)
    if expression != definition and digest(expression) != summary:
        return None
    return f"check({summary}){suffix}"


def protect(tables, engine=""):
    """Troca as definições SQL por resumos estáveis. Nomes, tipos e defaults ficam legíveis."""
    tables = copy.deepcopy(tables)
    for table in tables.values():
        if not isinstance(table, dict):
            continue
        if table.get("ddl") is not None:
            table["ddl"] = digest(table["ddl"])
        columns = table.get("columns") or {}
        for column in columns.values():
            for key in COLUMN_DEFINITIONS:
                if isinstance(column, dict) and column.get(key) is not None:
                    column[key] = digest(column[key])
        plain_columns = set(columns)
        plain_columns.update('"' + column.replace('"', '""') + '"' for column in columns)
        for index in (table.get("indexes") or {}).values():
            if not isinstance(index, dict):
                continue
            for key in INDEX_DEFINITIONS:
                if index.get(key) is not None:
                    index[key] = digest(index[key])
            # Os coletores podem registrar expressões SQL na mesma lista usada para nomes.
            if isinstance(index.get("columns"), list):
                index["columns"] = [
                    part if isinstance(part, str) and
                    (part in plain_columns or INDEX_ORDER.sub("", part) in plain_columns)
                    else digest(part)
                    for part in index["columns"]
                ]
        for kind in DEFINITION_MAPS:
            items = table.get(kind)
            if not isinstance(items, dict):
                continue
            for name, item in sorted(items.items()):
                if engine == "sqlite" and kind == "checks":
                    protected_name = protected_check_key(name, item)
                    if protected_name is not None and protected_name != name:
                        while protected_name in items:
                            protected_name += "'"
                        del items[name]
                        name = protected_name
                if isinstance(item, dict):
                    if item.get("definition") is not None:
                        item["definition"] = digest(item["definition"])
                elif item is not None:
                    item = digest(item)
                items[name] = item
    return tables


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
        latest = versions[-1] if versions else None
        found.append({"id": history.name, "scope": scope, "revisions": len(versions),
                      "latest": str(latest) if latest else None,
                      "last_reading": last_reading(history, latest.name) if latest else None})
    return found


def last_reading(history, revision):
    try:
        reading = json.loads((history / LAST_READING).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(reading, dict) and reading.get("revision") == revision:
        return reading
    # Uma leitura concorrente pode ter registrado a data de uma revisão já substituída.
    return None


def record_reading(history, revision, when, changed, warnings):
    """Registra a data da última leitura completa, mesmo quando ela não gera revisão."""
    temp = None
    try:
        fd, temp = tempfile.mkstemp(prefix=".leitura-", dir=history)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(encode({"revision": revision, "observed_at": when,
                                 "changed": changed}) + "\n")
        os.replace(temp, history / LAST_READING)
    except OSError as error:
        # A revisão já está publicada; a falha só deixa de atualizar a data.
        warnings.append(f"A data da leitura não foi registrada em {LAST_READING}: {error}")
        if temp:
            try:
                Path(temp).unlink(missing_ok=True)
            except OSError as cleanup_error:
                warnings.append(f"O arquivo temporário da leitura não foi removido: {cleanup_error}")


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


def sqlite_generated_names(collection, kind):
    if not isinstance(collection, dict):
        return set()
    if kind == "checks":
        return {name for name, item in collection.items()
                if protected_check_key(name, item) is not None}
    return {name for name in collection if DERIVED_FK.fullmatch(name) is not None}


def sqlite_generated_constraints(table):
    checks = sqlite_generated_names(table.get("checks", {}), "checks")
    foreign_keys = set().union(*(sqlite_generated_names(table.get(kind, {}), kind)
                                 for kind in SQLITE_FK_COLLECTIONS))
    return {"CHECK": checks, "FK": foreign_keys}


def sqlite_disappeared_warnings(old_tables, new_tables):
    for table_name in sorted(old_tables):
        before = sqlite_generated_constraints(old_tables[table_name])
        after = sqlite_generated_constraints(new_tables.get(table_name, {}))
        for kind, names in before.items():
            disappeared = names - after[kind]
            if disappeared:
                display_names = ", ".join(repr(name) for name in sorted(disappeared)[:10])
                if len(disappeared) > 10:
                    display_names += " ..."
                yield (f"Identificadores gerados de {kind} ausentes em {table_name!r} "
                       f"({len(disappeared)} no total, {display_names}). "
                       "Confira a migration ou o DDL para distinguir alteração de remoção.")


def missing_catalog_objects(old_tables, new_tables, engine=""):
    for table_name in sorted(old_tables.keys() & new_tables.keys()):
        old = old_tables[table_name]
        new = new_tables[table_name]
        generated_losses = {"checks": 0, "foreign_keys": 0}
        for kind in CATALOG_COLLECTIONS:
            before = old.get(kind, {})
            after = new.get(kind, {})
            if isinstance(before, dict) and isinstance(after, dict):
                removed = before.keys() - after.keys()
                if engine == "sqlite" and (kind == "checks" or kind in SQLITE_FK_COLLECTIONS):
                    before_generated = sqlite_generated_names(before, kind)
                    after_generated = sqlite_generated_names(after, kind)
                    # Uma chave reaproveitada por um CHECK anônimo não preserva um nome explícito.
                    removed |= after_generated & before.keys()
                    removed -= before_generated
                    # Validar ou reparar a FK pode movê-la entre as duas coleções.
                    category = "checks" if kind == "checks" else "foreign_keys"
                    generated_losses[category] += len(before_generated) - len(after_generated)
                for name in sorted(removed):
                    yield f"{table_name}.{kind}[{name!r}]", 1
        # Os nomes derivados mudam junto com a definição e podem expor expressões SQL.
        for kind, lost in generated_losses.items():
            if lost > 0:
                yield f"{table_name}.{kind}[{lost} sem nome próprio]", lost
        for name in sorted(set(old["primary_key"]) - set(new["primary_key"])):
            yield f"{table_name}.primary_key[{name!r}]", 1


def guard_baseline(old_tables, new_tables, allow_empty, allow_shrink, engine=""):
    if not new_tables and not allow_empty:
        raise Refused(
            "A leitura não contém tabelas. Isso costuma indicar banco, esquema ou permissão "
            "errados. Confirme o alvo e o alcance da conta; use --permitir-vazio somente se o "
            "escopo estiver realmente vazio.")
    if allow_shrink:
        return
    vanished = sorted(old_tables.keys() - new_tables.keys())
    missing_objects = list(missing_catalog_objects(old_tables, new_tables, engine))
    missing = [*vanished, *(name for name, _ in missing_objects)]
    if missing:
        sample = ", ".join(missing[:10]) + (" ..." if len(missing) > 10 else "")
        total = len(vanished) + sum(count for _, count in missing_objects)
        raise Refused(
            f"{total} objeto(s) da linha de base deixaram de aparecer, incluindo "
            f"{len(vanished)} de {len(old_tables)} tabelas ({sample}). Confirme a identidade e "
            "as permissões do alvo e verifique a alteração de esquema antes de usar "
            "--permitir-reducao. A linha de base foi preservada.")


def reader_warnings(old, new, revision):
    """Avisa quando a diferença pode vir da forma de ler, e não de uma mudança do esquema."""
    for key, subject in READER_FIELDS:
        before, after = old.get(key), new.get(key)
        if before != after:
            yield (f"{subject} mudou de {before or 'não registrado'} para "
                   f"{after or 'não registrado'} desde a revisão {revision}. Parte das diferenças "
                   "pode vir da forma de leitura. Confirme cada uma na migration ou no DDL antes "
                   "de tratá-la como mudança do esquema.")


def publish(catalog, root, allow_empty=False, allow_shrink=False, keep_definitions=False):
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
    engine = catalog["scope"]["engine"].casefold()
    guard_baseline(old_tables, catalog["tables"], allow_empty, allow_shrink, engine)
    # A comparação usa sempre os resumos, inclusive diante de uma base antiga em texto.
    old_view = protect(old_tables, engine)
    new_view = protect(catalog["tables"], engine)
    changes = list(diff(old_view, new_view)) if last else []
    now = datetime.now(timezone.utc).isoformat()
    if last and not changes:
        record_reading(history, last.name, now, False, warnings)
        warnings.append(
            f"A leitura não trouxe diferenças nos objetos cobertos em relação à revisão "
            f"{last.name}. Nenhuma revisão nova foi criada. Objetos que o coletor não lê, como "
            "views, não entram na comparação.")
        if keep_definitions:
            warnings.append("A opção --manter-definicoes só afeta novas revisões. "
                            "A revisão existente foi preservada.")
        return last, warnings
    if last:
        warnings.extend(reader_warnings(old, catalog, last.name))
    if last and engine == "sqlite":
        warnings.extend(sqlite_disappeared_warnings(old_view, new_view))
    report = {"baseline": last.name if last else None, "changes": changes,
              "summary": summarize(old_view, new_view, changes) if last else None,
              "published_at": now}
    stored = catalog if keep_definitions else dict(catalog, tables=new_view)
    destination = history / f"{int(last.name) + 1 if last else 1:012d}"
    # Publicar os três arquivos de uma vez. Uma corrida nunca sobrescreve a outra leitura.
    # Diretórios novos ficam restritos ao dono; o Windows ignora esse modo.
    root.mkdir(mode=PRIVATE_DIR, parents=True, exist_ok=True)
    history.mkdir(mode=PRIVATE_DIR, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=STAGE_PREFIX, dir=history))
    try:
        bundle = stage / "bundle"
        bundle.mkdir(mode=PRIVATE_DIR)
        for filename, value in (("catalog.json", stored), ("changes.json", report)):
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
    record_reading(history, destination.name, now, True, warnings)
    return destination, warnings


def catalog_path(source):
    return source / "catalog.json" if source.is_dir() else source


def load_tables(source):
    catalog = json.loads(catalog_path(source).read_text(encoding="utf-8-sig"))
    tables = field(catalog, "tables", "catálogo")
    require(isinstance(tables, dict), "tables deve ser um objeto")
    return tables


def rank_tables(tables, limit=HIGHLIGHT_LIMIT):
    """Ordena tabelas por relações declaradas com vizinhas distintas do catálogo."""
    require(limit >= 0, "O limite deve ser zero ou positivo")
    incoming = {name: set() for name in tables}
    outgoing = {}
    for name, table in tables.items():
        targets = {fk["target"] for fk in table["foreign_keys"].values()}
        neighbors = {target for target in targets if target in tables and target != name}
        outgoing[name] = neighbors
        for target in neighbors:
            incoming[target].add(name)

    ranking = []
    for name in tables:
        sources, targets = incoming[name], outgoing[name]
        degree = len(sources | targets)
        if degree:
            ranking.append({
                "name": name,
                "degree": degree,
                "incoming": len(sources),
                "outgoing": len(targets),
            })
    ranking.sort(key=lambda entry: (-entry["degree"], -entry["incoming"], entry["name"]))
    return ranking[:limit]


def cut(tables, focus, depth):
    require(depth >= 0, "A profundidade deve ser zero ou positiva")
    known = set(tables).union(*map(linked_tables, tables.values()))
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


def html_changes(path, engine):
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
        if engine.casefold() == "sqlite" and len(parts) >= 3 and parts[1] == "checks":
            check = DERIVED_CHECK.fullmatch(parts[2])
            if check:
                expression, suffix = check.groups()
                parts = [*parts[:2], f"CHECK sem nome ({digest(expression)}){suffix}", *parts[3:]]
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
        "comparison": html_changes(path, scope["engine"]) if catalog["complete"] else None,
        "highlights": rank_tables(tables),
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
                "kind": "foreign_keys", "broken": is_name(fk.get("problem")),
            })
        for key, target, pairs, reason in invalid_relations(table):
            data["relations"].append({
                "name": key, "source": name, "target": target, "pairs": pairs,
                "parents": "?", "children": "?", "notes": [reason],
                "kind": "invalid_foreign_keys", "broken": True,
            })
    return data


def export_html(source, output):
    catalog = catalog_path(source)
    data = json.dumps(html_data(catalog), ensure_ascii=False, separators=(",", ":"))
    # O parser de HTML reconhece a tag de fechamento mesmo em scripts de dados.
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = Path(__file__).resolve().parents[1] / "assets" / "grafo.html"
    page = template.read_text(encoding="utf-8")
    # A política de conteúdo só executa o programa do modelo, identificado pelo hash.
    program = re.search(r"<script>(.*?)</script>", page, re.DOTALL)
    require(program is not None, "O modelo HTML não contém o programa de navegação")
    script_hash = base64.b64encode(hashlib.sha256(program.group(1).encode("utf-8")).digest())
    page = page.replace(SCRIPT_HASH, script_hash.decode("ascii"), 1)
    page = page.replace("__PANAN_CATALOG__", data, 1)
    try:
        with create_private(output) as stream:
            stream.write(page)
    except FileExistsError as error:
        raise ValueError(f"A saída já existe. Escolha um novo arquivo: {output}") from error


def create_private(path):
    """Cria um arquivo novo, legível só pelo dono, sem sobrescrever outro."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    return os.fdopen(os.open(path, flags, PRIVATE_FILE), "w", encoding="utf-8")


def find_windows_git(folder):
    """Procura o executável Git em caminhos absolutos fora do projeto investigado."""
    target = Path(folder)
    current = Path.cwd().resolve()
    excluded = {target}
    for directory in (target, current):
        repository = next((parent for parent in (directory, *directory.parents)
                           if (parent / ".git").exists()), None)
        if repository is not None:
            excluded.add(repository)
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        directory = Path(entry.strip('"'))
        if not directory.is_absolute():
            continue
        try:
            executable = (directory / "git.exe").resolve()
            if executable.parent != current and excluded.isdisjoint(executable.parents) and executable.is_file():
                return str(executable)
        except (OSError, RuntimeError):
            continue
    return None


def versioned_by_git(path):
    """Raiz do repositório quando o caminho cai numa pasta do Git sem regra de exclusão."""
    # O caminho real evita nomes curtos do Windows, que o Git trataria como outro diretório.
    target = os.path.realpath(path)
    folder = target
    while not os.path.isdir(folder):
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent
    try:
        executable = find_windows_git(folder) if os.name == "nt" else "git"
        if executable is None:
            return None
        # Leitura de configuração com core.fsmonitor desligado para evitar hooks do projeto.
        git = [executable, "-c", "core.fsmonitor=false", "-C", folder]
        top = subprocess.run([*git, "rev-parse", "--show-toplevel"], capture_output=True,
                             encoding="utf-8", errors="replace", timeout=5)
        if top.returncode != 0:
            return None
        ignored = subprocess.run([*git, "check-ignore", "-q", "--", target],
                                 capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if ignored.returncode != 1:
        return None
    return top.stdout.strip() or None


def warn_if_versioned(path):
    repository = versioned_by_git(path)
    if repository:
        print(f"Aviso: {path} fica no repositório Git {repository} sem regra de exclusão. "
              "Acrescente o caminho ao .gitignore ou use um diretório privado fora do "
              "repositório.", file=sys.stderr)


def utf8_output():
    # Em pipes do Windows a saída padrão usa a página de código local e corrompe acentos.
    if "PYTHONIOENCODING" in os.environ:
        return
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def parse(argv):
    commands = ("publicar", "recorte", "html", "principais", "escopos")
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
    pub.add_argument("--manter-definicoes", action="store_true",
                     help="grava definições SQL em texto somente ao criar uma nova revisão")
    rec = sub.add_parser("recorte", help="imprime o subgrafo Mermaid em torno de tabelas")
    rec.add_argument("source", type=Path, help="pasta da revisão ou catalog.json")
    rec.add_argument("--tabela", action="append", required=True, dest="focus")
    rec.add_argument("--profundidade", type=int, default=1)
    web = sub.add_parser("html", help="exporta um grafo navegável em HTML offline")
    web.add_argument("source", type=Path, help="pasta da revisão ou catálogo JSON")
    web.add_argument("--saida", type=Path, required=True, help="novo arquivo HTML")
    central = sub.add_parser("principais", help="lista as tabelas com mais vizinhas por FK")
    central.add_argument("source", type=Path, help="pasta da revisão ou catálogo JSON")
    central.add_argument("--limite", type=int, default=HIGHLIGHT_LIMIT,
                         help="número máximo de tabelas listadas")
    esc = sub.add_parser("escopos", help="lista os escopos já registrados no histórico")
    esc.add_argument("history", type=Path)
    return parser.parse_args(argv)


def main(argv=None):
    utf8_output()
    args = parse(sys.argv[1:] if argv is None else argv)
    try:
        if args.command == "publicar":
            catalog = json.loads(args.catalog.read_text(encoding="utf-8-sig"))
            destination, warnings = publish(catalog, args.history, args.permitir_vazio,
                                            args.permitir_reducao, args.manter_definicoes)
            broken = list(broken_relations(catalog["tables"]))
            if broken:
                warnings.append(f"{len(broken)} FK(s) com problema no esquema: "
                                + "; ".join(broken[:10]) + (" ..." if len(broken) > 10 else ""))
            for warning in warnings:
                print(f"Aviso: {warning}", file=sys.stderr)
            warn_if_versioned(args.history)
            print(destination)
        elif args.command == "recorte":
            print(cut(load_tables(args.source), args.focus, args.profundidade), end="")
        elif args.command == "html":
            export_html(args.source, args.saida)
            warn_if_versioned(args.saida)
            print(args.saida)
        elif args.command == "principais":
            catalog = json.loads(catalog_path(args.source).read_text(encoding="utf-8-sig"))
            validate(catalog, require_complete=False)
            print(encode({
                "complete": catalog["complete"],
                "tables": rank_tables(catalog["tables"], args.limite),
            }))
        else:
            print(encode(known_scopes(args.history)))
    except Refused as error:
        sys.exit(f"Publicação recusada: {error}")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"Operação interrompida: {error}")


if __name__ == "__main__":
    main()
