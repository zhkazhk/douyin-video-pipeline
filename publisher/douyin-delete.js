/* ============================================================
 * 抖音作品删除脚本
 * 用法: node douyin-delete.js <作品标题关键词>
 * ============================================================ */
'use strict';
const { chromium } = require('playwright-core');
const path = require('path');
const sleep = ms => new Promise(r => setTimeout(r, ms));

const CHROME_PATH = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const USER_DATA_DIR = path.join(__dirname, '.browser-profile');

async function main() {
  const [,, keyword] = process.argv;
  if (!keyword) { console.log('用法: node douyin-delete.js <标题关键词>'); process.exit(1); }

  console.log('════ 抖音删除作品 ════');
  console.log('关键词: ' + keyword);

  const ctx = await chromium.launchPersistentContext(USER_DATA_DIR, {
    executablePath: CHROME_PATH, headless: false,
    args: ['--start-maximized', '--disable-blink-features=AutomationControlled']
  });
  const page = ctx.pages()[0] || await ctx.newPage();
  await page.setViewportSize({ width: 1500, height: 950 });

  async function waitFor(predFn, label, timeoutMs) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      try { if (await predFn()) return true; } catch (e) {}
      await sleep(800);
    }
    return false;
  }

  try {
    /* 1. 打开内容管理页（列表视图） */
    console.log('打开内容管理列表页…');
    await page.goto('https://creator.douyin.com/creator-micro/content/manage', {
      waitUntil: 'domcontentloaded', timeout: 60000
    }).catch(() => {});
    await sleep(4000);

    /* 2. 如果当前是详情页，点返回或重新进入列表 */
    const currentUrl = page.url();
    if (currentUrl.includes('/detail/') || currentUrl.includes('/data/')) {
      console.log('当前在详情页，返回列表…');
      await page.goto('https://creator.douyin.com/creator-micro/content/manage', {
        waitUntil: 'domcontentloaded', timeout: 60000
      }).catch(() => {});
      await sleep(4000);
    }

    /* 3. 在列表中滚动查找目标作品 */
    console.log('在列表中查找作品…');
    let targetCard = null;
    const maxScrolls = 20;
    for (let i = 0; i < maxScrolls; i++) {
      const cards = await page.locator('div').filter({ hasText: keyword }).all();
      for (const c of cards) {
        const txt = await c.innerText().catch(() => '');
        const hasMore = await c.locator('text=/更多|删除|...|⋯|⋮/').count() > 0 ||
                        await c.evaluate(n => n.innerHTML.includes('更多') || n.querySelector('svg') !== null).catch(() => false);
        if (txt.includes(keyword) && txt.length < 800) {
          targetCard = c;
          break;
        }
      }
      if (targetCard) break;
      await page.mouse.wheel(0, 600).catch(() => {});
      await sleep(1200);
    }

    if (!targetCard) {
      throw new Error('未找到包含关键词「' + keyword + '」的作品卡片');
    }
    console.log('✓ 已定位目标作品卡片');
    await targetCard.scrollIntoViewIfNeeded().catch(() => {});
    await sleep(1000);

    /* 4. 在目标卡片内点击「删除作品」按钮 */
    console.log('查找「删除作品」按钮…');
    // 必须精确定位 text=删除作品 的元素
    let delBtn = targetCard.locator('text=删除作品').first();
    if (!(await delBtn.isVisible().catch(() => false))) {
      delBtn = targetCard.locator('div, button, span').filter({ hasText: '删除作品' }).first();
    }
    if (!(await delBtn.isVisible().catch(() => false))) {
      throw new Error('未找到目标卡片的「删除作品」按钮');
    }
    await delBtn.evaluate(n => n.scrollIntoView({ block: 'center' })).catch(() => {});
    await sleep(500);
    await delBtn.click();
    console.log('✓ 已点击「删除作品」');
    await sleep(2500);

    // 调试：截图确认弹窗
    const confirmShot = path.join(__dirname, '..', 'frames', 'delete_confirm_dialog.png');
    await page.screenshot({ path: confirmShot, fullPage: false }).catch(() => {});
    const confirmText = await page.evaluate(() => document.body.innerText).catch(() => '');
    console.log('弹窗文本片段:', confirmText.replace(/\n/g, ' | ').slice(0, 600));

    /* 5. 确认删除 */
    console.log('查找确认按钮…');
    const confirmLabels = ['确认删除', '确认', '删除', '确定'];
    let confirmed = false;
    for (const label of confirmLabels) {
      const btn = page.locator(`button:text-is("${label}")`).first();
      if (await btn.isVisible().catch(() => false)) {
        await btn.click();
        console.log('✓ 已点击确认: ' + label);
        confirmed = true;
        await sleep(3000);
        break;
      }
    }

    if (!confirmed) {
      console.log('未自动定位到确认按钮，请在浏览器里手动点击，脚本等待 60 秒');
      await sleep(60000);
    }

    console.log('\n════ 最终状态 ════');
    const finalText = await page.evaluate(() => document.body.innerText).catch(() => '');
    if (finalText.includes('删除成功') || finalText.includes('已删除')) {
      console.log('🟢 删除成功');
    } else {
      console.log('🟡 请在浏览器中确认最终状态');
    }

    console.log('\n浏览器保持打开 20 秒供确认，然后关闭。');
    await sleep(20000);
    await ctx.close().catch(() => {});
    console.log('═══ 删除结束 ═══');
  } catch (e) {
    console.error('❌ 异常: ' + e.message);
    console.log('浏览器保持打开 60 秒供手动处理…');
    await sleep(60000).catch(() => {});
    await ctx.close().catch(() => {});
    process.exit(1);
  }
}

main();
