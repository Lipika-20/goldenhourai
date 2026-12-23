"""CO5: action planner. The plan depends on severity: not every case needs an ambulance."""
FIRST_AID = {
    "cardiac": ["Sit the person upright and keep them calm and still; loosen tight clothing.",
                "Do not let them walk or climb stairs. Ask the 108 operator or the hospital whether to give aspirin.",
                "If they become unresponsive and stop breathing normally, start hands-only CPR (hard and fast, centre of chest, 100-120/min)."],
    "stroke": ["Note the exact time symptoms started and tell the 108 operator or the hospital.",
               "Give nothing to eat, drink or swallow. Keep the head slightly raised.",
               "If drowsy, lay them on their side."],
    "trauma": ["Press firmly on any bleeding with a clean cloth and keep pressing.",
               "Do not move them if a head, neck or back injury is possible. Do not remove embedded objects."],
    "burns": ["Cool the burn under clean running water for 20 minutes.",
              "Remove rings or tight items near the burn. Cover loosely with a clean cloth. No ice, butter or creams.",
              "Do not burst any blisters."],
    "breathing": ["Sit them upright and loosen clothing; keep the area ventilated.",
                  "Use their prescribed inhaler if they have one. If choking, ask the 108 operator (or the hospital) to guide you."],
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

DRIVE_MAX_MIN = 15   # design parameter (not clinically validated): hospital this close -> driving first is reasonable

def drive_first(severity, must_call, hospital, eta):
    """Critical case that does not need paramedics on scene, and a capable hospital is close:
    going straight there (someone else driving) can be faster than waiting for an ambulance."""
    return (severity == "critical" and not must_call and hospital is not None
            and isinstance(eta, (int, float)) and eta <= DRIVE_MAX_MIN)

def make_plan(category, severity, hospital, zone, eta, must_call=True):
    aid = FIRST_AID.get(category, FIRST_AID["other"])
    where = f"{hospital['name']} (about {eta} min away)" if hospital else None
    if severity == "critical":
        if drive_first(severity, must_call, hospital, eta):
            steps = [f"Fastest option: have another adult drive the patient to {hospital['name']} right now (about {eta} min). "
                     "Do not drive yourself if you are alone with the patient. Call the hospital on the way so they are ready.",
                     "Call 108 at once instead if no one can drive, if the patient becomes unconscious or stops breathing, "
                     "or if an ambulance can reach you faster."]
            steps += aid
            steps.append("Stay with the patient and keep them as calm and still as possible during the journey.")
        else:
            steps = ["Call 108 now (ambulance). Tell them: what happened, the patient's age, and that this looks critical."]
            steps.append(f"Share your live location with 108 and a family member (you are near {zone})." if zone
                         else "Tell the 108 operator your exact address or nearest landmark.")
            if not must_call:
                steps.append("If the ambulance is delayed and another adult can drive, going to the hospital yourselves may be faster.")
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
CLARIFY = ("I want to get this right. Please tell me what happened, the "
           "patient's age, and whether they are awake and breathing normally. "
           "If this is life-threatening, call 108 now.")

def respond(text, state):
    result = plan(text)
    if result.confidence < THRESHOLD:
        if not state.get("asked_clarify"):
            state["asked_clarify"] = True
            return CLARIFY
        result = plan(text, assume_serious=True)   # full plan, assumptions stated
    return format_plan(result)