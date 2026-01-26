import discord
from discord.ext import commands, tasks
from discord import app_commands
import os
import sys
import requests
import threading
import time
import asyncio
from emailer.MT5_creds import MT5_creds, LCP_creds, check_av
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# === IMPORTS CORRIGÉS ===
from emailer.email_sheet import sheet
TOKEN = os.getenv('DISCORD_TOKEN')

intents = discord.Intents.all()
intents.members = True
intents.presences = True
intents.message_content = True
cohort_nb = 1
cohort_mb = []
bot = commands.Bot(command_prefix='!', intents=intents)

# --- CONFIGURATION ---
COHORTES = {
    "1": {
        "max_membres": 20,
        "statut": "ouverte",
        "role": "Trader assessment 1",
        "salon": "assessment-1"
    }
}

COHORTE_ACTUELLE = "1"

# --- FAQ ---
FAQ_DATA = {
    "drawdown": {
        "keywords": ["drawdown", "daily drawdown"],
        "reponse":
        "Your daily drawdown limit is 3%. Exceeding it will disqualify you from the current assessment."
    },
    "assessment": {
        "keywords": ["assessment"],
        "reponse":
        "There are 3 assessments: [1 □ Evaluation, 2 Consistency, 3 □ Funded Phase]. You can view full details here: [link to FAQ]."
    },
    "platform": {
        "keywords": ["platform", "broker"],
        "reponse": "We currently use MT5 and cTrader for trading assessments."
    },
    "rules": {
        "keywords": ["rules", "targets"],
        "reponse":
        "Each assessment phase has its own profit target and drawdown rules. Check the summary here: [link]."
    },
    "cohort start": {
        "keywords": ["cohort start"],
        "reponse":
        "Cohort X started on [date]. The next cohort opens on [date]. You'll get notified automatically."
    }
}

# --- NOTIFICATIONS ---
async def notifier_interne(message):
    """Envoie les notifications dans le salon 'notifications'"""
    for guild in bot.guilds:
        # Cherche d'abord le salon "notifications"
        salon_notifications = discord.utils.get(guild.channels, name="notifications")
        
        if salon_notifications:
            await salon_notifications.send(f"🔔 **NOTIFICATION:** {message}")
            return
        
        # Si pas de salon "notifications", cherche admin/log (ancienne méthode)
        for channel in guild.text_channels:
            if "admin" in channel.name.lower() or "log" in channel.name.lower():
                await channel.send(f"🔔 **NOTIFICATION:** {message}")
                return
    
    print(f"❌ No notifications/admin/log channel found for: {message}")

def est_une_question(message):
    """Détecte STRICTEMENT les questions - VERSION CORRIGÉE"""
    content = message.content.lower().strip()
    
    # Liste noire des messages NON-questions
    non_questions = [
        'bonjour', 'hello', 'hi', 'salut', 'coucou', 'yo', 'hey', 
        'good morning', 'good afternoon', 'good evening', 'bjr', 'slt',
        'merci', 'thanks', 'thank you', 'ok', 'd accord', 'dac', 'ça va',
        'comment ça va', 'how are you', 'welcome', 'bienvenue'
    ]
    
    # Si c'est un message de salutation/remerciement → PAS une question
    if any(content == msg or content.startswith(msg + ' ') for msg in non_questions):
        return False
    
    # SEULEMENT si le message contient un point d'interrogation
    if '?' in content:
        return True
    
    # OU si c'est une demande d'aide explicite
    if content in ['help', 'aide', 'aidez moi', 'help me']:
        return True
    
    return False

# === FONCTIONS DIRECTES POUR VOS COLLÈGUES ===

def traiter_reussite_mt5(discord_username):
    """Fonction directe pour les réussites MT5 (Assessment 1)"""
    try:
        # Créer une nouvelle boucle d'événements si nécessaire
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(ajouter_a_assessment2(discord_username))
        loop.close()
        return result
    except Exception as e:
        print(f"❌ Error in traiter_reussite_mt5: {e}")
        return "error"

def traiter_echec_mt5(discord_username):
    """Fonction directe pour les échecs MT5 (Assessment 1)"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(notifier_echec_assessment(discord_username))
        loop.close()
        return result
    except Exception as e:
        print(f"❌ Error in traiter_echec_mt5: {e}")
        return "error"

def traiter_reussite_lcp(discord_username):
    """Fonction directe pour les réussites LCP (Assessment 2)"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(ajouter_a_assessment3(discord_username))
        loop.close()
        return result
    except Exception as e:
        print(f"❌ Error in traiter_reussite_lcp: {e}")
        return "error"

def traiter_echec_lcp(discord_username):
    """Fonction directe pour les échecs LCP (Assessment 2)"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(notifier_echec_assessment2(discord_username))
        loop.close()
        return result
    except Exception as e:
        print(f"❌ Error in traiter_echec_lcp: {e}")
        return "error"

def traiter_reussite_assessment3(discord_username):
    """Fonction directe pour les réussites Assessment 3"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(promouvoir_trader_officiel(discord_username))
        loop.close()
        return result
    except Exception as e:
        print(f"❌ Error in traiter_reussite_assessment3: {e}")
        return "error"

