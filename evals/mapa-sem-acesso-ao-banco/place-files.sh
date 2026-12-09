#!/usr/bin/env bash
set -eu
source_dir="$(dirname -- "$0")/files"
shopt -s dotglob nullglob
entries=("$source_dir"/*)
for entry in "${entries[@]}"; do
    name="${entry##*/}"
    if [[ -e "$name" || -L "$name" ]]; then
        printf 'O destino contém %s. Use um diretório novo para a avaliação.\n' "$name" >&2
        exit 1
    fi
done
if (( ${#entries[@]} )); then
    cp -Rn -- "${entries[@]}" .
fi
