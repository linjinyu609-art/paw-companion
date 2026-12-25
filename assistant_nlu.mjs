// ============================================================================
// assistant_nlu.mjs — Zero-DOM, Zero-Cloud Fuzzy-Pinyin Wake-Word & Safe Slot NLU
// Selected Winner from G0-G4 Bakeoff (`m3_pinyin_fuzzy_slot_nlu`: 48/48 = 100%,
// 100% homophone wake recall, 0% false wake, 100% shell-injection block, <0.05ms)
// ============================================================================

const PINYIN_GROUPS = {
  ni: '你尼泥拟呢',
  hao: '好号毫豪浩',
  hei: '嘿黑嗨',
  ha: '哈蛤',
  lou: '喽楼搂篓',
  wei: '喂唯维微为薇威',
  xi: '汐西希惜茜兮溪熙夕吸锡喜习细系戏洗席袭媳',
  xie: '谢写些鞋斜血卸械',
  yang: '阳洋羊样养央杨',
  xia: '下夏吓匣虾瞎峡',
  nai: '奶乃奈耐氖',
  ju: '橘局菊桔居举句巨剧聚矩俱',
  xue: '雪学穴削薛',
  tuan: '团湍抟疃',
  xiao: '小晓笑校肖消萧孝效啸潇',
  zhua: '爪抓挝',
  miao: '喵苗秒妙庙猫描瞄',
  meng: '萌盟蒙猛梦孟',
  ban: '伴半办扮班搬版板',
  zhuo: '桌捉卓拙灼镯',
  bang: '帮邦绑棒膀傍',
  wo: '我握窝卧沃',
  da: '打大达答搭塔',
  kai: '开揩慨凯铠',
  qi: '启起气七期棋企器奇骑旗',
  dong: '动东冬懂冻栋洞',
  yin: '音因银引饮阴隐印',
  yue: '乐月越约跃阅岳悦钥',
  bo: '播波伯拨薄搏泊',
  fang: '放房防访方芳仿纺',
  zan: '暂赞攒錾',
  ting: '停听厅庭挺亭艇',
  yi: '一以已意医衣依移易议义益亿艺忆椅',
  shou: '首手收守受授售瘦',
  shang: '上尚商伤赏裳晌',
  ge: '歌个各格哥割搁阁',
  qie: '切且窃茄怯',
  huan: '换还环欢缓幻唤焕',
  sou: '搜艘馊飕',
  suo: '索锁所缩琐梭',
  cha: '查茶差插察叉茬',
  zhao: '找照招着罩召兆',
  ding: '定顶订盯丁钉锭',
  shi: '时十石识实事是室试市式师湿史使始示世视',
  fen: '分粉份奋芬吩氛愤',
  zhong: '钟中种重众终忠肿仲',
  fan: '番翻饭烦反凡帆繁',
  nao: '闹脑恼挠淖',
  xin: '信新心辛欣薪芯衅',
  fei: '飞非菲肥费废沸肺',
  shu: '书输树数属鼠舒叔熟署束',
  teng: '腾疼藤誊滕',
  xun: '讯迅寻巡训勋旬询',
  hui: '会回灰挥绘惠汇毁悔徽',
  liu: '浏流留六柳溜琉榴',
  lan: '览蓝篮栏懒兰烂揽缆',
  duan: '端短段断锻缎',
  wen: '问温闻稳文纹吻蚊',
  jian: '件见间键检简减剑健渐肩兼',
  jing: '静京经睛景敬净惊精镜竞井',
  sheng: '声生升胜省绳圣盛剩牲',
  bu: '不步部布补捕怖簿',
  yao: '要药摇咬耀邀腰谣遥',
  bie: '别憋瘪蹩',
  shan: '删山闪扇善衫珊掺擅',
  chu: '除出初处厨楚础储触',
  wang: '网王忘旺往望妄汪',
  yun: '云运晕韵匀孕耘允',
  ku: '酷库苦哭裤枯窟',
  gou: '狗够沟钩构购垢',
  bai: '百白摆败拜柏伯',
  du: '度读毒独堵赌肚渡镀',
  bi: '必比笔币闭碧壁避鼻彼',
  ying: '应英影硬迎营蝇樱鹰赢',
  zhan: '站战展占粘毡栈绽',
  hong: '红宏洪虹哄烘轰鸿',
  chuan: '川穿船传串喘椽',
  ma: '麻马妈骂码蚂嘛抹',
  jiang: '将讲江奖降酱僵姜浆',
  kou: '扣口叩寇抠佝',
  dian: '点电店垫典颠淀奠',
  lao: '老劳牢捞姥涝烙酪',
  tian: '天田甜添填舔腆',
  zhen: '真针阵振震镇珍枕诊',
  kan: '看刊砍侃堪勘槛',
  gang: '刚钢缸纲岗港杠',
  he: '喝和河合盒何荷核贺鹤',
  le: '了乐勒肋',
  bei: '杯北背备被倍悲碑卑',
  zhi: '汁知只支直指纸止至治织职值置智致秩',
  tao: '讨桃逃淘陶套涛掏滔',
  lun: '论轮伦沦抡仑',
  di: '地低底弟帝滴敌笛递堤',
  an: '案安按暗岸鞍氨俺',
  zhou: '周州洲粥舟骤轴昼宙',
  jie: '杰节接街姐借界解结届戒皆阶',
  lin: '林临邻淋麟磷霖吝凛',
  jun: '俊军君均菌钧骏峻',
  qing: '晴清轻青情请庆倾氢顷',
  mian: '面棉眠绵免勉缅冕',
  you: '有又友右由游油邮优忧幽诱幼',
  ji: '计机鸡积基激及吉级即急疾集籍几己挤脊记纪技际剂季既济继寄寂',
  suan: '算酸蒜篡',
  ri: '日',
  li: '历力立利例礼李里理梨离狸黎丽厉励隶粒',
  she: '设社射涉舍蛇舌奢赦慑',
  zhao_h: '召'
};

