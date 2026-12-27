// Run only on an isolated Compose stack. Never direct writes to the shared site.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { execFileSync } from "node:child_process";
import { setTimeout as wait } from "node:timers/promises";
import { chromium } from "playwright-core";

const mode = process.argv[2];
assert.ok(["lexical", "hybrid", "outage", "recovery"].includes(mode));
const base = "http://127.0.0.1:8080";
const api = base + "/api";
const check = (label, detail = "") => console.log("PASS", label, detail);
async function request(path, init = {}, expected = 200) {
  const response = await fetch(api + path, { redirect: "error", signal: AbortSignal.timeout(12000), ...init });
  assert.equal(response.status, expected, path + " returned " + response.status);
  return response.json();
}
const search = (term, limit = 100) =>
  request("/listings/search?" + new URLSearchParams({query:term,limit:String(limit)}));
const titles = (data) => data.items.map(x => x.title);
const ids = (data) => data.items.map(x => x.id);
const has = (data, id) => ids(data).includes(id);
assert.equal((await request("/healthz")).status, "ok");
assert.equal((await request("/auth/config")).dev_login_enabled, true);
if (mode === "recovery") {
  assert.equal((await request("/listings")).total,37);
  const id=(await search("violin")).items[0].id;
  await waitForRevision(1,id);
  const result=await search("orchestra",3);
  assert.ok(has(result,id));
  check("Outage publication reindexed automatically on recovery",titles(result));
  process.exit(0);
}
assert.equal((await request("/listings")).total, 36);
check("Caddy, API and seed catalog", 36);

if (mode === "outage") {
  const t = Date.now();
  const data = await search("camera");
  assert.equal(data.total, 6);
  assert.ok(titles(data).every(t => /camera/i.test(t)));
  assert.equal((await search("photography")).total, 0);
  check("BM25 during model outage, milliseconds for two requests", Date.now()-t);
}

if (mode!=="outage") {
  for (const [term, relevant] of [["photography",/camera/i],["cycling",/bike|bicycle/i]]) {
    const results = await search(term, 3);
    console.log(mode, term, results.total, titles(results));
    if (mode === "lexical") assert.equal(results.total, 0);
    else {
      assert.ok(results.items.length >= 1);
      assert.match(results.items[0].title, relevant);
    }
  }
  check("Search retrieval", mode);
}
if (mode === "lexical") {
  await request("/listings/search?query=%20", {}, 422);
  await request("/listings/search?query=chair&limit=101", {}, 422);
  await search("C++ & 50% #1");
  assert.equal((await search("camera")).total, 6);
  check("Blank, invalid pagination, special characters and seeded titles");
}
const login = await request("/auth/dev-login", {
  method:"POST", headers:{"Content-Type":"application/json"},
  body:JSON.stringify({email:"search-check@example.test",name:"Search tester"})
});
const [region] = await request("/regions?input=Boston");
assert.ok(region.id);
const data = {
  title: mode === "lexical" ? "Python GIL" : "Electric guitar",
  description: mode === "lexical" ? "Zorplamp tutorial" : "A six string rock instrument with pickups",
  price:"12.50", quantity:1, region_id:region.id, status:"available",
  logistics:[{method:"pickup"}], image_ids:[]
};
const save = id => request("/listings"+(id ? "/"+id : ""),{
  method:id?"PUT":"POST",
  headers:{"Content-Type":"application/json", Authorization:"Bearer "+login.access_token,
    "Idempotency-Key":randomUUID()},
  body:JSON.stringify(data)
}, id?200:201);
if (mode==="outage") {
  data.title="Violin";
  data.description="A classical string instrument played with a bow";
}
const item = await save();
assert.ok(item.id);
if (mode==="outage") {
  assert.equal((await search("violin")).items[0].id,item.id);
  check("New listings searchable while embeddings are offline");
  process.exit(0);
}
const term = mode === "lexical" ? "Python" : "guitar";
assert.equal((await search(term)).items[0].id, item.id);
if (mode === "lexical") assert.ok(has(await search("zorplamp"), item.id));
check("Newly published item through public search", data.title);

