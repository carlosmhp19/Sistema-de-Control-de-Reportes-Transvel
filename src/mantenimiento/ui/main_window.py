"""Paneles de trabajo separados por rol para TransVel."""

import csv
import logging
import os
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, simpledialog, ttk
from pathlib import Path
from typing import Callable

import psycopg

from mantenimiento.db.connection import Database
from mantenimiento.domain.auth import (
    ADMIN_ROLE,
    NORMAL_ROLE,
    AuthenticatedUser,
)
from mantenimiento.domain.ticket import (
    PRIORITY_LABELS,
    STATUS_LABELS,
)
from mantenimiento.repositories.auth_repository import AuthRepository
from mantenimiento.repositories.system_repository import SystemRepository, SystemRow
from mantenimiento.repositories.operations_repository import OperationsRepository
from mantenimiento.services.operations_service import OperationsService
from mantenimiento.services.report_export import ReportExporter
from mantenimiento.services.auth_service import AuthService
from mantenimiento.services.attachment_storage import AttachmentStorage
from mantenimiento.services.system_service import SystemService
from mantenimiento.ui.login_window import (
    BACKGROUND,
    GREEN,
    GREEN_DARK,
    MUTED,
    NAVY,
    NAVY_LIGHT,
    WHITE,
)

logger = logging.getLogger(__name__)
_STATUS_BY_LABEL = {label: code for code, label in STATUS_LABELS.items()}
_PRIORITY_BY_LABEL = {label: code for code, label in PRIORITY_LABELS.items()}


