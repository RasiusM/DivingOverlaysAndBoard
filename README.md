# Diving Overlays And Scoreboard

[OBS studio](https://obsproject.com/) Python script/scenes to present springboard/platform diving competition information in overlays for live streaming and on scoreboard in venue.\
Python port and heavy refactoring from @andy5211d [Andy's DR2TVOverlay](https://github.com/andy5211d/DR2TVOverlay)\
Supported diving software: [DiveRecorder 7.0.7.6](https://diverecorder.co.uk) and [DiveCalc 4.6.1](http://divecalc.net) (individual, team and synchro events).

## Updates

### Version 2.0.0: What's new?

- [DiveCalc](http://divecalc.net) integration
- Switched to variable-width fonts
- Switched to Branch Output Replay Buffer for Replays
- Option to map DiveCalc "Request Awards" message to replay trigger
- Added VisualPresets utility to provide easy way to switch between visual presets and to help with upgrading with retaining at least some customizations
- Added Competition Pacing utility for DiveCalc (not really related to Overlays)
- "Validate" button in script settings to validate setup and customizations


## OBS version

At least 32.1.2 required

## Functionality

- Supported event types:
    - Individual
    - Synchro
    - Team (DiveCalc; DiveRecorder - when its bugs are resolved)

- Event scenes:
    - Waiting for event displays
        - Countdown to next event
        - Event schedule
        - Start list
    - Event in progress
        - Next Diver/Dive information
        - Dive scores/penalties/totals
        - Instant dive replay
    - Event results
        - Rankings
        - Reveal/Show All modes (managed from DiveRecorder, Medal mode NOT supported)

- Streaming:
    - Multiple camera support. Camera switches performed by hotkeys, not scene switching in OBS
    - Instant Replay (slow motion possible)
        - Various alternative transitions to instant replays/easy switch between them
    - Instant Replay source can be set either to specific camera in multiple camera setup or to currently active camera.

- Video Scoreboard
    - Special scenes without live camera feed for display on venue scoreboard. Plays dive replays.

- Simultaneous events
    - Can switch between A and B *DiveRecorder* events. Data in overlays will be from current event (not tested in real competition). No plans for concurrent events.
    - Only A event for *DiveCalc*

- Status/Common hotkeys board

- Language - English only (dive position/penalty text hardcoded; DiveCalc descriptions are editable in csv file)

## Installation

### Fonts
Install two fonts (included in the bundle): **'DejaVu Sans Condensed' and 'Monofonto Regular'**.

### Required OBS Plugins:

- [Gradient Source](https://obsproject.com/forum/resources/gradient-source.1172/) (for graphics elements)
- [Move Transition](https://obsproject.com/forum/resources/move.913/) (for some source media automation)
- [Source Dock](https://obsproject.com/forum/resources/source-dock.1317/) (for status board)
- [advanced-scene-switcher](https://obsproject.com/forum/resources/advanced-scene-switcher.395/) (for scene scripting)
- [dir-watch-media](https://obsproject.com/forum/resources/directory-watch-media.801/) (for instant replay support)
- [osi-branch-output](https://obsproject.com/forum/resources/branch-output-streaming-recording-filter-for-source-scene.1987/) (for instant replay support)

### Python

Python 3.12 (latest supported by OBS). Set the path in OBS script settings.

### Script/scene installation

1. Download ZIP
2. Unzip into local folder. Folders will contain imports for following items.
3. Import Scene Collection (Scenes/Diving_Streaming_and_Board.json). You will get "missing files" dialog, press "Search folder" and point it to the folder from step 2.
4. Import Profile (Profile/DivingStreamingAndBoard)
5. Open Tools/Scripts, add `diving_overlays.py` and `Utils/VisualPresets/visual_presets.py`\
   **Note:** You don't need to copy the script file(s) to OBS script folder, as in old days.
6. Restart OBS.
7. Cycle all F* hotkeys several times. Do the same if you remove and re-install the script.

### Visual Presets Utility

See [the visual preset utility guide](Utils/VisualPresets/README.md) for the included scenes, supported settings, and save/load controls.


### Notes when upgrading

- v2.0 scripts are **incompatible** with v1.1 scene collection, therefore you will have to import included scene collection
- remove the old *dive_recorder_overlays.py* script in OBS and add *diving_overlays.py*. Re-enter settings including the root directory and list options. The script restores the F4–F10 defaults.
- Replacing scenes json with v2.0 will replace **ALL** customizations that you did. This involves additional graphics you added or moved/removed, color/text changes etc.

#### Suggested upgrade path

Use Visual Presets to transfer supported colors, image file paths, and text styling from your customized v1.1 collection. It does not transfer added/removed sources, their positions or sizes, text content, or other scene customizations.

1. Export a backup of your customized v1.1 scene collection from OBS. Back up your package folder too, especially any custom graphics in `Media`.
2. Extract the v2.0 bundle into a separate folder. Do not overwrite your customized v1.1 files.
3. With your v1.1 collection active, rename `Livestream Elements` to `Livestream Elements Design`. Keep `Livestream Lists Header Design` and `Board Lists Design` unchanged. In the supplied v1.1.1 collection, schedule graphics are inside `OverlaySchedule` and are captured there; you do not need to rename its `Schedule` group or create a `Schedule Design` scene. If you renamed other scenes yourself, match them to the [utility's included scene names](Utils/VisualPresets/README.md#included-scenes).
4. Add the **v2.0** `Utils/VisualPresets/visual_presets.py` through **Tools > Scripts** as a separate script. Do not run the v2.0 `diving_overlays.py` against the v1.1 collection.
5. Enable gradient, solid color, image, and text sources. Leave **Source show/hide transitions** off for the initial migration. Enter a distinct preset name, such as `My v1.1 appearance`, and click **Save current appearance**. The JSON is saved in the v2.0 bundle's `Utils/VisualPresets/Saved` folder.
6. Import the v2.0 scene collection as a separate collection and switch to it. Resolve its missing bundled files using the v2.0 folder, then replace the old overlay script and configure the new one as described above.
7. Ensure the Visual Presets script is loaded in the v2.0 collection. Select the same source types, choose your saved preset, and click **Load selected preset**.
8. Review the overlays and board scenes, and check the OBS script log for skipped sources. The utility restores only sources with matching names and types; changed or missing sources need manual adjustment. Loading image settings restores the old file paths, so keep those custom files available or select their new locations manually. Note, that v2.0 added separate sources for Start List, so design changes you made to old Rank/StartList Rnk_* sources will not carry over to Start List
9. Reapply layouts, additional graphics, and other unsupported customizations manually. Once satisfied, save a new v2.0 preset and export the upgraded scene collection.

Show/hide transitions can also be saved and loaded, but they require matching scene-item identities and may be skipped across versions. Renaming design scenes alone does not guarantee transition migration. Check any transferred transitions separately; global scene transitions are not included.

## Setup

### Script settings

Can set various parameters in script settings - most are self-explanatory.\
The scoring source selector shows only the settings for the selected source. Switching sources does not erase the other source's settings.\
Regarding number of records in Rankings/Start List:\
Streaming scene would fit 10 records easily, but I found that on the Scoreboard font is too small to comfortably read, so it fits only 8. You can choose 10 in script settings, but it will mess up the scoreboard, so 8 is recommended.\
If you have bigger scoreboard, modify BoardRankings scene (it already has 10 lines prepared, but last two not positioned). Note, that rank/team/name/score sources are shared with overlay sources, so be careful when modifying their properties - changes will propagate to overlays. Use `Transformations` to adjust the size instead of `Custom Extends`

### DiveCalc setup

1. In OBS Tools > Scripts, select **DiveCalc** as the scoring source. Set the HTTP port (default `8765`), path (default `/divecalc`), and optionally the allowed DiveCalc IPv4 address. Leave the address blank only on a trusted network.
2. In DiveCalc, configure a Result Feed device for JSON over HTTP with URL `http://<OBS-PC-IP>:8765/divecalc`, using your chosen port and path. Attach `Display Awards` to `Accept Awards` and `Present Dive` to `Next Diver`.
3. If the computers are separate, permit inbound TCP traffic to that port in Windows Firewall on the OBS PC, restricted to the scoring PC or trusted network. The receiver has no authentication or encryption: anyone who can reach it from an allowed address can put content on air.
4. Select event A with F4. DiveCalc uses event A only; simultaneous events are not supported. Use DiveCalc's `Show Start List`, `Present Dive`, `Display Awards`, or `Show Results` to populate the overlays, then take the corresponding scene live in OBS.
5. Edit `Data/dive_descriptions.csv` under the configured root directory to adjust or add dive descriptions. The first field is the dive number without its position letter; changes are loaded when script settings are updated or OBS restarts. Missing descriptions display the position only.

After OBS is restarted, disconnect and reconnect the DiveCalc device, then use `Show Results` to refresh the standings. DiveCalc may not reconnect automatically.

Team events are supported with one dive per round and 3, 5 or 7 judges scoring the dive as a whole.\
Multiple dives per round and separate execution and synchronization judging panels are not supported for team events.\
The banner shows the diver or pair performing the current dive.

#### Optional: trigger replay from Request Awards

1. In **Tools > Scripts**, select DiveCalc and check **Enable replay control from DiveCalc**. The cooldown defaults to **5 seconds**: if the operator aborts a request and quickly requests awards again, the second press won't trigger another replay.
2. In DiveCalc, add a **second** Result Feed device for JSON over HTTP. Point it to `http://<OBS-PC-IP>:8765/divecalc-replay`, using the same port as the main feed and the **DiveCalc replay HTTP path** shown in OBS. Assign **Present Judges** to **Request Awards**, and leave the other actions set to **None** on this device. Connect both devices. Don't use **Present Judges** manually on the replay device during the event: it also triggers replay.

#### DiveCalc display behavior

- Synchro and team displays use abbreviated names where available.
- **Countdown** updates automatically to the event's scheduled start when you use *Present Event* or send other event information.
It only changes for a start later today, using the OBS computer's local date and time Repeated information with the same start does not reload the countdown, and its display options remain unchanged.
- Ranked competitors appear first in the standings, followed by guests and other unranked competitors in start order.
- Competitors marked Aborted or Disqualified appear last, with `DNF` or `DQ` instead of a score and no placing.
- Competitors marked **Outside competition** are treated as guests. Use  **Show Guest divers** to include or hide them.
- Start lists use the competitors' start order.
- Judge marks show DiveCalc's adjusted awards by default. Disable **DiveCalc: Show adjusted judge marks** in script settings to show the original awards instead. Changes apply to the next awards display, not the current one. Existing saved settings are unchanged.
- Dive points and totals include deductions or limits applied in DiveCalc regardless of this setting.
- For synchro, penalty text identifies diver A, B, or both.
- For an aborted or disqualified competitor, the banner shows `DNF` or `DQ` instead of a running total. Individual dive points and judge marks remain visible.

Use **Present Event** to fill the Status dock and start list and rankings titles before the first dive. Start and End show DiveCalc's times in the OBS computer's local time; missing times are left blank. DiveRecorder does not fill these time fields.

#### Limitations

During grouped events DiveCalc provides information about currently recorded event and not about the group as a whole - i.e. start and rankings lists will display divers only for that specific event, countdown will show the title of the event which was active when Present Event (or other) message was sent. Event title will change when recording will switch to the next event in the group. Set the same schedule for all events in the group to avoid confusion.

### DiveRecorder setup/operation

No special network setup required for DiveRecorder (it broadcasts public UDP messages).
But it should be noted that freezing of both OBS and DiveRecorder (on different machines) was observed, when we tried to run event on a local pool network. As per reccomendations from DiveRecorder, it's best to run a meet on a dedicated network (i.e. use dedicated wifi router)

#### Pre-Event

Start list will be (automatically) populated only if you start Recording in Dive Recorder (and choose Use Scoreboards from menu).\
Take `LiveStream - Waiting for Event - Start List` live to show the start list.\
If there's more than one page in start list, it will scroll automatically (time each page is shown is managed in script settings).
Note, that if you are recording grouped events in DiveRecorder, start list (and rankings) will show all divers from that group.

Use `LiveStream - Waiting for Event - \*` scenes for pre-event information.

To set **Countdown** to next event, set the time in the URL of the source `EventStartCountdown`.

#### Event

Once you start recording in Dive Recorder (do not forget to press **Use Scoreboards** in DR menu - otherwise overlays will not receive data!), take the `LiveStream` scene live. You can manage overlay visibility/etc with **F5-9** keys.\
In this scene you can use hotkey to trigger Replay Buffer save and replay last 5-6 seconds of selected camera feed.

#### Event Completed

Once the event is completed, event name in the status dock will be highlighted green.\
Take `LiveStream - Rankings` live when you want to show the results.\
**Event Group specifics:**\
- If you simply switched to `LiveStream - Rankings` scene, it will list all ranked divers from the group.
- To display results of individual event from the group, go to *Results* menu in DiveRecorder, choose corresponding event and press Display to send results to OBS, then switch to `LiveStream - Rankings` scene.

### Camera setup

Most likely you will need to add and use your specific camera source(s).\
Up to 3 simultanous cameras are supported "out of the box" - to add more, you will need to change/add Advanced Scene Switcher macros.

**Do NOT** add your camera sources to main `LiveStream*` scenes.
Add your camera source to one of `Camera1..3` scenes. Scene can contain multiple cameras, the one that is set to visible (or is "on top") will be shown when you select that camera number.

One of Camera scenes contain Fake Camera media source, that you can point to, e.g. video recording of actual competition, enable it and use it to test and learn operations (Instant Replay will work too)

It's OK to remove/add/change camera sources to these scenes, but I suggest you keep `Main` source (just point to whatever you like), if you want `Training` scene to work.

### Instant replay setup

#### Things to do after install

- Set recording path in OBS settings to *Replay* subfolder in *DivingOverlays* folder.
- Set "Use profile's recording path" or set explicitly to *Replay* subfolder in *DivingOverlays* folder in `Replay Buffer` settings of `BO: Replay Video Source` filter of `Video Source for Replay` scene

#### Camera/scene

##### Instant replay source

To use *currently active camera* as a source for Instant Replay:
    - Set `Video Source for Replay/Active Video Source` to visible, and hide `Video Source for Replay/Camera1..3` sources.
To use *specific camera*:
    - Set corresponding source `Video Source for Replay/Camera1..3` to visible, hide other sources.

This is convenient if you would like to stream dive in real time switching between various cameras, but always show dive replay from specific camera.

You can setup multiple Instant Replay transitions in `Replay Scene 1..3` and switch between them by making corresponding subscene visible in `Instant Replay Scene` and hiding the others.

##### Replay buffer encoder settings

Default video encoder settings produced inconsistent length clips due to automatic keyframe and bitrate settings.
Recommended settings:
- Choose enconder that best fits your graphics card and can take advantage of hardware encoding. If you don't have dedicated graphics board, use default one (QuickSync H.264).
- Recommended settings for encoder (subject to availability with chosen encoder)
    - **Keyframe: 1s**
    - **CBR**
    - **Bitrate: 15000 Kbps**
    - Tuning: High quality
    - Multipass Mode: Single pass

##### Replay folder hygene

Replay clips are placed in Replay folder. This folder is not cleaned-up - take care of it! Next time you start OBS after cleanup, you might get error about missing replay file. Ignore it.

### Overlay Design, Media

When customizing overlays/scoreboard display:
- **don't** rename/delete of existing scenes and sources or change structure, overlay management depends on it
- can change text field fonts and font size, but be careful - some sources are shared, so changing it in one scene might affect other scenes.
- beware of text overflows when changing field sizes, etc.
- text fields with "custom extents" aren't good at text alignment
- if shipped template is OK for you and you just want to change some colors, add logos/graphics, you can use included *Visual Presets* utility for quick prototyping and switches between color schemes/graphics.
It might also help you to transfer at least some of your customizations if the next script version also has scene collection changes.

#### Club logo

To add a club/team logo (or country flag) - add your logo PNG file to *Media/Flags* folder with a name [short team name].png. Name has to match your club/team abbreviation in scoring source software.

### Validation

The **Validate on start** option is enabled by default. To change it, go to **Tools > Scripts** and select the Diving Overlays script. After starting the script, open **Script Log** in the same window to see warnings or a confirmation that no issues were found. The check looks for sources and groups the script uses, checks the preset livestream, scoreboard, camera, and replay scenes, and checks whether the required plugins are loaded. It does not change your setup or verify plugin configuration.

## Operation

### Scenes

- use `LiveStream \*` scenes for streaming.
- use `ProjectorScreen Composite` for HD Video scoreboard (1920x1080): Right click on scene->Open Scene Projector->Select scoreboard display. This scene has subscenes that follow active LiveStream scenes - i.e. when you switch to `LiveStream`, scoreboard shows event info display, when you switch to `LiveStream - Rankings`, rankings list is automatically shown in the scoreboard scene too. When in "LiveStream", scoreboard will also show dive replays.

#### Schedule

Enter your meet schedule in *Data/schedule.txt* file (DiveCalc has schedule, but it doesn't broadcast it)

#### Special scenes

- `LiveStream - Camera Feed` - provides active camera feed to both livestream *and scoreboard*
- `LiveStream - Training` - adds 20s delay to `Main` camera feed and displays it on scoreboard, to aid divers in warmup/training. Note, that if you switch to this scene while `Camera1` is selected, stream video will also be delayed. For seamless streaming switch to Cam2/3.
- `LiveStream - Highlights` - plays clips from *Replay* folder to both livestream and scoreboard.

Learn how all this works together by using "Window" projector on the `ProjectorScreen Composite` scene.

### Main Hotkeys

**Event controls:**
- **F4** - toggle between A and B events

**Overlay controlls:**
- **F5** - hide overlays temporary, clear scoreboard screen until next update from scoring source
- **F6** - redisplay top overlay, no effect in scoreboard
- **F7** - redisplay all overlays, redisplay scoreboard
- **F8** - disable overlays, clear scoreboard until re-enabled
- **F9** - turn off autohide, overlays shown permanently, no effect on scoreboard.
- **F10** - toggle position of top overlay

**Camera/replays:**
- **Ctrl-Num 0** - save replay buffer and show instant replay (shown on both livestream and scoreboard)

- **Ctrl-Num 1** - switch livestream to Camera1
- **Ctrl-Num 2** - switch livestream to Camera2
- **Ctrl-Num 3** - switch livestream to Camera3

- **Num +** - show/hide instant replay

## Development

See [DEVELOPMENT.md](DEVELOPMENT.md) for how the scripts work and communicate

## Screnshots

### Overlays
![Countdown](Screenshots/01_Countdown.jpg)

![Start List](Screenshots/02_StartList.jpg)

![Dive/Diver info](Screenshots/03_DiveInfo.jpg)

![Scores](Screenshots/05_Scores.jpg)

![Rankings](Screenshots/08_Rankings.jpg)

### Scoreboard

![Pre-dive Board](Screenshots/DivingOverlays_Brd_Scrn_NextDiver1.jpg)

![Dive scores Board](Screenshots/DivingOverlays_Brd_Scrn_Scores2-1.jpg)

![Rankings Board](Screenshots/DivingOverlays_Brd_Scrn_Results1.jpg)


## Future plans

### Short term
- "Needs X to Nth place" and "-XX" support
- Multiple language support (where I have control - e.g. dive descripions come from DiveRecorder)

### Long term
- v3.0 - decouple scene collection from the script - make the mapping configurable (not sure it's worth it)

## Update log

### Version 1.1.1: What's new?

- Guest diver support and correct placement in the rankings list, option to include/exclude Guest divers
- Some graphics changes
- Updated Advanced Scene Switcher macros to switch event modes on scene switches and vice-versa.

### Version 1.1.0: What's new?
- Instead of single LiveStream Composite scene (in 1.0.0) there are now separate scenes for different views.
    - LiveStream - Waiting for Event - Countdown
    - LiveStream - Waiting for Event - Schedule
    - LiveStream - Waiting for Event - Start List
    - LiveStream - Waiting for Event - Clean
    - LiveStream
    - LiveStream - Rankings - Clean
    - LiveStream - Rankings
    This setup makes it easier to use in Studio Mode. It allows you to verify what's going to appear on the screen. Previous, hotkey-based approach resulted in some surprises (e.g. list not ready, used wrong hotkey, etc.)\
    F1-3 are still relevant. They swith the script to correct mode. They also switch to corresponding scenes:\
        - **F1**: LiveStream - Waiting for Event - Clean
        - **F2**: LiveStream
        - **F3**: LiveStream - Rankings - Clean
- Different score spacing for different judge numbers. Now, if there are 5 judges, scores aren't bunched up on one side, but evenly distributed.
- Added group of scenes "Customizable Graphics". Scenes in the group contain references to design elements (e.g. overlay background gradients), so that it would be easier to modify all these in one place instead of searching for them in all scenes.
- Added different Instant Replay options and created framework to make customizations/switching between them easier.
- Switched to Stinger transition for "Slide logo in/out, show repeat, slide logo in/out" Instant Repeat display. Still left old Move Source - based (Replay Scene 1), in case you want to have similar effect, but don't want to bother with your own video creation for Stinger transitions.


## Comments

Please post comments/problems/suggestions under resource listing in [OBS forums](https://obsproject.com/forum/resources/diving-competition-streaming-overlays-and-scoreboard-display.2386/)\
