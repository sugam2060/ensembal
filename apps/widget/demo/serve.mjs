// A stand-in for a customer's website, on its own origin, with styles that try to get in
// the widget's way. Add http://localhost:4173 to the assistant's websites, then:
//   npm run demo -- <publishable key> [API address]
import { createServer } from "node:http";

const [key, api = "http://localhost:8000"] = process.argv.slice(2);
if (!/^pk_live_[A-Za-z0-9]+$/.test(key ?? "")) {
  console.error("usage: npm run demo -- <publishable key> [API address]");
  process.exit(1);
}

const page = `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Demo shop</title>
<style>
  * { font-family: Georgia, serif !important; }
  body { margin: 0; padding: 48px 24px; background: #fbfaf7; color: #232323; max-width: 640px; }
  div, button, iframe { border: 3px dashed hotpink; line-height: 3; text-transform: uppercase; }
</style>
<h1>Demo shop</h1>
<p>A customer's website. The chat button at the bottom comes from the one script tag.</p>
<script src="${new URL("/loader.js", api).href}" data-key="${key}" async></script>
`;

createServer((request, response) => {
  response.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
  response.end(page);
}).listen(4173, "127.0.0.1", () => console.log("http://localhost:4173"));
