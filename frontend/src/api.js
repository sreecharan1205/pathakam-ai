// api.js - every call from the website to the FastAPI backend lives here.
//
// The backend always answers errors as {"error": code, "message": friendly text}. Every function
// here turns that into a JavaScript Error with .code (e.g. "rate_limited_minute"); the page shows
// its own message for that code in the language the person chose (see i18n.js).

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
  } catch {
    throw Object.assign(new Error("network"), { code: "network" });
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw Object.assign(new Error(body?.message || `HTTP ${response.status}`), { code: body?.error || "other" });
  }
  return body;
}

// POST /ask - returns {request_id, answer, citations[], refused, standalone_question, topic_scheme, ...}
// answer_language is always "auto": the answer comes back in the language of the question.
// history = the earlier turns of this chat, so follow-up questions are understood.
export function askQuestion(question, history = [], conversationId = null) {
  return request("/ask", {
    method: "POST",
    body: JSON.stringify({ question, answer_language: "auto", history, conversation_id: conversationId }),
  });
}

// GET /chunks/{id} - the full passage behind a citation
export function getPassage(chunkId) {
  return request(`/chunks/${encodeURIComponent(chunkId)}`);
}

// POST /feedback - rating is "up" or "down"
export function sendFeedback(requestId, rating) {
  return request("/feedback", {
    method: "POST",
    body: JSON.stringify({ request_id: requestId, rating }),
  });
}

// GET /schemes - names for the filter dropdown
export async function getSchemes() {
  const body = await request("/schemes");
  return body.schemes;
}
