"""Graphique du classement des villes : barres horizontales, du pire (en haut) au meilleur, et ligne de médiane."""
import pandas as pd
import plotly.graph_objects as go

from ui_charts import ANTHRACITE, _style

ROUGE = "#C0262D"        # ville mise en avant
ORANGE = "#E07B24"       # ville de référence du projet
NEUTRE = "#BDB1A8"
HAUTEUR_BARRE = 24


def couleurs_barres(villes: list[str], reference: str, en_avant: str | None) -> list[str]:
    return [ORANGE if v == reference else ROUGE if v == en_avant else NEUTRE for v in villes]


def barres_classement(df: pd.DataFrame, colonne: str, mediane: float | None, reference: str,
                      en_avant: str | None) -> go.Figure:
    """`df` déjà trié du pire au meilleur (colonnes « Ville » et `colonne`)."""
    d = df.dropna(subset=[colonne])
    villes = list(d["Ville"])
    fig = go.Figure(go.Bar(
        x=d[colonne], y=villes, orientation="h", text=[f"{v:.1f}".replace(".", ",") for v in d[colonne]],
        textposition="outside", cliponaxis=False,
        marker=dict(color=couleurs_barres(villes, reference, en_avant), line=dict(width=0)),
        hovertemplate="%{y} : %{x:.1f} pour 10 000 habitants<extra></extra>",
    ))
    fig = _style(fig, 40 + HAUTEUR_BARRE * max(len(d), 1))
    fig.update_yaxes(autorange="reversed", showgrid=False, ticksuffix="  ")
    plafond = float(d[colonne].max()) * 1.12 if len(d) else 1
    fig.update_xaxes(range=[0, plafond], showticklabels=False)
    fig.update_layout(bargap=0.28, margin=dict(l=8, r=8, t=30, b=8))
    if mediane is not None:
        fig.add_vline(x=mediane, line=dict(color=ANTHRACITE, width=1.5, dash="dash"),
                      layer="below")
        fig.add_annotation(x=mediane, y=1, yref="paper", yanchor="bottom", showarrow=False,
                           text=f"Médiane : {mediane:.1f}".replace(".", ","),
                           font=dict(size=12, color=ANTHRACITE))
    return fig
