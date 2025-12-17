from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict
import threading
import time

# Import du serveur socket
from server import clients_connectes, envoyer_message, get_last_screenshot, pending_approvals

app = FastAPI(title="API Supervision TP")

# Configuration CORS pour Angular
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:4200",  # Angular
        "http://localhost:8001"   # Pour la doc FastAPI
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ========== MODÈLES PYDANTIC ==========

class LoginRequest(BaseModel):
    username: str
    password: str

class LoginResponse(BaseModel):
    token: str
    username: str
    role: str

class StudentInfo(BaseModel):
    id: str
    nom: str
    connected: bool
    address: Optional[str] = None
    last_heartbeat: Optional[float] = None

class ScreenshotRequest(BaseModel):
    student_id: str
    quality: Optional[str] = "medium"

class BlockRequest(BaseModel):
    student_id: str
    duration: Optional[int] = 300  # 5 minutes par défaut

# ========== ENDPOINTS ==========

@app.get("/")
async def root():
    """Endpoint racine"""
    return {
        "message": "API Supervision TP",
        "version": "1.0",
        "endpoints": [
            "/api/auth/login",
            "/api/students",
            "/api/students/screenshot",
            "/api/control/block"
        ]
    }

@app.post("/api/auth/login", response_model=LoginResponse)
async def login(credentials: LoginRequest):
    """Authentification enseignant"""
    # Authentification simple (à améliorer en production)
    if credentials.username == "enseignant" and credentials.password == "password123":
        return LoginResponse(
            token="fake-jwt-token-12345",
            username=credentials.username,
            role="teacher"
        )
    else:
        raise HTTPException(status_code=401, detail="Identifiants invalides")

@app.get("/api/students", response_model=List[StudentInfo])
async def get_students():
    """Récupère la liste des élèves connectés"""
    students = []
    
    for student_id, client_info in clients_connectes.items():
        students.append(StudentInfo(
            id=student_id,
            nom=client_info.get('nom', student_id),
            connected=True,
            address=f"{client_info['address'][0]}:{client_info['address'][1]}",
            last_heartbeat=time.time()
        ))
    
    return students

@app.post("/api/students/screenshot")
async def request_screenshot(request: ScreenshotRequest):
    """Demande une capture d'écran à un élève"""
    student_id = request.student_id
    
    # Vérifier si l'élève est connecté
    if student_id not in clients_connectes:
        raise HTTPException(status_code=404, detail=f"Élève {student_id} non connecté")
    
    # Récupérer le socket de l'élève
    client_info = clients_connectes[student_id]
    client_socket = client_info['socket']
    
    # Envoyer la demande de screenshot
    message = {
        'type': 'SCREENSHOT_REQUEST',
        'quality': request.quality,
        'timestamp': time.time()
    }
    
    success = envoyer_message(client_socket, message)
    
    if success:
        # Attendre la réponse (avec timeout)
        # Pour l'instant, on retourne immédiatement
        # Dans une vraie implémentation, utiliser WebSocket ou polling
        return {
            "status": "requested",
            "message": f"Demande de screenshot envoyée à {student_id}",
            "student_id": student_id
        }
    else:
        raise HTTPException(status_code=500, detail="Échec de l'envoi de la commande")

# Le stockage des screenshots est géré par server.py

@app.get("/api/students/{student_id}/screenshot")
async def get_screenshot(student_id: str):
    """Récupère le dernier screenshot d'un élève"""
    image_data = get_last_screenshot(student_id)
    if not image_data:
        raise HTTPException(status_code=404, detail="Aucun screenshot disponible")
    return {
        "student_id": student_id,
        "image": image_data,
        "timestamp": time.time()
    }

@app.get("/api/approvals")
async def get_approvals():
    items = []
    for sid, info in pending_approvals.items():
        addr = info.get('address')
        items.append({
            "id": sid,
            "nom": info.get('nom', sid),
            "address": f"{addr[0]}:{addr[1]}" if addr else None,
            "requested_at": info.get('requested_at')
        })
    return items

@app.post("/api/approvals/{student_id}/approve")
async def approve_student(student_id: str):
    info = pending_approvals.get(student_id)
    if not info:
        raise HTTPException(status_code=404, detail="Demande introuvable")
    info['approved'] = True
    envoyer_message(info['socket'], {
        'type': 'APPROVAL_DECISION',
        'approved': True,
        'timestamp': time.time()
    })
    return {"status": "approved", "student_id": student_id}

@app.post("/api/approvals/{student_id}/reject")
async def reject_student(student_id: str):
    info = pending_approvals.get(student_id)
    if not info:
        raise HTTPException(status_code=404, detail="Demande introuvable")
    envoyer_message(info['socket'], {
        'type': 'APPROVAL_DECISION',
        'approved': False,
        'timestamp': time.time()
    })
    try:
        info['socket'].close()
    except Exception:
        pass
    del pending_approvals[student_id]
    return {"status": "rejected", "student_id": student_id}

@app.post("/api/control/block")
async def block_input(request: BlockRequest):
    """Bloque le clavier et la souris d'un élève"""
    student_id = request.student_id
    
    if student_id not in clients_connectes:
        raise HTTPException(status_code=404, detail=f"Élève {student_id} non connecté")
    
    client_socket = clients_connectes[student_id]['socket']
    
    message = {
        'type': 'BLOCK_INPUT',
        'devices': ['keyboard', 'mouse'],
        'duration': request.duration,
        'timestamp': time.time()
    }
    
    success = envoyer_message(client_socket, message)
    
    if success:
        return {
            "status": "success",
            "message": f"Commande de blocage envoyée à {student_id}"
        }
    else:
        raise HTTPException(status_code=500, detail="Échec de l'envoi de la commande")

@app.post("/api/control/unblock/{student_id}")
async def unblock_input(student_id: str):
    """Débloque le clavier et la souris d'un élève"""
    if student_id not in clients_connectes:
        raise HTTPException(status_code=404, detail=f"Élève {student_id} non connecté")
    
    client_socket = clients_connectes[student_id]['socket']
    
    message = {
        'type': 'UNBLOCK_INPUT',
        'timestamp': time.time()
    }
    
    success = envoyer_message(client_socket, message)
    
    if success:
        return {
            "status": "success",
            "message": f"Commande de déblocage envoyée à {student_id}"
        }
    else:
        raise HTTPException(status_code=500, detail="Échec de l'envoi de la commande")

@app.get("/api/stats")
async def get_stats():
    """Récupère les statistiques du système"""
    return {
        "total_students": len(clients_connectes),
        "connected_students": len(clients_connectes),
        "server_uptime": "N/A",  # À implémenter
        "total_screenshots": len(clients_connectes)  # approximatif
    }

# ========== DÉMARRAGE ==========

if __name__ == "__main__":
    import uvicorn
    
    # Démarrer le serveur socket dans un thread séparé
    from server import demarrer_serveur
    thread_socket = threading.Thread(target=demarrer_serveur, daemon=True)
    thread_socket.start()
    
    print("🚀 Démarrage de l'API FastAPI...")
    print("📡 Serveur Socket démarré en arrière-plan")
    print("🌐 API disponible sur http://localhost:8001")
    print("📖 Documentation: http://localhost:8001/docs")
    
    # Démarrer FastAPI sur le port 8001
    uvicorn.run(app, host="0.0.0.0", port=8001)
