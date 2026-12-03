import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from .schema import TARGETS


def figure_by_color(tab, target, path):
    t = tab[tab["target"] == target]
    if t.empty:
        return
    fig, ax = plt.subplots(figsize=(6, 4))
    idxs = t["index"].unique()
    w = 0.8 / len(idxs)
    labels = list(t["color_bin"].astype(str).unique())
    for i, idx in enumerate(idxs):
        g = t[t["index"] == idx].set_index(t["color_bin"].astype(str))
        ax.bar(np.arange(len(labels)) + i * w, [g["mult_mae"].get(l, np.nan) for l in labels], w, label=idx)
    ax.axhline(1, color="k", lw=.5)
    ax.set_xticks(np.arange(len(labels)) + w * (len(idxs) - 1) / 2, labels)
    ax.set(xlabel="True color (PCU)", ylabel="Multiplicative MAE (x)", title=f"{target}: error by color class")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def site_error_map(d, err_col, path):
    x = d.dropna(subset=[err_col, "lat", "lon"])
    fig, ax = plt.subplots(figsize=(9, 5))
    sc = ax.scatter(x["lon"], x["lat"], c=x[err_col], cmap="RdBu_r", vmin=-1, vmax=1, s=8)
    fig.colorbar(sc, label="log10(sat) - log10(field)")
    ax.set(xlim=(-125, -66), ylim=(24, 50), xlabel="lon", ylabel="lat", title=err_col)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
