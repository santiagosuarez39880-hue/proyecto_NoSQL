import os
import time
from io import BytesIO
from datetime import datetime, timezone
from typing import Optional, Literal
from dotenv import load_dotenv
from PIL import Image
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field
from pymongo import MongoClient
from bson import ObjectId
from sentence_transformers import SentenceTransformer
from groq import Groq

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI")
DB_NAME = os.getenv("DB_NAME", "biorag")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not MONGODB_URI:
    raise RuntimeError("MONGODB_URI no está definida en .env")

client = MongoClient(MONGODB_URI)
db = client[DB_NAME]
groq_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

# Carga de modelos en memoria al iniciar el servidor
text_model = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
clip_img_model = SentenceTransformer("sentence-transformers/clip-ViT-B-32")
clip_txt_model = SentenceTransformer("sentence-transformers/clip-ViT-B-32-multilingual-v1")

app = FastAPI(
    title="BioRAG API — Sistema RAG NoSQL Botánico",
    description="API REST con búsqueda híbrida, multimodal (CLIP) y generación aumentada (Groq + Llama 3.1) sobre MongoDB Atlas.",
    version="1.0.0"
)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Consulta textual o ruta de imagen local")
    modo: Literal["vectorial", "hibrida", "texto", "texto_imagen", "imagen_imagen"] = "hibrida"
    estrategia_chunking: Literal["fixed-size", "sentence-aware", "semantic"] = "semantic"
    idioma: Optional[Literal["es", "en"]] = None
    fecha_desde: Optional[str] = Field(None, description="Fecha ISO (ej. 2020-01-01)")
    familia: Optional[str] = None
    ecosistema: Optional[str] = None
    top_k: int = Field(5, ge=1, le=20)


class RAGRequest(BaseModel):
    query: str = Field(..., min_length=1)
    usuario_email: str = "juan.galeano60536@ucaldas.edu.co"
    estrategia_chunking: Literal["fixed-size", "sentence-aware", "semantic"] = "semantic"
    idioma: Optional[Literal["es", "en"]] = None
    fecha_desde: Optional[str] = None
    familia: Optional[str] = None
    ecosistema: Optional[str] = None
    top_k: int = Field(5, ge=1, le=10)


