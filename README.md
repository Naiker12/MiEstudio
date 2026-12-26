# MiEstudio — Estudio de contenido local-first

Aplicación completa (**Etapas 0 a 5**) con dos módulos que comparten tu biblioteca local:

- **Biblioteca:** importa videos con FFmpeg y PySceneDetect, genera miniaturas y copias 480p, detecta escenas y huellas perceptuales, transmite progreso real vía SSE (`Last-Event-ID`), busca con FTS5 insensible a acentos + etiquetas + RRF (con hook listo para SigLIP 2 / Ollama), muestra vista de detalle con etiquetas editables por categoría, organiza en colecciones manuales/automáticas con bandeja flotante drag-and-drop y limpia duplicados con papelera segura y deshacer.
- **Estudio:** convierte una idea en carrusel de 6 diapositivas con fotogramas reales de tu biblioteca, compone en HTML seguro (`html.escape`) y renderiza PNGs con Playwright, permite pedir cambios por texto (parche JSON con versiones y deshacer), reordenar por drag-and-drop, cambiar entre `4:5` y `1:1`, previsualizar tipo teléfono y exportar a **PNG (ZIP)**, **PDF multipágina** o **PPTX editable para Canva** (`pptxgenjs`).

## Arrancar localmente

1. **Backend (FastAPI + SQLite + `sqlite-vec` + Playwright):**

   ```powershell
   cd d:\MIESTUDIO\apps\server
   uv run uvicorn main:app --host 127.0.0.1 --port 8000 --reload
   ```

2. **Frontend (Next.js 16 + Tailwind 4 + shadcn/ui):**

   ```powershell
   cd d:\MIESTUDIO\apps\web
   npm run dev
   ```

   Abre `http://127.0.0.1:3000`.

## Ejecutar todas las pruebas (Etapas 0–5)

```powershell
cd d:\MIESTUDIO\apps\server
uv run pytest -v
```

## Opcionales avanzados

- **SigLIP 2 (vectores 768 dims en `sqlite-vec`):** instala `torch` + `transformers` y activa `MIESTUDIO_ENABLE_SIGLIP=1`.
- **Ollama (fichas de búsqueda por LLM local):** ejecuta Ollama en `127.0.0.1:11434` y activa `MIESTUDIO_USE_OLLAMA_CHIPS=1`.
- **Celery + Redis:** inicia un worker (`uv run celery -A workers.celery_app worker --pool=threads -Q io,media,gpu,cpu,render`) y activa `MIESTUDIO_USE_CELERY=1`.
- **Docker / WSL2:** `docker compose up --build` usando [docker-compose.yml](docker-compose.yml).
