from django.dispatch import Signal

# F15 → B7: la cita pasó a EN_ATENCION; habilitar apertura de evolución clínica.
cita_en_atencion = Signal()
# F17 → B7: se agendó una cita con pre-triaje en Alerta Roja.
alerta_roja_detectada = Signal()
# F18 → B9: cita ATENDIDA elegible para liquidación de honorarios.
cita_atendida = Signal()
