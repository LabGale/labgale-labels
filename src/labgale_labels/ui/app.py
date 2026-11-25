"""Interactive desktop label editor built on Flet 1.1.

The canvas presents a LabelDocument in millimetres and delegates all changes to
EditorSession. No production records are accessed by this standalone screen.
"""

from __future__ import annotations

from dataclasses import fields
from pathlib import Path
from tempfile import TemporaryDirectory

import flet as ft
from pymongo.errors import PyMongoError

from ..core.background import LabelBackground, background_bytes, read_background_image
from ..core.data_validation import validate_label_data
from ..core.document import LabelDocument
from ..core.editor import EditorSession, starter_document
from ..core.elements import GraphicElement, LabelElement, ShapeElement, TextElement
from ..core.field_registry import FIELD_REGISTRY, with_aliases
from ..core.interaction import InteractionState
from ..core.render_validation import validate_rendered_text
from ..core.text_bindings import preview_text, resolve_text
from ..core.text_layout import text_lines
from ..core.validation import validate_document
from ..printing.pdf_service import PdfService
from ..printing.profile import PrintProfile
from ..templates.builtin import (
    builtin_catalog,
    builtin_directory,
    default_template,
    magistrale_capsule_template,
    magistrale_demo_values,
    nbp_demo_values,
)
from ..templates.catalog import read_template
from ..templates.library import TemplateLibrary
from .canvas import CanvasController

FOREST = "#0E7052"
MINT = "#A7F3D0"
INK = "#0F172A"
BASE_PX_MM = 7.5  # Display zoom only. PDF uses exact dimensions in mm.


