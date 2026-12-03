#!/usr/bin/env bash
# Grava CPU e memória dos containers a cada ~2 s, até ser encerrado (kill).
# Uso: coletar-stats.sh <saida.csv> <id-ou-nome-de-container>...
# Formato: epoch,container,cpu%,memoria   (cpu: 100% = 1 núcleo)
OUT=${1:?informe o arquivo de saída}; shift
echo "epoch,container,cpu,mem" > "$OUT"
while true; do
  t=$(date +%s)
  docker stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}}' "$@" | sed "s/^/$t,/" >> "$OUT"
done
