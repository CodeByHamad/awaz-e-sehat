from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Option:
    key: str
    name: str
    category: str
    strength: str
    formulation: str
    purpose: str
    usage: str
    side_effects: str
    reference: str
    symptoms: frozenset[str]
    allergies: str
    conditions: str
    medicines: str
    brands: tuple[str, ...] = ()
    weight_required: bool = False
    eligible_price_search: bool = False


CATALOG = (
    Option("saline", "Sodium chloride", "Plain nasal saline", "0.65%", "Nasal spray",
           "Moistens irritated nasal passages.", "Use only in the nose per the product label. Avoid sharing the nozzle.",
           "Stop use and ask a pharmacist if you have irritation or a reaction.",
           "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=3247ae7d-554f-baab-e063-6294a90aa3ec",
           frozenset({"Runny nose"}), r"saline|sodium chloride|benzalkonium|benzyl alcohol", "",
           r"saline|sodium chloride|nasal (?:spray|drops)", eligible_price_search=True),
    Option("paracetamol", "Paracetamol", "Pain reliever and fever reducer", "500 mg", "Single-ingredient oral tablet",
           "May temporarily relieve fever, headache or sore throat.",
           "Confirm suitability and follow the pharmacy product label.",
           "Serious reactions are rare. Too much paracetamol can damage the liver.",
           "https://www.nhs.uk/medicines/paracetamol-for-adults/",
           frozenset({"Fever", "Headache", "Sore throat"}), r"paracetamol|acetaminophen|panadol|tylenol|calpol",
           r"kidney|liver|renal|hepatic|binge drink|alcohol dependence",
           r"paracetamol|acetaminophen|panadol|tylenol|calpol|warfarin|flucloxacillin|cold|flu remedy|rifamp|carbamazepine|phenytoin|phenobarb",
           ("Panadol",), weight_required=True, eligible_price_search=True),
    Option("cetirizine", "Cetirizine", "Antihistamine", "10 mg", "Single-ingredient oral tablet",
           "May ease sneezing, itching and a runny nose due to allergies.",
           "Follow the product directions. Avoid driving if it makes you drowsy.",
           "Sleepiness, headache and dry mouth are possible.",
           "https://www.nhs.uk/medicines/cetirizine/",
           frozenset({"Itchy eyes", "Sneezing"}), r"cetirizine|levocetirizine|hydroxyzine|zirtek|zyrtec|piriteze",
           r"kidney|renal|liver|epilep|seizure|urinary retention|difficulty peeing|prostate",
           r"cetirizine|levocetirizine|zirtek|zyrtec|piriteze|loratadine|fexofenadine|antihistamin|diphenhydramine|chlorphen|hydroxyzine|diazepam|clonazepam|opioid",
           ("Zirtek Allergy",), eligible_price_search=True),
    Option("loratadine", "Loratadine", "Antihistamine", "10 mg", "Single-ingredient oral tablet",
           "An alternative for allergy-related sneezing, itching and runny nose.",
           "Check the label and ask a pharmacist to choose one antihistamine.",
           "Headache or sleepiness can occur.",
           "https://www.nhs.uk/medicines/loratadine/",
           frozenset({"Itchy eyes", "Sneezing"}), r"loratadine|desloratadine|clarityn|claritin",
           r"kidney|renal|liver|hepatic|epilep|seizure",
           r"cetirizine|levocetirizine|zirtek|zyrtec|piriteze|loratadine|desloratadine|clarityn|claritin|fexofenadine|antihistamin|diphenhydramine|chlorphen|hydroxyzine|amiodarone|erythromycin|cimetidine",
           ("Clarityn",), eligible_price_search=True),
    Option("alginate", "Alginate-based reflux relief", "Alginate / antacid", "Product-dependent", "Liquid or chewable tablet",
           "May relieve occasional heartburn after eating.",
           "Have a pharmacist check the formulation and explain how to space it from other medicines.",
           "Some products can cause bloating, constipation or diarrhoea.",
           "https://www.nhs.uk/medicines/antacids/",
           frozenset({"Heartburn"}), r"alginate|alginic|gaviscon|bicarbonate|carbonate",
           r"kidney|renal|liver|hepatic|heart failure|hypertension|high blood pressure|salt restriction|low.sodium",
           r".+", ("Gaviscon",), eligible_price_search=True),
    Option("ors", "Oral rehydration salts", "Rehydration", "Product-dependent", "Powder sachet",
           "Helps replace water and salts lost with diarrhoea.",
           "Mix each sachet with the volume of safe drinking water stated on its own packet.",
           "Follow the mixing instructions. Seek help if you cannot drink or keep fluids down.",
           "https://www.nhs.uk/symptoms/diarrhoea-and-vomiting/",
           frozenset({"Diarrhoea"}), r"rehydration salts|dioralyte|glucose allergy",
           r"kidney|renal|heart failure|fluid restriction|salt restriction|diabetes", r"rehydration salts|dioralyte",
           eligible_price_search=True),
    Option("macrogol", "Macrogol", "Osmotic laxative", "Product-dependent", "Powder sachet or oral liquid",
           "May soften hard stools in short-term constipation.",
           "Ask a pharmacist about the formulation and follow the packet directions.",
           "Bloating, wind and diarrhoea can occur.",
           "https://www.nhs.uk/medicines/macrogol/",
           frozenset({"Constipation"}), r"macrogol|polyethylene glycol|movicol|laxido",
           r"bowel obstruction|crohn|ulcerative colitis|heart failure|kidney|renal|salt restriction",
           r".+", ("Movicol", "Laxido")),
    Option("ispaghula", "Ispaghula husk", "Bulk-forming laxative", "Product-dependent", "Granules",
           "May help with uncomplicated constipation when you can drink enough fluids.",
           "Mix with the amount of water on the label and ask a pharmacist about spacing from other medicines.",
           "Wind and bloating can occur.",
           "https://www.nhs.uk/medicines/fybogel-ispaghula-husk/",
           frozenset({"Constipation"}), r"ispaghula|psyllium|fybogel|ispagel",
           r"bowel obstruction|crohn|ulcerative colitis|difficulty swallowing|dysphagia|phenylketonuria|fluid restriction",
           r".+", ("Fybogel", "Ispagel")),
    Option("lactulose", "Lactulose", "Osmotic laxative", "Product-dependent", "Oral liquid",
           "Another option to discuss for hard stools and short-term constipation.",
           "Ask a pharmacist to select one laxative and follow the product label.",
           "Bloating, wind and diarrhoea can occur.",
           "https://www.nhs.uk/medicines/lactulose/",
           frozenset({"Constipation"}), r"lactulose|galactose|fructose",
           r"obstruction|crohn|ulcerative colitis|diverticul|irritable bowel|galactosaemia|diabet|lactose intoler",
           r".+", eligible_price_search=True),
)


