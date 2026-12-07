"""
Catálogo inicial CIE-10 (subconjunto pediátrico / salud mental / lenguaje / nutrición).

No existe tabla de catálogo en las 27 tablas de Vitalis_BD, por lo que se sirve desde memoria.
Para el catálogo completo (~14 000 códigos): TB_CATALOGO_CIE10 + índice GIN pg_trgm,
manteniendo la misma función `buscar()` como interfaz.
"""
import unicodedata

CATALOGO = (
    ("A09", "Diarrea y gastroenteritis de presunto origen infeccioso"),
    ("D50.9", "Anemia por deficiencia de hierro sin otra especificación"),
    ("E44.0", "Desnutrición proteicocalórica moderada"),
    ("E46", "Desnutrición proteicocalórica, no especificada"),
    ("E61.1", "Deficiencia de hierro"),
    ("E66.0", "Obesidad debida a exceso de calorías"),
    ("E66.9", "Obesidad, no especificada"),
    ("F32.0", "Episodio depresivo leve"),
    ("F32.1", "Episodio depresivo moderado"),
    ("F40.1", "Fobias sociales"),
    ("F41.1", "Trastorno de ansiedad generalizada"),
    ("F43.2", "Trastornos de adaptación"),
    ("F50.0", "Anorexia nerviosa"),
    ("F70.0", "Retraso mental leve"),
    ("F80.0", "Trastorno específico de la pronunciación"),
    ("F80.1", "Trastorno de la expresión del lenguaje"),
    ("F80.2", "Trastorno de la recepción del lenguaje"),
    ("F81.0", "Trastorno específico de la lectura"),
    ("F81.2", "Trastorno específico del cálculo"),
    ("F82", "Trastorno específico del desarrollo de la función motriz"),
    ("F84.0", "Autismo infantil"),
    ("F84.1", "Autismo atípico"),
    ("F84.5", "Síndrome de Asperger"),
    ("F88", "Otros trastornos del desarrollo psicológico"),
    ("F89", "Trastorno del desarrollo psicológico, no especificado"),
    ("F90.0", "Trastorno de la actividad y de la atención"),
    ("F90.1", "Trastorno hipercinético de la conducta"),
    ("F91.3", "Trastorno oposicionista desafiante"),
    ("F93.0", "Trastorno de ansiedad de separación en la infancia"),
    ("F95.1", "Trastorno de tics crónicos motores o vocales"),
    ("F98.0", "Enuresis no orgánica"),
    ("F98.5", "Tartamudez [espasmofemia]"),
    ("G40.9", "Epilepsia, tipo no especificado"),
    ("G80.9", "Parálisis cerebral infantil, no especificada"),
    ("H10.9", "Conjuntivitis, no especificada"),
    ("H66.9", "Otitis media, no especificada"),
    ("J00", "Rinofaringitis aguda [resfriado común]"),
    ("J02.9", "Faringitis aguda, no especificada"),
    ("J03.9", "Amigdalitis aguda, no especificada"),
    ("J06.9", "Infección aguda de las vías respiratorias superiores, no especificada"),
    ("J20.9", "Bronquitis aguda, no especificada"),
    ("J45.9", "Asma, no especificada"),
    ("K59.0", "Estreñimiento"),
    ("L20.9", "Dermatitis atópica, no especificada"),
    ("N39.0", "Infección de vías urinarias, sitio no especificado"),
    ("Q90.9", "Síndrome de Down, no especificado"),
    ("R47.0", "Disfasia y afasia"),
    ("R50.9", "Fiebre, no especificada"),
    ("R56.0", "Convulsiones febriles"),
    ("R62.0", "Retraso en el logro de etapas del desarrollo"),
    ("R63.3", "Dificultades y mala administración de la alimentación"),
    ("Z00.1", "Control de salud de rutina del niño"),
    ("Z71.3", "Consulta y supervisión dietéticas"),
)


def _norm(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


_INDICE = tuple((cod, desc, _norm(cod), _norm(desc)) for cod, desc in CATALOGO)


def buscar(termino: str, limite: int = 15) -> list[dict]:
    q = _norm((termino or "").strip())
    if not q:
        return []
    tokens = q.split()
    candidatos = []
    for cod, desc, ncod, ndesc in _INDICE:
        if ncod.startswith(q):
            candidatos.append((0, 0, cod, desc))
        elif all(t in ndesc or t in ncod for t in tokens):
            candidatos.append((1, ndesc.find(tokens[0]), cod, desc))
    candidatos.sort()
    return [
        {"codigo": cod, "descripcion": desc, "sistema": "CIE10"}
        for _, _, cod, desc in candidatos[:limite]
    ]


def descripcion_de(codigo: str) -> str | None:
    codigo = (codigo or "").strip().upper()
    for cod, desc in CATALOGO:
        if cod == codigo:
            return desc
    return None
