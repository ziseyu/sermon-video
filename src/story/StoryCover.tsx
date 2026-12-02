import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame} from 'remotion';
import {FONT_SERIF, FONT_SANS} from '../theme';
import {PaperBackground} from './PaperBackground';

const easeOut = Easing.bezier(0.22, 1, 0.36, 1);

export const StoryCover: React.FC<{
  title: string;
  subtitle?: string;
  paperTone?: 'cream' | 'white' | 'kraft';
  durationInFrames: number;
}> = ({title, subtitle, paperTone, durationInFrames}) => {
  const frame = useCurrentFrame();
  const intro = interpolate(frame, [5, 38], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: easeOut,
  });
  const line = interpolate(frame, [26, 62], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: easeOut,
  });
  const out = interpolate(frame, [durationInFrames - 12, durationInFrames], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const titleSize = title.length > 12 ? 84 : title.length > 8 ? 102 : 122;

  return (
    <AbsoluteFill style={{opacity: out}}>
      <PaperBackground tone={paperTone} seed={4} />
      <AbsoluteFill
        style={{
          justifyContent: 'center',
          alignItems: 'center',
          padding: '0 180px',
          textAlign: 'center',
        }}
      >
        <div
          style={{
            fontFamily: FONT_SANS,
            color: '#77634a',
            fontSize: 23,
            letterSpacing: '0.38em',
            textIndent: '0.38em',
            opacity: intro * 0.9,
            transform: `translateY(${(1 - intro) * 12}px)`,
          }}
        >
          A HAND-DRAWN STORY · 手绘故事
        </div>

        <div
          style={{
            width: line * 420,
            height: 2,
            background: 'linear-gradient(90deg, transparent, #745b3c 18%, #745b3c 82%, transparent)',
            margin: '46px 0 42px',
            transform: 'rotate(-0.25deg)',
          }}
        />

        <div
          style={{
            fontFamily: FONT_SERIF,
            fontSize: titleSize,
            lineHeight: 1.28,
            letterSpacing: '0.08em',
            color: '#34291d',
            maxWidth: 1500,
            opacity: intro,
            transform: `translateY(${(1 - intro) * 22}px)`,
            textShadow: '0 1px 0 rgba(255,255,255,0.55)',
          }}
        >
          {title}
        </div>

        {subtitle ? (
          <div
            style={{
              marginTop: 38,
              fontFamily: FONT_SERIF,
              fontSize: 32,
              letterSpacing: '0.22em',
              color: '#786245',
              opacity: Math.max(0, intro - 0.22) / 0.78,
            }}
          >
            {subtitle}
          </div>
        ) : null}
      </AbsoluteFill>

      <svg
        viewBox="0 0 1920 1080"
        style={{position: 'absolute', inset: 0, pointerEvents: 'none'}}
      >
        <g fill="none" stroke="#7a6242" strokeLinecap="round">
          <path
            d="M 1280 848 C 1350 821, 1432 833, 1478 868"
            strokeWidth={3}
            strokeDasharray="220 220"
            strokeDashoffset={(1 - line) * 220}
            opacity={0.42}
          />
          <path
            d="M 1322 868 C 1384 851, 1439 858, 1464 879"
            strokeWidth={1.4}
            opacity={0.3}
          />
          <circle cx="230" cy="784" r="42" strokeWidth={2} opacity={0.3} />
          <circle cx="236" cy="779" r="48" strokeWidth={0.8} opacity={0.18} />
        </g>
      </svg>
    </AbsoluteFill>
  );
};
