import { Composition } from "remotion";
import { TOTAL_DURATION_FRAMES, XavoPitchComposition } from "./Composition";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="XavoPitch"
      component={XavoPitchComposition}
      durationInFrames={TOTAL_DURATION_FRAMES}
      fps={30}
      width={1920}
      height={1080}
    />
  );
};
