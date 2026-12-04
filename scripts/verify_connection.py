import os
import sys
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ConfigurationError

load_dotenv()

def verify():
    uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("DB_NAME", "biorag")

    if not uri:
        print("ERROR: La variable MONGODB_URI no está definida en .env")
        sys.exit(1)

    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
        server_info = client.server_info()
        print("Conexión exitosa a MongoDB Atlas.")
        print(f"Versión del servidor: {server_info.get('version')}")
        print(f"Bases de datos disponibles: {client.list_database_names()}")

        db = client[db_name]
        print(f"Colecciones en '{db_name}': {db.list_collection_names()}")
        client.close()
    except (ConnectionFailure, ConfigurationError) as e:
        print(f"Fallo de conexión: {e}")
        sys.exit(1)

if __name__ == "__main__":
    verify()