async function waitForRevision(revision,id=item.id) {
  // Use the UUID returned by the isolated API, never a user-supplied SQL expression.
  assert.match(id, /^[0-9a-f-]{36}$/);
  for(let i=0;i<60;i++){
    const val = execFileSync("docker", ["compose","exec","-T","postgres","psql","-U","marketplace","-d","marketplace","-Atc",
      "SELECT l.search_revision,e.search_revision FROM listings l JOIN listing_embeddings e ON e.listing_id=l.id WHERE l.id='"+id+"'"], {encoding:"utf8"}).trim();
    if(val===revision+"|"+revision) {
      check("Listing and latest embedding revisions", val);
      return;
    }
    await wait(1000);
  }
  assert.fail("Embedding did not reach revision "+revision);
}
if (mode === "hybrid") await waitForRevision(1);

const browser=await chromium.launch({channel:"chrome",headless:true});
try {
  const page=await browser.newPage({hasTouch:true,viewport:{width:1440,height:960}});
  page.setDefaultTimeout(25000);
  const errors=[];
  page.on("pageerror", err=>errors.push(err.message.slice(0,200)));
  page.on("request",req=>{if(req.url().includes("/search/suggestions")) console.log("Sent",req.url())});
  page.on("response",res=>{if(res.url().includes("/search/suggestions")) console.log("Received",res.url(),res.status())});
  page.on("requestfailed",req=>{if(req.url().includes("/search/suggestions")) console.log("Request failed",req.url(),req.failure())});
  page.on("pageerror", err=>console.log("Page error",err.message.slice(0,200)));
  page.on("console",msg=>{if(msg.text().startsWith("Query event")) console.log(msg.text())});
  await page.addInitScript(()=>{
    for (const event of ["focus","input","blur","compositionstart","compositionend"]) {
      document.addEventListener(event,e=>{
        if(e.target.name==="q") console.log("Query event",event,e.target.value);
      },true);
    }
  });
  await page.goto(base,{waitUntil:"domcontentloaded",timeout:60000});
  const input=page.locator('header input[name="q"]');
  if (mode === "lexical") {
    const hydrated = () =>
      page.locator("header").getByRole("button", { name: "Sign in", exact: true }).waitFor();
    const matchSuggestion = (query) => (url) =>
      url.origin === base &&
      url.pathname === "/search/suggestions" &&
      url.searchParams.get("q") === query;
    const responseFor = (query) =>
      page.waitForResponse((response) =>
        response.request().method() === "GET" &&
        matchSuggestion(query)(new URL(response.url())),
      );
    const catalog = new Set((await request("/listings?limit=100")).items.map((x) => x.title));
    const options = (scope) =>
      page.locator(scope + ' [role="listbox"]:visible [role="option"]:visible');
    async function suggest(field, scope, query) {
      const pending = responseFor(query);
      await field.fill(query);
      const response = await pending.catch(async (err)=>{
        console.log("Suggestions failed for",query,await field.inputValue(),await field.getAttribute("aria-expanded"),await page.url());
        console.log("Dropdown",await options(scope).allTextContents());
        throw err;
      });
      assert.equal(response.status(), 200);
      const names = await response.json();
      assert.ok(Array.isArray(names) && names.length > 0 && names.length <= 6);
      assert.equal(new Set(names).size, names.length);
      for (const name of names) {
        assert.ok(catalog.has(name), "Unknown suggested title: " + name);
        assert.ok(name.toLowerCase().split(/[^a-z0-9]+/).some((word) => word.startsWith(query)),
          "Expected a word beginning with " + query + " in " + name);
      }
      await page.waitForFunction(({ scope, names }) => {
        const nodes = Array.from(document.querySelectorAll(scope + ' [role="listbox"] [role="option"]'))
          .filter((el) => el.getClientRects().length > 0);
        return nodes.length === names.length && nodes.every((el, i) => el.textContent.trim() === names[i]);
      }, { scope, names });
      return names;
    }
    async function selected(title) {
      await page.waitForURL((url) => url.pathname === "/search" && url.searchParams.get("q") === title,
        { waitUntil: "domcontentloaded" });
      await page.locator('main p[role="status"]').filter({ hasText: title }).waitFor();
      assert.equal(await page.locator("#listing-query").inputValue(), title);
    }
    await hydrated();
    const backend = await request("/listings/suggestions?query=b");
    const proxy = await fetch(base+"/search/suggestions?q=b");
    console.log("Checking suggestion route",proxy.status,backend);
    assert.equal(proxy.status,200);
    assert.deepEqual(await proxy.json(),backend);
    const vintage = await suggest(input, "header", "v");
    assert.deepEqual(vintage, ["Vintage camera"]);
    check("One-letter v suggestion", vintage[0]);
    const suggestions=await suggest(input, "header", "b");
    check("Live suggestions for the letter b",suggestions.join(" | "));
    assert.equal(suggestions.length,6);
    assert.match(suggestions[0],/^b/i);
    const box=await input.boundingBox();
    const list=await page.locator("header [role=listbox]").boundingBox();
    assert.ok(list.y >= box.y+box.height-1 && list.y < box.y+box.height+18);
    assert.ok(list.width >= box.width && list.x+list.width<=1440);
    await options("header").first().click({trial:true});
    await page.mouse.move(1,1);
    await input.press("Escape");
    await options("header").first().waitFor({ state: "hidden" });
    assert.equal(await input.inputValue(), "b");
    const bikes = await suggest(input, "header", "bi");
    await input.press("ArrowDown");
    await input.press("Enter");
    await selected(bikes[0]);
    check("Live title suggestions, word prefixes, Escape and keyboard selection", bikes[0]);

    await page.setViewportSize({ width: 390, height: 844 });
    await hydrated();
    const mobile = page.locator("#listing-query");
    const lateRoute = matchSuggestion("cam");
    let release;
    const hold = new Promise((resolve) => { release = resolve; });
    const delayCamera = async (route) => {
      await hold;
      // A correctly cancelled request can no longer be fulfilled.
      await route.fulfill({ json: ["Film camera"] }).catch(() => {});
    };
    await page.route(lateRoute, delayCamera);
    try {
      const started = page.waitForRequest((req) => lateRoute(new URL(req.url())));
      await mobile.fill("cam");
      await started;
      const plants = await suggest(mobile, "main", "pla");
      release();
      await wait(350);
      assert.equal(await mobile.inputValue(), "pla");
      assert.deepEqual((await options("main").allTextContents()).map((s) => s.trim()), plants);
      await mobile.fill("");
      await options("main").first().waitFor({ state: "hidden" });
    } finally {
      release();
      await page.unroute(lateRoute, delayCamera);
    }
    const unavailable = matchSuggestion("cha");
    const failOnce = (route) => route.fulfill({ status: 503, json: { detail: "QA outage" } });
    await page.route(unavailable, failOnce);
    try {
      const failed = responseFor("cha");
      await mobile.fill("cha");
      const failure = await failed;
      assert.equal(failure.status(), 503);
      await failure.finished();
      await options("main").first().waitFor({ state: "hidden" });
      assert.equal(await mobile.inputValue(), "cha");
    } finally {
      await page.unroute(unavailable, failOnce);
    }
    const phones = await suggest(mobile, "main", "hea");
    await options("main").first().tap();
    await selected(phones[0]);
    check("Mobile selection, stale response, clear and network recovery", phones[0]);
    await page.setViewportSize({ width: 1440, height: 960 });
    await page.goto(base, { waitUntil: "domcontentloaded", timeout: 60000 });
    await hydrated();
    await input.waitFor();
    assert.equal(await input.inputValue(), "");
  }
  await input.fill(term);
  if (mode === "lexical") {
    await page.locator('header [role="option"]').first().waitFor();
    await input.press("ArrowUp");
    await input.press("Escape");
    assert.equal(await input.inputValue(),term);
    await input.press("ArrowDown");
    await page.locator('header [role="option"]').first().waitFor();
  }
  await input.press("Enter");
  await page.waitForURL(u=>u.pathname==="/search" && u.searchParams.get("q")===term,{waitUntil:"domcontentloaded"});
  await page.locator('main p[role="status"]').filter({hasText:term}).waitFor();
  const link=page.locator('main a[href="/listings/'+item.id+'"]');
  await link.waitFor();
  if (mode==="lexical") check("Enter without an active option preserves the typed query");
  assert.equal((await link.textContent()).trim(),data.title);
  await link.click();
  await page.locator("main h1").filter({hasText:data.title}).waitFor();
  assert.equal(new URL(page.url()).pathname,"/listings/"+item.id);
  check("Chrome desktop search box, result and detail navigation");
  await page.setViewportSize({width:390,height:844});
  await page.locator('nav[aria-label="Mobile navigation"] a[href="/search"]').click();
  await page.locator("#listing-query").waitFor();
  if (mode === "lexical") {
    await page.locator("#listing-query").fill("nonesuchqwerty");
    await page.locator("#listing-query").press("Enter");
    await page.getByRole("heading",{name:"No listings found"}).waitFor();
    check("Mobile empty state");
  } else {
    await page.locator("#listing-query").fill("photography");
    await page.locator("#listing-query").press("Enter");
    await page.waitForURL(/q=photography/,{waitUntil:"domcontentloaded"});
    await page.locator('main p[role="status"]').filter({hasText:"photography"}).waitFor();
    const first=page.locator("main article h2 a").first();
    assert.match(await first.innerText(), /camera/i);
    const resultIds=()=>page.locator("main article h2 a").evaluateAll(links=>links.map(link=>link.pathname.split("/").pop()));
    // No seed title/description contains "photography". Only relevant
    // cosine neighbors should remain after the configured similarity floor.
    const photos = await search("photography");
    assert.ok(photos.total > 0 && photos.total < 36);
    assert.deepEqual(await resultIds(), ids(photos).slice(0,20));
    check("Mobile semantic matches after the similarity cutoff", photos.total);

    // The six groups have distinct titles. Use the BM25 OR operator's
    // multi-word query to cross the 20-item boundary independent of vectors.
    const wide = "bike bicycle chair armchair camera headphones plant monstera books novels";
    const expected = await search(wide);
    assert.ok(expected.total > 20 && expected.total <= 37);
    assert.equal(expected.items.length, expected.total);
    const searchField = page.locator("#listing-query");
    await searchField.fill(wide);
    await searchField.press("Enter");
    await page.waitForURL(u=>u.pathname==="/search" && u.searchParams.get("q")===wide,{waitUntil:"domcontentloaded"});
    await page.locator('main p[role="status"]').filter({hasText:wide}).waitFor();
    const firstPage=await resultIds();
    await page.getByRole("link",{name:"Next",exact:true}).click();
    await page.waitForURL(/page=2/,{waitUntil:"domcontentloaded"});
    await page.getByRole("link",{name:"Previous",exact:true}).waitFor();
    assert.equal(new URL(page.url()).searchParams.get("q"),wide);
    const nextPage=await resultIds();
    assert.equal(firstPage.length,20);
    assert.equal(nextPage.length,expected.total-20);
    assert.equal(new Set([...firstPage,...nextPage]).size,expected.total);
    assert.deepEqual([...firstPage,...nextPage],ids(expected));
    check("Mobile semantic results and non-overlapping pagination", [firstPage.length,nextPage.length]);
  }
  assert.deepEqual(errors,[]);
} finally {
  await browser.close();
}
if (mode==="lexical") {
  data.title="Newtitleforsale";
  data.description="Updated description";
  await save(item.id);
  assert.equal((await search("Python")).total,0);
  assert.equal((await search("zorplamp")).total,0);
  assert.ok(has(await search("newtitleforsale"),item.id));
  check("Edits replace both old title and old description");
} else {
  data.title="Portable air conditioner";
  data.description="Compact cooling system for a hot room";
  await save(item.id);
  data.title="Snowboard";
  data.description="Winter sports equipment to ride down a snowy mountain";
  await save(item.id);
  await waitForRevision(3);
  const hits = await search("skiing",3);
  console.log("After rapid edits, skiing:", titles(hits));
  assert.ok(has(hits,item.id));
  assert.equal((await search("snowboard")).items[0].id,item.id);
  check("Coalesced updates and fused ranking");
}
for (const status of ["hidden","sold","archived"]) {
  data.status=status;
  const updated=await save(item.id);
  assert.equal(updated.id,item.id);
  assert.equal(updated.status,status);
  assert.ok(!has(await search(data.title),item.id));
  await request("/listings/"+item.id,{},404);
  check("No public search or detail exposure", status);
}
console.log("VERIFIED",mode);
