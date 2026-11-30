# Prompt Claude Code – Maquette interactive · Application Rôtisserie (Lot 1, tâche T-01)

> **Mode d'emploi**
> 1. Dans ton dossier projet `rotisserie/`, vérifie la présence de :
>    - `imgs/` → les logos (PNG, SVG ou JPG) et éventuellement des photos de produits ;
>    - `docs/cdc_v0.1.pdf` et `docs/offre_lot1.pdf`.
> 2. Lance `claude` à la racine du projet et colle le bloc entre les deux lignes `====`.
> 3. Claude Code s'arrête après chaque étape (charte, puis écrans par rôle) pour que tu valides.
> 4. À la fin, tu ouvres `maquette/index.html` dans un navigateur (ou `make maquette`) pour la présenter au gérant.

====

Tu es designer UI/UX senior et intégrateur front. Nous réalisons la **maquette interactive (prototype cliquable, sans backend)** de l'application de gestion de **La Rôtisserie (Abidjan)**, lot 1. Elle sert à valider l'ergonomie avec le gérant **avant** le développement Django (tâche T-01, exigences ENF-01, ENF-02, ENF-19). Le code de la maquette doit être réutilisable : il deviendra ensuite les templates Django + HTMX + Alpine.js + Tailwind.

## 1. Lis d'abord

1. Tous les fichiers de `imgs/` (ouvre-les et regarde-les vraiment).
2. `docs/cdc_v0.1.pdf` et `docs/offre_lot1.pdf` : écrans, champs, règles et parcours du lot 1. Si `CLAUDE.md` existe, lis-le aussi.

## 2. Étape A · Charte graphique tirée des logos (arrête-toi après)

À partir des logos de `imgs/` :
- Extrais les couleurs dominantes (script Python avec Pillow ou `colorthief`, plus ton analyse visuelle) et construis une palette : `primary`, `secondary`, `accent`, avec des nuances de 50 à 900. Ajoute les couleurs neutres et les couleurs sémantiques : `success`, `warning`, `danger`, `info`. Le cahier des charges impose une **palette chaude** : si les logos sont froids, garde leurs couleurs comme couleurs de marque et ajoute une base chaude (ambre, orange, rouge brique, crème), puis explique ton choix.
- Vérifie le **contraste WCAG AA** de chaque couple texte/fond (script de vérification) et corrige ce qui échoue.
- Propose la typographie : une police d'affichage cohérente avec le style du logo et une police de texte très lisible (Google Fonts, auto-hébergée dans `maquette/assets/fonts/`). Définis les tailles : la base est plus grande que d'habitude (tactile).
- Définis les tokens : rayons, ombres, espacements, taille minimale des cibles tactiles (**56 px pour les boutons principaux, 48 px minimum partout**).
- Définis une **couleur par canal** (Téléphone, WhatsApp, Yango Food, Glovo, Comptoir) et **par statut** de commande, toujours accompagnée d'une icône et d'un libellé (jamais la couleur seule).
- Prévois un **thème sombre** pour l'écran cuisine (TV ou tablette, lisible à 2 m).
- Livrables : `maquette/assets/css/tokens.css` (variables CSS), `maquette/tailwind.config.js` branché sur ces variables, et `maquette/styleguide.html`, une page qui montre le logo, la palette avec les ratios de contraste, la typographie, les boutons, les badges canal et statut, les champs, les cartes, le pavé PIN, les toasts et les modales.
- Copie et optimise les logos dans `maquette/assets/img/` (SVG si possible, sinon PNG compressé, version claire et version sombre si nécessaire, plus un favicon et des icônes PWA 192/512).

**Montre-moi la palette retenue et le styleguide, puis attends ma validation avant l'étape B.**

## 3. Contraintes techniques de la maquette

