# MetadatosStamp — EXIF Watermark (fecha + ubicación)

Web en Streamlit que:
1) Extrae EXIF de una foto (fecha/hora y GPS si existen).
2) Muestra los datos.
3) Estampa esa info sobre la imagen y permite descargar el resultado.

## Despliegue (Streamlit Cloud)
1. Crea **este repo** en GitHub llamado `MetadatosStamp` con `app.py`, `requirements.txt` y (opcional) `README.md`.
2. Entra a https://share.streamlit.io, conecta tu GitHub y selecciona el repo.
3. Main file path: `app.py`
4. Deploy.

## Local
```bash
python -m venv .venv && source .venv/bin/activate   # (Windows: .venv\Scripts\activate)
pip install -r requirements.txt
streamlit run app.py
```

## Notas
- Si la foto no tiene EXIF GPS/fecha, se mostrará “no disponible”.
- Se corrige la orientación EXIF básica (1,3,6,8).
- Soporte HEIC/HEIF con `pillow-heif`.
