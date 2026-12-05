"""Generacion de informe PDF formal de un caso correctivo."""

from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

import psycopg
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from mantenimiento.domain.auth import AuthenticatedUser
from mantenimiento.repositories.operations_repository import OperationsRepository
from mantenimiento.services.attachment_storage import AttachmentStorage

NAVY = colors.HexColor("#0F2942")
GREEN = colors.HexColor("#198754")
PALE_GREEN = colors.HexColor("#EAF5EE")


class ReportExporter:
    """Escribe el PDF y conserva una copia auditable en el almacenamiento local."""

    def __init__(
        self,
        repository: OperationsRepository,
        storage: AttachmentStorage,
    ) -> None:
        self._repository = repository
        self._storage = storage

    def export_correction(
        self,
        *,
        actor: AuthenticatedUser,
        correction: dict,
        attachments: list[dict],
        destination: str | Path,
    ) -> Path:
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        styles = getSampleStyleSheet()
        styles.add(
            ParagraphStyle(
                name="TransVelTitle",
                parent=styles["Title"],
                fontName="Helvetica-Bold",
                fontSize=16,
                leading=20,
                textColor=NAVY,
                alignment=TA_CENTER,
                spaceAfter=5 * mm,
            )
        )
        styles.add(
            ParagraphStyle(
                name="SectionHeading",
                parent=styles["Heading2"],
                textColor=NAVY,
                fontSize=11,
                leading=14,
                spaceBefore=5 * mm,
                spaceAfter=2 * mm,
            )
        )
        styles.add(ParagraphStyle(name="BodySmall", parent=styles["BodyText"], fontSize=9))

        document = SimpleDocTemplate(
            str(path),
            pagesize=A4,
            rightMargin=20 * mm,
            leftMargin=20 * mm,
            topMargin=22 * mm,
            bottomMargin=20 * mm,
            title=f'Caso correctivo {correction["numero_caso"]}',
            author="Sistema TransVel",
        )
        story = [
            Paragraph(
                "TRANSVEL C.A. · DEPARTAMENTO DE SISTEMAS",
                styles["TransVelTitle"],
            ),
            Paragraph(
                f"REPORTE FORMAL DE INTERVENCIÓN · {escape(correction['numero_caso'])}",
                styles["Heading2"],
            ),
            Spacer(1, 4 * mm),
        ]
        details = [
            ("Tipo de caso", correction["tipo_nombre"]),
            ("Estado", correction["estado_codigo"]),
            ("Fecha de intervención", _format_date(correction["intervenido_en"])),
            ("Activo", f'{correction["codigo_inventario"]} · {correction["activo"]}'),
            ("Usuario involucrado", correction["usuario_involucrado"]),
            ("Título", correction["titulo"]),
        ]
        story.append(_table(details))
        story.append(Paragraph("Descripción del caso", styles["SectionHeading"]))
        story.append(_paragraph(correction["descripcion"], styles["BodyText"]))
        story.append(Paragraph("Acción aplicada", styles["SectionHeading"]))
        story.append(
            _paragraph(correction.get("accion_aplicada") or "No registrada.", styles["BodyText"])
        )
        story.append(Paragraph("Resultado", styles["SectionHeading"]))
        story.append(
            _paragraph(correction.get("resultado") or "No registrado.", styles["BodyText"])
        )
        story.append(Paragraph("Evidencias adjuntas", styles["SectionHeading"]))
        if attachments:
            story.append(
                _table(
                    [
                        (f'{row["etapa_evidencia"]}', row["nombre_original"])
                        for row in attachments
                    ]
                )
            )
        else:
            story.append(_paragraph("No se adjuntaron evidencias.", styles["BodyText"]))
        story.extend(
            [
                Spacer(1, 8 * mm),
                Paragraph(
                    "Registrado por: "
                    f"{escape(actor.first_name)} {escape(actor.last_name)} "
                    f"(@{escape(actor.username)}, cédula {escape(actor.cedula)}, "
                    "Administrador)",
                    styles["BodySmall"],
                ),
                Paragraph(
                    f"Generado el {_format_date(datetime.now().astimezone())}",
                    styles["BodySmall"],
                ),
            ]
        )
        document.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
        stored = self._storage.save(path)
        try:
            self._repository.record_export(
                actor=actor,
                report_type="CORRECCIONES",
                report_format="PDF",
                file_info=stored,
                filters={"correction_id": correction["id"]},
            )
        except (OSError, RuntimeError, ValueError, psycopg.Error):
            self._storage.remove(stored)
            raise
        return path


def _table(rows: list[tuple[str, str]]) -> Table:
    data = [
        [
            Paragraph(f"<b>{escape(label)}</b>", getSampleStyleSheet()["BodyText"]),
            Paragraph(escape(str(value)), getSampleStyleSheet()["BodyText"]),
        ]
        for label, value in rows
    ]
    table = Table(data, colWidths=[43 * mm, 117 * mm], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), PALE_GREEN),
                ("TEXTCOLOR", (0, 0), (0, -1), NAVY),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D7E1E8")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def _paragraph(value: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)


def _format_date(value) -> str:
    if value is None:
        return "—"
    return value.strftime("%d/%m/%Y %H:%M")


def _draw_footer(canvas, document) -> None:
    canvas.saveState()
    canvas.setStrokeColor(GREEN)
    canvas.setLineWidth(1)
    canvas.line(20 * mm, 15 * mm, A4[0] - 20 * mm, 15 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(NAVY)
    canvas.drawString(20 * mm, 10 * mm, "Documento interno · TransVel C.A.")
    canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Página {document.page}")
    canvas.restoreState()
