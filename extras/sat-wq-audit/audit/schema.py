"""Canonical matchup schema shared by every stage."""
FIELD_COLS = ["site_id", "visit_date", "lat", "lon", "survey", "cycle", "water_body",
              "matchup_set", "chl_ugl", "color_pcu", "doc_mgl", "turb_ntu", "tp", "tn",
              "area_km2", "depth_m", "salinity", "ecoregion", "cyano_biovolume",
              "phycocyanin_field", "fdom_field", "shore_dev", "hour_offset_zero"]
# Satellite columns are suffixed by sensor/correction, e.g. ndci_s2_sen2cor.
TARGETS = {
    "chlorophyll": {"field": "chl_ugl", "sat": ["ndci", "b5b4", "cyfi_density"]},
    "turbidity": {"field": "turb_ntu", "sat": ["turb_nechad", "turb_dogliotti"]},
    "color": {"field": "color_pcu", "sat": ["cdom_b2b3", "cdom_b3b4"]},
    "cyanobacteria": {"field": "cyano_biovolume", "sat": ["mci", "cyan_index"]},
}
CLASSES = ["lake", "river", "estuary"]
