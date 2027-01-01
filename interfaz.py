#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Interfaz gráfica (tkinter) para generar acreditaciones WCA.

Uso:
    python interfaz.py

Necesita acreditaciones.py en la misma carpeta. Genera la acreditación igual que
el script (misma plantilla y misma lógica), pero permite cambiar sin tocar código:
  * tamaños de letra de cada elemento
  * fuentes
  * colores
  * QR (URL que se genera, o imagen PNG/SVG ya hecha)
  * logos, título, competición y ruta de salida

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


CAMPOS_TAMANO = [
    ("open", "Nombre del open"),
    ("competidor", "Nombre del competidor"),
    ("id", "ID del competidor"),
    ("tabla", "Tabla: tamaño máximo"),
    ("tabla_min", "Tabla: tamaño mínimo"),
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


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Acreditaciones WCA")
        self.geometry("900x820")
        self.cfg = json.loads(json.dumps(base.CONFIG))

        self.vars = {}
        self.var_color = {}

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        nb.add(self._tab_general(), text="Competición")
        nb.add(self._tab_tamanos(), text="Tamaños de letra")
        nb.add(self._tab_colores(), text="Colores")
        nb.add(self._tab_qr(), text="QR y logos")

        barra = ttk.Frame(self)
        barra.pack(fill="x", padx=8, pady=8)
        ttk.Button(barra, text="Vista previa (HTML)", command=self.previa).pack(side="left")
        ttk.Button(barra, text="Generar PDF", command=self.generar).pack(side="left", padx=6)
        ttk.Button(barra, text="Guardar ajustes JSON", command=self.guardar_json).pack(side="left")
        ttk.Button(barra, text="Cargar ajustes JSON", command=self.cargar_json).pack(side="left", padx=6)
        self.estado = ttk.Label(barra, text="", foreground="#555")
        self.estado.pack(side="right")

        self._volcar_cfg()

    # ------------------------------------------------------------- pestañas

    def _tab_general(self) -> ttk.Frame:
        f = ttk.Frame(None, padding=12)
        fila = 0

        def campo(etiqueta, var, ancho=40):
            nonlocal fila
            ttk.Label(f, text=etiqueta).grid(row=fila, column=0, sticky="w", pady=4)
            e = ttk.Entry(f, textvariable=var, width=ancho)
            e.grid(row=fila, column=1, sticky="we", padx=8)
            fila += 1
            return e

        self.vars["compid"] = tk.StringVar()
        self.vars["titulo"] = tk.StringVar()
        campo("ID de la competición (ej. CoriaSoRalAlbur2027)", self.vars["compid"])
        campo("Título que aparece en la acreditación", self.vars["titulo"])

        self.vars["fuente"] = tk.StringVar()
        self.vars["fuente_tabla"] = tk.StringVar()
        ttk.Label(f, text="Fuente general").grid(row=fila, column=0, sticky="w", pady=4)
        cb = ttk.Combobox(f, textvariable=self.vars["fuente"], values=FUENTES_SUGERIDAS, width=38)
        cb.grid(row=fila, column=1, sticky="we", padx=8)
        fila += 1
        campo("Fuente de la tabla (vacío = la general)", self.vars["fuente_tabla"])

        self.vars["mostrar_nombre"] = tk.BooleanVar()
        ttk.Checkbutton(f, text="Mostrar el nombre del competidor en la cabecera",
                        variable=self.vars["mostrar_nombre"]).grid(row=fila, column=1, sticky="w", padx=8)
        fila += 1

        for k, et in (("ancho_mm", "Ancho (mm)"), ("alto_mm", "Alto (mm)"), ("margen_mm", "Margen (mm)")):
            self.vars["pag_" + k] = tk.StringVar()
            ttk.Label(f, text=et).grid(row=fila, column=0, sticky="w", pady=4)
            ttk.Entry(f, textvariable=self.vars["pag_" + k], width=10).grid(row=fila, column=1, sticky="w", padx=8)
            fila += 1

        self.vars["html"] = tk.StringVar(value="acreditaciones.html")
        self.vars["pdf"] = tk.StringVar(value="acreditaciones.pdf")
        campo("HTML de salida", self.vars["html"])
        campo("PDF de salida", self.vars["pdf"])

        f.columnconfigure(1, weight=1)
        return f

    def _tab_tamanos(self) -> ttk.Frame:
        f = ttk.Frame(None, padding=12)
        ttk.Label(f, text="Tamaños en puntos (pt)").grid(row=0, column=0, columnspan=3, sticky="w")
        for i, (clave, texto) in enumerate(CAMPOS_TAMANO, start=1):
            self.vars["t_" + clave] = tk.StringVar()
            ttk.Label(f, text=texto).grid(row=i, column=0, sticky="w", pady=3)
            ttk.Spinbox(f, from_=3, to=30, increment=0.2, width=8,
                        textvariable=self.vars["t_" + clave]).grid(row=i, column=1, sticky="w", padx=8)
        ttk.Label(f, text="La tabla se reduce automáticamente entre el mínimo y el máximo\n"
                          "según el número de rondas del horario.",
                  foreground="#555").grid(row=len(CAMPOS_TAMANO) + 1, column=0, columnspan=3,
                                          sticky="w", pady=(10, 0))
        return f

    def _tab_colores(self) -> ttk.Frame:
        f = ttk.Frame(None, padding=12)
        for i, (clave, texto) in enumerate(CAMPOS_COLOR):
            self.var_color[clave] = tk.StringVar()
            ttk.Label(f, text=texto).grid(row=i, column=0, sticky="w", pady=4)
            ttk.Entry(f, textvariable=self.var_color[clave], width=10).grid(row=i, column=1, padx=8)
            ttk.Button(f, text="Elegir…", command=lambda c=clave: self._elegir_color(c)).grid(row=i, column=2)
        return f

    def _tab_qr(self) -> ttk.Frame:
        f = ttk.Frame(None, padding=12)
        fila = 0

        def campo(etiqueta, clave, boton=False):
            nonlocal fila
            self.vars[clave] = tk.StringVar()
            ttk.Label(f, text=etiqueta).grid(row=fila, column=0, sticky="w", pady=3)
            ttk.Entry(f, textvariable=self.vars[clave], width=52).grid(row=fila, column=1, padx=8, sticky="we")
            if boton:
                ttk.Button(f, text="Buscar…",
                           command=lambda c=clave: self._elegir_archivo(self.vars[c])).grid(row=fila, column=2)
            fila += 1

        campo("QR Grupos: URL (admite {id})", "qr_grupos_url")
        campo("QR Grupos: imagen propia (opcional, tiene prioridad)", "qr_grupos_img", True)
        campo("QR Resultados: URL (admite {id})", "qr_resultados_url")
        campo("QR Resultados: imagen propia (opcional)", "qr_resultados_img", True)
        campo("Logo WCA (PNG/SVG, opcional)", "logo_wca", True)
        campo("Otros logos, separados por ; (opcional)", "logos_otros", True)

        ttk.Label(f, text="Si eliges imagen propia para un QR, el script la usa tal cual\n"
                          "en lugar de generar el código con la URL.",
                  foreground="#555").grid(row=fila, column=0, columnspan=3, sticky="w", pady=(10, 0))
        f.columnconfigure(1, weight=1)
        return f

    # ------------------------------------------------------------- acciones

    def _elegir_color(self, clave):
        c = colorchooser.askcolor(color=self.var_color[clave].get() or "#000000")[1]
        if c:
            self.var_color[clave].set(c)

    def _elegir_archivo(self, var):
        ruta = filedialog.askopenfilename(
            title="Elegir archivo",
            filetypes=[("Imágenes", "*.png *.svg *.jpg *.jpeg"), ("Todos", "*.*")])
        if ruta:
            var.set(ruta)

    def _volcar_cfg(self):
        """Lleva CONFIG a los widgets."""
        self.vars["compid"].set(self.cfg.get("_compid", "CoriaSoRalAlbur2027"))
        self.vars["titulo"].set(self.cfg.get("titulo", ""))
        self.vars["fuente"].set(self.cfg.get("fuente", ""))
        self.vars["fuente_tabla"].set(self.cfg.get("fuente_tabla", ""))
        self.vars["mostrar_nombre"].set(bool(self.cfg.get("mostrar_nombre", True)))
        for k in ("ancho_mm", "alto_mm", "margen_mm"):
            self.vars["pag_" + k].set(str(self.cfg["pagina"][k]))
        for clave, _ in CAMPOS_TAMANO:
            self.vars["t_" + clave].set(str(self.cfg["tamanos"].get(clave, "")))
        for clave, _ in CAMPOS_COLOR:
            self.var_color[clave].set(self.cfg["colores"].get(clave, ""))
        qr = self.cfg.get("qr", {})
        self.vars["qr_grupos_url"].set(qr.get("grupos", ""))
        self.vars["qr_resultados_url"].set(qr.get("resultados", ""))
        self.vars["qr_grupos_img"].set(qr.get("grupos_img", ""))
        self.vars["qr_resultados_img"].set(qr.get("resultados_img", ""))
        logo = self.cfg.get("logos", {})
        self.vars["logo_wca"].set(logo.get("wca", ""))
        self.vars["logos_otros"].set("; ".join(logo.get("otros", [])))
        self.vars["html"].set("acreditaciones.html")
        self.vars["pdf"].set("acreditaciones.pdf")

    def _leer_cfg(self) -> tuple[dict, str]:
        """Recoge los widgets en un CONFIG nuevo y devuelve (cfg, compid)."""
        cfg = json.loads(json.dumps(base.CONFIG))
        compid = self.vars["compid"].get().strip()
        if not compid:
            raise ValueError("Escribe el ID de la competición.")

        cfg["titulo"] = self.vars["titulo"].get().strip() or compid
        cfg["fuente"] = self.vars["fuente"].get().strip() or base.CONFIG["fuente"]
        cfg["fuente_tabla"] = self.vars["fuente_tabla"].get().strip()
        cfg["mostrar_nombre"] = bool(self.vars["mostrar_nombre"].get())

        try:
            cfg["pagina"] = {k: float(self.vars["pag_" + k].get()) for k in ("ancho_mm", "alto_mm", "margen_mm")}
        except ValueError:
            raise ValueError("Ancho, alto y margen deben ser números.")

        for clave, _ in CAMPOS_TAMANO:
            try:
                cfg["tamanos"][clave] = float(self.vars["t_" + clave].get())
            except ValueError:
                raise ValueError(f"El tamaño de '{clave}' debe ser un número.")

        for clave, _ in CAMPOS_COLOR:
            v = self.var_color[clave].get().strip()
            if not re.match(r"^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?$", v):
                raise ValueError(f"Color no válido para '{clave}': {v!r} (usa #rrggbb).")
            cfg["colores"][clave] = v

        cfg["qr"] = {
            "grupos": self.vars["qr_grupos_url"].get().strip(),
            "resultados": self.vars["qr_resultados_url"].get().strip(),
            "grupos_img": self.vars["qr_grupos_img"].get().strip(),
            "resultados_img": self.vars["qr_resultados_img"].get().strip(),
        }
        otros = [x.strip() for x in self.vars["logos_otros"].get().split(";") if x.strip()]
        cfg["logos"] = {"wca": self.vars["logo_wca"].get().strip(), "otros": otros}
        return cfg, compid

    def _generar_html(self) -> tuple[str, dict]:
        cfg, compid = self._leer_cfg()
        wcif = base.cargar_wcif(compid)
        html = base.render(wcif, cfg, base.PLANTILLA)
        return html, cfg

    def previa(self):
        try:
            self.estado.config(text="Generando vista previa…")
            self.update_idletasks()
            html, cfg = self._generar_html()
            ruta = Path(self.vars["html"].get() or "acreditaciones.html")
            ruta.write_text(html, encoding="utf-8")
            self.estado.config(text=f"HTML: {ruta.resolve()}")
            messagebox.showinfo("Vista previa", f"HTML generado en:\n{ruta.resolve()}\n\n"
                                                "Ábrelo en el navegador para verlo.")
        except Exception as e:
            traceback.print_exc()
            self.estado.config(text="Error")
            messagebox.showerror("Error", str(e))

    def generar(self):
        try:
            self.estado.config(text="Generando PDF…")
            self.update_idletasks()
            html, cfg = self._generar_html()
            ruta_html = Path(self.vars["html"].get() or "acreditaciones.html")
            ruta_html.write_text(html, encoding="utf-8")
            ruta_pdf = Path(self.vars["pdf"].get() or "acreditaciones.pdf")
            try:
                from weasyprint import HTML  # type: ignore
            except Exception:
                self.estado.config(text="HTML generado (sin WeasyPrint)")
                messagebox.showwarning(
                    "WeasyPrint no disponible",
                    "Se ha generado el HTML, pero no se pudo crear el PDF porque WeasyPrint no "
                    "está instalado.\n\nÁbrelo en el navegador y usa Imprimir > Guardar como PDF "
                    f"({cfg['pagina']['ancho_mm']} x {cfg['pagina']['alto_mm']} mm, escala 100 %, "
                    "márgenes 0).")
                return
            HTML(string=html).write_pdf(ruta_pdf)
            self.estado.config(text=f"PDF: {ruta_pdf.resolve()}")
            messagebox.showinfo("Acreditaciones generadas", f"PDF creado en:\n{ruta_pdf.resolve()}")
        except Exception as e:
            traceback.print_exc()
            self.estado.config(text="Error")
            messagebox.showerror("Error", str(e))

    def guardar_json(self):
        try:
            cfg, _ = self._leer_cfg()
        except Exception as e:
            messagebox.showerror("Error", str(e))
            return
        ruta = filedialog.asksaveasfilename(defaultextension=".json",
                                            filetypes=[("JSON", "*.json")],
                                            initialfile="ajustes.json")
        if ruta:
            Path(ruta).write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            self.estado.config(text=f"Ajustes: {ruta}")

    def cargar_json(self):
        ruta = filedialog.askopenfilename(filetypes=[("JSON", "*.json"), ("Todos", "*.*")])
        if not ruta:
            return
        try:
            datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
            self.cfg = base.merge(json.loads(json.dumps(base.CONFIG)), datos)
            self._volcar_cfg()
            self.estado.config(text=f"Ajustes cargados: {ruta}")
        except Exception as e:
            messagebox.showerror("Error", str(e))


if __name__ == "__main__":
    App().mainloop()
