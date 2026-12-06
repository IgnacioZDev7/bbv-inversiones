"""Escalado robusto por variable (mediana y rango intercuartílico).

Se ajusta SOLO con las ventanas de entrenamiento de cada corrida (rezagos y
objetivos válidos). Es robusto porque las variaciones tienen colas pesadas
(bases chicas); la mediana y el IQR no se dejan arrastrar por los extremos.
"""
import numpy as np

ESCALA_MINIMA = 1e-6


class EscaladorRobusto:
    def __init__(self, centro=None, escala=None):
        self.centro = None if centro is None else np.asarray(centro, float)
        self.escala = None if escala is None else np.asarray(escala, float)

    def ajustar(self, ventanas):
        valores = np.concatenate([
            ventanas.rezagos.reshape(-1, 3),
            ventanas.objetivos.reshape(-1, 3),
        ])
        self.centro = np.nanmedian(valores, axis=0)
        q75, q25 = np.nanpercentile(valores, [75, 25], axis=0)
        escala = (q75 - q25) / 1.349  # equivale a la desviación estándar en una normal
        respaldo = np.nanstd(valores, axis=0)
        escala = np.where(escala > ESCALA_MINIMA, escala, respaldo)
        self.escala = np.where(escala > ESCALA_MINIMA, escala, 1.0)
        return self

    def transformar(self, x):
        return (np.asarray(x, float) - self.centro) / self.escala

    def invertir(self, z):
        return np.asarray(z, float) * self.escala + self.centro

    def a_dict(self):
        return {"tipo": "robusto_mediana_iqr", "centro": self.centro.tolist(), "escala": self.escala.tolist()}

    @classmethod
    def desde_dict(cls, datos):
        return cls(centro=datos["centro"], escala=datos["escala"])
