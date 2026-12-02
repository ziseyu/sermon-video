import React from 'react';
import {
  AbsoluteFill,
  Easing,
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
} from 'remotion';
import {FONT_SANS, FONT_SERIF} from '../theme';
import {IllustratedPlaceholder} from './IllustratedPlaceholder';
import {getIllustratedPalette} from './palette';
import type {IllustratedSceneProps} from './types';

const ease = Easing.bezier(0.22, 1, 0.36, 1);

const motionStyle = (
  motion: IllustratedSceneProps['motion'],
  progress: number
): React.CSSProperties => {
  if (motion === 'pan-left') {
    return {
      transform: `scale(1.09) translateX(${interpolate(progress, [0, 1], [2.8, -2.8])}%)`,
    };
  }
  if (motion === 'pan-right') {
    return {
      transform: `scale(1.09) translateX(${interpolate(progress, [0, 1], [-2.8, 2.8])}%)`,
    };
  }
  if (motion === 'tilt-up') {
    return {
      transform: `scale(1.09) translateY(${interpolate(progress, [0, 1], [2.4, -1.8])}%)`,
    };
  }
  if (motion === 'float') {
    return {
      transform: `scale(${interpolate(progress, [0, 1], [1.045, 1.075])}) translate(${Math.sin(progress * Math.PI * 2) * 0.8}%, ${Math.cos(progress * Math.PI * 2) * 0.6}%)`,
    };
  }
  return {
    transform: `scale(${interpolate(progress, [0, 1], [1.02, 1.11])})`,
  };
};

export const IllustratedScene: React.FC<
  IllustratedSceneProps & {
    index: number;
    totalScenes: number;
    startFrame: number;
    totalFrames: number;
    palette?: string;
  }