def traiter_echec_assessment3(discord_username):
    """Fonction directe pour les échecs Assessment 3"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(notifier_echec_assessment3(discord_username))
        loop.close()
        return result
    except Exception as e:
        print(f"❌ Error in traiter_echec_assessment3: {e}")
        return "error"

# --- SURVEILLANCE FORMULAIRES ---
@tasks.loop(minutes=5)
async def surveiller_formulaires():
    try:
        data = sheet.get_all_values()
        nouvelles_soumissions = 0
        cohorte_pleine = False

        for i, row in enumerate(data[1:], start=2):
            if len(row) >= 3:
                email = row[2]  # Colonne C - email
                statut = row[4] if len(row) > 4 else ""  # Colonne E - status

                if email and not statut:
                    nouvelles_soumissions += 1
                    cohorte, nouveau_statut = assigner_candidat_automatique()

                    sheet.update_cell(i, 5, nouveau_statut)  # Colonne E - status
                    if cohorte != "waiting":
                        sheet.update_cell(i, 4, cohorte)  # Colonne D - cohort_id

        # NOTIFICATIONS
        if nouvelles_soumissions > 0:
            await notifier_interne(f"📋 **{nouvelles_soumissions} NEW APPLICATIONS** detected")

        for cohorte_id, config in COHORTES.items():
            if config["statut"] == "ouverte":
                membres = compter_membres_cohorte(cohorte_id)
                if membres >= config["max_membres"]:
                    await notifier_interne(f"🚫 **ASSESSMENT FULL** - Assessment 1 is now complete!")
                    COHORTES[cohorte_id]["statut"] = "fermee"
                    cohorte_pleine = True

        if cohorte_pleine:
            await notifier_interne("🔒 **ASSESSMENT STATUS** - Transition to closed status")

    except Exception as e:
        print(f"❌ Monitoring error: {e}")
        await notifier_interne(f"⚠️ **SYSTEM ERROR** - Form monitoring issue: {e}")

def assigner_candidat_automatique():
    cohorte_actuelle = COHORTE_ACTUELLE
    config = COHORTES[cohorte_actuelle]

    if config["statut"] == "ouverte":
        membres_actuels = compter_membres_cohorte(cohorte_actuelle)
        if membres_actuels < config["max_membres"]:
            return cohorte_actuelle, "active"

    return "waiting", "waiting"

def compter_membres_cohorte(cohorte):
    data = sheet.get_all_values()
    return sum(1 for row in data[1:]
               if len(row) > 3 and row[3] == cohorte and row[4] == "active")

# --- AUTO-RÉPONDEUR AVEC DÉTECTION DE QUESTIONS ---
@bot.event
async def on_message(message):
    if message.author.bot:
        return

    content_lower = message.content.lower()

    # DÉTECTION DE QUESTIONS dans TOUS les salons assessments et lc-traders
    if any(salon in message.channel.name for salon in ['assessment-1', 'assessment-2', 'assessment-3', 'lc-traders']):
        # Si c'est une question, répondre avec la phrase FAQ
        if est_une_question(message):
            await message.channel.send("💡 **For any questions, please check the <#cohorts-faq> channel!**")
            await notifier_interne(f"❓ **QUESTION DETECTED** - {message.author.name} asked a question in {message.channel.name}")
            return  # On arrête ici pour ne pas traiter les réponses FAQ normales

    # Réponses FAQ normales (seulement si ce n'est pas une question)
    for faq_id, faq in FAQ_DATA.items():
        for keyword in faq['keywords']:
            if keyword in content_lower:
                await message.channel.send(f"**{faq_id.upper()}:** {faq['reponse']}")
                break

    await bot.process_commands(message)

# --- COMMANDES ---
@bot.tree.command(name="help", description="Show all commands")
async def help_command(interaction: discord.Interaction):
    commands_list = """
**Available Commands:**
`/help` - Shows available commands & FAQ list
`/drawdown` - Returns current drawdown limit and rule explanation  
`/assessment` - Lists current phase, targets, and progression
`/faq` - Sends link to complete FAQ page
`/platform` - Returns current trading platform(s) used
`/cohort_start` - Displays user's assigned cohort and status
`/add_to_assessment1` - Add existing server member to Assessment 1
`/deadline_assessment1` - Trigger Assessment 1 deadline failure
`/deadline_assessment2` - Trigger Assessment 2 deadline failure  
`/deadline_assessment3` - Trigger Assessment 3 deadline failure
`/test_promotion_assessment2` - Test promotion to Assessment 2
`/reussite_assessment2` - Trigger Assessment 2 success
`/echec_assessment2` - Trigger Assessment 2 failure
`/check_permissions` - Check bot permissions

**FAQ Keywords (type in chat):**
drawdown, assessment, platform, rules, targets, cohort start
"""
    await interaction.response.send_message(commands_list)

@bot.tree.command(name="drawdown", description="Returns current drawdown limit and rule explanation")
async def drawdown(interaction: discord.Interaction):
    response = "Your daily drawdown limit is 3%. Exceeding it will disqualify you from the current assessment."
    await interaction.response.send_message(response)

@bot.tree.command(name="assessment", description="Lists current phase, targets, and progression")
async def assessment(interaction: discord.Interaction):
    response = "There are 3 assessments: [1 □ Evaluation, 2 Consistency, 3 □ Funded Phase]. You can view full details here: [link to FAQ]."
    await interaction.response.send_message(response)

@bot.tree.command(name="platform", description="Returns current trading platform(s) used")
async def platform(interaction: discord.Interaction):
    response = "We currently use MT5 and cTrader for trading assessments."
    await interaction.response.send_message(response)

# POINT 1: Commande /faq modifiée
@bot.tree.command(name="faq", description="Sends link to complete FAQ page")
async def faq(interaction: discord.Interaction):
    response = "📚 **Please check the <#cohorts-faq> channel for all your questions!**"
    await interaction.response.send_message(response)

@bot.tree.command(name="cohort_start", description="Displays user's assigned cohort and status")
async def cohort_start(interaction: discord.Interaction):
    user_discord_id = str(interaction.user.id)

    data = sheet.get_all_values()
    user_cohort = None
    user_status = None

    for row in data[1:]:
        if len(row) > 15 and row[15] == user_discord_id:
            user_cohort = row[3] if len(row) > 3 else None
            user_status = row[4] if len(row) > 4 else None
            break

    if user_cohort and user_status == "active":
        response = f"**Status: ACTIVE**\n**Assigned to: Assessment 1**"
    else:
        response = "**Status: WAITING**\nYou'll be notified when your assessment opens."

    await interaction.response.send_message(response)

# --- NOUVELLE COMMANDE POUR AJOUTER AU SERVEUR ---
@bot.tree.command(name="add_to_assessment1", description="Add existing server member to Assessment 1")
@app_commands.default_permissions(administrator=True)
async def add_to_assessment1(interaction: discord.Interaction, discord_username: str):
    """Commande pour ajouter un membre existant à Assessment 1"""
    result = await ajouter_membre_assessment1(discord_username)
    
    if result == "success":
        await interaction.response.send_message(f"✅ {discord_username} has been added to Assessment 1!")
    elif result == "already_in_assessment":
        await interaction.response.send_message(f"ℹ️ {discord_username} is already in Assessment 1")
    else:
        await interaction.response.send_message(f"❌ {discord_username} not found on the server")

# --- COMMANDES DEADLINE ---
@bot.tree.command(name="deadline_assessment1", description="Trigger Assessment 1 deadline failure")
async def deadline_assessment1(interaction: discord.Interaction, pseudo_discord: str):
    """Commande pour déclencher l'échec par délai Assessment 1"""
    await notifier_deadline_assessment1(pseudo_discord)
    await notifier_interne(f"⏰ **DEADLINE MANUEL** - {pseudo_discord} dépassement délai Assessment 1 via commande")
    await interaction.response.send_message(f"✅ {pseudo_discord} Assessment 1 deadline exceeded. Notification sent.")

