"""Valores estables de prioridad y estado de ticket."""

from enum import Enum


class TicketStatus(str, Enum):
    ABIERTO = "ABIERTO"
    ASIGNADO = "ASIGNADO"
    EN_PROCESO = "EN_PROCESO"
    ESPERA_REPUESTO = "ESPERA_REPUESTO"
    ESPERA_TERCEROS = "ESPERA_TERCEROS"
    RESUELTO = "RESUELTO"
    CERRADO = "CERRADO"


class TicketPriority(str, Enum):
    BAJA = "BAJA"
    MEDIA = "MEDIA"
    ALTA = "ALTA"
    CRITICA = "CRITICA"


STATUS_LABELS = {
    TicketStatus.ABIERTO.value: "Abierto",
    TicketStatus.ASIGNADO.value: "Asignado",
    TicketStatus.EN_PROCESO.value: "En proceso",
    TicketStatus.ESPERA_REPUESTO.value: "En espera de repuesto",
    TicketStatus.ESPERA_TERCEROS.value: "En espera de terceros",
    TicketStatus.RESUELTO.value: "Resuelto",
    TicketStatus.CERRADO.value: "Cerrado",
}

PRIORITY_LABELS = {
    TicketPriority.BAJA.value: "Baja",
    TicketPriority.MEDIA.value: "Media",
    TicketPriority.ALTA.value: "Alta",
    TicketPriority.CRITICA.value: "Crítica",
}

