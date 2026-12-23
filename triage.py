"""CO2: triage decision tree searched with BFS (find category) and DFS (find most specific leaf).
Severity levels: critical (call 108) > urgent (go to hospital now) > minor (see a doctor / home care)."""
from collections import deque

TREE = {"name": "root", "children": [
    {"name": "cardiac", "keywords": ["chest pain", "chest tight", "heart attack", "palpitation", "left arm"],
     "children": [
         {"name": "cardiac_critical", "severity": "critical", "keywords": ["sweat", "breathless", "radiat", "faint", "left arm", "jaw", "crushing"]},
         {"name": "cardiac_urgent", "severity": "urgent", "keywords": [], "default": True}]},
    {"name": "stroke", "keywords": ["stroke", "face droop", "facial droop", "slurred", "cannot speak", "one side", "numb"],
     "children": [
         {"name": "stroke_critical", "severity": "critical", "keywords": ["sudden", "droop", "slurred", "one side"]},
         {"name": "stroke_urgent", "severity": "urgent", "keywords": [], "default": True}]},
    {"name": "trauma", "keywords": ["accident", "bleeding", "fracture", "broken", "fell", "head injury", "crash", "stab",
                                    "hit his head", "hit her head", "hit my head", "hit their head", "hit head", "hit the head", "banged his head", "banged her head",
                                    "cut", "sprain", "twisted", "bruise", "scrape", "blood loss", "lots of blood", "too much blood", "losing blood", "hit his head", "hit her head", "hit head"],
     "children": [
         {"name": "trauma_critical", "severity": "critical", "keywords": ["heavily", "head injury", "unconscious", "crash", "stab", "knife wound", "knife attack", "gunshot", "severe accident", "serious accident", "major accident", "bad accident",
                                                                     "road accident", "hit by a car", "hit by a truck", "hit by a bus", "run over"]},
         {"name": "trauma_minor", "severity": "minor", "keywords": ["small cut", "minor cut", "cut my finger", "cut his finger", "cut her finger", "finger cut", "paper cut", "bruise", "sprain", "twisted", "scrape", "scratch"]},
         {"name": "trauma_urgent", "severity": "urgent", "keywords": [], "default": True}]},
    {"name": "burns", "keywords": ["burn", "scald", "fire", "hot oil", "hot water", "hot tea", "hot milk", "boiling", "spilled hot"],
     "children": [
         {"name": "burns_critical", "severity": "critical", "keywords": ["face", "large", "electric", "chemical", "whole"]},
         {"name": "burns_minor", "severity": "minor", "keywords": ["small", "minor", "arm", "hand", "finger", "foot", "leg", "blister"]},
         {"name": "burns_urgent", "severity": "urgent", "keywords": [], "default": True}]},
    {"name": "breathing", "keywords": ["breathe", "breathless", "short of breath", "shortness of breath", "swallowed", "choking", "asthma", "wheez"],
     "children": [
         {"name": "breathing_critical", "severity": "critical", "keywords": ["cannot", "can't", "cant", "blue", "choking", "severe"]},
         {"name": "breathing_urgent", "severity": "urgent", "keywords": [], "default": True}]},
    {"name": "mild", "keywords": ["headache", "head hurts", "fever", "cold", "cough", "sore throat", "stomach", "nausea",
                                  "vomit", "mild", "a little", "dizzy"],
     "children": [
         {"name": "mild_urgent", "severity": "urgent", "keywords": ["severe", "worst", "unbearable", "a lot", "very high",
                                                                   "blood", "baby", "infant", "newborn", "high fever", "stiff neck", "confus", "weeks"]},
         {"name": "mild_minor", "severity": "minor", "keywords": [], "default": True}]},
]}

RANK = {"critical": 2, "urgent": 1, "minor": 0}

def _score(node, text):
    return sum(1 for k in node.get("keywords", []) if k in text)

def bfs_category(text, tree=TREE):
    """Level-order search; returns the best-matching first-level category node (or None)."""
    q, best, best_score = deque([tree]), None, 0
    while q:
        node = q.popleft()
        s = _score(node, text)
        if node["name"] != "root" and node.get("children") and s > best_score:
            best, best_score = node, s
        q.extend(node.get("children", []))
    return best

def dfs_leaf(node, text):
    """Depth-first descent to leaves. Safety first: any critical keyword hit wins;
    otherwise the best keyword match; otherwise the category's default leaf."""
    leaves, stack = [], list(node.get("children", []))
    while stack:
        n = stack.pop()
        if n.get("children"): stack.extend(n["children"])
        else: leaves.append(n)
    hits = [(_score(l, text), RANK.get(l.get("severity"), 0), l) for l in leaves]
    hits = [h for h in hits if h[0] > 0]
    crit = [h for h in hits if h[2]["severity"] == "critical"]
    if crit: return max(crit, key=lambda h: h[0])[2]
    if hits: return max(hits, key=lambda h: (h[0], h[1]))[2]
    return next(l for l in leaves if l.get("default"))

def triage(text):
    text = text.lower()
    cat = bfs_category(text)
    if cat is None:
        return {"category": "other", "severity": "unknown", "confidence": "low", "path": ["root"]}
    leaf = dfs_leaf(cat, text)
    return {"category": cat["name"], "severity": leaf["severity"], "confidence": "high",
            "path": ["root", cat["name"], leaf["name"]]}