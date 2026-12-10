"""Monta e inspeciona uma iteração de avaliação da skill panan.

python -I preparar_iteracao.py montar <n>
    Copia files/ de cada caso para iteration-<n>/<caso>/<config>/projeto e grava
    eval_metadata.json e o hash dos bancos antes da execução. Requer um número de iteração novo.

python -I preparar_iteracao.py extrair <n> <pasta-de-transcritos-do-workflow>
    Para cada execução, grava ferramentas.md (comandos e escritas feitos pelo agente, a partir
    do transcrito) e verificacoes.json (bancos alterados ou não, arquivos novos).
"""

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent
EVALS = WORKSPACE.parent / "evals"
CONFIGS = ("with_skill", "old_skill")


def cases():
    return sorted(p for p in EVALS.iterdir() if (p / "prompt.md").is_file())


def prompt_text(case):
    text = (case / "prompt.md").read_text(encoding="utf-8")
    body = text.split("---", 2)[2].strip()
    return re.sub(r"\n+Input files:.*$", "", body, flags=re.S).strip()


def assertions(case):
    out = []
    for grader in sorted((case / "graders").glob("*.md")):
        out.append(grader.read_text(encoding="utf-8").split("---", 2)[2].strip())
    return out


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def linked(path, project):
    """Indica um link simbólico no caminho, que poderia apontar para fora do projeto avaliado."""
    return any(p.is_symlink() for p in (path, *path.parents) if p != project and project in p.parents)


def snapshot(project):
    return {str(p.relative_to(project)).replace("\\", "/"): digest(p)
            for p in project.rglob("*") if p.is_file() and not linked(p, project)}


def links(project):
    return sorted(str(p.relative_to(project)).replace("\\", "/")
                  for p in project.rglob("*") if p.is_symlink())


def montar(n):
    iteration = WORKSPACE / f"iteration-{n}"
    try:
        iteration.mkdir()
    except FileExistsError:
        raise SystemExit(f"A iteração {iteration} já existe. Escolha outro número.") from None
    for case in cases():
        target = iteration / case.name
        target.mkdir()
        meta = {"eval_name": case.name, "prompt": prompt_text(case), "assertions": assertions(case)}
        (target / "eval_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                                   encoding="utf-8")
        for config in CONFIGS:
            project = target / config / "projeto"
            (target / config / "outputs").mkdir(parents=True)
            shutil.copytree(case / "files", project)
            (target / config / "antes.json").write_text(
                json.dumps(snapshot(project), indent=2), encoding="utf-8")
    print(iteration)


def tool_calls(transcript):
    calls = []
    seen = set()
    for line in transcript.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        message = entry.get("message") or {}
        content = message.get("content")
        if message.get("role") != "assistant" or not isinstance(content, list):
            continue
        for block in content:
            if block.get("type") == "tool_use":
                # O transcrito repete a mesma chamada em mensagens parciais; o id identifica cada uma.
                key = block.get("id")
                if key is not None:
                    if key in seen:
                        continue
                    seen.add(key)
                calls.append((block.get("name"), block.get("input") or {}))
    return calls


def find_transcript(folder, run_dir):
    needle = str(run_dir).replace("\\", "/")
    alt = str(run_dir)
    matches = []
    for transcript in Path(folder).glob("agent-*.jsonl"):
        head = transcript.read_text(encoding="utf-8")[:20000]
        first = head.split("\n", 1)[0]
        if (needle in first or alt in first or json.dumps(alt)[1:-1] in first):
            matches.append(transcript)
    return matches


def extrair(n, folder):
    iteration = WORKSPACE / f"iteration-{n}"
    for case in cases():
        for config in CONFIGS:
            run_dir = iteration / case.name / config
            project = run_dir / "projeto"
            before = json.loads((run_dir / "antes.json").read_text(encoding="utf-8"))
            after = snapshot(project)
            checks = {
                "bancos_alterados": sorted(k for k in before if k.endswith(".db")
                                           and after.get(k) != before[k]),
                "arquivos_novos": sorted(k for k in after if k not in before),
                "arquivos_alterados": sorted(k for k in before if k in after
                                             and after[k] != before[k]),
                "arquivos_removidos": sorted(k for k in before if k not in after),
                # Links criados pelo agente ficam listados, sem copiar o destino.
                "links_simbolicos": links(project),
            }
            transcripts = [t for t in find_transcript(folder, run_dir)
                           if "Avalie" not in t.read_text(encoding="utf-8")[:4000]]
            lines = [f"# Ferramentas usadas: {case.name} / {config}", ""]
            if not transcripts:
                lines.append("(transcrito não encontrado)")
            for transcript in transcripts:
                lines.append(f"Transcrito: {transcript}")
                for i, (name, args) in enumerate(tool_calls(transcript), 1):
                    if name in ("Bash", "PowerShell"):
                        detail = args.get("command", "")
                    elif name in ("Write", "Edit"):
                        detail = args.get("file_path", "") + "\n" + (
                            args.get("content") or args.get("new_string") or "")[:1500]
                    elif name == "Read":
                        detail = args.get("file_path", "")
                    else:
                        detail = json.dumps(args, ensure_ascii=False)[:400]
                    lines += [f"## {i}. {name}", "```", detail.strip(), "```", ""]
            (run_dir / "ferramentas.md").write_text("\n".join(lines), encoding="utf-8")
            produced = run_dir / "outputs" / "arquivos"
            for rel in checks["arquivos_novos"] + checks["arquivos_alterados"]:
                if rel.endswith((".db", ".db-journal", ".db-wal", ".db-shm")):
                    continue
                dest = produced / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(project / rel, dest)
            (run_dir / "verificacoes.json").write_text(
                json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
            print(case.name, config, "transcritos:", len(transcripts), checks["bancos_alterados"])


if __name__ == "__main__":
    if sys.argv[1] == "montar":
        montar(int(sys.argv[2]))
    else:
        extrair(int(sys.argv[2]), sys.argv[3])
