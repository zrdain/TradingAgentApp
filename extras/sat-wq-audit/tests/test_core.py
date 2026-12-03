import numpy as np, pandas as pd
from audit import errors as E, indices as I, model as M, analysis as A


def synth(n=600, seed=1, beta=-0.3):
    r = np.random.default_rng(seed)
    d = pd.DataFrame({"site_id": np.arange(n) % 500, "color_pcu": 10 ** r.uniform(0.5, 2.3, n),
                      "doc_mgl": 10 ** r.uniform(0, 1.5, n), "turb_ntu": 10 ** r.uniform(0, 1.5, n),
                      "area_km2": 10 ** r.uniform(-1, 2, n), "depth_m": 10 ** r.uniform(0, 1.5, n),
                      "day_offset": r.integers(0, 8, n), "water_body": r.choice(["lake", "river"], n),
                      "ecoregion": r.choice(["A", "B", "C"], n)})
    d["err"] = beta * np.log10(d["color_pcu"]) + r.normal(0, .2, n)
    return d


def test_log_error_and_mae():
    e = E.log_error([10, 100], [1, 1])
    assert np.allclose(e, [1, 2])
    assert np.isclose(E.mult_mae([np.log10(2), -np.log10(2)]), 2)
    assert np.isnan(E.log_error([0], [1])[0])


def test_bins():
    assert list(E.color_bin([5, 20, 60, 150])) == ["<20", "20-50", "50-100", ">100"]


def test_presence_absence():
    r = E.presence_absence([2e4, 2e4, 1, 1], [15, 5, 15, 5], 1e4, 10)
    assert r["sensitivity"] == 0.5 and r["false_alarm"] == 0.5


def test_indices():
    assert np.isclose(I.ndci(0.02, 0.03), 0.2)
    assert I.mci(0.01, 0.03, 0.02) > 0
    assert I.nechad_turbidity(0.0) == 0


def test_model_recovers_color_coefficient():
    d = synth()
    res, _, _ = M.fit(d, "err")
    assert abs(res.params["np.log10(color_pcu)"] - (-0.3)) < 0.1
    ci = M.bootstrap_color(d, "err", reps=60, seed=0)
    assert ci["lo"] < -0.3 < ci["hi"]
    assert M.color_partial_r2(d, "err") > 0.3


def test_color_table():
    d = synth()
    d["color_bin"] = E.color_bin(d["color_pcu"])
    t = E.table_by_color(d, "err")
    assert t["n"].sum() == len(d)


def test_analysis_smoke():
    r = np.random.default_rng(0)
    d = synth(300)
    d["chl_ugl"] = 10 ** r.uniform(0, 2, 300)
    d["ndci__s2"] = r.uniform(0.01, 0.4, 300)
    d["cyfi_density"] = 10 ** r.uniform(2, 6, 300)
    d["day_offset__s2"] = r.integers(-7, 8, 300)
    e = A.add_errors(d)
    cfg = {"cyfi_threshold_cells_ml": 10000, "chl_proxy_thresholds_ugl": [10, 20]}
    t = A.color_class_tables(e, cfg)
    assert {"ndci", "cyfi_density"} <= set(t["index"])
    assert "sens_chl10" in t.columns
