from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated
from apps.financials.models import Empresa
from apps.financials.serializers import EmpresaSerializer
from core.permissions import PermisoDatosFinancieros


# Sin ruta (api/urls.py usa api.views.financials.EmpresaViewSet); se alinea con
# la matriz para que no habilite el borrado al Analista si se enruta.
class EmpresaViewSet(ModelViewSet):
    queryset = Empresa.objects.all()
    serializer_class = EmpresaSerializer
    permission_classes = [IsAuthenticated, PermisoDatosFinancieros]