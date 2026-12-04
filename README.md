# BioRAG: Sistema RAG NoSQL con MongoDB

BioRAG es la base de un sistema de generación aumentada por recuperación (RAG) con MongoDB Atlas y FastAPI, enfocado en información sobre botánica andina.

## Estructura

```text
api/                 API FastAPI
schemas/             Validadores $jsonSchema para MongoDB
scripts/             Utilidades de conexión, inicialización e ingesta
data/
  raw/               Datos de origen
  imagenes/          Imágenes
  processed/         Datos procesados
.env.example         Plantilla de variables de entorno
requirements.txt     Dependencias de Python
```

## Configuración

1. Crea y activa un entorno virtual:

   ```bash
   python -m venv .venv
   ```

   En Windows, actívalo con `.venv\Scripts\activate`; en macOS o Linux, con `source .venv/bin/activate`.

2. Instala las dependencias:

   ```bash
   pip install -r requirements.txt
   ```

3. Copia `.env.example` a `.env` y completa `MONGODB_URI`, `GROQ_API_KEY` y `OPENALEX_API_KEY` según corresponda. `DB_NAME` ya está configurado como `biorag`.

La API inicial puede ejecutarse con `uvicorn api.main:app --reload`.
