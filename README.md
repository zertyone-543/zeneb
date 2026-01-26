Discord Trader Bot
Bot Discord pour automatiser la gestion des cohortes de traders.

🚀 Fonctionnalités principales
Gestion automatique des inscriptions via Google Sheets

Système d'évaluation en 4 étapes (Assessment 1 → LC Trader)

Envoi automatique des identifiants MT5/LCP par email

Réponses intelligentes aux questions fréquentes

Notifications internes pour l'équipe

🛠️ Installation rapide
Installer les dépendances :

bash
pip install discord.py google-auth
Configurer le fichier .env :

text
DISCORD_TOKEN=votre_token_discord
Configurer Discord :

Créer les rôles : "Trader assessment 1", "Trader assessment 2", "Trader assessment 3", "LC trader"

Créer les salons : assessment-1, assessment-2, assessment-3, lc-traders, notifications

S'assurer que le rôle du bot est au-dessus des autres rôles

Configurer Google Sheets :

Partager votre feuille avec le service account

Format attendu : email, cohort_id, status, discord_id

Lancer le bot :

bash
python main.py
📋 Commandes principales
/help - Afficher toutes les commandes

/faq - Lien vers le FAQ

/add_to_assessment1 - Ajouter un membre manuellement

/check_permissions - Vérifier les droits du bot

⚡ Fonctions pour l'équipe
python
traiter_reussite_mt5("pseudo")    # MT5 réussi → Assessment 2
traiter_echec_mt5("pseudo")       # Échec Assessment 1
traiter_reussite_lcp("pseudo")    # LCP réussi → Assessment 3
traiter_echec_lcp("pseudo")       # Échec Assessment 2
📁 Structure
text
bot_discord/
├── main.py
├── emailer/
│   ├── email_sheet.py
│   ├── mailer.py
│   └── MT5_creds.py
└── .env
⚠️ Points importants
Le bot doit avoir la permission "Manage Roles"

Le rôle du bot doit être hiérarchiquement supérieur aux rôles d'évaluation

Le salon "notifications" est utilisé pour les alertes de l'équipe

Vérifier régulièrement avec /check_permissions

🔧 Dépannage
Permissions manquantes : Vérifier la hiérarchie des rôles

Pas d'emails envoyés : Vérifier la configuration SMTP

Feuille non détectée : Vérifier le partage Google Sheets
