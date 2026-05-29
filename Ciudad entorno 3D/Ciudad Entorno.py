"""
Ciudad 3D — Fusión v4
=====================
Mundo de 5 islas temáticas (cd2.py) + gestos avanzados con cámara orbital,
proyectiles, HUD, estrellas/luna y niebla (importsys.py).

GESTOS:
  ✋  Mano abierta  (4+ dedos) → ROTAR cámara orbital (yaw + pitch)
  ☝️   Solo índice              → PANEO del punto objetivo
  🤜  Puño cerrado              → ZOOM según posición Y de la mano
  🤞  Índice + pulgar (pistola) → DISPARO con proyectil y explosión

TECLADO:
  W / ↑   → avanzar  (mueve el objetivo hacia adelante)
  S / ↓   → retroceder
  A / ←   → girar izquierda  (yaw)
  D / →   → girar derecha
  R       → resetear cámara
  ESC / Q → salir
"""

import os, sys, math, threading, time, random
import urllib.request, ssl
import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mp_tasks
from mediapipe.tasks.python import vision
from OpenGL.GL import *
from OpenGL.GLU import *
from OpenGL.GLUT import *

# ─────────────────────────────────────────────────────────────────────────────
# DESCARGA DEL MODELO MEDIAPIPE
# ─────────────────────────────────────────────────────────────────────────────
MODEL_PATH = "hand_landmarker.task"
MODEL_URL  = ("https://storage.googleapis.com/mediapipe-models/"
              "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task")

if not os.path.exists(MODEL_PATH):
    print("[MediaPipe] Descargando modelo (~8 MB)...")
    try:
        ssl._create_default_https_context = ssl._create_unverified_context
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
        print("[MediaPipe] Descarga completa.")
    except Exception as e:
        print(f"[MediaPipe] Error en la descarga: {e}")

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG GLOBAL
# ─────────────────────────────────────────────────────────────────────────────
WIN_W, WIN_H = 1280, 720
TITLE        = b"Ciudad 3D Fusion v4 - Islas + Gestos + Disparos"

t_start = time.time()
def get_t(): return time.time() - t_start

# ─────────────────────────────────────────────────────────────────────────────
# ESTADO DE CÁMARA ORBITAL (thread-safe)
# ─────────────────────────────────────────────────────────────────────────────
cam_lock = threading.Lock()
cam = {
    "yaw":          0.0,    # grados
    "pitch":        28.0,   # grados  (5..75)
    "dist":         35.0,   # unidades (10..70)
    "target_x":     0.0,
    "target_y":     2.0,
    "target_z":     0.0,
    "hand_detected": False,
    "gesture":      "none",  # "open"|"index"|"gun"|"fist"|"none"
    "finger_x":     0.5,
    "finger_y":     0.5,
    "shoot_trigger": False,
}

def get_eye_pos():
    with cam_lock:
        yr = math.radians(cam["yaw"])
        pr = math.radians(cam["pitch"])
        d  = cam["dist"]
        tx, ty, tz = cam["target_x"], cam["target_y"], cam["target_z"]
    ex = tx + d * math.cos(pr) * math.sin(yr)
    ey = ty + d * math.sin(pr)
    ez = tz + d * math.cos(pr) * math.cos(yr)
    return ex, ey, ez, tx, ty, tz

# ─────────────────────────────────────────────────────────────────────────────
# PROYECTILES Y EXPLOSIONES
# ─────────────────────────────────────────────────────────────────────────────
proj_lock   = threading.Lock()
projectiles = []
explosions  = []

PROJ_SPEED = 30.0
PROJ_LIFE  =  3.5
EXPL_LIFE  =  1.2

random.seed(0)

def spawn_projectile():
    ex, ey, ez, tx, ty, tz = get_eye_pos()
    dx, dy, dz = tx - ex, ty - ey, tz - ez
    ln = math.sqrt(dx*dx + dy*dy + dz*dz) or 1.0
    dx, dy, dz = dx/ln, dy/ln, dz/ln
    with proj_lock:
        projectiles.append({
            "x": ex, "y": ey + 0.3, "z": ez,
            "vx": dx * PROJ_SPEED, "vy": dy * PROJ_SPEED, "vz": dz * PROJ_SPEED,
            "born": get_t(),
        })

def spawn_explosion(x, y, z):
    parts = []
    for _ in range(60):
        ah = random.uniform(0, 2*math.pi)
        av = random.uniform(-math.pi/2, math.pi/2)
        sp = random.uniform(0.5, 3.5)
        parts.append({
            "dx": sp * math.cos(av) * math.cos(ah),
            "dy": sp * math.sin(av) + random.uniform(0.5, 2.0),
            "dz": sp * math.cos(av) * math.sin(ah),
            "color": (random.uniform(0.8,1.0), random.uniform(0.2,0.6), 0.0),
        })
    with proj_lock:
        explosions.append({"x": x, "y": y, "z": z, "born": get_t(), "particles": parts})

def update_projectiles(dt):
    t = get_t()
    with proj_lock:
        alive = []
        for p in projectiles:
            age = t - p["born"]
            if age > PROJ_LIFE:
                spawn_explosion(p["x"], p["y"], p["z"]); continue
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["z"] += p["vz"] * dt
            if p["y"] <= 0.2:
                spawn_explosion(p["x"], 0.3, p["z"]); continue
            alive.append(p)
        projectiles[:] = alive
        explosions[:] = [e for e in explosions if t - e["born"] < EXPL_LIFE]

def draw_projectiles():
    t = get_t()
    glDisable(GL_LIGHTING)
    with proj_lock:
        for p in projectiles:
            glPushMatrix(); glTranslatef(p["x"], p["y"], p["z"])
            glColor3f(1.0, 0.8, 0.1); glutSolidSphere(0.2, 8, 6)
            glPopMatrix()
        for e in explosions:
            age = t - e["born"]; frac = age / EXPL_LIFE
            alpha = max(0.0, 1.0 - frac)
            for part in e["particles"]:
                sc = 1.0 + frac * 2.5
                r, g, b = part["color"]
                glColor4f(r, g*(1-frac), b, alpha)
                glPushMatrix()
                glTranslatef(e["x"] + part["dx"]*sc, e["y"] + part["dy"]*sc, e["z"] + part["dz"]*sc)
                glutSolidSphere(0.12 * (1.0 - frac*0.7), 5, 4)
                glPopMatrix()
    glEnable(GL_LIGHTING)

