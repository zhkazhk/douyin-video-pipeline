/* ============================================================
 * 办公设备合规文案包生成器
 * 契合视频内容（复合机/耗材产品线），规避抖音限流踩坑点：
 *   ❌ 地域标签(#上海#同城) / "劝你别""千万别"句式 / 纯情绪钩子
 *   ❌ 标题与内容不符 / 诱导转化话术
 *   ✅ 具体型号 + 办公场景 + 内容价值 + 品类词
 * 用法: node compliance-pack.js [输出目录]
 * ============================================================ */
'use strict';
const path = require('path');
const fs = require('fs');
const { execSync } = require('child_process');

const SAMPLES_DIR = 'D:/FastVideo/video_samples';
const OUT_DIR = process.argv[2] ? path.resolve(process.argv[2]) : path.join(__dirname, '..', 'compliance-packs');
if (!fs.existsSync(OUT_DIR)) fs.mkdirSync(OUT_DIR, { recursive: true });

/* ---------- 素材清单（机型 → 产品信息映射） ---------- */
const PRODUCTS = [
  {
    file: '367_研究版.mp4', brand: '柯尼卡美能达', model: 'bizhub 367',
    type: 'device', color: '黑白', cat: '复合机', spec: 'A3黑白多功能复合机',
    tags: ['bizhub367', '复合机', '办公设备', '行政采购', '打印']
  },
  {
    file: 'KOMICA MINOLTA bizhub 367 A3A4商用黑白多功能数码复合机-1_vidu.mp4', brand: '柯尼卡美能达', model: 'bizhub 367',
    type: 'device', color: '黑白', cat: '复合机', spec: 'A3黑白多功能复合机',
    tags: ['bizhub367', '复合机', '办公设备', '行政采购', '打印']
  },
  {
    file: 'KOMICA MINOLTA bizhub 367 A3A4商用黑白多功能数码复合机-2_vidu.mp4', brand: '柯尼卡美能达', model: 'bizhub 367',
    type: 'device', color: '黑白', cat: '复合机', spec: 'A3黑白多功能复合机',
    tags: ['bizhub367', '复合机', '办公设备', '行政采购', '打印']
  },
  {
    file: 'KOMICA MINOLTA bizhub 367 A3A4商用黑白多功能数码复合机-3_vidu.mp4', brand: '柯尼卡美能达', model: 'bizhub 367',
    type: 'device', color: '黑白', cat: '复合机', spec: 'A3黑白多功能复合机',
    tags: ['bizhub367', '复合机', '办公设备', '行政采购', '打印']
  },
  {
    file: 'KOMICA MINOLTA bizhub 367 A3A4商用黑白多功能数码复合机-4_vidu.mp4', brand: '柯尼卡美能达', model: 'bizhub 367',
    type: 'device', color: '黑白', cat: '复合机', spec: 'A3黑白多功能复合机',
    tags: ['bizhub367', '复合机', '办公设备', '行政采购', '打印']
  },
  {
    file: 'KOMICA MINOLTA bizhub 308i A3A4商用黑白多功能数码复合机-1_vidu.mp4', brand: '柯尼卡美能达', model: 'bizhub 308i',
    type: 'device', color: '黑白', cat: '复合机', spec: 'A3黑白多功能复合机',
    tags: ['bizhub308i', '复合机', '办公设备', '行政采购', '打印']
  },
  {
    file: 'KOMICA MINOLTA bizhub 308i A3A4商用黑白多功能数码复合机-3_vidu.mp4', brand: '柯尼卡美能达', model: 'bizhub 308i',
    type: 'device', color: '黑白', cat: '复合机', spec: 'A3黑白多功能复合机',
    tags: ['bizhub308i', '复合机', '办公设备', '行政采购', '打印']
  },
  {
    file: 'KOMICA MINOLTA bizhub 308i A3A4商用黑白多功能数码复合机-4_vidu.mp4', brand: '柯尼卡美能达', model: 'bizhub 308i',
    type: 'device', color: '黑白', cat: '复合机', spec: 'A3黑白多功能复合机',
    tags: ['bizhub308i', '复合机', '办公设备', '行政采购', '打印']
  },
  {
    file: 'KOMICA MINOLTA bizhub 308i A3A4商用黑白多功能数码复合机-5_vidu.mp4', brand: '柯尼卡美能达', model: 'bizhub 308i',
    type: 'device', color: '黑白', cat: '复合机', spec: 'A3黑白多功能复合机',
    tags: ['bizhub308i', '复合机', '办公设备', '行政采购', '打印']
  },
  {
    file: 'KOMICA MINOLTA bizhub C650i 大型办公打印A3A4商用彩色多功能数码复合机-1_vidu.mp4', brand: '柯尼卡美能达', model: 'bizhub C650i',
    type: 'device', color: '彩色', cat: '复合机', spec: 'A3彩色多功能复合机',
    tags: ['bizhubC650i', '彩色复合机', '办公设备', '行政采购', '打印']
  },
  {
    file: 'c650i_文字保真测试.mp4', brand: '柯尼卡美能达', model: 'bizhub C650i',
    type: 'device', color: '彩色', cat: '复合机', spec: 'A3彩色多功能复合机 · 文字输出保真',
    tags: ['bizhubC650i', '彩色复合机', '打印质量', '办公设备']
  },
  {
    file: '佳能智简iR-ADV DX 4935商用办公A3A4黑白复合机-1_vidu.mp4', brand: '佳能', model: 'iR-ADV DX 4935',
    type: 'device', color: '黑白', cat: '复合机', spec: 'A3黑白复合机 · 智简系列',
    tags: ['佳能', 'iR-ADV4935', '复合机', '办公设备', '行政采购']
  },
  {
    file: '佳能智简iR-ADV DX C3935商用办公A3A4彩色复合机-1_vidu.mp4', brand: '佳能', model: 'iR-ADV DX C3935',
    type: 'device', color: '彩色', cat: '复合机', spec: 'A3彩色复合机 · 智简系列',
    tags: ['佳能', 'iR-ADVC3935', '彩色复合机', '办公设备']
  },
  {
    file: '佳能保养墨盒MC-G01_vidu.mp4', brand: '佳能', model: 'MC-G01',
    type: 'consumable', color: '', cat: '耗材', spec: '保养墨盒 · 喷头保养',
    tags: ['佳能', '保养墨盒', '打印机耗材', '办公耗材']
  },
  {
    file: '佳能墨水GI-86BK黑色 170ml 6000页_vidu.mp4', brand: '佳能', model: 'GI-86 BK',
    type: 'consumable', color: '黑色', cat: '耗材', spec: '黑色墨水 · 170ml · 约6000页',
    tags: ['佳能', 'GI-86墨水', '打印机加墨', '办公耗材']
  },
  {
    file: '佳能墨水GI-86Y黄色 135ml 14000页_vidu.mp4', brand: '佳能', model: 'GI-86 Y',
    type: 'consumable', color: '黄色', cat: '耗材', spec: '黄色墨水 · 135ml · 约14000页',
    tags: ['佳能', 'GI-86墨水', '打印机加墨', '办公耗材']
  }
];

