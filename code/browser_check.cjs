// Optional end-to-end check. Requires Playwright and a Chromium browser.
const {chromium} = require("playwright");
const {pathToFileURL} = require("node:url");
const path = require("node:path");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const {evaluateApartment} = require("./application.js");
const root = path.resolve(__dirname,"..");
const model = JSON.parse(fs.readFileSync(path.join(root,"models","model.json"),"utf8"));
(async () => {
  const browser = await chromium.launch({executablePath: process.env.PUDONG_BROWSER || undefined,headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1100,height:800}});
    const failed=[], network=[];
    page.on("pageerror",error=>failed.push(error.message));
    await page.route(/^https?:/,route=>{network.push(route.request().url());return route.abort()});
    await page.goto(pathToFileURL(path.join(root,"report","研究报告与预算工具.html")).href);
    await page.getByRole("link",{name:"查看房源与预算"}).click();
    const cap = page.locator("#cap");
    const pagePicker = page.getByRole("combobox", {name:"选择页码"});
    const previous = page.getByRole("button", {name:"上一页"});
    const next = page.getByRole("button", {name:"下一页"});
    const listings = page.locator("#sampleBody tr");
    await cap.fill("");
    assert.equal(await page.locator("#pageCount").textContent(), "106");
    assert.equal(await previous.isDisabled(), true);
    await next.click();
    assert.match(await page.locator("#filterResult").textContent(), /第 13 至 24 条/);
    await previous.click();
    assert.equal(await pagePicker.inputValue(), "1");

    const payload = JSON.parse(await page.locator("#payload").textContent());
    const expectedRows = payload.rows.map(([market, rooms, area, rent, community]) =>
      [community, market, rooms + "室1厅", String(area), rent.toLocaleString("zh-CN")]);
    const displayedRows = [];
    for (let number = 1; number <= 106; number++) {
      await pagePicker.selectOption(String(number));
      const rows = await listings.evaluateAll(items =>
        items.map(row => Array.from(row.cells, cell => cell.textContent)));
      assert.equal(rows.length, number === 106 ? 2 : 12);
      displayedRows.push(...rows);
    }
    assert.deepEqual(displayedRows, expectedRows);
    assert.equal(await next.isDisabled(), true);
    await page.locator("#layout").selectOption("2");
    assert.equal(await pagePicker.inputValue(), "1");
    await cap.fill("4000");
    assert.match(await page.locator("#filterResult").innerText(),/205 条/);
    await pagePicker.selectOption("18");
    assert.equal(await listings.count(), 1);
    await cap.fill("1");
    assert.equal(await listings.count(), 0);
    assert.equal(await page.locator("#listPages").isHidden(), true);
    await cap.fill("");
    await page.locator("#layout").selectOption("");
    await next.click();
    await page.locator("#place").selectOption("花木");
    assert.equal(await pagePicker.inputValue(), "1");
    assert.equal(await listings.count(), 2);
    assert.equal(await previous.isDisabled(), true);
    assert.equal(await next.isDisabled(), true);
    const ref=evaluateApartment(model,{market:"川沙",rooms:2,area_m2:65,floor_band:"中层",south:1,elevator:1,metro:1});
    assert.equal(Math.round(ref.rent),3659);
    await page.getByRole("button",{name:"估算月租并计算预算"}).click();
    assert.match(await page.locator("#estimate").innerText(),/3,659 元/);
    assert.match(await page.locator("#estimate").innerText(),/26\.7%。按 35% 的提醒门槛，未触发高报价提醒/);
    assert.equal(await page.locator("#costRent").inputValue(),"3659");
    await page.locator("#costRent").fill("4000");
    assert.match(await page.locator("#expense").innerText(),/2,200 元.*6,600 元.*4,200 元/);
    await page.locator("#fraction").fill("100");
    assert.match(await page.locator("#expense").innerText(),/4,200 元.*12,600 元.*8,200 元/);
    await page.setViewportSize({width:375,height:800});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
    assert.deepEqual(failed,[]); assert.deepEqual(network,[]);
    console.log("PASS: offline file, budget filtering, scenario, rent transfer, personal costs, mobile width; no page errors or network requests.");
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});

