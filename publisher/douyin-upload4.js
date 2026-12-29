/* ============================================================
 * 抖音完整上传发布 v4（全流程自足）
 * 上传视频 → 等视频处理完成 → 填标题/简介/话题 → 发布
 * 用法: node douyin-upload4.js <视频文件名>
 * ============================================================ */
'use strict';
const { chromium } = require('playwright-core');
const path = require('path');
const fs = require('fs');
const { selectBgm } = require('./bgm-select.js');
const { ensurePublic } = require('./visibility.js');

const { CHROME_PATH } = require('./_browser.js');
const USER_DATA_DIR = path.join(__dirname, '.browser-profile');
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function main() {
  const [,, videoFile] = process.argv;
  if (!videoFile) { console.log('用法: node douyin-upload4.js <视频文件名>'); process.exit(1); }

  const ROOT = path.join(__dirname, '..');
  const base = videoFile.replace(/\.[^.]+$/, '');
  const packPath = path.join(ROOT, 'publish-packs', base + '-投放包.json');
  if (!fs.existsSync(packPath)) {
    console.error('投放包不存在: ' + packPath);
    console.error('请先生成投放包（例如 python scripts/gen_pitfalls.py），或确认文件名与投放包前缀一致。');
    process.exit(1);
  }
  const pack = JSON.parse(fs.readFileSync(packPath, 'utf-8'));
  const post = pack.posts.find(p => p.platform === 'douyin');
  if (!post) { console.error('投放包无抖音文案'); process.exit(1); }

  const videoPath = path.join(ROOT, 'samples', videoFile);
  if (!fs.existsSync(videoPath)) { console.error('视频不存在: ' + videoPath); process.exit(1); }

  const title = post.title;
  const body = post.body.replace(/\n+/g, ' ').trim();
  // 注意：投放包 body 末尾已自带 #标签，这里只拼接 title + body，
  // 不要再单独 append tags，否则标签翻倍（干净重复型 bug）。
  const fullText = title + '\n' + body;

  console.log('════ 抖音全流程上传 ════');
  console.log('视频: ' + videoFile);
  console.log('标题: ' + title);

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
      await sleep(1000);
    }
    return false;
  }

  try {
    /* 1. 打开上传页 */
    console.log('打开抖音上传页…');
    await page.goto('https://creator.douyin.com/creator-micro/content/upload', {
      waitUntil: 'domcontentloaded', timeout: 60000
    }).catch(() => {});

    /* 2. 等 file input 出现 */
    console.log('等待上传入口…');
    const fileInput = page.locator('input[type=file]').first();
    const fiReady = await waitFor(() => fileInput.isVisible().catch(() => false), '上传入口', 45000);
    if (!fiReady) {
      // 可能已进入草稿编辑页（有视频），直接跳到填写
      console.log('未检测到初始上传入口，检查是否已在草稿编辑页…');
    }

    /* 3. 上传视频 */
    if (await fileInput.isVisible().catch(() => false)) {
      console.log('上传视频: ' + videoFile);
      await fileInput.setInputFiles(videoPath);
      console.log('✓ 文件已提交');
    } else {
      console.log('⚠ 未找到文件选择入口，等待视频就绪…');
    }

    /* 4. 等待视频处理完成：出现"重新上传"按钮或 contenteditable */
    console.log('等待视频处理完成…（可能需要 10-60 秒）');
    const ready = await waitFor(async () => {
      const reUp = await page.locator('text=重新上传').first().isVisible().catch(() => false);
      const ce = await page.locator('[contenteditable]').first().isVisible().catch(() => false);
      return reUp || ce;
    }, '视频处理', 120000);
    if (!ready) throw new Error('等待视频处理超时');
    console.log('✓ 视频已就绪');
    await sleep(3000);

    /* 5. 关闭弹窗 */
    for (const label of ['我知道了', '知道了']) {
      const b = page.locator(`button:text-is("${label}")`).first();
      if (await b.isVisible().catch(() => false)) {
        await b.click().catch(() => {});
        console.log('✓ 已关闭弹窗: ' + label);
        await sleep(1500);
        break;
      }
    }

    /* 5.5 从曲库选 BGM（抖音 App 内置音乐库，自动失败也不阻塞发布） */
    await selectBgm(page);

    /* 6. 定位描述输入区并填内容 */
    console.log('定位描述输入区…');
    let editor = null;
    const editorReady = await waitFor(async () => {
      const eds = await page.locator('[contenteditable]').all();
      for (const e of eds) {
        const hasPh = await e.evaluate(n => {
          return Array.from(n.querySelectorAll('*')).some(el => {
            const t = (el.innerText || '').trim();
            return t.includes('添加作品简介') || t.includes('填写作品标题') || t.includes('#添加话题');
          });
        }).catch(() => false);
        if (hasPh) { editor = e; return true; }
      }
      // 兜底：取第一个可见 contenteditable
      if (eds.length > 0) {
        for (const e of eds) {
          if (await e.isVisible().catch(() => false)) { editor = e; return true; }
        }
      }
      return false;
    }, '描述输入区', 45000);
    if (!editor) throw new Error('未找到描述输入区');
    console.log('✓ 已定位描述输入区');

    /* 7. 输入标题+正文+话题 */
    async function typeFullText() {
      // 一次性插入文本（execCommand insertText），避免 keyboard.type 逐字触发抖音话题联想导致标签错乱
      await editor.evaluate((el, text) => {
        el.focus();
        document.execCommand('insertText', false, text);
      }, fullText);
      await sleep(1500);
      // 关闭可能弹出的话题联想面板，防止联想词被追加进正文
      await page.keyboard.press('Escape').catch(() => {});
      await sleep(600);
    }
    await editor.click();
    await sleep(600);
    await page.keyboard.press('ControlOrMeta+A').catch(() => {});
    await page.keyboard.press('Delete').catch(() => {});
    await sleep(400);
    await editor.click();
    await sleep(300);
    await typeFullText();
    console.log('✓ 已输入内容（' + fullText.length + ' 字）');
    await sleep(2500);

    // 验证
    const check = await editor.innerText().catch(() => '');
    console.log('  输入框: ' + check.slice(0, 60).replace(/\n/g, ' / '));
    if (!check.includes(title.slice(0, 4))) {
      console.log('⚠ 验证未通过，重试输入…');
      await editor.click();
      await sleep(300);
      await page.keyboard.press('ControlOrMeta+A').catch(() => {});
      await page.keyboard.press('Delete').catch(() => {});
      await sleep(300);
      await typeFullText();
      await sleep(2500);
    }
    const check2 = await editor.innerText().catch(() => '');
    if (!check2.includes(title.slice(0, 4))) {
      console.log('⚠ 输入仍未确认，尝试直接聚焦输入');
      await editor.focus().catch(() => {});
      await typeFullText();
      await sleep(1500);
    }

    /* 7.5 发布前确保可见性为「公开」（账号默认私密，必须显式改） */
    await ensurePublic(page);

    /* 8. 等发布按钮并点击（精确 text-is） */
    console.log('定位发布按钮…');
    const pubBtn = page.locator('button:text-is("发布")').first();
    const pubReady = await waitFor(() => pubBtn.isVisible().catch(() => false), '发布按钮', 20000);
    if (!pubReady) throw new Error('未找到"发布"按钮');
    await pubBtn.click();
    console.log('🎉 已点击「发布」！');
    await sleep(5000);

    /* 9. 二次确认 */
    for (const label of ['确认发布', '确认', '确定']) {
      const b = page.locator(`button:text-is("${label}")`).first();
      if (await b.isVisible().catch(() => false)) {
        await b.click().catch(() => {});
        console.log('✓ 已点二次确认: ' + label);
        await sleep(4000);
        break;
      }
    }

    /* 10. 结果验证 */
    const finalUrl = page.url();
    const finalText = await page.evaluate(() => document.body.innerText).catch(() => '');
    console.log('\n════ 最终 ════');
    console.log('URL: ' + finalUrl);
    if (/content\/manage/.test(finalUrl)) console.log('🟢 已返回内容管理页（大概率发布成功）');
    else if (finalText.includes('发布成功') || finalText.includes('审核中')) console.log('🟢 发布成功/审核中');
    else if (finalText.includes('作品已发布')) console.log('🟢 作品已发布');
    else console.log('🟡 请浏览器确认最终状态');

    console.log('\n浏览器保持打开 35 秒供确认，然后关闭。');
    await sleep(35000);
    await ctx.close().catch(() => {});
    console.log('═══ 结束 ═══');
  } catch (e) {
    console.error('❌ 异常: ' + e.message);
    try {
      console.error('调试: URL=' + page.url() + ' | contenteditable=' + await page.locator('[contenteditable]').count() + ' | 重新上传=' + await page.locator('text=重新上传').first().isVisible().catch(() => false));
    } catch {}
    console.log('浏览器保持打开 60 秒供手动处理…');
    await sleep(60000).catch(() => {});
    await ctx.close().catch(() => {});
    process.exit(1);
  }
}

main();