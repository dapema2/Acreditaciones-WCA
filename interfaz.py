#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Interfaz gráfica (tkinter) para generar acreditaciones y carátulas WCA.

Uso:
    python interfaz.py

Necesita acreditaciones.py, caratulas.py y WCALogo_white.svg en la misma
carpeta. Genera la acreditación igual que el script (misma plantilla y misma
lógica), pero permite cambiar sin tocar código:
  * tamaño de página, tamaños de letra y modo de la tabla (fijo o máximo posible)
  * fuentes
  * colores
  * QR (URL que se genera, o imagen PNG/SVG ya hecha)
  * logos (entre QR, adicionales y el del pie de la columna derecha)
  * ID de la competición y rutas de salida
  * si generar además la carátula (cara delantera): variante, tamaño y
    posición de cada logo (AES, WCA y personalizado), logo propio y
    orientación horizontal (solo la carátula)

Campos con placeholder
----------------------
Los campos que admiten un valor por defecto muestran ese valor como texto
gris dentro del propio campo (placeholder). Un campo vacío (o que solo
muestra el placeholder) significa "usar el valor por defecto del script";
al hacer clic el placeholder desaparece y puedes escribir el tuyo.

Ajustes iniciales
-----------------
Al arrancar, la interfaz carga automáticamente "ajustes.json" si existe en la
carpeta (el que ella misma guarda con "Guardar ajustes JSON"); la clave
"titulo" se ignora, porque el título sale del nombre del WCIF.

El título que aparece en la acreditación y en la carátula es el nombre de la
competición tal como figura en el WCIF; no se configura aquí (se puede forzar
con "titulo" en el JSON de ajustes).

Carátulas
---------
La pestaña "Carátula" controla la cara delantera: si se genera (junto a las
acreditaciones, como caratulas.html / caratulas.pdf), qué variante de logo
se usa (Color, Blanco o Negro; los archivos son AESLogo_{color,white,black}.png
y WCALogo_{color,white,black}.svg), dónde va cada logo (izquierda, centro,
derecha o cabecera, bajo el título), el alto de cada logo en mm, un logo
personalizado propio, la orientación horizontal (que SOLO afecta a la
carátula, no a las acreditaciones) y los tamaños de letra de la carátula.
Página, colores y fuente son los mismos que los de las acreditaciones.

El botón "Guardar ajustes" escribe el JSON que luego puedes pasar al script con
    python acreditaciones.py --compid <id> --config ajustes.json --out acreditaciones.pdf
