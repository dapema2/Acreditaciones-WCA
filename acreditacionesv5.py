#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generador de acreditaciones para competiciones WCA a partir del WCIF.

Instalación
-----------
    pip install requests jinja2 segno
    # opcional, para generar el PDF directamente:
    pip install weasyprint
    # sin weasyprint: se genera el HTML y se imprime desde el navegador
    # (Ctrl+P -> "Guardar como PDF", tamaño personalizado, escala 100 %, márgenes 0)

Ejemplos
--------
    python acreditaciones.py --compid CoriaSoRalAlbur2027 --codigos
    python acreditaciones.py --compid CoriaSoRalAlbur2027 --out acreditaciones.pdf
    python acreditaciones.py --compid CoriaSoRalAlbur2027 --ids 3 15 27 --out pruebas.pdf

El WCIF se descarga de:
    https://www.worldcubeassociation.org/api/v0/competitions/<compid>/wcif

Uso recurrente
--------------
Para cada competición nueva solo cambia el diccionario CONFIG (título, QR, logos)
o pásale un JSON con --config mi_competicion.json. La plantilla y la lógica del
WCIF no se tocan: ese es el "modelo común".

Notas sobre el WCIF
-------------------
* Quién es competidor NO se decide solo por "roles": en el WCIF muchas personas
  no tienen rol "competitor" y se reconocen porque tienen una asignación con
  assignmentCode "competitor". El script acepta ambos casos.
* Las actividades por intentos (FMC, Multi-Blind) tienen códigos del tipo
  "333fm-r1-a1" / "333mbf-r2-a3"; se tratan como rondas.
* Las horas del WCIF suelen ser hora local con sufijo "Z": por defecto no se
  convierten. Si salen desplazadas, pon "convertir_desde_utc": true.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import mimetypes
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

# ==========================================================================
# CONFIGURACIÓN: lo único que cambia entre competiciones
# ==========================================================================

CONFIG = {
    "titulo": "CoriaSoRalAlbur2027",

    # Tamaño del portacredencial (mm) y margen interior
    "pagina": {"ancho_mm": 95, "alto_mm": 135, "margen_mm": 4},

    "colores": {
        "fondo": "#7b1f2e",          # granate de la foto
        "texto": "#ffffff",
        "tabla_fondo": "#ffffff",
        "tabla_texto": "#1a1a1a",
        "tabla_linea": "#7b1f2e",
    },
    "fuente": "'DejaVu Sans', 'Liberation Sans', Arial, sans-serif",

    # Abreviatura de cada evento WCA (id -> texto en la acreditación)
    "eventos": {
        "333": "3x3", "222": "2x2", "444": "4x4", "555": "5x5", "666": "6x6", "777": "7x7",
        "333oh": "3OH", "333bf": "3BLD", "333fm": "FM", "333mbf": "MBLD",
        "444bf": "4BLD", "555bf": "5BLD", "clock": "Clock", "minx": "Megaminx",
        "pyram": "Pyra", "skewb": "Skewb", "sq1": "SQ1", "fto": "FTO",
    },

    # Sufijo del assignmentCode del WCIF -> letra de la acreditación.
    "marcas": {
        "competitor": "C",
        "judge": "J",
        "scrambler": "S",
        "runner": "R",
    },
    "leyenda": [["C", "Competir"], ["J", "Juez"], ["R", "Runner"], ["S", "Mezclador"]],

    # Contenido de los dos QR. Si la URL contiene {id}, se sustituye por el
    # registrantId de cada persona.
    "qr": {
        "grupos": "https://www.worldcubeassociation.org/competitions/CoriaSoRalAlbur2027",
        "resultados": "https://www.worldcubeassociation.org/competitions/CoriaSoRalAlbur2027",
    },

    # Logos: ruta a PNG/SVG. "wca" va entre los dos QR; "otros" al final.
    "logos": {"wca": "", "otros": []},

    # Quién recibe acreditación. Un nombre de esta lista vale como rol
    # (person.roles) O como sufijo de assignmentCode.
    "incluir_roles": ["competitor"],
    "mostrar_nombre": False,           # en la foto solo aparece el ID
    "convertir_desde_utc": False,
    "escala_qr": 10,
}

# ==========================================================================
# A partir de aquí normalmente no hace falta tocar nada
# ==========================================================================

# evento - rN [-aN] [-gN]
ACT_RE = re.compile(r"^([A-Za-z0-9]+)-r(\d+)(?:-a(\d+))?(?:-g(\d+))?$")
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]

