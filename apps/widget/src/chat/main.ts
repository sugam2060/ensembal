/** Inside the iframe: the page gets its session from the website's page, by postMessage. */
import type { ChatConfig } from "../config";
import { createChat } from "./chat";

const config = JSON.parse(document.getElementById("config")!.textContent) as ChatConfig;
const key = location.pathname.split("/").pop() ?? "";
const parent = window.parent;

let token: string | null = null;
let waiting: ((token: string) => void)[] = [];

// Nothing secret is ever sent up, so it does not matter which listed website hears it.
const tell = (type: "ready" | "drawn" | "need-token" | "close") =>
  parent.postMessage({ source: "support-widget", type }, "*");

let chat: ReturnType<typeof createChat> | null = null;

window.addEventListener("message", (event) => {
  if (event.source !== parent || !config.origins.includes(event.origin)) return;
  const data = event.data as { type?: unknown; token?: unknown };
  if (data.type === "open") chat?.focus();
  if (data.type !== "token" || typeof data.token !== "string") return;
  token = data.token;
  for (const give of waiting.splice(0)) give(token);
  if (!chat) {
    chat = createChat(document.getElementById("app")!, config, {
      base: `/v1/widget/${key}`,
      fetch: (url, init) => fetch(url, { ...init, credentials: "omit" }),
      token: (fresh) => {
        if (token && !fresh) return Promise.resolve(token);
        return new Promise((resolve, reject) => {
          waiting.push(resolve);
          setTimeout(() => reject(new Error("no session")), 15_000);
          tell("need-token");
        });
      },
      storage: {
        getItem: (name) => window.sessionStorage.getItem(name),
        setItem: (name, value) => window.sessionStorage.setItem(name, value),
        removeItem: (name) => window.sessionStorage.removeItem(name),
      },
      close: () => tell("close"),
    });
    tell("drawn");
    void chat.resume();
    chat.focus();
  }
});

tell("ready");
