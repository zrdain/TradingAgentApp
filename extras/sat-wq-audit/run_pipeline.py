"""End-to-end driver. Stages: fields -> match -> cyfi -> analyze.
Usage: python run_pipeline.py [fields|match|cyfi|analyze|all] [--config config.yaml]
Each stage reads/writes parquet or csv in out_dir so reruns resume where they stopped."""
import argparse, yaml, pandas as pd
from pathlib import Path
from audit import fields as F, analysis as A, model as M, figures as G, versions
from audit.schema import TARGETS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", nargs="?", default="all")
    ap.add_argument("--config", default="config.yaml")
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config))
    out = Path(cfg["out_dir"]); out.mkdir(exist_ok=True)
    st = a.stage

    if st in ("fields", "all"):
        F.build_field_table(cfg).to_parquet(out / "fields.parquet")
    if st in ("match", "all"):
        from audit import satellite as S
        fields = pd.read_parquet(out / "fields.parquet")
        S.run_matching(fields, "s2", cfg["window_days"], cfg["pixel_window"], cache=out / "matched_s2_sen2cor.parquet")
        S.run_matching(fields, "s2", cfg["robust_window_days"], cfg["pixel_window"], cache=out / "matched_s2_3day.parquet")
        S.run_matching(fields, "landsat", cfg["window_days"], cache=out / "matched_landsat.parquet")
        # ACOLITE and Sentinel-3 stages: see audit/satellite.py run_acolite and README.
    if st in ("cyfi", "all"):
        from audit.cyfi_run import run_cyfi
        m = pd.read_parquet(out / "matched_s2_sen2cor.parquet")
        run_cyfi(m[m["scene_id__s2"].notna()], str(out / "cyfi_preds.csv")).to_parquet(out / "matched_with_cyfi.parquet")
    if st in ("analyze", "all"):
        analyze(cfg, out)
    versions.record(cfg, path=str(out / "versions.json"))


def analyze(cfg, out):
    fields = pd.read_parquet(out / "fields.parquet")
    m = pd.read_parquet(out / "matched_with_cyfi.parquet")
    d = A.add_errors(m)
    d.drop(columns=["color_bin"]).assign(color_bin=d["color_bin"].astype(str)).to_csv(out / "matchups.csv", index=False)
    A.matchup_counts(fields, m).to_csv(out / "matchup_counts.csv", index=False)

    tab = A.color_class_tables(d, cfg)
    tab.to_csv(out / "error_by_color_class.csv", index=False)
    for t in TARGETS:
        G.figure_by_color(tab, t, out / f"error_by_color_{t}.png")

    # Pre-specified model: chlorophyll error vs color, CyFi and NDCI side by side.
    md = ["# Error model results\n", "Pre-specified: color coefficient in the chlorophyll error model. All else exploratory (bootstrap CIs, no significance grid).\n"]
    for y in [c for c in d.columns if c.startswith("err_") and d[c].notna().sum() > 50]:
        try:
            res, dd, f = M.fit(d, y)
            md.append(M.results_markdown(y, res, f, M.color_partial_r2(d, y), M.bootstrap_color(d, y, cfg["bootstrap_reps"], cfg["seed"], cfg["dark_water_pcu"], cfg["dark_oversample_factor"])))
        except Exception as e:
            md.append(f"## {y}\n\nmodel failed: {e}\n")
    (out / "error_model_results.md").write_text("\n".join(md))

    ycy = "err_chlorophyll_cyfi_density"
    if "cyfi_density" in d:
        for th in cfg["chl_proxy_thresholds_ugl"]:
            print("CyFi presence-absence vs chl>=", th, A.cyfi_accuracy(d, cfg, th))

    G.site_error_map(d, "err_chlorophyll_ndci", out / "site_error_map.png")
    A.ecoregion_table(d, [c for c in d if c.startswith("err_chlorophyll")]).to_csv(out / "ecoregion_errors.csv", index=False)
    A.dark_water_subset(d, cfg).to_csv(out / "dark_water_subset.csv", index=False)

    frames = {"sentinel2": d}
    for name, f in [("landsat", "matched_landsat.parquet"), ("sentinel3", "matched_s3.parquet")]:
        if (out / f).exists():
            frames[name] = A.add_errors(pd.read_parquet(out / f), sensor=name if name != "landsat" else "landsat")
    A.error_by_sensor(frames, cfg).to_csv(out / "error_by_sensor.csv", index=False)

    if (out / "matched_s2_acolite.parquet").exists():
        da = A.add_errors(pd.read_parquet(out / "matched_s2_acolite.parquet"))
        A.error_by_correction(d, da).to_csv(out / "error_by_correction.csv", index=False)

    d3 = A.add_errors(pd.read_parquet(out / "matched_s2_3day.parquet")) if (out / "matched_s2_3day.parquet").exists() else None
    A.robustness(d, d3, None, cfg).to_csv(out / "robustness.csv", index=False)


if __name__ == "__main__":
    main()
