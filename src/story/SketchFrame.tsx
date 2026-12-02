import React from 'react';
import {Easing, interpolate, useCurrentFrame} from 'remotion';

const PATHS = [
  'M 2.4 3.5 C 23 2.2 47 3.9 64 2.7 C 80 1.8 92 2.9 97.4 3.1 L 97.9 22 C 98.2 43 97.7 68 97.4 96.6 L 79 97.4 C 57 96.7 31 97.8 3.2 96.9 L 2.7 74 C 2.1 51 2.8 26 2.4 3.5',
  'M 3.1 3.1 C 27 3.8 53 2.4 78 3.2 C 87 3.6 94 2.4 97.2 3.8 C 96.9 28 97.6 52 96.9 75 C 97.2 82 97.8 91 96.8 97.2 C 73 96.5 49 97.5 24 96.6 C 17 97.1 8 96.7 3.2 96.8 C 3.8 71 2.8 45 3.4 22 C 2.9 16 3.3 8 3.1 3.1',
];

export const SketchFrame: React.FC<{seed?: number}> = ({seed = 0}) => {
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [0, 42], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.bezier(0.22, 1, 0.36, 1),
  });
  const path = PATHS[Math.abs(seed) % PATHS.length];

  return (
    <svg
      viewBox="0 0 100 100"
      preserveAspectRatio="none"
      style={{
        position: 'absolute',
        inset: -9,
        width: 'calc(100% + 18px)',
        height: 'calc(100% + 18px)',
        pointerEvents: 'none',
        overflow: 'visible',
      }}
    >
      <path
        d={path}
        fill="none"
        stroke="#574637"
        strokeWidth={0.46}
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeDasharray="390 390"
        strokeDashoffset={(1 - progress) * 390}
        opacity={0.72}
      />
      <path
        d={path}
        fill="none"
        stroke="#846a50"
        strokeWidth={0.2}
        strokeLinecap="round"
        strokeLinejoin="round"
        transform="translate(0.28 0.22)"
        strokeDasharray="390 390"
        strokeDashoffset={(1 - progress) * 390}
        opacity={0.34}
      />
    </svg>
  );
};
