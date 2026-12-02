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
import {PaperBackground} from './PaperBackground';
import {PlaceholderSketch} from './PlaceholderSketch';
import {SketchFrame} from './SketchFrame';
import type {StorySceneProps} from './types';

const easeOut = Easing.bezier(0.22, 1, 0.36, 1);

export const StoryScene: React.FC<
  StorySceneProps & {
    index: number;
    paperTone?: 'cream' | 'white' | 'kraft';
  }
> = ({caption, durationInFrames, image, index, paperTone}) => {
  const frame = useCurrentFrame();
  const fadeIn = interpolate(frame, [0, 11], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const fadeOut = interpolate(
    frame,
    [Math.max(0, durationInFrames - 12), durationInFrames],
    [1, 0],
    {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    }
  );
  const opacity = fadeIn * fadeOut;
  const reveal = interpolate(frame, [7, 43], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: easeOut,
  });
  const drift = interpolate(frame, [0, durationInFrames], [1.035, 1.105], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const cardIn = interpolate(frame, [23, 48], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: easeOut,
  });
  const captionSize =
    caption.length <= 26 ? 58 : caption.length <= 46 ? 51 : caption.length <= 72 ? 44 : 38;
  const tilt = -0.42 + Math.sin((frame + index * 12) / 110) * 0.09;

  return (
    <AbsoluteFill style={{opacity}}>
      <PaperBackground tone={paperTone} seed={index + 7} />

      <div
        style={{
          position: 'absolute',
          left: 184,
          top: 78,
          width: 1552,
          height: 824,
          transform: `rotate(${tilt}deg) translateY(${(1 - reveal) * 10}px)`,
        }}
      >
        <SketchFrame seed={index} />
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundColor: '#f8f0dd',
            boxShadow:
              '0 20px 55px rgba(62, 43, 23, 0.22), 0 3px 10px rgba(62, 43, 23, 0.16), inset 0 0 0 1px rgba(91, 70, 43, 0.18)',
          }}
        >
          <div
            style={{
              position: 'absolute',
              inset: 18,
              overflow: 'hidden',
              backgroundColor: '#d8c8aa',
              clipPath: `inset(0 ${Math.max(0, 100 - reveal * 100).toFixed(2)}% 0 0)`,
            }}
          >
            {image ? (
              <Img
                src={staticFile(image)}
                style={{
                  width: '100%',
                  height: '100%',
                  objectFit: 'cover',
                  transform: `scale(${drift}) translateX(${(index % 2 ? 1 : -1) * reveal * 0.35}%)`,
                  filter: 'saturate(0.9) contrast(1.03) brightness(1.01)',
                }}
              />
            ) : (
              <PlaceholderSketch seed={index + 2} />
            )}
            <AbsoluteFill
              style={{
                background:
                  'linear-gradient(180deg, rgba(37,27,15,0.02) 0%, transparent 47%, rgba(37,27,15,0.18) 100%)',
              }}
            />
          </div>
        </div>
      </div>

      <div
        style={{
          position: 'absolute',
          left: 116,
          bottom: 48,
          width: 1290,
          minHeight: 120,
          padding: '23px 38px 21px 32px',
          backgroundColor: 'rgba(247, 239, 221, 0.95)',
          border: '1px solid rgba(83, 64, 42, 0.28)',
          boxShadow: '0 12px 34px rgba(50, 35, 18, 0.25)',
          transform: `rotate(-0.17deg) translateY(${(1 - cardIn) * 20}px)`,
          opacity: cardIn,
          display: 'grid',
          gridTemplateColumns: '86px 1fr',
          gap: 24,
          alignItems: 'center',
        }}
      >
        <div
          style={{
            fontFamily: FONT_SANS,
            color: '#856b4b',
            fontSize: 17,
            letterSpacing: '0.08em',
            textAlign: 'center',
            borderRight: '1px solid rgba(83, 64, 42, 0.22)',
            paddingRight: 18,
          }}
        >
          <div style={{fontSize: 30, color: '#594730', marginBottom: 3}}>
            {String(index + 1).padStart(2, '0')}
          </div>
          SCENE
        </div>
        <div
          style={{
            fontFamily: FONT_SERIF,
            color: '#33291d',
            fontSize: captionSize,
            lineHeight: 1.42,
            letterSpacing: '0.035em',
            textWrap: 'balance',
          } as React.CSSProperties}
        >
          {caption}
        </div>
      </div>

      <div
        style={{
          position: 'absolute',
          right: 70,
          top: 54,
          fontFamily: FONT_SANS,
          fontSize: 15,
          color: '#78654c',
          letterSpacing: '0.2em',
          opacity: 0.72,
        }}
      >
        {String(index + 1).padStart(2, '0')} / HAND-DRAWN
      </div>
    </AbsoluteFill>
  );
};
