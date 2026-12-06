"""Señales que alimentan la bitácora de auditoría.

Modelos auditados (MODELOS_AUDITADOS): cada alta, baja y modificación genera
una fila. Las altas y bajas guardan una instantánea completa; las
modificaciones, solo los campos que cambiaron (en los JSON de tipo dict, solo
las claves que cambiaron). Las marcas de tiempo automáticas (auto_now) no
cuentan como cambio.

No se auditan, a propósito:
- Tablas derivadas de alto volumen que el pipeline regenera (CuentaReporte,
  IndicadorFinanciero, ValorIndicador) ni las bitácoras operativas que ya
  registran cada paso (ProcesoCarga, ArchivoProcesado, EjecucionTarea).
- Datos de uso de cada usuario (SimulacionFinanciera, RecomendacionIA).
- Sesiones, tokens y cuentas sociales (SesionUsuario, sesiones de Django,
  token_blacklist, authtoken, allauth): contienen secretos.
- La propia BitacoraSistema.
Además, bulk_create, bulk_update, QuerySet.update y QuerySet.delete no emiten
señales: lo que el pipeline escribe así queda cubierto por un evento resumen
por ejecución (comando run_pipeline).

Eventos de seguridad: inicio de sesión (correcto y fallido), cierre de sesión,
cambio de contraseña y cambio de rol (grupos del usuario).
"""
import logging
from dataclasses import dataclass, field as campo_dataclass

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_save

from apps.audit.contexto import estado_actual
from apps.audit.registro import acotar, registrar_evento, serializar_valor

logger = logging.getLogger(__name__)

ALTA = "ALTA"
BAJA = "BAJA"
MODIFICACION = "MODIFICACION"
LOGIN = "LOGIN"
LOGIN_FALLIDO = "LOGIN_FALLIDO"
LOGOUT = "LOGOUT"
CAMBIO_ROL = "CAMBIO_ROL"
CAMBIO_CONTRASENA = "CAMBIO_CONTRASENA"

# Cualquier campo con estos fragmentos en el nombre se trata como secreto.
FRAGMENTOS_SENSIBLES = ("password", "contrasena", "contraseña", "token", "secret", "api_key")

LARGO_MAXIMO_IDENTIFICADOR = 150


@dataclass(frozen=True)
class ConfiguracionAuditoria:
    # Campos que no se comparan ni se guardan (ruido o blobs pesados).
    excluir: frozenset = campo_dataclass(default_factory=frozenset)
    # Campos que se comparan pero cuyo valor nunca se guarda.
    protegidos: frozenset = campo_dataclass(default_factory=frozenset)


MODELOS_AUDITADOS = {
    # Datos personales (CI, celular, fecha de nacimiento, domicilio, biografía):
    # protegidos como la contraseña, se registra que cambiaron pero nunca el valor.
    "accounts.Usuario": ConfiguracionAuditoria(
        excluir=frozenset({"last_login"}),
        protegidos=frozenset({"password", "ci", "celular", "fecha_nacimiento"}),
    ),
    "accounts.Genero": ConfiguracionAuditoria(),
    "accounts.Direccion": ConfiguracionAuditoria(
        protegidos=frozenset({"zona", "calle", "numero", "referencia"})
    ),
    "accounts.PerfilUsuario": ConfiguracionAuditoria(protegidos=frozenset({"biografia"})),
    "auth.Group": ConfiguracionAuditoria(),
    "financials.SectorEmpresa": ConfiguracionAuditoria(),
    "financials.Empresa": ConfiguracionAuditoria(),
    # datos_extraidos_json es el blob completo extraído del PDF: ni se lee en
    # pre_save ni se compara ni se copia.
    "financials.ReporteFinanciero": ConfiguracionAuditoria(excluir=frozenset({"datos_extraidos_json"})),
    "analytics.CatalogoIndicador": ConfiguracionAuditoria(),
    # pesos (BinaryField) y los JSON de proyecciones/validación/escalador/bandas
    # pesan megas y se pueden reconstruir desde la versión: no se copian.
    "analytics.VersionModeloProyeccion": ConfiguracionAuditoria(
        excluir=frozenset({"pesos", "proyecciones", "validacion", "escalador", "bandas"})
    ),
    "audit.ConfiguracionSistema": ConfiguracionAuditoria(),
    "audit.TareaProgramada": ConfiguracionAuditoria(),
}

