CAMPOS_TOTALES = (
    'total_activo_corriente',
    'total_activo_no_corriente',
    'total_activo',
    'total_pasivo_corriente',
    'total_pasivo_no_corriente',
    'total_pasivo',
    'total_patrimonio',
)

CAMPOS_PASIVO_Y_PATRIMONIO = (
    'total_pasivo_corriente',
    'total_pasivo_no_corriente',
    'total_pasivo',
    'total_patrimonio',
)

# Las cuentas de activo empiezan con "1" en todos los planes de cuentas de la BBV
# (11100, 1010000, 1110...).
PREFIJO_CUENTAS_ACTIVO = '1'

# Tolerancia por redondeos en la ecuación contable (en la unidad del reporte).
TOLERANCIA_CONTABLE = 1


def descuadre_contable(activo, pasivo, patrimonio):
    """Activo − (Pasivo + Patrimonio); cero en un balance cuadrado."""
    return activo - (pasivo + patrimonio)


class DataCleaner:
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

    def _normalizar_saldos_acreedores(self, cleaned):
        """Algunos emisores (p. ej. MSC 2025-T3) publican pasivo y patrimonio con
        signo menos (saldos acreedores), de modo que Activo + Pasivo + Patrimonio = 0.
        Para el análisis se invierte el signo de esos totales (las cuentas se
        guardan tal como figuran en el PDF) y se deja una observación.
        """
        activo = cleaned.get('total_activo')
        pasivo = cleaned.get('total_pasivo')
        patrimonio = cleaned.get('total_patrimonio')
        if None in (activo, pasivo, patrimonio) or pasivo >= 0 or patrimonio >= 0:
            return []
        if abs(activo + pasivo + patrimonio) > TOLERANCIA_CONTABLE:
            return []
        for campo in CAMPOS_PASIVO_Y_PATRIMONIO:
            if cleaned.get(campo) is not None:
                cleaned[campo] = -cleaned[campo]
        return [
            'El PDF presenta pasivo y patrimonio con signo negativo (saldos acreedores); '
            'se invirtió el signo de esos totales para el análisis.'
        ]

    def clean(self, raw_data, cuentas=None):
        """Valida y limpia los valores extraídos."""
        cuentas = list(cuentas or [])
        cleaned = {}

        for campo in CAMPOS_TOTALES:
            val = raw_data.get(campo)

            if val is not None:
                cleaned[campo] = val * self.multiplier
            else:
                cleaned[campo] = None

        observaciones = self._normalizar_saldos_acreedores(cleaned)

        # Validación básica
        if not cleaned.get('total_activo') or cleaned['total_activo'] <= 0:
            return {
                'success': False,
                'error': (
                    'Falla de validación: '
                    'total_activo es nulo o menor/igual a cero.'
                )
            }

        # Validación contable
        total_activo = cleaned.get('total_activo')
        total_pasivo = cleaned.get('total_pasivo')
        total_patrimonio = cleaned.get('total_patrimonio')

        if (
            total_activo is not None and
            total_pasivo is not None and
            total_patrimonio is not None
        ):
            diferencia = abs(descuadre_contable(total_activo, total_pasivo, total_patrimonio))

            if diferencia > TOLERANCIA_CONTABLE:
                return {
                    'success': False,
                    'error': (
                        f'Balance inconsistente. '
                        f'Activo={total_activo}, '
                        f'Pasivo+Patrimonio={total_pasivo + total_patrimonio}, '
                        f'Diferencia={diferencia}'
                    )
                }

        return {
            'success': True,
            'valores_limpios': cleaned,
            'cuentas': cuentas,
            'observaciones': observaciones + self._observar_activos_negativos(cuentas),
        }