@bot.tree.command(name="deadline_assessment2", description="Trigger Assessment 2 deadline failure")
async def deadline_assessment2(interaction: discord.Interaction, pseudo_discord: str):
    """Commande pour déclencher l'échec par délai Assessment 2"""
    await notifier_deadline_assessment2(pseudo_discord)
    await notifier_interne(f"⏰ **DEADLINE MANUEL** - {pseudo_discord} dépassement délai Assessment 2 via commande")
    await interaction.response.send_message(f"✅ {pseudo_discord} Assessment 2 deadline exceeded. Notification sent.")

@bot.tree.command(name="deadline_assessment3", description="Trigger Assessment 3 deadline failure")
async def deadline_assessment3(interaction: discord.Interaction, pseudo_discord: str):
    """Commande pour déclencher l'échec par délai Assessment 3"""
    await notifier_deadline_assessment3(pseudo_discord)
    await notifier_interne(f"⏰ **DEADLINE MANUEL** - {pseudo_discord} dépassement délai Assessment 3 via commande")
    await interaction.response.send_message(f"✅ {pseudo_discord} Assessment 3 deadline exceeded. Notification sent.")

# --- SYSTÈME DE GRADUATION ---
@bot.tree.command(name="close_cohort", description="Close current cohort and move to alumni")
@app_commands.default_permissions(administrator=True)
async def close_cohort(interaction: discord.Interaction, cohorte: str):
    if cohorte not in COHORTES:
        await interaction.response.send_message("❌ Cohort not found", ephemeral=True)
        return

    COHORTES[cohorte]["statut"] = "fermee"

    data = sheet.get_all_values()
    waiting_candidates = []

    for row in data[1:]:
        if len(row) > 4 and row[4] == "waiting":
            waiting_candidates.append(row[2])

    await notifier_interne(f"🔒 **ASSESSMENT CLOSED** - Assessment 1 has been manually closed")
    await notifier_interne(f"📋 **WAITING CANDIDATES** - {len(waiting_candidates)} candidates notified")

    response = f"**Assessment 1 closed successfully!**\n{len(waiting_candidates)} waiting candidates notified."
    await interaction.response.send_message(response)

# --- FONCTIONS DEADLINE SÉPARÉES ---
async def notifier_deadline_assessment1(discord_username):
    """Notifier dépassement de délai Assessment 1"""
    await bot.wait_until_ready()
    
    for guild in bot.guilds:
        for member in guild.members:
            if member.name.lower() == discord_username.lower() or member.display_name.lower() == discord_username.lower():
                # Retirer du salon Assessment 1
                role_assessment1 = discord.utils.get(guild.roles, name="Trader assessment 1")
                salon_assessment1 = discord.utils.get(guild.channels, name="assessment-1")

                if role_assessment1 and role_assessment1 in member.roles:
                    try:
                        await member.remove_roles(role_assessment1)
                        print(f"✅ Trader assessment 1 role removed from {member.name} (deadline exceeded)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot remove role from {member.name}")
                        await notifier_interne(f"❌ **PERMISSION DENIED** - Cannot remove role from {member.name} (deadline)")

                if salon_assessment1:
                    try:
                        await salon_assessment1.set_permissions(member, read_messages=False, send_messages=False)
                        print(f"✅ Assessment-1 channel access removed from {member.name} (deadline exceeded)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for {member.name}")

                try:
                    await member.send(
                        "⏰ **ASSESSMENT 1 DEADLINE EXCEEDED**\n\n"
                        "Your assessment period has ended without completing the required targets.\n\n"
                        "Don't get discouraged 💪 You can retry the evaluation in the next cohort session.\n"
                        "Stay connected on Discord, you'll be notified as soon as a new session opens."
                    )
                    print(f"📩 Deadline message sent to {member.name}")
                except:
                    print(f"⚠️ Could not send deadline message to {member.name}")
                
                await notifier_interne(f"⏰ **ASSESSMENT 1 DEADLINE** - {member.name} exceeded deadline and removed from Assessment 1")
                return

    print(f"❌ No member found with Discord username '{discord_username}' for deadline notification.")

async def notifier_deadline_assessment2(discord_username):
    """Notifier dépassement de délai Assessment 2"""
    await bot.wait_until_ready()
    
    for guild in bot.guilds:
        for member in guild.members:
            if member.name.lower() == discord_username.lower() or member.display_name.lower() == discord_username.lower():
                # Retirer du salon Assessment 2
                role_assessment2 = discord.utils.get(guild.roles, name="Trader assessment 2")
                salon_assessment2 = discord.utils.get(guild.channels, name="assessment-2")

                if role_assessment2 and role_assessment2 in member.roles:
                    try:
                        await member.remove_roles(role_assessment2)
                        print(f"✅ Trader assessment 2 role removed from {member.name} (deadline exceeded)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot remove role from {member.name}")

                if salon_assessment2:
                    try:
                        await salon_assessment2.set_permissions(member, read_messages=False, send_messages=False)
                        print(f"✅ Assessment-2 channel access removed from {member.name} (deadline exceeded)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for {member.name}")

                try:
                    await member.send(
                        "⏰ **ASSESSMENT 2 DEADLINE EXCEEDED**\n\n"
                        "Your assessment period has ended without completing the required targets.\n\n"
                        "Don't get discouraged 💪 You can retry the evaluation in the next cohort session.\n"
                        "Stay connected on Discord for future opportunities!"
                    )
                    print(f"📩 Deadline message sent to {member.name}")
                except:
                    print(f"⚠️ Could not send deadline message to {member.name}")
                
                await notifier_interne(f"⏰ **ASSESSMENT 2 DEADLINE** - {member.name} exceeded deadline and removed from Assessment 2")
                return

    print(f"❌ No member found with Discord username '{discord_username}' for Assessment 2 deadline notification.")

