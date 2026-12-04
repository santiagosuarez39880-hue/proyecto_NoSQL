import os
import re
import json
import numpy as np
from datetime import datetime, timezone
from dotenv import load_dotenv
from PIL import Image
from pymongo import MongoClient, UpdateOne
from sentence_transformers import SentenceTransformer
from langchain_text_splitters import SentenceTransformersTokenTextSplitter

load_dotenv()

TEXT_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
IMAGE_MODEL_NAME = "sentence-transformers/clip-ViT-B-32"
MAX_MODEL_TOKENS = 256


def split_sentences(text: str) -> list[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return []
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ0-9])", clean)
    return [s.strip() for s in sentences if len(s.strip()) > 10]


def count_tokens(tokenizer, text: str) -> int:
    ids = tokenizer.encode(text, add_special_tokens=False)
    return max(1, len(ids))


def truncate_to_max_tokens(tokenizer, text: str, max_tokens: int = MAX_MODEL_TOKENS) -> str:
    ids = tokenizer.encode(text, add_special_tokens=False)
    if len(ids) <= max_tokens:
        return text
    return tokenizer.decode(ids[:max_tokens], skip_special_tokens=True).strip()


def chunk_fixed_size(text: str, token_splitter, tokenizer) -> list[tuple[str, int]]:
    raw_chunks = token_splitter.split_text(text)
    result = []
    for c in raw_chunks:
        c_clean = c.strip()
        if c_clean:
            result.append((c_clean, count_tokens(tokenizer, c_clean)))
    return result


def chunk_sentence_aware(text: str, tokenizer, max_sentences: int = 5, overlap: int = 1) -> list[tuple[str, int]]:
    sentences = split_sentences(text)
    if not sentences:
        t = truncate_to_max_tokens(tokenizer, text)
        return [(t, count_tokens(tokenizer, t))] if t else []

    chunks = []
    step = max(1, max_sentences - overlap)
    for i in range(0, len(sentences), step):
        group = sentences[i : i + max_sentences]
        joined = " ".join(group).strip()
        # Evitar truncamiento silencioso del modelo respetando MAX_MODEL_TOKENS
        if count_tokens(tokenizer, joined) > MAX_MODEL_TOKENS:
            sub = []
            for s in group:
                candidate = (" ".join(sub + [s])).strip()
                if count_tokens(tokenizer, candidate) <= MAX_MODEL_TOKENS:
                    sub.append(s)
                else:
                    if sub:
                        t_sub = " ".join(sub)
                        chunks.append((t_sub, count_tokens(tokenizer, t_sub)))
                    sub = [truncate_to_max_tokens(tokenizer, s)]
            if sub:
                t_sub = " ".join(sub)
                chunks.append((t_sub, count_tokens(tokenizer, t_sub)))
        else:
            chunks.append((joined, count_tokens(tokenizer, joined)))

        if i + max_sentences >= len(sentences):
            break

    return chunks


def chunk_semantic(text: str, text_model: SentenceTransformer, tokenizer, threshold: float = 0.80) -> list[tuple[str, int]]:
    sentences = split_sentences(text)
    if len(sentences) <= 1:
        t = truncate_to_max_tokens(tokenizer, text)
        return [(t, count_tokens(tokenizer, t))] if t else []

    sent_embeddings = text_model.encode(sentences, normalize_embeddings=True, show_progress_bar=False)
    chunks = []
    current_group = [sentences[0]]

    for i in range(1, len(sentences)):
        sim = float(np.dot(sent_embeddings[i - 1], sent_embeddings[i]))
        candidate_text = " ".join(current_group + [sentences[i]])
        candidate_tokens = count_tokens(tokenizer, candidate_text)

        # Agrupar mientras supere el umbral coseno y no exceda el límite de tokens del modelo
        if sim >= threshold and candidate_tokens <= MAX_MODEL_TOKENS:
            current_group.append(sentences[i])
        else:
            final_text = truncate_to_max_tokens(tokenizer, " ".join(current_group))
            chunks.append((final_text, count_tokens(tokenizer, final_text)))
            current_group = [sentences[i]]

    if current_group:
        final_text = truncate_to_max_tokens(tokenizer, " ".join(current_group))
        chunks.append((final_text, count_tokens(tokenizer, final_text)))

    return chunks


