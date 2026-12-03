# Notas das APIs

As três APIs (Rust, C# e Python) seguem o contrato do README e passaram no mesmo roteiro de 21 checagens (`tests/scripts/testar-contrato.sh`): status codes, formato do JSON, ausência de `password` e validações.

## Decisões iguais nas três

| Item | O que foi feito |
|---|---|
| Senha | **SHA-256 em hex minúsculo**. Fica numa função só (`hash_password` / `HashPassword`), então trocar é uma linha. |
| Coluna `user` | Coluna `username` no banco; no JSON continua `user`. |
| Tabela | `users (id SERIAL PK, name, email, username, password TEXT NOT NULL)`, criada na inicialização, antes de abrir a porta, com novas tentativas. |
| Schema | Vem de `DB_SCHEMA` e é aplicado como `search_path` da conexão. |
| Validação → 400 | Os 4 campos obrigatórios e não vazios (após `trim`, exceto senha), e-mail com `@`, JSON malformado, tipo errado ou sem `Content-Type: application/json`. |
| Id não numérico | `GET/PUT/DELETE /users/abc` → **404** (igual a id inexistente). |
| Erros | Corpo `{"error": "..."}` nos 400 e 404. |
| Respostas | `201` no POST, `200` com o usuário no PUT, `204` sem corpo no DELETE; lista ordenada por `id`. |
| Pool de conexões | `DB_POOL_SIZE` (padrão **20**) por réplica; na Python, por processo (1 por réplica). |

## O que muda em cada uma

| | Rust | C# | Python |
|---|---|---|---|
| Criação da tabela | `CREATE TABLE IF NOT EXISTS` | `CREATE TABLE IF NOT EXISTS` | `create_all` do SQLAlchemy (verifica se a tabela existe) |
| Novas tentativas | a cada 2 s | a cada 2 s | a cada 2 s, até 30 vezes |
| Servidor | Hyper/Tokio | Kestrel (GC de servidor) | Uvicorn, **1 worker** por réplica |
| Rotas | assíncronas | assíncronas | `def` síncronas: o FastAPI as roda numa *thread pool* |
| Validação → 400 | feita à mão | feita à mão | Pydantic (`StrictStr`), com o 422 padrão do FastAPI trocado por 400 |
| Rotas extras | nenhuma | nenhuma | `/docs` e `/openapi.json` desligados, para expor só o contrato |

### Por que não `EnsureCreated()` no C#
No Npgsql, `EnsureCreated()` só cria tabelas se o **banco inteiro** estiver vazio. Como as três APIs dividem o mesmo banco (schemas diferentes), se outra API subisse primeiro, o C# acharia que "já existe" e não criaria nada. Por isso ele usa `CREATE TABLE IF NOT EXISTS`.

### Por que tentar de novo na criação da tabela
Com 2 ou mais réplicas subindo juntas, o Postgres acusa `duplicate key value violates unique constraint "pg_type_typname_nsp_index"` na criação concorrente (aconteceu com duas réplicas da Rust). A réplica que perde tenta de novo depois de 2 s e sobe normalmente. O mesmo laço cobre o caso de o Postgres ainda não estar pronto.

### Por que 1 worker na Python
O Compose limita cada réplica a 1 CPU. Com mais de um worker, os processos brigariam pelo mesmo núcleo, e 1 worker é o equivalente ao que o Tokio e o Kestrel têm disponível. Dá para mudar com a variável `WORKERS`. A Python também sobe com `--no-access-log`, porque o log por requisição gasta CPU e o gateway já registra tudo.

## docker-compose e gateway

Estão no repositório (`docker-compose.yml`, `gateway/`). O Postgres sobe com `max_connections=300` (3 APIs × 2 réplicas × pool 20 = 120, acima do padrão de 100). Cada réplica tem limite de CPU e memória (`API_CPUS` e `API_MEMORY` no `.env`), igual para as três APIs.

No `gateway/nginx.conf`, cada `upstream` usa `least_conn`, `keepalive 64` e `max_fails=3 fail_timeout=5s`. O bloco não define `zone`, então cada processo *worker* do Nginx conta as suas próprias conexões.

Teste do contrato pelo gateway: `tests/scripts/testar-contrato.sh http://localhost:8080/rust`

## Rodar fora do Docker

Com um PostgreSQL acessível:

```bash
export DB_HOST=localhost DB_USER=... DB_PASSWORD=... DB_NAME=usersdb
# Rust
cd api-rust && DB_SCHEMA=api_rust PORT=8001 cargo run --release
# C#
cd api-csharp && DB_SCHEMA=api_csharp PORT=8002 dotnet run -c Release
# Python
cd api-python && pip install -r requirements.txt
DB_SCHEMA=api_py PORT=8003 python -m uvicorn app.main:app --port 8003
```
