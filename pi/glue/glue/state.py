"""The glue service's state machine.

Pure logic: `Brain.handle(event)` takes one event and returns the commands to carry out. No I/O,
no clock (time arrives in `Tick` events and on events that need it), so every rule is a unit
test. The rules follow docs/pi-software.md §2 and docs/plan.md.

Targets Python 3.11 (Raspberry Pi OS Bookworm).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

# --- Values ---------------------------------------------------------------------------------

# Display
BOOTING = "booting"            # Pi not ready: radio direct
FACTORY = "factory"            # radio direct
OVERLAY = "factory-overlay"    # Pi shows the captured factory picture, button on SYNC screens
PI = "pi"                      # Pi's own screens or CarPlay, touch to the Pi

# Pi pages
CARPLAY = "carplay"
HOME = "home"
MUSIC = "music"
PHONES = "phones"
SETTINGS = "settings"
PAIRING = "pairing"
GAUGES = "gauges"
CAR = "car"
DOOR_WARNING = "door-warning"
CODES = "codes"                # trouble codes, opened from the Car page's hood
PERFORMANCE = "performance"    # brake held + accelerator past 75% on the Car page: the launch screen
REVERSE = "reverse"            # reverse on the Car page: a fly-through of the car, then the rear camera
WIFI = "wifi"                  # saved Wi-Fi networks in range: join, leave, forget
HV_BATTERY = "hv-battery"      # the hybrid battery's health (from the BECM)
RADAR = "radar"                # nearby Wi-Fi and Bluetooth devices, watched makers flagged
DESKTOP_LOCK = "desktop-lock"  # the desktop's passcode (set on first use)
DESKTOP = "desktop"            # the desktop session has the screen (the shell shows a stand-in)
PAGES = (CARPLAY, HOME, MUSIC, PHONES, SETTINGS, PAIRING, GAUGES, CAR, CODES, WIFI, HV_BATTERY, RADAR)
PARKED_MPH = 1.0                       # the desktop opens below it and logs out above it
SPEED_FRESH_S = 5.0                    # a speed reading older than this counts as moving

# Doors (MS-CAN names, once decoded): fl fr rl rr liftgate glass hood
FRONT_DOORS = frozenset({"fl", "fr"})
MOVING_MPH = 5.0                       # warnings show above it, go away below it

# Audio sources (names as the MS-CAN decoder will report them)
SYNC_USB = "sync-usb"

# Cut-ins that hold the radio on SYNC/USB against any source change until they end
HOLD_SYNC = frozenset({"call", "siri"})

# USB router
USB_PI = "pi"
USB_WIRED_PHONE = "wired-phone"
USB_STOCK = "stock"

# Power
ON = "ignition-on"
RAP = "rap"                   # ignition off, the radio still on (retained accessory power)
KEY_OFF_WAIT = "key-off-wait"
SHUTTING_DOWN = "shutting-down"


@dataclass
class Settings:
    early_switch_timeout: float = 1.0      # s without a SYNC screen after an early switch
    startup_window: float = 120.0          # s after the Ford boot in which a phone auto-shows
    wired_phone_timeout: float = 10.0      # s for a wired phone session to start
    call_screen: bool = True               # show CarPlay's call screen on a call
    direct_source_select: bool = False     # gateway can switch sources instantly
    nav_cut_in: bool = False               # nav prompts on other sources (needs the above; the driver turns it on)
    startup_autoshow: bool = True          # show the phone at start-up if it connects
    radar_alerts: bool = True              # wireless radar: alert on watched devices
    radar_show_cars: bool = False          # wireless radar: show car makers' hotspots too
    radar_private_label: bool = True       # wireless radar: call devices with private addresses "Private address" (off: their own name)
    reverse_any_screen: bool = False       # reverse opens the rear camera from any screen, not just Car


# Settings the driver can change on the Settings page (saved on /data); the rest are tuning.
USER_SETTINGS = ("call_screen", "nav_cut_in", "startup_autoshow", "reverse_any_screen",
                 "radar_alerts", "radar_show_cars", "radar_private_label")


# --- Events ---------------------------------------------------------------------------------

@dataclass
class PiReady: pass                         # shell rendered and FastCarPlay up

@dataclass
class FordBootDone:                         # shell: factory screen steady, warning accepted
    now: float

@dataclass
class PhoneConnected:
    name: str = ""
    kind: str = "carplay"                   # carplay | android-auto
    wired: bool = False

@dataclass
class PhoneDisconnected: pass

@dataclass
class SyncLead:                             # a way into SYNC was just taken (touch, wheel, CAN)
    now: float
    reason: str = ""

@dataclass
class SyncScreen:                           # shell's detector: a SYNC screen is / isn't showing
    on: bool

@dataclass
class SyncButtonTap: pass                   # tap on our button on a SYNC screen

@dataclass
class WheelCombo: pass                      # Seek- + Voice held

@dataclass
class VoiceHold: pass                       # Voice held past the threshold (no combo)

@dataclass
class ShellButton:                          # factory | send-to-sync | back-to-pi | a page name
    name: str

@dataclass
class AudioEvent:                           # from the FastCarPlay hook
    kind: str                               # call | nav | siri | media
    start: bool

@dataclass
class MusicPlaying:                         # the Pi's own player started or stopped
    on: bool

@dataclass
class SourceChanged:                        # active source, from MS-CAN
    source: str

@dataclass
class SourceFailed:                         # source selector gave up on reaching `source`
    source: str

@dataclass
class UsbDetect:                            # something plugged into the console port (Pi mode)
    kind: str                               # phone | radar | storage | keyboard | other
    now: float

@dataclass
class Ignition:
    on: bool

@dataclass
class RapEnded: pass                        # I/O node: RAP over (its timer, or our rap-end)

@dataclass
class CarDoors:                             # which doors are open (from MS-CAN)
    open: frozenset

@dataclass
class LaunchHold:                           # brake held (or tapped) with the accelerator past 75%
    on: bool

@dataclass
class CarReverse:                           # reverse engaged / released (the reverse lamps' signal)
    on: bool

@dataclass
class CarSpeed:
    mph: float

@dataclass
class DesktopUnlocked: pass                 # glue checked the passcode: open the desktop

@dataclass
class DesktopEnded: pass                    # the desktop session's process ended (log out, crash)

@dataclass
class KeyOffWaitOver: pass                  # I/O node: the key-off wait is over (or battery low)

@dataclass
class Tick:
    now: float


# --- Commands -------------------------------------------------------------------------------

@dataclass
class IoReady: pass                         # tell the I/O node the Pi is ready (starts heartbeat)

@dataclass
class SetMux:
    to: str                                 # radio | pi

@dataclass
class SetTouch:
    to: str                                 # factory | pi

@dataclass
class Focus:
    window: str                             # carplay | shell | desktop

@dataclass
class ShowPage:
    page: str                               # a Pi page, or "factory-view"

@dataclass
class SetOverlay:
    on: bool

@dataclass
class SelectSource:
    source: str                             # the audio link picks direct CAN or Media presses

@dataclass
class CancelSource: pass                    # stop any source switch in progress

@dataclass
class SendKey:
    key: str                                # to FastCarPlay's key pipe, e.g. "siri"

@dataclass
class DonglePair: pass

@dataclass
class SetUsb:
    mode: str

@dataclass
class PhoneStatus:                          # to the I/O node: which way a Voice hold goes
    connected: bool

@dataclass
class Shutdown: pass

@dataclass
class StartDesktop: pass

@dataclass
class StopDesktop: pass                     # log the desktop out now (the car is moving)

@dataclass
class EndRap: pass                          # to the I/O node: a front door opened during RAP


# --- The machine ----------------------------------------------------------------------------

@dataclass
class Brain:
    settings: Settings = field(default_factory=Settings)

    display: str = BOOTING
    page: str = HOME
    pi_ready: bool = False
    ford_boot_done_at: Optional[float] = None
    startup_open: bool = True               # a phone connecting now may still auto-show

    phone: bool = False
    phone_wired: bool = False

    source: Optional[str] = None            # active audio source
    wanted_source: Optional[str] = None     # last source we asked for, until MS-CAN confirms it
    saved_source: Optional[str] = None      # where to return after cut-ins
    cut_ins: set = field(default_factory=set)   # active reasons: call, nav, siri
    call_took_screen: Optional[tuple] = None    # (display, page) to restore after a call
    call_source_retried: bool = False           # one extra try at SYNC/USB per call

    early_deadline: Optional[float] = None  # early switch waiting for a SYNC screen
    sync_screen: bool = False

    before_drop: Optional[str] = None       # page shown when the phone dropped
    usb: str = USB_PI
    usb_wired_deadline: Optional[float] = None
    power: str = ON

    doors_open: frozenset = frozenset()
    speed_mph: float = 0.0
    speed_at: Optional[float] = None            # clock of the last speed reading (None: never)
    clock: float = 0.0                          # the last Tick's time
    door_warning: bool = False
    door_warning_from: Optional[str] = None     # page to go back to
    door_warning_dismissed: bool = False
    reversing: bool = False
    reverse_from: Optional[tuple] = None        # (display, page) to go back to
    reverse_closes: bool = False                # the camera closes when reverse is released
    desktop: bool = False                       # the desktop session is running

    # -- entry point --

    def handle(self, ev) -> list:
        out: list = []
        name = "_on_" + type(ev).__name__
        getattr(self, name)(ev, out)
        return out

    # -- display --

    def _show(self, display: str, out: list, page: Optional[str] = None) -> None:
        """Move to a display state and emit everything that goes with it, in one place."""
        if page is not None:
            self.page = page
        self.display = display
        self.early_deadline = None
        if display in (FACTORY, BOOTING):
            out += [SetOverlay(False), SetTouch("factory"), SetMux("radio")]
        elif display == OVERLAY:
            out += [Focus("shell"), ShowPage("factory-view"), SetOverlay(True),
                    SetTouch("factory"), SetMux("pi")]
        elif display == PI:
            if self.page == CARPLAY:
                out += [SetOverlay(False), Focus("carplay")]
            elif self.page == DESKTOP:
                out += [SetOverlay(False), ShowPage(DESKTOP), Focus("desktop")]
            else:
                out += [SetOverlay(False), ShowPage(self.page), Focus("shell")]
            out += [SetTouch("pi"), SetMux("pi")]
            self.startup_open = False   # the user (or the start-up rule) has taken over

    def _open_pi(self, out: list) -> None:
        page = CARPLAY if self.phone else (self.page if self.page != CARPLAY else HOME)
        self._show(PI, out, page)
        if page == CARPLAY:
            self._carplay_audio(out)

    def _carplay_audio(self, out: list) -> None:
        """CarPlay on screen: the radio goes to SYNC/USB (no return). Opened during a cut-in,
        the cut-in is already on SYNC/USB; drop its saved source so ending it stays there."""
        if self.cut_ins:
            self.saved_source = None
        elif self._current_source() != SYNC_USB:
            self._select(SYNC_USB, out)

    # -- audio cut-in --

    def _current_source(self) -> Optional[str]:
        """The source the radio is on, or about to be on if we just asked for one."""
        return self.wanted_source or self.source

    def _select(self, source: str, out: list) -> None:
        self.wanted_source = source
        out.append(SelectSource(source))

    def _cut_in(self, reason: str, out: list) -> None:
        current = self._current_source()
        if not self.cut_ins:
            self.saved_source = current if current != SYNC_USB else None
        if reason == "call" and "call" not in self.cut_ins:
            self.call_source_retried = False
        self.cut_ins.add(reason)
        if current != SYNC_USB:
            self._select(SYNC_USB, out)

    def _cut_out(self, reason: str, out: list) -> None:
        if reason not in self.cut_ins:
            return
        self.cut_ins.discard(reason)
        if not self.cut_ins and self.saved_source:
            self._select(self.saved_source, out)
            self.saved_source = None

    # -- handlers --

    def _on_PiReady(self, ev, out):
        self.pi_ready = True
        out.append(IoReady())
        self._show(FACTORY, out)
        self._maybe_autoshow(out)

    def _on_FordBootDone(self, ev, out):
        if self.ford_boot_done_at is None:
            self.ford_boot_done_at = ev.now
        self._maybe_autoshow(out)

    def _maybe_autoshow(self, out):
        if (self.settings.startup_autoshow and self.pi_ready and self.ford_boot_done_at is not None
                and self.startup_open
                and self.phone and self.display in (FACTORY, OVERLAY)):
            self._show(PI, out, CARPLAY)
            self._carplay_audio(out)

    def _on_PhoneConnected(self, ev, out):
        self.phone = True
        self.phone_wired = ev.wired
        out.append(PhoneStatus(True))
        if ev.wired:
            self.usb_wired_deadline = None
        if self.before_drop == CARPLAY and self.display == PI and self.page == HOME:
            self._show(PI, out, CARPLAY)        # back to what was showing before the drop
            self._carplay_audio(out)
        self.before_drop = None
        self._maybe_autoshow(out)

    def _on_PhoneDisconnected(self, ev, out):
        self.phone = False
        out.append(PhoneStatus(False))
        for reason in ("call", "nav", "siri"):
            self._cut_out(reason, out)
        self.call_took_screen = None            # that call is over; nothing to restore
        if self.display == PI and self.page == CARPLAY:
            self.before_drop = CARPLAY
            self._show(PI, out, HOME)
        if self.phone_wired and self.usb == USB_WIRED_PHONE:
            self.usb = USB_PI
            out.append(SetUsb(USB_PI))
        self.phone_wired = False

    def _on_SyncLead(self, ev, out):
        if self.display == FACTORY and self.pi_ready:
            self._show(OVERLAY, out)
            self.early_deadline = ev.now + self.settings.early_switch_timeout

    def _on_SyncScreen(self, ev, out):
        self.sync_screen = ev.on
        if ev.on:
            self.early_deadline = None
            if self.display == FACTORY and self.pi_ready:
                self._show(OVERLAY, out)
        elif self.display == OVERLAY:
            self._show(FACTORY, out)

    def _on_SyncButtonTap(self, ev, out):
        if self.display == OVERLAY:
            self._open_pi(out)

    def _on_WheelCombo(self, ev, out):
        if not self.pi_ready:
            return
        if self.display == PI:
            self._show(OVERLAY if self.sync_screen else FACTORY, out)
        else:
            self._open_pi(out)

    def _on_VoiceHold(self, ev, out):
        if not self.pi_ready:
            return
        if self.phone:
            out.append(SendKey("siri"))
            self._cut_in("siri", out)
        else:
            self._show(PI, out, PAIRING)
            out.append(DonglePair())

    def _on_ShellButton(self, ev, out):
        if ev.name == "factory":
            self._show(OVERLAY if self.sync_screen else FACTORY, out)
        elif ev.name == "send-to-sync":
            self.usb = USB_STOCK
            out.append(SetUsb(USB_STOCK))
        elif ev.name == "back-to-pi":
            self.usb = USB_PI
            out.append(SetUsb(USB_PI))
        elif ev.name == "rear-camera":
            if self.display == PI and self.page == CAR:
                self._open_camera(out)
        elif ev.name == "leave-performance":
            if self.display == PI and self.page == PERFORMANCE:
                self._show(PI, out, CAR)
        elif ev.name == "leave-reverse":
            self._leave_reverse(out)            # stays away until reverse is engaged again
        elif ev.name == "desktop":
            # Parked only; the passcode page first (it sets the passcode the first time). Like the
            # other pages it takes the Pi screen itself (the sim's shell shows Home before that).
            if self._parked():
                self._show(PI, out, DESKTOP_LOCK)
        elif ev.name == "leave-desktop-lock":
            if self.display == PI and self.page == DESKTOP_LOCK:
                self._show(PI, out, HOME)
        elif ev.name == "dismiss-door-warning":
            if self.door_warning:
                self.door_warning_dismissed = True
                self._end_door_warning(out)
        elif ev.name in PAGES:
            if ev.name == CARPLAY and not self.phone:
                return
            self._show(PI, out, ev.name)
            if ev.name == CARPLAY:
                self._carplay_audio(out)

    def _on_MusicPlaying(self, ev, out):
        if ev.on:
            self._carplay_audio(out)            # the Pi's music plays through SYNC/USB too

    def _on_AudioEvent(self, ev, out):
        if ev.kind == "call":
            if ev.start:
                self._cut_in("call", out)
                # (not over the desktop: the call is heard, the desktop keeps the screen)
                if self.settings.call_screen and not (self.display == PI and self.page in (CARPLAY, DESKTOP)):
                    self.call_took_screen = (self.display, self.page)
                    self._show(PI, out, CARPLAY)
            else:
                self._cut_out("call", out)
                if self.call_took_screen and self.display == PI and self.page == CARPLAY:
                    display, page = self.call_took_screen
                    if display == OVERLAY and not self.sync_screen:
                        display = FACTORY
                    self._show(display, out, page)
                self.call_took_screen = None
        elif ev.kind == "nav":
            if not (self.settings.direct_source_select and self.settings.nav_cut_in):
                return
            if ev.start:
                if self._current_source() != SYNC_USB or self.cut_ins:
                    self._cut_in("nav", out)
            else:
                self._cut_out("nav", out)
        elif ev.kind == "siri" and not ev.start:
            self._cut_out("siri", out)

    def _on_SourceChanged(self, ev, out):
        self.source = ev.source
        if self.wanted_source == ev.source:
            self.wanted_source = None           # arrived
            return
        if self.wanted_source is not None:
            # Still stepping through sources on the way. During a call or Siri, make sure the
            # way leads to SYNC/USB (a switch elsewhere may have been in progress).
            if self.cut_ins & HOLD_SYNC and self.wanted_source != SYNC_USB:
                self._select(SYNC_USB, out)
            return
        if not self.cut_ins or ev.source == SYNC_USB:
            return
        if self.cut_ins & HOLD_SYNC:
            # Any other source would cut the call audio or Siri's voice: back to SYNC/USB.
            self._select(SYNC_USB, out)
        else:
            # The driver picked a source during a nav prompt: theirs wins, and it is not
            # undone when the prompt ends.
            self.cut_ins.clear()
            self.saved_source = None

    def _on_SourceFailed(self, ev, out):
        if self.wanted_source != ev.source:
            return                              # a newer request has replaced it
        self.wanted_source = None               # go by what MS-CAN last reported
        if (self.cut_ins & HOLD_SYNC and self.source != SYNC_USB
                and not self.call_source_retried):
            self.call_source_retried = True
            self._select(SYNC_USB, out)         # one more try: the call must be heard

    def _on_UsbDetect(self, ev, out):
        # Anything but a phone (a stick, a keyboard, a radar node) stays on the Pi hub
        if self.usb == USB_PI and ev.kind == "phone":
            self.usb = USB_WIRED_PHONE
            self.usb_wired_deadline = ev.now + self.settings.wired_phone_timeout
            out.append(SetUsb(USB_WIRED_PHONE))

    def _on_Ignition(self, ev, out):
        if ev.on:
            if self.power in (KEY_OFF_WAIT, RAP):
                self.power = ON                 # RAP or a fuel stop: nothing restarts
                return
            self.power = ON
            self.usb = USB_PI
            out.append(SetUsb(USB_PI))
        elif self.power == ON:
            self.power = RAP                    # the radio stays on: so does everything else

    def _on_RapEnded(self, ev, out):
        if self.power == RAP:
            self._rap_over(out)

    def _rap_over(self, out):
        self.power = KEY_OFF_WAIT
        self.cut_ins.clear()
        self.saved_source = None
        self.wanted_source = None
        self.call_took_screen = None
        self.door_warning = False
        out.append(CancelSource())
        if self.display not in (BOOTING, FACTORY):
            self._show(FACTORY, out)

    # -- doors and speed --

    def _on_CarDoors(self, ev, out):
        opened = ev.open - self.doors_open
        self.doors_open = ev.open
        if self.power == RAP and opened & FRONT_DOORS:
            out.append(EndRap())                # the radio ends RAP on a front door: so do we
            self._rap_over(out)
            return
        if opened:
            self.door_warning_dismissed = False     # a newly opened door warns again
        self._check_door_warning(out)

    def _on_CarReverse(self, ev, out):
        """Reverse on the Car page (or, with the reverse_any_screen setting, any screen once
        booted): the rear camera, and back to that screen when it's released. Otherwise the
        screen stays as it is (the mirror shows the camera)."""
        if ev.on and not self.reversing:
            self.reversing = True
            if self.desktop:
                self._end_desktop(out)              # out of park: log out, back to the shell
            on_car = self.display == PI and self.page == CAR
            if self.display == BOOTING or not (on_car or self.settings.reverse_any_screen):
                return
            self._open_camera(out)
        elif not ev.on and self.reversing:
            self.reversing = False
            if self.reverse_closes:
                self._leave_reverse(out)

    def _open_camera(self, out):
        """The rear camera (the reverse screen): opened by reverse on the Car page, or by a tap on
        the license plate there. It closes on release only if it was opened in reverse."""
        self.reverse_from = (self.display, self.page)
        self.reverse_closes = self.reversing
        self._show(PI, out, REVERSE)

    def _leave_reverse(self, out):
        """Back to the screen reverse took over (release, or the reverse screen's Back)."""
        back, self.reverse_from = self.reverse_from, None
        self.reverse_closes = False
        if back is None or self.display != PI or self.page != REVERSE:
            return
        display, page = back
        if display == PI:
            self._show(PI, out, page if page != REVERSE else HOME)
            if page == CARPLAY:
                self._carplay_audio(out)
        else:
            self._show(display, out, page)

    def _on_LaunchHold(self, ev, out):
        """The launch screen, from the Car page only; it stays until its Back button."""
        if ev.on and self.display == PI and self.page == CAR:
            self._show(PI, out, PERFORMANCE)

    def _on_CarSpeed(self, ev, out):
        was_moving = self.speed_mph > MOVING_MPH
        self.speed_mph = ev.mph
        self.speed_at = self.clock
        self._check_parked(out)
        if ev.mph < 1.0:
            self.door_warning_dismissed = False     # stopped: warn again on moving off
        if (self.speed_mph > MOVING_MPH) != was_moving:
            self._check_door_warning(out)

    def _check_door_warning(self, out):
        want = bool(self.doors_open) and self.speed_mph > MOVING_MPH
        if want and not self.door_warning and not self.door_warning_dismissed \
                and self.display == PI and self.page != CAR:     # the Car page warns in place
            self.door_warning = True
            self.door_warning_from = self.page
            self._show(PI, out, DOOR_WARNING)
        elif self.door_warning and (not self.doors_open or self.speed_mph <= MOVING_MPH):
            self._end_door_warning(out)         # doors shut, or slowed below 5 mph

    def _end_door_warning(self, out):
        self.door_warning = False
        back = self.door_warning_from or HOME
        self.door_warning_from = None
        if self.display == PI and self.page == DOOR_WARNING:
            self._show(PI, out, back)
            if back == CARPLAY:
                self._carplay_audio(out)

    # -- the desktop (plan §3) --

    def _on_DesktopUnlocked(self, ev, out):
        if self.display == PI and self.page == DESKTOP_LOCK and self._parked() \
                and not self.desktop:
            self.desktop = True
            out.append(StartDesktop())
            self._show(PI, out, DESKTOP)

    def _on_DesktopEnded(self, ev, out):
        """Logged out (or it crashed): back to Home, like SteamOS's return to Gaming Mode."""
        self.desktop = False
        if self.reverse_from and self.reverse_from[1] == DESKTOP:
            self.reverse_from = (PI, HOME)
        if self.call_took_screen and self.call_took_screen[1] == DESKTOP:
            self.call_took_screen = (PI, HOME)
        if self.display == PI and self.page == DESKTOP:
            self._show(PI, out, HOME)

    def _end_desktop(self, out):
        """The shell takes the screen at once; the session is logged out behind it."""
        self.desktop = False
        out.append(StopDesktop())
        if self.display == PI and self.page == DESKTOP:
            self._show(PI, out, HOME)

    def _on_KeyOffWaitOver(self, ev, out):
        if self.power == KEY_OFF_WAIT:
            self.power = SHUTTING_DOWN
            out.append(Shutdown())

    def _parked(self) -> bool:
        """Parked, for the desktop: a fresh speed reading under 1 mph and not in reverse. No
        reading, or a stale one (OBD off, paused for another tester, PID lost), counts as moving."""
        return (self.speed_at is not None and self.clock - self.speed_at <= SPEED_FRESH_S
                and self.speed_mph < PARKED_MPH and not self.reversing)

    def _check_parked(self, out):
        if self._parked():
            return
        if self.desktop:
            self._end_desktop(out)              # moving (or no speed): log out, back to the shell
        elif self.page == DESKTOP_LOCK and self.display == PI:
            self._show(PI, out, HOME)

    def _on_Tick(self, ev, out):
        self.clock = ev.now
        self._check_parked(out)
        if (self.early_deadline is not None and ev.now >= self.early_deadline
                and self.display == OVERLAY and not self.sync_screen):
            self._show(FACTORY, out)
        if (self.ford_boot_done_at is not None and self.startup_open
                and ev.now - self.ford_boot_done_at >= self.settings.startup_window):
            self.startup_open = False
        if (self.usb_wired_deadline is not None and ev.now >= self.usb_wired_deadline
                and self.usb == USB_WIRED_PHONE and not self.phone_wired):
            self.usb = USB_PI
            self.usb_wired_deadline = None
            out.append(SetUsb(USB_PI))
