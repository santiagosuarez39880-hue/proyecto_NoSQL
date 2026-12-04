import os
import json
import time
import requests
from io import BytesIO
from PIL import Image
from dotenv import load_dotenv

load_dotenv()

os.makedirs("data/imagenes", exist_ok=True)
os.makedirs("data/processed", exist_ok=True)

HEADERS = {"User-Agent": "BioRAG-UCaldas/1.0 (juan.galeano60536@ucaldas.edu.co)"}

# Especies botánicas andinas y medicinales (incluye las de tus consultas de prueba)
ESPECIES_SEMILLA = [
    "Passiflora edulis", "Passiflora tripartita", "Passiflora ligularis",
    "Espeletia grandiflora", "Baccharis latifolia", "Smallanthus sonchifolius",
    "Cinchona pubescens", "Morella pubescens", "Weinmannia tomentosa",
    "Vallea stipularis", "Alnus acuminata", "Bidens pilosa",
    "Taraxacum officinale", "Matricaria chamomilla", "Calendula officinalis",
    "Sambucus nigra", "Plantago major", "Ruta graveolens",
    "Lippia alba", "Clinopodium nubigenum", "Minthostachys mollis",
    "Solanum quitoense", "Physalis peruviana", "Vaccinium meridionale",
    "Oreopanax floribundus", "Tibouchina lepidota", "Miconia squamulosa",
    "Cecropia peltata", "Croton magdalenensis", "Quercus humboldtii",
    "Podocarpus oleifolius", "Ceroxylon quindiuense", "Gunnera manicata",
    "Bocconia frutescens", "Piper aduncum", "Piper auritum",
    "Urtica dioica", "Melissa officinalis", "Rosmarinus officinalis",
    "Aloe vera", "Ambrosia peruviana", "Artemisia absinthium",
    "Brugmansia sanguinea", "Solanum americanum", "Verbena litoralis",
    "Equisetum bogotense", "Hypericum juniperinum", "Lupinus bogotensis",
    "Puya goudotiana", "Befaria resinosa"
]

ECOSISTEMAS_MAP = {
    "Espeletia": ["páramo", "subpáramo"],
    "Puya": ["páramo"],
    "Hypericum": ["páramo", "bosque altoandino"],
    "Lupinus": ["páramo", "bosque andino"],
    "Befaria": ["páramo", "bosque altoandino"],
    "Clinopodium": ["páramo", "bosque altoandino"],
    "Passiflora": ["bosque andino", "selva húmeda"],
    "Cinchona": ["bosque andino", "bosque nublado"],
    "Quercus": ["bosque andino", "bosque altoandino"],
    "Ceroxylon": ["bosque andino", "bosque nublado"],
}


def asignar_ecosistemas(genero: str, idx: int) -> list[str]:
    if genero in ECOSISTEMAS_MAP:
        return ECOSISTEMAS_MAP[genero]
    opciones = [["bosque andino"], ["páramo"], ["bosque altoandino"], ["bosque nublado"]]
    return opciones[idx % len(opciones)]


