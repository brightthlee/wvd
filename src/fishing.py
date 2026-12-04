"""The fishing quest: restock bait, walk to the lake, cast, wait for a bite, pull and reel in the fish.

RunFishing runs inside the script's QuestFarm. What it needs from the script (its helper functions and the current
quest, setting and runtime context) is handed in as `env`, so this file does not import the script.

The main loop looks at one screenshot at a time and gives it to the first handler that knows the screen (see
RunFishing). What the bot fishes for, where it casts and how long it holds the cast button comes from
resources/database.json (fish.*); this file only holds the screen coordinates and the timings of the game.
"""
import math
import os
import queue
import random
import re
import struct
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from utils import *

# ---- Fish data (resources/database.json, fish.*) ----
FISH_DATA = DATABASE["fish"]
FISHING_CAST = FISH_DATA["cast"]
FISH_SPECIES = {species["id"]: species for species in FISH_DATA["species"]}
RIGS = FISH_DATA["rigs"]
RODS = FISH_DATA["rods"]
BAIT_ID_OF_NAME = {bait["nameTemplate"].split("/")[-1]: bait_id
                   for bait_id, bait in FISH_DATA["baits"].items() if bait.get("nameTemplate")}
FISH_CATEGORIES = ["鲈鱼", "雅罗", "鲶鱼", "鳟鱼", "鳗鱼", "三文鱼", "杂鱼"] # The catch screen's names of the fish (fishing/<name>.png).
FISH_SIZES = ["small", "average", "large"]

# ---- The change-tackle window ----
BAIT_NAME_ROI = [[370, 712, 180, 68]] # The name of the selected bait, with a margin (the four-character garlic paste is 145 px wide).
BAIT_NAME_MIN_SCORE = 0.9 # Names of the worms differ by one character, a wrong one still scores about 0.78.
BAIT_NAME_TEXT_LEVEL = 170 # Gray level above which a pixel is text: the picture behind the name changes per bait.
BAIT_TILE_ROI = [[97, 1058, 160, 160]] # Where the first tile of the row of held baits is.
BAIT_TILE_STEP = 186.5 # Distance between the tiles of the row of held baits.
BAIT_TILE_COUNT = 4 # Tiles that fit in the row.
BAIT_TILE_MIN_FRACTION = 0.2 # Share of dark navy pixels there when a tile is shown (0.54 and 0.84 seen, 0.0 without).
RIG_NAME_ROI = [[340, 712, 260, 68]] # The name of the selected rig, with a margin.
RIG_TILE_ROW_ROI = [[90, 1050, 420, 180]] # The row of held rigs; a tile shows its picture only while it is not the selected one.
ROD_NAME_ROI = RIG_NAME_ROI # The rod tab shows the selected rod where the rig tab shows the rig.
ROD_TILE_ROW_ROI = RIG_TILE_ROW_ROI
# The tackle kinds of the change-tackle window besides the bait: the tab to open, the table of the kind, the name area
# and the row of held tiles, the bait key that names the wanted one and the default of the database.
TACKLE_KINDS = {
    "rig": {"tab": "fishing/tab_rig", "items": RIGS, "nameRoi": RIG_NAME_ROI, "tileRow": RIG_TILE_ROW_ROI, "key": "rig", "default": FISH_DATA["defaultRig"]},
    "rod": {"tab": "fishing/tab_rod", "items": RODS, "nameRoi": ROD_NAME_ROI, "tileRow": ROD_TILE_ROW_ROI, "key": "rod", "default": FISH_DATA["defaultRod"]},
}
FISHING_SCREEN_WAIT_S = 15 # Seconds to wait for the cast screen after pressing "fish".
LAKE_SHORE_LOOKS = 3 # Looks (a second apart) at a dungeon screen without the fish icon before walking to the lake.
TACKLE_BUTTON = [516, 1529] # The bait icon at the bottom of the fishing screen, opens the window.
TACKLE_CLOSE_BUTTON = [450, 1388]

# ---- Waiting for a bite ----
LIFT_INTERVAL_S = 30 # While waiting for a bite, lift the rod gently this often.
LIFT_SWIPE = "input swipe 450 700 450 560 300" # Short and slow, a lift rather than a pull.
NEAR_LANDING_MIN_Y = 950 # The bobber floats at or below this screen row when the cast fell near (measured on saved landing frames: far casts sit at y 620-740, near ones at 1005-1040).
NO_VIBRATION_GIVE_UP_S = 90 # Cast again when the game has not vibrated once by then: no fish came to the bait (only 5-10% of such casts caught anything later).
GIVE_UP_AFTER_CAST_S = 180 # Nothing hooked this long after the cast: start over.
GIVE_UP_AFTER_PULL_S = 30 # Pulled, but still not hooked this long after the first pull: start over.
BIG_HOOK_SINK_S = 0.3 # A hard-mouthed fish bites by sinking the bobber for a while and letting it pop back: pull only when the bobber is still under this many seconds after it was seen gone, a dip that comes right back is waited out.
WAIT_BUTTON_ROI = [[20, 1420, 190, 190]] # Where the circled X (reel in) shows on the waiting screen; matching only there is quick.
CAST_BUTTON_ROI = [[330, 1150, 240, 180]] # The cast button (always at 449,1235) and the catch confirmation (438,1509): a match over the whole
CATCH_BUTTON_ROI = [[320, 1450, 240, 120]] # screen takes 0.2 s each, in these corners about a hundredth of that.
GENERAL_CHECK_EVERY_S = 20 # While the fishing screens keep coming, the general handlers (retry dialog, lake shore, town, time leap) still look this often.
BITE_CAPTURE_WORKERS = 3 # Screenshots taken at the same time while waiting for a bite: the device gives about 1.9 a second with one, 3.7 with three.
BITE_CAPTURE_STAGGER_S = 0.18 # The workers start this far apart so the frames come evenly.
REEL_START_TIP_Y = 120 # The rod tip height taken for the first moments of a reel, until the first reading comes: turn at the normal speed.
PULL_HOOK_WAIT_S = 4 # After a pull, a fish that is on shows the reel control within about this long; later it was a miss.
REEL_CONTROL_ROI = [[345, 1140, 210, 210]] # The reel control (knob at 450,1245, ring up to 105 px around it).
WAIT_ROUND_S = 0.5 # The waiting loop looks at the other things (vibration, lifts, give-ups) this often; a bite wakes it at once.
SINKING_WATCH_S = 4 #While the bobber is dipping, watch it closely for this long so the pull is not late.
PROBE_SINK_FRACTION = 0.7 # Probe: the bobber is sinking when its coloured pixels fall below this share of the usual count.
PROBE_RECOVER_FRACTION = 0.9 # Probe: the bobber is back in place when its coloured pixels are at least this share of the usual count; only then the next probe is allowed.
SINK_VIBRATION_WINDOW_S = 5 # A dip of the bobber counts as a fish's when the game vibrated within this many seconds of it.
PROBE_COOLDOWN_S = 3 # Probe: least seconds between two gentle lifts.
BOBBER_STRIP_ROI = [[250, 500, 400, 600]] # Where the bobber floats while waiting.
BOBBER_WINDOW_HALF_W = 50 # Its colours are counted only in a window round the place it landed: this many pixels to each side,
BOBBER_WINDOW_UP = 80 # this many above that place
BOBBER_WINDOW_DOWN = 60 # and this many below it (the bobber is some 15 x 45 pixels; the rest of the strip holds lights and reflections).
BOBBER_LANDING_ROI = [[445, 500, 50, 600]] # The bobber floats near the middle of the screen (x 460-473 on the recorded frames). Kept narrow: the warm light of the pier at x 435 would pass for it.
BOBBER_RED_EXCESS = 3 # The bobber's head is redder than the water: red above blue by more than this.
BOBBER_MIN_RED_PIXELS = 2 # Red pixels the head shows at least; a far cast shrinks it to 2-3 pixels (14-200 for the near ones).

# ---- Reeling: turn the finger clockwise around the knob of the reel control (centre 450,1245), 8 points of a circle, starting at the top ----
REEL_CIRCLE = [(int(450 + 150 * math.sin(2 * math.pi * k / 8)), int(1245 - 150 * math.cos(2 * math.pi * k / 8)))
               for k in range(8)]
