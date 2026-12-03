# Trabalho Final — Ubiquitous: APIs e Testes de Desempenho

Comparação de desempenho de **três APIs REST de usuários**, em Rust, C# e Python, atrás de um gateway Nginx com balanceamento `least_conn` e um banco PostgreSQL. As APIs foram submetidas a testes de carga e de estresse no Apache JMeter, e os resultados estão no artigo (modelo LaTeX da UPF) entregue junto com este projeto.

- **Dupla:** Erik Ferreira Rocha (187360) e Frederico L. Poerschke (189234)
- **Disciplina:** Ubiquitous Computing: Clouds, IoT e Smart Environments — UPF
- **Entrega:** 03/12/2026, no Moodle (projeto e artigo)

---

## Como rodar

Só é preciso ter o Docker (com o Compose) instalado.

```bash
cp .env.example .env
docker compose up --build
```

Isso sobe o PostgreSQL, **2 réplicas de cada API** e o gateway. Tudo é acessado pelo gateway, na porta **8080**:

| Prefixo | API |
|---|---|
| `http://localhost:8080/rust/` | Rust (Axum + SQLx) |
| `http://localhost:8080/cs/` | C# (ASP.NET Core + EF Core) |
| `http://localhost:8080/py/` | Python (FastAPI + SQLAlchemy) |

Exemplos:

```bash
curl -X POST localhost:8080/rust/users -H "Content-Type: application/json" \
  -d '{"name":"Teste","email":"t@t.com","user":"teste","password":"123"}'
curl localhost:8080/rust/users
curl localhost:8080/cs/users
curl localhost:8080/py/users
```

Para conferir o contrato inteiro de uma API (21 verificações de status, JSON e validações):

```bash
tests/scripts/testar-contrato.sh http://localhost:8080/py     # ou /rust, /cs
```

> Se a porta 8080 já estiver ocupada na sua máquina, troque o mapeamento `ports` do serviço `gateway` no `docker-compose.yml`.

Para derrubar tudo e apagar o banco: `docker compose down -v`.

---

## Arquitetura

```
                  JMeter
                    │  :8080
                    ▼
              ┌───────────┐
              │  GATEWAY  │  Nginx (least_conn)
              └─────┬─────┘
      /rust/...     │ /cs/...         /py/...
     ┌──────────────┼───────────────────┐
     ▼              ▼                   ▼
 api-rust (x2)  api-csharp (x2)   api-python (x2)
     └──────────────┼───────────────────┘
                    ▼
              ┌───────────┐
              │ PostgreSQL│  1 banco, 3 schemas
              └───────────┘
```

### Decisões

| Item | Decisão | Por quê |
|---|---|---|
| Opção do trabalho | **A**: três linguagens | Mostra melhor a diferença entre modelos de execução |
| Linguagens | Rust, C#, Python | Nativo sem coletor de lixo (Rust), runtime gerenciado com JIT (C#) e interpretado (Python) |
| Frameworks | Rust: **Axum + SQLx** · C#: **ASP.NET Core Minimal API + EF Core** · Python: **FastAPI + SQLAlchemy** (Uvicorn) | Frameworks web mais usados de cada linguagem |
| Banco | 1 contêiner PostgreSQL, banco `usersdb` | Um ponto só de configuração |
| Isolamento | **1 schema por API** (`api_rust`, `api_csharp`, `api_py`) | Cada API tem o seu esquema, como pede o enunciado |
| Criação da tabela | Cada API cria a tabela `users` ao iniciar, antes de abrir a porta, e tenta de novo (2 s) se falhar | Duas réplicas podem subir ao mesmo tempo, e o banco pode não estar pronto |
| Gateway | **Nginx** | Leve e bem documentado |
| Balanceamento | **`least_conn`** | Envia cada requisição à réplica com menos requisições em andamento. As requisições não custam o mesmo (listar é mais caro que buscar por id), e o `ip_hash` mandaria tudo para uma réplica, já que o JMeter usa um só IP |
| Roteamento | Por prefixo: `/rust/`, `/cs/`, `/py/` | O gateway corta o prefixo, então as APIs só conhecem `/users` |
| Senha | **SHA-256** (hex), igual nas três | Mesmo custo de escrita nas três linguagens (bcrypt dominaria o `POST`/`PUT`) |
| Réplicas | **2 por API**, cada uma com **1 CPU e 512 MB** | Mesmos recursos para todas |
| Workers do Python | **1 por réplica** | Combina com o limite de 1 CPU por réplica |
| Pool de conexões | 20 por réplica; PostgreSQL com `max_connections=300` | 3 APIs × 2 réplicas × 20 = 120 conexões, acima do padrão de 100 |
| Mensageria | **Não há broker** | A comunicação é síncrona, por HTTP/JSON |

---

## Contrato da API (igual nas três)

Todas as APIs escutam na porta **8000** dentro do contêiner:

| Método | Rota | Corpo | Sucesso | Erros |
|---|---|---|---|---|
| `POST` | `/users` | `{name, email, user, password}` | `201` + usuário criado | `400` dados inválidos |
| `GET` | `/users` | — | `200` + lista (ordenada por `id`) | — |
| `GET` | `/users/{id}` | — | `200` + usuário | `404` |
| `PUT` | `/users/{id}` | `{name, email, user, password}` | `200` + usuário atualizado | `400`, `404` |
| `DELETE` | `/users/{id}` | — | `204` | `404` |

- **Validação (400):** os quatro campos são obrigatórios e não podem ser vazios (nome, e-mail e usuário são aparados antes), o e-mail precisa ter `@`, os valores têm de ser texto, o JSON tem de ser válido e o `Content-Type` tem de ser `application/json`.
- **Id não numérico** (`/users/abc`) responde `404`, igual a um id que não existe.
- **Erros** vêm como `{"error": "mensagem"}`.
- **A resposta nunca devolve `password`.** Os campos são `id`, `name`, `email` e `user`.

