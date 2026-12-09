"""Consulta y exportación de la bitácora de auditoría (solo lectura; Administrador y Auditor)."""
from datetime import datetime, time, timedelta
from datetime import timezone as zona_utc

import django_filters
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ReadOnlyModelViewSet

from api.exportacion import DocumentoExportacion, normalizar_formato, respuesta_exportacion, usuario_exportador
from api.serializers.auditoria import BitacoraDetalleSerializer, BitacoraListaSerializer
from apps.audit.models import BitacoraSistema
from apps.audit.registro import ROLES_POR_PRIORIDAD, registrar_exportacion
from core.permissions import CanViewAudit

# Máximo de filas por exportación; si hay más, el archivo indica que se truncó.
LIMITE_FILAS_EXPORTACION = 5000

# ?ordering= admite solo estos campos (con "-" para descendente).
CAMPOS_DE_ORDEN = {
    "fecha": "fecha",
    "usuario": "usuario_nombre",
    "usuario_nombre": "usuario_nombre",
    "rol": "rol",
    "accion": "accion",
    "modulo": "modulo",
}
ORDEN_POR_DEFECTO = ["-fecha", "-id_bitacora"]


def orden_de(parametro):
    """Traduce ?ordering= a campos de la lista blanca; ignora los demás."""
    orden = []
    for termino in (parametro or "").split(","):
        termino = termino.strip()
        descendente = termino.startswith("-")
        campo = CAMPOS_DE_ORDEN.get(termino.lstrip("-"))
        if campo and campo not in {c.lstrip("-") for c in orden}:
            orden.append(f"-{campo}" if descendente else campo)
    if not orden:
        return list(ORDEN_POR_DEFECTO)
    # Desempate estable para la paginación.
    return orden + ["-id_bitacora"]


def _inicio_del_dia(dia):
    """00:00 del día en la zona horaria del sistema (TIME_ZONE), expresado en UTC.

    Lanza OverflowError si ese instante no es representable en UTC (por
    ejemplo 0001-01-01 en una zona al este de UTC).
    """
    inicio = timezone.make_aware(datetime.combine(dia, time.min), timezone.get_default_timezone())
    return inicio.astimezone(zona_utc.utc)


