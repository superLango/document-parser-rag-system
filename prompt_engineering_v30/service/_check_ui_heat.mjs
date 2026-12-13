import { chromium } from "playwright";

const url = "http://127.0.0.1:25173/documents/37280765-9644-4879-889c-3a2238c36380";
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
page.on("console", (m) => { if (m.type() === "error") console.log("PAGE_ERR", m.text().slice(0, 200)); });
await page.goto(url, { waitUntil: "networkidle", timeout: 90000 });
await page.waitForTimeout(4000);
const body = await page.locator("body").innerText();
console.log("BODY_HEAD", body.replace(/\s+/g, " ").slice(0, 300));
// expand heat category if collapsed
const heat = page.getByText("热处理制度", { exact: false }).first();
if (await heat.count()) {
  await heat.click({ timeout: 5000 }).catch(() => {});
  await page.waitForTimeout(1200);
}
const ths = await page.locator("th").allInnerTexts();
console.log("TH_COUNT", ths.length);
console.log("TH", JSON.stringify(ths.slice(0, 40)));
const hasHeat = ths.some((t) => t.includes("保温温度")) && ths.some((t) => t.includes("冷却介质"));
console.log("HAS_HEAT_HEADERS", hasHeat);
await page.screenshot({ path: "F:\\hanson\\doc_parse\\extract_doc\\prompt_engineering_v30\\service\\_ui_heat.png", fullPage: false });
await browser.close();
