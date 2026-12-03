#!/usr/bin/env bash
# Roda os níveis de um teste para UMA API, nas mesmas condições das demais.
# Uso:   tests/scripts/rodar-teste.sh <py|rust|cs> <carga|estresse>
# Antes: docker compose up -d --build   (e JMeter instalado; ver JMETER abaixo)
#
# Variáveis opcionais:
#   LEVELS="10 50"   usuários simultâneos de cada nível (padrão depende do modo)
#   DURATION=60      segundos por nível     RAMP=10   segundos de subida
#   JMETER=...       caminho do executável bin/jmeter
#
# Saída: tests/resultados/<api>/<modo>/  (resumo.csv, n<users>.stats.csv e .jtl)
set -u
API=${1:?uso: rodar-teste.sh <py|rust|cs> <carga|estresse>}; MODO=${2:?}
cd "$(dirname "$0")/../.."

case $API in
  py)   SVC=api-python; SCHEMA=api_py ;;
  rust) SVC=api-rust;   SCHEMA=api_rust ;;
  cs)   SVC=api-csharp; SCHEMA=api_csharp ;;
  *) echo "API inválida: $API"; exit 1 ;;
esac
case $MODO in
  carga)    LEVELS=${LEVELS:-"5 10 25 50 100 200"} ;;
  estresse) LEVELS=${LEVELS:-"300 500 800 1200 1600"} ;;
  *) echo "modo inválido: $MODO"; exit 1 ;;
esac
DURATION=${DURATION:-60}; RAMP=${RAMP:-10}
JMETER=${JMETER:-/c/Users/erikf/tools/apache-jmeter-5.6.3/bin/jmeter}
export JAVA_HOME=${JAVA_HOME:-/c/Program Files/Java/jdk-21}  # o script do JMeter no Git Bash não acha o java sozinho
set -a; . ./.env; set +a

OUT=tests/resultados/$API/$MODO
rm -rf "$OUT"; mkdir -p "$OUT"

limpar() {  # tabela vazia e ids reiniciados: todo nível começa igual
  docker compose exec -T postgres psql -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    -c "TRUNCATE $SCHEMA.users RESTART IDENTITY" > /dev/null
}
esperar_api() {
  for _ in $(seq 1 60); do
    [ "$(curl -s -o /dev/null -w '%{http_code}' "localhost:8080/$API/users")" = 200 ] && return 0
    sleep 1
  done
  echo "API $API não respondeu pelo gateway"; exit 1
}
jmeter() {  # jmeter <arquivo.jtl> <usuarios> <ramp> <duracao>
  JVM_ARGS="-Xms1g -Xmx3g" "$JMETER" -n -t tests/jmeter/users-api.jmx -l "$1" \
    -Jhost="${GATEWAY_HOST:-::1}" -Jbase="$API" -Jusers="$2" -Jramp="$3" -Jduration="$4"
}

echo "== $API / $MODO: reinicia a API e aquece (20 usuários, 20 s, descartado)"
docker compose restart "$SVC" > /dev/null; esperar_api
limpar; jmeter "$OUT/aquecimento.jtl" 20 5 20 > "$OUT/aquecimento.log" 2>&1; rm -f "$OUT/aquecimento.jtl"

IDS=$(docker compose ps -q "$SVC" postgres gateway | tr '\n' ' ')
for N in $LEVELS; do
  echo "== nível: $N usuários, ${DURATION}s (ramp ${RAMP}s)"
  limpar
  # shellcheck disable=SC2086
  tests/scripts/coletar-stats.sh "$OUT/n$N.stats.csv" $IDS & CPID=$!
  jmeter "$OUT/n$N.jtl" "$N" "$RAMP" "$DURATION" > "$OUT/n$N.log" 2>&1
  kill $CPID 2>/dev/null; wait $CPID 2>/dev/null
  LINHA=$(python tests/scripts/resumir.py "$OUT/n$N.jtl" "$OUT/n$N.stats.csv" "$OUT/resumo.csv" "$API" "$MODO" "$N" "$RAMP") || exit 1
  echo "   $LINHA"
  ERRO=$(echo "$LINHA" | cut -d, -f9)
  if [ "$MODO" = estresse ] && awk "BEGIN{exit !($ERRO > 20)}"; then
    echo "   erros acima de 20%: saturou, encerrando os níveis seguintes"; break
  fi
  sleep 15   # deixa a API e o banco respirarem entre níveis
done
limpar
echo "== pronto: $OUT/resumo.csv"
