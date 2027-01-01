#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Carátulas (cara delantera) de las acreditaciones WCA.

Uso
---
    python caratulas.py --compid CoriaSoRalAlbur2027
    python caratulas.py --compid CoriaSoRalAlbur2027 --out caratulas.pdf
    python caratulas.py --compid CoriaSoRalAlbur2027 --config ajustes.json
    python caratulas.py --compid CoriaSoRalAlbur2027 --ids 12 34

Necesita acreditaciones.py en la misma carpeta: reutiliza de ahí la descarga
del WCIF, el filtro de personas (roles y asignaciones) y la conversión de
logos a data URI, así que el resultado es coherente con las acreditaciones.

Diseño de cada tarjeta
----------------------
  * Arriba: el nombre de la competición (el "name" del WCIF), en mayúsculas,
    con una línea de acento debajo y, si hay logos en la posición "cabecera",
    dichos logos centrados debajo.
  * Centro: el nombre del competidor en grande, su WCA ID dentro de una
    píldora (se oculta si no tiene) y el registrantId pequeñito debajo.
  * Abajo: los logos repartidos en las posiciones configuradas
    (izquierda / centro / derecha).

Los nombres y títulos largos reducen su tamaño automáticamente para que
quepan en la tarjeta.

Logos
-----
Hay tres logos configurables: "aes", "wca" y "personalizado" (cualquier
imagen propia). Cada uno admite tres variantes de archivo (el AES es PNG y
el WCA es SVG):
    WCALogo_color.svg, WCALogo_white.svg, WCALogo_black.svg
    AESLogo_color.png, AESLogo_white.png, AESLogo_black.png
Por defecto se usan las versiones blancas, pensadas para el fondo oscuro.
También valen rutas completas a cualquier otra imagen.

Tamaño y posición: en "logos_estilo" cada logo admite
  * "alto_mm"    -> altura máxima en mm (0 = el por defecto, 12 mm)
  * "posicion"   -> "izquierda", "centro", "derecha" (pie) o "cabecera"
                    (debajo del título, centrado; varios logos en la misma
                    posición se colocan uno al lado del otro)
Varios logos pueden compartir posición: se muestran en fila.

Nota de implementación: el pie y la fila de cabecera usan display: table en
vez de flexbox porque WeasyPrint estira las imágenes dentro de contenedores
flex y deforma los logos (en el navegador se verían bien, en el PDF no).

Orientación
-----------
"horizontal": true intercambia ancho y alto SOLO en la carátula (formato
apaisado); las acreditaciones de acreditaciones.py no se ven afectadas.

Ajustes (--config, un JSON que sobreescribe lo que quiera de CONFIG)
--------------------------------------------------------------------
    pagina          -> ancho_mm, alto_mm, margen_mm
    horizontal      -> true/false (solo carátula)
    colores         -> fondo, texto, acento (línea superior y borde de la píldora)
    fuente          -> familia tipográfica de toda la tarjeta
    tamanos         -> titulo, nombre, wca_id, reg_id (pt)
    logos           -> aes, wca, personalizado (rutas; "" = no se dibuja)
    logos_estilo    -> aes/wca/personalizado: {alto_mm, posicion}
    textos          -> sin_wca: texto de la píldora cuando no hay WCA ID
                       ("" = ocultar la píldora)
    mayusculas_titulo -> true/false

Nota: el "ajustes.json" que guarda la interfaz de acreditaciones vale como
--config (pagina, colores y fuente coinciden; las claves de tamaños son otras
y se ignoran sin problema).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import acreditaciones as base


# ==========================================================================
# CONFIGURACIÓN por defecto (un JSON con --config puede sobreescribirla)
# ==========================================================================

CONFIG = {
    "pagina": {"ancho_mm": 95, "alto_mm": 135, "margen_mm": 5},
    "horizontal": False,           # true = carátula apaisada (solo carátula)

    "colores": {
        "fondo": "#7b1f2e",
        "texto": "#ffffff",
        "acento": "#ffffff",
    },

    "fuente": "'DejaVu Sans', 'Liberation Sans', Arial, sans-serif",

    "tamanos": {
        "titulo": 17.0,
        "nombre": 26.0,
        "wca_id": 14.0,
        "reg_id": 12.0,
    },

    "logos": {
        "aes": "AESLogo_white.png",       # PNG (también hay _color y _black)
        "wca": "WCALogo_white.svg",       # SVG (también hay _color y _black)
        "personalizado": "",              # imagen propia ("" = sin logo)
    },

    # Tamaño y posición de cada logo:
    #   alto_mm  -> altura máxima en mm (0 = el por defecto, ALTO_LOGO_DEFECTO_MM)
    #   posicion -> "izquierda" / "centro" / "derecha" (pie) o "cabecera"
    #               (centrado bajo el título)
    "logos_estilo": {
        "aes":           {"alto_mm": 0, "posicion": "izquierda"},
        "wca":           {"alto_mm": 0, "posicion": "derecha"},
        "personalizado": {"alto_mm": 0, "posicion": "cabecera"},
    },

    "textos": {"sin_wca": ""},     # "" = sin WCA ID no se dibuja la píldora

    "mayusculas_titulo": True,
}

