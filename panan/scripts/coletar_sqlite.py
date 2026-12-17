"""Lê o catálogo de um arquivo SQLite em modo somente leitura e grava o formato portátil 1.

Uso:
  python coletar_sqlite.py <arquivo.db> --projeto P --ambiente E [--saida leitura.json]

Python 3.8+, biblioteca padrão. O banco é aberto em modo de leitura. A saída
JSON requer um caminho novo e preserva arquivos existentes.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

# Mude ao alterar o que é lido ou a forma do texto. O mapa.py avisa sobre a troca na comparação.
COLLECTOR = "sqlite/2"
ASCII_LOWER = {upper: upper + 32 for upper in range(ord("A"), ord("Z") + 1)}
FK_NOTE = ("O SQLite só impõe FKs nas conexões que executam PRAGMA foreign_keys=ON; "
           "confira a configuração da aplicação antes de tratar uma FK como garantia.")


def tokens(sql):
    """Tokens SQL (tipo, texto, início, fim) sem comentários e respeitando citações."""
    i, n = 0, len(sql)
    closers = {"'": "'", '"': '"', "`": "`", "[": "]"}
    while i < n:
        ch = sql[i]
        if ch.isspace():
            i += 1
        elif sql.startswith("--", i):
            end = sql.find("\n", i)
            i = n if end < 0 else end + 1
        elif sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            i = n if end < 0 else end + 2
        elif ch in closers:
            close = closers[ch]
            j = i + 1
            while j < n:
                if sql[j] == close:
                    if close != "]" and j + 1 < n and sql[j + 1] == close:
                        j += 2
                        continue
                    break
                j += 1
            yield ("string" if ch == "'" else "name", sql[i:j + 1], i, min(j + 1, n))
            i = j + 1
        elif ch.isalnum() or ch == "_" or ord(ch) > 127:
            j = i
            while j < n and (sql[j].isalnum() or sql[j] in "_$" or ord(sql[j]) > 127):
                j += 1
            yield ("word", sql[i:j], i, j)
            i = j
        else:
            yield ("punct", ch, i, i + 1)
            i += 1


def unquote(text):
    if text[:1] in "\"`" and text[-1:] == text[:1]:
        return text[1:-1].replace(text[0] * 2, text[0])
    if text[:1] == "[" and text[-1:] == "]":
        return text[1:-1]
    return text


def matching(toks, start):
    """Índice do ')' que fecha o '(' em toks[start]."""
    depth = 0
    for k in range(start, len(toks)):
        if toks[k][1] == "(":
            depth += 1
        elif toks[k][1] == ")":
            depth -= 1
            if depth == 0:
                return k
    return None


def checks_from_ddl(sql):
    toks = list(tokens(sql or ""))
    found = {}
    for k, (kind, text, _, _) in enumerate(toks):
        if kind != "word" or text.upper() != "CHECK":
            continue
        if k + 1 >= len(toks) or toks[k + 1][1] != "(":
            continue
        close = matching(toks, k + 1)
        if close is None:
            continue
        expression = sql[toks[k + 1][3]:toks[close][2]].strip()
        name = None
        if k >= 2 and toks[k - 2][0] == "word" and toks[k - 2][1].upper() == "CONSTRAINT":
            name = unquote(toks[k - 1][1])
        key = name or f"check({expression})"
        while key in found:
            key += "'"
        found[key] = {"definition": expression}
    return found


def table_options(sql):
    toks = list(tokens(sql or ""))
    first = next((k for k, t in enumerate(toks) if t[1] == "("), None)
    close = matching(toks, first) if first is not None else None
    words = [t[1].upper() for t in toks[close + 1:]] if close is not None else []
    return {"without_rowid": "ROWID" in words and "WITHOUT" in words, "strict": "STRICT" in words}


def index_parts(sql):
    """Partes da lista de colunas e predicado de um CREATE INDEX."""
    toks = list(tokens(sql or ""))
    on = next((k for k, t in enumerate(toks) if t[0] == "word" and t[1].upper() == "ON"), None)
    if on is None:
        return None, None
    first = next((k for k in range(on, len(toks)) if toks[k][1] == "("), None)
    close = matching(toks, first) if first is not None else None
    if close is None:
        return None, None
    parts, depth, begin = [], 0, toks[first][3]
    for k in range(first + 1, close):
        text = toks[k][1]
        depth += text == "("
        depth -= text == ")"
        if text == "," and depth == 0:
            parts.append(sql[begin:toks[k][2]].strip())
            begin = toks[k][3]
    parts.append(sql[begin:toks[close][2]].strip())
    where = next((k for k in range(close + 1, len(toks))
                  if toks[k][0] == "word" and toks[k][1].upper() == "WHERE"), None)
    predicate = sql[toks[where][3]:].strip().rstrip(";").strip() if where is not None else None
    return parts, predicate


def qualified(name):
    if "." in name or '"' in name:
        return 'main."' + name.replace('"', '""') + '"'
    return f"main.{name}"


def fold(name):
    """Compara nomes como o SQLite, que ignora a caixa somente nas letras ASCII."""
    return name.translate(ASCII_LOWER)


def is_parent_key(parent, refs):
    """O SQLite só aceita como destino a PK inteira ou as colunas de um índice único completo."""
    if sorted(r[1] for r in parent["columns"] if r[5]) == sorted(refs):
        return True
    # O índice também precisa usar a collation da coluna, que os PRAGMAs lidos aqui não informam.
    return any(unique and not partial
               and sorted(r[2] or "" for r in info if r[5]) == sorted(refs)
               for _, unique, _, partial, info, _ in parent["indexes"])


def unique_name(base, taken):
    name = base
    while name in taken:
        name += "'"
    return name


def collect(path, scope):
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo SQLite não encontrado: {path}")
    uri = path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, isolation_level=None)
    notes = [FK_NOTE]
    complete = True
    try:
        # Arquivos de terceiros não devem disparar funções declaradas no próprio esquema.
        # Versões do SQLite anteriores à 3.31 ignoram esse PRAGMA.
        conn.execute("PRAGMA trusted_schema = OFF")
        conn.execute("BEGIN")  # uma leitura consistente para todo o catálogo
        rows = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\' ORDER BY name").fetchall()
        real_names = {fold(name): name for name, _ in rows}
        try:
            listed = {r[1]: {"without_rowid": bool(r[4]), "strict": bool(r[5])}
                      for r in conn.execute("PRAGMA main.table_list") if r[0] == "main"}
        except sqlite3.DatabaseError:
            listed = {}
        raw = {}
        for name, sql in rows:
            quoted = '"' + name.replace('"', '""') + '"'
            entry = {"sql": sql, "virtual": (sql or "").upper().startswith("CREATE VIRTUAL")}
            entry["options"] = listed.get(name) or table_options(sql)
            try:
                try:
                    entry["columns"] = conn.execute(f"PRAGMA main.table_xinfo({quoted})").fetchall()
                except sqlite3.OperationalError as error:
                    if "no such module" in str(error):
                        raise
                    entry["columns"] = [(*r, 0) for r in
                                        conn.execute(f"PRAGMA main.table_info({quoted})")]
                entry["fks"] = conn.execute(f"PRAGMA main.foreign_key_list({quoted})").fetchall()
                entry["indexes"] = []
                for _, index, unique, origin, partial in conn.execute(
                        f"PRAGMA main.index_list({quoted})").fetchall():
                    qi = '"' + index.replace('"', '""') + '"'
                    info = conn.execute(f"PRAGMA main.index_xinfo({qi})").fetchall()
                    idx_sql = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'index' "
                                           "AND name = ?", (index,)).fetchone()
                    entry["indexes"].append((index, bool(unique), origin, bool(partial), info,
                                             idx_sql[0] if idx_sql else None))
                # tbl_name guarda o nome como foi escrito no CREATE TRIGGER.
                entry["triggers"] = dict(conn.execute(
                    "SELECT name, sql FROM sqlite_master WHERE type = 'trigger' "
                    "AND tbl_name = ? COLLATE NOCASE ORDER BY name", (name,)).fetchall())
            except sqlite3.DatabaseError as error:
                complete = False
                notes.append(f"Não foi possível ler a tabela {name}: {error}")
                continue
            raw[name] = entry
        conn.execute("ROLLBACK")
    finally:
        conn.close()

    tables = {}
    for name, entry in raw.items():
        options = entry["options"]
        pk_origin = any(origin == "pk" for _, _, origin, _, _, _ in entry["indexes"])
        pk_cols = [r[1] for r in sorted((r for r in entry["columns"] if r[5]), key=lambda r: r[5])]
        rowid_alias = (not options["without_rowid"] and not entry["virtual"] and len(pk_cols) == 1
                       and not pk_origin)
        columns = {}
        for cid, col, decl, notnull, default, pk, hidden in entry["columns"]:
            info = {"type": decl or "(sem tipo declarado)", "default": default,
                    # Em tabelas rowid comuns a PK aceita NULL, exceto o alias do rowid.
                    "nullable": not (notnull or (rowid_alias and pk))}
            if hidden in (2, 3):
                info["generated"] = "stored" if hidden == 3 else "virtual"
            elif hidden == 1:
                info["hidden"] = True
            columns[col] = info
        table = {"columns": columns, "primary_key": pk_cols, "unique_keys": {},
                 "foreign_keys": {}, "indexes": {}, "checks": checks_from_ddl(entry["sql"]),
                 "ddl": entry["sql"], "triggers": entry["triggers"]}
        if options["without_rowid"]:
            table["without_rowid"] = True
        if options["strict"]:
            table["strict"] = True
        if entry["virtual"]:
            table["virtual"] = True
        for index, unique, origin, partial, info, idx_sql in entry["indexes"]:
            keys = sorted((r for r in info if r[5]), key=lambda r: r[0])
            parts, predicate = index_parts(idx_sql) if idx_sql else (None, None)
            names = []
            for pos, (_, cid, col, _, _, _) in enumerate(keys):
                if col is not None:
                    names.append(col)
                elif cid == -2 and parts and pos < len(parts):
                    names.append(parts[pos])
                else:
                    names.append("(expressão)" if cid == -2 else "rowid")
            plain = all(r[1] >= 0 for r in keys)
            if index.startswith("sqlite_autoindex_"):
                base = ("pk" if origin == "pk" else "unique") + "(" + ", ".join(names) + ")"
                index_key = unique_name(base, table["indexes"])
            else:
                index_key = index
            spec = {"columns": names, "unique": unique, "origin": origin,
                    "descending": [bool(r[3]) for r in keys],
                    "collations": [r[4] for r in keys]}
            if partial:
                spec["predicate"] = predicate or "(predicado não recuperado do DDL)"
            if idx_sql:
                spec["sql"] = idx_sql
            table["indexes"][index_key] = spec
            if unique and origin != "pk" and not partial and plain:
                table["unique_keys"][unique_name(index_key, table["unique_keys"])] = names
        grouped = {}
        for fid, seq, target, src, dst, on_update, on_delete, match in entry["fks"]:
            grouped.setdefault(fid, []).append((seq, target, src, dst, on_update, on_delete, match))
        for fid in sorted(grouped):
            parts = sorted(grouped[fid])
            target_raw = parts[0][1]
            target_name = real_names.get(fold(target_raw), target_raw)
            src = [p[2] for p in parts]
            refs = [p[3] for p in parts]
            parent = raw.get(target_name)
            no_table = (None if fold(target_raw) in real_names
                        else "o destino não é uma tabela deste arquivo")
            # `invalid` tira a FK do mapa de chaves. `problem` mantém a FK e explica a falha.
            invalid = problem = None
            if any(r is None for r in refs):
                # Destino omitido referencia a PK ordenada do pai.
                parent_pk = ([r[1] for r in sorted((r for r in parent["columns"] if r[5]),
                                                   key=lambda r: r[5])] if parent else [])
                if len(parent_pk) == len(src):
                    refs = parent_pk
                else:
                    invalid = no_table or "destino omitido e PK do pai incompatível"
            elif parent:
                actual = {fold(r[1]): r[1] for r in parent["columns"]}
                unknown = [r for r in refs if fold(r) not in actual]
                refs = [actual.get(fold(r), r) for r in refs]
                if unknown:
                    invalid = f"coluna de destino inexistente: {', '.join(unknown)}"
                elif len(set(refs)) < len(refs):
                    invalid = "coluna de destino repetida"
                elif not is_parent_key(parent, refs):
                    problem = "destino sem chave primária ou única correspondente"
            else:
                # Um alvo inexistente continua como FK; o grafo o marca como externo ao mapa.
                problem = no_table
            spec = {"columns": src, "target": qualified(target_name), "target_columns": refs,
                    "match": parts[0][6] or "NONE", "on_update": parts[0][4],
                    "on_delete": parts[0][5]}
            base = f"fk({', '.join(src)}) -> {target_name}({', '.join(r or '?' for r in refs)})"
            if invalid or problem:
                spec["problem"] = invalid or problem
                notes.append(f"FK inválida em {name}: {base} ({invalid or problem}); o SQLite "
                             "rejeita escritas nas tabelas envolvidas quando as FKs estão ativas.")
            if invalid:
                broken = table.setdefault("invalid_foreign_keys", {})
                broken[unique_name(base, broken)] = spec
                continue
            table["foreign_keys"][unique_name(base, table["foreign_keys"])] = spec
        tables[qualified(name)] = table

    return {"format": 1, "complete": complete, "collector": COLLECTOR, "scope": scope,
            "tables": tables, "notes": notes}


def utf8_output():
    if "PYTHONIOENCODING" in os.environ:
        return
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def main(argv=None):
    utf8_output()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("database", type=Path)
    parser.add_argument("--projeto", required=True)
    parser.add_argument("--ambiente", required=True)
    parser.add_argument("--instancia", help="identificador lógico; padrão: hash do caminho resolvido")
    parser.add_argument("--banco", help="identificador lógico; padrão: nome do arquivo")
    parser.add_argument("--visibilidade", default="arquivo-somente-leitura")
    parser.add_argument("--saida", type=Path, help="novo arquivo JSON; padrão: saída padrão")
    args = parser.parse_args(argv)
    try:
        database = args.database.resolve()
        instance = args.instancia
        if instance is None:
            fingerprint = hashlib.sha256(os.fsencode(database)).hexdigest()[:24]
            instance = f"sqlite-local:{fingerprint}"
        scope = {"project": args.projeto, "environment": args.ambiente, "engine": "sqlite",
                 "instance": instance, "database": args.banco or database.name,
                 "schemas": ["main"], "visibility": args.visibilidade}
        catalog = collect(database, scope)
    except (OSError, sqlite3.Error) as error:
        sys.exit(f"Coleta interrompida: {error}")
    text = json.dumps(catalog, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if args.saida:
        try:
            # Arquivo novo, legível só pelo dono. O Windows ignora esse modo.
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
            with os.fdopen(os.open(args.saida, flags, 0o600), "w", encoding="utf-8") as output:
                output.write(text)
        except FileExistsError:
            sys.exit("A saída já existe. Escolha um caminho novo para o JSON.")
        except OSError as error:
            sys.exit(f"Falha ao gravar a saída: {error}")
        print(args.saida)
    else:
        sys.stdout.write(text)
    for note in catalog["notes"]:
        if note != FK_NOTE:
            print(f"Aviso: {note}", file=sys.stderr)
    if not catalog["complete"]:
        print("Aviso: coleta parcial; mapa.py recusará publicá-la como linha de base.",
              file=sys.stderr)


if __name__ == "__main__":
    main()