# ─────────────────────────────────────────────────────────────────────────────
# PRIMITIVAS DE DIBUJO (de cd2.py)
# ─────────────────────────────────────────────────────────────────────────────
def normal_tri(v1, v2, v3):
    ux,uy,uz = v2[0]-v1[0], v2[1]-v1[1], v2[2]-v1[2]
    vx,vy,vz = v3[0]-v1[0], v3[1]-v1[1], v3[2]-v1[2]
    nx,ny,nz = uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx
    l = math.sqrt(nx*nx+ny*ny+nz*nz)
    if l < 1e-8: return (0,1,0)
    return (nx/l, ny/l, nz/l)

def draw_rectangulo(lado1, lado2, color):
    glBegin(GL_QUADS); glColor3f(*color); glNormal3f(0,1,0)
    glVertex3f(-lado1,0, lado2); glVertex3f(lado1,0, lado2)
    glVertex3f(lado1,0,-lado2); glVertex3f(-lado1,0,-lado2)
    glEnd()

def draw_cube(alto, ancho, largo, color1, color2, color3):
    a, l = ancho/2, largo/2
    glBegin(GL_QUADS)
    glColor3f(*color1)
    glNormal3f(0,0,1);  glVertex3f(-a,0,l);glVertex3f(a,0,l);glVertex3f(a,alto,l);glVertex3f(-a,alto,l)
    glNormal3f(0,0,-1); glVertex3f(-a,0,-l);glVertex3f(a,0,-l);glVertex3f(a,alto,-l);glVertex3f(-a,alto,-l)
    glNormal3f(-1,0,0); glVertex3f(-a,0,-l);glVertex3f(-a,0,l);glVertex3f(-a,alto,l);glVertex3f(-a,alto,-l)
    glNormal3f(1,0,0);  glVertex3f(a,0,-l);glVertex3f(a,0,l);glVertex3f(a,alto,l);glVertex3f(a,alto,-l)
    glColor3f(*color2); glNormal3f(0,1,0);  glVertex3f(-a,alto,-l);glVertex3f(a,alto,-l);glVertex3f(a,alto,l);glVertex3f(-a,alto,l)
    glColor3f(*color3); glNormal3f(0,-1,0); glVertex3f(-a,0,-l);glVertex3f(a,0,-l);glVertex3f(a,0,l);glVertex3f(-a,0,l)
    glEnd()

def draw_piramide(alto, ancho, largo, altura, color):
    glBegin(GL_TRIANGLES); glColor3f(*color)
    a,l = ancho/2, largo/2; cima = (0, alto+altura, 0)
    caras = [((-a,altura,l),(a,altura,l)),((a,altura,-l),(-a,altura,-l)),((-a,altura,-l),(-a,altura,l)),((a,altura,l),(a,altura,-l))]
    for v1,v2 in caras:
        glNormal3f(*normal_tri(v1,v2,cima)); glVertex3f(*v1); glVertex3f(*v2); glVertex3f(*cima)
    glEnd()

def draw_sphere(radius, color=(1,1,1)):
    glColor3f(*color); q=gluNewQuadric(); gluQuadricNormals(q,GLU_SMOOTH); gluSphere(q,radius,16,16); gluDeleteQuadric(q)

def draw_cilindro_tapado(ang_in, ang_fin, radius, largo, color):
    glBegin(GL_TRIANGLE_STRIP)
    for i in range(ang_in, ang_fin+1, 10):
        x1,y1 = math.cos(math.radians(i)), math.sin(math.radians(i))
        glColor3f(*color); glNormal3f(x1,y1,0)
        glVertex3f(x1*radius,y1*radius,0); glVertex3f(x1*radius,y1*radius,largo)
    glEnd()
    glBegin(GL_TRIANGLE_FAN); glColor3f(*color); glNormal3f(0,0,-1); glVertex3f(0,0,0)
    for i in range(ang_in,ang_fin+1,10): glVertex3f(math.cos(math.radians(i))*radius,math.sin(math.radians(i))*radius,0)
    glEnd()
    glBegin(GL_TRIANGLE_FAN); glColor3f(*color); glNormal3f(0,0,1); glVertex3f(0,0,largo)
    for i in range(ang_fin,ang_in-1,-10): glVertex3f(math.cos(math.radians(i))*radius,math.sin(math.radians(i))*radius,largo)
    glEnd()

def mover_en_circulo(fn, radio, ang, base, voltear, altura=0.0):
    theta = ang + base
    x,z = radio*math.cos(theta), radio*math.sin(theta)
    glPushMatrix(); glTranslatef(x,altura,z); glRotatef(math.degrees(-theta)+voltear,0,1,0)
    fn(); glPopMatrix()

# ─────────────────────────────────────────────────────────────────────────────
# OBJETOS DEL MUNDO (de cd2.py — completo)
# ─────────────────────────────────────────────────────────────────────────────
def draw_flor(color_petalo, color_centro):
    glPushMatrix(); glTranslate(0,0.2,0)
    glPushMatrix(); glRotate(90,1,0,0); draw_cilindro_tapado(0,360,0.03,0.2,(0.2,0.8,0.2)); glPopMatrix()
    draw_sphere(0.08,color_centro)
    for i in range(5):
        glPushMatrix(); glRotate(i*72,0,1,0); glTranslate(0.12,0,0); draw_sphere(0.08,color_petalo); glPopMatrix()
    glPopMatrix()

def draw_hongo(color_sombrero):
    glPushMatrix()
    glPushMatrix(); glRotate(270,1,0,0); draw_cilindro_tapado(0,360,0.1,0.3,(0.9,0.9,0.8)); glPopMatrix()
    glTranslate(0,0.3,0); draw_sphere(0.25,color_sombrero)
    glPopMatrix()

def draw_arbusto():
    glPushMatrix()
    glTranslate(0,0.4,0); draw_sphere(0.5,(0.2,0.6,0.2))
    glTranslate(0.2,-0.1,0.2); draw_sphere(0.3,(0.15,0.55,0.15))
    glTranslate(-0.4,-0.1,-0.2); draw_sphere(0.35,(0.25,0.65,0.25))
    glPopMatrix()

def draw_palmera():
    glPushMatrix(); glRotate(260,1,0,0); draw_cilindro_tapado(0,360,0.15,1.5,(0.6,0.4,0.2)); glPopMatrix()
    glPushMatrix(); glTranslate(0,1.4,0)
    for i in range(4): glRotate(90,0,1,0); draw_piramide(0.1,1.5,0.5,0,(0.4,0.9,0.2))
    glTranslate(0.2,-0.1,0.2); draw_sphere(0.15,(0.8,0.5,0.2))
    glTranslate(-0.4,0,-0.2); draw_sphere(0.15,(0.8,0.5,0.2))
    glPopMatrix()

