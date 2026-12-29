/* 批量把「私密」视频改为「公开」（非破坏性：不改内容/标签，仅改可见性）
 * 通过内容管理页每张卡片的「设置权限」→ 选「公开」→「保存」实现。
 * 用法: node douyin-make-public.js
 */
'use strict';
const { chromium } = require('playwright-core');
const path = require('path');
const fs = require('fs');
const sleep = ms => new Promise(r => setTimeout(r, ms));

const { CHROME_PATH } = require('./_browser.js');
const USER_DATA_DIR = path.join(__dirname, '.browser-profile');
const MANAGE = 'https://creator.douyin.com/creator-micro/content/manage';

// 10 个私密视频的标题关键词（与 inspect_private.json 对应）
// 支持传入 argv 覆盖：node douyin-make-public.js <关键词> 则只处理该视频
const KEYWORDS = process.argv[2] ? [process.argv[2]] : [
  '设计师不会告诉你的事',
  '墨盒秘密',
  '加墨水之前',
  '复印机该保养了',
  '佳能全系耗材合集·第1辑',
  '第3期',
  '惠普全系耗材合集·第1辑',
  '富士胶片全系耗材合集·第1辑',
  '佳能全系耗材合集·第2辑',
  '柯美全系耗材合集·第1辑'
];

// 归一化：去掉所有非「中文/英文/数字」字符（含 · • 空格等），用于鲁棒匹配
function norm(s) { return (s || '').replace(/[^一-鿿A-Za-z0-9]/g, ''); }

async function findPrivateCard(page, keyword) {
  const kw = norm(keyword);
  // 滚动加载
  for (let i = 0; i < 25; i++) { await page.mouse.wheel(0, 600).catch(() => {}); await sleep(600); }
  const cards = await page.locator('div[class*="video-card"]').all().catch(() => []);
  for (const c of cards) {
    const txt = norm(await c.innerText().catch(() => ''));
    if (txt.includes(kw) && txt.includes('私密')) return c;
  }
  return null;
}

async function isStillPrivate(page, keyword) {
  const kw = norm(keyword);
  for (let i = 0; i < 5; i++) {
    const cards = await page.locator('div[class*="video-card"]').all().catch(() => []);
    for (const c of cards) {
      const txt = norm(await c.innerText().catch(() => ''));
      if (txt.includes(kw) && txt.includes('私密')) return true;
    }
    await page.mouse.wheel(0, 600).catch(() => {}); await sleep(500);
  }
  return false;
}

async function main() {
  const ctx = await chromium.launchPersistentContext(USER_DATA_DIR, {
    executablePath: CHROME_PATH, headless: false,
    args: ['--start-maximized', '--disable-blink-features=AutomationControlled']
  });
  const page = ctx.pages()[0] || await ctx.newPage();
  await page.setViewportSize({ width: 1500, height: 950 });

  const results = [];
  for (let i = 0; i < KEYWORDS.length; i++) {
    const kw = KEYWORDS[i];
    console.log(`\n═══ [${i + 1}/${KEYWORDS.length}] 处理: ${kw} ═══`);
    // 每次重新进入管理页，避免 DOM 陈旧
    await page.goto(MANAGE, { waitUntil: 'domcontentloaded', timeout: 60000 }).catch(() => {});
    await sleep(4000);

    const card = await findPrivateCard(page, kw);
    if (!card) {
      // 可能已经是公开，复核
      const stillP = await isStillPrivate(page, kw);
      if (!stillP) { console.log('✓ 已非私密（可能已公开）'); results.push({ kw, status: 'already-public' }); continue; }
      console.log('⚠ 未找到匹配私密卡片'); results.push({ kw, status: 'not-found' }); continue;
    }
    console.log('✓ 已定位私密卡片');
    await card.scrollIntoViewIfNeeded().catch(() => {});
    await sleep(800);

    let permBtn = card.locator('text=设置权限').first();
    if (!(await permBtn.isVisible().catch(() => false)))
      permBtn = card.locator('div,button,span').filter({ hasText: '设置权限' }).first();
    await permBtn.scrollIntoViewIfNeeded().catch(() => {});
    await sleep(500);
    await permBtn.click().catch(e => console.log('点击设置权限失败:', e.message));
    await sleep(2000);

    // 等待权限弹窗
    const modalOk = await (async () => {
      for (let t = 0; t < 20; t++) {
        if (await page.locator('.semi-modal-wrap').isVisible().catch(() => false)) return true;
        if (await page.locator('text=谁可以看').isVisible().catch(() => false)) return true;
        await sleep(800);
      }
      return false;
    })();
    if (!modalOk) { console.log('⚠ 权限弹窗未出现'); results.push({ kw, status: 'no-modal' }); continue; }
    console.log('✓ 权限弹窗已打开');

    // 选「公开」—— 注意：可点击的是外层 label.radio-d4zkru，
    // 直接点 span 会被 label 拦截指针事件（playwright 报 timeout）。
    // 必须点 label 本身，并用 data-checked 属性确认真正选中。
    const publicLabel = page.locator('label.radio-d4zkru', { hasText: '公开' }).first();
    let pubOk = false;
    if (await publicLabel.isVisible().catch(() => false)) {
      await publicLabel.click({ force: true }).catch(e => console.log('点击公开失败:', e.message));
      await sleep(800);
      pubOk = (await publicLabel.getAttribute('data-checked').catch(() => null)) === 'true';
      if (!pubOk) {
        await publicLabel.click({ force: true }).catch(() => {});
        await sleep(800);
        pubOk = (await publicLabel.getAttribute('data-checked').catch(() => null)) === 'true';
      }
    }
    if (!pubOk) {
      // 兜底：直接点 text=公开
      await page.locator('text=公开').first().click({ force: true }).catch(e => console.log('兜底点击公开失败:', e.message));
      await sleep(800);
    }
    console.log(pubOk ? '✓ 已选「公开」' : '⚠ 公开未确认选中，仍尝试保存');

    // 点「保存」
    let saveBtn = page.locator('button:text-is("保存")').first();
    if (!(await saveBtn.isVisible().catch(() => false)))
      saveBtn = page.locator('div:text-is("保存")').first();
    await saveBtn.click().catch(e => console.log('点击保存失败:', e.message));
    await sleep(3000);
    console.log('✓ 已点击「保存」，等待生效…');

    // 验证
    await page.goto(MANAGE, { waitUntil: 'domcontentloaded', timeout: 60000 }).catch(() => {});
    await sleep(3000);
    const stillP = await isStillPrivate(page, kw);
    if (stillP) { console.log('⚠ 仍为私密，可能未生效'); results.push({ kw, status: 'failed' }); }
    else { console.log('🟢 已转为公开'); results.push({ kw, status: 'public' }); }
  }

  const outDir = path.join(__dirname, '..', 'frames');
  fs.mkdirSync(outDir, { recursive: true });
  fs.writeFileSync(path.join(outDir, 'make_public_results.json'),
    JSON.stringify(results, null, 2), 'utf-8');
  console.log('\n════ 全部完成 ════');
  console.log(JSON.stringify(results, null, 2));

  await sleep(2000);
  await ctx.close().catch(() => {});
}
main();
