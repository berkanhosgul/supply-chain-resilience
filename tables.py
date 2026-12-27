"""Read tables in Turkish/European or US format: numbers, dates and column names."""
import re

import pandas as pd


def to_number(s):
    """Text -> number, deciding the format for the whole column:
    1.234,5 / 860,0 (Turkish/European)  vs.  1,234.5 / 1,360 (US/UK)."""
    if pd.api.types.is_numeric_dtype(s):
        return s.astype(float)
    raw = s.astype(str).str.strip()
    neg = raw.str.match(r"^\(.*\)$") | raw.str.endswith("-") | raw.str.startswith("-")   # (100), 100-, -100
    s = raw.str.replace(r"[^\d,.]", "", regex=True)          # drop currency signs, spaces, letters
    has_c, has_d = s.str.contains(","), s.str.contains(r"\.")
    both = s[has_c & has_d]
    if len(both):                       # both separators: the LAST one is the decimal mark
        euro = (both.str.rfind(",") > both.str.rfind(".")).mean() > .5
    elif has_c.any():                   # only commas: "12,5" is decimal; "1,234" everywhere is thousands
        after = s[has_c].str.extract(r",(\d+)$")[0].str.len()
        euro = bool((after != 3).any())
    elif has_d.any():                   # only dots: "1.234.567" / every value like 1.234 -> thousands
        euro = bool(s[has_d].str.match(r"^\d{1,3}(\.\d{3})+$").all() and s[has_d].str.count(r"\.").max() > 1)
    else:
        euro = False
    s = s.str.replace(".", "", regex=False).str.replace(",", ".", regex=False) if euro else s.str.replace(",", "", regex=False)
    out = pd.to_numeric(s, errors="coerce")
    return out.where(~neg, -out)


def dayfirst(s):
    """31.12.2024 / 31/12/2024 -> day first; 12/31/2024 -> month first.
    Decided from all values: a first number > 12 means day-first, a second number > 12 means month-first.
    If every date is ambiguous: dots = Turkish/European (day-first), slashes = US (month-first)."""
    vals = pd.Series(s.dropna().astype(str).str.strip().unique())
    m = vals.str.extract(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})").dropna()
    if m.empty:
        return False
    a, b = m[0].astype(int), m[1].astype(int)
    if (a > 12).any():
        return True
    if (b > 12).any():
        return False
    return bool(vals.str.match(r"^\d{1,2}\.\d{1,2}\.").any())


def norm(name):
    tr = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosucgiosuaiu")
    return re.sub(r"[^a-z0-9]+", "_", str(name).translate(tr).lower()).strip("_")


def read_upload(upload):
    if upload.name.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(upload)
    return pd.read_csv(upload, sep=None, engine="python")