async def notifier_deadline_assessment3(discord_username):
    """Notifier dépassement de délai Assessment 3"""
    await bot.wait_until_ready()
    
    for guild in bot.guilds:
        for member in guild.members:
            if member.name.lower() == discord_username.lower() or member.display_name.lower() == discord_username.lower():
                # Retirer du salon Assessment 3
                role_assessment3 = discord.utils.get(guild.roles, name="Trader assessment 3")
                salon_assessment3 = discord.utils.get(guild.channels, name="assessment-3")

                if role_assessment3 and role_assessment3 in member.roles:
                    try:
                        await member.remove_roles(role_assessment3)
                        print(f"✅ Trader assessment 3 role removed from {member.name} (deadline exceeded)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot remove role from {member.name}")

                if salon_assessment3:
                    try:
                        await salon_assessment3.set_permissions(member, read_messages=False, send_messages=False)
                        print(f"✅ Assessment-3 channel access removed from {member.name} (deadline exceeded)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for {member.name}")

                try:
                    await member.send(
                        "⏰ **ASSESSMENT 3 DEADLINE EXCEEDED**\n\n"
                        "Your assessment period has ended without completing the required targets.\n\n"
                        "💪 **DON'T GET DISCOURAGED!**\n"
                        "You already successfully passed the first 2 stages!\n\n"
                        "🎯 **YOU ARE VERY CLOSE** to becoming an LC Trader.\n"
                        "This final stage is the most demanding, but you've shown you have the capabilities.\n\n"
                        "🔄 **You can retry Assessment 3** in the next session.\n"
                        "Stay connected and keep progressing!\n\n"
                        "🌟 **We believe in you!** Next time will be the one!"
                    )
                    print(f"📩 Deadline message sent to {member.name}")
                except:
                    print(f"⚠️ Could not send deadline message to {member.name}")
                
                await notifier_interne(f"⏰ **ASSESSMENT 3 DEADLINE** - {member.name} exceeded deadline and removed from Assessment 3")
                return

    print(f"❌ No member found with Discord username '{discord_username}' for Assessment 3 deadline notification.")

# --- FONCTIONS D'ASSESSMENT AMÉLIORÉES ---
async def ajouter_a_assessment2(discord_username):
    """Ajouter à Assessment 2 et retirer de Assessment 1 - VERSION CORRIGÉE PERMISSIONS"""
    await bot.wait_until_ready()
    
    try:
        for guild in bot.guilds:
            # Vérifier les permissions du bot
            bot_member = guild.get_member(bot.user.id)
            if not bot_member.guild_permissions.manage_roles:
                print(f"❌ Bot doesn't have 'Manage Roles' permission in {guild.name}")
                await notifier_interne(f"❌ **PERMISSION ERROR** - Bot missing 'Manage Roles' permission in {guild.name}")
                return "missing_permissions"
            
            for member in guild.members:
                if member.name.lower() == discord_username.lower() or member.display_name.lower() == discord_username.lower():
                    
                    # VÉRIFICATION : S'assurer que le membre est bien dans Assessment 1
                    role_assessment1 = discord.utils.get(guild.roles, name="Trader assessment 1")
                    if not role_assessment1:
                        print(f"❌ Role 'Trader assessment 1' not found in guild")
                        await notifier_interne(f"❌ **ROLE ERROR** - 'Trader assessment 1' role not found")
                        return "role_not_found"
                    
                    # Vérifier si le bot peut gérer ce rôle (le rôle du bot doit être au-dessus)
                    if role_assessment1.position >= bot_member.top_role.position:
                        print(f"❌ Bot cannot manage role 'Trader assessment 1' - insufficient hierarchy")
                        await notifier_interne(f"❌ **ROLE HIERARCHY ERROR** - Bot role must be above 'Trader assessment 1'")
                        return "role_hierarchy_error"
                    
                    if role_assessment1 not in member.roles:
                        print(f"⚠️ {member.name} n'est pas dans Assessment 1, impossible de promouvoir")
                        await notifier_interne(f"⚠️ **PROMOTION ERROR** - {member.name} n'est pas dans Assessment 1")
                        return "not_in_assessment1"
                    
                    # RETIRER DE ASSESSMENT 1
                    salon_assessment1 = discord.utils.get(guild.channels, name="assessment-1")
                    
                    try:
                        await member.remove_roles(role_assessment1)
                        print(f"✅ Trader assessment 1 role removed from {member.name}")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot remove role from {member.name}")
                        await notifier_interne(f"❌ **PERMISSION DENIED** - Cannot remove role from {member.name}")
                        return "permission_denied"

                    if salon_assessment1:
                        try:
                            await salon_assessment1.set_permissions(member, read_messages=False, send_messages=False)
                            print(f"✅ Assessment-1 channel access removed from {member.name}")
                        except discord.Forbidden:
                            print(f"❌ Permission denied: cannot update channel permissions for {member.name}")
                            # Continuer même si les permissions du salon échouent

                    # AJOUTER À ASSESSMENT 2
                    role_assessment2 = discord.utils.get(guild.roles, name="Trader assessment 2")
                    salon_assessment2 = discord.utils.get(guild.channels, name="assessment-2")

                    if not role_assessment2:
                        print(f"❌ Role 'Trader assessment 2' not found")
                        await notifier_interne(f"❌ **ROLE ERROR** - 'Trader assessment 2' role not found")
                        return "role_assessment2_not_found"

                    # Vérifier la hiérarchie pour le nouveau rôle
                    if role_assessment2.position >= bot_member.top_role.position:
                        print(f"❌ Bot cannot manage role 'Trader assessment 2' - insufficient hierarchy")
                        await notifier_interne(f"❌ **ROLE HIERARCHY ERROR** - Bot role must be above 'Trader assessment 2'")
                        return "role_hierarchy_error"

                    try:
                        await member.add_roles(role_assessment2)
                        print(f"✅ Trader assessment 2 role added to {member.name}")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot add role to {member.name}")
                        await notifier_interne(f"❌ **PERMISSION DENIED** - Cannot add role to {member.name}")
                        return "permission_denied"
                    
                    if salon_assessment2:
                        try:
                            await salon_assessment2.set_permissions(member, read_messages=True, send_messages=True)
                            await salon_assessment2.send(f"🎉 **CONGRATULATIONS {member.mention}!**\nYou made it to **Assessment 2** --- great work so far! 🔥\n\nYour **LCP platform credentials** and the **platform tutorial** have been sent to your email.\nSet everything up and continue strong. You're moving fast! ⚡")
                            print(f"✅ Assessment-2 channel access granted to {member.name}")
                        except discord.Forbidden:
                            print(f"❌ Permission denied: cannot update channel permissions for assessment-2")
                            # Envoyer le message dans un salon où le bot a les permissions
                            try:
                                general_channel = discord.utils.get(guild.text_channels, name="general")
                                if general_channel:
                                    await general_channel.send(f"🎉 **CONGRATULATIONS {member.mention}!** Welcome to Assessment 2!")
                            except:
                                pass

                    # MESSAGE PRIVÉ
                    try:
                        await member.send(
                            "🎉 **Great job!**\n"
                            "You passed Assessment 1 ✅\n"
                            "Welcome to Assessment 2 🚀\n\n"
                            "You now have access to your private channel.\n"
                            "Check your email for LCP platform credentials."
                        )
                        print(f"📩 Success message sent to {member.name}")
                    except Exception as e:
                        print(f"⚠️ Could not send private message to {member.name}: {e}")

                    # NOTIFICATION INTERNE
                    await notifier_interne(f"🎉 **ASSESSMENT 1 SUCCESS** - {member.name} passed MT5 and promoted to Assessment 2")
                    print(f"✅ {member.name} successfully promoted to Assessment 2")
                    return "success"

        print(f"❌ No member found with username '{discord_username}'")
        return "member_not_found"
        
    except Exception as e:
        error_msg = f"❌ Error in ajouter_a_assessment2: {e}"
        print(error_msg)
        await notifier_interne(f"💥 **SYSTEM ERROR** - Promotion to Assessment 2 failed: {e}")
        return "error"

