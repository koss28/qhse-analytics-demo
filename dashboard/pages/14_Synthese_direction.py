"""Synthèse pour la direction : 5 constats chiffrés, 5 actions, 3 limites (une page).

Même contenu que reports/synthese_direction.pdf : les deux viennent de
qhse.synthesis.direction_summary (chiffres recalculés sur les données de l'atelier).
Ce n'est pas un chapitre : pas de simulation, seulement les conclusions du guide.
"""

import streamlit as st

from loader import load_tables
from qhse.config import load_plant_config
from qhse.synthesis import PDF_PATH, direction_summary
from ui import REPO_URL, fr, page_link, page_setup


@st.cache_data(show_spinner="Les chapitres refont leurs calculs…")
def summary() -> dict:
    """Chiffres et phrases de la synthèse (calculés une fois)."""
    return direction_summary(load_tables(), load_plant_config())


page_setup("Synthèse pour la direction")
data = summary()
st.title("Synthèse pour la direction")
st.caption(f"{data['title']} · {data['period']}")
st.info(f"**{data['headline']}**")

# A. Constats
st.subheader("Cinq constats")
for i, finding in enumerate(data["findings"], 1):
    euros = (f" — **{fr(finding['euros'] / 1000, 1)} k€ par an**"
             if finding["euros"] is not None else "")
    st.markdown(f"**{i}. {finding['title']}**{euros}  \n{finding['text']}")

# B. Actions
st.subheader("Cinq actions")
st.markdown("\n".join(f"{i}. {action}" for i, action in enumerate(data["actions"], 1)))

# C. Limites
st.subheader("Ce qu'il ne faut pas conclure")
st.markdown("\n".join(f"- {limit}" for limit in data["limits"]))

# D. Le PDF d'une page, et le chemin vers les preuves
if PDF_PATH.exists():
    st.download_button("📄 Télécharger la synthèse (PDF, une page)", PDF_PATH.read_bytes(),
                       file_name=PDF_PATH.name, mime="application/pdf")
st.caption("Chaque chiffre vient d'un chapitre du guide ; la page « Vérification » confronte "
           "ces conclusions à la clé des réponses.")
st.divider()
page_link("pages/13_Verification.py", "13. Vérification", "🔎")
page_link("app.py", "Table des matières", "🏠")
st.caption("Toutes les données, personnes et références sont inventées · "
           f"[code source]({REPO_URL})")