def build_vector_filter(
    estrategia: str,
    idioma: Optional[str],
    fecha_desde: Optional[str],
    familia: Optional[str],
    ecosistema: Optional[str]
) -> dict:
    conditions = [{"estrategia_chunking": {"$eq": estrategia}}]
    if idioma and idioma != "string":
        conditions.append({"idioma": {"$eq": idioma}})
    if familia and familia != "string":
        conditions.append({"familias": {"$eq": familia}})
    if ecosistema and ecosistema != "string":
        conditions.append({"ecosistemas": {"$eq": ecosistema}})
    if fecha_desde and fecha_desde != "string":
        try:
            dt = datetime.fromisoformat(fecha_desde.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            conditions.append({"fecha": {"$gte": dt}})
        except ValueError:
            raise HTTPException(status_code=400, detail="fecha_desde debe tener formato ISO (ej. 2020-01-01)")

    return {"$and": conditions} if len(conditions) > 1 else conditions[0]


def retrieve_chunks(
    query_vec: list[float],
    vector_filter: dict,
    top_k: int
) -> list[dict]:
    pipeline = [
        {
            "$vectorSearch": {
                "index": "vector_index",
                "path": "embedding",
                "queryVector": query_vec,
                "numCandidates": max(50, top_k * 15),
                "limit": top_k,
                "filter": vector_filter
            }
        },
        {
            "$lookup": {
                "from": "documentos",
                "localField": "doc_id",
                "foreignField": "_id",
                "as": "documento_padre"
            }
        },
        {"$unwind": {"path": "$documento_padre", "preserveNullAndEmptyArrays": True}},
        {
            "$project": {
                "_id": {"$toString": "$_id"},
                "doc_id": {"$toString": "$doc_id"},
                "chunk_index": 1,
                "estrategia_chunking": 1,
                "chunk_texto": 1,
                "n_tokens": 1,
                "idioma": 1,
                "familias": 1,
                "ecosistemas": 1,
                "titulo_documento": "$documento_padre.titulo",
                "fuente_documento": "$documento_padre.fuente",
                "score": {"$meta": "vectorSearchScore"}
            }
        }
    ]
    return list(db["chunks"].aggregate(pipeline))


def search_images_by_vector(query_vec: list[float], top_k: int) -> list[dict]:
    pipeline = [
        {
            "$vectorSearch": {
                "index": "vector_index_img",
                "path": "embedding",
                "queryVector": query_vec,
                "numCandidates": max(30, top_k * 10),
                "limit": top_k
            }
        },
        {
            "$lookup": {
                "from": "especies",
                "localField": "id_especie",
                "foreignField": "_id",
                "as": "especie"
            }
        },
        {"$unwind": {"path": "$especie", "preserveNullAndEmptyArrays": True}},
        {
            "$project": {
                "_id": {"$toString": "$_id"},
                "ruta_archivo": 1,
                "descripcion": 1,
                "etiquetas": 1,
                "nombre_cientifico": "$especie.nombre_cientifico",
                "familia": "$especie.familia",
                "rangos_altitudinales": "$especie.rangos_altitudinales",
                "ecosistemas": "$especie.ecosistemas",
                "score": {"$meta": "vectorSearchScore"}
            }
        }
    ]
    return list(db["imagenes"].aggregate(pipeline))


@app.get("/")
def health_check():
    return {
        "status": "ok",
        "proyecto": "BioRAG",
        "colecciones": db.list_collection_names()
    }


@app.post("/search")
def search_endpoint(req: SearchRequest):
    t0 = time.perf_counter()

    if req.modo == "texto":
        filtro_texto = {"$text": {"$search": req.query}}
        if req.idioma:
            filtro_texto["idioma"] = req.idioma
        cursor = db["documentos"].find(
            filtro_texto,
            {
                "score": {"$meta": "textScore"},
                "titulo": 1,
                "idioma": 1,
                "fuente": 1,
                "fecha": 1
            }
        ).sort([("score", {"$meta": "textScore"})]).limit(req.top_k)
        resultados = []
        for d in cursor:
            d["_id"] = str(d["_id"])
            resultados.append(d)
        return {
            "modo": "texto",
            "latencia_ms": int((time.perf_counter() - t0) * 1000),
            "total": len(resultados),
            "resultados": resultados
        }

    if req.modo == "texto_imagen":
        vec = [float(x) for x in clip_txt_model.encode(req.query, show_progress_bar=False).tolist()]
        resultados = search_images_by_vector(vec, req.top_k)
        return {
            "modo": "texto_imagen",
            "latencia_ms": int((time.perf_counter() - t0) * 1000),
            "total": len(resultados),
            "resultados": resultados
        }

    if req.modo == "imagen_imagen":
        if not os.path.exists(req.query):
            raise HTTPException(status_code=400, detail=f"No existe el archivo de imagen: {req.query}")
        pil_img = Image.open(req.query).convert("RGB")
        vec = [float(x) for x in clip_img_model.encode(pil_img, show_progress_bar=False).tolist()]
        resultados = search_images_by_vector(vec, req.top_k)
        return {
            "modo": "imagen_imagen",
            "latencia_ms": int((time.perf_counter() - t0) * 1000),
            "total": len(resultados),
            "resultados": resultados
        }

    # Modo vectorial o híbrido sobre chunks
    query_vec = [float(x) for x in text_model.encode(req.query, show_progress_bar=False).tolist()]
    vector_filter = (
        {"estrategia_chunking": {"$eq": req.estrategia_chunking}}
        if req.modo == "vectorial"
        else build_vector_filter(req.estrategia_chunking, req.idioma, req.fecha_desde, req.familia, req.ecosistema)
    )
    resultados = retrieve_chunks(query_vec, vector_filter, req.top_k)
    return {
        "modo": req.modo,
        "estrategia_chunking": req.estrategia_chunking,
        "latencia_ms": int((time.perf_counter() - t0) * 1000),
        "total": len(resultados),
        "resultados": resultados
    }


@app.post("/search/image-upload")
async def search_by_uploaded_image(file: UploadFile = File(...), top_k: int = Form(5)):
    t0 = time.perf_counter()
    content = await file.read()
    try:
        pil_img = Image.open(BytesIO(content)).convert("RGB")
    except Exception:
        raise HTTPException(status_code=400, detail="El archivo subido no es una imagen válida.")

    vec = [float(x) for x in clip_img_model.encode(pil_img, show_progress_bar=False).tolist()]
    resultados = search_images_by_vector(vec, top_k)
    return {
        "modo": "imagen_imagen_upload",
        "archivo": file.filename,
        "latencia_ms": int((time.perf_counter() - t0) * 1000),
        "total": len(resultados),
        "resultados": resultados
    }


@app.post("/rag")
def rag_endpoint(req: RAGRequest):
    if not groq_client:
        raise HTTPException(status_code=500, detail="GROQ_API_KEY no está configurada en .env")

    t0 = time.perf_counter()
    now = datetime.now(timezone.utc)

    query_vec = [float(x) for x in text_model.encode(req.query, show_progress_bar=False).tolist()]
    vector_filter = build_vector_filter(
        req.estrategia_chunking, req.idioma, req.fecha_desde, req.familia, req.ecosistema
    )
    chunks = retrieve_chunks(query_vec, vector_filter, req.top_k)

    contexto_bloques = []
    for idx, c in enumerate(chunks, start=1):
        titulo = c.get("titulo_documento") or "Documento sin título"
        contexto_bloques.append(f"[Fragmento {idx} | Fuente: {titulo} | Score: {c['score']:.3f}]\n{c['chunk_texto']}")
    contexto_str = "\n\n".join(contexto_bloques) if contexto_bloques else "No se encontraron fragmentos relevantes."

    system_prompt = (
        "Eres un asistente científico especializado en botánica andina y etnobotánica. "
        "Responde en español de forma clara, precisa y estructurada utilizando EXCLUSIVAMENTE "
        "la información proporcionada en el contexto recuperado. Si el contexto no contiene "
        "información suficiente para responder, indícalo explícitamente sin inventar datos."
    )
    user_prompt = f"Contexto recuperado:\n{contexto_str}\n\nPregunta del investigador: {req.query}"

    completion = groq_client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        temperature=0.2,
        max_tokens=700
    )
    respuesta_llm = completion.choices[0].message.content
    latencia_ms = int((time.perf_counter() - t0) * 1000)

    # Registrar consulta en la colección 'consultas' y actualizar historial reciente del usuario
    usuario = db["usuarios"].find_one({"email": req.usuario_email})
    if usuario:
        filtros_limpios = {}
        if req.idioma and req.idioma != "string":
            filtros_limpios["idioma"] = req.idioma
        if req.familia and req.familia != "string":
            filtros_limpios["familia"] = req.familia
        if req.ecosistema and req.ecosistema != "string":
            filtros_limpios["ecosistema"] = req.ecosistema

        consulta_doc = {
            "id_usuario": usuario["_id"],
            "sesion": {"id_sesion": "api-session-default", "inicio": now},
            "texto_consulta": req.query,
            "embedding_consulta": query_vec,
            "filtros": filtros_limpios,
            "estrategia_chunking": req.estrategia_chunking,
            "chunks_recuperados": [
                {
                    "chunk_id": ObjectId(c["_id"]),
                    "score": float(min(1.0, max(0.0, c["score"])))
                }
                for c in chunks
            ],
            "respuesta": respuesta_llm,
            "latencia_ms": int(latencia_ms),
            "fecha": now
        }
        consulta_oid = db["consultas"].insert_one(consulta_doc).inserted_id

        db["usuarios"].update_one(
            {"_id": usuario["_id"]},
            {
                "$push": {
                    "historial_reciente": {
                        "$each": [{"id_consulta": consulta_oid, "texto": req.query, "fecha": now}],
                        "$slice": -10
                    }
                }
            }
        )

    return {
        "query": req.query,
        "estrategia_chunking": req.estrategia_chunking,
        "latencia_ms": latencia_ms,
        "respuesta": respuesta_llm,
        "fuentes_recuperadas": chunks
    }


@app.get("/historial/{email}")
def get_historial(email: str):
    usuario = db["usuarios"].find_one({"email": email}, {"nombre": 1, "rol": 1, "historial_reciente": 1})
    if not usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    usuario["_id"] = str(usuario["_id"])
    for item in usuario.get("historial_reciente", []):
        item["id_consulta"] = str(item["id_consulta"])
    return usuario
