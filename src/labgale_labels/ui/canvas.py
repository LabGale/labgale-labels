"""One stable input surface; painted nodes, guides and grips never handle gestures."""

from math import isfinite
from time import monotonic

import flet as ft

from ..core.elements import TextElement
from ..core.gestures import PointerOrigin
from ..core.interaction import CanvasInteraction, InteractionState, handle_hit, hit_test

FOREST = "#0E7052"


class CanvasController:
    HANDLE_PX = 22

    def _init_canvas_input(self):
        self.interaction = CanvasInteraction()
        self.tool = "select"
        self.pan_x = self.pan_y = 0.0
        self.viewport_width, self.viewport_height = 900, 600
        self.canvas_input = ft.GestureDetector(
            content=ft.Container(content=self.canvas, bgcolor="#FFFFFF"),
            # A physical trackpad click is reported as MOUSE. TRACKPAD represents
            # multi-finger pan/zoom and must never drag a label element.
            allowed_devices=[
                ft.PointerDeviceType.MOUSE,
                ft.PointerDeviceType.TOUCH,
                ft.PointerDeviceType.STYLUS,
                ft.PointerDeviceType.INVERTED_STYLUS,
            ],
            on_tap_down=self._canvas_down,
            on_tap=self._canvas_tap,
            on_pan_start=self._canvas_pan_start,
            on_pan_update=self._canvas_pan_update,
            on_pan_end=self._canvas_pan_end,
            on_pan_cancel=self._canvas_pan_cancel,
            drag_interval=16,
            on_hover=self._canvas_hover,
            hover_interval=40,
        )
        self.canvas_wrapper.content = self.canvas_input
        self.stage = ft.Stack(expand=True, clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self.sheet = ft.Container(
            content=self.drop_area,
            shadow=ft.BoxShadow(blur_radius=12, color="#200F172A", offset=ft.Offset(0, 3)),
        )
        self.stage.controls = [self.sheet]
        self.viewport_input = ft.GestureDetector(
            content=ft.Container(content=self.stage, bgcolor="#F1F5F9", expand=True),
            on_tap_down=self._viewport_down,
            on_tap=self._viewport_tap,
            on_pan_start=self._viewport_pan_start,
            on_pan_update=self._viewport_pan_update,
            on_pan_end=self._viewport_pan_end,
            on_pan_cancel=self._viewport_pan_cancel,
            on_scroll=self._viewport_scroll,
            drag_interval=16,
            expand=True,
        )
        self.viewport = ft.Container(
            content=self.viewport_input, expand=True, on_size_change=self._viewport_size
        )

    def _viewport_size(self, e):
        if abs(self.viewport_width - e.width) < 0.5 and abs(self.viewport_height - e.height) < 0.5:
            return
        self.viewport_width, self.viewport_height = e.width, e.height
        if getattr(self, "fit_active", False):
            self._fit_zoom()
        else:
            self._position_sheet()

    def _position_sheet(self):
        self.sheet.left = (self.viewport_width - self.canvas.width - 22) / 2 + self.pan_x
        self.sheet.top = (self.viewport_height - self.canvas.height - 18) / 2 + self.pan_y
        self.sheet.update()

    def _grip_positions(self):
        selected = self.session.selected
        if selected is None or not selected.visible or selected.locked or self.preview_mode:
            return {}
        return {axis: self._handle_position(selected, axis) for axis in ("x", "y", "both")}

    @staticmethod
    def _is_trackpad(e):
        return getattr(e, "kind", None) in (ft.PointerDeviceType.TRACKPAD, "trackpad")

    def _canvas_down(self, e):
        if (
            self._is_trackpad(e)
            or self.preview_mode
            or self.tool == "pan"
            or self.interaction.state not in (InteractionState.IDLE, InteractionState.SELECTING)
        ):
            return
        self._flush_text_drafts()
        point = e.local_position
        axis = handle_hit(self._grip_positions(), point.x, point.y, self.HANDLE_PX)
        eid = (
            self.session.selected_id
            if axis
            else hit_test(self.session.document, point.x, point.y, self.scale)
        )
        if eid not in self.session.selected_ids:
            self.session.select(eid)
        self.interaction = CanvasInteraction(
            state=InteractionState.SELECTING,
            element_id=eid,
            axis=axis,
            pointer_origin=PointerOrigin.from_event(e),
        )
        # Only repaint children; the input detector and its pointer stream stay alive.
        self._paint_selection()
        self._refresh_properties()
        self._refresh_layers()
        self._refresh_context()
        self._focus_canvas = True

    def _canvas_tap(self, e):
        if self._is_trackpad(e):
            return
        if self.preview_mode or self.tool == "pan":
            return
        if self.interaction.state == InteractionState.IDLE:
            self._canvas_down(e)
        if self.interaction.state == InteractionState.SELECTING:
            eid = self.interaction.element_id
            now = monotonic()
            last_time, last_id = getattr(self, "_last_tap", (0, None))
            self._last_tap = (now, eid)
            self.interaction.reset()
            self._refresh()
            if eid and eid == last_id and now - last_time < 0.35:
                self._last_tap = (0, None)
                self._edit_selected_text(e)

    def _canvas_pan_cancel(self, e):
        # A successful tap also cancels the pan recognizer. It is not a cancelled
        # editor gesture and must never erase a selection waiting for on_tap.
        if self.interaction.state in (InteractionState.DRAGGING, InteractionState.RESIZING):
            self._cancel_drag()

    def _canvas_pan_start(self, e):
        if self._is_trackpad(e):
            return
        if self.preview_mode or self.tool == "pan":
            return
        if self.interaction.state == InteractionState.IDLE:
            self._canvas_down(e)
        state = self.interaction
        if state.state != InteractionState.SELECTING or state.element_id is None:
            return
        element = self.session.find(state.element_id)
        if element.locked:
            state.reset()
            return
        self.session.begin_gesture(element.id)
        state.state = InteractionState.RESIZING if state.axis else InteractionState.DRAGGING
        state.x, state.y = element.position.x_mm, element.position.y_mm
        state.width, state.height = element.size.width_mm, element.size.height_mm
        if state.pointer_origin is None:
            state.pointer_origin = PointerOrigin.from_event(e)

    def _canvas_pan_update(self, e):
        state = self.interaction
        if state.state not in (InteractionState.DRAGGING, InteractionState.RESIZING):
            return
        dx, dy = state.pointer_origin.millimetres(e, self.scale)
        if state.state == InteractionState.DRAGGING:
            self.session.move_to(state.element_id, state.x + dx, state.y + dy)
        else:
            width = state.width + (dx if state.axis != "y" else 0)
            height = state.height + (dy if state.axis != "x" else 0)
            element = self.session.find(state.element_id)
            if element.type == "image" and getattr(self, "keep_image_ratio", True):
                factor = width / state.width if state.axis != "y" else height / state.height
                min_w, min_h = self.session.minimum_size(element)
                factor = max(factor, min_w / state.width, min_h / state.height)
                factor = min(
                    factor,
                    (self.session.document.dimensions.width_mm - state.x) / state.width,
                    (self.session.document.dimensions.height_mm - state.y) / state.height,
                )
                width, height = state.width * factor, state.height * factor
                # Proportional resize must not independently snap the two axes.
                snap = self.session.snap_to_grid
                self.session.snap_to_grid = False
                try:
                    self.session.resize_to(state.element_id, width, height)
                finally:
                    self.session.snap_to_grid = snap
            else:
                self.session.resize_to(state.element_id, width, height)
        self._update_geometry_view()

    def _canvas_pan_end(self, e):
        if self.interaction.state in (InteractionState.DRAGGING, InteractionState.RESIZING):
            self.session.end_gesture()
        self.interaction.reset()
        self._refresh()

    def _cancel_drag(self):
        if self.interaction.state == InteractionState.PANNING:
            self.pan_x, self.pan_y = self.interaction.x, self.interaction.y
        self.session.cancel_gesture()
        self.interaction.reset()
        self._refresh()

    def _element_node(self, element):
        width, height = element.size.width_mm * self.scale, element.size.height_mm * self.scale
        return ft.Container(
            left=element.position.x_mm * self.scale,
            top=element.position.y_mm * self.scale,
            width=width,
            height=height,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            ignore_interactions=True,
            content=self._appearance(element, width, height),
        )

    def _handle_position(self, element, axis="both"):
        x = (element.position.x_mm + element.size.width_mm) * self.scale - self.HANDLE_PX / 2
        y = (element.position.y_mm + element.size.height_mm) * self.scale - self.HANDLE_PX / 2
        if axis == "x":
            y = (
                element.position.y_mm + element.size.height_mm / 2
            ) * self.scale - self.HANDLE_PX / 2
        if axis == "y":
            x = (
                element.position.x_mm + element.size.width_mm / 2
            ) * self.scale - self.HANDLE_PX / 2
        return max(0, min(x, self.canvas.width - self.HANDLE_PX)), max(
            0, min(y, self.canvas.height - self.HANDLE_PX)
        )

    def _selection_controls(self):
        controls = []
        if self.preview_mode:
            return controls
        for eid in self.session.selected_ids:
            element = self.session.find(eid)
            if not element.visible:
                continue
            controls.append(
                ft.Container(
                    left=element.position.x_mm * self.scale,
                    top=element.position.y_mm * self.scale,
                    width=element.size.width_mm * self.scale,
                    height=element.size.height_mm * self.scale,
                    border=ft.Border.all(2, FOREST),
                    ignore_interactions=True,
                )
            )
        self.handles.clear()
        for axis, (left, top) in self._grip_positions().items():
            handle = ft.Container(
                left=left,
                top=top,
                width=self.HANDLE_PX,
                height=self.HANDLE_PX,
                border=ft.Border.all(1.5, FOREST),
                bgcolor="#FFFFFF",
                border_radius=4,
                ignore_interactions=True,
                alignment=ft.Alignment.CENTER,
                content=ft.Icon(
                    {
                        "x": ft.Icons.SWAP_HORIZ,
                        "y": ft.Icons.SWAP_VERT,
                        "both": ft.Icons.OPEN_IN_FULL,
                    }[axis],
                    size=13,
                    color=FOREST,
                ),
            )
            self.handles[axis] = handle
            controls.append(handle)
        return controls

    def _paint_selection(self):
        self.selection_overlay.controls = self._selection_controls()
        self.selection_overlay.update()

    def _update_geometry_view(self):
        for eid in self.session._gesture_origins:
            element = self.session.find(eid)
            node = self.node_controls.get(eid)
            if node is None:
                continue
            node.left, node.top = (
                element.position.x_mm * self.scale,
                element.position.y_mm * self.scale,
            )
            if self.interaction.state == InteractionState.RESIZING:
                node.width, node.height = (
                    element.size.width_mm * self.scale,
                    element.size.height_mm * self.scale,
                )
                node.content = self._appearance(element, node.width, node.height)
            node.update()
        self._paint_selection()
        old = self.guide_overlay
        temporary = []
        self._add_canvas_guides(temporary)
        old.content = temporary[0].content
        self.guide_overlay = old
        old.update()

    def _canvas_hover(self, e):
        if self.tool == "pan":
            cursor = ft.MouseCursor.GRAB
        else:
            point = e.local_position
            axis = handle_hit(self._grip_positions(), point.x, point.y, self.HANDLE_PX)
            eid = hit_test(self.session.document, point.x, point.y, self.scale)
            cursor = {
                "x": ft.MouseCursor.RESIZE_LEFT_RIGHT,
                "y": ft.MouseCursor.RESIZE_UP_DOWN,
                "both": ft.MouseCursor.RESIZE_DOWN_RIGHT,
            }.get(
                axis,
                ft.MouseCursor.MOVE
                if eid and not self.session.find(eid).locked
                else ft.MouseCursor.BASIC,
            )
        if self.canvas_input.mouse_cursor != cursor:
            self.canvas_input.mouse_cursor = cursor
            self.canvas_input.update()

    def _viewport_down(self, e):
        if not self._is_trackpad(e):
            self._focus_canvas = True
        if self.interaction.state in (
            InteractionState.DRAGGING,
            InteractionState.RESIZING,
            InteractionState.EDITING_TEXT,
        ):
            return
        if self.tool == "pan" or self._is_trackpad(e):
            self.interaction = CanvasInteraction(
                state=InteractionState.PANNING,
                pointer_origin=PointerOrigin.from_event(e),
                x=self.pan_x,
                y=self.pan_y,
            )

    def _viewport_tap(self, e):
        if self.tool == "pan" or self._is_trackpad(e):
            if self.interaction.state == InteractionState.PANNING:
                self.interaction.reset()
            return
        if self.interaction.state == InteractionState.IDLE:
            self._deselect()

    def _viewport_pan_start(self, e):
        if self.interaction.state in (
            InteractionState.DRAGGING,
            InteractionState.RESIZING,
            InteractionState.EDITING_TEXT,
        ):
            return
        if self.tool == "pan" or self._is_trackpad(e):
            self.fit_active = False
            if self.interaction.state != InteractionState.PANNING:
                self._viewport_down(e)

    def _viewport_scroll(self, e):
        if self.interaction.state != InteractionState.IDLE:
            return
        dx, dy = float(e.scroll_delta.x), float(e.scroll_delta.y)
        if not (isfinite(dx) and isfinite(dy)):
            return
        # Wheel/trackpad scroll changes the view only, retaining selection, text
        # input focus and document history. Native pan/zoom uses the path above.
        self.fit_active = False
        self.pan_x -= dx
        self.pan_y -= dy
        self._position_sheet()

    def _viewport_pan_update(self, e):
        state = self.interaction
        if state.state != InteractionState.PANNING:
            return
        dx, dy = state.pointer_origin.millimetres(e, 1)
        self.pan_x, self.pan_y = state.x + dx, state.y + dy
        self._position_sheet()

    def _viewport_pan_end(self, e):
        if self.interaction.state == InteractionState.PANNING:
            self.interaction.reset()

    def _viewport_pan_cancel(self, e):
        if self.interaction.state == InteractionState.PANNING:
            self.pan_x, self.pan_y = self.interaction.x, self.interaction.y
            self.interaction.reset()
            self._position_sheet()

    def _edit_selected_text(self, e):
        element = self.session.selected
        if self.preview_mode or not isinstance(element, TextElement) or element.locked:
            return
        if element.field:
            self._show_right_tab("properties")
            return
        self.interaction.state = InteractionState.EDITING_TEXT
        field = ft.TextField(
            label="Testo",
            value=element.text or "",
            multiline=True,
            min_lines=3,
            max_lines=8,
            autofocus=True,
        )

        def close(e):
            self.page.pop_dialog()
            self.interaction.reset()

        def save(e):
            value = field.value
            close(e)
            self._try_edit(lambda: self.session.set_text(element.id, text=value, field=None))

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Modifica testo"),
                content=ft.Container(content=field, width=420),
                modal=True,
                actions=[
                    ft.TextButton("Annulla", on_click=close),
                    ft.TextButton("Applica", on_click=save),
                ],
            )
        )
