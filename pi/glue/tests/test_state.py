import unittest

from glue.state import (
    RapEnded, CarDoors, CarSpeed, CarReverse, LaunchHold, EndRap, DOOR_WARNING, REVERSE, PERFORMANCE,
    Brain, Settings,
    PiReady, FordBootDone, PhoneConnected, PhoneDisconnected, SyncLead, SyncScreen,
    SyncButtonTap, WheelCombo, VoiceHold, ShellButton, AudioEvent, SourceChanged, UsbDetect,
    Ignition, KeyOffWaitOver, Tick, SourceFailed, CancelSource,
    IoReady, SetMux, SetTouch, Focus, ShowPage, SetOverlay, SelectSource, SendKey,
    DonglePair, SetUsb, PhoneStatus, Shutdown,
    FACTORY, OVERLAY, PI, CARPLAY, HOME, PAIRING, SYNC_USB,
)


def ready(**settings) -> Brain:
    b = Brain(settings=Settings(**settings))
    b.handle(PiReady())
    return b


def has(out, cmd) -> bool:
    return cmd in out


class StartUp(unittest.TestCase):
    def test_pi_ready_goes_factory(self):
        b = Brain()
        out = b.handle(PiReady())
        self.assertEqual(b.display, FACTORY)
        self.assertTrue(has(out, IoReady()))
        self.assertTrue(has(out, SetMux("radio")))

    def test_phone_before_ford_boot_waits_for_it(self):
        b = ready()
        b.handle(PhoneConnected())
        self.assertEqual(b.display, FACTORY)
        out = b.handle(FordBootDone(now=10))
        self.assertEqual((b.display, b.page), (PI, CARPLAY))
        self.assertTrue(has(out, Focus("carplay")))
        self.assertTrue(has(out, SetMux("pi")))

    def test_phone_after_ford_boot_auto_shows(self):
        b = ready()
        b.handle(FordBootDone(now=10))
        b.handle(SourceChanged("fm"))
        out = b.handle(PhoneConnected())
        self.assertEqual((b.display, b.page), (PI, CARPLAY))
        self.assertTrue(has(out, SelectSource(SYNC_USB)))

    def test_no_phone_stays_factory(self):
        b = ready()
        b.handle(FordBootDone(now=10))
        b.handle(Tick(now=500))
        self.assertEqual(b.display, FACTORY)

    def test_phone_after_startup_window_does_not_take_screen(self):
        b = ready()
        b.handle(FordBootDone(now=10))
        b.handle(Tick(now=10 + 121))
        b.handle(PhoneConnected())
        self.assertEqual(b.display, FACTORY)

    def test_ford_boot_before_pi_ready(self):
        b = Brain()
        b.handle(FordBootDone(now=5))
        b.handle(PhoneConnected())
        self.assertNotEqual(b.display, PI)      # Pi not ready yet
        b.handle(PiReady())
        self.assertEqual((b.display, b.page), (PI, CARPLAY))

    def test_nothing_switches_before_pi_ready(self):
        b = Brain()
        self.assertEqual(b.handle(WheelCombo()), [])
        self.assertEqual(b.handle(SyncLead(now=1)), [])


class SyncScreens(unittest.TestCase):
    def test_early_switch_then_sync_screen(self):
        b = ready()
        out = b.handle(SyncLead(now=1.0))
        self.assertEqual(b.display, OVERLAY)
        self.assertTrue(has(out, SetMux("pi")))
        self.assertTrue(has(out, SetTouch("factory")))
        b.handle(SyncScreen(True))
        b.handle(Tick(now=5.0))
        self.assertEqual(b.display, OVERLAY)

    def test_early_switch_falls_back(self):
        b = ready()
        b.handle(SyncLead(now=1.0))
        b.handle(Tick(now=1.5))
        self.assertEqual(b.display, OVERLAY)
        out = b.handle(Tick(now=2.1))
        self.assertEqual(b.display, FACTORY)
        self.assertTrue(has(out, SetMux("radio")))

    def test_late_detection_still_switches(self):
        b = ready()
        b.handle(SyncScreen(True))
        self.assertEqual(b.display, OVERLAY)

    def test_leaving_sync_goes_radio_direct(self):
        b = ready()
        b.handle(SyncScreen(True))
        b.handle(SyncScreen(False))
        self.assertEqual(b.display, FACTORY)

    def test_button_tap_opens_carplay_or_home(self):
        b = ready()
        b.handle(SyncScreen(True))
        b.handle(SyncButtonTap())
        self.assertEqual((b.display, b.page), (PI, HOME))
        b = ready()
        b.handle(PhoneConnected())
        b.handle(Tick(now=1000))      # past any start-up window concerns (no Ford boot yet)
        b.handle(SyncScreen(True))
        out = b.handle(SyncButtonTap())
        self.assertEqual((b.display, b.page), (PI, CARPLAY))
        self.assertTrue(has(out, SetTouch("pi")))

    def test_tap_ignored_off_sync_screens(self):
        b = ready()
        self.assertEqual(b.handle(SyncButtonTap()), [])


