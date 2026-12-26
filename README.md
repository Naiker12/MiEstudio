# MiEstudio

**Estudio de contenido local-first**: biblioteca inteligente de videos + creador de carruseles editables exportables a **PNG**, **PDF** y **PPTX para Canva**.

Todo funciona primero en tu computador (`localhost`). Los proveedores en la nube (OpenAI, Anthropic/Claude, Google Gemini, OpenRouter, Groq, Deepgram, Cohere, Fal.ai) y los motores locales (Ollama, ComfyUI, SigLIP 2, faster-whisper) son **totalmente configurables** desde la interfaz de **Ajustes**.

---

## Recorrido visual por cada pantalla

### 1. Intro animada al cargar la app

Al abrir o recargar la página se reproduce una presentación breve (~2.7 s) con el logo cinético de **MiEstudio**, tarjetas flotantes y la opción **Saltar (`Esc`)**. Al navegar internamente entre secciones no se repite.

![Intro de MiEstudio](docs/screenshots/01-intro.jpg)

---

### 2. Inicio (`/inicio`)

Panel principal con resumen de tu estudio (**Videos**, **Carruseles**, **Colecciones** y **Duplicados**), accesos rápidos a cada módulo y el estado en tiempo real de tus servicios locales (**Base de datos local**, **Motor de video**, **Cola de tareas** y **Proveedores y privacidad**).

![Pantalla Inicio](docs/screenshots/02-inicio.jpg)

---

### 3. Importar videos (`/import`)

Zona interactiva rosa con tarjetas en abanico para arrastrar uno o varios videos (**MP4, MOV, WEBM, MKV, M4V, AVI** hasta 2 GB) o elegir una carpeta de tu computador. Al iniciar la carga:

- Calcula la huella `SHA-256` (idempotencia por archivo).
- Genera **miniatura** y **copia ligera 480p** con FFmpeg.
- Detecta **escenas** (PySceneDetect) y extrae hasta 3 fotogramas por escena + huella perceptual (`pHash`).
- Si tienes un proveedor de visión configurado (y permitido por privacidad), genera título, descripción y etiquetas en español.
- Transmite el progreso **en vivo** por eventos **SSE** (con reconexión `Last-Event-ID`).

![Pantalla Importar videos](docs/screenshots/03-importar.jpg)

---

### 4. Biblioteca (`/library`) y Detalle (`/library/[id]`)

Rejilla vertical paginada por cursor con filtros por etiqueta. Al pasar el cursor sobre un clip se muestra el borde oscuro, casilla de selección, botón de favorito y **vista previa de video 480p con barra de progreso**.

Al seleccionar uno o varios clips sube la **bandeja flotante de carpetas lima** para arrastrar y soltar (`drag & drop`) directo a tus colecciones. Al abrir un clip en `/library/[id]` puedes reproducirlo, saltar entre escenas, editar título/descripción/etiquetas en la tarjeta rosa (**Actividad, Sujeto, Lugar, Estilo, Tipo de toma, Etiquetas**), descargarlo y explorar clips **Parecidos**.

![Pantalla Biblioteca](docs/screenshots/04-biblioteca.jpg)

---

### 5. Buscar (`/search`)

Búsqueda híbrida que combina **texto insensible a acentos (FTS5)**, **etiquetas** y **vectores (`sqlite-vec`)** mediante *Reciprocal Rank Fusion (RRF)*. Los resultados salen primero y las fichas rosas (**Buscando:**) llegan después para no hacer esperar; puedes quitar cualquier ficha para refinar al instante.

![Pantalla Buscar](docs/screenshots/05-buscar.jpg)

---

### 6. Colecciones (`/collections` y `/collections/[id]`)

Carpetas **lima** (*Tuyas*, creadas y organizadas manualmente con drag & drop desde la Biblioteca) y carpetas **rosa** (*Creadas con tus etiquetas*, generadas automáticamente). Cada colección permite descargar todos sus clips en un archivo **ZIP**.

![Pantalla Colecciones](docs/screenshots/06-colecciones.jpg)

---

### 7. Duplicados (`/duplicates`)

Detecta tomas idénticas (`SHA-256`) o muy parecidas (`pHash`), recomienda conservar la versión de **mejor calidad** y muestra el espacio total por liberar. Al descartar copias **no se borran archivos de inmediato**: se mueven a una **papelera segura** con opción de **Deshacer / Restaurar**.

![Pantalla Duplicados](docs/screenshots/07-duplicados.jpg)

---

### 8. Estudio de carruseles (`/studio`, `/studio/[id]` y `/studio/[id]/publish`)

Convierte una idea en un carrusel de 6 diapositivas (*Portada, 4 contenidos y Cierre*) reutilizando fotogramas reales de tu biblioteca:

- **Inicio del Estudio (`/studio`):** bloque lima *“¿Qué vamos a crear hoy?”*, adjunto opcional de un clip de tu biblioteca, selector **Combobox** de marca (**Café Sol**, **Taller Nube**) y 3 modos (*Desde cero*, *Reutilizar contenido*, *Usar plantilla*).
- **Editor (`/studio/[id]`):** muestra la generación en tiempo real por SSE, permite reordenar diapositivas con drag & drop, pedir cambios por texto (**parche JSON** con historial de versiones y **Deshacer**, sin regenerar imágenes), cambiar estilo, paleta y alternar entre **`4:5`** y **`1:1`**.
- **Publicar y Exportar (`/studio/[id]/publish`):** vista previa tipo teléfono con auto-avance, revisión de diseño, texto de publicación editable/copiable y exportación a **PNG (ZIP)**, **PDF multipágina** o **PPTX editable para Canva** (cajas de texto, formas e imágenes separadas, sin SmartArt ni WordArt).

