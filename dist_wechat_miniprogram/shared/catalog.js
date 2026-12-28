"use strict";

const CHARS = {
  whale: {
    id: "whale",
    name: "汐汐",
    species: "小蓝鲸娘",
    emo: "🐳",
    accent: "#38bdf8",
    sprite: "/assets/pets/whale.png",
    avatar: "/assets/avatars/avatar_whale.png",
    greet: "噗噜噜～今天也在手机里陪你摸鱼放松呀！"
  },
  cat: {
    id: "cat",
    name: "奶橘",
    species: "暖阳橘猫娘",
    emo: "🐱",
    accent: "#fb923c",
    sprite: "/assets/pets/cat.png",
    avatar: "/assets/avatars/avatar_cat.png",
    greet: "喵呜～来打把东北红十或者搓两圈软萌川麻嘛！"
  },
  fox: {
    id: "fox",
    name: "雪团",
    species: "极光雪狐娘",
    emo: "🦊",
    accent: "#e879f9",
    sprite: "/assets/pets/fox.png",
    avatar: "/assets/avatars/avatar_fox.png",
    greet: "大尾巴给你靠着～小窝茶点都泡好啦！"
  }
};

const SHOP_HATS = [
  { id: "hat_none", name: "自然耳饰", icon: "🐾", cost: 0, sprite: "" },
  { id: "hat_bow", name: "莓果蝴蝶结", icon: "🎀", cost: 60, sprite: "/assets/hats/hat_bow.png" },
  { id: "hat_sakura", name: "春樱花簪", icon: "🌸", cost: 90, sprite: "/assets/hats/hat_sakura.png" },
  { id: "hat_phd", name: "博学学士帽", icon: "🎓", cost: 120, sprite: "/assets/hats/hat_phd.png" },
  { id: "hat_crown", name: "暖金小皇冠", icon: "👑", cost: 160, sprite: "/assets/hats/hat_crown.png" }
];

const FLOWERS = [
  { id: "daisy", name: "晨露小雏菊", cost: 15, sellCoins: 32, desc: "清晨阳光般治愈的暖白小雏菊" },
  { id: "tulip", name: "蜜桃郁金香", cost: 22, sellCoins: 45, desc: "圆润饱满的粉橘水彩花苞" },
  { id: "hydrangea", name: "晴空绣球花", cost: 30, sellCoins: 60, desc: "团团簇簇的浅蓝紫水彩花球" },
  { id: "lily", name: "月光白百合", cost: 38, sellCoins: 76, desc: "幽香清雅的窗台瓷瓶常客" },
  { id: "snowlotus", name: "极光天山雪莲", cost: 48, sellCoins: 96, desc: "雪团最爱的冰晶淡紫仙花" },
  { id: "starrose", name: "星夜流光玫瑰", cost: 60, sellCoins: 120, desc: "花瓣带细碎星芒的限定玫瑰" }
];

const FISH_CATALOG = [
  { id: "crucian", name: "荷塘小银鲫", rarity: "常见", coins: 18 },
  { id: "shrimp", name: "晶莹青河虾", rarity: "常见", coins: 22 },
  { id: "koi", name: "红白福气锦鲤", rarity: "稀有", coins: 35 },
  { id: "puffer", name: "气鼓鼓小河豚", rarity: "稀有", coins: 40 },
  { id: "goldcrab", name: "抱钳金绒蟹", rarity: "稀有", coins: 46 },
  { id: "jellyfish", name: "月影桃花水母", rarity: "珍稀", coins: 58 },
  { id: "miniwhale", name: "幻彩袖珍蓝鲸", rarity: "传说", coins: 72 },
  { id: "dragonkoi", name: "流金龙须锦鲤", rarity: "传说", coins: 80 }
];

