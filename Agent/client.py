import socket
import json
import time
import threading
from datetime import datetime

# Configuration
SERVER_HOST = '127.0.0.1'  # localhost pour test (changez vers l'IP du serveur en production)
SERVER_PORT = 5555
USERNAME = 'eleve_01'      # Changez pour chaque PC élève
PASSWORD = 'password123'

# Socket client
client_socket = None
connecte = False

def log(message):
    """Affiche un message avec timestamp"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {message}")

def envoyer_message(message_dict):
    """Envoie un message JSON au serveur"""
    global client_socket
    try:
        # Convertir en JSON
        message_json = json.dumps(message_dict)
        # Envoyer la taille puis le message
        taille = len(message_json)
        client_socket.send(taille.to_bytes(4, byteorder='big'))
        client_socket.send(message_json.encode('utf-8'))
        return True
    except Exception as e:
        log(f"❌ Erreur envoi: {e}")
        return False

def recevoir_message():
    """Reçoit un message JSON du serveur"""
    global client_socket
    try:
        # Recevoir la taille
        taille_bytes = client_socket.recv(4)
        if not taille_bytes:
            return None
        
        taille = int.from_bytes(taille_bytes, byteorder='big')
        
        # Recevoir le message complet
        message_json = b''
        while len(message_json) < taille:
            chunk = client_socket.recv(min(taille - len(message_json), 4096))
            if not chunk:
                return None
            message_json += chunk
        
        # Décoder
        message_dict = json.loads(message_json.decode('utf-8'))
        return message_dict
    except Exception as e:
        log(f"❌ Erreur réception: {e}")
        return None

def authentification():
    """Authentifie l'agent auprès du serveur"""
    log("🔑 Envoi des identifiants...")
    
    message_auth = {
        'type': 'AUTH',
        'username': USERNAME,
        'password': PASSWORD,
        'machine_info': {
            'hostname': socket.gethostname(),
            'timestamp': time.time()
        }
    }
    
    if envoyer_message(message_auth):
        # Attendre la réponse
        reponse = recevoir_message()
        
        if reponse and reponse.get('type') == 'AUTH_SUCCESS':
            log(f"✅ Authentification réussie ! ID: {reponse.get('student_id')}")
            return True
        else:
            log(f"❌ Authentification échouée: {reponse.get('message', 'Erreur inconnue')}")
            return False
    
    return False

def envoyer_heartbeat():
    """Envoie un heartbeat toutes les 30 secondes"""
    global connecte
    
    while connecte:
        time.sleep(30)  # Attendre 30 secondes
        
        if connecte:
            message_heartbeat = {
                'type': 'HEARTBEAT',
                'timestamp': time.time()
            }
            
            if envoyer_message(message_heartbeat):
                log("💓 Heartbeat envoyé")
            else:
                log("❌ Échec envoi heartbeat")
                connecte = False
                break

def ecouter_serveur():
    """Écoute les commandes du serveur"""
    global connecte
    
    log("👂 Écoute des commandes du serveur...")
    
    while connecte:
        message = recevoir_message()
        
        if not message:
            log("❌ Connexion perdue avec le serveur")
            connecte = False
            break
        
        # Traiter les différents types de messages
        type_message = message.get('type')
        
        if type_message == 'HEARTBEAT_ACK':
            # Réponse au heartbeat, rien à faire
            pass
        
        elif type_message == 'SCREENSHOT_REQUEST':
            log("📸 Commande de capture d'écran reçue")
            # TODO: Capturer l'écran et envoyer
            # Pour le moment, on simule
            reponse = {
                'type': 'SCREENSHOT_DATA',
                'image': 'simulation_image_base64',
                'format': 'jpeg',
                'timestamp': time.time()
            }
            envoyer_message(reponse)
        
        elif type_message == 'BLOCK_INPUT':
            log("🔒 Commande de blocage clavier/souris reçue")
            # TODO: Bloquer les périphériques
            # Pour le moment, on confirme juste
            reponse = {
                'type': 'INPUT_BLOCKED',
                'status': 'success'
            }
            envoyer_message(reponse)
        
        elif type_message == 'DISCONNECT':
            log("👋 Demande de déconnexion du serveur")
            connecte = False
            break
        
        else:
            log(f"⚠️ Message inconnu: {type_message}")

def se_connecter():
    """Se connecte au serveur"""
    global client_socket, connecte
    
    tentatives = 0
    max_tentatives = 5
    
    while tentatives < max_tentatives:
        try:
            log(f"🔌 Tentative de connexion à {SERVER_HOST}:{SERVER_PORT}...")
            
            # Créer le socket
            client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            client_socket.settimeout(10)  # Timeout de 10 secondes
            
            # Se connecter
            client_socket.connect((SERVER_HOST, SERVER_PORT))
            log("✅ Connecté au serveur !")
            
            # Authentification
            if authentification():
                connecte = True
                return True
            else:
                client_socket.close()
                return False
            
        except ConnectionRefusedError:
            log(f"❌ Connexion refusée (le serveur est-il démarré ?)")
        except socket.timeout:
            log(f"❌ Timeout de connexion")
        except Exception as e:
            log(f"❌ Erreur de connexion: {e}")
        
        tentatives += 1
        if tentatives < max_tentatives:
            log(f"⏳ Nouvelle tentative dans 5 secondes... ({tentatives}/{max_tentatives})")
            time.sleep(5)
    
    log(f"❌ Échec après {max_tentatives} tentatives")
    return False

def demarrer_agent():
    """Démarre l'agent"""
    global connecte
    
    log("🚀 Démarrage de l'agent...")
    log(f"👤 Utilisateur: {USERNAME}")
    
    # Se connecter
    if se_connecter():
        # Démarrer le thread heartbeat
        thread_heartbeat = threading.Thread(target=envoyer_heartbeat, daemon=True)
        thread_heartbeat.start()
        
        # Écouter les commandes
        ecouter_serveur()
    
    # Déconnexion
    log("🔌 Déconnexion...")
    if client_socket:
        try:
            # Envoyer message de déconnexion
            envoyer_message({'type': 'DISCONNECT'})
            client_socket.close()
        except:
            pass
    
    log("👋 Agent arrêté")

if __name__ == "__main__":
    try:
        demarrer_agent()
    except KeyboardInterrupt:
        log("\n⚠️ Arrêt demandé par l'utilisateur")
        connecte = False