async def notifier_echec_assessment(discord_username):
    """Notifier échec Assessment 1 et retirer du salon"""
    await bot.wait_until_ready()
    
    for guild in bot.guilds:
        for member in guild.members:
            if member.name.lower() == discord_username.lower() or member.display_name.lower() == discord_username.lower():
                # Retirer du salon Assessment 1
                role_assessment1 = discord.utils.get(guild.roles, name="Trader assessment 1")
                salon_assessment1 = discord.utils.get(guild.channels, name="assessment-1")

                if role_assessment1 and role_assessment1 in member.roles:
                    try:
                        await member.remove_roles(role_assessment1)
                        print(f"✅ Trader assessment 1 role removed from {member.name} (assessment failure)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot remove role from {member.name}")

                if salon_assessment1:
                    try:
                        await salon_assessment1.set_permissions(member, read_messages=False, send_messages=False)
                        print(f"✅ Assessment-1 channel access removed from {member.name} (assessment failure)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for {member.name}")

                try:
                    await member.send(
                        "⚠️ **Assessment 1 Results**\n\n"
                        "You didn't reach the required targets this time.\n"
                        "Don't get discouraged 💪 You can retry the evaluation in the next session.\n"
                        "Stay connected on Discord, you'll be notified as soon as a new session opens."
                    )
                    print(f"📩 Failure message sent to {member.name}")
                except:
                    print(f"⚠️ Could not send failure message to {member.name}")
                
                await notifier_interne(f"❌ **ASSESSMENT 1 FAILURE** - {member.name} failed MT5 and removed from Assessment 1")
                return

    print(f"❌ No member found with Discord username '{discord_username}' for failure notification.")

# --- FONCTIONS POUR ASSESSMENT 3 ---
async def ajouter_a_assessment3(discord_username):
    """Ajouter à Assessment 3 et retirer de Assessment 2"""
    await bot.wait_until_ready()
    
    for guild in bot.guilds:
        # Vérifier les permissions du bot
        bot_member = guild.get_member(bot.user.id)
        if not bot_member.guild_permissions.manage_roles:
            print(f"❌ Bot doesn't have 'Manage Roles' permission in {guild.name}")
            return "missing_permissions"
            
        for member in guild.members:
            if member.name.lower() == discord_username.lower() or member.display_name.lower() == discord_username.lower():
                # Retirer du salon Assessment 2
                role_assessment2 = discord.utils.get(guild.roles, name="Trader assessment 2")
                salon_assessment2 = discord.utils.get(guild.channels, name="assessment-2")

                if role_assessment2 and role_assessment2 in member.roles:
                    try:
                        await member.remove_roles(role_assessment2)
                        print(f"✅ Trader assessment 2 role removed from {member.name}")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot remove role from {member.name}")

                if salon_assessment2:
                    try:
                        await salon_assessment2.set_permissions(member, read_messages=False, send_messages=False)
                        print(f"✅ Assessment-2 channel access removed from {member.name}")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for {member.name}")

                # Ajouter à Assessment 3
                role = discord.utils.get(guild.roles, name="Trader assessment 3")
                salon = discord.utils.get(guild.channels, name="assessment-3")

                if role:
                    try:
                        await member.add_roles(role)
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot add role to {member.name}")
                if salon:
                    try:
                        await salon.set_permissions(member, read_messages=True, send_messages=True)
                        await salon.send(f"🎉 **CONGRATULATIONS {member.mention}!**\nWelcome to **Assessment 3**! 🎉\n\nYou'll continue using the **same LCP credentials** --- nothing is changing.\nFocus on hitting your targets and keeping a close eye on **risk management**.\nYou're almost there --- keep pushing! 🚀")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for assessment-3")

                try:
                    await member.send(
                        "🎉 **CONGRATULATIONS!**\n"
                        "You passed Assessment 2 ✅\n"
                        "Welcome to Assessment 3 - the final phase! 🚀\n"
                        "You now have access to your new private channel."
                    )
                except:
                    print(f"⚠️ Could not send private message to {member.name}")

                await notifier_interne(f"🎉 **ASSESSMENT 2 SUCCESS** - {member.name} passed LCP and promoted to Assessment 3")
                print(f"✅ {member.name} added to Assessment 3")
                return

    print(f"❌ No member found with username '{discord_username}'")

