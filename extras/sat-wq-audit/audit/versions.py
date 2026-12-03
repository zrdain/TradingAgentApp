"""Record every version/date the audit depends on into out/versions.json."""
import json, datetime, importlib.metadata as md, platform


def record(cfg, extra=None, path="out/versions.json"):
    pk = {}
    for name in ["cyfi", "pystac-client", "planetary-computer", "stackstac", "dataretrieval", "pandas", "numpy", "statsmodels"]:
        try:
            pk[name] = md.version(name)
        except md.PackageNotFoundError:
            pk[name] = None
    info = {"run_date": datetime.date.today().isoformat(), "python": platform.python_version(), "packages": pk,
            "stac_catalog": "https://planetarycomputer.microsoft.com/api/stac/v1", "config": cfg,
            "TODO_manual": {"acolite_commit": None, "sen2cor_processing_baseline": "per scene (see matchups.csv scene_id)",
                            "nars_file_release_dates": None, "cyfi_model_version": None}}
    info.update(extra or {})
    with open(path, "w") as f:
        json.dump(info, f, indent=2, default=str)
