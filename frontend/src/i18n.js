// i18n.js - every piece of interface text, in Telugu and in English.
//
// The toggle in the header picks ONE of these for the whole interface, so people read only the
// language they are comfortable in. Questions can still be asked in any language; the answer
// always comes back in the language (and script) of the question - the backend decides that.

export const UI_LANGUAGES = [
  { code: "te", label: "తెలుగు" },
  { code: "en", label: "English" },
];

const STORAGE_KEY = "pathakam-ui-language";

export function savedLanguage() {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "te" || saved === "en") return saved;
  } catch {
    // storage blocked (private mode, some in-app browsers): just use the default
  }
  return "te"; // the people this is built for read Telugu first
}

export function saveLanguage(code) {
  try {
    window.localStorage.setItem(STORAGE_KEY, code);
  } catch {
    // not remembered next time; nothing else breaks
  }
}

export const TEXT = {
  te: {
    languageSwitch: "భాష",
    schemesButton: "పథకాలు",
    newChat: "కొత్త చాట్",
    understoodAs: "ఇలా అర్థం చేసుకున్నాను:",
    followUps: [
      { label: "నాకు వస్తుందా? చెక్ చేయండి", send: "నాకు ఈ పథకం వస్తుందో లేదో తెలుసుకోవాలి. మీకు కావాల్సిన వివరాలు నన్ను అడగండి." },
      { label: "ఎవరు అర్హులు?", send: "ఎవరు అర్హులు?" },
      { label: "ఎంత డబ్బు వస్తుంది?", send: "ఎంత డబ్బు వస్తుంది?" },
    ],
    schemesTitle: "నేను జవాబులిచ్చే పథకాలు",
    close: "మూసివేయి",
    level: { central: "కేంద్ర ప్రభుత్వం", state: "తెలంగాణ ప్రభుత్వం" },
    askAbout: "దీని గురించి అడగండి",

    welcome: [
      "నమస్కారం! నేను పథకం.",
      "తెలంగాణ ప్రజల కోసం 9 ప్రభుత్వ సంక్షేమ పథకాల గురించి మీ ప్రశ్నలకు జవాబులిస్తాను. 20 అధికారిక పత్రాల నుండి మాత్రమే చెబుతాను: ప్రభుత్వ ఉత్తర్వులు, పథకాల మార్గదర్శకాలు, బడ్జెట్ ప్రసంగాలు.",
      "ప్రతి జవాబు ఏ పత్రంలో, ఏ పేజీలో ఉందో చూపిస్తాను, కాబట్టి మీరే సరిచూసుకోవచ్చు. తెలుగులో, ఇంగ్లీషులో, లేదా ఇంగ్లీషు అక్షరాల్లో తెలుగు రాసినా అడగండి; అదే విధంగా జవాబిస్తాను.",
      "మనం మాట్లాడుకున్నది గుర్తుంచుకుంటాను, కాబట్టి \"ఎవరు అర్హులు?\" లాంటి తర్వాతి ప్రశ్నలు కూడా అడగొచ్చు. మీకు పథకం వస్తుందో లేదో తెలియాలంటే, అవసరమైన వివరాలు నేనే అడుగుతాను.",
    ],
    schemesIKnow: "నాకు తెలిసిన పథకాలు",
    tryAsking: "ఇలా అడిగి చూడండి",
    examples: [
      "వృద్ధాప్య పింఛను ఎంత ఇస్తారు?",
      "PM-KISAN lo enta dabbu vastundi?",
      "కళ్యాణ లక్ష్మి కింద ఎంత సహాయం ఇస్తారు?",
      "బీడీ కార్మికులకు పింఛను వస్తుందా?",
    ],
    howTitle: "నేను జవాబులు ఎలా ఇస్తాను?",
    how: [
      "మీ ప్రశ్నకు అర్థంలో, పదాల్లో దగ్గరగా ఉన్న భాగాలను ఆ 20 పత్రాల్లో వెతుకుతాను. ఆ భాగాలను మాత్రమే వాడి జవాబు రాస్తాను. ప్రతి వాక్యానికి ఆధారం ఉండాలి; ఆధారం లేని వాక్యాన్ని గానీ, ఆధారంలో లేని అంకెను గానీ మీకు చూపించకముందే తీసేస్తాను. నమ్మదగిన సమాచారం దొరకకపోతే, ఊహించకుండా అదే చెప్పి అధికారిక వెబ్‌సైట్‌ను సూచిస్తాను.",
      "కొన్ని పత్రాలు పాత స్కాన్లు, వాటిని చదవడంలో తప్పులు ఉండొచ్చు. కొత్త ఉత్తర్వులు ఇంకా చేర్చబడకపోవచ్చు. మీరు రాసే ఫోన్, ఆధార్ నంబర్లు నిల్వ చేసే ముందే, ఎవరికైనా పంపే ముందే దాచబడతాయి.",
    ],
    madeBy: "రూపొందించినది: Sree Charan Reddy Kuthuru.",
    sourceCode: "GitHub లో సోర్స్ కోడ్",

    placeholder: "పథకాల గురించి ఏదైనా అడగండి",
    send: "పంపండి",
    tooLong: (max) => `ప్రశ్న ${max} అక్షరాల కంటే పెద్దగా ఉంది`,
    charsLeft: (n) => `ఇంకా ${n} అక్షరాలు`,
    footnote: "పథకం తప్పులు చేయవచ్చు. దరఖాస్తు చేసే ముందు అధికారిక వనరుతో సరిచూసుకోండి.",

    thinking: "పత్రాల్లో వెతుకుతున్నాను",
    sources: "ఆధారాలు",
    page: (n) => `పేజీ ${n}`,
    copy: "కాపీ",
    copied: "కాపీ అయింది",
    helpful: "ఉపయోగపడింది",
    notHelpful: "ఉపయోగపడలేదు",
    thanks: "ధన్యవాదాలు!",
    retry: "మళ్ళీ ప్రయత్నించండి",

    source: "ఆధారం",
    issued: (date) => `జారీ తేదీ: ${date}`,
    dateLocale: "te-IN",
    opening: "తెరుస్తోంది",
    openOriginal: "అసలు పత్రం తెరవండి",
    scanNote: "ఈ భాగాన్ని PDF నుండి యంత్రం చదివింది, కాబట్టి స్కాన్ తప్పులు ఉండొచ్చు. అసలు పత్రమే చివరి మాట.",

    errors: {
      network: "సర్వర్‌ను చేరలేకపోయాను. ఇంటర్నెట్ కనెక్షన్ చూసి మళ్ళీ ప్రయత్నించండి.",
      invalid_question: "ప్రశ్నను సరిచూసి మళ్ళీ ప్రయత్నించండి.",
      unknown_scheme: "జాబితాలోని ఒక పథకాన్ని ఎంచుకోండి.",
      rate_limited_minute: "మీరు చాలా వేగంగా అడుగుతున్నారు. ఒక నిమిషం ఆగి మళ్ళీ ప్రయత్నించండి.",
      rate_limited_day: "ఈ ఉచిత డెమోలో ఈ రోజు మీ ప్రశ్నల పరిమితి పూర్తయింది. దయచేసి రేపు మళ్ళీ రండి.",
      server_limit: "ఈ ఉచిత డెమో ఈ రోజు గరిష్ఠ సంఖ్యలో ప్రశ్నలకు జవాబులిచ్చింది. దయచేసి రేపు మళ్ళీ రండి.",
      llm_unavailable: "జవాబులిచ్చే సేవ ఇప్పుడు బిజీగా ఉంది, లేదా ఉచిత వినియోగ పరిమితి పూర్తయింది. కొన్ని నిమిషాల తర్వాత మళ్ళీ ప్రయత్నించండి.",
      internal_error: "నా వైపు ఏదో పొరపాటు జరిగింది. మళ్ళీ ప్రయత్నించండి.",
      chunk_not_found: "ఈ ఆధారం దొరకలేదు.",
      other: "ఏదో పొరపాటు జరిగింది. మళ్ళీ ప్రయత్నించండి.",
    },
  },

  en: {
    languageSwitch: "Language",
    schemesButton: "Schemes",
    newChat: "New chat",
    understoodAs: "I understood this as:",
    followUps: [
      { label: "Check if I qualify", send: "Do I qualify for this scheme? Ask me what you need to know." },
      { label: "Who is eligible?", send: "Who is eligible?" },
      { label: "How much money is given?", send: "How much money is given?" },
    ],
    schemesTitle: "Schemes I can answer about",
    close: "Close",
    level: { central: "Central government", state: "Telangana government" },
    askAbout: "Ask about this",

    welcome: [
      "Namaskaram! I'm Pathakam.",
      "I answer questions about 9 government welfare schemes for people in Telangana, using only 20 official documents: government orders, scheme guidelines and budget speeches.",
      "Every answer shows which document and page it comes from, so you can check it yourself. Ask in Telugu, English, or Telugu typed in English letters, and I'll reply the same way.",
      "I remember our conversation, so you can ask follow-ups like \"who is eligible?\". To find out whether a scheme is for you, I'll ask you for the details I need.",
    ],
    schemesIKnow: "Schemes I know about",
    tryAsking: "Try asking",
    examples: [
      "How much is the old age pension in Telangana?",
      "Who is not eligible for PM-KISAN?",
      "What is the coverage limit under Aarogyasri?",
      "PM-KISAN lo enta dabbu vastundi?",
    ],
    howTitle: "How do I answer?",
    how: [
      "I search those 20 documents for the passages closest to your question, by meaning and by keywords, and write the answer from those passages only. Every sentence must have a source; a sentence without one, or with a number that is not in its source, is removed before you see it. If I cannot find something reliable, I say so and point you to the official website.",
      "Some documents are old scans and may contain reading errors, and a newer order may not be included yet. Phone and Aadhaar numbers you type are hidden before anything is stored or sent.",
    ],
    madeBy: "Made by Sree Charan Reddy Kuthuru.",
    sourceCode: "Source code on GitHub",

    placeholder: "Ask anything about these schemes",
    send: "Send",
    tooLong: (max) => `The question is longer than ${max} characters`,
    charsLeft: (n) => `${n} characters left`,
    footnote: "Pathakam can make mistakes. Check the official source before you apply.",

    thinking: "Looking through the documents",
    sources: "Sources",
    page: (n) => `page ${n}`,
    copy: "Copy",
    copied: "Copied",
    helpful: "Helpful",
    notHelpful: "Not helpful",
    thanks: "Thanks for the feedback!",
    retry: "Try again",

    source: "Source",
    issued: (date) => `Issued ${date}`,
    dateLocale: "en-IN",
    opening: "Opening the passage",
    openOriginal: "Open the original document",
    scanNote: "This passage was read from the PDF by machine and may contain scanning errors. The original document is the final word.",

    errors: {
      network: "I can't reach the server. Check your internet connection and try again.",
      invalid_question: "Please check the question and try again.",
      unknown_scheme: "Please choose a scheme from the list.",
      rate_limited_minute: "You're asking very quickly. Please wait a minute and try again.",
      rate_limited_day: "You've reached today's question limit for this free demo. Please come back tomorrow.",
      server_limit: "This free demo has answered its maximum number of questions for today. Please come back tomorrow.",
      llm_unavailable: "The answering service is busy or has reached its free usage limit. Please try again in a few minutes.",
      internal_error: "Something went wrong on my side. Please try again.",
      chunk_not_found: "This source could not be found.",
      other: "Something went wrong. Please try again.",
    },
  },
};

// The message for an error from api.js, in the interface language
export function errorText(t, error) {
  return t.errors[error?.code] || t.errors.other;
}