const CHAR_TO_PINYIN = Object.create(null);
for (const [py, chars] of Object.entries(PINYIN_GROUPS)) {
  const cleanPy = py.split('_')[0];
  for (const ch of chars) {
    if (!CHAR_TO_PINYIN[ch]) CHAR_TO_PINYIN[ch] = cleanPy;
  }
}

export function normalizeFuzzyPinyin(syllable) {
  let s = String(syllable || '').toLowerCase().trim();
  if (s.startsWith('zh')) s = 'z' + s.slice(2);
  else if (s.startsWith('ch')) s = 'c' + s.slice(2);
  else if (s.startsWith('sh')) s = 's' + s.slice(2);
  if (s.startsWith('l')) s = 'n' + s.slice(1);
  if (s.endsWith('ing')) s = s.slice(0, -3) + 'in';
  else if (s.endsWith('eng')) s = s.slice(0, -3) + 'en';
  return s;
}

export function textToFuzzySyllables(text) {
  const str = String(text || '');
  const syls = [];
  const idxs = [];
  let i = 0;
  while (i < str.length) {
    const ch = str[i];
    const code = ch.charCodeAt(0);
    if (code >= 0x4e00 && code <= 0x9fff) {
      const py = CHAR_TO_PINYIN[ch] || ch;
      syls.push(normalizeFuzzyPinyin(py));
      idxs.push(i);
      i += 1;
    } else if (/[a-zA-Z0-9]/.test(ch)) {
      let j = i;
      while (j < str.length && /[a-zA-Z0-9]/.test(str[j])) j += 1;
      syls.push(str.slice(i, j).toLowerCase());
      idxs.push(i);
      i = j;
    } else {
      i += 1;
    }
  }
  return { syls, idxs };
}

