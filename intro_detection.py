"""Conservative, local detection of repeated opening audio across a season.

No timestamps are guessed from episode length. An opening is offered only when
chapter metadata or a sufficiently long, changing audio passage supports it.
"""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

import numpy as np
from PySide6.QtCore import QProcess

from library import media_bin
from timeline import intro_chapter

VERSION = 4
RATE = 8000
STEP = .5
FEATURE_STEP = .1
WINDOW = 480


def media_output(command, timeout, cancelled=lambda: False):
    # QProcess owns its Windows handles alongside Qt's media backend. Python
    # subprocess handles can become invalid during a second media session.
    # This synchronous wait runs only in the detector's background worker.
    if cancelled():
        return b''
    process = QProcess()
    process.start(command[0], command[1:])
    if not process.waitForStarted(5000):
        return b''
    deadline = time.monotonic()+timeout
    while process.state() != QProcess.NotRunning:
        if cancelled() or time.monotonic()>=deadline:
            process.kill()
            process.waitForFinished(5000)
            return b''
        process.waitForFinished(200)
    if process.exitStatus() != QProcess.NormalExit or process.exitCode():
        return b''
    return bytes(process.readAllStandardOutput())


def source_stamp(path):
    try:
        stat = Path(path).stat()
        return [str(Path(path).resolve()), stat.st_size, stat.st_mtime_ns]
    except OSError:
        return None


