# Documentación Sprint 2 - Analytics & IA

## Módulo: Simulador de Inversiones (retirado)

El simulador SVM se retiró. `GET /api/simulator/` y `POST /api/simulator/execute/` responden 404 y la ruta `/investor/simulations` del frontend redirige a `/proyeccion`. Las simulaciones guardadas se conservan en la base de datos y el código anterior queda en el tag `v1-pre-defensa`. Lo reemplaza el módulo de Proyección financiera.

---

## Módulo: Proyección financiera

Proyección a 4 trimestres con bandas de incertidumbre, calculada por una red neuronal. Los endpoints de lectura sirven el resultado precalculado de la versión activa del modelo. Todos requieren sesión y responden 404 si no hay versión activa o si no existe la empresa, el sector o la ejecución pedida.

### Endpoints

| Ruta | Rol | Descripción |
|---|---|---|
| `GET /api/proyeccion/empresas/<codigo>/` | Cualquier rol | Historia real y proyección con bandas de una empresa (código BBV). |
| `GET /api/proyeccion/sectores/<id_sector>/` | Cualquier rol | Variación proyectada (%) por variable y horizonte de las empresas del sector. |
| `GET /api/proyeccion/validacion/` | Cualquier rol | Panel de validación (predicho vs. real): métricas agregadas y empresas. |
| `GET /api/proyeccion/validacion/<codigo>/` | Cualquier rol | Panel de validación de una empresa: series por variable y horizonte. |
| `GET /api/proyeccion/versiones/` | Cualquier rol | Historial de versiones del modelo (fecha, métricas, estado, quién la activó). |
| `POST /api/proyeccion/reentrenar/` | Solo Administrador | Lanza el reentrenamiento campeona/retadora en segundo plano; responde 202 con el `id_ejecucion`. |
| `GET /api/proyeccion/reentrenamientos/<id>/` | Solo Administrador | Estado de una ejecución de reentrenamiento. |

---

## Módulo: Recomendaciones IA

### Endpoints

#### 1. Top Recomendaciones
**Ruta:** `GET /api/recomendaciones/top/`  
**Descripción:** Retorna un ranking de empresas clasificadas por su salud financiera.  
**Clasificaciones:**
- `RECOMENDADA`: Score >= 80.
- `OBSERVAR`: Score entre 50 y 79.
- `RIESGO ALTO`: Score < 50.

---

## Metodología Matemática

### Score de Recomendación
- **Liquidez (30%)**: Basado en `LIQ_CORR`.
- **Solvencia (40%)**: Basado en `END` (Endeudamiento).
- **Crecimiento (30%)**: Basado en la tendencia del patrimonio.
