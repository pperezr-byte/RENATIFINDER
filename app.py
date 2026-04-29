from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import requests
import streamlit as st
import streamlit.components.v1 as components

from citation_formatter import build_citations
from data_store import (
    build_record_from_entry,
    build_csv_content,
    build_table_rows,
    delete_entry,
    export_csv,
    load_library,
    record_to_entry,
    save_library,
    upsert_entry,
)
from google_sheets_store import load_google_sheets_config, save_google_sheets_config
from google_sheets_sync import GoogleSheetsSyncError, sync_library_to_google_sheets
from playwright_renati import PlaywrightRenatiClient
from renati_watch_store import load_renati_watch_config, save_renati_watch_config
from renati_client import RenatiClient, RenatiRecord


EXPORT_FILE = Path("library_export.csv")
ORDERED_METADATA_LABELS = {
    "grado": "Grado",
    "universidad/facultad": "Universidad/facultad",
    "disciplina": "Disciplina",
    "nivel": "Nivel",
    "jurado": "Jurado",
    "universidad": "Universidad",
    "autor(dni)": "Autor(DNI)",
    "tipo de trabajo": "Tipo de trabajo",
    "titulo del trabajo": "Titulo del trabajo",
    "topico o tema": "Topico o tema",
    "fuente": "Fuente",
    "permisos": "Permisos",
    "pais de publicacion": "Pais de publicacion",
    "lenguaje": "Lenguaje",
    "handle": "Handle",
    "formato": "Formato",
    "abstract": "Abstract",
    "fecha de publicacion": "Fecha de publicacion",
    "fecha disponible": "Fecha disponible",
    "autores": "Autores",
    "asesor/tutor": "Asesor/tutor",
}
PRIMARY_DETAIL_FIELDS = [
    "grado",
    "universidad/facultad",
    "disciplina",
    "nivel",
    "jurado",
    "universidad",
    "autor(dni)",
    "tipo de trabajo",
    "titulo del trabajo",
    "topico o tema",
    "fuente",
    "permisos",
    "pais de publicacion",
    "lenguaje",
    "handle",
    "formato",
    "abstract",
    "fecha de publicacion",
    "fecha disponible",
    "autores",
    "asesor/tutor",
]


st.set_page_config(
    page_title="Biblioteca RENATI",
    page_icon="📚",
    layout="wide",
)


