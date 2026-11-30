/** 全局视觉基调：暗场、暖烛光、金铜色点缀 */
export const theme = {
  ink: '#F6F0E4', // 经文主色（暖白）
  gold: '#C9A962', // 出处 / 装饰（暗金）
  goldSoft: 'rgba(201, 169, 98, 0.55)',

  bgCenter: '#241B13', // 画面中心，偏暖的暗棕
  bgMid: '#120E0A',
  bgEdge: '#060504',
} as const;

// Windows 走 SimSun；Linux(CI) 没有宋体，回退到 apt 装的思源宋体
export const FONT_SERIF = `"SermonSerif", "SimSun", "宋体", "Noto Serif CJK SC", "Noto Serif SC", "Microsoft YaHei", serif`;
export const FONT_SANS = `"SermonSans", "Microsoft YaHei", "微软雅黑", "Noto Sans CJK SC", sans-serif`;