async def notifier_echec_assessment2(discord_username):
    """Notifier échec Assessment 2 et retirer des salons"""
    await bot.wait_until_ready()
    
    for guild in bot.guilds:
        for member in guild.members:
            if member.name.lower() == discord_username.lower() or member.display_name.lower() == discord_username.lower():
                # Retirer du salon Assessment 2
                role_assessment2 = discord.utils.get(guild.roles, name="Trader assessment 2")
                salon_assessment2 = discord.utils.get(guild.channels, name="assessment-2")

                if role_assessment2 and role_assessment2 in member.roles:
                    try:
                        await member.remove_roles(role_assessment2)
                        print(f"✅ Trader assessment 2 role removed from {member.name} (assessment 2 failure)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot remove role from {member.name}")

                if salon_assessment2:
                    try:
                        await salon_assessment2.set_permissions(member, read_messages=False, send_messages=False)
                        print(f"✅ Assessment-2 channel access removed from {member.name} (assessment 2 failure)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for {member.name}")

                try:
                    await member.send(
                        "⚠️ **Assessment 2 Results**\n\n"
                        "You didn't reach the required targets for Assessment 2.\n"
                        "Don't get discouraged 💪 You can retry the evaluation in the next session.\n"
                        "Stay connected on Discord for future opportunities!"
                    )
                    print(f"📩 Assessment 2 failure message sent to {member.name}")
                except:
                    print(f"⚠️ Could not send failure message to {member.name}")
                
                await notifier_interne(f"❌ **ASSESSMENT 2 FAILURE** - {member.name} failed LCP and removed from Assessment 2")
                return

    print(f"❌ No member found with Discord username '{discord_username}' for Assessment 2 failure notification.")

# --- FONCTIONS POUR LC TRADERS ---
async def promouvoir_trader_officiel(discord_username):
    """Promouvoir à LC Trader après réussite Assessment 3"""
    await bot.wait_until_ready()
    
    for guild in bot.guilds:
        # Vérifier les permissions du bot
        bot_member = guild.get_member(bot.user.id)
        if not bot_member.guild_permissions.manage_roles:
            print(f"❌ Bot doesn't have 'Manage Roles' permission in {guild.name}")
            return "missing_permissions"
            
        for member in guild.members:
            if member.name.lower() == discord_username.lower() or member.display_name.lower() == discord_username.lower():
                # Retirer du salon Assessment 3
                role_assessment3 = discord.utils.get(guild.roles, name="Trader assessment 3")
                salon_assessment3 = discord.utils.get(guild.channels, name="assessment-3")

                if role_assessment3 and role_assessment3 in member.roles:
                    try:
                        await member.remove_roles(role_assessment3)
                        print(f"✅ Trader assessment 3 role removed from {member.name}")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot remove role from {member.name}")

                if salon_assessment3:
                    try:
                        await salon_assessment3.set_permissions(member, read_messages=False, send_messages=False)
                        print(f"✅ Assessment-3 channel access removed from {member.name}")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for {member.name}")

                # Ajouter en tant que LC Trader
                role = discord.utils.get(guild.roles, name="LC trader")
                salon = discord.utils.get(guild.channels, name="lc-traders")

                if role:
                    try:
                        await member.add_roles(role)
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot add role to {member.name}")
                if salon:
                    try:
                        await salon.set_permissions(member, read_messages=True, send_messages=True)
                        await salon.send(f"🎉 **CONGRATULATIONS {member.mention}!**\n🔥 **Congratulations!** You've successfully passed **Assessment 3**.\n\nAmazing job --- you're officially progressing through the cohort!\nKeep an eye on your email for the next steps.\nProud of your work so far --- keep pushing! 🚀")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for lc-traders")

                try:
                    await member.send(
                        "🎉 **CONGRATULATIONS! YOU MADE IT!** 🎉\n\n"
                        "✅ **Assessment 1** - Passed\n"
                        "✅ **Assessment 2** - Passed  \n"
                        "✅ **Assessment 3** - Passed\n\n"
                        "🚀 **YOU ARE NOW AN LC TRADER!**\n\n"
                        "💰 Access to funded account\n"
                        "📊 Advanced trading support\n"
                        "🎯 Dedicated team\n"
                        "🌟 Welcome to the family!\n\n"
                        "Our team will contact you shortly for the next steps."
                    )
                except:
                    print(f"⚠️ Could not send private message to {member.name}")

                await notifier_interne(f"🎉 **NEW LC TRADER** - {member.name} passed all assessments and joined the team!")
                print(f"✅ {member.name} promoted to LC Trader")
                return

    print(f"❌ No member found with username '{discord_username}'")

