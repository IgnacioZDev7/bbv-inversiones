"""Resolución de la ruta de los PDF contra el MEDIA_ROOT actual (despliegue con volumen)."""
from api.views.financials import ruta_pdf_segura


def _pdf(media_root):
    destino = media_root / "pdfs" / "NUT" / "2021" / "Q1"
    destino.mkdir(parents=True)
    archivo = destino / "202103_NUT_EEFF_BG.pdf"
    archivo.write_bytes(b"%PDF-1.4")
    return archivo


def test_ruta_absoluta_de_windows_se_busca_en_el_media_root_actual(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    archivo = _pdf(tmp_path)
    ruta = r"C:\Users\otro\bbv\backend\media\pdfs\NUT\2021\Q1\202103_NUT_EEFF_BG.pdf"
    assert ruta_pdf_segura(ruta) == archivo.resolve()


def test_ruta_posix_de_otro_servidor(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    archivo = _pdf(tmp_path)
    assert ruta_pdf_segura("/app/backend/media/pdfs/NUT/2021/Q1/202103_NUT_EEFF_BG.pdf") == archivo.resolve()


def test_no_sale_de_media_root_ni_acepta_otra_extension(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    _pdf(tmp_path)
    (tmp_path / "secreto.pdf").write_bytes(b"x")
    assert ruta_pdf_segura("/x/pdfs/../secreto.pdf") is None
    assert ruta_pdf_segura("/x/pdfs/NUT/2021/Q1/no_existe.pdf") is None
    assert ruta_pdf_segura("") is None
