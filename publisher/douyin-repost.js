/* ============================================================
 * 抖音「删除旧作品 + 重新上传」二合一
 * 先按标题关键词在内容管理页删除旧作品，再用本地视频+投放包重新发布
 * 用法: node douyin-repost.js <视频文件名> [删除关键词]
 *   视频文件名: 如 内容17_复印机3功能_配音版.mp4 或 品牌合集_惠普_01_解说版.mp4
 *   删除关键词: 可选，默认取投放包标题（用于定位要删的旧作品）
 * ============================================================ */
'use strict';
const { chromium } = require('playwright-core');
const path = require('path');
const fs = require('fs');
const { selectBgm } = require('./bgm-select.js');
const { ensurePublic } = require('./visibility.js');

const CHROME_PATH = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const USER_DATA_DIR = path.join(__dirname, '.browser-profile');
const ROOT = path.join(__dirname, '..');
const MANAGE = 'https://creator.douyin.com/creator-micro/content/manage';
const UPLOAD = 'https://creator.douyin.com/creator-micro/content/upload';
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function main() {
  const [,, videoFile, delKeyword] = process.argv;
  if (!videoFile) { console.log('用法: node douyin-repost.js <视频文件名> [删除关键词]'); process.exit(1); }

  const base = videoFile.replace(/\.[^.]+$/, '');
  const packPath = path.join(ROOT, 'publish-packs', base + '-投放包.json');
  if (!fs.existsSync(packPath)) { console.error('投放包不存在: ' + packPath); process.exit(1); }
  const pack = JSON.parse(fs.readFileSync(packPath, 'utf-8'));
  const post = pack.posts.find(p => p.platform === 'douyin');
  if (!post) { console.error('投放包无抖音文案'); process.exit(1); }

  // 本地视频：samples 优先，否则 output
  let videoPath = path.join(ROOT, 'samples', videoFile);
  if (!fs.existsSync(videoPath)) videoPath = path.join(ROOT, 'output', videoFile);
  if (!fs.existsSync(videoPath)) { console.error('视频不存在: ' + videoPath); process.exit(1); }

  const title = post.title;
  // 投放包 body 末尾已带 #话题 标签，直接复用，避免重复追加导致标签翻倍
  const body = post.body.replace(/\n+/g, ' ').trim();
  const fullText = title + '\n' + body;
  const keyword = (delKeyword || title).trim();

  console.log('════ 抖音重发 ════');
  console.log('视频: ' + videoFile);
  console.log('标题: ' + title);
  console.log('删除关键词: ' + keyword);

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
    /* ===== 阶段一：删除旧作品 ===== */
    console.log('\n── 阶段一：删除旧作品 ──');
    await page.goto(MANAGE, { waitUntil: 'domcontentloaded', timeout: 60000 }).catch(() => {});
    await sleep(4000);
    for (let i = 0; i < 20; i++) { await page.mouse.wheel(0, 600).catch(() => {}); await sleep(800); }

    let targetCard = null;
    for (let i = 0; i < 20; i++) {
      const cards = await page.locator('div[class*="video-card"]').all().catch(() => []);
      for (const c of cards) {
        const txt = await c.innerText().catch(() => '');
        if (txt.includes(keyword) && txt.length < 800) { targetCard = c; break; }
      }
      if (targetCard) break;
      await page.mouse.wheel(0, 600).catch(() => {});
      await sleep(1000);
    }
    if (!targetCard) {
      console.log('⚠ 未找到匹配「' + keyword + '」的旧作品，跳过删除，直接上传新版本');
    } else {
      console.log('✓ 已定位旧作品卡片');
      await targetCard.scrollIntoViewIfNeeded().catch(() => {});
      await sleep(1000);
      let delBtn = targetCard.locator('text=删除作品').first();
      if (!(await delBtn.isVisible().catch(() => false))) {
        delBtn = targetCard.locator('div, button, span').filter({ hasText: '删除作品' }).first();
      }
      if (!(await delBtn.isVisible().catch(() => false))) {
        throw new Error('未找到「删除作品」按钮');
      }
      await delBtn.scrollIntoViewIfNeeded().catch(() => {});
      await sleep(500);
      await delBtn.click();
      console.log('✓ 已点击「删除作品」');
      await sleep(2500);
      let confirmed = false;
      for (const label of ['确认删除', '确认', '删除', '确定']) {
        const btn = page.locator(`button:text-is("${label}")`).first();
        if (await btn.isVisible().catch(() => false)) { await btn.click(); console.log('✓ 已确认: ' + label); confirmed = true; await sleep(3000); break; }
      }
      if (!confirmed) { console.log('未自动定位确认按钮，等待 30 秒手动处理…'); await sleep(30000); }
      console.log('✓ 旧作品删除流程完成');
    }

    /* ===== 阶段二：上传新作品 ===== */
    console.log('\n── 阶段二：上传新作品 ──');
    await page.goto(UPLOAD, { waitUntil: 'domcontentloaded', timeout: 60000 }).catch(() => {});
    const fileInput = page.locator('input[type=file]').first();
    const fiReady = await waitFor(() => fileInput.isVisible().catch(() => false), '上传入口', 45000);
    if (!fiReady) console.log('⚠ 未检测到上传入口');
    if (await fileInput.isVisible().catch(() => false)) {
      await fileInput.setInputFiles(videoPath);
      console.log('✓ 文件已提交: ' + videoFile);
    } else {
      console.log('⚠ 未找到文件选择入口，等待视频就绪…');
    }

    const ready = await waitFor(async () => {
      const reUp = await page.locator('text=重新上传').first().isVisible().catch(() => false);
      const ce = await page.locator('[contenteditable]').first().isVisible().catch(() => false);
      return reUp || ce;
    }, '视频处理', 120000);
    if (!ready) throw new Error('等待视频处理超时');
    console.log('✓ 视频已就绪');
    await sleep(3000);

    for (const label of ['我知道了', '知道了']) {
      const b = page.locator(`button:text-is("${label}")`).first();
      if (await b.isVisible().catch(() => false)) { await b.click().catch(() => {}); await sleep(1500); break; }
    }

    /* 从曲库选 BGM（抖音 App 内置音乐库，自动失败也不阻塞发布） */
    await selectBgm(page);

    let editor = null;
    const editorReady = await waitFor(async () => {
      const eds = await page.locator('[contenteditable]').all();
      for (const e of eds) {
        const hasPh = await e.evaluate(n => Array.from(n.querySelectorAll('*')).some(el => {
          const t = (el.innerText || '').trim();
          return t.includes('添加作品简介') || t.includes('填写作品标题') || t.includes('#添加话题');
        })).catch(() => false);
        if (hasPh) { editor = e; return true; }
      }
      if (eds.length > 0) { for (const e of eds) { if (await e.isVisible().catch(() => false)) { editor = e; return true; } } }
      return false;
    }, '描述输入区', 45000);
    if (!editor) throw new Error('未找到描述输入区');
    console.log('✓ 已定位描述输入区');

    async function typeFullText() {
      await editor.evaluate((el, text) => { el.focus(); document.execCommand('insertText', false, text); }, fullText);
      await sleep(1500);
      await page.keyboard.press('Escape').catch(() => {});
      await sleep(600);
    }
    await editor.click({ force: true }).catch(() => {}); await sleep(600);
    await page.keyboard.press('ControlOrMeta+A').catch(() => {});
    await page.keyboard.press('Delete').catch(() => {});
    await sleep(400);
    await editor.click({ force: true }).catch(() => {}); await sleep(300);
    await typeFullText();
    console.log('✓ 已输入内容（' + fullText.length + ' 字）');
    await sleep(2500);

    const check = await editor.innerText().catch(() => '');
    if (!check.includes(title.slice(0, 4))) {
      console.log('⚠ 验证未通过，重试输入…');
      await editor.click(); await sleep(300);
      await page.keyboard.press('ControlOrMeta+A').catch(() => {});
      await page.keyboard.press('Delete').catch(() => {});
      await sleep(300); await typeFullText(); await sleep(2500);
    }

    /* 发布前确保可见性为「公开」（账号默认私密，必须显式改） */
    await ensurePublic(page);

    const pubBtn = page.locator('button:text-is("发布")').first();
    const pubReady = await waitFor(() => pubBtn.isVisible().catch(() => false), '发布按钮', 20000);
    if (!pubReady) throw new Error('未找到"发布"按钮');
    await pubBtn.click();
    console.log('🎉 已点击「发布」！');
    await sleep(5000);

    for (const label of ['确认发布', '确认', '确定']) {
      const b = page.locator(`button:text-is("${label}")`).first();
      if (await b.isVisible().catch(() => false)) { await b.click().catch(() => {}); console.log('✓ 二次确认: ' + label); await sleep(4000); break; }
    }

    const finalUrl = page.url();
    const finalText = await page.evaluate(() => document.body.innerText).catch(() => '');
    console.log('\n════ 最终 ════');
    console.log('URL: ' + finalUrl);
    if (/content\/manage/.test(finalUrl)) console.log('🟢 已返回内容管理页（大概率发布成功）');
    else if (finalText.includes('发布成功') || finalText.includes('审核中')) console.log('🟢 发布成功/审核中');
    else console.log('🟡 请浏览器确认最终状态');

    await sleep(15000);
    await ctx.close().catch(() => {});
    console.log('═══ 重发结束 ═══');
  } catch (e) {
    console.error('❌ 异常: ' + e.message);
    console.log('浏览器保持打开 60 秒供手动处理…');
    await sleep(60000).catch(() => {});
    await ctx.close().catch(() => {});
    process.exit(1);
  }
}
main();
