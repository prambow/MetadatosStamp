import io
import math
import datetime as dt
from typing import Optional, Tuple, Dict, Any, List

import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ExifTags
import piexif  # lectura cómoda de EXIF (incl. GPS)
try:
    import pillow_heif  # soporte HEIC/HEIF
    pillow_heif.register_heif_opener()
except Exception:
    pass

st.set_page_config(page_title="EXIF Watermark (fecha + ubicación)", page_icon="📷", layout="centered")

# ---------- Utilidades EXIF ----------
def _get_exif_dict(img: Image.Image) -> Optional[Dict[str, Any]]:
    try:
        data = img.info.get("exif")
        if not data:
            return None
        return piexif.load(data)
    except Exception:
        try:
            # fallback: a veces PIL puede tener getexif()
            exif = img.getexif()
            if not exif:
                return None
            # convertir a dict "simulado" (sin GPS estructurado)
            return {"0th": dict(exif)}
        except Exception:
            return None

def _get_orientation_from_pil(img: Image.Image) -> int:
    try:
        exif = img.getexif()
        if not exif:
            return 1
        orientation_tag = next((k for k, v in ExifTags.TAGS.items() if v == "Orientation"), None)
        return int(exif.get(orientation_tag, 1)) if orientation_tag else 1
    except Exception:
        return 1

def _apply_orientation(img: Image.Image) -> Image.Image:
    # Maneja 1, 3, 6, 8 (los más comunes)
    o = _get_orientation_from_pil(img)
    if o == 3:
        return img.rotate(180, expand=True)
    elif o == 6:
        return img.rotate(270, expand=True)
    elif o == 8:
        return img.rotate(90, expand=True)
    return img

def _dms_to_deg(value, ref) -> Optional[float]:
    # value: [(num,den), (num,den), (num,den)] ; ref: 'N','S','E','W'
    try:
        d = value[0][0] / value[0][1]
        m = value[1][0] / value[1][1]
        s = value[2][0] / value[2][1]
        deg = d + (m / 60.0) + (s / 3600.0)
        if ref in [b'S', b'W', 'S', 'W']:
            deg = -deg
        return deg
    except Exception:
        return None

def extract_exif_metadata(img: Image.Image) -> Dict[str, Any]:
    """Devuelve dict con fecha (best effort) y coords (lat, lon) si existen."""
    meta = {"date": None, "lat": None, "lon": None, "raw": None}
    exif = _get_exif_dict(img)
    meta["raw"] = exif

    # Fecha: probar DateTimeOriginal, CreateDate, ModifyDate
    def _try_get_date(exif_dict) -> Optional[str]:
        if not exif_dict:
            return None
        candidates = [
            ("Exif", piexif.ExifIFD.DateTimeOriginal),
            ("Exif", piexif.ExifIFD.CreateDate),
            ("0th", piexif.ImageIFD.DateTime),
        ]
        for ifd_name, key in candidates:
            try:
                if ifd_name in exif_dict and key in exif_dict[ifd_name]:
                    val = exif_dict[ifd_name][key]
                    if isinstance(val, bytes):
                        val = val.decode(errors="ignore")
                    if isinstance(val, str) and val:
                        return val  # típico formato "YYYY:MM:DD HH:MM:SS"
            except Exception:
                pass
        return None

    date_raw = _try_get_date(exif)
    if date_raw:
        # Normalizar a "YYYY-MM-DD HH:MM:SS"
        try:
            parsed = dt.datetime.strptime(date_raw, "%Y:%m:%d %H:%M:%S")
            meta["date"] = parsed.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            meta["date"] = date_raw  # si no parsea, muestra crudo

    # GPS
    try:
        gps_ifd = exif.get("GPS", None) if exif else None
        if gps_ifd:
            lat = None
            lon = None
            if piexif.GPSIFD.GPSLatitude in gps_ifd and piexif.GPSIFD.GPSLatitudeRef in gps_ifd:
                lat = _dms_to_deg(gps_ifd[piexif.GPSIFD.GPSLatitude], gps_ifd[piexif.GPSIFD.GPSLatitudeRef])
            if piexif.GPSIFD.GPSLongitude in gps_ifd and piexif.GPSIFD.GPSLongitudeRef in gps_ifd:
                lon = _dms_to_deg(gps_ifd[piexif.GPSIFD.GPSLongitude], gps_ifd[piexif.GPSIFD.GPSLongitudeRef])
            meta["lat"] = lat
            meta["lon"] = lon
    except Exception:
        pass

    return meta

