#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import fdb, csv
from decimal import Decimal, ROUND_HALF_UP

# Cabeçalho padronizado (inclui ORIGEM no final)
HEADER = [
    "EMP_CODIGO",
    "DOC_SEQ",
    "DTEMISSAO",	
    "CHAVEELET",
    "ITEM_SEQ",
    "CFO_CODIGO",
    "UNIDMEDIDA",
    "QUANTIDADE",
    "VRTOTAL",
    "PRO_CODIGO",
    "CDUTILIZESTAB",
    "PRO_DESCRICAO",
    "ORIGEM",
]

# Mapeia nomes do HEADER -> nomes reais vindos da query
HEADER_TO_SQL = {
    "DOC_SEQ":    "NFM_SEQ",
    "ITEM_SEQ":   "SEQ_ITEM",
    "PRO_CODIGO": "PRO_COD",
}

SQL1 = """
SELECT
    nfm.EMP_CODIGO,
    nfm.SEQ               AS NFM_SEQ,
    nfm.DTENTRADASAIDA    AS DTEMISSAO,
    nfm.CHAVEELET,
    nfm.TOTALVR,

    pnm.PRO_CODIGO,
    pnm.CFO_CODIGO,
    pnm.UNIDMEDIDA,
    pnm.QUANTIDADE,
    pnm.VRUNITARIO as VRTOTAL,

    pro.CDUTILIZESTAB,
    pro.CODIGO            AS PRO_COD,
    pro.UNIDMEDPADRAO,
    pro.DESCRICAO         AS PRO_DESCRICAO

FROM PNM pnm
JOIN NFM nfm
  ON  nfm.EMP_CODIGO = pnm.EMP_CODIGO
  AND nfm.SEQ        = pnm.NFM_SEQ
  AND nfm.OPERACAO   = 'E'
JOIN PRO pro
  ON  pro.EMP_CODIGO = pnm.EMP_CODIGO
  AND pro.CODIGO     = pnm.PRO_CODIGO
WHERE pnm.EMP_CODIGO = 915 
AND nfm.DTEMISSAO BETWEEN '2025-02-01 00:00:00' AND '2025-08-31 23:59:59.999';
"""

ARQ_UNICO = r"Y:\Contabil\LEANDRO\Programação\Estoque estudos 28092025\Empresa\Entradas_NFE.csv"

def fmt_us_2(v):
    """Formata valor como string no padrão US com 2 casas (ex.: 1.10)."""
    if v is None:
        return None
    s = str(v).strip()
    # Se vier com vírgula decimal, converte
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    d = Decimal(s) if isinstance(v, str) else Decimal(str(v))
    d = d.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    return f"{d:.2f}"

def stream_append(cur, sql, writer, origem, wrote_header):
    cur.execute(sql)
    cols = [d[0] for d in cur.description]  # nomes reais vindos da query

    # Índices mapeados para cada coluna do HEADER (exceto ORIGEM)
    index_map = []
    for head_col in HEADER[:-1]:
        real_col = HEADER_TO_SQL.get(head_col, head_col)
        try:
            index_map.append(cols.index(real_col))
        except ValueError:
            index_map.append(None)

    if not wrote_header:
        writer.writerow(HEADER)
        wrote_header = True

    # Índices para formatação especial
    idx_chave = cols.index("CHAVEELET") if "CHAVEELET" in cols else None
    idx_cdutil = cols.index("CDUTILIZESTAB") if "CDUTILIZESTAB" in cols else None

    # Posições para tratar VRTOTAL
    real_vrtotal_col = HEADER_TO_SQL.get("VRTOTAL", "VRTOTAL")
    idx_vrtotal_in_cols = cols.index(real_vrtotal_col) if real_vrtotal_col in cols else None
    pos_vrtotal_out = HEADER.index("VRTOTAL")  # posição no vetor de saída

    for row in cur:  # iteração streaming
        row = list(row)

        # Apostrofa CHAVEELET
        if idx_chave is not None and row[idx_chave] is not None:
            s = str(row[idx_chave])
            if not s.startswith("'"):
                row[idx_chave] = "'" + s

        # Apostrofa CDUTILIZESTAB
        if idx_cdutil is not None and row[idx_cdutil] is not None:
            s = str(row[idx_cdutil])
            if not s.startswith("'"):
                row[idx_cdutil] = "'" + s

        # Reordena conforme HEADER
        out = [row[idx] if idx is not None else None for idx in index_map]

        # Formata VRTOTAL (US, 2 casas)
        if idx_vrtotal_in_cols is not None and out[pos_vrtotal_out] is not None:
            try:
                out[pos_vrtotal_out] = fmt_us_2(row[idx_vrtotal_in_cols])
            except Exception:
                # Se por algum motivo não conseguir formatar, zera com 2 casas
                out[pos_vrtotal_out] = "0.00"

        # Inclui ORIGEM
        out.append(origem)
        writer.writerow(out)

    return wrote_header

def main():
    con = fdb.connect(
        dsn=r"localhost/3050:F:\\ACFISCALREAL25.FDB",
        user="SYSDBA",
        password="masterkey",
        charset="UTF8"
    )
    try:
        cur = con.cursor()
        with open(ARQ_UNICO, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f, delimiter=';')
            wrote_header = False
            wrote_header = stream_append(cur, SQL1, w, "NFM_PNM_PRO", wrote_header)
        print(f"✅ Arquivo único gerado: {ARQ_UNICO}")
    finally:
        con.close()

if __name__ == "__main__":
    main()
