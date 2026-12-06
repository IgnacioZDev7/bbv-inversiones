"""Escritura de la bitácora de auditoría y serialización segura de valores.

`registrar_evento` es el único punto que inserta filas en BitacoraSistema:
toma el usuario, la IP, el user agent y el origen del contexto vigente
(apps.audit.contexto) salvo que se indiquen explícitamente.
"""
import json
import logging
import math
import uuid
from datetime import date, datetime, time
from decimal import Decimal

from django.db import models, transaction

from apps.audit.contexto import contexto_actual, ip_de_peticion, origen_de_ruta, LARGO_MAXIMO_USER_AGENT

logger = logging.getLogger(__name__)

# Un valor cuyo JSON supere este largo se reemplaza por un resumen: la
# bitácora no debe copiar blobs enteros (datos extraídos de PDF, proyecciones).
LIMITE_CARACTERES_VALOR = 4000
MAXIMO_CLAVES_EN_RESUMEN = 50
LARGO_MAXIMO_DESCRIPCION = 2000


def serializar_valor(valor):
    """Convierte un valor de modelo en algo que se puede guardar en un JSONField."""
    if valor is None or isinstance(valor, (bool, int, str)):
        return valor
    if isinstance(valor, float):
        return valor if math.isfinite(valor) else str(valor)
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, (datetime, date, time)):
        return valor.isoformat()
    if isinstance(valor, uuid.UUID):
        return str(valor)
    if isinstance(valor, (bytes, bytearray, memoryview)):
        return f"[binario: {len(bytes(valor))} bytes]"
    if isinstance(valor, dict):
        return {str(clave): serializar_valor(item) for clave, item in valor.items()}
    if isinstance(valor, (list, tuple, set, frozenset)):
        return [serializar_valor(item) for item in valor]
    if isinstance(valor, models.Model):
        return serializar_valor(valor.pk)
    if hasattr(valor, "name") and hasattr(valor, "storage"):  # FieldFile
        return valor.name or None
    return str(valor)


def acotar(valor):
    """Reemplaza por un resumen los valores demasiado grandes para la bitácora."""
    try:
        texto = json.dumps(valor, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(valor)[:LIMITE_CARACTERES_VALOR]
    if len(texto) <= LIMITE_CARACTERES_VALOR:
        return valor
    resumen = {"_omitido": "Valor demasiado grande para la bitácora", "caracteres": len(texto)}
    if isinstance(valor, dict):
        resumen["claves"] = [str(clave) for clave in list(valor)[:MAXIMO_CLAVES_EN_RESUMEN]]
    elif isinstance(valor, list):
        resumen["elementos"] = len(valor)
    return resumen


def _resolver_usuario(usuario):
    """Acepta una instancia de Usuario, su id o None."""
    if usuario is None or isinstance(usuario, models.Model):
        return usuario
    from apps.accounts.models import Usuario

    return Usuario.objects.filter(pk=usuario).first()


def registrar_evento(accion, tabla, id_registro="", anterior=None, nuevo=None, descripcion="",
                     usuario=None, peticion=None, origen=None, usuario_eliminado=None):
    """Inserta una fila en la bitácora. Devuelve la fila, o None si falló.

    `usuario`, `peticion` y `origen` reemplazan a los del contexto vigente. Un
    fallo al auditar se registra en el log y no interrumpe la operación de
    negocio (se aísla en un savepoint para no romper la transacción en curso).

    `usuario_eliminado`: id de un usuario cuya fila se acaba de borrar. Si es el
    actor, la fila queda sin FK (apuntaría a una fila inexistente) y conserva
    su nombre en usuario_nombre.
    """
    from apps.audit.models import BitacoraSistema

    contexto = contexto_actual()
    ip = contexto["ip"]
    user_agent = contexto["user_agent"]
    origen_final = origen or contexto["origen"]
    if peticion is not None:
        peticion = getattr(peticion, "_request", peticion)
        ip = ip_de_peticion(peticion)
        user_agent = (peticion.META.get("HTTP_USER_AGENT") or "")[:LARGO_MAXIMO_USER_AGENT]
        origen_final = origen or origen_de_ruta(peticion.path)

    try:
        actor = _resolver_usuario(usuario if usuario is not None else contexto["usuario"])
        actor_eliminado = actor is not None and usuario_eliminado is not None and actor.pk == usuario_eliminado
        with transaction.atomic():
            return BitacoraSistema.objects.create(
                usuario=None if actor_eliminado else actor,
                usuario_nombre=actor.get_username() if actor is not None else "",
                accion=accion,
                tabla=tabla,
                id_registro="" if id_registro in (None, "") else str(id_registro),
                valor_anterior=anterior,
                valor_nuevo=nuevo,
                descripcion=(descripcion or "")[:LARGO_MAXIMO_DESCRIPCION],
                ip=ip,
                user_agent=user_agent or "",
                origen=origen_final,
            )
    except Exception:  # la auditoría nunca debe tumbar la operación auditada
        logger.exception("No se pudo registrar el evento de auditoría %s sobre %s %s", accion, tabla, id_registro)
        return None
