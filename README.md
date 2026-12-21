# B-Graphic Studio — Gestion d'impression numérique grand format

Logiciel Windows (Python / Tkinter) : facturation automatique, commandes, stock,
niveaux d'accès (Directeur / Secrétariat / Production), WhatsApp, clôture de journée.

## Compiler avec GitHub (automatique)
1. Créez un dépôt GitHub et envoyez-y **tout le contenu de ce dossier** (y compris `.github/`).
2. À chaque `push` sur `main`/`master`, GitHub Actions compile automatiquement.
3. Onglet **Actions** → dernier run → **Artifacts** : `BGraphicStudio_Setup.exe`
   (installateur avec icône Bureau) et `BGraphicStudio_portable.zip`.

## Première utilisation
1. Installez, lancez, onglet **Directeur** : `ekue07@gmail.com`.
   À la 1re connexion le logiciel demande de créer le mot de passe (haché, enregistré
   dans la base sur l'ordinateur). Faites-le dès l'installation.
2. Étape 1 : stock initial + prix par m² / par sheet (un stock vide = 0, support non facturable jusqu'à une entrée en stock).
3. Étape 2 (obligatoire) : génération des codes (S.... secrétariat, P.... production, 3 max chacun).

## Plusieurs ordinateurs (production + secrétariat)
La base est un fichier `bgraphic.db`. Placez-la dans un dossier partagé du réseau local
et, sur CHAQUE PC, utilisez le bouton « Changer le dossier de données » de l'écran de
connexion (raccourci discret Ctrl+Maj+D) ou, pour le directeur, Options avancées → Options. Les notifications arrivent en ~3 secondes.

## WhatsApp (WhatsApp Desktop obligatoire)
« Envoyer au client » : la facture PNG est copiée, **WhatsApp Desktop** s'ouvre sur la
discussion du client, la fenêtre est mise au premier plan et la facture est collée
automatiquement (Ctrl+V). Elle est prête à l'envoi : appuyez sur Entrée.
Installez WhatsApp Desktop (Microsoft Store) et connectez-le au téléphone de l'entreprise.

## Navigation (menu à gauche)
- **Tableau de Bord** (par défaut) : CA et clients servis, aujourd'hui et hier.
- **Factures / Commandes** : liste des commandes ; production et directeur : « Nouvelle commande ».
- **Options avancées** (directeur) : utilisateurs et codes (initialiser / verrouiller / révoquer),
  stock et tarifs (modifier le prix unitaire, entrée en stock), statistiques.
- **Nos Clients** : créés automatiquement à la 1re commande (aucun ajout manuel) ; total des factures
  devant le nom ; clic sur un client → « Nouvelle commande » avec nom et téléphone déjà remplis.
- **Dépenses** (tous) : « Nouvelle dépense » (date, désignation, montant), tracées par nom.
- **Rapports PDF** (tous) : tri par période / statut / employé / client puis export PDF ;
  directeur sans limite, secrétariat et production limités à 7 jours en arrière.
- Un support dont le stock est à 0 (ou sans prix) ne peut pas être facturé.

## Structure
- `main.py` — point d'entrée
- `app/services.py` — règles métier ; `app/db.py` — base SQLite
- `app/invoice.py` — facture PNG (modèle A5) ; `app/whatsapp.py` — envoi
- `app/ui/` — écrans ; `installer/setup.iss` — installateur ; `assets/` — logo et icône

## Synchronisation en ligne (Supabase) — pour l'application Android
- Exécutez `supabase_bgraphic.sql` (fourni à part) dans Supabase > SQL Editor.
- Créez les comptes directeurs dans Authentication > Users avec **le même mot de passe** que dans le logiciel.
- Le logiciel envoie en arrière-plan les 14 derniers jours (commandes, dépenses, clôtures, stock/prix,
  codes d'accès) et reçoit les actions faites sur Android (nouvelles commandes, verrouillage d'un
  utilisateur…). Les données locales restent conservées sans limite.
- URL et clé : `app/config.py` (SUPABASE_URL, SUPABASE_KEY). Indicateur « ☁ » dans le menu.

## Application clients (v1.4)
- **Commandes reçues** : images envoyées par les clients (format d'origine). Production / directeur :
  télécharger, ouvrir, puis saisir les VRAIES dimensions → la facture est créée et devient visible
  dans l'application du client. Le directeur, la secrétaire et la production sont notifiés.
- **Messagerie** (directeur et secrétariat) : discussion type WhatsApp avec les clients.
  Messages, images et commandes clients sont supprimés automatiquement au bout de 15 jours (Supabase).
- Exécutez `supabase_update_clients.sql` dans Supabase avant d'utiliser ces onglets.

## Version 1.5 — base unique en ligne
- Un seul directeur : `ekue07@gmail.com` (mot de passe initial `Jesuistyros007`, modifiable dans
  Options avancées → Options ; il est alors enregistré en ligne et nécessite Internet).
- Supports, prix et stocks : enregistrés en ligne ET sur l'ordinateur ; la base en ligne fait foi.
  Le directeur peut ajouter de nouveaux supports (prix au m² ou à l'unité + quantité initiale).
- Sans Internet : le logiciel fonctionne (commandes, factures numérotées « AAAA-L0001 », stock,
  dépenses) puis tout se synchronise automatiquement au retour de la connexion.
- Production **et** directeur peuvent lancer / terminer une commande.
- Messagerie pour tous les postes ; réponses signées (Production (Prénom), Le Directeur…).
- Zoom sur les factures (boutons 🔍 ou Ctrl + molette). Messages, images et commandes clients : 14 jours.
