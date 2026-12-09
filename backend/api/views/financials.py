import logging

from rest_framework import serializers
from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.financials.models import (
    Empresa,
    SectorEmpresa,
    ReporteFinanciero
)

from api.serializers.financials import (
    EmpresaSerializer,
    SectorEmpresaSerializer,
    ReporteFinancieroSerializer,
    validar_gestion,
    validar_trimestre,
)

from pathlib import Path, PurePosixPath, PureWindowsPath

from django.conf import settings
from django.http import FileResponse
from rest_framework import status
from rest_framework.filters import OrderingFilter
from django_filters.rest_framework import DjangoFilterBackend

from apps.audit.registro import registrar_consulta
from core.permissions import PermisoDatosFinancieros, tiene_rol
from services.ingestion.revision_humana import hallazgos_de_empresa
from services.ingestion import revision_humana
from services.ingestion.pipeline import FinancialPipeline

logger = logging.getLogger(__name__)


def ruta_pdf_segura(ruta):
    """Ruta del PDF si existe y está dentro de MEDIA_ROOT/pdfs; si no, None.

    `ruta_archivo` guarda la ruta absoluta de la máquina que descargó el PDF
    (en Windows, algo como C:/.../media/pdfs/NUT/2021/Q1/x.pdf). Se toma lo que sigue
    a la carpeta "pdfs" y se busca bajo el MEDIA_ROOT actual, así la base
    restaurada funciona con otro MEDIA_ROOT (p. ej. un volumen en /data/media).
    """
    if not ruta:
        return None
    base = (Path(settings.MEDIA_ROOT) / "pdfs").resolve()
    partes = PureWindowsPath(ruta).parts if "\\" in ruta else PurePosixPath(ruta).parts
    if "pdfs" in partes:
        indice = len(partes) - 1 - partes[::-1].index("pdfs")
        candidata = base.joinpath(*partes[indice + 1:]).resolve()
    else:
        candidata = Path(ruta).resolve()
    if not candidata.is_file() or base not in candidata.parents or candidata.suffix.lower() != ".pdf":
        return None
    return candidata

# Matriz de permisos (core/permissions.py): leer, cualquier autenticado;
# crear, editar, cambiar estado y disparar el pipeline, Administrador y
# Analista; borrar, solo Administrador.
PERMISOS_DATOS_FINANCIEROS = [IsAuthenticated, PermisoDatosFinancieros]


class SectorEmpresaViewSet(ModelViewSet):
    queryset = SectorEmpresa.objects.all()
    serializer_class = SectorEmpresaSerializer
    permission_classes = PERMISOS_DATOS_FINANCIEROS


class EmpresaViewSet(ModelViewSet):
    queryset = Empresa.objects.all()
    serializer_class = EmpresaSerializer
    permission_classes = PERMISOS_DATOS_FINANCIEROS
    filterset_fields = ['sector']
    search_fields = ['nombre', 'codigo_bbv', 'sigla']
    ordering_fields = ['nombre', 'codigo_bbv', 'created_at']

    def retrieve(self, request, *args, **kwargs):
        """Ficha de la empresa; queda registrada como CONSULTA en la bitácora."""
        empresa = self.get_object()
        datos = self.get_serializer(empresa).data
        registrar_consulta(request, Empresa._meta.db_table, empresa.pk, "empresas",
                           f"Consulta de la ficha de la empresa {empresa.codigo_bbv} - {empresa.nombre}.")
        return Response(datos)

    @action(detail=True, methods=["get"], url_path="hallazgos")
    def hallazgos(self, request, pk=None):
        """Hallazgos de la validación contable de la serie de la empresa."""
        return Response(hallazgos_de_empresa(self.get_object()))

    # POST: Administrador y Analista (descarga y procesamiento del pipeline).
    @action(
        detail=True,
        methods=["post"],
        url_path="actualizar-reportes"
    )
    def actualizar_reportes(self, request, pk=None):
        empresa = self.get_object()

        gestion = request.data.get("gestion")
        trimestre = request.data.get("trimestre")

        if gestion in (None, "") or trimestre in (None, ""):
            return Response(
                {
                    "error": "Debe proporcionar gestion y trimestre"
                },
                status=400
            )

        errores = {}
        try:
            gestion = validar_gestion(int(gestion))
        except (TypeError, ValueError):
            errores["gestion"] = ["La gestión debe ser un número entero."]
        except serializers.ValidationError as exc:
            errores["gestion"] = exc.detail
        try:
            trimestre = int(trimestre)
            validar_trimestre(trimestre)
        except (TypeError, ValueError):
            errores["trimestre"] = ["El trimestre debe ser un número entero."]
        except serializers.ValidationError as exc:
            errores["trimestre"] = exc.detail

        if errores:
            return Response(
                {"error": "Parámetros inválidos.", **errores},
                status=400
            )

        try:
            pipeline = FinancialPipeline(usuario=request.user)

            resultado = pipeline.procesar_reporte(
                empresa,
                gestion,
                trimestre
            )

            if resultado.get("success"):
                return Response(
                    {
                        "status": "Pipeline ejecutado correctamente",
                        "data": resultado
                    }
                )

            return Response(
                {
                    "status": "Error durante la ejecución",
                    "error": resultado.get("error")
                },
                status=500
            )

        except Exception:
            # El detalle queda en el log; al cliente no se le expone str(e).
            logger.exception("Error inesperado al actualizar los reportes de %s", empresa)
            return Response(
                {
                    "status": "Error inesperado",
                    "error": "No se pudo ejecutar el pipeline. Revise el registro del servidor."
                },
                status=500
            )


