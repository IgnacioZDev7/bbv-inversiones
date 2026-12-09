"""Auditoría de procesos: los reportes no se pueden borrar por la API (P0-3) y
cualquier borrado interno queda en la bitácora."""
import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.audit.models import BitacoraSistema
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from tests.claves_prueba import clave_segura


def _admin():
    usuario = Usuario.objects.create_user(
        username="admin_borrado", email="admin_borrado@example.com", password=clave_segura(), nombre="A"
    )
    usuario.groups.set([Group.objects.get_or_create(name="Administrador")[0]])
    cliente = APIClient()
    cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(usuario).access_token}")
    return cliente


def _reporte():
    sector = SectorEmpresa.objects.create(nombre="Sector borrado")
    empresa = Empresa.objects.create(nombre="Empresa borrado", codigo_bbv="EBO", sector=sector)
    return ReporteFinanciero.objects.create(empresa=empresa, gestion=2024, trimestre=1)


@pytest.mark.django_db
def test_delete_de_reporte_no_esta_permitido_ni_para_el_administrador():
    reporte = _reporte()
    respuesta = _admin().delete(f"/api/reportes/{reporte.pk}/")
    assert respuesta.status_code == 405
    assert ReporteFinanciero.objects.filter(pk=reporte.pk).exists()


@pytest.mark.django_db
def test_borrado_interno_de_un_reporte_queda_en_la_bitacora():
    reporte = _reporte()
    pk = reporte.pk
    reporte.delete()
    assert BitacoraSistema.objects.filter(accion="BAJA", tabla__icontains="reporte", id_registro=str(pk)).exists()
