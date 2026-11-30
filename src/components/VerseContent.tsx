import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame} from 'remotion';
import {FONT_SERIF, theme} from '../theme';

const calmOut = Easing.bezier(0.22, 1, 0.36, 1);

/** 淡入 + 轻微上浮 */
const useFadeUp = (start: number, dur: number, rise: number) => {
  const frame = useCurrentFrame();
  const p = interpolate(frame, [start, start + dur], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: calmOut,
  });
  return {
    opacity: p,
    transform: `translateY(${(1 - p) * rise}px)`,
  } as React.CSSProperties;
};

type Props = {
  reference: string;
  text: string;
  durationInFrames: number;
};

export const VerseContent: React.FC<Props> = ({reference, text, durationInFrames}) => {
  const frame = useCurrentFrame();
  const lines = text
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean);

  // 行数越多字号越小，保证不溢出
  const fontSize = lines.length <= 2 ? 104 : lines.length === 3 ? 90 : 78;

  // 短场景要把入场压缩，否则字还没出完就切走了
  const s = Math.min(1, Math.max(0.45, durationInFrames / 180));
  const at = (f: number) => Math.round(f * s);

  const refStyle = useFadeUp(at(18), at(34), 16);

  const hairWidth = interpolate(frame, [at(34), at(78)], [0, 150], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: calmOut,
  });

  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center'}}>
      <div style={{width: 1500, textAlign: 'center'}}>
        <div
          style={{
            ...refStyle,
            fontFamily: FONT_SERIF,
            fontSize: 34,
            lineHeight: 1.2,
            letterSpacing: '0.3em',
            textIndent: '0.3em',
            color: theme.gold,
            // 亮背景上必须靠阴影拉对比
            textShadow: '0 2px 18px rgba(0,0,0,0.85), 0 0 42px rgba(0,0,0,0.55)',
          }}
        >
          {reference}
        </div>

        <div style={{display: 'flex', justifyContent: 'center', margin: '26px 0 50px'}}>
          <div
            style={{
              width: hairWidth,
              height: 1,
              backgroundColor: theme.goldSoft,
              boxShadow: '0 2px 14px rgba(0,0,0,0.8)',
            }}
          />
        </div>

        <div style={{display: 'flex', flexDirection: 'column', gap: 16}}>
          {lines.map((line, i) => (
            <VerseLine
              key={i}
              line={line}
              start={at(62) + i * at(16)}
              dur={at(36)}
              fontSize={fontSize}
            />
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};

const VerseLine: React.FC<{
  line: string;
  start: number;
  dur: number;
  fontSize: number;
}> = ({line, start, dur, fontSize}) => {
  const style = useFadeUp(start, dur, 26);

  return (
    <div
      style={{
        ...style,
        fontFamily: FONT_SERIF,
        fontSize,
        lineHeight: 1.7,
        letterSpacing: '0.07em',
        textIndent: '0.07em',
        backgroundImage: 'linear-gradient(180deg, #FCF9F0 0%, #EADFC9 100%)',
        WebkitBackgroundClip: 'text',
        backgroundClip: 'text',
        color: 'transparent',
        filter:
          'drop-shadow(0 3px 14px rgba(0,0,0,0.9)) drop-shadow(0 8px 40px rgba(0,0,0,0.7))',
      }}
    >
      {line}
    </div>
  );
};
