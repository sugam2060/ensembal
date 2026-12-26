/**
 * The one script a business adds to its website. It runs on other people's pages, so it
 * stays small, keeps its styles to itself (a closed shadow root) and trusts only the
 * widget's own frame.
 */
import { textOn, type Appearance } from "./config";

const STYLE = `
.button{position:fixed;bottom:20px;width:58px;height:58px;border:0;border-radius:50%;cursor:pointer;
display:grid;place-items:center;background:var(--accent);color:var(--on-accent);
box-shadow:0 6px 24px rgba(10,14,25,.28);transition:transform .18s ease}
.button:hover{transform:scale(1.06)}
.button:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
.button svg{width:26px;height:26px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.panel{position:fixed;bottom:90px;width:390px;height:min(640px,calc(100vh - 110px));overflow:hidden;
border-radius:var(--radius);box-shadow:0 18px 60px rgba(10,14,25,.26),0 0 0 1px rgba(10,14,25,.08);
visibility:hidden;opacity:0;transform:scale(.92) translateY(12px);
transition:opacity .2s ease,transform .25s cubic-bezier(.2,.9,.3,1.15),visibility 0s .25s}
.panel.open{visibility:visible;opacity:1;transform:none;transition-delay:0s}
iframe{width:100%;height:100%;border:0;display:block}
.right .button,.right .panel{right:20px}
.left .button,.left .panel{left:20px}
.right .panel{transform-origin:bottom right}
.left .panel{transform-origin:bottom left}
@media (max-width:480px){
.right .panel,.left .panel{left:0;right:0;top:var(--top,0);bottom:auto;width:100%;height:var(--height,100%);border-radius:0}
.open.drawn~.button{display:none}}
@media (prefers-reduced-motion:reduce){.button,.panel{transition:none}}
`;
const BUBBLE = "M21 12a8 8 0 0 1-8 8H4l2-3a8 8 0 1 1 15-5Z";
const CROSS = "M6 6l12 12M18 6 6 18";
const RADIUS = { round: "18px", soft: "10px", square: "2px" };

async function start(script: HTMLScriptElement): Promise<void> {
  const key = script.dataset.key;
  if (!key) return;
  const base = new URL(script.src).origin;
  const api = `${base}/v1/widget/${encodeURIComponent(key)}`;
  // A website that is not listed, or an assistant that is off, gets no button at all.
  const response = await fetch(`${api}/appearance`, { credentials: "omit" });
  if (!response.ok) return;
  const look = (await response.json()) as Appearance;

  const host = document.createElement("div");
  // Inline and important: the website's own styles cannot move or restyle it.
  host.setAttribute("style", "all:initial!important;position:static!important;z-index:2147483647!important");
  const root = host.attachShadow({ mode: "closed" });
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(`${STYLE}.panel,.button{z-index:2147483647}`);
  root.adoptedStyleSheets = [sheet];

  const wrapper = document.createElement("div");
  wrapper.className = look.position;
  wrapper.style.setProperty("--accent", look.color);
  wrapper.style.setProperty("--on-accent", textOn(look.color));
  wrapper.style.setProperty("--radius", RADIUS[look.corners]);
  const panel = document.createElement("div");
  panel.className = "panel";
  const button = document.createElement("button");
  button.type = "button";
  button.className = "button";
  wrapper.append(panel, button);
  root.append(wrapper);

  let frame: HTMLIFrameElement | null = null;
  let open = false;

  const draw = () => {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", open ? CROSS : BUBBLE);
    svg.append(path);
    button.replaceChildren(svg);
    button.setAttribute("aria-label", open ? "Close chat" : `Open chat: ${look.title}`);
    button.setAttribute("aria-expanded", String(open));
  };

  const send = (message: { type: "open" } | { type: "token"; token: string }) =>
    frame?.contentWindow?.postMessage(message, base);

  const session = async () => {
    const made = await fetch(`${api}/sessions`, { method: "POST", credentials: "omit" });
    if (made.ok) send({ type: "token", token: ((await made.json()) as { token: string }).token });
  };

  const toggle = (next: boolean) => {
    open = next;
    // One that never drew (no session, no page) is loaded afresh.
    if (open && frame && !panel.classList.contains("drawn")) {
      frame.remove();
      frame = null;
    }
    if (open && !frame) {
      frame = document.createElement("iframe");
      frame.title = look.title;
      frame.allow = "clipboard-write";
      frame.setAttribute(
        "sandbox",
        "allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox",
      );
      frame.src = `${base}/embed/${encodeURIComponent(key)}`;
      panel.append(frame);
    }
    panel.classList.toggle("open", open);
    draw();
    if (open) {
      frame?.focus();
      send({ type: "open" });
    } else {
      button.focus();
    }
  };

  button.addEventListener("click", () => toggle(!open));
  window.addEventListener("message", (event) => {
    if (event.origin !== base || event.source !== frame?.contentWindow) return;
    const { type } = event.data as { type?: unknown };
    if (type === "ready" || type === "need-token") void session().catch(() => undefined);
    else if (type === "drawn") panel.classList.add("drawn");
    else if (type === "close") toggle(false);
  });
  // A phone's keyboard covers the page without resizing it: follow what is still visible.
  const fit = () => {
    const view = window.visualViewport;
    if (!view) return;
    wrapper.style.setProperty("--top", `${view.offsetTop}px`);
    wrapper.style.setProperty("--height", `${view.height}px`);
  };
  window.visualViewport?.addEventListener("resize", fit);
  window.visualViewport?.addEventListener("scroll", fit);
  fit();

  draw();
  document.body.append(host);
}

const script = document.currentScript;
if (script instanceof HTMLScriptElement) {
  const run = () => void start(script).catch(() => undefined);
  if (document.body) run();
  else document.addEventListener("DOMContentLoaded", run);
}
