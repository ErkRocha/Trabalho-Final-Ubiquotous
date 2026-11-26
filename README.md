# Trabalho Final — Ubiquitous: APIs e Testes de Desempenho

Comparação de desempenho de **três APIs REST de usuários** (Rust, C# e Python) atrás de um gateway Nginx, com PostgreSQL, testes de carga/estresse no JMeter e artigo técnico em LaTeX (modelo UPF).

- **Dupla:** Erik Ferreira Rocha (187360) · _[nome do colega] ([matrícula])_
- **Prazo:** 03/12/2026, entrega no Moodle (projeto + artigo)
- **Apresentação:** 5 minutos, focada nos resultados
- **Artigo:** máximo de **4 páginas**, modelo LaTeX da UPF, compilando sem erros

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
 api-rust (xN)  api-csharp (xN)   api-python (xN)
     └──────────────┼───────────────────┘
                    ▼
              ┌───────────┐
              │ PostgreSQL│  1 banco, 3 schemas
              └───────────┘
```

### Decisões tomadas

| Item | Decisão | Por quê |
|---|---|---|
| Opção do trabalho | **A**: três linguagens | Diferença de desempenho mais visível entre runtimes |
| Linguagens | Rust, C#, Python | Três modelos de execução distintos: nativo sem garbage collector (Rust), runtime gerenciado com JIT (C#/.NET) e interpretado (Python) |
| Frameworks | Rust: **Axum + SQLx** · C#: **ASP.NET Core Minimal API + EF Core** · Python: **FastAPI + SQLAlchemy** (Uvicorn) | Frameworks web mais usados de cada linguagem, todos com criação automática de tabela |
| Banco | 1 container Postgres, banco `usersdb` | Ambiente simples, um ponto só de configuração |
| Isolamento | **1 schema por API** (`api_rust`, `api_csharp`, `api_py`) | Atende ao enunciado e evita que os ORMs disputem a mesma tabela |
| Gateway | **Nginx** | Leve, muito documentado, não vira gargalo |
| Balanceamento | **least_conn** | Manda pra réplica com menos conexões ativas e se adapta quando uma instância engasga no estresse |
| Roteamento | Por prefixo: `/rust/`, `/cs/`, `/py/` | O gateway corta o prefixo, então as APIs só conhecem `/users` |

### Decisões pendentes

- [ ] **Workers do Python.** Por padrão o Uvicorn roda 1 processo e usa só 1 núcleo de CPU, enquanto Rust (Tokio) e C# (Kestrel) usam todos os núcleos sozinhos. Definir quantos workers usar (ex.: `--workers` igual ao nº de núcleos) e citar isso no artigo para a comparação ser justa.
- [ ] **Senha: hash ou texto?** Atenção: bcrypt é lento de propósito e tem desempenho diferente em cada linguagem, então dominaria os resultados do `POST`/`PUT`. Opções: (a) texto puro, (b) SHA-256 simples nas três, (c) bcrypt com o **mesmo custo** nas três, discutindo o impacto no artigo. Seja qual for a escolha, ela precisa ser **igual nas três APIs**.
- [ ] **Número de réplicas** por API no compose (sugestão: 2 ou 3), igual para todas.
- [ ] Perguntar ao professor se a "mensageria" citada na seção Implementação do artigo é obrigatória (não aparece em nenhum outro requisito).

---

## Estrutura do repositório

```
ubiquitous-apis/
├── README.md
├── docker-compose.yml        # sobe tudo com `docker compose up`
├── .env.example              # credenciais do Postgres, nº de réplicas
├── .gitignore
│
├── db/
│   └── init.sql              # cria os 3 schemas na primeira subida
│
├── gateway/
│   ├── Dockerfile            # FROM nginx + COPY nginx.conf
│   └── nginx.conf            # upstreams (least_conn) + rotas /rust /cs /py
│
├── api-rust/
│   ├── Dockerfile            # build multi-stage (cargo build --release)
│   └── ...                   # Axum + SQLx (migrations rodam na inicialização)
├── api-csharp/
│   ├── Dockerfile            # build multi-stage (sdk → aspnet runtime)
│   └── ...                   # ASP.NET Core Minimal API + EF Core (EnsureCreated)
├── api-python/
│   ├── Dockerfile
│   └── ...                   # FastAPI + SQLAlchemy (create_all) + Uvicorn
│
├── tests/
│   ├── jmeter/               # planos .jmx (carga e estresse)
│   ├── scripts/              # coleta de CPU/memória (docker stats)
│   └── resultados/           # CSVs e relatórios gerados por API
│
└── artigo/
    ├── main.tex              # modelo LaTeX da UPF
    ├── referencias.bib
    └── figuras/              # gráficos dos testes
```

---

## Contrato da API (igual nas três)

Todas as APIs escutam na porta **8000** dentro do container e expõem exatamente isto:

| Método | Rota | Corpo | Sucesso | Erros |
|---|---|---|---|---|
| `POST` | `/users` | `{name, email, user, password}` | `201` + usuário criado | `400` dados inválidos |
| `GET` | `/users` | — | `200` + lista | — |
| `GET` | `/users/{id}` | — | `200` + usuário | `404` |
| `PUT` | `/users/{id}` | `{name, email, user, password}` | `200` + usuário atualizado | `400`, `404` |
| `DELETE` | `/users/{id}` | — | `204` | `404` |

**Tabela `users`** (dentro do schema de cada API):

| Campo | Tipo | Observação |
|---|---|---|
| `id` | inteiro, PK, auto incremento | |
| `name` | texto | |
| `email` | texto | |
| `user` | texto | `user` é palavra reservada no Postgres: usar aspas no SQL ou mapear para a coluna `username` no ORM |
| `password` | texto | ver decisão pendente sobre hash |

**A resposta nunca devolve o campo `password`.** Combinar isso igual nas três.

**Variáveis de ambiente** (mesmas nas três APIs):

```
DB_HOST=postgres
DB_PORT=5432
DB_NAME=usersdb
DB_USER=...
DB_PASSWORD=...
DB_SCHEMA=api_rust | api_csharp | api_py
PORT=8000
```

---

## Como rodar

```bash
cp .env.example .env
docker compose up --build
```

Testes rápidos pelo gateway:

```bash
curl -X POST localhost:8080/rust/users -H "Content-Type: application/json" \
  -d '{"name":"Teste","email":"t@t.com","user":"teste","password":"123"}'
curl localhost:8080/rust/users
curl localhost:8080/cs/users
curl localhost:8080/py/users
```

---

## Checklist do que precisa ser feito

Coluna **Quem**: preencher com Erik / colega. Sugestão de divisão: Rust é a que mais demora, então quem pegar Rust fica só com ela, e o outro faz C# e Python; infra e testes com um, artigo com o outro, e os dois revisam tudo.

### 1. Base do projeto
| ✓ | Tarefa | Quem |
|---|---|---|
| [ ] | Criar repositório e convidar o colega | |
| [ ] | Fechar as decisões pendentes acima | ambos |
| [ ] | `db/init.sql` criando os 3 schemas | |
| [ ] | `docker-compose.yml` com só o Postgres subindo | |
| [ ] | `.env.example` e `.gitignore` | |

### 2. APIs
| ✓ | Tarefa | Quem |
|---|---|---|
| [ ] | API Rust (Axum + SQLx): CRUD + criação automática da tabela + Dockerfile | |
| [ ] | API C# (ASP.NET Core + EF Core): CRUD + criação automática da tabela + Dockerfile | |
| [ ] | API Python (FastAPI + SQLAlchemy): CRUD + criação automática da tabela + Dockerfile, com workers definidos | |
| [ ] | Conferir que as três seguem **exatamente** o contrato acima (status codes, JSON, sem `password` na resposta) | ambos |

### 3. Gateway e escalabilidade
| ✓ | Tarefa | Quem |
|---|---|---|
| [ ] | `gateway/nginx.conf` com 3 upstreams `least_conn` e rotas por prefixo | |
| [ ] | `gateway/Dockerfile` | |
| [ ] | Réplicas das APIs no compose (`deploy.replicas`) | |
| [ ] | Validar que `docker compose up` sobe **tudo** do zero, sem passo manual | ambos |
| [ ] | Confirmar que o balanceamento distribui (ex.: logs mostrando réplicas diferentes atendendo) | |

### 4. Testes de desempenho
| ✓ | Tarefa | Quem |
|---|---|---|
| [ ] | Definir o cenário: mix de operações (ex.: 70% leitura, 30% escrita) e duração | ambos |
| [ ] | Plano JMeter de **carga**: usuários subindo aos poucos (ex.: 10 → 50 → 100 → 200) | |
| [ ] | Plano JMeter de **estresse**: subir até saturar (erros sobem ou tempo explode) | |
| [ ] | Script que grava `docker stats` em arquivo durante o teste (CPU e memória) | |
| [ ] | Rodar carga e estresse para **cada API separadamente**, nas mesmas condições | |
| [ ] | Limpar a tabela entre execuções para comparar de forma justa | |
| [ ] | Salvar os resultados em `tests/resultados/<api>/` | |

Métricas obrigatórias: **tempo médio de resposta · throughput (req/s) · % de erros · CPU · memória**.

### 5. Artigo (LaTeX UPF, máx. 4 páginas)
| ✓ | Tarefa | Quem |
|---|---|---|
| [ ] | Baixar o modelo LaTeX da UPF para `artigo/` e confirmar que compila | |
| [ ] | Gerar gráficos (tempo médio × usuários, throughput × usuários, CPU/memória) | |
| [ ] | 1. Introdução: contexto e objetivos | |
| [ ] | 2. Implementação: APIs, banco/schemas, gateway e justificativa do least_conn | |
| [ ] | 3. Testes e Resultados: cenários, tabelas, gráficos, ponto de saturação | |
| [ ] | 4. Conclusão: comparação final e lições aprendidas | |
| [ ] | 5. Referências em ABNT | |
| [ ] | Revisar o limite de 4 páginas e compilar o PDF final sem erros | ambos |

### 6. Entrega
| ✓ | Tarefa | Quem |
|---|---|---|
| [ ] | Slides de 5 minutos (arquitetura → resultados → conclusão) | |
| [ ] | Ensaiar a apresentação cronometrada | ambos |
| [ ] | Enviar no Moodle: projeto (zip/link do repo) + PDF do artigo | |

---

## Cronograma

| Dia | Meta |
|---|---|
| Qui 26/11 – Sex 27/11 | Decisões fechadas, Postgres no compose, 1ª API rodando |
| Sáb 28/11 | 2ª e 3ª APIs, gateway com réplicas, `docker compose up` completo |
| Dom 29/11 | Planos do JMeter prontos e primeira rodada de testes |
| Seg 30/11 | Refazer testes problemáticos, gerar tabelas e gráficos |
| Ter 01/12 – Qua 02/12 | Escrever e revisar o artigo |
| Qua 03/12 | Slides, ensaio e **entrega** |
