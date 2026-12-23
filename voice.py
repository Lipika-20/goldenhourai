"""Voice and language support (idea from US 8,908,837: speech keywords are matched to emergency protocols).
Converted to a working feature:
  1. to_english(): a starter lexicon of emergency words in Hindi, Kannada, Tamil, Telugu and Malayalam is turned into the
     English phrases the rule engine already understands. This is deterministic: no language model decides anything.
  2. spoken_summary(): a short spoken answer in the chosen language, built from fixed sentences.
The word lists are a starter set and must be checked by native speakers and tested with real speech."""
import os, re

LANGS = {"en": "en-IN", "hi": "hi-IN", "kn": "kn-IN", "ta": "ta-IN", "te": "te-IN", "ml": "ml-IN"}
NAMES = {"en": "English", "hi": "Hindi", "kn": "Kannada", "ta": "Tamil", "te": "Telugu", "ml": "Malayalam"}

# english phrase the engine understands -> word stems in each language
LEX = {
 "hi": {"chest pain": ["सीने में दर्द", "सीने मे दर्द", "छाती में दर्द", "छाती मे दर्द", "सीने में तकलीफ"],
        "sweating": ["पसीना", "पसीने"], "unconscious": ["बेहोश", "होश नहीं", "होश में नहीं"],
        "can't breathe": ["सांस नहीं ले", "साँस नहीं ले", "दम घुट"], "not breathing": ["सांस बंद", "साँस बंद"],
        "short of breath": ["सांस लेने में तकलीफ", "सांस लेने में दिक्कत", "सांस फूल", "साँस लेने में तकलीफ", "साँस फूल", "दम फूल"],
        "bleeding heavily": ["बहुत खून", "खून बह रहा", "ज्यादा खून", "ज़्यादा खून"], "seizure": ["दौरा", "मिर्गी", "झटके"],
        "burn": ["जल गया", "जल गई", "जल गए", "जला हुआ", "जलने", "झुलस"], "accident": ["दुर्घटना", "एक्सीडेंट", "हादसा"],
        "face drooping": ["चेहरा टेढ़ा", "मुंह टेढ़ा", "चेहरा लटक"], "slurred speech": ["बोलने में दिक्कत", "बोलने में तकलीफ", "लड़खड़"],
        "fever": ["बुखार"], "headache": ["सिर दर्द", "सिरदर्द", "सर दर्द"], "vomiting": ["उल्टी"],
        "head injury": ["सिर में चोट", "सिर पर चोट", "सर में चोट", "सर पर चोट"], "fell down": ["गिर गया", "गिर गई", "गिर पड़"],
        "cough": ["खांसी", "खाँसी"], "stomach pain": ["पेट दर्द", "पेट में दर्द"], "dizzy": ["चक्कर"],
        "father": ["पिताजी", "पिता जी", "पापा", "पिता"], "mother": ["माँ", "मां", "मम्मी", "माता"]},
 "kn": {"chest pain": ["ಎದೆ ನೋವು", "ಎದೆನೋವು", "ಎದೆಯಲ್ಲಿ ನೋವು"], "sweating": ["ಬೆವರು", "ಬೆವರ"],
        "unconscious": ["ಪ್ರಜ್ಞೆ ತಪ್ಪ", "ಪ್ರಜ್ಞೆ ಇಲ್ಲ", "ಎಚ್ಚರ ತಪ್ಪ", "ಪ್ರಜ್ಞಾಹೀನ"],
        "can't breathe": ["ಉಸಿರಾಡಲು ಆಗುತ್ತಿಲ್ಲ", "ಉಸಿರಾಡಲು ಸಾಧ್ಯವಾಗುತ್ತಿಲ್ಲ", "ಉಸಿರು ಕಟ್ಟ"], "not breathing": ["ಉಸಿರಾಡುತ್ತಿಲ್ಲ", "ಉಸಿರು ನಿಂತ"],
        "short of breath": ["ಉಸಿರಾಟದ ತೊಂದರೆ", "ಉಸಿರಾಟದಲ್ಲಿ ತೊಂದರೆ", "ಉಸಿರಾಡಲು ಕಷ್ಟ", "ಏದುಸಿರು"],
        "bleeding heavily": ["ತುಂಬಾ ರಕ್ತ", "ಹೆಚ್ಚು ರಕ್ತ", "ರಕ್ತ ಸುರಿ"], "seizure": ["ಫಿಟ್ಸ್", "ಸೆಳೆತ", "ಅಪಸ್ಮಾರ"],
        "burn": ["ಸುಟ್ಟ", "ಸುಟ್ಟು", "ಸುಡ"], "accident": ["ಅಪಘಾತ", "ಆಕ್ಸಿಡೆಂಟ್"], "face drooping": ["ಮುಖ ಓರೆ", "ಮುಖ ವಾಲ", "ಮುಖ ಒಂದು ಕಡೆ"],
        "slurred speech": ["ಮಾತು ತೊದಲ", "ಮಾತನಾಡಲು ಆಗುತ್ತಿಲ್ಲ", "ಮಾತು ಹೊರಡ"], "fever": ["ಜ್ವರ"], "headache": ["ತಲೆನೋವು", "ತಲೆ ನೋವು"],
        "vomiting": ["ವಾಂತಿ"], "head injury": ["ತಲೆಗೆ ಪೆಟ್ಟು", "ತಲೆಗೆ ಏಟು"], "fell down": ["ಬಿದ್ದ"], "cough": ["ಕೆಮ್ಮು"],
        "stomach pain": ["ಹೊಟ್ಟೆ ನೋವು"], "father": ["ತಂದೆ", "ಅಪ್ಪ"], "mother": ["ತಾಯಿ", "ಅಮ್ಮ"]},
 "ta": {"chest pain": ["நெஞ்சு வலி", "நெஞ்சுவலி", "மார்பு வலி"], "sweating": ["வியர்"],
        "unconscious": ["மயங்கி விழ", "சுயநினைவு இல்ல", "நினைவில்லை"], "can't breathe": ["மூச்சு விட முடியவில்லை", "மூச்சு வரவில்லை"],
        "short of breath": ["மூச்சுத் திணறல்", "மூச்சுத்திணறல்", "மூச்சு திணறல்"], "not breathing": ["மூச்சு நின்று"],
        "bleeding heavily": ["அதிக இரத்தம்", "ரத்தம் கொட்ட", "இரத்தம் கொட்ட", "அதிகமாக ரத்தம்"], "seizure": ["வலிப்பு"],
        "burn": ["தீக்காயம்", "தீயில்", "கொதிக்கும் எண்ணெய்"], "accident": ["விபத்து"], "face drooping": ["முகம் கோணல்", "முகம் கோண"],
        "slurred speech": ["பேச்சு குழற", "பேச முடியவில்லை"], "fever": ["காய்ச்சல்"], "headache": ["தலைவலி", "தலை வலி"],
        "vomiting": ["வாந்தி"], "head injury": ["தலையில் அடி", "தலையில் காயம்"], "fell down": ["கீழே விழுந்"], "cough": ["இருமல்"],
        "stomach pain": ["வயிற்று வலி", "வயிறு வலி"], "father": ["அப்பா"], "mother": ["அம்மா"]},
 "te": {"chest pain": ["ఛాతీ నొప్పి", "ఛాతి నొప్పి", "గుండె నొప్పి"], "sweating": ["చెమట"],
        "unconscious": ["స్పృహ తప్పి", "స్పృహ లేదు", "స్పృహలో లేదు", "అపస్మారక"],
        "can't breathe": ["ఊపిరి ఆడట", "శ్వాస తీసుకోలేక", "ఊపిరి తీసుకోలేక"], "not breathing": ["ఊపిరి ఆగిపోయ", "శ్వాస ఆగిపోయ"],
        "short of breath": ["ఊపిరి ఆడకపోవడం", "ఆయాసం", "శ్వాస తీసుకోవడంలో ఇబ్బంది"],
        "bleeding heavily": ["ఎక్కువ రక్తం", "రక్తం కారుతోంది", "రక్తస్రావం"], "seizure": ["ఫిట్స్", "మూర్ఛ"],
        "burn": ["కాలిన", "కాలింది", "కాలి పోయ"], "accident": ["ప్రమాదం", "యాక్సిడెంట్"], "face drooping": ["ముఖం వంకర", "ముఖం ఒకవైపు"],
        "slurred speech": ["మాట ముద్ద", "మాట తడబ", "మాట్లాడలేక"], "fever": ["జ్వరం"], "headache": ["తలనొప్పి", "తల నొప్పి"],
        "vomiting": ["వాంతి"], "head injury": ["తలకు దెబ్బ", "తలకు గాయం"], "fell down": ["కింద పడ", "పడిపోయ"], "cough": ["దగ్గు"],
        "stomach pain": ["కడుపు నొప్పి"], "father": ["నాన్న", "తండ్రి"], "mother": ["అమ్మ", "తల్లి"]},
 "ml": {"chest pain": ["നെഞ്ചുവേദന", "നെഞ്ച് വേദന", "നെഞ്ചിൽ വേദന"], "sweating": ["വിയർപ്പ", "വിയർ"],
        "unconscious": ["ബോധം പോയ", "ബോധമില്ല", "ബോധക്ഷയ"], "can't breathe": ["ശ്വാസം കിട്ടുന്നില്ല", "ശ്വാസം എടുക്കാൻ കഴിയുന്നില്ല"],
        "short of breath": ["ശ്വാസംമുട്ട", "ശ്വാസം മുട്ട", "ശ്വാസതടസ്സ"], "not breathing": ["ശ്വാസം നിലച്ച", "ശ്വസിക്കുന്നില്ല"],
        "bleeding heavily": ["ഒരുപാട് രക്തം", "ധാരാളം രക്തം", "രക്തസ്രാവം", "രക്തം വാർ"], "seizure": ["അപസ്മാര", "ഫിറ്റ്സ്"],
        "burn": ["പൊള്ള"], "accident": ["അപകട"], "face drooping": ["മുഖം കോടി", "മുഖം ഒരു വശത്തേക്ക്"],
        "slurred speech": ["സംസാരം കുഴ", "സംസാരിക്കാൻ കഴിയുന്നില്ല"], "fever": ["പനി"], "headache": ["തലവേദന"],
        "vomiting": ["ഛർദ്ദി", "ഛര്‍ദ്ദി"], "head injury": ["തലയ്ക്ക് അടി", "തലയ്ക്ക് പരിക്ക്"], "fell down": ["വീണ"], "cough": ["ചുമ"],
        "stomach pain": ["വയറുവേദന", "വയറ് വേദന"], "father": ["അച്ഛ", "അപ്പ"], "mother": ["അമ്മ"]},
}
AGE_WORDS = {"hi": "साल|वर्ष", "kn": "ವರ್ಷ", "ta": "வயது|வருடம்", "te": "సంవత్సరాల|ఏళ్ల|ఏళ్ళ", "ml": "വയസ്"}

