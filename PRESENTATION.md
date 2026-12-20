# Observatoire du Commerce : l'application

> **En une phrase** : un tableau de bord en ligne qui suit, à partir des données publiques officielles, la santé du
> commerce d'une ville (défaillances, créations, vitalité des rues) et la traduit en repères concrets pour
> décider, accompagner et s'installer.

Application : <https://observatoire-du-commerce.streamlit.app> · Développée par Akkim Djenadi pour l'Observatoire du
Commerce. Le détail de toutes les fonctionnalités : [FONCTIONNALITES.md](FONCTIONNALITES.md).

---

## 1. Pourquoi cet outil

Le commerce de centre-ville évolue vite, mais les signaux sont éparpillés : une procédure collective publiée au
Bulletin officiel, une boutique qui ferme dans le registre des entreprises, un local vendu dans les fichiers fonciers.
Pris un par un, ils passent inaperçus. Rassemblés, ils racontent l'état d'une rue.

L'Observatoire du Commerce réunit ces signaux, les met à jour automatiquement et les rend **lisibles en quelques
secondes**, sans tableur ni compétence technique.

## 2. Ce que fait l'application

| Page | Ce qu'on y trouve |
|---|---|
| **Accueil** | Le tableau de bord de **n'importe quelle commune de France** : défaillances d'entreprises, créations, radiations sur 12 mois, évolution sur un an, chiffres pour 10 000 habitants, courbes année par année. Pour Montpellier, le centre-ville en détail (indice de vitalité, quartiers). **Rapport PDF de la ville** en un clic. |
| **Commerces en difficulté** | Les commerces du centre-ville en redressement, sauvegarde ou liquidation : carte, liste, historique de chaque commerce, **fiche d'aide** (mandataire, administrateur, date limite de déclaration des créances, interlocuteurs utiles), évolution par type de procédure d'une année à l'autre, export Excel et **rapport PDF**. |
| **Vitalité des rues** | Un **indice de 0 à 100** pour chaque rue et chaque quartier, mois par mois, construit sur six repères : solde d'ouvertures et de fermetures, défaillances, diversité de l'offre, part d'indépendants, locaux libérés, prix des locaux. |
| **Chiffres clés** | Les grands chiffres du mois et des graphiques **intégrables dans un article ou un site** (presse, collectivités), mis à jour automatiquement. |
| **S'installer** | Pour les porteurs de projet : locaux disponibles ou probablement libérés, et des repères rue par rue (vitalité, offre existante, ce qui manque, prix des locaux). |
| **Comparer les villes** | Montpellier face à d'autres villes : défaillances, créations, radiations ramenées à la population, dynamisme (créations pour une défaillance), évolution d'une année sur l'autre. |

**Ce qui tourne tout seul**
- **Chaque mois** : collecte des données, calcul de l'indice, **note de conjoncture PDF** prête à diffuser.
- **Chaque lundi** : une **alerte** liste les commerces du centre-ville entrés en redressement ou en sauvegarde dans la
  semaine, avec leur fiche d'aide, pour pouvoir les contacter pendant qu'il est encore temps.

## 3. Les bénéfices pour les acteurs publics

*Mairie, métropole, élus au commerce, manager de centre-ville, CCI, chambre des métiers.*

- **Repérer tôt.** Un commerce placé en redressement ou en sauvegarde peut encore être sauvé. L'alerte hebdomadaire et
  la fiche d'aide permettent de l'orienter dans les jours qui suivent (CCI, centre d'information sur la prévention des
  difficultés des entreprises, médiateur des entreprises, service prévention du tribunal de commerce).
- **Objectiver les décisions.** L'indice de vitalité rue par rue montre où concentrer l'effort (animation, aide au
  loyer, préemption, travaux), et permet d'en **mesurer l'effet** dans le temps.
- **Suivre les tendances sans biais de calendrier.** Les comparaisons d'une année sur l'autre portent toujours sur les
  mêmes jours : une année en cours n'est jamais comparée à une année entière.
- **Se situer.** La comparaison entre villes, ramenée à la population, place Montpellier face à des villes de taille
  différente.
- **Communiquer.** Note de conjoncture mensuelle, graphiques intégrables, rapports PDF à joindre à un dossier, une
  délibération ou une demande de subvention.
- **Sans coût de licence ni de saisie.** Les données sont publiques et la mise à jour est automatique : pas d'enquête
  terrain à refaire chaque mois, pas d'abonnement à une base privée.

