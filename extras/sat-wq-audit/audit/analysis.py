"""Error tables, models, maps and robustness checks computed from matchups.csv."""
import numpy as np
import pandas as pd
from . import errors as E, model as M
from .schema import TARGETS

# Satellite indices are unitless, so log error is vs. field after a per-index log-log calibration
# (median offset) fit on the full matchup set; ratios between bins are what the audit reports.
CALIBRATED = {"ndci", "b5b4", "cdom_b2b3", "cdom_b3b4", "mci", "cyan_index"}


def add_errors(df, sensor="s2", suffix=""):
    """Adds err_<target>_<index> columns and shared covariates. suffix selects correction e.g. '_acolite'."""
    d = df.copy()
    d["day_offset"] = d.get(f"day_offset__{sensor}", np.nan).abs()
    d["color_bin"] = E.color_bin(d["color_pcu"])
    for tname, t in TARGETS.items():
        for idx in t["sat"]:
            col = f"{idx}__{sensor}{suffix}" if idx != "cyfi_density" else "cyfi_density"
            if col not in d:
                continue
            sat = d[col].astype(float)
            if idx in CALIBRATED:
                sat = sat.where(sat > 0)
                ok = sat.notna() & (d[t["field"]] > 0)
                shift = np.nanmedian(np.log10(d.loc[ok, t["field"]]) - np.log10(sat[ok])) if ok.any() else 0
                sat = sat * 10 ** shift
            d[f"err_{tname}_{idx}"] = E.log_error(sat, d[t["field"]])
    return d


def pa_extra(sat_col, field_thresh, sat_thresh=10_000):
    def f(g):
        r = E.presence_absence(g[sat_col], g["chl_ugl"], sat_thresh, field_thresh)
        return {f"sens_chl{field_thresh}": r["sensitivity"], f"falarm_chl{field_thresh}": r["false_alarm"]}
    return f


def color_class_tables(d, cfg):
    rows = []
    for tname, t in TARGETS.items():
        for idx in t["sat"]:
            ec = f"err_{tname}_{idx}"
            if ec not in d:
                continue
            extra = None
            if idx == "cyfi_density":
                fs = [pa_extra("cyfi_density", th, cfg["cyfi_threshold_cells_ml"]) for th in cfg["chl_proxy_thresholds_ugl"]]
                extra = lambda g, fs=fs: {k: v for f in fs for k, v in f(g).items()}
            tab = E.table_by_color(d, ec, extra=extra)
            tab.insert(0, "index", idx)
            tab.insert(0, "target", tname)
            rows.append(tab)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def matchup_counts(fields, matched, sensor="s2"):
    f = fields.groupby(["matchup_set", "survey", "cycle", "water_body"], dropna=False).size().rename("n_visits")
    ok = matched[matched[f"scene_id__{sensor}"].notna()].groupby(["matchup_set", "survey", "cycle", "water_body"], dropna=False).size().rename("n_matched")
    t = pd.concat([f, ok], axis=1).fillna(0).astype(int)
    t["frac_lost"] = 1 - t["n_matched"] / t["n_visits"]
    return t.reset_index()


def cyfi_accuracy(d, cfg, field_thresh=10):
    r = E.presence_absence(d["cyfi_density"], d["chl_ugl"], cfg["cyfi_threshold_cells_ml"], field_thresh)
    return r  # compare r["accuracy"] with the authors' published 0.72 on the comparable subset