const NATIVE_GAME_IDS = ["paw_northeast_hongshi", "paw_sichuan_mahjong", "paw_shanxi_koudian", "paw_daily_puzzle", "paw_reversi", "paw_solitaire", "paw_color_cards", "paw_shell_post", "paw_cloud_hop", "paw_garden_tea", "paw_pastry_link"];
const NATIVE_GAME_COUNT = 11;
const REGISTRY_TOTAL_GAMES = 20;
const H5_ONLY_GAME_COUNT = 9;
const H5_ONLY_GAME_IDS = ["paw_pixel_nonogram", "paw_doudizhu", "paw_study_sudoku", "paw_cat_jam", "paw_bamboo_gomoku", "paw_meadow_mines", "paw_hunan_paodekuai", "paw_fruit_merge", "paw_twentyfour"];
const H5_ONLY_GAME_TITLES = ["萌爪画室·像素数织", "萌爪粮仓·经典斗地主", "萌爪书房·六九数独", "萌爪巷口·猫车华容道", "萌爪竹庭·五子棋", "萌爪草甸·扫雷寻花", "萌爪湘味·十六张跑得快", "萌爪果园·六十步合果", "萌爪算数屋·二十四点"];

const GAMES = [
  {
    "gameId": "paw_northeast_hongshi",
    "title": "萌爪东北红十·亮牌找朋友",
    "subtitle": "54张正宗红十比王大 · 双红十王炸+亮牌翻倍/暗打猜队友 · 三萌娘同桌陪打",
    "category": "mahjong",
    "stickerId": "sticker_northeast_hongshi",
    "stickerName": "东北冰糖红十贴纸",
    "rewardPreview": "15~55 萌爪币 · 1~2 小鱼干 · 阵营获胜解锁东北冰糖红十贴纸",
    "cover": "/assets/covers/paw_northeast_hongshi.png",
    "wxRoute": "/subpackages/board_mahjong/pages/hongshi/index"
  },
  {
    "gameId": "paw_sichuan_mahjong",
    "title": "萌爪川麻·血战血流",
    "subtitle": "软萌果冻粉玉麻将 · 血战到底+血流成河双模式 · 三萌娘水彩头像同桌陪打",
    "category": "mahjong",
    "stickerId": "sticker_sichuan_mahjong",
    "stickerName": "巴蜀盖碗川麻贴纸",
    "rewardPreview": "10~55 萌爪币 · 1~2 小鱼干 · 胡牌净胜解锁巴蜀盖碗川麻贴纸",
    "cover": "/assets/covers/paw_sichuan_mahjong.png",
    "wxRoute": "/subpackages/board_mahjong/pages/sichuan/index"
  },
  {
    "gameId": "paw_shanxi_koudian",
    "title": "晋韵萌爪·山西硬扣点",
    "subtitle": "软萌招财铃铛果冻玉麻将 · 136张无耗子必报听雷达 · 三萌娘水彩头像陪打",
    "category": "mahjong",
    "stickerId": "sticker_shanxi_koudian",
    "stickerName": "晋韵茶院扣点贴纸",
    "rewardPreview": "10~55 萌爪币 · 1~2 小鱼干 · 报听胡牌解锁晋韵茶院扣点贴纸",
    "cover": "/assets/covers/paw_shanxi_koudian.png",
    "wxRoute": "/subpackages/board_mahjong/pages/shanxi/index"
  },
  {
    "gameId": "paw_daily_puzzle",
    "title": "每日一分钟·萌爪残局",
    "subtitle": "30道求解器验证短残局 · 软萌川麻选听+东北红十控牌+翻转棋一步逆转 · 每日打卡零惩罚",
    "category": "board_card",
    "stickerId": "sticker_daily_puzzle",
    "stickerName": "每日残局棋圣纪念贴纸",
    "rewardPreview": "10~40 萌爪币 · 1~2 小鱼干 · 累计破局3关解锁每日残局纪念贴纸",
    "cover": "/assets/covers/paw_daily_puzzle.png",
    "wxRoute": "/subpackages/board_mahjong/pages/daily_puzzle/index"
  },
  {
    "gameId": "paw_reversi",
    "title": "萌爪森林·翻转棋",
    "subtitle": "6×6 水彩猫爪肉垫翻转黑白棋 · 三档萌娘表情陪玩 · 无限时零压力",
    "category": "board_card",
    "stickerId": "sticker_paw_forest_reversi",
    "stickerName": "森林翻转棋纪念贴纸",
    "rewardPreview": "8~42 萌爪币 · 1~2 小鱼干 · 赢棋解锁森林翻转棋贴纸",
    "cover": "/assets/covers/paw_reversi.png",
    "wxRoute": "/subpackages/board_mahjong/pages/reversi/index"
  },
  {
    "gameId": "paw_solitaire",
    "title": "四季花园·花果纸牌接龙",
    "subtitle": "双茶碟四季花牌 TriPeaks 接龙 · 竖琴五声音阶连消 · 无限时单手畅玩",
    "category": "board_card",
    "stickerId": "sticker_garden_solitaire",
    "stickerName": "四季花牌接龙贴纸",
    "rewardPreview": "6~44 萌爪币 · 0~2 小鱼干 · 清台解锁四季花牌接龙贴纸",
    "cover": "/assets/covers/paw_solitaire.png",
    "wxRoute": "/subpackages/board_mahjong/pages/solitaire/index"
  },
  {
    "gameId": "paw_color_cards",
    "title": "小窝茶会·彩爪接龙牌",
    "subtitle": "四色萌爪同点连打 + 茶歇连奏纸牌 · 三档萌娘陪玩 · 零惩罚轻松对局",
    "category": "board_card",
    "stickerId": "sticker_tea_party_color_cards",
    "stickerName": "小窝彩爪茶会贴纸",
    "rewardPreview": "8~45 萌爪币 · 1~2 小鱼干 · 获胜解锁小窝彩爪茶会贴纸",
    "cover": "/assets/covers/paw_color_cards.png",
    "wxRoute": "/subpackages/board_mahjong/pages/color_cards/index"
  },
  {
    "gameId": "paw_pastry_link",
    "title": "萌爪点心铺·午后连连看",
    "subtitle": "8×6吉卜力水彩和菓子两折连线 · 零死锁柔和洗牌+离线续局 · 五声音阶治愈下午茶",
    "category": "cozy_casual",
    "stickerId": "sticker_pastry_link",
    "stickerName": "萌爪和菓子食盒贴纸",
    "rewardPreview": "12~48 萌爪币 · 1~2 小鱼干 · 清盘解锁萌爪和菓子食盒贴纸",
    "cover": "/assets/covers/paw_pastry_link.png",
    "wxRoute": "/subpackages/cozy_island/pages/pastry_link/index"
  },
  {
    "gameId": "paw_shell_post",
    "title": "月光贝壳邮局",
    "subtitle": "翻开潮汐贝壳配对海洋水彩邮票 · 三轮五声音阶治愈记忆小品",
    "category": "cozy_casual",
    "stickerId": "sticker_moon_shell_post",
    "stickerName": "月光贝壳邮戳",
    "rewardPreview": "5~34 萌爪币 · 0~2 小鱼干 · 满分解锁限定月贝邮戳贴纸",
    "cover": "/assets/covers/paw_shell_post.png",
    "wxRoute": "/subpackages/cozy_island/pages/shell_post/index"
  },
  {
    "gameId": "paw_cloud_hop",
    "title": "云端星光跳跳岛",
    "subtitle": "踏上顺风微风祥云规划寻路摘星 · 五声音阶竖琴泛音轻治愈漫游",
    "category": "cozy_casual",
    "stickerId": "sticker_starlight_cloud_hop",
    "stickerName": "云端摘星旅行贴纸",
    "rewardPreview": "5~35 萌爪币 · 0~2 小鱼干 · 通关解锁云端摘星旅行贴纸",
    "cover": "/assets/covers/paw_cloud_hop.png",
    "wxRoute": "/subpackages/cozy_island/pages/cloud_hop/index"
  },
  {
    "gameId": "paw_garden_tea",
    "title": "花园午后·双杯花果茶",
    "subtitle": "按水彩花果配方调配骨瓷对饮双杯 · 茶汤晕染五声音阶碰杯小品",
    "category": "cozy_casual",
    "stickerId": "sticker_garden_afternoon_tea",
    "stickerName": "花园午后茶会贴纸",
    "rewardPreview": "5~36 萌爪币 · 0~2 小鱼干 · 通关解锁花园午后茶会贴纸",
    "cover": "/assets/covers/paw_garden_tea.png",
    "wxRoute": "/subpackages/cozy_island/pages/garden_tea/index"
  }
];

