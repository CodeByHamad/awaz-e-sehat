# Stable API code: (menu label, search term, Marham path, OpenStreetMap pattern)
SPECIALTIES = {
    "Primary care": ("General physician", "primary care doctor", "general-physician", None),
    "Physiotherapy": ("Physiotherapist", "physiotherapist physical therapy clinic", "physiotherapist", r"physiotherap|physical therapy"),
    "Dermatology": ("Dermatologist", "dermatologist skin clinic", "dermatologist", r"dermatolog|skin clinic"),
    "Cardiology": ("Cardiologist", "cardiologist", "cardiologist", r"cardiolog|cardiac|heart clinic"),
    "Dentistry": ("Dentist", "dentist dental clinic", "dentist", r"dentist|dental"),
    "Endocrinology": ("Endocrinologist", "endocrinologist", "endocrinologist", r"endocrinolog|diabetes clinic"),
    "ENT": ("ENT specialist", "ENT specialist", "ent-specialist", r"otorhinolaryng|otolaryng|\bent\b"),
    "Ophthalmology": ("Eye specialist", "ophthalmologist eye clinic", "eye-specialist", r"ophthalmolog|eye clinic"),
    "Gastroenterology": ("Gastroenterologist", "gastroenterologist", "gastroenterologist", r"gastroenterolog|gastro clinic"),
    "Gynecology": ("Gynecologist", "gynecologist", "gynecologist", r"gynaecolog|gynecolog|obstetric"),
    "Neurology": ("Neurologist", "neurologist", "neuro-physician", r"neurolog"),
    "Nutrition": ("Nutritionist / dietitian", "dietitian clinic", "nutritionist", r"dietitian|dietician|nutritionist"),
    "Orthopedics": ("Orthopedic specialist", "orthopedic surgeon", "orthopedic-surgeon", r"orthop[ae]+dic"),
    "Pediatrics": ("Pediatrician", "pediatrician", "pediatrician", r"p[ae]+diatric|children's clinic"),
    "Psychiatry": ("Psychiatrist", "psychiatrist", "psychiatrist", r"psychiatr"),
    "Respiratory": ("Pulmonologist / chest specialist", "pulmonologist respiratory clinic", "pulmonologist", r"pulmonolog|pneumolog|respiratory|chest clinic"),
    "Urology": ("Urologist", "urologist", "urologist", r"urolog"),
    "Pharmacy": ("Pharmacy", "pharmacy", None, None),
    "Urgent care": ("Urgent care", "urgent medical clinic hospital", None, None),
    "Emergency": ("Emergency department", "hospital emergency department", None, None),
}

CONSULTATION_ONLY = {"Urgent care", "Emergency"}


def directory_options():
    return [
        {"id": key, "label": label, "term": term, "marham": marham, "selectable": key not in CONSULTATION_ONLY}
        for key, (label, term, marham, _) in SPECIALTIES.items()
    ]

