// @vitest-environment jsdom
import { describe, expect, it } from "vitest";

import { markdown } from "../src/markdown";

function html(text: string): string {
  const box = document.createElement("div");
  box.append(markdown(text));
  return box.innerHTML;
}

const NEW_TAB = 'target="_blank" rel="noopener noreferrer nofollow"';

describe("markdown", () => {
  it("makes paragraphs, keeping single line breaks", () => {
    expect(html("One\ntwo\n\nThree")).toBe("<p>One<br>two</p><p>Three</p>");
  });

  it("makes lists, keeping the number they start at", () => {
    expect(html("- a\n* b")).toBe("<ul><li>a</li><li>b</li></ul>");
    expect(html("Steps:\n3. c\n4) d")).toBe('<p>Steps:</p><ol start="3"><li>c</li><li>d</li></ol>');
  });

  it("makes bold, italic, code and headings", () => {
    expect(html("## Refunds\n**30 days**, *not* `a*b*`")).toBe(
      "<p><strong>Refunds</strong></p><p><strong>30 days</strong>, <em>not</em> <code>a*b*</code></p>",
    );
    expect(html("```\n<b>x</b>\n```")).toBe("<pre><code>&lt;b&gt;x&lt;/b&gt;</code></pre>");
  });

  it("leaves underscores and lone stars alone", () => {
    expect(html("a_b_c costs 2 * 3 * 4")).toBe("<p>a_b_c costs 2 * 3 * 4</p>");
  });

  it("shows citations as numbers", () => {
    expect(html("Yes [1][12].")).toBe(
      '<p>Yes <sup class="cite">1</sup><sup class="cite">12</sup>.</p>',
    );
  });

  it("links only to https and mail", () => {
    expect(html("[a](https://x.test/p?q=1) [b](mailto:a@x.test)")).toBe(
      `<p><a href="https://x.test/p?q=1" ${NEW_TAB}>a</a> <a href="mailto:a@x.test" ${NEW_TAB}>b</a></p>`,
    );
    expect(html("See https://x.test/a.")).toBe(
      `<p>See <a href="https://x.test/a" ${NEW_TAB}>https://x.test/a</a>.</p>`,
    );
    for (const url of ["javascript:alert(1)", "data:text/html,x", "http://x.test", "//x.test"]) {
      expect(html(`[a](${url})`), url).not.toContain("<a");
    }
  });

  it("never turns text into elements or loads an image", () => {
    const out = html('<img src=x onerror="alert(1)"> ![p](https://x.test/p.png) <script>1</script>');
    expect(out).not.toMatch(/<(img|script)/);
    expect(out).toContain("&lt;img");
  });
});

describe("markdown given hostile text", () => {
  it.each(["[", "**a ", "*a ", "[a](", "`"])("stays quick on a long run of %j", (piece) => {
    const text = piece.repeat(60_000 / piece.length);
    const started = performance.now();
    markdown(text);
    expect(performance.now() - started).toBeLessThan(1000);
  });
});