# ---------- Estampado ----------
def draw_text_box(
    img: Image.Image,
    lines: List[str],
    margin: int = 24,
    pad: int = 16,
    font_size: int = 32,
    pos: str = "bottom_left",  # bottom_left | bottom_right | top_left | top_right
    opacity: int = 160,  # 0-255
) -> Image.Image:
    im = img.convert("RGBA")
    draw = ImageDraw.Draw(im)

    # Fuente: usar default si no hay TTF disponible
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", font_size)
    except Exception:
        font = ImageFont.load_default()

    # Medidas caja
    line_heights = []
    max_w = 0
    for tx in lines:
        w, h = draw.textbbox((0, 0), tx, font=font)[2:]
        max_w = max(max_w, w)
        line_heights.append(h)

    box_w = max_w + 2 * pad
    box_h = sum(line_heights) + (len(lines) - 1) * int(font_size * 0.35) + 2 * pad

    W, H = im.size
    if pos == "bottom_left":
        x0, y0 = margin, H - box_h - margin
    elif pos == "bottom_right":
        x0, y0 = W - box_w - margin, H - box_h - margin
    elif pos == "top_right":
        x0, y0 = W - box_w - margin, margin
    else:  # top_left
        x0, y0 = margin, margin

    # Fondo semitransparente
    overlay = Image.new("RGBA", (box_w, box_h), (0, 0, 0, opacity))
    im.alpha_composite(overlay, (x0, y0))

    # Texto
    y = y0 + pad
    for i, tx in enumerate(lines):
        draw.text((x0 + pad, y), tx, fill=(255, 255, 255, 255), font=font)
        y += line_heights[i] + int(font_size * 0.35)

    return im.convert("RGB")

# ---------- UI ----------
st.title("📷 Estampador EXIF (fecha + ubicación)")

st.caption(
    "Sube una foto, extrae EXIF (fecha y GPS si existe) y genera una copia con esos datos impresos. "
    "Todo se procesa en el servidor de Streamlit; si prefieres 100% local, podemos hacer versión web offline."
)

with st.sidebar:
    st.header("Opciones")
    pos = st.selectbox("Posición de la caja", ["bottom_left", "bottom_right", "top_left", "top_right"], index=0)
    show_date = st.checkbox("Incluir fecha/hora", value=True)
    show_coords = st.checkbox("Incluir coordenadas", value=True)
    font_size = st.slider("Tamaño de fuente", 18, 64, 32, 1)
    opacity = st.slider("Opacidad del fondo", 60, 255, 160, 5)
    margin = st.slider("Margen", 0, 120, 24, 2)
    pad = st.slider("Padding interno", 6, 48, 16, 1)
    max_width = st.number_input("Redimensionar ancho máximo (px, 0 = original)", min_value=0, value=2200, step=100)

uploaded = st.file_uploader("Sube una imagen (JPG/PNG/HEIC...)", type=["jpg", "jpeg", "png", "heic", "heif", "tif", "tiff"], accept_multiple_files=False)

if uploaded:
    # Abrir imagen
    img = Image.open(uploaded)
    img = _apply_orientation(img)

    # Resize (opcional para acelerar)
    if max_width and img.width > max_width:
        scale = max_width / img.width
        new_h = int(img.height * scale)
        img = img.resize((max_width, new_h), Image.LANCZOS)

    # EXIF
    meta = extract_exif_metadata(img)
    date_str = meta.get("date")
    lat, lon = meta.get("lat"), meta.get("lon")

    # Mostrar metadata
    st.subheader("EXIF detectado")
    cols = st.columns(3)
    with cols[0]:
        st.write("**Fecha/hora**")
        st.write(date_str or "—")
    with cols[1]:
        st.write("**Latitud**")
        st.write(f"{lat:.6f}" if isinstance(lat, float) else "—")
    with cols[2]:
        st.write("**Longitud**")
        st.write(f"{lon:.6f}" if isinstance(lon, float) else "—")

    # Preparar líneas a estampar
    lines = []
    if show_date:
        lines.append(f"Fecha: {date_str or '(no disponible)'}")
    if show_coords:
        if isinstance(lat, float) and isinstance(lon, float):
            lines.append(f"Lat: {lat:.6f}  Lon: {lon:.6f}")
        else:
            lines.append("Coordenadas: (no disponibles)")

    # Estampar
    stamped = draw_text_box(
        img=img,
        lines=lines if lines else ["(sin campos seleccionados)"],
        margin=margin,
        pad=pad,
        font_size=font_size,
        pos=pos,
        opacity=opacity,
    )

    st.subheader("Previsualización")
    st.image(stamped, use_column_width=True)

    # Descargar
    buf = io.BytesIO()
    stamped.save(buf, format="JPEG", quality=95)
    st.download_button(
        label="⬇️ Descargar imagen estampada (JPEG)",
        data=buf.getvalue(),
        file_name=(uploaded.name.rsplit(".", 1)[0] + "_exif.jpg"),
        mime="image/jpeg",
    )

    with st.expander("EXIF (raw)"):
        st.json(meta.get("raw") or {})

else:
    st.info("Sube una imagen para comenzar.")