def audio_features(pcm):
    """Log-frequency spectra at 100ms phases, normalized against gain changes."""
    samples = np.frombuffer(pcm[:len(pcm) // 4 * 4], dtype='<f4')
    width, hop = RATE, int(RATE * FEATURE_STEP)
    if len(samples) < width:
        return np.empty((0, 48), dtype=np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(samples, width)[::hop]
    edges = np.geomspace(80, 3800, 49) * width / RATE
    chunks = []
    window = np.hanning(width)
    # A bounded working set avoids allocating the entire eight-minute FFT.
    for offset in range(0, len(frames), 128):
        power = np.abs(np.fft.rfft(frames[offset:offset + 128] * window, axis=1)) ** 2
        chunks.append(np.stack([power[:, int(a):max(int(a) + 1, int(b))].mean(axis=1)
                                for a, b in zip(edges[:-1], edges[1:])], axis=1))
    bands = np.concatenate(chunks)
    features = np.log1p(bands * 100)
    features -= features.mean(axis=1, keepdims=True)
    norms = np.linalg.norm(features, axis=1, keepdims=True)
    features /= np.maximum(norms, 1e-8)
    features[np.mean(frames ** 2, axis=1) < 1e-7] = 0
    return features.astype(np.float32)


def repeated_opening(current, reference):
    """Compare temporal phases so arbitrary cold-open lengths remain aligned."""
    stride = round(STEP / FEATURE_STEP)
    candidates = [match_features(current[::stride], reference[phase::stride])
                  for phase in range(stride)]
    candidates = [bounds for bounds in candidates if bounds]
    return max(candidates, key=lambda bounds: bounds[1] - bounds[0]) if candidates else None


def match_features(current, reference):
    """Find a shared, changing 10–180 second passage; never guess a duration."""
    if min(len(current), len(reference)) < 22:
        return None
    similarity = current @ reference.T
    best = None
    for offset in range(-len(current) + 20, len(reference) - 19):
        left, right = max(0, -offset), max(0, offset)
        diagonal = np.diagonal(similarity, offset)
        start = None
        last_good = None
        misses = 0
        for index in range(len(diagonal) + 2):
            good = index < len(diagonal) and diagonal[index] >= .94
            if good:
                if start is None:
                    start = index
                last_good = index
                misses = 0
            else:
                misses += 1
            if start is None or misses < 2:
                continue
            count = last_good - start + 1
            begin, finish = left + start, left + last_good + 1
            # Ignore short logos, duplicate episodes, and
            # passages clipped by the inspection window.
            if 20 <= count <= 360 and begin * STEP <= 300 and \
                    finish < len(current) - 1 and right + last_good + 1 < len(reference) - 1:
                scores = diagonal[start:last_good + 1]
                passage = current[begin:finish]
                changes = 1 - np.sum(passage[:-2] * passage[2:], axis=1)
                if np.mean(scores >= .94) >= .9 and np.mean(changes) > .025:
                    candidate = (begin, finish, float(np.mean(scores)))
                    if best is None or count > best[1] - best[0]:
                        best = candidate
            start = last_good = None
            misses = 0
    if best is None:
        return None
    return round(best[0] * STEP * 1000), round(best[1] * STEP * 1000)


def fingerprint(path, cache, cancelled, binary):
    stamp = source_stamp(path)
    if not stamp or not binary or cancelled():
        return None
    key = hashlib.sha256(json.dumps([VERSION, stamp]).encode()).hexdigest()
    target = Path(cache) / ('intro-' + key + '.npy')
    try:
        if target.is_file():
            return np.load(target, allow_pickle=False)
    except (OSError, ValueError):
        pass
    output = media_output([binary, '-hide_banner', '-loglevel', 'error', '-nostdin',
                           '-threads', '1', '-filter_threads', '1', '-i', str(path),
                           '-t', str(WINDOW), '-map', '0:a:0', '-vn', '-ac', '1',
                           '-ar', str(RATE), '-f', 'f32le', 'pipe:1'], 45, cancelled)
    if not output or cancelled():
        return None
    features = audio_features(output)
    # Replace atomically so quickly switching episodes cannot read half a file.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=cache, suffix='.npy', delete=False) as stream:
            temporary = stream.name
            np.save(stream, features, allow_pickle=False)
        os.replace(temporary, target)
    except OSError:
        pass
    finally:
        if temporary and Path(temporary).exists():
            try:
                Path(temporary).unlink()
            except OSError:
                pass
    return features


def saved_intro(lib, episode):
    try:
        record = json.loads(lib.setting('intro_episode_'+str(episode['id']), 'null'))
        if record and record['path'] == episode['path']:
            start, end = record['start'], record['end']
            if type(start) is int and type(end) is int and 0 <= start < end:
                return start, end
    except (ValueError, KeyError, TypeError):
        pass
    return None


def automatic_intro(lib, episode, cancelled=lambda: False, binaries=None):
    """Prefer explicit chapters, otherwise compare nearby same-season files."""
    probe, encoder = binaries if binaries is not None else (media_bin('ffprobe'), media_bin('ffmpeg'))
    if probe:
        bounds = intro_chapter(media_output([probe, '-v', 'error', '-show_chapters',
                                            '-of', 'json', episode['path']], 5, cancelled))
        if bounds or cancelled():
            return bounds
    peers = [item for item in lib.episodes(episode['title_id'], episode['season'])
             if item['id'] != episode['id'] and item['available'] and source_stamp(item['path'])]
    peers.sort(key=lambda item: abs(item['number'] - episode['number']))
    peers = peers[:2]
    if not peers or cancelled():
        return None
    stamps = [source_stamp(item['path']) for item in [episode] + peers]
    identity = json.dumps([VERSION, stamps])
    key = 'intro_detected_' + str(episode['id'])
    try:
        record = json.loads(lib.setting(key, 'null'))
        if record and record['identity'] == identity:
            bounds = record['bounds']
            return tuple(bounds) if bounds else None
    except (ValueError, KeyError, TypeError):
        pass
    current = fingerprint(episode['path'], lib.cache, cancelled, encoder)
    if current is None or cancelled():
        return None
    inspected = 0
    bounds = None
    uncertain = []
    for peer in peers:
        reference = fingerprint(peer['path'], lib.cache, cancelled, encoder)
        if cancelled():
            return None
        if reference is not None:
            inspected += 1
            candidate = repeated_opening(current, reference)
            if candidate:
                if candidate[0] <= 120000 and candidate[1] - candidate[0] <= 100000:
                    bounds = candidate
                    break
                # Long or late repetitions can be overlapping source episodes
                # rather than credits. Require a second independent episode.
                if any(abs(candidate[0] - previous[0]) <= 2000 and
                       abs(candidate[1] - previous[1]) <= 2000 for previous in uncertain):
                    bounds = candidate
                    break
                uncertain.append(candidate)
    if (bounds or inspected == len(peers)) and source_stamp(episode['path']) == stamps[0]:
        lib.set_setting(key, json.dumps(dict(identity=identity, bounds=bounds)))
    return bounds
