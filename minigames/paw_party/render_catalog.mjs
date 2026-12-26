// 大厅、房主选项和服务端校验使用同一份目录。名称与插画来自原有单机注册表。
export const games = [
  ["red", "northeast_hongshi", "东北红十", 4, "亮牌找朋友", "拿到红十可选择亮牌或暗打。首手必须包含红桃 3，之后跟同型更大的牌或使用炸弹。提示只选牌，不会替你出牌。"],
  ["chuan", "sichuan_mahjong", "四川麻将", 4, "血战到底 · 血流成河", "先定缺，再打光缺门。点选牌后点出牌，可碰、杠、胡或过。血战到底胡后离桌，血流成河可继续胡牌。"],
  ["jin", "shanxi_koudian", "山西硬扣点", 4, "报听再胡牌", "先报听再胡牌。带「听」标记的牌可以选择报听打出。听牌后通常只能打刚摸到的牌，仍可选合法的杠或胡。"],
  ["flip", "reversi", "森林翻转棋", 2, "黑白对弈", "黑方先行。点亮点落子，夹住对方的棋子即可翻转。无处可下时自动跳过，双方都无棋可下时，子多的一方取胜。"],
  ["color", "color_cards", "彩爪接龙牌", 2, "同点连打", "首张接同花色或同点数，可以连续选多张同点牌。8 可以再出一次，彩爪牌单出可换色。摸牌结束本回合。先清空手牌获胜。"],
  ["tea", "garden_tea", "双杯花果茶", 2, "双人合作", "两人交替挑选花果，每张订单一起选三枚放入左杯，其余归右杯。按配方调对八道茶，两人共享总分。"],
  ["shell", "shell_post", "月光贝壳邮局", 4, "记忆挑战", "翻开贝壳寻找相同邮票。好友挑战使用相同开局，完成后自动提交本轮成绩，和朋友比一比得分。"],
  ["hop", "cloud_hop", "云端星光跳跳岛", 4, "摘星挑战", "在云间规划路线、收集星星。好友挑战使用相同开局，完成后自动提交本轮成绩，按分数排名。"],
  ["flower", "solitaire", "花果纸牌接龙", 4, "接龙挑战", "用点数相邻的牌接龙。好友挑战使用相同开局，完成后自动提交本轮成绩，按分数排名。"]
].map(([id, folder, title, size, tagline, rules]) => ({
  id, gameId: "paw_" + folder, title, size, tagline, rules,
  challenge: ["shell", "hop", "flower"].includes(id)
}));
export const findGame = id => games.find(g => g.id === id);
export const avatars = ["cat", "whale", "fox", "king"];
export const defaultNames = ["奶橘", "汐汐", "雪团", "小橘王"];
export const suits = ["万", "筒", "条"];
export const modes = { xuezhan: "血战到底", xueliu: "血流成河" };
export const clocks = [30, 45, 60];
export const roomHint = g => g.challenge ? "同题挑战" : g.id === "tea" ? "两人合作" : g.size === 2 ? "双人对战" : "2–4 人 · AI 补位";