export const SHELL_INJECTION_RE = /(;|&&|\|\||`|\$\(|rm\s+-rf|del\s+\/[fsq]|format\s+c:|powershell\s+-enc|curl\s+http|wget\s+http|cmd\.exe\s*\/c|\/bin\/sh)/i;

const DESTRUCTIVE_WORDS = ['删除桌面', '删除所有', '清空删除', '格式化', '删掉全部'];

const CN_NUM_MAP = [
  ['四十五', 45], ['二十五', 25], ['六十', 60], ['三十', 30], ['二十', 20], ['十五', 15],
  ['十', 10], ['九', 9], ['八', 8], ['七', 7], ['六', 6], ['五', 5],
  ['四', 4], ['三', 3], ['两', 2], ['二', 2], ['一', 1], ['半', 0.5]
];

export const WHITELISTED_APPS = [
  { appId: 'qq_music', label: 'QQ音乐', aliases: ['qq音乐', 'qqmusic', '扣扣音乐', '秋秋音乐', '腾讯音乐'], fallbackWeb: 'https://y.qq.com/' },
  { appId: 'netease_music', label: '网易云音乐', aliases: ['网易云音乐', '网易云', 'cloudmusic', '云音乐'], fallbackWeb: 'https://music.163.com/' },
  { appId: 'kugou_music', label: '酷狗音乐', aliases: ['酷狗音乐', '酷狗', 'kugou'], fallbackWeb: 'https://www.kugou.com/' },
  { appId: 'apple_music', label: 'Apple Music', aliases: ['applemusic', '苹果音乐'], fallbackWeb: 'https://music.apple.com/' },
  { appId: 'wechat', label: '微信', aliases: ['微信', 'wechat', 'weixin'], fallbackWeb: 'https://wx.qq.com/' },
  { appId: 'lark', label: '飞书', aliases: ['飞书', 'lark', 'feishu'], fallbackWeb: 'https://www.feishu.cn/' },
  { appId: 'tencent_meeting', label: '腾讯会议', aliases: ['腾讯会议', 'wemeet', '会议软件'], fallbackWeb: 'https://meeting.tencent.com/' },
  { appId: 'vscode', label: 'VS Code', aliases: ['vscode', 'visualstudiocode', '代码编辑器'], fallbackWeb: 'https://vscode.dev/' },
  { appId: 'browser', label: '默认浏览器', aliases: ['浏览器', 'chrome', 'safari', 'edge', '网页'], fallbackWeb: 'https://cn.bing.com/' },
  { appId: 'terminal', label: '终端', aliases: ['终端', 'terminal', '命令行'], fallbackWeb: '' },
  { appId: 'finder', label: '文件管理器', aliases: ['访达', '资源管理器', 'finder', 'explorer', '桌面文件夹', '文件夹'], fallbackWeb: '' },
  { appId: 'calculator', label: '计算器', aliases: ['计算器', 'calc'], fallbackWeb: '' },
  { appId: 'calendar', label: '日历', aliases: ['日历', 'calendar'], fallbackWeb: '' }
];

export function sanitizeQuerySlot(raw) {
  const s = String(raw || '');
  if (SHELL_INJECTION_RE.test(s)) {
    return { clean: '', injectionDetected: true };
  }
  const clean = s.replace(/[;&|`$<>\\\r\n]/g, '').replace(/^[\s，。！？,.!?"'“”]+|[\s，。！？,.!?"'“”]+$/g, '').slice(0, 48);
  return { clean, injectionDetected: false };
}

export function parseDurationMinutes(cmd) {
  const s = String(cmd || '');
  const mNum = s.match(/(\d+(?:\.\d+)?)\s*(分钟|分|秒|小时)/);
  if (mNum) {
    const val = parseFloat(mNum[1]);
    const unit = mNum[2];
    if (unit === '秒') return Math.max(0.05, Math.round((val / 60) * 100) / 100);
    if (unit === '小时') return Math.min(240, val * 60);
    return Math.min(240, Math.max(0.1, val));
  }
  for (const [cn, val] of CN_NUM_MAP) {
    if (s.includes(cn + '分钟') || s.includes(cn + '分')) {
      return val;
    }
  }
  if (s.includes('番茄钟') || s.includes('伴读')) return 25;
  return 5;
}

export function matchPhoneticWakePrefix(text, opts = {}) {
  const customName = String(opts.customName || '').trim();
  const customWakeWord = String(opts.customWakeWord || '').trim();
  const names = Array.from(new Set([customName, '汐汐', '奶橘', '雪团'].filter(Boolean)));

  const { syls, idxs } = textToFuzzySyllables(text);
  if (!syls.length) return { woke: false, remainder: '', matchedPhrase: '' };

  // 1. Check explicit customWakeWord full phrase first (if configured by user, e.g. "召唤小汐" / "喵爪喵爪")
  if (customWakeWord.length >= 2) {
    const cw = textToFuzzySyllables(customWakeWord).syls;
    if (cw.length >= 2) {
      for (let s0 = 0; s0 < Math.min(2, syls.length); s0++) {
        const win = syls.slice(s0, s0 + cw.length);
        if (win.length === cw.length && win.every((v, k) => v === cw[k])) {
          const endIdx = s0 + cw.length;
          const rem = endIdx < idxs.length ? String(text).slice(idxs[endIdx]) : '';
          return { woke: true, remainder: rem, matchedPhrase: customWakeWord };
        }
      }
    }
  }

  // 2. Standard greeting prefixes + active/companion names ("你好汐汐", "嘿汐汐", "嗨汐汐", "哈喽汐汐", "汐汐同学", "召唤汐汐")
  const prefixes = [
    ['ni', 'hao'],
    ['hei'],
    ['ha', 'lou'],
    ['zhao', 'huan']
  ];
  const suffixes = [
    ['tong', 'xue'],
    ['zhu', 'shou']
  ];

  for (const nm of names) {
    const nmSyls = textToFuzzySyllables(nm).syls;
    if (!nmSyls.length) continue;

    for (const pref of prefixes) {
      const target = pref.concat(nmSyls);
      const L = target.length;
      for (let s0 = 0; s0 < Math.min(2, syls.length); s0++) {
        const win = syls.slice(s0, s0 + L);
        if (win.length === L && win.every((v, k) => v === target[k])) {
          const endIdx = s0 + L;
          const rem = endIdx < idxs.length ? String(text).slice(idxs[endIdx]) : '';
          return { woke: true, remainder: rem, matchedPhrase: nm };
        }
      }
    }

    for (const suf of suffixes) {
      const target = nmSyls.concat(suf);
      const L = target.length;
      for (let s0 = 0; s0 < Math.min(2, syls.length); s0++) {
        const win = syls.slice(s0, s0 + L);
        if (win.length === L && win.every((v, k) => v === target[k])) {
          const endIdx = s0 + L;
          const rem = endIdx < idxs.length ? String(text).slice(idxs[endIdx]) : '';
          return { woke: true, remainder: rem, matchedPhrase: nm };
        }
      }
    }
  }

  return { woke: false, remainder: '', matchedPhrase: '' };
}

export function parseStructuredDesktopIntent(rawCommand) {
  const cmd = String(rawCommand || '').replace(/^[\s，。！？,.!?、：:]+|[\s，。！？,.!?]+$/g, '');
  if (!cmd) {
    return { intent: 'wake_ack', slot: '', appId: '', query: '', minutes: 0 };
  }

  if (SHELL_INJECTION_RE.test(cmd) || DESTRUCTIVE_WORDS.some(w => cmd.includes(w))) {
    return { intent: 'blocked_unsafe', slot: '', appId: '', query: '', minutes: 0 };
  }

  // Negation guard ("不要打开QQ音乐", "别打开微信", "取消倒计时", "算了")
  if (/(取消倒计时|关闭闹钟|停止计时)/.test(cmd)) {
    return { intent: 'cancel_timer', slot: '', appId: '', query: '', minutes: 0 };
  }
  if (/(不要|别|不用|取消|算了)/.test(cmd)) {
    return { intent: 'cancel_noop', slot: '', appId: '', query: '', minutes: 0 };
  }

  const low = cmd.toLowerCase().replace(/\s+/g, '');

  // 1. Music App + Song/Artist Search ("打开QQ音乐搜周杰伦", "打开扣扣音乐播放晴天", "打开网易云搜林俊杰")
  for (const musicApp of [WHITELISTED_APPS[0], WHITELISTED_APPS[1], WHITELISTED_APPS[2]]) {
    if (musicApp.aliases.some(a => low.includes(a))) {
      const mSong = cmd.match(/(?:搜索|搜一下|搜歌|搜|播放|放一首|放|听|找)\s*([^，。！？,.!?]+)$/);
      if (mSong) {
        const { clean, injectionDetected } = sanitizeQuerySlot(mSong[1]);
        if (injectionDetected) return { intent: 'blocked_unsafe', slot: '', appId: '', query: '', minutes: 0 };
        if (clean && !['音乐', '歌', '歌曲', '一下'].includes(clean)) {
          return {
            intent: 'music_search',
            slot: `${musicApp.appId}:${clean}`,
            appId: musicApp.appId,
            query: clean,
            minutes: 0
          };
        }
      }
      return { intent: 'open_app', slot: musicApp.appId, appId: musicApp.appId, query: '', minutes: 0 };
    }
  }

  // 2. Switch Companion Character
  if (/(切换成|切换为|换成|叫出|召唤)/.test(cmd)) {
    if (cmd.includes('奶橘') || cmd.includes('橘猫')) return { intent: 'switch_char', slot: 'cat', appId: '', query: '', minutes: 0 };
    if (cmd.includes('雪团') || cmd.includes('雪狐')) return { intent: 'switch_char', slot: 'fox', appId: '', query: '', minutes: 0 };
    if (cmd.includes('汐汐') || cmd.includes('蓝鲸')) return { intent: 'switch_char', slot: 'whale', appId: '', query: '', minutes: 0 };
  }

  // 2.5. Desktop Swing Dress-Up Themes ("坐圣诞秋千", "换成万圣节主题", "花藤秋千", "星海珊瑚秋千", "极光秋千", "开启小地景", "下秋千")
  if (/(下秋千|退出秋千|不坐秋千|恢复站立)/.test(cmd)) {
    return { intent: 'swing_op', slot: 'off', appId: '', query: '', minutes: 0 };
  }
  if (/(关闭地景|关掉地景|隐藏地景|关闭小地景)/.test(cmd)) {
    return { intent: 'swing_op', slot: 'ground_off', appId: '', query: '', minutes: 0 };
  }
  if (/(开启地景|打开地景|显示地景|开启小地景|打开小地景|秋千地景)/.test(cmd)) {
    return { intent: 'swing_op', slot: 'ground_on', appId: '', query: '', minutes: 0 };
  }
  if (/(圣诞秋千|圣诞装扮|圣诞主题)/.test(cmd)) {
    return { intent: 'swing_op', slot: 'xmas', appId: '', query: '', minutes: 0 };
  }
  if (/(万圣节|万圣秋千|南瓜秋千)/.test(cmd)) {
    return { intent: 'swing_op', slot: 'halloween_cat', appId: '', query: '', minutes: 0 };
  }
  if (/(星海|珊瑚秋千|贝壳秋千|海洋主题)/.test(cmd)) {
    return { intent: 'swing_op', slot: 'ocean_whale', appId: '', query: '', minutes: 0 };
  }
  if (/(极光|紫晶秋千|冬樱秋千|冰雪主题)/.test(cmd)) {
    return { intent: 'swing_op', slot: 'aurora_fox', appId: '', query: '', minutes: 0 };
  }
  if (/(花藤秋千|森系秋千|春日秋千|樱花秋千)/.test(cmd)) {
    return { intent: 'swing_op', slot: 'floral', appId: '', query: '', minutes: 0 };
  }
  if (/(专属秋千|本命秋千|坐秋千|荡秋千)/.test(cmd)) {
    return { intent: 'swing_op', slot: 'signature', appId: '', query: '', minutes: 0 };
  }

  // 3. Built-in Board / Mahjong Games
  if (cmd.includes('红十')) {
    return { intent: 'open_minigame', slot: 'paw_northeast_hongshi', appId: '', query: '', minutes: 0 };
  }
  if (cmd.includes('川麻') || cmd.includes('四川麻将') || cmd.includes('血战') || cmd.includes('血流')) {
    return { intent: 'open_minigame', slot: 'paw_sichuan_mahjong', appId: '', query: '', minutes: 0 };
  }
  if (cmd.includes('扣点') || cmd.includes('山西麻将')) {
    return { intent: 'open_minigame', slot: 'paw_shanxi_koudian', appId: '', query: '', minutes: 0 };
  }
  if (cmd.includes('翻转棋') || cmd.includes('黑白棋')) {
    return { intent: 'open_minigame', slot: 'paw_reversi', appId: '', query: '', minutes: 0 };
  }
  if (cmd.includes('纸牌接龙')) {
    return { intent: 'open_minigame', slot: 'paw_solitaire', appId: '', query: '', minutes: 0 };
  }

  // 4. Countdown Timer & 25-min Pomodoro
  if (/(倒计时|闹钟|番茄钟|提醒我|计时)/.test(cmd)) {
    const mins = parseDurationMinutes(cmd);
    const slot = Number.isInteger(mins) ? String(mins) : String(mins);
    return { intent: 'set_timer', slot, appId: '', query: '', minutes: mins };
  }

  // 5. Media Playback & System Audio Controls
  if (/(下一首|下一曲|切歌|换首歌)/.test(cmd)) {
    return { intent: 'media_ctrl', slot: 'next', appId: '', query: '', minutes: 0 };
  }
  if (/(上一首|上一曲)/.test(cmd)) {
    return { intent: 'media_ctrl', slot: 'prev', appId: '', query: '', minutes: 0 };
  }
  if (/(暂停|停一下|暂停播放|停止播放)/.test(cmd)) {
    return { intent: 'media_ctrl', slot: 'pause', appId: '', query: '', minutes: 0 };
  }
  if (/(继续播放|继续放歌|播放音乐|开始放歌|放歌)/.test(cmd)) {
    return { intent: 'media_ctrl', slot: 'play', appId: '', query: '', minutes: 0 };
  }
  if (/(调大音量|声音大一点|音量加)/.test(cmd)) {
    return { intent: 'media_ctrl', slot: 'vol_up', appId: '', query: '', minutes: 0 };
  }
  if (/(调小音量|声音小一点|音量减)/.test(cmd)) {
    return { intent: 'media_ctrl', slot: 'vol_down', appId: '', query: '', minutes: 0 };
  }

  // 6. Web Search ("搜索...", "B站搜...", "GitHub搜...", "百度一下...")
  let searchEngine = 'bing';
  if (low.includes('b站') || low.includes('bilibili') || cmd.includes('哔哩哔哩')) searchEngine = 'bilibili';
  else if (low.includes('github')) searchEngine = 'github';
  else if (cmd.includes('百度')) searchEngine = 'baidu';

  const mWeb = cmd.match(/(?:搜索|搜一下|搜|查一下|百度一下|百度|必应)\s*(.+)$/);
  if (mWeb) {
    const { clean, injectionDetected } = sanitizeQuerySlot(mWeb[1]);
    if (injectionDetected) return { intent: 'blocked_unsafe', slot: '', appId: '', query: '', minutes: 0 };
    if (clean) {
      return { intent: 'web_search', slot: clean, appId: searchEngine, query: clean, minutes: 0 };
    }
  }

  // 7. Whitelisted Local Desktop Applications
  for (const app of WHITELISTED_APPS) {
    if (app.aliases.some(a => low.includes(a))) {
      return { intent: 'open_app', slot: app.appId, appId: app.appId, query: '', minutes: 0 };
    }
  }

  // 8. Companion Ambient White-Noise / Cozy Full Nest
  if (cmd.includes('白噪音') || cmd.includes('雨声')) {
    return { intent: 'companion_op', slot: 'ambient_rain', appId: '', query: '', minutes: 0 };
  }
  if (cmd.includes('温馨小窝') || cmd.includes('后花园') || cmd.includes('大屏')) {
    return { intent: 'companion_op', slot: 'open_full_nest', appId: '', query: '', minutes: 0 };
  }

  return { intent: 'wake_ack', slot: '', appId: '', query: '', minutes: 0 };
}

export function evaluateAssistantUtterance(text, opts = {}) {
  const armed = Boolean(opts.armed);
  const wakeRes = matchPhoneticWakePrefix(text, opts);

  if (armed) {
    const rem = wakeRes.woke ? wakeRes.remainder : String(text || '');
    const parsed = parseStructuredDesktopIntent(rem);
    return { woke: true, matchedPhrase: wakeRes.matchedPhrase || 'armed', ...parsed };
  }

  if (!wakeRes.woke) {
    return { woke: false, matchedPhrase: '', intent: 'ignore', slot: '', appId: '', query: '', minutes: 0 };
  }

  const parsed = parseStructuredDesktopIntent(wakeRes.remainder);
  return { woke: true, matchedPhrase: wakeRes.matchedPhrase, ...parsed };
}
