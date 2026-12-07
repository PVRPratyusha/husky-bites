"""Parse the INSERT statements in data.sql into Python lists of dicts.

Only the standard library is used. Values are converted to int, Decimal,
None or str; dates and times stay as strings.
"""
import re
from decimal import Decimal

INSERT_RE = re.compile(r"^INSERT INTO (\w+) \(([^)]*)\) VALUES$")


def _convert(tok):
    if tok == "NULL":
        return None
    if tok in ("TRUE", "FALSE"):
        return tok == "TRUE"
    if re.fullmatch(r"-?\d+", tok):
        return int(tok)
    if re.fullmatch(r"-?\d+\.\d+", tok):
        return Decimal(tok)
    return tok


def _parse_row(line):
    """Parse one '(v1, 'text', NULL),' line into a list of values."""
    s = line.strip().rstrip(",;")
    assert s[0] == "(" and s[-1] == ")", s
    s = s[1:-1]
    vals, i, n = [], 0, len(s)
    while i < n:
        if s[i] in " ,":
            i += 1
            continue
        if s[i] == "'":
            i += 1
            buf = []
            while True:
                if s[i] == "\\":
                    buf.append(s[i + 1]); i += 2
                elif s[i] == "'" and i + 1 < n and s[i + 1] == "'":
                    buf.append("'"); i += 2
                elif s[i] == "'":
                    i += 1; break
                else:
                    buf.append(s[i]); i += 1
            vals.append("".join(buf))
        else:
            j = i
            while j < n and s[j] != ",":
                j += 1
            vals.append(_convert(s[i:j].strip()))
            i = j
    return vals


def load(path):
    tables = {}
    table = cols = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            m = INSERT_RE.match(line)
            if m:
                table = m.group(1)
                cols = [c.strip() for c in m.group(2).split(",")]
                tables.setdefault(table, [])
                continue
            if table and line.startswith("("):
                tables[table].append(dict(zip(cols, _parse_row(line))))
                if line.rstrip().endswith(";"):
                    table = None
    return tables


if __name__ == "__main__":
    import sys
    t = load(sys.argv[1])
    for name, rows in t.items():
        print(f"{name:20} {len(rows):6}")
