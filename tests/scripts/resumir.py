#!/usr/bin/env python3
"""Resume um nível de teste: lê o .jtl do JMeter e o .stats.csv do docker stats
e acrescenta uma linha ao resumo.csv.

Uso: resumir.py <jtl> <stats.csv> <resumo.csv> <api> <modo> <usuarios> <ramp_s>

O período de subida (ramp-up) é descartado: as métricas valem só para o
patamar em que todos os usuários virtuais já estão ativos.
Imprime a linha gravada (a coluna erro_pct é a 9ª).
"""
import csv
import os
import sys
from collections import defaultdict

COLUNAS = [
    "api", "modo", "usuarios", "amostras", "tempo_medio_ms", "p95_ms", "p99_ms",
    "throughput_rps", "erro_pct", "api_cpu_medio", "api_cpu_max",
    "api_mem_medio_mib", "api_mem_max_mib", "pg_cpu_medio", "gw_cpu_medio",
]


def percentil(valores, p):
    if not valores:
        return 0
    i = min(len(valores) - 1, int(round(p / 100 * (len(valores) - 1))))
    return valores[i]


def mib(texto):
    uso = texto.split("/")[0].strip()
    for sufixo, fator in (("GiB", 1024), ("MiB", 1), ("KiB", 1 / 1024), ("B", 1 / 1048576)):
        if uso.endswith(sufixo):
            return float(uso[: -len(sufixo)]) * fator
    return 0.0


def ler_jtl(caminho, ramp_s):
    with open(caminho, newline="", encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    if not linhas:
        return None
    inicio = min(int(r["timeStamp"]) for r in linhas)
    corte = inicio + ramp_s * 1000
    janela = [r for r in linhas if int(r["timeStamp"]) >= corte] or linhas
    tempos = sorted(int(r["elapsed"]) for r in janela)
    t0 = min(int(r["timeStamp"]) for r in janela)
    t1 = max(int(r["timeStamp"]) + int(r["elapsed"]) for r in janela)
    erros = sum(1 for r in janela if r["success"] != "true")
    return {
        "amostras": len(janela),
        "tempo_medio_ms": sum(tempos) / len(tempos),
        "p95_ms": percentil(tempos, 95),
        "p99_ms": percentil(tempos, 99),
        "throughput_rps": len(janela) / max((t1 - t0) / 1000, 0.001),
        "erro_pct": 100 * erros / len(janela),
        "corte_epoch": corte // 1000,
    }


def ler_stats(caminho, corte_epoch):
    # por instante: soma de CPU e memória das réplicas de cada serviço
    por_instante = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
    try:
        with open(caminho, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if int(r["epoch"]) < corte_epoch:
                    continue
                nome = r["container"]
                servico = "pg" if "postgres" in nome else "gw" if "gateway" in nome else "api"
                acc = por_instante[int(r["epoch"])][servico]
                acc[0] += float(r["cpu"].strip("%") or 0)
                acc[1] += mib(r["mem"])
    except FileNotFoundError:
        pass

    def serie(servico, i):
        return [d[servico][i] for d in por_instante.values() if servico in d]

    def media(xs):
        return sum(xs) / len(xs) if xs else 0

    return {
        "api_cpu_medio": media(serie("api", 0)),
        "api_cpu_max": max(serie("api", 0), default=0),
        "api_mem_medio_mib": media(serie("api", 1)),
        "api_mem_max_mib": max(serie("api", 1), default=0),
        "pg_cpu_medio": media(serie("pg", 0)),
        "gw_cpu_medio": media(serie("gw", 0)),
    }


def main():
    jtl, stats, resumo, api, modo, usuarios, ramp = sys.argv[1:8]
    m = ler_jtl(jtl, int(ramp))
    if m is None:
        sys.exit("jtl vazio: o JMeter não gerou amostras")
    m.update(ler_stats(stats, m["corte_epoch"]))
    m.update(api=api, modo=modo, usuarios=usuarios)
    linha = [m[c] if isinstance(m[c], str) else f"{m[c]:.2f}" if isinstance(m[c], float) else m[c] for c in COLUNAS]
    novo = not os.path.exists(resumo)
    with open(resumo, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(COLUNAS)
        w.writerow(linha)
    print(",".join(str(x) for x in linha))


if __name__ == "__main__":
    main()