const STICKERS = [
  { stickerId: "sticker_northeast_hongshi", title: "东北冰糖红十贴纸", source: "萌爪东北红十·亮牌找朋友", route: "/subpackages/board_mahjong/pages/hongshi/index" },
  { stickerId: "sticker_sichuan_mahjong", title: "巴蜀盖碗川麻贴纸", source: "萌爪川麻·血战血流", route: "/subpackages/board_mahjong/pages/sichuan/index" },
  { stickerId: "sticker_shanxi_koudian", title: "晋韵茶院扣点贴纸", source: "晋韵萌爪·山西硬扣点", route: "/subpackages/board_mahjong/pages/shanxi/index" },
  { stickerId: "sticker_daily_puzzle", title: "每日萌爪破局宗师贴纸", source: "每日一分钟·萌爪残局", route: "/subpackages/board_mahjong/pages/daily_puzzle/index" },
  { stickerId: "sticker_paw_forest_reversi", title: "森林翻转棋纪念贴纸", source: "萌爪森林·翻转棋", route: "/subpackages/board_mahjong/pages/reversi/index" },
  { stickerId: "sticker_garden_solitaire", title: "四季花牌接龙贴纸", source: "四季花园·花果纸牌接龙", route: "/subpackages/board_mahjong/pages/solitaire/index" },
  { stickerId: "sticker_tea_party_color_cards", title: "小窝彩爪茶会贴纸", source: "小窝茶会·彩爪接龙牌", route: "/subpackages/board_mahjong/pages/color_cards/index" },
  { stickerId: "sticker_moon_shell_post", title: "月光贝壳邮戳", source: "月光贝壳邮局", route: "/subpackages/cozy_island/pages/shell_post/index" },
  { stickerId: "sticker_starlight_cloud_hop", title: "云端摘星旅行贴纸", source: "云端星光跳跳岛", route: "/subpackages/cozy_island/pages/cloud_hop/index" },
  { stickerId: "sticker_garden_afternoon_tea", title: "花园午后茶会贴纸", source: "花园午后·双杯花果茶", route: "/subpackages/cozy_island/pages/garden_tea/index" },
  { stickerId: "sticker_pastry_link", title: "萌爪和菓子食盒贴纸", source: "萌爪点心铺·午后连连看", route: "/subpackages/cozy_island/pages/pastry_link/index" },
  { stickerId: "stk_garden_first_bloom", title: "初绽花语纪念章", source: "后花园种花收获", route: "/subpackages/nest_garden/pages/garden/index" },
  { stickerId: "stk_pond_first_catch", title: "荷塘初钓纪念章", source: "后花园荷塘垂钓", route: "/subpackages/nest_garden/pages/garden/index" },
  { stickerId: "stk_cozy_nest_decorator", title: "暖窝筑梦纪念章", source: "温馨小窝生态互动", route: "/subpackages/nest_garden/pages/nest/index" },
  { stickerId: "stk_trivia_scholar", title: "博学萌爪纪念章", source: "253题动物冷知识快答", route: "/subpackages/trivia/pages/quiz/index" },
  { stickerId: "stk_quiet_desk_companion", title: "静默伴读纪念章", source: "番茄钟专注伴读", route: "/pages/home/index" }
];

