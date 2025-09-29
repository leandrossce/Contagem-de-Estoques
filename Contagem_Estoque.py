#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Contagem de estoque a partir de:
- saldos_iniciais.csv (CDUTILIZESTAB;UNIDMEDIDA;SALDO_INICIAL)
- entrada_unificada.csv (EMP_CODIGO;DOC_SEQ;DTEMISSAO;CHAVEELET;ITEM_SEQ;CFO_CODIGO;UNIDMEDIDA;QUANTIDADE;VRTOTAL;PRO_CODIGO;CDUTILIZESTAB;PRO_DESCRICAO;ORIGEM)
- saida_unificada.csv   (mesmas colunas das entradas)

Gera:
- estoque_resumo.csv  → por (CDUTILIZESTAB, UNIDMEDIDA): inicial, entradas, saídas, final
- kardex.csv          → movimentos detalhados com saldo acumulado
- saldos_negativos.csv→ itens com saldo final < 0 (com PRO_DESCRICAO)

Regras:
- Entradas somam, Saídas subtraem
- Cálculos sempre com Decimal sem arredondar; formatação (2 casas) só na escrita dos CSVs
- CSVs de entrada/saída usam ';'
"""

from __future__ import annotations
import argparse
from decimal import Decimal, getcontext, ROUND_HALF_UP
from pathlib import Path
import sys
import pandas as pd

# --- Decimal: alta precisão, sem quantizar durante os cálculos ---
getcontext().prec = 50
getcontext().rounding = ROUND_HALF_UP

D0 = Decimal("0")
Q2 = Decimal("0.00")

# --- Colunas esperadas ---
COL_SI = ["CDUTILIZESTAB", "UNIDMEDIDA", "SALDO_INICIAL"]
COL_MOV = [
    "EMP_CODIGO", "DOC_SEQ", "DTEMISSAO", "CHAVEELET", "ITEM_SEQ",
    "CFO_CODIGO", "UNIDMEDIDA", "QUANTIDADE", "VRTOTAL",
    "PRO_CODIGO", "CDUTILIZESTAB", "PRO_DESCRICAO", "ORIGEM"
]

# ---------- helpers de Decimal ----------
def d(x) -> Decimal:
    """Converte para Decimal sem quantizar (sem arredondar)."""
    if x is None:
        return D0
    if isinstance(x, Decimal):
        return x
    s = str(x).strip()
    if s == "" or s.lower() in {"nan", "none", "null"}:
        return D0
    # trocar vírgula por ponto para casos BR
    s = s.replace(",", ".")
    try:
        return Decimal(s)
    except Exception:
        return D0

def fmt2(val: Decimal | str | float | int) -> str:
    """Formata com 2 casas, padrão ponto, sem notação científica."""
    return f"{d(val).quantize(Q2):.2f}"

# -------- Normalização de cabeçalhos/aliases ----------
def _normalize_header(name: str) -> str:
    return name.encode("utf-8", "ignore").decode("utf-8").strip().upper()

ALIASES = {
    "UNIDMED": "UNIDMEDIDA",
    "UNID_MEDIDA": "UNIDMEDIDA",
    "UND_MEDIDA": "UNIDMEDIDA",
    "UND": "UNIDMEDIDA",
    "CDUTILIZESTAB ": "CDUTILIZESTAB",
    "CD_UTILIZESTAB": "CDUTILIZESTAB",
    "PRO DESCRICAO": "PRO_DESCRICAO",
}

def read_csv_semicolon(path: Path, expected_cols: list[str]) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=expected_cols)

    df = pd.read_csv(path, sep=";", dtype=str, encoding="utf-8", keep_default_na=False)

    # 1) normaliza cabeçalhos
    new_cols = {}
    for c in df.columns:
        norm = _normalize_header(c)
        norm = ALIASES.get(norm, norm)
        new_cols[c] = norm
    df.rename(columns=new_cols, inplace=True)

    # 2) aplica aliases residuais se necessário
    for src, dst in list(ALIASES.items()):
        if src in df.columns and dst not in df.columns:
            df.rename(columns={src: dst}, inplace=True)

    # 3) garante colunas esperadas
    for c in expected_cols:
        if c not in df.columns:
            df[c] = ""

    # 4) reordena e remove espaços nos campos-chave
    df = df[expected_cols].copy()
    for key in ("CDUTILIZESTAB", "UNIDMEDIDA"):
        if key in df.columns:
            df[key] = df[key].astype(str).str.strip()

    # campos que podem conter números: QUANTIDADE, SALDO_INICIAL
    for c in ("QUANTIDADE", "SALDO_INICIAL"):
        if c in df.columns:
            # mantém como string; conversão para Decimal só no cálculo
            df[c] = df[c].astype(str)

    return df

def carregar_bases(base_dir: Path):
    si  = read_csv_semicolon(base_dir / "Y:\\Contabil\\LEANDRO\\Programação\\Estoque estudos 28092025\\saldos_iniciais.csv",   COL_SI)
    ent = read_csv_semicolon(base_dir / "Y:\\Contabil\\LEANDRO\\Programação\\Estoque estudos 28092025\\entrada_unificada.csv", COL_MOV)
    sai = read_csv_semicolon(base_dir / "Y:\\Contabil\\LEANDRO\\Programação\\Estoque estudos 28092025\\saida_unificada.csv",   COL_MOV)
    return si, ent, sai

def preparar_movimentos(ent: pd.DataFrame, sai: pd.DataFrame) -> pd.DataFrame:
    if ent.empty:
        ent = pd.DataFrame(columns=COL_MOV)
    if sai.empty:
        sai = pd.DataFrame(columns=COL_MOV)

    ent = ent.copy()
    sai = sai.copy()

    ent["TIPO"] = "ENTRADA"
    sai["TIPO"] = "SAIDA"

    # Quantidade como Decimal (sem arredondar). Saída negativa.
    ent["QTD_DEC"] = ent["QUANTIDADE"].map(d)
    sai["QTD_DEC"] = sai["QUANTIDADE"].map(d).map(lambda q: -q)

    # Datas para ordenação
    ent["_DT_SORT"] = pd.to_datetime(ent["DTEMISSAO"], errors="coerce")
    sai["_DT_SORT"] = pd.to_datetime(sai["DTEMISSAO"], errors="coerce")

    # tira espaços dos campos-chave e descrição
    for _df in (ent, sai):
        for key in ("CDUTILIZESTAB", "UNIDMEDIDA"):
            if key in _df.columns:
                _df[key] = _df[key].astype(str).str.strip()
        if "PRO_DESCRICAO" in _df.columns:
            _df["PRO_DESCRICAO"] = _df["PRO_DESCRICAO"].astype(str).str.strip()

    mov = pd.concat([ent, sai], ignore_index=True, sort=False)
    return mov

def montar_kardex(si: pd.DataFrame, mov: pd.DataFrame) -> pd.DataFrame:
    # cria linha(s) de saldo inicial como movimento do tipo INICIAL
    ini = si.copy()
    ini["TIPO"] = "INICIAL"
    ini["EMP_CODIGO"] = ""
    ini["DOC_SEQ"] = ""
    ini["DTEMISSAO"] = "1900-01-01 00:00:00"   # data mínima só para ordenar antes
    ini["CHAVEELET"] = ""
    ini["ITEM_SEQ"] = ""
    ini["CFO_CODIGO"] = ""
    ini["VRTOTAL"] = ""
    ini["PRO_CODIGO"] = ""
    ini["PRO_DESCRICAO"] = ""
    ini["ORIGEM"] = "SALDO_INICIAL"
    ini["QTD_DEC"] = ini["SALDO_INICIAL"].map(d)
    ini["_DT_SORT"] = pd.to_datetime(ini["DTEMISSAO"], errors="coerce")

    cols_kardex = [
        "EMP_CODIGO", "DOC_SEQ", "DTEMISSAO", "CHAVEELET", "ITEM_SEQ",
        "CFO_CODIGO", "UNIDMEDIDA", "QTD_DEC", "VRTOTAL", "PRO_CODIGO",
        "CDUTILIZESTAB", "PRO_DESCRICAO", "ORIGEM", "TIPO", "_DT_SORT"
    ]

    # reforço: limpa espaços nas chaves
    for _df in (ini, mov):
        for key in ("CDUTILIZESTAB", "UNIDMEDIDA"):
            if key in _df.columns:
                _df[key] = _df[key].astype(str).str.strip()

    ini_k = ini.reindex(columns=cols_kardex, fill_value="")
    mov_k = mov.reindex(columns=cols_kardex, fill_value="")

    kd = pd.concat([ini_k, mov_k], ignore_index=True, sort=False)

    # ordenação estável
    kd["DOC_SEQ_STR"] = kd["DOC_SEQ"].astype(str).fillna("")
    kd["ITEM_SEQ_STR"] = kd["ITEM_SEQ"].astype(str).fillna("")
    kd.sort_values(
        by=["CDUTILIZESTAB", "UNIDMEDIDA", "_DT_SORT", "DOC_SEQ_STR", "ITEM_SEQ_STR", "TIPO"],
        inplace=True,
        kind="mergesort"
    )

    # saldo acumulado por grupo, sempre Decimal (sem quantizar)
    def acumular(grp: pd.DataFrame) -> pd.DataFrame:
        saldo = D0
        saldos = []
        for q in grp["QTD_DEC"]:
            saldo += (q if isinstance(q, Decimal) else d(q))
            saldos.append(saldo)
        out = grp.copy()
        out["SALDO_DEC"] = saldos
        return out

    kd = kd.groupby(["CDUTILIZESTAB", "UNIDMEDIDA"], group_keys=False).apply(acumular)

    # preparar colunas de saída formatadas
    kd["QUANTIDADE"] = kd["QTD_DEC"].map(fmt2)
    kd["SALDO_ACUMULADO"] = kd["SALDO_DEC"].map(fmt2)

    out_cols = [
        "CDUTILIZESTAB", "UNIDMEDIDA", "TIPO", "DTEMISSAO",
        "EMP_CODIGO", "DOC_SEQ", "ITEM_SEQ", "CHAVEELET",
        "CFO_CODIGO", "PRO_CODIGO", "PRO_DESCRICAO", "ORIGEM",
        "QUANTIDADE", "SALDO_ACUMULADO", "VRTOTAL"
    ]
    kd = kd.reindex(columns=out_cols)
    return kd

# --------- mapa de descrição por (CDUTILIZESTAB, UNIDMEDIDA) ----------
def descricao_por_item_unidade(mov: pd.DataFrame) -> pd.DataFrame:
    """Retorna PRO_DESCRICAO mais recente por (CDUTILIZESTAB, UNIDMEDIDA)."""
    if mov.empty:
        return pd.DataFrame(columns=["CDUTILIZESTAB", "UNIDMEDIDA", "PRO_DESCRICAO"])

    df = mov.copy()
    df["PRO_DESCRICAO"] = df.get("PRO_DESCRICAO", "").astype(str).str.strip()
    df = df[df["PRO_DESCRICAO"] != ""]
    if df.empty:
        return pd.DataFrame(columns=["CDUTILIZESTAB", "UNIDMEDIDA", "PRO_DESCRICAO"])

    df["_DT_SORT2"] = pd.to_datetime(df["DTEMISSAO"], errors="coerce")
    df["DOC_SEQ_STR"] = df["DOC_SEQ"].astype(str)
    df["ITEM_SEQ_STR"] = df["ITEM_SEQ"].astype(str)
    df.sort_values(
        by=["CDUTILIZESTAB", "UNIDMEDIDA", "_DT_SORT2", "DOC_SEQ_STR", "ITEM_SEQ_STR"],
        inplace=True,
        kind="mergesort"
    )
    last = df.groupby(["CDUTILIZESTAB", "UNIDMEDIDA"], as_index=False).tail(1)
    return last[["CDUTILIZESTAB", "UNIDMEDIDA", "PRO_DESCRICAO"]]

# --------- resumo com somas Decimal puras ----------
def _sum_decimal(series: pd.Series) -> Decimal:
    total = D0
    for v in series:
        total += d(v)
    return total

def _sum_abs_decimal(series: pd.Series) -> Decimal:
    total = D0
    for v in series:
        total += abs(d(v))
    return total

def montar_resumo(si: pd.DataFrame, mov: pd.DataFrame) -> pd.DataFrame:
    # saldo inicial por item/unidade
    if si.empty:
        si_g = pd.DataFrame(columns=["CDUTILIZESTAB", "UNIDMEDIDA", "SALDO_INICIAL_DEC"])
    else:
        si_g = (si.groupby(["CDUTILIZESTAB", "UNIDMEDIDA"], as_index=False)
                  .agg(SALDO_INICIAL_DEC=("SALDO_INICIAL", _sum_decimal)))

    # entradas
    ent = mov[mov["TIPO"] == "ENTRADA"].copy()
    if ent.empty:
        ent_g = pd.DataFrame(columns=["CDUTILIZESTAB", "UNIDMEDIDA", "ENTRADAS_DEC"])
    else:
        ent_g = (ent.groupby(["CDUTILIZESTAB", "UNIDMEDIDA"], as_index=False)
                   .agg(ENTRADAS_DEC=("QUANTIDADE", _sum_decimal)))

    # saídas (valor absoluto)
    sai = mov[mov["TIPO"] == "SAIDA"].copy()
    if sai.empty:
        sai_g = pd.DataFrame(columns=["CDUTILIZESTAB", "UNIDMEDIDA", "SAIDAS_DEC"])
    else:
        sai_g = (sai.groupby(["CDUTILIZESTAB", "UNIDMEDIDA"], as_index=False)
                   .agg(SAIDAS_DEC=("QUANTIDADE", _sum_abs_decimal)))

    # juntar
    resumo = pd.merge(si_g, ent_g, on=["CDUTILIZESTAB", "UNIDMEDIDA"], how="outer")
    resumo = pd.merge(resumo, sai_g, on=["CDUTILIZESTAB", "UNIDMEDIDA"], how="outer").fillna({})

    # preencher Decimals ausentes
    for c in ["SALDO_INICIAL_DEC", "ENTRADAS_DEC", "SAIDAS_DEC"]:
        if c not in resumo.columns:
            resumo[c] = D0
        resumo[c] = resumo[c].apply(d)

    # saldo final como Decimal puro
    resumo["SALDO_FINAL_DEC"] = resumo["SALDO_INICIAL_DEC"] + resumo["ENTRADAS_DEC"] - resumo["SAIDAS_DEC"]

    # formatar para saída (sem afetar os Decimals internos)
    resumo["SALDO_INICIAL"] = resumo["SALDO_INICIAL_DEC"].map(fmt2)
    resumo["ENTRADAS"]     = resumo["ENTRADAS_DEC"].map(fmt2)
    resumo["SAIDAS"]       = resumo["SAIDAS_DEC"].map(fmt2)
    resumo["SALDO_FINAL"]  = resumo["SALDO_FINAL_DEC"].map(fmt2)

    resumo.sort_values(by=["CDUTILIZESTAB", "UNIDMEDIDA"], inplace=True, kind="mergesort")

    return resumo[["CDUTILIZESTAB", "UNIDMEDIDA", "SALDO_INICIAL", "ENTRADAS", "SAIDAS", "SALDO_FINAL", 
                   "SALDO_INICIAL_DEC", "ENTRADAS_DEC", "SAIDAS_DEC", "SALDO_FINAL_DEC"]]

def salvar_csv(df: pd.DataFrame, path: Path):
    # grava sempre texto com separador ';'; os números já chegam formatados
    df.to_csv(path, sep=";", index=False, encoding="utf-8")

def main():
    ap = argparse.ArgumentParser(description="Contagem de estoque (entradas somam, saídas subtraem) sem arredondamentos intermediários.")
    ap.add_argument("--base", type=str, default=".", help="Diretório onde estão os CSVs de entrada.")
    ap.add_argument("--out", type=str, default=".", help="Diretório de saída para os CSVs gerados.")
    args = ap.parse_args()

    base_dir = Path(args.base).resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    si, ent, sai = carregar_bases(base_dir)

    # Segurança extra: tira espaços dos campos-chave
    for _df in (si, ent, sai):
        if not _df.empty:
            for key in ("CDUTILIZESTAB", "UNIDMEDIDA"):
                if key in _df.columns:
                    _df[key] = _df[key].astype(str).str.strip()
            if "PRO_DESCRICAO" in _df.columns:
                _df["PRO_DESCRICAO"] = _df["PRO_DESCRICAO"].astype(str).str.strip()

    mov = preparar_movimentos(ent, sai)
    kd = montar_kardex(si, mov)
    resumo = montar_resumo(si, mov)

    # Saldos negativos (final < 0) + descrição mais recente
    neg = resumo[resumo["SALDO_FINAL_DEC"] < D0].copy()

    desc_map = descricao_por_item_unidade(mov)
    neg = pd.merge(neg, desc_map, on=["CDUTILIZESTAB", "UNIDMEDIDA"], how="left")

    # organizar colunas (saída somente com strings formatadas em 2 casas)
    neg = neg.assign(
        SALDO_INICIAL=lambda x: x["SALDO_INICIAL_DEC"].map(fmt2),
        ENTRADAS=lambda x: x["ENTRADAS_DEC"].map(fmt2),
        SAIDAS=lambda x: x["SAIDAS_DEC"].map(fmt2),
        SALDO_FINAL=lambda x: x["SALDO_FINAL_DEC"].map(fmt2),
    )[["CDUTILIZESTAB", "UNIDMEDIDA", "PRO_DESCRICAO",
       "SALDO_INICIAL", "ENTRADAS", "SAIDAS", "SALDO_FINAL"]]

    # salvar
    salvar_csv(resumo[["CDUTILIZESTAB", "UNIDMEDIDA", "SALDO_INICIAL", "ENTRADAS", "SAIDAS", "SALDO_FINAL"]],
               out_dir / "Y:\\Contabil\\LEANDRO\\Programação\\Estoque estudos 28092025\\Empresa\\estoque_resumo.csv")
    salvar_csv(kd, out_dir / "Y:\\Contabil\\LEANDRO\\Programação\\Estoque estudos 28092025\\Empresa\\kardex.csv")
    salvar_csv(neg, out_dir / "Y:\\Contabil\\LEANDRO\\Programação\\Estoque estudos 28092025\\Empresa\\saldos_negativos.csv")

    print(f"[OK] Gerados:\n- {out_dir / 'estoque_resumo.csv'}\n- {out_dir / 'kardex.csv'}\n- {out_dir / 'saldos_negativos.csv'}")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[ERRO] {e}", file=sys.stderr)
        sys.exit(1)