class LabelsEditor(CanvasController):
    def __init__(self, page: ft.Page, *, adapter=None, job=None):
        self.page = page
        self.job = job
        from ..integration.editable_layout import has_editable_layout

        self.editable_job = has_editable_layout(job)
        self._working_sessions = {}
        self._working_snapshots = {}
        self.job_page_index = 0
        self.job_item_index = 0
        self._job_plan_key = None
        self._job_plan_pages = []
        self._job_error = None
        from ..printing.job_service import template_for_job

        self.session = EditorSession(template_for_job(job) if job else default_template())
        self.saved_snapshot = self.session.document.to_json()
        if self.editable_job:
            self._working_sessions[0] = self.session
            self._working_snapshots[0] = self.saved_snapshot
        self.scale = BASE_PX_MM
        self.preview_values = {}
        self.adapter = adapter
        self.preview_mode = False
        self.fit_active = True
        self.keep_image_ratio = True
        self._text_drafts = {}
        self._focus_canvas = True
        self._model_picker_open = False
        self._dialog_open = False
        self.right_tab = "properties"
        self.section_open = {"Trasformazione": True, "Contenuto": True, "Aspetto comune": True}
        self.context_bar = ft.Row(spacing=8, scroll=ft.ScrollMode.AUTO)
        self.context_title = ft.Text(size=12, color="#64748B")
        self.right_body = ft.Container(expand=True)
        self.tool_buttons = {}
        self.real_data = bool(job)
        self.active_template_path = None
        self.handles = {}
        self.show_grid = False
        self.show_margins = True
        self.ruler_x = ft.Row(spacing=0)
        self.ruler_y = ft.Column(spacing=0)
        self.document_title = ft.Text(size=12, color=ft.Colors.WHITE)
        self.validation_panel = ft.Column(spacing=3)
        self.mode_switch = ft.Switch(
            label="Anteprima dati",
            label_text_style=ft.TextStyle(color=INK, size=13),
            active_color=FOREST,
            active_track_color=MINT,
            on_change=self._change_mode,
        )
        self.media = ft.Dropdown(
            label="Supporto",
            value="label",
            dense=True,
            options=[
                ft.DropdownOption(key="label", text="Etichette / termica"),
                ft.DropdownOption(key="a4", text="Foglio A4"),
            ],
        )
        self.copies = ft.TextField(label="Copie", value="1", dense=True, width=76)
        self.offset_x = ft.TextField(label="Offset X mm", value="0", dense=True, width=100)
        self.offset_y = ft.TextField(label="Offset Y mm", value="0", dense=True, width=100)
        self.print_margin = ft.TextField(label="Margine A4 mm", value="5", dense=True)
        self.gap_x = ft.TextField(label="Spazio X mm", value="2", dense=True, width=100)
        self.gap_y = ft.TextField(label="Spazio Y mm", value="2", dense=True, width=100)
        self.node_controls: dict[str, ft.Container] = {}
        self.canvas = ft.Stack(controls=[])
        self.properties = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, expand=True)
        self.layers = ft.Column(spacing=3, scroll=ft.ScrollMode.AUTO, expand=True)
        self.library = ft.Column(spacing=4)
        self.model_search = ft.TextField(
            label="Cerca modelli",
            hint_text="Nome, categoria o file…",
            dense=True,
            expand=True,
            on_change=lambda e: self._refresh_library(rescan=False),
        )
        self.background_settings = ft.Column(spacing=10)
        self.library_path = (
            Path.home() / "Library" / "Application Support" / "LabGale Labels" / "templates"
        )
        self.status = ft.Text(
            "Pronto · Template dimostrativo senza dati paziente", size=12, color=ft.Colors.GREY_700
        )
        self.description_field = ft.TextField(
            label="Descrizione",
            dense=True,
            value=self.session.document.description,
            on_blur=self._set_metadata,
        )
        self.category_field = ft.Dropdown(
            label="Categoria",
            dense=True,
            value=self.session.document.category,
            options=[
                ft.DropdownOption(key=k, text=v)
                for k, v in [
                    ("magistrale", "Magistrale"),
                    ("officinale", "Officinale"),
                    ("capsule", "Capsule"),
                    ("creme", "Creme e gel"),
                    ("soluzioni", "Soluzioni"),
                    ("liquidi", "Liquidi"),
                    ("contenitori", "Contenitori"),
                    ("generic", "Personalizzato"),
                ]
            ],
            on_select=self._set_metadata,
        )
        self.safety_field = ft.TextField(
            label="Margine sicurezza mm", value="0", dense=True, on_blur=self._set_metadata
        )
        self.name_field = ft.TextField(
            label="Nome modello",
            value=self.session.document.name,
            dense=True,
            on_blur=self._set_name,
            on_submit=self._set_name,
        )
        self.width_field = ft.TextField(
            label="Larghezza (mm)",
            value=f"{self.session.document.dimensions.width_mm:g}",
            dense=True,
            width=96,
            on_blur=self._change_page_dimensions,
            on_submit=self._change_page_dimensions,
        )
        self.height_field = ft.TextField(
            label="Altezza (mm)",
            value=f"{self.session.document.dimensions.height_mm:g}",
            dense=True,
            width=96,
            on_blur=self._change_page_dimensions,
            on_submit=self._change_page_dimensions,
        )
        self.undo_button = ft.Button("↶ Annulla", disabled=True, on_click=self._undo)
        self.redo_button = ft.Button("↷ Ripristina", disabled=True, on_click=self._redo)
        self.zoom = ft.Dropdown(
            label="Zoom",
            width=125,
            dense=True,
            value="7.5",
            options=[
                ft.DropdownOption(key="5.25", text="70%"),
                ft.DropdownOption(key="7.5", text="100%"),
                ft.DropdownOption(key="9.75", text="130%"),
                ft.DropdownOption(key="12", text="160%"),
            ],
            on_select=self._change_zoom,
        )
        self.snap = ft.Checkbox(label="Griglia 0,5 mm", value=True, on_change=self._change_snap)
        self.canvas_wrapper = ft.Container(
            bgcolor=ft.Colors.WHITE, border=ft.Border.all(1.5, FOREST), content=self.canvas
        )
        self.drop_area = ft.DragTarget(
            group="labgale-label-elements", content=self.canvas_wrapper, on_accept=self._drop
        )
        self._init_canvas_input()
        self.media.on_select = self._set_print_profile
        for field in (
            self.copies,
            self.offset_x,
            self.offset_y,
            self.print_margin,
            self.gap_x,
            self.gap_y,
        ):
            field.on_blur = self._set_print_profile
            field.on_submit = self._set_print_profile
        if job:
            self.preview_mode = not self.editable_job
            self.mode_switch.value = self.preview_mode
            self.copies.label = "Moltiplica copie"
            self.status.value = f"Da LabGale · {len(job.items)} varianti · copie già incluse"
        self._configure_page()
        self.sheet.content = ft.Column(
            [self.ruler_x, ft.Row([self.ruler_y, self.drop_area], spacing=0)], spacing=0
        )
        self._build_layout()
        self._refresh_library()
        self._refresh()
        self._update(self.page)

    def _configure_page(self) -> None:
        self.page.title = "LabGale Labels — Editor"
        self.page.window.width = 1420
        self.page.window.height = 900
        self.page.padding = 0
        self.page.theme_mode = ft.ThemeMode.LIGHT
        self.page.bgcolor = "#F8FAFC"
        self.page.theme = ft.Theme(color_scheme_seed=FOREST)
        self.page.on_resize = self._adapt_window
        self.page.on_keyboard_event = self._keyboard

    def _build_layout(self) -> None:
        tools = [
            ("select", ft.Icons.NEAR_ME_OUTLINED, "Selezione"),
            ("text", ft.Icons.TEXT_FIELDS, "Aggiungi testo"),
            ("field", ft.Icons.DATA_OBJECT, "Aggiungi campo dinamico"),
            ("rectangle", ft.Icons.RECTANGLE_OUTLINED, "Aggiungi rettangolo"),
            ("line", ft.Icons.HORIZONTAL_RULE, "Aggiungi linea"),
            ("image", ft.Icons.IMAGE_OUTLINED, "Aggiungi immagine / logo"),
            ("codes", ft.Icons.QR_CODE_2, "QR e codice a barre"),
            ("pan", ft.Icons.PAN_TOOL_OUTLINED, "Panoramica · trascina la vista"),
        ]
        rail = []
        for kind, icon, tooltip in tools:
            button = ft.IconButton(
                icon=icon,
                tooltip=tooltip,
                icon_size=22,
                bgcolor=MINT if kind == "select" else None,
                on_click=lambda e, k=kind: self._choose_tool(k),
            )
            self.tool_buttons[kind] = button
            if kind not in {"select", "pan", "codes"}:
                rail.append(
                    ft.Draggable(
                        group="labgale-label-elements",
                        data=kind,
                        content=button,
                        content_feedback=ft.Icon(icon, size=28, color=FOREST),
                    )
                )
            else:
                rail.append(button)
        rail.extend(
            [
                ft.Divider(),
                ft.IconButton(
                    ft.Icons.FOLDER_OUTLINED,
                    tooltip="Modelli presalvati",
                    on_click=self._open_models,
                ),
                ft.IconButton(
                    ft.Icons.SETTINGS_OUTLINED,
                    tooltip="Documento e visualizzazione",
                    on_click=self._open_document,
                ),
                ft.IconButton(
                    ft.Icons.STORAGE_OUTLINED, tooltip="Dati e anteprima", on_click=self._open_data
                ),
                ft.IconButton(
                    ft.Icons.WALLPAPER, tooltip="Sfondo etichetta", on_click=self._open_background
                ),
                ft.IconButton(
                    ft.Icons.PRINT_OUTLINED,
                    tooltip="Impostazioni stampa PDF",
                    on_click=self._open_print,
                ),
            ]
        )
        left = ft.Container(
            width=58,
            padding=5,
            bgcolor="#FFFFFF",
            border=ft.Border(right=ft.BorderSide(1, "#E2E8F0")),
            content=ft.Column(rail, spacing=3, scroll=ft.ScrollMode.AUTO),
        )
        self.right_panel = ft.Container(
            width=300,
            padding=10,
            bgcolor="#FFFFFF",
            border=ft.Border(left=ft.BorderSide(1, "#E2E8F0")),
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.TextButton(
                                "Proprietà", on_click=lambda e: self._show_right_tab("properties")
                            ),
                            ft.TextButton(
                                "Livelli", on_click=lambda e: self._show_right_tab("layers")
                            ),
                        ],
                        spacing=0,
                    ),
                    self.right_body,
                ],
                expand=True,
                spacing=4,
            ),
        )
        self.right_body.content = self.properties
        workspace = ft.Column(
            [
                ft.Container(
                    content=self.context_bar,
                    height=62,
                    padding=6,
                    bgcolor="#FFFFFF",
                    border=ft.Border(bottom=ft.BorderSide(1, "#E2E8F0")),
                ),
                self.viewport,
                ft.Container(
                    padding=8,
                    content=ft.Row(
                        [
                            self.context_title,
                            ft.Container(expand=True),
                            ft.IconButton(
                                ft.Icons.REMOVE,
                                tooltip="Riduci zoom",
                                icon_size=17,
                                on_click=lambda e: self._zoom_by(0.8),
                            ),
                            self.zoom,
                            ft.IconButton(
                                ft.Icons.ADD,
                                tooltip="Aumenta zoom",
                                icon_size=17,
                                on_click=lambda e: self._zoom_by(1.25),
                            ),
                            ft.TextButton("Adatta", on_click=lambda e: self._fit_zoom()),
                            ft.TextButton("100%", on_click=lambda e: self._reset_zoom()),
                        ],
                        spacing=3,
                        scroll=ft.ScrollMode.AUTO,
                    ),
                ),
            ],
            expand=True,
            spacing=0,
        )
        document_actions = ft.Row(
            [
                ft.Text("LabGale Labels", color="#FFFFFF", weight=ft.FontWeight.BOLD, size=17),
                ft.Container(content=self.document_title, width=210),
                self.undo_button,
                self.redo_button,
                ft.IconButton(
                    ft.Icons.NOTE_ADD_OUTLINED,
                    tooltip="Nuovo modello",
                    on_click=self._new,
                    icon_color="#FFFFFF",
                ),
                ft.IconButton(
                    ft.Icons.FOLDER_OPEN,
                    tooltip="Importa JSON",
                    on_click=self._open_json,
                    icon_color="#FFFFFF",
                ),
                ft.IconButton(
                    ft.Icons.SAVE_OUTLINED,
                    tooltip="Salva modello · Cmd/Ctrl+S",
                    on_click=self._save_library,
                    icon_color="#FFFFFF",
                ),
                ft.IconButton(
                    ft.Icons.FILE_DOWNLOAD_OUTLINED,
                    tooltip="Esporta JSON",
                    on_click=self._save_json,
                    icon_color="#FFFFFF",
                ),
                ft.Button("Modelli", on_click=self._open_models),
            ],
            spacing=6,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )
        preview_actions = ft.Container(
            bgcolor="#F0FDF4",
            border_radius=8,
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            content=ft.Row(
                [
                    self.mode_switch,
                    ft.Container(width=1, height=24, bgcolor="#BBDFCD"),
                    ft.Button("Anteprima PDF", on_click=self._export_pdf),
                ],
                spacing=10,
                tight=True,
            ),
        )
        toolbar = ft.Container(
            padding=8,
            bgcolor=FOREST,
            content=ft.Row(
                [
                    document_actions,
                    preview_actions,
                    ft.IconButton(
                        ft.Icons.TUNE,
                        tooltip="Mostra / nascondi pannello",
                        icon_color="#FFFFFF",
                        on_click=lambda e: self._toggle_inspector(),
                    ),
                ],
                spacing=12,
            ),
        )
        self.page.add(
            ft.Column(
                [
                    toolbar,
                    ft.Row([left, workspace, self.right_panel], expand=True, spacing=0),
                    ft.Container(content=self.status, padding=7, bgcolor="#FFFFFF"),
                ],
                expand=True,
                spacing=0,
            )
        )
        self._wire_focus()

    def _flush_text_drafts(self):
        # Keep edits across a pointer-down that unmounts the input before Flet
        # delivers blur. Draft updates never repaint the field or disturb its caret.
        if self.session._gesture_before is not None:
            return False
        drafts, self._text_drafts = self._text_drafts, {}
        changed = False
        for eid, (document, value) in drafts.items():
            if document is not self.session.document:
                continue
            element = next((item for item in document.elements if item.id == eid), None)
            if (
                isinstance(element, TextElement)
                and element.field is None
                and not element.locked
                and (element.text or "") != value
            ):
                changed = self.session.set_text(eid, text=value, field=None) or changed
        return changed

    def _input_focus(self, e):
        # Keep shortcuts disabled after blur too, until the user clicks the canvas.
        self._focus_canvas = False

    def _wire_focus(self):
        # Flet 1.1 stores many public dataclass properties (including Container
        # content) in _values. Walking vars() misses nested input controls.
        seen = set()

        def visit(control):
            if id(control) in seen:
                return
            seen.add(id(control))
            if isinstance(control, (ft.TextField, ft.Dropdown)):
                control.on_focus = self._input_focus
            for field in fields(control):
                if field.name.startswith("_") or field.name == "data" or field.metadata.get("skip"):
                    continue
                value = getattr(control, field.name)
                if isinstance(value, ft.Control):
                    visit(value)
                elif isinstance(value, (list, tuple)):
                    for child in value:
                        if isinstance(child, ft.Control):
                            visit(child)

        for control in (self.context_bar, self.properties, self.layers):
            visit(control)

    def _show_dialog(self, title, controls, width=480):
        self._focus_canvas = False
        self._dialog_open = True

        def close(e):
            self.page.pop_dialog()
            self._dialog_open = False
            if title == "Modelli":
                self._model_picker_open = False

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(title),
                modal=True,
                content=ft.Container(
                    width=width,
                    height=min(560, max(260, (self.page.height or 900) - 200)),
                    content=ft.Column(controls, scroll=ft.ScrollMode.AUTO, spacing=10),
                ),
                actions=[ft.TextButton("Chiudi", on_click=close)],
            )
        )

    def _open_models(self, e):
        self._model_picker_open = True
        self.model_search.value = ""
        self._refresh_library()
        self._show_dialog(
            "Modelli",
            [
                ft.Row(
                    [
                        self.model_search,
                        ft.IconButton(
                            ft.Icons.REFRESH,
                            tooltip="Aggiorna cartelle",
                            on_click=lambda e: self._refresh_library(),
                        ),
                    ]
                ),
                self.library,
                ft.Text("Cartella modelli inclusi", size=11),
                ft.Text(str(builtin_directory()), size=10, selectable=True),
                ft.Text("Cartella modelli personali", size=11),
                ft.Text(str(self.library_path), size=10, selectable=True),
                ft.Button("Salva nei miei modelli", on_click=self._save_library),
                ft.Text(
                    "I modelli NBP principali richiedono anche l’etichetta istruzioni.", size=11
                ),
            ],
        )

    def _open_document(self, e):
        self._show_dialog(
            "Documento e visualizzazione",
            [
                self.name_field,
                self.description_field,
                self.category_field,
                ft.Row([self.width_field, self.height_field]),
                self.safety_field,
                self.snap,
                ft.Checkbox(
                    label="Guide magnetiche",
                    value=self.session.magnetic,
                    on_change=lambda e: setattr(self.session, "magnetic", bool(e.control.value)),
                ),
                ft.Checkbox(
                    label="Mostra griglia", value=self.show_grid, on_change=self._toggle_grid
                ),
                ft.Checkbox(
                    label="Margini di sicurezza",
                    value=self.show_margins,
                    on_change=self._toggle_margins,
                ),
            ],
        )

    def _open_data(self, e):
        if self.job:
            self._show_dialog(
                "Lavoro da LabGale",
                [
                    ft.Text(
                        "Etichetta unica del gestionale: seleziona una riga per modificarne testo, carattere e posizione. Le modifiche restano in questo lavoro."
                        if self.editable_job
                        else "Il PDF comprende tutte le varianti e le copie ricevute. Le copie nelle impostazioni le moltiplicano."
                    ),
                    ft.Dropdown(
                        label="Etichetta / contenitore"
                        if self.editable_job
                        else "Variante in anteprima",
                        value=str(self.job_item_index),
                        options=[
                            ft.DropdownOption(
                                key=str(i),
                                text=f"{item.values['numero_lotto']} · {item.values['contenuto']} · {item.copies} copie",
                            )
                            for i, item in enumerate(self.job.items)
                        ],
                        on_select=self._job_item_changed,
                    ),
                    ft.Row(
                        [
                            ft.TextButton(
                                "Parte precedente", on_click=lambda e: self._job_turn(-1)
                            ),
                            ft.TextButton("Parte successiva", on_click=lambda e: self._job_turn(1)),
                        ],
                        visible=not self.editable_job,
                    ),
                    self.validation_panel,
                ],
            )
            return
        self._show_dialog(
            "Dati e anteprima",
            [
                ft.Button(
                    "Seleziona lavorazione",
                    disabled=self.adapter is None,
                    on_click=self._choose_work_order,
                ),
                ft.TextButton("Dati dimostrativi", on_click=self._use_demo),
                ft.Text("Controlli sul documento", weight=ft.FontWeight.BOLD),
                self.validation_panel,
            ],
        )

    def _open_background(self, e):
        self._refresh_background_settings()
        self._show_dialog("Sfondo etichetta", [self.background_settings])

    def _refresh_background_settings(self):
        background = self.session.document.background
        controls = [
            ft.Button(
                "Carica PNG / JPEG" if background is None else "Sostituisci immagine",
                on_click=self._load_background,
            ),
            ft.Text(
                "Per 57 × 31 mm: consigliati almeno 674 × 366 pixel (300 dpi). "
                "Massimo 1,4 MB. Lo sfondo viene salvato nel modello e stampato nel PDF.",
                size=12,
            ),
        ]
        if background:
            controls.extend(
                [
                    ft.Dropdown(
                        label="Adattamento",
                        value=background.fit,
                        dense=True,
                        options=[
                            ft.DropdownOption(key="cover", text="Riempi · ritaglia al centro"),
                            ft.DropdownOption(
                                key="contain", text="Intera immagine · bordi bianchi"
                            ),
                            ft.DropdownOption(key="stretch", text="Estendi · deforma"),
                        ],
                        on_select=lambda e: self._set_background_property("fit", e.control.value),
                    ),
                    ft.TextField(
                        label="Opacità %",
                        value=f"{background.opacity * 100:g}",
                        dense=True,
                        on_submit=self._set_background_opacity,
                    ),
                    ft.Checkbox(
                        label="Mostra e stampa lo sfondo",
                        value=background.visible,
                        on_change=lambda e: self._set_background_property(
                            "visible", bool(e.control.value)
                        ),
                    ),
                    ft.TextButton(
                        "Rimuovi sfondo",
                        on_click=lambda e: self._try_edit(
                            lambda: self.session._edit(
                                lambda: setattr(self.session.document, "background", None)
                            )
                        ),
                    ),
                ]
            )
        self.background_settings.controls = controls
        self._update(self.background_settings)

    def _set_background_property(self, key, value):
        background = self.session.document.background
        if background is None:
            return
        try:
            updated = LabelBackground.model_validate({**background.model_dump(), key: value})
            self._try_edit(
                lambda: self.session._edit(
                    lambda: setattr(self.session.document, "background", updated)
                )
            )
        except ValueError as exc:
            self._message(f"Sfondo non valido: {exc}", error=True)

    def _set_background_opacity(self, e):
        try:
            value = float(e.control.value.replace(",", ".")) / 100
            if not 0 <= value <= 1:
                raise ValueError("Usa un valore da 0 a 100")
            self._set_background_property("opacity", value)
        except ValueError as exc:
            self._message(f"Opacità non valida: {exc}", error=True)

    async def _load_background(self, e):
        import base64

        try:
            files = await ft.FilePicker().pick_files(
                allow_multiple=False,
                with_data=True,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["png", "jpg", "jpeg"],
            )
            if not files:
                return
            raw = files[0].bytes
            if raw is None or len(raw) > 1_400_000:
                raise ValueError("File troppo grande: massimo 1,4 MB")
            read_background_image(raw)
            current = self.session.document.background
            values = current.model_dump() if current else {}
            updated = LabelBackground.model_validate(
                {**values, "image_base64": base64.b64encode(raw).decode("ascii")}
            )
            candidate = self.session.document.model_copy(deep=True)
            candidate.background = updated
            if len(candidate.to_json().encode("utf-8")) > 2_000_000:
                raise ValueError("Il modello supera 2 MB: riduci l'immagine di sfondo")
            self._try_edit(
                lambda: self.session._edit(
                    lambda: setattr(self.session.document, "background", updated)
                )
            )
        except (OSError, ValueError) as exc:
            self._message(f"Caricamento sfondo non riuscito: {exc}", error=True)

    def _open_print(self, e):
        self._show_dialog(
            "Stampa PDF · dimensioni effettive",
            [
                self.media,
                self.copies,
                self.print_margin,
                ft.Row([self.offset_x, self.offset_y]),
                ft.Row([self.gap_x, self.gap_y]),
                ft.Text(
                    "Esporta il PDF, poi scegli la stampante nel lettore PDF. Stampa al 100%.",
                    size=12,
                ),
                ft.Button("Esporta PDF", on_click=self._export_pdf),
            ],
        )

    def _choose_tool(self, kind):
        if self.preview_mode and kind not in {"select", "pan"}:
            self._message("Disattiva l'anteprima dati per aggiungere elementi")
            return
        if kind == "codes":
            self._show_dialog(
                "Inserisci codice",
                [
                    ft.Button("Codice QR", on_click=lambda e: self._insert_code("qr")),
                    ft.Button(
                        "Codice a barre Code128", on_click=lambda e: self._insert_code("barcode")
                    ),
                ],
                width=320,
            )
            return
        if kind not in {"select", "pan"}:
            self._add(kind)
            kind = "select"
        if self.interaction.state in {
            InteractionState.DRAGGING,
            InteractionState.RESIZING,
            InteractionState.PANNING,
        }:
            self._cancel_drag()
        self.tool = kind
        pan = kind == "pan"
        for name, callback in (
            ("on_tap_down", self._canvas_down),
            ("on_tap", self._canvas_tap),
            ("on_pan_start", self._canvas_pan_start),
            ("on_pan_update", self._canvas_pan_update),
            ("on_pan_end", self._canvas_pan_end),
            ("on_pan_cancel", self._canvas_pan_cancel),
        ):
            setattr(self.canvas_input, name, None if pan else callback)
        self.canvas_wrapper.ignore_interactions = pan
        self._update(self.canvas_wrapper)
        self._update(self.canvas_input)
        self.viewport_input.mouse_cursor = ft.MouseCursor.GRAB if pan else ft.MouseCursor.BASIC
        self._update(self.viewport_input)
        for key, button in self.tool_buttons.items():
            button.bgcolor = MINT if key == kind else None
            button.update()
        self._focus_canvas = True

    def _insert_code(self, kind):
        self.page.pop_dialog()
        self._dialog_open = False
        self._add(kind)

    def _toggle_inspector(self):
        self.right_panel.visible = not self.right_panel.visible
        self._update(self.right_panel)

    def _adapt_window(self, e):
        width = self.page.width or 1420
        if isinstance(width, (int, float)):
            target = 260 if width < 1100 else 300
            if self.right_panel.width != target:
                self.right_panel.width = target
                self._update(self.right_panel)

    def _show_right_tab(self, tab):
        self.right_tab = tab
        self.right_body.content = self.properties if tab == "properties" else self.layers
        self._update(self.right_body)

    @staticmethod
    def _update(control):
        try:
            _ = control.page
        except RuntimeError:
            return
        control.update()

    def _message(self, text: str, *, error: bool = False) -> None:
        self.status.value = text
        self.status.color = ft.Colors.RED_700 if error else ft.Colors.GREY_700
        self._update(self.status)

    def _refresh_toolbar(self) -> None:
        self.undo_button.disabled = not self.session.can_undo
        self.redo_button.disabled = not self.session.can_redo
        self._update(self.undo_button)
        self._update(self.redo_button)
        self.document_title.value = self.session.document.name + (
            " · Modificato" if self.session.document.to_json() != self.saved_snapshot else ""
        )
        self._update(self.document_title)

    def _refresh(self) -> None:
        self._flush_text_drafts()
        self.session.prune_selection()
        self._refresh_canvas()
        self._refresh_properties()
        self._refresh_layers()
        self._refresh_toolbar()
        self._refresh_context()
        self._refresh_background_settings()
        issues = validate_document(self.session.document)
        if self.editable_job:
            from ..integration.editable_layout import validate_editable_layout

            issues = validate_editable_layout(self.session.document, self._current_values())
        if self.preview_mode and not self.editable_job:
            issues += validate_rendered_text(self.session.document, self._current_values())
            if self.real_data and not self.job:
                issues += validate_label_data(self.session.document, self._current_values())
        if self.job and self._job_error:
            from ..core.validation import ValidationIssue

            issues.append(ValidationIssue("JOB_LAYOUT", "error", self._job_error))
        self.validation_panel.controls = [
            ft.Text(
                i.message, size=11, color=ft.Colors.RED_700 if i.severity == "error" else "#64748B"
            )
            for i in issues
        ] or [
            ft.Text(
                "Nessun avviso geometrico" if not self.preview_mode else "Controlli completati",
                size=11,
            )
        ]
        self._update(self.validation_panel)
        summary = f"{len(self.session.document.elements)} elementi · "
        summary += f"{self.session.document.dimensions.width_mm:g} × "
        summary += f"{self.session.document.dimensions.height_mm:g} mm"
        if self.job:
            summary += f" · LabGale: {len(self.job.items)} varianti · {sum(i.copies for i in self.job.items)} copie"
            summary += f" · Variante {self.job_item_index + 1}, parte {self.job_page_index + 1}"
            if self.editable_job:
                summary += " · Etichetta unica modificabile"
        if issues:
            summary += f" · {len(issues)} avvisi di validazione"
        if self.session.document.to_json() != self.saved_snapshot:
            summary += " · Modifiche non salvate"
        self._message(summary)

    def _add(self, kind: str) -> None:
        self._flush_text_drafts()
        try:
            self.session.add(kind)
            self._refresh()
        except (ValueError, RuntimeError) as exc:
            self._message(str(exc), error=True)

    def _drop(self, e: ft.DragTargetEvent) -> None:
        if self.preview_mode:
            return
        kind = getattr(getattr(e, "src", None), "data", None)
        if kind in {"text", "field", "rectangle", "line", "image", "qr", "barcode"}:
            self._choose_tool("select")
            point = e.local_position
            self._try_edit(
                lambda: self.session.add(kind, x_mm=point.x / self.scale, y_mm=point.y / self.scale)
            )

    def _display_text(self, element: TextElement) -> str:
        if getattr(self, "preview_mode", False):
            values = self._current_values()
            value = (
                str(values.get(element.field) or "")
                if element.field
                else resolve_text(element.text or "", values)
            )
            return "\n".join(text_lines(value, element))
        if element.field:
            field = FIELD_REGISTRY.get(element.field)
            return f"«{field.label if field else element.field}»"
        return preview_text(element.text or "", FIELD_REGISTRY)

    def _appearance(self, element: LabelElement, width: float, height: float) -> ft.Control:
        if isinstance(element, TextElement):
            size_px = element.style.font_size_pt * self.scale / 2.83465
            alignment = {
                "left": ft.TextAlign.LEFT,
                "center": ft.TextAlign.CENTER,
                "right": ft.TextAlign.RIGHT,
            }[element.style.alignment]
            return ft.Container(
                width=width,
                height=height,
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                bgcolor=None,
                padding=0 if self.editable_job else 1,
                content=ft.Text(
                    self._display_text(element),
                    no_wrap=bool(
                        self.editable_job
                        and element.id.startswith("legacy-")
                        and "\n" not in (element.text or "")
                    ),
                    size=size_px,
                    color=element.style.color,
                    font_family=element.style.font_family,
                    style=ft.TextStyle(height=1.2),
                    text_align=alignment,
                    weight=ft.FontWeight.BOLD if element.style.bold else ft.FontWeight.NORMAL,
                    italic=element.style.italic,
                ),
            )
        if isinstance(element, GraphicElement):
            from ..core.graphics import graphic_bytes

            try:
                raw = graphic_bytes(element, self._current_values())
                return ft.Image(src=raw, width=width, height=height, fit=ft.BoxFit.CONTAIN)
            except ValueError:
                return ft.Container(
                    width=width,
                    height=height,
                    bgcolor="#F1F5F9",
                    content=ft.Text(
                        "Carica immagine" if element.type == "image" else "Codice non valido",
                        size=10,
                    ),
                )
        if isinstance(element, ShapeElement):
            if element.type == "line":
                stroke_px = max(1.0, element.stroke_width_pt * self.scale / 2.83465)
                return ft.Stack(
                    width=width,
                    height=height,
                    controls=[
                        ft.Container(
                            top=max(0, (height - stroke_px) / 2),
                            left=0,
                            width=width,
                            height=stroke_px,
                            bgcolor=element.stroke_color,
                        ),
                    ],
                )
            return ft.Container(
                width=width,
                height=height,
                bgcolor=element.fill_color,
                border=ft.Border.all(
                    max(1, element.stroke_width_pt * self.scale / 2.83465), element.stroke_color
                ),
            )
        return ft.Container(width=width, height=height)

    def _refresh_canvas(self) -> None:
        document = self.session.document
        self.canvas.width = document.dimensions.width_mm * self.scale
        self.canvas.height = document.dimensions.height_mm * self.scale
        self.node_controls.clear()
        self.handles.clear()
        controls: list[ft.Control] = [
            ft.Container(
                width=self.canvas.width,
                height=self.canvas.height,
                bgcolor=ft.Colors.WHITE,
            ),
        ]
        if document.background and document.background.visible:
            try:
                raw = background_bytes(
                    document.background, document.dimensions.width_mm, document.dimensions.height_mm
                )
                controls.append(
                    ft.Container(
                        width=self.canvas.width,
                        height=self.canvas.height,
                        ignore_interactions=True,
                        content=ft.Image(
                            src=raw,
                            width=self.canvas.width,
                            height=self.canvas.height,
                            fit=ft.BoxFit.FILL,
                        ),
                    )
                )
            except ValueError:
                pass  # The validation panel/export reports invalid imported backgrounds.
        for element in document.elements:
            if not element.visible:
                continue
            node = self._element_node(element)
            self.node_controls[element.id] = node
            controls.append(node)
        self._add_canvas_guides(controls)
        self.selection_overlay = ft.Stack(
            width=self.canvas.width, height=self.canvas.height, controls=self._selection_controls()
        )
        controls.append(
            ft.Container(content=self.selection_overlay, ignore_interactions=True, left=0, top=0)
        )
        self.canvas.controls = controls
        self._update(self.canvas)
        self.ruler_x.controls = [
            ft.Container(
                width=5 * self.scale, height=18, content=ft.Text(str(n), size=9, color="#64748B")
            )
            for n in range(0, int(document.dimensions.width_mm), 5)
        ]
        self.ruler_y.controls = [
            ft.Container(
                width=22, height=5 * self.scale, content=ft.Text(str(n), size=9, color="#64748B")
            )
            for n in range(0, int(document.dimensions.height_mm), 5)
        ]
        self._update(self.ruler_x)
        self._update(self.ruler_y)
        self._position_sheet()

    def _deselect(self):
        self.session.select(None)
        self.interaction.reset()
        self._refresh()

    def _section(self, name, controls, *, disabled=False):
        return ft.ExpansionTile(
            title=ft.Text(name, size=12, weight=ft.FontWeight.BOLD),
            expanded=self.section_open.get(name, False),
            dense=True,
            tile_padding=ft.Padding.symmetric(horizontal=4),
            controls_padding=6,
            controls=[ft.Column(controls, spacing=6, disabled=disabled)],
            on_change=lambda e: self.section_open.__setitem__(name, e.control.expanded),
        )

    def _selected_texts(self):
        return [
            e
            for e in self.session.selection_elements()
            if isinstance(e, TextElement) and not e.locked
        ]

    def _merge_texts(self, e=None):
        if not self.preview_mode:
            self._try_edit(self.session.merge_text_selection)

    def _merge_button(self):
        return ft.TextButton(
            "Unisci testi",
            on_click=self._merge_texts,
            disabled=self.preview_mode or not self.session.can_merge_text_selection(),
            tooltip="Unisce dall'alto verso il basso, una riga per campo, con lo stile del primo testo",
        )

    def _multi_properties(self, items):
        texts = self._selected_texts()
        controls = [ft.Text(f"{len(items)} elementi selezionati", weight=ft.FontWeight.BOLD)]
        if texts:
            anchor = self.session.selected if self.session.selected in texts else texts[-1]
            fields = self._text_fields(anchor)
            controls.extend(
                [
                    ft.Text(f"Le modifiche valgono per {len(texts)} testi sbloccati.", size=12),
                    self._section("Aspetto comune", [fields[0], fields[4], fields[5], fields[1]]),
                ]
            )
            if any(e.style != anchor.style for e in texts):
                controls.insert(
                    2,
                    ft.Text(
                        "Formattazioni diverse: sono mostrati i valori dell'ultimo testo.", size=11
                    ),
                )
        else:
            controls.append(
                ft.Text("Seleziona campi di testo sbloccati per modificarne il font.", size=12)
            )
        controls.extend(
            [
                self._merge_button(),
                ft.Text(
                    "Per unire seleziona solo testi visibili e sbloccati. L'unione si può annullare.",
                    size=11,
                ),
            ]
        )
        self.properties.controls = controls
        self._wire_focus()
        self._update(self.properties)

    def _refresh_properties(self) -> None:
        element = self.session.selected
        self.properties.disabled = self.preview_mode
        items = self.session.selection_elements()
        if len(items) > 1:
            self._multi_properties(items)
            return
        if element is None:
            self.properties.controls = [
                ft.Text("Clicca un elemento sul foglio per modificarlo.", size=12, color="#64748B"),
                ft.TextButton("Impostazioni documento", on_click=self._open_document),
            ]
            self._update(self.properties)
            return
        locked = element.locked
        transform = [
            ft.Row(
                [
                    self._number_input("X mm", element.position.x_mm, "x"),
                    self._number_input("Y mm", element.position.y_mm, "y"),
                ],
                spacing=6,
            ),
            ft.Row(
                [
                    self._number_input("L mm", element.size.width_mm, "width"),
                    self._number_input("H mm", element.size.height_mm, "height"),
                ],
                spacing=6,
            ),
        ]
        self.properties.controls = [
            ft.Row(
                [
                    ft.Text(element.name or element.type, weight=ft.FontWeight.BOLD, expand=True),
                    ft.IconButton(
                        ft.Icons.LOCK_OUTLINE if locked else ft.Icons.LOCK_OPEN,
                        tooltip="Sblocca elemento" if locked else "Blocca elemento",
                        on_click=lambda e: self._toggle("locked"),
                    ),
                ]
            ),
            self._section("Trasformazione", transform, disabled=locked),
        ]
        if isinstance(element, TextElement):
            fields = self._text_fields(element)
            self.properties.controls.extend(
                [
                    self._section("Contenuto", [fields[3]], disabled=locked),
                    self._section("Dati dinamici", [fields[2]], disabled=locked),
                    self._section(
                        "Aspetto", [fields[0], fields[4], fields[5], fields[1]], disabled=locked
                    ),
                ]
            )
        elif isinstance(element, ShapeElement):
            self.properties.controls.append(
                self._section("Aspetto", self._shape_fields(element), disabled=locked)
            )
        elif isinstance(element, GraphicElement):
            self.properties.controls.append(
                self._section("Contenuto", self._graphic_fields(element), disabled=locked)
            )
        self.properties.controls.append(
            self._section(
                "Avanzate",
                [
                    ft.TextField(
                        label="Nome elemento",
                        value=element.name,
                        dense=True,
                        disabled=locked,
                        on_submit=lambda e: self._try_edit(
                            lambda: self.session.rename_element(element.id, e.control.value)
                        ),
                    ),
                    ft.Checkbox(
                        label="Visibile",
                        value=element.visible,
                        on_change=lambda e: self._toggle("visible"),
                    ),
                    ft.Row(
                        [
                            ft.TextButton("Duplica", on_click=lambda e: self._duplicate()),
                            ft.TextButton(
                                "Elimina", disabled=locked, on_click=lambda e: self._delete()
                            ),
                        ]
                    ),
                ],
                disabled=False,
            )
        )
        self._wire_focus()
        self._update(self.properties)

    def _refresh_context(self):
        element = self.session.selected
        items = self.session.selection_elements()
        if len(items) > 1:
            texts = self._selected_texts()
            controls = [ft.Text(f"{len(items)} selezionati", size=12)]
            if texts:
                anchor = element if element in texts else texts[-1]
                fields = self._text_fields(anchor)
                fields[0].width = 130
                fields[1].width = 120
                controls.extend([fields[0], fields[4], fields[5], fields[1]])
            controls.append(self._merge_button())
        elif element is None:

            def dimension(e, key):
                target = self.width_field if key == "width" else self.height_field
                target.value = e.control.value
                self._change_page_dimensions(e)

            controls = [
                ft.Text("Etichetta", size=12, color="#64748B"),
                ft.TextField(
                    label="L mm",
                    value=f"{self.session.document.dimensions.width_mm:g}",
                    dense=True,
                    width=82,
                    on_submit=lambda e: dimension(e, "width"),
                ),
                ft.TextField(
                    label="H mm",
                    value=f"{self.session.document.dimensions.height_mm:g}",
                    dense=True,
                    width=82,
                    on_submit=lambda e: dimension(e, "height"),
                ),
                ft.Checkbox(label="Griglia", value=self.show_grid, on_change=self._toggle_grid),
                ft.TextButton("Documento", on_click=self._open_document),
                ft.TextButton("Dati / anteprima", on_click=self._open_data),
            ]
        elif isinstance(element, TextElement):
            fields = self._text_fields(element)
            fields[0].width = 130
            fields[1].width = 120
            controls = [fields[0], fields[4], fields[5], fields[1]]
        elif isinstance(element, ShapeElement):
            controls = [
                *self._shape_fields(element),
                self._number_input("L mm", element.size.width_mm, "width"),
                self._number_input("H mm", element.size.height_mm, "height"),
            ]
            for c in controls:
                if isinstance(c, ft.TextField):
                    c.width = 120
        else:
            controls = [
                self._number_input("L mm", element.size.width_mm, "width"),
                self._number_input("H mm", element.size.height_mm, "height"),
            ]
            if element.type == "image":
                controls.extend(
                    [
                        ft.Checkbox(
                            label="Proporzioni",
                            value=self.keep_image_ratio,
                            on_change=lambda e: setattr(
                                self, "keep_image_ratio", bool(e.control.value)
                            ),
                        ),
                        *self._graphic_fields(element),
                    ]
                )
            else:
                controls.extend(self._graphic_fields(element))
        value = f"{self.scale:g}"
        self.zoom.options = [
            ft.DropdownOption(key=k, text=label)
            for k, label in [("5.25", "70%"), ("7.5", "100%"), ("9.75", "130%"), ("12", "160%")]
        ]
        if value not in {o.key for o in self.zoom.options}:
            self.zoom.options.append(
                ft.DropdownOption(key=value, text=f"{round(self.scale / BASE_PX_MM * 100)}%")
            )
        self.zoom.value = value
        self._update(self.zoom)
        self.context_bar.controls = controls
        self.context_bar.disabled = self.preview_mode or (
            not self._selected_texts() if len(items) > 1 else bool(element and element.locked)
        )
        self.context_title.value = (
            f"{self.session.document.dimensions.width_mm:g} × {self.session.document.dimensions.height_mm:g} mm · "
            + (
                "Anteprima"
                if self.preview_mode
                else (element.name or element.type if element else "Nessuna selezione")
            )
        )
        self._wire_focus()
        self._update(self.context_bar)
        self._update(self.context_title)

    def _number_input(self, label: str, number: float, key: str) -> ft.TextField:
        element_id = self.session.selected_id

        def save(e):
            if self.session.selected_id != element_id:
                return
            selected = self.session.selected
            if selected is None or selected.locked:
                return
            try:
                value = float(e.control.value.replace(",", "."))
                coords = {
                    "x": selected.position.x_mm,
                    "y": selected.position.y_mm,
                    "width": selected.size.width_mm,
                    "height": selected.size.height_mm,
                }
                coords[key] = value
                if (
                    selected.type == "image"
                    and self.keep_image_ratio
                    and key in {"width", "height"}
                ):
                    from math import isfinite

                    if not isfinite(value):
                        raise ValueError("Dimensione non valida")
                    factor = value / (
                        selected.size.width_mm if key == "width" else selected.size.height_mm
                    )
                    min_w, min_h = self.session.minimum_size(selected)
                    factor = max(
                        factor, min_w / selected.size.width_mm, min_h / selected.size.height_mm
                    )
                    factor = min(
                        factor,
                        (self.session.document.dimensions.width_mm - selected.position.x_mm)
                        / selected.size.width_mm,
                        (self.session.document.dimensions.height_mm - selected.position.y_mm)
                        / selected.size.height_mm,
                    )
                    coords["width"], coords["height"] = (
                        selected.size.width_mm * factor,
                        selected.size.height_mm * factor,
                    )
                self.session.set_geometry(selected.id, **coords)
                self._refresh()
            except (ValueError, RuntimeError) as exc:
                self._message(f"Valore non valido: {exc}", error=True)

        return ft.TextField(
            label=label, value=f"{number:g}", width=104, dense=True, on_submit=save, on_blur=save
        )

    def _text_fields(self, element: TextElement) -> list[ft.Control]:
        bound_document = self.session.document
        initial_text = element.text or ""
        bound_selection = frozenset(e.id for e in self.session.selection_elements())

        def update_style(**changes):
            current_selection = frozenset(e.id for e in self.session.selection_elements())
            if self.session.document is bound_document and current_selection == bound_selection:
                self._try_edit(lambda: self.session.set_selection_style(**changes))

        options = [ft.DropdownOption(key="__static__", text="Testo libero")]
        options += [
            ft.DropdownOption(key=key, text=meta.label) for key, meta in FIELD_REGISTRY.items()
        ]

        def update_binding(e):
            selected = self.session.selected
            if (
                selected is None
                or selected.id != element.id
                or not isinstance(selected, TextElement)
            ):
                return
            field = None if e.control.value == "__static__" else e.control.value
            self._try_edit(
                lambda: self.session.set_text(
                    selected.id, text=selected.text or "Testo", field=field
                )
            )

        def remember_text(e):
            if self.session.document is not bound_document:
                return
            value = e.control.value or ""
            if value != initial_text:
                self._text_drafts[element.id] = (bound_document, value)
            else:
                self._text_drafts.pop(element.id, None)

        def update_text(e):
            remember_text(e)
            if self._flush_text_drafts():
                self._refresh()

        def update_size(e):
            selected = self.session.selected
            if selected is not None and element.id in self.session.selected_ids:
                try:
                    size = float(e.control.value.replace(",", "."))
                    update_style(font_size_pt=size)
                except ValueError as exc:
                    self._message(f"Dimensione non valida: {exc}", error=True)

        def update_alignment(e):
            selected = self.session.selected
            if selected is not None and element.id in self.session.selected_ids:
                update_style(alignment=e.control.value)

        return [
            ft.Dropdown(
                label="Font",
                dense=True,
                value=element.style.font_family,
                options=[
                    ft.DropdownOption(key=k, text=k)
                    for k in ("Helvetica", "Times-Roman", "Courier")
                ],
                on_select=lambda e: update_style(font_family=e.control.value),
            ),
            ft.TextField(
                label="Colore #RRGGBB",
                dense=True,
                value=element.style.color,
                on_submit=lambda e: update_style(color=e.control.value),
            ),
            ft.Dropdown(
                label="Contenuto",
                dense=True,
                value=element.field or "__static__",
                options=options,
                on_select=update_binding,
                disabled=element.locked,
            ),
            ft.TextField(
                label="Testo",
                value=element.text or "",
                multiline=True,
                min_lines=2,
                max_lines=4,
                dense=True,
                disabled=bool(element.field) or element.locked,
                on_change=remember_text,
                on_blur=update_text,
            ),
            ft.Row(
                [
                    ft.TextField(
                        label="Font (pt)",
                        value=f"{element.style.font_size_pt:g}",
                        width=90,
                        dense=True,
                        disabled=element.locked,
                        on_submit=update_size,
                        on_blur=update_size,
                    ),
                    ft.Dropdown(
                        label="Allinea",
                        dense=True,
                        width=120,
                        value=element.style.alignment,
                        disabled=element.locked,
                        options=[
                            ft.DropdownOption(key=k, text=label)
                            for k, label in (
                                ("left", "Sinistra"),
                                ("center", "Centro"),
                                ("right", "Destra"),
                            )
                        ],
                        on_select=update_alignment,
                    ),
                ],
                spacing=6,
            ),
            ft.Row(
                [
                    ft.Checkbox(
                        label="Grassetto",
                        value=element.style.bold,
                        disabled=element.locked,
                        on_change=lambda e: update_style(bold=e.control.value),
                    ),
                    ft.Checkbox(
                        label="Corsivo",
                        value=element.style.italic,
                        disabled=element.locked,
                        on_change=lambda e: update_style(italic=e.control.value),
                    ),
                ],
                wrap=True,
                spacing=0,
            ),
        ]

    def _graphic_fields(self, element):
        import base64

        async def load(e):
            try:
                files = await ft.FilePicker().pick_files(
                    allow_multiple=False,
                    with_data=True,
                    file_type=ft.FilePickerFileType.CUSTOM,
                    allowed_extensions=["png", "jpg", "jpeg"],
                )
                if not files:
                    return
                raw = files[0].bytes
                if raw is None or len(raw) > 1400000:
                    raise ValueError("Immagine troppo grande: massimo 1,4 MB")
                from ..core.graphics import graphic_bytes

                candidate = element.model_copy(deep=True)
                candidate.image_base64 = base64.b64encode(raw).decode("ascii")
                graphic_bytes(candidate, {})
                self._try_edit(
                    lambda: self.session._edit(
                        lambda: setattr(
                            self.session.find(element.id), "image_base64", candidate.image_base64
                        )
                    )
                )
            except (OSError, ValueError) as exc:
                self._message(str(exc), error=True)

        if element.type == "image":
            return [ft.Button("Carica immagine", disabled=element.locked, on_click=load)]
        return [
            ft.TextField(
                label="Testo o {{campo}}",
                value=element.value,
                dense=True,
                disabled=element.locked,
                on_submit=lambda e: self._try_edit(
                    lambda: self.session._edit(
                        lambda: setattr(self.session.find(element.id), "value", e.control.value)
                    )
                ),
            )
        ]

    def _shape_fields(self, element: ShapeElement) -> list[ft.Control]:
        def change(e, key):
            value = e.control.value
            if key == "stroke_width_pt":
                try:
                    value = float(value.replace(",", "."))
                except ValueError:
                    self._message("Spessore non valido", error=True)
                    return
            self._try_edit(lambda: self.session.set_shape(element.id, **{key: value}))

        controls = [
            ft.TextField(
                label="Bordo",
                value=element.stroke_color,
                dense=True,
                on_submit=lambda e: change(e, "stroke_color"),
            ),
            ft.TextField(
                label="Spessore pt",
                value=f"{element.stroke_width_pt:g}",
                dense=True,
                on_submit=lambda e: change(e, "stroke_width_pt"),
            ),
        ]
        if element.type == "rectangle":
            controls.insert(
                0,
                ft.TextField(
                    label="Riempimento",
                    value=element.fill_color or "",
                    dense=True,
                    on_submit=lambda e: change(e, "fill_color"),
                ),
            )
        return controls

    def _refresh_layers(self) -> None:
        rows = []
        if len(self.session.selection_elements()) > 1:
            rows.extend(
                [
                    ft.Text(
                        f"{len(self.session.selection_elements())} elementi selezionati", size=12
                    ),
                    self._merge_button(),
                ]
            )
        for element in reversed(self.session.document.elements):
            name = (
                element.name
                or getattr(element, "field", None)
                or getattr(element, "text", None)
                or element.type
            )
            rows.append(
                ft.Container(
                    padding=2,
                    border_radius=4,
                    bgcolor=MINT if element.id in self.session.selected_ids else "#FFFFFF",
                    content=ft.Row(
                        [
                            ft.Checkbox(
                                value=element.id in self.session.selected_ids,
                                on_change=lambda e, eid=element.id: self._multi_select(
                                    eid, e.control.value
                                ),
                            ),
                            ft.TextButton(
                                ft.Text(
                                    name, size=11, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS
                                ),
                                tooltip=name,
                                expand=True,
                                on_click=lambda e, eid=element.id: self._select(eid),
                            ),
                            ft.IconButton(
                                ft.Icons.VISIBILITY_OUTLINED
                                if element.visible
                                else ft.Icons.VISIBILITY_OFF_OUTLINED,
                                icon_size=15,
                                tooltip="Visibilità",
                                on_click=lambda e, eid=element.id: self._layer_toggle(
                                    eid, "visible"
                                ),
                            ),
                            ft.IconButton(
                                ft.Icons.LOCK_OUTLINE if element.locked else ft.Icons.LOCK_OPEN,
                                icon_size=15,
                                tooltip="Blocco",
                                on_click=lambda e, eid=element.id: self._layer_toggle(
                                    eid, "locked"
                                ),
                            ),
                        ],
                        spacing=0,
                    ),
                )
            )
        rows.extend(
            [
                ft.Row(
                    [
                        ft.IconButton(
                            ft.Icons.ARROW_UPWARD,
                            tooltip="Porta avanti",
                            on_click=lambda e: self._layer_selected(1),
                        ),
                        ft.IconButton(
                            ft.Icons.ARROW_DOWNWARD,
                            tooltip="Porta indietro",
                            on_click=lambda e: self._layer_selected(-1),
                        ),
                        ft.IconButton(
                            ft.Icons.EDIT_OUTLINED,
                            tooltip="Rinomina elemento",
                            on_click=self._rename_layer,
                        ),
                        ft.IconButton(
                            ft.Icons.COPY,
                            tooltip="Copia selezione",
                            on_click=lambda e: self.session.copy_selection(),
                        ),
                        ft.IconButton(
                            ft.Icons.CONTENT_PASTE,
                            tooltip="Incolla",
                            on_click=lambda e: self._try_edit(self.session.paste),
                        ),
                    ],
                    spacing=0,
                ),
                self._section(
                    "Organizza selezione",
                    [
                        ft.Row(
                            [
                                ft.TextButton(
                                    "Raggruppa",
                                    on_click=lambda e: self._try_edit(self.session.group_selection),
                                ),
                                ft.TextButton(
                                    "Separa",
                                    on_click=lambda e: self._try_edit(
                                        lambda: self.session.group_selection(True)
                                    ),
                                ),
                            ]
                        ),
                        ft.Dropdown(
                            label="Allinea",
                            dense=True,
                            options=[
                                ft.DropdownOption(key=k, text=v)
                                for k, v in [
                                    ("left", "Sinistra"),
                                    ("right", "Destra"),
                                    ("center", "Centro"),
                                    ("top", "Alto"),
                                    ("bottom", "Basso"),
                                ]
                            ],
                            on_select=lambda e: self._try_edit(
                                lambda: self.session.align_selection(e.control.value)
                            ),
                        ),
                        ft.Row(
                            [
                                ft.TextButton(
                                    "Distribuisci X",
                                    on_click=lambda e: self._try_edit(
                                        lambda: self.session.distribute_selection("x")
                                    ),
                                ),
                                ft.TextButton(
                                    "Y",
                                    on_click=lambda e: self._try_edit(
                                        lambda: self.session.distribute_selection("y")
                                    ),
                                ),
                            ]
                        ),
                    ],
                ),
            ]
        )
        self.layers.scroll = None
        self.layers.controls = [
            *rows[-2:],
            ft.Column(rows[:-2], scroll=ft.ScrollMode.AUTO, expand=True),
        ]
        self.layers.disabled = self.preview_mode
        self._wire_focus()
        self._update(self.layers)

    def _layer_toggle(self, eid, name):
        if not any(element.id == eid for element in self.session.document.elements):
            return
        self.session.select(eid)
        self._try_edit(lambda: self.session.toggle(eid, name))

    def _layer_selected(self, direction):
        if self.session.selected_id:
            self._layer(self.session.selected_id, direction)

    def _rename_layer(self, e):
        element = self.session.selected
        if element is None:
            return
        field = ft.TextField(label="Nome elemento", value=element.name, autofocus=True)

        def save(e):
            self.page.pop_dialog()
            self._dialog_open = False
            self._try_edit(lambda: self.session.rename_element(element.id, field.value))

        self._dialog_open = True
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Rinomina elemento"),
                content=field,
                actions=[
                    ft.TextButton("Salva", on_click=save),
                    ft.TextButton("Annulla", on_click=lambda e: self._close_dialog()),
                ],
            )
        )

    def _close_dialog(self):
        self.page.pop_dialog()
        self._dialog_open = False

    def _select(self, element_id: str):
        if not any(element.id == element_id for element in self.session.document.elements):
            return
        self.session.select(element_id)
        self._refresh()

    def _layer(self, element_id: str, direction: int):
        if not any(element.id == element_id for element in self.session.document.elements):
            return
        self.session.select(element_id)
        self._try_edit(lambda: self.session.change_layer(element_id, direction))

    def _try_edit(self, operation):
        self._flush_text_drafts()
        try:
            operation()
            self._refresh()
        except (RuntimeError, ValueError) as exc:
            self._message(str(exc), error=True)

    def _toggle(self, name: str):
        selected = self.session.selected
        if selected is not None:
            self._try_edit(lambda: self.session.toggle(selected.id, name))

    def _duplicate(self):
        selected = self.session.selected
        if selected is not None:
            self._try_edit(lambda: self.session.duplicate(selected.id))

    def _delete(self):
        selected = self.session.selected
        if selected is not None:
            self._try_edit(lambda: self.session.delete(selected.id))

    def _undo(self, e):
        if self.session.undo():
            self._sync_document_fields()
            self._refresh()

    def _redo(self, e):
        if self.session.redo():
            self._sync_document_fields()
            self._refresh()

    def _new(self, e):
        self._flush_text_drafts()

        def create_new():
            self.active_template_path = None
            self.session.replace_document(starter_document())
            self.saved_snapshot = self.session.document.to_json()
            self._sync_document_fields()
            self._refresh()
            self._message("Nuovo documento creato. Salva in JSON per conservare il modello.")

        if self.session.document.to_json() == self.saved_snapshot:
            create_new()
            return

        def confirm(e):
            self.page.pop_dialog()
            create_new()

        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Creare un nuovo modello?"),
                content=ft.Text("Le modifiche non salvate al modello corrente andranno perse."),
                actions=[
                    ft.TextButton("Annulla", on_click=lambda e: self.page.pop_dialog()),
                    ft.TextButton("Crea nuovo", on_click=confirm),
                ],
            )
        )

    def _load_magistrale(self, e):
        def change():
            self.session.replace_document(magistrale_capsule_template())
            self.saved_snapshot = self.session.document.to_json()
            self._sync_document_fields()
            self._refresh()
            self._message("Modello magistrale 57 × 31 mm caricato, senza dati personali.")

        if self.session.document.to_json() != self.saved_snapshot:

            def confirm(_):
                self.page.pop_dialog()
                change()

            self.page.show_dialog(
                ft.AlertDialog(
                    modal=True,
                    title=ft.Text("Ricaricare il modello magistrale?"),
                    content=ft.Text("Le modifiche non salvate saranno perse."),
                    actions=[
                        ft.TextButton("Annulla", on_click=lambda e: self.page.pop_dialog()),
                        ft.TextButton("Ricarica", on_click=confirm),
                    ],
                )
            )
        else:
            change()

    def _refresh_library(self, *, rescan=True):
        query = (self.model_search.value or "").strip().casefold()
        if rescan or not hasattr(self, "_model_catalogs"):
            self._model_catalogs = (builtin_catalog(), TemplateLibrary(self.library_path).scan())
        included, personal = self._model_catalogs

        def matches(path, doc):
            return query in f"{doc.name} {doc.category} {path.name}".casefold()

        def subtitle(path, doc):
            return f"{doc.dimensions.width_mm:g} × {doc.dimensions.height_mm:g} mm · {doc.category} · {path.name}"

        controls = [ft.Text("MODELLI DALLA CARTELLA", size=11, weight=ft.FontWeight.BOLD)]
        count = 0
        for resource, doc in included.entries:
            if not matches(resource, doc):
                continue
            count += 1
            controls.append(
                ft.ListTile(
                    title=ft.Text(doc.name),
                    subtitle=ft.Text(subtitle(resource, doc), size=11),
                    dense=True,
                    on_click=lambda e, p=resource: self._load_library_document(
                        lambda: read_template(p)
                    ),
                )
            )
        controls.append(ft.Text("I MIEI MODELLI", size=11, weight=ft.FontWeight.BOLD))
        for path, doc in personal.entries:
            if not matches(path, doc):
                continue
            count += 1
            controls.append(
                ft.Row(
                    [
                        ft.Container(
                            expand=True,
                            content=ft.ListTile(
                                title=ft.Text(doc.name),
                                subtitle=ft.Text(subtitle(path, doc), size=11),
                                dense=True,
                                on_click=lambda e, p=path: self._load_personal(p),
                            ),
                        ),
                        ft.IconButton(
                            ft.Icons.COPY,
                            icon_size=16,
                            tooltip="Duplica modello",
                            on_click=lambda e, p=path: self._library_action("duplicate", p),
                        ),
                        ft.IconButton(
                            ft.Icons.EDIT,
                            icon_size=16,
                            tooltip="Rinomina modello",
                            on_click=lambda e, p=path, n=doc.name: self._rename_library(p, n),
                        ),
                        ft.IconButton(
                            ft.Icons.DELETE_OUTLINE,
                            icon_size=16,
                            tooltip="Elimina modello",
                            on_click=lambda e, p=path: self._delete_library(p),
                        ),
                    ],
                    spacing=0,
                )
            )
        controls.append(
            ft.Text(f"{count} modelli disponibili" if not query else f"{count} risultati", size=11)
        )
        for problem in [*included.errors, *personal.errors]:
            controls.append(
                ft.Text(f"File non caricato · {problem}", size=11, color=ft.Colors.RED_700)
            )
        self.library.controls = controls
        self._update(self.library)

    def _load_personal(self, path):
        def loader():
            doc = read_template(path)
            self.active_template_path = path
            return doc

        self._load_library_document(loader)

    def _library_action(self, action, path):
        try:
            getattr(TemplateLibrary(self.library_path), action)(path)
            if action == "delete" and self.active_template_path == path:
                self.active_template_path = None
            self._refresh_library()
        except (OSError, ValueError) as exc:
            self._message(str(exc), error=True)

    def _rename_library(self, path, name):
        field = ft.TextField(label="Nome modello", value=name)

        def save(e):
            try:
                TemplateLibrary(self.library_path).rename(path, field.value)
                self.page.pop_dialog()
                self._refresh_library()
            except (OSError, ValueError) as exc:
                field.error_text = str(exc)
                self._update(field)

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Rinomina modello"),
                content=field,
                actions=[
                    ft.TextButton("Annulla", on_click=lambda e: self.page.pop_dialog()),
                    ft.TextButton("Salva", on_click=save),
                ],
            )
        )

    def _delete_library(self, path):
        def delete(e):
            self.page.pop_dialog()
            self._library_action("delete", path)

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Eliminare il modello personale?"),
                content=ft.Text("L'eliminazione del file è definitiva."),
                actions=[
                    ft.TextButton("Annulla", on_click=lambda e: self.page.pop_dialog()),
                    ft.TextButton("Elimina", on_click=delete),
                ],
            )
        )

    def _save_library(self, e):
        self._flush_text_drafts()
        try:
            path, document = TemplateLibrary(self.library_path).save(
                self._reusable_document(), self.active_template_path
            )
            self.active_template_path = path
            if not self.editable_job:
                self.session.document = document
            self.saved_snapshot = self.session.document.to_json()
            self._refresh_library()
            self._refresh()
            self._message(
                "Modello salvato senza i testi della lavorazione"
                if self.editable_job
                else "Modello salvato nella libreria personale"
            )
        except (OSError, ValueError) as exc:
            self._message(f"Salvataggio non riuscito: {exc}", error=True)

    def _load_library_document(self, loader):
        self._flush_text_drafts()

        def change():
            try:
                self.active_template_path = None
                document = loader()
                if self.editable_job:
                    from ..integration.editable_layout import materialize_document

                    document = materialize_document(document, self._current_values())
                self.session.replace_document(document)
                self.saved_snapshot = self.session.document.to_json()
                self._sync_document_fields()
                self._refresh()
                if self._model_picker_open:
                    self.page.pop_dialog()
                    self._model_picker_open = False
                    self._dialog_open = False
            except (ValueError, OSError) as exc:
                self._message(f"Apertura modello non riuscita: {exc}", error=True)

        if self.session.document.to_json() == self.saved_snapshot:
            change()
            return

        def confirm(e):
            self.page.pop_dialog()
            change()

        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Caricare il modello?"),
                content=ft.Text("Le modifiche non salvate saranno perse."),
                actions=[
                    ft.TextButton("Annulla", on_click=lambda e: self.page.pop_dialog()),
                    ft.TextButton("Carica", on_click=confirm),
                ],
            )
        )

    def _keyboard(self, e):
        key = e.key.lower().replace(" ", "")
        if (
            not self._focus_canvas
            or self._dialog_open
            or self.interaction.state == InteractionState.EDITING_TEXT
        ):
            return
        if key == "escape":
            self._cancel_drag() if self.interaction.state in {
                InteractionState.DRAGGING,
                InteractionState.RESIZING,
                InteractionState.PANNING,
            } else self._deselect()
            return
        if self.interaction.state in {
            InteractionState.DRAGGING,
            InteractionState.RESIZING,
            InteractionState.PANNING,
        }:
            return
        modifier = getattr(e, "ctrl", False) or getattr(e, "meta", False)
        shift = getattr(e, "shift", False)
        if modifier:
            if key == "z":
                self._redo(e) if shift else self._undo(e)
            elif key == "d" and not self.preview_mode:
                self._duplicate()
            elif key == "s":
                self._save_library(e)
            return
        self._canvas_key(e)

    def _canvas_key(self, e):
        if not self._focus_canvas or self.preview_mode or self.session.selected is None:
            return
        key = e.key.lower().replace(" ", "")
        moves = {
            "arrowleft": (-1, 0),
            "arrowright": (1, 0),
            "arrowup": (0, -1),
            "arrowdown": (0, 1),
        }
        if key in moves:
            selected = self.session.selected
            dx, dy = moves[key]
            step = 5 if getattr(e, "shift", False) else 0.5

            def nudge():
                self.session.begin_gesture(selected.id)
                self.session.move_to(
                    selected.id,
                    selected.position.x_mm + dx * step,
                    selected.position.y_mm + dy * step,
                )
                self.session.end_gesture()

            self._try_edit(nudge)
        elif key in {"delete", "backspace"}:
            self._delete()

    def _multi_select(self, eid, checked):
        self.session.prune_selection()
        element = next((item for item in self.session.document.elements if item.id == eid), None)
        if element is None:
            # Flet can deliver a queued event from a row removed by Delete/undo.
            return
        ids = set(self.session.selected_ids)
        group = element.group_id
        targets = {
            e.id for e in self.session.document.elements if group and e.group_id == group
        } or {eid}
        ids = ids | targets if checked else ids - targets
        self.session.select_many(sorted(ids))
        self._refresh()

    def _add_canvas_guides(self, controls):
        guides = []
        w, h = self.canvas.width, self.canvas.height
        if self.show_grid and not self.preview_mode:
            for x in range(1, int(self.session.document.dimensions.width_mm)):
                guides.append(
                    ft.Container(left=x * self.scale, top=0, width=0.5, height=h, bgcolor="#E2E8F0")
                )
            for y in range(1, int(self.session.document.dimensions.height_mm)):
                guides.append(
                    ft.Container(left=0, top=y * self.scale, width=w, height=0.5, bgcolor="#E2E8F0")
                )
        margin = self.session.document.safety_margin_mm
        if self.show_margins and not self.preview_mode and 2 * margin * self.scale < min(w, h):
            m = margin * self.scale
            guides.append(
                ft.Container(
                    left=m,
                    top=m,
                    width=w - 2 * m,
                    height=h - 2 * m,
                    border=ft.Border.all(0.7, "#94A3B8"),
                )
            )
        for axis, position in self.session.guides:
            guides.append(
                ft.Container(
                    left=position * self.scale if axis == "x" else 0,
                    top=position * self.scale if axis == "y" else 0,
                    width=1 if axis == "x" else w,
                    height=h if axis == "x" else 1,
                    bgcolor=FOREST,
                )
            )
        overlay = ft.TransparentPointer(
            content=ft.Stack(controls=guides, width=w, height=h), left=0, top=0
        )
        controls.append(overlay)
        self.guide_overlay = overlay

    def _toggle_grid(self, e):
        self.show_grid = bool(e.control.value)
        self._refresh_canvas()

    def _toggle_margins(self, e):
        self.show_margins = bool(e.control.value)
        self._refresh_canvas()

    def _fit_zoom(self):
        self.fit_active = True
        self.pan_x = self.pan_y = 0
        self.scale = max(
            0.5,
            min(
                24,
                (self.viewport_width - 100) / self.session.document.dimensions.width_mm,
                (self.viewport_height - 100) / self.session.document.dimensions.height_mm,
            ),
        )
        self._refresh()

    def _zoom_by(self, factor):
        self.fit_active = False
        self.scale = max(0.5, min(30, self.scale * factor))
        self.pan_x = self.pan_y = 0
        self._refresh()

    def _reset_zoom(self):
        self.fit_active = False
        self.scale = BASE_PX_MM
        self.pan_x = self.pan_y = 0
        self.zoom.value = "7.5"
        self._update(self.zoom)
        self._refresh()

    def _job_item_changed(self, e):
        self._flush_text_drafts()
        index = int(e.control.value)
        if self.editable_job:
            from ..integration.editable_layout import layout_document

            self._working_sessions[self.job_item_index] = self.session
            self._working_snapshots[self.job_item_index] = self.saved_snapshot
            if index not in self._working_sessions:
                self._working_sessions[index] = EditorSession(
                    layout_document(self.job.items[index])
                )
                self._working_snapshots[index] = self._working_sessions[index].document.to_json()
            profile = self.session.document.print_profile.model_copy(deep=True)
            self.session = self._working_sessions[index]
            self.session.document.print_profile = profile
            self.saved_snapshot = self._working_snapshots[index]
            self.active_template_path = None
            self._sync_document_fields()
        self.job_item_index = index
        self.job_page_index = 0
        self._refresh()

    def _job_turn(self, step):
        if self.editable_job:
            return
        self.job_page_index = max(0, self.job_page_index + step)
        self._refresh()

    def _current_values(self):
        if self.editable_job:
            from ..printing.job_service import CAPTIONS, values_for_item

            item = self.job.items[self.job_item_index]
            values = values_for_item(item)
            values.update(
                job_intestazione=f"{item.values['farmacia_nome']}\nN. {item.values['numero_lotto']}",
                job_contenuto="\n".join(
                    f"{caption}: {item.values[key]}"
                    for key, caption in CAPTIONS.items()
                    if item.values.get(key)
                ),
                job_parte="Parte 1/1",
            )
            return values
        if self.job:
            from ..printing.job_service import plan_job

            try:
                key = self.session.document.to_json()
                if key != self._job_plan_key:
                    self._job_plan_pages = plan_job(self.job, self.session.document)
                    self._job_plan_key = key
                pages = [p for p in self._job_plan_pages if p.item_index == self.job_item_index]
                self.job_page_index = min(self.job_page_index, len(pages) - 1)
                self._job_error = None
                return pages[self.job_page_index].values
            except ValueError as exc:
                self._job_error = str(exc)
                return with_aliases(self.job.items[self.job_item_index].values)
        if self.real_data:
            return self.preview_values
        values = {key: f"[{key}]" for key in FIELD_REGISTRY}
        values.update(nbp_demo_values())
        if self.session.document.template_id == "labgale-magistrale-capsule-57x31-v1":
            values.update(magistrale_demo_values())
        return with_aliases(values)

    def _change_mode(self, e):
        self._set_preview_mode(bool(e.control.value))

    def _set_preview_mode(self, enabled: bool) -> None:
        self.preview_mode = enabled
        self.mode_switch.value = enabled
        self._update(self.mode_switch)
        self.session.select(None)
        self._refresh()

    def _use_demo(self, e):
        self.real_data = False
        self.preview_values = {}
        self._refresh()

    async def _choose_work_order(self, e):
        import asyncio

        if self.adapter is None:
            return
        try:
            records = await asyncio.to_thread(self.adapter.list_work_orders)
            choices = []

            async def choose(event):
                number = event.control.data
                try:
                    data = await asyncio.to_thread(self.adapter.get_label_data, number)
                    if data is None:
                        raise ValueError("Lavorazione non più disponibile")
                    self.preview_values = data.values
                    self.real_data = True
                    self.page.pop_dialog()
                    self._set_preview_mode(True)
                except (ValueError, OSError, PyMongoError) as exc:
                    self._message(f"Lettura lavorazione non riuscita: {exc}", error=True)

            for record in records:
                number = str(record.get("numeroProgressivo") or "")
                if number:
                    choices.append(ft.TextButton(number, data=number, on_click=choose))
            self.page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Seleziona lavorazione · sola lettura"),
                    content=ft.Column(
                        choices or [ft.Text("Nessuna lavorazione disponibile")],
                        width=360,
                        height=400,
                        scroll=ft.ScrollMode.AUTO,
                    ),
                    actions=[ft.TextButton("Chiudi", on_click=lambda e: self.page.pop_dialog())],
                )
            )
        except (ValueError, OSError, PyMongoError) as exc:
            self._message(f"Lettura lavorazioni non riuscita: {exc}", error=True)

    def _set_metadata(self, e):
        try:
            margin = float(self.safety_field.value.replace(",", "."))
            if margin < 0 or 2 * margin >= min(
                self.session.document.dimensions.width_mm,
                self.session.document.dimensions.height_mm,
            ):
                raise ValueError("Margine di sicurezza non valido")

            def change():
                self.session.document.description = self.description_field.value or ""
                self.session.document.category = self.category_field.value
                self.session.document.safety_margin_mm = margin

            self._try_edit(lambda: self.session._edit(change))
        except ValueError as exc:
            self._message(str(exc), error=True)

    def _build_print_profile(self):
        return PrintProfile(
            media=self.media.value,
            copies=int(self.copies.value),
            margin_mm=float(self.print_margin.value.replace(",", ".")),
            gap_x_mm=float(self.gap_x.value.replace(",", ".")),
            gap_y_mm=float(self.gap_y.value.replace(",", ".")),
            offset_x_mm=float(self.offset_x.value.replace(",", ".")),
            offset_y_mm=float(self.offset_y.value.replace(",", ".")),
        )

    def _set_print_profile(self, e):
        try:
            profile = self._build_print_profile()
            self._try_edit(
                lambda: self.session._edit(
                    lambda: setattr(self.session.document, "print_profile", profile)
                )
            )
        except ValueError as exc:
            self._message(f"Impostazioni stampa non valide: {exc}", error=True)

    def _change_zoom(self, e):
        self.fit_active = False
        self.scale = float(e.control.value)
        self.pan_x = self.pan_y = 0
        self._refresh()

    def _change_snap(self, e):
        self.session.snap_to_grid = bool(e.control.value)
        self._message("Aggancio alla griglia " + ("attivo" if e.control.value else "disattivato"))

    def _set_name(self, e):
        value = (e.control.value or "").strip()
        if value and value != self.session.document.name:
            self.session._edit(lambda: setattr(self.session.document, "name", value))
            self._refresh()

    def _change_page_dimensions(self, e):
        try:
            width = float(self.width_field.value.replace(",", "."))
            height = float(self.height_field.value.replace(",", "."))
            self.session.resize_document(width, height)
            self._refresh()
        except (ValueError, RuntimeError) as exc:
            self._message(str(exc), error=True)

    def _sync_document_fields(self):
        self.interaction.reset()
        document = self.session.document
        self.description_field.value = document.description
        self.category_field.value = document.category
        self.safety_field.value = f"{document.safety_margin_mm:g}"
        self._update(self.description_field)
        self._update(self.category_field)
        self._update(self.safety_field)
        self.media.value = document.print_profile.media
        for field, key in (
            (self.copies, "copies"),
            (self.offset_x, "offset_x_mm"),
            (self.offset_y, "offset_y_mm"),
            (self.print_margin, "margin_mm"),
            (self.gap_x, "gap_x_mm"),
            (self.gap_y, "gap_y_mm"),
        ):
            field.value = str(getattr(document.print_profile, key))
            self._update(field)
        self._update(self.media)
        self.name_field.value = document.name
        self.width_field.value = f"{document.dimensions.width_mm:g}"
        self.height_field.value = f"{document.dimensions.height_mm:g}"
        self._update(self.name_field)
        self._update(self.width_field)
        self._update(self.height_field)

    async def _open_json(self, e):
        self._flush_text_drafts()
        if self.session.document.to_json() != self.saved_snapshot:

            async def confirm(_):
                self.page.pop_dialog()
                await self._choose_json()

            self.page.show_dialog(
                ft.AlertDialog(
                    modal=True,
                    title=ft.Text("Aprire un altro modello?"),
                    content=ft.Text(
                        "Le modifiche non salvate al documento corrente andranno perse."
                    ),
                    actions=[
                        ft.TextButton("Annulla", on_click=lambda e: self.page.pop_dialog()),
                        ft.TextButton("Apri", on_click=confirm),
                    ],
                )
            )
            return
        await self._choose_json()

    async def _choose_json(self):
        try:
            files = await ft.FilePicker().pick_files(
                allow_multiple=False,
                with_data=True,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
            )
            if not files:
                return
            if files[0].bytes is None:
                raise ValueError("Impossibile leggere il contenuto del file selezionato")
            if len(files[0].bytes) > 2_000_000:
                raise ValueError("File JSON troppo grande (massimo 2 MB)")
            document = LabelDocument.from_json(files[0].bytes.decode("utf-8"))
            if self.editable_job:
                from ..integration.editable_layout import materialize_document

                document = materialize_document(document, self._current_values())
            if len(document.elements) > 500:
                raise ValueError("Numero massimo di elementi: 500")
            self.active_template_path = None
            self.session.replace_document(document)
            self.saved_snapshot = self.session.document.to_json()
            self._sync_document_fields()
            self._refresh()
            self._message(f"Modello importato: {document.name}")
        except (ValueError, UnicodeDecodeError, OSError) as exc:
            self._message(f"Errore apertura JSON: {exc}", error=True)

    def _reusable_document(self):
        if self.editable_job:
            from ..integration.editable_layout import anonymous_template

            return anonymous_template(self.session.document)
        return self.session.document

    async def _save_json(self, e):
        self._flush_text_drafts()
        try:
            document = self._reusable_document()
            result = await ft.FilePicker().save_file(
                file_name="labgale-label-template.json",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
                src_bytes=document.to_json().encode("utf-8"),
            )
            if result or self.page.web:
                self.saved_snapshot = self.session.document.to_json()
                self._message(
                    "Template JSON esportato senza i testi della lavorazione"
                    if self.editable_job
                    else "Template JSON esportato correttamente"
                )
        except (ValueError, OSError) as exc:
            self._message(f"Errore esportazione JSON: {exc}", error=True)

    async def _export_pdf(self, e):
        self._flush_text_drafts()
        document = self.session.document.model_copy(deep=True)
        demo_data = self._current_values()
        try:
            with TemporaryDirectory(prefix="labgale-labels-") as tempdir:
                path = Path(tempdir) / "anteprima-etichetta.pdf"
                profile = self._build_print_profile()
                if self.job:
                    import asyncio

                    from ..printing.job_service import generate_job

                    documents = None
                    if self.editable_job:
                        from ..integration.editable_layout import layout_document

                        self._working_sessions[self.job_item_index] = self.session
                        documents = [
                            self._working_sessions[i].document.model_copy(deep=True)
                            if i in self._working_sessions
                            else layout_document(item)
                            for i, item in enumerate(self.job.items)
                        ]
                    await asyncio.to_thread(
                        generate_job,
                        self.job,
                        document,
                        str(path),
                        profile=profile,
                        documents=documents,
                    )
                else:
                    PdfService().generate(
                        document, demo_data, str(path), profile=profile, operational=self.real_data
                    )
                pdf_bytes = path.read_bytes()
            result = await ft.FilePicker().save_file(
                file_name="labgale-anteprima-etichetta.pdf",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["pdf"],
                src_bytes=pdf_bytes,
            )
            if result or self.page.web:
                self._message(
                    "PDF esportato con dati "
                    + ("della lavorazione selezionata" if self.real_data else "dimostrativi")
                    + ". Stampa al 100%."
                )
        except (ValueError, OSError) as exc:
            self._message(f"Impossibile esportare il PDF: {exc}", error=True)


def main(page: ft.Page, *, adapter=None, job=None):
    LabelsEditor(page, adapter=adapter, job=job)


def run(*, adapter=None, job=None):
    acknowledged = False

    def attach(page):
        nonlocal acknowledged
        main(page, adapter=adapter, job=job)
        if job and not acknowledged:
            from ..integration.transport import acknowledge_job

            acknowledge_job(job)
            acknowledged = True

    ft.run(attach)
