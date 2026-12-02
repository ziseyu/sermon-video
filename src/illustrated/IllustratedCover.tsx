import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame} from 'remotion';
import {FONT_SANS, FONT_SERIF} from '../theme';
import {getIllustratedPalette} from './palette';

const ease = Easing.bezier(0.22, 1, 0.36, 1);

export const IllustratedCover: React.FC<{
  title: string;
  subtitle?: string;
  palette?: string;
  durationInFrames: number;
}> = ({title, subtitle, palette, durationInFrames}) => {
  const frame = useCurrentFrame();
  const colors = getIllustratedPalette(palette);
  const titleIn = interpolate(frame, [6, 38], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: ease,
  });
  const artIn = interpolate(frame, [0, 44], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: ease,
  });
  const line = interpolate(frame, [28, 58], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: ease,
  });
  const out = interpolate(frame, [durationInFrames - 10, durationInFrames], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const titleSize = title.length > 13 ? 86 : title.length > 8 ? 104 : 122;

  return (
    <AbsoluteFill style={{backgroundColor: colors.canvas, opacity: out}}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 58% 72% at 76% 44%, ${colors.wash}, transparent 72%)`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: 112,
          top: 180,
          width: 760,
          fontFamily: FONT_SANS,
          color: colors.muted,
          fontSize: 19,
          letterSpacing: '0.3em',
          textTransform: 'uppercase',
          opacity: artIn * 0.9,
        }}
      >
        An illustrated story
      </div>
      <div
        style={{
          position: 'absolute',
          left: 112,
          top: 300,
          width: 820,
          opacity: titleIn,
          transform: `translateY(${(1 - titleIn) * 26}px)`,
        }}
      >
        <div
          style={{
            fontFamily: FONT_SERIF,
            color: colors.ink,
            fontSize: titleSize,
            lineHeight: 1.18,
            letterSpacing: '0.015em',
          }}
        >
          {title}
        </div>
        <div
          style={{
            width: line * 190,
            height: 7,
            borderRadius: 999,
            backgroundColor: colors.accent,
            marginTop: 36,
          }}
        />
        {subtitle ? (
          <div
            style={{
              marginTop: 25,
              color: colors.muted,
              fontFamily: FONT_SANS,
              fontSize: 27,
              letterSpacing: '0.08em',
            }}
          >
            {subtitle}
          </div>
        ) : null}
      </div>

      <div
        style={{
          position: 'absolute',
          right: 112,
          top: 122,
          width: 780,
          height: 820,
          transform: `translateX(${(1 - artIn) * 110}px) scale(${0.94 + artIn * 0.06})`,
          opacity: artIn,
        }}
      >
        <div
          style={{
            position: 'absolute',
            left: 74,
            top: 40,
            width: 620,
            height: 620,
            borderRadius: '50%',
            backgroundColor: colors.wash,
          }}
        />
        <div
          style={{
            position: 'absolute',
            left: 260,
            top: 122,
            width: 392,
            height: 520,
            borderRadius: 18,
            backgroundColor: colors.secondary,
            boxShadow: '0 28px 70px rgba(23, 28, 31, 0.18)',
          }}
        />
        <div
          style={{
            position: 'absolute',
            left: 84,
            top: 310,
            width: 380,
            height: 312,
            borderRadius: 24,
            backgroundColor: colors.accent,
          }}
        />
        <div
          style={{
            position: 'absolute',
            left: 156,
            top: 224,
            width: 190,
            height: 190,
            borderRadius: '50%',
            border: `4px solid ${colors.ink}`,
            opacity: 0.8,
          }}
        />
        <svg
          viewBox="0 0 780 820"
          style={{position: 'absolute', inset: 0}}
          fill="none"
        >
          <path
            d="M 64 704 C 220 638, 328 756, 470 660 S 700 612, 742 678"
            stroke={colors.ink}
            strokeWidth="3"
            strokeDasharray="7 13"
            opacity="0.5"
          />
          <path
            d="M 96 120 H 260 M 96 144 H 202"
            stroke={colors.muted}
            strokeWidth="2"
            opacity="0.45"
          />
        </svg>
      </div>

      <div
        style={{
          position: 'absolute',
          left: 112,
          bottom: 92,
          display: 'flex',
          gap: 10,
          opacity: artIn,
        }}
      >
        {[colors.accent, colors.secondary, colors.wash].map((color) => (
          <div
            key={color}
            style={{
              width: 54,
              height: 8,
              borderRadius: 999,
              backgroundColor: color,
            }}
          />
        ))}
      </div>
    </AbsoluteFill>
  );
};
