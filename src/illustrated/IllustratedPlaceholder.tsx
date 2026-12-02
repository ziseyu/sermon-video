import React from 'react';
import {AbsoluteFill} from 'remotion';
import {getIllustratedPalette} from './palette';

const noise = (seed: number, offset: number) => {
  const value = Math.sin(seed * 78.233 + offset * 12.9898) * 43758.5453;
  return value - Math.floor(value);
};

export const IllustratedPlaceholder: React.FC<{
  seed: number;
  accent: string;
  palette?: string;
}> = ({seed, accent, palette}) => {
  const colors = getIllustratedPalette(palette);
  const sunX = 220 + noise(seed, 1) * 650;
  const sunY = 120 + noise(seed, 2) * 130;
  const hill = 380 + noise(seed, 3) * 80;
  return (
    <AbsoluteFill style={{backgroundColor: colors.wash}}>
      <svg
        viewBox="0 0 1120 760"
        preserveAspectRatio="xMidYMid slice"
        style={{width: '100%', height: '100%'}}
      >
        <rect width="1120" height="760" fill={colors.paper} />
        <circle cx={sunX} cy={sunY} r={72} fill={accent} opacity={0.86} />
        <path
          d={`M 0 ${hill + 125} C 170 ${hill - 20}, 310 ${hill + 75}, 455 ${hill + 4} S 720 ${hill - 65}, 870 ${hill + 4} S 1040 ${hill + 60}, 1120 ${hill + 18} L 1120 760 L 0 760 Z`}
          fill={colors.secondary}
          opacity={0.9}
        />
        <path
          d={`M 0 ${hill + 205} C 185 ${hill + 96}, 330 ${hill + 195}, 500 ${hill + 124} S 760 ${hill + 86}, 920 ${hill + 144} S 1060 ${hill + 202}, 1120 ${hill + 166} L 1120 760 L 0 760 Z`}
          fill={colors.ink}
          opacity={0.72}
        />
        <rect
          x={690 + noise(seed, 4) * 90}
          y={hill - 95}
          width="120"
          height="150"
          rx="3"
          fill={colors.paper}
        />
        <path
          d={`M ${680 + noise(seed, 4) * 90} ${hill - 95} L ${750 + noise(seed, 4) * 90} ${hill - 165} L ${820 + noise(seed, 4) * 90} ${hill - 95} Z`}
          fill={accent}
        />
        <rect
          x={744 + noise(seed, 4) * 90}
          y={hill - 32}
          width="34"
          height="87"
          fill={colors.secondary}
          opacity={0.8}
        />
        <path
          d={`M ${120 + noise(seed, 5) * 80} 680 C 390 590, 770 650, 1010 520`}
          fill="none"
          stroke={colors.secondary}
          strokeWidth="4"
          strokeDasharray="6 15"
          opacity={0.55}
        />
        <g fill="none" stroke={colors.ink} strokeWidth="2" opacity={0.25}>
          <path d="M 40 110 H 340" />
          <path d="M 40 132 H 260" />
          <path d="M 905 80 H 1060" />
        </g>
      </svg>
    </AbsoluteFill>
  );
};
