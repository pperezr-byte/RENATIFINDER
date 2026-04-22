# Biblioteca de citaciones basada en RENATI

Aplicacion web en **Python + Streamlit** para:

- guardar trabajos en una biblioteca local
- ver metadatos por separado
- generar citas en **APA 7**, **Vancouver** y **BibTeX**
- exportar la biblioteca a **CSV**
- dejar la estructura lista para conectar la metadata automatica de **RENATI**

## Ejecutar

1. Crear entorno virtual:

```powershell
python -m venv .venv
```

2. Activarlo:

```powershell
.venv\Scripts\Activate.ps1
```

3. Instalar dependencias:

```powershell
pip install -r requirements.txt
```

4. Instalar el navegador de Playwright:

```powershell
playwright install chromium
```

Si `playwright` no se reconoce, usa:

```powershell
python -m playwright install chromium
```

5. Lanzar la app:

```powershell
streamlit run app.py
```

## Que ya puedes hacer

- cargar trabajos manualmente
- importar desde RENATI cuando la captura automatica responda
- preparar una sesion de navegador real para superar verificaciones humanas
- importar desde RENATI con navegador reutilizando esa sesion
- guardar varios trabajos en tabla
- editar o eliminar registros
- separar:
  - titulo
  - autores
  - asesores
  - fecha
  - keywords
  - resumen en espanol
  - abstract en ingles
  - citas APA, Vancouver y BibTeX

## Archivos importantes

- `app.py`: interfaz principal
- `renati_client.py`: cliente de captura para RENATI
- `citation_formatter.py`: generacion de citas
- `data_store.py`: almacenamiento local de la biblioteca
- `playwright_renati.py`: captura con navegador real y sesion guardada
- `library_data.json`: base local creada por la app
- `library_export.csv`: exportacion de la biblioteca
- `renati_storage_state.json`: sesion guardada del navegador

##  Clonacion 

 La base ya incluye un flujo inicial con Playwright para abrir un navegador real, guardar sesion y reutilizarla en importaciones posteriores. El siguiente ajuste sera endurecer la extraccion de metadatos segun el HTML real que devuelva RENATI en tu entorno.

- Instala Python si no lo tienes.
- Copia la carpeta del proyecto a la laptop.
- Abre PowerShell.
- Entra a la carpeta del proyecto:
- ```cd "RUTA\DE\TU\PROYECTO"```
- Crea un entorno virtual:
- ```python -m venv .venv```
- Actívalo:
- ```.venv\Scripts\Activate.ps1```
- Instala dependencias:
- ```pip install -r requirements.txt```
- Instala Chromium para Playwright:
- ```python -m playwright install chromium```
- Ejecuta la app:
- ```streamlit run app.py```
Con eso ya la usas localmente en esa laptop.