REEL_POINT_DELAY_S = 0.08 # Pause after each point of the circle: the bigger, the slower the finger turns.
REEL_POINT_DELAY_FAST_S = 0.04 # Faster turning while the tension is low, for a fish that has to be reeled in quickly (the line it took out runs towards its limit).
REEL_CHAIN_SLEEP_S = 0.02 # While the rod is slack a whole circle goes out in one adb command (about 0.04 s per point instead of 0.12 s or more), with this pause after each point.
REEL_POINT_DELAY_SLOW_S = 0.12 # Slower turning while the rod is bent hard (a fish in a frenzy), to keep the tension from snapping the line.
REEL_SLOW_TIP_Y = 100 # Rod tip height under which the tension counts as high.
REEL_FAST_TIP_Y = 150 # Rod tip height from which the tension counts as low (tips seen while reeling: 68 strong ... 268 slack).
REEL_RELEASE_TIP_Y = 30 # Rod tip height under which the rod is bent too hard (or it arches out of the screen, tip unreadable): lift the finger so the fish takes line and the tension drops.
REEL_RELEASE_S = 0.1 # How long the finger is lifted at a time (one adb command, no screenshot meanwhile): a fish ran from 4 m to 20 m while the lift was watched, which took about a second.
REEL_RELEASE_GAP_S = 0.1 # The finger stays down this long after a lift, before the next reading is waited for; the lifts go on, without a limit, while the rod is read as bent too hard.
REEL_GONE_FRAMES = 3 # The reel control counts as gone when this many fresh frames in a row do not show it (the detection flickers).
REEL_FRESH_TIMEOUT_S = 1.5 # Longest wait for a new tension reading after the finger was lifted.


def BaitTargets(bait_id):
    # The fish ids to go for with a bait: fish.baitTarget gives one id or a list of ids to take in turns.
    targets = FISH_DATA["baitTarget"][bait_id]
    return targets if isinstance(targets, list) else [targets]


# The first target stands for the bait when the baits are compared by value.
BAIT_NAME_TO_SETUP = tuple((bait["nameTemplate"], BaitTargets(bait_id)[0])
                           for bait_id, bait in FISH_DATA["baits"].items() if bait.get("nameTemplate"))


def CastCells(species):
    # The (direction, cast seconds range, distance name) cells to cast at: the species' best areas, each cast
    # with the seconds of its distance (fish.cast.castSeconds in database.json).
    return [(area["direction"], tuple(FISHING_CAST["castSeconds"][area["distance"]]), area["distance"]) for area in species["bestAreas"]]


def TacklePreference(items, wanted, default):
    # Ids of a tackle table (rigs, rods) in the order to try: the wanted one, then the default. An item without
    # pictures yet is skipped, since it cannot be recognised.
    return [item_id for item_id in dict.fromkeys([wanted, default]) if items[item_id].get("tileTemplate")]


def ReelPointDelay(rod_tip_y, by_tension):
    # How long to pause after each point of the circle: turn faster while the rod is slack and slower while it is bent hard.
    if not by_tension or rod_tip_y is None:
        return REEL_POINT_DELAY_S
    if rod_tip_y >= REEL_FAST_TIP_Y:
        return REEL_POINT_DELAY_FAST_S
    if rod_tip_y < REEL_SLOW_TIP_Y:
        return REEL_POINT_DELAY_SLOW_S
    return REEL_POINT_DELAY_S


def SaveDebugFrame(scn, prefix, keep, pattern=None):
    # Save a frame for later analysis and keep only the newest `keep` frames of its kind.
    SaveImage(scn, prefix=prefix)
    for old_frame in sorted(Path(LOGS_FOLDER_NAME).glob(pattern or f"{prefix}_*"), key=os.path.getmtime)[:-keep]:
        old_frame.unlink()


