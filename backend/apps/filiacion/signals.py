from django.dispatch import Signal

# Se emite (on_commit) cuando un paciente pasa a alerta roja.
# Argumentos: pretriaje, paciente, usuario.
# PKG-02 (Citas) se suscribe para: notificación prioritaria al especialista
# (TB_NOTIFICACIONES_CITAS, tipo_evento=ALERTA_ROJA) y marcar alerta_roja_activa
# / bloquear modalidad VIRTUAL en citas futuras.
alerta_roja_activada = Signal()