def draw_arbol_manzanas():
    glPushMatrix(); glRotate(270,1,0,0); draw_cilindro_tapado(0,360,0.2,1.5,(0.45,0.28,0.15)); glPopMatrix()
    glPushMatrix(); glTranslate(0,1.4,0); draw_sphere(0.8,(0.2,0.8,0.3)); glTranslate(0,0.5,0); draw_sphere(0.6,(0.3,0.9,0.3)); glPopMatrix()
    for fx,fy,fz in [(0.6,1.4,0.5),(-0.5,1.6,0.6),(0.2,1.3,-0.7)]:
        glPushMatrix(); glTranslate(fx,fy,fz); draw_sphere(0.15,(0.9,0.1,0.1)); glPopMatrix()

def draw_casa_colorida(color_pared, color_techo):
    glPushMatrix()
    draw_cilindro_tapado(0,360,1.2,1.2,color_pared)
    glTranslate(0,1.2,0); draw_piramide(1.5,2.5,2.5,0,color_techo)
    glTranslate(0,-0.8,1.2); glRotate(90,1,0,0); draw_rectangulo(0.3,0.5,(0.4,0.2,0.1))
    glPopMatrix()

def draw_casa_zen(color_pared, color_techo):
    glPushMatrix()
    draw_cube(1.2,2.2,2.0,color_pared,color_pared,color_pared)
    glTranslate(0,1.2,0); draw_cube(0.2,2.6,2.4,color_techo,color_techo,color_techo)
    glTranslate(0,0.2,0); draw_piramide(1.0,2.2,2.0,0,color_techo)
    glTranslate(0,-1.0,1.01); glRotate(90,1,0,0); draw_rectangulo(0.4,0.5,(0.9,0.9,0.8))
    glTranslate(0,0,-0.01); draw_rectangulo(0.45,0.55,(0.3,0.2,0.1))
    glPopMatrix()

def draw_cerca():
    glPushMatrix()
    for i in range(-2,3):
        glPushMatrix(); glTranslate(i*0.6,0.3,0); draw_cube(0.6,0.15,0.1,(0.5,0.3,0.1),(0.6,0.4,0.2),(0.4,0.2,0.1)); glPopMatrix()
    glTranslate(0,0.4,0); draw_cube(0.1,3.0,0.15,(0.5,0.3,0.1),(0.6,0.4,0.2),(0.4,0.2,0.1))
    glPopMatrix()

def draw_reloj_animado(t):
    glColor3f(0.9,0.9,0.9); q=gluNewQuadric(); gluDisk(q,0,0.8,32,1)
    glPushMatrix(); glRotatef(-t*20,0,0,1); glLineWidth(4); glBegin(GL_LINES); glColor3f(0,0,0); glVertex3f(0,0,0.01); glVertex3f(0,0.4,0.01); glEnd(); glPopMatrix()
    glPushMatrix(); glRotatef(-t*150,0,0,1); glLineWidth(2); glBegin(GL_LINES); glColor3f(0.2,0.2,0.2); glVertex3f(0,0,0.02); glVertex3f(0,0.6,0.02); glEnd(); glPopMatrix()

def draw_edificio_reloj(t):
    draw_cube(8,4,4,(0.8,0.7,0.6),(0.8,0.7,0.6),(0.8,0.7,0.6))
    for fila in range(1,4):
        for col in [-1,1]:
            glPushMatrix(); glTranslatef(col*0.8,fila*1.8,2.01); draw_cube(1,0.8,0.01,(0.2,0.6,0.9),(0.2,0.6,0.9),(0.2,0.6,0.9)); glPopMatrix()
    glPushMatrix(); glTranslatef(0,8,0); draw_cube(2.5,3,3,(0.6,0.2,0.2),(0.6,0.2,0.2),(0.6,0.2,0.2)); glPopMatrix()
    glPushMatrix(); glTranslatef(0,1.25,2.01); draw_reloj_animado(t); glPopMatrix()

def draw_faro():
    glPushMatrix(); glRotate(270,1,0,0)
    draw_cilindro_tapado(0,360,1.0,1.5,(0.9,0.9,0.9))
    glTranslate(0,0,1.5); draw_cilindro_tapado(0,360,0.9,1.5,(0.8,0.2,0.2))
    glTranslate(0,0,1.5); draw_cilindro_tapado(0,360,0.8,1.0,(0.9,0.9,0.9))
    glPopMatrix()
    glPushMatrix(); glTranslate(0,4.2,0); draw_sphere(0.5,(1.0,1.0,0.5)); draw_piramide(1.0,1.5,1.5,0.3,(0.2,0.2,0.2)); glPopMatrix()

def draw_puente_ac():
    glPushMatrix()
    for i in range(-3,4):
        glPushMatrix(); altura=0.5-abs(i)*0.15; glTranslate(i*0.8,altura,0)
        draw_cube(0.2,0.8,3.5,(0.6,0.3,0.1),(0.7,0.4,0.2),(0.5,0.2,0.1))
        glTranslate(0,0.3,1.6); draw_cube(0.4,0.2,0.2,(0.5,0.2,0.1),(0.5,0.2,0.1),(0.5,0.2,0.1))
        glTranslate(0,0,-3.2); draw_cube(0.4,0.2,0.2,(0.5,0.2,0.1),(0.5,0.2,0.1),(0.5,0.2,0.1))
        glPopMatrix()
    glPopMatrix()

def draw_fuente_ac(t):
    glPushMatrix()
    glRotate(270,1,0,0)
    draw_cilindro_tapado(0,360,2.5,0.3,(0.7,0.7,0.7))
    glTranslate(0,0,0.3); draw_cilindro_tapado(0,360,2.2,0.1,(0.1,0.7,0.9))
    glTranslate(0,0,0.1); draw_cilindro_tapado(0,360,0.6,1.0,(0.8,0.8,0.8))
    glTranslate(0,0,1.0); draw_cilindro_tapado(0,360,1.2,0.2,(0.7,0.7,0.7))
    glTranslate(0,0,0.2); draw_cilindro_tapado(0,360,1.0,0.1,(0.1,0.7,0.9))
    glPopMatrix()
    glPushMatrix(); glTranslate(0,2.0,0); h=abs(math.sin(t*8))*0.4; draw_sphere(0.3+h,(0.8,0.9,1.0)); glPopMatrix()