class Wheel(unittest.TestCase):
    def test_combo_toggles(self):
        b = ready()
        b.handle(WheelCombo())
        self.assertEqual(b.display, PI)
        b.handle(WheelCombo())
        self.assertEqual(b.display, FACTORY)

    def test_combo_back_to_overlay_on_sync_screen(self):
        b = ready()
        b.handle(SyncScreen(True))
        b.handle(WheelCombo())
        b.handle(WheelCombo())
        self.assertEqual(b.display, OVERLAY)

    def test_voice_hold_with_phone_is_siri_with_cut_in(self):
        b = ready()
        b.handle(PhoneConnected())
        b.handle(SourceChanged("cd"))
        out = b.handle(VoiceHold())
        self.assertTrue(has(out, SendKey("siri")))
        self.assertTrue(has(out, SelectSource(SYNC_USB)))
        out = b.handle(AudioEvent("siri", start=False))
        self.assertTrue(has(out, SelectSource("cd")))

    def test_voice_hold_without_phone_pairs(self):
        b = ready()
        out = b.handle(VoiceHold())
        self.assertEqual((b.display, b.page), (PI, PAIRING))
        self.assertTrue(has(out, DonglePair()))


class Calls(unittest.TestCase):
    def setUp(self):
        self.b = ready()
        self.b.handle(PhoneConnected())
        self.b.handle(Tick(now=1000))
        self.b.handle(SourceChanged("siriusxm"))

    def test_call_cuts_in_and_returns(self):
        out = self.b.handle(AudioEvent("call", start=True))
        self.assertTrue(has(out, SelectSource(SYNC_USB)))
        self.b.handle(SourceChanged(SYNC_USB))
        out = self.b.handle(AudioEvent("call", start=False))
        self.assertTrue(has(out, SelectSource("siriusxm")))

    def test_source_change_during_call_is_undone(self):
        self.b.handle(AudioEvent("call", start=True))
        self.b.handle(SourceChanged(SYNC_USB))
        out = self.b.handle(SourceChanged("fm"))
        self.assertTrue(has(out, SelectSource(SYNC_USB)))
        out = self.b.handle(AudioEvent("call", start=False))
        self.assertTrue(has(out, SelectSource("siriusxm")))   # where it was before the call

    def test_call_shows_call_screen_and_restores(self):
        self.assertEqual(self.b.display, FACTORY)
        self.b.handle(AudioEvent("call", start=True))
        self.assertEqual((self.b.display, self.b.page), (PI, CARPLAY))
        self.b.handle(AudioEvent("call", start=False))
        self.assertEqual(self.b.display, FACTORY)

    def test_call_already_on_sync_usb_returns_nowhere(self):
        b = ready()
        b.handle(PhoneConnected())
        b.handle(SourceChanged(SYNC_USB))
        b.handle(AudioEvent("call", start=True))
        out = b.handle(AudioEvent("call", start=False))
        self.assertFalse(any(isinstance(c, SelectSource) for c in out))

    def test_nav_needs_direct_select(self):
        out = self.b.handle(AudioEvent("nav", start=True))
        self.assertEqual(out, [])
        b = ready(direct_source_select=True)
        b.handle(SourceChanged("fm"))
        self.assertEqual(b.handle(AudioEvent("nav", start=True)), [])   # off until chosen
        b.handle(AudioEvent("nav", start=False))
        b.settings.nav_cut_in = True
        out = b.handle(AudioEvent("nav", start=True))
        self.assertTrue(has(out, SelectSource(SYNC_USB)))
        out = b.handle(AudioEvent("nav", start=False))
        self.assertTrue(has(out, SelectSource("fm")))

    def test_nav_during_call_does_not_return_early(self):
        b = ready(direct_source_select=True)
        b.handle(PhoneConnected())
        b.handle(SourceChanged("fm"))
        b.handle(AudioEvent("call", start=True))
        b.handle(SourceChanged(SYNC_USB))
        b.handle(AudioEvent("nav", start=True))
        out = b.handle(AudioEvent("nav", start=False))
        self.assertFalse(any(isinstance(c, SelectSource) for c in out))
        out = b.handle(AudioEvent("call", start=False))
        self.assertTrue(has(out, SelectSource("fm")))


