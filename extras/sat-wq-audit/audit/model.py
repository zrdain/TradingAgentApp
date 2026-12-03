"""Error model: log error ~ log covariates + class + ecoregion, site random effect, bootstrap CI."""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

BASE_TERMS = ["np.log10(color_pcu)", "np.log10(doc_mgl)", "np.log10(turb_ntu)",
              "np.log10(area_km2)", "np.log10(depth_m)", "day_offset", "C(water_body)", "C(ecoregion)"]


def _formula(y, df, extra_terms=()):
    terms = [t for t in BASE_TERMS + list(extra_terms)]
    # drop terms whose columns are entirely missing so the model still fits on sparse sets
    keep = []
    for t in terms:
        col = t.replace("np.log10(", "").replace("C(", "").rstrip(")")
        if col in df and df[col].notna().any():
            keep.append(t)
    if "salinity" in df and df["salinity"].notna().sum() > 30:
        keep.append("salinity")
    return f"{y} ~ " + " + ".join(keep)


def _prep(df, y):
    d = df.copy()
    for c in ["color_pcu", "doc_mgl", "turb_ntu", "area_km2", "depth_m"]:
        if c in d:
            d.loc[d[c] <= 0, c] = np.nan
    return d.dropna(subset=[y, "color_pcu"])


def fit(df, y, extra_terms=()):
    """Mixed model with site random intercept when sites repeat, else OLS with site-clustered SEs."""
    d = _prep(df, y)
    f = _formula(y, d, extra_terms)
    d = d.dropna(subset=[c for c in ["doc_mgl", "turb_ntu", "area_km2", "depth_m"] if c in f])
    repeated = d["site_id"].duplicated().any()
    if repeated and d["site_id"].nunique() > 10:
        try:
            return smf.mixedlm(f, d, groups=d["site_id"]).fit(reml=False), d, f
        except Exception:
            pass
    return smf.ols(f, d).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(d["site_id"])[0]}), d, f


def color_partial_r2(df, y, extra_terms=()):
    d = _prep(df, y)
    f_full = _formula(y, d, extra_terms)
    cols = [c for c in ["doc_mgl", "turb_ntu", "area_km2", "depth_m"] if c in f_full]
    d = d.dropna(subset=cols)
    full = smf.ols(f_full, d).fit()
    reduced = smf.ols(f_full.replace("np.log10(color_pcu) + ", ""), d).fit()
    return float((reduced.ssr - full.ssr) / reduced.ssr)


def bootstrap_color(df, y, reps=2000, seed=0, dark_pcu=70, oversample=3, extra_terms=()):
    """Cluster (site) bootstrap of the log10(color) coefficient; dark-water sites oversampled in resampling weights
    and the estimator reweighted back via inverse sampling probability."""
    rng = np.random.default_rng(seed)
    d = _prep(df, y)
    sites = d.groupby("site_id")["color_pcu"].max()
    w = np.where(sites > dark_pcu, oversample, 1.0)
    p = w / w.sum()
    ids = sites.index.to_numpy()
    groups = {k: g for k, g in d.groupby("site_id")}
    f = _formula(y, d, extra_terms)
    coefs = []
    for _ in range(reps):
        pick = rng.choice(ids, size=len(ids), replace=True, p=p)
        bd = pd.concat([groups[k] for k in pick], ignore_index=True)
        wt = np.where(bd["color_pcu"] > dark_pcu, 1 / oversample, 1.0)
        try:
            m = smf.wls(f, bd.dropna(subset=["doc_mgl", "turb_ntu", "area_km2", "depth_m"]),
                        weights=wt[bd[["doc_mgl", "turb_ntu", "area_km2", "depth_m"]].notna().all(axis=1).to_numpy()]).fit()
            coefs.append(m.params["np.log10(color_pcu)"])
        except Exception:
            continue
    c = np.array(coefs)
    return {"n_boot": int(c.size), "lo": float(np.percentile(c, 2.5)), "hi": float(np.percentile(c, 97.5))} if c.size else {}


def results_markdown(name, res, f, r2, ci):
    key = "np.log10(color_pcu)"
    coef = res.params.get(key, np.nan)
    lines = [f"## {name}", "", f"Formula: `{f}`", "",
             f"- log10(color) coefficient: **{coef:.3f}** (bootstrap 95% CI {ci.get('lo', float('nan')):.3f} to {ci.get('hi', float('nan')):.3f}, n_boot={ci.get('n_boot', 0)})",
             f"- Partial R² of color: **{r2:.3f}**", "",
             "| term | coef | se |", "|---|---|---|"]
    for k in res.params.index:
        if k.startswith("C(ecoregion)"):
            continue
        lines.append(f"| {k} | {res.params[k]:.3f} | {res.bse[k]:.3f} |")
    return "\n".join(lines) + "\n"