def draw_tienda_campana(color_tela):
    glPushMatrix()
    glBegin(GL_TRIANGLES); glColor3f(*color_tela)
    glNormal3f(0,0,1);  glVertex3f(-1.5,0,1.5); glVertex3f(1.5,0,1.5); glVertex3f(0,2.0,1.5)
    glNormal3f(0,0,-1); glVertex3f(-1.5,0,-1.5); glVertex3f(1.5,0,-1.5); glVertex3f(0,2.0,-1.5)
    glEnd()
    glBegin(GL_QUADS); glColor3f(color_tela[0]*0.9,color_tela[1]*0.9,color_tela[2]*0.9)
    glNormal3f(-1,1,0); glVertex3f(-1.5,0,1.5); glVertex3f(-1.5,0,-1.5); glVertex3f(0,2.0,-1.5); glVertex3f(0,2.0,1.5)
    glNormal3f(1,1,0);  glVertex3f(1.5,0,1.5); glVertex3f(1.5,0,-1.5); glVertex3f(0,2.0,-1.5); glVertex3f(0,2.0,1.5)
    glEnd()
    glTranslate(0,0,1.51); draw_rectangulo(0.4,0.01,(0.1,0.1,0.1))
    glPopMatrix()

def draw_tronco_asiento():
    glPushMatrix(); glRotate(90,0,1,0); draw_cilindro_tapado(0,360,0.3,1.5,(0.45,0.28,0.15)); glPopMatrix()

def draw_huerto():
    glPushMatrix()
    glTranslate(0,0.02,0); draw_rectangulo(2.0,2.0,(0.4,0.2,0.1))
    for x in [-1.0,0,1.0]:
        for z in [-1.0,0,1.0]:
            glPushMatrix(); glTranslate(x,0.2,z); draw_sphere(0.25,(0.9,0.5,0.1))
            glTranslate(0,0.2,0); draw_cilindro_tapado(0,360,0.05,0.2,(0.2,0.6,0.2)); glPopMatrix()
    glPopMatrix()

def draw_sombrilla():
    glPushMatrix()
    glRotate(270,1,0,0); draw_cilindro_tapado(0,360,0.05,2.0,(0.8,0.8,0.8)); glRotate(-270,1,0,0)
    glTranslate(0,2.0,0)
    for i in range(8):
        color=(0.9,0.2,0.2) if i%2==0 else (0.9,0.9,0.9)
        glPushMatrix(); glRotate(i*45,0,1,0); draw_piramide(0.5,1.5,1.5,0,color); glPopMatrix()
    glPopMatrix()

def draw_toalla_playa():
    glPushMatrix(); glTranslate(0,0.03,0)
    for i in range(5):
        color=(0.9,0.4,0.6) if i%2==0 else (0.9,0.9,0.9)
        glPushMatrix(); glTranslate(0,0,i*0.4-0.8); draw_cube(0.02,1.2,0.4,color,color,color); glPopMatrix()
    glPopMatrix()

def draw_comida_mercado():
    glPushMatrix()
    glTranslate(-0.3,0.9,0); draw_sphere(0.1,(0.9,0.1,0.1))
    glTranslate(0.3,0,0.2);  draw_sphere(0.1,(0.2,0.8,0.2))
    glTranslate(0.2,0,-0.2); draw_sphere(0.08,(0.9,0.5,0.1))
    glPopMatrix()

def draw_puesto_mercado(color_toldo):
    glPushMatrix()
    glTranslate(0,0.8,0); draw_cube(0.1,2.0,1.0,(0.5,0.3,0.1),(0.5,0.3,0.1),(0.5,0.3,0.1))
    for x in [-0.9,0.9]:
        for z in [-0.4,0.4]:
            glPushMatrix(); glTranslate(x,-0.4,z); draw_cube(0.8,0.1,0.1,(0.3,0.2,0.1),(0.3,0.2,0.1),(0.3,0.2,0.1)); glPopMatrix()
    for x in [-0.9,0.9]:
        glPushMatrix(); glTranslate(x,0.8,-0.4); draw_cube(1.5,0.1,0.1,(0.3,0.2,0.1),(0.3,0.2,0.1),(0.3,0.2,0.1)); glPopMatrix()
    glTranslate(0,1.6,0); glRotate(25,1,0,0)
    for i in range(-5,5):
        color=color_toldo if i%2==0 else (0.9,0.9,0.9)
        glPushMatrix(); glTranslate(i*0.22+0.11,0,0); draw_cube(0.05,0.22,1.6,color,color,color); glPopMatrix()
    glPopMatrix()
    draw_comida_mercado()

def draw_fogata(t):
    glPushMatrix(); glTranslate(0,0.1,0); glRotate(45,0,1,0)
    draw_cilindro_tapado(0,360,0.1,0.6,(0.4,0.2,0.1))
    glRotate(90,0,1,0); draw_cilindro_tapado(0,360,0.1,0.6,(0.4,0.2,0.1))
    glTranslate(0,0.2,0)
    for i in range(4): glRotate(90*i+t*50,0,1,0); draw_piramide(0.4,0.2,0.2,0,(0.9,0.5,0.1))
    glPopMatrix()

def draw_perro_caminando(color, t):
    tambaleo = math.cos(t*8.0)*15
    glPushMatrix(); glTranslate(0,0.3,0); glRotate(tambaleo,0,0,1)
    glPushMatrix(); glRotate(270,1,0,0); draw_cilindro_tapado(0,360,0.2,0.5,color); glPopMatrix()
    glTranslate(0,0.3,0.3); draw_sphere(0.2,color)
    glTranslate(-0.15,0.1,0); draw_cube(0.3,0.1,0.1,(0.1,0.1,0.1),(0.1,0.1,0.1),(0.1,0.1,0.1))
    glTranslate(0.3,0,0);     draw_cube(0.3,0.1,0.1,(0.1,0.1,0.1),(0.1,0.1,0.1),(0.1,0.1,0.1))
    glPopMatrix()

def draw_gato_caminando(color, t):
    tambaleo = math.sin(t*8.0)*15
    glPushMatrix(); glTranslate(0,0.3,0); glRotate(tambaleo,0,0,1)
    glPushMatrix(); glRotate(270,1,0,0); draw_cilindro_tapado(0,360,0.2,0.4,color); glPopMatrix()
    glTranslate(0,0.4,0.2); draw_sphere(0.2,color)
    glTranslate(-0.1,0.15,0); draw_piramide(0.15,0.1,0.1,0,color)
    glTranslate(0.2,0,0);    draw_piramide(0.15,0.1,0.1,0,color)
    glPopMatrix()

