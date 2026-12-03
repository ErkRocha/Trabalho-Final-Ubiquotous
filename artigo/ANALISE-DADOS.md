# Entendendo os resultados (material de estudo para o artigo)

Este arquivo **não faz parte da entrega**: é um guia para você entender os números e depois escrever o artigo com as suas palavras. Cada afirmação está marcada como **[medido]** (está nos dados) ou **[hipótese]** (explicação plausível que o experimento não provou).

Dados brutos: `tests/resultados/<api>/<carga|estresse>/resumo.csv`. Figuras: `artigo/figuras/`.

---

## 1. O que foi feito, em 6 linhas

- 3 APIs com o mesmo contrato: **Rust (Axum)**, **C# (ASP.NET Core)**, **Python (FastAPI)**, cada uma com **2 réplicas** de **1 CPU** e 512 MB, atrás de um gateway **Nginx** com `least_conn`.
- Um **PostgreSQL** compartilhado (1 schema por API).
- O JMeter simula N usuários virtuais. Cada um repete sem pausa: `POST → GET → GET lista → GET → GET → PUT → GET → DELETE` (5 leituras, 3 escritas).
- **Carga:** 5, 10, 25, 50, 100 e 200 usuários. **Estresse:** 300, 500, 800, 1200 e 1600.
- Cada nível: 60 s (os 10 primeiros, de subida, são descartados). Uma API por vez, tabela limpa e API reiniciada entre os testes.
- Tudo na **mesma máquina** (12 núcleos): JMeter, Docker, gateway, banco e APIs.

---

## 2. Como ler cada métrica

| Métrica | O que significa | Bom é |
|---|---|---|
| **Tempo médio (ms)** | Quanto uma requisição leva, em média, do JMeter até a resposta | menor |
| **p95 / p99 (ms)** | 95% / 99% das requisições foram mais rápidas que isso. Mostra os piores casos, que a média esconde | menor |
| **Vazão / throughput (req/s)** | Quantas requisições o sistema completa por segundo | maior |
| **Erros (%)** | Requisições que falharam (status 4xx/5xx ou timeout) | 0 |
| **CPU (%)** | Soma das 2 réplicas. 100% = 1 núcleo inteiro, então o **máximo possível é 200%** | — |
| **Memória (MiB)** | Soma das 2 réplicas | menor |

**Usuário virtual ≠ usuário real.** Aqui ninguém "pensa" entre requisições: cada usuário dispara a próxima assim que recebe a resposta. Isso é um teste mais agressivo que o uso real. 200 usuários virtuais equivalem a muito mais que 200 pessoas.

---

## 3. Os números principais

| | Rust | C# | Python |
|---|---|---|---|
| **Vazão máxima** | 7.914 req/s | 5.659 req/s | ~890 req/s (platô) |
| Atingida com | 100 usuários | 50 usuários | já com 5–10 usuários |
| **Tempo médio com 200 usuários** | 25,8 ms | 36,6 ms | 235 ms |
| **Tempo médio com 1600 usuários** | 218 ms | 357 ms | 2.092 ms |
| p99 com 1600 usuários | 446 ms | 744 ms | 2.344 ms |
| **Erros** (máximo em todos os níveis) | 0% | 0% | 0% |
| Memória (2 réplicas), 5 → 1600 usuários | 7 → 55 MiB | 160 → 274 MiB | 107 → 168 MiB |
| Queda da vazão do pico até 1600 usuários | −8% | −22% | −19% |
| CPU gasta por requisição no pico | ~0,22 ms | ~0,33 ms | ~2,0 ms |

Razões **[medido]**: Rust ≈ **8,7×** a vazão do Python; C# ≈ **6,2×** a do Python; Rust ≈ **1,4×** a do C#. No tempo médio com 200 usuários o Python é ~9× mais lento que o Rust e ~6× mais lento que o C#.

---

## 4. Como ler cada gráfico

**Vazão × usuários (`throughput`)** — a curva sobe e **achata**. O ponto em que achata é a **saturação**: depois dele, mais usuários não geram mais trabalho feito, só fila.
- Rust e C# sobem até ~50–100 usuários e achatam. O Python já nasce achatado.
- Depois do platô, Rust e C# **caem um pouco** (C# mais). Mais usuários gerando mais disputa, o sistema fica menos eficiente.

**Tempo médio × usuários (`tempo-medio`, eixo log)** — as curvas são quase **retas e paralelas**. Em escala log, reta com inclinação 1 significa que o tempo cresce **na mesma proporção dos usuários**: dobrou os usuários, dobrou o tempo. Isso é o comportamento de uma fila quando o sistema está saturado.

**CPU e memória (`recursos`)**
- CPU: Python e C# colam no limite de 200% logo cedo. Rust sobe devagar e para em ~175%, **abaixo do limite**.
- Memória: Rust usa ordens de grandeza menos (7–55 MiB contra 107–274 MiB), mas é o que mais cresce proporcionalmente com os usuários.

**CPU do PostgreSQL (`cpu-postgres`)** — com o Rust o banco chega a ~220% de CPU; com o C#, ~170%; com o Python, ~35%. Quanto mais rápida a API, mais trabalho chega ao banco.

---

## 5. O que os dados mostram e por quê

### 5.1 O Python é o gargalo, e o limite dele é a própria CPU **[medido]**
Desde 5 usuários o Python usa ~180–190% dos 200% possíveis, e a vazão não sobe daí em diante. Cada requisição consome cerca de **2 ms de CPU**, contra ~0,3 ms do C# e ~0,2 ms do Rust. Com 1 worker por réplica e 1 CPU por réplica, o teto é matemático: ~2 CPUs ÷ 2 ms ≈ 1.000 req/s. **[hipótese]** O custo alto vem de ser um runtime interpretado (e do SQLAlchemy/serialização em Python) em vez de código compilado.