# A partir de aquí no suele hacer falta tocar nada
# --------------------------------------------------------------------------

ALTO_LOGO_DEFECTO_MM = 12.0
POSICIONES = ("izquierda", "centro", "derecha", "cabecera")

# El pie y la fila de cabecera usan display: table (no flexbox): WeasyPrint
# estira las imágenes dentro de contenedores flex y deforma los logos. Con
# celdas de tabla y altura máxima fija, cada imagen conserva su proporción.
PLANTILLA = r"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>{{ titulo }} — carátulas</title>
<style>
  @page { size: {{ w }}mm {{ h }}mm; margin: 0; }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: #fff; }
  body { font-family: {{ fuente }}; -webkit-print-color-adjust: exact;
         print-color-adjust: exact; }

  .badge {
    width: {{ w }}mm; height: {{ h }}mm; padding: {{ m }}mm;
    background: {{ c.fondo }}; color: {{ c.texto }};
    display: flex; flex-direction: column; overflow: hidden;
    page-break-after: always; break-after: page;
  }
  .badge:last-child { page-break-after: auto; break-after: auto; }

  /* ---- cabecera: nombre de la competición (+ logos en posición cabecera) ---- */
  .cab { flex: 0 0 auto; text-align: center; }
  .cab .titulo { font-size: {{ t_titulo }}pt; font-weight: 800; line-height: 1.12;
                 {% if mayus %}text-transform: uppercase;{% endif %} }
  .cab .linea { height: 0.7mm; width: 38%; margin: 2.6mm auto 0;
                background: {{ c.acento }}; border-radius: 1mm; }
  .cab .cablogos { margin-top: 3mm; }
  .cab .cablogos img { display: inline-block; vertical-align: middle;
                       margin: 0 1.5mm; }

  /* ---- centro: competidor ---- */
  .centro { flex: 1 1 auto; min-height: 0; display: flex; flex-direction: column;
            align-items: center; justify-content: center; gap: 3.4mm; }
  .nombre { font-weight: 800; text-align: center; line-height: 1.08;
            overflow-wrap: break-word; }
  .pildora { border: 0.45mm solid {{ c.acento }}; border-radius: 4mm;
             padding: 1.1mm 5mm; font-size: {{ t.wca_id }}pt; font-weight: 700;
             letter-spacing: 0.06em; }
  .idreg { font-size: {{ t.reg_id }}pt; font-weight: 700;
           letter-spacing: 0.16em; opacity: 0.94; }

  /* ---- pie: logos AES / WCA / personalizado (posición y tamaño libres) ----
     Tabla de tres celdas iguales, alineadas abajo. Las imágenes son
     inline-block y SOLO llevan un máximo de alto: así nunca se deforman. */
  .pie { flex: 0 0 auto; width: 100%; display: table; table-layout: fixed;
         border-collapse: collapse; }
  .pie .celda { display: table-cell; vertical-align: bottom; height: 1px; }
  .pie .celda.izquierda { text-align: left; }
  .pie .celda.centro { text-align: center; }
  .pie .celda.derecha { text-align: right; }
  .pie img { display: inline-block; vertical-align: bottom; }
</style>
</head>
<body>
{% for b in badges %}
<div class="badge">
  <div class="cab">
    <div class="titulo">{{ titulo }}</div>
    <div class="linea"></div>
    {% if slots.cabecera %}
    <div class="cablogos">
      {% for it in slots.cabecera %}
      <img src="{{ it.src }}" style="max-height: {{ it.alto }}mm;" alt="">
      {% endfor %}
    </div>
    {% endif %}
  </div>
  <div class="centro">
    <div class="nombre" style="font-size: {{ b.pt_nombre }}pt;">{{ b.nombre }}</div>
    {% if b.pildora %}<div class="pildora">{{ b.pildora }}</div>{% endif %}
    <div class="idreg">ID&nbsp;{{ b.id }}</div>
  </div>
  <div class="pie">
    {% for pos in ["izquierda", "centro", "derecha"] %}
    <div class="celda {{ pos }}">
      {% for it in slots[pos] %}
      <img src="{{ it.src }}" style="max-height: {{ it.alto }}mm;" alt="">
      {% endfor %}
    </div>
    {% endfor %}
  </div>
