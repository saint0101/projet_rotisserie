# Questions ouvertes · à valider avec le gérant

Format : Q-xx · question · hypothèse prise dans la maquette.

## Maquette · lot opérateur (écrans 1 à 11)

- **Q-01 · Nom affiché** : l'application s'appelle-t-elle « Tasty Roasty » (le logo) ou « La Rôtisserie » ? *Hypothèse : Tasty Roasty à l'écran, LA RÔTISSERIE SARL comme raison sociale sur les reçus.*
- **Q-02 · Accompagnement du poulet** : le poulet est-il vendu seul (accompagnement en supplément) ou avec un accompagnement inclus ? *Hypothèse : vendu seul, attiéké +500, alloco/frites +1 000 FCFA.*
- **Q-03 · Prix Yango / Glovo** : quels sont les prix exacts par plateforme ? *Hypothèse : prix direct +15 % environ, arrondis à la centaine.*
- **Q-04 · Zones et frais de livraison** : quelle liste de zones et quels frais ? *Hypothèse : 9 zones de 1 000 à 2 500 FCFA, livraison offerte dès 15 000 FCFA d'articles.*
- **Q-05 · Remise** : faut-il un plafond de remise sans validation, ou chaque remise passe-t-elle par le PIN du gérant ? *Hypothèse : toutes les remises passent par le PIN du gérant (CDC).*
- **Q-06 · Motifs** : les motifs de remise et d'annulation proposés conviennent-ils ? *Hypothèse : Client fidèle, Retard, Erreur, Geste commercial, Autre / Client a annulé, Doublon, Produit épuisé, Hors zone, Autre.*
- **Q-07 · Délai annoncé** : comment l'opérateur calcule-t-il aujourd'hui le délai donné au client ? *Hypothèse : 2 min par commande en file + 15 min de préparation + trajet de la zone.*
- **Q-08 · Paiement à la livraison** : le livreur encaisse-t-il seulement les espèces, ou aussi le mobile money ? *Hypothèse : espèces uniquement, le mobile money est encaissé avant le départ.*
- **Q-09 · Mentions du reçu** : mentions légales et fiscales exactes du justificatif (RCCM, NCC, régime fiscal) ? *À confirmer avec l'expert-comptable.*
- **Q-10 · Code PIN** : 4 chiffres suffisent-ils, ou faut-il 6 ? *Hypothèse : 4 chiffres, verrouillage après 5 échecs.*
- **Q-11 · Mode retrait pour téléphone / WhatsApp** : un client qui appelle peut-il venir chercher sa commande ? *Hypothèse : oui, bouton « À emporter ».*

## Maquette · public (écran 28)

- **Q-12 · Lien du justificatif** : combien de temps le lien envoyé par WhatsApp reste-t-il valable ? *Hypothèse : lien signé non devinable, valable 90 jours ; au-delà, le client appelle et l'opérateur renvoie le lien.*
- **Q-13 · Format imprimé** : le restaurant a-t-il une imprimante ticket 80 mm, et faut-il aussi un format A5 pour les clients entreprises ? *Hypothèse : les deux formats sont proposés, ticket par défaut.*

## Développement · lot 1

> Les numéros Q-01 à Q-13 ci-dessus sont ceux de la maquette. Ils ne correspondent pas aux Q-01 à Q-19 du CDC (§10), qu'on cite sous la forme « CDC Q-xx ». Les questions de développement commencent à Q-20 pour éviter toute confusion.

