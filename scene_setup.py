import typing

from enums import (
    AutoHideGrp, AwardsCommonGrp, CountdownSrc, DiveInfoBoardGrp, DiveInfoGrp,
    DisableOvrlGrp, EventABGrp, EventInfo, EventInfoGrp, IndividualAwards,
    InstantReplaySrc, JudgeAwardsBoardGrp, MainBoardGrp, RankingsSrc, StartListSrc,
    SynchroAwards, SynchroLabelsBoardGrp, TopOverlayGrp, TopOvrlPosGrp, TVBannerGrp,
)
from obs_utils import get_scene
from rankings import RANKINGS_MAX_LINES

if typing.TYPE_CHECKING:
    import _obspython as obs
else:
    import obspython as obs


PROJECTOR = "ProjectorScreen Composite"
ACTIVE_VIDEO = "Active Video Source"
REPLAY_VIDEO = "Video Source for Replay"
INSTANT_REPLAY = "Instant Replay Scene"
CAMERA_SCENES = ("Camera1", "Camera2", "Camera3")
VIDEO_CAPTURE_TYPES = frozenset({"dshow_input", "av_capture_input", "v4l2_input"})
REQUIRED_PLUGINS = (
    ("Gradient Source", "gradient-source"),
    ("Move Transition", "move-transition"),
    ("Source Dock", "source-dock"),
    ("Advanced Scene Switcher", "advanced-scene-switcher"),
    ("Directory Watch Media", "dir-watch-media"),
    ("Branch Output", "osi-branch-output"),
)

# The shipped LiveStream scenes need different overlays, but all include the projector.
LIVESTREAM_SUBSCENES = {
    "LiveStream": (ACTIVE_VIDEO, INSTANT_REPLAY, "OverlayEvent"),
    "LiveStream - Camera Feed": (ACTIVE_VIDEO,),
    "LiveStream - Clean": (ACTIVE_VIDEO,),
    "LiveStream - Highlights": ("Highlights",),
    "LiveStream - Judges": (ACTIVE_VIDEO,),
    "LiveStream - Rankings": (ACTIVE_VIDEO, "OverlayRankings"),
    "LiveStream - Training": (ACTIVE_VIDEO,),
    "LiveStream - Waiting for Event - Countdown": (ACTIVE_VIDEO, "OverlayCountdown"),
    "LiveStream - Waiting for Event - Schedule": (ACTIVE_VIDEO, "OverlaySchedule"),
    "LiveStream - Waiting for Event - Start List": (ACTIVE_VIDEO, "OverlayStartList"),
}
PROJECTOR_SUBSCENES = (
    "BoardJudges", "BoardHighlights", "BoardTraining", "BoardCameraFeed",
    "BoardRankings", "BoardEvent", "BoardStartList", "BoardSchedule", "BoardCountdown",
    INSTANT_REPLAY,
)

REQUIRED_GROUPS = {
    "OverlayEvent": (
        TVBannerGrp.GroupName, DiveInfoGrp.GroupName, AwardsCommonGrp.GroupName,
        TopOverlayGrp.Left, TopOverlayGrp.Right,
        IndividualAwards.JudgesGrp7, IndividualAwards.JudgesGrp5, IndividualAwards.JudgesGrp3,
        SynchroAwards.JudgesGrp11, SynchroAwards.JudgesGrp9,
        SynchroAwards.JudgesGrp7, SynchroAwards.JudgesGrp5,
    ),
    "BoardEvent": (
        MainBoardGrp.GroupName, DiveInfoBoardGrp.GroupName,
        JudgeAwardsBoardGrp.GroupName, SynchroLabelsBoardGrp.GroupName,
    ),
    "OverlayRankings": tuple(f"{RankingsSrc.LinePrefix}{i}" for i in range(1, RANKINGS_MAX_LINES + 1)),
    "BoardRankings": tuple(f"{RankingsSrc.BoardLinePrefix}{i}" for i in range(1, RANKINGS_MAX_LINES + 1)),
    "OverlayStartList": tuple(f"{StartListSrc.LinePrefix}{i}" for i in range(1, RANKINGS_MAX_LINES + 1)),
    "BoardStartList": tuple(f"{StartListSrc.BoardLinePrefix}{i}" for i in range(1, RANKINGS_MAX_LINES + 1)),
}

_ENUM_CLASSES = (
    AutoHideGrp, AwardsCommonGrp, CountdownSrc, DiveInfoBoardGrp, DiveInfoGrp,
    DisableOvrlGrp, EventABGrp, EventInfo, EventInfoGrp, IndividualAwards,
    InstantReplaySrc, JudgeAwardsBoardGrp, MainBoardGrp, RankingsSrc, StartListSrc,
    SynchroAwards, SynchroLabelsBoardGrp, TopOverlayGrp, TopOvrlPosGrp, TVBannerGrp,
)
_NUMBERED_SOURCES = (
    (IndividualAwards.JudgePrefix, 7), (SynchroAwards.JudgeExecPrefix, 7),
    (SynchroAwards.JudgeSynchroPrefix, 5), (JudgeAwardsBoardGrp.JExecPrefix, 7),
    (JudgeAwardsBoardGrp.JSynchroPrefix, 5),
    (RankingsSrc.NamePrefix, RANKINGS_MAX_LINES), (RankingsSrc.RankPrefix, RANKINGS_MAX_LINES),
    (RankingsSrc.TeamPrefix, RANKINGS_MAX_LINES), (RankingsSrc.ScorePrefix, RANKINGS_MAX_LINES),
    (StartListSrc.NamePrefix, RANKINGS_MAX_LINES), (StartListSrc.PositionPrefix, RANKINGS_MAX_LINES),
    (StartListSrc.TeamPrefix, RANKINGS_MAX_LINES),
)
_NON_SOURCE_VALUES = {
    InstantReplaySrc.RecSceneFilter, InstantReplaySrc.RecSceneFilterPathSetting,
    InstantReplaySrc.ReplayMediaSrcFilter, InstantReplaySrc.ReplayMediaSrcFilterPathSetting,
    RankingsSrc.LinePrefix, RankingsSrc.BoardLinePrefix,
    StartListSrc.LinePrefix, StartListSrc.BoardLinePrefix,
    *(prefix for prefix, _ in _NUMBERED_SOURCES),
    *(name for groups in REQUIRED_GROUPS.values() for name in groups),
}
REQUIRED_SOURCES = frozenset(
    str(member) for enum_class in _ENUM_CLASSES for member in enum_class
    if member not in _NON_SOURCE_VALUES
) | frozenset(
    f"{prefix}{index}" for prefix, count in _NUMBERED_SOURCES for index in range(1, count + 1)
)


