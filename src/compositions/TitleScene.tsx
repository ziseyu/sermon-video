import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame} from 'remotion';
import {SceneBackground} from '../components/SceneBackground';
import {FONT_SERIF, theme} from '../theme';
import type {Background} from '../types';

const calmOut = Easing.bezier(0.22, 1, 0.36, 1);

export type TitleSceneProps = {
  title: string;
  subtitle?: string;
  durationInFrames: number;
  background?: Background;
  renderer?: 'video' | 'offthread';
};

export const TitleScene: React.FC<TitleSceneProps> = ({
  title,
  subtitle,
  durationInFrames,
  background,
  renderer,
}) => {
  const frame = useCurrentFrame();

  // 按场景时长成比例，短标题页也能出完整动画
  const lineWidth = interpolate(frame, [durationInFrames * 0.14, durationInFrames * 0.36], [0, 220], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: calmOut,
  });

  const titleIn = interpolate(frame, [durationInFrames * 0.2, durationInFrames * 0.46], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: calmOut,
  });

  const subIn = interpolate(frame, [durationInFrames * 0.36, durationInFrames * 0.58], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: calmOut,
  });

  return (
    <AbsoluteFill style={{backgroundColor: theme.bgEdge}}>
      <SceneBackground
        background={background}
        durationInFrames={durationInFrames}
        renderer={renderer}
      />

      <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center'}}>
        <div style={{width: 1500, textAlign: 'center'}}>
          <div style={{display: 'flex', justifyContent: 'center', marginBottom: 44}}>
            <div style={{width: lineWidth, height: 1, backgroundColor: theme.goldSoft}} />
          </div>

          <div
            style={{
              fontFamily: FONT_SERIF,
              fontSize: title.length > 8 ? 112 : 136,
              lineHeight: 1.35,
              letterSpacing: '0.12em',
              textIndent: '0.12em',
              backgroundImage: 'linear-gradient(180deg, #FCF8EF 0%, #E6D9BF 100%)',
              WebkitBackgroundClip: 'text',
              backgroundClip: 'text',
              color: 'transparent',
              filter:
                'drop-shadow(0 4px 16px rgba(0,0,0,0.9)) drop-shadow(0 10px 48px rgba(0,0,0,0.7))',
              opacity: titleIn,
              transform: `translateY(${(1 - titleIn) * 26}px)`,
            }}
          >
            {title}
          </div>

          {subtitle ? (
            <div
              style={{
                marginTop: 34,
                fontFamily: FONT_SERIF,
                fontSize: 40,
                letterSpacing: '0.32em',
                textIndent: '0.32em',
                color: theme.gold,
                textShadow: '0 2px 18px rgba(0,0,0,0.85), 0 0 42px rgba(0,0,0,0.55)',
                opacity: subIn,
                transform: `translateY(${(1 - subIn) * 16}px)`,
              }}
            >
              {subtitle}
            </div>
          ) : null}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
