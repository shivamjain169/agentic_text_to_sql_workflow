"""Export full ddms_dev schema to Excel using fast pg_catalog queries."""
import psycopg2
import psycopg2.extras
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

DB = dict(host="10.1.36.127", port=5432, dbname="ddms_dev",
          user="postgres", password="ddmspostgres123", connect_timeout=15)

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
PK_FILL     = PatternFill("solid", fgColor="D9EAD3")
FK_FILL     = PatternFill("solid", fgColor="FFF2CC")
ALT_FILL    = PatternFill("solid", fgColor="F2F2F2")
WHITE_FILL  = PatternFill("solid", fgColor="FFFFFF")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)
NORMAL_FONT = Font(size=9)
BOLD_FONT   = Font(bold=True, size=9)
PK_FONT     = Font(bold=True, color="276221", size=9)
thin        = Side(style="thin", color="CCCCCC")
BORDER      = Border(left=thin, right=thin, top=thin, bottom=thin)
CENTER      = Alignment(horizontal="center", vertical="center")
LEFT        = Alignment(horizontal="left",   vertical="center")

SKIP_SCHEMAS = ('pg_catalog', 'information_schema', 'ag_catalog', 'pg_toast')


def make_header(ws, headers, widths):
    ws.row_dimensions[1].height = 20
    for i, (h, w) in enumerate(zip(headers, widths), 1):
        c = ws.cell(row=1, column=i, value=h)
        c.font = HEADER_FONT; c.fill = HEADER_FILL
        c.border = BORDER; c.alignment = CENTER
        ws.column_dimensions[get_column_letter(i)].width = w


def wcell(ws, row, col, value, fill=None, font=None, align=None):
    c = ws.cell(row=row, column=col, value=value)
    c.fill = fill or WHITE_FILL
    c.font = font or NORMAL_FONT
    c.border = BORDER
    c.alignment = align or LEFT
    return c