"""

from __future__ import annotations

import json
import re
import traceback
from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

import acreditaciones as base


ARCHIVO_AJUSTES = "ajustes.json"

CARATULAS_HTML = "caratulas.html"
CARATULAS_PDF = "caratulas.pdf"

COLOR_PLACEHOLDER = "#9a9a9a"
COLOR_TEXTO = "#1a1a1a"

CAMPOS_TAMANO = [
    ("open", "Nombre del open"),
    ("competidor", "Nombre del competidor"),
    ("id", "ID del competidor"),
    ("tabla", "Tabla: tamaño fijo (solo modo fijo)"),
    ("tabla_min", "Tabla: tamaño mínimo"),
    ("tabla_max", "Tabla: tope en modo automático"),
    ("qr_tit", "Títulos de los QR"),
    ("leyenda", "Leyenda (texto)"),
    ("leyenda_tit", "Leyenda (rótulo)"),
]

CAMPOS_COLOR = [
    ("fondo", "Fondo"),
    ("texto", "Texto"),
    ("tabla_fondo", "Fondo de la tabla"),
    ("tabla_texto", "Texto de la tabla"),
    ("tabla_linea", "Líneas de la tabla"),
]

CAMPOS_CARATULA = [
    ("titulo", "Carátula: nombre de la competición"),
    ("nombre", "Carátula: nombre del competidor"),
    ("wca_id", "Carátula: WCA ID"),
    ("reg_id", "Carátula: ID de registro"),
]

# Valores por defecto (para placeholders y para completar campos vacíos).
TAMANOS_CARATULA_DEFECTO = {
    "titulo": 17.0,
    "nombre": 26.0,
    "wca_id": 14.0,
    "reg_id": 12.0,
}
PAGINA_DEFECTO = base.CONFIG["pagina"]
COLORES_DEFECTO = base.CONFIG["colores"]
TAMANOS_DEFECTO = base.CONFIG["tamanos"]

# Variantes de los logos AES (PNG) y WCA (SVG); archivos con nombres en inglés.
VARIANTE_ETIQUETAS = ["Color", "Blanco", "Negro"]
LOGO_AES = {"Color": "AESLogo_color.png",
            "Blanco": "AESLogo_white.png",
            "Negro": "AESLogo_black.png"}
LOGO_WCA = {"Color": "WCALogo_color.svg",
            "Blanco": "WCALogo_white.svg",
            "Negro": "WCALogo_black.svg"}

# Posiciones posibles de cualquier logo de la carátula.
POSICIONES_ETIQUETAS = ["Izquierda", "Centro", "Derecha", "Cabecera"]

FUENTES_SUGERIDAS = [
    "DejaVu Sans, Arial, sans-serif",
    "Arial, sans-serif",
    "Liberation Sans, Arial, sans-serif",
    "Verdana, sans-serif",
    "Tahoma, sans-serif",
    "Georgia, serif",
    "DejaVu Sans Mono, monospace",
    "'Courier New', monospace",
]

# Valores por defecto de los QR (iguales a los del script); se muestran como
# placeholder en los campos. Los marcadores los sustituye el script al generar.
QR_DEFECTO = {
    "grupos": "https://www.competitiongroups.com/competitions/{compid}/persons/{competitor_id}",
    "resultados": "https://www.worldcubeassociation.org/competitions/{compid}/live",
}


# ------------------------------------------------------------ placeholders

class _PHMixin:
    """Comportamiento de placeholder para Entry y Spinbox de tkinter."""

    def _ph_init(self, placeholder: str):
        self._ph_txt = placeholder
        self._ph_activo = False
        self.bind("<FocusIn>", self._ph_focus_in)
        self.bind("<FocusOut>", self._ph_focus_out)
        self.ph_refrescar()

    def _ph_focus_in(self, _):
        if self._ph_activo:
            self._ph_activo = False
            self.delete(0, "end")
            self.configure(foreground=COLOR_TEXTO)

    def _ph_focus_out(self, _):
        self.ph_refrescar()

    def ph_refrescar(self):
        """Muestra el placeholder si el campo está vacío."""
        if self._ph_activo:
            return
        if not self.get():
            self._ph_activo = True
            self.insert(0, self._ph_txt)
            self.configure(foreground=COLOR_PLACEHOLDER)

    def valor(self) -> str:
        """Contenido real: cadena vacía si solo se ve el placeholder."""
        return "" if self._ph_activo else self.get()

    def set_valor(self, texto):
        """Escribe un valor real (o vacía el campo y restaura el placeholder)."""
        self._ph_activo = False
        self.delete(0, "end")
        if str(texto):
            self.insert(0, str(texto))
            self.configure(foreground=COLOR_TEXTO)
        else:
            self.ph_refrescar()


class PHEntry(_PHMixin, ttk.Entry):
    def __init__(self, master, placeholder: str, **kw):
        super().__init__(master, **kw)
        self._ph_init(placeholder)


class PHSpinbox(_PHMixin, ttk.Spinbox):
    def __init__(self, master, placeholder: str, **kw):
        super().__init__(master, **kw)
        self._ph_init(placeholder)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Acreditaciones WCA")
        self.geometry("1000x1000")
        self.cfg = self._cfg_inicial()

        self.vars = {}
        self.var_color = {}
        self.ph = {}                      # clave -> widget con placeholder
        self.var_caratulas = tk.BooleanVar(value=True)
        self.var_horizontal = tk.BooleanVar(value=False)
        self.var_logo_aes = tk.StringVar(value="Blanco")
        self.var_logo_wca = tk.StringVar(value="Blanco")
        self.var_pos_aes = tk.StringVar(value="Izquierda")
        self.var_pos_wca = tk.StringVar(value="Derecha")
        self.var_pos_pers = tk.StringVar(value="Cabecera")

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        nb.add(self._tab_general(), text="Competición")
        nb.add(self._tab_tamanos(), text="Tamaños de letra")
        nb.add(self._tab_colores(), text="Colores")
        nb.add(self._tab_qr(), text="QR y logos")
        nb.add(self._tab_caratula(), text="Carátula")

        barra = ttk.Frame(self)
        barra.pack(fill="x", padx=8, pady=8)
        ttk.Button(barra, text="Vista previa (HTML)", command=self.previa).pack(side="left")
        ttk.Button(barra, text="Generar PDF", command=self.generar).pack(side="left", padx=6)
        ttk.Button(barra, text="Guardar ajustes JSON", command=self.guardar_json).pack(side="left")
        ttk.Button(barra, text="Cargar ajustes JSON", command=self.cargar_json).pack(side="left", padx=6)
        ttk.Button(barra, text="QR por defecto", command=self.restaurar_qr).pack(side="left")
        self.estado = ttk.Label(barra, text="", foreground="#555")
        self.estado.pack(side="right")

        self._volcar_cfg()

    def _cfg_inicial(self) -> dict:
        """CONFIG del script, más ajustes.json si existe (sin la clave titulo)."""
        cfg = json.loads(json.dumps(base.CONFIG))
        ruta = Path(__file__).resolve().parent / ARCHIVO_AJUSTES
        if ruta.exists():
            try:
                datos = json.loads(ruta.read_text(encoding="utf-8"))
                datos.pop("titulo", None)          # el título sale del WCIF
                datos.pop("_compid", None)         # la competición se escribe a mano
                cfg = base.merge(cfg, datos)
            except Exception:
                pass                                # ajustes corruptos: se usan los de serie
        return cfg

    # --------------------------------------------------------- helpers GUI

    def _entry_ph(self, parent, clave, placeholder, ancho=40, fila=0, col=1, sticky="we"):
        """Entry con placeholder, registrado bajo `clave`."""
        if clave not in self.vars:
            self.vars[clave] = tk.StringVar()
        e = PHEntry(parent, placeholder, textvariable=self.vars[clave], width=ancho)
        e.grid(row=fila, column=col, padx=8, sticky=sticky)
        self.ph[clave] = e
        return e

    def _spin_ph(self, parent, clave, placeholder, desde, hasta, paso=0.5, fila=0, col=1):
        """Spinbox con placeholder, registrado bajo `clave`."""
        if clave not in self.vars:
            self.vars[clave] = tk.StringVar()
        s = PHSpinbox(parent, placeholder, from_=desde, to=hasta, increment=paso,
                      width=8, textvariable=self.vars[clave])
        s.grid(row=fila, column=col, sticky="w", padx=8)
        self.ph[clave] = s
        return s

    def _val(self, clave: str) -> str:
        """Valor real de un campo (vacío si solo se ve el placeholder)."""
        w = self.ph.get(clave)
        return w.valor() if w is not None else self.vars.get(clave, tk.StringVar()).get()

    def _refrescar_placeholders(self):
        for w in self.ph.values():
            w.ph_refrescar()

    # ------------------------------------------------------------- pestañas

    def _tab_general(self) -> ttk.Frame:
        f = ttk.Frame(None, padding=12)
        fila = 0

        ttk.Label(f, text="ID de la competición").grid(row=fila, column=0, sticky="w", pady=4)
        self._entry_ph(f, "compid", "", fila=fila)
        fila += 1

        self.vars["fuente"] = tk.StringVar()
        self.vars["fuente_tabla"] = tk.StringVar()
        ttk.Label(f, text="Fuente general").grid(row=fila, column=0, sticky="w", pady=4)
        cb = ttk.Combobox(f, textvariable=self.vars["fuente"], values=FUENTES_SUGERIDAS, width=38)
        cb.grid(row=fila, column=1, sticky="we", padx=8)
        fila += 1
        ttk.Label(f, text="Fuente de la tabla").grid(row=fila, column=0, sticky="w", pady=4)
        self._entry_ph(f, "fuente_tabla", "vacío = la fuente general", fila=fila)
        fila += 1

        self.vars["mostrar_nombre"] = tk.BooleanVar()
        ttk.Checkbutton(f, text="Mostrar el nombre del competidor en la cabecera",
                        variable=self.vars["mostrar_nombre"]).grid(row=fila, column=1, sticky="w", padx=8)
        fila += 1

        ph_pag = {"ancho_mm": str(PAGINA_DEFECTO["ancho_mm"]),
                  "alto_mm": str(PAGINA_DEFECTO["alto_mm"]),
                  "margen_mm": str(PAGINA_DEFECTO["margen_mm"]),
                  "columna_derecha_mm": str(PAGINA_DEFECTO["columna_derecha_mm"])}
        et_pag = {"ancho_mm": "Ancho (mm)", "alto_mm": "Alto (mm)", "margen_mm": "Margen (mm)",
                  "columna_derecha_mm": "Columna QR/leyenda (mm)"}
        for k in ("ancho_mm", "alto_mm", "margen_mm", "columna_derecha_mm"):
            ttk.Label(f, text=et_pag[k]).grid(row=fila, column=0, sticky="w", pady=4)
            self._entry_ph(f, "pag_" + k, ph_pag[k], ancho=10, fila=fila, col=1, sticky="w")
            fila += 1

        ttk.Label(f, text="HTML de salida").grid(row=fila, column=0, sticky="w", pady=4)
        self._entry_ph(f, "html", "acreditaciones.html", fila=fila)
        fila += 1
        ttk.Label(f, text="PDF de salida").grid(row=fila, column=0, sticky="w", pady=4)
        self._entry_ph(f, "pdf", "acreditaciones.pdf", fila=fila)
        fila += 1

        ttk.Label(f, text="El título de la acreditación es el nombre de la competición\n"
                          "tal como aparece en el WCIF (campo \"name\").\n\n"
                          "Los campos en gris son placeholders: su valor por defecto.\n"
                          "Déjalos tal cual (o vacíos) para usar ese valor.",
                  foreground="#555").grid(row=fila, column=0, columnspan=2, sticky="w", pady=(10, 0))

        f.columnconfigure(1, weight=1)
        return f

    def _tab_tamanos(self) -> ttk.Frame:
        f = ttk.Frame(None, padding=12)
        ttk.Label(f, text="Tamaños en puntos (pt)").grid(row=0, column=0, columnspan=3, sticky="w")
        for i, (clave, texto) in enumerate(CAMPOS_TAMANO, start=1):
            ttk.Label(f, text=texto).grid(row=i, column=0, sticky="w", pady=3)
            self._spin_ph(f, "t_" + clave, str(TAMANOS_DEFECTO.get(clave, "")),
                          3, 30, 0.2, fila=i, col=1)
        fila = len(CAMPOS_TAMANO) + 1

        self.var_tabla_auto = tk.BooleanVar()
        ttk.Checkbutton(f, text="Tabla al máximo tamaño posible (desactivar = tamaño fijo)",
                        variable=self.var_tabla_auto).grid(row=fila, column=0, columnspan=3,
                                                           sticky="w", pady=(8, 0))
        fila += 1
        ttk.Label(f, text="Modo automático: se calcula el tamaño para que la tabla llene la hoja\n"
                          "una vez colocados cabecera, QR y leyenda (con tope 'tabla_max').\n"
                          "Modo fijo: parte del tamaño indicado y solo se reduce (hasta 'tabla_min')\n"
                          "si hay demasiadas filas. En ambos modos, si la tabla aún no cabe se\n"
                          "reparte en varias tablas en paralelo (hasta 4).\n\n"
                          "Los tamaños por defecto se ven como placeholder en cada campo.",
                  foreground="#555").grid(row=fila, column=0, columnspan=3, sticky="w", pady=(6, 0))
        return f

    def _tab_colores(self) -> ttk.Frame:
        f = ttk.Frame(None, padding=12)
        for i, (clave, texto) in enumerate(CAMPOS_COLOR):
            ttk.Label(f, text=texto).grid(row=i, column=0, sticky="w", pady=4)
            self._entry_ph(f, "c_" + clave, COLORES_DEFECTO.get(clave, ""), ancho=10,
                           fila=i, col=1, sticky="w")
            ttk.Button(f, text="Elegir…", command=lambda c=clave: self._elegir_color(c)).grid(row=i, column=2)
        ttk.Label(f, text="Vacío (o placeholder) = el color por defecto del script.",
                  foreground="#555").grid(row=len(CAMPOS_COLOR), column=0, columnspan=3,
                                          sticky="w", pady=(8, 0))
        return f

    def _tab_qr(self) -> ttk.Frame:
        f = ttk.Frame(None, padding=12)
        fila = 0

        def campo(etiqueta, clave, placeholder, boton=False):
            nonlocal fila
            ttk.Label(f, text=etiqueta).grid(row=fila, column=0, sticky="w", pady=3)
            self._entry_ph(f, clave, placeholder, ancho=50, fila=fila)
            if boton:
                ttk.Button(f, text="Buscar…",
                           command=lambda c=clave: self._elegir_archivo(self.vars[c])).grid(row=fila, column=2)
            fila += 1

        campo("QR Grupos: URL ({compid} = competición, {competitor_id} = persona)",
              "qr_grupos_url", QR_DEFECTO["grupos"])
        campo("QR Grupos: imagen propia (tiene prioridad)", "qr_grupos_img", "opcional", True)
        campo("QR Resultados: URL ({compid} = competición)",
              "qr_resultados_url", QR_DEFECTO["resultados"])
        campo("QR Resultados: imagen propia", "qr_resultados_img", "opcional", True)
        campo("Logo entre los QR (PNG/SVG)", "logo_wca", "opcional", True)
        campo("Otros logos", "logos_otros", "opcional, separados por ;", True)
        campo("Logo del pie", "logo_pie", "vacío = sin logo", True)

        ttk.Label(f, text="Los QR admiten los marcadores {compid} (id de la competición) y\n"
                          "{competitor_id} (registrantId de cada persona), que se sustituyen\n"
                          "solos al generar. Un campo vacío (o con su placeholder) usa el\n"
                          "valor por defecto del script, que ves escrito en gris en el campo.\n\n"
                          "El logo del pie va abajo del todo, en la columna de los QR y la leyenda.",
                  foreground="#555").grid(row=fila, column=0, columnspan=3, sticky="w", pady=(10, 0))
        f.columnconfigure(1, weight=1)
        return f

    def _tab_caratula(self) -> ttk.Frame:
        f = ttk.Frame(None, padding=12)
        fila = 0

        ttk.Checkbutton(f, text="Generar también las carátulas (cara delantera)",
                        variable=self.var_caratulas).grid(row=fila, column=0, columnspan=4, sticky="w")
        fila += 1
        ttk.Checkbutton(f, text="Carátula horizontal (apaisada; SOLO la carátula,\n"
                                "las acreditaciones siguen en su orientación)",
                        variable=self.var_horizontal).grid(row=fila, column=0, columnspan=4,
                                                           sticky="w", pady=(2, 6))
        fila += 1

        ttk.Label(f, text="Logo", font="-weight bold").grid(row=fila, column=0, sticky="w")
        ttk.Label(f, text="Variante / Archivo", font="-weight bold").grid(row=fila, column=1, sticky="w")
        ttk.Label(f, text="Posición", font="-weight bold").grid(row=fila, column=2, sticky="w")
        ttk.Label(f, text="Alto (mm)", font="-weight bold").grid(row=fila, column=3, sticky="w")
        fila += 1

        def fila_logo(etiqueta):
            nonlocal fila
            ttk.Label(f, text=etiqueta).grid(row=fila, column=0, sticky="w", pady=3)
            fila += 1

        def combo_pos(clave_var, fila_):
            ttk.Combobox(f, textvariable=clave_var, values=POSICIONES_ETIQUETAS,
                         state="readonly", width=10).grid(row=fila_, column=2, sticky="w", padx=4)

        # AES
        fila_logo("Logo AES")
        ttk.Combobox(f, textvariable=self.var_logo_aes, values=VARIANTE_ETIQUETAS,
                     state="readonly", width=10).grid(row=fila - 1, column=1, sticky="w", padx=8)
        combo_pos(self.var_pos_aes, fila - 1)
        self._spin_ph(f, "alto_aes", "12 (defecto)", 0, 40, 0.5, fila=fila - 1, col=3)

        # WCA
        fila_logo("Logo WCA")
        ttk.Combobox(f, textvariable=self.var_logo_wca, values=VARIANTE_ETIQUETAS,
                     state="readonly", width=10).grid(row=fila - 1, column=1, sticky="w", padx=8)
        combo_pos(self.var_pos_wca, fila - 1)
        self._spin_ph(f, "alto_wca", "12 (defecto)", 0, 40, 0.5, fila=fila - 1, col=3)

        # Personalizado
        fila_logo("Logo personalizado")
        self._entry_ph(f, "logo_personalizado", "opcional (PNG/SVG/JPG)", ancho=26,
                       fila=fila - 1, col=1, sticky="we")
        ttk.Button(f, text="Buscar…",
                   command=lambda: self._elegir_archivo(self.vars["logo_personalizado"])
                   ).grid(row=fila - 1, column=2, sticky="w")
        self._spin_ph(f, "alto_personalizado", "12 (defecto)", 0, 40, 0.5,
                      fila=fila - 1, col=3)

        # Posición del logo personalizado (el combo de arriba ocupa col 2/3)
        ttk.Label(f, text="Posición del logo personalizado").grid(row=fila, column=0, sticky="w", pady=4)
        combo_pos(self.var_pos_pers, fila)
        fila += 1

        ttk.Label(f, text="Tamaños en puntos (pt)").grid(row=fila, column=0, columnspan=4,
                                                         sticky="w", pady=(10, 0))
        fila += 1
        for clave, texto in CAMPOS_CARATULA:
            ttk.Label(f, text=texto).grid(row=fila, column=0, sticky="w", pady=3)
            self._spin_ph(f, "t_car_" + clave, str(TAMANOS_CARATULA_DEFECTO.get(clave, "")),
                          5, 40, 0.5, fila=fila, col=1)
            fila += 1

        ttk.Label(f, text="Las carátulas comparten página, colores y fuente con las acreditaciones\n"
                          "(al ponerlas en horizontal se intercambian ancho y alto, solo en la carátula).\n"
                          "Se guardan siempre como " + CARATULAS_HTML + " y " + CARATULAS_PDF + "\n"
                          "en la carpeta de trabajo. La variante 'Blanco' es la adecuada para el\n"
                          "fondo oscuro por defecto; 'Color' y 'Negro' pensadas para fondos claros.\n"
                          "Varios logos pueden compartir posición: salen en fila. La posición\n"
                          "'Cabecera' los centra bajo el título del open.",
                  foreground="#555").grid(row=fila, column=0, columnspan=4, sticky="w", pady=(10, 0))
        return f

    # ------------------------------------------------------------- acciones

    def _elegir_color(self, clave):
        actual = self._val("c_" + clave) or COLORES_DEFECTO.get(clave, "#000000")
        c = colorchooser.askcolor(color=actual)[1]
        if c:
            self.ph["c_" + clave].set_valor(c)

    def _elegir_archivo(self, var):
        ruta = filedialog.askopenfilename(
            title="Elegir archivo",
            filetypes=[("Imágenes", "*.png *.svg *.jpg *.jpeg"), ("Todos", "*.*")])
        if ruta:
            for clave, w in self.ph.items():
                if self.vars.get(clave) is var:
                    w.set_valor(ruta)
                    return
            var.set(ruta)

    def restaurar_qr(self):
        """Deja los QR de Grupos y Resultados con sus valores por defecto."""
        self.ph["qr_grupos_url"].set_valor("")
        self.ph["qr_resultados_url"].set_valor("")
        self.estado.config(text="QR de Grupos y Resultados restaurados a los valores por defecto")

    @staticmethod
    def _pos_valida(valor, defecto: str) -> str:
        return valor if valor in POSICIONES_ETIQUETAS else defecto

    def _volcar_cfg(self):
        """Lleva CONFIG a los widgets."""
        self.ph.get("compid", None) and self.ph["compid"].set_valor("")
        self.vars["fuente"].set(self.cfg.get("fuente", ""))
        self.ph["fuente_tabla"].set_valor(self.cfg.get("fuente_tabla", ""))
        self.vars["mostrar_nombre"] = getattr(self, "vars", {}).get("mostrar_nombre") or tk.BooleanVar()
        if "mostrar_nombre" in self.vars:
            self.vars["mostrar_nombre"].set(bool(self.cfg.get("mostrar_nombre", True)))
        for k in ("ancho_mm", "alto_mm", "margen_mm", "columna_derecha_mm"):
            self.ph["pag_" + k].set_valor(str(self.cfg["pagina"].get(k, "")))
        for clave, _ in CAMPOS_TAMANO:
            self.ph["t_" + clave].set_valor(str(self.cfg["tamanos"].get(clave, "")))
        self.var_tabla_auto.set(bool(self.cfg.get("tabla_auto", True)))
        for clave, _ in CAMPOS_COLOR:
            self.ph["c_" + clave].set_valor(self.cfg["colores"].get(clave, ""))
        qr = self.cfg.get("qr", {})
        self.ph["qr_grupos_url"].set_valor(qr.get("grupos", ""))
        self.ph["qr_resultados_url"].set_valor(qr.get("resultados", ""))
        self.ph["qr_grupos_img"].set_valor(qr.get("grupos_img", ""))
        self.ph["qr_resultados_img"].set_valor(qr.get("resultados_img", ""))
        logo = self.cfg.get("logos", {})
        self.ph["logo_wca"].set_valor(logo.get("wca", ""))
        self.ph["logos_otros"].set_valor("; ".join(logo.get("otros", [])))
        self.ph["logo_pie"].set_valor(logo.get("pie", ""))
        self.ph["html"].set_valor("")
        self.ph["pdf"].set_valor("")

        car = self.cfg.get("caratula") or {}
        self.var_caratulas.set(bool(car.get("activo", True)))
        self.var_logo_aes.set(car.get("logo_aes", "Blanco") if car.get("logo_aes", "Blanco") in VARIANTE_ETIQUETAS
                              else "Blanco")
        self.var_logo_wca.set(car.get("logo_wca", "Blanco") if car.get("logo_wca", "Blanco") in VARIANTE_ETIQUETAS
                              else "Blanco")
        self.var_horizontal.set(bool(car.get("horizontal", False)))
        self.var_pos_aes.set(self._pos_valida(car.get("pos_aes"), "Izquierda"))
        self.var_pos_wca.set(self._pos_valida(car.get("pos_wca"), "Derecha"))
        self.var_pos_pers.set(self._pos_valida(car.get("pos_personalizado"), "Cabecera"))
        self.ph["logo_personalizado"].set_valor(car.get("logo_personalizado",
                                                 car.get("logo_cabecera", "")))
        for clave in ("alto_aes", "alto_wca", "alto_personalizado"):
            v = car.get(clave, "")
            self.ph[clave].set_valor("" if v in (None, "") else str(v))
        # Tamaños de la carátula: los valores guardados, y si no hay, los
        # valores por defecto del script (visibles como placeholder).
        tams = car.get("tamanos") or {}
        for clave, _ in CAMPOS_CARATULA:
            self.ph["t_car_" + clave].set_valor(str(tams.get(clave, "")))

    def _leer_cfg(self) -> tuple[dict, str]:
        """Recoge los widgets en un CONFIG nuevo y devuelve (cfg, compid)."""
        cfg = json.loads(json.dumps(base.CONFIG))
        compid = self._val("compid").strip()
        if not compid:
            raise ValueError("Escribe el ID de la competición.")

        cfg["fuente"] = self.vars["fuente"].get().strip() or base.CONFIG["fuente"]
        cfg["fuente_tabla"] = self._val("fuente_tabla").strip()
        cfg["mostrar_nombre"] = bool(self.vars["mostrar_nombre"].get())

        pag = {}
        for k in ("ancho_mm", "alto_mm", "margen_mm", "columna_derecha_mm"):
            v = self._val("pag_" + k).strip()
            try:
                pag[k] = float(v) if v else float(PAGINA_DEFECTO[k])
            except ValueError:
                raise ValueError(f"El tamaño de página '{k}' debe ser un número.")
        cfg["pagina"] = pag

        for clave, _ in CAMPOS_TAMANO:
            v = self._val("t_" + clave).strip()
            try:
                cfg["tamanos"][clave] = float(v) if v else float(TAMANOS_DEFECTO.get(clave, 10))
            except ValueError:
                raise ValueError(f"El tamaño de '{clave}' debe ser un número.")
        cfg["tabla_auto"] = bool(self.var_tabla_auto.get())

        for clave, _ in CAMPOS_COLOR:
            v = self._val("c_" + clave).strip() or COLORES_DEFECTO.get(clave, "#000000")
            if not re.match(r"^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?$", v):
                raise ValueError(f"Color no válido para '{clave}': {v!r} (usa #rrggbb).")
            cfg["colores"][clave] = v

        # Un campo vacío significa "usar el valor por defecto del script";
        # los marcadores {compid} y {competitor_id} los sustituye el script.
        url_grupos = self._val("qr_grupos_url").strip() or QR_DEFECTO["grupos"]
        url_result = self._val("qr_resultados_url").strip() or QR_DEFECTO["resultados"]
        cfg["qr"] = {
            "grupos": url_grupos,
            "resultados": url_result,
            "grupos_img": self._val("qr_grupos_img").strip(),
            "resultados_img": self._val("qr_resultados_img").strip(),
        }
        otros = [x.strip() for x in self._val("logos_otros").split(";") if x.strip()]
        cfg["logos"] = {
            "wca": self._val("logo_wca").strip(),
            "otros": otros,
            "pie": self._val("logo_pie").strip(),
        }

        car_tam = {}
        for clave, _ in CAMPOS_CARATULA:
            v = self._val("t_car_" + clave).strip()
            if v:
                try:
                    car_tam[clave] = float(v)
                except ValueError:
                    raise ValueError(f"El tamaño de '{clave}' (carátula) debe ser un número.")
        car_altos = {}
        for clave in ("alto_aes", "alto_wca", "alto_personalizado"):
            v = self._val(clave).strip()
            if v:
                try:
                    car_altos[clave] = float(v)
                except ValueError:
                    raise ValueError(f"El alto de '{clave}' (carátula) debe ser un número.")
        cfg["caratula"] = {
            "activo": bool(self.var_caratulas.get()),
            "logo_aes": self.var_logo_aes.get(),
            "logo_wca": self.var_logo_wca.get(),
            "horizontal": bool(self.var_horizontal.get()),
            "pos_aes": self.var_pos_aes.get(),
            "pos_wca": self.var_pos_wca.get(),
            "pos_personalizado": self.var_pos_pers.get(),
            "logo_personalizado": self._val("logo_personalizado").strip(),
            **car_altos,
            "tamanos": car_tam,
        }
        return cfg, compid

    # ------------------------------------------------------ carátulas

    def _cfg_caratula(self, cfg: dict):
        """Devuelve (módulo caratulas, config de carátula) a partir del CFG."""
        import caratulas
        car = json.loads(json.dumps(caratulas.CONFIG))
        car["pagina"] = {k: cfg["pagina"][k] for k in ("ancho_mm", "alto_mm", "margen_mm")}
        car["colores"] = {
            "fondo": cfg["colores"]["fondo"],
            "texto": cfg["colores"]["texto"],
            "acento": cfg["colores"].get("acento") or cfg["colores"]["texto"],
        }
        car["fuente"] = cfg["fuente"]
        car["tamanos"] = {**caratulas.CONFIG["tamanos"],
                          **(cfg.get("caratula", {}).get("tamanos") or {})}
        preferencias = cfg.get("caratula") or {}
        car["horizontal"] = bool(preferencias.get("horizontal", False))
        car["logos"] = {
            "aes": LOGO_AES[self.var_logo_aes.get()],
            "wca": LOGO_WCA[self.var_logo_wca.get()],
            "personalizado": preferencias.get("logo_personalizado", ""),
        }
        car["logos_estilo"] = {
            "aes": {"alto_mm": preferencias.get("alto_aes", 0) or 0,
                    "posicion": self.var_pos_aes.get().lower()},
            "wca": {"alto_mm": preferencias.get("alto_wca", 0) or 0,
                    "posicion": self.var_pos_wca.get().lower()},
            "personalizado": {"alto_mm": preferencias.get("alto_personalizado", 0) or 0,
                              "posicion": self.var_pos_pers.get().lower()},
        }
        return caratulas, car

    # ------------------------------------------------------ generación

    def _escribir_pdf(self, html: str, ruta: Path) -> bool:
        try:
            from weasyprint import HTML  # type: ignore
        except Exception:
            return False
        HTML(string=html).write_pdf(ruta)
        return True

    def _aviso_sin_weasyprint(self, ancho_mm, alto_mm):
        self.estado.config(text="HTML generado (sin WeasyPrint)")
        messagebox.showwarning(
            "WeasyPrint no disponible",
            "Se ha generado el HTML, pero no se pudo crear el PDF porque WeasyPrint no "
            "está instalado.\n\nÁbrelo en el navegador y usa Imprimir > Guardar como PDF "
            f"({ancho_mm} x {alto_mm} mm, escala 100 %, márgenes 0).")

    def _producir(self, con_pdf: bool):
        try:
            self.estado.config(text="Descargando WCIF…")
            self.update_idletasks()

            cfg, compid = self._leer_cfg()
            wcif = base.cargar_wcif(compid)

            html = base.render(wcif, cfg, base.PLANTILLA)
            ruta_html = Path(self._val("html").strip() or "acreditaciones.html")
            ruta_html.write_text(html, encoding="utf-8")
            mensajes = [f"Acreditaciones (HTML): {ruta_html.resolve()}"]

            if con_pdf:
                ruta_pdf = Path(self._val("pdf").strip() or "acreditaciones.pdf")
                if self._escribir_pdf(html, ruta_pdf):
                    mensajes.append(f"Acreditaciones (PDF): {ruta_pdf.resolve()}")
                else:
                    self._aviso_sin_weasyprint(cfg["pagina"]["ancho_mm"], cfg["pagina"]["alto_mm"])

            if self.var_caratulas.get():
                self.estado.config(text="Generando carátulas…")
                self.update_idletasks()
                try:
                    caratulas, ccar = self._cfg_caratula(cfg)
                except Exception:
                    caratulas, ccar = None, None
                if caratulas is None:
                    messagebox.showwarning(
                        "Carátulas no disponibles",
                        "No se encontró caratulas.py (o falló al importarse); "
                        "se omiten las carátulas.")
                else:
                    html_car = caratulas.render(wcif, ccar, caratulas.PLANTILLA)
                    ruta_car_html = Path(CARATULAS_HTML)
                    ruta_car_html.write_text(html_car, encoding="utf-8")
                    mensajes.append(f"Carátulas (HTML): {ruta_car_html.resolve()}")
                    if con_pdf:
                        ruta_car_pdf = Path(CARATULAS_PDF)
                        if self._escribir_pdf(html_car, ruta_car_pdf):
                            mensajes.append(f"Carátulas (PDF): {ruta_car_pdf.resolve()}")
                        else:
                            w, h = ccar["pagina"]["ancho_mm"], ccar["pagina"]["alto_mm"]
                            if ccar.get("horizontal"):
                                w, h = h, w
                            self._aviso_sin_weasyprint(w, h)

            self.estado.config(text="Listo" if con_pdf else "HTML generado")
            messagebox.showinfo("Vista previa" if not con_pdf else "Acreditaciones generadas",
                                "\n\n".join(mensajes))
        except Exception as e:
            traceback.print_exc()
            self.estado.config(text="Error")
            messagebox.showerror("Error", str(e))

    def previa(self):
        self._producir(con_pdf=False)

    def generar(self):
        self._producir(con_pdf=True)

    def guardar_json(self):
        try:
            cfg, _ = self._leer_cfg()
        except Exception as e:
            messagebox.showerror("Error", str(e))
            return
        ruta = filedialog.asksaveasfilename(defaultextension=".json",
                                            filetypes=[("JSON", "*.json")],
                                            initialfile=ARCHIVO_AJUSTES)
        if ruta:
            cfg.pop("titulo", None)
            Path(ruta).write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            self.estado.config(text=f"Ajustes: {ruta}")

    def cargar_json(self):
        ruta = filedialog.askopenfilename(filetypes=[("JSON", "*.json"), ("Todos", "*.*")])
        if not ruta:
            return
        try:
            datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
            datos.pop("titulo", None)      # el título sale del WCIF
            datos.pop("_compid", None)     # la competición se escribe a mano
            self.cfg = base.merge(json.loads(json.dumps(base.CONFIG)), datos)
            self._volcar_cfg()
            self.estado.config(text=f"Ajustes cargados: {ruta}")
        except Exception as e:
            messagebox.showerror("Error", str(e))


if __name__ == "__main__":
    App().mainloop()
