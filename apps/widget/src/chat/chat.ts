import { textOn, type ChatConfig } from "../config";
import { markdown } from "../markdown";
import { eventReader } from "../sse";
import { element, icon } from "./dom";

export type Deps = {
  base: string; // /v1/widget/{key}
  fetch: (url: string, init?: RequestInit) => Promise<Response>;
  token: (fresh: boolean) => Promise<string>; // from the website's page
  storage: Pick<Storage, "getItem" | "setItem" | "removeItem">;
  close: () => void;
};

export type Chat = {
  resume: () => Promise<void>;
  settled: () => Promise<void>;
  focus: () => void;
};

type Source = { number: number; title: string; page: number | null };
type Said = {
  role: "user" | "assistant";
  text: string;
  cannot_answer: boolean;
  citations: Source[];
};

const NOT_FOUND = "I couldn't find that in what I have. The team can answer it by email.";
const FAILED = "Something went wrong.";
const DROPPED = "The connection dropped before the answer finished.";

export function createChat(root: HTMLElement, config: ChatConfig, deps: Deps): Chat {
  let conversation: string | null = null;
  let generation = 0; // a new chat leaves the old one's reply behind
  let busy = false;
  let pending: Promise<void> = Promise.resolve();
  let lastQuestion = "";
  const storageKey = `chat:${deps.base}`; // two assistants can share a website

  root.classList.add("chat");
  root.dataset.mode = config.mode;
  root.dataset.corners = config.corners;
  root.style.setProperty("--accent", config.color);
  root.style.setProperty("--on-accent", textOn(config.color));

  const fresh = element("button", { type: "button", ariaLabel: "New chat" }, icon("new"));
  const close = element("button", { type: "button", ariaLabel: "Close chat" }, icon("close"));
  const log = element("div", { className: "log", tabIndex: 0, ariaLabel: "Conversation" });
  const status = element("p", { className: "sr-only", role: "status" });
  const input = element("textarea", {
    rows: 1,
    maxLength: 2000,
    placeholder: "Ask a question",
    ariaLabel: "Your message",
  });
  const sendButton = element("button", { type: "submit", ariaLabel: "Send" }, icon("send"));
  const composer = element("form", { className: "composer" }, input, sendButton);
  root.replaceChildren(
    element("header", {}, element("h1", {}, config.title), fresh, close),
    log,
    status,
    composer,
  );

  composer.addEventListener("submit", (event) => {
    event.preventDefault();
    submit(input.value);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      composer.requestSubmit();
    }
  });
  input.addEventListener("input", grow);
  fresh.addEventListener("click", restart);
  close.addEventListener("click", deps.close);
  root.addEventListener("keydown", (event) => {
    if (event.key === "Escape") deps.close();
  });
  welcome();

  function welcome(): void {
    const suggestions = element("div", { className: "suggestions" });
    for (const question of config.suggestions) {
      const button = element("button", { type: "button" }, question);
      button.addEventListener("click", () => submit(question));
      suggestions.append(button);
    }
    log.replaceChildren(
      element("div", { className: "welcome" }, element("p", {}, config.greeting), suggestions),
    );
  }

  function restart(): void {
    generation++;
    conversation = null;
    remember(null);
    setBusy(false);
    status.textContent = "";
    welcome();
    input.focus();
  }

  function submit(value: string): void {
    const message = value.trim();
    if (!message || busy) return;
    if (value === input.value) input.value = "";
    grow();
    log.querySelector(".suggestions")?.remove();
    for (const old of log.querySelectorAll(".retry")) old.remove();
    add(visitor(message));
    lastQuestion = message;
    ask(message, crypto.randomUUID());
  }

  function ask(message: string, id: string): void {
    setBusy(true);
    const mine = generation;
    pending = reply(message, id, mine).finally(() => {
      if (mine === generation) setBusy(false);
    });
  }

  async function reply(message: string, id: string, mine: number): Promise<void> {
    const body = element("div", { className: "body" }, typing());
    const answer = element("div", { className: "from-assistant" }, body);
    add(answer);
    const retry = () => {
      answer.remove();
      ask(message, id); // the same id: an answer already written is not paid for twice
    };
    const current = () => mine === generation;
    let finished = false;
    try {
      const response = await call("/chat", {
        method: "POST",
        body: JSON.stringify({ message_id: id, message }),
      });
      if (!current()) return;
      if (!response.ok || !response.body) {
        await refused(response, answer, body, retry);
        return;
      }
      const key = response.headers.get("X-Conversation-Key");
      if (key) remember((conversation = key));
      let streamed = "";
      let due = false; // the whole answer is rebuilt each time, so not on every piece
      const sources: Source[] = [];
      const read = eventReader((name, data) => {
        if (!current() || finished) return;
        const payload = data as Record<string, unknown>;
        follow(() => {
          if (name === "text") {
            streamed += String(payload.delta);
            if (due) return;
            due = true;
            setTimeout(() => {
              due = false;
              if (!current() || finished) return;
              follow(() => {
                body.replaceChildren(markdown(streamed));
                body.classList.add("streaming");
              });
            }, 50);
          } else if (name === "citation") {
            sources.push(data as Source);
          } else if (name === "done") {
            finished = true;
            complete(answer, body, String(payload.text), payload.citations as Source[]);
            status.textContent = body.textContent;
          } else if (name === "cannot_answer") {
            finished = true;
            cannotAnswer(answer, body);
          } else if (name === "error") {
            finished = true;
            problem(answer, body, String(payload.message), payload.unavailable ? null : retry);
          }
        });
      });
      const reader = response.body.getReader();
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        read(value);
      }
    } catch {
      // fetch and read fail the same way: the connection is gone
    }
    if (current() && !finished) follow(() => problem(answer, body, DROPPED, retry));
  }

  async function call(path: string, init: RequestInit, renewed = false): Promise<Response> {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${await deps.token(renewed)}`,
      "Content-Type": "application/json",
    };
    if (conversation) headers["X-Conversation-Key"] = conversation;
    const response = await deps.fetch(deps.base + path, { ...init, headers });
    if (response.status === 401 && !renewed) return call(path, init, true);
    return response;
  }

  async function refused(
    response: Response,
    answer: HTMLElement,
    body: HTMLElement,
    retry: () => void,
  ): Promise<void> {
    if (response.status === 429) {
      problem(answer, body, "Too many messages. Wait a moment, then try again.", retry);
      return;
    }
    const detail = await response
      .json()
      .then((data: { detail?: unknown }) => String(data.detail ?? ""))
      .catch(() => "");
    if (response.status === 409 && detail.includes("new chat")) {
      const again = element("button", { type: "button", className: "action" }, "Start a new chat");
      again.addEventListener("click", restart);
      body.replaceChildren(element("p", {}, "This chat is long."), again);
    } else if (response.status === 409) {
      problem(answer, body, "Still answering your last message.", retry);
    } else {
      problem(answer, body, FAILED, retry);
    }
  }

  function complete(
    answer: HTMLElement,
    body: HTMLElement,
    text: string,
    sources: Source[],
  ): void {
    body.classList.remove("streaming");
    body.replaceChildren(markdown(text));
    if (sources.length) {
      const list = element("ol", { className: "sources", ariaLabel: "Sources" });
      for (const source of sources) {
        const where = source.page === null ? source.title : `${source.title}, page ${source.page}`;
        list.append(element("li", { value: source.number }, where));
      }
      answer.append(list);
    }
    const copy = element("button", { type: "button", className: "copy" }, "Copy");
    copy.addEventListener("click", () => {
      void navigator.clipboard?.writeText(text).then(() => (copy.textContent = "Copied"));
    });
    answer.append(copy);
  }

  function cannotAnswer(answer: HTMLElement, body: HTMLElement): void {
    body.classList.remove("streaming");
    body.replaceChildren(element("p", {}, NOT_FOUND));
    answer.append(ticketForm());
    status.textContent = NOT_FOUND;
  }

  /** Without `retry` there is nothing to try again, so offer to leave the question. */
  function problem(
    answer: HTMLElement,
    body: HTMLElement,
    message: string,
    retry: (() => void) | null,
  ): void {
    body.classList.remove("streaming");
    const note = element("p", { className: "problem" }, sentence(message));
    body.replaceChildren(note);
    if (retry) {
      const again = element("button", { type: "button", className: "action retry" }, "Try again");
      again.addEventListener("click", retry);
      body.append(again);
    } else {
      answer.append(ticketForm());
    }
    status.textContent = note.textContent;
  }

  function ticketForm(): HTMLFormElement {
    const email = element("input", {
      type: "email",
      required: true,
      maxLength: 320,
      autocomplete: "email",
    });
    const question = element("textarea", { rows: 3, required: true, maxLength: 2000 });
    question.value = lastQuestion;
    const note = element("p", { className: "note" }, `${config.title} gets both, to reply to you.`);
    const submitButton = element("button", { type: "submit", className: "action" }, "Send to the team");
    const form = element(
      "form",
      { className: "ticket" },
      element("label", {}, "Your email", email),
      element("label", {}, "Your question", question),
      note,
      submitButton,
    );
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      submitButton.disabled = true;
      const mine = generation;
      pending = call("/tickets", {
        method: "POST",
        body: JSON.stringify({ email: email.value, question: question.value }),
      })
        .then((response) => response.status === 201)
        .catch(() => false)
        .then((sent) => {
          if (mine !== generation) return;
          if (sent) {
            form.replaceWith(element("p", { className: "note" }, "Sent. They will reply by email."));
            status.textContent = "Sent. They will reply by email.";
          } else {
            submitButton.disabled = false;
            note.textContent = "That was not sent. Check the email address and try again.";
          }
        });
    });
    return form;
  }

  async function resume(): Promise<void> {
    conversation = recall();
    if (!conversation) return;
    const mine = generation;
    try {
      const response = await call("/conversation", { method: "GET" });
      const { messages } = (await response.json()) as { messages: Said[] };
      if (!response.ok || mine !== generation || busy || !messages.length) return;
      log.replaceChildren();
      for (const said of messages) {
        if (said.role === "user") {
          add(visitor((lastQuestion = said.text)));
          continue;
        }
        if (!said.text && !said.cannot_answer) continue;
        const body = element("div", { className: "body" });
        const answer = element("div", { className: "from-assistant" }, body);
        add(answer);
        if (said.cannot_answer) body.append(element("p", {}, NOT_FOUND));
        else complete(answer, body, said.text, said.citations);
      }
      log.scrollTop = log.scrollHeight;
    } catch {
      // nothing to repaint: the greeting stays
    }
  }

  function add(node: HTMLElement): void {
    log.append(node);
    log.scrollTop = log.scrollHeight;
  }

  /** Stay at the end while it is being written, unless the visitor scrolled up to read. */
  function follow(change: () => void): void {
    const atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
    change();
    if (atEnd) log.scrollTop = log.scrollHeight;
  }

  function setBusy(value: boolean): void {
    busy = value;
    sendButton.disabled = value;
    log.setAttribute("aria-busy", String(value));
  }

  function grow(): void {
    input.style.height = "auto";
    input.style.height = `${input.scrollHeight}px`;
  }

  // Storage can be blocked in a frame: the chat then lasts as long as the page.
  function recall(): string | null {
    try {
      return deps.storage.getItem(storageKey);
    } catch {
      return null;
    }
  }

  function remember(key: string | null): void {
    try {
      if (key) deps.storage.setItem(storageKey, key);
      else deps.storage.removeItem(storageKey);
    } catch {
      return;
    }
  }

  return { resume, settled: () => pending, focus: () => input.focus() };
}

function visitor(message: string): HTMLElement {
  return element("div", { className: "from-visitor" }, message);
}

function typing(): HTMLElement {
  return element(
    "span",
    { className: "typing", role: "img", ariaLabel: "Writing" },
    element("i", {}),
    element("i", {}),
    element("i", {}),
  );
}

/** The API's messages start lower case and have no full stop. */
function sentence(message: string): string {
  const text = message.charAt(0).toUpperCase() + message.slice(1);
  return /[.!?]$/.test(text) ? text : `${text}.`;
}
