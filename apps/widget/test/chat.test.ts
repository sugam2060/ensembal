// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from "vitest";

import { createChat, type Chat, type Deps } from "../src/chat/chat";
import type { ChatConfig } from "../src/config";

const config: ChatConfig = {
  color: "#0f766e",
  mode: "auto",
  corners: "round",
  title: "Acme help",
  greeting: "Hi, how can I help?",
  suggestions: ["Where is my order?"],
  origins: ["https://shop.example"],
};

type Call = { url: string; method: string; headers: Record<string, string>; body: any };

const frame = (name: string, data: unknown) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
const answered = (text: string) =>
  frame("text", { delta: text }) +
  frame("done", { message_id: "m", text });

const sse = (body: string) =>
  new Response(body, { headers: { "X-Conversation-Key": "chat-key" } });

function setup(...replies: (Response | Error)[]) {
  const calls: Call[] = [];
  const root = document.createElement("main");
  document.body.replaceChildren(root);
  const deps: Deps = {
    base: "/v1/widget/pk",
    fetch: vi.fn(async (url: string, init: RequestInit = {}) => {
      calls.push({
        url,
        method: init.method ?? "GET",
        headers: (init.headers ?? {}) as Record<string, string>,
        body: init.body ? JSON.parse(init.body as string) : undefined,
      });
      const reply = replies.shift();
      if (!reply) throw new Error("no reply prepared");
      if (reply instanceof Error) throw reply;
      return reply;
    }),
    token: vi.fn(async (fresh: boolean) => (fresh ? "second" : "first")),
    storage: window.sessionStorage,
    close: vi.fn(),
  };
  const chat = createChat(root, config, deps);
  return { root, deps, calls, chat };
}

const text = (root: Element) => root.querySelector(".log")?.textContent ?? "";
const button = (root: Element, name: string) =>
  [...root.querySelectorAll("button")].find(
    (b) => (b.getAttribute("aria-label") ?? b.textContent) === name,
  );

async function send(chat: Chat, root: Element, message: string) {
  root.querySelector("textarea")!.value = message;
  root.querySelector("form")!.requestSubmit();
  await chat.settled();
}

beforeEach(() => window.sessionStorage.clear());

