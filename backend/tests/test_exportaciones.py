"""Exportación PDF, Excel y CSV de la bitácora y de los reportes financieros."""
import csv
import io

import pytest
from django.contrib.auth.models import Group
from openpyxl import load_workbook
from pypdf import PdfReader
from rest_framework.test import APIClient

from api.exportacion import DocumentoExportacion, generar_pdf
from apps.accounts.models import Usuario
from apps.audit.models import BitacoraSistema
from apps.audit.registro import registrar_evento
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from tests.claves_prueba import clave_segura

URL_BITACORA = "/api/auditoria/exportar/"
URL_REPORTES = "/api/reports/export/"
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "excel": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
}
EXTENSIONES = {"pdf": ".pdf", "excel": ".xlsx", "csv": ".csv"}


def _usuario(username, grupo):
    usuario = Usuario.objects.create_user(
        username=username, email=f"{username}@example.com", password=clave_segura(), nombre=username,
    )
    usuario.groups.add(Group.objects.get_or_create(name=grupo)[0])
    return usuario


def _cliente(usuario):
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    return cliente


def _texto_pdf(contenido):
    return "\n".join(pagina.extract_text() or "" for pagina in PdfReader(io.BytesIO(contenido)).pages)


@pytest.fixture
def auditor(db):
    return _usuario("auditor_exp", "Auditor")


@pytest.fixture
def analista(db):
    return _usuario("analista_exp", "Analista")


@pytest.fixture
def eventos(auditor):
    registrar_evento("PROCESO", "prueba_exportacion", "1", usuario=auditor, descripcion="Proceso uno")
    registrar_evento("PROCESO", "prueba_exportacion", "2", usuario=auditor, descripcion="=HYPERLINK(\"x\")")
    registrar_evento("ALTA", "empresa", "3", usuario=auditor, descripcion="Alta de empresa")


