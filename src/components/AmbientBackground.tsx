import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {theme} from '../theme';

/**
 * 纯 CSS 程序化背景，零素材依赖：
 * 暖色光晕缓慢漂移 + 一道斜掠的窗光 + 暗角，模拟教堂里的烛光/天光。
 */
export const AmbientBackground: React.FC<{durationInFrames: number}> = ({
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const t = frame / Math.max(1, durationInFrames - 1);

  const zoom = interpolate(t, [0, 1], [1, 1.055]);
  const shaftShift = interpolate(t, [0, 1], [-10, 10]);

  // 两团光晕沿不同相位缓慢游走，避免画面「死」
  const gx1 = 46 + Math.sin(t * Math.PI * 1.15) * 9;
  const gy1 = 36 + Math.cos(t * Math.PI * 0.9) * 7;
  const gx2 = 74 - Math.cos(t * Math.PI * 0.75) * 10;
  const gy2 = 68 + Math.sin(t * Math.PI * 1.3) * 8;

  return (
    <AbsoluteFill style={{backgroundColor: theme.bgEdge}}>
      <AbsoluteFill
        style={{
          transform: `scale(${zoom})`,
          background: `
            radial-gradient(1200px 820px at ${gx1}% ${gy1}%, rgba(255, 176, 96, 0.17) 0%, rgba(255, 176, 96, 0) 62%),
            radial-gradient(1000px 720px at ${gx2}% ${gy2}%, rgba(118, 148, 198, 0.10) 0%, rgba(118, 148, 198, 0) 60%),
            radial-gradient(ellipse 92% 82% at 50% 45%, ${theme.bgCenter} 0%, ${theme.bgMid} 46%, ${theme.bgEdge} 100%)
          `,
        }}
      />

      {/* 斜掠的窗光 */}
      <AbsoluteFill
        style={{
          transform: `scale(${zoom}) translateX(${shaftShift}px)`,
          background: `linear-gradient(112deg,
            rgba(255,205,150,0) 33%,
            rgba(255,205,150,0.06) 45%,
            rgba(255,228,184,0.12) 50%,
            rgba(255,205,150,0.045) 55%,
            rgba(255,205,150,0) 67%)`,
          mixBlendMode: 'screen',
        }}
      />

      {/* 暗角 */}
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 75% 66% at 50% 50%, rgba(0,0,0,0) 38%, rgba(0,0,0,0.64) 100%)`,
        }}
      />
    </AbsoluteFill>
  );
};
