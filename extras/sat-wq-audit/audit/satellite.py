"""Scene search, matching and index extraction. Requires requirements-satellite.txt and network access."""
import numpy as np
import pandas as pd
from .indices import compute_all

PC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
SENSORS = {
    "s2": {"collection": "sentinel-2-l2a", "bands": ["B02", "B03", "B04", "B05", "B06", "B8A", "SCL"], "res": 20, "start": "2015-07-01"},
    "landsat": {"collection": "landsat-c2-l2", "bands": ["blue", "green", "red", "nir08", "qa_pixel"], "res": 30, "start": "2013-04-01"},
    "s3": {"collection": "sentinel-3-olci-wfr-l2-netcdf", "bands": [], "res": 300, "start": "2016-04-01"},
}


def _client():
    import planetary_computer as pc
    from pystac_client import Client
    return Client.open(PC_URL, modifier=pc.sign_inplace)


def find_scene(client, lat, lon, date, sensor, window_days):
    """Lowest-cloud scene within +/- window_days; ties broken by smallest |offset|. Returns (item, offset) or (None, None)."""
    cfg = SENSORS[sensor]
    d = pd.Timestamp(date)
    if d < pd.Timestamp(cfg["start"]):
        return None, None
    rng = f"{(d - pd.Timedelta(days=window_days)).date()}/{(d + pd.Timedelta(days=window_days)).date()}"
    items = list(client.search(collections=[cfg["collection"]], intersects={"type": "Point", "coordinates": [lon, lat]},
                               datetime=rng).items())
    if not items:
        return None, None
    key = lambda it: (it.properties.get("eo:cloud_cover", 100), abs((pd.Timestamp(it.datetime).tz_localize(None) - d).days))
    best = min(items, key=key)
    return best, (pd.Timestamp(best.datetime).tz_localize(None) - d).days


def land_fraction(scl_window):
    """Fraction of the 3x3 window not classified water (SCL class 6)."""
    return float(np.mean(np.asarray(scl_window) != 6))


def extract_s2(item, lat, lon, win=3):
    """Median reflectance over win x win pixels at the index site; also water-mask land fraction."""
    import stackstac, planetary_computer as pc
    bands = SENSORS["s2"]["bands"]
    da = stackstac.stack([item], assets=bands, epsg=32600 + int(round((lon + 180) / 6 + 0.5)) if lat >= 0 else 32700 + int(round((lon + 180) / 6 + 0.5)),
                         resolution=20, bounds_latlon=(lon - 0.0006, lat - 0.0006, lon + 0.0006, lat + 0.0006))
    arr = da.isel(time=0).compute()
    h, w = arr.sizes["y"] // 2, arr.sizes["x"] // 2
    sl = arr.isel(y=slice(h - win // 2, h + win // 2 + 1), x=slice(w - win // 2, w + win // 2 + 1))
    refl = {b: float(np.nanmedian(sl.sel(band=b).values) * 1e-4) for b in bands if b != "SCL"}
    refl["land_fraction"] = land_fraction(sl.sel(band="SCL").values)
    return refl


def match_row(client, row, sensor, window_days, win=3):
    item, off = find_scene(client, row["lat"], row["lon"], row["visit_date"], sensor, window_days)
    if item is None:
        return {"scene_id": None, "day_offset": np.nan}
    if sensor == "s2":
        refl = extract_s2(item, row["lat"], row["lon"], win)
        out = compute_all(refl)
        out.update(land_fraction=refl["land_fraction"])
    else:
        raise NotImplementedError(f"{sensor}: map bands to S2-equivalents in extract_* and reuse compute_all")
    out.update(scene_id=item.id, day_offset=off, cloud_cover=item.properties.get("eo:cloud_cover"))
    return out


def run_matching(fields, sensor="s2", window_days=7, win=3, lake_median=False, cache=None):
    """One row per site-date. Results cached to parquet so the scene retrieval happens once."""
    client = _client()
    recs = []
    for i, row in fields.iterrows():
        rec = match_row(client, row, sensor, window_days, win)
        rec["_idx"] = i
        recs.append(rec)
    res = pd.DataFrame(recs).set_index("_idx")
    out = fields.join(res.add_suffix(f"__{sensor}"))
    if cache:
        out.to_parquet(cache)
    return out


def water_width_m(lat, lon, jrc_water_path=None):
    """Water-body width at the index site from a land-cover/JRC water layer; stub until a layer is chosen."""
    raise NotImplementedError("Choose JRC Global Surface Water or NLCD and implement chord length at (lat, lon).")


def run_acolite(scene_dir, out_dir, acolite_dir):
    """Run ACOLITE (dark spectrum fitting) on a downloaded L1C scene; returns Rrs NetCDF paths."""
    import subprocess, sys
    subprocess.run([sys.executable, f"{acolite_dir}/launch_acolite.py", "--cli", "--inputfile", scene_dir,
                    "--output", out_dir, "--l2w_parameters=rhos_*,rhow_*"], check=True)