Tabela `users` (no schema de cada API):

| Campo | Tipo | Observação |
|---|---|---|
| `id` | inteiro, PK, auto incremento | |
| `name` | texto | |
| `email` | texto | |
| `username` | texto | No JSON o campo se chama `user`; no banco é `username`, porque `user` é palavra reservada no Postgres |
| `password` | texto | Hash SHA-256 |

**Variáveis de ambiente** (as mesmas nas três APIs; o Compose já define todas):

```
DB_HOST=postgres        DB_PORT=5432          DB_NAME=usersdb
DB_USER=...             DB_PASSWORD=...       DB_SCHEMA=api_rust | api_csharp | api_py
DB_POOL_SIZE=20         PORT=8000
WORKERS=1               # só na API Python (processos do Uvicorn)
```

No `.env`: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `REPLICAS` (réplicas por API), `DB_POOL_SIZE`, `API_CPUS` e `API_MEMORY` (limites de cada réplica).

---

## Estrutura do repositório

```
ubiquitous-apis/
├── README.md
├── NOTAS-APIS.md             # decisões de implementação, em detalhe
├── docker-compose.yml        # sobe tudo com `docker compose up`
├── .env.example              # credenciais do Postgres, réplicas, limites
│
├── db/init.sql               # cria os 3 schemas na primeira subida
├── gateway/                  # Nginx: Dockerfile + nginx.conf (least_conn, rotas por prefixo)
│
├── api-rust/                 # Axum + SQLx          (Cargo.toml, src/main.rs, Dockerfile)
├── api-csharp/               # ASP.NET Core + EF    (ApiCsharp.csproj, Program.cs, Dockerfile)
├── api-python/               # FastAPI + SQLAlchemy (requirements.txt, app/, Dockerfile)
│
├── tests/
│   ├── jmeter/users-api.jmx  # plano único de carga e estresse
│   ├── scripts/              # execução, coleta de CPU/memória, resumo e gráficos
│   └── resultados/           # resumo.csv e stats de cada API
└── artigo/                   # fonte LaTeX (modelo UPF), figuras e tabela (no zip de entrega, o artigo vai à parte, no Relatório)
```

---

## Testes de desempenho

**Ferramenta:** Apache JMeter 5.6.3 (precisa de Java). Cada API é testada sozinha, pelo gateway, nas mesmas condições.

**Cenário.** Cada usuário virtual repete, sem pausa: `POST` → `GET /users/{id}` → `GET /users` → `GET /users/{id}` → `GET /users/{id}` → `PUT` → `GET /users/{id}` → `DELETE` (5 leituras e 3 escritas). O `DELETE` final mantém a tabela pequena durante o teste.

| Teste | Usuários simultâneos | Duração por nível |
|---|---|---|
| **Carga** | 5, 10, 25, 50, 100, 200 | 60 s (os 10 s de subida são descartados) |
| **Estresse** | 300, 500, 800, 1.200, 1.600 | 60 s; para se os erros passarem de 20% |

Antes de cada API as réplicas são reiniciadas e aquecidas por 20 s, e a tabela é esvaziada a cada nível. CPU e memória vêm do `docker stats`, somadas nas 2 réplicas (100% = 1 núcleo, então o máximo é 200%).

**Resultados com 200 usuários** (carga):

| API | Tempo médio | Vazão | Erros | CPU | Memória | Saturação (vazão para de crescer) |
|---|---:|---:|---:|---:|---:|---|
| Rust | 25,8 ms | 7.732 req/s | 0% | 173% | 13 MiB | ≈ 50 usuários |
| C# | 36,6 ms | 5.446 req/s | 0% | 188% | 194 MiB | ≈ 50 usuários |
| Python | 235,2 ms | 847 req/s | 0% | 188% | 123 MiB | ≈ 5–10 usuários |

Nenhuma API teve erros até 1.600 usuários. A saturação aparece como vazão que deixa de crescer e tempo de resposta que sobe na mesma proporção dos usuários. Os detalhes, os gráficos e a discussão estão no artigo.

**Distribuição do `least_conn`** (30 s, 50 usuários, contada no log do Nginx): Python 50,0% / 50,0%, Rust 50,1% / 49,9%, C# 56% / 44%. Dados em `tests/resultados/balanceamento.csv`.

### Reproduzindo os testes

Com o ambiente de pé (`docker compose up -d --build`) e o JMeter instalado:

```bash
export JMETER=/caminho/para/apache-jmeter-5.6.3/bin/jmeter
tests/scripts/rodar-teste.sh py carga          # ou rust | cs  e  carga | estresse
tests/scripts/rodar-tudo.sh                    # as 6 baterias em sequência (~50 min)
python tests/scripts/gerar-graficos.py         # figuras e tabela do artigo (precisa de matplotlib)
```

Os scripts são `bash` (no Windows, use o Git Bash). Os resultados de cada nível ficam em `tests/resultados/<api>/<carga|estresse>/resumo.csv`; o `rodar-teste.sh` também grava os dados brutos do JMeter (`.jtl`, muito grandes) nessa pasta, e eles não são versionados. O JMeter acessa o gateway em `::1` (IPv6) por padrão; para usar outro endereço, defina `GATEWAY_HOST`.

**Limitações:** cada nível foi medido uma vez, e o JMeter, o gateway, o banco e as APIs rodaram no mesmo computador (AMD Ryzen 5 5600, 16 GB, Windows 11, Docker Desktop). Os valores absolutos valem para esse ambiente; a comparação entre as APIs vale porque todas foram medidas nas mesmas condições.
