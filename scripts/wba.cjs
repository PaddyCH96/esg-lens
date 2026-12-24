// World Benchmarking Alliance, 2026 Nature Benchmark, CC BY 4.0.
// Use only the public scoreboard. Retain the overall score and issuer label.
const {chromium} = require("playwright");
const source = "https://www.worldbenchmarkingalliance.org/benchmark/nature-benchmark";
async function observe(page) {
  const response = await page.goto(source, {waitUntil:"domcontentloaded"});
  console.log("WBA source", source, response.status(), await page.title());
  const rows = page.locator("tr").filter({hasText:/\/100/});
  const more = page.getByRole("button", {name:/load more/i}).first();
  await rows.first().waitFor({timeout:15000});
  for (let i=0; i<80; i++) {
    const n = await rows.count();
    if (!await more.isVisible()) break;
    await page.waitForTimeout(1200);
    await more.click({timeout:10000});
    await rows.nth(n).waitFor({timeout:20000});
    if (i%10===0) console.log("WBA count", await rows.count());
  }
  const results = await rows.evaluateAll(rs => rs.map(r =>
    [...r.cells].map(c => c.innerText.trim()).filter(Boolean).slice(0,3)));
  for (const row of results) console.log("WBA row", JSON.stringify(row));
  if (results.length !== 740) throw Error("Verify edition and scored population");
}
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  try { await observe(page); }
  catch (error) {
    console.log((await page.locator("body").innerText()).slice(0,500));
    throw error;
  } finally { await browser.close(); }
})();
