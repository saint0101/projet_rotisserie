# Architecture · Application Rôtisserie (lot 1)

## 1. Vue d'ensemble (C4 simplifié)

```mermaid
flowchart LR
    subgraph Utilisateurs
        OP[Opérateur<br/>PC / tablette]
        CU[Cuisine<br/>tablette / TV]
        LI[Livreur<br/>smartphone]
        GE[Gérant<br/>PC / smartphone]
        CL[Client<br/>lien du justificatif]
    end

    CF[Cloudflare<br/>WAF, TLS] --> NG[Nginx<br/>reverse proxy]
    OP & CU & LI & GE & CL --> CF

    subgraph VPS[VPS · Docker compose]
        NG --> WEB[Django ASGI<br/>gunicorn + uvicorn<br/>HTML · API REST · WebSocket]
        WEB --> PG[(PostgreSQL 16)]
        WEB --> RD[(Redis 7<br/>cache, Channels, file Celery)]
        WK[Celery worker<br/>PDF, sauvegardes] --> PG
        WK --> RD
        BT[Celery beat<br/>tâches planifiées] --> RD
    end

    WK -.copie nocturne chiffrée.-> B2[(Backblaze B2)]
    UR[UptimeRobot] -.->|/health/| CF
```

- **Une seule image Docker** pour web, worker et beat (commande différente).
- **Écrans HTML** : vues Django + templates Bootstrap, avec des mises à jour partielles en HTMX.
- **Temps réel** : Django Channels sur WebSocket, groupes par rôle, diffusion après commit.
- **API REST** : DRF sous `/api/v1/<app>/`, réutilisable par l'application mobile et le site du lot 3.

## 2. Organisation du code