def inject_styles() -> None:
    st.markdown(
        """
        <style>
            :root {
                --bg: #f6f1e8;
                --card: #fffaf2;
                --ink: #1f2937;
                --muted: #6b7280;
                --accent: #0f766e;
                --border: #d6c7ac;
            }
            .stApp {
                background:
                    radial-gradient(circle at top left, rgba(15,118,110,0.18), transparent 30%),
                    radial-gradient(circle at top right, rgba(180,83,9,0.14), transparent 26%),
                    linear-gradient(180deg, #fcfaf6 0%, var(--bg) 100%);
                color: var(--ink);
            }
            .hero {
                background: linear-gradient(135deg, rgba(15,118,110,0.96), rgba(17,94,89,0.9));
                color: white;
                padding: 1.4rem 1.6rem;
                border-radius: 22px;
                border: 1px solid rgba(255,255,255,0.15);
                box-shadow: 0 22px 55px rgba(15,118,110,0.18);
                margin-bottom: 1rem;
            }
            .hero h1 {
                margin: 0;
                font-size: 2rem;
                line-height: 1.1;
            }
            .hero p {
                margin: 0.7rem 0 0;
                font-size: 1rem;
                max-width: 58rem;
                color: rgba(255,255,255,0.92);
            }
            .metric-card {
                background: rgba(255,250,242,0.9);
                border: 1px solid var(--border);
                border-radius: 18px;
                padding: 1rem 1.1rem;
                min-height: 108px;
            }
            .mini-label {
                color: var(--muted);
                text-transform: uppercase;
                font-size: 0.72rem;
                letter-spacing: 0.08em;
                margin-bottom: 0.3rem;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def ensure_state() -> None:
    if "client" not in st.session_state:
        st.session_state.client = RenatiClient()
    if "record" not in st.session_state:
        st.session_state.record = None
    if "citations" not in st.session_state:
        st.session_state.citations = {}
    if "last_error" not in st.session_state:
        st.session_state.last_error = ""
    if "refresh_count" not in st.session_state:
        st.session_state.refresh_count = 0
    if "last_source" not in st.session_state:
        st.session_state.last_source = "https://renati.sunedu.gob.pe/handle/renati/3136990"
    if "source_input" not in st.session_state:
        st.session_state.source_input = st.session_state.last_source
    if "search_input" not in st.session_state:
        st.session_state.search_input = ""
    if "library" not in st.session_state:
        st.session_state.library = load_library()
    if "selected_entry_id" not in st.session_state:
        st.session_state.selected_entry_id = st.session_state.library[0]["id"] if st.session_state.library else ""
    if "browser_client" not in st.session_state:
        st.session_state.browser_client = PlaywrightRenatiClient(headed=True)
    if "google_sheets_config" not in st.session_state:
        st.session_state.google_sheets_config = load_google_sheets_config()
    if "last_sync_message" not in st.session_state:
        st.session_state.last_sync_message = ""
    if "renati_watch_config" not in st.session_state:
        st.session_state.renati_watch_config = load_renati_watch_config()
    if "search_result_urls" not in st.session_state:
        st.session_state.search_result_urls = []
    if "last_batch_ids" not in st.session_state:
        st.session_state.last_batch_ids = []
    if "manual_batch_urls" not in st.session_state:
        st.session_state.manual_batch_urls = ""


def persist_library() -> None:
    save_library(st.session_state.library)
    auto_sync_google_sheets()


def save_google_sheets_settings(enabled: bool, spreadsheet_id: str, worksheet_name: str, credentials_path: str) -> None:
    config = {
        "enabled": enabled,
        "spreadsheet_id": spreadsheet_id,
        "worksheet_name": worksheet_name,
        "credentials_path": credentials_path,
    }
    st.session_state.google_sheets_config = config
    save_google_sheets_config(config)


def save_renati_watch_settings(
    enabled: bool,
    collection_urls_text: str,
    search_queries_text: str,
    max_pages_per_collection: int,
) -> None:
    config = {
        "enabled": enabled,
        "collection_urls": [line.strip() for line in collection_urls_text.splitlines() if line.strip()],
        "search_queries": [line.strip() for line in search_queries_text.splitlines() if line.strip()],
        "max_pages_per_collection": max_pages_per_collection,
    }
    st.session_state.renati_watch_config = config
    save_renati_watch_config(config)


def sync_google_sheets_now() -> bool:
    try:
        result = sync_library_to_google_sheets(
            st.session_state.library,
            st.session_state.google_sheets_config,
        )
        st.session_state.last_sync_message = (
            f"Google Sheets actualizado: {result['rows_written']} filas en "
            f"{result['worksheet_name']}."
        )
        return True
    except GoogleSheetsSyncError as exc:
        st.session_state.last_error = str(exc)
        return False
    except Exception as exc:
        st.session_state.last_error = f"Error sincronizando con Google Sheets: {exc}"
        return False


def auto_sync_google_sheets() -> None:
    config = st.session_state.google_sheets_config
    if not bool(config.get("enabled")):
        return
    sync_google_sheets_now()


def schedule_auto_refresh(enabled: bool, seconds: int) -> None:
    if enabled:
        components.html(
            f"""
            <script>
                window.setTimeout(function() {{
                    window.parent.location.reload();
                }}, {seconds * 1000});
            </script>
            """,
            height=0,
        )


def set_active_record(record: RenatiRecord) -> None:
    st.session_state.record = record
    st.session_state.citations = build_citations(record)
    st.session_state.refresh_count += 1


def add_record_to_library(record: RenatiRecord, source_kind: str) -> None:
    entry = record_to_entry(record, source_kind=source_kind)
    st.session_state.library = upsert_entry(st.session_state.library, entry)
    st.session_state.selected_entry_id = str(entry["id"])
    persist_library()
    set_active_record(record)


def add_records_to_library(records: list[RenatiRecord], source_kind: str) -> None:
    batch_ids: list[str] = []
    for record in records:
        entry = record_to_entry(record, source_kind=source_kind)
        st.session_state.library = upsert_entry(st.session_state.library, entry)
        batch_ids.append(str(entry["id"]))
        st.session_state.selected_entry_id = str(entry["id"])
    st.session_state.last_batch_ids = batch_ids
    persist_library()
    if records:
        set_active_record(records[0])


def load_record(source_value: str) -> None:
    try:
        record = st.session_state.client.fetch_record(source_value)
        st.session_state.last_error = ""
        add_record_to_library(record, source_kind="renati")
    except requests.RequestException as exc:
        st.session_state.last_error = f"Error de red consultando RENATI: {exc}"
    except ValueError as exc:
        st.session_state.last_error = str(exc)


def load_record_with_browser(source_value: str) -> None:
    try:
        record = st.session_state.browser_client.fetch_record(source_value)
        st.session_state.last_error = ""
        add_record_to_library(record, source_kind="renati-browser")
    except RuntimeError as exc:
        st.session_state.last_error = str(exc)
    except ValueError as exc:
        st.session_state.last_error = str(exc)


def bootstrap_browser_session(source_value: str) -> None:
    try:
        canonical_source = source_value.strip() or st.session_state.last_source
        st.session_state.browser_client.bootstrap_session(canonical_source)
        st.session_state.last_error = ""
        st.success(
            "Sesion del navegador guardada. Si la verificacion humana aparecio y la completaste, "
            "ya puedes usar la importacion con navegador."
        )
    except RuntimeError as exc:
        st.session_state.last_error = str(exc)
    except ValueError as exc:
        st.session_state.last_error = str(exc)


def search_bulk_urls(query: str, max_pages: int) -> None:
    try:
        st.session_state.search_result_urls = st.session_state.browser_client.search_item_urls(query, max_pages=max_pages)
        st.session_state.last_error = ""
        if not st.session_state.search_result_urls:
            st.warning("No encontre resultados para esa busqueda en RENATI.")
    except RuntimeError as exc:
        st.session_state.last_error = str(exc)
    except ValueError as exc:
        st.session_state.last_error = str(exc)


def import_search_results(source_kind: str = "renati-search") -> None:
    result_urls = list(st.session_state.search_result_urls)
    if not result_urls:
        st.session_state.last_error = "Primero ejecuta la busqueda para obtener resultados."
        return
    imported_records: list[RenatiRecord] = []
    failed_urls: list[str] = []
    for url in result_urls:
        try:
            imported_records.append(st.session_state.browser_client.fetch_record(url))
        except Exception:
            failed_urls.append(url)
    if imported_records:
        add_records_to_library(imported_records, source_kind=source_kind)
        st.success(f"Se importaron {len(imported_records)} trabajos desde la busqueda.")
    if failed_urls:
        st.warning(f"No pude importar {len(failed_urls)} resultados del lote actual.")


def import_direct_item_urls(urls_text: str, source_kind: str = "renati-direct-batch") -> None:
    direct_urls = [line.strip() for line in urls_text.splitlines() if line.strip()]
    if not direct_urls:
        st.session_state.last_error = "Pega al menos una URL directa de RENATI para importar el lote."
        return
    imported_records: list[RenatiRecord] = []
    failed_urls: list[str] = []
    for url in direct_urls:
        try:
            imported_records.append(st.session_state.browser_client.fetch_record(url))
        except Exception:
            failed_urls.append(url)
    if imported_records:
        add_records_to_library(imported_records, source_kind=source_kind)
        st.success(f"Se importaron {len(imported_records)} trabajos desde URLs directas de RENATI.")
    if failed_urls:
        st.warning(f"No pude importar {len(failed_urls)} URLs del lote pegado.")


def create_manual_record(
    title: str,
    authors: str,
    advisors: str,
    institution: str,
    publication_year: str,
    publication_date: str,
    keywords: str,
    handle_url: str,
    abstract_es: str,
    abstract_en: str,
) -> RenatiRecord:
    author_list = split_semicolon_list(authors)
    advisor_list = split_semicolon_list(advisors)
    keyword_list = split_semicolon_list(keywords)
    cleaned_handle = handle_url.strip() or "manual"
    cleaned_title = title.strip() or "Sin titulo"
    cleaned_institution = institution.strip()
    cleaned_publication_date = publication_date.strip() or publication_year.strip()
    ordered_metadata = {
        "grado": "",
        "universidad/facultad": "",
        "disciplina": "",
        "nivel": "",
        "jurado": "",
        "universidad": cleaned_institution,
        "autor(dni)": "",
        "tipo de trabajo": "",
        "titulo del trabajo": cleaned_title,
        "topico o tema": " | ".join(keyword_list),
        "fuente": "",
        "permisos": "",
        "pais de publicacion": "",
        "lenguaje": "",
        "handle": cleaned_handle,
        "formato": "",
        "abstract": abstract_es.strip(),
        "fecha de publicacion": cleaned_publication_date,
        "fecha disponible": "",
        "autores": " | ".join(author_list),
        "asesor/tutor": " | ".join(advisor_list),
    }
    return RenatiRecord(
        source_url=cleaned_handle,
        title=cleaned_title,
        authors=author_list,
        advisors=advisor_list,
        keywords=keyword_list,
        institution=cleaned_institution or None,
        publication_year=publication_year.strip() or None,
        publication_date=cleaned_publication_date or None,
        handle_url=handle_url.strip() or None,
        abstract=abstract_es.strip() or None,
        abstract_en=abstract_en.strip() or None,
        ordered_metadata=ordered_metadata,
    )


def split_semicolon_list(value: str) -> list[str]:
    return [part.strip() for part in value.split(";") if part.strip()]


def get_selected_entry() -> dict[str, object] | None:
    selected_id = st.session_state.selected_entry_id
    for entry in st.session_state.library:
        if entry["id"] == selected_id:
            return entry
    return None


def select_entry(entry_id: str) -> None:
    st.session_state.selected_entry_id = entry_id
    entry = get_selected_entry()
    if entry:
        set_active_record(build_record_from_entry(entry))


def render_sidebar() -> tuple[bool, int]:
    with st.sidebar:
        st.header("Control")
        auto_refresh = st.toggle(
            "Autoactualizar",
            value=False,
            help="Recarga la pagina automaticamente para revisar cambios.",
        )
        refresh_seconds = st.slider(
            "Delay de refresco (segundos)",
            min_value=5,
            max_value=60,
            value=10,
            step=5,
        )
        st.caption(
            "La biblioteca ya guarda tus registros en un archivo local JSON para que "
            "no se pierdan al reiniciar la app."
        )
        st.divider()
        st.subheader("Google Sheets")
        with st.form("google_sheets_config_form"):
            sheets_enabled = st.toggle(
                "Sincronizacion automatica",
                value=bool(st.session_state.google_sheets_config.get("enabled", False)),
                help="Si esta activa, cada cambio en la biblioteca tambien se refleja en Google Sheets.",
            )
            spreadsheet_id = st.text_input(
                "Spreadsheet ID",
                value=str(st.session_state.google_sheets_config.get("spreadsheet_id", "")),
                help="Es el identificador largo que aparece en la URL del Google Sheet.",
            )
            worksheet_name = st.text_input(
                "Nombre de la hoja",
                value=str(st.session_state.google_sheets_config.get("worksheet_name", "RENATI")),
            )
            credentials_path = st.text_input(
                "Ruta del JSON de servicio",
                value=str(st.session_state.google_sheets_config.get("credentials_path", "service_account.json")),
                help="Archivo JSON de la cuenta de servicio de Google Cloud.",
            )
            save_settings = st.form_submit_button("Guardar configuracion", width="stretch")
        if save_settings:
            save_google_sheets_settings(
                enabled=sheets_enabled,
                spreadsheet_id=spreadsheet_id,
                worksheet_name=worksheet_name,
                credentials_path=credentials_path,
            )
            st.success("Configuracion de Google Sheets guardada.")

        if st.button("Sincronizar ahora con Google Sheets", width="stretch"):
            if sync_google_sheets_now():
                st.success(st.session_state.last_sync_message)
        if st.session_state.last_sync_message:
            st.caption(st.session_state.last_sync_message)
        st.divider()
        st.subheader("Vigilancia RENATI")
        with st.form("renati_watch_config_form"):
            watch_enabled = st.toggle(
                "Descubrir trabajos nuevos",
                value=bool(st.session_state.renati_watch_config.get("enabled", False)),
                help="Busca nuevos trabajos en colecciones de RENATI y los agrega automaticamente a la biblioteca.",
            )
            collection_urls_text = st.text_area(
                "Colecciones RENATI a vigilar",
                value="\n".join(st.session_state.renati_watch_config.get("collection_urls", [])),
                help="Pega una URL de coleccion por linea. Ejemplo: https://renati.sunedu.gob.pe/handle/renati/1704357",
            )
            search_queries_text = st.text_area(
                "Busquedas RENATI a vigilar",
                value="\n".join(st.session_state.renati_watch_config.get("search_queries", [])),
                help="Pega una palabra clave por linea. Ejemplo: mercados virtuales",
            )
            max_pages_per_collection = st.number_input(
                "Paginas por coleccion",
                min_value=1,
                max_value=20,
                value=int(st.session_state.renati_watch_config.get("max_pages_per_collection", 2)),
                step=1,
                help="Cuantas paginas de resultados revisar por cada coleccion.",
            )
            save_watch_settings = st.form_submit_button("Guardar vigilancia", width="stretch")
        if save_watch_settings:
            save_renati_watch_settings(
                enabled=watch_enabled,
                collection_urls_text=collection_urls_text,
                search_queries_text=search_queries_text,
                max_pages_per_collection=int(max_pages_per_collection),
            )
            st.success("Configuracion de vigilancia RENATI guardada.")
    return auto_refresh, refresh_seconds


def render_header() -> None:
    st.markdown(
        """
        <div class="hero">
            <h1>Biblioteca de citaciones basada en RENATI</h1>
            <p>
                Organiza trabajos, metadatos y citas en una sola interfaz. Esta version
                ya permite cargar registros manualmente, almacenarlos en tabla y exportarlos,
                dejando la estructura lista para conectar la metadata automatica de RENATI.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_metrics() -> None:
    total_items = len(st.session_state.library)
    total_manual = sum(1 for item in st.session_state.library if item["source_kind"] == "manual")
    total_renati = sum(1 for item in st.session_state.library if str(item["source_kind"]).startswith("renati"))
    browser_session = "lista" if st.session_state.browser_client.has_session() else "pendiente"
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_metric_card("Trabajos guardados", str(total_items))
    with col2:
        render_metric_card("Cargas manuales", str(total_manual))
    with col3:
        render_metric_card("Importados de RENATI", str(total_renati))
    with col4:
        render_metric_card("Sesion navegador", browser_session)


def render_metric_card(label: str, value: str) -> None:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="mini-label">{label}</div>
            <strong>{value}</strong>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_capture_panel() -> None:
    st.subheader("Captura")
    tabs = st.tabs(["Desde RENATI", "Con navegador", "Busqueda masiva", "URLs directas", "Carga manual"])

    with tabs[0]:
        source_value = st.text_input(
            "Pega una URL o handle de RENATI",
            key="source_input",
            help="Acepta una URL completa, un numero como 3136990 o renati/3136990.",
        )
        search_query = st.text_input(
            "Busqueda rapida opcional",
            key="search_input",
            help="Busca candidatos con un atajo de texto. Puede fallar si el sitio activa anti-bots.",
        )
        c1, c2 = st.columns([0.65, 0.35])
        with c1:
            if st.button("Importar desde RENATI", type="primary", width="stretch"):
                st.session_state.last_source = source_value
                load_record(source_value)
        with c2:
            if st.button("Reintentar captura", width="stretch"):
                st.session_state.last_source = source_value
                load_record(source_value)

        if search_query.strip():
            try:
                candidates = st.session_state.client.search_candidates(search_query)
            except requests.RequestException as exc:
                st.warning(f"No pude ejecutar la busqueda rapida: {exc}")
                candidates = []
            except ValueError as exc:
                st.warning(str(exc))
                candidates = []

            if candidates:
                selected = st.selectbox(
                    "Resultados detectados",
                    options=[""] + [item["url"] for item in candidates],
                    format_func=lambda value: next(
                        (item["title"] for item in candidates if item["url"] == value),
                        "Selecciona un resultado",
                    ) if value else "Selecciona un resultado",
                )
                if selected and st.button("Usar resultado sugerido", width="stretch"):
                    st.session_state.source_input = selected
                    st.session_state.last_source = selected
                    st.rerun()

    with tabs[1]:
        st.caption(
            "Usa esta opcion cuando el sitio active verificacion anti-bots. "
            "Abre un navegador real, te permite completar la verificacion una vez y guarda la sesion."
        )
        source_value = st.text_input(
            "URL o handle para preparar la sesion/importar",
            key="browser_source_input",
            value=st.session_state.last_source,
        )
        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("1. Preparar sesion", width="stretch"):
                st.session_state.last_source = source_value
                bootstrap_browser_session(source_value)
        with c2:
            if st.button("2. Importar con navegador", type="primary", width="stretch"):
                st.session_state.last_source = source_value
                load_record_with_browser(source_value)
        with c3:
            if st.button("Borrar sesion guardada", width="stretch"):
                st.session_state.browser_client.clear_session()
                st.success("Sesion eliminada.")
                st.rerun()

        st.info(
            "Flujo recomendado: primero `Preparar sesion`, completa cualquier verificacion en la ventana "
            "del navegador, espera a que cargue el registro y luego usa `Importar con navegador`."
        )

    with tabs[2]:
        st.caption(
            "Busca trabajos dentro de RENATI por palabra clave, detecta todos los resultados "
            "que aparezcan en las paginas revisadas y luego carga toda su metadata a la biblioteca."
        )
        bulk_query = st.text_input(
            "Busqueda masiva en RENATI",
            key="bulk_search_query",
            value="mercados virtuales",
            help="Ejemplo: mercados virtuales",
        )
        bulk_pages = st.number_input(
            "Paginas de resultados a revisar",
            min_value=1,
            max_value=20,
            value=3,
            step=1,
            help="Cuantas paginas de la busqueda vas a recorrer.",
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button("1. Buscar resultados RENATI", type="primary", width="stretch"):
                search_bulk_urls(bulk_query, int(bulk_pages))
        with c2:
            if st.button("2. Importar metadata del lote", width="stretch"):
                import_search_results()

        if st.session_state.search_result_urls:
            preview_rows = [{"URL detectada": url} for url in st.session_state.search_result_urls]
            st.markdown("**Vista previa de URLs encontradas**")
            st.dataframe(preview_rows, width="stretch", hide_index=True)
            st.caption(f"Resultados detectados en el lote actual: {len(st.session_state.search_result_urls)}")

    with tabs[3]:
        st.caption(
            "Si ya tienes los links directos de RENATI con formato `/item/...`, pegarlos aqui es la forma "
            "mas robusta de importar metadata en lote usando tu sesion actual del navegador."
        )
        direct_urls_text = st.text_area(
            "URLs directas de RENATI",
            key="manual_batch_urls",
            help="Pega una URL `/item/...` por linea.",
            height=180,
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Importar lote desde URLs directas", type="primary", width="stretch"):
                import_direct_item_urls(direct_urls_text)
        with c2:
            if st.button("Limpiar lote pegado", width="stretch"):
                st.session_state.manual_batch_urls = ""
                st.rerun()

        preview_urls = [line.strip() for line in direct_urls_text.splitlines() if line.strip()]
        if preview_urls:
            st.markdown("**Vista previa de URLs pegadas**")
            st.dataframe(
                [{"URL directa": url} for url in preview_urls],
                width="stretch",
                hide_index=True,
            )

    with tabs[4]:
        with st.form("manual_library_form"):
            title = st.text_input("Titulo")
            authors = st.text_input(
                "Autores",
                help="Separalos con punto y coma. Ejemplo: Perez, Juan; Gomez, Ana",
            )
            advisors = st.text_input("Asesores", help="Separalos con punto y coma.")
            institution = st.text_input("Institucion")
            publication_year = st.text_input("Ano")
            publication_date = st.text_input("Fecha completa")
            keywords = st.text_input("Keywords", help="Separalas con punto y coma.")
            handle_url = st.text_input("URL o handle")
            abstract_es = st.text_area("Resumen en espanol")
            abstract_en = st.text_area("Abstract en ingles")
            submitted = st.form_submit_button("Guardar trabajo", width="stretch")

        if submitted:
            record = create_manual_record(
                title=title,
                authors=authors,
                advisors=advisors,
                institution=institution,
                publication_year=publication_year,
                publication_date=publication_date,
                keywords=keywords,
                handle_url=handle_url,
                abstract_es=abstract_es,
                abstract_en=abstract_en,
            )
            add_record_to_library(record, source_kind="manual")
            st.session_state.last_error = ""
            st.success("Trabajo guardado en la biblioteca.")


def render_batch_preview() -> None:
    if not st.session_state.last_batch_ids:
        return
    batch_items = [
        item for item in st.session_state.library
        if str(item.get("id")) in set(st.session_state.last_batch_ids)
    ]
    if not batch_items:
        return
    st.subheader("Vista previa del ultimo lote importado")
    st.dataframe(build_table_rows(batch_items), width="stretch", hide_index=True)


def render_library_table() -> None:
    st.subheader("Biblioteca")
    if not st.session_state.library:
        st.info("Todavia no hay trabajos guardados. Puedes empezar con una carga manual.")
        return

    query = st.text_input(
        "Filtrar por titulo, autor, asesor o keyword",
        key="library_filter",
        help="Filtra la tabla sin borrar datos.",
    ).strip().lower()

    filtered_items = []
    for item in st.session_state.library:
        haystack = " ".join(
            [
                str(item["title"]),
                ", ".join(item["authors"]),
                ", ".join(item["advisors"]),
                ", ".join(item["keywords"]),
                str(item["institution"]),
                str(item["publication_date"]),
                str(item["publication_year"]),
            ]
        ).lower()
        if not query or query in haystack:
            filtered_items.append(item)

    rows = build_table_rows(filtered_items)
    st.dataframe(rows, width="stretch", hide_index=True)

    if not filtered_items:
        st.info("No hay coincidencias con el filtro actual.")
        csv_content = build_csv_content(st.session_state.library)
        export_csv(st.session_state.library, EXPORT_FILE)
        st.download_button(
            "Descargar biblioteca CSV",
            data=csv_content,
            file_name="biblioteca_renati.csv",
            mime="text/csv",
            width="stretch",
        )
        return

    c1, c2 = st.columns([0.55, 0.45])
    entry_options = [item["id"] for item in filtered_items]
    with c1:
        selected_id = st.selectbox(
            "Selecciona un trabajo para ver detalle o editar",
            options=entry_options,
            format_func=lambda value: next(
                (f'{item["title"]} ({item["publication_year"] or "s/f"})' for item in filtered_items if item["id"] == value),
                value,
            ),
        )
        if selected_id and st.button("Abrir detalle", width="stretch"):
            select_entry(selected_id)
            st.rerun()
    with c2:
        csv_content = build_csv_content(st.session_state.library)
        export_csv(st.session_state.library, EXPORT_FILE)
        st.download_button(
            "Descargar biblioteca CSV",
            data=csv_content,
            file_name="biblioteca_renati.csv",
            mime="text/csv",
            width="stretch",
        )


def render_detail_panel() -> None:
    st.subheader("Detalle del trabajo")
    entry = get_selected_entry()
    if not entry:
        st.info("Selecciona un trabajo desde la biblioteca para ver sus metadatos y citas.")
        return

    record = build_record_from_entry(entry)
    citations = {
        "APA 7": str(entry["apa"]),
        "BibTeX": str(entry["bibtex"]),
    }

    left, right = st.columns([1.05, 0.95])
    with left:
        ordered_metadata = entry.get("ordered_metadata", {})
        for field in PRIMARY_DETAIL_FIELDS:
            field_label = ORDERED_METADATA_LABELS[field]
            st.write(f"**{field_label}:** {ordered_metadata.get(field) or 'Sin dato'}")
        st.write(f"**Estado:** {entry['status']}")

    with right:
        for label, citation in citations.items():
            st.markdown(f"**{label}**")
            st.code(citation, language="bibtex" if label == "BibTeX" else "text")
        st.markdown("**URL**")
        st.code(str(entry.get("handle_url") or entry.get("source_url") or "Sin dato"), language="text")
        st.markdown("**Origen**")
        st.code(str(entry["source_kind"]), language="text")

    with st.expander("Editar este trabajo"):
        with st.form("edit_entry_form"):
            title = st.text_input("Titulo", value=record.title)
            authors = st.text_input("Autores", value="; ".join(record.authors))
            advisors = st.text_input("Asesores", value="; ".join(record.advisors))
            institution = st.text_input("Institucion", value=record.institution or "")
            publication_year = st.text_input("Ano", value=record.publication_year or "")
            publication_date = st.text_input("Fecha completa", value=record.publication_date or "")
            keywords = st.text_input("Keywords", value="; ".join(record.keywords))
            handle_url = st.text_input("URL o handle", value=record.handle_url or record.source_url)
            abstract_es = st.text_area("Resumen en espanol", value=record.abstract or "")
            abstract_en = st.text_area("Abstract en ingles", value=record.abstract_en or "")
            c1, c2 = st.columns(2)
            with c1:
                save_changes = st.form_submit_button("Guardar cambios", width="stretch")
            with c2:
                delete_current = st.form_submit_button("Eliminar trabajo", width="stretch")

        if save_changes:
            updated_record = create_manual_record(
                title=title,
                authors=authors,
                advisors=advisors,
                institution=institution,
                publication_year=publication_year,
                publication_date=publication_date,
                keywords=keywords,
                handle_url=handle_url,
                abstract_es=abstract_es,
                abstract_en=abstract_en,
            )
            entry = record_to_entry(updated_record, source_kind=str(entry["source_kind"]))
            entry["id"] = st.session_state.selected_entry_id
            entry["status"] = "editado"
            st.session_state.library = upsert_entry(st.session_state.library, entry)
            persist_library()
            set_active_record(updated_record)
            st.success("Trabajo actualizado.")
            st.rerun()

        if delete_current:
            st.session_state.library = delete_entry(st.session_state.library, st.session_state.selected_entry_id)
            persist_library()
            st.session_state.selected_entry_id = st.session_state.library[0]["id"] if st.session_state.library else ""
            st.session_state.record = None
            st.session_state.citations = {}
            st.success("Trabajo eliminado de la biblioteca.")
            st.rerun()


def main() -> None:
    inject_styles()
    ensure_state()
    auto_refresh, refresh_seconds = render_sidebar()
    schedule_auto_refresh(auto_refresh, refresh_seconds)
    render_header()
    render_metrics()
    render_capture_panel()

    if st.session_state.last_error:
        st.error(st.session_state.last_error)

    render_batch_preview()
    render_library_table()
    render_detail_panel()
    st.caption(
        f"Ultima apertura de sesion: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S UTC')} | "
        "Los registros se guardan en library_data.json dentro del proyecto."
    )


if __name__ == "__main__":
    main()