def RunFishing(env):
    # From the script: its helpers and the state of the run.
    CheckHow = env.CheckHow
    CheckIf = env.CheckIf
    CursedWheelTimeLeap = env.CursedWheelTimeLeap
    CutRoI = env.CutRoI
    DeviceShell = env.DeviceShell
    DigWormsRound = env.DigWormsRound
    FindCoordsOrElseExecuteFallbackAndWait = env.FindCoordsOrElseExecuteFallbackAndWait
    GAME_PACKAGE = env.GAME_PACKAGE
    GetADBPath = env.GetADBPath
    Press = env.Press
    RestartSignal = env.RestartSignal
    RestartableSequenceExecution = env.RestartableSequenceExecution
    ScreenShot = env.ScreenShot
    StateDungeon = env.StateDungeon
    StateEoT = env.StateEoT
    StateRestockBait = env.StateRestockBait
    TargetInfo = env.TargetInfo
    TeleportFromCityToWorldLocation = env.TeleportFromCityToWorldLocation
    TryPressRetry = env.TryPressRetry
    quest = env.quest
    runtimeContext = env.runtimeContext
    setting = env.setting

    # The state of the whole run. What to fish for follows the bait in use; the water layer and the cell to cast at are
    # drawn from the fish's ranges when a bait is read and kept until the next bait.
    run = SimpleNamespace(
        start_time=time.time(),
        tick=0,
        fish=0, # Fish caught.
        failed=0, # Casts given up.
        fishinfo={}, # Fish caught by name.
        last_fish_size=None, # Size class of the fish caught last: small / average / large, or unknown.
        bait_swaps=0, # Consecutive bait swaps without a cast in between.
        bait_read=False, # False again whenever the bait may have changed (swap, digging).
        current_bait=None, # Name template of the bait selected last (e.g. baitname_red_wiggler); None until read.
        fishing_setup=None, # Id of the fish being fished for; None until a bait has been read.
        target_turn={}, # Per bait id: which of its targets is being fished, for the baits with several targets.
        casts_on_target=0, # Casts made for the current target since it was taken.
        fishing_depth=None, applied_depth=None, # The water layer drawn, and the one the game is set to (None when unknown).
        view_swipes=None, cast_range=None, cast_distance=None, # Drawn for the bait in use: the swipes of the direction, the seconds to hold and the distance name.
        fishing_direction=None, fishing_cell=None, # The direction cast in and its (direction, cast seconds) cell; changes after castsPerArea casts (the fish grow wary of one area).
        casts_in_area=0, # Casts made in fishing_direction so far.
        skip_view_swipes=False, # True after a cast was cancelled by the timeout: nothing moved the view since, so the next cast needs no swipes.
        recast_at_once=False, # Set when a cast landed near for a fish that is not found near.
        finger_held=False, # True when the reel stick is already pressed (at the first sight of the reel screen after a pull), so the fish cannot run off before the reeling starts.
        wait_log_at=0, # When the waiting message was last logged.
        worm_rounds_done=0, # Dig rounds of this quest run (setting.DIG_WORMS_ROUNDS is the limit).
    )
    # The state of the cast in the water, set again by every cast.
    cast = SimpleNamespace(
        started_at=time.time(), hold_seconds=None, landed=None, # Time of the cast, seconds the button was held, where the bobber landed.
        last_lift_at=0, # When the rod was last lifted gently.
        vibration_floor=0, # The cast or the last pull: vibrations after it are reported in the log.
        vibrated=False, seen_vibration_age=None, # The game vibrated since the cast; age of the newest vibration already logged.
        bobber_pixels=[], probed_this_dip=False, bobber_was_gone=False, sink_times=[], sink_counted=False, # Coloured pixels of the bobber seen since the cast; one probing lift per dip.
        lifts=0, pulls=0, # DEBUG [FISHLOG] counters.
        first_pull_at=None,
        trace=deque(maxlen=120), vib_times=[], # (time, bobber pixels, gone) samples for the pull diagnostics [FISHLOG] and when the game vibrated (also tells which dips are a fish's).
    )

    # ---- The catch screen ----
    def ReadFishSize(scn):
        # The size shows as a label on the catch screen. A label that is not recognised is only logged as unknown (and
        # the screen saved to cut a template from), it never stops the fishing.
        scores = {size: CheckHow(scn, f"fishing/size_{size}") for size in FISH_SIZES}
        best = max(scores, key=scores.get)
        if scores[best] > 0.9:
            return best
        SaveDebugFrame(scn, "unknown_size", 20)
        return "unknown"
    def CollectFishInfo(scn):
        # Count the fish on the catch screen; returns the totals of the run as text.
        run.last_fish_size = ReadFishSize(scn)
        scores = {name: CheckHow(scn, f"fishing/{name}", [[0,1100,900,150]]) for name in FISH_CATEGORIES}
        if scores[best := max(scores, key=scores.get)] > 0.9:
            logger.info(f"Caught {best}, size {run.last_fish_size}!")
            run.fishinfo[best] = run.fishinfo.get(best, 0) + 1
        else:
            logger.info("Caught something unidentifiable...")
            SaveImage(scn, prefix="unknown_fish")
            run.fishinfo["未收录"] = run.fishinfo.get("未收录", 0) + 1
        parts = [f"{name} x{run.fishinfo[name]}" for name in FISH_CATEGORIES + ["未收录"] if run.fishinfo.get(name, 0)]
        if parts:
            return ", ".join(parts) + "."

    # ---- The change-tackle window: bait, rig, water layer ----
    def SetFishingDepth(meters, current = None):
        # Set the water layer in the fishing screen. current: the layer the game is set to, None when not known.
        # The layer picker opens from the depth icon at the bottom right, on the layer set last. It lists 1m,
        # 2m, ... and a slow 53 px drag over 400 ms moves it by exactly one entry (a fast drag flings further).
        # Drag by the difference to the wanted layer, then press the confirm button. When the current layer is
        # not known, drag down until it stops at 1m first.
        Press([700, 1500])
        Sleep(2)
        if current is None:
            for i in range(8):
                DeviceShell("input swipe 450 1260 450 1500 500")
                Sleep(1)
            current = 1
        for i in range(abs(meters - current)):
            DeviceShell("input swipe 450 1420 450 1367 400" if meters > current else "input swipe 450 1367 450 1420 400")
            Sleep(0.6)
        Sleep(1)
        Press([450, 1508])
        Sleep(2)
    def TextMask(image):
        return (cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) > BAIT_NAME_TEXT_LEVEL).astype(np.uint8) * 255
    def MatchBaitName(scn):
        # Match the name of the selected bait in the open change-tackle window: (score, fish id, template name).
        area = TextMask(CutRoI(scn, BAIT_NAME_ROI))
        scores = [(float(cv2.matchTemplate(area, TextMask(LoadTemplateImage(template)), cv2.TM_CCOEFF_NORMED).max()), name, template)
                  for template, name in BAIT_NAME_TO_SETUP]
        return max(scores)
    def MatchTackleName(scn, kind):
        # Match the name of the selected rig or rod in the open change-tackle window: (score, item id).
        area = TextMask(CutRoI(scn, TACKLE_KINDS[kind]["nameRoi"]))
        return max((float(cv2.matchTemplate(area, TextMask(LoadTemplateImage(item["nameTemplate"])), cv2.TM_CCOEFF_NORMED).max()), item_id)
                   for item_id, item in TACKLE_KINDS[kind]["items"].items() if item.get("nameTemplate"))
    def BaitsHeld(scn, roi=None):
        # The row of held baits in the change-tackle window shows one tile per bait and nothing when there is none.
        hsv = cv2.cvtColor(CutRoI(scn, roi or BAIT_TILE_ROI), cv2.COLOR_BGR2HSV)
        navy = (hsv[:, :, 0] >= 100) & (hsv[:, :, 0] <= 125) & (hsv[:, :, 1] > 110) & (hsv[:, :, 2] < 140)
        return bool(navy.mean() >= BAIT_TILE_MIN_FRACTION)
    def BaitTileRoi(index):
        x = BAIT_TILE_ROI[0][0] + int(BAIT_TILE_STEP * index)
        return [[x, BAIT_TILE_ROI[0][1], BAIT_TILE_ROI[0][2], BAIT_TILE_ROI[0][3]]]
    def PressBaitTile(index):
        x, y, w, h = BaitTileRoi(index)[0]
        Press([x + w // 2, y + h // 2])
        Sleep(1)
    def WantedTackle(kind, fish_id):
        # The rig or rod ("rig", "rod") for a fish: the fish's own entry, else its bait's, else the database default.
        spec = TACKLE_KINDS[kind]
        bait = FISH_DATA["baits"].get(BAIT_ID_OF_NAME.get(run.current_bait), {})
        return FISH_SPECIES[fish_id].get(spec["key"]) or bait.get(spec["key"]) or spec["default"]
    def ChooseTackle(kind, fish_id):
        # In the open change-tackle window, select the rig or rod ("rig", "rod") that goes with the fish; when it is not
        # held, the default one. Tabs and tiles are found by their pictures.
        spec = TACKLE_KINDS[kind]
        wanted = WantedTackle(kind, fish_id)
        if pos := CheckIf(ScreenShot(), spec["tab"]):
            Press(pos)
            Sleep(1)
        score, held = MatchTackleName(ScreenShot(), kind)
        for candidate in TacklePreference(spec["items"], wanted, spec["default"]):
            if score >= BAIT_NAME_MIN_SCORE and held == candidate:
                logger.info(f"{kind} {candidate} is selected already (wanted {wanted}).")
                break
            if pos := CheckIf(ScreenShot(), spec["items"][candidate]["tileTemplate"], spec["tileRow"]):
                Press(pos)
                Sleep(1)
                score, held = MatchTackleName(ScreenShot(), kind)
                logger.info(f"{kind} selected: wanted {wanted}, tried {candidate}, now {held} (score {score:.2f}).")
                break
        else:
            logger.info(f"No {kind} of the preference list for {wanted} is held (selected: {held}, score {score:.2f}), keeping it.")
    def ChooseGear(fish_id):
        # The rig and the rod for the fish about to be fished, then the bait tab again (the window is left on it).
        ChooseTackle("rig", fish_id)
        ChooseTackle("rod", fish_id)
        if pos := CheckIf(ScreenShot(), "fishing/tab_bait"):
            Press(pos)
            Sleep(1)
    def ChooseBait():
        # In the open change-tackle window, select the held bait that goes for the most valuable fish (the later in
        # the species table, the more valuable). Each tile is tried in turn and its name read. Returns the fish
        # id for the bait left selected, None when no tile has a known bait.
        value_of = {species["id"]: rank for rank, species in enumerate(FISH_DATA["species"])}
        best = None # (value, tile index, fish id, template)
        for index in range(BAIT_TILE_COUNT):
            if not BaitsHeld(ScreenShot(), BaitTileRoi(index)):
                break
            PressBaitTile(index)
            score, name, template = MatchBaitName(ScreenShot())
            if score < BAIT_NAME_MIN_SCORE:
                logger.info(f"Bait tile {index}: not a known bait.")
                SaveDebugFrame(ScreenShot(), "unknown_bait", 10) # Cut its name template from this.
                continue
            logger.info(f"Bait tile {index}: {template.split('/')[-1]} -> {name}.")
            if best is None or value_of[name] > best[0]: # The first tile wins a tie.
                best = (value_of[name], index, name, template)
        PressBaitTile(best[1] if best else 0)
        run.current_bait = best[3].split('/')[-1] if best else None
        return best[2] if best else None
    def OpenTackleWindow():
        # Open the change-tackle window on its bait tab: the game opens it on the tab it was left on (the rig or the rod tab).
        Press(TACKLE_BUTTON)
        Sleep(2)
        if pos := CheckIf(ScreenShot(), "fishing/tab_bait"):
            Press(pos)
            Sleep(1)
    def ReadBaitSetup():
        # Open the change-tackle window, select the held bait for the most valuable fish, close the window. Returns
        # the fish id to fish for with it (a key of fish.baitTarget), None when no held bait is a known one.
        OpenTackleWindow()
        name = ChooseBait()
        if name is None:
            Press(TACKLE_CLOSE_BUTTON)
            Sleep(2)
            logger.info("The selected bait is not a known one, keeping the current setup.")
            return None
        bait_id = BAIT_ID_OF_NAME.get(run.current_bait)
        targets = BaitTargets(bait_id) if bait_id else [name]
        if len(targets) > 1:
            name = targets[run.target_turn.get(bait_id, 0) % len(targets)]
        ChooseGear(name) # The tackle depends on the fish, which is known only now.
        Press(TACKLE_CLOSE_BUTTON)
        Sleep(2)
        logger.info(f"Fish for {name} with the bait selected.")
        return name

    # ---- Where and how to cast ----
    def DrawDirection(species, avoid=None):
        # Draw the cell to cast at from the species' cells, a different one than avoid when there is one.
        cells = CastCells(species)
        run.fishing_cell = random.choice([cell for cell in cells if cell != avoid] or cells)
        run.fishing_direction, run.cast_range, run.cast_distance = run.fishing_cell
        run.view_swipes = FISHING_CAST["directionSwipes"][run.fishing_direction]
        run.skip_view_swipes = False # A new direction: the view has to be set again.
        run.casts_in_area = 0
    def DrawFishingSetup(fish_id):
        # Draw the water layer and the direction for a fish.
        run.casts_on_target = 0
        run.skip_view_swipes = False # A new bait, a new direction: the view has to be set again.
        species = FISH_SPECIES[fish_id]
        depth = species["depths"][0]
        run.fishing_depth = random.randint(depth["min_m"], depth["max_m"])
        DrawDirection(species)
        logger.info(f"Fishing for {fish_id}: water layer {run.fishing_depth} m, direction {run.fishing_direction}, cast {run.cast_range[0]}-{run.cast_range[1]} s.")
    def SwipeViewToDirection():
        # Swipe to the edge the direction is counted from, then back a few swipes (fish.cast in database.json).
        swipeToEdge = FISHING_CAST["swipeToEdge"]
        otherEdge = next(edge for edge in swipeToEdge if edge != run.view_swipes["to"])
        for i in range(FISHING_CAST["edgeSwipes"]):
            DeviceShell(swipeToEdge[run.view_swipes["to"]])
        for i in range(run.view_swipes["back"]):
            DeviceShell(swipeToEdge[otherEdge])
    def RotateTarget():
        # A bait that takes several fish: after some casts (about two per bait) go for the next one. True when the
        # target was changed; the water layer of the new target is set before the cast.
        targets = BaitTargets(BAIT_ID_OF_NAME[run.current_bait]) if BAIT_ID_OF_NAME.get(run.current_bait) else []
        if len(targets) <= 1 or run.casts_on_target < FISHING_CAST["speciesTurnCasts"]:
            return False
        bait_id = BAIT_ID_OF_NAME[run.current_bait]
        run.target_turn[bait_id] = run.target_turn.get(bait_id, 0) + 1
        previous = run.fishing_setup
        run.fishing_setup = targets[run.target_turn[bait_id] % len(targets)]
        logger.info(f"{FISHING_CAST['speciesTurnCasts']} casts done, changing the target to {run.fishing_setup}.")
        if any(WantedTackle(kind, previous) != WantedTackle(kind, run.fishing_setup) for kind in TACKLE_KINDS):
            OpenTackleWindow()
            ChooseGear(run.fishing_setup)
            Press(TACKLE_CLOSE_BUTTON)
            Sleep(2)
        DrawFishingSetup(run.fishing_setup)
        return True

    # ---- The bobber ----
    def BobberPosition(scn):
        # DEBUG LOG [FISHLOG]: where the bobber floats on the screen (x, y), None when it cannot be seen. The farther
        # the cast, the higher (smaller y) it floats.
        left, top = BOBBER_LANDING_ROI[0][0], BOBBER_LANDING_ROI[0][1]
        area = CutRoI(scn, BOBBER_LANDING_ROI)
        b, g, r = (area[:, :, i].astype(np.int16) for i in range(3))
        for x, y, *rest in Fishing_DetectBobber(area)[0]:
            # The shape template also fires on bright ripples (white, no red); a real bobber has a reddish head right at
            # it, a dark one in the far view (red only 5 above blue was enough on the recorded frames: 14..179 pixels, ripples 0).
            if (r > b + BOBBER_RED_EXCESS)[max(int(y) - 25, 0):int(y) + 25, max(int(x) - 25, 0):int(x) + 25].sum() >= BOBBER_MIN_RED_PIXELS:
                return (int(x) + left, int(y) + top)
        ys, xs = np.nonzero(r > b + BOBBER_RED_EXCESS) # The far bobber is small and dark; in this narrow strip anything redder than the water is it.
        if len(xs) < BOBBER_MIN_RED_PIXELS:
            return None
        return (int(xs.mean()) + left, int(ys.mean()) + top)
    def BobberWindow(strip):
        # The part of the bobber strip round the place the bobber landed; the whole strip when that is not known.
        if cast.landed is None:
            return strip
        x, y = cast.landed[0] - BOBBER_STRIP_ROI[0][0], cast.landed[1] - BOBBER_STRIP_ROI[0][1]
        window = strip[max(y - BOBBER_WINDOW_UP, 0):y + BOBBER_WINDOW_DOWN, max(x - BOBBER_WINDOW_HALF_W, 0):x + BOBBER_WINDOW_HALF_W]
        return window if window.size else strip
    def BobberGone(scn):
        area = CutRoI(scn, BOBBER_STRIP_ROI)
        return Fishing_DetectBobber(area)[0] == [] and not Fishing_BobberVisible(BobberWindow(area))
    def CaptureFrame():
        # One raw screenshot (the same call as ScreenShot, without the foreground check), cut at once to the bobber strip, to the
        # corner where the reel-in button shows and to the reel control. None when it failed.
        command = [GetADBPath(setting), "-s", setting._ADBDEVICE.serial, "exec-out",
                   "screencap 2>/dev/null" if runtimeContext._SKIP_SCREENSHOT_WARNING else "screencap"]
        raw = subprocess.run(command, capture_output=True, timeout=15, creationflags=CREATE_NO_WINDOW).stdout
        if len(raw) < 12:
            return None
        width, height, underscore = struct.unpack("<III", raw[:12])
        if not (0 < width <= 16384 and 0 < height <= 16384) or len(raw) - 12 < width * height * 4:
            return None
        image = np.frombuffer(raw, np.uint8, count=width * height * 4, offset=12).reshape((height, width, 4))
        if (height, width) == (900, 1600):
            image = image.transpose(1, 0, 2)
        if image.shape[:2] != (1600, 900):
            return None
        sx, sy, sw, sh = BOBBER_STRIP_ROI[0]
        bx, by, bw, bh = WAIT_BUTTON_ROI[0]
        kx, ky, kw, kh = REEL_CONTROL_ROI[0]
        return (cv2.cvtColor(image[sy:sy + sh, sx:sx + sw], cv2.COLOR_RGBA2BGR),
                cv2.cvtColor(image[by:by + bh, bx:bx + bw], cv2.COLOR_RGBA2BGR),
                cv2.cvtColor(image[ky:ky + kh, kx:kx + kw], cv2.COLOR_RGBA2BGR))
    def StartBiteWatch():
        # While the line is in the water, workers keep taking screenshots (several at once, taking and transferring is the slow
        # part) and one analyzer thread reads the bobber on them in the order they were taken. What it sees is left in
        # watch.bite (the newest "gone" beats a "sinking") and wakes the waiting loop at once.
        watch = SimpleNamespace(stop=threading.Event(), frames=queue.Queue(), bite=None, bite_event=threading.Event(),
                                usual=None, on_screen=True, last_frame_at=time.time(), reeling=False)
        button = LoadTemplateImage("fishing/striking")
        def Stopped():
            return watch.stop.is_set() or GlobalStopEvent.is_set()
        def Capture(delay):
            time.sleep(delay)
            while not Stopped():
                started = time.time()
                try:
                    frame = CaptureFrame()
                except Exception as error:
                    logger.debug(f"[FISHLOG] bobber screenshot failed: {error}") # DEBUG LOG [FISHLOG]
                    frame = None
                if frame is None:
                    time.sleep(0.3)
                    continue
                watch.frames.put((started, frame))
        def Analyze():
            last_started, misses = 0, 0
            while not Stopped():
                try:
                    started, (strip, corner, control) = watch.frames.get(timeout=0.2)
                except queue.Empty:
                    continue
                if started < last_started: # An older frame that arrived late.
                    continue
                last_started = started
                watch.last_frame_at = time.time()
                watch.reeling = Fishing_IsReeling(control, (REEL_CONTROL_ROI[0][0], REEL_CONTROL_ROI[0][1]))
                if cv2.matchTemplate(corner, button, cv2.TM_CCOEFF_NORMED).max() < 0.8:
                    misses += 1
                    if misses >= 2: # Not the waiting screen any more (a fish on, a dialog): the main loop takes over.
                        watch.on_screen = False
                    continue
                misses = 0
                pixels = Fishing_BobberColorPixels(BobberWindow(strip))
                gone = Fishing_DetectBobber(strip)[0] == [] and pixels < BOBBER_MIN_COLOR_PIXELS
                usual = float(np.median(cast.bobber_pixels)) if len(cast.bobber_pixels) >= 5 else None
                sinking = usual is not None and not gone and pixels < PROBE_SINK_FRACTION * usual
                cast.trace.append((time.time(), pixels, gone)) # DEBUG LOG [FISHLOG]
                if usual is not None and abs(pixels - usual) > 0.15 * usual: # DEBUG LOG [FISHLOG]
                    logger.debug(f"[FISHLOG] bobber pixels {pixels} (usual {usual:.0f}) at {time.time() - cast.started_at:.0f}s") # DEBUG LOG [FISHLOG]
                if (sinking or gone) and not cast.sink_counted and time.time() - cast.last_lift_at >= PROBE_COOLDOWN_S: # Not the dip our own lift just made.
                    cast.sink_counted = True
                    cast.sink_times.append(time.time())
                if not sinking and not gone:
                    cast.bobber_pixels.append(pixels)
                    if usual is None or pixels >= PROBE_RECOVER_FRACTION * usual:
                        cast.probed_this_dip = False
                        cast.sink_counted = False
                watch.usual = usual
                if gone or sinking:
                    if watch.bite is None or (gone and watch.bite.kind == "sinking"):
                        watch.bite = SimpleNamespace(kind="gone" if gone else "sinking", pixels=pixels, usual=usual)
                    watch.bite_event.set()
        for k in range(BITE_CAPTURE_WORKERS):
            threading.Thread(target=Capture, args=(k * BITE_CAPTURE_STAGGER_S,), daemon=True).start()
        threading.Thread(target=Analyze, daemon=True).start()
        return watch
    def WatchSinkingBobber(watch):
        # The bobber is dipping: wait for the analyzer to see it gone.
        end = time.time() + SINKING_WATCH_S
        while time.time() < end and watch.on_screen and not GlobalStopEvent.is_set():
            bite = watch.bite
            if bite is not None and bite.kind == "gone":
                watch.bite = None
                watch.bite_event.clear()
                return True
            time.sleep(0.05)
        return False
    def SecondsSinceVibration():
        # The game vibrates when a fish touches the bait. Android keeps the recent vibrations with their start
        # time on the device clock, so compare with the device's own clock. None when there is none.
        lines = DeviceShell(f"date '+%m-%d %H:%M:%S'; dumpsys vibrator_manager | grep 'opPkg: {GAME_PACKAGE}'")
        if not lines:
            return None
        lines = lines.splitlines()
        year = time.localtime().tm_year
        now = time.mktime(time.strptime(f"{year}-{lines[0].strip()}", "%Y-%m-%d %H:%M:%S"))
        starts = [time.mktime(time.strptime(f"{year}-{m.group(1)}", "%Y-%m-%d %H:%M:%S")) + float(m.group(2))
                  for m in (re.search(r"startTime: (\d\d-\d\d \d\d:\d\d:\d\d)(\.\d+)", line) for line in lines[1:]) if m]
        return now - max(starts) if starts else None
    # ---- Walking between the town and the lake ----
    def leaveFishingToTown():
        # Quit the fishing screen, walk to the dungeon exit and return to town.
        RestartableSequenceExecution(
            lambda: FindCoordsOrElseExecuteFallbackAndWait("dungFlag",["fishing/quit","return",],1)
            )
        RestartableSequenceExecution(
            lambda: StateDungeon([TargetInfo("position","右上",[818,928])])
            )
        if CheckIf(ScreenShot(),"intoWorldMap"):
            Press([50,1535])
        FindCoordsOrElseExecuteFallbackAndWait("Inn",["return",[1,1]],1)
    def walkToFishSpot(continuing = False):
        # continuing: the party is already inside the dungeon (it came back from digging worms).
        RestartableSequenceExecution(
            lambda: StateDungeon([TargetInfo("position","右上",[339,555])], continuing=continuing)
            )
        StartFishingHere()
    def StartFishingHere():
        # The party stands at the lake: tap the fish icon in front of it (a step forward) and press "fish", then wait until
        # the cast screen is there (the screen changes only after a moment, and the dungeon screen it leaves must not be
        # taken for a screen to walk on).
        RestartableSequenceExecution(
            lambda: Press(FindCoordsOrElseExecuteFallbackAndWait("fishing/startfishing",["mapFlag", "input swipe 450 900 450 600", [450,500]],1))
            )
        for underscore in range(FISHING_SCREEN_WAIT_S):
            if CheckIf(ScreenShot(), "fishing/cast"):
                return
            Sleep(1)
    def goToFishing():
        quest._EOT = [
            ["town", "EOT"],
            ["L1", "DH", "input swipe 650 250 650 900"],
            ["L2", "DH-R6", "input swipe 650 250 650 900"]
        ]
        RestartableSequenceExecution(
            lambda: StateEoT()
            )
        walkToFishSpot()

    # ---- Out of bait ----
    def SwapBait():
        # Another bait may still be held: open the tackle window, pick the best held bait and close the window.
        run.bait_swaps += 1
        run.bait_read = False
        logger.info("尝试在更换钓具里换一种鱼饵.")
        OpenTackleWindow()
        if BaitsHeld(ScreenShot()):
            ChooseBait()
        else:
            logger.info("No bait is held: the row of held baits is empty.")
            run.bait_swaps = 2 # Nothing to swap to, the next pass digs worms.
        Press(TACKLE_CLOSE_BUTTON)
        Sleep(2)
    def DigWormsAndGoBack():
        # Dig worms at both spots next to the lake and fish on with them. False when no spot had a light spot.
        run.worm_rounds_done += 1
        logger.info(f"All baits are used up, digging worms (round {run.worm_rounds_done}).")
        RestartableSequenceExecution(
            lambda: FindCoordsOrElseExecuteFallbackAndWait("dungFlag",["fishing/quit","return",],1)
            )
        if not DigWormsRound(continuing=True):
            logger.info("No light spot at either spot, going back to town to buy bait.")
            return False
        logger.info("Worms dug, back to fishing.")
        run.bait_read = False
        RestartableSequenceExecution(
            lambda: walkToFishSpot(continuing=True)
            )
        return True
    def HandleOutOfBait(scn):
        # The fishing screen shows no bait left: swap to another held bait, else dig worms while dig rounds are
        # left, else go back to town (the town handler buys bait and walks back to the lake).
        # Returns False when the screen only looked like it (the bait count is still readable).
        def _baitScore(name):
            # A language may ship only the "x0" template; a digit template it lacks scores 0.
            try:
                return CheckHow(scn,f"fishing/{name}",[[530,1469,120,120]])
            except FileNotFoundError:
                return 0
        nobait = _baitScore("nobait")
        if not ((nobait > _baitScore("8bait")) and (nobait > _baitScore("9bait")) and (nobait > _baitScore("6bait"))):
            return False
        logger.info("没有鱼饵了...")
        if run.bait_swaps < 2:
            SwapBait()
            return True
        if (not setting.ACTIVE_DIG_WORMS) or (0 <= setting.DIG_WORMS_ROUNDS <= run.worm_rounds_done):
            logger.info("All baits are used up and no dig round is left, going back to town to buy bait.")
        elif DigWormsAndGoBack():
            run.bait_swaps = 0
            return True
        RestartableSequenceExecution(
            lambda: leaveFishingToTown()
            )
        run.bait_swaps = 0
        return True

    # ---- Handlers: each takes the screenshot and returns True when it knew the screen and acted on it ----
    def HandleRetry(scn):
        # Disconnected, or the game is starting again: press through to the game.
        if not TryPressRetry(scn):
            return False
        logger.info("网络故障, 重试中......")
        Sleep(1)
        return True
    def HandleLakeShore(scn):
        # The dungeon screen (the exit icon at the top right) is not a fishing screen: the task started on it, or the game
        # was logged in again and the party stands at the lake with the fishing screen closed. With the fish icon in front
        # of the party go straight into the fishing screen, else walk to the lake first.
        if not CheckIf(scn,"dungFlag",[[833-50, 287-50,100,100]]):
            return False
        if CheckIf(scn,"fishing/fishspot"):
            logger.info("The fish icon is in front of the party, going into the fishing screen.")
            StartFishingHere()
            run.bait_read = False
            return True
        # No icon: the party may be away from the lake, or a screen change is under way. Look a few more times first.
        for underscore in range(LAKE_SHORE_LOOKS):
            Sleep(1)
            if not CheckIf(ScreenShot(), "dungFlag", [[833-50, 287-50,100,100]]):
                return True # The screen changed meanwhile, the next round looks at the new one.
        logger.info("On the dungeon screen away from the lake, walking to it and going into the fishing screen.")
        RestartableSequenceExecution(
            lambda: walkToFishSpot(continuing=True)
            )
        run.bait_read = False
        return True
    def HandleTown(scn):
        if not CheckIf(scn, "Inn"):
            return False
        # Every start from town buys bait on the way (a stack of 50; what the bait box cannot take goes to the warehouse).
        try:
            StateRestockBait()
        except (RestartSignal, StopRequested):
            raise
        except Exception as e:
            logger.error(f"Buying bait failed, fishing on without it: {e}")
        RestartableSequenceExecution(
            lambda: goToFishing()
            )
        run.bait_read = False
        run.bait_swaps = 0
        run.skip_view_swipes = False # Going to town and back keeps the water layer the game was set to.
        return True
    def HandleTimeLeap(scn):
        if not CheckIf(scn, "accept_death_cursedWheel_timeLeap",[[334, 1372, 231, 78]]):
            return False
        RestartableSequenceExecution(
            lambda: CursedWheelTimeLeap(chapter="cursedwheel_dhi", target="BeautifulOre")
        )
        Sleep(30)
        TeleportFromCityToWorldLocation("City_DHI", "input swipe 54 1346 302 1571")
        Sleep(3)
        return True

    # -- The cast screen: nothing in the water, cast --
    def StartCast(hold_seconds, skipped_swipes):
        # Throw the line and reset the state of the cast.
        DeviceShell(f"input swipe 400 1200 450 1250 {int(hold_seconds * 1000)}")
        cast.started_at = cast.last_lift_at = cast.vibration_floor = time.time()
        cast.hold_seconds = hold_seconds
        cast.bobber_pixels = []; cast.probed_this_dip = False; cast.vibrated = False; cast.sink_times = []; cast.sink_counted = False
        cast.trace.clear(); cast.vib_times = []
        cast.seen_vibration_age = None; cast.bobber_was_gone = False; cast.lifts = cast.pulls = 0 # DEBUG LOG [FISHLOG]
        cast.first_pull_at = None
        logger.info(f"[FISHLOG] cast: fish={run.fishing_setup} bait={run.current_bait} depth={run.fishing_depth}m hold={hold_seconds:.1f}s dir={run.fishing_direction}#{run.casts_in_area} view={run.view_swipes} skipSwipes={skipped_swipes} techniques={FISH_SPECIES[run.fishing_setup]['techniques']}") # DEBUG LOG [FISHLOG]
    def CheckLanding():
        # Where the bobber landed. A cast that fell near for a fish that is not found near is reeled in at once.
        cast.landed = BobberPosition(ScreenShot())
        logger.info(f"[FISHLOG] landed: hold={cast.hold_seconds:.1f}s dir={run.fishing_direction} bobber={cast.landed}") # DEBUG LOG [FISHLOG]
        wants_near = any(area["distance"] == "near" for area in FISH_SPECIES[run.fishing_setup]["bestAreas"])
        landed_near = cast.landed is not None and cast.landed[1] >= NEAR_LANDING_MIN_Y
        run.recast_at_once = landed_near and not wants_near
    def CastRod():
        run.casts_on_target += 1
        if run.casts_in_area >= FISHING_CAST["castsPerArea"]:
            DrawDirection(FISH_SPECIES[run.fishing_setup], avoid=run.fishing_cell)
            logger.info(f"Moving the cast to {run.fishing_direction} ({run.cast_range[0]}-{run.cast_range[1]} s) after {FISHING_CAST['castsPerArea']} casts in one area.")
        run.casts_in_area += 1
        skipped_swipes = run.skip_view_swipes # DEBUG LOG [FISHLOG]
        if skipped_swipes:
            logger.info("Casting again after the timeout: the view has not moved, no swipes.")
        else:
            SwipeViewToDirection()
        run.skip_view_swipes = False
        Sleep(1)
        hold_seconds = random.uniform(*run.cast_range)
        logger.info(f"Casting, holding {hold_seconds:.1f} s ({run.cast_distance}).")
        run.bait_swaps = 0
        StartCast(hold_seconds, skipped_swipes)
        Sleep(5)
        CheckLanding()
        Sleep(5)
    def HandleCastScreen(scn):
        if not CheckIf(scn, "fishing/cast", CAST_BUTTON_ROI):
            return False
        if not run.bait_read:
            # Before the first cast, and after the bait changed: read the bait.
            fish_id = ReadBaitSetup()
            run.bait_read = True
            if fish_id is None and run.fishing_setup is None:
                fish_id = FISH_DATA["defaultTarget"] # Unknown bait on the very first look.
            if fish_id is not None:
                run.fishing_setup = fish_id
                DrawFishingSetup(fish_id)
            return True
        if run.applied_depth != run.fishing_depth:
            logger.info(f"设置水层: {run.fishing_depth}m.")
            SetFishingDepth(run.fishing_depth, run.applied_depth)
            run.applied_depth = run.fishing_depth
            return True
        if CheckIf(scn,"fishing/nobait",[[530,1469,120,120]]) and HandleOutOfBait(scn):
            return True
        if RotateTarget():
            return True
        CastRod()
        return True

    # -- The waiting screen: the line is in the water, wait for a bite and pull --
    def LiftRod():
        DeviceShell(LIFT_SWIPE)
    def ReelInCast(pos, view_moved=True):
        # Reel the line in to cast again; the cancelled cast counts as a failed one. view_moved: whether the view moved since the cast.
        run.failed += 1
        run.skip_view_swipes = not view_moved # Cancelling the cast does not move the view.
        Press(pos)
        Sleep(5)
    def PullRod(elapsed, since, big_hook, watch):
        cast.pulls += 1 # DEBUG LOG [FISHLOG]
        logger.debug(f"[FISHLOG] pull #{cast.pulls} at {elapsed:.0f}s, lifts so far {cast.lifts}, last vibration {since if since is None else round(since)}s ago, vibrated since last pull/cast={since is not None and since < time.time() - cast.vibration_floor}") # DEBUG LOG [FISHLOG]
        logger.info("拉杆!")
        now = time.time() # DEBUG LOG [FISHLOG]
        logger.debug("[FISHLOG] pull trace (s before the pull: bobber pixels, G = gone): " + " ".join(f"{t - now:.1f}:{'G' if g else p}" for t, p, g in list(cast.trace)[-14:]) + f" | vibrations (s before the pull): {[round(v - now, 1) for v in cast.vib_times[-5:]]}") # DEBUG LOG [FISHLOG]
        run.skip_view_swipes = False # Pulling and reeling move the view.
        if cast.first_pull_at is None:
            cast.first_pull_at = time.time()
        if big_hook:
            # Big hook (a fish with a hard mouth): press the rod down first, then pull it up hard.
            logger.debug("[FISHLOG] big hook: slide down, then up") # DEBUG LOG [FISHLOG]
            DeviceShell("input swipe 450 700 450 1000 300; input swipe 450 1000 450 50 100")
        else:
            DeviceShell("input swipe 450 700 450 50 100")
        pulled_at = cast.vibration_floor = time.time()
        # Wait for the reel control to come up (the watch threads see it), then press the stick on it: a press that began before
        # the control was there did not turn the reel at all (the fish stayed where it was for minutes). With no fish on, nothing
        # was pressed and nothing has to be let go.
        while time.time() - pulled_at < PULL_HOOK_WAIT_S and not GlobalStopEvent.is_set():
            if watch.reeling:
                DeviceShell(f"input motionevent DOWN {REEL_CIRCLE[0][0]} {REEL_CIRCLE[0][1]}")
                run.finger_held = True
                logger.debug(f"[FISHLOG] pull #{cast.pulls} hooked: reel screen {time.time() - pulled_at:.1f}s after the pull") # DEBUG LOG [FISHLOG]
                return
            time.sleep(0.03)
        logger.debug(f"[FISHLOG] pull #{cast.pulls} missed: no reel screen within {PULL_HOOK_WAIT_S} s") # DEBUG LOG [FISHLOG]
    def PullOnSink(elapsed, since, big_hook, watch):
        # The bobber is gone: pull. A hard-mouthed fish bites by sinking the bobber for a while and letting it pop back:
        # pull only when the bobber is still under after BIG_HOOK_SINK_S, a dip that comes right back is waited out.
        if big_hook:
            Sleep(BIG_HOOK_SINK_S)
            if not BobberGone(ScreenShot()):
                logger.debug(f"[FISHLOG] bobber dipped and came back within {BIG_HOOK_SINK_S} s at {elapsed:.0f}s, waiting on") # DEBUG LOG [FISHLOG]
                return False
        PullRod(elapsed, since, big_hook, watch)
        return True
    def HandleWaitScreen(scn):
        # The line is in the water. This loop stays until the waiting screen is gone or a step ends it: the bobber is watched
        # all the time by the watch threads (a bite wakes the loop at once), and the loop itself only does what is a matter of
        # time (vibration, lifts, give-ups), not a trip through every handler of the main loop.
        if not (pos := CheckIf(scn, "fishing/striking", WAIT_BUTTON_ROI)):
            return False
        watch = StartBiteWatch()
        try:
            while WaitStep(pos, watch):
                watch.bite_event.wait(WAIT_ROUND_S)
                if not watch.on_screen or time.time() - watch.last_frame_at > 5:
                    break
        finally:
            watch.stop.set()
        if run.finger_held:
            # The pull hooked a fish and holds the stick: reel at once, not after a trip through the main loop.
            ReelIn(REEL_START_TIP_Y)
        return True
    def WaitStep(pos, watch):
        # One look at the line in the water. True: keep waiting, False: this wait is over (the main loop takes over).
        if run.fishing_setup is None:
            # The task started with the line already in the water: nothing is known about the bait yet. Reel in (no
            # failed cast) and read the bait on the cast screen.
            logger.info("The line is in the water at the start, reeling in to read the bait first.")
            Press(pos)
            Sleep(5)
            return False
        if run.recast_at_once:
            run.recast_at_once = False
            logger.info("The bobber landed too near for this fish, reeling in to cast again.")
            logger.debug(f"[FISHLOG] near landing recast: bobber {cast.landed}, hold {cast.hold_seconds:.1f}s") # DEBUG LOG [FISHLOG]
            ReelInCast(pos, view_moved=False)
            return False
        if cast.first_pull_at is not None and time.time() - cast.first_pull_at > GIVE_UP_AFTER_PULL_S:
            logger.info(f"Still not hooked {GIVE_UP_AFTER_PULL_S} s after the pull, reeling in to start over.")
            logger.debug(f"[FISHLOG] gave up after pull: {time.time() - cast.started_at:.0f}s after cast, pulls {cast.pulls}, lifts {cast.lifts}") # DEBUG LOG [FISHLOG]
            cast.first_pull_at = None
            ReelInCast(pos)
            return False
        if time.time() - cast.started_at > GIVE_UP_AFTER_CAST_S:
            logger.info("Nothing after 3 minutes, starting over.")
            logger.debug(f"[FISHLOG] timeout: pulls {cast.pulls}, lifts {cast.lifts}") # DEBUG LOG [FISHLOG]
            ReelInCast(pos, view_moved=False)
            return False
        elapsed = time.time() - cast.started_at # DEBUG LOG [FISHLOG]
        techniques = dict(FISH_SPECIES[run.fishing_setup]["techniques"]) # What the fish reacts to (database.json fish.species.*.techniques).
        bite = watch.bite # What the bobber watch saw since the last step: gone, sinking, or nothing.
        watch.bite = None
        watch.bite_event.clear()
        gone = bite is not None and bite.kind == "gone"
        sinking = bite is not None and bite.kind == "sinking"
        pixels, usual = (bite.pixels, bite.usual) if bite is not None else (None, watch.usual)
        hook_sink = FISH_SPECIES[run.fishing_setup].get("earlyHookSink") # The fish that shows its bite by dipping the bobber again and again: hook on this dip.
        real_sinks = sum(1 for dip in cast.sink_times if any(abs(dip - vibration) <= SINK_VIBRATION_WINDOW_S for vibration in cast.vib_times)) # Only a dip next to a vibration is a fish; the rest is water and our own lifts.
        if techniques["early_hook"] and hook_sink and real_sinks >= hook_sink:
            # Early hook on the Nth dip of the bobber: a big hook for a hard-mouthed fish, else a plain pull.
            logger.debug(f"[FISHLOG] early hook on bobber dip #{real_sinks} (of {len(cast.sink_times)} seen) at {elapsed:.0f}s") # DEBUG LOG [FISHLOG]
            cast.sink_times = []
            PullRod(elapsed, None, techniques["big_hook"], watch) # The vibration age is only logged by PullRod and not read yet at this point.
            return False
        if techniques["probe"] and sinking and not cast.probed_this_dip and time.time() - cast.last_lift_at >= PROBE_COOLDOWN_S:
            # Probe: lift the rod gently when the bobber starts to sink, at most every PROBE_COOLDOWN_S and only after it was back in place.
            cast.probed_this_dip = True
            cast.last_lift_at = time.time()
            LiftRod()
            logger.debug(f"[FISHLOG] probe lift at {elapsed:.0f}s, bobber pixels {pixels} of usual {usual:.0f}") # DEBUG LOG [FISHLOG]
            return True
        if techniques["lure"] and not (gone or sinking) and time.time() - cast.last_lift_at >= LIFT_INTERVAL_S: # Lure: lift the rod gently before any bite to move the bobber (never while it is sinking or gone).
            LiftRod()
            cast.last_lift_at = time.time()
            cast.lifts += 1 # DEBUG LOG [FISHLOG]
            logger.debug(f"[FISHLOG] gentle lift #{cast.lifts} at {elapsed:.0f}s") # DEBUG LOG [FISHLOG]
            Sleep(1)
            return True
        since = SecondsSinceVibration()
        newest_vibration = since is not None and (cast.seen_vibration_age is None or since < cast.seen_vibration_age - 1)
        if newest_vibration: # DEBUG LOG [FISHLOG]
            cast.vib_times.append(time.time() - since)
            logger.debug(f"[FISHLOG] vibration at {elapsed - since:.0f}s after cast (now {elapsed:.0f}s), bobber gone={gone}") # DEBUG LOG [FISHLOG]
        if since is not None and since < elapsed:
            cast.vibrated = True
        if not cast.vibrated and elapsed > NO_VIBRATION_GIVE_UP_S and cast.pulls == 0:
            logger.info(f"No vibration {elapsed:.0f}s after the cast, casting again.")
            logger.debug(f"[FISHLOG] no vibration give-up: lifts {cast.lifts}") # DEBUG LOG [FISHLOG]
            ReelInCast(pos, view_moved=False)
            return False
        give_up_s = FISH_SPECIES[run.fishing_setup].get("giveUpAfterVibrationS", FISHING_CAST["giveUpAfterVibrationS"])
        if give_up_s and cast.vibrated and cast.pulls == 0 and since is not None and give_up_s < since < elapsed:
            logger.info(f"The last vibration was {since:.0f}s ago and the bobber never sank enough to pull, the bait is probably eaten, casting again.")
            logger.debug(f"[FISHLOG] vibration give-up: {elapsed:.0f}s after cast, lifts {cast.lifts}") # DEBUG LOG [FISHLOG]
            ReelInCast(pos, view_moved=False)
            return False
        if techniques["early_hook"] and not hook_sink and newest_vibration and since < elapsed and not gone:
            # Early hook: lift the rod gently as soon as the game vibrates, before the bobber shows a bite.
            LiftRod()
            cast.last_lift_at = time.time()
            logger.debug(f"[FISHLOG] early hook on vibration at {elapsed:.0f}s") # DEBUG LOG [FISHLOG]
            cast.seen_vibration_age = since
            Sleep(1)
            return True
        cast.seen_vibration_age = since # DEBUG LOG [FISHLOG]
        if sinking:
            gone = WatchSinkingBobber(watch)
        if gone != cast.bobber_was_gone: # DEBUG LOG [FISHLOG]
            logger.debug(f"[FISHLOG] bobber {'sunk' if gone else 'back'} at {elapsed:.0f}s, vibration {since if since is None else round(since)}s ago") # DEBUG LOG [FISHLOG]
            cast.bobber_was_gone = gone # DEBUG LOG [FISHLOG]
        # The bobber has sunk: pull. (The vibration is only logged for now, it does not gate the pull.)
        if gone and PullOnSink(elapsed, since, techniques["big_hook"], watch):
            return False
        if time.time() - run.wait_log_at > 30:
            logger.info("等待着猎物...")
            run.wait_log_at = time.time()
        return True

    # -- The catch screen --
    def LogCatch(scn):
        # Count the fish and report the run so far.
        run.fish += 1
        cast_to_catch = time.time() - cast.started_at # DEBUG LOG [FISHLOG]
        cast.started_at = 0
        counts_before = dict(run.fishinfo) # DEBUG LOG [FISHLOG]
        info = CollectFishInfo(scn)
        got = next((name for name in run.fishinfo if run.fishinfo[name] > counts_before.get(name, 0)), "?") # DEBUG LOG [FISHLOG]
        logger.info(f"[FISHLOG] caught {got} size {run.last_fish_size} (target {run.fishing_setup}, hit={run.fishing_setup is not None and got == FISH_SPECIES[run.fishing_setup].get('catchTemplate')}) {cast_to_catch:.0f}s after cast, pulls {cast.pulls}, lifts {cast.lifts}") # DEBUG LOG [FISHLOG]
        summary_events = dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {})
        summary_events.update(run.fishinfo)
        elapsed = time.time() - run.start_time
        logger.info(
            f"已完成{run.fish}次\"{setting.FARM_TARGET_TEXT}\", 失败{run.failed}次.\n累计用时{elapsed:.2f}秒, 平均每条鱼用时{elapsed/run.fish:.2f}秒.\n{info}",
            summary=True,
            summary_data={
                "total_time": round(elapsed, 2),
                "complete_times": run.fish,
                "col_2_text": "-",
                "col_2_counter": 0,
                "col_2_total_time": 0,
                "col_3_text": "-",
                "col_3_counter": 0,
                "col_3_total_time": 0,
            },
            summary_events=summary_events,
        )
    def HandleCatchScreen(scn):
        if not Press(CheckIf(scn, "fishing/CloseFishInfo", CATCH_BUTTON_ROI)):
            return False
        LogCatch(scn)
        Sleep(5)
        return True

    # -- The reel screen: the fish is on, turn the stick --
    def ReleaseStick():
        # Lift the finger for REEL_RELEASE_S and press the stick again at the start of the circle, all in one adb command
        # so the time is exact.
        x, y = REEL_CIRCLE[0]
        DeviceShell(f"input motionevent UP {x} {y}; sleep {REEL_RELEASE_S}; input motionevent DOWN {x} {y}")
    def ReelUntilLost(start_tip, by_tension):
        # Two jobs run side by side. The watcher thread keeps taking fresh screenshots and publishes the rod tip height (the
        # tension) and whether the reel control is still there. This thread only turns the stick and looks at the newest
        # reading as often as the tension calls for: with a slack rod a whole circle goes out in one adb command and the
        # reading is looked at after it; with a tight rod the reading is looked at after every point, and the slower the
        # tighter. Bent hard: hold the finger still until it eases; bent very hard or out of the screen: lift the finger so
        # the fish takes line. Reel until the reel control is gone, however long it takes. Returns when the reel started and
        # the last (seconds, rod tip height) pairs of the reel. start_tip: the rod tip height known at the start.
        reel_started = time.time()
        recent_reel_frames = deque(maxlen=8) # DEBUG LOG [FISHLOG]
        tension = SimpleNamespace(tip=start_tip, seq=0, reeling=True, frame=None)
        stop_watching = threading.Event()
        def Watch():
            sampled = set() # TEMPORARY [FISHLOG] calibration: which kinds of rod tip reading were saved during this reel.
            missing = 0
            try:
                while not (stop_watching.is_set() or GlobalStopEvent.is_set()):
                    frame = ScreenShot()
                    if frame is None or not Fishing_IsReeling(frame):
                        missing += 1
                        if missing >= REEL_GONE_FRAMES:
                            tension.reeling = False
                            return
                        continue
                    missing = 0
                    rod_tip_y = Fishing_RodTipY(frame)
                    # TEMPORARY [FISHLOG] calibration: one frame per kind of reading and reel (the newest 10 of each are kept), to
                    # tell a rod bent too hard (rod still in the top right corner) from one gone slack (no rod up there).
                    kind = "none" if rod_tip_y is None else "high" if rod_tip_y >= 1000 else "low" if rod_tip_y < REEL_RELEASE_TIP_Y else None
                    if kind and kind not in sampled:
                        sampled.add(kind)
                        SaveDebugFrame(frame, f"reeltip_{kind}", 10) # TEMPORARY [FISHLOG] calibration
                    tension.frame = frame # TEMPORARY [FISHLOG] calibration
                    tension.tip = rod_tip_y
                    tension.seq += 1
                    recent_reel_frames.append((time.time() - reel_started, rod_tip_y)) # DEBUG LOG [FISHLOG]
                    logger.debug(f"[FISHLOG] reel {time.time() - reel_started:.0f}s rod tip {rod_tip_y}") # DEBUG LOG [FISHLOG]
            except StopRequested:
                pass
            except Exception:
                logger.exception("The tension watcher failed, ending the reel.")
                tension.reeling = False
        def WaitNewReading(seq):
            # After the finger was lifted: wait for a reading taken after it (the control may also be gone by then).
            end = time.time() + REEL_FRESH_TIMEOUT_S
            while tension.reeling and tension.seq == seq and time.time() < end and not GlobalStopEvent.is_set():
                time.sleep(0.05)
        watcher = threading.Thread(target=Watch, daemon=True)
        watcher.start()
        point = 0 # Next point of the circle.
        try:
            while tension.reeling and not GlobalStopEvent.is_set():
                rod_tip_y, seq = tension.tip, tension.seq
                if rod_tip_y is None or rod_tip_y < REEL_RELEASE_TIP_Y:
                    # Bent too hard, or out of the screen: let the fish take line instead of holding against it, once for every
                    # new reading (a reading is some 0.6 s old, a second lift on the same one would only let out more line), as
                    # often as the readings say so.
                    if tension.frame is not None: # TEMPORARY [FISHLOG] calibration: the frame the release was decided on, and the one after it.
                        SaveDebugFrame(tension.frame, "release_before", 30)
                    ReleaseStick()
                    point = 0
                    logger.debug(f"[FISHLOG] released the stick, rod tip was {rod_tip_y}") # DEBUG LOG [FISHLOG]
                    time.sleep(REEL_RELEASE_GAP_S)
                    # Pull again at once: keep turning slowly until a reading taken after the lift arrives, then judge the tension.
                    end = time.time() + REEL_FRESH_TIMEOUT_S
                    while tension.reeling and tension.seq == seq and time.time() < end and not GlobalStopEvent.is_set():
                        x, y = REEL_CIRCLE[point]
                        DeviceShell(f"input motionevent MOVE {x} {y}")
                        point = (point + 1) % len(REEL_CIRCLE)
                        time.sleep(REEL_POINT_DELAY_SLOW_S)
                    if tension.frame is not None: # TEMPORARY [FISHLOG] calibration
                        SaveDebugFrame(tension.frame, "release_after", 30)
                        logger.debug(f"[FISHLOG] after the release the rod tip reads {tension.tip}") # DEBUG LOG [FISHLOG]
                    continue
                elif rod_tip_y < ROD_TOO_BENT_TIP_Y:
                    WaitNewReading(seq) # Held still until the tension eases.
                    continue
                delay = ReelPointDelay(rod_tip_y, by_tension)
                if delay == REEL_POINT_DELAY_FAST_S:
                    # Slack: one whole circle in one adb command, then the newest reading.
                    DeviceShell("; ".join(f"input motionevent MOVE {x} {y}; sleep {REEL_CHAIN_SLEEP_S}" for x, y in (REEL_CIRCLE[(point + k) % len(REEL_CIRCLE)] for k in range(len(REEL_CIRCLE)))))
                else:
                    x, y = REEL_CIRCLE[point]
                    DeviceShell(f"input motionevent MOVE {x} {y}")
                    point = (point + 1) % len(REEL_CIRCLE)
                    time.sleep(delay)
        finally:
            stop_watching.set()
            watcher.join(timeout=5)
        return reel_started, recent_reel_frames
    def LogReelResult(reel_started, recent_reel_frames):
        # DEBUG LOG [FISHLOG]: the reel ended; with no catch screen within 6 s the line broke or the fish got away.
        reel_seconds = time.time() - reel_started
        caught_screen = resumed = False
        for underscore in range(6):
            Sleep(1)
            after = ScreenShot()
            if CheckIf(after, "fishing/CloseFishInfo"):
                caught_screen = True
                break
            if Fishing_IsReeling(after): # The reel screen only flickered: the main loop reels on.
                resumed = True
                break
        if resumed:
            logger.debug(f"[FISHLOG] reel screen flickered after {reel_seconds:.0f}s, reeling goes on") # DEBUG LOG [FISHLOG]
        elif caught_screen:
            logger.info(f"[FISHLOG] reel ended after {reel_seconds:.0f}s with a catch") # DEBUG LOG [FISHLOG]
        else:
            logger.info(f"[FISHLOG] reel ended after {reel_seconds:.0f}s WITHOUT a catch (line broke or fish escaped), rod tips {[frame[1] for frame in recent_reel_frames]}") # DEBUG LOG [FISHLOG]
    def ReelIn(start_tip):
        # The fish is on: reel it in (the stick is held already when the pull saw the reel control come up), then report.
        cast.first_pull_at = None
        if not run.finger_held:
            DeviceShell(f"input motionevent DOWN {REEL_CIRCLE[0][0]} {REEL_CIRCLE[0][1]}")
        run.finger_held = False
        by_tension = bool(FISH_SPECIES[run.fishing_setup].get("reelByTension", True))
        reel_started, recent_reel_frames = ReelUntilLost(start_tip, by_tension)
        DeviceShell(f"input motionevent UP {REEL_CIRCLE[0][0]} {REEL_CIRCLE[0][1]}")
        LogReelResult(reel_started, recent_reel_frames)
    def HandleReelScreen(scn):
        if not Fishing_IsReeling(scn):
            return False
        ReelIn(Fishing_RodTipY(scn))
        return True

    # ---- The main loop ----
    # Two groups of handlers. The fishing screens (reel, wait, catch, cast) are what a run sees nearly all the time and each is
    # told apart by a quick match in a corner, so they go first. Everything else (retry dialog, lake shore, town, time leap) is
    # for the odd screens, matched over the whole screen (about 0.2 s per template), and only runs when no fishing screen was
    # there, and anyway every GENERAL_CHECK_EVERY_S seconds.
    FISHING_HANDLERS = (HandleReelScreen, HandleWaitScreen, HandleCatchScreen, HandleCastScreen)
    GENERAL_HANDLERS = (HandleRetry, HandleLakeShore, HandleTown, HandleTimeLeap)
    general_checked_at = 0
    while 1:
        run.tick += 1
        if GlobalStopEvent.is_set():
            raise StopRequested()
        scn = ScreenShot()
        if time.time() - general_checked_at >= GENERAL_CHECK_EVERY_S:
            general_checked_at = time.time()
            if any(handler(scn) for handler in GENERAL_HANDLERS):
                continue
        if any(handler(scn) for handler in FISHING_HANDLERS):
            continue
        general_checked_at = time.time()
        if not any(handler(scn) for handler in GENERAL_HANDLERS):
            Sleep(1)
