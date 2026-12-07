"""Consulta de la bitácora de auditoría (solo lectura; Administrador y Auditor)."""
from datetime import datetime, time, timedelta
from datetime import timezone as zona_utc

import django_filters
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ReadOnlyModelViewSet

from api.serializers.auditoria import BitacoraDetalleSerializer, BitacoraListaSerializer
from apps.audit.models import BitacoraSistema
from core.permissions import CanViewAudit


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
    desde / hasta: fechas YYYY-MM-DD, inclusivas, en la zona horaria del sistema.
    texto: busca en tabla, id de registro, descripción y usuario.
    """

    usuario = django_filters.CharFilter(method="filtrar_usuario")
    tabla = django_filters.CharFilter(field_name="tabla")
    accion = django_filters.ChoiceFilter(field_name="accion", choices=BitacoraSistema.Accion.choices)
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


class BitacoraViewSet(ReadOnlyModelViewSet):
    """GET /api/auditoria/ (paginado), /api/auditoria/{id}/ y /api/auditoria/opciones/."""

    queryset = BitacoraSistema.objects.all().order_by("-fecha", "-id_bitacora")
    permission_classes = [IsAuthenticated, CanViewAudit]
    filterset_class = BitacoraFilter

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
        })
