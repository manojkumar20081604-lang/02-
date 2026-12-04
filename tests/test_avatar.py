import unittest

from brain.avatar import AvatarController


class AvatarControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.controller = AvatarController()

    def test_initial_state_is_idle(self) -> None:
        self.assertEqual(self.controller.current_state, "idle")
        self.assertEqual(self.controller.current_detail, "")

    def test_set_state_changes_state_and_detail(self) -> None:
        self.controller.set_state("thinking", "planning the request")
        self.assertEqual(self.controller.current_state, "thinking")
        self.assertEqual(self.controller.current_detail, "planning the request")

    def test_unknown_state_coerces_to_idle(self) -> None:
        self.controller.set_state("not_a_state", "detail")
        self.assertEqual(self.controller.current_state, "idle")
        self.assertEqual(self.controller.current_detail, "detail")

    def test_listeners_notified_on_state_change(self) -> None:
        calls = []
        self.controller.add_listener(lambda state, detail: calls.append((state, detail)))
        self.controller.set_state("speaking", "saying hello")
        self.assertEqual(calls, [("speaking", "saying hello")])

    def test_listener_failure_does_not_break_controller(self) -> None:
        def bad(state, detail):
            raise RuntimeError("boom")

        self.controller.add_listener(bad)
        # Should not raise despite listener failure.
        self.controller.set_state("success", "done")
        self.assertEqual(self.controller.current_state, "success")

    def test_remove_listener_stops_notifications(self) -> None:
        calls = []
        listener = lambda state, detail: calls.append((state, detail))
        self.controller.add_listener(listener)
        self.controller.remove_listener(listener)
        self.controller.set_state("error", "failed")
        self.assertEqual(calls, [])

    def test_all_states_valid(self) -> None:
        expected = {
            "idle", "listening", "thinking", "speaking", "working",
            "confirming", "success", "error", "cancelled", "sleeping", "offline",
        }
        self.assertEqual(set(self.controller.VALID_STATES), expected)

    def test_animation_map_covers_all_states(self) -> None:
        for state in self.controller.VALID_STATES:
            anim = self.controller.animation_for(state)
            self.assertIn("loop", anim)
            self.assertIn("eyes", anim)
            self.assertIn("mouth", anim)
            self.assertIn("description", anim)

    def test_animation_for_defaults_to_current_state(self) -> None:
        self.controller.set_state("thinking")
        anim = self.controller.animation_for()
        self.assertEqual(anim["eyes"], "thoughtful")

    def test_convenience_setters(self) -> None:
        self.controller.set_listening("wake word heard")
        self.assertEqual(self.controller.current_state, "listening")
        self.assertEqual(self.controller.current_detail, "wake word heard")

        self.controller.set_working("read_web_page")
        self.assertEqual(self.controller.current_state, "working")
        self.assertEqual(self.controller.current_detail, "read_web_page")

        self.controller.set_confirming("fill_browser_form")
        self.assertEqual(self.controller.current_state, "confirming")

        self.controller.set_success("task done")
        self.assertEqual(self.controller.current_state, "success")

        self.controller.set_error("timeout")
        self.assertEqual(self.controller.current_state, "error")

        self.controller.set_cancelled()
        self.assertEqual(self.controller.current_state, "cancelled")

        self.controller.set_sleeping()
        self.assertEqual(self.controller.current_state, "sleeping")

        self.controller.set_offline()
        self.assertEqual(self.controller.current_state, "offline")


if __name__ == "__main__":
    unittest.main()