def candidates(assessment):
    findings = set(assessment["findings"])
    text = str(assessment.get("symptom_severity", "")).lower()
    if text in {"severe", "shadeed", "شدید"}:
        return []
    condition = assessment.get("condition_key")
    if condition in {"tb_evaluation", "anaemia"}:
        return []
    symptom_context = assessment.get("symptoms", "") + " " + assessment.get("answers", "")
    unrelated = condition in {"rhinitis", "reflux", "diarrhoea", "constipation"}
    pain = {"Headache", "Sore throat"} & findings
    paracetamol_relevant = (not unrelated and bool(pain)
                            and not re.search(r"no (?:pain|discomfort)|not (?:in pain|uncomfortable)", symptom_context, re.I))
    return [
        option for option in CATALOG
        if option.symptoms & findings
        and (option.key not in {"cetirizine", "loratadine"} or condition == "rhinitis")
        and (option.key not in {"macrogol", "ispaghula", "lactulose"} or ("Diarrhoea" not in findings and condition == "constipation"))
        and (option.key != "paracetamol" or paracetamol_relevant)
    ]


def safety_gate(option, age, context, medicines):
    allergies = " ".join(str(context.get(key, "")).lower() for key in ("allergies", "food_allergies"))
    conditions = " ".join(str(context.get(key, "")).lower() for key in ("conditions", "confirmed_conditions"))
    current = " ".join(medicines).lower()
    if re.search(option.allergies, allergies):
        return "contraindicated", "Matches a recorded allergy."
    if option.conditions and re.search(option.conditions, conditions):
        return "review", "A recorded medical condition warrants pharmacist or clinician review."
    if option.medicines and re.search(option.medicines, current):
        return "review", "A current medicine may duplicate the ingredient or need an interaction check."
    if age is None:
        return "needs_information", "What is your date of birth?"
    if age < 18:
        return "review", "Ask a pharmacist for age-appropriate guidance."
    pregnancy = context.get("pregnancy")
    if pregnancy == "pregnant" or context.get("breastfeeding") is True:
        return "review", "Check suitability with a pharmacist during pregnancy or breastfeeding."
    if context.get("gender") != "male" and pregnancy not in {"not_applicable", "not_pregnant"}:
        return "needs_information", "Are you pregnant or breastfeeding, or is this not applicable?"
    if option.weight_required:
        weight = context.get("weight_kg")
        if not weight:
            return "needs_information", "What is your current weight?"
        if weight < 50:
            return "review", "Ask a pharmacist about suitability and dosing for an adult weighing under 50 kg."
    return "appropriate_otc", ""


