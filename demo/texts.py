"""
texts.py - every piece of text in the Streamlit demo, in Telugu and in English.
(The same wording as frontend/src/i18n.js, so both versions of the app say the same things.)
"""

SCHEMES = [
    # (Telugu name, English name, level, Telugu line, English line, example te, example en)
    ("పీఎం కిసాన్", "PM-KISAN", "central",
     "భూమి ఉన్న రైతు కుటుంబాలకు ఏటా రూ.6,000, మూడు విడతల్లో",
     "Rs.6,000 a year for landholding farmer families, in three instalments",
     "PM-KISAN lo enta dabbu vastundi?", "How much money does PM-KISAN give in a year?"),
    ("ఆయుష్మాన్ భారత్", "Ayushman Bharat PM-JAY", "central",
     "ఒక్కో కుటుంబానికి ఏటా రూ.5 లక్షల వరకు ఆసుపత్రి వైద్యం",
     "Hospital cover of up to Rs.5 lakh per family per year",
     "PM-JAY lo kutumbaniki entha varaku vaidyam free?", "How much health cover does PM-JAY give per family?"),
    ("రైతు భరోసా", "Rythu Bharosa", "state",
     "రైతులకు ఎకరాకు ఏటా రూ.12,000 పంట పెట్టుబడి సహాయం",
     "Crop investment support of Rs.12,000 per acre a year",
     "రైతు భరోసా కింద ఎకరానికి ఎంత ఇస్తారు?", "How much does Rythu Bharosa give per acre?"),
    ("ఆసరా / చేయూత పింఛన్లు", "Aasara / Cheyutha pensions", "state",
     "వృద్ధులు, వితంతువులు, దివ్యాంగులు, బీడీ కార్మికులు మరికొందరికి నెలవారీ పింఛను",
     "Monthly pensions for the elderly, widows, the disabled, beedi workers and others",
     "వృద్ధాప్య పింఛను ఎంత ఇస్తారు?", "How much is the old age pension in Telangana?"),
    ("ఆరోగ్యశ్రీ", "Rajiv Aarogyasri", "state",
     "పేద కుటుంబాలకు ఏటా రూ.10 లక్షల వరకు ఉచిత చికిత్స",
     "Free treatment for poor families, up to Rs.10 lakh a year",
     "Aarogyasri lo entha varaku treatment free?", "What is the coverage limit under Aarogyasri?"),
    ("కళ్యాణ లక్ష్మి / షాదీ ముబారక్", "Kalyana Lakshmi / Shaadi Mubarak", "state",
     "ఆడపిల్ల పెళ్లికి ఒకసారి రూ.1,00,116 సహాయం",
     "A one-time Rs.1,00,116 for a daughter's marriage",
     "కళ్యాణ లక్ష్మి కింద ఎంత సహాయం ఇస్తారు?", "How much help does Kalyana Lakshmi give?"),
    ("ఇందిరమ్మ ఇండ్లు", "Indiramma Indlu", "state",
     "ఇల్లు కట్టుకోవడానికి రూ.5,00,000 ఆర్థిక సహాయం",
     "Rs.5,00,000 to build a house",
     "Indiramma illu ki evaru arhulu?", "Who is eligible for an Indiramma house?"),
    ("గృహ జ్యోతి", "Gruha Jyothi", "state",
     "ఇళ్లకు నెలకు 200 యూనిట్ల వరకు ఉచిత విద్యుత్",
     "Free electricity up to 200 units a month for homes",
     "గృహ జ్యోతి పథకంలో ఎన్ని యూనిట్ల కరెంటు ఉచితం?", "How many free units of electricity does Gruha Jyothi give?"),
    ("మహాలక్ష్మి", "Mahalakshmi", "state",
     "మహిళలకు ఉచిత బస్సు ప్రయాణం (బడ్జెట్ ప్రసంగాల నుండి మాత్రమే)",
     "Free bus travel for women (from budget speeches only)",
     "మహాలక్ష్మి పథకం కింద మహిళలకు ఏమి లభిస్తుంది?", "What do women get under the Mahalakshmi scheme?"),
]