## 4. Les bénéfices pour les porteurs de projet

*Créateurs, repreneurs, franchisés, investisseurs, agents immobiliers.*

- **Choisir son emplacement sur des faits.** Chaque rue a son indice, son évolution, ses ouvertures et ses fermetures.
- **Trouver un local.** Les locaux confirmés et ceux **probablement libérés** (commerce fermé ou en liquidation) sont
  sur une carte.
- **Repérer ce qui manque.** L'offre existante de chaque rue est comparée à celle de son quartier : une activité rare
  est une opportunité.
- **Connaître le marché.** Prix médian au m² des locaux commerciaux vendus, et son évolution sur un an.
- **Évaluer une ville avant de s'y lancer.** Défaillances, créations et dynamisme de n'importe quelle commune, avec un
  rapport PDF à présenter à sa banque ou à ses associés.

## 5. Des données publiques, officielles et ouvertes

Toutes les données de l'application viennent de **data.gouv.fr** et des **API publiques de l'État**. Elles sont
officielles, gratuites, mises à jour en continu et **traçables** : chaque chiffre renvoie à une source que chacun peut
consulter.

| Donnée | Source | Ce qu'elle apporte |
|---|---|---|
| Procédures collectives, créations, radiations | **BODACC** (Bulletin officiel des annonces civiles et commerciales, DILA), via data.gouv.fr | Défaillances, jugements et leur suite, mandataires, dates clés |
| Entreprises et établissements | **Sirene** (INSEE), via l'API Recherche d'entreprises | Activité, date d'ouverture, état (active ou fermée), enseigne, adresse |
| Ventes de locaux commerciaux | **DVF** (Demandes de valeurs foncières, DGFiP), via data.gouv.fr | Prix au m², nombre de ventes, évolution (affichés en médianes) |
| Adresses et coordonnées | **Base Adresse Nationale**, via la Géoplateforme | Placement des commerces sur la carte, rattachement à une rue |
| Communes et population | **API Découpage administratif** (geo.api.gouv.fr) | Recherche de la ville par ses premières lettres, chiffres pour 10 000 habitants |

**Pourquoi c'est un atout**
- **Crédibilité** : des chiffres issus de publications légales et de registres officiels, pas d'estimations
  commerciales.
- **Transparence** : la méthode est expliquée dans l'application (page « Vitalité des rues », vue « Comprendre les
  chiffres »), et les annonces BODACC sont accessibles en un clic.
- **Pérennité** : pas de dépendance à un fournisseur privé ; les sources sont publiques et documentées.
- **Réutilisation** : ces données ouvertes peuvent être croisées avec d'autres jeux de données publics.

**Et Pappers ?** Pappers est cité dans les crédits de l'application comme partenaire. À ce jour, l'application ne
puise pas de données chez Pappers : l'enrichissement des entreprises passe par l'API publique Recherche d'entreprises.
Pappers pourra compléter le dispositif (dirigeants, comptes annuels, actes) dès qu'un accès sera réactivé ; tout est
prévu pour s'y brancher.

## 6. Ce qu'il faut savoir pour bien lire les chiffres

- **Indice de vitalité** : calculé pour le **centre-ville de Montpellier** (collecte mensuelle). Pour les autres
  villes, l'application affiche les chiffres BODACC de **toute la commune**, toutes activités confondues.
- **Délai de publication** : un jugement paraît au BODACC quelques jours à quelques semaines après avoir été rendu.
- **Statut d'un commerce** : c'est celui du dernier jugement publié.
- **« Commerces »** dans la comparaison entre villes : une estimation par mots-clés de l'activité déclarée.
- **Petits nombres** : passer de 2 à 0 sauvegardes donne −100 % ; les tableaux montrent toujours les chiffres réels à
  côté des pourcentages.

## 7. En pratique

- **Accès** : un simple navigateur, sur ordinateur, tablette ou téléphone. Aucune installation.
- **Mise à jour** : automatique (chaque mois pour l'indice et la note, en continu pour le BODACC).
- **Partage** : rapports PDF, export Excel, graphiques intégrables.
- **Évolutions possibles** : indice de vitalité étendu à d'autres villes, enrichissement Pappers, alertes par e-mail
  pour les partenaires.

---

*Observatoire du Commerce · Montpellier. Application développée par
[Akkim Djenadi](https://www.linkedin.com/in/adjenadi/). Données issues de data.gouv.fr et des API publiques de l'État.*
