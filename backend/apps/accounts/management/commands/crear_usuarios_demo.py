"""Crea o actualiza un usuario de demostración por rol.

Uso:
    python manage.py crear_usuarios_demo --password "<clave>"
    python manage.py crear_usuarios_demo   # toma DEMO_PASSWORD_<ROL> del entorno

Es idempotente: si el usuario ya existe, le reasigna el rol, lo reactiva y
le actualiza la contraseña. Las contraseñas nunca se escriben en el código.
"""
import os

from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Usuario

DOMINIO = "gedecon.test"

# rol -> (prefijo del username/email, nombre visible, variable de entorno)
USUARIOS_DEMO = {
    "Administrador": ("admin", "Administrador Demo", "DEMO_PASSWORD_ADMINISTRADOR"),
    "Analista": ("analista", "Analista Demo", "DEMO_PASSWORD_ANALISTA"),
    "Auditor": ("auditor", "Auditor Demo", "DEMO_PASSWORD_AUDITOR"),
    "Inversionista": ("inversionista", "Inversionista Demo", "DEMO_PASSWORD_INVERSIONISTA"),
}


class Command(BaseCommand):
    help = "Crea o actualiza un usuario de demostración por cada rol (idempotente)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            help="Contraseña común para los cuatro usuarios. Sin ella se usan DEMO_PASSWORD_<ROL>.",
        )

    def _claves(self, comun):
        claves, faltantes = {}, []
        for rol, (_, _, variable) in USUARIOS_DEMO.items():
            clave = comun or os.environ.get(variable, "").strip()
            if not clave:
                faltantes.append(variable)
            claves[rol] = clave
        if faltantes:
            raise CommandError(
                "Falta la contraseña. Usa --password o define: " + ", ".join(faltantes)
            )
        return claves

    def handle(self, *args, **opciones):
        claves = self._claves(opciones.get("password"))

        with transaction.atomic():
            for rol, (prefijo, nombre, _) in USUARIOS_DEMO.items():
                email = f"{prefijo}.demo@{DOMINIO}"
                usuario = Usuario.objects.filter(email=email).first() or Usuario(
                    username=f"{prefijo}.demo", email=email
                )
                usuario.nombre = nombre
                usuario.apellido_paterno = "Demo"
                try:
                    validate_password(claves[rol], user=usuario)
                except ValidationError as error:
                    raise CommandError(f"Contraseña inválida para {rol}: {' '.join(error.messages)}")
                usuario.set_password(claves[rol])
                usuario.activo = True
                usuario.is_active = True
                creado = usuario.pk is None
                usuario.save()

                grupo, _ = Group.objects.get_or_create(name=rol)
                # set() y no add(): la señal post_save asigna Inversionista a todo usuario nuevo.
                usuario.groups.set([grupo])

                accion = "creado" if creado else "actualizado"
                self.stdout.write(self.style.SUCCESS(f"{rol}: {email} ({accion})"))