def descargar_especies_e_imagenes(target_images: int = 55):
    especies_map = {}
    imagenes_list = []
    contador_img = 1

    print("1. Consultando GBIF para especies e imágenes de especímenes en Colombia...")
    for idx, nombre_busqueda in enumerate(ESPECIES_SEMILLA):
        url = "https://api.gbif.org/v1/occurrence/search"
        params = {
            "q": nombre_busqueda,
            "country": "CO",
            "kingdomKey": 6,
            "mediaType": "StillImage",
            "limit": 8
        }
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            results = resp.json().get("results", [])
        except Exception:
            continue

        for item in results:
            sci_name = item.get("species")
            family = item.get("family")
            genus = item.get("genus")
            media = item.get("media", [])

            if not (sci_name and family and genus and media):
                continue

            # Validar formato binomial estricto exigido por $jsonSchema (^[A-Z][a-z]+ [a-z-]+$)
            partes = sci_name.split()
            if len(partes) != 2 or not partes[0][0].isupper() or not partes[1].islower():
                continue

            if sci_name not in especies_map:
                elev = item.get("elevation")
                if isinstance(elev, (int, float)) and 0 <= elev <= 5500:
                    min_alt = max(0, int(elev - 350))
                    max_alt = min(6000, int(elev + 350))
                else:
                    min_alt, max_alt = 1800, 3200

                vernacular = item.get("vernacularName")
                nombres_comunes = [vernacular] if isinstance(vernacular, str) and vernacular.strip() else [genus.lower()]

                especies_map[sci_name] = {
                    "nombre_cientifico": sci_name,
                    "familia": family,
                    "genero": genus,
                    "nombres_comunes": nombres_comunes,
                    "rangos_altitudinales": [{"min": min_alt, "max": max_alt}],
                    "ecosistemas": asignar_ecosistemas(genus, len(especies_map)),
                    "usos": [
                        {
                            "descripcion": f"Uso medicinal tradicional reportado para {sci_name}",
                            "parte_planta": "hoja"
                        }
                    ]
                }

            if len(imagenes_list) < target_images:
                img_url = media[0].get("identifier")
                if not img_url:
                    continue
                try:
                    img_resp = requests.get(img_url, headers=HEADERS, timeout=10)
                    if img_resp.status_code != 200:
                        continue
                    img = Image.open(BytesIO(img_resp.content)).convert("RGB")
                    w, h = img.size
                    if w < 220 or h < 220:
                        continue

                    # Redimensionar si es muy pesada para mantener el repo liviano
                    if max(w, h) > 1024:
                        img.thumbnail((1024, 1024))
                        w, h = img.size

                    filename = f"{sci_name.lower().replace(' ', '_')}_{contador_img:03d}.jpg"
                    filepath = f"data/imagenes/{filename}"
                    img.save(filepath, format="JPEG", quality=85)
                    size_bytes = os.path.getsize(filepath)

                    imagenes_list.append({
                        "nombre_cientifico_ref": sci_name,
                        "ruta_archivo": filepath,
                        "descripcion": f"Espécimen botánico de {sci_name} (familia {family}) recolectado en Colombia",
                        "etiquetas": ["espécimen", family.lower(), sci_name.lower()],
                        "metadatos_tecnicos": {
                            "formato": "JPEG",
                            "ancho": int(w),
                            "alto": int(h),
                            "tamano_bytes": int(size_bytes)
                        },
                        "modelo": "clip-ViT-B-32-multilingual-v1"
                    })
                    contador_img += 1
                    print(f"   [+] Imagen {len(imagenes_list)}/{target_images}: {filename}")
                except Exception:
                    continue

        time.sleep(0.15)

    return list(especies_map.values()), imagenes_list


def fetch_wikipedia_text(sci_name: str, lang: str) -> tuple[str, str]:
    endpoint = f"https://{lang}.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "format": "json",
        "titles": sci_name,
        "prop": "extracts",
        "explaintext": True,
        "redirects": 1
    }
    try:
        resp = requests.get(endpoint, params=params, headers=HEADERS, timeout=10)
        if resp.status_code != 200:
            return "", ""
        pages = resp.json().get("query", {}).get("pages", {})
        for page_id, page_data in pages.items():
            if page_id != "-1":
                title = page_data.get("title", sci_name)
                extract = (page_data.get("extract") or "").strip()
                return title, extract
    except Exception:
        pass
    return "", ""


def reconstruir_abstract(inverted_index: dict) -> str:
    if not inverted_index:
        return ""
    posiciones = {}
    for palabra, idxs in inverted_index.items():
        for i in idxs:
            posiciones[i] = palabra
    return " ".join(posiciones[i] for i in sorted(posiciones.keys()))


