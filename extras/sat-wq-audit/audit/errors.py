"""Error definitions and color-class tables."""
import numpy as np
import pandas as pd

BIN_LABELS = ["<20", "20-50", "50-100", ">100"]


def log_error(sat, field):
    """log10(satellite) - log10(field); NaN where either is non-positive."""
    sat, field = np.asarray(sat, float), np.asarray(field, float)
    ok = (sat > 0) & (field > 0)
    out = np.full(sat.shape, np.nan)
    out[ok] = np.log10(sat[ok]) - np.log10(field[ok])
    return out


def mult_mae(err_log):
    """Multiplicative MAE: 10**mean(|log error|). 1 = perfect, 2 = typically within a factor of 2."""
    e = np.asarray(err_log, float)
    e = e[~np.isnan(e)]
    return float(10 ** np.mean(np.abs(e))) if e.size else np.nan


def bias_factor(err_log):
    e = np.asarray(err_log, float)
    e = e[~np.isnan(e)]
    return float(10 ** np.mean(e)) if e.size else np.nan


def color_bin(color_pcu, edges=(0, 20, 50, 100, np.inf)):
    return pd.cut(pd.Series(color_pcu), bins=list(edges), labels=BIN_LABELS, right=False)


def presence_absence(sat_density, field_chl, sat_thresh=10_000, field_thresh=10):
    """Sensitivity and false-alarm rate. Positive = field chl >= field_thresh."""
    s = np.asarray(sat_density, float) >= sat_thresh
    f = np.asarray(field_chl, float) >= field_thresh
    tp, fn = (s & f).sum(), (~s & f).sum()
    fp, tn = (s & ~f).sum(), (~s & ~f).sum()
    return {
        "sensitivity": tp / (tp + fn) if tp + fn else np.nan,
        "false_alarm": fp / (fp + tn) if fp + tn else np.nan,
        "accuracy": (tp + tn) / max(len(s), 1),
        "n_pos": int(tp + fn), "n_neg": int(fp + tn),
    }


def table_by_color(df, err_col, bin_col="color_bin", extra=None):
    rows = []
    for b, g in df.groupby(bin_col, observed=True):
        r = {bin_col: b, "n": int(g[err_col].notna().sum()),
             "mult_mae": mult_mae(g[err_col]), "bias_factor": bias_factor(g[err_col])}
        if extra:
            r.update(extra(g))
        rows.append(r)
    return pd.DataFrame(rows)
