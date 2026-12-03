#!/usr/bin/env bash
# Testa o contrato da API. Uso: ./testar-contrato.sh http://localhost:8080/rust  (ou /cs, /py)
B=${1:?informe a URL base}; BODY=$(mktemp); pass=0; fail=0
check(){ # desc esperado obtido
  if [[ "$2" == "$3" ]]; then pass=$((pass+1)); echo "ok   $1 ($3)"; else fail=$((fail+1)); echo "FAIL $1: esperado $2, veio $3"; fi; }
st(){ curl -s -o $BODY -w '%{http_code}' "$@"; }
J='Content-Type: application/json'
c=$(st -X POST $B/users -H "$J" -d '{"name":"Ana","email":"ana@x.com","user":"ana","password":"123"}'); check "POST cria" 201 $c
body=$(cat $BODY); echo "     $body"
id=$(echo "$body" | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
check "POST sem password na resposta" no $(grep -q password $BODY && echo yes || echo no)
check "POST campos" "id,name,email,user" $(python3 -c 'import json,sys;print(",".join(json.load(open(sys.argv[1])).keys()))' "$BODY")
check "POST campo faltando" 400 $(st -X POST $B/users -H "$J" -d '{"name":"A","email":"a@x","user":"a"}')
check "POST campo vazio" 400 $(st -X POST $B/users -H "$J" -d '{"name":" ","email":"a@x","user":"a","password":"1"}')
check "POST email sem @" 400 $(st -X POST $B/users -H "$J" -d '{"name":"A","email":"ax","user":"a","password":"1"}')
check "POST JSON malformado" 400 $(st -X POST $B/users -H "$J" -d '{"name":')
check "POST sem content-type" 400 $(st -X POST $B/users -d '{"name":"A","email":"a@x","user":"a","password":"1"}')
check "POST tipo errado" 400 $(st -X POST $B/users -H "$J" -d '{"name":1,"email":"a@x","user":"a","password":"1"}')
check "GET lista" 200 $(st $B/users)
check "GET lista é array" list $(python3 -c 'import json,sys;print(type(json.load(open(sys.argv[1]))).__name__)' "$BODY")
check "GET lista sem password" no $(grep -q password $BODY && echo yes || echo no)
check "GET id" 200 $(st $B/users/$id)
check "GET id inexistente" 404 $(st $B/users/999999)
check "GET id não numérico" 404 $(st $B/users/abc)
check "PUT atualiza" 200 $(st -X PUT $B/users/$id -H "$J" -d '{"name":"Ana B","email":"b@x.com","user":"anab","password":"456"}')
echo "     $(cat $BODY)"
check "PUT inválido" 400 $(st -X PUT $B/users/$id -H "$J" -d '{"name":"Ana"}')
check "PUT inexistente" 404 $(st -X PUT $B/users/999999 -H "$J" -d '{"name":"A","email":"a@x","user":"a","password":"1"}')
check "DELETE" 204 $(st -X DELETE $B/users/$id)
check "DELETE de novo" 404 $(st -X DELETE $B/users/$id)
check "GET após delete" 404 $(st $B/users/$id)
echo "== $pass ok, $fail falhas"