const HIDDEN_VISITORS = [
  { id: "rainbell_frog", name: "雨铃青蛙·滴答", title: "暮雨听铃客", sprite: "/assets/visitors/visitor_rainbell_frog.png", clue: "黄昏把细雨声送到窗边，晴空绣球花下，黄铜小铃正等一滴雨来敲门。", bio: "水蓝圆润的小雨蛙披着鹅黄雨披，提着黄铜雨铃，喜欢给窗台的花讲云朵旅行的故事。", lines: ["滴答轻晃黄铜小铃，把窗边的一滴细雨摇成了问候呢♪", "鹅黄雨披鼓起圆圆一角，里面藏着刚收好的暮色呀♡"] },
  { id: "hearth_hedgehog", name: "壁炉栗子猬·团栗", title: "炉边伴读客", sprite: "/assets/visitors/visitor_hearth_hedgehog.png", clue: "静谧星夜里，让暖炉柴火声陪你专注伴读，书页边便会飘来甜栗香。", bio: "暖栗棕的小刺猬圆得像颗栗子，围着莓红围巾，抱着烤甜栗，最爱守在书页旁陪人阅读。", lines: ["团栗把烤甜栗捧高一点，让香甜的热气先来问候你♡", "莓红围巾轻轻晃了晃，它已经选好今晚陪读的位置☆"] },
  { id: "foam_otter", name: "海沫小水獭·泡泡", title: "午后拾贝客", sprite: "/assets/visitors/visitor_foam_otter.png", clue: "慵懒午后，让月湾海浪声漫过窗台的月光白百合，粉色贝光便会浮近。", bio: "奶茶可可色的小海獭软乎乎的，肚皮上抱着微光粉珍珠贝壳，喜欢把午后过成轻轻摇晃的海湾。", lines: ["泡泡拍拍圆肚皮，粉色贝壳就在柔软绒毛上轻轻发亮✧", "它把小爪搭在胸前，邀请你和午后的海浪一起摇晃♪"] },
  { id: "starlight_owl", name: "星夜猫头鹰·星羽", title: "提灯守页客", sprite: "/assets/visitors/visitor_starlight_owl.png", clue: "静谧星夜，让细雨与暖炉双声伴读，窗台星夜流光玫瑰会迎来一盏小灯。", bio: "雪白渐染暮紫的小圆猫头鹰戴着星月睡帽，提着暖金小灯，喜欢替夜读的人照亮书页边的小花。", lines: ["星羽把小提灯抬高一点，让暖金光刚好落在书页边✧", "星月睡帽轻轻歪向一旁，它眨眼送来一枚圆圆月亮☾"] },
  { id: "dew_bunny", name: "晨露垂耳兔·绒雪", title: "晨光温茶客", sprite: "/assets/visitors/visitor_dew_bunny.png", clue: "清新晨间，轻柔细雨或晨海潮声拂过窗台晨露小雏菊，暖茶香便悄悄靠近。", bio: "奶白微粉的蓬松垂耳兔戴着洋甘菊花环，捧着暖瓷茶杯，喜欢把晨光和花香一起分享给桌边的人。", lines: ["绒雪把暖瓷茶杯捧近一点，让清甜茶香先绕着你坐下♡", "两只垂耳随着点头轻轻摇晃，花环也跟着问候晨光✿"] },
  { id: "shiba_finch", name: "花窗小柴雀·暖啾", title: "衔花送暖客", sprite: "/assets/visitors/visitor_shiba_finch.png", clue: "午后或黄昏暖光里，海浪与暖炉声携着微风，轻拂窗台蜜桃郁金香。", bio: "橘金奶白的小长尾山雀圆滚滚的，系着樱花丝带、衔着蜜桃花瓣，喜欢把暖光送到每个桌角。", lines: ["暖啾把蜜桃花瓣放在桌边，再用圆圆胸脯轻轻行礼✿", "樱花丝带随着小脑袋一晃，像有一阵微风路过窗前♡"] }
];

module.exports = {
  CHARS,
  SHOP_HATS,
  FLOWERS,
  FISH_CATALOG,
  GAMES,
  NATIVE_GAME_IDS,
  NATIVE_GAME_COUNT,
  REGISTRY_TOTAL_GAMES,
  H5_ONLY_GAME_COUNT,
  H5_ONLY_GAME_IDS,
  H5_ONLY_GAME_TITLES,
  STICKERS,
  HIDDEN_VISITORS
};