_AUSENTE = object()


# ──────────────────────────────────────────────────────────────
# Campos y valores
# ──────────────────────────────────────────────────────────────

def _es_sensible(nombre):
    nombre = nombre.lower()
    return any(fragmento in nombre for fragmento in FRAGMENTOS_SENSIBLES)


def _configuracion(modelo):
    return _CONFIGURACIONES.get(modelo)


def _campos(modelo, configuracion):
    """Campos concretos auditables del modelo, sin los excluidos."""
    return [c for c in modelo._meta.concrete_fields if c.name not in configuracion.excluir]


def _protegidos(modelo, configuracion):
    return set(configuracion.protegidos) | {c.name for c in modelo._meta.concrete_fields if _es_sensible(c.name)}


def _es_marca_automatica(campo):
    return getattr(campo, "auto_now", False)


def _normalizar(campo, valor):
    """Lleva el valor de la instancia y el de la base al mismo tipo para comparar."""
    if isinstance(campo, models.FileField):
        return getattr(valor, "name", valor) or None
    if isinstance(campo, models.BinaryField):
        return bytes(valor) if valor is not None else None
    try:
        return campo.to_python(valor)
    except (ValidationError, TypeError, ValueError):
        return valor


def _valor_instancia(instancia, campo):
    return getattr(instancia, campo.attname)


def _instantanea(instancia, configuracion):
    """Todos los campos auditables (sin los protegidos) de la instancia."""
    modelo = type(instancia)
    protegidos = _protegidos(modelo, configuracion)
    return {
        campo.name: acotar(serializar_valor(_normalizar(campo, _valor_instancia(instancia, campo))))
        for campo in _campos(modelo, configuracion)
        if campo.name not in protegidos
    }


def _diferencia_json(antes, despues):
    """Solo las claves de primer nivel que cambiaron entre dos dict."""
    claves = list(dict.fromkeys([*antes, *despues]))
    cambiadas = [k for k in claves if antes.get(k, _AUSENTE) != despues.get(k, _AUSENTE)]
    return (
        {k: antes[k] for k in cambiadas if k in antes},
        {k: despues[k] for k in cambiadas if k in despues},
    )


# ──────────────────────────────────────────────────────────────
# Altas, bajas y modificaciones
# ──────────────────────────────────────────────────────────────

def _campos_a_comparar(modelo, configuracion, update_fields):
    campos = [c for c in _campos(modelo, configuracion) if not c.primary_key and not _es_marca_automatica(c)]
    if update_fields is not None:
        nombres = set(update_fields)
        campos = [c for c in campos if c.name in nombres or c.attname in nombres]
    return campos


def antes_de_guardar(sender, instance, raw=False, update_fields=None, **kwargs):
    """Lee de la base la fila previa (solo los campos a comparar)."""
    configuracion = _configuracion(sender)
    if configuracion is None or raw or instance._state.adding or instance.pk is None:
        return
    campos = _campos_a_comparar(sender, configuracion, update_fields)
    if not campos:
        return
    fila = sender._base_manager.filter(pk=instance.pk).values(*[c.attname for c in campos]).first()
    if fila is not None:
        instance._auditoria_anterior = (campos, fila, frozenset(update_fields or ()))


