"""Graphique du pouvoir d'achat local : les communes les plus aisées du rayon, puis la ville étudiée."""
import plotly.graph_objects as go

from pouvoir_achat import Diagnostic
from ui_charts import ANTHRACITE, _style

ORANGE = "#E07B24"       # ville étudiée
OCRE = "#E2A24A"         # communes aisées
HAUTEUR_BARRE = 30


def _euros(x: float) -> str:
    return f"{x:,.0f} €".replace(",", " ")


def lignes_graphique(d: Diagnostic) -> list[tuple[str, float, str]]:
    """(étiquette, revenu, couleur) : le top, puis la ville si elle a un revenu publié."""
    lignes = [(f"{c.lieu.nom} · {c.distance_km:.0f} km", c.revenu, OCRE) for c in d.top]
    if d.revenu_ville is not None:
        lignes.append((f"{d.ville.nom} ({d.rang}ᵉ)", d.revenu_ville, ORANGE))
    return lignes


def barres_pouvoir_achat(d: Diagnostic) -> go.Figure:
    lignes = lignes_graphique(d)
    fig = go.Figure(go.Bar(
        x=[r for _, r, _ in lignes], y=[e for e, _, _ in lignes], orientation="h",
        text=[_euros(r) for _, r, _ in lignes], textposition="outside", cliponaxis=False,
        marker=dict(color=[c for _, _, c in lignes], line=dict(width=0)),
        hovertemplate="%{y} : %{x:,.0f} € par an<extra></extra>",
    ))
    fig = _style(fig, 40 + HAUTEUR_BARRE * max(len(lignes), 1))
    fig.update_yaxes(autorange="reversed", showgrid=False, ticksuffix="  ")
    plafond = max((r for _, r, _ in lignes), default=1) * 1.15
    fig.update_xaxes(range=[0, plafond], showticklabels=False)
    fig.update_layout(bargap=0.3, margin=dict(l=8, r=8, t=8, b=8), font=dict(color=ANTHRACITE))
    return fig