class SceneItem(typing.NamedTuple):
    name: str
    source_type: str
    visible: bool


def _collect_items(items, parent_visible: bool = True) -> list[SceneItem]:
    if items is None:
        return []
    result = []
    try:
        for item in items:
            visible = parent_visible and obs.obs_sceneitem_visible(item)
            if obs.obs_sceneitem_is_group(item):
                result.extend(_collect_items(obs.obs_sceneitem_group_enum_items(item), visible))
            else:
                source = obs.obs_sceneitem_get_source(item)
                result.append(SceneItem(obs.obs_source_get_name(source),
                                        obs.obs_source_get_unversioned_id(source), visible))
    finally:
        obs.sceneitem_list_release(items)
    return result


def _read_scene(name: str) -> typing.Optional[list[SceneItem]]:
    scene, source = get_scene(name)
    if source is None:
        return None
    try:
        if scene is None:
            return None
        return _collect_items(obs.obs_scene_enum_items(scene))
    finally:
        obs.obs_source_release(source)


def _read_groups(name: str) -> typing.Optional[set[str]]:
    scene, source = get_scene(name)
    if source is None:
        return None
    try:
        if scene is None:
            return None
        items = obs.obs_scene_enum_items(scene)
        if items is None:
            return set()
        try:
            return {
                obs.obs_source_get_name(obs.obs_sceneitem_get_source(item))
                for item in items if obs.obs_sceneitem_is_group(item)
            }
        finally:
            obs.sceneitem_list_release(items)
    finally:
        obs.obs_source_release(source)


def setup_warnings() -> list[str]:
    warnings = []

    for name, module in REQUIRED_PLUGINS:
        if not (obs.obs_get_module(module) or obs.obs_get_module("lib" + module)):
            warnings.append(f"Required plugin '{name}' is not loaded. Install or enable it, "
                            "then restart OBS. See the OBS log if it still does not load.")

    missing_sources = []
    for name in sorted(REQUIRED_SOURCES):
        source = obs.obs_get_source_by_name(name)
        if source is None:
            missing_sources.append(name)
        else:
            obs.obs_source_release(source)
    if missing_sources:
        warnings.append(f"Required sources are missing: {', '.join(missing_sources)}.")

    for scene, required in REQUIRED_GROUPS.items():
        groups = _read_groups(scene)
        if groups is None:
            warnings.append(f"Scene '{scene}' is missing or is not a scene; "
                            "its required groups could not be checked.")
            continue
        missing = [name for name in required if name not in groups]
        if missing:
            warnings.append(f"'{scene}': Required groups are missing: {', '.join(missing)}.")

    for name, allowed in LIVESTREAM_SUBSCENES.items():
        items = _read_scene(name)
        if items is None:
            warnings.append(f"Scene '{name}' is missing.")
            continue
        subscenes = {item.name for item in items if item.source_type == "scene"}
        if PROJECTOR not in subscenes:
            warnings.append(f"'{name}': Add '{PROJECTOR}' off-screen to trigger redraws of the scoreboard.")
        for item in items:
            if item.source_type in VIDEO_CAPTURE_TYPES:
                warnings.append(f"'{name}': Move Video Capture Device '{item.name}' to Camera1, Camera2, or Camera3.")
            elif item.source_type == "scene" and item.name not in allowed and item.name != PROJECTOR:
                warnings.append(f"'{name}': '{item.name}' is not a preset subscene for this scene.")
            if item.name == ACTIVE_VIDEO and not item.visible:
                warnings.append(f"'{name}': Make '{ACTIVE_VIDEO}' visible.")

    items = _read_scene(PROJECTOR)
    if items is None:
        warnings.append(f"Scene '{PROJECTOR}' is missing.")
    else:
        subscenes = {item.name for item in items if item.source_type == "scene"}
        missing = [name for name in PROJECTOR_SUBSCENES if name not in subscenes]
        if missing:
            warnings.append(f"'{PROJECTOR}': Add the missing preset subscenes: {', '.join(missing)}.")

    for name in (ACTIVE_VIDEO, REPLAY_VIDEO, INSTANT_REPLAY):
        items = _read_scene(name)
        if items is None:
            warnings.append(f"Scene '{name}' is missing.")
        elif not any(item.visible for item in items):
            warnings.append(f"'{name}': Make at least one source visible.")

    if not any(item.visible and item.source_type in VIDEO_CAPTURE_TYPES
               for name in CAMERA_SCENES for item in (_read_scene(name) or ())):
        warnings.append("Camera feed is not set up. Add or make a Video Capture Device visible "
                        "in Camera1, Camera2, or Camera3.")
    return warnings
