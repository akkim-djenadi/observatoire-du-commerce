"""Services du module « Histoire du Commerce » : clients d'API (BAN, Sirene, BODACC, Pappers) et réconciliation.

Les fonctions d'analyse (lecture des réponses, réconciliation) sont pures et testées sans réseau ; les appels
réseau sont mis en cache 24 h par Streamlit et prennent un « jeton » : l'augmenter force une nouvelle requête
(bouton « Actualiser le dossier »).
"""
