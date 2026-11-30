"""Florida (FDLE) FIBRS offense totals by agency: Orlando-area police have no usable FBI data.

The FBI's agency-level data has long been incomplete for Florida: Orlando PD reports nothing
in any year 2019-2024, and Orange County Sheriff only one month of 2024. FDLE publishes the
offenses its agencies submitted to the state's incident-based system (FIBRS), 2021-present:
https://www.fdle.state.fl.us/crime-public-safety/crime-data/florida-incident-based-report-reporting-system-fibrs

Output: data/processed/fdle_fibrs_agency.parquet (violent and property counts per agency-year).
"""
import sys

import pandas as pd

from common import PROCESSED, RAW, download, save

URL = "https://www.fdle.state.fl.us/home/showpublisheddocument/36/639292062208230000"
DEST = RAW / "fdle" / "fibrs_offenses.xlsx"


def inventory(path) -> str:
    lines = []
    for sheet, df in pd.read_excel(path, sheet_name=None, header=None, nrows=30).items():
        lines += [f"--- sheet {sheet!r}", df.to_string(max_cols=40, max_colwidth=40)]
    full = pd.read_excel(path, sheet_name=None, header=None)
    lines += [f"--- full sizes: { {k: v.shape for k, v in full.items()} }"]
    for sheet, df in full.items():
        hits = df[df.astype(str).apply(lambda r: r.str.contains("Orlando|Orange County|Seminole",
                                                                  case=False)).any(axis=1)]
        lines += [f"--- {sheet!r}: rows mentioning Orlando/Orange/Seminole (first 40)",
                  hits.head(40).to_string(max_cols=40, max_colwidth=40)]
    return "\n".join(lines)


def main():
    path = download(URL, DEST)
    if "--inventory" in sys.argv:
        (PROCESSED / "fdle_inventory.txt").write_text(inventory(path))
        print("  wrote data/processed/fdle_inventory.txt")
        return
    raise SystemExit("parser not written yet: run with --inventory first")


if __name__ == "__main__":
    main()