def despues_de_guardar(sender, instance, created, raw=False, **kwargs):
    configuracion = _configuracion(sender)
    anterior = instance.__dict__.pop("_auditoria_anterior", None)
    if configuracion is None or raw:
        return
    tabla = sender._meta.db_table
    if created:
        registrar_evento(ALTA, tabla, instance.pk, nuevo=_instantanea(instance, configuracion))
        return
    if anterior is None:
        return

    campos, fila, update_fields = anterior
    protegidos = _protegidos(sender, configuracion)
    valores_antes, valores_despues, protegidos_cambiados = {}, {}, []
    for campo in campos:
        antes = _normalizar(campo, fila[campo.attname])
        despues = _normalizar(campo, _valor_instancia(instance, campo))
        if antes == despues:
            continue
        if campo.name in protegidos:
            protegidos_cambiados.append(campo.name)
            continue
        antes, despues = serializar_valor(antes), serializar_valor(despues)
        if isinstance(campo, models.JSONField) and isinstance(antes, dict) and isinstance(despues, dict):
            antes, despues = _diferencia_json(antes, despues)
        valores_antes[campo.name] = acotar(antes)
        valores_despues[campo.name] = acotar(despues)

    if sender is get_user_model() and "password" in protegidos_cambiados:
        protegidos_cambiados.remove("password")
        # El rehash automático de check_password (cambio de algoritmo) guarda con
        # update_fields=["password"] y deja _password en None; set_password()
        # deja ahí la clave nueva, así que ese sí es un cambio de contraseña.
        es_rehash = update_fields == frozenset({"password"}) and getattr(instance, "_password", None) is None
        if not es_rehash:
            registrar_evento(CAMBIO_CONTRASENA, tabla, instance.pk, descripcion="Contraseña modificada.")

    if valores_antes or protegidos_cambiados:
        descripcion = ""
        if protegidos_cambiados:
            descripcion = "Campos protegidos modificados (sin valores): " + ", ".join(protegidos_cambiados) + "."
        registrar_evento(MODIFICACION, tabla, instance.pk, anterior=valores_antes, nuevo=valores_despues,
                         descripcion=descripcion)


def despues_de_eliminar(sender, instance, **kwargs):
    configuracion = _configuracion(sender)
    if configuracion is None:
        return
    es_usuario = sender is get_user_model()
    # Si el usuario se elimina a sí mismo, la baja no puede referenciar su fila.
    registrar_evento(BAJA, sender._meta.db_table, instance.pk, anterior=_instantanea(instance, configuracion),
                     usuario_eliminado=instance.pk if es_usuario else None)
    if es_usuario:
        _desvincular_filas_del_usuario_eliminado(instance.pk)


def _desvincular_filas_del_usuario_eliminado(id_usuario):
    """Pone en nulo la FK de las filas que apuntan al usuario recién eliminado.

    on_delete=SET_NULL solo alcanza a las filas que existían antes del borrado;
    las bajas en cascada (perfil, direcciones) se registran después y, si el
    actor es el propio usuario, quedarían apuntando a una fila borrada (la FK
    diferida fallaría al confirmar). Se aplica lo mismo que SET_NULL, con el
    _base_manager, y se conserva usuario_nombre.
    """
    from apps.audit.models import BitacoraSistema

    try:
        with transaction.atomic():
            BitacoraSistema._base_manager.filter(usuario_id=id_usuario).update(usuario=None)
    except Exception:
        logger.exception("No se pudieron desvincular las filas de auditoría del usuario %s", id_usuario)


# ──────────────────────────────────────────────────────────────
# Cambio de rol (grupos del usuario)
# ──────────────────────────────────────────────────────────────

def _grupos_de(id_usuario):
    return list(Group.objects.filter(user__pk=id_usuario).values_list("name", flat=True))


def _registrar_cambio_de_rol(id_usuario, antes):
    # Ambos lados se ordenan en Python: la intercalación de la base puede
    # ordenar distinto y generar un cambio de rol que no existió.
    antes, despues = sorted(antes), sorted(_grupos_de(id_usuario))
    if antes != despues:
        registrar_evento(
            CAMBIO_ROL, get_user_model()._meta.db_table, id_usuario,
            anterior={"grupos": antes}, nuevo={"grupos": despues},
        )