/* ---------- 合规标题模板（规避踩坑句式） ---------- */
const TITLES = {
  device: {
    douyin: [
      '{spec}怎么选？这台{model}直接看',
      '{model}实测：办公打印的稳定答案',
      '办公室的{cat}，{model}这台够用吗？',
      '行政采购清单里，为什么总有{model}',
      '{model}一镜到底，A3打印就该这样',
      '从选型到上手，{model}这几点最加分'
    ],
    wechat: [
      '{model}办公实测，供参考',
      '{model}，办公室打印之选',
      '一台{model}，行政省心',
      '办公室那台{model}，拍给你看'
    ],
    xhs: [
      '{model}复合机实测笔记｜行政采购参考',
      '办公室{cat}怎么选？{model}体验分享',
      'A3打印不踩坑｜{model}测评记录',
      '{model}上手体验｜{spec}实测'
    ]
  },
  consumable: {
    douyin: [
      '{spec}，一支能用多久？实测给你看',
      '打印机加墨的正确打开方式：{model}',
      '{model}实测：办公打印成本这样算',
      '原来{model}是这么用的，涨知识了'
    ],
    wechat: [
      '{model}，打印机耗材之选',
      '关于打印机加墨，看{model}',
      '办公耗材怎么选？{model}实测'
    ],
    xhs: [
      '打印机加墨实测｜{model}使用分享',
      '{model}到底能打多少页？实测记录',
      '办公耗材避坑｜{model}体验笔记'
    ]
  }
};