def error_by_sensor(frames: dict, cfg):
    """frames: sensor -> matchups with errors already computed (same function, sensor-specific columns)."""
    out = []
    for s, d in frames.items():
        for tname in ("chlorophyll", "turbidity"):
            for idx in TARGETS[tname]["sat"]:
                ec = f"err_{tname}_{idx}"
                if ec in d:
                    t = E.table_by_color(d, ec)
                    t.insert(0, "index", idx)
                    t.insert(0, "sensor", s)
                    out.append(t)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def error_by_correction(d_sen2cor, d_acolite):
    out = []
    for name, d in [("sen2cor", d_sen2cor), ("acolite", d_acolite)]:
        for tname, t in TARGETS.items():
            for idx in t["sat"]:
                ec = f"err_{tname}_{idx}"
                if ec in d and idx != "cyfi_density":
                    tab = E.table_by_color(d, ec)
                    tab.insert(0, "index", idx)
                    tab.insert(0, "correction", name)
                    out.append(tab)
    t = pd.concat(out, ignore_index=True)
    piv = t.pivot_table(index=["index", "color_bin"], columns="correction", values="mult_mae", observed=True)
    if {"sen2cor", "acolite"} <= set(piv.columns):
        piv["pct_change"] = 100 * (piv["acolite"] / piv["sen2cor"] - 1)
    return piv.reset_index()


def dark_water_subset(d, cfg, err_col="err_chlorophyll_ndci"):
    s = d[d["color_pcu"] > cfg["dark_water_pcu"]].copy()
    eco = s["ecoregion"].astype(str)
    s["southeast_coastal_plain"] = eco.str.contains("SPL|CPL|Coastal|Southeast|Plain", case=False) | (s["lat"].between(24, 34) & s["lon"].between(-92, -75))
    s.attrs["n"] = len(s)
    return s


def ecoregion_table(d, err_cols):
    rows = []
    for ec in err_cols:
        g = d.groupby("ecoregion").agg(n=(ec, "count"), mult_mae=(ec, E.mult_mae), bias=(ec, E.bias_factor)).reset_index()
        g.insert(0, "err", ec)
        g["flag_gt3"] = g["mult_mae"] > 3
        rows.append(g)
    return pd.concat(rows, ignore_index=True)


def regional_absorption(d, y, region_flag):
    """Does adding area/shoreline dev/land fraction/color shrink the Southeast coefficient? Returns coefficient path."""
    d = d.copy()
    d["se_flag"] = region_flag.astype(float)
    import statsmodels.formula.api as smf
    out = {}
    steps = {"region only": "se_flag", "+color": "se_flag + np.log10(color_pcu)",
             "+area": "se_flag + np.log10(color_pcu) + np.log10(area_km2)",
             "+shore_dev": "se_flag + np.log10(color_pcu) + np.log10(area_km2) + shore_dev",
             "+land_fraction": "se_flag + np.log10(color_pcu) + np.log10(area_km2) + shore_dev + land_fraction__s2"}
    for k, rhs in steps.items():
        cols = [c for c in ["color_pcu", "area_km2", "shore_dev", "land_fraction__s2"] if c in rhs]
        dd = d.dropna(subset=[y] + [c for c in cols if c in d])
        if len(dd) > 20 and all(c in d for c in cols):
            out[k] = float(smf.ols(f"{y} ~ {rhs}", dd).fit().params["se_flag"])
    return pd.Series(out, name="se_coefficient")


def robustness(d_main, d_3day, d_lake_median, cfg, y="err_chlorophyll_ndci"):
    variants = {"main": d_main, "3-day window": d_3day, "lake-median pixel": d_lake_median,
                "turbidity<=50 NTU": d_main[d_main["turb_ntu"] <= cfg["turbidity_exclusion_ntu"]]}
    rows = []
    for k, d in variants.items():
        if d is None or y not in d:
            continue
        try:
            res, dd, f = M.fit(d, y)
            ci = M.bootstrap_color(d, y, reps=min(cfg["bootstrap_reps"], 500), seed=cfg["seed"])
            rows.append({"variant": k, "n": len(dd), "color_coef": res.params["np.log10(color_pcu)"], "ci_lo": ci.get("lo"), "ci_hi": ci.get("hi")})
        except Exception as e:
            rows.append({"variant": k, "error": str(e)})
    return pd.DataFrame(rows)
