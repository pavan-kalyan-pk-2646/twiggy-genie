import { useCallback, useState } from 'react'
import type { Intro } from '../../intro/useIntro'
import HeroScene from '../../three/HeroScene'
import Stage from '../../three/Stage'

/** The film itself. It is downloaded and drawn only after a visitor asks for it, and taken down completely when it ends. */
export default function Film({ intro }: { intro: Intro }) {
  const [built, setBuilt] = useState(false), { onReady } = intro, ready = useCallback(() => { setBuilt(true); onReady() }, [onReady])
  return (
    <Stage poster={null} camera={[0, 0, 12]} fov={36} shadows wait={!built} onUnavailable={intro.unavailable}>
      <HeroScene play hold={intro.stage !== 'film'} skip={0} take={0} onPhase={intro.onPhase} onReady={ready} />
    </Stage>
  )
}
