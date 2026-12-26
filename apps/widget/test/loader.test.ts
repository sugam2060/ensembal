// @vitest-environment jsdom
import { beforeAll, describe, expect, it, vi } from "vitest";

const API = "https://api.example";
const look = {
  color: "#0f766e",
  position: "right",
  mode: "auto",
  corners: "round",
  title: "Acme help",
};

let root: ShadowRoot;

beforeAll(async () => {
  // jsdom's style sheets cannot be filled from a string.
  CSSStyleSheet.prototype.replaceSync ??= () => undefined;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) =>
      url.endsWith("/appearance")
        ? new Response(JSON.stringify(look))
        : new Response("", { status: 429 }),
    ),
  );
  const attach = HTMLElement.prototype.attachShadow;
  vi.spyOn(HTMLElement.prototype, "attachShadow").mockImplementation(function (this: HTMLElement) {
    root = attach.call(this, { mode: "open" });
    return root;
  });
  const script = document.createElement("script");
  script.src = `${API}/loader.js`;
  script.dataset.key = "pk_live_abc";
  Object.defineProperty(document, "currentScript", { value: script, configurable: true });
  await import("../src/loader");
  await vi.waitFor(() => expect(root?.querySelector(".button")).toBeTruthy());
});

const button = () => root.querySelector<HTMLButtonElement>(".button")!;
const panel = () => root.querySelector(".panel")!;
const frame = () => root.querySelector("iframe");

function fromFrame(type: string) {
  window.dispatchEvent(
    new MessageEvent("message", { data: { type }, origin: API, source: frame()!.contentWindow }),
  );
}

describe("loader", () => {
  it("keeps its own close button until the chat has drawn, and reloads one that did not", () => {
    button().click();
    const first = frame();
    expect(panel().classList.contains("drawn")).toBe(false);

    button().click(); // close
    button().click(); // open again
    expect(frame()).not.toBe(first);
    expect(root.querySelectorAll("iframe")).toHaveLength(1);

    fromFrame("drawn");
    expect(panel().classList.contains("drawn")).toBe(true);
    const drawn = frame();
    button().click();
    button().click();
    expect(frame()).toBe(drawn);
  });
});
