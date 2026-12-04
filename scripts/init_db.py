import os
import sys
from dotenv import load_dotenv
from pymongo import MongoClient, ASCENDING, DESCENDING, TEXT
from pymongo.operations import SearchIndexModel
from pymongo.errors import OperationFailure

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from schemas.validators import VALIDATORS

load_dotenv()

def init_database():
    uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("DB_NAME", "biorag")

    if not uri:
        print("ERROR: MONGODB_URI no está configurada en .env")
        sys.exit(1)

    client = MongoClient(uri)
    db = client[db_name]
    existing_collections = set(db.list_collection_names())

    print(f"Inicializando base de datos '{db_name}'...")

    # 1. Crear o actualizar validadores $jsonSchema en las 7 colecciones
    for col_name, validator in VALIDATORS.items():
        if col_name not in existing_collections:
            db.create_collection(
                col_name,
                validator=validator,
                validationLevel="strict",
                validationAction="error"
            )
            print(f"  [+] Colección '{col_name}' creada con validación estricta.")
        else:
            db.command({
                "collMod": col_name,
                "validator": validator,
                "validationLevel": "strict",
                "validationAction": "error"
            })
            print(f"  [~] Validador actualizado en colección '{col_name}'.")

    # 2. Crear índices tradicionales (compuestos, texto, únicos)
    print("\nCreando índices tradicionales...")
    db["documentos"].create_index(
        [("fecha", ASCENDING), ("idioma", ASCENDING)],
        name="idx_fecha_idioma"
    )
    db["documentos"].create_index(
        [("contenido_texto", TEXT)],
        name="idx_texto",
        default_language="spanish",
        language_override="idioma"
    )
    db["chunks"].create_index(
        [("doc_id", ASCENDING), ("estrategia_chunking", ASCENDING), ("chunk_index", ASCENDING)],
        name="idx_chunk_unico",
        unique=True
    )
    db["especies"].create_index([("nombre_cientifico", ASCENDING)], name="idx_nombre_cientifico", unique=True)
    db["especies"].create_index([("familia", ASCENDING)], name="idx_familia")
    db["especies"].create_index([("ecosistemas", ASCENDING)], name="idx_ecosistemas")
    db["usuarios"].create_index([("email", ASCENDING)], name="idx_email", unique=True)
    db["consultas"].create_index([("id_usuario", ASCENDING), ("fecha", DESCENDING)], name="idx_usuario_fecha")
    db["evaluaciones"].create_index([("id_consulta", ASCENDING)], name="idx_consulta", unique=True)
    print("  [+] Índices tradicionales creados correctamente.")

    # 3. Crear índices de Atlas Vector Search
    print("\nConfigurando índices de Atlas Vector Search...")
    vector_index_chunks = SearchIndexModel(
        definition={
            "fields": [
                {"type": "vector", "path": "embedding", "numDimensions": 384, "similarity": "cosine"},
                {"type": "filter", "path": "estrategia_chunking"},
                {"type": "filter", "path": "idioma"},
                {"type": "filter", "path": "fecha"},
                {"type": "filter", "path": "familias"},
                {"type": "filter", "path": "ecosistemas"}
            ]
        },
        name="vector_index",
        type="vectorSearch"
    )

    vector_index_imagenes = SearchIndexModel(
        definition={
            "fields": [
                {"type": "vector", "path": "embedding", "numDimensions": 512, "similarity": "cosine"},
                {"type": "filter", "path": "id_especie"}
            ]
        },
        name="vector_index_img",
        type="vectorSearch"
    )

    for col_name, index_model in [("chunks", vector_index_chunks), ("imagenes", vector_index_imagenes)]:
        try:
            existing_search = [idx["name"] for idx in db[col_name].list_search_indexes()]
            if index_model.document["name"] not in existing_search:
                db[col_name].create_search_index(model=index_model)
                print(f"  [+] Índice vectorial '{index_model.document['name']}' enviado a construcción en '{col_name}'.")
            else:
                print(f"  [=] Índice vectorial '{index_model.document['name']}' ya existe en '{col_name}'.")
        except OperationFailure as e:
            print(f"  [!] No se pudo crear '{index_model.document['name']}' por código ({e}). Créalo manualmente en Atlas UI.")

    client.close()
    print("\nInicialización finalizada.")

if __name__ == "__main__":
    init_database()
