from pathlib import Path

import av
import av.error


def probe_duration(path: Path) -> float:
    try:
        with av.open(str(path)) as container:
            if container.duration is not None:
                return float(container.duration / av.time_base)
            for stream in container.streams.audio:
                if stream.duration and stream.time_base:
                    return float(stream.duration * stream.time_base)
    except (av.error.FFmpegError, ValueError, OSError):
        return 0.0
    return 0.0
