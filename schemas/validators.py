VALIDATORS = {
    "usuarios": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["nombre", "email", "rol", "fecha_registro"],
            "properties": {
                "nombre": {"bsonType": "string", "minLength": 2},
                "email": {
                    "bsonType": "string",
                    "pattern": "^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$"
                },
                "rol": {"enum": ["investigador", "administrador"]},
                "historial_reciente": {
                    "bsonType": "array",
                    "maxItems": 10,
                    "items": {
                        "bsonType": "object",
                        "required": ["id_consulta", "texto", "fecha"],
                        "properties": {
                            "id_consulta": {"bsonType": "objectId"},
                            "texto": {"bsonType": "string", "minLength": 1},
                            "fecha": {"bsonType": "date"}
                        }
                    }
                },
                "fecha_registro": {"bsonType": "date"}
            }
        }
    },
    "especies": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["nombre_cientifico", "familia", "genero", "rangos_altitudinales"],
            "properties": {
                "nombre_cientifico": {
                    "bsonType": "string",
                    "pattern": "^[A-Z][a-z]+ [a-z-]+$"
                },
                "familia": {"bsonType": "string", "minLength": 2},
                "genero": {"bsonType": "string", "minLength": 2},
                "nombres_comunes": {
                    "bsonType": "array",
                    "items": {"bsonType": "string"}
                },
                "rangos_altitudinales": {
                    "bsonType": "array",
                    "minItems": 1,
                    "items": {
                        "bsonType": "object",
                        "required": ["min", "max"],
                        "properties": {
                            "min": {"bsonType": "int", "minimum": 0, "maximum": 6000},
                            "max": {"bsonType": "int", "minimum": 0, "maximum": 6000}
                        }
                    }
                },
                "ecosistemas": {
                    "bsonType": "array",
                    "items": {"bsonType": "string"}
                },
                "usos": {
                    "bsonType": "array",
                    "items": {
                        "bsonType": "object",
                        "required": ["descripcion", "parte_planta"],
                        "properties": {
                            "descripcion": {"bsonType": "string", "minLength": 2},
                            "parte_planta": {
                                "enum": ["hoja", "flor", "fruto", "raíz", "tallo", "corteza", "semilla", "planta entera"]
                            }
                        }
                    }
                }
            }
        }
    },
    "documentos": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["titulo", "idioma", "fecha", "contenido_texto", "fecha_ingesta"],
            "properties": {
                "titulo": {"bsonType": "string", "minLength": 1},
                "idioma": {"enum": ["es", "en"]},
                "fecha": {"bsonType": "date"},
                "fuente": {"bsonType": "string"},
                "contenido_texto": {"bsonType": "string", "minLength": 1},
                "metadatos": {"bsonType": "object"},
                "id_especies": {
                    "bsonType": "array",
                    "items": {"bsonType": "objectId"}
                },
                "fecha_ingesta": {"bsonType": "date"}
            }
        }
    },
    "imagenes": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["ruta_archivo", "id_especie", "embedding", "modelo"],
            "properties": {
                "doc_id": {"bsonType": "objectId"},
                "id_especie": {"bsonType": "objectId"},
                "ruta_archivo": {"bsonType": "string", "minLength": 1},
                "descripcion": {"bsonType": "string"},
                "etiquetas": {
                    "bsonType": "array",
                    "items": {"bsonType": "string"}
                },
                "metadatos_tecnicos": {
                    "bsonType": "object",
                    "properties": {
                        "formato": {"enum": ["JPEG", "PNG"]},
                        "ancho": {"bsonType": "int", "minimum": 1},
                        "alto": {"bsonType": "int", "minimum": 1},
                        "tamano_bytes": {"bsonType": "int", "minimum": 1}
                    }
                },
                "embedding": {
                    "bsonType": "array",
                    "minItems": 512,
                    "maxItems": 512,
                    "items": {"bsonType": "double"}
                },
                "modelo": {"bsonType": "string", "minLength": 1}
            }
        }
    },
    "chunks": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "doc_id",
                "chunk_index",
                "estrategia_chunking",
                "chunk_texto",
                "n_tokens",
                "embedding",
                "modelo",
                "idioma",
                "fecha",
                "familias",
                "ecosistemas",
                "fecha_ingesta"
            ],
            "properties": {
                "doc_id": {"bsonType": "objectId"},
                "chunk_index": {"bsonType": "int", "minimum": 0},
                "estrategia_chunking": {"enum": ["fixed-size", "sentence-aware", "semantic"]},
                "chunk_texto": {"bsonType": "string", "minLength": 1},
                "n_tokens": {"bsonType": "int", "minimum": 1},
                "embedding": {
                    "bsonType": "array",
                    "minItems": 384,
                    "maxItems": 384,
                    "items": {"bsonType": "double"}
                },
                "modelo": {"bsonType": "string", "minLength": 1},
                "idioma": {"enum": ["es", "en"]},
                "fecha": {"bsonType": "date"},
                "familias": {
                    "bsonType": "array",
                    "items": {"bsonType": "string"}
                },
                "ecosistemas": {
                    "bsonType": "array",
                    "items": {"bsonType": "string"}
                },
                "fecha_ingesta": {"bsonType": "date"}
            }
        }
    },
    "consultas": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["id_usuario", "texto_consulta", "estrategia_chunking", "fecha"],
            "properties": {
                "id_usuario": {"bsonType": "objectId"},
                "sesion": {
                    "bsonType": "object",
                    "required": ["id_sesion", "inicio"],
                    "properties": {
                        "id_sesion": {"bsonType": "string"},
                        "inicio": {"bsonType": "date"}
                    }
                },
                "texto_consulta": {"bsonType": "string", "minLength": 1},
                "embedding_consulta": {
                    "bsonType": "array",
                    "minItems": 384,
                    "maxItems": 384,
                    "items": {"bsonType": "double"}
                },
                "filtros": {"bsonType": "object"},
                "estrategia_chunking": {"enum": ["fixed-size", "sentence-aware", "semantic"]},
                "chunks_recuperados": {
                    "bsonType": "array",
                    "items": {
                        "bsonType": "object",
                        "required": ["chunk_id", "score"],
                        "properties": {
                            "chunk_id": {"bsonType": "objectId"},
                            "score": {"bsonType": "double", "minimum": 0.0, "maximum": 1.0}
                        }
                    }
                },
                "respuesta": {"bsonType": "string"},
                "latencia_ms": {"bsonType": "int", "minimum": 0},
                "fecha": {"bsonType": "date"}
            }
        }
    },
    "evaluaciones": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "id_consulta",
                "faithfulness",
                "answer_relevancy",
                "context_recall",
                "modelo_eval",
                "fecha"
            ],
            "properties": {
                "id_consulta": {"bsonType": "objectId"},
                "faithfulness": {"bsonType": "double", "minimum": 0.0, "maximum": 1.0},
                "answer_relevancy": {"bsonType": "double", "minimum": 0.0, "maximum": 1.0},
                "context_recall": {"bsonType": "double", "minimum": 0.0, "maximum": 1.0},
                "modelo_eval": {"bsonType": "string", "minLength": 1},
                "fecha": {"bsonType": "date"}
            }
        }
    }
}
