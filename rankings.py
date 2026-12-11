"""Independent start-list and results displays with shared pagination."""
import typing
from dataclasses import dataclass, replace
from collections.abc import Callable

if typing.TYPE_CHECKING:
    import _obspython as obs
else:
    import obspython as obs

from datatypes import EventDetails, ListTarget, RankingEntry, RankingsUpdate, RankingStatus
from enums import RankingsSrc, StartListSrc
from obs_utils import set_source_string, set_source_visibility, set_color_source_color

RANKINGS_MAX_LINES = 10
rankings_no_lines_per_page = RANKINGS_MAX_LINES
rankings_page_display_duration = 10
show_guests = False


def _ranking_order(entry: RankingEntry):
    # Ranked rows come first, then unranked entries, then explicit finish
    # statuses such as DQ. The latter two groups keep start order.
    if entry.status == RankingStatus.Unranked:
        return 1, entry.start_position
    if entry.status is not None:
        return 2, entry.start_position
    return 0, abs(entry.rank)


@dataclass(frozen=True)
class ListRow:
    values: tuple[str, ...]
    guest: bool = False


class PaginatedList:
    """Keep one list in sync across its livestream and scoreboard scenes.

    Start List and Results each own their data, sources, and timer. Scene
    changes only affect what OBS shows; they do not drive pagination.
    """

    def __init__(
        self, sources: type[StartListSrc] | type[RankingsSrc],
        columns: tuple[str, ...], timer_callback: Callable[[], None], *, results: bool = False,
    ):
        self.sources = sources
        self.columns = columns
        self.results = results
        # Keep the unfiltered feed data so settings changes can restore rows
        # (for example, guests) without waiting for another feed update.
        self.snapshot: RankingsUpdate | None = None
        self.rows: tuple[ListRow, ...] = ()
        self.titles = (" ", " ")
        self.page = 0
        self._shown: dict[int, ListRow] = {}
        self._timer_active = False
        self._timer_callback = timer_callback

    def _set_visible(self, index: int, visible: bool):
        set_source_visibility(f"{self.sources.LinePrefix}{index}", visible)
        set_source_visibility(f"{self.sources.BoardLinePrefix}{index}", visible)

    def _write_titles(self):
        set_source_string(self.sources.HeaderMeet, self.titles[0])
        set_source_string(self.sources.HeaderEvent, self.titles[1])

    def set_titles(self, titles: tuple[str, str]):
        if titles != self.titles:
            self.titles = titles
            self._write_titles()

    def clear(self):
        self.stop()
        self.snapshot = None
        self.rows = ()
        self.titles = (" ", " ")
        self.page = 0
        self._shown.clear()
        self._write_titles()
        for index in range(1, RANKINGS_MAX_LINES + 1):
            self._set_visible(index, False)
            for prefix in self.columns:
                set_source_string(f"{prefix}{index}", " ")

    def _make_row(self, entry: RankingEntry) -> ListRow:
        if self.results:
            rank = str(entry.rank) if entry.rank > 0 else "G" if entry.is_guest else ""
            return ListRow((rank, entry.diver, entry.club_code, entry.points), entry.is_guest)
        return ListRow((str(entry.start_position), entry.diver, entry.club_code))

    def update(self, snapshot: RankingsUpdate, *, refresh: bool = False):
        self.snapshot = snapshot
        entries = [entry for entry in snapshot.entries if show_guests or not entry.is_guest]
        if self.results:
            entries.sort(key=_ranking_order)
        else:
            entries.sort(key=lambda entry: entry.start_position)
        rows = tuple(self._make_row(entry) for entry in entries)
        titles = self.titles if refresh else (snapshot.event.meet_title, snapshot.event.name)
        # Round and score metadata cannot reset a start list whose visible rows
        # have not changed. Compare rows after filtering and formatting.
        if not refresh and (rows, titles) == (self.rows, self.titles):
            return
        self.rows = rows
        self.set_titles(titles)
        self.stop()
        self.start()

    def _show_page(self):
        offset = self.page * rankings_no_lines_per_page
        rows = self.rows[offset:offset + rankings_no_lines_per_page]
        for index, row in enumerate(rows, 1):
            previous = self._shown.get(index)
            if previous != row:
                # Hide a reused row while replacing its individual text fields.
                if previous is not None:
                    self._set_visible(index, False)
                for prefix, value in zip(self.columns, row.values):
                    source = f"{prefix}{index}"
                    set_source_string(source, value)
                    if self.results:
                        set_color_source_color(source, 0x9a9a9a if row.guest else 0xffffff)
                self._set_visible(index, bool(row.values[1].strip()))
                self._shown[index] = row
        # The last page may be shorter; hide rows left over from the prior page.
        for index in tuple(self._shown):
            if index > len(rows):
                self._set_visible(index, False)
                del self._shown[index]

    def start(self):
        self.page = 0
        self._show_page()
        if len(self.rows) > rankings_no_lines_per_page and not self._timer_active:
            obs.timer_add(self._timer_callback, rankings_page_display_duration * 1000)
            self._timer_active = True

    def advance(self):
        if self.rows:
            total = (len(self.rows) + rankings_no_lines_per_page - 1) // rankings_no_lines_per_page
            self.page = (self.page + 1) % total
            self._show_page()

    def stop(self):
        if self._timer_active:
            obs.timer_remove(self._timer_callback)
            self._timer_active = False