def to_english(text, lang):
    """Original text plus the English phrases recognised in it (so the English rule engine can work)."""
    if lang == "en" or lang not in LEX: return text
    found = [eng for eng, stems in LEX[lang].items() if any(s in text for s in stems)]
    m = re.search(r"(\d{1,3})\s*(?:" + AGE_WORDS[lang] + ")", text)
    if m: found.append(f"{m.group(1)} years old")
    return text + (" " + ", ".join(found) if found else "")

SPOKEN = {
 "en": {"critical_108": "This looks critical. Call 108 immediately.",
        "critical_drive": "This looks critical. Get the patient to the hospital now. Another adult should drive. Call 108 if no one can drive.",
        "critical_either": "This looks critical. Call 108 now, or go straight to the hospital if another adult can drive.",
        "urgent": "This looks urgent. Go to the hospital now. Call 108 if the patient cannot travel or gets worse.",
        "minor": "This does not look like an emergency, but please see a doctor today.",
        "clarify": "Please tell me what happened, the patient's age, and whether the patient is awake and breathing normally. If it is life threatening, call 108 now.",
        "assumed": "I could not tell what is wrong, so I am treating this as serious. Go to the hospital now, or call 108.",
        "hospital": "Go to {name}, about {eta} minutes away."},
 "hi": {"critical_108": "यह गंभीर आपात स्थिति है। तुरंत 108 पर कॉल करें।",
        "critical_drive": "यह गंभीर आपात स्थिति है। मरीज को अभी अस्पताल ले जाएं। कोई दूसरा व्यक्ति गाड़ी चलाए। अगर कोई गाड़ी न चला सके तो 108 पर कॉल करें।",
        "critical_either": "यह गंभीर आपात स्थिति है। 108 पर कॉल करें, या अगर कोई दूसरा व्यक्ति गाड़ी चला सके तो सीधे अस्पताल जाएं।",
        "urgent": "यह जरूरी मामला है। अभी अस्पताल जाएं। अगर मरीज यात्रा न कर सके या हालत बिगड़े तो 108 पर कॉल करें।",
        "minor": "यह आपात स्थिति नहीं लगती, लेकिन कृपया आज ही डॉक्टर को दिखाएं।",
        "clarify": "कृपया बताएं कि क्या हुआ, मरीज की उम्र क्या है, और क्या मरीज होश में है और सामान्य रूप से सांस ले रहा है। अगर जान को खतरा है तो अभी 108 पर कॉल करें।",
        "assumed": "मुझे समझ नहीं आया कि क्या समस्या है, इसलिए मैं इसे गंभीर मान रहा हूं। अभी अस्पताल जाएं या 108 पर कॉल करें।",
        "hospital": "{name} जाएं, लगभग {eta} मिनट की दूरी पर।"},
 "kn": {"critical_108": "ಇದು ಗಂಭೀರ ತುರ್ತು ಪರಿಸ್ಥಿತಿ. ತಕ್ಷಣ 108 ಗೆ ಕರೆ ಮಾಡಿ.",
        "critical_drive": "ಇದು ಗಂಭೀರ ತುರ್ತು ಪರಿಸ್ಥಿತಿ. ರೋಗಿಯನ್ನು ಈಗಲೇ ಆಸ್ಪತ್ರೆಗೆ ಕರೆದೊಯ್ಯಿರಿ. ಬೇರೊಬ್ಬರು ವಾಹನ ಚಲಾಯಿಸಲಿ. ಯಾರೂ ಚಲಾಯಿಸಲು ಸಾಧ್ಯವಾಗದಿದ್ದರೆ 108 ಗೆ ಕರೆ ಮಾಡಿ.",
        "critical_either": "ಇದು ಗಂಭೀರ ತುರ್ತು ಪರಿಸ್ಥಿತಿ. 108 ಗೆ ಕರೆ ಮಾಡಿ, ಅಥವಾ ಬೇರೊಬ್ಬರು ವಾಹನ ಚಲಾಯಿಸಬಹುದಾದರೆ ನೇರವಾಗಿ ಆಸ್ಪತ್ರೆಗೆ ಹೋಗಿ.",
        "urgent": "ಇದು ತುರ್ತು ಪ್ರಕರಣ. ಈಗಲೇ ಆಸ್ಪತ್ರೆಗೆ ಹೋಗಿ. ರೋಗಿ ಪ್ರಯಾಣಿಸಲು ಸಾಧ್ಯವಾಗದಿದ್ದರೆ ಅಥವಾ ಸ್ಥಿತಿ ಹದಗೆಟ್ಟರೆ 108 ಗೆ ಕರೆ ಮಾಡಿ.",
        "minor": "ಇದು ತುರ್ತು ಪರಿಸ್ಥಿತಿಯಂತೆ ಕಾಣುತ್ತಿಲ್ಲ, ಆದರೆ ದಯವಿಟ್ಟು ಇಂದೇ ವೈದ್ಯರನ್ನು ಭೇಟಿ ಮಾಡಿ.",
        "clarify": "ದಯವಿಟ್ಟು ಏನಾಯಿತು, ರೋಗಿಯ ವಯಸ್ಸು ಎಷ್ಟು, ಮತ್ತು ರೋಗಿ ಎಚ್ಚರವಾಗಿದ್ದಾರೆಯೇ ಹಾಗೂ ಸಾಮಾನ್ಯವಾಗಿ ಉಸಿರಾಡುತ್ತಿದ್ದಾರೆಯೇ ಎಂದು ಹೇಳಿ. ಪ್ರಾಣಕ್ಕೆ ಅಪಾಯವಿದ್ದರೆ ಈಗಲೇ 108 ಗೆ ಕರೆ ಮಾಡಿ.",
        "assumed": "ಏನು ಸಮಸ್ಯೆ ಎಂದು ನನಗೆ ತಿಳಿಯಲಿಲ್ಲ, ಆದ್ದರಿಂದ ಇದನ್ನು ಗಂಭೀರ ಎಂದು ಪರಿಗಣಿಸುತ್ತಿದ್ದೇನೆ. ಈಗಲೇ ಆಸ್ಪತ್ರೆಗೆ ಹೋಗಿ ಅಥವಾ 108 ಗೆ ಕರೆ ಮಾಡಿ.",
        "hospital": "{name} ಗೆ ಹೋಗಿ, ಸುಮಾರು {eta} ನಿಮಿಷಗಳ ದೂರ."},
 "ta": {"critical_108": "இது மிகவும் தீவிரமான அவசர நிலை. உடனே 108 ஐ அழைக்கவும்.",
        "critical_drive": "இது மிகவும் தீவிரமான அவசர நிலை. நோயாளியை இப்போதே மருத்துவமனைக்கு அழைத்துச் செல்லுங்கள். வேறொருவர் வாகனம் ஓட்டட்டும். யாரும் ஓட்ட முடியாவிட்டால் 108 ஐ அழைக்கவும்.",
        "critical_either": "இது மிகவும் தீவிரமான அவசர நிலை. 108 ஐ அழைக்கவும், அல்லது வேறொருவர் வாகனம் ஓட்ட முடிந்தால் நேராக மருத்துவமனைக்குச் செல்லுங்கள்.",
        "urgent": "இது அவசரமான நிலை. இப்போதே மருத்துவமனைக்குச் செல்லுங்கள். நோயாளியால் பயணிக்க முடியாவிட்டால் அல்லது நிலை மோசமானால் 108 ஐ அழைக்கவும்.",
        "minor": "இது அவசர நிலை போல் தெரியவில்லை, ஆனால் இன்றே மருத்துவரைப் பாருங்கள்.",
        "clarify": "என்ன நடந்தது, நோயாளியின் வயது என்ன, நோயாளி விழிப்புடன் இருக்கிறாரா, சாதாரணமாக மூச்சு விடுகிறாரா என்று சொல்லுங்கள். உயிருக்கு ஆபத்து இருந்தால் உடனே 108 ஐ அழைக்கவும்.",
        "assumed": "என்ன பிரச்சினை என்று எனக்குப் புரியவில்லை, எனவே இதைத் தீவிரமாக எடுத்துக்கொள்கிறேன். இப்போதே மருத்துவமனைக்குச் செல்லுங்கள் அல்லது 108 ஐ அழைக்கவும்.",
        "hospital": "{name} க்குச் செல்லுங்கள், சுமார் {eta} நிமிடங்கள் தூரம்."},
 "te": {"critical_108": "ఇది తీవ్రమైన అత్యవసర పరిస్థితి. వెంటనే 108 కి కాల్ చేయండి.",
        "critical_drive": "ఇది తీవ్రమైన అత్యవసర పరిస్థితి. రోగిని ఇప్పుడే ఆసుపత్రికి తీసుకెళ్లండి. మరొకరు వాహనం నడపాలి. ఎవరూ నడపలేకపోతే 108 కి కాల్ చేయండి.",
        "critical_either": "ఇది తీవ్రమైన అత్యవసర పరిస్థితి. 108 కి కాల్ చేయండి, లేదా మరొకరు వాహనం నడపగలిగితే నేరుగా ఆసుపత్రికి వెళ్లండి.",
        "urgent": "ఇది అత్యవసర కేసు. ఇప్పుడే ఆసుపత్రికి వెళ్లండి. రోగి ప్రయాణించలేకపోతే లేదా పరిస్థితి విషమిస్తే 108 కి కాల్ చేయండి.",
        "minor": "ఇది అత్యవసర పరిస్థితిలా కనిపించడం లేదు, కానీ దయచేసి ఈరోజే డాక్టర్‌ను కలవండి.",
        "clarify": "దయచేసి ఏమి జరిగింది, రోగి వయసు ఎంత, రోగి స్పృహలో ఉన్నారా, సాధారణంగా శ్వాస తీసుకుంటున్నారా అని చెప్పండి. ప్రాణాపాయం ఉంటే వెంటనే 108 కి కాల్ చేయండి.",
        "assumed": "సమస్య ఏమిటో నాకు అర్థం కాలేదు, కాబట్టి దీన్ని తీవ్రమైనదిగా భావిస్తున్నాను. ఇప్పుడే ఆసుపత్రికి వెళ్లండి లేదా 108 కి కాల్ చేయండి.",
        "hospital": "{name} కి వెళ్లండి, సుమారు {eta} నిమిషాల దూరం."},
 "ml": {"critical_108": "ഇത് ഗുരുതരമായ അടിയന്തര സാഹചര്യമാണ്. ഉടൻ 108 ലേക്ക് വിളിക്കുക.",
        "critical_drive": "ഇത് ഗുരുതരമായ അടിയന്തര സാഹചര്യമാണ്. രോഗിയെ ഇപ്പോൾ തന്നെ ആശുപത്രിയിലേക്ക് കൊണ്ടുപോകുക. മറ്റൊരാൾ വണ്ടി ഓടിക്കട്ടെ. ആർക്കും ഓടിക്കാൻ കഴിയില്ലെങ്കിൽ 108 ലേക്ക് വിളിക്കുക.",
        "critical_either": "ഇത് ഗുരുതരമായ അടിയന്തര സാഹചര്യമാണ്. 108 ലേക്ക് വിളിക്കുക, അല്ലെങ്കിൽ മറ്റൊരാൾക്ക് വണ്ടി ഓടിക്കാൻ കഴിയുമെങ്കിൽ നേരിട്ട് ആശുപത്രിയിലേക്ക് പോകുക.",
        "urgent": "ഇത് അടിയന്തര കേസാണ്. ഇപ്പോൾ തന്നെ ആശുപത്രിയിലേക്ക് പോകുക. രോഗിക്ക് യാത്ര ചെയ്യാൻ കഴിയില്ലെങ്കിലോ നില വഷളായാലോ 108 ലേക്ക് വിളിക്കുക.",
        "minor": "ഇത് അടിയന്തര സാഹചര്യമായി തോന്നുന്നില്ല, പക്ഷേ ദയവായി ഇന്ന് തന്നെ ഡോക്ടറെ കാണുക.",
        "clarify": "എന്താണ് സംഭവിച്ചത്, രോഗിയുടെ പ്രായം എത്രയാണ്, രോഗിക്ക് ബോധമുണ്ടോ, സാധാരണ പോലെ ശ്വസിക്കുന്നുണ്ടോ എന്ന് പറയുക. ജീവന് ഭീഷണിയുണ്ടെങ്കിൽ ഉടൻ 108 ലേക്ക് വിളിക്കുക.",
        "assumed": "എന്താണ് പ്രശ്നം എന്ന് എനിക്ക് മനസ്സിലായില്ല, അതിനാൽ ഇത് ഗുരുതരമായി കണക്കാക്കുന്നു. ഇപ്പോൾ തന്നെ ആശുപത്രിയിലേക്ക് പോകുക അല്ലെങ്കിൽ 108 ലേക്ക് വിളിക്കുക.",
        "hospital": "{name} ലേക്ക് പോകുക, ഏകദേശം {eta} മിനിറ്റ് ദൂരം."},
}

