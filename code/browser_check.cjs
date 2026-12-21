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
    await page.locator("#layout").selectOption("2");
    await page.locator("#cap").fill("4000");
    assert.match(await page.locator("#filterResult").innerText(),/205 条/);
    const ref=evaluateApartment(model,{market:"川沙",rooms:2,area_m2:65,floor_band:"中层",south:1,elevator:1,metro:1});
    assert.equal(Math.round(ref.rent),3659);
    await page.getByRole("button",{name:"估算月租并计算预算"}).click();
    assert.match(await page.locator("#estimate").innerText(),/3,659 元/);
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

