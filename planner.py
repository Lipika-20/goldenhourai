"""CO5: action planner. The plan depends on severity: not every case needs an ambulance."""
FIRST_AID = {
    "cardiac": ["Sit the person upright and keep them calm and still; loosen tight clothing.",
                "Do not let them walk or climb stairs. Ask the 108 operator whether to give aspirin.",
                "If they become unresponsive and stop breathing normally, start hands-only CPR (hard and fast, centre of chest, 100-120/min)."],
    "stroke": ["Note the exact time symptoms started and tell the 108 operator.",
               "Give nothing to eat, drink or swallow. Keep the head slightly raised.",
               "If drowsy, lay them on their side."],
    "trauma": ["Press firmly on any bleeding with a clean cloth and keep pressing.",
               "Do not move them if a head, neck or back injury is possible. Do not remove embedded objects."],
    "burns": ["Cool the burn under clean running water for 20 minutes.",
              "Remove rings or tight items near the burn. Cover loosely with a clean cloth. No ice, butter or creams.",
              "Do not burst any blisters."],
    "breathing": ["Sit them upright and loosen clothing; keep the area ventilated.",
                  "Use their prescribed inhaler if they have one. If choking, ask the 108 operator to guide you."],
    "mild": ["Let them rest and sip water if they are awake and able to swallow.",
             "Do not give medicines to a child without a doctor's advice."],
    "other": ["Stay with the person, keep them still and comfortable.", "Give nothing to eat or drink."],
}
SPECIALIST = {"cardiac": "Cardiologist (heart specialist)", "stroke": "Neurologist",
              "trauma": "Orthopaedic / trauma surgeon", "burns": "Plastic and burns surgeon",
              "breathing": "Pulmonologist / emergency physician", "mild": "General physician",
              "other": "Emergency physician / general physician"}
WARN = ("Call 108 immediately if: breathing becomes difficult, they faint or become confused, "
        "bleeding will not stop, pain becomes severe, or they get worse.")

def make_plan(category, severity, hospital, zone, eta):
    aid = FIRST_AID.get(category, FIRST_AID["other"])
    where = f"{hospital['name']} (about {eta} min away)" if hospital else None
    if severity == "critical":
        steps = ["Call 108 now (ambulance). Tell them: what happened, the patient's age, and that this looks critical."]
        steps.append(f"Share your live location with 108 and a family member (you are near {zone})." if zone
                     else "Tell the 108 operator your exact address or nearest landmark.")
        steps += aid
        if where: steps.append(f"Pre-alert {hospital['name']} with a short, anonymised summary so they prepare.")
        steps.append("Keep your phone line free and stay with the patient until help arrives.")
    elif severity == "urgent":
        steps = ["Get the person to a hospital now. Ask someone to drive, and do not let the patient drive. "
                 "Call 108 if they cannot be moved safely or get worse."]
        steps += aid
        steps.append(f"Head to {where}. Call ahead if you can." if where else "Go to the nearest hospital emergency department.")
        steps.append(WARN)
    elif severity == "minor":
        steps = list(aid)
        steps.append(f"This does not look like it needs an ambulance. See a doctor today, for example at {where}." if where
                     else "This does not look like it needs an ambulance. See a doctor today at a nearby clinic.")
        steps.append(WARN)
    else:
        steps = ["I am not sure how serious this is. If in any doubt, call 108 or see a doctor now."] + aid + [WARN]
    return steps