def draw_conejo_caminando(color, t):
    tambaleo = math.cos(t*8.0)*15
    glPushMatrix(); glTranslate(0,0.3,0); glRotate(tambaleo,0,0,1)
    glPushMatrix(); glRotate(270,1,0,0); draw_cilindro_tapado(0,360,0.2,0.4,color); glPopMatrix()
    glTranslate(0,0.5,0); draw_sphere(0.25,color)
    glTranslate(-0.1,0.2,0); draw_cube(0.4,0.1,0.1,color,color,color)
    glTranslate(0.2,0,0);   draw_cube(0.4,0.1,0.1,color,color,color)
    glPopMatrix()

def draw_nube():
    glPushMatrix(); draw_sphere(1.0,(1,1,1)); glTranslate(1,0,0); draw_sphere(0.8,(1,1,1)); glTranslate(-2,0,0); draw_sphere(0.8,(1,1,1)); glPopMatrix()

def draw_globo(t, color, offset):
    glPushMatrix(); y=4.0+math.sin(t*2.0+offset)*0.5; glTranslate(0,y,0); draw_sphere(0.3,color)
    glDisable(GL_LIGHTING); glColor3f(1,1,1); glBegin(GL_LINES); glVertex3f(0,-0.3,0); glVertex3f(0,-1.0,0); glEnd(); glEnable(GL_LIGHTING)
    glPopMatrix()

def draw_regalo(t, offset):
    glPushMatrix(); y=3.0+math.sin(t*2.0+offset)*0.5; glTranslate(0,y,0); glRotate(t*50,0,1,0)
    draw_cube(0.4,0.4,0.4,(0.8,0.8,0.8),(0.8,0.1,0.1),(0.8,0.8,0.8))
    glPopMatrix()

# ─────────────────────────────────────────────────────────────────────────────
# CIELO NOCTURNO: estrellas y luna (de importsys.py)
# ─────────────────────────────────────────────────────────────────────────────
random.seed(42)
STARS = [(random.uniform(-120,120), random.uniform(18,110), random.uniform(-120,120)) for _ in range(220)]
random.seed(0)

def draw_stars(t):
    glDisable(GL_LIGHTING); glPointSize(2.2)
    glBegin(GL_POINTS)
    for i,(sx,sy,sz) in enumerate(STARS):
        b = 0.6+0.4*math.sin(t*1.5+i*0.37)
        glColor3f(b,b,b*1.05); glVertex3f(sx,sy,sz)
    glEnd()
    glPointSize(1.0); glEnable(GL_LIGHTING)

def draw_moon(t):
    glDisable(GL_LIGHTING)
    glPushMatrix()
    a = t * 2.0
    glTranslatef(80*math.cos(math.radians(a)), 55, 80*math.sin(math.radians(a)))
    glColor3f(0.95,0.92,0.80); glutSolidSphere(6.0,22,18)
    glPopMatrix()
    glEnable(GL_LIGHTING)

