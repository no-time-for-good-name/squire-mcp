"""Tests for server status tracking."""

from squire_mcp.server_status import ServerStatus, StatusManager


class TestStatusManager:
    """Tests for StatusManager."""

    def test_initial_status_is_ready(self) -> None:
        mgr = StatusManager()
        assert mgr.status == ServerStatus.READY

    def test_set_status(self) -> None:
        mgr = StatusManager()
        mgr.set_status(ServerStatus.WAITING_EDITS_FINISHED)
        assert mgr.status == ServerStatus.WAITING_EDITS_FINISHED

    def test_is_accepting_work_when_ready(self) -> None:
        mgr = StatusManager()
        assert mgr.is_accepting_work() is True

    def test_is_accepting_work_when_busy(self) -> None:
        mgr = StatusManager()
        mgr.set_status(ServerStatus.BUSY)
        assert mgr.is_accepting_work() is True

    def test_begin_end_work_refcount(self) -> None:
        mgr = StatusManager()
        mgr.begin_work()
        assert mgr.status == ServerStatus.BUSY
        mgr.begin_work()
        mgr.end_work()
        assert mgr.status == ServerStatus.BUSY
        mgr.end_work()
        assert mgr.status == ServerStatus.READY

    def test_is_not_accepting_work_when_waiting(self) -> None:
        mgr = StatusManager()
        mgr.set_status(ServerStatus.WAITING_EDITS_FINISHED)
        assert mgr.is_accepting_work() is False

    def test_workspace_status_initial(self) -> None:
        mgr = StatusManager()
        status = mgr.workspace_status()
        assert status["server_status"] == "ready"
        assert status["last_build"] is None
        assert status["last_tests"] is None

    def test_workspace_status_with_build(self) -> None:
        mgr = StatusManager()
        mgr.record_build_result("Build succeeded", 0)
        status = mgr.workspace_status()
        assert status["server_status"] == "ready"
        assert status["last_build"] is not None
        build = status["last_build"]
        assert build["output"] == "Build succeeded"
        assert build["exit_code"] == 0
        assert build["timestamp"] is not None

    def test_workspace_status_with_tests(self) -> None:
        mgr = StatusManager()
        mgr.record_test_result("5 passed", passed=5, failed=0)
        status = mgr.workspace_status()
        assert status["last_tests"] is not None
        tests = status["last_tests"]
        assert tests["output"] == "5 passed"
        assert tests["passed"] == 5
        assert tests["failed"] == 0
        assert tests["timestamp"] is not None

    def test_workspace_status_full(self) -> None:
        mgr = StatusManager()
        mgr.set_status(ServerStatus.BUSY)
        mgr.record_build_result("error", 1)
        mgr.record_test_result("3 failed", passed=0, failed=3)
        status = mgr.workspace_status()
        assert status["server_status"] == "busy"
        assert status["last_build"]["exit_code"] == 1
        assert status["last_tests"]["failed"] == 3

    def test_on_change_called_on_mutations(self) -> None:
        seen: list[dict[str, object]] = []

        def cb(s: dict[str, object]) -> None:
            seen.append(dict(s))

        mgr = StatusManager(on_change=cb)
        mgr.set_status(ServerStatus.BUSY)
        mgr.record_build_result("x", 0)
        assert len(seen) >= 2
        assert seen[-1]["last_build"] is not None