TEXT = {
    "te": {
        "language": "భాష",
        "new_chat": "కొత్త చాట్",
        "schemes_title": "నేను జవాబులిచ్చే పథకాలు",
        "level": {"central": "కేంద్ర ప్రభుత్వం", "state": "తెలంగాణ ప్రభుత్వం"},
        "welcome": [
            "నమస్కారం! నేను పథకం.",
            "తెలంగాణ ప్రజల కోసం 9 ప్రభుత్వ సంక్షేమ పథకాల గురించి మీ ప్రశ్నలకు జవాబులిస్తాను. 20 అధికారిక "
            "పత్రాల నుండి మాత్రమే చెబుతాను: ప్రభుత్వ ఉత్తర్వులు, పథకాల మార్గదర్శకాలు, బడ్జెట్ ప్రసంగాలు.",
            "ప్రతి జవాబు ఏ పత్రంలో, ఏ పేజీలో ఉందో చూపిస్తాను, కాబట్టి మీరే సరిచూసుకోవచ్చు. తెలుగులో, "
            "ఇంగ్లీషులో, లేదా ఇంగ్లీషు అక్షరాల్లో తెలుగు రాసినా అడగండి; అదే విధంగా జవాబిస్తాను.",
            "మనం మాట్లాడుకున్నది గుర్తుంచుకుంటాను, కాబట్టి \"ఎవరు అర్హులు?\" లాంటి తర్వాతి ప్రశ్నలు కూడా "
            "అడగొచ్చు. మీకు పథకం వస్తుందో లేదో తెలియాలంటే, అవసరమైన వివరాలు నేనే అడుగుతాను.",
        ],
        "schemes_i_know": "నాకు తెలిసిన పథకాలు (నొక్కితే అడుగుతాను)",
        "try_asking": "ఇలా అడిగి చూడండి",
        "examples": [
            "వృద్ధాప్య పింఛను ఎంత ఇస్తారు?",
            "PM-KISAN lo enta dabbu vastundi?",
            "కళ్యాణ లక్ష్మి కింద ఎంత సహాయం ఇస్తారు?",
            "బీడీ కార్మికులకు పింఛను వస్తుందా?",
        ],
        "how_title": "నేను జవాబులు ఎలా ఇస్తాను?",
        "how": [
            "మీ ప్రశ్నకు అర్థంలో, పదాల్లో దగ్గరగా ఉన్న భాగాలను ఆ 20 పత్రాల్లో వెతుకుతాను. ఆ భాగాలను మాత్రమే "
            "వాడి జవాబు రాస్తాను. ప్రతి వాక్యానికి ఆధారం ఉండాలి; ఆధారం లేని వాక్యాన్ని గానీ, ఆధారంలో లేని "
            "అంకెను గానీ మీకు చూపించకముందే తీసేస్తాను. నమ్మదగిన సమాచారం దొరకకపోతే, ఊహించకుండా అదే చెప్పి "
            "అధికారిక వెబ్‌సైట్‌ను సూచిస్తాను.",
            "కొన్ని పత్రాలు పాత స్కాన్లు, వాటిని చదవడంలో తప్పులు ఉండొచ్చు. కొత్త ఉత్తర్వులు ఇంకా "
            "చేర్చబడకపోవచ్చు. మీరు రాసే ఫోన్, ఆధార్ నంబర్లు నిల్వ చేసే ముందే, ఎవరికైనా పంపే ముందే దాచబడతాయి.",
        ],
        "made_by": "రూపొందించినది: Sree Charan Reddy Kuthuru.",
        "source_code": "GitHub లో సోర్స్ కోడ్",
        "placeholder": "పథకాల గురించి ఏదైనా అడగండి",
        "footnote": "పథకం తప్పులు చేయవచ్చు. దరఖాస్తు చేసే ముందు అధికారిక వనరుతో సరిచూసుకోండి.",
        "thinking": "పత్రాల్లో వెతుకుతున్నాను",
        "understood_as": "ఇలా అర్థం చేసుకున్నాను:",
        "sources": "ఆధారాలు (నొక్కితే అసలు భాగం కనిపిస్తుంది)",
        "page": "పేజీ {}",
        "issued": "జారీ తేదీ: {}",
        "open_original": "అసలు పత్రం తెరవండి",
        "scan_note": "ఈ భాగాన్ని PDF నుండి యంత్రం చదివింది, కాబట్టి స్కాన్ తప్పులు ఉండొచ్చు. అసలు పత్రమే చివరి మాట.",
        "follow_ups": [
            ("నాకు వస్తుందా? చెక్ చేయండి",
             "నాకు ఈ పథకం వస్తుందో లేదో తెలుసుకోవాలి. మీకు కావాల్సిన వివరాలు నన్ను అడగండి."),
            ("ఎవరు అర్హులు?", "ఎవరు అర్హులు?"),
            ("ఎంత డబ్బు వస్తుంది?", "ఎంత డబ్బు వస్తుంది?"),
        ],
        "feedback_thanks": "ధన్యవాదాలు!",
        "retry": "మళ్ళీ ప్రయత్నించండి",
        "too_long": "ప్రశ్నను {} అక్షరాల లోపు ఉంచండి.",
        "errors": {
            "rate_limited_minute": "మీరు చాలా వేగంగా అడుగుతున్నారు. ఒక నిమిషం ఆగి మళ్ళీ ప్రయత్నించండి.",
            "rate_limited_day": "ఈ ఉచిత డెమోలో ఈ రోజు మీ ప్రశ్నల పరిమితి పూర్తయింది. దయచేసి రేపు మళ్ళీ రండి.",
            "server_limit": "ఈ ఉచిత డెమో ఈ రోజు గరిష్ఠ సంఖ్యలో ప్రశ్నలకు జవాబులిచ్చింది. దయచేసి రేపు మళ్ళీ రండి.",
            "llm_unavailable": "జవాబులిచ్చే సేవ ఇప్పుడు బిజీగా ఉంది, లేదా ఉచిత వినియోగ పరిమితి పూర్తయింది. "
                               "కొన్ని నిమిషాల తర్వాత మళ్ళీ ప్రయత్నించండి.",
            "internal_error": "నా వైపు ఏదో పొరపాటు జరిగింది. మళ్ళీ ప్రయత్నించండి.",
        },
        "loading": "మొదటిసారి తెరుస్తున్నాం: వెతికే మోడల్స్ లోడ్ అవుతున్నాయి (ఒక నిమిషం పట్టొచ్చు)",
    },
    "en": {
        "language": "Language",
        "new_chat": "New chat",
        "schemes_title": "Schemes I can answer about",
        "level": {"central": "Central government", "state": "Telangana government"},
        "welcome": [
            "Namaskaram! I'm Pathakam.",
            "I answer questions about 9 government welfare schemes for people in Telangana, using only 20 "
            "official documents: government orders, scheme guidelines and budget speeches.",
            "Every answer shows which document and page it comes from, so you can check it yourself. Ask in "
            "Telugu, English, or Telugu typed in English letters, and I'll reply the same way.",
            "I remember our conversation, so you can ask follow-ups like \"who is eligible?\". To find out "
            "whether a scheme is for you, I'll ask you for the details I need.",
        ],
        "schemes_i_know": "Schemes I know about (tap one to ask)",
        "try_asking": "Try asking",
        "examples": [
            "How much is the old age pension in Telangana?",
            "Who is not eligible for PM-KISAN?",
            "What is the coverage limit under Aarogyasri?",
            "PM-KISAN lo enta dabbu vastundi?",
        ],
        "how_title": "How do I answer?",
        "how": [
            "I search those 20 documents for the passages closest to your question, by meaning and by "
            "keywords, and write the answer from those passages only. Every sentence must have a source; a "
            "sentence without one, or with a number that is not in its source, is removed before you see it. "
            "If I cannot find something reliable, I say so and point you to the official website.",
            "Some documents are old scans and may contain reading errors, and a newer order may not be "
            "included yet. Phone and Aadhaar numbers you type are hidden before anything is stored or sent.",
        ],
        "made_by": "Made by Sree Charan Reddy Kuthuru.",
        "source_code": "Source code on GitHub",
        "placeholder": "Ask anything about these schemes",
        "footnote": "Pathakam can make mistakes. Check the official source before you apply.",
        "thinking": "Looking through the documents",
        "understood_as": "I understood this as:",
        "sources": "Sources (tap to read the passage)",
        "page": "page {}",
        "issued": "Issued {}",
        "open_original": "Open the original document",
        "scan_note": "This passage was read from the PDF by machine and may contain scanning errors. "
                     "The original document is the final word.",
        "follow_ups": [
            ("Check if I qualify", "Do I qualify for this scheme? Ask me what you need to know."),
            ("Who is eligible?", "Who is eligible?"),
            ("How much money is given?", "How much money is given?"),
        ],
        "feedback_thanks": "Thanks for the feedback!",
        "retry": "Try again",
        "too_long": "Please keep the question under {} characters.",
        "errors": {
            "rate_limited_minute": "You're asking very quickly. Please wait a minute and try again.",
            "rate_limited_day": "You've reached today's question limit for this free demo. Please come back tomorrow.",
            "server_limit": "This free demo has answered its maximum number of questions for today. "
                            "Please come back tomorrow.",
            "llm_unavailable": "The answering service is busy or has reached its free usage limit. "
                               "Please try again in a few minutes.",
            "internal_error": "Something went wrong on my side. Please try again.",
        },
        "loading": "Opening for the first time: loading the search models (this can take a minute)",
    },
}
