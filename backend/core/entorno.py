"""Lectura tipada de la configuración desde variables de entorno.

Cada función acepta un `entorno` opcional (por defecto `os.environ`) para
poder probarla sin modificar el entorno real del proceso.
"""
import os

from django.core.exceptions import ImproperlyConfigured

# Solo se usa con DEBUG=True y sin DJANGO_SECRET_KEY; nunca en producción.
CLAVE_INSEGURA_DESARROLLO = "django-insecure-clave-solo-para-desarrollo-local"

VALORES_VERDADEROS = {"1", "true", "t", "yes", "y", "si", "sí", "on"}


def _valor(nombre, entorno):
    entorno = os.environ if entorno is None else entorno
    valor = entorno.get(nombre)
    if valor is None or not valor.strip():
        return None
    return valor.strip()


def leer_bool(nombre, defecto, entorno=None):
    valor = _valor(nombre, entorno)
    if valor is None:
        return defecto
    return valor.lower() in VALORES_VERDADEROS


def leer_lista(nombre, defecto, entorno=None):
    """Lista separada por comas; descarta elementos vacíos."""
    valor = _valor(nombre, entorno)
    if valor is None:
        return list(defecto)
    return [elemento.strip() for elemento in valor.split(",") if elemento.strip()]


def leer_entero(nombre, defecto, entorno=None):
    valor = _valor(nombre, entorno)
    if valor is None:
        return defecto
    try:
        return int(valor)
    except ValueError as exc:
        raise ImproperlyConfigured(f"La variable {nombre} debe ser un número entero.") from exc


def resolver_secret_key(debug, entorno=None):
    """Devuelve DJANGO_SECRET_KEY; sin ella solo se arranca en modo DEBUG."""
    clave = _valor("DJANGO_SECRET_KEY", entorno)
    if clave:
        return clave
    if debug:
        return CLAVE_INSEGURA_DESARROLLO
    raise ImproperlyConfigured(
        "Falta la variable de entorno DJANGO_SECRET_KEY (obligatoria con DJANGO_DEBUG=False)."
    )
