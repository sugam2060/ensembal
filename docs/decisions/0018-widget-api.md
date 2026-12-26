# 0018: The widget API, sessions and memory

## Context

Visitors are anonymous and the widget cannot use the host website's login. It has to stream,
remember a conversation and spend a business's credit safely.

## Choice

- **A public key names an assistant and grants nothing.** A listed website gets a 15-minute
  session token (only its hash is stored). Without a listed website, nothing works.
- **A conversation key** (random, issued with the first reply, kept by the widget) carries a
  chat on for 30 minutes of silence, 24 hours at most, on the same website. No cookies.
- **History comes from our database.** The model gets the last 6 messages, cut short, and past
  8 messages a summary of the older ones, made after the reply. Not a LangGraph checkpointer:
  it would keep document text outside row security and deletion.
- **A reply is written and saved whether or not anyone is reading.** The widget's message id
  makes a retry replay the answer instead of paying for it twice. One reply at a time.
- **What streams is checked.** Unreal citations never show; `done` carries the whole checked
  text, which the widget shows in the end. Visitors never see costs, credit, chunk ids,
  refusal reasons or provider errors.
- **Limits:** messages a minute per session and an hour per address and assistant, 30 messages
  a conversation, one reply in flight, and a daily credit limit that is **on by default** (200
  credits) and counts every call a visitor causes.
- **Conversations are deleted** after the account's retention (30 days). Tickets are kept.

## Rejected

- Cookies: browsers block them in third-party frames.
- History sent by the browser: a visitor could forge what the assistant said.
- WebSockets: one request and one streamed reply is all a turn needs.

## Limits

- A script can send any `Origin`; the limits and the daily cap are what bound it.
- Text streams before it is known that the model will refuse. After more than 150 characters
  it is on screen until `cannot_answer` tells the widget to drop it.
- Tickets (an email and a question) are not covered by the 30-day deletion.
- The cap on replies being written is per API process.
- Behind a proxy, the visitor's address needs `--proxy-headers` with a trusted proxy.
- Not yet tried with real models, and the changed answering prompt has not been evaluated.