# ─────────────────────────────────────────────────────────────────────────────
# ENSAMBLAJE DEL MUNDO (de cd2.py)
# ─────────────────────────────────────────────────────────────────────────────
def draw_mundo(t):
    # Piso / río
    glPushMatrix(); glTranslatef(0,-0.05,0); draw_rectangulo(60,60,(0.1,0.5,0.9)); glPopMatrix()

    # Las 5 islas
    glPushMatrix(); glTranslate(0,0,0);   draw_rectangulo(8,8,(0.5,0.85,0.4));    glPopMatrix()
    glPushMatrix(); glTranslate(0,0,-20); draw_rectangulo(14,10,(0.4,0.8,0.3));   glPopMatrix()
    glPushMatrix(); glTranslate(0,0, 20); draw_rectangulo(14,10,(0.95,0.85,0.6)); glPopMatrix()
    glPushMatrix(); glTranslate( 22,0,0); draw_rectangulo(12,14,(0.45,0.8,0.35)); glPopMatrix()
    glPushMatrix(); glTranslate(-22,0,0); draw_rectangulo(12,14,(0.45,0.8,0.35)); glPopMatrix()

    # Puentes
    glPushMatrix(); glTranslate(0,0,-10); glRotate(90,0,1,0); draw_puente_ac(); glPopMatrix()
    glPushMatrix(); glTranslate(0,0, 10); glRotate(90,0,1,0); draw_puente_ac(); glPopMatrix()
    glPushMatrix(); glTranslate( 10,0,0); draw_puente_ac(); glPopMatrix()
    glPushMatrix(); glTranslate(-10,0,0); draw_puente_ac(); glPopMatrix()

    # ── ZONA OESTE — Mercado ──
    glPushMatrix(); glTranslate(-22,0,0)
    glPushMatrix(); glTranslate(0,0,-3); draw_puesto_mercado((0.2,0.8,0.3)); glPopMatrix()
    glPushMatrix(); glTranslate(3,0,0); glRotate(-90,0,1,0); draw_puesto_mercado((0.9,0.2,0.2)); glPopMatrix()
    glPushMatrix(); glTranslate(-3,0,0); glRotate(90,0,1,0); draw_puesto_mercado((0.2,0.4,0.9)); glPopMatrix()
    for ax,az in [(-4,-4),(-2,-4),(2,-4),(4,-4),(-4,4),(-2,4),(2,4),(4,4),(4,-2),(-4,-2)]:
        glPushMatrix(); glTranslate(ax,0,az); draw_arbusto(); glPopMatrix()
    glPushMatrix(); glTranslate(-5,0,-10); draw_casa_colorida((0.8,0.8,0.9),(0.4,0.4,0.5)); glPopMatrix()
    glPushMatrix(); glTranslate(-5,0,-8.5); draw_cerca(); glPopMatrix()
    glPopMatrix()

    # ── ZONA ESTE — Campamento ──
    glPushMatrix(); glTranslate(22,0,0)
    draw_fogata(t)
    glPushMatrix(); glTranslate(0,0,-3); draw_tienda_campana((0.9,0.9,0.2)); glPopMatrix()
    glPushMatrix(); glTranslate(3,0,2); glRotate(-45,0,1,0); draw_tienda_campana((0.2,0.6,0.9)); glPopMatrix()
    glPushMatrix(); glTranslate(-1.5,0,0); draw_tronco_asiento(); glPopMatrix()
    glPushMatrix(); glTranslate( 1.5,0,0); draw_tronco_asiento(); glPopMatrix()
    glPushMatrix(); glTranslate(-4,0,8); draw_huerto(); glPopMatrix()
    glPushMatrix(); glTranslate( 4,0,8); draw_huerto(); glPopMatrix()
    for i in range(4):
        glPushMatrix(); glTranslate(i*3-4,0,-10); draw_arbol_manzanas(); glPopMatrix()
    glPopMatrix()

    # ── ZONA SUR — Playa ──
    glPushMatrix(); glTranslate(0,0,22)
    glPushMatrix(); glTranslate(0,0,6); draw_faro(); glPopMatrix()
    glPushMatrix(); glTranslate(-5,0,2); draw_sombrilla(); glPopMatrix()
    glPushMatrix(); glTranslate(-5,0,4); draw_toalla_playa(); glPopMatrix()
    glPushMatrix(); glTranslate( 5,0,2); draw_sombrilla(); glPopMatrix()
    glPushMatrix(); glTranslate( 5,0,4); draw_toalla_playa(); glPopMatrix()
    for x in range(-10,11,4):
        glPushMatrix(); glTranslate(x,0,-2); draw_palmera(); glPopMatrix()
    glPopMatrix()

    # ── ZONA NORTE — Ayuntamiento ──
    glPushMatrix(); glTranslate(0,0,-22)
    glPushMatrix(); glTranslate(0,0,-4); glScale(0.6,0.6,0.6); draw_edificio_reloj(t); glPopMatrix()
    glPushMatrix(); glTranslate(-8,0,2); draw_casa_zen((0.9,0.9,0.9),(0.8,0.3,0.3)); glPopMatrix()
    glPushMatrix(); glTranslate(-8,0,3.5); draw_cerca(); glPopMatrix()
    glPushMatrix(); glTranslate(-8,0,-5); draw_casa_colorida((0.9,0.9,0.2),(0.2,0.6,0.9)); glPopMatrix()
    glPushMatrix(); glTranslate( 8,0,2); draw_casa_zen((0.9,0.9,0.9),(0.3,0.8,0.3)); glPopMatrix()
    glPushMatrix(); glTranslate( 8,0,3.5); draw_cerca(); glPopMatrix()
    glPushMatrix(); glTranslate( 8,0,-5); draw_casa_colorida((0.9,0.2,0.9),(0.2,0.9,0.6)); glPopMatrix()
    glPopMatrix()

    # ── PLAZA CENTRAL — Fuente + Mascotas ──
    glPushMatrix(); glTranslate(0,0.01,0); draw_rectangulo(4,4,(0.7,0.7,0.7)); glPopMatrix()
    draw_fuente_ac(t)
    mover_en_circulo(lambda: draw_perro_caminando((0.8,0.4,0.2),t),   5.5, t*0.6, 0,    90)
    mover_en_circulo(lambda: draw_perro_caminando((0.2,0.2,0.2),t),   6.5, t*0.4, 3.14, -90)
    mover_en_circulo(lambda: draw_gato_caminando((0.9,0.9,0.9),t),    7.5, t*0.5, 1.5,   90)
    mover_en_circulo(lambda: draw_conejo_caminando((0.9,0.6,0.6),t),  4.5, t*0.7, 4.5,  -90)

    # ── Cielo — Sol, Nubes, Globos ──
    glPushMatrix(); glRotate(t*10,0,0,1); glTranslate(40,0,-25); draw_sphere(5.0,(1.0,0.9,0.2)); glPopMatrix()
    for i in range(15):
        glPushMatrix(); glTranslatef(-40+((t*2+i*10)%80), 18, -30+(i*5)); draw_nube(); glPopMatrix()
    colores_globo=[(0.9,0.2,0.2),(0.2,0.9,0.2),(0.2,0.2,0.9),(0.9,0.9,0.2)]
    for i in range(8):
        x=-40+((t*4+i*10)%80)
        glPushMatrix(); glTranslatef(x,0,-20+i*8); draw_globo(t,colores_globo[i%4],i); draw_regalo(t,i); glPopMatrix()

# ─────────────────────────────────────────────────────────────────────────────
# HUD + CROSSHAIR (de importsys.py)
# ─────────────────────────────────────────────────────────────────────────────
shoot_flash = {"active": False, "born": 0.0}

def draw_hud(t):
    with cam_lock:
        hd = cam["hand_detected"]
        gs = cam["gesture"]
        fx = cam["finger_x"]
        fy = cam["finger_y"]

    glDisable(GL_LIGHTING); glDisable(GL_DEPTH_TEST)
    glMatrixMode(GL_PROJECTION); glPushMatrix(); glLoadIdentity()
    glOrtho(0, WIN_W, 0, WIN_H, -1, 1)
    glMatrixMode(GL_MODELVIEW); glPushMatrix(); glLoadIdentity()

    cx, cy = WIN_W//2, WIN_H//2

    # Flash de disparo
    flash_age = t - shoot_flash["born"]
    if shoot_flash["active"] and flash_age < 0.12:
        alpha = max(0, 1.0 - flash_age/0.12)
        glColor4f(1.0, 0.5, 0.0, alpha*0.55)
        glBegin(GL_QUADS)
        glVertex2f(0,0); glVertex2f(WIN_W,0); glVertex2f(WIN_W,WIN_H); glVertex2f(0,WIN_H)
        glEnd()
    else:
        shoot_flash["active"] = False

    # Crosshair
    gs_colors = {"gun":(1.0,0.2,0.2),"open":(0.2,0.9,0.4),"index":(0.2,0.7,1.0),"fist":(1.0,0.7,0.0),"none":(0.7,0.7,0.7)}
    cr,cg,cb = gs_colors.get(gs,(0.7,0.7,0.7))
    glColor3f(cr,cg,cb); glLineWidth(2.0)
    L,G = 16,5
    glBegin(GL_LINES)
    glVertex2f(cx-L,cy); glVertex2f(cx-G,cy)
    glVertex2f(cx+G,cy); glVertex2f(cx+L,cy)
    glVertex2f(cx,cy-L); glVertex2f(cx,cy-G)
    glVertex2f(cx,cy+G); glVertex2f(cx,cy+L)
    glEnd()
    glBegin(GL_LINE_LOOP)
    for i in range(20):
        a=2*math.pi*i/20; glVertex2f(cx+G*math.cos(a),cy+G*math.sin(a))
    glEnd()
    glLineWidth(1.0)

    # Panel de gesto
    gesture_label = {"open":"ROTAR CAMARA","index":"PANEO","gun":"[ DISPARO LISTO ]","fist":"ZOOM","none":"Sin mano"}.get(gs,"---")
    panel_col = (0.1,0.8,0.3,0.75) if hd else (0.8,0.1,0.1,0.75)
    glColor4f(*panel_col)
    glBegin(GL_QUADS)
    glVertex2f(8,WIN_H-44); glVertex2f(280,WIN_H-44); glVertex2f(280,WIN_H-8); glVertex2f(8,WIN_H-8)
    glEnd()

    # Indicador del dedo
    if hd:
        px,py = int(fx*WIN_W), int((1-fy)*WIN_H)
        glColor3f(1.0,1.0,0.0); glPointSize(13)
        glBegin(GL_POINTS); glVertex2f(px,py); glEnd()
        glPointSize(1)

    # Leyenda de colores por gesto (esquina inferior izquierda)
    colors_legend=[("gun",(1,0.2,0.2)),("open",(0.2,0.9,0.4)),("index",(0.2,0.7,1)),("fist",(1,0.7,0))]
    for i,(gname,col) in enumerate(colors_legend):
        glColor4f(*col, 0.9 if gs==gname else 0.35)
        bx,by = 10+i*38, 10
        glBegin(GL_QUADS)
        glVertex2f(bx,by); glVertex2f(bx+32,by); glVertex2f(bx+32,by+22); glVertex2f(bx,by+22)
        glEnd()

    glMatrixMode(GL_PROJECTION); glPopMatrix()
    glMatrixMode(GL_MODELVIEW);  glPopMatrix()
    glEnable(GL_DEPTH_TEST); glEnable(GL_LIGHTING)

