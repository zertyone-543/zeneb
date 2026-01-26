Bot Discord Trader Cohort
📌 Description
Bot Discord qui automatise la gestion des cohortes de traders. Gère les inscriptions, les promotions entre niveaux, et les communications.

🚀 Installation Rapide
1. Cloner le projet
text
git clone <votre-repo>
cd bot_discord
2. Installer les dépendances
text
pip install discord.py google-auth-oauthlib requests
3. Configurer le token
Créez un fichier .env :

text
DISCORD_TOKEN=votre_token_discord
4. Configuration Discord
Invitez le bot sur votre serveur

Créez les rôles :

Trader assessment 1

Trader assessment 2

Trader assessment 3

LC trader

Créez les salons :

assessment-1, assessment-2, assessment-3

lc-traders

notifications

5. Lancer le bot
text
python main.py
📋 Fonctionnalités
Gestion automatique
Surveillance Google Sheets toutes les 5 min

Attribution auto des cohortes

Envoi emails MT5/LCP

Gestion des permissions Discord

Système d'évaluation
4 phases :

Assessment 1 (MT5)

Assessment 2 (LCP)

Assessment 3 (Phase finale)

LC Trader (Statut final)

Commandes utiles
text
/help - Liste des commandes
/faq - Accès au FAQ
/add_to_assessment1 - Ajouter un membre
/check_permissions - Vérifier droits
⚡ Utilisation
Pour l'équipe
Utilisez ces fonctions dans votre code :

python
# Promotion vers Assessment 2
traiter_reussite_mt5("nom_utilisateur")

# Échec Assessment 1
traiter_echec_mt5("nom_utilisateur")

# Promotion vers Assessment 3
traiter_reussite_lcp("nom_utilisateur")
⚠️ Configuration importante
Permissions Discord
Le bot doit avoir "Manage Roles"

Le rôle du bot doit être AU-DESSUS des autres rôles

Vérifiez avec /check_permissions

Google Sheets
Activez Google Sheets API

Partagez votre feuille

Structure attendue :

Email

Cohort ID

Status

Discord ID

🔧 Structure des fichiers
text
bot_discord/
├── main.py          # Code principal
├── emailer/         # Gestion emails/sheets
├── .env             # Configuration
└── requirements.txt # Dépendances
🛠️ Dépannage
Problèmes fréquents
"Permission denied"
→ Vérifiez la hiérarchie des rôles

Pas de détection Sheets
→ Vérifiez le partage de la feuille

Commandes non visibles
→ Redémarrez le bot

Erreurs d'email
→ Vérifiez la configuration SMTP

📞 Support
Consultez les logs du bot pour les erreurs.
Utilisez /check_permissions pour vérifier la configuration.