DOSE_GUIDANCE = {
    "paracetamol": ("Typical adult label: 1–2 tablets (500–1,000 mg) when needed, at least 4 hours apart. Follow the packet limit and never exceed 8 tablets in 24 hours. Check with a clinician before using for more than 3 days.",
                    "https://www.nhs.uk/medicines/paracetamol-for-adults/"),
    "cetirizine": ("Typical adult label: one 10 mg tablet once daily. Check with a pharmacist if it makes you sleepy.",
                   "https://www.nhs.uk/medicines/cetirizine/how-and-when-to-take-cetirizine/"),
    "loratadine": ("Typical adult label: one 10 mg tablet once daily. Choose one antihistamine.",
                   "https://www.nhs.uk/medicines/loratadine/how-and-when-to-take-loratadine/"),
    "saline": ("Use the number of sprays on the packet, as needed for nasal dryness. Use only in the nose.", None),
    "alginate": ("Use the amount on the exact product label. Gaviscon products are commonly taken after meals or at bedtime.",
                 "https://www.nhs.uk/medicines/gaviscon/how-and-when-to-take-gaviscon/"),
    "ors": ("Mix one sachet with the exact water volume on its packet. Sip regularly to replace lost fluids.", None),
    "macrogol": ("Check the product-specific amount and timing with a pharmacist. Separate it from other medicines by at least 1 hour.", None),
    "ispaghula": ("Use the packet amount with the specified water volume. Usually taken after a meal or snack.",
                  "https://www.nhs.uk/medicines/fybogel-ispaghula-husk/how-and-when-to-take-fybogel/"),
    "lactulose": ("Measure the amount on the product label with the supplied cup or spoon. If taking it regularly, use the same times each day.", None),
}


def display(option):
    dose, dose_reference = DOSE_GUIDANCE.get(option.key, (option.usage, None))
    return {
        "id": option.key, "name": option.name, "category": option.category, "strength": option.strength,
        "formulation": option.formulation, "purpose": option.purpose, "usage": option.usage,
        "side_effects": option.side_effects, "brands": list(option.brands), "reference": option.reference,
        "dose_guidance": dose, "dose_reference": dose_reference or option.reference,
        "precautions": ["Check the exact ingredients and mention all current medicines to a pharmacist.",
                        "Follow product instructions. The safety check covers selected risks in the recorded profile."],
        "interaction_warning": " ".join({
            "paracetamol": ["Avoid duplicate paracetamol in cold or flu products. Ask about regular use with warfarin."],
            "cetirizine": ["Alcohol and other sedating medicines can add to drowsiness."],
            "loratadine": ["Check with a pharmacist before combining with other allergy medicines."],
            "alginate": ["Antacids can affect absorption of other medicines. Ask a pharmacist about spacing."],
            "macrogol": ["Ask the pharmacist how to separate it from other medicines."],
            "ispaghula": ["Ask the pharmacist how to separate it from other medicines."],
        }.get(option.key, [])),
        "price_search_supported": option.eligible_price_search,
    }