DEMO_SAY = {"en": "This is only a demonstration map.", "hi": "यह केवल डेमो मैप है।", "kn": "ಇದು ಕೇವಲ ಡೆಮೊ ನಕ್ಷೆ.",
            "ta": "இது டெமோ வரைபடம் மட்டுமே.", "te": "ఇది కేవలం డెమో మ్యాప్.", "ml": "ഇത് ഒരു ഡെമോ മാപ്പ് മാത്രമാണ്."}

def spoken_summary(lang, r):
    """Short spoken answer in the chosen language (fixed sentences; hospital names stay as written)."""
    t = SPOKEN.get(lang) or SPOKEN["en"]
    sev = r["severity"]
    if r.get("clarify") or sev == "unknown": return t["clarify"]
    if r.get("assumed_serious"): parts = [t["assumed"]]
    elif sev == "critical": parts = [t["critical_drive"] if r["drive_first"] else t["critical_108"] if r["must_call"] else t["critical_either"]]
    elif sev == "urgent": parts = [t["urgent"]]
    else: parts = [t["minor"]]
    if r.get("demo_map"): parts.insert(0, DEMO_SAY.get(lang, DEMO_SAY["en"]))
    h = r.get("hospital")
    if h: parts.append(t["hospital"].format(name=h["name"], eta=round(h["eta_min"])))
    d = r.get("doctor")
    if lang == "en" and d and d.get("primary") and not d.get("sample"): parts.append(f"Ask for {d['primary']['name']}, {d['spec_title']}.")
    return " ".join(parts)

def gpt_translate(text, lang):
    """Optional: full reply translated by the language model (needs OPENAI_API_KEY). Wording only; decisions are already made."""
    key = os.getenv("OPENAI_API_KEY")
    if lang == "en" or not key: return None
    try:
        from openai import OpenAI
        from privacy import mask
        out = OpenAI(api_key=key).chat.completions.create(model="gpt-4o-mini", temperature=0, messages=[
            {"role": "system", "content": f"Translate this emergency guidance into {NAMES[lang]}. Keep every number, the number 108, "
                                          "hospital names and web links exactly as given. Add nothing."},
            {"role": "user", "content": mask(text)}])
        return out.choices[0].message.content
    except Exception:
        return None