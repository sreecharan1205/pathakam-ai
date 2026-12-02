// schemes.js - the nine schemes Pathakam AI can answer about, for the "Which schemes?" list.
//
// Every short description is taken from the documents in data/raw (checked on 2 Dec 2026):
//   PM-KISAN FAQ and guidelines, PM-JAY beneficiary guidebook, Rythu Bharosa GO 2025, Aasara GOs,
//   Aarogyasri page, Kalyana Lakshmi GO 2018, Indiramma guidelines 2024, Gruha Jyothi TGERC order,
//   and the Telangana budget speeches (the only source for Mahalakshmi).
// "filter" is the scheme name used by the API (GET /schemes); null = no separate documents.
// "exampleTe" / "exampleEn" go into the question box when the person taps "Ask about this"
// (the one matching the interface language).

export const SCHEMES = [
  {
    te: "పీఎం కిసాన్",
    en: "PM-KISAN",
    level: "central",
    teLine: "భూమి ఉన్న రైతు కుటుంబాలకు ఏటా రూ.6,000, మూడు విడతల్లో",
    enLine: "Rs.6,000 a year for landholding farmer families, in three instalments",
    filter: "PM-KISAN",
    exampleTe: "PM-KISAN lo enta dabbu vastundi?",
    exampleEn: "How much money does PM-KISAN give in a year?",
  },
  {
    te: "ఆయుష్మాన్ భారత్",
    en: "Ayushman Bharat PM-JAY",
    level: "central",
    teLine: "ఒక్కో కుటుంబానికి ఏటా రూ.5 లక్షల వరకు ఆసుపత్రి వైద్యం",
    enLine: "Hospital cover of up to Rs.5 lakh per family per year",
    filter: "PM-JAY",
    exampleTe: "PM-JAY lo kutumbaniki entha varaku vaidyam free?",
    exampleEn: "How much health cover does PM-JAY give per family?",
  },
  {
    te: "రైతు భరోసా",
    en: "Rythu Bharosa",
    level: "state",
    teLine: "రైతులకు ఎకరాకు ఏటా రూ.12,000 పంట పెట్టుబడి సహాయం",
    enLine: "Crop investment support of Rs.12,000 per acre a year",
    filter: "Rythu Bharosa",
    exampleTe: "రైతు భరోసా కింద ఎకరానికి ఎంత ఇస్తారు?",
    exampleEn: "How much does Rythu Bharosa give per acre?",
  },
  {
    te: "ఆసరా / చేయూత పింఛన్లు",
    en: "Aasara / Cheyutha pensions",
    level: "state",
    teLine: "వృద్ధులు, వితంతువులు, దివ్యాంగులు, బీడీ కార్మికులు మరికొందరికి నెలవారీ పింఛను",
    enLine: "Monthly pensions for the elderly, widows, the disabled, beedi workers and others",
    filter: "Cheyutha Pension",
    exampleTe: "వృద్ధాప్య పింఛను ఎంత ఇస్తారు?",
    exampleEn: "How much is the old age pension in Telangana?",
  },
  {
    te: "ఆరోగ్యశ్రీ",
    en: "Rajiv Aarogyasri",
    level: "state",
    teLine: "పేద కుటుంబాలకు ఏటా రూ.10 లక్షల వరకు ఉచిత చికిత్స",
    enLine: "Free treatment for poor families, up to Rs.10 lakh a year",
    filter: "Aarogyasri",
    exampleTe: "Aarogyasri lo entha varaku treatment free?",
    exampleEn: "What is the coverage limit under Aarogyasri?",
  },
  {
    te: "కళ్యాణ లక్ష్మి / షాదీ ముబారక్",
    en: "Kalyana Lakshmi / Shaadi Mubarak",
    level: "state",
    teLine: "ఆడపిల్ల పెళ్లికి ఒకసారి రూ.1,00,116 సహాయం",
    enLine: "A one-time Rs.1,00,116 for a daughter's marriage",
    filter: "Kalyana Lakshmi / Shaadi Mubarak",
    exampleTe: "కళ్యాణ లక్ష్మి కింద ఎంత సహాయం ఇస్తారు?",
    exampleEn: "How much help does Kalyana Lakshmi give?",
  },
  {
    te: "ఇందిరమ్మ ఇండ్లు",
    en: "Indiramma Indlu",
    level: "state",
    teLine: "ఇల్లు కట్టుకోవడానికి రూ.5,00,000 ఆర్థిక సహాయం",
    enLine: "Rs.5,00,000 to build a house",
    filter: "Indiramma Indlu",
    exampleTe: "Indiramma illu ki evaru arhulu?",
    exampleEn: "Who is eligible for an Indiramma house?",
  },
  {
    te: "గృహ జ్యోతి",
    en: "Gruha Jyothi",
    level: "state",
    teLine: "ఇళ్లకు నెలకు 200 యూనిట్ల వరకు ఉచిత విద్యుత్",
    enLine: "Free electricity up to 200 units a month for homes",
    filter: "Gruha Jyothi",
    exampleTe: "గృహ జ్యోతి పథకంలో ఎన్ని యూనిట్ల కరెంటు ఉచితం?",
    exampleEn: "How many free units of electricity does Gruha Jyothi give?",
  },
  {
    te: "మహాలక్ష్మి",
    en: "Mahalakshmi",
    level: "state",
    teLine: "మహిళలకు ఉచిత బస్సు ప్రయాణం (బడ్జెట్ ప్రసంగాల నుండి మాత్రమే)",
    enLine: "Free bus travel for women (from budget speeches only)",
    filter: null,
    exampleTe: "మహాలక్ష్మి పథకం కింద మహిళలకు ఏమి లభిస్తుంది?",
    exampleEn: "What do women get under the Mahalakshmi scheme?",
  },
];

// The name to show for a scheme filter value from the API, in the interface language
export function schemeName(filterValue, language) {
  const scheme = SCHEMES.find((s) => s.filter === filterValue);
  if (!scheme) return filterValue;
  return language === "te" ? scheme.te : scheme.en;
}
