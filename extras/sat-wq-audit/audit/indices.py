"""Satellite index formulas on surface reflectance (Sentinel-2 band names; Landsat/OLCI mapped in satellite.py).

Published algorithms: NDCI (Mishra & Mishra 2012), Nechad et al. 2010 single band,
MCI (Gower 2005). CDOM ratio coefficients are PLACEHOLDERS to be calibrated or replaced with the
inland CDOM-literature algorithm chosen; they are flagged in the results as such.
"""
import numpy as np

NECHAD_RED = {"A": 228.1, "C": 0.1641}   # Nechad 2010, ~665 nm
NECHAD_NIR = {"A": 3078.9, "C": 0.2112}  # ~865 nm


def ndci(b4, b5):
    return (b5 - b4) / (b5 + b4)


def ratio_b5b4(b4, b5):
    return b5 / b4


def nechad_turbidity(rrs_or_rho, band="red"):
    p = NECHAD_RED if band == "red" else NECHAD_NIR
    rho = np.asarray(rrs_or_rho, float)
    return p["A"] * rho / (1 - rho / p["C"])


def dogliotti_turbidity(red, nir, lo=0.05, hi=0.07):
    """Dogliotti 2015 switching: red algorithm in clear water, NIR in turbid, blended between."""
    t_red = 289.29 * red / (1 - red / 0.1686)
    t_nir = 3078.9 * nir / (1 - nir / 0.2112)
    w = np.clip((red - lo) / (hi - lo), 0, 1)
    return (1 - w) * t_red + w * t_nir


def cdom_b2b3(b2, b3):
    return b2 / b3  # monotone proxy; calibrate to PCU on the training split if used


def cdom_b3b4(b3, b4):
    return b3 / b4


def mci(b4, b5, b6, w4=665.0, w5=705.0, w6=740.0):
    """Maximum Chlorophyll Index: red-edge peak height over baseline (Gower 2005)."""
    base = b4 + (b6 - b4) * (w5 - w4) / (w6 - w4)
    return b5 - base


def compute_all(refl: dict) -> dict:
    """refl: band name -> reflectance (scalar or array). Returns every index."""
    b = refl
    out = {
        "ndci": ndci(b["B04"], b["B05"]),
        "b5b4": ratio_b5b4(b["B04"], b["B05"]),
        "turb_nechad": nechad_turbidity(b["B04"], "red"),
        "turb_dogliotti": dogliotti_turbidity(b["B04"], b["B8A"]),
        "cdom_b2b3": cdom_b2b3(b["B02"], b["B03"]),
        "cdom_b3b4": cdom_b3b4(b["B03"], b["B04"]),
        "mci": mci(b["B04"], b["B05"], b["B06"]),
    }
    return out