class MainWindow:
    """Interfaz principal; los permisos se verifican también en los servicios."""

    def __init__(
        self,
        root: tk.Tk,
        *,
        database: Database,
        user: AuthenticatedUser,
        on_logout: Callable[[], None],
    ) -> None:
        self.root = root
        self.database = database
        self.user = user
        self.on_logout = on_logout
        self.system = SystemService(SystemRepository(database))
        self.operations = OperationsService(OperationsRepository(database))
        self.auth = AuthService(AuthRepository(database))
        self.attachment_storage = AttachmentStorage()
        self.report_exporter = ReportExporter(
            OperationsRepository(database), self.attachment_storage
        )
        self.tickets: dict[int, SystemRow] = {}
        self.assets: dict[int, SystemRow] = {}
        self.users: dict[int, SystemRow] = {}
        self.root.title("TransVel | Departamento de Sistemas")
        self.root.geometry("1220x780")
        self.root.minsize(1000, 650)
        self.root.configure(bg=BACKGROUND)
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)
        self._configure_style()
        self._build_header()
        self.body = ttk.Frame(self.root, padding=(22, 18))
        self.body.pack(fill="both", expand=True)
        self._build_tabs()

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10))
        style.configure("TFrame", background=BACKGROUND)
        style.configure("TLabel", background=BACKGROUND, foreground=NAVY)
        style.configure("TNotebook", background=BACKGROUND, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            padding=(18, 11),
            background="#E7EDF2",
            foreground=NAVY_LIGHT,
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", WHITE)],
            foreground=[("selected", GREEN_DARK)],
        )
        style.configure(
            "Treeview",
            background=WHITE,
            fieldbackground=WHITE,
            foreground="#23394B",
            rowheight=32,
            borderwidth=0,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background="#EAF0F4",
            foreground=NAVY,
            font=("Segoe UI", 9, "bold"),
            padding=(8, 8),
        )
        style.map("Treeview", background=[("selected", "#DDEFE4")])
        style.configure(
            "Primary.TButton",
            background=GREEN,
            foreground=WHITE,
            padding=(12, 9),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Primary.TButton",
            background=[("active", GREEN_DARK), ("disabled", "#A9C9B6")],
        )
        style.configure("Secondary.TButton", padding=(10, 8))
        style.configure("Danger.TButton", foreground="#A94442", padding=(10, 8))
        style.configure("TEntry", padding=(8, 7))
        style.configure("TCombobox", padding=(7, 6))

    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg=NAVY, height=82)
        header.pack(fill="x")
        header.pack_propagate(False)
        accent = tk.Frame(header, bg=GREEN, width=7)
        accent.pack(side="left", fill="y")
        title_block = tk.Frame(header, bg=NAVY, padx=21, pady=13)
        title_block.pack(side="left", fill="y")
        tk.Label(
            title_block,
            text="SISTEMA DE CONTROL DE REPORTES",
            bg=NAVY,
            fg=WHITE,
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_block,
            text="Departamento de Sistemas · TransVel C.A. · La Caramuca",
            bg=NAVY,
            fg="#B8C9D6",
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(3, 0))

        identity = tk.Frame(header, bg=NAVY)
        identity.pack(side="right", padx=20)
        name = f"{self.user.first_name} {self.user.last_name}".strip()
        role_name = "Administrador" if self.user.role == ADMIN_ROLE else "Usuario normal"
        tk.Label(
            identity,
            text=f"{name}  ·  {role_name}",
            bg=NAVY,
            fg=WHITE,
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(0, 14))
        ttk.Button(
            identity,
            text="Cerrar sesión",
            style="Secondary.TButton",
            command=self.on_logout,
        ).pack(side="left")

    def _build_tabs(self) -> None:
        self.notebook = ttk.Notebook(self.body)
        self.notebook.pack(fill="both", expand=True)
        if self.user.role == ADMIN_ROLE:
            self.dashboard_tab = ttk.Frame(self.notebook, padding=18)
            self.ticket_tab = ttk.Frame(self.notebook, padding=18)
            self.asset_tab = ttk.Frame(self.notebook, padding=18)
            self.user_tab = ttk.Frame(self.notebook, padding=18)
            self.correction_tab = ttk.Frame(self.notebook, padding=18)
            self.preventive_tab = ttk.Frame(self.notebook, padding=18)
            self.notes_tab = ttk.Frame(self.notebook, padding=18)
            self.reports_tab = ttk.Frame(self.notebook, padding=18)
            self.notebook.add(self.dashboard_tab, text="Resumen")
            self.notebook.add(self.ticket_tab, text="Solicitudes")
            self.notebook.add(self.asset_tab, text="Inventario")
            self.notebook.add(self.user_tab, text="Usuarios")
            self.notebook.add(self.correction_tab, text="Correcciones")
            self.notebook.add(self.preventive_tab, text="Preventivo")
            self.notebook.add(self.notes_tab, text="Notas / Conocimiento")
            self.notebook.add(self.reports_tab, text="Reportes")
            self._build_dashboard()
            self._build_ticket_list(self.ticket_tab, admin=True)
            self._build_asset_list()
            self._build_user_list()
            self._build_corrections()
            self._build_preventive()
            self._build_notes_and_knowledge(admin=True)
            self._build_reports()
            self.refresh_dashboard()
        else:
            self.new_ticket_tab = ttk.Frame(self.notebook, padding=22)
            self.my_tickets_tab = ttk.Frame(self.notebook, padding=18)
            self.knowledge_tab = ttk.Frame(self.notebook, padding=18)
            self.notebook.add(self.new_ticket_tab, text="Crear solicitud")
            self.notebook.add(self.my_tickets_tab, text="Mis solicitudes")
            self.notebook.add(self.knowledge_tab, text="Base de conocimiento")
            self._build_new_ticket_form()
            self._build_ticket_list(self.my_tickets_tab, admin=False)
            self._build_notes_and_knowledge(admin=False)

    def _build_dashboard(self) -> None:
        ttk.Label(
            self.dashboard_tab,
            text="Panel de control",
            font=("Segoe UI", 19, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            self.dashboard_tab,
            text="Estado general de las solicitudes e inventario registrado.",
            foreground=MUTED,
        ).pack(anchor="w", pady=(4, 17))
        self.metric_values: dict[str, tk.StringVar] = {}
        cards = ttk.Frame(self.dashboard_tab)
        cards.pack(fill="x")
        labels = (
            ("abiertos", "Abiertos"),
            ("asignados", "Asignados"),
            ("en_proceso", "En proceso"),
            ("en_espera", "En espera"),
            ("resueltos", "Resueltos"),
            ("activos", "Activos"),
        )
        for index, (key, label) in enumerate(labels):
            card = tk.Frame(
                cards,
                bg=WHITE,
                highlightbackground="#DCE4EB",
                highlightthickness=1,
                padx=17,
                pady=15,
            )
            card.grid(row=0, column=index, sticky="nsew", padx=(0, 9))
            cards.columnconfigure(index, weight=1)
            tk.Label(
                card, text=label.upper(), bg=WHITE, fg=MUTED,
                font=("Segoe UI", 8, "bold"),
            ).pack(anchor="w")
            value = tk.StringVar(value="—")
            self.metric_values[key] = value
            tk.Label(
                card, textvariable=value, bg=WHITE, fg=NAVY,
                font=("Segoe UI", 23, "bold"),
            ).pack(anchor="w", pady=(4, 0))
        ttk.Button(
            self.dashboard_tab,
            text="Actualizar resumen",
            style="Secondary.TButton",
            command=self.refresh_dashboard,
        ).pack(anchor="e", pady=(15, 0))
        ttk.Label(
            self.dashboard_tab,
            text="La actividad queda vinculada al usuario que la registra y su fecha/hora.",
            foreground=MUTED,
        ).pack(anchor="w", side="bottom", pady=(20, 0))

    def refresh_dashboard(self) -> None:
        try:
            metrics = self.system.dashboard_metrics(actor=self.user)
            counts = metrics["tickets"]
            for key in ("abiertos", "asignados", "en_proceso", "en_espera", "resueltos"):
                self.metric_values[key].set(str(counts.get(key, 0)))
            self.metric_values["activos"].set(str(metrics.get("activos", 0)))
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudo cargar el panel de control")
            self._show_error("No se pudo cargar el resumen.", error)

    def _build_ticket_list(self, parent: ttk.Frame, *, admin: bool) -> None:
        toolbar = ttk.Frame(parent)
        toolbar.pack(fill="x", pady=(0, 12))
        ttk.Label(
            toolbar,
            text="Solicitudes de soporte",
            font=("Segoe UI", 17, "bold"),
        ).pack(side="left")
        ttk.Label(toolbar, text="Estado:", foreground=MUTED).pack(
            side="left", padx=(25, 7)
        )
        self.status_filter = tk.StringVar(value="Todos")
        filter_options = ["Todos"] + list(STATUS_LABELS.values())
        filter_box = ttk.Combobox(
            toolbar,
            textvariable=self.status_filter,
            values=filter_options,
            state="readonly",
            width=24,
        )
        filter_box.pack(side="left")
        filter_box.bind("<<ComboboxSelected>>", lambda _event: self.refresh_tickets())
        self.include_deleted = tk.BooleanVar(value=False)
        if admin:
            ttk.Checkbutton(
                toolbar,
                text="Incluir eliminados (auditoría)",
                variable=self.include_deleted,
                command=self.refresh_tickets,
            ).pack(side="left", padx=(14, 0))
        ttk.Button(
            toolbar,
            text="Actualizar",
            style="Secondary.TButton",
            command=self.refresh_tickets,
        ).pack(side="right")

        columns = (
            ("number", "N.º", 115),
            ("title", "Solicitud", 245),
            ("status", "Estado", 135),
            ("priority", "Prioridad", 90),
            ("asset", "Activo / serial", 210),
            ("requester", "Solicitante", 165),
            ("assignee", "Responsable", 155),
            ("created", "Fecha", 130),
            ("rating", "Calificación", 100),
            ("deleted", "Registro", 90),
        )
        tree, container = self._tree(parent, columns)
        container.pack(fill="both", expand=True)
        if admin:
            actions = ttk.Frame(parent)
            actions.pack(fill="x", pady=(12, 0))
            ttk.Button(
                actions,
                text="Abrir / actualizar",
                style="Primary.TButton",
                command=self._manage_selected_ticket,
            ).pack(side="left")
            ttk.Button(
                actions,
                text="Ver historial",
                style="Secondary.TButton",
                command=self._show_ticket_history,
            ).pack(side="left", padx=8)
            ttk.Button(
                actions,
                text="Calificar solicitud",
                style="Secondary.TButton",
                command=self._rate_selected_ticket,
            ).pack(side="left")
            ttk.Button(
                actions,
                text="Ver adjuntos",
                style="Secondary.TButton",
                command=self._show_ticket_attachments,
            ).pack(side="left")
            ttk.Button(
                actions,
                text="Eliminar / restaurar",
                style="Danger.TButton",
                command=self._delete_selected_ticket,
            ).pack(side="left")
            ttk.Button(
                actions,
                text="Nueva solicitud",
                style="Secondary.TButton",
                command=self._admin_create_ticket,
            ).pack(side="right")
        else:
            actions = ttk.Frame(parent)
            actions.pack(fill="x", pady=(12, 0))
            ttk.Button(
                actions,
                text="Eliminar mi solicitud",
                style="Danger.TButton",
                command=self._delete_selected_ticket,
            ).pack(side="left")
            ttk.Button(
                actions,
                text="Ver mis adjuntos",
                style="Secondary.TButton",
                command=self._show_ticket_attachments,
            ).pack(side="left", padx=8)
            ttk.Label(
                actions,
                text="El departamento de Sistemas puede ver todas las solicitudes.",
                foreground=MUTED,
            ).pack(side="right")
        self.ticket_tree = tree
        self.refresh_tickets()

    def refresh_tickets(self) -> None:
        if not hasattr(self, "ticket_tree"):
            return
        status_label = self.status_filter.get()
        status = None if status_label == "Todos" else _STATUS_BY_LABEL[status_label]
        try:
            rows = self.system.list_tickets(
                actor=self.user,
                status=status,
                include_deleted=(
                    self.user.role == ADMIN_ROLE and self.include_deleted.get()
                ),
            )
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudo consultar la lista de solicitudes")
            self._show_error("No se pudieron cargar las solicitudes.", error)
            return
        self.tickets = {row["id"]: row for row in rows}
        self._replace_tree_rows(
            self.ticket_tree,
            [
                (
                    row["id"],
                    (
                        row["numero_ticket"],
                        row["titulo"],
                        STATUS_LABELS.get(row["estado_codigo"], row["estado_codigo"]),
                        PRIORITY_LABELS.get(
                            row["prioridad_codigo"], row["prioridad_codigo"]
                        ),
                        _asset_label(row),
                        (
                            f'{row["solicitante_nombres"]} '
                            f'{row["solicitante_apellidos"]}'
                        ).strip(),
                        row["administrador_asignado"] or "Sin asignar",
                        _format_date(row["creado_en"]),
                        str(row["calificacion_usuario"])
                        if row["calificacion_usuario"] is not None
                        else "—",
                        "Eliminado" if row["eliminado"] else "Activo",
                    ),
                    "deleted" if row["eliminado"] else "normal",
                )
                for row in rows
            ],
        )

    def _build_asset_list(self) -> None:
        toolbar = ttk.Frame(self.asset_tab)
        toolbar.pack(fill="x", pady=(0, 12))
        ttk.Label(toolbar, text="Inventario de activos", font=("Segoe UI", 17, "bold")).pack(
            side="left"
        )
        self.show_deleted_assets = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            toolbar,
            text="Incluir eliminados",
            variable=self.show_deleted_assets,
            command=self.refresh_assets,
        ).pack(side="left", padx=(20, 0))
        ttk.Button(
            toolbar,
            text="Actualizar",
            command=self.refresh_assets,
        ).pack(side="right")
        columns = (
            ("code", "Código", 125),
            ("name", "Activo", 180),
            ("category", "Categoría", 190),
            ("model", "Marca / modelo", 175),
            ("serial", "Serial", 150),
            ("department", "Departamento", 150),
            ("assigned", "Asignado a", 150),
            ("deleted", "Registro", 85),
        )
        self.asset_tree, container = self._tree(self.asset_tab, columns)
        container.pack(fill="both", expand=True)
        footer = ttk.Frame(self.asset_tab)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(
            footer,
            text="Registrar activo",
            style="Primary.TButton",
            command=self._create_asset,
        ).pack(side="left")
        ttk.Button(
            footer,
            text="Eliminar / restaurar seleccionado",
            style="Danger.TButton",
            command=self._delete_selected_asset,
        ).pack(side="left", padx=8)
        ttk.Button(
            footer,
            text="Historia clínica",
            style="Secondary.TButton",
            command=self._show_asset_history,
        ).pack(side="left")
        self.refresh_assets()

    def refresh_assets(self) -> None:
        try:
            rows = self.system.list_assets(
                actor=self.user,
                include_deleted=self.show_deleted_assets.get(),
            )
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudo consultar inventario")
            self._show_error("No se pudo cargar el inventario.", error)
            return
        self.assets = {row["id"]: row for row in rows}
        self._replace_tree_rows(
            self.asset_tree,
            [
                (
                    row["id"],
                    (
                        row["codigo_inventario"],
                        row["nombre"],
                        row["categoria"],
                        " ".join(
                            part for part in (row["fabricante"], row["modelo"]) if part
                        ),
                        row["numero_serie"] or "—",
                        row["departamento"] or "—",
                        row["usuario_asignado"] or "—",
                        "Eliminado" if row["eliminado"] else "Activo",
                    ),
                    "deleted" if row["eliminado"] else "normal",
                )
                for row in rows
            ],
        )

    def _build_user_list(self) -> None:
        toolbar = ttk.Frame(self.user_tab)
        toolbar.pack(fill="x", pady=(0, 12))
        ttk.Label(toolbar, text="Cuentas y roles", font=("Segoe UI", 17, "bold")).pack(
            side="left"
        )
        ttk.Button(
            toolbar, text="Actualizar", command=self.refresh_users
        ).pack(side="right")
        columns = (
            ("username", "Usuario", 130),
            ("name", "Nombre", 190),
            ("cedula", "Cédula", 100),
            ("department", "Departamento", 170),
            ("role", "Rol", 135),
            ("active", "Acceso", 90),
            ("deleted", "Registro", 90),
        )
        self.user_tree, container = self._tree(self.user_tab, columns)
        container.pack(fill="both", expand=True)
        footer = ttk.Frame(self.user_tab)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(
            footer,
            text="Crear cuenta",
            style="Primary.TButton",
            command=self._create_user,
        ).pack(side="left")
        ttk.Button(
            footer,
            text="Eliminar / restaurar seleccionado",
            style="Danger.TButton",
            command=self._delete_selected_user,
        ).pack(side="left", padx=8)
        self.refresh_users()

    def refresh_users(self) -> None:
        try:
            rows = self.system.list_users(actor=self.user)
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudo consultar usuarios")
            self._show_error("No se pudieron cargar las cuentas.", error)
            return
        self.users = {row["id"]: row for row in rows}
        self._replace_tree_rows(
            self.user_tree,
            [
                (
                    row["id"],
                    (
                        row["nombre_usuario"],
                        f'{row["nombres"]} {row["apellidos"]}',
                        row["cedula"],
                        row["departamento"] or "—",
                        row["rol_nombre"],
                        "Activa" if row["activo"] else "Desactivada",
                        "Eliminado" if row["eliminado"] else "Activo",
                    ),
                    "deleted" if row["eliminado"] else "normal",
                )
                for row in rows
            ],
        )

    def _build_new_ticket_form(self) -> None:
        ttk.Label(
            self.new_ticket_tab,
            text="Nueva solicitud de soporte",
            font=("Segoe UI", 19, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            self.new_ticket_tab,
            text="Describe qué problema tienes o qué tarea necesitas que realice Sistemas.",
            foreground=MUTED,
        ).pack(anchor="w", pady=(4, 18))
        form = ttk.Frame(self.new_ticket_tab)
        form.pack(fill="x", anchor="n")
        form.columnconfigure(1, weight=1)
        self.request_title = tk.StringVar()
        self.request_category = tk.StringVar()
        self.request_asset = tk.StringVar()
        self.request_assets_by_label: dict[str, int | None] = {}
        self._form_label(form, "Asunto", 0)
        ttk.Entry(form, textvariable=self.request_title).grid(
            row=0, column=1, sticky="ew", pady=6
        )
        self._form_label(form, "Tipo de problema / tarea", 1)
        ttk.Combobox(
            form,
            textvariable=self.request_category,
            values=(
                "Hardware",
                "Software",
                "Red / Internet",
                "Impresora / periférico",
                "Acceso / cuenta",
                "Otra tarea",
            ),
            state="readonly",
        ).grid(row=1, column=1, sticky="ew", pady=6)
        self._form_label(form, "Activo relacionado (opcional)", 2)
        self.asset_combo = ttk.Combobox(
            form, textvariable=self.request_asset, state="readonly"
        )
        self.asset_combo.grid(row=2, column=1, sticky="ew", pady=6)
        self._form_label(form, "Descripción", 3)
        self.request_description = tk.Text(
            form,
            height=8,
            wrap="word",
            font=("Segoe UI", 10),
            relief="solid",
            borderwidth=1,
            padx=8,
            pady=7,
        )
        self.request_description.grid(row=3, column=1, sticky="ew", pady=6)
        attachment_frame = ttk.Frame(form)
        attachment_frame.grid(row=4, column=1, sticky="ew", pady=7)
        self.request_attachment_paths: list[str] = []
        self.request_attachment_list = tk.Listbox(
            attachment_frame, height=3, exportselection=False
        )
        self.request_attachment_list.pack(side="left", fill="x", expand=True)
        controls = ttk.Frame(attachment_frame)
        controls.pack(side="left", padx=(8, 0))
        ttk.Button(
            controls,
            text="Adjuntar archivo",
            command=self._add_request_attachments,
        ).pack(fill="x")
        ttk.Button(
            controls,
            text="Quitar seleccionado",
            command=self._remove_request_attachment,
        ).pack(fill="x", pady=(5, 0))
        ttk.Label(
            form,
            text=f"Solicitante: {self.user.first_name} {self.user.last_name} "
            f"· Departamento: {self.user.department or 'No indicado'}",
            foreground=MUTED,
        ).grid(row=5, column=1, sticky="w", pady=(5, 14))
        ttk.Button(
            form,
            text="Enviar solicitud",
            style="Primary.TButton",
            command=self._submit_ticket,
        ).grid(row=6, column=1, sticky="w")
        self._refresh_request_assets()

    def _refresh_request_assets(self) -> None:
        try:
            rows = self.system.list_assets(actor=self.user)
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudo cargar la selección de activos")
            self._show_error("No se pudieron cargar los activos.", error)
            return
        options = ["Solicitud general (sin activo específico)"]
        self.request_assets_by_label = {options[0]: None}
        for row in rows:
            label = _asset_label(row)
            options.append(label)
            self.request_assets_by_label[label] = row["id"]
        self.asset_combo.configure(values=options)
        if self.request_asset.get() not in options:
            self.request_asset.set(options[0])

    def _submit_ticket(self) -> None:
        asset_id = self.request_assets_by_label.get(self.request_asset.get())
        saved_attachments: list[dict] = []
        try:
            for path in self.request_attachment_paths:
                saved_attachments.append(self.attachment_storage.save(path))
            ticket_id = self.system.create_ticket(
                actor=self.user,
                asset_id=asset_id,
                title=self.request_title.get(),
                description=self.request_description.get("1.0", "end").strip(),
                category=self.request_category.get() or None,
                priority="MEDIA",
                attachments=saved_attachments,
            )
        except (OSError, ValueError, PermissionError, psycopg.Error) as error:
            cleanup_errors: list[str] = []
            for attachment in saved_attachments:
                try:
                    self.attachment_storage.remove(attachment)
                except OSError as cleanup_error:
                    cleanup_errors.append(str(cleanup_error))
            logger.exception("No se pudo registrar la solicitud")
            detail = str(error)
            if cleanup_errors:
                logger.error("No se pudieron eliminar adjuntos huérfanos: %s", cleanup_errors)
                detail += "\nNo se pudieron limpiar algunos archivos temporales."
            self._show_error("No se pudo registrar la solicitud.", RuntimeError(detail))
            return
        messagebox.showinfo(
            "Solicitud registrada",
            f"Tu solicitud quedó registrada con el código #{ticket_id}.",
            parent=self.root,
        )
        self.request_title.set("")
        self.request_category.set("")
        self.request_description.delete("1.0", "end")
        self.request_attachment_paths.clear()
        self.request_attachment_list.delete(0, "end")
        self.notebook.select(self.my_tickets_tab)
        self.refresh_tickets()

    def _add_request_attachments(self) -> None:
        paths = filedialog.askopenfilenames(
            parent=self.root,
            title="Seleccionar evidencias",
            filetypes=(
                ("Archivos admitidos", "*.jpg *.jpeg *.png *.pdf *.txt *.docx *.xlsx"),
                ("Imágenes", "*.jpg *.jpeg *.png"),
                ("Todos los archivos", "*.*"),
            ),
        )
        for path in paths:
            if path not in self.request_attachment_paths:
                self.request_attachment_paths.append(path)
                self.request_attachment_list.insert("end", path.split("/")[-1].split("\\")[-1])

    def _remove_request_attachment(self) -> None:
        selection = self.request_attachment_list.curselection()
        if not selection:
            return
        index = selection[0]
        self.request_attachment_list.delete(index)
        del self.request_attachment_paths[index]

    def _admin_create_ticket(self) -> None:
        rows = [row for row in self.users.values() if row["activo"] and not row["eliminado"]]
        if not rows:
            try:
                rows = [row for row in self.system.list_users(actor=self.user) if row["activo"]]
            except (ValueError, PermissionError, psycopg.Error) as error:
                self._show_error("No se pudieron consultar las cuentas.", error)
                return
        self._ticket_form_dialog(admin=True, requester_rows=rows)

    def _ticket_form_dialog(
        self, *, admin: bool, requester_rows: list[SystemRow] | None = None
    ) -> None:
        dialog = self._dialog("Registrar solicitud", 580, 565)
        fields = ttk.Frame(dialog, padding=24)
        fields.pack(fill="both", expand=True)
        fields.columnconfigure(1, weight=1)
        title = tk.StringVar()
        category = tk.StringVar()
        asset = tk.StringVar()
        description = tk.Text(fields, height=7, wrap="word", font=("Segoe UI", 10))
        priority = tk.StringVar(value="Media")
        self._form_label(fields, "Asunto", 0)
        ttk.Entry(fields, textvariable=title).grid(row=0, column=1, sticky="ew", pady=6)
        self._form_label(fields, "Tipo", 1)
        ttk.Combobox(
            fields,
            textvariable=category,
            values=("Hardware", "Software", "Red / Internet", "Impresora", "Otra tarea"),
            state="readonly",
        ).grid(row=1, column=1, sticky="ew", pady=6)
        asset_rows = self.system.list_assets(actor=self.user)
        asset_map: dict[str, int | None] = {"Solicitud general (sin activo)": None}
        for row in asset_rows:
            asset_map[_asset_label(row)] = row["id"]
        self._form_label(fields, "Activo", 2)
        asset_box = ttk.Combobox(fields, textvariable=asset, values=list(asset_map), state="readonly")
        asset_box.grid(row=2, column=1, sticky="ew", pady=6)
        asset.set(next(iter(asset_map)))
        row_index = 3
        requester: tk.StringVar | None = None
        requester_map: dict[str, int] = {}
        if admin:
            requester = tk.StringVar()
            for row in requester_rows or []:
                label = (
                    f'{row["nombre_usuario"]} · {row["nombres"]} {row["apellidos"]}'
                )
                requester_map[label] = row["id"]
            self._form_label(fields, "Solicitante", row_index)
            requester_box = ttk.Combobox(
                fields, textvariable=requester, values=list(requester_map), state="readonly"
            )
            requester_box.grid(row=row_index, column=1, sticky="ew", pady=6)
            if requester_map:
                requester.set(next(iter(requester_map)))
            row_index += 1
            self._form_label(fields, "Prioridad", row_index)
            priority_box = ttk.Combobox(
                fields,
                textvariable=priority,
                values=list(PRIORITY_LABELS.values()),
                state="readonly",
            )
            priority_box.grid(row=row_index, column=1, sticky="ew", pady=6)
            row_index += 1
        self._form_label(fields, "Descripción", row_index)
        description.grid(row=row_index, column=1, sticky="ew", pady=6)
        row_index += 1

        def save() -> None:
            if admin and requester and requester.get() not in requester_map:
                messagebox.showerror("Falta solicitante", "Selecciona un solicitante.", parent=dialog)
                return
            try:
                self.system.create_ticket(
                    actor=self.user,
                    asset_id=asset_map.get(asset.get()),
                    title=title.get(),
                    description=description.get("1.0", "end").strip(),
                    category=category.get() or None,
                    priority=_PRIORITY_BY_LABEL.get(priority.get(), "MEDIA"),
                    requester_id=requester_map.get(requester.get()) if requester else None,
                )
            except (ValueError, PermissionError, psycopg.Error) as error:
                logger.exception("No se pudo registrar ticket desde administracion")
                self._show_error("No se pudo registrar la solicitud.", error, parent=dialog)
                return
            dialog.destroy()
            self.refresh_tickets()
            self.refresh_dashboard()

        ttk.Button(
            fields, text="Registrar solicitud", style="Primary.TButton", command=save
        ).grid(row=row_index, column=1, sticky="w", pady=(12, 0))

    def _manage_selected_ticket(self) -> None:
        ticket = self._selected_record(self.ticket_tree, self.tickets, "solicitud")
        if ticket is None:
            return
        dialog = self._dialog(f'{ticket["numero_ticket"]} · Actualizar', 560, 500)
        frame = ttk.Frame(dialog, padding=24)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text=ticket["titulo"],
            font=("Segoe UI", 15, "bold"),
            wraplength=480,
        ).pack(anchor="w")
        ttk.Label(
            frame,
            text=f'Solicitante: {ticket["solicitante_nombres"]} '
            f'{ticket["solicitante_apellidos"]} · '
            f'{ticket["solicitante_cedula"]}',
            foreground=MUTED,
        ).pack(anchor="w", pady=(4, 16))
        ttk.Label(frame, text="Estado").pack(anchor="w")
        status = tk.StringVar(
            value=STATUS_LABELS.get(ticket["estado_codigo"], ticket["estado_codigo"])
        )
        status_box = ttk.Combobox(
            frame,
            textvariable=status,
            values=list(STATUS_LABELS.values()),
            state="readonly",
        )
        status_box.pack(fill="x", pady=(5, 13))
        try:
            admins = [
                row
                for row in self.system.list_users(actor=self.user)
                if row["rol"] == ADMIN_ROLE
                and row["activo"]
                and not row["eliminado"]
            ]
        except (ValueError, PermissionError, psycopg.Error) as error:
            self._show_error("No se pudieron cargar administradores.", error, parent=dialog)
            dialog.destroy()
            return
        assignee_map = {"Sin asignar": None}
        for admin in admins:
            label = f'{admin["nombres"]} {admin["apellidos"]} (@{admin["nombre_usuario"]})'
            assignee_map[label] = admin["id"]
        assignee = tk.StringVar(value="Sin asignar")
        if ticket["administrador_asignado_id"] is not None:
            for label, admin_id in assignee_map.items():
                if admin_id == ticket["administrador_asignado_id"]:
                    assignee.set(label)
                    break
        ttk.Label(frame, text="Administrador responsable").pack(anchor="w")
        ttk.Combobox(
            frame,
            textvariable=assignee,
            values=list(assignee_map),
            state="readonly",
        ).pack(fill="x", pady=(5, 13))
        ttk.Label(frame, text="Solución / nota de atención").pack(anchor="w")
        solution = tk.Text(frame, height=7, wrap="word", font=("Segoe UI", 10))
        solution.pack(fill="both", expand=True, pady=(5, 12))
        if ticket["solucion"]:
            solution.insert("1.0", ticket["solucion"])

        def save() -> None:
            try:
                self.system.update_ticket(
                    actor=self.user,
                    ticket_id=ticket["id"],
                    status=_STATUS_BY_LABEL[status.get()],
                    solution=solution.get("1.0", "end").strip() or None,
                    assigned_admin_id=assignee_map.get(assignee.get()),
                )
            except (ValueError, PermissionError, psycopg.Error) as error:
                logger.exception("No se pudo actualizar ticket")
                self._show_error(
                    "No se pudo actualizar. Verifica la transición de estado y la solución.",
                    error,
                    parent=dialog,
                )
                return
            dialog.destroy()
            self.refresh_tickets()
            self.refresh_dashboard()

        ttk.Button(
            frame, text="Guardar cambios", style="Primary.TButton", command=save
        ).pack(anchor="w")

    def _rate_selected_ticket(self) -> None:
        ticket = self._selected_record(self.ticket_tree, self.tickets, "solicitud")
        if ticket is None:
            return
        if ticket["estado_codigo"] != "CERRADO":
            messagebox.showinfo(
                "Aún no está cerrada",
                "Podrás calificar la atención cuando Sistemas cierre la solicitud.",
                parent=self.root,
            )
            return
        if ticket["calificacion_usuario"] is not None:
            messagebox.showinfo(
                "Solicitud calificada",
                f'Ya calificaste esta solicitud con {ticket["calificacion_usuario"]}/5.',
                parent=self.root,
            )
            return
        dialog = self._dialog("Calificar atención", 500, 400)
        frame = ttk.Frame(dialog, padding=24)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame, text=ticket["titulo"], font=("Segoe UI", 13, "bold")
        ).pack(anchor="w", pady=(0, 12))
        ttk.Label(frame, text="Calificación (1 = deficiente, 5 = excelente)").pack(
            anchor="w"
        )
        rating = tk.StringVar(value="5")
        ttk.Combobox(
            frame, textvariable=rating, values=("1", "2", "3", "4", "5"), state="readonly"
        ).pack(fill="x", pady=(4, 12))
        ttk.Label(frame, text="Comentario opcional").pack(anchor="w")
        comment = tk.Text(frame, height=7, wrap="word", font=("Segoe UI", 10))
        comment.pack(fill="both", expand=True, pady=(4, 12))

        def save() -> None:
            try:
                self.system.rate_ticket(
                    actor=self.user,
                    ticket_id=ticket["id"],
                    rating=int(rating.get()),
                    comment=comment.get("1.0", "end"),
                )
            except (ValueError, PermissionError, psycopg.Error) as error:
                logger.exception("No se pudo guardar calificación")
                self._show_error("No se pudo registrar la calificación.", error, parent=dialog)
                return
            dialog.destroy()
            self.refresh_tickets()

        ttk.Button(
            frame, text="Enviar calificación", style="Primary.TButton", command=save
        ).pack(anchor="w")

    def _show_ticket_history(self) -> None:
        ticket = self._selected_record(self.ticket_tree, self.tickets, "solicitud")
        if ticket is None:
            return
        try:
            history = self.system.list_ticket_history(
                actor=self.user, ticket_id=ticket["id"]
            )
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudo cargar historial")
            self._show_error("No se pudo consultar el historial.", error)
            return
        dialog = self._dialog(f'Historial · {ticket["numero_ticket"]}', 720, 440)
        text = tk.Text(dialog, wrap="word", padx=18, pady=15, font=("Segoe UI", 10))
        text.pack(fill="both", expand=True)
        for event in history:
            timestamp = _format_date(event["ocurrido_en"])
            actor_name = (
                f'{event["actor_nombres"]} {event["actor_apellidos"]} '
                f'(@{event["actor_usuario"]}, {event["actor_rol"]})'
            )
            if event["tipo_evento"] == "ESTADO":
                previous = STATUS_LABELS.get(
                    event["estado_anterior_codigo"], "Inicio"
                )
                current = STATUS_LABELS.get(
                    event["estado_nuevo_codigo"], event["estado_nuevo_codigo"]
                )
                action = f"Estado: {previous} → {current}"
            else:
                action = event["detalle"] or event["tipo_evento"]
            text.insert("end", f"{timestamp} · {actor_name}\n{action}\n\n")
        if not history:
            text.insert("end", "No hay eventos registrados.")
        text.configure(state="disabled")

    def _show_ticket_attachments(self) -> None:
        ticket = self._selected_record(self.ticket_tree, self.tickets, "solicitud")
        if ticket is None:
            return
        try:
            attachments = self.system.list_ticket_attachments(
                actor=self.user, ticket_id=ticket["id"]
            )
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudieron consultar adjuntos")
            self._show_error("No se pudieron consultar los adjuntos.", error)
            return
        if not attachments:
            messagebox.showinfo(
                "Sin adjuntos",
                "Esta solicitud no tiene archivos adjuntos.",
                parent=self.root,
            )
            return
        dialog = self._dialog(
            f'Adjuntos · {ticket["numero_ticket"]}', 700, 390
        )
        columns = (
            ("name", "Archivo", 300),
            ("size", "Tamaño", 100),
            ("author", "Subido por", 170),
            ("date", "Fecha", 130),
        )
        tree, container = self._tree(dialog, columns)
        container.pack(fill="both", expand=True, padx=16, pady=14)
        attachment_map = {row["id"]: row for row in attachments}
        self._replace_tree_rows(
            tree,
            [
                (
                    row["id"],
                    (
                        row["nombre_original"],
                        f'{row["tamano_bytes"] / 1024:.1f} KB',
                        f'{row["autor_nombres"]} {row["autor_apellidos"]}',
                        _format_date(row["subido_en"]),
                    ),
                    "normal",
                )
                for row in attachments
            ],
        )

        def open_selected() -> None:
            selected = tree.selection()
            if not selected:
                messagebox.showinfo(
                    "Selecciona un archivo",
                    "Selecciona un adjunto para abrir.",
                    parent=dialog,
                )
                return
            row = attachment_map[int(selected[0])]
            try:
                path = self.attachment_storage.open(row["clave_almacenamiento"])
                os.startfile(str(path))
            except (OSError, ValueError) as error:
                self._show_error("No se pudo abrir el archivo.", error, parent=dialog)

        ttk.Button(
            dialog,
            text="Abrir seleccionado",
            style="Primary.TButton",
            command=open_selected,
        ).pack(anchor="w", padx=16, pady=(0, 14))

    def _delete_selected_ticket(self) -> None:
        ticket = self._selected_record(self.ticket_tree, self.tickets, "solicitud")
        if ticket is None:
            return
        restore = bool(ticket["eliminado"])
        action = "restaurar" if restore else "eliminar"
        if not messagebox.askyesno(
            "Confirmar acción",
            f"¿Deseas {action} la solicitud {ticket['numero_ticket']}?",
            parent=self.root,
        ):
            return
        reason = simpledialog.askstring(
            "Motivo",
            "Indica el motivo de la acción:",
            parent=self.root,
        )
        if not reason or not reason.strip():
            return
        try:
            if self.user.role == ADMIN_ROLE:
                self.system.delete_record(
                    actor=self.user,
                    entity="TICKET",
                    record_id=ticket["id"],
                    reason=reason,
                    restore=restore,
                )
            elif not restore:
                self.system.soft_delete_ticket(
                    actor=self.user, ticket_id=ticket["id"], reason=reason
                )
            else:
                raise PermissionError("Solo el administrador puede restaurar solicitudes.")
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudo eliminar o restaurar ticket")
            self._show_error("No se pudo completar la acción.", error)
            return
        self.refresh_tickets()
        self.refresh_dashboard()

    def _create_asset(self) -> None:
        try:
            categories = self.system.list_categories()
        except psycopg.Error as error:
            self._show_error("No se pudieron cargar las categorías.", error)
            return
        if not categories:
            messagebox.showerror(
                "Sin categorías",
                "No hay categorías activas en PostgreSQL.",
                parent=self.root,
            )
            return
        dialog = self._dialog("Registrar activo", 570, 620)
        form = ttk.Frame(dialog, padding=22)
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)
        fields: dict[str, tk.StringVar] = {}
        specifications = (
            ("inventory_code", "Código de inventario", ""),
            ("name", "Nombre del activo", ""),
            ("device_type", "Tipo de dispositivo", ""),
            ("manufacturer", "Fabricante / marca", ""),
            ("model", "Modelo", ""),
            ("serial", "Número de serie", ""),
            ("department", "Departamento", ""),
            ("office", "Oficina", ""),
            ("acquired_on", "Fecha adquisición (AAAA-MM-DD)", ""),
            ("supplier", "Proveedor", ""),
        )
        for index, (key, label, _) in enumerate(specifications):
            fields[key] = tk.StringVar()
            self._form_label(form, label, index)
            ttk.Entry(form, textvariable=fields[key]).grid(
                row=index, column=1, sticky="ew", pady=4
            )
        category_var = tk.StringVar()
        category_map = {row["nombre"]: row["id"] for row in categories}
        category_index = len(specifications)
        self._form_label(form, "Categoría", category_index)
        category_box = ttk.Combobox(
            form, textvariable=category_var, values=list(category_map), state="readonly"
        )
        category_box.grid(row=category_index, column=1, sticky="ew", pady=4)
        category_var.set(next(iter(category_map)))

        def save() -> None:
            values = {key: variable.get() for key, variable in fields.items()}
            values["category_id"] = category_map.get(category_var.get())
            try:
                self.system.create_asset(actor=self.user, values=values)
            except (ValueError, PermissionError, psycopg.Error) as error:
                logger.exception("No se pudo registrar activo")
                self._show_error("No se pudo registrar el activo.", error, parent=dialog)
                return
            dialog.destroy()
            self.refresh_assets()
            self.refresh_dashboard()
            self._refresh_request_assets_if_present()

        ttk.Button(
            form,
            text="Guardar activo",
            style="Primary.TButton",
            command=save,
        ).grid(row=category_index + 1, column=1, sticky="w", pady=(12, 0))

    def _create_user(self) -> None:
        dialog = self._dialog("Crear cuenta", 500, 550)
        form = ttk.Frame(dialog, padding=24)
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)
        fields: dict[str, tk.StringVar] = {}
        for index, (key, label) in enumerate(
            (
                ("username", "Nombre de usuario"),
                ("cedula", "Cédula (exactamente 8 dígitos)"),
                ("first_name", "Nombres"),
                ("last_name", "Apellidos"),
                ("department", "Departamento"),
                ("password", "Contraseña (mínimo 12 caracteres)"),
            )
        ):
            fields[key] = tk.StringVar()
            self._form_label(form, label, index)
            ttk.Entry(
                form,
                textvariable=fields[key],
                show="•" if key == "password" else None,
            ).grid(row=index, column=1, sticky="ew", pady=6)
        role = tk.StringVar(value="Usuario normal")
        self._form_label(form, "Rol", 6)
        ttk.Combobox(
            form,
            textvariable=role,
            values=("Usuario normal", "Administrador"),
            state="readonly",
        ).grid(row=6, column=1, sticky="ew", pady=6)
        role_codes = {"Administrador": ADMIN_ROLE, "Usuario normal": NORMAL_ROLE}

        def save() -> None:
            try:
                self.auth.create_user(
                    actor=self.user,
                    role=role_codes[role.get()],
                    username=fields["username"].get(),
                    cedula=fields["cedula"].get(),
                    password=fields["password"].get(),
                    first_name=fields["first_name"].get(),
                    last_name=fields["last_name"].get(),
                    department=fields["department"].get(),
                )
            except (ValueError, PermissionError, psycopg.Error) as error:
                logger.exception("No se pudo crear cuenta")
                self._show_error("No se pudo crear la cuenta.", error, parent=dialog)
                return
            dialog.destroy()
            self.refresh_users()

        ttk.Button(
            form, text="Crear cuenta", style="Primary.TButton", command=save
        ).grid(row=7, column=1, sticky="w", pady=(12, 0))

    def _build_corrections(self) -> None:
        toolbar = ttk.Frame(self.correction_tab)
        toolbar.pack(fill="x", pady=(0, 12))
        ttk.Label(toolbar, text="Casos correctivos", font=("Segoe UI", 17, "bold")).pack(
            side="left"
        )
        self.show_deleted_corrections = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            toolbar,
            text="Incluir eliminados",
            variable=self.show_deleted_corrections,
            command=self.refresh_corrections,
        ).pack(side="left", padx=(18, 0))
        ttk.Button(toolbar, text="Actualizar", command=self.refresh_corrections).pack(
            side="right"
        )
        columns = (
            ("number", "Caso", 120),
            ("type", "Tipo", 145),
            ("state", "Estado", 110),
            ("asset", "Activo", 150),
            ("user", "Usuario involucrado", 170),
            ("title", "Título", 220),
            ("date", "Fecha", 130),
            ("deleted", "Registro", 90),
        )
        self.correction_tree, container = self._tree(self.correction_tab, columns)
        container.pack(fill="both", expand=True)
        actions = ttk.Frame(self.correction_tab)
        actions.pack(fill="x", pady=(12, 0))
        ttk.Button(
            actions,
            text="Registrar caso",
            style="Primary.TButton",
            command=self._create_correction,
        ).pack(side="left")
        ttk.Button(
            actions,
            text="Actualizar caso",
            style="Secondary.TButton",
            command=self._edit_correction,
        ).pack(side="left", padx=8)
        ttk.Button(
            actions,
            text="Exportar caso a PDF",
            style="Secondary.TButton",
            command=self._export_correction_pdf,
        ).pack(side="left")
        ttk.Button(
            actions,
            text="Eliminar / restaurar",
            style="Danger.TButton",
            command=self._delete_selected_correction,
        ).pack(side="right")
        self.corrections: dict[int, SystemRow] = {}
        self.refresh_corrections()

    def refresh_corrections(self) -> None:
        try:
            rows = self.operations.list_corrections(
                actor=self.user,
                include_deleted=self.show_deleted_corrections.get(),
            )
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudieron consultar casos correctivos")
            self._show_error("No se pudieron cargar los casos.", error)
            return
        self.corrections = {row["id"]: row for row in rows}
        self._replace_tree_rows(
            self.correction_tree,
            [
                (
                    row["id"],
                    (
                        row["numero_caso"],
                        row["tipo_nombre"],
                        row["estado_codigo"].replace("_", " ").title(),
                        f'{row["codigo_inventario"]} · {row["activo"]}',
                        row["usuario_involucrado"],
                        row["titulo"],
                        _format_date(row["intervenido_en"]),
                        "Eliminado" if row["eliminado"] else "Activo",
                    ),
                    "deleted" if row["eliminado"] else "normal",
                )
                for row in rows
            ],
        )

    def _create_correction(self) -> None:
        try:
            assets = self.system.list_assets(actor=self.user)
            users = [
                row
                for row in self.system.list_users(actor=self.user)
                if row["activo"] and not row["eliminado"]
            ]
        except (ValueError, PermissionError, psycopg.Error) as error:
            self._show_error("No se pudieron cargar los datos de referencia.", error)
            return
        if not assets or not users:
            messagebox.showwarning(
                "Faltan registros",
                "Registra primero al menos un activo y un usuario activo.",
                parent=self.root,
            )
            return
        dialog = self._dialog("Registrar caso correctivo", 700, 760)
        frame = ttk.Frame(dialog, padding=22)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        fields: dict[str, tk.StringVar] = {
            "type": tk.StringVar(value="Error de usuario"),
            "asset": tk.StringVar(),
            "user": tk.StringVar(),
            "title": tk.StringVar(),
        }
        type_codes = {
            "Error de usuario": "ERROR_USUARIO",
            "Ajuste administrativo": "AJUSTE_ADMINISTRATIVO",
            "Corrección de sistema": "CORRECCION_SISTEMA",
        }
        self._form_label(frame, "Tipo de caso", 0)
        ttk.Combobox(
            frame,
            textvariable=fields["type"],
            values=list(type_codes),
            state="readonly",
        ).grid(row=0, column=1, sticky="ew", pady=5)
        asset_map = {_asset_label(row): row["id"] for row in assets}
        user_map = {
            f'{row["nombre_usuario"]} · {row["nombres"]} {row["apellidos"]}': row["id"]
            for row in users
        }
        self._form_label(frame, "Activo", 1)
        asset_box = ttk.Combobox(
            frame, textvariable=fields["asset"], values=list(asset_map), state="readonly"
        )
        asset_box.grid(row=1, column=1, sticky="ew", pady=5)
        fields["asset"].set(next(iter(asset_map)))
        self._form_label(frame, "Usuario involucrado", 2)
        user_box = ttk.Combobox(
            frame, textvariable=fields["user"], values=list(user_map), state="readonly"
        )
        user_box.grid(row=2, column=1, sticky="ew", pady=5)
        fields["user"].set(next(iter(user_map)))
        self._form_label(frame, "Título", 3)
        ttk.Entry(frame, textvariable=fields["title"]).grid(
            row=3, column=1, sticky="ew", pady=5
        )
        description = tk.Text(frame, height=5, wrap="word", font=("Segoe UI", 10))
        action = tk.Text(frame, height=4, wrap="word", font=("Segoe UI", 10))
        result = tk.Text(frame, height=4, wrap="word", font=("Segoe UI", 10))
        for row, label, widget in (
            (4, "Descripción", description),
            (5, "Acción aplicada", action),
            (6, "Resultado", result),
        ):
            self._form_label(frame, label, row)
            widget.grid(row=row, column=1, sticky="ew", pady=5)
        self._form_label(frame, "Evidencias (antes / después)", 7)
        evidence_frame = ttk.Frame(frame)
        evidence_frame.grid(row=7, column=1, sticky="ew", pady=5)
        evidence_paths: list[tuple[str, str]] = []
        evidence_list = tk.Listbox(evidence_frame, height=4, exportselection=False)
        evidence_list.pack(side="left", fill="x", expand=True)
        buttons = ttk.Frame(evidence_frame)
        buttons.pack(side="left", padx=(8, 0))

        def add_evidence(stage: str) -> None:
            path = filedialog.askopenfilename(
                parent=dialog,
                title=f"Seleccionar evidencia {stage.lower()}",
                filetypes=(("Imágenes y documentos", "*.jpg *.jpeg *.png *.pdf *.txt *.docx *.xlsx"),),
            )
            if path:
                evidence_paths.append((path, stage))
                evidence_list.insert(
                    "end", f"{stage}: {Path(path).name}"
                )

        ttk.Button(
            buttons, text="Foto ANTES", command=lambda: add_evidence("ANTES")
        ).pack(fill="x")
        ttk.Button(
            buttons, text="Foto DESPUÉS", command=lambda: add_evidence("DESPUES")
        ).pack(fill="x", pady=(4, 0))
        ttk.Button(
            buttons, text="Quitar", command=lambda: _remove_list_item(evidence_list, evidence_paths)
        ).pack(fill="x", pady=(4, 0))

        def save() -> None:
            stored: list[dict] = []
            try:
                for path, stage in evidence_paths:
                    stored.append({**self.attachment_storage.save(path), "stage": stage})
                self.operations.create_correction(
                    actor=self.user,
                    values={
                        "type_code": type_codes[fields["type"].get()],
                        "asset_id": asset_map.get(fields["asset"].get()),
                        "involved_user_id": user_map.get(fields["user"].get()),
                        "title": fields["title"].get(),
                        "description": description.get("1.0", "end").strip(),
                        "action": action.get("1.0", "end").strip(),
                        "result": result.get("1.0", "end").strip(),
                    },
                    attachments=stored,
                )
            except (OSError, ValueError, PermissionError, psycopg.Error, RuntimeError) as error:
                self._cleanup_attachments(stored)
                logger.exception("No se pudo registrar el caso correctivo")
                self._show_error("No se pudo guardar el caso.", error, parent=dialog)
                return
            dialog.destroy()
            self.refresh_corrections()
            self.refresh_assets()
            messagebox.showinfo("Caso registrado", "El caso quedó registrado.", parent=self.root)

        ttk.Button(
            frame, text="Guardar caso", style="Primary.TButton", command=save
        ).grid(row=8, column=1, sticky="w", pady=(12, 0))

    def _edit_correction(self) -> None:
        correction = self._selected_record(
            self.correction_tree, self.corrections, "caso correctivo"
        )
        if correction is None:
            return
        dialog = self._dialog(
            f'Actualizar · {correction["numero_caso"]}', 560, 500
        )
        frame = ttk.Frame(dialog, padding=22)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text=correction["titulo"],
            font=("Segoe UI", 14, "bold"),
            wraplength=480,
        ).pack(anchor="w", pady=(0, 15))
        state = tk.StringVar(value=correction["estado_codigo"])
        ttk.Label(frame, text="Estado").pack(anchor="w")
        ttk.Combobox(
            frame,
            textvariable=state,
            values=("REGISTRADA", "EN_REVISION", "COMPLETADA", "ANULADA"),
            state="readonly",
        ).pack(fill="x", pady=(4, 10))
        ttk.Label(frame, text="Acción aplicada").pack(anchor="w")
        action = tk.Text(frame, height=5, wrap="word", font=("Segoe UI", 10))
        action.pack(fill="both", expand=True, pady=(4, 10))
        if correction["accion_aplicada"]:
            action.insert("1.0", correction["accion_aplicada"])
        ttk.Label(frame, text="Resultado").pack(anchor="w")
        result = tk.Text(frame, height=4, wrap="word", font=("Segoe UI", 10))
        result.pack(fill="both", expand=True, pady=(4, 10))
        if correction["resultado"]:
            result.insert("1.0", correction["resultado"])

        def save() -> None:
            try:
                self.operations.update_correction(
                    actor=self.user,
                    correction_id=correction["id"],
                    state=state.get(),
                    action=action.get("1.0", "end"),
                    result=result.get("1.0", "end"),
                )
            except (ValueError, PermissionError, psycopg.Error) as error:
                logger.exception("No se pudo actualizar el caso correctivo")
                self._show_error("No se pudo actualizar el caso.", error, parent=dialog)
                return
            dialog.destroy()
            self.refresh_corrections()

        ttk.Button(
            frame, text="Guardar cambios", style="Primary.TButton", command=save
        ).pack(anchor="w")

    def _export_correction_pdf(self) -> None:
        correction = self._selected_record(
            self.correction_tree, self.corrections, "caso correctivo"
        )
        if correction is None:
            return
        destination = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportar caso a PDF",
            defaultextension=".pdf",
            initialfile=f'{correction["numero_caso"]}.pdf',
            filetypes=(("Documento PDF", "*.pdf"),),
        )
        if not destination:
            return
        try:
            attachments = self.operations.list_correction_attachments(
                actor=self.user, correction_id=correction["id"]
            )
            path = self.report_exporter.export_correction(
                actor=self.user,
                correction=correction,
                attachments=attachments,
                destination=destination,
            )
        except (OSError, ValueError, PermissionError, RuntimeError, psycopg.Error) as error:
            logger.exception("No se pudo exportar PDF del caso")
            self._show_error("No se pudo generar el PDF.", error)
            return
        messagebox.showinfo(
            "PDF exportado",
            f"El informe quedó guardado en:\n{path}",
            parent=self.root,
        )

    def _delete_selected_correction(self) -> None:
        correction = self._selected_record(
            self.correction_tree, self.corrections, "caso correctivo"
        )
        if correction is None:
            return
        self._toggle_record(
            entity="CORRECCION",
            record_id=correction["id"],
            label=correction["numero_caso"],
            deleted=correction["eliminado"],
            refresh=(self.refresh_corrections,),
        )

    def _build_preventive(self) -> None:
        toolbar = ttk.Frame(self.preventive_tab)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Label(
            toolbar, text="Mantenimiento preventivo", font=("Segoe UI", 17, "bold")
        ).pack(side="left")
        ttk.Button(
            toolbar, text="Actualizar", command=self.refresh_preventive
        ).pack(side="right")
        upper = ttk.LabelFrame(
            self.preventive_tab, text="Planes periódicos", padding=10
        )
        upper.pack(fill="both", expand=True, pady=(0, 10))
        plan_columns = (
            ("name", "Plan", 220),
            ("asset", "Activo", 220),
            ("frequency", "Frecuencia", 120),
            ("next", "Próxima ejecución", 140),
            ("checklist", "Checklist", 90),
            ("active", "Vigencia", 90),
            ("deleted", "Registro", 90),
        )
        self.plan_tree, container = self._tree(upper, plan_columns)
        container.pack(fill="both", expand=True)
        plan_actions = ttk.Frame(upper)
        plan_actions.pack(fill="x", pady=(8, 0))
        ttk.Button(
            plan_actions,
            text="Crear plan",
            style="Primary.TButton",
            command=self._create_maintenance_plan,
        ).pack(side="left")
        ttk.Button(
            plan_actions,
            text="Programar ejecución",
            style="Secondary.TButton",
            command=self._schedule_maintenance,
        ).pack(side="left", padx=8)
        ttk.Button(
            plan_actions,
            text="Eliminar / restaurar plan",
            style="Danger.TButton",
            command=self._delete_selected_plan,
        ).pack(side="right")

        lower = ttk.LabelFrame(
            self.preventive_tab, text="Ejecuciones programadas", padding=10
        )
        lower.pack(fill="both", expand=True)
        execution_columns = (
            ("plan", "Plan", 200),
            ("asset", "Activo", 180),
            ("scheduled", "Programado", 145),
            ("state", "Estado", 125),
            ("performed", "Realizado por", 170),
            ("deleted", "Registro", 90),
        )
        self.execution_tree, execution_container = self._tree(lower, execution_columns)
        execution_container.pack(fill="both", expand=True)
        execution_actions = ttk.Frame(lower)
        execution_actions.pack(fill="x", pady=(8, 0))
        ttk.Button(
            execution_actions,
            text="Checklist",
            style="Secondary.TButton",
            command=self._edit_checklist,
        ).pack(side="left")
        ttk.Button(
            execution_actions,
            text="Actualizar ejecución",
            style="Primary.TButton",
            command=self._update_maintenance_execution,
        ).pack(side="left", padx=8)
        ttk.Button(
            execution_actions,
            text="Eliminar / restaurar",
            style="Danger.TButton",
            command=self._delete_selected_execution,
        ).pack(side="right")
        self.plans: dict[int, SystemRow] = {}
        self.executions: dict[int, SystemRow] = {}
        self.refresh_preventive()

    def refresh_preventive(self) -> None:
        try:
            plans = self.operations.list_maintenance_plans(actor=self.user)
            executions = self.operations.list_maintenance_executions(actor=self.user)
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudieron cargar los planes de mantenimiento")
            self._show_error("No se pudo cargar el mantenimiento preventivo.", error)
            return
        self.plans = {row["id"]: row for row in plans}
        self.executions = {row["id"]: row for row in executions}
        self._replace_tree_rows(
            self.plan_tree,
            [
                (
                    row["id"],
                    (
                        row["nombre"],
                        f'{row["codigo_inventario"]} · {row["activo"]}',
                        f'{row["intervalo"]} {row["unidad_intervalo"].lower()}',
                        _format_day(row["proxima_ejecucion"]),
                        str(row["checklist_items"]),
                        "Activo" if row["vigente"] else "Inactivo",
                        "Eliminado" if row["eliminado"] else "Activo",
                    ),
                    "deleted" if row["eliminado"] else "normal",
                )
                for row in plans
            ],
        )
        self._replace_tree_rows(
            self.execution_tree,
            [
                (
                    row["id"],
                    (
                        row["plan"],
                        f'{row["codigo_inventario"]} · {row["activo"]}',
                        _format_date(row["programado_para"]),
                        row["estado_codigo"].replace("_", " ").title(),
                        row["realizado_por"] or "—",
                        "Eliminado" if row["eliminado"] else "Activo",
                    ),
                    "deleted" if row["eliminado"] else "normal",
                )
                for row in executions
            ],
        )

    def _create_maintenance_plan(self) -> None:
        try:
            assets = self.system.list_assets(actor=self.user)
        except (ValueError, PermissionError, psycopg.Error) as error:
            self._show_error("No se pudieron consultar los activos.", error)
            return
        if not assets:
            messagebox.showwarning(
                "Inventario vacío",
                "Registra un activo antes de crear un plan preventivo.",
                parent=self.root,
            )
            return
        dialog = self._dialog("Crear plan preventivo", 650, 680)
        frame = ttk.Frame(dialog, padding=22)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        name, asset, interval, unit, next_date = (
            tk.StringVar(),
            tk.StringVar(),
            tk.StringVar(value="1"),
            tk.StringVar(value="MES"),
            tk.StringVar(),
        )
        fields = (
            ("Nombre", name),
            ("Activo", asset),
            ("Intervalo", interval),
            ("Unidad", unit),
            ("Próxima fecha (AAAA-MM-DD)", next_date),
        )
        asset_map = {_asset_label(row): row["id"] for row in assets}
        for index, (label, variable) in enumerate(fields):
            self._form_label(frame, label, index)
            if label == "Activo":
                widget = ttk.Combobox(
                    frame, textvariable=variable, values=list(asset_map), state="readonly"
                )
                if asset_map:
                    asset.set(next(iter(asset_map)))
            elif label == "Unidad":
                widget = ttk.Combobox(
                    frame,
                    textvariable=variable,
                    values=("DIA", "SEMANA", "MES", "ANIO"),
                    state="readonly",
                )
            else:
                widget = ttk.Entry(frame, textvariable=variable)
            widget.grid(row=index, column=1, sticky="ew", pady=5)
        self._form_label(frame, "Descripción", 5)
        description = tk.Text(frame, height=3, wrap="word", font=("Segoe UI", 10))
        description.grid(row=5, column=1, sticky="ew", pady=5)
        self._form_label(frame, "Checklist (un punto por línea)", 6)
        checklist = tk.Text(frame, height=8, wrap="word", font=("Segoe UI", 10))
        checklist.insert(
            "1.0",
            "Inspección visual del equipo\nLimpieza y revisión física\nPrueba funcional",
        )
        checklist.grid(row=6, column=1, sticky="nsew", pady=5)
        frame.rowconfigure(6, weight=1)

        def save() -> None:
            try:
                interval_value = int(interval.get())
                self.operations.create_maintenance_plan(
                    actor=self.user,
                    values={
                        "name": name.get(),
                        "asset_id": asset_map.get(asset.get()),
                        "interval": interval_value,
                        "unit": unit.get(),
                        "next_date": next_date.get(),
                        "description": description.get("1.0", "end"),
                    },
                    checklist=checklist.get("1.0", "end").splitlines(),
                )
            except (ValueError, PermissionError, psycopg.Error) as error:
                logger.exception("No se pudo crear plan preventivo")
                self._show_error("No se pudo crear el plan.", error, parent=dialog)
                return
            dialog.destroy()
            self.refresh_preventive()

        ttk.Button(
            frame, text="Guardar plan", style="Primary.TButton", command=save
        ).grid(row=7, column=1, sticky="w", pady=(12, 0))

    def _schedule_maintenance(self) -> None:
        plan = self._selected_record(self.plan_tree, self.plans, "plan")
        if plan is None:
            return
        if plan["eliminado"] or not plan["vigente"]:
            messagebox.showwarning(
                "Plan inactivo",
                "Restaura o activa el plan antes de programar una ejecución.",
                parent=self.root,
            )
            return
        dialog = self._dialog("Programar mantenimiento", 500, 300)
        frame = ttk.Frame(dialog, padding=24)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=plan["nombre"], font=("Segoe UI", 13, "bold")).pack(
            anchor="w", pady=(0, 12)
        )
        ttk.Label(frame, text="Fecha y hora (AAAA-MM-DD HH:MM)").pack(anchor="w")
        scheduled = tk.StringVar(
            value=datetime.now().strftime("%Y-%m-%d %H:%M")
        )
        ttk.Entry(frame, textvariable=scheduled).pack(fill="x", pady=(5, 14))

        def save() -> None:
            try:
                self.operations.create_maintenance_execution(
                    actor=self.user,
                    plan_id=plan["id"],
                    scheduled_at=scheduled.get(),
                )
            except (ValueError, PermissionError, psycopg.Error) as error:
                logger.exception("No se pudo programar mantenimiento")
                self._show_error("No se pudo programar la ejecución.", error, parent=dialog)
                return
            dialog.destroy()
            self.refresh_preventive()

        ttk.Button(
            frame, text="Programar", style="Primary.TButton", command=save
        ).pack(anchor="w")

    def _delete_selected_plan(self) -> None:
        plan = self._selected_record(self.plan_tree, self.plans, "plan")
        if plan is None:
            return
        self._toggle_record(
            entity="PLAN_MANTENIMIENTO",
            record_id=plan["id"],
            label=plan["nombre"],
            deleted=plan["eliminado"],
            refresh=(self.refresh_preventive,),
        )

    def _delete_selected_execution(self) -> None:
        execution = self._selected_record(
            self.execution_tree, self.executions, "ejecución"
        )
        if execution is None:
            return
        if execution["eliminado"]:
            messagebox.showwarning(
                "Ejecución eliminada",
                "Restaura la ejecución antes de editar su checklist.",
                parent=self.root,
            )
            return
        self._toggle_record(
            entity="EJECUCION_MANTENIMIENTO",
            record_id=execution["id"],
            label=f'{execution["plan"]} · {execution["activo"]}',
            deleted=execution["eliminado"],
            refresh=(self.refresh_preventive,),
        )

    def _edit_checklist(self) -> None:
        execution = self._selected_record(
            self.execution_tree, self.executions, "ejecución"
        )
        if execution is None:
            return
        if execution["eliminado"]:
            messagebox.showwarning(
                "Ejecución eliminada",
                "Restaura la ejecución antes de modificarla.",
                parent=self.root,
            )
            return
        try:
            rows = self.operations.list_checklist(
                actor=self.user,
                plan_id=execution["plan_id"],
                execution_id=execution["id"],
            )
        except (ValueError, PermissionError, psycopg.Error) as error:
            self._show_error("No se pudo cargar el checklist.", error)
            return
        if not rows:
            messagebox.showinfo(
                "Checklist vacío",
                "El plan no contiene puntos de verificación.",
                parent=self.root,
            )
            return
        dialog = self._dialog("Checklist de mantenimiento", 680, 520)
        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text=f'{execution["plan"]} · {execution["activo"]}',
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w", pady=(0, 10))
        checks: list[tuple[SystemRow, tk.BooleanVar]] = []
        for row in rows:
            variable = tk.BooleanVar(value=bool(row["cumplido"]))
            line = ttk.Frame(frame)
            line.pack(fill="x", pady=4)
            ttk.Checkbutton(line, variable=variable).pack(side="left")
            ttk.Label(
                line,
                text=row["descripcion"],
                wraplength=540,
            ).pack(side="left", padx=5)
            if row["obligatorio"]:
                ttk.Label(line, text="Obligatorio", foreground=MUTED).pack(side="right")
            checks.append((row, variable))

        def save() -> None:
            try:
                for row, variable in checks:
                    self.operations.save_checklist_result(
                        actor=self.user,
                        plan_id=execution["plan_id"],
                        execution_id=execution["id"],
                        item_id=row["id"],
                        completed=variable.get(),
                        note=None,
                    )
            except (ValueError, PermissionError, psycopg.Error) as error:
                logger.exception("No se pudo guardar checklist")
                self._show_error("No se pudo guardar el checklist.", error, parent=dialog)
                return
            dialog.destroy()
            self.refresh_preventive()

        ttk.Button(
            frame, text="Guardar checklist", style="Primary.TButton", command=save
        ).pack(anchor="w", pady=(13, 0))

    def _update_maintenance_execution(self) -> None:
        execution = self._selected_record(
            self.execution_tree, self.executions, "ejecución"
        )
        if execution is None:
            return
        dialog = self._dialog("Actualizar ejecución", 540, 430)
        frame = ttk.Frame(dialog, padding=22)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text=f'{execution["plan"]} · {execution["activo"]}',
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w", pady=(0, 12))
        state = tk.StringVar(value=execution["estado_codigo"])
        ttk.Label(frame, text="Estado").pack(anchor="w")
        ttk.Combobox(
            frame,
            textvariable=state,
            values=("PROGRAMADO", "EN_PROCESO", "COMPLETADO", "CANCELADO"),
            state="readonly",
        ).pack(fill="x", pady=(4, 12))
        ttk.Label(frame, text="Notas de ejecución").pack(anchor="w")
        notes = tk.Text(frame, height=7, wrap="word", font=("Segoe UI", 10))
        notes.pack(fill="both", expand=True, pady=(4, 12))
        if execution["notas"]:
            notes.insert("1.0", execution["notas"])

        def save() -> None:
            try:
                self.operations.update_maintenance_execution(
                    actor=self.user,
                    execution_id=execution["id"],
                    state=state.get(),
                    notes=notes.get("1.0", "end"),
                )
            except (ValueError, PermissionError, psycopg.Error) as error:
                logger.exception("No se pudo actualizar ejecución")
                self._show_error(
                    "No se pudo actualizar. Revisa el checklist obligatorio.",
                    error,
                    parent=dialog,
                )
                return
            dialog.destroy()
            self.refresh_preventive()
            self.refresh_assets()

        ttk.Button(
            frame, text="Guardar estado", style="Primary.TButton", command=save
        ).pack(anchor="w")

    def _build_notes_and_knowledge(self, *, admin: bool) -> None:
        if admin:
            pages = ttk.Notebook(self.notes_tab)
            pages.pack(fill="both", expand=True)
            notes_page = ttk.Frame(pages, padding=12)
            knowledge_page = ttk.Frame(pages, padding=12)
            pages.add(notes_page, text="Notas internas")
            pages.add(knowledge_page, text="Base de conocimiento")
            toolbar = ttk.Frame(notes_page)
            toolbar.pack(fill="x", pady=(0, 10))
            ttk.Label(toolbar, text="Notas del equipo", font=("Segoe UI", 16, "bold")).pack(
                side="left"
            )
            ttk.Button(toolbar, text="Actualizar", command=self.refresh_notes).pack(
                side="right"
            )
            note_columns = (
                ("date", "Fecha", 140),
                ("author", "Autor", 190),
                ("reference", "Relacionado con", 190),
                ("content", "Nota", 420),
                ("deleted", "Registro", 90),
            )
            self.note_tree, note_container = self._tree(notes_page, note_columns)
            note_container.pack(fill="both", expand=True)
            ttk.Button(
                notes_page,
                text="Agregar nota",
                style="Primary.TButton",
                command=self._create_internal_note,
            ).pack(anchor="w", pady=(10, 0))
            ttk.Button(
                notes_page,
                text="Eliminar / restaurar nota",
                style="Danger.TButton",
                command=self._delete_selected_note,
            ).pack(anchor="w", pady=(6, 0))
            ttk.Button(
                notes_page,
                text="Ver adjuntos de nota",
                style="Secondary.TButton",
                command=self._show_note_attachments,
            ).pack(anchor="w", pady=(6, 0))
            self._build_knowledge_page(knowledge_page, admin=True)
            self.refresh_notes()
        else:
            self._build_knowledge_page(self.knowledge_tab, admin=False)

    def refresh_notes(self) -> None:
        try:
            rows = self.operations.list_notes(actor=self.user)
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudieron consultar notas internas")
            self._show_error("No se pudieron cargar las notas.", error)
            return
        self.notes = {row["id"]: row for row in rows}
        self._replace_tree_rows(
            self.note_tree,
            [
                (
                    row["id"],
                    (
                        _format_date(row["creado_en"]),
                        f'{row["autor_nombres"]} {row["autor_apellidos"]} '
                        f'(@{row["autor_usuario"]})',
                        row["numero_ticket"]
                        or (
                            f'{row["codigo_inventario"]} · {row["activo"]}'
                            if row["activo"]
                            else "General"
                        ),
                        row["contenido"].replace("\n", " ")[:180],
                        "Eliminado" if row["eliminado"] else "Activo",
                    ),
                    "deleted" if row["eliminado"] else "normal",
                )
                for row in rows
            ],
        )

    def _create_internal_note(self) -> None:
        try:
            assets = self.system.list_assets(actor=self.user)
        except (ValueError, PermissionError, psycopg.Error) as error:
            self._show_error("No se pudieron consultar los activos.", error)
            return
        dialog = self._dialog("Nueva nota interna", 620, 480)
        frame = ttk.Frame(dialog, padding=22)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Activo relacionado (opcional)").pack(anchor="w")
        asset_map: dict[str, int | None] = {"Nota general": None}
        asset_map.update({_asset_label(row): row["id"] for row in assets})
        asset = tk.StringVar(value="Nota general")
        ttk.Combobox(
            frame, textvariable=asset, values=list(asset_map), state="readonly"
        ).pack(fill="x", pady=(4, 12))
        ttk.Label(frame, text="Contenido").pack(anchor="w")
        content = tk.Text(frame, height=12, wrap="word", font=("Segoe UI", 10))
        content.pack(fill="both", expand=True, pady=(4, 12))
        paths: list[str] = []
        attachment_list = tk.Listbox(frame, height=3, exportselection=False)
        attachment_list.pack(fill="x", pady=(0, 7))

        def add_files() -> None:
            selected = filedialog.askopenfilenames(
                parent=dialog,
                title="Adjuntar archivos a la nota",
                filetypes=(("Archivos permitidos", "*.jpg *.jpeg *.png *.pdf *.txt *.docx *.xlsx"),),
            )
            for path in selected:
                if path not in paths:
                    paths.append(path)
                    attachment_list.insert("end", Path(path).name)

        ttk.Button(
            frame,
            text="Adjuntar archivo",
            command=add_files,
        ).pack(anchor="w", pady=(0, 8))

        def save() -> None:
            stored: list[dict] = []
            try:
                for path in paths:
                    stored.append(self.attachment_storage.save(path))
                self.operations.create_note(
                    actor=self.user,
                    content=content.get("1.0", "end"),
                    asset_id=asset_map.get(asset.get()),
                    attachments=stored,
                )
            except (OSError, ValueError, PermissionError, RuntimeError, psycopg.Error) as error:
                self._cleanup_attachments(stored)
                logger.exception("No se pudo guardar nota interna")
                self._show_error("No se pudo guardar la nota.", error, parent=dialog)
                return
            dialog.destroy()
            self.refresh_notes()

        ttk.Button(
            frame, text="Guardar nota", style="Primary.TButton", command=save
        ).pack(anchor="w")

    def _delete_selected_note(self) -> None:
        note = self._selected_record(self.note_tree, self.notes, "nota")
        if note is None:
            return
        self._toggle_record(
            entity="NOTA_INTERNA",
            record_id=note["id"],
            label=f"nota #{note['id']}",
            deleted=note["eliminado"],
            refresh=(self.refresh_notes,),
        )

    def _show_note_attachments(self) -> None:
        note = self._selected_record(self.note_tree, self.notes, "nota")
        if note is None:
            return
        try:
            attachments = self.operations.list_note_attachments(
                actor=self.user, note_id=note["id"]
            )
        except (ValueError, PermissionError, psycopg.Error) as error:
            self._show_error("No se pudieron consultar los adjuntos.", error)
            return
        self._show_stored_attachments(f'Adjuntos de nota #{note["id"]}', attachments)

    def _build_knowledge_page(self, parent: ttk.Frame, *, admin: bool) -> None:
        toolbar = ttk.Frame(parent)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Label(
            toolbar, text="Base de conocimiento", font=("Segoe UI", 16, "bold")
        ).pack(side="left")
        ttk.Button(toolbar, text="Actualizar", command=self.refresh_articles).pack(
            side="right"
        )
        columns = (
            ("title", "Artículo", 250),
            ("category", "Categoría", 145),
            ("summary", "Resumen", 330),
            ("author", "Autor", 170),
            ("published", "Publicado", 90),
            ("deleted", "Registro", 90),
        )
        self.article_tree, container = self._tree(parent, columns)
        container.pack(fill="both", expand=True)
        footer = ttk.Frame(parent)
        footer.pack(fill="x", pady=(10, 0))
        ttk.Button(
            footer,
            text="Leer artículo",
            style="Secondary.TButton",
            command=self._read_article,
        ).pack(side="left")
        ttk.Button(
            footer,
            text="Ver adjuntos",
            style="Secondary.TButton",
            command=self._show_article_attachments,
        ).pack(side="left", padx=8)
        if admin:
            ttk.Button(
                footer,
                text="Crear artículo",
                style="Primary.TButton",
                command=self._create_article,
            ).pack(side="left", padx=8)
            ttk.Button(
                footer,
                text="Eliminar / restaurar artículo",
                style="Danger.TButton",
                command=self._delete_selected_article,
            ).pack(side="left")
        self.articles: dict[int, SystemRow] = {}
        self.refresh_articles()

    def refresh_articles(self) -> None:
        try:
            rows = self.operations.list_articles(actor=self.user)
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudo consultar la base de conocimiento")
            self._show_error("No se pudieron cargar los artículos.", error)
            return
        self.articles = {row["id"]: row for row in rows}
        self._replace_tree_rows(
            self.article_tree,
            [
                (
                    row["id"],
                    (
                        row["titulo"],
                        row["categoria"] or "General",
                        row["resumen"] or row["contenido"][:120].replace("\n", " "),
                        f'{row["autor_nombres"]} {row["autor_apellidos"]}',
                        "Sí" if row["publicado"] else "Borrador",
                        "Eliminado" if row["eliminado"] else "Activo",
                    ),
                    "deleted" if row["eliminado"] else "normal",
                )
                for row in rows
            ],
        )

    def _read_article(self) -> None:
        article = self._selected_record(self.article_tree, self.articles, "artículo")
        if article is None:
            return
        dialog = self._dialog(article["titulo"], 720, 600)
        frame = ttk.Frame(dialog, padding=24)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame, text=article["titulo"], font=("Segoe UI", 17, "bold")
        ).pack(anchor="w")
        ttk.Label(
            frame,
            text=f'{article["categoria"] or "General"} · '
            f'{article["autor_nombres"]} {article["autor_apellidos"]} · '
            f'{_format_date(article["actualizado_en"])}',
            foreground=MUTED,
        ).pack(anchor="w", pady=(5, 14))
        if article["resumen"]:
            ttk.Label(
                frame,
                text=article["resumen"],
                wraplength=640,
                font=("Segoe UI", 10, "italic"),
            ).pack(anchor="w", pady=(0, 10))
        content = tk.Text(frame, wrap="word", font=("Segoe UI", 10), padx=10, pady=10)
        content.pack(fill="both", expand=True)
        content.insert("1.0", article["contenido"])
        content.configure(state="disabled")

    def _create_article(self) -> None:
        dialog = self._dialog("Nuevo artículo de conocimiento", 660, 650)
        frame = ttk.Frame(dialog, padding=22)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        title, category, summary = tk.StringVar(), tk.StringVar(), tk.StringVar()
        for row, label, variable in (
            (0, "Título", title),
            (1, "Categoría", category),
            (2, "Resumen", summary),
        ):
            self._form_label(frame, label, row)
            ttk.Entry(frame, textvariable=variable).grid(
                row=row, column=1, sticky="ew", pady=6
            )
        self._form_label(frame, "Contenido", 3)
        content = tk.Text(frame, height=15, wrap="word", font=("Segoe UI", 10))
        content.grid(row=3, column=1, sticky="nsew", pady=6)
        frame.rowconfigure(3, weight=1)
        published = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            frame, text="Publicar para consulta", variable=published
        ).grid(row=4, column=1, sticky="w", pady=7)
        attachment_paths: list[str] = []
        attachment_list = tk.Listbox(frame, height=3, exportselection=False)
        attachment_list.grid(row=5, column=1, sticky="ew", pady=5)

        def add_files() -> None:
            selected = filedialog.askopenfilenames(
                parent=dialog,
                title="Adjuntar archivos al artículo",
                filetypes=(("Archivos permitidos", "*.jpg *.jpeg *.png *.pdf *.txt *.docx *.xlsx"),),
            )
            for path in selected:
                if path not in attachment_paths:
                    attachment_paths.append(path)
                    attachment_list.insert("end", Path(path).name)
        ttk.Button(
            frame, text="Adjuntar archivo", command=add_files
        ).grid(row=6, column=1, sticky="w")

        def save() -> None:
            stored: list[dict] = []
            try:
                for path in attachment_paths:
                    stored.append(self.attachment_storage.save(path))
                self.operations.create_article(
                    actor=self.user,
                    title=title.get(),
                    summary=summary.get(),
                    content=content.get("1.0", "end"),
                    category=category.get(),
                    published=published.get(),
                    attachments=stored,
                )
            except (OSError, ValueError, PermissionError, RuntimeError, psycopg.Error) as error:
                self._cleanup_attachments(stored)
                logger.exception("No se pudo guardar artículo")
                self._show_error("No se pudo guardar el artículo.", error, parent=dialog)
                return
            dialog.destroy()
            self.refresh_articles()

        ttk.Button(
            frame, text="Guardar artículo", style="Primary.TButton", command=save
        ).grid(row=7, column=1, sticky="w", pady=(10, 0))

    def _delete_selected_article(self) -> None:
        article = self._selected_record(
            self.article_tree, self.articles, "artículo"
        )
        if article is None:
            return
        self._toggle_record(
            entity="ARTICULO_CONOCIMIENTO",
            record_id=article["id"],
            label=article["titulo"],
            deleted=article["eliminado"],
            refresh=(self.refresh_articles,),
        )

    def _show_article_attachments(self) -> None:
        article = self._selected_record(
            self.article_tree, self.articles, "artículo"
        )
        if article is None:
            return
        try:
            attachments = self.operations.list_article_attachments(
                actor=self.user, article_id=article["id"]
            )
        except (ValueError, PermissionError, psycopg.Error) as error:
            self._show_error("No se pudieron consultar los adjuntos.", error)
            return
        self._show_stored_attachments(
            f'Adjuntos · {article["titulo"]}', attachments
        )

    def _show_stored_attachments(
        self, title: str, attachments: list[SystemRow]
    ) -> None:
        if not attachments:
            messagebox.showinfo(
                "Sin archivos", "No hay archivos adjuntos.", parent=self.root
            )
            return
        dialog = self._dialog(title, 650, 360)
        columns = (("name", "Archivo", 390), ("size", "Tamaño", 120))
        tree, container = self._tree(dialog, columns)
        container.pack(fill="both", expand=True, padx=15, pady=14)
        indexed = {row["id"]: row for row in attachments}
        self._replace_tree_rows(
            tree,
            [
                (
                    row["id"],
                    (
                        row["nombre_original"],
                        f'{row["tamano_bytes"] / 1024:.1f} KB',
                    ),
                    "normal",
                )
                for row in attachments
            ],
        )

        def open_selected() -> None:
            selected = tree.selection()
            if not selected:
                messagebox.showinfo(
                    "Selecciona un archivo",
                    "Elige un archivo de la lista.",
                    parent=dialog,
                )
                return
            try:
                path = self.attachment_storage.open(
                    indexed[int(selected[0])]["clave_almacenamiento"]
                )
                os.startfile(str(path))
            except (OSError, ValueError) as error:
                self._show_error("No se pudo abrir el archivo.", error, parent=dialog)

        ttk.Button(
            dialog,
            text="Abrir seleccionado",
            style="Primary.TButton",
            command=open_selected,
        ).pack(anchor="w", padx=15, pady=(0, 13))

    def _build_reports(self) -> None:
        toolbar = ttk.Frame(self.reports_tab)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Label(
            toolbar, text="Reportes y analítica", font=("Segoe UI", 17, "bold")
        ).pack(side="left")
        ttk.Button(toolbar, text="Actualizar", command=self.refresh_reports).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(
            toolbar,
            text="Exportar vista a CSV",
            style="Primary.TButton",
            command=self._export_current_report_csv,
        ).pack(side="right")
        self.report_notebook = ttk.Notebook(self.reports_tab)
        self.report_notebook.pack(fill="both", expand=True)
        self.report_views: list[tuple[str, ttk.Treeview, tuple[str, ...]]] = []
        specifications = (
            (
                "Métricas mensuales",
                (
                    ("month", "Mes", 120),
                    ("created", "Creados", 100),
                    ("resolved", "Resueltos", 110),
                    ("closed", "Cerrados", 100),
                    ("average", "Promedio resolución (h)", 190),
                ),
                ("mes", "tickets_creados", "tickets_resueltos", "tickets_cerrados", "horas_promedio_resolucion"),
            ),
            (
                "Fallas recurrentes",
                (
                    ("department", "Departamento", 150),
                    ("category", "Categoría", 160),
                    ("type", "Tipo de falla", 230),
                    ("count", "Casos", 90),
                    ("first", "Primera", 140),
                    ("last", "Última", 140),
                ),
                ("departamento", "categoria_falla", "tipo_falla", "cantidad_tickets", "primera_ocurrencia", "ultima_ocurrencia"),
            ),
            (
                "Salud del inventario",
                (
                    ("category", "Categoría", 240),
                    ("total", "Registrados", 120),
                    ("operational", "Operativos", 120),
                    ("maintenance", "En mantenimiento", 160),
                    ("down", "Fuera de servicio", 160),
                ),
                ("categoria", "activos_registrados", "operativos", "en_mantenimiento", "fuera_de_servicio"),
            ),
        )
        for title, columns, keys in specifications:
            page = ttk.Frame(self.report_notebook, padding=12)
            self.report_notebook.add(page, text=title)
            tree, container = self._tree(page, columns)
            container.pack(fill="both", expand=True)
            self.report_views.append((title, tree, keys))
        self.report_rows: dict[str, list[SystemRow]] = {}
        self.refresh_reports()

    def refresh_reports(self) -> None:
        try:
            self.report_rows = {
                "Métricas mensuales": self.operations.monthly_metrics(actor=self.user),
                "Fallas recurrentes": self.operations.recurrent_failures(actor=self.user),
                "Salud del inventario": self.operations.asset_health(actor=self.user),
            }
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudieron cargar los reportes")
            self._show_error("No se pudieron cargar los reportes.", error)
            return
        for title, tree, keys in self.report_views:
            rows = self.report_rows[title]
            self._replace_tree_rows(
                tree,
                [
                    (
                        index,
                        tuple(_report_value(row.get(key)) for key in keys),
                        "normal",
                    )
                    for index, row in enumerate(rows, start=1)
                ],
            )

    def _export_current_report_csv(self) -> None:
        if not self.report_views:
            return
        title, _tree, keys = self.report_views[self.report_notebook.index("current")]
        rows = self.report_rows.get(title, [])
        if not rows:
            messagebox.showinfo(
                "Sin datos", "La vista seleccionada no contiene filas.", parent=self.root
            )
            return
        destination = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportar reporte tabular",
            defaultextension=".csv",
            initialfile=f"TransVel_{_safe_filename(title)}.csv",
            filetypes=(("Archivo CSV", "*.csv"),),
        )
        if not destination:
            return
        path = Path(destination)
        try:
            with path.open("w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file, delimiter=";")
                writer.writerow(keys)
                for row in rows:
                    writer.writerow([_report_value(row.get(key)) for key in keys])
            stored = self.attachment_storage.save(path)
            try:
                self.operations.record_export(
                    actor=self.user,
                    report_type="METRICAS",
                    report_format="CSV",
                    file_info=stored,
                    filters={"vista": title, "filas": len(rows)},
                )
            except (ValueError, PermissionError, RuntimeError, psycopg.Error):
                self.attachment_storage.remove(stored)
                raise
        except (OSError, ValueError, PermissionError, RuntimeError, psycopg.Error) as error:
            logger.exception("No se pudo registrar exportación CSV")
            self._show_error("No se pudo exportar la vista.", error)
            return
        messagebox.showinfo(
            "Reporte exportado",
            f"Archivo CSV guardado en:\n{path}",
            parent=self.root,
        )

    def _cleanup_attachments(self, attachments: list[dict]) -> None:
        for attachment in attachments:
            try:
                self.attachment_storage.remove(attachment)
            except OSError as error:
                logger.error("No se pudo limpiar adjunto %s: %s", attachment, error)

    def _delete_selected_asset(self) -> None:
        asset = self._selected_record(self.asset_tree, self.assets, "activo")
        if asset is None:
            return
        self._toggle_record(
            entity="ACTIVO",
            record_id=asset["id"],
            label=asset["codigo_inventario"],
            deleted=asset["eliminado"],
            refresh=(self.refresh_assets, self.refresh_dashboard),
        )

    def _show_asset_history(self) -> None:
        asset = self._selected_record(self.asset_tree, self.assets, "activo")
        if asset is None:
            return
        try:
            history = self.operations.list_asset_history(
                actor=self.user, asset_id=asset["id"]
            )
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudo consultar la historia del activo")
            self._show_error("No se pudo consultar la historia del activo.", error)
            return
        dialog = self._dialog(
            f'Historia clínica · {asset["codigo_inventario"]}', 760, 470
        )
        columns = (
            ("date", "Fecha", 140),
            ("type", "Tipo", 125),
            ("summary", "Intervención", 280),
            ("author", "Registrado por", 200),
        )
        tree, container = self._tree(dialog, columns)
        container.pack(fill="both", expand=True, padx=15, pady=15)
        self._replace_tree_rows(
            tree,
            [
                (
                    row["id"],
                    (
                        _format_date(row["ocurrido_en"]),
                        row["tipo_evento"],
                        row["resumen"],
                        f'{row["autor_nombres"]} {row["autor_apellidos"]} '
                        f'(@{row["autor_usuario"]}, {row["autor_rol"]})',
                    ),
                    "normal",
                )
                for row in history
            ],
        )
        if not history:
            ttk.Label(
                dialog,
                text="Todavía no hay intervenciones vinculadas con este activo.",
                foreground=MUTED,
            ).pack(anchor="w", padx=17, pady=(0, 15))

    def _delete_selected_user(self) -> None:
        account = self._selected_record(self.user_tree, self.users, "cuenta")
        if account is None:
            return
        if account["id"] == self.user.id and not account["eliminado"]:
            messagebox.showerror(
                "Acción no permitida",
                "No puedes desactivar tu propia cuenta desde esta sesión.",
                parent=self.root,
            )
            return
        self._toggle_record(
            entity="USUARIO",
            record_id=account["id"],
            label=account["nombre_usuario"],
            deleted=account["eliminado"],
            refresh=(self.refresh_users,),
        )

    def _toggle_record(
        self,
        *,
        entity: str,
        record_id: int,
        label: str,
        deleted: bool,
        refresh: tuple[Callable[[], None], ...],
    ) -> None:
        action = "restaurar" if deleted else "eliminar"
        if not messagebox.askyesno(
            "Confirmar acción",
            f"¿Deseas {action} {label}? La acción quedará en la auditoría.",
            parent=self.root,
        ):
            return
        reason = simpledialog.askstring(
            "Motivo", "Indica el motivo:", parent=self.root
        )
        if not reason or not reason.strip():
            return
        try:
            self.system.delete_record(
                actor=self.user,
                entity=entity,
                record_id=record_id,
                reason=reason,
                restore=deleted,
            )
        except (ValueError, PermissionError, psycopg.Error) as error:
            logger.exception("No se pudo eliminar/restaurar un registro")
            self._show_error("No se pudo completar la acción.", error)
            return
        for callback in refresh:
            callback()

    def _refresh_request_assets_if_present(self) -> None:
        if hasattr(self, "asset_combo"):
            self._refresh_request_assets()

    @staticmethod
    def _form_label(parent: ttk.Frame, label: str, row: int) -> None:
        ttk.Label(parent, text=label).grid(
            row=row, column=0, sticky="w", padx=(0, 14), pady=6
        )

    @staticmethod
    def _tree(
        parent: ttk.Frame,
        columns: tuple[tuple[str, str, int], ...],
    ) -> tuple[ttk.Treeview, ttk.Frame]:
        container = ttk.Frame(parent)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(0, weight=1)
        identifiers = [column[0] for column in columns]
        tree = ttk.Treeview(container, columns=identifiers, show="headings", height=14)
        for key, title, width in columns:
            tree.heading(key, text=title)
            tree.column(key, width=width, minwidth=70, anchor="w", stretch=True)
        tree.tag_configure("deleted", foreground="#9C5C56")
        vertical = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
        horizontal = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        return tree, container

    @staticmethod
    def _replace_tree_rows(
        tree: ttk.Treeview, rows: list[tuple[int, tuple[str, ...], str]]
    ) -> None:
        tree.delete(*tree.get_children())
        for record_id, values, tag in rows:
            tree.insert("", "end", iid=str(record_id), values=values, tags=(tag,))

    def _selected_record(
        self,
        tree: ttk.Treeview,
        records: dict[int, SystemRow],
        label: str,
    ) -> SystemRow | None:
        selection = tree.selection()
        if not selection:
            messagebox.showinfo(
                "Selecciona un registro",
                f"Selecciona una {label} de la lista.",
                parent=self.root,
            )
            return None
        return records.get(int(selection[0]))

    def _dialog(self, title: str, width: int, height: int) -> tk.Toplevel:
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.configure(bg=BACKGROUND)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry(f"{width}x{height}")
        dialog.minsize(width - 30, height - 50)
        dialog.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - width) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - height) // 2
        dialog.geometry(f"{width}x{height}+{max(x, 0)}+{max(y, 0)}")
        return dialog

    @staticmethod
    def _show_error(
        title: str, error: Exception, *, parent: tk.Misc | None = None
    ) -> None:
        detail = str(error).strip()
        if len(detail) > 400:
            detail = detail[:397] + "..."
        messagebox.showerror(title, detail or "Error inesperado.", parent=parent)


def _asset_label(row: SystemRow) -> str:
    if "activo_id" in row and row["activo_id"] is None:
        return "Solicitud general (sin activo)"
    if "codigo_inventario" not in row:
        return "Solicitud general (sin activo)"
    serial = f' · {row["numero_serie"]}' if row.get("numero_serie") else ""
    return f'{row["codigo_inventario"]} — {row["nombre"]}{serial}'


def _format_date(value) -> str:
    if value is None:
        return "—"
    return value.strftime("%d/%m/%Y %H:%M")


def _format_day(value) -> str:
    if value is None:
        return "—"
    return value.strftime("%d/%m/%Y")


def _report_value(value) -> str:
    if value is None:
        return "—"
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d %H:%M")
    return str(value)


def _safe_filename(value: str) -> str:
    return "".join(character if character.isalnum() or character in "_-" else "_" for character in value)


def _remove_list_item(widget: tk.Listbox, items: list[tuple[str, str]]) -> None:
    selection = widget.curselection()
    if not selection:
        return
    index = selection[0]
    widget.delete(index)
    del items[index]
