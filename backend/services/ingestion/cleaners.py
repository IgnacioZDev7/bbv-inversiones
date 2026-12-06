CAMPOS_TOTALES = (
    'total_activo_corriente',
    'total_activo_no_corriente',
    'total_activo',
    'total_pasivo_corriente',
    'total_pasivo_no_corriente',
    'total_pasivo',
    'total_patrimonio',
)

CAMPOS_PASIVO = (
    'total_pasivo_corriente',
    'total_pasivo_no_corriente',
    'total_pasivo',
)

CAMPOS_PATRIMONIO = ('total_patrimonio',)

# Las cuentas de activo empiezan con "1" en todos los planes de cuentas de la BBV
# (11100, 1010000, 1110...).
PREFIJO_CUENTAS_ACTIVO = '1'

# Tolerancia por redondeos en la ecuación contable (en la unidad del reporte).
TOLERANCIA_CONTABLE = 1

# Cambios de signo que se prueban para sugerir una corrección de un balance
# descuadrado: (invertir pasivo, invertir patrimonio, descripción).
COMBINACIONES_DE_SIGNO = (
    (True, False, 'del pasivo'),
    (False, True, 'del patrimonio'),
    (True, True, 'del pasivo y del patrimonio'),
)


def descuadre_contable(activo, pasivo, patrimonio):
    """Activo − (Pasivo + Patrimonio); cero en un balance cuadrado."""
    return activo - (pasivo + patrimonio)


def _redondear(valor):
    return round(valor, 2)


class DataCleaner:
    """Valida los totales extraídos del PDF sin modificarlos.

    Nunca invierte signos: los totales y las cuentas se conservan tal como
    figuran en el PDF. Devuelve, además de las observaciones, los motivos por
    los que el reporte debe quedar EN REVISIÓN (pasivo total negativo o
    ecuación contable descuadrada) y, si un cambio de signo de pasivo y/o
    patrimonio haría cuadrar el balance, una sugerencia que no se aplica.
    """

    def __init__(self, multiplier=1):
        # Los valores ya vienen en su magnitud real
        self.multiplier = multiplier

    def _observar_activos_negativos(self, cuentas):
        """Las cuentas de activo negativas no se descartan: se marcan para revisión."""
        observaciones = []
        for cuenta in cuentas:
            if cuenta['codigo'].startswith(PREFIJO_CUENTAS_ACTIVO) and cuenta['valor'] < 0:
                observaciones.append(
                    f"Cuenta de activo {cuenta['codigo']} ({cuenta['nombre']}) con valor "
                    f"negativo {cuenta['valor']}: requiere revisión."
                )
        return observaciones

    def _sugerir_cambios_de_signo(self, valores):
        """Combinaciones de cambio de signo que harían cuadrar la ecuación contable."""
        activo = valores['total_activo']
        sugerencias = []
        for invertir_pasivo, invertir_patrimonio, descripcion in COMBINACIONES_DE_SIGNO:
            pasivo = -valores['total_pasivo'] if invertir_pasivo else valores['total_pasivo']
            patrimonio = -valores['total_patrimonio'] if invertir_patrimonio else valores['total_patrimonio']
            diferencia = abs(descuadre_contable(activo, pasivo, patrimonio))
            if diferencia > TOLERANCIA_CONTABLE:
                continue
            campos = (CAMPOS_PASIVO if invertir_pasivo else ()) + (
                CAMPOS_PATRIMONIO if invertir_patrimonio else ()
            )
            sugerencias.append({
                'descripcion': (
                    f'Si se invierte el signo {descripcion}, se cumple '
                    f'Activo = Pasivo + Patrimonio (Activo={activo}, '
                    f'Pasivo={pasivo}, Patrimonio={patrimonio}, '
                    f'Diferencia={_redondear(diferencia)}). No se aplicó: '
                    'requiere confirmación manual.'
                ),
                'valores_sugeridos': {
                    campo: -valores[campo] for campo in campos if valores.get(campo) is not None
                },
            })
        return sugerencias

    def _revisar_pasivo_y_patrimonio(self, valores):
        """Motivos de revisión, observaciones y sugerencias de pasivo/patrimonio."""
        motivos, observaciones, sugerencias = [], [], []
        activo = valores.get('total_activo')
        pasivo = valores.get('total_pasivo')
        patrimonio = valores.get('total_patrimonio')

        if pasivo is not None and pasivo < 0:
            motivos.append(
                f'El total del pasivo es negativo ({pasivo}); un pasivo total '
                'negativo no es posible.'
            )

        if patrimonio is not None and patrimonio < 0:
            observaciones.append(
                f'El total del patrimonio es negativo ({patrimonio}): puede deberse a '
                'pérdidas acumuladas mayores al capital; se conserva el valor del PDF.'
            )

        if None not in (activo, pasivo, patrimonio):
            diferencia = abs(descuadre_contable(activo, pasivo, patrimonio))
            if diferencia > TOLERANCIA_CONTABLE:
                motivos.append(
                    'La ecuación contable no cuadra con los valores del PDF: '
                    f'Activo={activo}, Pasivo+Patrimonio={_redondear(pasivo + patrimonio)}, '
                    f'Diferencia={_redondear(diferencia)}.'
                )
                sugerencias = self._sugerir_cambios_de_signo(valores)

        return motivos, observaciones, sugerencias

    def clean(self, raw_data, cuentas=None):
        """Valida los valores extraídos.

        ``success`` es falso solo si el activo total es nulo o no positivo
        (ERROR). Si ``motivos_revision`` no está vacío el reporte debe quedar
        EN REVISIÓN; ``sugerencias`` lista los cambios de signo que harían
        cuadrar el balance (nunca se aplican).
        """
        cuentas = list(cuentas or [])
        cleaned = {}

        for campo in CAMPOS_TOTALES:
            val = raw_data.get(campo)

            if val is not None:
                cleaned[campo] = val * self.multiplier
            else:
                cleaned[campo] = None

        # Validación básica
        if not cleaned.get('total_activo') or cleaned['total_activo'] <= 0:
            return {
                'success': False,
                'error': (
                    'Falla de validación: '
                    'total_activo es nulo o menor/igual a cero.'
                )
            }

        motivos, observaciones, sugerencias = self._revisar_pasivo_y_patrimonio(cleaned)

        return {
            'success': True,
            'valores_limpios': cleaned,
            'cuentas': cuentas,
            'observaciones': observaciones + self._observar_activos_negativos(cuentas),
            'motivos_revision': motivos,
            'sugerencias': sugerencias,
        }
