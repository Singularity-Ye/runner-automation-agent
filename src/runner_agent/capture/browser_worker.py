"""Bound browser IPC so a stuck browser cannot freeze the observer UI."""
import multiprocessing as mp
import time

import psutil

from .playwright_browser import PlaywrightBrowserSession


def _serve(connection, factory, options):
    session = factory(**options)
    try:
        while True:
            request = connection.recv()
            method, args = request
            started = time.monotonic()
            try:
                result = getattr(session, method)(*args)
                state = {name: getattr(session, name, None) for name in (
                    'last_game_status', 'last_road_projection', 'last_action_error',
                    'last_capture_error','binding_generation')}
                if method == 'grab':
                    state['last_capture_started_at'] = started
                connection.send({'ok': True, 'result': result, 'state': state})
            except Exception as exc:
                connection.send({'ok': False, 'error': f'{type(exc).__name__}: {exc}'})
            if method == 'close':
                break
    except (EOFError, BrokenPipeError):
        pass
    finally:
        connection.close()


class BrowserSessionWorker:
    """One browser-owning process, one request in flight, no action backlog."""
    _require_normal_mode = staticmethod(PlaywrightBrowserSession._require_normal_mode)

    def __init__(self, *, capture_timeout=.25, _factory=PlaywrightBrowserSession, **options):
        context = mp.get_context('spawn')
        self._connection, child = context.Pipe()
        self._process = context.Process(target=_serve, args=(child, _factory, options),
                                        name='runner-browser')
        self._process.start()
        child.close()
        self._pending = None
        self.capture_timeout = capture_timeout
        self.last_capture_error = self.last_action_error = None
        self.last_game_status = self.last_road_projection = None
        self.last_capture_started_at = None

    def _call(self, method, *args, timeout=1):
        if self._pending is not None and self._pending != method:
            raise RuntimeError(f'Browser busy: pending {self._pending}; {method} not queued')
        if self._pending is None:
            if not self._process.is_alive():
                raise RuntimeError('Browser worker exited')
            self._connection.send((method, args))
            self._pending = method
        if not self._connection.poll(timeout):
            raise TimeoutError(f'Browser {method} timeout; controls paused')
        reply = self._connection.recv()
        self._pending = None
        if not reply['ok']:
            raise RuntimeError(reply['error'])
        for name, value in reply['state'].items():
            setattr(self, name, value)
        return reply['result']

    def start(self):
        return self._call('start', timeout=120)

    def place_window(self, bounds):
        return self._call('place_window', bounds, timeout=5)

    def trigger_game_start(self):
        return self._call('trigger_game_start', timeout=12)

    def restart_trial(self):
        return self._call('restart_trial', timeout=60)

    def grab(self):
        try:
            frame = self._call('grab', timeout=self.capture_timeout)
            if time.monotonic()-self.last_capture_started_at > .3:
                raise TimeoutError('Late capture discarded; controls paused')
            if frame is None:
                raise RuntimeError(self.last_capture_error or 'Browser returned no image')
            self.last_capture_error = None
            return frame
        except (TimeoutError, RuntimeError, EOFError, OSError) as exc:
            self.last_capture_error = str(exc)
            return None

    def send_action(self, action):
        if action == 'NOOP':
            return False
        if self.last_capture_started_at is None or time.monotonic()-self.last_capture_started_at > .3:
            self.last_action_error = 'Stale capture; action not queued'
            return False
        try:
            return self._call('send_action', action, timeout=.25)
        except (TimeoutError, RuntimeError, EOFError, OSError) as exc:
            self.last_action_error = str(exc)
            return False

    def close(self):
        try:
            self._call('close', timeout=2)
        except (TimeoutError, RuntimeError, EOFError, OSError):
            # Only terminate descendants of the process created by this instance.
            try:
                descendants = psutil.Process(self._process.pid).children(recursive=True)
                for process in reversed(descendants):
                    try:
                        process.kill()
                    except psutil.NoSuchProcess:
                        pass
            except psutil.NoSuchProcess:
                pass
            if self._process.is_alive():
                self._process.terminate()
        finally:
            self._process.join(timeout=2)
            self._connection.close()
