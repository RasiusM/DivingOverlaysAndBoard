from enum import StrEnum

# Enums for source names and group names to avoid hardcoding strings throughout the codebase

# Top Overlay and Board event info
class EventInfo(StrEnum):
    Info = "EventData"
    Title = "EventTitle"
    DiverNo = "EventDiverNo"
    RoundNo = "EventRoundNo"

# TV Banner Scene (Bottom overlay). Some sources are shared with the board scene.
class TVBannerGrp(StrEnum):
    GroupName = "TVBanner"
    Flag = "Flag"
    Total = "Total"
    Rank = "Position_Rank"
    Diver = "Diver"

class SynchroAwards(StrEnum):
    JudgesGrp11 = "SynchroAwards11"
    JudgesGrp9 = "SynchroAwards9"
    JudgesGrp7 = "SynchroAwards7"
    JudgesGrp5 = "SynchroAwards5"
    JudgeExecPrefix = "JOE"
    JudgeSynchroPrefix = "JOS"

class IndividualAwards(StrEnum):
    JudgesGrp7 = "IndividualAwards7"
    JudgesGrp5 = "IndividualAwards5"
    JudgesGrp3 = "IndividualAwards3"
    JudgePrefix = "JOE"

class DiveInfoGrp(StrEnum):
    GroupName = "DiveInfo"
    Number = "Dive_Number"
    Difficulty = "Dive_Difficulty"
    Board = "Dive_Board"
    Description = "Dive_Description"

class AwardsCommonGrp(StrEnum):
    GroupName = "AwardsCommon"
    Points = "Points"
    Penalty = "Penalty"

# Main Board Scene (scene includes shared sources, source names defined in TVBanner scene enums).
class MainBoardGrp(StrEnum):
    GroupName = "MainBoard"
    Flag1 = "Flag1"
    Flag2 = "Flag2"
    Diver1 = "Diver1"
    Diver2 = "Diver2"
    Rank = "BoardRank"

# most of sources in this group are shared
class DiveInfoBoardGrp(StrEnum):
    GroupName = "DiveInfoBoard"

# most of sources in this group are shared, judge award sources are hardcoded
class JudgeAwardsBoardGrp(StrEnum):
    GroupName = "JudgeAwardsBoard"
    JExecPrefix = "JE"
    JSynchroPrefix = "JS"
    BoardPenalty = "BoardPenalty"

class SynchroLabelsBoardGrp(StrEnum):
    GroupName = "SynchroLabelsBoard"


# Rankings sources
class RankingsSrc(StrEnum):
    LinePrefix = "ListLine "
    BoardLinePrefix = "BoardListLine "
    NamePrefix = "Rnk_Name "
    RankPrefix = "Rnk_Rank "
    TeamPrefix = "Rnk_Team "
    ScorePrefix = "Rnk_Score "
    HeaderMeet = "Rnk_MeetTitle"
    HeaderEvent = "Rnk_EventTitle"
    ScoreBackground = "Rnk_ScoreBackground"


# Start list sources
class StartListSrc(StrEnum):
    LinePrefix = "StartListLine "
    BoardLinePrefix = "BoardStartListLine "
    NamePrefix = "StrtLst_Name "
    PositionPrefix = "StrtLst_Position "
    TeamPrefix = "StrtLst_Team "
    HeaderMeet = "StrtLst_MeetTitle"
    HeaderEvent = "StrtLst_EventTitle"


# Instant Replay
class InstantReplaySrc(StrEnum):
    # Replay video source and filter settings
    RecScene = "Video Source for Replay"
    RecSceneFilter = "BO: Replay Video Source"
    RecSceneFilterPathSetting = "path"
    ReplayMediaSrc = "PlayLatestRecording"
    ReplayMediaSrcFilter = "Set Latest from dir"
    ReplayMediaSrcFilterPathSetting = "dir"
    # Not exactly Instant Replay - source below is used for "Highlights" video
    PlayRepeatsSrc = "Play Repeats"


# Status control sources
class EventABGrp(StrEnum):
    AActive = "EventAB_Background_A_Active"
    BActive = "EventAB_Background_B_Active"

class CountdownSrc(StrEnum):
    MeetTitle = "Countdown_MeetTitle"
    EventTitle = "Countdown_EventTitle"


class EventInfoGrp(StrEnum):
    MeetTitle = "Status_MeetTitle"
    EventTitle = "Status_EventTitle"
    StartTime = "StartTime"
    EndTime = "EndTime"
    EventCompleted = "Event_Completed"
    EventType = "Event_Type"
    NoOfJudges = "No_Of_Judges"

class DisableOvrlGrp(StrEnum):
    Status = "DisableOvrl_Status"
    Disabled = "DisableOvrl_Background_Disabled"

class AutoHideGrp(StrEnum):
    Status = "AutoHide_Status"
    Disabled = "AutoHide_Background_Disabled"
class TopOvrlPosGrp(StrEnum):
    Left = "TopOvrlPos_Left"
    Right = "TopOvrlPos_Right"

class TopOverlayGrp(StrEnum):
    Left = "TopLeft"
    Right = "TopRight"