</div>
{% endfor %}
</body>
</html>
"""


# ---------------------------------------------------------------- utilidades

def _reducir(texto: str, pt: float, umbral: int, minimo: float) -> float:
    """Reduce el tamaño de letra si el texto es largo, para que quepa."""
    n = len((texto or "").strip())
    if n <= umbral:
        return round(pt, 1)
    return round(max(pt * (umbral / n) ** 0.6, minimo), 1)


def _normalizar_posicion(valor, defecto: str) -> str:
    p = str(valor or "").strip().lower()
    return p if p in POSICIONES else defecto


def _slot_de(ruta: str, estilo: dict, posicion_defecto: str) -> tuple | None:
    """Convierte un logo (ruta + estilo) en (posicion, item) o None."""
    ruta = (ruta or "").strip()
    if not ruta:
        return None
    uri = base.data_uri(ruta)
    if not uri:
        return None
    pos = _normalizar_posicion(estilo.get("posicion"), posicion_defecto)
    alto = float(estilo.get("alto_mm") or 0) or ALTO_LOGO_DEFECTO_MM
    return pos, {"src": uri, "alto": round(alto, 1)}


# ------------------------------------------------------------------- render

def render(wcif: dict, cfg: dict, plantilla: str = PLANTILLA, solo_ids=None) -> str:
    from jinja2 import Template

    # Página: si es horizontal, se intercambian ancho y alto SOLO aquí; el
    # documento de acreditaciones (acreditaciones.py) no se ve afectado.
    pag = {**CONFIG["pagina"], **(cfg.get("pagina") or {})}
    if cfg.get("horizontal"):
        pag["ancho_mm"], pag["alto_mm"] = pag["alto_mm"], pag["ancho_mm"]

    t = {**CONFIG["tamanos"], **(cfg.get("tamanos") or {})}
    c = {**CONFIG["colores"], **(cfg.get("colores") or {})}

    titulo = base.titulo_de(wcif, cfg)
    t_titulo = _reducir(titulo, float(t["titulo"]), umbral=26, minimo=10.0)

    logos = {**CONFIG["logos"], **(cfg.get("logos") or {})}
    estilo = {**CONFIG["logos_estilo"], **(cfg.get("logos_estilo") or {})}

    # Ruta del logo personalizado (compatibilidad con el antiguo "cabecera").
    ruta_pers = (logos.get("personalizado") or logos.get("cabecera") or "").strip()
    estilo_pers = estilo.get("personalizado") or estilo.get("cabecera") or {}

    # Reparto de los tres logos en las cuatro posiciones.
    slots = {"izquierda": [], "centro": [], "derecha": [], "cabecera": []}
    for clave, pos_def in (("aes", "izquierda"), ("wca", "derecha"),
                           ("personalizado", "cabecera")):
        ruta = ruta_pers if clave == "personalizado" else logos.get(clave, "")
        est = estilo_pers if clave == "personalizado" else (estilo.get(clave) or {})
        res = _slot_de(ruta, est, pos_def)
        if res:
            slots[res[0]].append(res[1])

    texto_sin_wca = ((cfg.get("textos") or {}).get("sin_wca") or "").strip()

    badges = []
    personas = sorted(wcif.get("persons", []), key=lambda p: p.get("registrantId") or 0)
    for p in personas:
        pid = p.get("registrantId")
        if pid is None:
            continue
        if solo_ids and pid not in solo_ids:
            continue
        if not base.es_seleccionada(p, cfg):
            continue

        nombre = base.nombre_de(p) or "?"
        wca_id = (p.get("wcaId") or "").strip()
        pildora = wca_id or texto_sin_wca

        badges.append({
            "id": pid,
            "nombre": nombre,
            "pt_nombre": _reducir(nombre, float(t["nombre"]), umbral=16, minimo=12.0),
            "pildora": pildora,
        })

    return Template(plantilla).render(
        badges=badges,
        titulo=titulo,
        t_titulo=t_titulo,
        t=t,
        c=c,
        fuente=cfg.get("fuente") or CONFIG["fuente"],
        w=pag["ancho_mm"],
        h=pag["alto_mm"],
        m=pag["margen_mm"],
        mayus=bool(cfg.get("mayusculas_titulo", True)),
        slots=slots,
    )


# --------------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Genera la cara delantera de las acreditaciones WCA a partir del WCIF.")
    ap.add_argument("--compid", required=True,
                    help="id de la competición, p. ej. CoriaSoRalAlbur2027")
    ap.add_argument("--config", help="JSON con overrides de CONFIG")
    ap.add_argument("--out", help="PDF de salida")
    ap.add_argument("--html", default="caratulas.html", help="HTML de salida")
    ap.add_argument("--ids", nargs="+", type=int, help="solo estas personas (registrantId)")
    args = ap.parse_args(argv)

    cfg = json.loads(json.dumps(CONFIG))
    if args.config:
        cfg = base.merge(cfg, json.loads(Path(args.config).read_text(encoding="utf-8")))

    wcif = base.cargar_wcif(args.compid)
    html = render(wcif, cfg, PLANTILLA, args.ids)

    Path(args.html).write_text(html, encoding="utf-8")
    print(f"HTML: {Path(args.html).resolve()}")

    if args.out:
        try:
            from weasyprint import HTML  # type: ignore
        except Exception:
            pag = {**CONFIG["pagina"], **(cfg.get("pagina") or {})}
            if cfg.get("horizontal"):
                pag["ancho_mm"], pag["alto_mm"] = pag["alto_mm"], pag["ancho_mm"]
            base.sys.stderr.write(
                "WeasyPrint no está disponible: abre el HTML y haz Imprimir > Guardar como PDF "
                f"({pag['ancho_mm']} x {pag['alto_mm']} mm, "
                "escala 100 %, márgenes 0).\n")
        else:
            HTML(string=html).write_pdf(args.out)
            print(f"PDF : {Path(args.out).resolve()}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
