"""Puerto Rico Police Type I crimes by municipality (San Juan metro has no FBI data).

Source: Instituto de Estadísticas de Puerto Rico, "Delitos Tipo I" (Policía de Puerto Rico),
https://www.estadisticas.pr.gov/en-us/productos/delitos-tipo-i . One ZIP per month. The
categories follow the FBI's UCR model, so they map onto the same violent/property split:
  violent  = asesinatos/homicidios, violaciones, robos, agresiones agravadas
  property = escalamientos, apropiaciones ilegales, hurto de autos

Output: data/processed/pr_police_crime.parquet, one row per municipality for CRIME_YEAR, with
county_fips (PR municipios are county-equivalents) so build_tables.py can treat each
municipality like a reporting agency in the San Juan metro.
"""
import sys
import zipfile

import pandas as pd

from common import PROCESSED, RAW, download, save

CRIME_YEAR = 2025
_A = "https://cdn.prod.website-files.com/68f911f0119e84487100c03a/"
_B = "https://cdn.prod.website-files.com/68f15428f2f00cf6d4bcef46/"
URLS = {
    "2025-01": _A + "695579593a34c40ab57c033c_Policia-DelitosTipoI-2025-01.zip",
    "2025-02": _A + "69557a20fa5aeb8da3c5997b_Policia-DelitosTipoI-2025-02.zip",
    "2025-03": _A + "69557cf1294f0ec3a02c1cd6_Policia-DelitosTipoI-2025-03.zip",
    "2025-04": _A + "69557d301e2c0c3ef7ca9db1_Policia-DelitosTipoI-2025-04.zip",
    "2025-05": _A + "69557d6fd5c1c9e7076cde28_Policia-DelitosTipoI-2025-05.zip",
    "2025-06": _A + "69557d93f79822a0739d04e9_Policia-DelitosTipoI-2025-06.zip",
    "2025-07": _A + "69557dbe61d957342f232d46_Policia-DelitosTipoI-2025-07.zip",
    "2025-08": _B + "69557ff4267f5920fabdff25_Policia-DelitosTipoI-2025-08.zip",
    "2025-09": _B + "69557ff7500939b4cf088ac8_Policia-DelitosTipoI-2025-09.zip",
    "2025-10": _B + "69557ff5be8c60bdacbc7c6a_Policia-DelitosTipoI-2025-10%20(1).zip",
    "2025-11": _B + "69557ff5be8c60bdacbc7c8e_Policia-DelitosTipoI-2025-11.zip",
    "2025-12": "https://cdn.prod.website-files.com/68f911f0119e84487100c03a/"
               "697bbe2ddd5a892f33c956d3_Policia-DelitosTipoI-2025-12.zip",
}
DIR = RAW / "pr_police"


def fetch() -> dict[str, list]:
    """Download and unzip every month. Returns {month: [extracted file paths]}."""
    out = {}
    for month, url in URLS.items():
        z = download(url, DIR / f"{month}.zip")
        dest = DIR / month
        with zipfile.ZipFile(z) as zf:
            zf.extractall(dest)
        out[month] = sorted(p for p in dest.rglob("*") if p.is_file())
    return out


def inventory(files: dict[str, list]) -> str:
    """Plain-text look inside the files (names, sheets, first rows) for writing the parser."""
    lines = []
    for month, paths in files.items():
        for p in paths:
            lines.append(f"### {month}  {p.relative_to(DIR)}  ({p.stat().st_size:,} bytes)")
            if month not in ("2025-01", "2025-12"):
                continue                       # two months are enough to see the layout
            try:
                if p.suffix.lower() == ".pdf" and "unicip" in p.name:
                    import pdfplumber
                    with pdfplumber.open(p) as pdf:
                        lines.append(f"--- {len(pdf.pages)} pages")
                        for i, page in enumerate(pdf.pages[:3]):
                            lines += [f"--- page {i + 1} text", (page.extract_text() or "")[:6000]]
                            for t in page.extract_tables()[:2]:
                                lines += [f"--- page {i + 1} table", "\n".join(" | ".join(map(str, r)) for r in t[:60])]
                if p.suffix.lower() in (".xlsx", ".xls"):
                    for sheet, df in pd.read_excel(p, sheet_name=None, header=None, nrows=40).items():
                        lines += [f"--- sheet {sheet!r} shape~{df.shape}", df.to_string(max_cols=30)]
                elif p.suffix.lower() in (".csv", ".txt"):
                    df = pd.read_csv(p, nrows=40, encoding="latin-1", sep=None, engine="python")
                    lines += [f"--- columns {list(df.columns)}", df.head(25).to_string(max_cols=30)]
            except Exception as e:  # noqa: BLE001 — inventory is best-effort
                lines.append(f"    (could not read: {e})")
    return "\n".join(lines)


def main():
    files = fetch()
    if "--inventory" in sys.argv:
        (PROCESSED / "pr_police_inventory.txt").write_text(inventory(files))
        print("  wrote data/processed/pr_police_inventory.txt")
        return
    raise SystemExit("parser not written yet: run with --inventory first")


if __name__ == "__main__":
    main()