![Pantalla Estudio](docs/screenshots/08-estudio.jpg)

---

### 9. Ajustes de proveedores, privacidad y respaldo (`/settings`)

Configura cualquier proveedor **local** o en la **nube** para cada tarea (*Texto & Guiones*, *Visión & Reconocimiento*, *Búsqueda semántica*, *Transcripción de audio*, *Generación de imágenes*):

- Elige **Modo global:** `Local`, `Nube` o `Mixto`.
- **Combobox buscable** agrupado en proveedores locales y en la nube.
- Muestra el **endpoint de la API**, campo **API Key** (guardada solo en `.env` del servidor, nunca expuesta en el navegador) y botón **`Probar`** antes de guardar.
- Tras probar, llena el **Combobox de modelos reales** devueltos por el proveedor, clasificados en **`Aptos`** y **`No aptos`** para esa tarea (con el motivo).
- Interruptor explícito de privacidad: **Permitir enviar fotogramas a la nube** (desactivado por defecto).
- **Copia de seguridad** consistente en caliente (`VACUUM INTO`) hacia `data/backups/`.

![Pantalla Ajustes](docs/screenshots/09-ajustes.jpg)

![Combobox de proveedores en Ajustes](docs/screenshots/10-ajustes-combobox.jpg)

---

### 10. Paleta de comandos rápida (`Ctrl + K`)

Pulsa **`Ctrl + K`** (o **`Cmd + K`** en macOS) o haz clic en **Ir rápido…** en la barra lateral para saltar a cualquier pantalla o crear una copia de seguridad al instante.

![Paleta rápida Ctrl+K](docs/screenshots/11-paleta-comandos.jpg)

---

## Arquitectura

```text
miestudio/
├─ apps/
│  ├─ web/                  # Next.js 16.5 + React 19.3 + Tailwind 4.3 + shadcn / Base UI
│  │  ├─ app/(app)/         # inicio, import, library, search, collections, duplicates, studio, settings
│  │  ├─ components/        # ui/ (Combobox, Button), motion/ (Intro, BlurReveal, Typewriter, ProgressRing), shell/
│  │  ├─ features/          # library/, studio/, import/, settings/
│  │  └─ lib/               # api (con readBackendError), events (SSE), tokens
│  └─ server/               # FastAPI + SQLAlchemy 2.1 + SQLite + sqlite-vec + Playwright
│     ├─ api/               # health, imports, assets, media_files, search, studio, collections, duplicates, settings, sse
│     ├─ domain/            # modelos SQLAlchemy
│     ├─ pipelines/         # ingest, media (FFmpeg + PySceneDetect + pHash), search_index, carousel, renderer
│     ├─ providers/         # catalog, llm (local/cloud), text, embed, base
│     ├─ templates/         # HTML seguro (html.escape) para render PNG
│     ├─ workers/           # runner local + tareas Celery/Redis
│     └─ tests/             # pruebas pytest (9/9)
├─ config/providers.yaml    # configuración de capacidades y privacidad
├─ docs/screenshots/        # capturas usadas en este README
├─ data/                    # miestudio.db, originals, proxies, thumbs, renders, backups (ignorado en git)
├─ docker-compose.yml       # listo para Docker / WSL2
└─ .env.example             # plantilla de claves (copia a .env; nunca subas .env a git)
```

---

## Cómo ejecutarlo localmente

### Requisitos

- **Node.js 24+**
- **`uv`** con **Python 3.12** (SQLite 3.51.3+)
- **FFmpeg** en `PATH`
- **Redis** *(opcional en desarrollo: si no está activo, el servidor usa un ejecutor local en segundo plano)*

### Arrancar en 2 terminales

```powershell
# Terminal 1 — Servidor local (127.0.0.1:8000)
cd apps/server
uv sync
uv run uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

```powershell
# Terminal 2 — Interfaz web (localhost:3000)
cd apps/web
npm install
npm run dev
```

Abre **`http://localhost:3000`**.

### Con Docker / WSL2 (opcional)

```bash
docker compose up --build
```

---

## Pruebas y verificación

```powershell
# Backend (9 pruebas: SQLite/sqlite-vec, ingesta real de 8 videos FFmpeg + SSE,
# búsqueda sin tildes, render PNG Playwright, PDF, colecciones/duplicados, ajustes y backup)
cd apps/server
uv run pytest -v

# Frontend (tipos y lint)
cd apps/web
npx tsc --noEmit
npm run lint
npm run build
```

---

## Seguridad y privacidad

- El servidor escucha en **`127.0.0.1`** (local-first).
- Las API keys viven únicamente en **`.env`** del servidor (excluido de git) y jamás se devuelven en texto plano al navegador.
- Los fotogramas de video **no se envían a la nube** a menos que actives manualmente *Permitir enviar fotogramas a la nube* en **Ajustes**.
- FFmpeg/ffprobe siempre se ejecutan con lista de argumentos (`shell=False`).
- Todo texto generado por IA o ingresado por el usuario se escapa (`html.escape`) antes de renderizar diapositivas HTML → PNG.
- Al resolver duplicados, los archivos se mueven a la **papelera segura** con opción de deshacer; nunca se borran de inmediato.