async def ajouter_membre_assessment1(discord_username):
    """Ajouter un membre existant du serveur à Assessment 1"""
    await bot.wait_until_ready()
    
    for guild in bot.guilds:
        # Vérifier les permissions du bot
        bot_member = guild.get_member(bot.user.id)
        if not bot_member.guild_permissions.manage_roles:
            print(f"❌ Bot doesn't have 'Manage Roles' permission in {guild.name}")
            return "missing_permissions"
            
        for member in guild.members:
            if member.name.lower() == discord_username.lower() or member.display_name.lower() == discord_username.lower():
                # Vérifier si déjà dans Assessment 1
                role_assessment1 = discord.utils.get(guild.roles, name="Trader assessment 1")
                salon_assessment1 = discord.utils.get(guild.channels, name="assessment-1")
                
                if role_assessment1 and role_assessment1 in member.roles:
                    print(f"ℹ️ {member.name} est déjà dans Assessment 1")
                    return "already_in_assessment"
                
                # Ajouter à Assessment 1
                if role_assessment1:
                    try:
                        await member.add_roles(role_assessment1)
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot add role to {member.name}")
                        return "permission_denied"
                
                if salon_assessment1:
                    try:
                        await salon_assessment1.set_permissions(member, read_messages=True, send_messages=True)
                        await salon_assessment1.send(f"🎉 **WELCOME {member.mention} TO ASSESSMENT 1!** 🎯\n\nYour **MT5 credentials** have been emailed to you.\nCheck your inbox and follow the steps to set up your trading environment.\n\nGood luck --- stay focused! 💪")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for assessment-1")

                try:
                    await member.send(f"✅ **ACCESS ACTIVATED!**\nYou have been assigned to **Assessment 1**.\nUse `/help` to discover all commands.")
                except:
                    print(f"⚠️ Could not send private message to {member.name}")

                await notifier_interne(f"👋 **EXISTING MEMBER ADDED** - {member.name} manually added to Assessment 1")
                print(f"✅ {member.name} added to Assessment 1")
                return "success"
    
    print(f"❌ No member found with username '{discord_username}' on the server")
    return "not_found"

async def notifier_echec_assessment3(discord_username):
    """Notifier échec Assessment 3"""
    await bot.wait_until_ready()
    
    for guild in bot.guilds:
        for member in guild.members:
            if member.name.lower() == discord_username.lower() or member.display_name.lower() == discord_username.lower():
                # Retirer du salon Assessment 3
                role_assessment3 = discord.utils.get(guild.roles, name="Trader assessment 3")
                salon_assessment3 = discord.utils.get(guild.channels, name="assessment-3")

                if role_assessment3 and role_assessment3 in member.roles:
                    try:
                        await member.remove_roles(role_assessment3)
                        print(f"✅ Trader assessment 3 role removed from {member.name} (assessment 3 failure)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot remove role from {member.name}")

                if salon_assessment3:
                    try:
                        await salon_assessment3.set_permissions(member, read_messages=False, send_messages=False)
                        print(f"✅ Assessment-3 channel access removed from {member.name} (assessment 3 failure)")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for {member.name}")

                try:
                    await member.send(
                        "⚠️ **Assessment 3 Results**\n\n"
                        "You didn't reach the Assessment 3 targets this time.\n\n"
                        "💪 **DON'T GET DISCOURAGED!**\n"
                        "You already successfully passed the first 2 stages!\n\n"
                        "🎯 **YOU ARE VERY CLOSE** to becoming an LC Trader.\n"
                        "This final stage is the most demanding, but you've shown you have the capabilities.\n\n"
                        "🔄 **You can retry Assessment 3** in the next session.\n"
                        "Stay connected and keep progressing!\n\n"
                        "🌟 **We believe in you!** Next time will be the one!"
                    )
                    print(f"📩 Assessment 3 failure message sent to {member.name}")
                except:
                    print(f"⚠️ Could not send failure message to {member.name}")
                
                await notifier_interne(f"❌ **ASSESSMENT 3 FAILURE** - {member.name} failed the final phase")
                return

    print(f"❌ No member found with Discord username '{discord_username}' for Assessment 3 failure notification.")

# --- COMMANDES POUR ASSESSMENT 3 ---
@bot.tree.command(name="reussite_assessment2", description="Trigger Assessment 2 success")
async def reussite_assessment2(interaction: discord.Interaction, pseudo_discord: str):
    """Commande pour que votre collègue déclenche les réussites Assessment 2"""
    await ajouter_a_assessment3(pseudo_discord)
    await notifier_interne(f"🎉 **MANUAL SUCCESS** - {pseudo_discord} promoted to Assessment 3 via command")
    await interaction.response.send_message(f"✅ {pseudo_discord} passed Assessment 2! Migration to Assessment 3 complete.")

@bot.tree.command(name="echec_assessment2", description="Trigger Assessment 2 failure")
async def echec_assessment2(interaction: discord.Interaction, pseudo_discord: str):
    """Commande pour que votre collègue déclenche les échecs Assessment 2"""
    await notifier_echec_assessment2(pseudo_discord)
    await notifier_interne(f"❌ **MANUAL FAILURE** - {pseudo_discord} failed Assessment 2 via command")
    await interaction.response.send_message(f"✅ {pseudo_discord} failed Assessment 2. Notification sent.")

# --- COMMANDE DE TEST ---
@bot.tree.command(name="test_promotion_assessment2", description="Test promotion to Assessment 2")
async def test_promotion_assessment2(interaction: discord.Interaction, pseudo_discord: str):
    """Commande pour tester la promotion vers Assessment 2"""
    result = await ajouter_a_assessment2(pseudo_discord)
    
    if result == "success":
        await interaction.response.send_message(f"✅ {pseudo_discord} successfully promoted to Assessment 2!")
    elif result == "not_in_assessment1":
        await interaction.response.send_message(f"❌ {pseudo_discord} is not in Assessment 1 - cannot promote")
    elif result == "member_not_found":
        await interaction.response.send_message(f"❌ {pseudo_discord} not found on the server")
    elif result == "role_not_found":
        await interaction.response.send_message(f"❌ Required roles not found - check server configuration")
    elif result == "role_hierarchy_error":
        await interaction.response.send_message(f"❌ Bot role hierarchy issue - bot role must be above assessment roles")
    elif result == "missing_permissions":
        await interaction.response.send_message(f"❌ Bot missing 'Manage Roles' permission")
    elif result == "permission_denied":
        await interaction.response.send_message(f"❌ Permission denied - check bot permissions and role hierarchy")
    else:
        await interaction.response.send_message(f"❌ Error promoting {pseudo_discord} to Assessment 2: {result}")