WCIF_URL = "https://www.worldcubeassociation.org/api/v0/competitions/{compid}/wcif"


# ---------------------------------------------------------------- utilidades

def merge(base: dict, extra: dict) -> dict:
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            base[k] = merge(base[k], v)
        else:
            base[k] = v
    return base


def cargar_wcif(compid: str) -> dict:
    import requests
    url = WCIF_URL.format(compid=compid.strip())
    print(f"Descargando WCIF: {url}")
    r = requests.get(url, timeout=90)
    r.raise_for_status()
    return r.json()


def nombre_de(persona: dict) -> str:
    n = persona.get("name")
    if isinstance(n, dict):
        return n.get("full") or " ".join(
            x for x in (n.get("givenName"), n.get("familyName")) if x
        )
    return str(n or "")


def hora_de(act: dict, convertir_utc: bool = False):
    s = act.get("startTime")
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if convertir_utc and dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc)
    return dt.replace(tzinfo=None)


def abrev(codigo: str, cfg: dict) -> str:
    c = (codigo or "").strip().lower()
    for clave, letra in cfg.get("marcas", {}).items():
        if c == clave or c.endswith("-" + clave) or c.endswith("_" + clave):
            return letra
    return c[:1].upper()


def coincide_rol(valor: str, rol: str) -> bool:
    c = (valor or "").strip().lower()
    r = rol.strip().lower()
    return c == r or c.endswith("-" + r) or c.endswith("_" + r)


def es_seleccionada(persona: dict, cfg: dict) -> bool:
    """Elegible si tiene uno de los roles pedidos O una asignación con ese código."""
    queridos = cfg.get("incluir_roles", ["competitor"])
    roles = persona.get("roles") or []
    if any(coincide_rol(r, q) for r in roles for q in queridos):
        return True
    for a in persona.get("assignments") or []:
        code = a.get("assignmentCode") or ""
        if any(coincide_rol(code, q) for q in queridos):
            return True
    return False


def data_uri(ruta: str) -> str:
    p = Path(ruta)
    if not p.exists():
        print(f"Aviso: no existe el logo {p}; se omite.", file=sys.stderr)
        return ""
    mime = mimetypes.guess_type(p.name)[0] or "image/png"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode("ascii")


def qr_uri(texto: str, escala: int = 10) -> str:
    import segno
    qr = segno.make(texto, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=escala, border=2)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


# ------------------------------------------------------------- lectura WCIF

def descendientes(act: dict):
    for ch in act.get("childActivities") or []:
        yield ch
        yield from descendientes(ch)


def _match_ronda(act: dict):
    """Devuelve el match si la actividad es ronda/intento (no grupo)."""
    m = ACT_RE.match((act.get("activityCode") or "").strip())
    if m and m.group(4) is None:
        return m
    return None


def construir_filas(wcif: dict, cfg: dict):
    """Devuelve (filas, rondas, grupos).

    filas  : lista ordenada de {id, etiqueta, inicio, dia, pausa}
    rondas : activityId de ronda -> fila
    grupos : activityId de grupo -> (activityId de ronda, numero de grupo)
    """
    filas, rondas, grupos = [], {}, {}

    def procesar(act: dict) -> None:
        m = _match_ronda(act)

        # ¿Esta actividad es la ronda "efectiva"? Lo es si es ronda y ninguna
        # actividad interior suya es también una ronda (p. ej. los intentos
        # 333fm-r1-a1 de FMC cuelgan de 333fm-r1, o al revés).
        if m is not None and not any(_match_ronda(d) for d in descendientes(act)):
            inicio = hora_de(act, cfg.get("convertir_desde_utc", False))
            if inicio is None:
                return
            ev, ronda = m.group(1), int(m.group(2))
            intento = int(m.group(3)) if m.group(3) else None
            etiqueta = f'{cfg.get("eventos", {}).get(ev, ev.upper())} R{ronda}'
            if intento is not None:
                etiqueta += f" A{intento}"
            fila = {
                "id": act.get("id"),
                "codigo": (act.get("activityCode") or "").strip(),
                "etiqueta": etiqueta,
                "inicio": inicio,
                "dia": inicio.date().isoformat(),
                "pausa": False,
            }
            for d in descendientes(act):
                md = ACT_RE.match((d.get("activityCode") or "").strip())
                if md and md.group(4):
                    grupos[d.get("id")] = (act.get("id"), int(md.group(4)))
            filas.append(fila)
            rondas[act.get("id")] = fila
            return

        hijos = act.get("childActivities") or []
        if hijos:                       # contenedor: se baja a sus hijos
            for ch in hijos:
                procesar(ch)
            return

        # pausa / otra actividad
        nombre = (act.get("name") or "").strip()
        if not nombre:
            return
        inicio = hora_de(act, cfg.get("convertir_desde_utc", False))
        if inicio is None:
            return
        filas.append({
            "id": act.get("id"),
            "codigo": (act.get("activityCode") or "").strip(),
            "etiqueta": nombre,
            "inicio": inicio,
            "dia": inicio.date().isoformat(),
            "pausa": True,
        })

    for venue in (wcif.get("schedule") or {}).get("venues", []):
        for room in venue.get("rooms", []):
            for act in room.get("activities", []):
                procesar(act)

    filas.sort(key=lambda f: (f["inicio"], f["pausa"]))
    return filas, rondas, grupos