@pytest.fixture
def reportes(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    empresa = Empresa.objects.create(nombre="Compañía Boliviana", codigo_bbv="CBO", sigla="CBO", sector=sector)
    otra = Empresa.objects.create(nombre="Industrias del Sur", codigo_bbv="IDS", sigla="IDS", sector=sector)
    ReporteFinanciero.objects.create(empresa=empresa, gestion=2024, tipo_periodo="TRIMESTRAL", trimestre=1,
                                     url_pdf="https://example.com/a.pdf", estado_procesamiento="PROCESADO")
    ReporteFinanciero.objects.create(empresa=otra, gestion=2023, tipo_periodo="TRIMESTRAL", trimestre=4,
                                     url_pdf="https://example.com/b.pdf", estado_procesamiento="ERROR")
    return {"empresa": empresa, "sector": sector}


@pytest.mark.django_db
class TestExportacionBitacora:

    @pytest.mark.parametrize("formato", ["pdf", "excel", "csv"])
    def test_content_type_nombre_y_registro_en_bitacora(self, auditor, eventos, formato):
        respuesta = _cliente(auditor).get(URL_BITACORA, {"formato": formato, "tabla": "prueba_exportacion"})
        assert respuesta.status_code == 200
        assert respuesta["Content-Type"] == CONTENT_TYPES[formato]
        disposicion = respuesta["Content-Disposition"]
        assert disposicion.startswith('attachment; filename="bitacora_auditoria_')
        assert disposicion.endswith(EXTENSIONES[formato] + '"')
        fila = BitacoraSistema.objects.filter(accion="EXPORTACION").latest("id_bitacora")
        assert fila.modulo == "exportacion"
        assert fila.rol == "Auditor"
        assert fila.valor_nuevo["formato"] == formato
        assert fila.valor_nuevo["filtros"] == {"Tabla": "prueba_exportacion"}
        assert fila.valor_nuevo["total_registros"] == 2

    def test_pdf_empieza_con_cabecera_pdf_y_tiene_encabezado_y_pie(self, auditor, eventos):
        respuesta = _cliente(auditor).get(URL_BITACORA, {"formato": "pdf", "tabla": "prueba_exportacion"})
        assert respuesta.content.startswith(b"%PDF")
        texto = _texto_pdf(respuesta.content)
        assert "GEDECON S.R.L." in texto
        assert "Bitácora de auditoría" in texto
        assert "Página 1 de 1" in texto
        assert "Total de registros: 2" in texto
        assert "Tabla: prueba_exportacion" in texto
        assert "auditor_exp (Auditor)" in texto

    def test_pdf_indica_si_se_trunco(self, auditor, eventos, monkeypatch):
        monkeypatch.setattr("api.views.auditoria.LIMITE_FILAS_EXPORTACION", 1)
        respuesta = _cliente(auditor).get(URL_BITACORA, {"formato": "pdf", "tabla": "prueba_exportacion"})
        texto = _texto_pdf(respuesta.content)
        assert "truncó" in texto
        assert "Total de registros: 2" in texto

    def test_excel_tiene_hoja_informacion_auto_filter_y_fila_congelada(self, auditor, eventos):
        respuesta = _cliente(auditor).get(URL_BITACORA, {"formato": "excel", "tabla": "prueba_exportacion"})
        libro = load_workbook(io.BytesIO(respuesta.content))
        assert libro.sheetnames == ["Bitácora", "Información"]
        hoja = libro["Bitácora"]
        assert hoja.auto_filter.ref
        assert hoja.freeze_panes == "A2"
        assert hoja["A1"].font.bold
        assert hoja["A1"].fill.fill_type == "solid"
        filas = list(hoja.iter_rows(values_only=True))
        assert filas[0][0] == "Fecha"
        assert len(filas) == 3
        # Las fórmulas se neutralizan.
        assert any(str(valor).startswith("'=HYPERLINK") for fila in filas for valor in fila if valor)
        info = {fila[0]: fila[1] for fila in libro["Información"].iter_rows(values_only=True)}
        assert info["Empresa"] == "GEDECON S.R.L."
        assert info["Título"] == "Bitácora de auditoría"
        assert info["Total de registros"] == 2
        assert "Tabla: prueba_exportacion" in info["Filtros"]
        assert "America/La_Paz" in info["Fecha de generación"]
        assert info["Usuario"] == "auditor_exp (Auditor)"

    def test_csv_con_bom_y_filtros(self, auditor, eventos):
        respuesta = _cliente(auditor).get(URL_BITACORA, {"formato": "csv", "accion": "ALTA"})
        texto = respuesta.content.decode("utf-8")
        assert texto.startswith("﻿")
        filas = list(csv.reader(io.StringIO(texto.lstrip("﻿"))))
        assert filas[0][:4] == ["Fecha", "Usuario", "Rol", "Acción"]
        assert {fila[3] for fila in filas[1:]} == {"Alta"}

    def test_formato_obligatorio_y_valido(self, auditor):
        cliente = _cliente(auditor)
        assert cliente.get(URL_BITACORA).status_code == 400
        assert cliente.get(URL_BITACORA, {"formato": "docx"}).status_code == 400

    def test_filtro_invalido_responde_400(self, auditor):
        assert _cliente(auditor).get(URL_BITACORA, {"formato": "csv", "desde": "no-fecha"}).status_code == 400

    @pytest.mark.parametrize("grupo", ["Analista", "Inversionista"])
    def test_solo_administrador_y_auditor(self, db, grupo):
        usuario = _usuario(f"sin_permiso_{grupo.lower()}", grupo)
        assert _cliente(usuario).get(URL_BITACORA, {"formato": "csv"}).status_code == 403

    def test_administrador_puede_exportar(self, db):
        admin = _usuario("admin_exp", "Administrador")
        assert _cliente(admin).get(URL_BITACORA, {"formato": "csv"}).status_code == 200


@pytest.mark.django_db
class TestExportacionReportes:

    @pytest.mark.parametrize("formato", ["pdf", "excel", "csv"])
    def test_tres_formatos_y_registro_en_bitacora(self, analista, reportes, formato):
        respuesta = _cliente(analista).get(URL_REPORTES, {"formato": formato, "gestion": 2024})
        assert respuesta.status_code == 200
        assert respuesta["Content-Type"] == CONTENT_TYPES[formato]
        assert "reportes_financieros_" in respuesta["Content-Disposition"]
        fila = BitacoraSistema.objects.get(accion="EXPORTACION")
        assert fila.valor_nuevo["formato"] == formato
        assert fila.valor_nuevo["filtros"] == {"Gestión": "2024"}
        assert fila.valor_nuevo["total_registros"] == 1
        assert fila.tabla == "reporte_financiero"

    def test_pdf_respeta_filtros(self, analista, reportes):
        respuesta = _cliente(analista).get(
            URL_REPORTES, {"formato": "pdf", "empresa": reportes["empresa"].pk, "sector": reportes["sector"].pk},
        )
        assert respuesta.content.startswith(b"%PDF")
        texto = _texto_pdf(respuesta.content)
        assert "Reportes financieros" in texto
        assert "Empresa: Compañía Boliviana" in texto
        assert "Sector: Industrial" in texto
        assert "Total de registros: 1" in texto
        assert "Industrias del Sur" not in texto

    def test_excel_tiene_hoja_informacion_y_auto_filter(self, analista, reportes):
        respuesta = _cliente(analista).get(URL_REPORTES, {"formato": "excel", "trimestre": 4})
        libro = load_workbook(io.BytesIO(respuesta.content))
        assert "Información" in libro.sheetnames
        hoja = libro.active
        assert hoja.title == "Reportes"
        assert hoja.auto_filter.ref
        assert hoja.freeze_panes == "A2"
        info = {fila[0]: fila[1] for fila in libro["Información"].iter_rows(values_only=True)}
        assert info["Total de registros"] == 1
        assert info["Filtros"] == "Trimestre: 4"


class TestGeneradorPdf:

    def test_muchas_columnas_salen_en_horizontal_y_paginan(self, settings, tmp_path):
        settings.LOGO_EXPORTACIONES = tmp_path / "no_existe.png"  # sin logo: solo el texto
        columnas = [f"Columna {i}" for i in range(10)]
        filas = [[f"valor {f}-{c}" for c in range(10)] for f in range(150)]
        contenido = generar_pdf(DocumentoExportacion(
            titulo="Prueba", nombre_base="prueba", columnas=columnas, filas=filas, usuario="prueba",
        ))
        lector = PdfReader(io.BytesIO(contenido))
        caja = lector.pages[0].mediabox
        assert float(caja.width) > float(caja.height)
        cantidad = len(lector.pages)
        assert cantidad > 1
        ultima = lector.pages[-1].extract_text()
        assert f"Página {cantidad} de {cantidad}" in ultima
        # Encabezados de la tabla repetidos en cada página.
        assert "Columna 0" in ultima
        assert "GEDECON S.R.L." in ultima
