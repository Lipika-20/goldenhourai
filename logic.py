"""CO4 + CO5: First-order logic facts/rules, unification and backward chaining."""
import itertools
_counter = itertools.count()

def is_var(t): return isinstance(t, str) and t.startswith("?")

def walk(t, s):
    while is_var(t) and t in s: t = s[t]
    return t

def unify(a, b, s):
    if s is None: return None
    a, b = walk(a, s), walk(b, s)
    if a == b: return s
    if is_var(a): return {**s, a: b}
    if is_var(b): return {**s, b: a}
    if isinstance(a, tuple) and isinstance(b, tuple) and len(a) == len(b):
        for x, y in zip(a, b):
            s = unify(x, y, s)
            if s is None: return None
        return s
    return None

def _rename(rule):
    n = next(_counter)
    sub = lambda t: tuple(f"{x}_{n}" if is_var(x) else x for x in t)
    head, body = rule
    return sub(head), [sub(g) for g in body]

def prove(goals, s, facts, rules):
    """Backward chaining: yields every substitution that proves all goals."""
    if not goals:
        yield s; return
    first, rest = goals[0], goals[1:]
    for f in facts:
        s2 = unify(first, f, s)
        if s2 is not None:
            yield from prove(rest, s2, facts, rules)
    for r in rules:
        head, body = _rename(r)
        s2 = unify(first, head, s)
        if s2 is not None:
            yield from prove(body + rest, s2, facts, rules)

def holds(goal, facts, rules):
    return next(prove([goal], {}, facts, rules), None) is not None

def query(goal, var, facts, rules):
    """All distinct values of `var` for which goal is provable."""
    out = []
    for s in prove([goal], {}, facts, rules):
        v = walk(var, s)
        if v not in out: out.append(v)
    return out

# Rules: (head, [body...]).  Variables start with '?'
RULES = [
    # Safety red flags: these override the LLM and escalate immediately
    (("RedFlag", "?p"), [("Symptom", "?p", "unconscious")]),
    (("RedFlag", "?p"), [("Symptom", "?p", "not_breathing")]),
    (("RedFlag", "?p"), [("Symptom", "?p", "severe_bleeding")]),
    (("RedFlag", "?p"), [("Symptom", "?p", "seizure")]),
    (("RedFlag", "?p"), [("Symptom", "?p", "vomiting_blood")]),
    (("RedFlag", "?p"), [("Symptom", "?p", "head_injury"), ("Symptom", "?p", "vomiting")]),
    (("RedFlag", "?p"), [("Symptom", "?p", "head_injury"), ("Symptom", "?p", "confusion")]),
    # Suspected condition
    (("Suspect", "?p", "trauma"), [("Symptom", "?p", "head_injury")]),
    (("Suspect", "?p", "cardiac"), [("Symptom", "?p", "chest_pain"), ("Symptom", "?p", "sweating")]),
    (("Suspect", "?p", "cardiac"), [("Symptom", "?p", "chest_pain"), ("AgeOver40", "?p")]),
    (("Suspect", "?p", "stroke"), [("Symptom", "?p", "facial_droop")]),
    (("Suspect", "?p", "stroke"), [("Symptom", "?p", "slurred_speech")]),
    (("Suspect", "?p", "stroke"), [("Symptom", "?p", "one_sided_weakness")]),
    (("Suspect", "?p", "trauma"), [("Symptom", "?p", "severe_bleeding")]),
    (("Suspect", "?p", "trauma"), [("Symptom", "?p", "injury")]),
    (("Suspect", "?p", "burns"), [("Symptom", "?p", "burn")]),
    (("Suspect", "?p", "breathing"), [("Symptom", "?p", "breathlessness")]),
    # Critical severity
    (("Critical", "?p"), [("RedFlag", "?p")]),
    (("Critical", "?p"), [("Suspect", "?p", "stroke")]),
    (("Critical", "?p"), [("Suspect", "?p", "cardiac"), ("Symptom", "?p", "sweating")]),
    # Capability-aware hospital matching (CO5 backward chaining)
    (("CanTreat", "?h", "?c"), [("Needs", "?c", "?s"), ("HasSpecialty", "?h", "?s")]),
]

NEEDS = [("Needs", "cardiac", "cardiology"), ("Needs", "stroke", "neurology"),
         ("Needs", "trauma", "trauma"), ("Needs", "burns", "burns"),
         ("Needs", "breathing", "respiratory"), ("Needs", "other", "general")]