import {continueRender, delayRender, staticFile} from 'remotion';

/**
 * 中文字体加载。
 *
 * 本地 Windows：public/fonts/*.ttc 存在，走 @font-face（宋体/微软雅黑）。
 * GitHub Actions(Linux)：.ttc 被 .gitignore 排除、仓库里没有，
 *   此时 @font-face 会 404 失败，自动回退到系统字体
 *   （CI 里 apt 装的 fonts-noto-cjk = 思源宋体），见 theme.ts 的字体栈。
 */
export const SERIF = 'SermonSerif';
export const SANS = 'SermonSans';

const fontFace = (family: string, file: string) => `
@font-face {
  font-family: '${family}';
  src: url('${staticFile(file)}') format('truetype');
  font-weight: 400;
  font-style: normal;
  font-display: block;
}`;

const style = document.createElement('style');
style.textContent =
  fontFace(SERIF, 'fonts/SimSun.ttc') +
  fontFace(SANS, 'fonts/MicrosoftYaHei.ttc');
document.head.appendChild(style);

const handle = delayRender('加载中文字体');

const timeout = (ms: number) =>
  new Promise<void>((resolve) => setTimeout(resolve, ms));

// 最长等 3 秒：字体缺失时不能让整条渲染卡死
Promise.race([
  Promise.all([
    document.fonts.load(`400 100px "${SERIF}"`),
    document.fonts.load(`400 40px "${SANS}"`),
  ]).then(() => document.fonts.ready),
  timeout(3000),
])
  .then(() => continueRender(handle))
  .catch((err) => {
    console.warn('字体加载失败，回退系统字体', err);
    continueRender(handle);
  });