# --- COMMANDE POUR VÉRIFIER LES PERMISSIONS ---
@bot.tree.command(name="check_permissions", description="Check bot permissions")
async def check_permissions(interaction: discord.Interaction):
    """Vérifier les permissions du bot"""
    guild = interaction.guild
    bot_member = guild.get_member(bot.user.id)
    
    permissions = bot_member.guild_permissions
    required_permissions = {
        "Manage Roles": permissions.manage_roles,
        "Manage Channels": permissions.manage_channels,
        "View Channels": permissions.view_channel,
        "Send Messages": permissions.send_messages,
        "Read Message History": permissions.read_message_history
    }
    
    # Vérifier la hiérarchie des rôles
    roles_info = []
    target_roles = ["Trader assessment 1", "Trader assessment 2", "Trader assessment 3", "LC trader"]
    
    for role_name in target_roles:
        role = discord.utils.get(guild.roles, name=role_name)
        if role:
            can_manage = role.position < bot_member.top_role.position
            roles_info.append(f"{role_name}: {'✅' if can_manage else '❌'} (Position: {role.position}, Bot: {bot_member.top_role.position})")
        else:
            roles_info.append(f"{role_name}: ❌ NOT FOUND")
    
    response = "**Bot Permissions:**\n"
    for perm, has_perm in required_permissions.items():
        response += f"{perm}: {'✅' if has_perm else '❌'}\n"
    
    response += "\n**Role Hierarchy:**\n" + "\n".join(roles_info)
    
    await interaction.response.send_message(response, ephemeral=True)

# --- ÉVÉNEMENTS ---
@bot.event
async def on_ready():
    print(f'✅ Bot connected: {bot.user}')
    surveiller_formulaires.start()
    try:
        synced = await bot.tree.sync()
        print(f"✅ {len(synced)} commands synchronized")
        await notifier_interne("🤖 **SYSTEM STARTED** - Discord bot operational and ready")
    except Exception as e:
        print(f"❌ Synchronization error: {e}")
        await notifier_interne(f"⚠️ **STARTUP ERROR** - Command synchronization issue: {e}")

@bot.event
async def on_member_join(member):
    from emailer.mailer import first_assessment_email
    try:
        user_discord_name = member.name
        user_discord_id = str(member.id)

        print(f"🔍 NEW MEMBER: {user_discord_name}")

        data = sheet.get_all_values()
        candidat_trouve = None
        ligne_index = None

        for i, row in enumerate(data[1:], start=2):
            if len(row) > 18:
                discord_username_in_sheet = row[18].strip().lower()
                current_username = user_discord_name.lower()
                if discord_username_in_sheet == current_username:
                    candidat_trouve = row
                    ligne_index = i
                    print(f"✅ CANDIDATE FOUND line {i}")
                    break

        if candidat_trouve:
            if len(candidat_trouve) > 15:
                sheet.update_cell(ligne_index, 16, user_discord_id)

            statut = candidat_trouve[4] if len(candidat_trouve) > 4 else "waiting"
            cohorte = candidat_trouve[3] if len(candidat_trouve) > 3 else "waiting"
            lcp_av = check_av(LCP_creds)
            mt5_av = check_av(MT5_creds)
            # WELCOME DM MESSAGE
            await member.send("Hey there! 👋\n\nWelcome to the **Trader Cohort** --- we're excited to have you on board and look forward to seeing you succeed. 🚀\n\nEverything you need to get started is available in the **#cohorts-faq** channel.\nLet's build consistency and skill together! For all urgent matters ONLY contact our admin @**LC-ADMIN**")
            if statut == "active" and lcp_av == True and mt5_av == True:
                role = discord.utils.get(member.guild.roles, name="Trader assessment 1")
                salon = discord.utils.get(member.guild.channels, name="assessment-1") 
                first_assessment_email(discord_username_in_sheet)
                if role:
                    try:
                        await member.add_roles(role)
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot add role to {member.name}")
                        await member.send("⚠️ **System Error** - Could not assign role. Please contact admin.")
                if salon:
                    try:
                        await salon.set_permissions(member, read_messages=True, send_messages=True)
                        await salon.send(f"🎉 **WELCOME {member.mention} TO ASSESSMENT 1!** 🎯\n\nYour **MT5 credentials** have been emailed to you.\nCheck your inbox and follow the steps to set up your trading environment.\n\nGood luck --- stay focused! 💪")
                        await member.send(f"✅ **ACCESS ACTIVATED!**\nYou have been assigned to **Assessment 1**.\nUse `/help` to discover all commands.")
                    except discord.Forbidden:
                        print(f"❌ Permission denied: cannot update channel permissions for {member.name}")
                
                await notifier_interne(f"👋 **NEW MEMBER** - {member.name} joined Discord and assigned to Assessment 1")
            else:
                await member.send("⏳ **STATUS: Waiting**\nWe will notify you as soon as a spot becomes available.\nMeanwhile, use `/help` to see general information.")
                sheet.update_cell(ligne_index, 5, "waiting")
                sheet.update_cell(ligne_index, 7, "Yes")
                await notifier_interne(f"⏳ **MEMBER ON WAITLIST** - {member.name} joined Discord but is on waiting list")
        else:
            await member.send("❌ **USERNAME NOT FOUND**\nYour Discord username doesn't match any application in our database.\nContact administration.")
            await notifier_interne(f"⚠️ **MEMBER NOT FOUND** - {member.name} joined but not in database")
            print(f"❌ No candidate found for: {user_discord_name}")

    except Exception as e:
        print(f"💥 CRITICAL ONBOARDING ERROR: {e}")
        await member.send("⚠️ **System error** - Contact administration")
        await notifier_interne(f"💥 **ONBOARDING ERROR** - Issue with {member.name}: {e}")

# --- KEEP-ALIVE REPLIT ---
def ping_self():
    while True:
        try:
            requests.get("https://LCPautomation.mzaouizinab.repl.co", timeout=10)
        except:
            pass
        time.sleep(300)

ping_thread = threading.Thread(target=ping_self)
ping_thread.daemon = True
ping_thread.start()

print("🔄 Auto-ping activated!")

def run_bot():
    bot.run(TOKEN)