Voir le [README](../README.md#architecture-du-code-structure-django-standard). Une app Django par domaine :

| App | Contenu | Tâches |
|---|---|---|
| `core` | TimeStampedModel, MoneyField, utilitaires, /health/, `seed_demo` | T-02, T-03 |
| `accounts` | User (rôle, PIN haché), postes de travail | T-04, T-08 |
| `settings_app` | Canaux, zones, quartiers, motifs, horaires, messages types, paramètres généraux | T-05 |
| `audit` | Journal d'audit immuable | T-06 |
| `catalog` | Catégories, produits, groupes d'options, options, prix par canal | T-09 à T-11 |
| `customers` | Clients, téléphones, adresses avec repère | T-13 à T-15 |
| `orders` | Commandes, lignes, options choisies, historique des statuts, compteur du jour | T-16 à T-24, T-31 |
| `kitchen` | Écran de production et WebSocket (pas de modèle propre) | T-26 à T-30 |
| `delivery` | Livreurs, livraisons, tentatives, caisses et dépôts | T-32 à T-36 |
| `payments` | Encaissements | T-38, T-39 |
| `receipts` | Justificatifs, compteur annuel, RNE/FNE | T-43 à T-45 |
| `dashboard` | Relevés des canaux (KPI-16), KPI | T-48, T-49 |
| `exports` | Exports CSV / Excel (pas de modèle) | T-07 |
| `continuity` | Pannes, ressaisie papier | T-60 |

## 3. Modèle de données

```mermaid
erDiagram
    USER ||--o| COURIER_PROFILE : "livreur"
    USER ||--o{ ORDER : "saisit / valide"
    WORKSTATION ||--o{ ORDER_STATUS_EVENT : "poste"

    CHANNEL ||--o{ ORDER : "canal (RG-01)"
    DELIVERY_ZONE ||--o{ NEIGHBORHOOD : "quartiers (RG-02)"
    DELIVERY_ZONE ||--o{ ORDER : "frais de zone"
    REASON ||--o{ ORDER : "motif remise / annulation"

    CATEGORY ||--o{ PRODUCT : ""
    PRODUCT ||--o{ PRODUCT_PRICE : "prix par grille (EF-15)"
    PRODUCT }o--o{ OPTION_GROUP : "options proposées"
    OPTION_GROUP ||--o{ OPTION : ""

    CUSTOMER ||--o{ CUSTOMER_PHONE : "10 chiffres, unique"
    CUSTOMER ||--o{ ADDRESS : "repère, zone"
    CUSTOMER ||--o{ ORDER : ""

    ORDER ||--o{ ORDER_LINE : "lignes (stock lot 2)"
    ORDER_LINE ||--o{ ORDER_LINE_OPTION : "options choisies"
    PRODUCT ||--o{ ORDER_LINE : ""
    OPTION ||--o{ ORDER_LINE_OPTION : ""
    ORDER ||--o{ ORDER_STATUS_EVENT : "historique (append-only)"
    DAILY_COUNTER ||--o{ ORDER : "numéro du jour"

    ORDER ||--o{ PAYMENT : "encaissements"
    ORDER ||--o| DELIVERY : "mode, livreur"
    DELIVERY ||--o{ DELIVERY_ATTEMPT : "tentatives"
    USER ||--o{ CASH_SESSION : "caisse livreur"
    CASH_SESSION ||--o{ PAYMENT : "espèces collectées"
    CASH_SESSION ||--o{ CASH_DEPOSIT : "dépôts"

    ORDER ||--o| RECEIPT : "justificatif"
    RECEIPT_COUNTER ||--o{ RECEIPT : "numéro annuel"
    OUTAGE ||--o{ ORDER : "ressaisie"
    CHANNEL ||--o{ CHANNEL_STATEMENT : "relevés (KPI-16)"

    ORDER {
        uuid public_id
        uuid client_uuid "idempotence T-24"
        date service_date
        int daily_number "001..999"
        string status "8 statuts"
        string fulfillment "LIVRAISON | RETRAIT"
        int items_total
        int delivery_fee
        int discount_amount
        int total "= articles + frais - remise"
        string payment_method
        string payment_status
        string platform_reference "unique par canal"
        datetime platform_time "t_plateforme"
        datetime opened_at "t_saisie"
        datetime validated_at "t_validation"
        datetime prep_started_at "t_debut"
        datetime ready_at "t_fin"
        datetime departed_at "t_depart"
        datetime delivered_at "t_livraison"
        datetime cancelled_at "t_annulation"
        bool is_reentered
        datetime declared_at
    }
    ORDER_LINE {
        string product_name "snapshot"
        int quantity
        int unit_price "prix du canal"
        int options_unit_total
        int line_total
    }
    PAYMENT {
        string method
        int amount
        string reference "unique"
    }
    RECEIPT {
        int year
        int number "sans trou"
        string token "lien non devinable"
        json content "figé"
        string fiscal_number "RNE/FNE"
    }
    AUDIT_LOG {
        datetime at
        string action
        string target
        json before
        json after
    }
```

## 4. Règles garanties par la base de données

Ces règles tiennent même si l'application est contournée (shell, SQL, admin).

| Règle | Mécanisme |
|---|---|
| Une référence plateforme ne sert qu'une fois par canal (EF-06, RG-15) | `UNIQUE (channel, platform_reference)` partiel (référence non vide) |
| Une référence de transaction ne sert qu'une fois (EF-28, RG-15) | `UNIQUE (reference)` partiel |
| Mobile money et carte exigent une référence (EF-28) | `CHECK` |
| Total = articles + frais − remise ; la remise ne dépasse pas le montant (EF-07) | `CHECK` |
| Total de ligne = quantité × (prix + suppléments), quantité ≥ 1 | `CHECK` |
| Commande ressaisie ⇒ heure déclarée (EF-57) | `CHECK` |
| Numéro du jour unique ; justificatif unique par année | `UNIQUE` |
| Livraison interne ⇒ livreur ; échec ⇒ motif (EF-21, EF-24) | `CHECK` |
| Une seule caisse ouverte par livreur (EF-25) | `UNIQUE` partiel |
| Horodatages écrits une seule fois ; commande jamais supprimée (EF-39) | trigger `orders_order_guard` |
| Historique des statuts append-only | trigger `orders_event_append_only` + ORM |
| Journal d'audit append-only, purge permise après 1 an seulement (EF-55, ENF-15) | trigger `audit_auditlog_append_only` + ORM |
| Justificatif jamais supprimé ; numéro et contenu figés (RG-09) | trigger `receipts_receipt_guard` |

Les montants sont des entiers en F CFA (`MoneyField`, sans décimale). Les numéros sont attribués par des compteurs verrouillés avec `select_for_update` dans la transaction d'écriture (`DailyCounter`, `ReceiptCounter`), ce qui garantit une numérotation sans trou ni doublon (phase 4 et phase 5).

## 5. Préparation du lot 2 (stock)

- Chaque ligne garde son produit, sa quantité et ses options choisies (`OrderLineOption`), avec des identifiants stables : les fiches recettes (RG-10) s'y rattacheront pour recalculer la consommation sur tout l'historique.
- L'heure de début de préparation (`prep_started_at`) est celle où la consommation est comptée (RG-10).
- Les annulations après préparation sont identifiables (statut, `cancelled_at` postérieur à `prep_started_at`) et pourront être comptées en perte.