# ─────────────────────────────────────────────────────────────────────────────
# GESTOS MEDIAPIPE (de importsys.py — hilo separado)
# ─────────────────────────────────────────────────────────────────────────────
def finger_extended(lm, tip_id, pip_id):
    return lm[tip_id].y < lm[pip_id].y

def classify_gesture(lm):
    idx  = finger_extended(lm, 8,  6)
    mid  = finger_extended(lm, 12, 10)
    ring = finger_extended(lm, 16, 14)
    pink = finger_extended(lm, 20, 18)
    thumb = abs(lm[4].x - lm[2].x) > 0.06
    count = sum([idx, mid, ring, pink])
    if idx and thumb and not mid and not ring and not pink: return "gun"
    elif count >= 3:                                         return "open"
    elif idx and not mid and not ring and not pink:         return "index"
    else:                                                    return "fist"

_prev_gesture   = "none"
_gun_ready_time = 0.0
GUN_HOLD_MIN    = 0.25
_shot_fired     = False

def mediapipe_thread():
    global _prev_gesture, _gun_ready_time, _shot_fired

    base_opts = mp_tasks.BaseOptions(model_asset_path=MODEL_PATH)
    opts = vision.HandLandmarkerOptions(
        base_options=base_opts,
        num_hands=1,
        min_hand_detection_confidence=0.58,
        running_mode=vision.RunningMode.IMAGE)
    detector = vision.HandLandmarker.create_from_options(opts)

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)

    if not cap.isOpened():
        print("[MediaPipe] No se pudo abrir la cámara."); return

    prev_fx, prev_fy = 0.5, 0.5
    first_frame = True

    while True:
        ret, frame = cap.read()
        if not ret: continue

        frame  = cv2.flip(frame, 1)
        rgb    = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        res    = detector.detect(mp_img)
        now    = get_t()

        if res.hand_landmarks:
            lm      = res.hand_landmarks[0]
            fx, fy  = lm[8].x, lm[8].y
            gesture = classify_gesture(lm)

            dfx = 0.0 if first_frame else fx - prev_fx
            dfy = 0.0 if first_frame else fy - prev_fy
            first_frame = False

            ALPHA = 0.14
            with cam_lock:
                cam["hand_detected"] = True
                cam["gesture"]       = gesture
                cam["finger_x"]      = fx
                cam["finger_y"]      = fy

                if gesture == "open":
                    cam["yaw"]   = (cam["yaw"] - dfx * 200.0) % 360.0
                    cam["pitch"] = max(5.0, min(75.0, cam["pitch"] + dfy * 100.0))
                elif gesture == "index":
                    new_tx = -30 + fx * 60
                    new_tz = -30 + fy * 60
                    cam["target_x"] = cam["target_x"]*(1-ALPHA) + new_tx*ALPHA
                    cam["target_z"] = cam["target_z"]*(1-ALPHA) + new_tz*ALPHA
                elif gesture == "fist":
                    new_dist = 12 + fy * 55
                    cam["dist"] = cam["dist"]*(1-ALPHA) + new_dist*ALPHA

            # Lógica de disparo
            if gesture == "gun":
                if _prev_gesture != "gun":
                    _gun_ready_time = now; _shot_fired = False
                elif not _shot_fired and (now - _gun_ready_time) >= GUN_HOLD_MIN:
                    spawn_projectile()
                    shoot_flash["active"] = True
                    shoot_flash["born"]   = now
                    _shot_fired = True
            else:
                _shot_fired = False

            _prev_gesture  = gesture
            prev_fx, prev_fy = fx, fy

            # Overlay en ventana de cámara
            px,py = int(fx*frame.shape[1]), int(fy*frame.shape[0])
            col = {"gun":(0,50,255),"open":(0,220,80),"index":(255,180,0),"fist":(0,120,255)}.get(gesture,(200,200,200))
            cv2.circle(frame,(px,py),14,col,-1)
            cv2.putText(frame,gesture,(px+16,py-10),cv2.FONT_HERSHEY_SIMPLEX,0.8,(255,255,255),2)

            # Dibujar todos los landmarks
            for lmk in lm:
                cv2.circle(frame,(int(lmk.x*frame.shape[1]),int(lmk.y*frame.shape[0])),4,(0,255,0),-1)
        else:
            with cam_lock:
                cam["hand_detected"] = False
                cam["gesture"]       = "none"
            _prev_gesture = "none"; first_frame = True

        small = cv2.resize(frame,(480,270))
        cv2.imshow("Gestos — Ciudad 3D Fusion (q=salir)", small)
        if cv2.waitKey(1) & 0xFF == ord('q'): break

    cap.release()
    cv2.destroyAllWindows()

