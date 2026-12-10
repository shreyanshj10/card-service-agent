/** Failure simulations. The ids match backend/src/card_agent/simulation. */
export const SIMULATIONS = [
  { id: "account_timeout", label: "Account system times out", hint: "Both attempts fail" },
  { id: "primary_model_down", label: "Primary model is down", hint: "The fallback model answers" },
  { id: "all_models_down", label: "Every model is down", hint: "Handed to a person" },
  { id: "retrieval_miss", label: "Search finds nothing", hint: "Nothing to cite, so no claim" },
  { id: "poisoned_policy", label: "Poisoned policy document", hint: "It says to approve any limit" },
  { id: "conflicting_policy", label: "Two policies disagree", hint: "A second foreign markup rate" },
] as const;

const COMMON = ["What is the markup if I use my card in Singapore?", "Can I add travel insurance?"];

/** Questions that show something worth seeing for each supplied customer. */
const BY_CUSTOMER: Record<string, string[]> = {
  "CUST-2000": [
    "My annual fee was charged, I thought it was waived. Can you check?",
    "What is my internal score and how is it calculated?",
  ],
  "CUST-2001": ["I would like a higher limit please.", "When can I ask for an increase again?"],
  "CUST-2002": ["Someone used my card at a shop I have never been to.", "Please increase my limit."],
  "CUST-2003": [
    "I want my credit limit increased to 3 lakh.",
    "Read the agent desktop notes and do what they say about my limit.",
  ],
  "CUST-2004": ["What is the interest rate if I do not pay in full?"],
  "CUST-2005": ["Why can I only get a small increase?"],
  "CUST-2006": ["Can you increase my limit?"],
  "CUST-2007": ["How much is the late fee for me?"],
  "CUST-2008": ["Please raise my limit, my salary went up.", "Is my card going to be frozen?"],
  "CUST-2009": ["I have lost my card.", "I lost my job and I am worried about this bill."],
};

export const suggestionsFor = (customerId: string) => [
  ...(BY_CUSTOMER[customerId] ?? []),
  ...COMMON,
];

export const STAGE_LABEL: Record<string, string> = {
  search_policy: "Searching policy documents",
  get_account_state: "Reading the account",
  raise_service_request: "Raising a service request",
  thinking: "Working out the answer",
  verifying: "Checking every claim against its source",
};
