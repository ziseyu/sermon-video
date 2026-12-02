import React from 'react';
import {AbsoluteFill} from 'remotion';

const TONES = {
  cream: {
    base: '#eee2c8',
    light: 'rgba(255, 251, 239, 0.75)',
    fiber: 'rgba(91, 70, 43, 0.055)',
    edge: 'rgba(74, 52, 26, 0.18)',
  },
  white: {
    base: '#f4f0e7',
    light: 'rgba(255, 255, 255, 0.8)',
    fiber: 'rgba(59, 53, 43, 0.052)',
    edge: 'rgba(52, 45, 33, 0.16)',
  },
  kraft: {
    base: '#d5bf9a',
    light: 'rgba(244, 225, 190, 0.55)',
    fiber: 'rgba(73, 48, 23, 0.08)',
    edge: 'rgba(62, 37, 15, 0.22)',
  },
} as const;

export const PaperBackground: React.FC<{
  tone?: 'cream' | 'white' | 'kraft';
  seed?: number;
}> = ({tone = 'cream', seed = 0}) => {
  const palette = TONES[tone];
  return (
    <AbsoluteFill style={{backgroundColor: palette.base, overflow: 'hidden'}}>
      <AbsoluteFill
        style={{
          backgroundImage: `
            radial-gradient(ellipse 62% 45% at ${28 + (seed % 7) * 5}% 18%, ${palette.light}, transparent 72%),
            repeating-linear-gradient(0deg, ${palette.fiber} 0px, ${palette.fiber} 1px, transparent 1px, transparent 5px),
            repeating-linear-gradient(91deg, rgba(110, 80, 48, 0.028) 0px, rgba(110, 80, 48, 0.028) 1px, transparent 1px, transparent 7px)
          `,
        }}
      />
      <AbsoluteFill
        style={{
          boxShadow: `inset 0 0 150px ${palette.edge}`,
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage:
            'radial-gradient(circle at 12% 74%, rgba(104, 72, 36, 0.09) 0 1px, transparent 2px), radial-gradient(circle at 74% 22%, rgba(104, 72, 36, 0.075) 0 1px, transparent 2px)',
          backgroundSize: '23px 19px, 31px 27px',
          opacity: 0.7,
        }}
      />
    </AbsoluteFill>
  );
};