- HTML statique + **Tailwind** (CLI standalone ou npm, CSS compilé dans `maquette/dist/`, pas de CDN en production de la maquette) + **Alpine.js** pour l'interactivité (modales, onglets, panier, pavé PIN, changement de statut) + icônes **Lucide** (SVG inline ou sprite).
- Données fictives réalistes et ivoiriennes dans `maquette/data/*.json` (produits : poulet entier, demi-poulet, quart, attiéké, alloco, frites, sauces, boissons ; quartiers d'Abidjan : Cocody, Riviera, Angré, Marcory, Yopougon, Plateau… ; numéros au format 07/05/01 sur 10 chiffres ; prix en FCFA avec séparateur de milliers, par exemple « 6 500 FCFA »). Chargement via `fetch` + Alpine ; prévois aussi un petit serveur local (`make maquette` → `python -m http.server`).
- Photos produits : utilise celles de `imgs/` si elles existent, sinon des **illustrations neutres** (SVG simples ou formes colorées avec l'initiale du produit). Pas d'images récupérées sur Internet.
- **Composants partagés** : écris-les une seule fois (`maquette/partials/` ou un petit système d'include JS ou build) pour qu'ils se transposent facilement en `{% include %}` Django : en-tête de rôle, bouton, badge canal, badge statut, carte commande, ligne panier, pavé PIN, modale, toast, bannière hors ligne, état vide.
- Arborescence :
```
maquette/
├── index.html              # sommaire : liste des écrans par rôle + liens + appareil cible
├── styleguide.html
├── assets/{css,img,fonts,icons,sounds}/
├── data/*.json
├── partials/
├── auth/                   # connexion
├── operateur/
├── cuisine/
├── livreur/
├── gerant/
├── public/                 # justificatif client
├── screenshots/            # captures PNG générées automatiquement
└── README.md               # comment lancer, parcours de démo, choix de design
```
- Chaque écran est accessible par une URL directe et relié aux autres par de vrais liens : le prototype doit pouvoir être **parcouru de bout en bout** pendant la démo.
- Bannière « MAQUETTE · données fictives » discrète sur toutes les pages.

## 4. Étape B · Écrans à produire (par rôle, avec appareil cible)

Pour chaque écran : états normal, vide, chargement, erreur et hors ligne quand c'est pertinent.

**Commun / authentification** (tablette et mobile)
1. Choix de l'utilisateur (avatars et noms) puis **pavé PIN** à gros chiffres ; message après 5 échecs (« compte verrouillé ») (T-04, T-08).
2. Connexion du gérant : identifiant, mot de passe, puis code **2FA** à 6 chiffres.

**Opérateur** (tablette paysage 1280×800 et PC ; objectif : une commande saisie en 35 s ou moins)
3. **Écran de saisie multicanal**, l'écran clé, sur une seule page : choix du canal obligatoire en tête (5 gros boutons) ; recherche client par téléphone sur 10 chiffres avec résultat instantané ou création rapide (nom, quartier) ; fiche client résumée (adresse, point de repère, zone, dernière commande, bouton « Même commande ») ; **grille d'articles** à gros boutons illustrés par catégories ; modale d'options (taille, accompagnement, sauce, quantité, note) ; panier latéral avec le calcul du total (articles + frais de zone − remise ; « Livraison offerte » au-delà du seuil) ; champs spécifiques aux plateformes (référence et heure Yango/Glovo, avec un message d'erreur de doublon) ; mode Comptoir/retrait sans adresse ; chronomètre de saisie visible (T-13 à T-20).
4. Modale de remise : montant, motif obligatoire, **validation gérant par PIN** (T-18).
5. Récapitulatif et validation, puis toast « Envoyée en cuisine » (T-22).
6. **Suivi des commandes du jour** : colonnes ou filtres par statut, badge canal, délai écoulé, recherche ; notification « Prête » avec signal sonore simulé (T-27, T-31).
7. Détail d'une commande : historique horodaté des statuts, modification, **annulation avec motif** (bloquée après « En préparation » sauf pour le gérant) (T-23).
8. Paiement et encaissement : choix du moyen (Wave, Orange Money, MTN MoMo, Moov, carte, espèces, plateforme), référence de transaction obligatoire, statut à payer / payé (T-38, T-39).
9. Justificatif : aperçu, bouton « Envoyer par WhatsApp », saisie du numéro RNE/FNE, liste « reçus à émettre » (T-43 à T-45).
10. Mode dégradé : ressaisie d'un bon papier avec l'heure réelle et le badge « Ressaisie » (T-60).
11. Bannière réseau faible : « Hors ligne · brouillon conservé » avec reprise (T-24).

**Cuisine** (TV 1920×1080 et tablette, **thème sombre**, lisible à 2 m)
12. **File de production** : cartes par ordre d'arrivée (grand numéro, badge canal, articles, options et note très visibles), boutons **Commencer** / **Terminer** énormes, couleur d'alerte au-delà de 10 min, bandeau « Totaux à produire » (« 12 demi-poulets ») (T-26 à T-29).
13. Gestion des produits **épuisés** en 1 clic (T-10).

**Livreur** (mobile 390×844, une main)
14. Mes courses : liste avec quartier, repère, montant à encaisser et mode de paiement.
15. Détail d'une course : adresse et repère, bouton **Appeler** en 1 clic, ouverture de l'itinéraire, boutons **Partie** / **Livrée** (T-34).
16. Échec de livraison : motifs (injoignable, adresse introuvable, refus, autre) (T-35).
17. Ma caisse : espèces attendues et espèces remises, plafond en poche, écart affiché (T-36).

**Gérant** (PC 1440 et **smartphone** pour le tableau de bord)
18. **Tableau de bord live** : opérations en cours, commandes par statut et par canal, retards, CA du jour (T-48).
19. Tableau « Journée » : KPI-01 à KPI-15 comparés à la veille (flèches, écarts), en version mobile et desktop. Graphiques simples (barres, lignes) en SVG ou Chart.js avec les couleurs de la charte. Reprends les définitions des KPI du CDC §6.
20. Rapprochement plateformes : saisie des totaux Yango / Glovo / caisse, couverture de saisie KPI-16 (T-49).
21. Catalogue : liste, formulaire produit (photo, catégorie, options, **prix direct / Yango / Glovo**), bascule épuisé (T-09 à T-11).
22. Clients : liste, recherche, fiche détaillée (téléphones, adresses, historique, **consentement daté**) (T-14).
23. Paramètres métier : zones et frais de livraison, seuil de livraison offerte, horaires, seuil d'alerte cuisine, plafonds d'espèces, messages types (T-05).
24. Utilisateurs et rôles : liste, création, réinitialisation du PIN, matrice de droits en lecture (T-04).
25. Journal d'audit : tableau filtrable (auteur, date, action, valeur avant/après) (T-06).
26. Clôture des caisses livreurs (validation des écarts) (T-36).
27. Exports CSV / Excel en 1 clic (T-07).

**Public**
28. Justificatif électronique client (page web et rendu imprimable A5 ou ticket) : numéro, date, articles, total, paiement, mentions légales, logo (T-43).

## 5. Principes UX à respecter

- **Gros boutons**, peu de texte, une action principale par écran, retours visuels immédiats.
- Saisie au doigt d'abord : pavés numériques natifs (`inputmode="numeric"`), pas de petites listes déroulantes pour les choix fréquents.
- Navigation propre à chaque rôle : un rôle ne voit que ses écrans.
- Accessibilité : contraste AA, `focus-visible`, libellés ARIA sur les boutons-icônes, pas d'information portée uniquement par la couleur.
- Interface en français ; montants au format `6 500 FCFA` ; heures au format 24 h.

## 6. Étape C · Contrôle et livraison

1. Script **Playwright** (`maquette/tools/screenshots.py`) qui capture chaque écran à sa résolution cible dans `maquette/screenshots/`. **Regarde toi-même les captures** et corrige les débordements, les textes coupés et les problèmes de contraste.
2. Génère `maquette/maquette_rotisserie.pdf` : une page par écran (capture, titre, rôle, tâches T-xx couvertes) pour l'envoyer au gérant.
3. `maquette/README.md` : lancement, **parcours de démo** pas à pas (appel client → saisie → cuisine → livraison → paiement → reçu → tableau de bord), liste des choix de design, et questions ouvertes à poser au gérant (à ajouter aussi dans `docs/QUESTIONS.md`).
4. Commit : `feat(maquette): prototype interactif lot 1 (T-01)`.

## 7. Démarrage

Commence par l'**étape A uniquement** : analyse les logos de `imgs/`, montre-moi en moins de 15 lignes la palette extraite, ta proposition de charte et la liste des 28 écrans regroupés par lot de livraison (je validerai rôle par rôle : opérateur → cuisine → livreur → gérant → public). Puis produis `tokens.css`, la configuration Tailwind et `styleguide.html`, et attends ma validation.

====

## Prompts de suivi utiles

- `Charte validée. Fais les écrans de l'opérateur (3 à 11), puis génère leurs captures et montre-les-moi.`
- `Passe aux écrans cuisine (12-13) en thème sombre.`
- `Revois l'écran de saisie : je veux pouvoir saisir une commande type en moins de 35 s. Compte les clics et réduis-les.`
- `Génère le PDF de la maquette pour l'envoyer au gérant.`
- `Maquette validée : transforme les partials en templates Django (templates/components/) en respectant l'arborescence du CLAUDE.md.`