describe("createChat", () => {
  it("greets, and a suggestion asks it", async () => {
    const { root, calls, chat } = setup(sse(answered("It shipped.")));
    expect(text(root)).toContain("Hi, how can I help?");

    button(root, "Where is my order?")!.click();
    await chat.settled();

    expect(calls[0]!.body.message).toBe("Where is my order?");
    expect(button(root, "Where is my order?")).toBeUndefined();
  });

  it("shows the answer and no sources", async () => {
    const { root, calls, chat } = setup(sse(answered("**30 days**.")));

    await send(chat, root, " Refunds? ");

    expect(calls[0]).toMatchObject({ url: "/v1/widget/pk/chat", method: "POST" });
    expect(calls[0]!.headers.Authorization).toBe("Bearer first");
    expect(calls[0]!.body.message).toBe("Refunds?");
    expect(root.querySelector(".from-assistant strong")!.textContent).toBe("30 days");
    expect(root.querySelector(".from-assistant ol")).toBeNull();
    expect(root.querySelector("textarea")!.value).toBe("");
    expect(root.querySelector("[role=status]")!.textContent).toContain("30 days");
  });

  it("sends the conversation key from then on", async () => {
    const { root, calls, chat } = setup(sse(answered("a")), sse(answered("b")));

    await send(chat, root, "one");
    await send(chat, root, "two");

    expect(calls[0]!.headers["X-Conversation-Key"]).toBeUndefined();
    expect(calls[1]!.headers["X-Conversation-Key"]).toBe("chat-key");
    expect(calls[1]!.body.message_id).not.toBe(calls[0]!.body.message_id);
  });

  it("asks again with the same id after a failure", async () => {
    const failed = frame("error", { message: "Something went wrong.", unavailable: false });
    const { root, calls, chat } = setup(sse(failed), sse(answered("Done.")));

    await send(chat, root, "Refunds?");
    expect(text(root)).toContain("Something went wrong.");
    button(root, "Try again")!.click();
    await chat.settled();

    expect(calls[1]!.body).toEqual(calls[0]!.body);
    expect(text(root)).not.toContain("Something went wrong.");
    expect(root.querySelectorAll(".from-visitor")).toHaveLength(1);
  });

  it("offers a retry when the connection drops", async () => {
    const half = frame("text", { delta: "Half an ans" });
    const { root, chat } = setup(sse(half));

    await send(chat, root, "Refunds?");

    expect(button(root, "Try again")).toBeDefined();
  });

  it("asks for a new session once when the old one ran out", async () => {
    const expired = new Response('{"detail":"expired"}', { status: 401 });
    const { root, calls, deps, chat } = setup(expired, sse(answered("ok")));

    await send(chat, root, "Refunds?");

    expect(deps.token).toHaveBeenLastCalledWith(true);
    expect(calls[1]!.headers.Authorization).toBe("Bearer second");
    expect(root.querySelector(".from-assistant")!.textContent).toContain("ok");
  });

  it("shows the assistant's own words and the contact form when it cannot answer", async () => {
    const refused = frame("text", { delta: "Let me think about" }) + frame("cannot_answer", { text: "I only help with orders." });
    const { root, calls, chat } = setup(sse(refused), new Response(null, { status: 201 }));

    await send(chat, root, "Do you sell boats?");

    expect(text(root)).not.toContain("Let me think");
    expect(text(root)).toContain("I only help with orders.");
    const email = root.querySelector<HTMLInputElement>("input[type=email]")!;
    expect(root.querySelector<HTMLTextAreaElement>(".ticket textarea")!.value).toBe(
      "Do you sell boats?",
    );
    email.value = "a@b.example";
    root.querySelector<HTMLFormElement>(".ticket")!.requestSubmit();
    await chat.settled();

    expect(calls[1]).toMatchObject({ url: "/v1/widget/pk/tickets", method: "POST" });
    expect(calls[1]!.body).toEqual({ email: "a@b.example", question: "Do you sell boats?" });
    expect(text(root)).toContain("Sent.");
  });

  it("says when too much was sent, without losing the message", async () => {
    const busy = new Response('{"detail":"too many requests"}', { status: 429 });
    const { root, chat } = setup(busy);

    await send(chat, root, "Refunds?");

    expect(text(root)).toContain("Too many messages");
    expect(button(root, "Try again")).toBeDefined();
  });

  it("repaints an earlier conversation and can start a new one", async () => {
    window.sessionStorage.setItem("chat:/v1/widget/pk", "chat-key");
    const said = {
      messages: [
        { role: "user", text: "Refunds?", cannot_answer: false },
        { role: "assistant", text: "30 days.", cannot_answer: false },
        { role: "assistant", text: "Not something I know.", cannot_answer: true },
        { role: "assistant", text: "", cannot_answer: true },
      ],
    };
    const { root, calls, chat } = setup(new Response(JSON.stringify(said)));

    await chat.resume();

    expect(calls[0]!.headers["X-Conversation-Key"]).toBe("chat-key");
    expect(text(root)).toContain("30 days");
    expect(text(root)).toContain("Not something I know.");
    expect(text(root)).toContain("Sorry, I can't help with that one. The team can answer it by email."); // one saved without words
    button(root, "New chat")!.click();
    expect(text(root)).not.toContain("30 days");
    expect(text(root)).toContain("Hi, how can I help?");
    expect(window.sessionStorage.getItem("chat:/v1/widget/pk")).toBeNull();
  });

  it("closes from the header and with Escape", () => {
    const { root, deps } = setup();

    button(root, "Close chat")!.click();
    root.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));

    expect(deps.close).toHaveBeenCalledTimes(2);
  });
});
