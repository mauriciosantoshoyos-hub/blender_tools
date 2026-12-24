"""Recognize the bones of other rigs, so motion capture can drive ours."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

# Our control, then the names other tools use for that bone, side removed.
KNOWN: Mapping[str, tuple[str, ...]] = {
    "hips": ("hips", "pelvis", "hip"),
    "spine": ("spine", "spine1", "spine01", "abdomen", "lowerback"),
    "chest": ("chest", "spine2", "spine03", "spine3", "upperchest", "thorax"),
    "neck": ("neck", "neck1", "neck01"),
    "head": ("head",),
    "shoulder": ("shoulder", "clavicle", "collar", "collarbone"),
    "upper_arm_fk": ("upperarm", "arm", "uparm", "shldr", "bicep"),
    "forearm_fk": ("forearm", "lowerarm", "lowarm", "elbow"),
    "hand_fk": ("hand", "wrist"),
    "thigh_fk": ("thigh", "upleg", "upperleg", "hipjoint", "femur"),
    "shin_fk": ("shin", "calf", "leg", "lowerleg", "lowleg", "knee"),
    "foot_fk": ("foot", "ankle"),
    "toe_fk": ("toe", "toebase", "ball", "toes"),
}
SIDED = frozenset(name for name in KNOWN if name not in ("hips", "spine", "chest", "neck", "head"))
_SIDE = re.compile(r"(?:^|[._\- ])(left|right|l|r)(?=$|[._\- ])|^(left|right)|(left|right)$", re.IGNORECASE)


def split_side(name: str) -> tuple[str, str]:
    """Return a bone's plain name and its side, whatever style it uses.

    Args:
        name: For example `mixamorig:LeftForeArm`, `forearm.L` or `l_lowerarm`.

    Returns:
        Lowercase letters and digits only, then `.L`, `.R` or empty.
    """
    tail = name.rsplit(":", 1)[-1]
    found = _SIDE.search(tail)
    side = ""
    if found:
        word = next(group for group in found.groups() if group).lower()
        side = ".L" if word.startswith("l") else ".R"
        tail = tail[: found.start()] + " " + tail[found.end() :]
    return re.sub(r"[^a-z0-9]", "", tail.lower()), side


def match_bones(names: Sequence[str]) -> Mapping[str, str]:
    """Pair our controls with another rig's bones.

    Args:
        names: Every bone in the other rig.

    Returns:
        Our control name to their bone name, for each one recognized.
    """
    split = [(split_side(name), name) for name in names]
    pairs: dict[str, str] = {}
    for control, words in KNOWN.items():
        for side in (".L", ".R") if control in SIDED else ("",):
            ranked = [(words.index(plain), name) for (plain, found), name in split if found == side and plain in words]
            if ranked:
                pairs[control + side] = min(ranked)[1]
    return pairs
