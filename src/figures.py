"""Graphiques d'analyse (disponibilité, robustesse, importance)."""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from src import config as C
from src.experiences import description

sns.set_theme(style="whitegrid", context="notebook")


def _sauver(fig, nom, dossier):
    if dossier is not None:
        dossier.mkdir(parents=True, exist_ok=True)
        fig.savefig(dossier / f"{nom}.png", dpi=150, bbox_inches="tight")


def disponibilite_naturelle(df, dossier=None):
    """Taux d'observations disponibles par mois (données réelles brutes)."""
    d = df.assign(mois=df["date"].dt.month)
    taux = d.groupby("mois")[["m_optique_t", "m_radar_t", "m_climat"]].mean() * 100
    taux.columns = ["Optique (S2 sans nuage)", "Radar (S1)", "Climat"]
    fig, ax = plt.subplots(figsize=(8, 4))
    taux.plot(ax=ax, marker="o")
    ax.set(xlabel="Mois", ylabel="Disponibilité (%)", ylim=(0, 105),
           title="Disponibilité naturelle des modalités")
    _sauver(fig, "disponibilite_naturelle", dossier)
    return fig


def series_exemple(df, point_id, dossier=None):
    s = df[df["point_id"] == point_id].sort_values("date")
    fig, axes = plt.subplots(3, 1, figsize=(10, 7), sharex=True)
    axes[0].plot(s["date"], s["NDVI"], "o-", ms=3, label="NDVI")
    axes[0].set_ylabel("NDVI")
    axes[1].plot(s["date"], s["VV"], label="VV")
    axes[1].plot(s["date"], s["VH"], label="VH")
    axes[1].set_ylabel("σ0 (dB)")
    axes[1].legend()
    axes[2].bar(s["date"], s["precip"], width=C.PAS_JOURS, color="tab:blue")
    axes[2].set_ylabel("Pluie (mm)")
    fig.suptitle(f"Point {point_id} - classe {s['classe_sol'].iloc[0]}")
    _sauver(fig, f"serie_point_{point_id}", dossier)
    return fig


def barres_scenarios(resume, modeles, scenarios, dossier=None, nom="scenarios"):
    d = resume[resume["modele"].isin(modeles) & resume["scenario"].isin(scenarios)]
    d = d.assign(etiquette=d["scenario"] + " - " + d["scenario"].map(description))
    ordre = [f"{s} - {description(s)}" for s in scenarios]
    fig, ax = plt.subplots(figsize=(10, 0.45 * len(scenarios) + 2))
    sns.barplot(data=d, y="etiquette", x="RMSE", hue="modele", order=ordre, ax=ax)
    ax.set(ylabel="", xlabel="RMSE (NDVI)", title="Erreur selon le scénario")
    _sauver(fig, nom, dossier)
    return fig


def courbe_disponibilite(resultats, prefixe="B", dossier=None, nom=None):
    """RMSE en fonction du taux d'observations disponibles (moy. ± é.-t.)."""
    d = resultats[resultats["scenario"].str.match(rf"^{prefixe}\d+$")
                  | (resultats["scenario"] == "A")].copy()
    d["dispo"] = d["scenario"].map(lambda s: 100 if s == "A" else int(s[1:]))
    fig, ax = plt.subplots(figsize=(7, 4.5))
    sns.lineplot(data=d, x="dispo", y="RMSE", hue="modele", marker="o",
                 errorbar="sd", ax=ax)
    ax.invert_xaxis()
    titre = "optiques" if prefixe == "B" else "radar"
    ax.set(xlabel=f"Observations {titre} disponibles (%)", ylabel="RMSE",
           title=f"Robustesse à l'absence d'observations {titre}")
    _sauver(fig, nom or f"courbe_{prefixe}", dossier)
    return fig


def carte_chaleur(resume, valeur="degr_RMSE_%", dossier=None, nom="heatmap",
                  ordre=None, colonnes=None):
    piv = resume.pivot(index="scenario", columns="modele", values=valeur)
    if ordre is not None:
        piv = piv.reindex([s for s in ordre if s in piv.index])
    if colonnes is not None:
        piv = piv[[c for c in colonnes if c in piv.columns]]
    fig, ax = plt.subplots(figsize=(1.6 * piv.shape[1] + 3, 0.45 * len(piv) + 1.5))
    fmt = ".3f" if valeur == "RMSE" else ".1f"
    sns.heatmap(piv, annot=True, fmt=fmt, cmap="rocket_r", ax=ax,
                cbar_kws={"label": valeur})
    ax.set(xlabel="", ylabel="")
    _sauver(fig, nom, dossier)
    return fig


def importance(imp, dossier=None):
    fig, ax = plt.subplots(figsize=(6, 3.5))
    sns.barplot(data=imp, x="hausse_RMSE", y="modalite", errorbar="sd", ax=ax)
    ax.set(xlabel="Hausse de RMSE quand la modalité est permutée", ylabel="",
           title="Importance par modalité (permutation)")
    _sauver(fig, "importance_modalites", dossier)
    return fig


def predictions(y, yhat, titre, dossier=None, nom="pred_vs_obs"):
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.hexbin(y, yhat, gridsize=40, mincnt=1, cmap="viridis")
    lim = [min(np.min(y), np.min(yhat)), max(np.max(y), np.max(yhat))]
    ax.plot(lim, lim, "r--", lw=1)
    ax.set(xlabel="NDVI observé (t+1)", ylabel="NDVI prédit", title=titre)
    _sauver(fig, nom, dossier)
    return fig