### 5.2 O Rust não esgotou a própria CPU, então o teto dele é do ambiente **[medido + hipótese]**
Rust parou em ~175% dos 200%, enquanto o PostgreSQL chegou a ~220% e o gateway a ~105% (e o JMeter ainda roda na mesma máquina). **[hipótese]** O teto de ~7.900 req/s é do conjunto (banco, gateway, gerador de carga disputando a mesma máquina), e o Rust sozinho aguentaria mais. Por isso "8,7× mais rápido que o Python" é um limite **inferior** da diferença real.

### 5.3 Nenhum erro, mesmo no estresse **[medido]**
Com 1600 usuários simultâneos nenhuma API errou. O que acontece sob estresse aqui é **degradação de tempo**, não falha: as requisições esperam na fila. Então o "ponto de saturação" do enunciado se identifica pelo **platô da vazão e pelo crescimento do tempo**, não por erros. Isso é uma conclusão válida para o artigo, desde que dita com clareza.

### 5.4 A fila explica tudo (Lei de Little) **[medido]**
Se ninguém espera entre requisições, então `usuários ≈ vazão × tempo médio`. Conferindo com os dados:
- Rust, 200 usuários: 7.732 × 0,0258 s ≈ **199**.
- C#, 200 usuários: 5.446 × 0,0366 s ≈ **199**.
- Python, 200 usuários: 847 × 0,235 s ≈ **199**.

Bate nos três. Isso serve de **validação**: os números de tempo e vazão são consistentes entre si. Também explica por que, saturado, o tempo cresce linear com os usuários: a vazão fixa, e `tempo = usuários ÷ vazão`.

### 5.5 Memória **[medido]** e causa **[hipótese]**
O C# ocupa ~160 MiB mesmo parado, e o Python ~107 MiB, enquanto o Rust só 7 MiB. **[hipótese]** O C# carrega o runtime .NET com coletor de lixo; o Python carrega o interpretador e as bibliotecas; o Rust é um binário nativo sem runtime pesado.

### 5.6 A queda da vazão sob estresse **[medido]** e causa **[hipótese]**
C# caiu 22% e Python 19% do pico até 1600 usuários; Rust só 8%. **[hipótese]** mais conexões e threads em disputa aumentam trocas de contexto e pressão no coletor de lixo. O experimento não separa essas causas.

---

## 6. Limites do experimento (cite no artigo)

1. **Tudo numa máquina só.** O gerador de carga, o gateway, o banco e as APIs competem pelos mesmos núcleos. Os valores absolutos não valem para outro ambiente; a **comparação entre as APIs** vale porque as condições foram iguais.
2. **Uma rodada por nível.** Não há repetição nem desvio-padrão. Pequenas diferenças são ruído: o Python teve 906 req/s com 5 usuários e 812 com 10, o que não é uma tendência real.
3. **Sem pausa entre requisições** (teste mais agressivo que o uso real).
4. **Mix de operações escolhido por nós** (5 leituras, 3 escritas). Outro mix mudaria os números.
5. **Uma configuração de cada API:** o Python com 1 worker por réplica. Mais workers não cabem no limite de 1 CPU, mas é uma decisão que afeta o resultado.
6. **Senha com SHA-256 simples nas três.** Com bcrypt, o custo de `POST`/`PUT` dominaria e os resultados seriam outros.
7. **O Steam ocupava a porta 8080 em IPv4**, então o JMeter foi apontado para IPv6 (`::1`). Não afeta a comparação, mas é bom registrar no relatório do ambiente.

---

## 7. Mapa para escrever o artigo (4 páginas)

| Seção | O que os dados oferecem |
|---|---|
| **Introdução** | Objetivo: comparar desempenho e escalabilidade de 3 stacks com o mesmo contrato, o mesmo banco e o mesmo gateway. |
| **Implementação** | Arquitetura (gateway + 2 réplicas + Postgres), por que `least_conn`, 1 schema por API, hash SHA-256, decisão de 1 worker por réplica, limites de 1 CPU por réplica. |
| **Testes e Resultados** | Metodologia (seção 1 acima), a tabela `tabela-resultados.tex` e as figuras `tempo-medio`, `throughput`, `recursos` (e `cpu-postgres` se couber). Pontos 5.1 a 5.4. |
| **Conclusão** | Rust > C# > Python em vazão, tempo e memória (Rust), mas **sem erros** em nenhuma. Lições: gargalo do Python é CPU; o teto do Rust é o ambiente; saturação se mede por platô, não por erro. Trabalhos futuros: mais workers no Python, repetir com banco separado, bcrypt. |

### Perguntas para você responder com as suas palavras
1. Por que o Python saturou antes do Rust e do C#, se todos receberam os mesmos 2 CPUs?
2. O que significa dizer que nenhuma API "quebrou" no estresse, e como o ponto de saturação foi identificado mesmo assim?
3. Por que a comparação entre APIs é confiável mesmo com tudo rodando na mesma máquina?
4. O que você mudaria no experimento para medir o limite real do Rust?
5. O que o `least_conn` do gateway fez, e por que ele importa quando as réplicas têm velocidades iguais mas as requisições têm custos diferentes (`GET /users` é bem mais caro que `GET /users/{id}`)?

> Dica sobre a pergunta 5: o gateway devolve em cada resposta o cabeçalho `X-Upstream`, que mostra qual réplica atendeu. Em 20 requisições de teste a divisão foi 9 e 11, ou seja, distribuiu bem.
