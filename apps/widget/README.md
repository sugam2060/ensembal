# Chat widget

What a business's visitors see: a button in the corner of their website that opens a chat
with their assistant. Vite and strict TypeScript, no framework.

- [Put the widget on a website](#put-the-widget-on-a-website)
  - [Plain HTML, CSS and JavaScript](#plain-html-css-and-javascript)
  - [Next.js](#nextjs)
  - [React](#react)
- [When something does not work](#when-something-does-not-work)
- [Going live](#going-live)
- [Working on the widget](#working-on-the-widget)

## Put the widget on a website

However the website is made, it needs one script tag. The steps before that are the same
for every website.

### 1. Run the platform

With Docker, from the repository root. This builds the widget too:

```powershell
docker compose up --build
```

From source instead: build the widget in `apps/widget`, then start the API, the worker and
the dashboard as the root `CLAUDE.md` describes. The API serves the built files.

```powershell
npm ci
```

```powershell
npm run build
```

The API is then at `http://localhost:8000` and the dashboard at `http://localhost:3000`.

### 2. Publish the assistant

In the dashboard, open the assistant and click **Publish**. The button appears once both
eval suites (RAG and agent) pass the gate: at least 20 approved questions each, 90% passed
and every must-pass question passing.

For a local trial only, you can lower the number of questions: set `EVAL_MIN_CASES=5` in
`apps/api/.env`, restart the API, and set it back to 20 afterwards. Eval runs and chats call
real models, so they use the assistant's credit.

### 3. List the website

On the assistant's page, under **Website widget**, add the address of the website that will
show the chat, one a line, and save.

An address is the scheme, host and port, with no path:

| Website | Write |
|---|---|
| A live site | `https://www.example.com` |
| The same site without `www` | `https://example.com` (a separate address) |
| Vite on your machine | `http://localhost:5173` |
| Next.js on port 3001 | `http://localhost:3001` |

A website that is not listed gets no chat button. A change takes effect at once.

### 4. Copy the script tag

It is in the same section:

```html
<script src="http://localhost:8000/loader.js" data-key="pk_live_your_key" async></script>
```

- `src` is where the API is (`PUBLIC_URL` in its settings).
- `data-key` names the assistant. It is public and grants nothing by itself, so it can be in
  your page's source.

Color, position, light or dark, corners, heading, greeting and suggested questions are set
in the dashboard (**Edit**, then **Widget**), not in the tag.

## Plain HTML, CSS and JavaScript

Put the tag just before `</body>` on every page that should have the chat:

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>My shop</title>
    <link rel="stylesheet" href="styles.css" />
  </head>
  <body>
    <h1>My shop</h1>

    <script src="http://localhost:8000/loader.js" data-key="pk_live_your_key" async></script>
  </body>
</html>
```

Your CSS cannot restyle the widget, and the widget does not change your page's styles.

Open the page through a web server. A file opened straight from disk (`file://`) has no
address to list, so no button appears. In the page's folder:

```powershell
python -m http.server 5500
```

Then add `http://localhost:5500` to the websites and open it.

**Adding it from JavaScript** instead, for example only on some pages:

```js
if (location.pathname.startsWith("/help")) {
  const script = document.createElement("script");
  script.src = "http://localhost:8000/loader.js";
  script.async = true;
  script.dataset.key = "pk_live_your_key";
  document.body.appendChild(script);
}
```

## Next.js

The dashboard uses port 3000, so run your app on another port on the same machine:

```powershell
npx next dev -p 3001
```

Add `http://localhost:3001` to the websites. Then put the settings in `.env.local`:

```bash
NEXT_PUBLIC_WIDGET_URL=http://localhost:8000
NEXT_PUBLIC_WIDGET_KEY=pk_live_your_key
```

`NEXT_PUBLIC_` values are written into the app when it is built, so restart `next dev`, or
build again, after changing them.

### App Router

In `app/layout.tsx`, keeping what you already have there:

```tsx
import Script from "next/script";

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
      <Script
        src={`${process.env.NEXT_PUBLIC_WIDGET_URL}/loader.js`}
        data-key={process.env.NEXT_PUBLIC_WIDGET_KEY}
        strategy="afterInteractive"
      />
    </html>
  );
}
```

The layout file needs no `"use client"`.

### Pages Router

In `pages/_app.tsx`:

```tsx
import type { AppProps } from "next/app";
import Script from "next/script";

export default function App({ Component, pageProps }: AppProps) {
  return (
    <>
      <Component {...pageProps} />
      <Script
        src={`${process.env.NEXT_PUBLIC_WIDGET_URL}/loader.js`}
        data-key={process.env.NEXT_PUBLIC_WIDGET_KEY}
        strategy="afterInteractive"
      />
    </>
  );
}
```

## React

These steps are for Vite, whose dev server is `http://localhost:5173`. Add that address to
the websites.

### On every page

The simplest way: put the tag in `index.html`, just before `</body>`.

```html
<script src="http://localhost:8000/loader.js" data-key="pk_live_your_key" async></script>
```

### From a component

Use this to choose when the chat appears, for example only after someone signs in. In
`.env.local`:

```bash
VITE_WIDGET_URL=http://localhost:8000
VITE_WIDGET_KEY=pk_live_your_key
```

`src/SupportWidget.tsx`:

```tsx
import { useEffect } from "react";

export function SupportWidget() {
  useEffect(() => {
    const src = `${import.meta.env.VITE_WIDGET_URL}/loader.js`;
    // Add it once: React runs effects twice in development.
    if (document.querySelector(`script[src="${src}"]`)) return;
    const script = document.createElement("script");
    script.src = src;
    script.async = true;
    script.dataset.key = import.meta.env.VITE_WIDGET_KEY;
    document.body.appendChild(script);
  }, []);
  return null;
}
```

Render it once, near the top of the app:

```tsx
import { SupportWidget } from "./SupportWidget";

export default function App() {
  return (
    <>
      {/* your app */}
      <SupportWidget />
    </>
  );
}
```

Once loaded, the button stays until the page is reloaded: removing the component does not
remove it.

With Create React App, read `process.env.REACT_APP_WIDGET_URL` and
`process.env.REACT_APP_WIDGET_KEY` instead, and start it on a port other than 3000.

## When something does not work

Open the browser's developer tools and look at the Network and Console tabs.

| What you see | Cause and fix |
|---|---|
| No button, and no request for `loader.js` | The script tag is not on the page |
| `loader.js` fails to load | The API is not running, or `src` has the wrong address |
| `loader.js` returns 503 | The widget is not built: `npm run build` in `apps/widget` |
| `appearance` returns 403 (the console may say CORS) | The website's address is not listed exactly |
| `appearance` returns 404 | The key is wrong or replaced, or the assistant is not published |
| Blocked by Content Security Policy | See below |
| The chat says it is unavailable | The assistant has no credit, or visitors used up today's limit |
| "Too many messages" | 10 messages a minute for each visitor; wait a moment |

If your website sends a Content Security Policy, allow the API's address in it:

```
script-src http://localhost:8000;
connect-src http://localhost:8000;
frame-src http://localhost:8000;
```

Add these to the sources you already have; do not replace them.

## Going live

- The API needs a public `https` address, with `PUBLIC_URL` set to it, so the dashboard
  shows the right tag. A deployed website cannot reach your `localhost`.
- Use `https` for the website too, and list its real address.
- Do not add an `integrity` hash to the script tag: `loader.js` is updated in place, so the
  hash would stop matching after the next release and the button would disappear. This means
  your website trusts whatever the API's address serves.
- Behind a proxy, run the API with `--proxy-headers` and name the proxy as trusted, or every
  visitor shares one rate limit.
- **Unpublish** in the dashboard turns the chat off everywhere at once. **New key** stops the
  old script tag.

Deploying the platform itself is not set up yet.

## Working on the widget

- `src/loader.ts`: the script in the script tag. It draws the button and holds the chat in
  an iframe. The build fails if it passes 10 KB gzipped.
- `src/chat/`: the page inside the iframe. `src/markdown.ts` renders answers without ever
  parsing HTML, and `src/sse.ts` reads the stream.

```powershell
npm run typecheck; npm test; npm run build
```

The API serves `dist/` (`GET /loader.js` and `GET /embed/{key}`), so build after a change.

`demo/` is a stand-in for a customer's website, with styles that try to get in the widget's
way. Add `http://localhost:4173` to an assistant's websites, then:

```powershell
npm run demo -- pk_live_your_key
```
