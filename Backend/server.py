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
        # Attendre l'authentification
        message = recevoir_message(client_socket)
        
        if message and message.get('type') == 'AUTH':
            username = message.get('username')
            password = message.get('password')
            
            # Authentification simple (à améliorer en production)
            if username and password == 'password123':
                student_id = username
                clients_connectes[student_id] = {
                    'socket': client_socket,
                    'address': client_address,
                    'nom': username,
                    'connecte_depuis': time.time()
                }
                
                # Réponse d'authentification réussie
                reponse = {
                    'type': 'AUTH_SUCCESS',
                    'student_id': student_id,
                    'message': 'Connexion réussie'
                }
                envoyer_message(client_socket, reponse)
                log(f"✅ {student_id} authentifié avec succès")
                
                # Boucle d'écoute des messages
                while True:
                    message = recevoir_message(client_socket)
                    
                    if not message:
                        break  # Connexion fermée
                    
                    # Traiter différents types de messages
                    if message.get('type') == 'HEARTBEAT':
                        # Répondre au heartbeat
                        envoyer_message(client_socket, {'type': 'HEARTBEAT_ACK'})
                        log(f"💓 Heartbeat de {student_id}")
                    
                    elif message.get('type') == 'SCREENSHOT_DATA':
                        log(f"📸 Screenshot reçu de {student_id}")
                        # Ici on pourrait diffuser l'image vers Angular
                    
                    elif message.get('type') == 'DISCONNECT':
                        log(f"👋 {student_id} se déconnecte")
                        break
            else:
                # Authentification échouée
                reponse = {
                    'type': 'AUTH_FAILED',
                    'message': 'Identifiants invalides'
                }
                envoyer_message(client_socket, reponse)
                log(f"❌ Authentification échouée pour {username}")
    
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