# Keep stable callbacks for OBS timer registration and removal.
def _advance_start_list():
    start_list.advance()


def _advance_results():
    results_list.advance()


start_list = PaginatedList(
    StartListSrc, (StartListSrc.PositionPrefix, StartListSrc.NamePrefix, StartListSrc.TeamPrefix),
    _advance_start_list,
)
results_list = PaginatedList(
    RankingsSrc, (RankingsSrc.RankPrefix, RankingsSrc.NamePrefix, RankingsSrc.TeamPrefix, RankingsSrc.ScorePrefix),
    _advance_results, results=True,
)
_active_event: EventDetails | None = None


def dvov_rank_set_event_ab(_event_is_a: bool):
    """Clear the shared OBS outputs until the newly selected slot sends data."""
    global _active_event
    _active_event = None
    start_list.clear()
    results_list.clear()


def dvov_rank_track_event(event: EventDetails):
    """Also clear both lists when the selected slot is reused for a new event."""
    global _active_event
    previous = _active_event
    if previous is not None:
        different_meet = previous.meet_title and event.meet_title and previous.meet_title != event.meet_title
        if previous.event_id and event.event_id:
            different_event = previous.event_id != event.event_id
        else:
            different_event = previous.name and event.name and previous.name != event.name
        if previous.slot != event.slot or different_meet or different_event:
            dvov_rank_set_event_ab(event.slot == "a")
            previous = None
    if previous is None:
        _active_event = event
    else:
        # A partial dive/list message must not erase known event identity.
        _active_event = replace(event, event_id=event.event_id or previous.event_id,
                                meet_title=event.meet_title or previous.meet_title, name=event.name or previous.name)


def dvov_rank_set_divers(update: RankingsUpdate):
    # DiveCalc targets one list per update; DiveRecorder uses the same feed
    # snapshot for both, and each display formats and sorts it independently.
    if update.target in (ListTarget.StartList, ListTarget.Both):
        start_list.update(update)
    if update.target in (ListTarget.Results, ListTarget.Both):
        results_list.update(update)


def dvov_rank_set_titles(event: EventDetails):
    titles = (event.meet_title, event.name)
    start_list.set_titles(titles)
    results_list.set_titles(titles)


def on_rankings_hotkey_start(pressed):
    if pressed:
        results_list.start()


def on_rankings_hotkey_stop(pressed):
    if pressed:
        results_list.stop()


def dvov_rank_stop_pagination():
    start_list.stop()
    results_list.stop()


def dvov_rank_add_properties(props):
    obs.obs_properties_add_int(props, "rnk_num_per_page", "Lists: Divers per page", 1, RANKINGS_MAX_LINES, 1)
    obs.obs_properties_add_int(props, "rnk_display_duration", "Lists: Seconds per page", 1, 20, 1)
    obs.obs_properties_add_bool(props, "rnk_show_guests", "Lists: Show Guests")


def dvov_rank_script_defaults(settings):
    obs.obs_data_set_default_int(settings, "rnk_num_per_page", 8)
    obs.obs_data_set_default_int(settings, "rnk_display_duration", 10)
    obs.obs_data_set_default_bool(settings, "rnk_show_guests", False)


def dvov_rank_script_update(settings):
    global rankings_no_lines_per_page, rankings_page_display_duration, show_guests

    previous = (rankings_no_lines_per_page, rankings_page_display_duration, show_guests)
    rankings_no_lines_per_page = obs.obs_data_get_int(settings, "rnk_num_per_page")
    rankings_page_display_duration = obs.obs_data_get_int(settings, "rnk_display_duration")
    show_guests = obs.obs_data_get_bool(settings, "rnk_show_guests")
    if previous != (rankings_no_lines_per_page, rankings_page_display_duration, show_guests):
        for display in (start_list, results_list):
            if display.snapshot is not None:
                display.update(display.snapshot, refresh=True)


def dvov_rank_script_load(settings):
    dvov_rank_script_update(settings)


def dvov_rank_register_hotkeys(settings):
    for key, label, callback in (
        ("rankings.start", "Start Rankings Cycle", on_rankings_hotkey_start),
        ("rankings.stop", "Stop Rankings Cycle", on_rankings_hotkey_stop),
    ):
        handle = obs.obs_hotkey_register_frontend(key, label, callback)
        bindings = obs.obs_data_get_array(settings, key)
        obs.obs_hotkey_load(handle, bindings)
        obs.obs_data_array_release(bindings)
