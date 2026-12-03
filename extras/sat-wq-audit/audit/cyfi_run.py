"""CyFi cell-density estimates (DrivenData). CLI: `cyfi predict` takes a CSV of latitude, longitude, date."""
import subprocess, tempfile
from pathlib import Path
import pandas as pd


def run_cyfi(fields, out_csv="out/cyfi_preds.csv"):
    with tempfile.TemporaryDirectory() as t:
        samples = Path(t) / "samples.csv"
        fields.assign(date=fields["visit_date"].dt.strftime("%Y-%m-%d"), latitude=fields["lat"], longitude=fields["lon"],
                      sample_id=fields.index)[["sample_id", "latitude", "longitude", "date"]].to_csv(samples, index=False)
        subprocess.run(["cyfi", "predict", str(samples), "--output-path", out_csv], check=True)
    p = pd.read_csv(out_csv)
    return fields.join(p.set_index("sample_id")[["density_cells_per_ml"]].rename(columns={"density_cells_per_ml": "cyfi_density"}))