class BitacoraFilter(django_filters.FilterSet):
    """Filtros de /api/auditoria/.

    usuario: id numérico o texto (username guardado en la fila).
    rol: rol principal del usuario al momento del evento.
    modulo: módulo funcional (autenticacion, empresas, ...).
    desde / hasta: fechas YYYY-MM-DD, inclusivas, en la zona horaria del sistema.
    texto: busca en tabla, id de registro, descripción y usuario.
    """

    usuario = django_filters.CharFilter(method="filtrar_usuario")
    tabla = django_filters.CharFilter(field_name="tabla")
    accion = django_filters.ChoiceFilter(field_name="accion", choices=BitacoraSistema.Accion.choices)
    rol = django_filters.CharFilter(field_name="rol")
    modulo = django_filters.ChoiceFilter(field_name="modulo", choices=BitacoraSistema.Modulo.choices)
    origen = django_filters.ChoiceFilter(field_name="origen", choices=BitacoraSistema.Origen.choices)
    registro = django_filters.CharFilter(field_name="id_registro")
    desde = django_filters.DateFilter(method="filtrar_desde")
    hasta = django_filters.DateFilter(method="filtrar_hasta")
    texto = django_filters.CharFilter(method="filtrar_texto")

    class Meta:
        model = BitacoraSistema
        fields = []

    # Rangos sobre la columna (sin convertirla a fecha) para que use el índice.
    # Si el límite desborda, cae fuera de lo representable: no se aplica.
    def filtrar_desde(self, queryset, name, value):
        try:
            limite = _inicio_del_dia(value)
        except OverflowError:
            return queryset
        return queryset.filter(fecha__gte=limite)

    def filtrar_hasta(self, queryset, name, value):
        try:
            limite = _inicio_del_dia(value + timedelta(days=1))
        except OverflowError:
            return queryset
        return queryset.filter(fecha__lt=limite)

    def filtrar_usuario(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        # isdecimal y no isdigit: '²' es dígito pero int('²') falla.
        if value.isdecimal():
            return queryset.filter(usuario_id=int(value))
        return queryset.filter(usuario_nombre__icontains=value)

    def filtrar_texto(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        return queryset.filter(
            Q(tabla__icontains=value)
            | Q(id_registro__icontains=value)
            | Q(descripcion__icontains=value)
            | Q(usuario_nombre__icontains=value)
        )


ETIQUETAS_FILTROS = {
    "usuario": "Usuario",
    "rol": "Rol",
    "accion": "Acción",
    "modulo": "Módulo",
    "tabla": "Tabla",
    "origen": "Origen",
    "registro": "ID de registro",
    "desde": "Desde",
    "hasta": "Hasta",
    "texto": "Búsqueda",
    "ordering": "Orden",
}

COLUMNAS_EXPORTACION = [
    "Fecha", "Usuario", "Rol", "Acción", "Módulo", "Tabla", "ID registro",
    "IP", "User agent", "Origen", "Descripción",
]


def _filtros_legibles(query_params):
    acciones = dict(BitacoraSistema.Accion.choices)
    modulos = dict(BitacoraSistema.Modulo.choices)
    origenes = dict(BitacoraSistema.Origen.choices)
    filtros = {}
    for parametro, etiqueta in ETIQUETAS_FILTROS.items():
        valor = (query_params.get(parametro) or "").strip()
        if not valor:
            continue
        if parametro == "accion":
            valor = acciones.get(valor, valor)
        elif parametro == "modulo":
            valor = modulos.get(valor, valor)
        elif parametro == "origen":
            valor = origenes.get(valor, valor)
        filtros[etiqueta] = valor
    return filtros


def _fila_exportacion(fila):
    return [
        timezone.localtime(fila.fecha).strftime("%d/%m/%Y %H:%M:%S"),
        fila.usuario_nombre or "Sistema",
        fila.rol,
        fila.get_accion_display(),
        fila.get_modulo_display(),
        fila.tabla,
        fila.id_registro,
        fila.ip or "",
        fila.user_agent,
        fila.get_origen_display(),
        fila.descripcion,
    ]


class BitacoraViewSet(ReadOnlyModelViewSet):
    """GET /api/auditoria/ (paginado), /api/auditoria/{id}/, /api/auditoria/opciones/
    y /api/auditoria/exportar/?formato=pdf|excel|csv (mismos filtros que el listado)."""

    queryset = BitacoraSistema.objects.all()
    permission_classes = [IsAuthenticated, CanViewAudit]
    filterset_class = BitacoraFilter

    def get_queryset(self):
        return super().get_queryset().order_by(*orden_de(self.request.query_params.get("ordering")))

    def get_serializer_class(self):
        if self.action == "retrieve":
            return BitacoraDetalleSerializer
        return BitacoraListaSerializer

    @action(detail=False, methods=["get"])
    def opciones(self, request):
        """Valores para los desplegables de filtros."""
        tablas = (
            BitacoraSistema.objects.order_by("tabla").values_list("tabla", flat=True).distinct()
        )
        return Response({
            "tablas": list(tablas),
            "acciones": [{"valor": v, "etiqueta": e} for v, e in BitacoraSistema.Accion.choices],
            "origenes": [{"valor": v, "etiqueta": e} for v, e in BitacoraSistema.Origen.choices],
            "roles": [{"valor": r, "etiqueta": r} for r in ROLES_POR_PRIORIDAD],
            "modulos": [{"valor": v, "etiqueta": e} for v, e in BitacoraSistema.Modulo.choices],
            "ordenamientos": sorted(set(CAMPOS_DE_ORDEN) - {"usuario_nombre"}),
        })

    @action(detail=False, methods=["get"])
    def exportar(self, request):
        """Exporta la bitácora filtrada (hasta LIMITE_FILAS_EXPORTACION filas)."""
        formato = normalizar_formato(request.query_params.get("formato"), por_defecto="")
        if formato is None:
            return Response({"error": "Formato no soportado. Use 'pdf', 'excel' o 'csv'."},
                            status=status.HTTP_400_BAD_REQUEST)

        queryset = self.filter_queryset(self.get_queryset())
        total = queryset.count()
        filas = [_fila_exportacion(fila) for fila in queryset[:LIMITE_FILAS_EXPORTACION]]
        filtros = _filtros_legibles(request.query_params)
        documento = DocumentoExportacion(
            titulo="Bitácora de auditoría",
            nombre_base="bitacora_auditoria",
            columnas=COLUMNAS_EXPORTACION,
            filas=filas,
            usuario=usuario_exportador(request.user),
            filtros=filtros,
            total=total,
            truncado=total > LIMITE_FILAS_EXPORTACION,
            titulo_hoja="Bitácora",
        )
        respuesta = respuesta_exportacion(documento, formato)
        registrar_exportacion(
            request, BitacoraSistema._meta.db_table, formato, filtros, total,
            f"Exportación de la bitácora en {formato.upper()} ({len(filas)} de {total} registros).",
        )
        return respuesta