def agrupar_dias(filas: list) -> list:
    dias = []
    for f in filas:
        if not dias or dias[-1]["fecha"] != f["dia"]:
            fecha = date.fromisoformat(f["dia"])
            dias.append({"fecha": f["dia"], "nombre": DIAS[fecha.weekday()], "filas": []})
        dias[-1]["filas"].append(f)
    return dias


def marcas_persona(persona: dict, rondas: dict, grupos: dict, cfg: dict) -> dict:
    orden = {letra: i for i, (letra, _) in enumerate(cfg.get("leyenda", []))}
    res = defaultdict(list)

    for a in persona.get("assignments") or []:
        aid = a.get("activityId")
        code = a.get("assignmentCode")
        if aid in grupos:
            rid, g = grupos[aid]
            letra = abrev(code, cfg) + str(g)
        elif aid in rondas:
            rid = aid
            letra = abrev(code, cfg)
        else:
            continue
        res[rid].append(letra)

    return {
        rid: sorted(set(v), key=lambda s: (orden.get(s[0], 99), s))
        for rid, v in res.items()
    }


def codigos_desconocidos(wcif: dict, cfg: dict) -> set:
    claves = tuple(cfg.get("marcas", {}).keys())
    out = set()
    for p in wcif.get("persons", []):
        for a in p.get("assignments") or []:
            c = (a.get("assignmentCode") or "").lower()
            if not any(c == k or c.endswith("-" + k) or c.endswith("_" + k) for k in claves):
                out.add(c)
    return out


# ------------------------------------------------------------- diagnóstico

def diagnostico(wcif: dict, cfg: dict) -> None:
    roles, codes, sin_rol = defaultdict(int), defaultdict(int), 0
    for p in wcif.get("persons", []):
        r = p.get("roles") or []
        if not r:
            sin_rol += 1
        for x in r:
            roles[x] += 1
        for a in p.get("assignments") or []:
            codes[a.get("assignmentCode")] += 1

    filas, rondas, grupos = construir_filas(wcif, cfg)
    seleccion = sum(1 for p in wcif.get("persons", []) if es_seleccionada(p, cfg))

    print(f"Competición      : {wcif.get('name') or wcif.get('id')}")
    print(f"Personas         : {len(wcif.get('persons', []))}  (sin rol: {sin_rol})")
    print(f"Roles            : {dict(roles)}")
    print(f"Seleccionadas    : {seleccion}")
    print(f"assignmentCode   : {dict(codes)}")
    print(f"Rondas / grupos  : {len(rondas)} / {len(grupos)}")
    if seleccion == 0:
        print("-> Nadie cumple incluir_roles (ni por rol ni por asignación).")
    desconocidos = codigos_desconocidos(wcif, cfg)
    if desconocidos:
        print(f"AVISO, códigos sin letra asignada: {sorted(desconocidos)}")
        print("       añádelos a CONFIG['marcas'] (clave = sufijo del código).")
    if not codes:
        print("AVISO: no hay asignaciones (tareas) en el WCIF; la columna Tareas saldrá vacía.")
    print("\nHorario detectado:")
    for f in filas:
        marca = "  (pausa)" if f["pausa"] else ""
        print(f'  {f["dia"]}  {f["inicio"].strftime("%H:%M")}  {f["etiqueta"]}{marca}')


# ----------------------------------------------------------------- render

