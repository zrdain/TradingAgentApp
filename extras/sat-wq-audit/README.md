# Satellite water-quality error audit vs. EPA NARS (scaffold)

Implements the brief `Brief_Satellite_Chl_Error_by_Color_National.md`. **Status: scaffold.** Core math
(indices, error definitions, color-class tables, error model, bootstrap, presence-absence) is unit-tested on
synthetic data (`pytest tests`). Nothing here has run against real downloads yet.

## Run
```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-satellite.txt
# 1. download NARS (NLA, NRSA, NCCA), GLORIA, national monitoring CSVs into data/nars, data/international
# 2. edit config.yaml: file names + column_map (inspect headers; they differ by cycle)
.venv/bin/python run_pipeline.py all
```
Stages are resumable (`fields`, `match`, `cyfi`, `analyze`); intermediate parquet lives in `out/`.

## Known gaps (must be done before results are trustworthy)
- NARS column names in `config.yaml` are guesses; verify per cycle. Cyano biovolume column names in `fields.cyano_biovolume` likewise.
- Landsat and Sentinel-3 extraction (`satellite.match_row`) raises NotImplementedError; ACOLITE needs L1C download + `run_acolite`, then write `out/matched_s2_acolite.parquet`.
- Lake-median satellite value robustness variant, water-body width (`water_width_m`), and shoreline development are not computed.
- CDOM ratio indices are uncalibrated placeholders (calibrate or swap in the published inland CDOM algorithm); NDCI/B5B4/MCI are unitless and are median-offset calibrated per index in `analysis.add_errors` — state this in the write-up.
- `cyan_index` (Sentinel-3 CyAN) is not implemented. CDOM440 to PCU factor (`fields.CDOM440_TO_PCU`) is approximate.
- Dark-water Southeast/Coastal Plain flag is a crude ecoregion/bounding-box heuristic; replace with EPA ecoregion codes.
- `load_usgs` needs `data/usgs_optical_sites.csv` and has not been run against live NWIS; sonde units are relative, score separately.
- Checks to confirm on real data: matchup counts and loss fractions (`matchup_counts.csv`), CyFi presence-absence accuracy vs the published 72% (printed in `analyze`), robustness table.
- Wetlands (NWCA) are excluded: assessment areas are a few metres wide, under canopy; no pixel resolves them.
- Versions: `out/versions.json` records packages and dates; fill in ACOLITE commit and NARS release dates by hand.

## Outputs (written to `out/`)
matchups.csv, matchup_counts.csv, error_model_results.md, error_by_color_class.csv + error_by_color_<target>.png,
site_error_map.png, ecoregion_errors.csv, error_by_sensor.csv, error_by_correction.csv, dark_water_subset.csv, robustness.csv.
Cyanobacteria uses biovolume as a proxy: report it in its own section.
