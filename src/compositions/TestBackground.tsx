import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';

/**
 * 开发用的「假素材」：一段缓慢移动的冷暖双色渐变。
 * 用来验证视频背景通道（OffthreadVideo + staticFile）能跑通，
 * 等 Pixabay 素材到位后就可以不用它了。
 */
export const TestBackground: React.FC = () => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const t = frame / Math.max(1, durationInFrames - 1);

  const x1 = 30 + t * 34;
  const y1 = 72 - t * 26;
  const x2 = 76 - t * 30;
  const y2 = 24 + t * 30;
  const zoom = interpolate(t, [0, 1], [1, 1.09]);

  return (
    <AbsoluteFill style={{backgroundColor: '#080a0c'}}>
      <AbsoluteFill
        style={{
          transform: `scale(${zoom})`,
          background: `
            radial-gradient(1100px 900px at ${x1}% ${y1}%, rgba(240, 150, 70, 0.65) 0%, rgba(240,150,70,0) 62%),
            radial-gradient(1000px 820px at ${x2}% ${y2}%, rgba(60, 130, 180, 0.55) 0%, rgba(60,130,180,0) 60%),
            linear-gradient(160deg, #10161c 0%, #0a0c0f 100%)
          `,
        }}
      />
      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse 80% 70% at 50% 50%, rgba(0,0,0,0) 40%, rgba(0,0,0,0.55) 100%)',
        }}
      />
    </AbsoluteFill>
  );
};
