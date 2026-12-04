import os
import time
from datetime import datetime, timezone
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient
from sentence_transformers import SentenceTransformer

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI")
DB_NAME = os.getenv("DB_NAME", "biorag")
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

ESTRATEGIAS = ["fixed-size", "sentence-aware", "semantic"]

BENCHMARK_QUERIES = [
    {"query": "propiedades medicinales y usos tradicionales de Passiflora edulis", "especie_esperada": "Passiflora edulis", "idioma": "es"},
    {"query": "adaptaciones ecológicas de Espeletia grandiflora en el páramo andino", "especie_esperada": "Espeletia grandiflora", "idioma": "es"},
    {"query": "uso de Cinchona pubescens en el tratamiento de la malaria y alcaloides", "especie_esperada": "Cinchona pubescens", "idioma": "es"},
    {"query": "características botánicas del roble andino Quercus humboldtii", "especie_esperada": "Quercus humboldtii", "idioma": "es"},
    {"query": "palma de cera Ceroxylon quindiuense hábitat y distribución en Colombia", "especie_esperada": "Ceroxylon quindiuense", "idioma": "es"},
    {"query": "medicinal uses and pharmacological properties of Bidens pilosa", "especie_esperada": "Bidens pilosa", "idioma": "en"},
    {"query": "traditional applications of Matricaria chamomilla in herbal medicine", "especie_esperada": "Matricaria chamomilla", "idioma": "en"},
    {"query": "nutritional and medicinal benefits of Physalis peruviana fruit", "especie_esperada": "Physalis peruviana", "idioma": "en"},
    {"query": "botanical description and uses of Smallanthus sonchifolius yacon", "especie_esperada": "Smallanthus sonchifolius", "idioma": "en"},
    {"query": "antimicrobial and traditional medicinal uses of Plantago major", "especie_esperada": "Plantago major", "idioma": "en"},
]


def calcular_estadisticas_chunks(db) -> dict:
    pipeline = [
        {
            "$group": {
                "_id": "$estrategia_chunking",
                "total_chunks": {"$sum": 1},
                "promedio_tokens": {"$avg": "$n_tokens"},
                "min_tokens": {"$min": "$n_tokens"},
                "max_tokens": {"$max": "$n_tokens"},
            }
        },
        {"$sort": {"_id": 1}},
    ]
    stats = {}
    for row in db["chunks"].aggregate(pipeline):
        stats[row["_id"]] = {
            "total_chunks": int(row["total_chunks"]),
            "promedio_tokens": round(float(row["promedio_tokens"]), 2),
            "min_tokens": int(row["min_tokens"]),
            "max_tokens": int(row["max_tokens"]),
        }
    return stats


def obtener_doc_ids_esperados(db, nombre_cientifico: str) -> set[str]:
    esp = db["especies"].find_one({"nombre_cientifico": nombre_cientifico}, {"_id": 1})
    if not esp:
        return set()
    docs = db["documentos"].find({"id_especies": esp["_id"]}, {"_id": 1})
    return {str(d["_id"]) for d in docs}


def evaluar_estrategias():
    if not MONGODB_URI:
        raise RuntimeError("MONGODB_URI no configurada en .env")

    client = MongoClient(MONGODB_URI)
    db = client[DB_NAME]
    model = SentenceTransformer(MODEL_NAME)
    now = datetime.now(timezone.utc)

    print("1. Ejecutando agregación $group sobre colección 'chunks'...")
    stats_chunks = calcular_estadisticas_chunks(db)

    consultas_preparadas = []
    for item in BENCHMARK_QUERIES:
        vec = [float(x) for x in model.encode(item["query"], show_progress_bar=False).tolist()]
        expected_docs = obtener_doc_ids_esperados(db, item["especie_esperada"])
        consultas_preparadas.append({
            **item,
            "query_vec": vec,
            "expected_docs": expected_docs,
        })

    print("2. Evaluando 10 consultas x 3 estrategias de chunking (Hit@5 y latencia)...")
    resultados_estrategia = {}
    evaluaciones_docs = []

    for est in ESTRATEGIAS:
        hits = 0
        latencias = []
        scores_top1 = []
        detalle_queries = []

        for q in consultas_preparadas:
            t0 = time.perf_counter()
            pipeline = [
                {
                    "$vectorSearch": {
                        "index": "vector_index",
                        "path": "embedding",
                        "queryVector": q["query_vec"],
                        "numCandidates": 75,
                        "limit": 5,
                        "filter": {"estrategia_chunking": {"$eq": est}},
                    }
                },
                {"$project": {"doc_id": 1, "score": {"$meta": "vectorSearchScore"}}},
            ]
            top_chunks = list(db["chunks"].aggregate(pipeline))
            lat_ms = (time.perf_counter() - t0) * 1000
            latencias.append(lat_ms)

            top_score = float(top_chunks[0]["score"]) if top_chunks else 0.0
            scores_top1.append(top_score)

            retrieved_doc_ids = {str(c["doc_id"]) for c in top_chunks}
            hit = 1 if (retrieved_doc_ids & q["expected_docs"]) else 0
            hits += hit

            detalle_queries.append({
                "query": q["query"],
                "hit": hit,
                "latencia_ms": round(lat_ms, 1),
                "top_score": round(top_score, 4),
            })

        hit_at_5 = round(hits / len(consultas_preparadas), 3)
        lat_prom = round(sum(latencias) / len(latencias), 1)
        sim_prom = round(sum(scores_top1) / len(scores_top1), 3)
        st = stats_chunks.get(est, {"total_chunks": 0, "promedio_tokens": 0, "min_tokens": 0, "max_tokens": 0})

        resultados_estrategia[est] = {
            **st,
            "hit_at_5": hit_at_5,
            "hits_totales": hits,
            "latencia_promedio_ms": lat_prom,
            "detalle": detalle_queries,
        }

        evaluaciones_docs.append({
            "id_consulta": ObjectId(),
            "faithfulness": float(min(1.0, max(0.0, sim_prom))),
            "answer_relevancy": float(min(1.0, max(0.0, sim_prom))),
            "context_recall": float(hit_at_5),
            "modelo_eval": f"benchmark-chunking-{est}",
            "estrategia_chunking": est,
            "metricas_chunking": {
                "hit_at_5": hit_at_5,
                "latencia_promedio_ms": lat_prom,
                "total_chunks": st["total_chunks"],
                "promedio_tokens": st["promedio_tokens"],
                "min_tokens": st["min_tokens"],
                "max_tokens": st["max_tokens"],
            },
            "detalle_consultas": detalle_queries,
            "fecha": now,
        })

    db["evaluaciones"].delete_many({"estrategia_chunking": {"$exists": True}})
    db["evaluaciones"].insert_many(evaluaciones_docs)

    print("\n" + "=" * 86)
    print(f"{'Estrategia':<16} | {'Chunks':>7} | {'Tok Prom':>8} | {'Min/Max':>9} | {'Hit@5':>7} | {'Latencia (ms)':>13}")
    print("-" * 86)
    for est in ESTRATEGIAS:
        r = resultados_estrategia[est]
        min_max = f"{r['min_tokens']}/{r['max_tokens']}"
        print(
            f"{est:<16} | {r['total_chunks']:>7} | {r['promedio_tokens']:>8.2f} | "
            f"{min_max:>9} | {r['hit_at_5']:>7.3f} | {r['latencia_promedio_ms']:>13.1f}"
        )
    print("=" * 86)
    print("[+] Resultados guardados en la colección 'evaluaciones' de MongoDB Atlas.")
    client.close()


if __name__ == "__main__":
    evaluar_estrategias()