> = ({
  kicker,
  headline,
  body,
  durationInFrames,
  motion,
  accent,
  image,
  index,
  totalScenes,
  startFrame,
  totalFrames,
  palette,
}) => {
  const frame = useCurrentFrame();
  const colors = getIllustratedPalette(palette);
  const fadeIn = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const fadeOut = interpolate(
    frame,
    [Math.max(0, durationInFrames - 10), durationInFrames],
    [1, 0],
    {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    }
  );
  const heroIn = interpolate(frame, [0, 30], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: ease,
  });
  const textIn = interpolate(frame, [10, 40], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: ease,
  });
  const lineIn = interpolate(frame, [24, 48], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: ease,
  });
  const progress = frame / Math.max(1, durationInFrames - 1);
  const overall = Math.max(
    0,
    Math.min(1, (startFrame + frame) / Math.max(1, totalFrames))
  );
  const sweep = interpolate(frame, [24, 100], [-130, 145], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const headlineSize =
    headline.length <= 11 ? 76 : headline.length <= 18 ? 66 : headline.length <= 26 ? 57 : 50;

  return (
    <AbsoluteFill style={{backgroundColor: colors.canvas, opacity: fadeIn * fadeOut}}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 68% 74% at 84% 34%, ${colors.wash} 0%, transparent 68%)`,
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage: `
            repeating-linear-gradient(90deg, rgba(42, 48, 51, 0.018) 0 1px, transparent 1px 36px),
            repeating-linear-gradient(0deg, rgba(42, 48, 51, 0.014) 0 1px, transparent 1px 36px)
          `,
        }}
      />

      <div
        style={{
          position: 'absolute',
          left: 718,
          top: 148,
          width: 1124,
          height: 754,
          borderRadius: 30,
          backgroundColor: accent,
          opacity: 0.2 * heroIn,
          transform: `translate(${(1 - heroIn) * 36}px, ${(1 - heroIn) * 28}px)`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: 688,
          top: 112,
          width: 1124,
          height: 754,
          borderRadius: 28,
          overflow: 'hidden',
          backgroundColor: colors.paper,
          boxShadow: '0 26px 70px rgba(34, 38, 40, 0.16), 0 3px 8px rgba(34, 38, 40, 0.08)',
          opacity: heroIn,
          transform: `translateX(${(1 - heroIn) * 62}px) scale(${0.965 + heroIn * 0.035})`,
        }}
      >
        <div
          style={{
            position: 'absolute',
            inset: 0,
            overflow: 'hidden',
            ...motionStyle(motion, progress),
          }}
        >
          {image ? (
            <Img
              src={staticFile(image)}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                filter: 'saturate(1.02) contrast(1.015)',
              }}
            />
          ) : (
            <IllustratedPlaceholder seed={index + 3} accent={accent} palette={palette} />
          )}
        </div>
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundColor: colors.secondary,
            opacity: 0.045,
            mixBlendMode: 'multiply',
          }}
        />
        <div
          style={{
            position: 'absolute',
            top: -180,
            bottom: -180,
            left: `${sweep}%`,
            width: 260,
            background:
              'linear-gradient(90deg, transparent, rgba(255,255,255,0.36), transparent)',
            transform: 'rotate(11deg)',
            opacity: 0.45,
          }}
        />
      </div>

      <div
        style={{
          position: 'absolute',
          left: 654,
          top: 148,
          width: 2,
          height: 720,
          backgroundColor: colors.ink,
          opacity: 0.16 * textIn,
        }}
      />

      <div
        style={{
          position: 'absolute',
          left: 92,
          top: 148,
          width: 526,
          opacity: textIn,
          transform: `translateY(${(1 - textIn) * 18}px)`,
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            color: colors.accent,
            fontFamily: FONT_SANS,
            fontSize: 17,
            fontWeight: 700,
            letterSpacing: '0.22em',
          }}
        >
          <span
            style={{
              width: 28,
              height: 4,
              borderRadius: 999,
              backgroundColor: colors.accent,
            }}
          />
          {kicker}
        </div>

        <div style={{height: 168, marginTop: 30, overflow: 'hidden'}}>
          <div
            style={{
              fontFamily: FONT_SERIF,
              color: colors.ink,
              fontSize: headlineSize,
              lineHeight: 1.17,
              letterSpacing: '-0.012em',
              fontWeight: 600,
              transform: `translateY(${(1 - textIn) * 88}px)`,
            }}
          >
            {headline}
          </div>
        </div>

        <div
          style={{
            width: lineIn * 96,
            height: 6,
            borderRadius: 999,
            backgroundColor: accent,
            marginTop: 12,
            marginBottom: 24,
          }}
        />

        <div
          style={{
            fontFamily: FONT_SANS,
            color: colors.muted,
            fontSize: 27,
            lineHeight: 1.72,
            letterSpacing: '0.015em',
            opacity: Math.max(0, textIn - 0.22) / 0.78,
            transform: `translateY(${(1 - textIn) * 20}px)`,
          }}
        >
          {body}
        </div>
      </div>

      <div
        style={{
          position: 'absolute',
          left: 92,
          bottom: 58,
          display: 'flex',
          gap: 18,
          alignItems: 'center',
          fontFamily: FONT_SANS,
          color: colors.muted,
          fontSize: 14,
          letterSpacing: '0.15em',
          opacity: 0.72,
        }}
      >
        <span style={{color: colors.ink}}>
          {String(index + 1).padStart(2, '0')}
        </span>
        <span>/</span>
        <span>{String(totalScenes).padStart(2, '0')}</span>
        <span style={{width: 32, height: 1, backgroundColor: colors.muted}} />
        <span>CLEAN MOTION</span>
      </div>

      <div
        style={{
          position: 'absolute',
          right: 92,
          bottom: 58,
          display: 'flex',
          gap: 8,
        }}
      >
        {[colors.accent, colors.secondary, colors.wash].map((color) => (
          <span
            key={color}
            style={{
              width: 34,
              height: 7,
              borderRadius: 999,
              backgroundColor: color,
              opacity: 0.9,
            }}
          />
        ))}
      </div>

      <div
        style={{
          position: 'absolute',
          left: 92,
          right: 92,
          bottom: 32,
          height: 2,
          backgroundColor: `${colors.ink}1F`,
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            width: `${overall * 100}%`,
            height: '100%',
            backgroundColor: accent,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
