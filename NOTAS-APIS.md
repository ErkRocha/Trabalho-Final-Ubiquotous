# Notas das APIs Rust e C#

As duas seguem o contrato do README e passaram no mesmo roteiro de 21 checagens
(status codes, formato do JSON, ausência de `password`, validações).

## Decisões aplicadas (confirmar com a dupla — a API Python precisa fazer igual)

| Item | O que foi feito nas duas |
|---|---|
| Senha | **SHA-256 em hex minúsculo** (opção b do README). Fica numa função só (`hash_password` / `HashPassword`), então trocar é uma linha. |
| Coluna `user` | Coluna `username` no banco; no JSON continua `user`. |
| Tabela | `CREATE TABLE IF NOT EXISTS users (id SERIAL PK, name, email, username, password TEXT NOT NULL)` na inicialização, com retry. |
| Schema | Vem de `DB_SCHEMA` e é aplicado como `search_path` da conexão. |
| Validação → 400 | Os 4 campos obrigatórios e não vazios (após `trim`, exceto senha), e-mail precisa ter `@`, JSON malformado, tipo errado ou sem `Content-Type: application/json`. |
| Id não numérico | `GET/PUT/DELETE /users/abc` → **404** (igual a id inexistente). |
| Erros | Corpo `{"error": "..."}` nos 400/404. |
| Respostas | `201` no POST, `200` com o usuário no PUT, `204` sem corpo no DELETE; lista ordenada por `id`. |
| Pool de conexões | `DB_POOL_SIZE` (padrão **20**) por réplica, nas duas. |

### Por que não `EnsureCreated()` no C#
No Npgsql, `EnsureCreated()` só cria tabelas se o **banco inteiro** estiver vazio.
Como as três APIs dividem o mesmo banco (schemas diferentes), se a Rust subir primeiro
o C# acharia que "já existe" e não criaria nada. Por isso as duas usam
`CREATE TABLE IF NOT EXISTS`. Rende um parágrafo na seção Implementação do artigo.

### Por que retry na criação da tabela
Com 2+ réplicas subindo juntas, o Postgres acusa
`duplicate key value violates unique constraint "pg_type_typname_nsp_index"`
na criação concorrente (aconteceu no teste com duas réplicas da Rust). A réplica
que perde tenta de novo depois de 2 s e sobe normalmente. O mesmo laço cobre o
Postgres ainda não estar pronto.

## docker-compose e gateway

Já estão no repositório (`docker-compose.yml`, `gateway/`). Postgres sobe com
`max_connections=300` (3 APIs × 2 réplicas × pool 20 = 120 passaria do padrão de 100).
Cada réplica tem limite de CPU/memória (`API_CPUS`, `API_MEMORY` no `.env`), igual
para as três APIs.

Teste do contrato pelo gateway: `tests/scripts/testar-contrato.sh http://localhost:8080/rust`

## Rodar fora do Docker

```bash
export DB_HOST=localhost DB_USER=... DB_PASSWORD=... DB_NAME=usersdb
# Rust
cd api-rust && DB_SCHEMA=api_rust PORT=8001 cargo run --release
# C#
cd api-csharp && DB_SCHEMA=api_csharp PORT=8002 dotnet run -c Release
```
