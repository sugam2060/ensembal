/**
 * The part of Markdown an answer uses, built node by node. The text comes from a model
 * that read untrusted documents, so it is never parsed as HTML, images are never loaded,
 * and only https and mailto addresses become links.
 */
const FENCE = /^\s*```/;
const BULLET = /^\s*[-*•]\s+(.*)$/;
const NUMBERED = /^\s*(\d{1,3})[.)]\s+(.*)$/;
const HEADING = /^\s*#{1,6}\s+(.*)$/;

// In order: code, link, citation, bold, italic, bare address.
const INLINE =
  /`([^`\n]+)`|(?<!!)\[([^[\]\n]{1,300})\]\(([^()\s]{1,2000})\)|\[(\d{1,3})\]|\*\*([^\n]{1,500}?)\*\*|\*(?!\s)([^*\n]{1,500}?)(?<!\s)\*(?!\w)|\b(https:\/\/[^\s<>()[\]]*[^\s<>()[\].,;:!?'"])/g;

export function markdown(text: string): DocumentFragment {
  const out = document.createDocumentFragment();
  const lines = text.replace(/\r/g, "").split("\n");
  let paragraph = null as HTMLElement | null;
  let list = null as HTMLElement | null;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i] ?? "";
    if (FENCE.test(line)) {
      const code: string[] = [];
      while (++i < lines.length && !FENCE.test(lines[i] ?? "")) code.push(lines[i] ?? "");
      out.append(element("pre", element("code", code.join("\n"))));
      paragraph = list = null;
      continue;
    }
    const bullet = BULLET.exec(line);
    const numbered = NUMBERED.exec(line);
    const heading = HEADING.exec(line);
    if (bullet || numbered) {
      const tag = bullet ? "ul" : "ol";
      if (list?.localName !== tag) {
        list = element(tag);
        const first = Number(numbered?.[1] ?? 1);
        if (first !== 1) list.setAttribute("start", String(first));
        out.append(list);
      }
      list.append(element("li", ...inline(bullet?.[1] ?? numbered?.[2] ?? "")));
      paragraph = null;
    } else if (heading) {
      out.append(element("p", element("strong", ...inline(heading[1] ?? ""))));
      paragraph = list = null;
    } else if (!line.trim()) {
      paragraph = list = null;
    } else {
      if (paragraph) paragraph.append(element("br"));
      else out.append((paragraph = element("p")));
      paragraph.append(...inline(line));
      list = null;
    }
  }
  return out;
}

function inline(text: string): (Node | string)[] {
  const parts: (Node | string)[] = [];
  let at = 0;
  for (const match of text.matchAll(INLINE)) {
    const [whole, code, label, address, cited, bold, italic, bare] = match;
    let node: Node | undefined;
    if (code !== undefined) node = element("code", code);
    else if (label !== undefined && address !== undefined) node = link(address, label);
    else if (cited !== undefined) node = citation(cited);
    else if (bold !== undefined) node = element("strong", ...inline(bold));
    else if (italic !== undefined) node = element("em", ...inline(italic));
    else if (bare !== undefined) node = link(bare, bare);
    if (!node) continue; // an address we do not link stays as written
    if (match.index > at) parts.push(text.slice(at, match.index));
    parts.push(node);
    at = match.index + whole.length;
  }
  if (at < text.length) parts.push(text.slice(at));
  return parts;
}

function link(address: string, label: string): HTMLAnchorElement | undefined {
  if (!/^(https:\/\/|mailto:)/i.test(address)) return undefined;
  const a = element("a", label);
  a.setAttribute("href", address);
  a.target = "_blank";
  a.rel = "noopener noreferrer nofollow";
  return a;
}

function citation(number: string): HTMLElement {
  const mark = element("sup", number);
  mark.className = "cite";
  return mark;
}

function element<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  ...children: (Node | string)[]
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.append(...children);
  return node;
}
