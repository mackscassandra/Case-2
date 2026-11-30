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
import re
import sys
import unicodedata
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


COLS = ["asesinato", "violacion", "trata_humana", "robo", "agresion_agravada",
        "escalamiento", "apropiacion_ilegal", "vehiculo_hurtado", "total"]
VIOLENT = ["asesinato", "violacion", "robo", "agresion_agravada"]   # FBI: murder, rape, robbery, agg. assault
PROPERTY = ["escalamiento", "apropiacion_ilegal", "vehiculo_hurtado"]  # burglary, larceny, vehicle theft
ROW = re.compile(r"^([^\d|]+?)\s+((?:[\d.]+\s+){8}[\d.]+)\s*$")


def norm(name: str) -> str:
    """'MAYAGÜEZ' / 'Mayagüez Municipio' -> 'MAYAGUEZ' (accents and the word Municipio dropped)."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s.upper().replace("MUNICIPIO", "")).strip()


def parse_text(text: str) -> pd.DataFrame:
    """Rows of the 'Delitos Tipo I por Municipios' table ('1.154' = 1,154)."""
    rows = []
    for line in text.splitlines():
        m = ROW.match(line.strip())
        if m:
            nums = [int(x.replace(".", "")) for x in m.group(2).split()]
            rows.append([m.group(1).strip(), *nums])
    return pd.DataFrame(rows, columns=["municipio", *COLS])


def year_table(files: dict[str, list]) -> pd.DataFrame:
    """Full-year table: December's municipio report covers 01/01 to 31/12."""
    import pdfplumber
    dec = [p for p in files[f"{CRIME_YEAR}-12"] if p.suffix.lower() == ".pdf" and "unicip" in p.name]
    if len(dec) != 1:
        raise SystemExit(f"expected one December municipio PDF, found {[p.name for p in dec]}")
    with pdfplumber.open(dec[0]) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    if f"01/01/{CRIME_YEAR}" not in text or f"31/12/{CRIME_YEAR}" not in text:
        raise SystemExit("December report does not cover the full year")
    return parse_text(text)


def main():
    files = fetch()
    if "--inventory" in sys.argv:
        (PROCESSED / "pr_police_inventory.txt").write_text(inventory(files))
        print("  wrote data/processed/pr_police_inventory.txt")
        return
    t = year_table(files)
    total = t[t["municipio"].str.upper() == "TOTAL"]
    t = t[t["municipio"].str.upper() != "TOTAL"].copy()
    # Checks: each row's TOTAL equals its parts, and the rows add up to the island total.
    bad = t[t[COLS[:-1]].sum(axis=1) != t["total"]]
    if len(bad) or len(total) != 1 or t["total"].sum() != int(total["total"].iloc[0]):
        raise SystemExit(f"parse check failed: {len(bad)} rows don't add up; total row {len(total)}")

    import geopandas as gpd
    county = gpd.read_parquet(PROCESSED / "geo_county.parquet")
    pr = county[county["state"] == "PR"][["county_fips", "county_name"]].copy()
    pr["key"] = pr["county_name"].map(norm)
    t["key"] = t["municipio"].map(norm)
    t = t.merge(pr[["key", "county_fips"]], on="key", how="left")
    missing = t[t["county_fips"].isna()]["municipio"].tolist()
    if missing or len(t) != 78:
        raise SystemExit(f"{len(t)} municipios parsed; unmatched: {missing}")

    t["violent_count"] = t[VIOLENT].sum(axis=1)
    t["property_count"] = t[PROPERTY].sum(axis=1)
    t["crime_year"] = CRIME_YEAR
    t["source"] = "Policía de Puerto Rico, Delitos Tipo I por municipio (estadisticas.pr.gov)"
    out = t[["county_fips", "municipio", "violent_count", "property_count", *COLS, "crime_year", "source"]]
    print(f"  {len(out)} municipios, {int(out['violent_count'].sum()):,} violent and "
          f"{int(out['property_count'].sum()):,} property crimes in {CRIME_YEAR}")
    print(out[out["municipio"].map(norm).isin(["SAN JUAN", "BAYAMON", "CAROLINA", "GUAYNABO"])]
          [["municipio", "county_fips", "violent_count", "property_count"]].to_string(index=False))
    save(out, "pr_police_crime")


if __name__ == "__main__":
    main()
