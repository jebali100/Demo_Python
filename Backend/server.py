import socket
import threading
import json
import time
from datetime import datetime

# Configuration du serveur
HOST = '0.0.0.0'  # Écoute sur toutes les interfaces
PORT = 5555       # Port pour les agents

# Dictionnaire pour stocker les clients connectés
clients_connectes = {}

# Stockage des derniers screenshots par élève
last_screenshots = {}
pending_approvals = {}

def log(message):
    """Affiche un message avec timestamp"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {message}")

def envoyer_message(client_socket, message_dict):
    """Envoie un message JSON au client"""
    try:
        # Convertir le dictionnaire en JSON
        message_json = json.dumps(message_dict)
        # Envoyer la taille du message (4 bytes) puis le message
        taille = len(message_json)
        client_socket.send(taille.to_bytes(4, byteorder='big'))
        client_socket.send(message_json.encode('utf-8'))
        return True
    except Exception as e:
        log(f"❌ Erreur envoi message: {e}")
        return False

# Fonction pour l'API
def get_last_screenshot(student_id):
    """Récupère le dernier screenshot d'un élève (utilisé par l'API)"""
    return last_screenshots.get(student_id)

def recevoir_message(client_socket):
    """Reçoit un message JSON du client"""
    try:
        # Recevoir la taille du message (4 bytes)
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
        
        # Décoder le JSON
        message_dict = json.loads(message_json.decode('utf-8'))
        return message_dict
    except Exception as e:
        log(f"❌ Erreur réception message: {e}")
        return None

def gerer_client(client_socket, client_address):
    """Gère la communication avec un client"""
    log(f"🔌 Nouvelle connexion depuis {client_address}")
    
    student_id = None
    
    try:
        # Attendre premier message
        message = recevoir_message(client_socket)
        
        if message and message.get('type') == 'APPROVAL_REQUEST':
            username = message.get('username')
            if username:
                pending_approvals[username] = {
                    'socket': client_socket,
                    'address': client_address,
                    'nom': username,
                    'requested_at': time.time(),
                    'approved': False
                }
                envoyer_message(client_socket, {'type': 'APPROVAL_PENDING'})
                log(f"📝 Demande d'approbation reçue de {username}")
        elif message and message.get('type') == 'AUTH':
            username = message.get('username')
            password = message.get('password')
            if username and password == 'password123':
                approved = True
                if username in pending_approvals:
                    approved = pending_approvals[username].get('approved', False)
                if not approved:
                    envoyer_message(client_socket, {'type': 'AUTH_FAILED', 'message': 'Approbation requise'})
                    log(f"❌ Auth refusée (approbation manquante) pour {username}")
                    return
                student_id = username
                clients_connectes[student_id] = {
                    'socket': client_socket,
                    'address': client_address,
                    'nom': username,
                    'connecte_depuis': time.time()
                }
                if username in pending_approvals:
                    del pending_approvals[username]
                reponse = {'type': 'AUTH_SUCCESS', 'student_id': student_id, 'message': 'Connexion réussie'}
                envoyer_message(client_socket, reponse)
                log(f"✅ {student_id} authentifié avec succès")
            else:
                envoyer_message(client_socket, {'type': 'AUTH_FAILED', 'message': 'Identifiants invalides'})
                log(f"❌ Authentification échouée pour {username}")
                return
        else:
            log("⚠️ Message initial invalide")
            return
        
        while True:
            message = recevoir_message(client_socket)
            if not message:
                break
            if message.get('type') == 'AUTH':
                username = message.get('username')
                password = message.get('password')
                if username and password == 'password123':
                    approved = True
                    if username in pending_approvals:
                        approved = pending_approvals[username].get('approved', False)
                    if not approved:
                        envoyer_message(client_socket, {'type': 'AUTH_FAILED', 'message': 'Approbation requise'})
                        log(f"❌ Auth refusée (approbation manquante) pour {username}")
                        continue
                    student_id = username
                    clients_connectes[student_id] = {
                        'socket': client_socket,
                        'address': client_address,
                        'nom': username,
                        'connecte_depuis': time.time()
                    }
                    if username in pending_approvals:
                        del pending_approvals[username]
                    envoyer_message(client_socket, {'type': 'AUTH_SUCCESS', 'student_id': student_id, 'message': 'Connexion réussie'})
                    log(f"✅ {student_id} authentifié avec succès")
                    continue
                else:
                    envoyer_message(client_socket, {'type': 'AUTH_FAILED', 'message': 'Identifiants invalides'})
                    log(f"❌ Authentification échouée pour {username}")
                    continue
            if message.get('type') == 'HEARTBEAT':
                envoyer_message(client_socket, {'type': 'HEARTBEAT_ACK'})
                if student_id:
                    log(f"💓 Heartbeat de {student_id}")
            elif message.get('type') == 'SCREENSHOT_DATA':
                if student_id:
                    log(f"📸 Screenshot reçu de {student_id}")
                    image_data = message.get('image')
                    if image_data:
                        last_screenshots[student_id] = image_data
                    else:
                        log("⚠️ Screenshot sans image")
            elif message.get('type') == 'DISCONNECT':
                if student_id:
                    log(f"👋 {student_id} se déconnecte")
                break
    
    except Exception as e:
        log(f"❌ Erreur avec {student_id or client_address}: {e}")
    
    finally:
        # Nettoyer la connexion
        if student_id and student_id in clients_connectes:
            del clients_connectes[student_id]
            log(f"🔌 {student_id} déconnecté")
        client_socket.close()

def demarrer_serveur():
    """Démarre le serveur socket"""
    # Créer le socket serveur
    serveur = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    serveur.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    
    try:
        # Bind et écoute
        serveur.bind((HOST, PORT))
        serveur.listen(50)  # Max 50 connexions en attente
        
        log(f"🚀 Serveur démarré sur {HOST}:{PORT}")
        log(f"📡 En attente de connexions d'agents...")
        
        while True:
            # Accepter les nouvelles connexions
            client_socket, client_address = serveur.accept()
            
            # Créer un thread pour gérer ce client
            thread = threading.Thread(
                target=gerer_client,
                args=(client_socket, client_address),
                daemon=True
            )
            thread.start()
            
    except KeyboardInterrupt:
        log("\n⚠️ Arrêt du serveur...")
    except Exception as e:
        log(f"❌ Erreur serveur: {e}")
    finally:
        serveur.close()
        log("🛑 Serveur fermé")

def afficher_clients():
    """Affiche les clients connectés (thread séparé)"""
    while True:
        time.sleep(10)
        if clients_connectes:
            log(f"👥 Clients connectés: {', '.join(clients_connectes.keys())}")
        else:
            log("👥 Aucun client connecté")

if __name__ == "__main__":
    # Démarrer le thread d'affichage des clients
    thread_affichage = threading.Thread(target=afficher_clients, daemon=True)
    thread_affichage.start()
    
    # Démarrer le serveur
    demarrer_serveur()