class ReporteFinancieroViewSet(ModelViewSet):
    # Sin DELETE: los reportes son la traza de la carga y de la revisión, y un
    # borrado rompería la auditoría. Para corregir uno se reprocesa o se rechaza.
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    queryset = ReporteFinanciero.objects.all().order_by('-created_at')
    serializer_class = ReporteFinancieroSerializer
    permission_classes = PERMISOS_DATOS_FINANCIEROS
    # ?ordering=-gestion,-trimestre (p. ej. el último periodo cargado de una empresa).
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ['empresa', 'gestion', 'trimestre', 'estado_procesamiento']
    ordering_fields = ['gestion', 'trimestre', 'created_at']

    def get_queryset(self):
        queryset = super().get_queryset()
        # ?sector=<id>: reportes de las empresas de ese sector (igual que la exportación).
        sector = self.request.query_params.get("sector")
        if sector not in (None, ""):
            try:
                queryset = queryset.filter(empresa__sector_id=int(sector))
            except (TypeError, ValueError):
                raise serializers.ValidationError(
                    {"sector": ["El parámetro 'sector' debe ser un número entero."]}
                )
        return queryset

    # ── Revisión humana (services.ingestion.revision_humana) ──────────────

    @action(detail=True, methods=["get"], url_path="pdf")
    def pdf(self, request, pk=None):
        """PDF original descargado de la BBV, para el visor de la revisión."""
        reporte = self.get_object()
        ruta = ruta_pdf_segura(reporte.ruta_archivo)
        if ruta is None:
            return Response({"detail": "El PDF de este reporte no está disponible."}, status=status.HTTP_404_NOT_FOUND)
        respuesta = FileResponse(open(ruta, "rb"), content_type="application/pdf")
        respuesta["Content-Disposition"] = f'inline; filename="{ruta.name}"'
        return respuesta

    @action(detail=True, methods=["get"], url_path="revision")
    def revision(self, request, pk=None):
        return Response(revision_humana.detalle_revision(self.get_object()))

    @action(detail=False, methods=["get"], url_path="pendientes_revision")
    def pendientes_revision(self, request):
        return Response(revision_humana.cola_de_revision())

    def _accion_revision(self, request, funcion, **argumentos):
        reporte = self.get_object()
        try:
            funcion(reporte, request.user, peticion=request, **argumentos)
        except revision_humana.ErrorRevision as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        reporte.refresh_from_db()
        return Response(revision_humana.detalle_revision(reporte))

    @action(detail=True, methods=["post"], url_path="revision/aceptar")
    def revision_aceptar(self, request, pk=None):
        return self._accion_revision(request, revision_humana.aceptar, comentario=request.data.get("comentario", ""))

    @action(detail=True, methods=["post"], url_path="revision/corregir")
    def revision_corregir(self, request, pk=None):
        totales = request.data.get("totales") or {}
        cuentas = request.data.get("cuentas") or []
        if not isinstance(totales, dict) or not isinstance(cuentas, list):
            return Response({"detail": "Formato inválido de totales o cuentas."}, status=status.HTTP_400_BAD_REQUEST)
        return self._accion_revision(
            request, revision_humana.corregir,
            totales=totales, cuentas=cuentas, comentario=request.data.get("comentario", ""),
        )

    @action(detail=True, methods=["post"], url_path="revision/aplicar_sugerencia")
    def revision_aplicar_sugerencia(self, request, pk=None):
        try:
            indice = int(request.data.get("indice", 0))
        except (TypeError, ValueError):
            return Response({"detail": "Índice de sugerencia inválido."}, status=status.HTTP_400_BAD_REQUEST)
        return self._accion_revision(
            request, revision_humana.aplicar_sugerencia,
            indice=indice, comentario=request.data.get("comentario", ""),
        )

    @action(detail=True, methods=["post"], url_path="revision/rechazar")
    def revision_rechazar(self, request, pk=None):
        return self._accion_revision(request, revision_humana.rechazar, motivo=request.data.get("motivo", ""))

    # ── Verificación por cuenta (asistente de carga, paso 3) ───────────────

    @action(detail=True, methods=["post"], url_path="revision/decision")
    def revision_decision(self, request, pk=None):
        """Confirmar, editar, aplicar el signo sugerido, descartar o agregar una
        cuenta (o un total). El periodo no se aprueba: el progreso queda guardado."""
        datos = request.data if isinstance(request.data, dict) else {}
        argumentos = {
            clave: datos.get(clave)
            for clave in ("id_cuenta", "ids_cuenta", "campo", "valor", "codigo", "nombre", "indice")
            if clave in datos
        }
        return self._accion_revision(
            request, revision_humana.decidir, decision=str(datos.get("accion", "")).upper(), **argumentos,
        )

    @action(detail=True, methods=["post"], url_path="revision/aprobar")
    def revision_aprobar(self, request, pk=None):
        """Aprobar periodo: 400 si la ecuación no cuadra o quedan cuentas sin resolver."""
        return self._accion_revision(request, revision_humana.aprobar, comentario=request.data.get("comentario", ""))

    @action(detail=False, methods=["get"], url_path="conteo_revision")
    def conteo_revision(self, request):
        """Cantidad de reportes EN REVISIÓN, para el badge de la barra lateral."""
        return Response({
            "en_revision": ReporteFinanciero.objects.filter(estado_procesamiento=revision_humana.REVISION).count()
        })

    @action(detail=True, methods=["get"], url_path="linea_tiempo")
    def linea_tiempo(self, request, pk=None):
        """Etapas, hallazgos y decisiones del reporte (detalle de auditoría)."""
        if not tiene_rol(request.user, "Administrador", "Analista", "Auditor"):
            return Response({"detail": "No tiene permiso para ver la auditoría del reporte."},
                            status=status.HTTP_403_FORBIDDEN)
        return Response(revision_humana.linea_de_tiempo(self.get_object()))