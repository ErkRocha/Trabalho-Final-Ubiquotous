#!/usr/bin/env bash
# Roda carga e depois estresse das três APIs, uma por vez, mesmas condições.
# Uso: tests/scripts/rodar-tudo.sh   (stack já no ar: docker compose up -d --build)
cd "$(dirname "$0")/../.."
for modo in carga estresse; do
  for api in py rust cs; do
    echo "##### $(date +%H:%M:%S) $api $modo"
    bash tests/scripts/rodar-teste.sh "$api" "$modo" 2>&1 | grep -v ' Container '
    sleep 30
  done
done
echo "##### $(date +%H:%M:%S) FIM"
