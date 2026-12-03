#!/usr/bin/env python3
"""Gera as figuras e a tabela do artigo a partir de tests/resultados/*/*/resumo.csv.

Uso: python gerar-graficos.py        (precisa de matplotlib)
Saída: artigo/figuras/*.pdf (vetorial, para o LaTeX) e *.png, e artigo/tabela-resultados.tex
"""
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

RAIZ = Path(__file__).resolve().parents[2]
RES = RAIZ / "tests" / "resultados"
FIG = RAIZ / "artigo" / "figuras"
FIG.mkdir(parents=True, exist_ok=True)

# paleta distinguível por daltônicos, e marcadores diferentes (legível em P&B)
APIS = {
    "rust": ("Rust (Axum)", "#D55E00", "o"),
    "cs": ("C# (ASP.NET)", "#0072B2", "s"),
    "py": ("Python (FastAPI)", "#009E73", "^"),
}
NUM = {"usuarios", "amostras"}
TICKS = [5, 10, 50, 100, 200, 500, 1600]  # sem 1000: colidiria com 1600 no eixo log


def ler(api):
    """Une carga e estresse da API numa série só, ordenada por usuários."""
    linhas = []
    for modo in ("carga", "estresse"):
        caminho = RES / api / modo / "resumo.csv"
        with open(caminho, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                linhas.append({k: (int(v) if k in NUM else float(v) if k not in ("api", "modo") else v)
                               for k, v in r.items()})
    return sorted(linhas, key=lambda r: r["usuarios"])


DADOS = {api: ler(api) for api in APIS}
plt.rcParams.update({"font.size": 8, "axes.grid": True, "grid.alpha": 0.3,
                     "axes.spines.top": False, "axes.spines.right": False})


def painel(ax, coluna, rotulo, log_y=False):
    for api, (nome, cor, marc) in APIS.items():
        x = [r["usuarios"] for r in DADOS[api]]
        y = [r[coluna] for r in DADOS[api]]
        ax.plot(x, y, marker=marc, color=cor, label=nome, linewidth=1.4, markersize=4)
    ax.set_xscale("log")
    if log_y:
        ax.set_yscale("log")
    ax.set_xlabel("Usuários simultâneos")
    ax.set_ylabel(rotulo)
    ax.axvline(250, color="gray", linestyle=":", linewidth=1)  # fronteira carga | estresse
    ax.set_xticks(TICKS)
    ax.set_xticklabels([str(t) for t in TICKS])
    ax.tick_params(axis="x", which="minor", bottom=False)


def salvar(fig, nome):
    fig.tight_layout()
    fig.savefig(FIG / f"{nome}.pdf")
    fig.savefig(FIG / f"{nome}.png", dpi=200)
    plt.close(fig)
    print("gerado", FIG / f"{nome}.pdf")


# 1. tempo médio de resposta
fig, ax = plt.subplots(figsize=(3.3, 2.4))
painel(ax, "tempo_medio_ms", "Tempo médio de resposta (ms)", log_y=True)
ax.legend(frameon=False, loc="upper left")
salvar(fig, "tempo-medio")

# 2. throughput
fig, ax = plt.subplots(figsize=(3.3, 2.4))
painel(ax, "throughput_rps", "Vazão (requisições/s)")
ax.legend(frameon=False, loc="center right", bbox_to_anchor=(1.0, 0.3))
salvar(fig, "throughput")

# 3. recursos: CPU das APIs e memória
fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.8, 2.4))
painel(a1, "api_cpu_medio", "CPU média das APIs (% de 1 núcleo,\nsoma das 2 réplicas)")
a1.axhline(200, color="black", linestyle="--", linewidth=0.8)
a1.text(5.2, 203, "limite: 2 réplicas × 1 CPU", fontsize=6.5)
a1.set_ylim(0, 235)
painel(a2, "api_mem_medio_mib", "Memória média das APIs\n(MiB, soma das 2 réplicas)", log_y=True)
a1.legend(frameon=False, loc="lower right")
salvar(fig, "recursos")

# 4. CPU do Postgres e do gateway (mostra quem limita o Rust)
fig, ax = plt.subplots(figsize=(3.3, 2.4))
for api, (nome, cor, marc) in APIS.items():
    x = [r["usuarios"] for r in DADOS[api]]
    ax.plot(x, [r["pg_cpu_medio"] for r in DADOS[api]], marker=marc, color=cor, label=nome,
            linewidth=1.4, markersize=4)
ax.set_xscale("log")
ax.set_xlabel("Usuários simultâneos")
ax.set_ylabel("CPU média do PostgreSQL (%)")
ax.set_xticks(TICKS)
ax.set_xticklabels([str(t) for t in TICKS])
ax.tick_params(axis="x", which="minor", bottom=False)
ax.legend(frameon=False, loc="center right", bbox_to_anchor=(1.0, 0.33))
salvar(fig, "cpu-postgres")

# tabela LaTeX com níveis representativos
NIVEIS = [10, 100, 200, 800, 1600]
linhas = [r"\begin{table}[t]", r"\centering",
          r"\caption{Resultados por API e número de usuários simultâneos (TM: tempo médio; "
          r"V: vazão; CPU e memória somadas nas 2 réplicas).}",
          r"\label{tab:resultados}", r"\footnotesize",
          r"\begin{tabular}{llrrrrr}", r"\hline",
          r"API & Usuários & TM (ms) & V (req/s) & Erros (\%) & CPU (\%) & Mem. (MiB) \\ \hline"]
for api, (nome, _, _) in APIS.items():
    for r in DADOS[api]:
        if r["usuarios"] in NIVEIS:
            linhas.append(f"{nome.split()[0]} & {r['usuarios']} & {r['tempo_medio_ms']:.1f} & "
                          f"{r['throughput_rps']:.0f} & {r['erro_pct']:.1f} & "
                          f"{r['api_cpu_medio']:.0f} & {r['api_mem_medio_mib']:.0f} \\\\")
    linhas.append(r"\hline")
linhas += [r"\end{tabular}", r"\end{table}"]
(RAIZ / "artigo" / "tabela-resultados.tex").write_text("\n".join(linhas) + "\n", encoding="utf-8")
print("gerado", RAIZ / "artigo" / "tabela-resultados.tex")


# CSVs para os gráficos pgfplots do artigo (artigo/main.tex lê figuras/carga.csv e estresse.csv)
def csv_modo(modo, nome):
    usuarios = sorted({r["usuarios"] for api in APIS for r in DADOS[api] if r["modo"] == modo})
    cols = ["usuarios"]
    for api in APIS:
        cols += [f"{api}_tempo", f"{api}_tput", f"{api}_erro"]
    linhas = [",".join(cols)]
    for u in usuarios:
        linha = [str(u)]
        for api in APIS:
            r = next(x for x in DADOS[api] if x["usuarios"] == u and x["modo"] == modo)
            linha += [f"{r['tempo_medio_ms']:.2f}", f"{r['throughput_rps']:.0f}", f"{r['erro_pct']:.2f}"]
        linhas.append(",".join(linha))
    (FIG / nome).write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print("gerado", FIG / nome)


csv_modo("carga", "carga.csv")
csv_modo("estresse", "estresse.csv")