class SourceTracking(unittest.TestCase):
    def test_call_right_after_carplay_start_returns_to_sync_usb(self):
        # CarPlay start asked for SYNC/USB, but MS-CAN hasn't confirmed it yet
        b = ready()
        b.handle(FordBootDone(now=0))
        b.handle(SourceChanged("fm"))
        b.handle(PhoneConnected())
        b.handle(AudioEvent("call", start=True))
        out = b.handle(AudioEvent("call", start=False))
        self.assertFalse(any(isinstance(c, SelectSource) for c in out))

    def test_sources_passed_on_the_way_are_not_fought(self):
        # Media presses step FM -> CD -> SiriusXM -> SYNC/USB; the steps aren't user changes
        b = ready()
        b.handle(PhoneConnected())
        b.handle(SourceChanged("fm"))
        b.handle(AudioEvent("call", start=True))
        for step in ("cd", "siriusxm"):
            self.assertEqual(b.handle(SourceChanged(step)), [])
        b.handle(SourceChanged(SYNC_USB))
        self.assertTrue(has(b.handle(SourceChanged("fm")), SelectSource(SYNC_USB)))


class Phones(unittest.TestCase):
    def test_drop_and_reconnect_returns_to_carplay(self):
        b = ready()
        b.handle(PhoneConnected())
        b.handle(ShellButton(CARPLAY))
        out = b.handle(PhoneDisconnected())
        self.assertEqual(b.page, HOME)
        self.assertTrue(has(out, PhoneStatus(False)))
        b.handle(PhoneConnected())
        self.assertEqual(b.page, CARPLAY)

    def test_reconnect_never_takes_factory_screen(self):
        b = ready()
        b.handle(FordBootDone(now=0))
        b.handle(Tick(now=500))
        b.handle(PhoneConnected())
        b.handle(PhoneDisconnected())
        b.handle(PhoneConnected())
        self.assertEqual(b.display, FACTORY)

    def test_carplay_page_needs_a_phone(self):
        b = ready()
        self.assertEqual(b.handle(ShellButton(CARPLAY)), [])


class Usb(unittest.TestCase):
    def test_wired_phone_and_timeout(self):
        b = ready()
        out = b.handle(UsbDetect("phone", now=0))
        self.assertTrue(has(out, SetUsb("wired-phone")))
        out = b.handle(Tick(now=11))
        self.assertTrue(has(out, SetUsb("pi")))

    def test_wired_phone_session_keeps_router(self):
        b = ready()
        b.handle(UsbDetect("phone", now=0))
        b.handle(PhoneConnected(wired=True))
        self.assertEqual(b.handle(Tick(now=11)), [])
        out = b.handle(PhoneDisconnected())
        self.assertTrue(has(out, SetUsb("pi")))

    def test_send_to_sync_and_back(self):
        b = ready()
        self.assertTrue(has(b.handle(ShellButton("send-to-sync")), SetUsb("stock")))
        self.assertEqual(b.handle(UsbDetect("phone", now=0)), [])   # Pi can't see the port
        self.assertTrue(has(b.handle(ShellButton("back-to-pi")), SetUsb("pi")))


class Power(unittest.TestCase):
    def test_key_off_wait_then_shutdown(self):
        b = ready()
        b.handle(WheelCombo())
        self.assertEqual(b.handle(Ignition(False)), [])      # RAP: still on, like the radio
        out = b.handle(RapEnded())
        self.assertTrue(has(out, SetMux("radio")))
        self.assertTrue(has(b.handle(KeyOffWaitOver()), Shutdown()))

    def test_fuel_stop(self):
        b = ready()
        b.handle(Ignition(False))
        self.assertEqual(b.handle(Ignition(True)), [])
        self.assertEqual(b.handle(KeyOffWaitOver()), [])

    def test_key_on_starts_in_pi_usb_mode(self):
        b = ready()
        b.handle(ShellButton("send-to-sync"))
        b.handle(Ignition(False))
        b.handle(KeyOffWaitOver())
        b2 = Brain()
        self.assertTrue(has(b2.handle(Ignition(True)), SetUsb("pi")))


