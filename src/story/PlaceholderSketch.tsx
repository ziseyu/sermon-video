import React from 'react';
import {AbsoluteFill} from 'remotion';

const noise = (seed: number, index: number) => {
  const value = Math.sin(seed * 91.7 + index * 37.1) * 43758.5453;
  return value - Math.floor(value);
};

export const PlaceholderSketch: React.FC<{seed: number}> = ({seed}) => {
  const sunX = 160 + noise(seed, 1) * 680;
  const sunY = 86 + noise(seed, 2) * 110;
  const horizon = 300 + noise(seed, 3) * 40;
  const hillA = 400 + noise(seed, 4) * 80;
  const hillB = 420 + noise(seed, 5) * 70;

  return (
    <AbsoluteFill style={{backgroundColor: '#efe4cd'}}>
      <svg
        viewBox="0 0 1000 540"
        preserveAspectRatio="xMidYMid slice"
        style={{width: '100%', height: '100%'}}
      >
        <g
          fill="none"
          stroke="#66523d"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <circle cx={sunX} cy={sunY} r={42} strokeWidth={2.2} opacity={0.55} />
          <circle cx={sunX + 2} cy={sunY - 1} r={47} strokeWidth={0.9} opacity={0.24} />
          <path
            d={`M -30 ${horizon} C 90 ${horizon - 52}, 210 ${horizon + 21}, 335 ${horizon - 9} S 560 ${horizon - 43}, 705 ${horizon + 4} S 910 ${horizon - 36}, 1040 ${horizon + 10}`}
            strokeWidth={2.4}
            opacity={0.57}
          />
          <path
            d={`M -20 ${hillA} C 115 ${hillA - 73}, 230 ${hillA + 8}, 360 ${hillA - 18} S 590 ${hillA - 66}, 750 ${hillA - 5} S 925 ${hillA - 40}, 1030 ${hillA + 5}`}
            strokeWidth={2.8}
            opacity={0.62}
          />
          <path
            d={`M -30 ${hillB} C 105 ${hillB + 30}, 230 ${hillB - 31}, 382 ${hillB + 5} S 625 ${hillB + 45}, 785 ${hillB - 13} S 930 ${hillB + 34}, 1035 ${hillB + 7}`}
            strokeWidth={2.1}
            opacity={0.45}
          />
          <path
            d="M 505 540 C 445 465, 526 414, 466 365 C 431 338, 479 305, 514 287"
            strokeWidth={2.3}
            opacity={0.5}
          />
          <path
            d="M 521 540 C 468 468, 545 421, 487 367 C 458 342, 494 311, 523 292"
            strokeWidth={1.1}
            opacity={0.22}
          />
          <path d="M 98 352 l 0 -58 M 98 319 l -24 -25 M 98 329 l 23 -29" strokeWidth={2.2} />
          <path d="M 886 338 l 0 -47 M 886 313 l -18 -18 M 886 320 l 19 -24" strokeWidth={1.8} opacity={0.7} />
        </g>
        <g stroke="#725c43" strokeWidth={0.9} opacity={0.15}>
          {Array.from({length: 16}).map((_, index) => (
            <path
              key={index}
              d={`M ${80 + index * 58} ${440 + (index % 4) * 14} l 34 -13`}
            />
          ))}
          {Array.from({length: 9}).map((_, index) => (
            <path
              key={`sky-${index}`}
              d={`M ${110 + index * 98} ${100 + (index % 3) * 22} l 46 0`}
            />
          ))}
        </g>
        <text
          x="54"
          y="505"
          fill="#7c6b55"
          fontFamily="serif"
          fontSize="15"
          letterSpacing="4"
          opacity={0.52}
        >
          SKETCH PLACEHOLDER
        </text>
      </svg>
    </AbsoluteFill>
  );
};
