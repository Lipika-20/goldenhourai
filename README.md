# GoldenHour AI

A Logic-Verified, Capability-Aware Emergency Triage and Hospital Routing Assistant
(BCS515B Artificial Intelligence, Assignment 1, Gopalan College of Engineering and Management)

GoldenHour AI works out how serious an emergency is, finds the best hospital (not just the nearest), and tells the user what to do until help arrives.
It supports triage only. It does not replace a doctor or the 108 ambulance service.

## How it covers the five course outcomes

| CO | Component | File |
|---|---|---|
| CO1 Intelligent agent | Extracts symptoms and age, keeps context, decides the next action | agent.py |
| CO2 BFS/DFS | Searches the triage decision tree | triage.py |
| CO3 A* | Finds the best hospital using time, capacity and capability | routing.py, live.py |
| CO4 FOL | Predicates, facts, rules and unification | logic.py |
| CO5 Reasoning and planning | Backward chaining for who can treat the case; action planner | logic.py, planner.py |

## Innovative features
1. Logic-based safety override: red-flag rules overrule the language model.
2. Capability-aware hospital selection (not distance alone).
3. Three-level severity (critical / urgent / minor) with uncertainty escalation.
4. Privacy masking before any text is sent to the OpenAI API.

## Setup
```
python -m venv venv
venv\Scripts\activate        # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
```

## Run
```
uvicorn main:app --reload     # open http://localhost:8000
```
Optional friendlier wording: set the environment variable OPENAI_API_KEY (never commit your key).

## Modes
- **Live mode:** real hospitals and driving times from OpenStreetMap (needs internet). Enter city, area and street, or use GPS.
- **Offline demo map:** invented hospitals (the reply starts with a DEMO MAP banner), works without internet. For real hospitals use the live boxes; run `python prepare_offline.py` once with internet so the same places also work offline.

## Test your own cases
Add one case per line to `my_cases.txt`, then run `python run_my_cases.py` (add `--full` for whole replies).

## Limitations
Keyword-based symptom extraction; hospital capability in live mode is inferred from names; no real-time bed data; triage rules are not clinically validated.

## Evidence for each course outcome
Run `python show_cos.py "my father has chest pain and is sweating" Indiranagar` to print what each CO did for one message
(the chat page shows the same under 'How it decided (CO1 to CO5)').

## Voice, doctors and backup hospital
- **Voice:** choose a language (English, Hindi, Kannada, Tamil, Telugu, Malayalam), press the microphone and speak; the answer is also read aloud. Word lists are in `voice.py` (starter set, needs native-speaker review).
- **Doctor to consult, with alternatives:** `doctors.py` (demo roster for the offline map; add verified real doctors in `doctors.csv`).
- **Backup hospital on the route** and **danger words from the recogniser's other guesses**: see `agent.py` and `live.py`.
- **Hospital duty roster:** hospital staff open `/admin` (set `ROSTER_ADMIN_KEY` first) and enter their own on-call doctors, day and night; the chatbot shows them and warns when a roster is more than 48 hours old.
- Checks: `python test_features.py`