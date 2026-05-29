# 🏝️ Ciudad 3D — Fusión v4

> **Proyecto fusionado** — Mundo de 5 islas temáticas con gestos avanzados de mano, cámara orbital, proyectiles con explosiones y HUD interactivo.

---

## 📋 Descripción

Aplicación de gráficas 3D en tiempo real que combina lo mejor de dos versiones:

- El **mundo completo de 5 islas temáticas** (plaza central, ayuntamiento, playa, campamento y mercado) con mascotas animadas, fuente pulsante, reloj en tiempo real, fogata y más.
- El **sistema de gestos avanzado** con 4 gestos distintos, cámara orbital, proyectiles con partículas, HUD con crosshair, estrellas, luna animada y niebla atmosférica.

---

## 🗂️ Tabla de Contenidos

- [Características](#-características)
- [Requisitos](#-requisitos)
- [Instalación](#-instalación)
- [Uso](#-uso)
- [Controles](#-controles)
- [Arquitectura del Código](#-arquitectura-del-código)
- [Zonas del Mundo](#-zonas-del-mundo)
- [Qué se fusionó y por qué](#-qué-se-fusionó-y-por-qué)

---

## ✨ Características

- Mundo 3D procedural con **5 zonas temáticas** interconectadas por puentes
- **4 gestos de mano** en tiempo real: rotar cámara, paneo, zoom y disparo
- **Cámara orbital** (yaw/pitch/distancia) con suavizado exponencial
- **Proyectiles y explosiones** con sistema de partículas animadas
- **HUD** con crosshair dinámico (cambia color según gesto activo) y flash de disparo
- Animaciones continuas: mascotas orbitando la plaza, reloj animado, fuente pulsante, fogata, globos y nubes
- **Estrellas titilantes** y **luna orbitante** en el fondo
- **Niebla atmosférica** color cielo para dar profundidad al mundo
- **Iluminación dual** (luz cálida diurna + relleno azulado) con materiales especulares
- Hilo separado para MediaPipe (sin bloquear el render)
- Descarga automática del modelo de IA si no está presente

---

## 📦 Requisitos

| Librería | Propósito |
|----------|-----------|
| `PyOpenGL` | Renderizado 3D (OpenGL + GLU + GLUT) |
| `opencv-python` | Captura de webcam y visualización de landmarks |
| `mediapipe` | Detección de mano y clasificación de gestos |
| `numpy` | Operaciones auxiliares |

### Versión de Python recomendada
Python **3.9 – 3.11**

---

## ⚙️ Instalación

```bash
pip install PyOpenGL PyOpenGL_accelerate opencv-python mediapipe numpy
python ciudad3d_fusion.py
```

> **Nota:** El modelo `hand_landmarker.task` se descarga automáticamente (~8 MB) la primera vez.

---

## 🚀 Uso

Al ejecutar se abrirán **dos ventanas**:

1. **Ventana OpenGL (GLUT)** — El mundo 3D con cámara orbital.
2. **Ventana OpenCV** — Vista de la webcam con landmarks y etiqueta del gesto activo.

---

## 🎮 Controles

### Gestos de Mano (Webcam)

| Gesto | Acción |
|-------|--------|
| ✋ Mano abierta (4+ dedos) | **Rotar** cámara orbital (mover la mano = yaw/pitch) |
| ☝️ Solo índice extendido | **Paneo** del punto objetivo en XZ |
| 🤜 Puño cerrado | **Zoom** in/out según posición Y de la mano |
| 🤞 Índice + pulgar (pistola) | **Disparar** proyectil al mantener 0.25 s |

> El **color del crosshair** cambia según el gesto activo: rojo=disparo, verde=rotar, azul=paneo, amarillo=zoom.

### Teclado

| Tecla | Acción |
|-------|--------|
| `W` / `↑` | Mover objetivo hacia adelante |
| `S` / `↓` | Mover objetivo hacia atrás |
| `A` / `←` | Rotar yaw a la izquierda |
| `D` / `→` | Rotar yaw a la derecha |
| `R` | Resetear cámara al estado inicial |
| `ESC` / `Q` | Salir |

---

## 🏗️ Arquitectura del Código

```
ciudad3d_fusion.py
├── Descarga automática del modelo (MODEL_PATH / MODEL_URL)
├── Estado de cámara orbital (cam_lock, cam{})
├── Sistema de proyectiles y explosiones
│   ├── spawn_projectile()
│   ├── spawn_explosion()
│   ├── update_projectiles()
│   └── draw_projectiles()
├── Primitivas de dibujo (de cd2.py)
│   ├── draw_rectangulo / draw_cube / draw_piramide
│   ├── draw_sphere / draw_cilindro_tapado
│   └── mover_en_circulo()
├── Objetos del mundo (de cd2.py — completo)
│   ├── Vegetación: draw_flor, draw_arbusto, draw_palmera, draw_arbol_manzanas
│   ├── Estructuras: draw_casa_colorida, draw_casa_zen, draw_edificio_reloj,
│   │               draw_faro, draw_puente_ac, draw_cerca
│   ├── Mercado: draw_puesto_mercado, draw_comida_mercado
│   ├── Campamento: draw_tienda_campana, draw_fogata, draw_tronco_asiento, draw_huerto
│   ├── Playa: draw_sombrilla, draw_toalla_playa
│   ├── Mascotas: draw_perro_caminando, draw_gato_caminando, draw_conejo_caminando
│   └── Ambiente: draw_nube, draw_globo, draw_regalo, draw_fuente_ac, draw_reloj_animado
├── Cielo nocturno (de importsys.py)
│   ├── draw_stars()   — 220 estrellas titilantes
│   └── draw_moon()    — luna orbitante
├── draw_mundo()  ← Ensambla el mundo completo
├── draw_hud()    ← Crosshair + panel de gesto + flash de disparo
├── Clasificación de gestos (de importsys.py)
│   ├── finger_extended()
│   └── classify_gesture()
├── mediapipe_thread()  ← Hilo daemon independiente
├── init_opengl() / setup_lighting() / setup_fog()
└── main()  ← GLUT loop + lanzamiento del hilo
```

---

## 🗺️ Zonas del Mundo

### 🏛️ Plaza Central (origen)
Corazón del mundo con una **fuente animada** y cuatro **mascotas** orbitando:
- Perro café (radio 5.5, sentido horario)
- Perro negro (radio 6.5, sentido contrario)
- Gato blanco (radio 7.5)
- Conejo rosado (radio 4.5)

### 🏙️ Zona Norte — Ayuntamiento
**Edificio del reloj** con agujas animadas en tiempo real, casas zen y coloridas con cercas decorativas.

### 🏖️ Zona Sur — Playa
**Faro**, sombrillas, toallas y fila de palmeras sobre arena dorada.

### 🏕️ Zona Este — Campamento
**Fogata animada**, tiendas de campaña de colores, troncos como asientos, huertos y árboles de manzanas.

### 🛒️ Zona Oeste — Mercado
**Puestos de comida** con toldos de colores, arbustos decorativos y casas vecinas.

### ☁️ Cielo
Sol rotante, **15 nubes** desplazándose horizontalmente, **8 globos** con regalos flotantes, **220 estrellas** titilantes y una **luna** que orbita el mundo.

---

## 🔀 Qué se fusionó y por qué

| Componente | Origen | Razón |
|------------|--------|-------|
| Mundo 3D (5 islas + objetos) | `cd2.py` | Más rico y detallado visualmente |
| Primitivas de dibujo | `cd2.py` | Base de todos los objetos del mundo |
| Cámara orbital (yaw/pitch/dist) | `importsys.py` | Permite ver el mundo desde cualquier ángulo |
| 4 gestos avanzados | `importsys.py` | Mucho más expresivos que el gesto único anterior |
| Proyectiles y explosiones | `importsys.py` | Añade interactividad dinámica al mundo |
| HUD con crosshair | `importsys.py` | Feedback visual inmediato del gesto activo |
| Hilo separado para MediaPipe | `importsys.py` | Mejor rendimiento, sin bloquear el render |
| Iluminación dual + especular | `importsys.py` | Iluminación más realista y con mayor profundidad |
| Niebla atmosférica | `importsys.py` | Da sensación de distancia y escala |
| Estrellas + luna | `importsys.py` | Enriquece el cielo sin interferir con el sol de las islas |
| GLUT (en lugar de GLFW) | `importsys.py` | Requerido por `glutSolidSphere` de los proyectiles |
| WASD + flechas con cámara orbital | Nuevo | Adaptación necesaria para el cambio de sistema de cámara |

---

## 📝 Notas Técnicas

- El rendimiento puede variar según la GPU. Se recomienda soporte OpenGL 2.x o superior.
- El modelo de MediaPipe se descarga con `ssl._create_unverified_context` para evitar errores de certificado en algunos sistemas.
- MediaPipe corre en un **hilo daemon** independiente, por lo que cerrar la ventana principal termina el proceso completo.
- La detección de disparo requiere mantener el gesto **pistola al menos 0.25 segundos** para evitar disparos accidentales.
- La niebla se ajustó a color celeste (`0.53, 0.73, 0.87`) para que combine con el cielo del mundo de islas.