/* ---------- 合规正文模板 ---------- */
const BODIES = {
  device: {
    douyin: [
      '这台{model}是{spec}，日常打印、复印、扫描一体搞定。\n\n办公场景实测：文档输出清晰，速度稳定。想了解这台机器更多细节，评论区聊。\n\n#{tags}',
      '{model}一镜到底。{spec}，适合行政办公、文印场景。\n\n关于选型和使用有什么想问的，评论区留言。\n\n#{tags}'
    ],
    wechat: [
      '{model}，{spec}。\n\n拍下它在办公室的使用状态，供有同样需求的朋友参考。\n\n#{tags}',
      '分享一台{model}。{spec}，日常办公打印的实在之选。\n\n#{tags}'
    ],
    xhs: [
      '分享{model}复合机的实测体验，{spec}。\n\n打印清晰度、速度、操作界面都拍了，给办公室采购做参考。\n\n有什么问题评论区见～\n\n#{tags}',
      '{model}复合机使用记录。{spec}，行政办公场景够用。\n\n正在纠结办公室选哪台的，可以看看这台。\n\n#{tags}'
    ]
  },
  consumable: {
    douyin: [
      '{model}，{spec}。\n\n打印成本实测：按官方页数参考，一支能用很久。需要了解适配机型可以评论区问。\n\n#{tags}',
      '打印机耗材实测：{model}。{spec}，办公加墨的好搭档。\n\n#{tags}'
    ],
    wechat: [
      '{model}，{spec}。\n\n办公耗材，选对型号很重要，这台供参考。\n\n#{tags}',
      '分享打印机耗材：{model}。{spec}。\n\n#{tags}'
    ],
    xhs: [
      '打印机加墨实测｜{model}，{spec}。\n\n真实使用记录，给需要给打印机补墨的朋友参考。\n\n#{tags}',
      '{model}耗材体验。{spec}，办公场景实测可用。\n\n有适配问题可以评论区问～\n\n#{tags}'
    ]
  }
};

/* ---------- 工具 ---------- */
function probeVideo(fullPath) {
  try {
    const json = execSync(`ffprobe -v quiet -print_format json -show_format -show_streams "${fullPath}"`, {
      encoding: 'utf-8', maxBuffer: 8 * 1024 * 1024
    });
    const d = JSON.parse(json);
    const vs = d.streams.find(s => s.codec_type === 'video');
    return {
      duration: parseFloat(d.format.duration) || 0,
      width: vs ? vs.width : 0,
      height: vs ? vs.height : 0
    };
  } catch { return { duration: 0, width: 0, height: 0 }; }
}

function hashStr(s) {
  let h = 0;
  for (let i = 0; i < s.length; i++) { h = (h << 5) - h + s.charCodeAt(i); h |= 0; }
  return Math.abs(h);
}

function clip(t, max) { return t.length <= max ? t : t.slice(0, max - 1) + '…'; }

function fill(tpl, p) {
  return tpl
    .replace(/\{model\}/g, p.model)
    .replace(/\{spec\}/g, p.spec)
    .replace(/\{cat\}/g, p.cat)
    .replace(/\{tags\}/g, p.tags.slice(0, 4).join(' '));
}

/* ---------- 生成单支视频文案包 ---------- */
function buildPack(p) {
  const meta = probeVideo(path.join(SAMPLES_DIR, p.file));
  const kind = p.type;
  const seed = hashStr(p.file);
  const posts = [];

  for (const [platform, maxLen] of [['douyin', 55], ['wechat', 20], ['xhs', 20]]) {
    const tpls = TITLES[kind][platform];
    const tpl = tpls[seed % tpls.length];
    const alt = tpls[(seed + 2) % tpls.length];
    const title = clip(fill(tpl, p), maxLen);
    const altTitle = clip(fill(alt, p), maxLen);
    const bodyTpls = BODIES[kind][platform];
    const body = fill(bodyTpls[seed % bodyTpls.length], p);
    posts.push({ platform, title, altTitle, body, tags: p.tags });
  }

  return { product: p, meta, posts };
}

/* ---------- 输出 ---------- */
const lines = [];
const packs = [];
PRODUCTS.forEach((p, i) => {
  const pack = buildPack(p);
  packs.push(pack);
  const f = pack.product;
  const m = pack.meta;
  console.log(`✓ [${i + 1}/${PRODUCTS.length}] ${f.model} (${f.type}) ${m.duration.toFixed(1)}s ${m.width}×${m.height}`);

  lines.push('══════════════════════════════════════════════');
  lines.push(`【${i + 1}】${f.brand} ${f.model}｜${f.spec}`);
  lines.push(`文件：${f.file}`);
  lines.push(`元信息：${m.duration.toFixed(1)}s · ${m.width}×${m.height}`);
  lines.push('──────────────────────────────────────────');
  pack.posts.forEach(pst => {
    const name = { douyin: '抖音', wechat: '视频号', xhs: '小红书' }[pst.platform];
    lines.push(`【${name}】标题：${pst.title}`);
    lines.push(`       候选：${pst.altTitle}`);
    lines.push(`       正文：${pst.body.replace(/\n/g, ' ')}`);
    lines.push('');
  });
});

const outFile = path.join(OUT_DIR, '办公设备合规文案包.txt');
fs.writeFileSync(outFile, lines.join('\n'), 'utf-8');
const jsonFile = path.join(OUT_DIR, '办公设备合规文案包.json');
fs.writeFileSync(jsonFile, JSON.stringify(packs, null, 2), 'utf-8');

console.log(`\n完成：${PRODUCTS.length} 支素材 × 3 平台 = ${PRODUCTS.length * 3} 套文案`);
console.log('输出：' + outFile);
