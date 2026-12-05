# BioRAG — Sistema RAG NoSQL con MongoDB

Sistema de recuperación y generación aumentada (Retrieval-Augmented Generation, RAG) orientado al conocimiento botánico de la región andina. Combina búsqueda semántica, filtros taxonómicos, recuperación multimodal y generación de respuestas fundamentadas en documentos mediante MongoDB Atlas y FastAPI.

**Proyecto final — Bases de datos no relacionales, 2026.**

**Integrantes:** Juan José Galeano Salazar y Santiago Suárez Largo.

## Contenido

- [Características](#características)
- [Arquitectura](#arquitectura)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Instalación y configuración](#instalación-y-configuración)
- [Modelo de datos](#modelo-de-datos)
- [API REST](#api-rest)
- [Ejemplos de consultas](#ejemplos-de-consultas)
- [Evaluación experimental](#evaluación-experimental)
- [Limitaciones y trabajo futuro](#limitaciones-y-trabajo-futuro)

## Características

- Búsqueda vectorial de fragmentos de documentos en español e inglés.
- Búsqueda híbrida mediante similitud vectorial y filtros de idioma, fecha, familia y ecosistema.
- Búsqueda textual mediante índices de texto de MongoDB.
- Recuperación texto-imagen e imagen-imagen mediante CLIP.
- Generación de respuestas con Groq a partir del contexto recuperado.
- Tres estrategias de chunking: `fixed-size`, `sentence-aware` y `semantic`.
- Registro de consultas RAG e historial reciente para usuarios existentes.
- Validación de esquemas mediante `$jsonSchema` e índices especializados.

## Arquitectura

```mermaid
flowchart TD
    A[Documentos JSON e imágenes] --> B[Ingesta Python]
    B --> C[Fixed-size / Sentence-aware / Semantic]
    C --> D[MiniLM multilingüe: 384 dimensiones]
    B --> E[CLIP visual: 512 dimensiones]
    D --> F[(MongoDB Atlas: chunks)]
    E --> G[(MongoDB Atlas: imagenes)]
    H[Usuario / Swagger UI] --> I[FastAPI]
    I --> J[Vectorización de consulta]
    J --> F
    J --> G
    F --> K[Contexto recuperado]
    K --> L[Groq: GPT-OSS 20B]
    L --> I
    G --> I
```

### Tecnologías

| Componente | Tecnología |
|---|---|
| Lenguaje | Python 3.12 (entorno utilizado) |
| API | FastAPI, Uvicorn, Pydantic |
| Base de datos | MongoDB Atlas, PyMongo |
| Administración | MongoDB Compass |
| Embeddings textuales | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dimensiones) |
| Embeddings visuales | `sentence-transformers/clip-ViT-B-32` (512 dimensiones) |
| Texto a imagen | `sentence-transformers/clip-ViT-B-32-multilingual-v1` |
| LLM | Groq API, `openai/gpt-oss-20b` |
| Segmentación | LangChain Text Splitters y lógica Python |
| Imágenes | Pillow |

## Estructura del proyecto

```text
proyecto_NoSQL/
├── api/
│   ├── __init__.py
│   └── main.py
├── schemas/
│   ├── __init__.py
│   └── validators.py
├── scripts/
│   ├── __init__.py
│   ├── build_dataset.py
│   ├── init_db.py
│   ├── verify_connection.py
│   ├── ingest.py
│   └── evaluate_chunking.py
├── data/
│   ├── raw/
│   ├── imagenes/
│   └── processed/
│       ├── especies.json
│       ├── documentos.json
│       └── imagenes.json
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Instalación y configuración

### 1. Requisitos previos

- Python 3.12, Git y conexión a Internet.
- Cluster MongoDB Atlas compatible con Vector Search, usuario de base de datos con permisos suficientes y acceso de red autorizado.
- Clave de Groq para utilizar `/rag`.
- Espacio en disco para descargar los modelos de embeddings en el primer inicio.

### 2. Obtener el código y crear el entorno virtual

Clona el repositorio desde su URL de GitHub y abre su carpeta en Visual Studio Code. Si ya tienes el proyecto descargado, abre una terminal en su raíz.

```bash
python -m venv .venv
```

Windows (Git Bash):

```bash
source .venv/Scripts/activate
```

Windows (PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
source .venv/bin/activate
```

### 3. Instalar dependencias

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install "fastapi==0.115.12" "starlette==0.46.2" python-multipart
python -m pip check
```

Las versiones fijadas de FastAPI y Starlette corresponden a la corrección de compatibilidad aplicada durante las pruebas. Se recomienda incorporarlas a `requirements.txt`, junto con `python-multipart`, necesario para la carga de imágenes.

### 4. Variables de entorno

Crea un archivo `.env` en la raíz del proyecto con el siguiente contenido, sustituyendo los valores de ejemplo por tus credenciales:

```dotenv
MONGODB_URI="mongodb+srv://<usuario>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority"
DB_NAME="biorag"
GROQ_API_KEY="<tu_clave_groq>"
OPENALEX_API_KEY="<tu_clave_openalex>"
```

`OPENALEX_API_KEY` se utiliza en la preparación del dataset, no para consultar los datos ya cargados. `GROQ_API_KEY` es necesaria para generar respuestas RAG. No publiques `.env` ni claves reales. La plantilla `.env.example` debe contener únicamente variables y valores ficticios, no comandos de terminal.

En Atlas, configura Database Access y Network Access para permitir la conexión desde tu equipo. Evita conceder acceso de red indiscriminado.

### 5. Verificar conexión e inicializar la base de datos

```bash
python scripts/verify_connection.py
python scripts/init_db.py
```

El segundo script crea o actualiza validadores, índices tradicionales e índices vectoriales. Si Atlas no permite crear los índices vectoriales desde el script, créalos manualmente con las definiciones indicadas en la sección de modelo de datos. Espera a que ambos estén en estado `READY` y `queryable: true`.

### 6. Preparar e ingerir el dataset (solo si es necesario)

Si los JSON procesados y las imágenes ya existen, no necesitas reconstruirlos. Para generar un dataset nuevo:

```bash
python scripts/build_dataset.py
```

Para cargar los datos en una base de datos nueva:

```bash
python scripts/ingest.py
```

> **Advertencia:** `ingest.py` ejecuta `delete_many({})` sobre `chunks`, `imagenes`, `documentos` y `especies`. Realiza una copia de seguridad antes de ejecutarlo sobre una base existente. Los identificadores pueden cambiar y las referencias históricas quedar desactualizadas. No es necesario repetir la ingesta para iniciar la API.

El dataset evaluado contiene 110 documentos, 55 imágenes, 53 especies y 4.511 chunks. Incluye monografías botánicas y artículos científicos; las rutas de imágenes deben conservarse respecto a la raíz del proyecto. La cobertura y las etiquetas del corpus deben verificarse antes de usos científicos.

### 7. Iniciar la API

```bash
python -m uvicorn api.main:app --reload
```

- API: <http://127.0.0.1:8000/>
- Swagger UI: <http://127.0.0.1:8000/docs>
- ReDoc: <http://127.0.0.1:8000/redoc>

La primera ejecución puede tardar mientras se descargan y cargan los modelos. El endpoint raíz comprueba el acceso a la base de datos y devuelve las colecciones disponibles.

## Modelo de datos

| Colección | Función |
|---|---|
| `especies` | Taxonomía, rangos altitudinales y ecosistemas |
| `documentos` | Texto completo, título, fuente, idioma, fecha y referencias a especies |
| `chunks` | Fragmentos, estrategia, metadatos y embeddings de texto |
| `imagenes` | Rutas locales, etiquetas, referencia a especie y embeddings visuales |
| `usuarios` | Datos de usuario, rol e historial reciente |
| `consultas` | Registro de consultas RAG y trazabilidad |
| `evaluaciones` | Resultados del benchmark de chunking |

Se utiliza un modelo híbrido: metadatos pequeños embebidos y referencias mediante ObjectId para documentos, especies y consultas. Los pipelines usan `$vectorSearch`, `$lookup`, `$unwind` y `$project` para recuperar resultados enriquecidos.

### Índices

| Índice | Colección | Configuración |
|---|---|---|
| `vector_index` | chunks | `embedding`, 384 dimensiones, coseno; filtros: estrategia_chunking, idioma, fecha, familias, ecosistemas |
| `vector_index_img` | imagenes | `embedding`, 512 dimensiones, coseno; filtro indexado: id_especie |
| `idx_fecha_idioma` | documentos | Compuesto: fecha, idioma |
| `idx_texto` | documentos | Texto sobre contenido_texto |
| `idx_chunk_unico` | chunks | Único: doc_id, estrategia_chunking, chunk_index |

También se crean índices de taxonomía, email de usuario y referencias de consultas. El filtro `id_especie` está indexado, pero la API actual no lo expone en las búsquedas de imágenes.

## API REST

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/` | Estado básico y colecciones |
| POST | `/search` | Búsqueda textual, vectorial, híbrida o multimodal |
| POST | `/search/image-upload` | Búsqueda imagen-imagen mediante archivo multipart |
| POST | `/rag` | Generación aumentada con contexto documental |
| GET | `/historial/{email}` | Historial reciente del usuario |

### Parámetros de `/search`

| Campo | Descripción |
|---|---|
| `query` | Texto de consulta o ruta local de imagen |
| `modo` | `vectorial`, `hibrida`, `texto`, `texto_imagen`, `imagen_imagen` |
| `estrategia_chunking` | `fixed-size`, `sentence-aware`, `semantic` (predeterminada actual: semantic) |
| `idioma` | `es` o `en`, opcional |
| `fecha_desde` | Fecha ISO, opcional |
| `familia` | Familia taxonómica, opcional |
| `ecosistema` | Ecosistema, opcional |
| `top_k` | Número de resultados, 1–20; predeterminado: 5 |

El modo vectorial filtra únicamente por estrategia; el híbrido agrega filtros de metadatos. El modo texto usa `$text` y admite idioma. Los modos de imagen no aplican los filtros textuales. La búsqueda híbrida no fusiona puntuaciones léxicas y vectoriales.

`/rag` acepta `query`, `usuario_email`, estrategia, filtros de metadatos y `top_k` entre 1 y 10. Devuelve respuesta, latencia y fuentes recuperadas. Se recomienda proporcionar explícitamente el email de un usuario registrado para la trazabilidad.

## Ejemplos de consultas

Ejecutar desde Swagger UI con **Try it out → Execute**.

### 1. Búsqueda semántica — POST /search

```json
{
  "query": "Propiedades medicinales y usos tradicionales de plantas colombianas",
  "modo": "vectorial",
  "estrategia_chunking": "semantic",
  "top_k": 5
}
```

### 2. Búsqueda híbrida — POST /search

```json
{
  "query": "Propiedades medicinales y usos tradicionales",
  "modo": "hibrida",
  "estrategia_chunking": "semantic",
  "idioma": "es",
  "familia": "Asteraceae",
  "top_k": 5
}
```

### 3. Búsqueda multimodal — POST /search

```json
{
  "query": "Frailejón de páramo con hojas alargadas y vellosas",
  "modo": "texto_imagen",
  "top_k": 5
}
```

Para imagen-imagen, usar `/search/image-upload`, seleccionar un archivo en `file` y establecer `top_k=5`. Ejemplo reproducible desde Git Bash:

```bash
curl -X POST http://127.0.0.1:8000/search/image-upload \
  -F "file=@data/imagenes/smallanthus_sonchifolius_037.jpg" \
  -F "top_k=5"
```

También se puede consultar una ruta existente en el servidor con `modo: imagen_imagen` en `/search`.

### 4. RAG complejo — POST /rag

```json
{
  "query": "Compara las propiedades medicinales, los usos tradicionales y las características botánicas de Passiflora edulis y Cinchona pubescens. Explica las diferencias utilizando la información de los documentos recuperados.",
  "usuario_email": "investigador@example.com",
  "estrategia_chunking": "semantic",
  "idioma": "es",
  "top_k": 10
}
```

Sustituir el email de ejemplo por el de un usuario registrado para guardar el historial. En la prueba original el modelo reconoció que las fuentes eran insuficientes para comparar ambas especies.

### 5. Comparación de chunking — POST /search

```json
{
  "query": "Propiedades medicinales y usos tradicionales de Passiflora edulis",
  "modo": "vectorial",
  "estrategia_chunking": "fixed-size",
  "top_k": 5
}
```

Repetir cambiando exclusivamente `estrategia_chunking` a `sentence-aware` y `semantic`.

## Evaluación experimental

### Estrategias de segmentación

- Fixed-size: configuración solicitada de 256 tokens y solapamiento de 32; la longitud máxima observada fue 130 tokens, por lo que debe revisarse el límite efectivo del tokenizador/modelo.
- Sentence-aware: hasta cinco oraciones con solapamiento de una oración y control de longitud.
- Semantic: agrupación de oraciones consecutivas con umbral de similitud coseno de 0,80 y control de longitud.

Para ejecutar el benchmark de diez consultas por estrategia:

```bash
python scripts/evaluate_chunking.py
```

Este script reemplaza las evaluaciones anteriores de las estrategias; exporta los registros existentes antes de repetirlo si necesitas conservar evidencia histórica.

### Resultados registrados (4 de diciembre de 2026)

| Métrica | Fixed-size | Sentence-aware | Semantic |
|---|---:|---:|---:|
| Chunks | 1110 | 809 | 2592 |
| Tokens promedio | 123,76 | 150,77 | 39,27 |
| Tokens mínimos / máximos | 33 / 130 | 2 / 256 | 2 / 256 |
| Hit@5 | 80 % | 80 % | 80 % |
| Latencia promedio | 90,2 ms | 87,6 ms | 92,0 ms |
| Similitud top-1 promedio (aprox.) | 0,856 | 0,841 | 0,853 |

Hit@5 mide la proporción de consultas con al menos un documento asociado a la especie esperada entre los cinco primeros resultados. Las tres estrategias lograron 8/10 aciertos y fallaron en Espeletia grandiflora y Plantago major. No equivale a precisión de todos los fragmentos ni a exactitud de respuestas generadas.

Sentence-aware se propone como estrategia predeterminada futura por su menor número de vectores y latencia estable, manteniendo el mismo Hit@5. La API todavía utiliza `semantic` por defecto. La recomendación es preliminar y no implica superioridad estadística.

Los campos `faithfulness`, `answer_relevancy` y `context_recall` del benchmark son aproximaciones derivadas de similitud top-1 y Hit@5; no constituyen una evaluación RAGAS real.

### Pruebas funcionales

| Prueba | Latencia | Resultado observado |
|---|---:|---|
| Semántica | 670 ms | Resultados temáticos, con limitaciones geográficas |
| Híbrida | 141 ms | 5/5 cumplen familia e idioma |
| Texto-imagen | 147 ms | 0/5 identificados como frailejón |
| Imagen-imagen | 1044 ms | 4/5 de la especie correcta; 3/4 excluyendo la imagen original |
| RAG complejo | 2099 ms | Contexto insuficiente reconocido por el LLM |

Las latencias corresponden a ejecuciones individuales de la API y no son directamente equivalentes a las del benchmark, que mide recuperación sin generación del embedding de consulta.

## Limitaciones y trabajo futuro

- Ampliar y verificar la cobertura botánica del dataset y sus metadatos.
- Eliminar fragmentos duplicados y referencias bibliográficas aisladas.
- Combinar fragmentos semánticos demasiado pequeños y revisar límites efectivos de tokens.
- Incorporar filtros por especie, recuperación por subconsultas y reranking.
- Evaluar CLIP con imágenes externas al corpus para medir generalización.
- Implementar evaluación RAGAS independiente con respuestas de referencia.
- Incorporar autenticación y autorización reales antes de desplegar públicamente; los roles almacenados no sustituyen controles de acceso. Restringir el modo de rutas locales de imagen en despliegues públicos.
- Revisar licencias y atribución de documentos e imágenes antes de redistribuirlos.

BioRAG es un prototipo académico de recuperación de información, no una herramienta de diagnóstico botánico definitivo ni de recomendación médica.

## Publicación del repositorio

Mantener fuera del control de versiones `.env`, `.venv/`, `venv/`, `__pycache__/` y archivos temporales. Incluir los scripts, la plantilla de configuración, dependencias y los datos procesados e imágenes cuya redistribución esté permitida. No publicar credenciales ni información personal innecesaria. Si una clave fue incluida en un archivo compartido, rotarla.

## Referencias técnicas

- [MongoDB Atlas Vector Search](https://www.mongodb.com/docs/atlas/atlas-vector-search/)
- [FastAPI](https://fastapi.tiangolo.com/)
- [Sentence Transformers](https://www.sbert.net/)
- [Groq API](https://console.groq.com/docs/)
- [LangChain Text Splitters](https://docs.langchain.com/)

Guía académica: *Proyecto Sistema RAG NoSQL con MongoDB 2026*, Bases de datos no relacionales. Resultados: pruebas de BioRAG y colección `evaluaciones` de MongoDB Atlas.
