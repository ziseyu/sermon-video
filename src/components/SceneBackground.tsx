import React from 'react';
import {
  AbsoluteFill,
  Img,
  OffthreadVideo,
  Video,
  interpolate,
  staticFile,
  useCurrentFrame,
} from 'remotion';
import {Background} from '../types';
import {theme} from '../theme';
import {AmbientBackground} from './AmbientBackground';

/** 压暗遮罩：保证任何素材上的文字都读得清 */
const Scrim: React.FC = () => (
  <>
    <AbsoluteFill
      style={{
        background:
          'linear-gradient(180deg, rgba(4,3,2,0.44) 0%, rgba(4,3,2,0.10) 24%, rgba(4,3,2,0.18) 70%, rgba(4,3,2,0.58) 100%)',
      }}
    />
    <AbsoluteFill
      style={{
        background:
          'radial-gradient(ellipse 82% 72% at 50% 50%, rgba(4,3,2,0.05) 30%, rgba(4,3,2,0.55) 100%)',
      }}
    />
    {/* 暖色调色，统一素材的色温 */}
    <AbsoluteFill style={{backgroundColor: 'rgba(42, 26, 12, 0.08)'}} />
  </>
);

type Props = {
  background?: Background;
  /** 显式传入，避免依赖 useVideoConfig 在 Sequence 中的行为 */
  durationInFrames: number;
  renderer?: 'video' | 'offthread';
};

export const SceneBackground: React.FC<Props> = ({
  background,
  durationInFrames,
  renderer = 'video',
}) => {
  const frame = useCurrentFrame();
  const t = frame / Math.max(1, durationInFrames - 1);

  if (!background || background.kind === 'ambient') {
    return <AmbientBackground durationInFrames={durationInFrames} />;
  }

  if (background.kind === 'image') {
    // 缓慢推近 + 横移（Ken Burns），静态图也有呼吸感
    const scale = interpolate(t, [0, 1], [1.04, 1.15]);
    const shiftX = interpolate(t, [0, 1], [-1.4, 1.4]);

    return (
      <AbsoluteFill style={{backgroundColor: theme.bgEdge, overflow: 'hidden'}}>
        <Img
          src={staticFile(background.src)}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            transform: `scale(${scale}) translateX(${shiftX}%)`,
            filter: 'brightness(0.74) saturate(0.96)',
          }}
        />
        <Scrim />
      </AbsoluteFill>
    );
  }

  // 视频素材
  const scale = interpolate(t, [0, 1], [1, 1.05]);
  const videoStyle: React.CSSProperties = {
    width: '100%',
    height: '100%',
    objectFit: 'cover',
    transform: `scale(${scale})`,
    filter: 'brightness(0.74) saturate(0.96)',
  };

  return (
    <AbsoluteFill style={{backgroundColor: theme.bgEdge, overflow: 'hidden'}}>
      {/* 渲染模式必须用 OffthreadVideo：Html5Video(<Video>) 在渲染时会卡在
          delayRender 超时。本机 Studio 预览用 Video 更省内存。 */}
      {renderer === 'offthread' ? (
        <OffthreadVideo src={staticFile(background.src)} muted style={videoStyle} />
      ) : (
        <Video src={staticFile(background.src)} muted loop style={videoStyle} />
      )}
      <Scrim />
    </AbsoluteFill>
  );
};