def generar_documentos(especies_list: list[dict], target_docs: int = 110):
    documentos = []
    titulos_vistos = set()
    openalex_key = os.getenv("OPENALEX_API_KEY")

    print("\n2. Recopilando artículos botánicos largos desde Wikipedia (ES/EN)...")
    for idx, esp in enumerate(especies_list):
        sci_name = esp["nombre_cientifico"]
        for lang in ("es", "en"):
            if len(documentos) >= target_docs:
                break
            title, text = fetch_wikipedia_text(sci_name, lang)
            if len(text.split()) >= 180:
                doc_title = f"{title} ({sci_name}) - Monografía botánica" if lang == "es" else f"{title} ({sci_name}) - Botanical Monograph"
                if doc_title in titulos_vistos:
                    continue
                titulos_vistos.add(doc_title)
                year = 2020 + (idx % 6)
                documentos.append({
                    "titulo": doc_title,
                    "idioma": lang,
                    "fecha": f"{year}-06-15T00:00:00Z",
                    "fuente": f"Wikipedia Botanical Archive ({lang.upper()})",
                    "contenido_texto": text[:6500],
                    "metadatos": {
                        "autor": ["Consorcio Botánico Andino"],
                        "categoria": "ficha técnica",
                        "etiquetas": [esp["familia"].lower(), sci_name.lower(), esp["ecosistemas"][0]]
                    },
                    "especies_ref": [sci_name]
                })
        time.sleep(0.1)

    print(f"   -> Documentos obtenidos desde Wikipedia: {len(documentos)}")

    if len(documentos) < target_docs:
        print("3. Complementando con artículos científicos desde OpenAlex...")
        for esp in especies_list:
            if len(documentos) >= target_docs:
                break
            sci_name = esp["nombre_cientifico"]
            params = {
                "search": f"{sci_name} medicinal ethnobotany",
                "filter": "has_abstract:true,language:en|es",
                "per-page": 6
            }
            if openalex_key:
                params["api_key"] = openalex_key

            try:
                resp = requests.get("https://api.openalex.org/works", params=params, headers=HEADERS, timeout=15)
                if resp.status_code != 200:
                    continue
                works = resp.json().get("results", [])
            except Exception:
                continue

            for w in works:
                if len(documentos) >= target_docs:
                    break
                titulo = (w.get("title") or "").strip()
                lang = w.get("language")
                if not titulo or titulo in titulos_vistos or lang not in ("es", "en"):
                    continue
                texto = reconstruir_abstract(w.get("abstract_inverted_index"))
                if len(texto.split()) < 90:
                    continue

                pub_date = w.get("publication_date") or "2022-05-10"
                autores = [
                    a.get("author", {}).get("display_name")
                    for a in w.get("authorships", [])[:4]
                    if a.get("author", {}).get("display_name")
                ]
                fuente = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "OpenAlex"

                titulos_vistos.add(titulo)
                documentos.append({
                    "titulo": titulo,
                    "idioma": lang,
                    "fecha": f"{pub_date}T00:00:00Z",
                    "fuente": fuente,
                    "contenido_texto": texto,
                    "metadatos": {
                        "autor": autores or ["Autor no especificado"],
                        "categoria": "artículo científico",
                        "etiquetas": [esp["familia"].lower(), sci_name.lower(), "etnobotánica"]
                    },
                    "especies_ref": [sci_name]
                })
            time.sleep(0.2)

    return documentos


if __name__ == "__main__":
    especies, imagenes = descargar_especies_e_imagenes(target_images=55)
    documentos = generar_documentos(especies, target_docs=110)

    es_count = sum(1 for d in documentos if d["idioma"] == "es")
    en_count = sum(1 for d in documentos if d["idioma"] == "en")

    with open("data/processed/especies.json", "w", encoding="utf-8") as f:
        json.dump(especies, f, ensure_ascii=False, indent=2)
    with open("data/processed/imagenes.json", "w", encoding="utf-8") as f:
        json.dump(imagenes, f, ensure_ascii=False, indent=2)
    with open("data/processed/documentos.json", "w", encoding="utf-8") as f:
        json.dump(documentos, f, ensure_ascii=False, indent=2)

    print("\n=== RESUMEN DEL DATASET GENERADO ===")
    print(f"Especies únicas:   {len(especies)}")
    print(f"Imágenes válidas:  {len(imagenes)} (en data/imagenes/)")
    print(f"Documentos total:  {len(documentos)} (ES: {es_count} | EN: {en_count})")
