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


def _variable_faltante(nombre):
    return ImproperlyConfigured(
        f"Falta la variable de entorno {nombre} (obligatoria con DJANGO_DEBUG=False)."
    )


def leer_lista_obligatoria(nombre, defecto_desarrollo, debug, entorno=None):
    """Lista separada por comas; sin DEBUG la variable es obligatoria."""
    lista = leer_lista(nombre, [], entorno)
    if lista:
        return lista
    if debug:
        return list(defecto_desarrollo)
    raise _variable_faltante(nombre)


def leer_num_proxies(debug, entorno=None):
    """DRF_NUM_PROXIES: entero >= 0; sin DEBUG es obligatoria."""
    valor = leer_entero("DRF_NUM_PROXIES", None, entorno)
    if valor is None:
        if debug:
            return None
        raise _variable_faltante("DRF_NUM_PROXIES")
    if valor < 0:
        raise ImproperlyConfigured("La variable DRF_NUM_PROXIES debe ser un entero mayor o igual a 0.")
    return valor


def resolver_secret_key(debug, entorno=None):
    """Devuelve DJANGO_SECRET_KEY; sin ella solo se arranca en modo DEBUG."""
    clave = _valor("DJANGO_SECRET_KEY", entorno)
    if clave:
        return clave
    if debug:
        return CLAVE_INSEGURA_DESARROLLO
    raise _variable_faltante("DJANGO_SECRET_KEY")
