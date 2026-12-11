"""Apply provider-neutral updates on the OBS timer thread."""

from datatypes import DiveUpdate, EventDetails, RankingsUpdate
from overlay_data import dvov_act_render_dive, dvov_act_set_event_complete
from rankings import dvov_rank_set_divers, dvov_rank_set_titles, dvov_rank_track_event
from state_controls import (
    completed_slots, event_names,
    dvov_state_is_selected_event, dvov_state_on_dive,
    dvov_state_set_event_complete, dvov_state_store_completion,
    dvov_state_store_dive, dvov_state_store_event,
)


def apply_event_details(event: EventDetails):
    """Update metadata without replacing the dive or list contents."""
    event = dvov_state_store_event(event)
    if dvov_state_is_selected_event(event.slot):
        dvov_rank_set_titles(event)


def apply_dive(update: DiveUpdate):
    """Apply a selected dive on the OBS thread, never in a network worker."""

    # Every slot is retained for A/B switching; only the selected one is displayed.
    dvov_state_store_dive(update)
    was_complete = update.event.slot in completed_slots
    if update.event.finished is not None:
        dvov_state_store_completion(update.event.slot, update.event.finished)
    if not dvov_state_is_selected_event(update.event.slot):
        return
    # A dive can announce a new event before either list arrives.
    dvov_rank_track_event(update.event)

    # Visibility/autohide and source content consume the same presentation phase.
    dvov_state_on_dive(update)
    dvov_act_render_dive(update)
    is_complete = update.event.slot in completed_slots
    if is_complete:
        dvov_act_set_event_complete(True)
    if is_complete != was_complete:
        dvov_state_set_event_complete(is_complete)


def apply_rankings(update: RankingsUpdate):
    """Route list updates without changing the Program scene."""

    # Remember the old title so a completed event's banner can be refreshed
    # if the feed corrects the name without changing the completion flag.
    previous_name = event_names.get(update.event.slot)
    dvov_state_store_event(update.event)
    was_complete = update.event.slot in completed_slots
    if update.event.finished is not None:
        dvov_state_store_completion(update.event.slot, update.event.finished)
    if dvov_state_is_selected_event(update.event.slot):
        dvov_rank_track_event(update.event)
        dvov_rank_set_divers(update)
        is_complete = update.event.slot in completed_slots
        if is_complete != was_complete:
            dvov_act_set_event_complete(is_complete, update.event.name)
            dvov_state_set_event_complete(is_complete)
        elif is_complete and previous_name != update.event.name:
            dvov_act_set_event_complete(True, update.event.name)


def complete_event(slot: str):
    """Update completion text/status without selecting a results scene or mode."""

    dvov_state_store_completion(slot, True)
    if dvov_state_is_selected_event(slot):
        dvov_act_set_event_complete(True)
        dvov_state_set_event_complete(True)