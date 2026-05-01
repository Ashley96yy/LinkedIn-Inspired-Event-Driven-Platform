import { useState } from "react";
import type { MemberProfile } from "../types/platform";
import { initialsFromName, memberDisplayName } from "../utils/formatting";

export function MemberAvatar({
  profile,
  name,
  size = "md",
}: {
  profile?: MemberProfile | null;
  name?: string | null;
  size?: "sm" | "md" | "lg";
}) {
  const [imgFailed, setImgFailed] = useState(false);
  const displayName = profile ? memberDisplayName(profile) : name || "LinkedIn Member";
  const sizeClass =
    size === "lg" ? "h-20 w-20 text-2xl" : size === "sm" ? "h-9 w-9 text-sm" : "h-12 w-12 text-base";

  if (profile?.profile_photo_url && !imgFailed) {
    return (
      <img
        alt={displayName}
        className={`${sizeClass} rounded-full border border-linkedin-border object-cover`}
        onError={() => setImgFailed(true)}
        src={profile.profile_photo_url}
      />
    );
  }

  return (
    <span
      aria-label={displayName}
      className={`${sizeClass} grid shrink-0 place-items-center rounded-full bg-linkedin-blue font-black text-white`}
      title={displayName}
    >
      {initialsFromName(displayName)}
    </span>
  );
}