class ReviewFixes(unittest.TestCase):
    def _phone_on_fm(self) -> Brain:
        b = ready()
        b.handle(SourceChanged("fm"))
        b.handle(PhoneConnected())
        return b

    def test_carplay_opened_during_siri_stays_on_sync(self):
        b = self._phone_on_fm()
        b.handle(VoiceHold())
        b.handle(SourceChanged(SYNC_USB))
        b.handle(ShellButton(CARPLAY))
        out = b.handle(AudioEvent("siri", False))
        self.assertFalse(any(isinstance(c, SelectSource) for c in out))

    def test_failed_switch_does_not_leave_a_stale_target(self):
        b = self._phone_on_fm()
        b.handle(ShellButton(CARPLAY))          # asks for SYNC/USB
        b.handle(SourceChanged("am"))
        b.handle(SourceFailed(SYNC_USB))        # selector gave up, radio on AM
        self.assertIsNone(b.wanted_source)
        out = b.handle(AudioEvent("call", True))
        self.assertTrue(has(out, SelectSource(SYNC_USB)))

    def test_call_retries_a_failed_switch_once(self):
        b = self._phone_on_fm()
        b.handle(AudioEvent("call", True))
        self.assertTrue(has(b.handle(SourceFailed(SYNC_USB)), SelectSource(SYNC_USB)))
        self.assertEqual(b.handle(SourceFailed(SYNC_USB)), [])

    def test_stale_failure_ignored(self):
        b = self._phone_on_fm()
        b.handle(ShellButton(CARPLAY))
        self.assertEqual(b.handle(SourceFailed("cd")), [])
        self.assertEqual(b.wanted_source, SYNC_USB)

    def test_source_change_during_call_goes_back_to_sync(self):
        b = self._phone_on_fm()
        b.handle(AudioEvent("call", True))
        b.handle(SourceChanged(SYNC_USB))
        self.assertTrue(has(b.handle(SourceChanged("am")), SelectSource(SYNC_USB)))

    def test_source_change_during_siri_goes_back_to_sync(self):
        b = self._phone_on_fm()
        b.handle(VoiceHold())
        b.handle(SourceChanged(SYNC_USB))
        self.assertTrue(has(b.handle(SourceChanged("cd")), SelectSource(SYNC_USB)))
        b.handle(SourceChanged(SYNC_USB))
        self.assertTrue(has(b.handle(AudioEvent("siri", False)), SelectSource("fm")))

    def test_driver_source_during_nav_wins(self):
        b = self._phone_on_fm()
        b.settings.direct_source_select = True
        b.settings.nav_cut_in = True
        self.assertTrue(has(b.handle(AudioEvent("nav", True)), SelectSource(SYNC_USB)))
        b.handle(SourceChanged(SYNC_USB))
        self.assertEqual(b.handle(SourceChanged("cd")), [])
        self.assertEqual(b.handle(AudioEvent("nav", False)), [])

    def test_phone_drop_mid_call_forgets_the_screen(self):
        b = self._phone_on_fm()
        b.handle(AudioEvent("call", True))
        b.handle(PhoneDisconnected())
        self.assertIsNone(b.call_took_screen)

    def test_key_off_cancels_source_switch(self):
        b = self._phone_on_fm()
        b.handle(Ignition(on=False))
        self.assertTrue(has(b.handle(RapEnded()), CancelSource()))


class CarAndRap(unittest.TestCase):
    def test_front_door_ends_rap(self):
        b = ready()
        b.handle(WheelCombo())
        b.handle(Ignition(False))
        self.assertEqual(b.handle(CarDoors(frozenset({"rl"}))), [])     # rear door: RAP goes on
        out = b.handle(CarDoors(frozenset({"rl", "fl"})))
        self.assertTrue(has(out, EndRap()) and has(out, SetMux("radio")))

    def test_door_warning_while_moving(self):
        b = ready()
        b.handle(WheelCombo())                      # on our screens (home)
        b.handle(CarSpeed(40))
        out = b.handle(CarDoors(frozenset({"rr"})))
        self.assertTrue(has(out, ShowPage(DOOR_WARNING)))
        out = b.handle(ShellButton("dismiss-door-warning"))
        self.assertEqual(b.page, "home")
        self.assertEqual(b.handle(CarSpeed(45)), [])                  # dismissed: stays away
        b.handle(CarDoors(frozenset({"rr", "liftgate"})))              # another door: again
        self.assertEqual(b.page, DOOR_WARNING)
        b.handle(CarDoors(frozenset()))                                # all closed: back
        self.assertEqual(b.page, "home")

    def test_car_page_warns_in_place(self):
        b = ready()
        b.handle(WheelCombo()); b.handle(ShellButton("car"))
        b.handle(CarDoors(frozenset({"fl"})))
        b.handle(CarSpeed(20))
        self.assertEqual(b.page, "car")                                # no full-screen warning

    def test_warning_only_above_5_mph(self):
        b = ready()
        b.handle(WheelCombo())
        b.handle(CarDoors(frozenset({"fl"})))
        b.handle(CarSpeed(4.7))                                        # below 5 mph: no warning
        self.assertNotEqual(b.page, DOOR_WARNING)
        b.handle(CarSpeed(7.5))                                        # above: warning
        self.assertEqual(b.page, DOOR_WARNING)
        b.handle(CarSpeed(3.7))                                        # slowed below 5 mph: gone
        self.assertNotEqual(b.page, DOOR_WARNING)

    def test_no_warning_parked_or_on_factory(self):
        b = ready()
        self.assertEqual(b.handle(CarDoors(frozenset({"fl"}))), [])  # factory display
        b.handle(CarDoors(frozenset()))
        b.handle(WheelCombo())
        self.assertEqual(b.handle(CarDoors(frozenset({"fl"}))), [])  # parked