def main():
    print("Connecting to ddms_dev...")
    conn = psycopg2.connect(**DB)
    cur  = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    skip = "', '".join(SKIP_SCHEMAS)

    # ── Tables (pg_class — instant) ────────────────────────────────────────────
    cur.execute(f"""
        SELECT n.nspname AS table_schema, c.relname AS table_name
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind = 'r'
          AND n.nspname NOT IN ('{skip}')
        ORDER BY n.nspname, c.relname
    """)
    tables = cur.fetchall()
    print(f"  Tables:  {len(tables)}")

    # ── Columns (pg_attribute — instant) ──────────────────────────────────────
    cur.execute(f"""
        SELECT
            n.nspname                                      AS table_schema,
            c.relname                                      AS table_name,
            a.attname                                      AS column_name,
            a.attnum                                       AS ordinal_position,
            format_type(a.atttypid, a.atttypmod)           AS data_type,
            CASE WHEN a.attnotnull THEN 'NO' ELSE 'YES' END AS is_nullable,
            pg_get_expr(d.adbin, d.adrelid)                AS column_default
        FROM pg_attribute a
        JOIN pg_class     c  ON c.oid = a.attrelid
        JOIN pg_namespace n  ON n.oid = c.relnamespace
        LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
        WHERE a.attnum > 0
          AND NOT a.attisdropped
          AND c.relkind = 'r'
          AND n.nspname NOT IN ('{skip}')
        ORDER BY n.nspname, c.relname, a.attnum
    """)
    columns = cur.fetchall()
    print(f"  Columns: {len(columns)}")

    # ── Primary keys (pg_constraint — instant) ────────────────────────────────
    cur.execute(f"""
        SELECT n.nspname AS table_schema, c.relname AS table_name, a.attname AS column_name
        FROM pg_constraint con
        JOIN pg_class     c ON c.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = ANY(con.conkey)
        WHERE con.contype = 'p'
          AND n.nspname NOT IN ('{skip}')
    """)
    pk_set = {(r["table_schema"], r["table_name"], r["column_name"]) for r in cur.fetchall()}
    print(f"  PKs:     {len(pk_set)}")

    # ── Foreign keys (pg_constraint — instant) ────────────────────────────────
    cur.execute(f"""
        SELECT
            n.nspname  AS table_schema,
            c.relname  AS table_name,
            a.attname  AS column_name,
            nf.nspname AS ref_schema,
            cf.relname AS ref_table,
            af.attname AS ref_column
        FROM pg_constraint con
        JOIN pg_class     c  ON c.oid  = con.conrelid
        JOIN pg_namespace n  ON n.oid  = c.relnamespace
        JOIN pg_class     cf ON cf.oid = con.confrelid
        JOIN pg_namespace nf ON nf.oid = cf.relnamespace
        JOIN pg_attribute a  ON a.attrelid  = c.oid   AND a.attnum  = ANY(con.conkey)
        JOIN pg_attribute af ON af.attrelid = cf.oid  AND af.attnum = ANY(con.confkey)
        WHERE con.contype = 'f'
          AND n.nspname NOT IN ('{skip}')
    """)
    fk_map = {
        (r["table_schema"], r["table_name"], r["column_name"]):
        f"{r['ref_schema']}.{r['ref_table']}({r['ref_column']})"
        for r in cur.fetchall()
    }
    print(f"  FKs:     {len(fk_map)}")

    # ── Estimated row counts (pg_stat_user_tables — instant) ──────────────────
    cur.execute("SELECT schemaname, relname, n_live_tup FROM pg_stat_user_tables")
    row_counts = {(r["schemaname"], r["relname"]): r["n_live_tup"] for r in cur.fetchall()}

    cur.close(); conn.close()
    print("Queries done. Building workbook...")

    # ── Excel ──────────────────────────────────────────────────────────────────
    wb = openpyxl.Workbook()
    col_by_table = {}
    for col in columns:
        col_by_table.setdefault((col["table_schema"], col["table_name"]), []).append(col)

    # Sheet 1 — Table Summary
    ws1 = wb.active
    ws1.title = "Table Summary"
    ws1.freeze_panes = "A2"
    make_header(ws1, ["#", "Schema", "Table Name", "Est. Rows"], [5, 16, 46, 14])
    for idx, t in enumerate(tables, 1):
        fill = ALT_FILL if idx % 2 == 0 else WHITE_FILL
        rc   = row_counts.get((t["table_schema"], t["table_name"]), 0)
        wcell(ws1, idx+1, 1, idx,               fill, align=CENTER)
        wcell(ws1, idx+1, 2, t["table_schema"],  fill)
        wcell(ws1, idx+1, 3, t["table_name"],    fill)
        wcell(ws1, idx+1, 4, rc,                 fill, align=CENTER)

    # Sheet 2 — Full Column Details
    ws2 = wb.create_sheet("Column Details")
    ws2.freeze_panes = "A2"
    make_header(ws2,
        ["Schema", "Table", "Col #", "Column Name", "Data Type", "Nullable", "Default", "PK", "FK Reference"],
        [14, 42, 6, 35, 28, 9, 30, 5, 46])
    for ri, col in enumerate(columns, 2):
        key   = (col["table_schema"], col["table_name"], col["column_name"])
        is_pk = key in pk_set
        is_fk = key in fk_map
        fill  = PK_FILL if is_pk else (FK_FILL if is_fk else (ALT_FILL if ri % 2 == 0 else WHITE_FILL))
        wcell(ws2, ri, 1, col["table_schema"],   fill)
        wcell(ws2, ri, 2, col["table_name"],     fill)
        wcell(ws2, ri, 3, col["ordinal_position"],fill, align=CENTER)
        wcell(ws2, ri, 4, col["column_name"],    fill, font=BOLD_FONT if is_pk else NORMAL_FONT)
        wcell(ws2, ri, 5, col["data_type"],      fill)
        wcell(ws2, ri, 6, col["is_nullable"],    fill, align=CENTER)
        wcell(ws2, ri, 7, col["column_default"], fill)
        wcell(ws2, ri, 8, "PK" if is_pk else "", fill,
              font=PK_FONT if is_pk else NORMAL_FONT, align=CENTER)
        wcell(ws2, ri, 9, fk_map.get(key, ""),  fill)

    # Per-schema sheets
    for schema in sorted({t["table_schema"] for t in tables}):
        ws = wb.create_sheet(f"Schema - {schema}"[:31])
        ws.freeze_panes = "A2"
        make_header(ws,
            ["Table", "Column", "Data Type", "Nullable", "PK", "FK Reference", "Est. Rows"],
            [42, 35, 28, 9, 5, 46, 12])
        r = 2
        for t in [t for t in tables if t["table_schema"] == schema]:
            rc = row_counts.get((t["table_schema"], t["table_name"]), 0)
            for col in col_by_table.get((t["table_schema"], t["table_name"]), []):
                key   = (col["table_schema"], col["table_name"], col["column_name"])
                is_pk = key in pk_set
                is_fk = key in fk_map
                fill  = PK_FILL if is_pk else (FK_FILL if is_fk else (ALT_FILL if r % 2 == 0 else WHITE_FILL))
                wcell(ws, r, 1, t["table_name"],      fill)
                wcell(ws, r, 2, col["column_name"],   fill, font=BOLD_FONT if is_pk else NORMAL_FONT)
                wcell(ws, r, 3, col["data_type"],     fill)
                wcell(ws, r, 4, col["is_nullable"],   fill, align=CENTER)
                wcell(ws, r, 5, "PK" if is_pk else "", fill,
                      font=PK_FONT if is_pk else NORMAL_FONT, align=CENTER)
                wcell(ws, r, 6, fk_map.get(key, ""), fill)
                wcell(ws, r, 7, rc,                  fill, align=CENTER)
                r += 1

    out = "ddms_dev_schema.xlsx"
    wb.save(out)
    print(f"\nDone! Saved: {out}")
    print(f"Sheets: {', '.join(s.title for s in wb.worksheets)}")


main()
