"""Load field data from the five matchup sets into the canonical schema (audit/schema.py).

NARS file layouts differ by cycle: after downloading, inspect headers and edit `column_map`
in config.yaml (or add per-source overrides under a `column_map` key in a nars_sources entry).
"""
import numpy as np
import pandas as pd
from pathlib import Path
from .schema import FIELD_COLS

CDOM440_TO_PCU = 18.0  # approx PCU per m^-1 of a440 (Hazen/CDOM literature range ~15-25); sensitivity-test it.


def _read(path):
    return pd.read_csv(path, low_memory=False)


def load_nars(cfg):
    d = Path(cfg["data_dir"])
    cm = cfg["column_map"]
    frames = []
    for s in cfg["nars_sources"]:
        chem, site = _read(d / "nars" / s["chem"]), _read(d / "nars" / s["site"])
        df = chem.merge(site, on=cm["site_id"], how="left", suffixes=("", "_site"))
        out = pd.DataFrame({k: df[v] if v in df else np.nan for k, v in cm.items()})
        out["visit_date"] = pd.to_datetime(out["visit_date"], errors="coerce")
        if s["water_body"] == "lake":
            out["area_km2"] = out["area_km2"] / 100.0  # AREA_HA -> km2
        out["survey"], out["cycle"], out["water_body"] = s["survey"], s["cycle"], s["water_body"]
        out["matchup_set"] = "us_survey"
        if "phyto" in s:
            ph = _read(d / "nars" / s["phyto"])
            out = out.merge(cyano_biovolume(ph, cm["site_id"]), on="site_id", how="left")
        frames.append(out)
    return pd.concat(frames, ignore_index=True)


CYANO_TAXA_HINTS = ("CYANO", "MICROCYSTIS", "DOLICHOSPERMUM", "ANABAENA", "APHANIZOMENON",
                     "PLANKTOTHRIX", "CYLINDROSPERMOPSIS", "RAPHIDIOPSIS")


def cyano_biovolume(phyto, site_col, taxon_col="TAXA_ID_NAME", bv_col="BIOVOLUME", class_col="ALGAL_GROUP"):
    """Sum cyanobacterial biovolume per site. Adjust column names to the downloaded phytoplankton file."""
    if class_col in phyto:
        is_cy = phyto[class_col].astype(str).str.upper().str.contains("CYANO")
    else:
        is_cy = phyto[taxon_col].astype(str).str.upper().str.contains("|".join(CYANO_TAXA_HINTS))
    g = phyto[is_cy].groupby(site_col)[bv_col].sum().rename("cyano_biovolume").reset_index()
    return g.rename(columns={site_col: "site_id"})


def load_usgs(cfg, site_list_csv="usgs_optical_sites.csv"):
    """Continuous sondes via dataRetrieval (python port) / NWIS IV web service.
    Parameter codes: 32316 chlorophyll fluorescence, 32318 phycocyanin, 63680 turbidity, 32295 fDOM (ug/L QSE).
    Returns one row per site-day at the overpass hour (matched later by the satellite stage)."""
    import dataretrieval.nwis as nwis
    sites = pd.read_csv(Path(cfg["data_dir"]) / site_list_csv)  # columns: site_no, lat, lon, area_km2, depth_m
    rows = []
    for _, s in sites.iterrows():
        iv, _ = nwis.get_iv(sites=s["site_no"], parameterCd="32316,32318,63680,32295", start="2016-01-01")
        if iv.empty:
            continue
        iv = iv.reset_index()
        tcol = [c for c in iv.columns if "datetime" in str(c).lower()][0]
        pc = {"00": None}
        out = pd.DataFrame({"visit_date": pd.to_datetime(iv[tcol], utc=True)})
        for code, name in [("32316", "chl_ugl"), ("32318", "phycocyanin_field"), ("63680", "turb_ntu"), ("32295", "fdom_field")]:
            col = next((c for c in iv.columns if code in str(c) and "cd" not in str(c)), None)
            out[name] = iv[col] if col else np.nan
        out["site_id"], out["lat"], out["lon"] = s["site_no"], s["lat"], s["lon"]
        out["area_km2"], out["depth_m"] = s.get("area_km2", np.nan), s.get("depth_m", np.nan)
        rows.append(out)
    df = pd.concat(rows, ignore_index=True)
    df["matchup_set"], df["survey"], df["water_body"], df["hour_offset_zero"] = "usgs_continuous", "USGS", "river", True
    return df


def load_gloria(cfg, path="gloria_meta_and_lab.csv"):
    """GLORIA (Lehmann 2023). Columns used: GLORIA_ID, Latitude, Longitude, Date_Time_UTC, Chla, TSS, aCDOM_440."""
    g = _read(Path(cfg["data_dir"]) / "international" / path)
    out = pd.DataFrame({"site_id": g["GLORIA_ID"], "lat": g["Latitude"], "lon": g["Longitude"],
                        "visit_date": pd.to_datetime(g["Date_Time_UTC"], errors="coerce").dt.tz_localize(None),
                        "chl_ugl": g.get("Chla"), "turb_ntu": g.get("Turb", np.nan)})
    out["color_pcu"] = g["aCDOM_440"] * CDOM440_TO_PCU if "aCDOM_440" in g else np.nan
    out["matchup_set"], out["survey"], out["water_body"] = "international", "GLORIA", "lake"
    return out


def load_national_monitoring(cfg):
    """Finland SYKE, Sweden SLU, Canadian provincial, Brazil: drop each as data/international/<name>.csv with
    canonical columns plus `chl_method` (chlorophyll method enters the model as a term)."""
    frames = []
    for p in sorted((Path(cfg["data_dir"]) / "international").glob("national_*.csv")):
        df = _read(p)
        df["matchup_set"], df["survey"] = "international", p.stem
        frames.append(df)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def build_field_table(cfg, sets=("us_survey", "usgs_continuous", "international")):
    parts = []
    if "us_survey" in sets:
        parts.append(load_nars(cfg))
    if "usgs_continuous" in sets:
        parts.append(load_usgs(cfg))
    if "international" in sets:
        parts += [load_gloria(cfg), load_national_monitoring(cfg)]
    df = pd.concat([p for p in parts if len(p)], ignore_index=True)
    for c in FIELD_COLS:
        if c not in df:
            df[c] = np.nan
    df["visit_date"] = pd.to_datetime(df["visit_date"], utc=True).dt.tz_localize(None)
    df = df[df["visit_date"] >= "2013-01-01"]  # Landsat 8 record; S2 filtering happens at matching
    return df.reset_index(drop=True)