class Reverse(unittest.TestCase):
    def car_page(self):
        b = ready()
        b.handle(WheelCombo())                                     # the Pi's screens
        b.handle(ShellButton("car"))
        return b

    def test_reverse_on_the_car_page_shows_the_camera_and_comes_back(self):
        b = self.car_page()
        self.assertEqual(b.page, "car")
        out = b.handle(CarReverse(True))
        self.assertEqual((b.display, b.page), (PI, REVERSE))
        self.assertTrue(has(out, ShowPage(REVERSE)))
        b.handle(CarReverse(False))
        self.assertEqual((b.display, b.page), (PI, "car"))

    def test_back_leaves_reverse_until_engaged_again(self):
        b = self.car_page()
        b.handle(CarReverse(True))
        b.handle(ShellButton("leave-reverse"))
        self.assertEqual(b.page, "car")
        self.assertEqual(b.handle(CarReverse(False)), [])            # released: nothing to undo
        b.handle(CarReverse(True))
        self.assertEqual(b.page, REVERSE)                              # engaged again: shows again

    def test_plate_tap_opens_the_camera_until_back(self):
        b = self.car_page()
        b.handle(ShellButton("rear-camera"))                           # not in reverse
        self.assertEqual(b.page, REVERSE)
        b.handle(CarReverse(True)); b.handle(CarReverse(False))        # reverse comes and goes
        self.assertEqual(b.page, REVERSE)                              # stays: opened by hand
        b.handle(ShellButton("leave-reverse"))
        self.assertEqual(b.page, "car")

    def test_plate_tap_in_reverse_closes_on_release(self):
        b = self.car_page()
        b.handle(CarReverse(True))
        b.handle(ShellButton("leave-reverse"))                         # Back while in reverse
        b.handle(ShellButton("rear-camera"))                           # reopened in reverse
        self.assertEqual(b.page, REVERSE)
        b.handle(CarReverse(False))
        self.assertEqual(b.page, "car")

    def test_reverse_elsewhere_changes_nothing(self):
        b = ready()                                                # factory screen
        self.assertEqual(b.handle(CarReverse(True)), [])
        self.assertEqual(b.handle(CarReverse(False)), [])
        b.handle(WheelCombo())
        page = b.page
        self.assertEqual(b.handle(CarReverse(True)), [])
        self.assertEqual(b.page, page)

    def test_setting_reverse_on_any_screen(self):
        b = ready(reverse_any_screen=True)                         # factory screen
        out = b.handle(CarReverse(True))
        self.assertEqual((b.display, b.page), (PI, REVERSE))
        self.assertTrue(has(out, SetMux("pi")))
        b.handle(CarReverse(False))
        self.assertEqual(b.display, FACTORY)

    def test_no_reverse_screen_while_booting(self):
        b = Brain()
        self.assertEqual(b.handle(CarReverse(True)), [])
        b.handle(CarReverse(False))
        self.assertFalse(b.reversing)



class Performance(unittest.TestCase):
    def test_launch_screen_from_the_car_page_until_back(self):
        b = ready()
        b.handle(WheelCombo()); b.handle(ShellButton("car"))
        b.handle(LaunchHold(True))
        self.assertEqual(b.page, PERFORMANCE)
        b.handle(LaunchHold(False))                                    # stays: only Back closes it
        self.assertEqual(b.page, PERFORMANCE)
        b.handle(ShellButton("leave-performance"))
        self.assertEqual(b.page, "car")

    def test_not_from_other_screens(self):
        b = ready()
        self.assertEqual(b.handle(LaunchHold(True)), [])               # factory screen
        b.handle(WheelCombo())
        self.assertEqual(b.handle(LaunchHold(True)), [])               # home


if __name__ == "__main__":
    unittest.main()
