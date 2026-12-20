# Observatoire du Commerce : toutes les fonctionnalités

Application : <https://observatoire-du-commerce.streamlit.app> · Développée par Akkim Djenadi pour l'Observatoire du
Commerce.

Ce document décrit, page par page, tout ce que fait l'application. Pour sa présentation générale et ses bénéfices,
voir [PRESENTATION.md](PRESENTATION.md) ; pour la mettre en ligne, [DEPLOIEMENT.md](DEPLOIEMENT.md).

**Sommaire**

1. [Accueil](#1-accueil)
2. [Le centre-ville](#2-le-centre-ville) : Commerces en difficulté, Vitalité des rues, Chiffres clés
3. [Outils](#3-outils) : S'installer, Foncier commercial, Histoire du Commerce, Comparer les villes, Classement des
   villes, Pouvoir d'achat local
4. [Rapports et exports](#4-rapports-et-exports)
5. [Ce qui tourne tout seul](#5-ce-qui-tourne-tout-seul)
6. [Rédiger avec Claude : le serveur MCP BODACC](#6-rédiger-avec-claude--le-serveur-mcp-bodacc)
7. [Commandes en ligne](#7-commandes-en-ligne)
8. [Sources de données](#8-sources-de-données)
9. [Bien lire les chiffres](#9-bien-lire-les-chiffres)

---

## 1. Accueil

Le tableau de bord de **n'importe quelle commune de France**, sans lancer de recherche.

- **Choix de la ville** par ses premières lettres (API Découpage administratif), avec le département et la population
  pour distinguer les homonymes.
- **Chiffres sur 12 mois** : défaillances, créations et radiations d'entreprises, leur évolution sur un an et leur
  valeur pour 10 000 habitants.
- **Courbes année par année** : défaillances par année, créations par année.
- **Pour Montpellier** : le centre-ville en détail, avec l'indice de vitalité, quatre repères sur 12 mois et les
  chiffres par quartier.
- **Rapports** : le rapport PDF de la ville choisie (2 pages) et, pour Montpellier, la note de conjoncture du mois.
- **Explorer** : des raccourcis vers chaque analyse.

## 2. Le centre-ville

*Centre-ville de Montpellier, à partir de la collecte mensuelle.*

### Commerces en difficulté

Les commerces du centre-ville en redressement, en sauvegarde ou en liquidation.

- **Recherche** : ville, période (les derniers mois, ou de tel mois à tel mois) et types d'annonce. Une recherche déjà
  faite reste en mémoire 6 heures.
- **Filtres** : zones, secteurs, statuts, recherche par nom, rue ou SIREN.
- **Carte** : chaque commerce coloré selon son statut (ocre = encore sauvable, terracotta = liquidation, gris =
  clôturé).
- **Tendances** :
  - répartition par zone et par secteur ;
  - courbe d'évolution par année (ouvertures, conversions en liquidation, clôtures) ;
  - annonces publiées par type, année par année ;
  - **comparaison année X contre année Y**, toujours sur les mêmes jours de l'année ;
  - **par procédure** (liquidation, redressement, sauvegarde, conversion, clôture) : taux d'évolution d'une année à
    l'autre et courbe sur une longue période.
- **Fiche de chaque commerce** : historique et texte de chaque jugement.
- **Fiche d'aide** pour les commerces encore sauvables : mandataire, administrateur, date limite de déclaration des
  créances, interlocuteurs utiles.
- **Annonces** : toutes les annonces, avec le lien vers bodacc.fr.
- **Exports** : Excel de la vue filtrée, rapport PDF.

### Vitalité des rues

Un **indice de 0 à 100** pour chaque zone et chaque rue, mois par mois.

- **Six composantes** : solde d'ouvertures et de fermetures, défaillances, diversité de l'offre, part
  d'indépendants, locaux libérés, prix des locaux.
- **Offre de chaque rue**, ouvertures et fermetures, évolution dans le temps.
- Une vue « Comprendre les chiffres » explique la méthode.

### Chiffres clés

La page publique, pour la presse et les partenaires.

- Les 5 grands chiffres du mois, l'indice mois par mois, le classement des rues, la note PDF.
- **Graphiques intégrables** dans un article ou un site, mis à jour automatiquement :
  `/chiffres-cles?embed=true&graphique=indice` ou `graphique=rues`.

## 3. Outils

### S'installer

Pour les porteurs de projet.

- **Carte des locaux** confirmés ou **probablement libérés** (commerce fermé ou en liquidation).
- **Repères par rue** : indice de vitalité, offre existante, ce qui manque par rapport au quartier, prix des locaux.

### Foncier commercial

Qui possède les murs des commerces : petits propriétaires ou foncières ?

- **Ville et périmètre au choix** : toute la ville, une zone (Montpellier), des rues choisies (classées par nombre de
  locaux) ou des sections cadastrales (l'Écusson par défaut à Montpellier). Les données d'une autre ville se préparent
  en un clic (environ 40 secondes).
- **Classement des propriétaires** :
  - petits propriétaires (particuliers, SCI détenant peu de locaux ; seuil réglable, 3 par défaut) ;
  - foncières et investisseurs institutionnels (SA, SAS, SCPI, OPCI, multipropriétaires) ;
  - acteurs publics (collectivités, bailleurs sociaux, aménageurs, sociétés d'économie mixte) ;
  - autres.

  Les réseaux (Enedis, GRDF, RTE…) sont écartés.
- **Deux lectures** : part des propriétaires et part du parc commercial.
- **Concentration** : poids des 5 et des 10 premiers propriétaires.
- **Graphiques** : répartition en anneau, histogramme de la taille des patrimoines, top 10 des propriétaires.
- **Exports** : compte rendu Markdown, synthèse CSV, détail CSV.

### Histoire du Commerce

L'histoire d'un local commercial, à partir d'une adresse, d'une enseigne ou d'un SIRET.

- **Aperçu** : détection des locaux d'angle, choix des boutiques à l'adresse, richesse des données disponibles.
- **Dossier du local** :
  - exploitants successifs, durées d'exploitation et périodes de vacance ;
  - ventes du fonds de commerce et leur prix ;
  - procédures collectives ;
  - comptes des exploitants (publiés ou confidentiels), enrichis par Pappers si une clé est configurée ;
  - **score de stabilité** du local.
- **Vérifications de terrain** et signalement d'une erreur.
- Données mises en cache 24 heures ; « Actualiser le dossier » relance les appels pour ce local seulement.

### Comparer les villes

Jusqu'à 7 villes françaises, depuis 2017, mois par mois.

- **Indicateurs** : défaillances, créations, radiations, et **dynamisme** (créations pour 1 défaillance).
- **Pour 10 000 habitants** pour comparer des villes de tailles différentes.
- **Périmètre** : toutes activités, ou commerces seulement (estimation par mots-clés, vente en ligne exclue).
- **Lissage** sur 3 ou 12 mois.
- Classements, tableau récapitulatif avec l'évolution sur 12 mois, vue « Comprendre les chiffres », export CSV.
- Toute ville s'ajoute en tapant son nom ; Montpellier garde toujours sa couleur terracotta.

### Classement des villes

Les défaillances pour 10 000 habitants, **du pire au meilleur élève**, sur les 12 derniers mois complets.

- **31 villes par défaut** (Lyon, Bordeaux, Grenoble, Montpellier, Marseille, Toulouse, Rennes…) ; on en retire ou en
  ajoute librement.
- **Médiane des autres villes** : la ville de référence leur est comparée sans peser dans la médiane.
- **Ville de référence en orange** (Montpellier par défaut) et **ville mise en avant en rouge** (Grenoble par défaut).
- **Chiffres clés** : médiane, rang de la ville de référence, son taux et son écart à la médiane.
- Tableau détaillé (liquidations, redressements, sauvegardes, évolution sur un an) et export CSV.
- Les ex æquo sont départagés par le taux exact, avant arrondi. Le classement se met à jour chaque mois.

### Pouvoir d'achat local

Les **communes les plus aisées autour d'une ville**, et la place de la ville parmi elles : un argument pour
l'accessibilité du centre-ville en voiture.

- **Choix de la ville** et du **rayon** (10 à 100 km à vol d'oiseau, 50 km par défaut).
- **Top 10 des communes** au plus haut niveau de vie médian (INSEE), avec leur distance, leur population et l'écart
  avec la ville.
- **Place de la ville** parmi toutes les communes du rayon, et **nombre d'habitants** vivant dans des communes plus
  aisées qu'elle.
- **Argumentaire chiffré** prêt à reprendre dans un courrier ou une présentation.
- **Taille des communes** : toutes, ou plus de 1 000, 5 000 ou 10 000 habitants pour écarter les petits villages.
- Tableau détaillé et export CSV. Les communes non publiées par l'INSEE (secret statistique) sont comptées et
  signalées.

## 4. Rapports et exports

| Document | Où | Contenu |
|---|---|---|
| Rapport PDF d'une ville | Accueil | 2 pages : défaillances, créations, radiations, évolutions, courbes |
| Rapport PDF « Commerces en difficulté » | Commerces en difficulté | Chiffres, graphiques et liste des commerces de la vue |
| Note de conjoncture mensuelle (PDF) | Accueil, Chiffres clés | Produite automatiquement chaque mois |
| Excel des commerces | Commerces en difficulté | Exactement la vue filtrée |
| CSV des séries | Comparer les villes | Séries mensuelles des villes comparées |
| CSV du classement | Classement des villes | Rang, taux, défaillances par type, évolution |
| CSV du top des communes aisées | Pouvoir d'achat local | Top 10 avec distance, population, revenu, écart |
| Compte rendu Markdown, CSV | Foncier commercial | Synthèse et détail des propriétaires |
| Graphiques intégrables | Chiffres clés | Code à coller dans un article ou un site |

Si Chromium n'est pas disponible, les rapports sont fournis en HTML, prêts à imprimer en PDF depuis le navigateur.

## 5. Ce qui tourne tout seul

| Quand | Quoi |
|---|---|
| **Le 2 de chaque mois** | Collecte des commerces (Sirene), des ventes de locaux (DVF) et des procédures (BODACC), calcul de l'indice de vitalité, **note de conjoncture PDF**. Tout est enregistré : l'application en ligne se met à jour seule. |
| **Chaque lundi** | **Alerte** : les commerces du centre-ville placés en redressement ou en sauvegarde dans la semaine, avec leur fiche d'aide, envoyée par e-mail via un ticket GitHub. |
| **Une fois par an** | À lancer à la main : nouvelle extraction des fichiers fonciers de la DGFiP (`python3 foncier_donnees.py 34172`). |

Les données consultées en ligne sont mises en cache : 6 heures pour les recherches BODACC, 24 heures pour l'Histoire
du Commerce, le mois pour le classement des villes, 30 jours pour les revenus INSEE et la liste des communes.

## 6. Rédiger avec Claude : le serveur MCP BODACC

Un serveur MCP (`mcp_bodacc.py`) donne à Claude les chiffres officiels du BODACC pour rédiger des mails de
prospection sans inventer de chiffres.

| Outil | Ce qu'il fait |
|---|---|
| `chiffres_bodacc` | Défaillances, liquidations, redressements, sauvegardes, conversions et clôtures d'une commune sur 12 mois, comparés aux 12 mois précédents, et leur valeur pour 10 000 habitants |
| `rediger_mail_prospection` | Mail prêt à envoyer pour un élu, une CCI, une intercommunalité ou une relance, avec les chiffres de la commune déjà insérés (pour une CCI, les deux villes les plus touchées du département sont ajoutées) |
| `classement_villes` | Classement des communes de plusieurs départements par défaillances pour 10 000 habitants, avec la médiane |

Exemple de demande : « Rédige le mail pour l'élu au commerce de Lattes ». Chaque mail comporte une ligne permettant au
destinataire de ne plus être contacté.

## 7. Commandes en ligne

Depuis le dossier de l'application :

| Commande | Usage |
|---|---|
| `python3 -m streamlit run app.py` | Lancer le tableau de bord sur http://localhost:8501 |
| `python3 collecte.py` | Collecte mensuelle (étapes au choix avec `--etapes`) |
| `python3 note.py` | Produire la note de conjoncture PDF |
| `python3 alerte.py --depuis 2026-11-01 --sec` | Alerte des commerces entrés en procédure depuis une date |
| `python3 main.py` | Recherche BODACC en ligne de commande |
| `python3 foncier_donnees.py 34172` | Extraire les données foncières d'une commune (code INSEE) |
| `python3 foncier.py` | Diagnostic du foncier commercial (`--zone`, `--sections`, `--seuil`) |

## 8. Sources de données

Toutes les données sont **publiques et officielles**, issues de data.gouv.fr et des API de l'État.

| Donnée | Source | Utilisée pour |
|---|---|---|
| Procédures collectives, créations, radiations | **BODACC** (DILA), via data.gouv.fr | Défaillances, jugements, fiches d'aide, classements, comparaisons |
| Entreprises et établissements | **Sirene** (INSEE), via l'API Recherche d'entreprises | Activité, ouverture, fermeture, enseigne, adresse |
| Ventes de locaux commerciaux | **DVF** (DGFiP), via data.gouv.fr | Prix au m², ventes, locaux libérés |
| Locaux des personnes morales | **Fichiers des locaux et des parcelles des personnes morales** (DGFiP), via data.gouv.fr | Propriétaires des murs (Foncier commercial) |
| Sections cadastrales | **Cadastre** (Etalab) | Périmètres du foncier commercial |
| Niveau de vie médian par commune | **Filosofi** (INSEE), via l'API Melodi | Pouvoir d'achat local |
| Adresses et coordonnées | **Base Adresse Nationale** (Géoplateforme) | Carte, rattachement à une rue, locaux d'angle |
| Communes, population, centres | **API Découpage administratif** (geo.api.gouv.fr) | Choix de la ville, chiffres pour 10 000 habitants, distances |
| Comptes et dirigeants (facultatif) | **Pappers**, si une clé est configurée | Enrichissement de l'Histoire du Commerce |

## 9. Bien lire les chiffres

- **Indice de vitalité, alertes, carte des commerces** : centre-ville de Montpellier. Pour les autres villes, les
  chiffres BODACC portent sur **toute la commune, toutes activités**.
- **Défaillances** : ouvertures de liquidation, de redressement et de sauvegarde, hors avis de dépôt et extraits de
  jugement (les listes de créances ne sont pas comptées).
- **Délai de publication** : un jugement paraît au BODACC quelques jours à quelques semaines après avoir été rendu.
- **Comparaisons d'une année à l'autre** : toujours sur les mêmes jours ; le mois en cours, incomplet, est exclu.
- **Petits nombres** : passer de 2 à 0 donne −100 % ; les tableaux montrent toujours les chiffres réels.
- **« Commerces »** dans la comparaison entre villes : une estimation par mots-clés de l'activité déclarée.
- **Revenu médian** (Pouvoir d'achat local) : niveau de vie médian de l'INSEE, c'est-à-dire le revenu disponible par
  unité de consommation après impôts et prestations. L'INSEE ne publie pas de revenu fiscal déclaré à la commune.
  Les distances sont à vol d'oiseau entre les centres des communes.
- **Foncier commercial** : les fichiers de la DGFiP ne couvrent que les **personnes morales** ; un local absent de ces
  fichiers est attribué à un particulier.

---

*Observatoire du Commerce · Montpellier. Application développée par
[Akkim Djenadi](https://www.linkedin.com/in/adjenadi/). Données issues de data.gouv.fr et des API publiques de l'État.*
