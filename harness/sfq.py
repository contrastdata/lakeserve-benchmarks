"""sfq.py: a Snowflake connection with key-pair authentication, from scripts/config.env: SNOWFLAKE_ACCOUNT,
SNOWFLAKE_USER, SNOWFLAKE_ROLE, SNOWFLAKE_DATABASE, SNOWFLAKE_PRIVATE_KEY_FILE (an unencrypted PKCS#8 PEM). As a script,
runs each argument as a statement and prints the rows (SF_COLS=a,b picks columns)."""
import os
import sys


def private_key():
    from cryptography.hazmat.primitives import serialization

    pem = open(os.path.expanduser(os.environ["SNOWFLAKE_PRIVATE_KEY_FILE"]), "rb").read()
    return serialization.load_pem_private_key(pem, password=None).private_bytes(
        serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def connect(warehouse=None, schema=None):
    import snowflake.connector

    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"], user=os.environ["SNOWFLAKE_USER"], private_key=private_key(),
        role=os.environ.get("SNOWFLAKE_ROLE"), database=os.environ.get("SNOWFLAKE_DATABASE", "BENCH"),
        schema=schema, warehouse=warehouse or os.environ.get("SNOWFLAKE_WAREHOUSE") or None, login_timeout=60)


if __name__ == "__main__":
    cur = connect().cursor()
    for q in sys.argv[1:]:
        try:
            cur.execute(q)
            rows, cols = cur.fetchall(), [d[0] for d in cur.description or []]
            want = [c for c in os.environ.get("SF_COLS", "").split(",") if c in cols]
            idx = [cols.index(c) for c in want] or range(len(cols))
            print("==", q)
            print("  ", [cols[i] for i in idx])
            for r in rows[:40]:
                print("  ", [r[i] for i in idx])
        except Exception as e:  # noqa: BLE001
            print("==", q, "ERROR", str(e)[:300])