PLANTILLA = r"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>{{ titulo }} — acreditaciones</title>
<style>
  @page { size: {{ w }}mm {{ h }}mm; margin: 0; }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: #fff; }
  body { font-family: {{ fuente }}; color: {{ c.texto }};
         -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  .badge {
    width: {{ w }}mm; height: {{ h }}mm; padding: {{ m }}mm;
    background: {{ c.fondo }}; color: {{ c.texto }};
    display: flex; gap: 2mm; overflow: hidden;
    page-break-after: always; break-after: page;
  }
  .badge:last-child { page-break-after: auto; break-after: auto; }
  .izq { flex: 1 1 auto; min-width: 0; }
  .der { flex: 0 0 {{ der }}mm; width: {{ der }}mm;
         display: flex; flex-direction: column; align-items: center; gap: 1.4mm; }

  table.hor { width: 100%; border-collapse: collapse; table-layout: fixed;
              background: {{ c.tabla_fondo }}; color: {{ c.tabla_texto }};
              font-size: {{ pt }}pt; line-height: 1.15; }
  table.hor th, table.hor td { border: 0.2mm solid {{ c.tabla_linea }};
                               padding: 0.25mm 0.7mm; vertical-align: middle; }
  table.hor th { text-align: center; font-weight: 700; }
  td.hora { white-space: nowrap; }
  td.tareas { text-align: center; font-weight: 700; }
  tr.dia td { text-align: center; font-weight: 700; color: {{ c.fondo }}; background: #ffffff; }
  tr.pausa td { text-align: center; font-style: italic; }

  .id { width: 100%; text-align: right; font-weight: 700; font-size: 8.5pt; line-height: 1; }
  .nombre { width: 100%; text-align: right; font-size: 6.2pt; line-height: 1.1; }
  .qr { width: 100%; }
  .qr .tit { font-size: 5.4pt; font-weight: 700; text-align: center; margin-bottom: 0.4mm; }
  .qr img { width: 100%; display: block; }
  .logo img { max-width: 100%; max-height: 11mm; display: block; margin: 0 auto; }
  .leyenda { width: 100%; margin-top: auto; border: 0.25mm solid {{ c.texto }}; font-size: 5.2pt; }
  .leyenda .lt { text-align: center; font-weight: 700;
                 border-bottom: 0.2mm solid {{ c.texto }}; padding: 0.2mm 0; }
  .leyenda table { width: 100%; border-collapse: collapse; }
  .leyenda td { padding: 0.15mm 0.5mm; }
  .leyenda td.l { font-weight: 700; width: 26%; text-align: center; }
</style>
</head>
<body>
{% for b in badges %}
<div class="badge">
  <div class="izq">
    <table class="hor">
      <colgroup><col style="width:15%"><col><col style="width:28%"></colgroup>
      <thead><tr><th>Hora</th><th>Ronda</th><th>Tareas</th></tr></thead>
      <tbody>
      {% for d in b.dias %}
        <tr class="dia"><td colspan="3">{{ d.nombre }}</td></tr>
        {% for f in d.filas %}
          {% if f.pausa %}
        <tr class="pausa"><td class="hora">{{ f.hora }}</td><td colspan="2">{{ f.etiqueta }}</td></tr>
          {% else %}
        <tr><td class="hora">{{ f.hora }}</td><td>{{ f.etiqueta }}</td><td class="tareas">{{ f.marcas }}</td></tr>
          {% endif %}
        {% endfor %}
      {% endfor %}
      </tbody>
    </table>
  </div>
  <div class="der">
    <div class="id">ID:{{ b.id }}</div>
    {% if b.nombre %}<div class="nombre">{{ b.nombre }}</div>{% endif %}
    <div class="qr"><div class="tit">Grupos</div><img src="{{ b.qr_grupos }}" alt="QR grupos"></div>
    {% if logo_wca %}<div class="logo"><img src="{{ logo_wca }}" alt="WCA"></div>{% endif %}
    <div class="qr"><div class="tit">Resultados</div><img src="{{ b.qr_resultados }}" alt="QR resultados"></div>
    {% for l in logos %}<div class="logo"><img src="{{ l }}" alt=""></div>{% endfor %}
    <div class="leyenda">
      <div class="lt">Leyenda</div>
      <table>{% for letra, txt in leyenda %}<tr><td class="l">{{ letra }}</td><td>{{ txt }}</td></tr>{% endfor %}</table>
    </div>
  </div>
</div>
{% endfor %}
</body>
</html>
"""


def render(wcif: dict, cfg: dict, plantilla: str, solo_ids=None) -> str:
    from jinja2 import Template

    filas, rondas, grupos = construir_filas(wcif, cfg)
    dias = agrupar_dias(filas)

    total = sum(1 + len(d["filas"]) for d in dias)
    pt = min(7.4, max(4.6, 7.4 * 30 / max(total, 1)))

    logos_cfg = cfg.get("logos") or {}
    logo_wca = data_uri(logos_cfg.get("wca", "")) if logos_cfg.get("wca") else ""
    otros = [u for u in (data_uri(p) for p in logos_cfg.get("otros", [])) if u]

    qr_cache: dict = {}

    def qr(url: str) -> str:
        if url not in qr_cache:
            qr_cache[url] = qr_uri(url, cfg.get("escala_qr", 10))
        return qr_cache[url]

    desconocidos = codigos_desconocidos(wcif, cfg)
    if desconocidos:
        print(f"Aviso: códigos de asignación sin letra: {sorted(desconocidos)} "
              f"(añádelos a CONFIG['marcas'])", file=sys.stderr)

    badges = []
    personas = sorted(wcif.get("persons", []), key=lambda p: p.get("registrantId") or 0)
    for p in personas:
        pid = p.get("registrantId")
        if solo_ids and pid not in solo_ids:
            continue
        if not es_seleccionada(p, cfg):
            continue

        marcas = marcas_persona(p, rondas, grupos, cfg)
        dias_p = []
        for d in dias:
            fl = [{
                "hora": f["inicio"].strftime("%H:%M"),
                "etiqueta": f["etiqueta"],
                "pausa": f["pausa"],
                "marcas": "".join(marcas.get(f["id"], [])),
            } for f in d["filas"]]
            dias_p.append({"nombre": d["nombre"], "filas": fl})

        badges.append({
            "id": pid,
            "nombre": nombre_de(p) if cfg.get("mostrar_nombre") else "",
            "dias": dias_p,
            "qr_grupos": qr(cfg["qr"]["grupos"].replace("{id}", str(pid))),
            "qr_resultados": qr(cfg["qr"]["resultados"].replace("{id}", str(pid))),
        })

    return Template(plantilla).render(
        badges=badges,
        titulo=cfg.get("titulo", ""),
        fuente=cfg.get("fuente", "Arial, sans-serif"),
        c=cfg["colores"],
        w=cfg["pagina"]["ancho_mm"],
        h=cfg["pagina"]["alto_mm"],
        m=cfg["pagina"]["margen_mm"],
        der=round(cfg["pagina"]["ancho_mm"] * 0.29, 1),
        pt=round(pt, 2),
        leyenda=cfg.get("leyenda", []),
        logo_wca=logo_wca,
        logos=otros,
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Genera acreditaciones a partir del WCIF de una competición WCA.")
    ap.add_argument("--compid", required=True, help="id de la competición, p. ej. CoriaSoRalAlbur2027")
    ap.add_argument("--config", help="JSON con overrides de CONFIG")
    ap.add_argument("--out", help="PDF de salida")
    ap.add_argument("--html", default="acreditaciones.html", help="HTML de salida")
    ap.add_argument("--ids", nargs="+", type=int, help="solo estas personas (registrantId)")
    ap.add_argument("--codigos", action="store_true",
                    help="diagnóstico: muestra roles, códigos de asignación y horario detectado")
    ap.add_argument("--plantilla", help="plantilla Jinja2 propia")
    args = ap.parse_args(argv)

    cfg = json.loads(json.dumps(CONFIG))
    if args.config:
        cfg = merge(cfg, json.loads(Path(args.config).read_text(encoding="utf-8")))

    wcif = cargar_wcif(args.compid)

    if args.codigos:
        diagnostico(wcif, cfg)
        return 0

    plantilla = Path(args.plantilla).read_text(encoding="utf-8") if args.plantilla else PLANTILLA
    html = render(wcif, cfg, plantilla, args.ids)

    Path(args.html).write_text(html, encoding="utf-8")
    print(f"HTML: {Path(args.html).resolve()}")

    if args.out:
        try:
            from weasyprint import HTML  # type: ignore
        except Exception:
            print("WeasyPrint no está disponible: abre el HTML y haz Imprimir > Guardar como PDF "
                  f"({cfg['pagina']['ancho_mm']} x {cfg['pagina']['alto_mm']} mm, escala 100 %, márgenes 0).",
                  file=sys.stderr)
        else:
            HTML(string=html).write_pdf(args.out)
            print(f"PDF : {Path(args.out).resolve()}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())