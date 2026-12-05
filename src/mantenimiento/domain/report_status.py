"""Estados admitidos por el catalogo definido en PostgreSQL."""

from enum import Enum


class ReportStatus(str, Enum):
    """Valores estables almacenados en estados_reporte.codigo."""

    PENDIENTE = "PENDIENTE"
    EN_REVISION = "EN_REVISION"
    REPARADO = "REPARADO"
    ENTREGADO = "ENTREGADO"