- **Q-20 · Délai estimé (EF-08)** : le CDC le classe en MVP Should, mais l'offre le place en lot 2 (T-21), alors que la maquette validée l'affiche. *Hypothèse : calcul simple selon RG-05 à partir de paramètres (file × temps par commande + préparation + trajet de la zone). Le délai annoncé est enregistré sur la commande, car KPI-11 (MVP) en a besoin.*
- **Q-21 · Suggestion de livreur (EF-22)** : elle est en lot 2 (T-33). *Hypothèse : choix manuel uniquement au lot 1.*
- **Q-22 · Nom du statut de départ** : le prompt parle de `PARTIE`, le CDC §5.1 d'« En livraison ». *Hypothèse : on suit le CDC, avec le statut interne `EN_LIVRAISON` affiché « Prête · partie ».*
- **Q-23 · Retour en arrière** : la seule transition arrière admise est ÉCHEC → EN_LIVRAISON (nouvelle tentative, CDC §5.2). *Hypothèse (révisée en phase 1) : `t_depart` de la commande garde le **1er** départ et n'est jamais modifié (EF-39). Chaque tentative a ses propres heures de départ et de fin (`DeliveryAttempt`), qui servent à KPI-14 et KPI-15.*
- **Q-24 · Validation des remises** : le prompt demande une validation du gérant pour toute remise, alors que RG-14 la limite aux remises au-delà d'un seuil. *Hypothèse : seuil paramétrable, 0 par défaut (le PIN du gérant est donc demandé pour toute remise, comme la Q-05 de la maquette).*
- **Q-25 · Version de Django** : le prompt impose Django 5.x, alors que la version 6.1 est sortie. *Hypothèse : Django 5.2 LTS (dernier correctif), maintenu jusqu'en avril 2028.*
- **Q-26 · Hébergement et ARTCI** : sur un VPS Hostinger, les données sont hébergées hors de Côte d'Ivoire, ce qui impose une autorisation de transfert (CDC ENF-11, Q-15). *À confirmer : région du VPS et démarche ARTCI (T-72).*
- **Q-27 · Remise à zéro du numéro court cuisine** : *Hypothèse : chaque jour à minuit, heure d'Abidjan, sur 3 chiffres (001…999).*
- **Q-28 · Supplément des options selon le canal** : le supplément d'une option (ex. Attiéké +500) est-il le même sur Yango Food et Glovo ? *Hypothèse : oui, seul le prix du produit change selon le canal.*
- **Q-29 · Commandes de démo de la maquette** : certaines ne suivent pas le cycle du CDC §5.2 (#036 passe de « Validée » à « Échec » sans être partie ; des retraits et des commandes plateforme passent par « Partie »). *Hypothèse : `seed_demo` les recalcule. Un échec suit toujours un départ ; un retrait ou une commande remise au coursier d'une plateforme passe de « Prête » à « Livrée » (CDC §5.2).*
- **Q-30 · Numérotation des justificatifs** : *Hypothèse : elle repart à 1 chaque 1er janvier (« par année », RG-09) et s'affiche sous la forme 2026-000123.*
- **Q-31 · Statut de paiement « en attente »** : le CDC §5.3 le cite pour les liens de paiement, qui relèvent du lot 2. *Hypothèse : au lot 1, seuls « à payer », « payé » et « remboursé » (réservé au lot 2) existent.*
- **Q-32 · Verrouillage par compte** : après 5 échecs (PIN ou mot de passe), c'est le **compte** qui est verrouillé, pas l'adresse IP, puisque tous les postes partagent la connexion du restaurant. *Hypothèse : le déverrouillage se fait par le gérant (écran Utilisateurs), sans déblocage automatique.*
- **Q-33 · PIN du gérant** : le gérant se connecte avec son mot de passe et la 2FA, jamais par PIN. *Hypothèse : son PIN sert uniquement à valider sur un poste les actions « code » (remise, annulation après préparation), à partir de la phase 4.*
- **Q-34 · Déconnexion après inactivité** : *Hypothèse : 12 h pour l'équipe (une journée de service) et 30 min pour le gérant, réglables dans Paramètres.*
- **Q-35 · Erreurs de code 2FA** : *Hypothèse : après 5 codes 2FA faux, le gérant est déconnecté et l'événement est journalisé ; le mot de passe reste soumis au verrouillage du compte.*
- **Q-36 · Code provisoire** : *Hypothèse : le code donné par le gérant est valable 24 h et doit être changé à la 1re connexion ; les codes trop évidents (1234, 0000, 1111…) sont refusés lorsqu'une personne choisit le sien.*
- **Q-37 · Prix plateforme** : *Hypothèse : le prix Yango Food ou Glovo d'un produit ne peut pas être inférieur au prix direct ; s'il n'est pas renseigné, le prix direct s'applique (la maquette propose « direct + 15 % », Q-03).*
- **Q-38 · Option ou produit déjà vendu** : *Hypothèse : il n'est jamais supprimé (historique des commandes, stock du lot 2) ; une option est retirée de la vente, un produit est masqué (« Visible à la vente »).*
- **Q-39 · Quartier inconnu à la création d'un client** : *Hypothèse : l'opérateur garde le nom saisi et choisit la zone de livraison ; le gérant peut ensuite ajouter le quartier à une zone dans Paramètres.*
- **Q-40 · Anonymisation d'un client** : *Hypothèse : réservée au gérant, définitive ; les commandes restent dans les statistiques et la comptabilité, sans nom, téléphone, repère ni note.*
- **Q-41 · Brouillon de commande** : *Hypothèse : le brouillon vit dans le navigateur du poste (T-24) ; le serveur ne crée la commande qu'à la validation, avec ses heures de saisie et de validation. Un brouillon abandonné n'est donc pas compté (KPI-13 compte les annulations après validation).*
- **Q-42 · Ticket de production (EF-37, Could)** : *Hypothèse : ticket HTML 80 mm imprimé par le navigateur (imprimante thermique installée sur le poste), activable dans Paramètres ; pas de pilotage ESC/POS direct au lot 1.*
- **Q-43 · « Annuler Terminer » (maquette, 5 s)** : retour de « Prête » à « En préparation », absent du CDC §5.2. *Hypothèse : non retenu ; une erreur se corrige par le gérant (annulation tardive avec motif).*
- **Q-44 · Totaux à produire** : *Hypothèse : par produit, plus les suppléments payants (attiéké, alloco…) ; les choix gratuits (sans accompagnement, cuisson normale) ne sont pas comptés.*
- **Q-45 · Moment d'émission du justificatif (EF-32)** : *Hypothèse : à l'encaissement confirmé (statut « payé »), pas avant ; pour une plateforme (payée dès la saisie), à la remise au coursier. Une commande livrée sans encaissement (exception avec motif) n'a pas de justificatif. Le bouton « Émettre » reste disponible pour une commande payée.*
- **Q-46 · Commandes plateformes et RNE/FNE (EF-33)** : *Hypothèse : elles figurent dans « Reçus à émettre » comme les autres ventes ; à confirmer avec l'expert-comptable (la plateforme peut être le client facturé).*
- **Q-47 · Éligibilité aux espèces au départ (RG-07)** : *Hypothèse : on contrôle le montant (plafond par commande), le canal et la règle « nouveau client », pas le moyen annoncé à la saisie : un client qui avait prévu Wave peut payer en espèces à la porte s'il est sous le plafond.*
- **Q-48 · Plafond d'espèces en poche (RG-07)** : *Hypothèse : au-delà du plafond, le livreur ne peut plus partir (y compris une nouvelle tentative) tant qu'un dépôt n'a pas ramené ses espèces sous le plafond. Le dépôt est enregistré par l'opérateur ou le gérant qui reçoit l'argent (droit `cash.deposit`), pas déclaré par le livreur.*
- **Q-49 · Clôture de caisse (EF-25)** : *Hypothèse : le livreur clôture depuis son téléphone (aucune course « en livraison ») en indiquant les espèces remises ; la caisse passe « à valider » et une nouvelle caisse s'ouvre au prochain encaissement. Le gérant valide ; un écart exige une décision (erreur de monnaie acceptée, à rembourser, erreur de saisie). Montant remis total = dépôts + remise finale.*
- **Q-50 · Correction d'un numéro RNE/FNE** : *Hypothèse : l'opérateur le saisit une fois ; seul le gérant peut le corriger, avec trace dans l'audit (action « Justificatif / RNE-FNE »).*
- **Q-51 · Règles de calcul des KPI (EF-38)** : *Hypothèse : période = heure de validation à Abidjan (heure déclarée pour une ressaisie) ; « livrées » = statut « Livrée » (remise comprise) ; les durées KPI-06 à KPI-11 excluent les bons ressaisis ; médiane statistique, 9e décile au rang le plus proche. KPI-04 porte sur les commandes livrées ; le flop 5 inclut les produits actifs non vendus (0). « Hier à la même heure » : la veille jusqu'à la même heure.*
- **Q-52 · Bon papier déjà servi (EF-57)** : *Hypothèse : à la ressaisie, l'opérateur indique s'il a déjà été servi ; si oui, il est encaissé (le plafond d'espèces ne s'applique pas, l'argent est en caisse) et passe directement à « Livrée » sans heures d'étape ; sinon il suit le circuit normal (cuisine, livraison).*
- **Q-53 · Rapprochement (T-49, KPI-16)** : *Hypothèse : par semaine du lundi au dimanche, sur les canaux plateformes et le comptoir ; outil = commandes validées non annulées ; le gérant recopie nombre et montant de chaque relevé. Le rapprochement des encaissements par moyen de paiement relève du lot 2 (EF-31).*
- **Q-54 · Sauvegardes (ENF-14)** : *Hypothèse : dump horaire (RPO 1 h) plutôt que l'archivage continu des WAL, suffisant pour le volume du lot 1 ; copie hors région par une commande configurable (rclone vers un stockage objet d'une autre région, à choisir avec le client, Q-15).*
