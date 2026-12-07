"""
Husky Bites application - database access helper.

Every function here opens a short-lived connection, does one thing, and
closes it. There is no global connection pool: for a class-project demo
with a handful of concurrent users this is simple and safe, and it avoids
"stale connection" bugs. A production app would use a connection pool
(e.g. PyMySQL does not ship one, but libraries like DBUtils do); that is
a reasonable optimization to mention in the report but not required here.
"""

import os

import pymysql
import pymysql.cursors


def _ssl_options():
    """
    Cloud MySQL hosts (e.g. Aiven) require an encrypted connection; the
    local Homebrew server does not. Set DB_SSL_CA to the host's CA
    certificate (the PEM text itself) to verify the server, or DB_SSL=1
    to encrypt without verifying. With neither set, behaviour is unchanged.
    """
    ca_pem = os.environ.get("DB_SSL_CA")
    if ca_pem:
        path = "/tmp/db-ca.pem"   # /tmp is the only writable folder on Vercel
        if not os.path.exists(path):
            with open(path, "w") as f:
                f.write(ca_pem)
        return {"ssl": {"ca": path}}
    if os.environ.get("DB_SSL") == "1":
        return {"ssl": {"check_hostname": False, "verify_mode": 0}}
    return {}


def get_connection():
    return pymysql.connect(
        **_ssl_options(),
        host=os.environ.get("DB_HOST", "127.0.0.1"),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "husky_bites"),
        port=int(os.environ.get("DB_PORT", "3306")),
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    )


def query(sql, params=None):
    """Run a SELECT and return a list of dict rows."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()
    finally:
        conn.close()


def execute(sql, params=None):
    """Run an INSERT/UPDATE/DELETE outside of a stored procedure."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
    finally:
        conn.close()


def call_procedure(name, args, result_sets=0, out_params=0):
    """
    Call a MySQL stored procedure.

    PyMySQL follows the same convention as the mysqlclient/MySQLdb driver:
    callproc() copies every argument into a session variable named
    @_<procedure name>_<position>, 0-indexed. IN/INOUT values are read by
    the procedure as usual; OUT values are written back into that
    session variable and have to be read back with a separate SELECT,
    because the MySQL wire protocol does not return OUT parameters any
    other way.

    - result_sets: how many SELECTs the procedure itself returns
      (sp_vendor_report returns 3; most procedures here return 0).
    - out_params: how many OUT parameters are declared, always the last
      ones in the parameter list (sp_place_order has exactly one).

    Returns (list_of_result_sets, list_of_out_values).
    """
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.callproc(name, args)

            sets = []
            for i in range(result_sets):
                sets.append(cur.fetchall())
                if i < result_sets - 1:
                    cur.nextset()

            outs = []
            if out_params:
                first_out = len(args) - out_params
                names = [f"@_{name}_{first_out + i}" for i in range(out_params)]
                cur.execute("SELECT " + ", ".join(names))
                row = cur.fetchone()
                outs = list(row.values())

            return sets, outs
    finally:
        conn.close()