def parse_iso_date(date_str: str) -> datetime:
    clean = date_str.replace("Z", "+00:00")
    return datetime.fromisoformat(clean)


def run_ingestion():
    uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("DB_NAME", "biorag")
    if not uri:
        raise RuntimeError("MONGODB_URI no configurada en .env")

    client = MongoClient(uri)
    db = client[db_name]
    now = datetime.now(timezone.utc)

    print("1. Cargando modelos de embeddings multilingües (puede tardar la primera vez)...")
    text_model = SentenceTransformer(TEXT_MODEL_NAME)
    image_model = SentenceTransformer(IMAGE_MODEL_NAME)
    tokenizer = text_model.tokenizer
    token_splitter = SentenceTransformersTokenTextSplitter(
        model_name=TEXT_MODEL_NAME,
        chunk_size=256,
        chunk_overlap=32
    )

    with open("data/processed/especies.json", "r", encoding="utf-8") as f:
        especies_data = json.load(f)
    with open("data/processed/documentos.json", "r", encoding="utf-8") as f:
        documentos_data = json.load(f)
    with open("data/processed/imagenes.json", "r", encoding="utf-8") as f:
        imagenes_data = json.load(f)

    # Limpiar colecciones de datos base para una ingesta limpia e idempotente
    print("2. Limpiando colecciones previas (especies, documentos, imagenes, chunks)...")
    db["chunks"].delete_many({})
    db["imagenes"].delete_many({})
    db["documentos"].delete_many({})
    db["especies"].delete_many({})

    # Insertar usuario base de prueba si no existe
    if db["usuarios"].count_documents({}) == 0:
        db["usuarios"].insert_many([
            {
                "nombre": "Juan José Galeano",
                "email": "juan.galeano60536@ucaldas.edu.co",
                "rol": "administrador",
                "historial_reciente": [],
                "fecha_registro": now
            },
            {
                "nombre": "Santiago Suárez",
                "email": "santiago.suarez39880@ucaldas.edu.co",
                "rol": "investigador",
                "historial_reciente": [],
                "fecha_registro": now
            }
        ])

    # 3. Insertar Especies y mapear nombre_cientifico -> ObjectId
    print(f"3. Insertando {len(especies_data)} especies...")
    res_especies = db["especies"].insert_many(especies_data)
    especie_id_map = {}
    especie_meta_map = {}
    for esp, oid in zip(especies_data, res_especies.inserted_ids):
        especie_id_map[esp["nombre_cientifico"]] = oid
        especie_meta_map[esp["nombre_cientifico"]] = {
            "familia": esp["familia"],
            "ecosistemas": esp.get("ecosistemas", ["bosque andino"])
        }

    # 4. Insertar Documentos y generar Chunks por las 3 estrategias
    print(f"4. Insertando {len(documentos_data)} documentos y vectorizando chunks (3 estrategias)...")
    doc_id_by_species = {}
    total_chunks_inserted = 0

    for idx, doc in enumerate(documentos_data, start=1):
        ref_names = doc.pop("especies_ref", [])
        id_especies = [especie_id_map[name] for name in ref_names if name in especie_id_map]
        familias = sorted({especie_meta_map[name]["familia"] for name in ref_names if name in especie_meta_map}) or ["Sin familia"]
        ecosistemas = sorted({
            eco
            for name in ref_names
            if name in especie_meta_map
            for eco in especie_meta_map[name]["ecosistemas"]
        }) or ["bosque andino"]

        fecha_doc = parse_iso_date(doc["fecha"])
        doc_to_insert = {
            "titulo": doc["titulo"],
            "idioma": doc["idioma"],
            "fecha": fecha_doc,
            "fuente": doc.get("fuente", "Archivo Botánico"),
            "contenido_texto": doc["contenido_texto"],
            "metadatos": doc.get("metadatos", {}),
            "id_especies": id_especies,
            "fecha_ingesta": now
        }
        doc_oid = db["documentos"].insert_one(doc_to_insert).inserted_id

        for name in ref_names:
            doc_id_by_species.setdefault(name, doc_oid)

        texto = doc["contenido_texto"]
        estrategias = {
            "fixed-size": chunk_fixed_size(texto, token_splitter, tokenizer),
            "sentence-aware": chunk_sentence_aware(texto, tokenizer, max_sentences=5, overlap=1),
            "semantic": chunk_semantic(texto, text_model, tokenizer, threshold=0.80)
        }

        chunk_docs = []
        for estrategia_nombre, lista_chunks in estrategias.items():
            if not lista_chunks:
                continue
            textos_batch = [c[0] for c in lista_chunks]
            vectores = text_model.encode(textos_batch, show_progress_bar=False)

            for c_idx, ((c_text, n_tok), vec) in enumerate(zip(lista_chunks, vectores)):
                chunk_docs.append({
                    "doc_id": doc_oid,
                    "chunk_index": int(c_idx),
                    "estrategia_chunking": estrategia_nombre,
                    "chunk_texto": c_text,
                    "n_tokens": int(n_tok),
                    "embedding": [float(x) for x in vec.tolist()],
                    "modelo": "paraphrase-multilingual-MiniLM-L12-v2",
                    "idioma": doc["idioma"],
                    "fecha": fecha_doc,
                    "familias": familias,
                    "ecosistemas": ecosistemas,
                    "fecha_ingesta": now
                })

        if chunk_docs:
            db["chunks"].insert_many(chunk_docs)
            total_chunks_inserted += len(chunk_docs)

        if idx % 20 == 0 or idx == len(documentos_data):
            print(f"   -> Procesados {idx}/{len(documentos_data)} documentos ({total_chunks_inserted} chunks acumulados)")

    # 5. Vectorizar e insertar Imágenes con CLIP multilingüe
    print(f"\n5. Vectorizando e insertando {len(imagenes_data)} imágenes con CLIP...")
    imagenes_docs = []
    for img_item in imagenes_data:
        sci_name = img_item.pop("nombre_cientifico_ref")
        id_especie = especie_id_map.get(sci_name)
        ruta = img_item["ruta_archivo"]

        if not id_especie or not os.path.exists(ruta):
            continue

        pil_img = Image.open(ruta).convert("RGB")
        img_vec = image_model.encode(pil_img, show_progress_bar=False)

        doc_img = {
            "id_especie": id_especie,
            "ruta_archivo": ruta,
            "descripcion": img_item["descripcion"],
            "etiquetas": img_item["etiquetas"],
            "metadatos_tecnicos": img_item["metadatos_tecnicos"],
            "embedding": [float(x) for x in img_vec.tolist()],
            "modelo": "clip-ViT-B-32-multilingual-v1"
        }
        if sci_name in doc_id_by_species:
            doc_img["doc_id"] = doc_id_by_species[sci_name]

        imagenes_docs.append(doc_img)

    if imagenes_docs:
        db["imagenes"].insert_many(imagenes_docs)

    print("\n=== INGESTA COMPLETADA CON ÉXITO ===")
    print(f"Especies:   {db['especies'].count_documents({})}")
    print(f"Documentos: {db['documentos'].count_documents({})}")
    print(f"Imágenes:   {db['imagenes'].count_documents({})}")
    print(f"Chunks:     {db['chunks'].count_documents({})}")
    client.close()


if __name__ == "__main__":
    run_ingestion()
