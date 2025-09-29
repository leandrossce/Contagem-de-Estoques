# o carregamento fica um pouco mais lento com a inserção da descrição do item

import fdb, csv

SQL = """Empresa
    nvc.EMP_CODIGO,
    nvc.SEQ AS DOC_SEQ,
    nvc.DTEMISSAO,
    nvc.CHAVEELET,
    pnc.NVC_SEQ,
    pnc.SEQ               AS ITEM_SEQ,
    pnc.CFO_CODIGO,
    pnc.UNIDMEDIDA AS UNIDMEDIDA,
    pnc.QUANTIDADE,
    pnc.VRTOTAL,
    pnc.PRO_CODIGO,
	pro.CDUTILIZESTAB	    AS CODIGO_ESTABELECIMENTO,
    pro.DESCRICAO         AS PRO_DESCRICAO
FROM NVC nvc
JOIN PNC pnc
  ON  nvc.EMP_CODIGO = pnc.EMP_CODIGO
 AND nvc.SEQ        = pnc.NVC_SEQ
LEFT JOIN PRO pro
  ON  pro.EMP_CODIGO = pnc.EMP_CODIGO
 AND pro.CODIGO     = pnc.PRO_CODIGO
WHERE nvc.EMP_CODIGO = 7867
  AND nvc.DTEMISSAO BETWEEN '2025-02-01 00:00:00' AND '2025-02-28 23:59:59.999';
"""





con = fdb.connect(
    dsn="localhost/3050:F:\\ACFISCALREAL25.FDB",
    user="SYSDBA",
    password="masterkey",
    charset="UTF8"
)

try:
    cur = con.cursor()
    cur.execute(SQL)
    cols = [d[0] for d in cur.description]

    with open('Y:\\Contabil\\LEANDRO\\Programação\\Estoque estudos 28092025\\Sercon\\NFCE.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(cols)
        for row in cur:  # stream: linha a linha
            row = list(row)

			# Índices das colunas pelo nome
            idx_chave = cols.index("CHAVEELET")
            idx_cdutil = cols.index("CODIGO_ESTABELECIMENTO")

			# Se tiver valor em CHAVEELET, prefixa apóstrofo
            if row[idx_chave] is not None:
                row[idx_chave] = "'" + str(row[idx_chave])

			# Se tiver valor em CDUTILIZESTAB, prefixa apóstrofo
            if row[idx_cdutil] is not None:
                row[idx_cdutil] = "'" + str(row[idx_cdutil])

            w.writerow(row)

finally:
    con.close()
