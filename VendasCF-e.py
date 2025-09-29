#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import fdb, csv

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
# (Se não houver mapeamento explícito, tenta o mesmo nome)
HEADER_TO_SQL = {
    "DOC_SEQ":       "CPE_SEQ",
    "ITEM_SEQ":      "SEQ_ITEM",
    "UNIDMEDIDA":    "UNIDMED",
    "VRTOTAL":       "VALORLIQ_ITEM",
    "PRO_CODIGO":    "PRO_COD",
    "CDUTILIZESTAB": "CODIGO_ESTABELECIMENTO",
    # Os demais mantêm o mesmo nome do HEADER
}

SQL1 = """SELECT
    cpe.EMP_CODIGO,
    cpe.SEQ                 AS CPE_SEQ,         -- cabeçalho
    cpe.DATA                AS DTEMISSAO,
    cpe.CHAVEELET,
    cpe.NUMERO,
    cpe.VALORTOTAL,
    cpe.VALORLIQUIDO        AS VALORLIQ_CPE,

    pce.SEQ                 AS SEQ_ITEM,        -- itens
    pce.CFO_CODIGO,
    pce.UNDCOMERCIAL        AS UNIDMED,
    pce.QDECOMERCIAL        AS QUANTIDADE,
    pce.VRUNITARIO,
    pce.VRLIQUIDO           AS VALORLIQ_ITEM,
    pce.PRO_CODIGO          AS PRO_COD,
    pro.CDUTILIZESTAB	    AS CODIGO_ESTABELECIMENTO,
    pro.DESCRICAO           AS PRO_DESCRICAO
        
FROM CPE cpe
LEFT JOIN PCE pce
  ON  pce.EMP_CODIGO = cpe.EMP_CODIGO
  AND pce.CPE_SEQ    = cpe.SEQ
LEFT JOIN PRO pro
  ON  pro.EMP_CODIGO = pce.EMP_CODIGO
  AND pro.CODIGO     = pce.PRO_CODIGO
WHERE cpe.EMP_CODIGO = 915
AND cpe.DATA BETWEEN '2025-02-01 00:00:00' AND '2025-02-28 23:59:59.999' AND cpe.situacao =0

-- ORDER BY cpe.DATA DESC, pce.SEQ ASC
;


"""

ARQ_UNICO = r"Y:\Contabil\LEANDRO\Programação\Estoque estudos 28092025\Empresa\VendasCF-e.csv"

def stream_append(cur, sql, writer, origem, wrote_header):
    cur.execute(sql)
    cols = [d[0] for d in cur.description]  # nomes efetivos vindos da query

    # Índices mapeados para cada coluna do HEADER (exceto ORIGEM)
    index_map = []
    for head_col in HEADER[:-1]:
        real_col = HEADER_TO_SQL.get(head_col, head_col)
        try:
            index_map.append(cols.index(real_col))
        except ValueError:
            index_map.append(None)  # não encontrado na query

    if not wrote_header:
        writer.writerow(HEADER)
        wrote_header = True

    # Índices especiais para tratar formatação (preservar zeros à esquerda no Excel)
    idx_chave = None
    try:
        idx_chave = cols.index("CHAVEELET")
    except ValueError:
        pass

    idx_cdutil = None
    try:
        # "CDUTILIZESTAB" no HEADER mapeia para "CODIGO_ESTABELECIMENTO" na query
        idx_cdutil = cols.index(HEADER_TO_SQL.get("CDUTILIZESTAB", "CDUTILIZESTAB"))
    except ValueError:
        pass

    for row in cur:  # iteração streaming
        row = list(row)

        # Prefixa apostrofo em CHAVEELET
        if idx_chave is not None and row[idx_chave] is not None:
            s = str(row[idx_chave])
            if not s.startswith("'"):
                row[idx_chave] = "'" + s

        # Prefixa apostrofo em CDUTILIZESTAB (coluna "CODIGO_ESTABELECIMENTO")
        if idx_cdutil is not None and row[idx_cdutil] is not None:
            s = str(row[idx_cdutil])
            if not s.startswith("'"):
                row[idx_cdutil] = "'" + s

        # Reordena/seleciona conforme HEADER e inclui ORIGEM
        out = [row[idx] if idx is not None else None for idx in index_map]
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
            wrote_header = stream_append(cur, SQL1, w, "CPE_PCE_PRO", wrote_header)
        print(f"✅ Arquivo único gerado: {ARQ_UNICO}")
    finally:
        con.close()

if __name__ == "__main__":
    main()