def al_cambiar_grupos(sender, instance, action, reverse, pk_set, **kwargs):
    """Usuario.groups (o Group.user_set del lado inverso).

    Dentro de un contexto (petición, comando con contexto, hilo) se guardan los
    grupos previos al primer cambio y se registra un solo CAMBIO_ROL al cerrar
    el contexto: groups.set() quita y agrega en dos pasos. Sin contexto, cada
    operación se registra al terminar.
    """
    fase, _, operacion = action.partition("_")
    if operacion not in ("add", "remove", "clear"):
        return

    if not reverse:
        ids_usuarios = [instance.pk]
    elif pk_set is not None:
        ids_usuarios = list(pk_set)
    elif fase == "pre":
        ids_usuarios = list(instance.user_set.values_list("pk", flat=True))
        instance._auditoria_usuarios_clear = ids_usuarios
    else:
        ids_usuarios = instance.__dict__.pop("_auditoria_usuarios_clear", [])

    estado = estado_actual()
    if fase == "pre":
        if estado is not None:
            for id_usuario in ids_usuarios:
                estado.roles_pendientes.setdefault(id_usuario, _grupos_de(id_usuario))
        else:
            instance._auditoria_grupos_previos = {i: _grupos_de(i) for i in ids_usuarios}
        return

    if estado is None:
        previos = instance.__dict__.pop("_auditoria_grupos_previos", {})
        for id_usuario, antes in previos.items():
            _registrar_cambio_de_rol(id_usuario, antes)


def cerrar_cambios_de_rol(estado):
    """Registra un CAMBIO_ROL por usuario con los grupos previos y los actuales.
    Si la transacción se revirtió, los grupos no cambiaron y no se registra."""
    pendientes, estado.roles_pendientes = estado.roles_pendientes, {}
    for id_usuario, antes in pendientes.items():
        try:
            _registrar_cambio_de_rol(id_usuario, antes)
        except Exception:  # p. ej. transacción rota: no tapa la respuesta original
            logger.exception("No se pudo cerrar el cambio de rol de %s", id_usuario)


# ──────────────────────────────────────────────────────────────
# Inicio y cierre de sesión
# ──────────────────────────────────────────────────────────────

def al_iniciar_sesion(sender, request, user, **kwargs):
    peticion = getattr(request, "_request", request)
    # El login con Google puede llamar dos veces a django.contrib.auth.login.
    if peticion is not None and getattr(peticion, "_auditoria_login", None) == user.pk:
        return
    if peticion is not None:
        peticion._auditoria_login = user.pk
    registrar_evento(LOGIN, user._meta.db_table, user.pk, usuario=user, peticion=peticion,
                     descripcion="Inicio de sesión correcto.")


def al_fallar_inicio_de_sesion(sender, credentials, request=None, **kwargs):
    """Solo guarda el identificador usado (email o username), nunca la clave."""
    identificador = str(credentials.get("email") or credentials.get("username") or "")[:LARGO_MAXIMO_IDENTIFICADOR]
    registrar_evento(
        LOGIN_FALLIDO, get_user_model()._meta.db_table, "", peticion=request,
        descripcion=f"Intento fallido de inicio de sesión para '{identificador}'.",
    )


def al_cerrar_sesion(sender, request, user, **kwargs):
    if user is None:
        return
    registrar_evento(LOGOUT, user._meta.db_table, user.pk, usuario=user, peticion=request,
                     descripcion="Cierre de sesión.")


# ──────────────────────────────────────────────────────────────
# Registro de las señales
# ──────────────────────────────────────────────────────────────

_CONFIGURACIONES = {}


def conectar():
    """Conecta las señales a cada modelo auditado (AuditConfig.ready)."""
    for etiqueta, configuracion in MODELOS_AUDITADOS.items():
        modelo = apps.get_model(etiqueta)
        _CONFIGURACIONES[modelo] = configuracion
        uid = f"auditoria-{etiqueta}"
        pre_save.connect(antes_de_guardar, sender=modelo, dispatch_uid=uid + "-pre_save")
        post_save.connect(despues_de_guardar, sender=modelo, dispatch_uid=uid + "-post_save")
        post_delete.connect(despues_de_eliminar, sender=modelo, dispatch_uid=uid + "-post_delete")

    m2m_changed.connect(al_cambiar_grupos, sender=get_user_model().groups.through, dispatch_uid="auditoria-grupos")
    user_logged_in.connect(al_iniciar_sesion, dispatch_uid="auditoria-login")
    user_login_failed.connect(al_fallar_inicio_de_sesion, dispatch_uid="auditoria-login-fallido")
    user_logged_out.connect(al_cerrar_sesion, dispatch_uid="auditoria-logout")
