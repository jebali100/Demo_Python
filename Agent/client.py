import socket
import json
import time
import threading
import base64
import io
from datetime import datetime

# Imports pour capture écran avec robustesse
try:
    from mss import mss  # rapide, multi-écrans
except ImportError:
    mss = None

try:
    from PIL import Image  # manipulation d'images
except ImportError:
    Image = None

# Configuration
SERVER_HOST = '127.0.0.1'  # localhost pour test
SERVER_PORT = 5555
USERNAME = 'eleve_01'      # Changez pour chaque PC
PASSWORD = 'password123'

# Variables globales
client_socket = None
connecte = False

def log(message):
    """Affiche un message avec timestamp et écrit dans un fichier de log"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    line = f"[{timestamp}] {message}"
    try:
        print(line, flush=True)
    except Exception:
        pass
    try:
        with open("agent.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        # Ne jamais arrêter l'agent à cause du logging
        pass

def envoyer_message(message_dict):
    """Envoie un message JSON au serveur"""
    global client_socket
    try:
        message_json = json.dumps(message_dict)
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
        taille_bytes = client_socket.recv(4)
        if not taille_bytes:
            return None
        
        taille = int.from_bytes(taille_bytes, byteorder='big')
        
        message_json = b''
        while len(message_json) < taille:
            chunk = client_socket.recv(min(taille - len(message_json), 4096))
            if not chunk:
                return None
            message_json += chunk
        
        message_dict = json.loads(message_json.decode('utf-8'))
        return message_dict
    except Exception as e:
        log(f"❌ Erreur réception: {e}")
        return None

def capturer_ecran():
    """Capture l'écran et retourne l'image en base64"""
    try:
        log("📸 Capture de l'écran en cours...")

        # Méthode 1 : mss si disponible
        if mss is not None and Image is not None:
            with mss() as sct:
                monitor = sct.monitors[1]
                screenshot = sct.grab(monitor)
                img = Image.frombytes('RGB', screenshot.size, screenshot.bgra, 'raw', 'BGRX')
        else:
            # Méthode 2 : pyautogui (fallback)
            try:
                import pyautogui
                img = pyautogui.screenshot()
            except Exception as e:
                log(f"❌ Fallback pyautogui indisponible: {e}")
                return None

        # Redimension (optionnel)
        # if hasattr(Image, 'Resampling'):
        #     img.thumbnail((1280, 720), Image.Resampling.LANCZOS)

        # Compression JPEG + base64
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=70, optimize=True)
        image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

        taille_ko = len(image_base64) / 1024
        log(f"✅ Capture réussie ({taille_ko:.1f} KB)")
        return image_base64

    except Exception as e:
        log(f"❌ Erreur capture d'écran: {e}")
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
        time.sleep(30)
        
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
        
        type_message = message.get('type')
        
        if type_message == 'HEARTBEAT_ACK':
            # Réponse au heartbeat
            pass
        
        elif type_message == 'SCREENSHOT_REQUEST':
            log("📸 Demande de capture d'écran reçue")
            
            # Capturer l'écran
            image_base64 = capturer_ecran()
            
            if image_base64:
                # Envoyer l'image au serveur
                reponse = {
                    'type': 'SCREENSHOT_DATA',
                    'student_id': USERNAME,
                    'image': image_base64,
                    'format': 'jpeg',
                    'timestamp': time.time()
                }
                
                if envoyer_message(reponse):
                    log("✅ Screenshot envoyé au serveur")
                else:
                    log("❌ Échec envoi screenshot")
            else:
                # Envoyer erreur
                erreur = {
                    'type': 'SCREENSHOT_FAILED',
                    'student_id': USERNAME,
                    'error': 'Impossible de capturer l\'écran'
                }
                envoyer_message(erreur)
        
        elif type_message == 'BLOCK_INPUT':
            log("🔒 Commande de blocage clavier/souris reçue")
            # TODO: Implémenter le blocage (prochaine étape)
            reponse = {
                'type': 'INPUT_BLOCKED',
                'status': 'success',
                'message': 'Blocage non encore implémenté'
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
            
            client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            client_socket.settimeout(10)
            
            client_socket.connect((SERVER_HOST, SERVER_PORT))
            log("✅ Connecté au serveur !")
            
            approval_req = {
                'type': 'APPROVAL_REQUEST',
                'username': USERNAME,
                'machine_info': {
                    'hostname': socket.gethostname(),
                    'timestamp': time.time()
                }
            }
            envoyer_message(approval_req)
            try:
                client_socket.settimeout(120)
            except Exception:
                pass
            decision = None
            while True:
                msg = recevoir_message()
                if not msg:
                    break
                t = msg.get('type')
                if t == 'APPROVAL_PENDING':
                    continue
                if t == 'APPROVAL_DECISION':
                    decision = msg.get('approved')
                    break
            if not decision:
                log("❌ Approbation refusée ou expirée")
                client_socket.close()
                return False
            if authentification():
                # Désactiver le timeout pour l'écoute continue
                try:
                    client_socket.settimeout(None)
                except Exception:
                    pass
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