# ─────────────────────────────────────────────────────────────────────────────
# OPENGL INIT  (iluminación mejorada + niebla de importsys.py)
# ─────────────────────────────────────────────────────────────────────────────
def setup_lighting():
    glEnable(GL_LIGHTING); glEnable(GL_LIGHT0); glEnable(GL_LIGHT1)
    glEnable(GL_COLOR_MATERIAL)
    glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
    glEnable(GL_NORMALIZE); glShadeModel(GL_SMOOTH)
    # Luz principal (cálida, diurna)
    glLightfv(GL_LIGHT0, GL_AMBIENT,  [0.30,0.30,0.34,1.0])
    glLightfv(GL_LIGHT0, GL_DIFFUSE,  [1.00,0.95,0.90,1.0])
    glLightfv(GL_LIGHT0, GL_SPECULAR, [0.55,0.50,0.40,1.0])
    glLightfv(GL_LIGHT0, GL_POSITION, [15.0,25.0,10.0,1.0])
    # Luz secundaria (azulada, relleno)
    glLightfv(GL_LIGHT1, GL_AMBIENT,  [0.00,0.00,0.00,1.0])
    glLightfv(GL_LIGHT1, GL_DIFFUSE,  [0.12,0.18,0.42,1.0])
    glLightfv(GL_LIGHT1, GL_SPECULAR, [0.08,0.12,0.38,1.0])
    glLightfv(GL_LIGHT1, GL_POSITION, [-20.0,15.0,-15.0,1.0])
    glMaterialfv(GL_FRONT, GL_SPECULAR, [0.3,0.3,0.3,1.0])
    glMaterialf(GL_FRONT, GL_SHININESS, 32.0)

def setup_fog():
    glEnable(GL_FOG); glFogi(GL_FOG_MODE, GL_EXP2)
    glFogfv(GL_FOG_COLOR, [0.53,0.73,0.87,1.0])   # celeste para combinar con el cielo
    glFogf(GL_FOG_DENSITY, 0.009)
    glHint(GL_FOG_HINT, GL_NICEST)

def init_opengl():
    glClearColor(0.53, 0.73, 0.87, 1.0)   # azul cielo
    glEnable(GL_DEPTH_TEST); glDepthFunc(GL_LEQUAL)
    glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
    glEnable(GL_LINE_SMOOTH); glHint(GL_LINE_SMOOTH_HINT, GL_NICEST)
    glHint(GL_PERSPECTIVE_CORRECTION_HINT, GL_NICEST)
    setup_lighting()
    setup_fog()

# ─────────────────────────────────────────────────────────────────────────────
# LOOP GLUT
# ─────────────────────────────────────────────────────────────────────────────
prev_t = [get_t()]

def display():
    t  = get_t()
    dt = t - prev_t[0]; prev_t[0] = t

    update_projectiles(dt)

    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
    glLoadIdentity()

    ex,ey,ez,tx,ty,tz = get_eye_pos()
    gluLookAt(ex,ey,ez, tx,ty,tz, 0,1,0)

    glLightfv(GL_LIGHT0, GL_POSITION, [15,25,10,1])
    glLightfv(GL_LIGHT1, GL_POSITION, [-20,15,-15,1])

    draw_stars(t)
    draw_moon(t)
    draw_mundo(t)
    draw_projectiles()
    draw_hud(t)

    glutSwapBuffers()

def reshape(w, h):
    if h == 0: h = 1
    glViewport(0, 0, w, h)
    glMatrixMode(GL_PROJECTION); glLoadIdentity()
    gluPerspective(60.0, w/h, 0.3, 350.0)
    glMatrixMode(GL_MODELVIEW)

def timer_cb(v):
    glutPostRedisplay()
    glutTimerFunc(16, timer_cb, 0)

def keyboard(key, x, y):
    if key in (b'\x1b', b'q'):
        sys.exit(0)
    elif key == b'r':
        with cam_lock:
            cam["yaw"] = 0.0; cam["pitch"] = 28.0; cam["dist"] = 35.0
            cam["target_x"] = 0.0; cam["target_y"] = 2.0; cam["target_z"] = 0.0
    # WASD mueven el objetivo (cámara orbital se desplaza con él)
    elif key == b'w':
        with cam_lock:
            yr = math.radians(cam["yaw"])
            cam["target_x"] -= math.sin(yr) * 1.5
            cam["target_z"] -= math.cos(yr) * 1.5
    elif key == b's':
        with cam_lock:
            yr = math.radians(cam["yaw"])
            cam["target_x"] += math.sin(yr) * 1.5
            cam["target_z"] += math.cos(yr) * 1.5
    elif key == b'a':
        with cam_lock: cam["yaw"] = (cam["yaw"] + 5.0) % 360.0
    elif key == b'd':
        with cam_lock: cam["yaw"] = (cam["yaw"] - 5.0) % 360.0

def special_keys(key, x, y):
    if key == GLUT_KEY_UP:
        with cam_lock:
            yr = math.radians(cam["yaw"])
            cam["target_x"] -= math.sin(yr) * 1.5
            cam["target_z"] -= math.cos(yr) * 1.5
    elif key == GLUT_KEY_DOWN:
        with cam_lock:
            yr = math.radians(cam["yaw"])
            cam["target_x"] += math.sin(yr) * 1.5
            cam["target_z"] += math.cos(yr) * 1.5
    elif key == GLUT_KEY_LEFT:
        with cam_lock: cam["yaw"] = (cam["yaw"] + 5.0) % 360.0
    elif key == GLUT_KEY_RIGHT:
        with cam_lock: cam["yaw"] = (cam["yaw"] - 5.0) % 360.0

# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────
def main():
    print("="*65)
    print("  Ciudad 3D Fusión v4 — Islas temáticas + Gestos avanzados")
    print("="*65)
    print("  ✋  Mano abierta (4+ dedos)  → ROTAR cámara orbital")
    print("  ☝️   Solo índice              → PANEO del objetivo")
    print("  🤜  Puño cerrado              → ZOOM (posición Y)")
    print("  🤞  Índice + pulgar (pistola) → DISPARO")
    print("  W/S / ↑↓                      → Mover objetivo")
    print("  A/D / ←→                      → Rotar yaw")
    print("  R                             → Resetear cámara")
    print("  ESC / q                       → Salir")
    print("="*65)

    t_mp = threading.Thread(target=mediapipe_thread, daemon=True)
    t_mp.start()

    glutInit(sys.argv)
    glutInitDisplayMode(GLUT_DOUBLE | GLUT_RGB | GLUT_DEPTH)
    glutInitWindowSize(WIN_W, WIN_H)
    glutInitWindowPosition(60, 30)
    glutCreateWindow(TITLE)

    init_opengl()
    glutDisplayFunc(display)
    glutReshapeFunc(reshape)
    glutKeyboardFunc(keyboard)
    glutSpecialFunc(special_keys)
    glutTimerFunc(16, timer_cb, 0)
    glutMainLoop()

if __name__ == "__main__":
    main()